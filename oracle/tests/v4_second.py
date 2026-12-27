"""Second, independent method for contract v0.4 (tests only).

- Component floats and flags come from tests/v3_second.py (integer
  significand/exponent arithmetic, flag-name sets), not from v3_exact.
- Multifunction: every component is computed from the operands read before
  any write; the ALU flag sets of the ALU components are united (UM p.2-50:
  "ORs together the ALU flags"), the MUL set comes from the product.
- Kernels: the listings in integration/kernels/V4-KERNELS.md are *parsed from
  the document text* and executed instruction by instruction with pc,
  pending delay slots, step counting and the DOMAIN_V4 jump rules, in DM with
  I7 = 0 and I7 = 1. Nothing here uses the dataflow or step formulas that the
  primary model (v4_exact.py) is written from.
"""
import re

import v3_second as s2
from common_v2 import ROOT

KERNELS_MD = ROOT / "integration" / "kernels" / "V4-KERNELS.md"
RET_SYNC, ENTRY, MAX_STEPS = 0x8192, 0x9000, 128
Reject = s2.Reject


# ---------------------------------------------------------------- multifunction

def mf(parts, flags):
    """parts: list of (tag, op_name, x, y). -> (results dict, flags). Raises
    Reject with the failing tags if any component is out of domain."""
    res, bad, alu = {}, [], set()
    mul = None
    for tag, name, x, y in parts:
        try:
            r, f = s2.op(name, x, y, set())
        except Reject:
            bad.append(tag)
            continue
        res[tag] = r
        if name == "mul_f32":
            mul = f & s2.MUL
        else:
            alu |= f & s2.ALU
    if bad:
        raise Reject("mf:" + "+".join(bad))
    out = set(flags)
    if mul is not None:
        out = (out - s2.MUL) | mul
    if alu:
        out = (out - s2.ALU) | alu
    return res, out


def op(name, xm, ym, xa, ya, mask):
    """Ops-mode entry: -> (result dict, status mask)."""
    flags = s2.from_mask(mask)
    if name == "addsub_f32":
        assert xm is None and ym is None
        parts = [("a", "add_f32", xa, ya), ("s", "sub_f32", xa, ya)]
    else:
        parts = [("m", "mul_f32", xm, ym)]
        parts.append(("a", "sub_f32" if name == "mf_mul_sub" else "add_f32", xa, ya))
        if name == "mf_mul_addsub":
            parts.append(("s", "sub_f32", xa, ya))
    r, f = mf(parts, flags)
    return r, s2.to_mask(f)


# ---------------------------------------------------------------- listing parser

P_LOAD = re.compile(r"^R(\d+) = DM\(0x([0-9A-F]+)(, I7)?\)$")
P_STORE = re.compile(r"^DM\(0x([0-9A-F]+)(, I7)?\) = R(\d+)$")
P_IMM = re.compile(r"^R(\d+) = 0x([0-9A-F]+)$")
P_COMP = re.compile(r"^COMP\(F(\d+), F(\d+)\)$")
P_PASS = re.compile(r"^F(\d+) = PASS F(\d+)$")
P_BIN = re.compile(r"^([RF])(\d+) = ([RF])(\d+) ([*+-]) ([RF])(\d+)$")
P_JUMP = re.compile(r"^(?:IF (EQ|NE|LT|GE|LE|GT) )?JUMP (\w+)( \(DB\))?$")


def parse_compute(text):
    m = P_BIN.match(text)
    if not m:
        raise ValueError(f"unknown compute {text!r}")
    kd, d, kx, x, o, ky, y = m.groups()
    if not kd == kx == ky:
        raise ValueError(f"mixed R/F in {text!r}")
    if kd == "R":
        if o != "+":
            raise ValueError(text)
        return ("add_i32", int(d), int(x), int(y))
    return ({"*": "mul_f32", "+": "add_f32", "-": "sub_f32"}[o], int(d), int(x), int(y))


def parse_instr(text):
    for pat, kind in ((P_LOAD, "load"), (P_STORE, "store"), (P_IMM, "imm"), (P_COMP, "comp"),
                      (P_PASS, "pass"), (P_JUMP, "jump")):
        m = pat.match(text)
        if m:
            g = m.groups()
            if kind == "load":
                return ("load", int(g[0]), int(g[1], 16), bool(g[2]))
            if kind == "store":
                return ("store", int(g[2]), int(g[0], 16), bool(g[1]))
            if kind == "imm":
                return ("imm", int(g[0]), int(g[1], 16))
            if kind == "comp":
                return ("comp", int(g[0]), int(g[1]))
            if kind == "pass":
                return ("pass", int(g[0]), int(g[1]))
            return ("jump", g[0], g[1], bool(g[2]))
    if text == "NOP":
        return ("nop",)
    parts = [p.strip() for p in text.split(",")]
    if len(parts) == 1:
        return ("alu",) + parse_compute(parts[0])
    comps = [parse_compute(p) for p in parts]
    check_multifunction(comps, text)
    return ("multi", tuple(comps))


def check_multifunction(comps, text):
    """TR p.B-101 Table B-9 banks and DOMAIN_V4 distinct destinations."""
    names = [c[0] for c in comps]
    dests = [c[1] for c in comps]
    if len(set(dests)) != len(dests):
        raise ValueError(f"coincident destinations in {text!r}")
    if names == ["add_f32", "sub_f32"]:
        if comps[0][2:] != comps[1][2:]:
            raise ValueError(f"dual add/sub operands differ in {text!r}")
        return
    if names[0] != "mul_f32" or names[1:] not in (["add_f32"], ["sub_f32"], ["add_f32", "sub_f32"]):
        raise ValueError(f"unsupported multifunction {text!r}")
    _, _, xm, ym = comps[0]
    if not (0 <= xm <= 3 and 4 <= ym <= 7):
        raise ValueError(f"multiplier bank in {text!r}")
    for c in comps[1:]:
        if not (8 <= c[2] <= 11 and 12 <= c[3] <= 15):
            raise ValueError(f"ALU bank in {text!r}")
    if len(comps) == 3 and comps[1][2:] != comps[2][2:]:
        raise ValueError(f"dual add/sub operands differ in {text!r}")


def parse_listing(code):
    prog, labels = [], {}
    for line in code.splitlines():
        line = line.split("!", 1)[0].strip()
        if not line:
            continue
        if line.endswith(":"):
            labels[line[:-1]] = len(prog)
            continue
        if not line.endswith(";"):
            raise ValueError(f"no ';' in {line!r}")
        prog.append(parse_instr(line[:-1].strip()))
    return prog, labels


def parse_slots(text):
    """'Slots: a C100, b C102 (sync in); g C300 (param); ...' -> {name: (addr, kind)}."""
    slots = {}
    for seg in text.split(";"):
        m = re.search(r"\((sync in|sync out|param|state)[^)]*\)", seg)
        if not m:
            raise ValueError(f"slot kind missing in {seg!r}")
        for name, addr in re.findall(r"(\w+) (C[0-9A-F]{3})\b", seg):
            slots[name] = (int(addr, 16), m.group(1))
    return slots


def load_kernels():
    text = KERNELS_MD.read_text(encoding="utf-8")
    secs = re.split(r"^### ", text, flags=re.M)[1:]
    out = {}
    for sec in secs:
        name = sec.split()[0]
        body = " ".join(sec.split("\n```")[0].split("\n")[1:])
        code = re.search(r"```\n(.*?)```", sec, re.S)
        if code:
            sm = re.search(r"Slots: (.*?)\.(?:\s|$)", body)
            prog_text = code.group(1)
            out[name] = (parse_slots(sm.group(1)), prog_text, name)
        else:   # "As mf_mac3, with line 7 replaced by `...`."
            m = re.search(r"As (\w+), with line (\d+) replaced by `([^`]*)`", sec)
            base_slots, base_code, entry = out[m.group(1)]
            # "line N" counts the listing lines after the label line (line 1 is
            # the first instruction). The replaced line must have the same
            # multiplier part and destinations; only the ALU operator changes.
            lines = base_code.splitlines()
            body_idx = [k for k, ln in enumerate(lines) if ln.strip() and not ln.strip().endswith(":")]
            idx = body_idx[int(m.group(2)) - 1]
            new = m.group(3)
            if re.sub(r"[+-]", "?", lines[idx].strip()) != re.sub(r"[+-]", "?", new):
                raise ValueError(f"{name}: replaced line {lines[idx].strip()!r} does not match {new!r}")
            indent = lines[idx][:len(lines[idx]) - len(lines[idx].lstrip())]
            lines[idx] = indent + new
            out[name] = (base_slots, "\n".join(lines) + "\n", entry)   # label stays mf_mac3
    result = {}
    for name, (slots, code, entry) in out.items():
        prog, labels = parse_listing(code)
        if labels.get(entry) != 0:
            raise ValueError(f"{name}: entry label")
        result[name] = (slots, prog, labels)
    return result


# ---------------------------------------------------------------- interpreter

class Machine:
    def __init__(self, prog, labels, mem, i7, flags):
        self.prog, self.labels, self.mem, self.i7 = prog, labels, dict(mem), i7
        self.r = {}
        self.flags = set(flags)
        self.pc, self.pending, self.target, self.steps = ENTRY, 0, None, 0
        self.trace = []

    def reg(self, n):
        if n not in self.r:
            raise ValueError(f"read of unset R{n}")
        return self.r[n]

    def addr(self, a, sync):
        return a + self.i7 if sync else a

    def cond(self, c):
        if c is None:
            return True
        az, an, af, av = ("az" in self.flags, "an" in self.flags, "af" in self.flags, "av" in self.flags)
        if c == "EQ":
            return az
        if c == "NE":
            return not az
        if (az and an) or (not af and av):
            raise Reject("cond", "unsupported_state")
        return {"LT": an, "GE": not an, "LE": an or az, "GT": not (an or az)}[c]

    def exec_compute(self, ins):
        kind = ins[0]
        if kind == "load":
            a = self.addr(ins[2], ins[3])
            if a not in self.mem:
                raise ValueError(f"load of uninitialised DM {a:#x}")
            self.r[ins[1]] = self.mem[a]
        elif kind == "store":
            self.mem[self.addr(ins[2], ins[3])] = self.reg(ins[1])
        elif kind == "imm":
            self.r[ins[1]] = ins[2]
        elif kind == "nop":
            pass
        elif kind == "comp":
            _, self.flags = s2.op("comp_f32", self.reg(ins[1]), self.reg(ins[2]), self.flags)
        elif kind == "pass":
            r, self.flags = s2.op("pass_f32", self.reg(ins[2]), None, self.flags)
            self.r[ins[1]] = r
        elif kind == "alu":
            _, name, d, x, y = ins
            r, self.flags = s2.op(name, self.reg(x), self.reg(y), self.flags)
            self.r[d] = r
        elif kind == "multi":
            parts = [(str(k), c[0], self.reg(c[2]), self.reg(c[3])) for k, c in enumerate(ins[1])]
            res, self.flags = mf(parts, self.flags)       # all reads before writes
            for k, c in enumerate(ins[1]):
                self.r[c[1]] = res[str(k)]
        else:
            raise ValueError(kind)

    def step(self):
        idx = self.pc - ENTRY
        if not 0 <= idx < len(self.prog):
            raise ValueError(f"pc {self.pc:#x} outside the kernel")
        ins = self.prog[idx]
        self.trace.append(idx)
        if ins[0] == "jump":
            if self.pending:
                return "bad_sequence"
            _, c, label, delayed = ins
            target = RET_SYNC if label == "ret_sync" else ENTRY + self.labels[label]
            taken = self.cond(c)
            self.steps += 1
            if not taken:
                self.pc += 1
            elif delayed:
                self.pending, self.target, self.pc = 2, target, self.pc + 1
            else:
                self.pc = target                          # suppressed slots: not executed
            return None
        self.exec_compute(ins)
        self.steps += 1
        if self.pending:
            self.pending -= 1
            self.pc = self.target if self.pending == 0 else self.pc + 1
        else:
            self.pc += 1
        return None

    def run(self, max_steps=MAX_STEPS):
        while True:
            if self.pc == RET_SYNC and self.pending == 0:
                return "ok"
            if self.steps == max_steps:
                return "step_limit"
            err = self.step()
            if err:
                return err


_KERNELS = None


def kernels():
    global _KERNELS
    if _KERNELS is None:
        _KERNELS = load_kernels()
    return _KERNELS


def run_kernel(name, inputs, max_steps=MAX_STEPS):
    """inputs: slot -> bits. -> dict(result, out, state, steps, st0, st1, trace)
    or raises Reject. Runs I7 in {0, 1} and status {00000, 7ffff}; all four
    runs must agree on data, steps and trace."""
    slots, prog, labels = kernels()[name]
    runs = []
    for i7 in (0, 1):
        for st in (0, (1 << 19) - 1):
            mem = {}
            for s, (a, kind) in slots.items():
                if kind in ("sync in", "param", "state"):
                    mem[a + i7 if kind == "sync in" else a] = inputs[s]
            m = Machine(prog, labels, mem, i7, s2.from_mask(st))
            res = m.run(max_steps)
            out = {s: m.mem.get(a + i7) for s, (a, kind) in slots.items() if kind == "sync out"}
            state = {s: m.mem[a] for s, (a, kind) in slots.items() if kind == "state"}
            runs.append((res, out, state, m.steps, s2.to_mask(m.flags), tuple(m.trace)))
    base = runs[0]
    for r in runs[1:]:
        if (r[0], r[1], r[2], r[3], r[5]) != (base[0], base[1], base[2], base[3], base[5]):
            raise AssertionError(f"{name}: I7 or start status changes the run")
    if runs[0][4] != runs[2][4] or runs[1][4] != runs[3][4]:
        raise AssertionError(f"{name}: I7 changes the status")
    return {"result": base[0], "out": base[1], "state": base[2], "steps": base[3],
            "st0": runs[0][4], "st1": runs[1][4], "trace": base[5]}
