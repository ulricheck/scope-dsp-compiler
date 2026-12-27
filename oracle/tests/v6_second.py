"""Second, independent method for contract v0.6 (tests only).

Nothing here uses v6_exact.py, v3_exact/v4_exact/v5_exact or the V6
dataflow/step formulas. Floats and flags come from tests/v3_second.py,
multifunction from tests/v4_second.py, write precedence and the listing
parser for ordinary lines from tests/v5_second.py.

Structure (different from the primary model):
- A transactional CPU: every instruction runs on a deep copy of the CPU
  state; the copy replaces the state only if nothing failed, so atomicity
  does not depend on the order of checks inside the instruction.
- The compute/branch decision is a lookup table indexed by the clause kind
  (none, parallel, else) and the condition value.
- Branch fields are encoded the way the assembler does (V6-KERNELS.md:
  RELADDR = lbl - own address, 6-bit field for Type 9, 24-bit for Type 8)
  and decoded with an xor/subtract sign extension.
- The PC stack is a Python list with an explicit capacity test "the push
  would make more than 28 entries"; the return address is "the instruction
  after the delay slots" (P + 1, plus 2 slots when delayed).
- Kernels: V6-KERNELS.md listings are parsed into a program with labels
  resolved and executed step by step from 0x9000 until 0x8192, with I7 in
  {0, 1} and both start statuses; the stack must be empty at the end.
"""
import copy
import re

import v3_second as s2
import v4_second as s4
import v5_second as s5
from common_v2 import ROOT

KERNELS_MD = ROOT / "integration" / "kernels" / "V6-KERNELS.md"
RET_SYNC, ENTRY, MAX_STEPS = s4.RET_SYNC, s4.ENTRY, s4.MAX_STEPS
Reject = s2.Reject
SPACE = 1 << 24
LAB_STACK = 28

# (clause kind, condition value) -> (branch taken, compute executes)
DECIDE = {
    ("none", True): (True, False), ("none", False): (False, False),
    ("par", True): (True, True),
    ("else", True): (True, False), ("else", False): (False, True),
}


def sext(field, bits):
    top = 1 << (bits - 1)
    return (field ^ top) - top


def cond_value(c, flags):
    """c: None (TRUE) or EQ..GT; flags: a set of names. Raises Reject."""
    if c is None:
        return True
    z, n = "az" in flags, "an" in flags
    if c in ("EQ", "NE"):
        return z == (c == "EQ")
    if z and n:
        raise Reject("cond", "unsupported_state")
    if "af" not in flags and "av" in flags:
        raise Reject("cond", "unsupported_state")
    return {"LT": n, "GE": not n, "LE": n or z, "GT": not n and not z}[c]


class Fail(Exception):
    def __init__(self, error):
        super().__init__(error)
        self.error = error


# ---------------------------------------------------------------- compute clause

UNIT = {"mul_f32": "mul", "mul_ssfr": "mul", "add_f32": "alu", "sub_f32": "alu", "pass_f32": "alu",
        "comp_f32": "alu", "add_i32": "alu"}
MF = {"mf_mul_add": ("add_f32",), "mf_mul_sub": ("sub_f32",), "addsub_f32": ("add_f32", "sub_f32"),
      "mf_mul_addsub": ("add_f32", "sub_f32")}


def run_compute(cpu, cop, f):
    """Executes cop with fields f on cpu (in place). Returns (result by tag,
    written by tag). Raises Reject when out of domain."""
    if cop in MF:
        parts, writes = [], []
        if cop != "addsub_f32":
            parts.append(("m", "mul_f32", cpu.r[f["rx"]], cpu.r[f["ry"]]))
            writes.append((f["rn"], "mul", "m"))
        alu = MF[cop]
        parts.append(("a", alu[0], cpu.r[f["rxa"]], cpu.r[f["rya"]]))
        writes.append((f["ra"], "alu", "a"))
        if len(alu) == 2:
            parts.append(("s", alu[1], cpu.r[f["rxa"]], cpu.r[f["rya"]]))
            writes.append((f["rs"], "alu", "s"))
        res, cpu.flags = s4.mf(parts, cpu.flags)
        won = s5.resolve([(reg, unit, tag, res[tag]) for reg, unit, tag in writes])
        for reg, (_, v) in won.items():
            cpu.r[reg] = v
        return dict(res), {tag: v for tag, v in won.values()}
    y = cpu.r[f["ry"]] if "ry" in f else None
    v, cpu.flags = s2.op(cop, cpu.r[f["rx"]], y, cpu.flags)
    if cop == "comp_f32":
        return {}, {}
    won = s5.resolve([(f["rn"], UNIT[cop], "r", v)])
    for reg, (_, val) in won.items():
        cpu.r[reg] = val
    return {"r": v}, {tag: val for tag, val in won.values()}


# ---------------------------------------------------------------- CPU

class Cpu:
    def __init__(self, pc, flags, stack, pending=0, target=None, r=None):
        self.pc, self.flags, self.stack = pc, set(flags), list(stack)
        self.pending, self.target = pending, target
        self.r = dict(r or {})
        self.max_depth = len(self.stack)


def branch(cpu, br, compute=None):
    """One branch instruction as a transaction. br: dict(kind in {direct,
    rel24, rel6, ret}, call, cond, delayed, clause in {none, par, else},
    field, cop, f). -> (new cpu, info) or raises Fail / Reject."""
    if cpu.pending:
        raise Fail("bad_sequence")
    new = copy.deepcopy(cpu)
    go, run = DECIDE[(br["clause"], cond_value(br["cond"], cpu.flags))]
    info = {"taken": go, "computed": run, "result": None, "written": {}}
    if run:
        info["result"], info["written"] = (compute or run_compute)(new, br["cop"], br["f"])
    p = cpu.pc
    if go:
        kind = br["kind"]
        if kind == "ret":
            if len(new.stack) == 0:
                raise Fail("unsupported_state")
            dest = new.stack.pop()
        else:
            dest = {"direct": lambda: br["field"], "rel24": lambda: p + sext(br["field"], 24),
                    "rel6": lambda: p + sext(br["field"], 6)}[kind]()
            if dest < 0 or dest >= SPACE:
                raise Fail("unsupported_state")
            if br["call"]:
                after_slots = p + 1 + (2 if br["delayed"] else 0)
                if after_slots >= SPACE:
                    raise Fail("unsupported_state")
                if len(new.stack) + 1 > LAB_STACK:
                    raise Fail("unsupported_state")
                new.stack.append(after_slots)
        new.max_depth = max(new.max_depth, len(new.stack))
        if br["delayed"]:
            new.pending, new.target, new.pc = 2, dest, p + 1
        else:
            new.pc = dest
    else:
        new.pc = p + 1
    return new, info


# ---------------------------------------------------------------- ops rows

KIND = {"call": ("direct", True), "call_pc": ("rel24", True), "jump_pc6": ("rel6", False),
        "call_pc6": ("rel6", True), "rts": ("ret", False)}


def row_outcome(row):
    """Executes the input keys of a lab.v6ops.v1 row; returns the outcome
    keys in the row format."""
    kind, call = KIND[row["op"]]
    clause = "else" if row["else"] else ("none" if row["cop"] == "nop" else "par")
    c = None if row["cond"] == "always" else row["cond"].upper()
    if clause == "else" and c is None or clause == "par" and c is not None:
        raise ValueError("form outside v0.6")
    br = {"kind": kind, "call": call, "cond": c, "delayed": row["delayed"] == 1, "clause": clause,
          "field": int(row["imm"], 16), "cop": row["cop"], "f": row["regs"]}
    slots = row["slots_in"]
    cpu = Cpu(int(row["pc"], 16), s2.from_mask(int(row["status_in"], 16)), [int(a, 16) for a in row["stack_in"]],
              slots, int(row["target_in"], 16) if slots else None,
              {int(k[1:]): int(v, 16) for k, v in row["in"].items()})
    out = dict.fromkeys(("status", "taken", "computed", "result", "written", "status_out", "stack_out", "next"))
    try:
        new, info = branch(cpu, br)
    except Fail as e:
        out["status"] = e.error
        return out
    except Reject as e:
        out["status"] = e.error
        return out
    hx = (lambda d: None if d is None else {k: f"{v:08x}" for k, v in d.items()})
    out.update(status="ok", taken=info["taken"], computed=info["computed"], result=hx(info["result"]),
               written=hx(info["written"]), status_out=f"{s2.to_mask(new.flags):05x}",
               stack_out=[f"{a:06x}" for a in new.stack],
               next={"pc": f"{new.pc:08x}", "slots": new.pending,
                     "target": None if not new.pending else f"{new.target:08x}"})
    return out


# ---------------------------------------------------------------- listings

P_BR = re.compile(r"^(?:IF (EQ|NE|LT|GE|LE|GT) )?(JUMP|CALL|RTS)(?: \(PC, (\w+)\)| (\w+))?( \(DB\))?"
                  r"(?:, (ELSE )?(.+))?$")
COMPUTE_KINDS = ("alu", "pass", "comp", "multi5")


def parse_instr(text):
    m = P_BR.match(text)
    if not m:
        return s5.parse_instr(text)
    c, word, rel_lbl, abs_lbl, db, els, comp = m.groups()
    clause = "none" if comp is None else "else" if els else "par"
    if clause == "else" and c is None:
        raise ValueError(f"ELSE without a condition in {text!r}")
    if clause == "par" and c is not None:
        raise ValueError(f"conditional branch + parallel compute (HV-par) in {text!r}")
    cins = None
    if comp is not None:
        cins = s5.parse_instr(comp.strip())
        if cins[0] not in COMPUTE_KINDS:
            raise ValueError(f"not a compute clause: {comp!r}")
    if word == "RTS":
        if rel_lbl or abs_lbl:
            raise ValueError(text)
        kind, label = "ret", None
    elif rel_lbl:
        kind, label = ("rel6" if comp is not None else "rel24"), rel_lbl      # V6-KERNELS.md convention
    else:
        if word == "JUMP" or abs_lbl is None:
            raise ValueError(f"V6 listings use no direct jump: {text!r}")
        kind, label = "direct", abs_lbl
    return ("br", kind, word == "CALL", c, bool(db), clause, label, cins)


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
        out[name] = (s4.parse_slots(sm.group(1)), prog, labels)
    return out


def assemble(ins, p, labels):
    """-> the branch dict of `branch` for listing instruction ins at address p."""
    _, kind, call, c, db, clause, label, cins = ins
    field = 0
    if kind != "ret":
        dest = RET_SYNC if label == "ret_sync" else ENTRY + labels[label]
        if kind == "direct":
            field = dest
        else:
            bits = 6 if kind == "rel6" else 24
            rel = dest - p
            if not -(1 << (bits - 1)) <= rel < (1 << (bits - 1)):
                raise ValueError(f"RELADDR {rel} does not fit {bits} bits")
            field = rel & ((1 << bits) - 1)
    return {"kind": kind, "call": call, "cond": c, "delayed": db, "clause": clause, "field": field,
            "cop": cins, "f": None}


class Machine(s5.Machine):
    """The v5 listing interpreter with the branch transactions above. A
    compute clause is executed by the v5 listing machinery on the
    transaction copy of the registers and flags."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.cpu = Cpu(self.pc, self.flags, [])
        self.fields, self.events = [], []

    def step(self):
        idx = self.pc - ENTRY
        if not 0 <= idx < len(self.prog):
            raise ValueError(f"pc {self.pc:#x} outside the kernel")
        ins = self.prog[idx]
        if ins[0] != "br":
            return super().step()
        self.trace.append(idx)
        br = assemble(ins, self.pc, self.labels)
        self.fields.append((idx, br["field"]))
        self.cpu.pc, self.cpu.flags, self.cpu.r = self.pc, self.flags, self.r
        self.cpu.pending, self.cpu.target = self.pending, self.target

        def listing_compute(cpu, _cop, _f):
            saved = (self.r, self.flags)
            self.r, self.flags = cpu.r, cpu.flags
            try:
                self.exec_compute(ins[7])
                cpu.r, cpu.flags = self.r, self.flags
            finally:
                self.r, self.flags = saved
            return None, {}

        try:
            new, info = branch(self.cpu, br, listing_compute)
        except Fail as e:
            return e.error
        self.steps += 1
        self.cpu = new
        self.pc, self.flags, self.r = new.pc, new.flags, new.r
        self.pending, self.target = new.pending, new.target
        self.events.append((idx, info["taken"], info["computed"], len(new.stack)))
        return None


_KERNELS = None


def kernels():
    global _KERNELS
    if _KERNELS is None:
        _KERNELS = load_kernels()
    return _KERNELS


def run_kernel(name, inputs, max_steps=MAX_STEPS):
    """-> dict(result, out, state, steps, st0, st1, trace, max_depth, fields,
    events) or raises Reject. I7 in {0, 1} x start status {00000, 7ffff};
    all four runs must agree; the PC stack must be empty at the end."""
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
            if res == "ok" and m.cpu.stack:
                raise AssertionError(f"{name}: PC stack not empty at the end: {m.cpu.stack}")
            out = {s: m.mem.get(a + i7) for s, (a, kind) in slots.items() if kind == "sync out"}
            state = {s: m.mem[a] for s, (a, kind) in slots.items() if kind == "state"}
            runs.append((res, out, state, m.steps, s2.to_mask(m.flags), tuple(m.trace), m.cpu.max_depth,
                         tuple(m.fields), tuple(m.events)))
    base = runs[0]
    for r in runs[1:]:
        if r[:4] + r[5:] != base[:4] + base[5:]:
            raise AssertionError(f"{name}: I7 or start status changes the run")
    if runs[0][4] != runs[2][4] or runs[1][4] != runs[3][4]:
        raise AssertionError(f"{name}: I7 changes the status")
    return {"result": base[0], "out": base[1], "state": base[2], "steps": base[3], "st0": runs[0][4],
            "st1": runs[1][4], "trace": base[5], "max_depth": base[6], "fields": base[7], "events": base[8]}
