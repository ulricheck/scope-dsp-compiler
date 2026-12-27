"""Second, independent method for contract v0.5 (tests only).

Extends tests/v4_second.py (floats and flags from tests/v3_second.py):
- `JUMP (PC, lbl)` is parsed from the listing text; the assembler reading
  (V5-KERNELS.md) gives RELADDR = address(lbl) - address(jump), which is
  encoded as a 24-bit two's-complement field, decoded again and added to the
  jump's own address with the DOMAIN_V5 range check.
- A multifunction line may name the same register for the multiplier and one
  ALU component. Every component is computed and checked (v4_second.mf); the
  writes are then resolved per register by the UM p. 2-10 precedence list
  (ALU over multiplier). Two writes from the same unit to one register stay
  an error.
- Ops rows: the overlap is turned into a concrete register assignment, the
  writes are resolved the same way, and `written` is read back per register.
Nothing here uses v5_exact.py or the V5 dataflow/step formulas.
"""
import re

import v3_second as s2
import v4_second as s4
from common_v2 import ROOT

KERNELS_MD = ROOT / "integration" / "kernels" / "V5-KERNELS.md"
RET_SYNC, ENTRY, MAX_STEPS = s4.RET_SYNC, s4.ENTRY, s4.MAX_STEPS
Reject = s2.Reject
PRECEDENCE = ("dm", "pm", "alu", "mul", "shifter")     # UM p. 2-10, highest first
UNIT = {"mul_f32": "mul", "add_f32": "alu", "sub_f32": "alu"}

P_JUMP_PC = re.compile(r"^(?:IF (EQ|NE|LT|GE|LE|GT) )?JUMP \(PC, (\w+)\)( \(DB\))?$")


def resolve(writes):
    """writes: list of (register, unit, tag, value) of one instruction ->
    {register: (tag, value)} after precedence."""
    out = {}
    for reg in sorted({w[0] for w in writes}):
        ws = [w for w in writes if w[0] == reg]
        units = [w[1] for w in ws]
        if len(set(units)) != len(units):
            raise ValueError(f"two {units} writes to R{reg}: no stated precedence")
        best = min(ws, key=lambda w: PRECEDENCE.index(w[1]))
        out[reg] = (best[2], best[3])
    return out


# ---------------------------------------------------------------- ops rows

REGS = {  # overlap -> (rn, ra, rs) with the TR p. B-101 banks: rn any, ra/rs distinct
    "none": (2, 9, 10),
    "m=a": (9, 9, 10),
    "m=s": (10, 9, 10),
}


def op(name, overlap, xm, ym, xa, ya, mask):
    """-> (result dict, written dict, status mask) or raises Reject."""
    r, st = s4.op(name, xm, ym, xa, ya, mask)
    rn, ra, rs = REGS[overlap]
    writes = []
    if "m" in r:
        writes.append((rn, "mul", "m", r["m"]))
    elif overlap != "none":
        raise ValueError(f"{name} has no multiplier for {overlap}")
    writes.append((ra, "alu", "a", r["a"]))
    if "s" in r:
        writes.append((rs, "alu", "s", r["s"]))
    elif overlap == "m=s":
        raise ValueError(f"{name} has no s component")
    w = {tag: v for tag, v in resolve(writes).values()}
    return r, w, st


# ---------------------------------------------------------------- listings

def check_multifunction5(comps, text):
    """TR p. B-101 banks as v0.4; a coincident destination is allowed only
    between the multiplier and one ALU component (DOMAIN_V5 section 2)."""
    dests = [c[1] for c in comps]
    alu = [c[1] for c in comps if c[0] != "mul_f32"]
    if len(set(alu)) != len(alu):
        raise ValueError(f"coincident ALU destinations in {text!r}")
    renamed = [(c[0], 100 + k if dests.count(c[1]) > 1 and c[0] == "mul_f32" else c[1]) + tuple(c[2:])
               for k, c in enumerate(comps)]
    s4.check_multifunction(renamed, text)       # banks and forms, with the overlap removed


def parse_instr(text):
    m = P_JUMP_PC.match(text)
    if m:
        return ("jump_pc", m.group(1), m.group(2), bool(m.group(3)))
    if "," in text and "(" not in text:
        comps = [s4.parse_compute(p.strip()) for p in text.split(",")]
        check_multifunction5(comps, text)
        return ("multi5", tuple(comps))
    return s4.parse_instr(text)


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


def load_kernels():
    text = KERNELS_MD.read_text(encoding="utf-8")
    out = {}
    for sec in re.split(r"^### ", text, flags=re.M)[1:]:
        name = sec.split()[0]
        code = re.search(r"```\n(.*?)```", sec, re.S)
        body = " ".join(sec.split("\n```")[0].split("\n")[1:])
        sm = re.search(r"Slots: (.*?)\.(?:\s|$)", body)
        prog, labels = parse_listing(code.group(1))
        if labels.get(name) != 0:
            raise ValueError(f"{name}: entry label")
        for ins in prog:
            if ins[0] == "jump":
                raise ValueError(f"{name}: V5 listings use PC-relative jumps only")
        out[name] = (s4.parse_slots(sm.group(1)), prog, labels)
    return out


def encode_rel(rel):
    if not -(1 << 23) <= rel < (1 << 23):
        raise ValueError("RELADDR out of 24 bits")
    return rel & 0xFFFFFF


def decode_rel(field):
    return field - (1 << 24) if field & 0x800000 else field


class Machine(s4.Machine):
    def exec_compute(self, ins):
        if ins[0] != "multi5":
            return super().exec_compute(ins)
        parts = [(str(k), c[0], self.reg(c[2]), self.reg(c[3])) for k, c in enumerate(ins[1])]
        res, self.flags = s4.mf(parts, self.flags)            # all reads, all checks, then writes
        writes = [(c[1], UNIT[c[0]], str(k), res[str(k)]) for k, c in enumerate(ins[1])]
        for reg, (_, v) in resolve(writes).items():
            self.r[reg] = v
        self.written_by = getattr(self, "written_by", []) + [
            {reg: int(tag) for reg, (tag, _) in resolve(writes).items()}]
        return None

    def step(self):
        idx = self.pc - ENTRY
        if not 0 <= idx < len(self.prog):
            raise ValueError(f"pc {self.pc:#x} outside the kernel")
        ins = self.prog[idx]
        if ins[0] != "jump_pc":
            return super().step()
        self.trace.append(idx)
        if self.pending:
            return "bad_sequence"
        _, c, label, delayed = ins
        p = self.pc
        lbl = RET_SYNC if label == "ret_sync" else ENTRY + self.labels[label]
        field = encode_rel(lbl - p)                           # what the assembler emits
        taken = self.cond(c)
        if taken:
            target = p + decode_rel(field)
            if not 0 <= target < (1 << 24):
                return "unsupported_state"
        self.steps += 1
        if not taken:
            self.pc += 1
        elif delayed:
            self.pending, self.target, self.pc = 2, target, self.pc + 1
        else:
            self.pc = target
        return None


_KERNELS = None


def kernels():
    global _KERNELS
    if _KERNELS is None:
        _KERNELS = load_kernels()
    return _KERNELS


def run_kernel(name, inputs, max_steps=MAX_STEPS):
    """As v4_second.run_kernel on the V5 listings: I7 in {0, 1}, start status
    in {00000, 7ffff}; all runs must agree on data, steps and trace."""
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
            runs.append((res, out, state, m.steps, s2.to_mask(m.flags), tuple(m.trace),
                         tuple(tuple(sorted(w.items())) for w in getattr(m, "written_by", []))))
    base = runs[0]
    for r in runs[1:]:
        if (r[0], r[1], r[2], r[3], r[5], r[6]) != (base[0], base[1], base[2], base[3], base[5], base[6]):
            raise AssertionError(f"{name}: I7 or start status changes the run")
    if runs[0][4] != runs[2][4] or runs[1][4] != runs[3][4]:
        raise AssertionError(f"{name}: I7 changes the status")
    return {"result": base[0], "out": base[1], "state": base[2], "steps": base[3],
            "st0": runs[0][4], "st1": runs[1][4], "trace": base[5], "written_by": base[6]}
