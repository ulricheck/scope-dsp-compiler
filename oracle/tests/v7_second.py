"""Second, independent method for contract v0.7 (tests only).

Nothing here uses v7_exact.py (or v3..v6_exact) or the V7 dataflow/step
formulas. Floats and flags come from tests/v3_second.py, multifunction from
tests/v4_second.py, the listing machinery for compute and branch lines from
tests/v5_second.py and tests/v6_second.py.

Structure (different from the primary model):
- Loops are kept as records {top, last, left} where `top` is read from the
  PC stack slot that the DO pushed (the stack is the single source of the
  top-of-loop address).
- A DO is a transaction on a deep copy of the state; the copy replaces the
  state only if every test passed.
- Nesting is an interval test: the DO and its whole body P..e must lie
  inside [top_out, last_out - 3] (DOMAIN_V7 section 2, the outer loop's last
  three instructions excluded).
- The loop test after an instruction decrements `left` first and loops back
  while it is still non-zero.
- Kernels: V7-KERNELS.md is parsed into a program with labels and
  `LCNTR = n|Rk, DO lbl|(PC, n) UNTIL LCE` lines; the end label is encoded
  as an assembler RELADDR (lbl - own address, 24-bit field) and decoded with
  an xor/subtract sign extension; the program runs step by step with
  explicit PC and loop stacks from 0x9000 to 0x8192, with I7 in {0, 1} and
  both start statuses; both stacks must be empty at the end.
"""
import copy
import re

import v3_second as s2
import v4_second as s4
import v6_second as s6
from common_v2 import ROOT

KERNELS_MD = ROOT / "integration" / "kernels" / "V7-KERNELS.md"
RET_SYNC, ENTRY, MAX_STEPS = s4.RET_SYNC, s4.ENTRY, s4.MAX_STEPS
Reject = s2.Reject
SPACE = 1 << 24
PC_STACK_DOMAIN = 28
LOOP_LEVELS = 6
LAST_THREE = 3


class Fail(Exception):
    def __init__(self, error):
        super().__init__(error)
        self.error = error


def sext24(field):
    return (field ^ 0x800000) - 0x800000


class State:
    """pc, PC stack (list, top last), loops (records, innermost last),
    pending slots, registers."""

    def __init__(self, pc, stack, loops, pending=0, r=None):
        self.pc, self.stack, self.pending, self.r = pc, list(stack), pending, dict(r or {})
        base = len(self.stack) - len(loops)
        if base < 0:
            raise ValueError("fewer PC stack entries than loops")
        # record: top-of-loop address from the PC stack, last instruction, passes left
        self.loops = [{"slot": base + k, "last": e, "left": n} for k, (e, n) in enumerate(loops)]
        self.max_depth, self.max_loops = len(self.stack), len(self.loops)

    def top(self, rec):
        return self.stack[rec["slot"]]


def do_loop(st, kind, field, data, reg):
    """kind 'imm' (DATA = data) or 'ureg' (R[reg]). -> new state or raise Fail."""
    if field >> 24 or (kind == "imm" and data >> 16):
        raise Fail("unsupported")
    if kind == "ureg" and not 0 <= reg <= 15:
        raise Fail("bad_register")
    if st.pending:
        raise Fail("bad_sequence")
    count = data if kind == "imm" else st.r[reg]
    if count == 0 or count >= 1 << 16:
        raise Fail("unsupported_state")
    p = st.pc
    last = p + sext24(field)
    if not p < last < SPACE:
        raise Fail("unsupported_state")
    if len(st.loops) + 1 > LOOP_LEVELS or len(st.stack) + 1 > PC_STACK_DOMAIN:
        raise Fail("unsupported_state")
    if st.loops:
        outer = st.loops[-1]
        allowed = range(st.top(outer), outer["last"] - LAST_THREE + 1)
        if p not in allowed or last not in allowed:
            raise Fail("unsupported_state")
    new = copy.deepcopy(st)
    new.stack.append(p + 1)
    new.loops.append({"slot": len(new.stack) - 1, "last": last, "left": count})
    new.pc = p + 1
    new.max_depth = max(new.max_depth, len(new.stack))
    new.max_loops = max(new.max_loops, len(new.loops))
    return new


def after_instruction(st, at):
    """The loop test after the instruction at address `at` executed (no
    delay slot pending). Changes st in place."""
    if not st.loops or st.loops[-1]["last"] != at:
        return
    rec = st.loops[-1]
    rec["left"] -= 1
    if rec["left"]:
        st.pc = st.top(rec)
    else:
        st.loops.pop()
        del st.stack[rec["slot"]]
        st.pc = at + 1


# ---------------------------------------------------------------- ops rows

def _loops_fmt(st):
    return [{"end": f"{rec['last']:06x}", "remaining": f"{rec['left']:08x}"} for rec in st.loops]


def row_outcome(row):
    """Executes the input keys of a lab.v7ops.v1 row; returns the outcome
    keys in the row format."""
    st = State(int(row["pc"], 16), [int(a, 16) for a in row["stack_in"]],
               [(int(x["end"], 16), int(x["remaining"], 16)) for x in row["loops_in"]],
               row["slots_in"], {int(k[1:]): int(v, 16) for k, v in row["in"].items()})
    out = dict.fromkeys(("status", "stack_out", "loops_out", "next"))
    if row["op"] == "step_end":
        if row["slots_in"] or not st.loops or st.loops[-1]["last"] != st.pc:
            raise ValueError("step_end row outside its definition")
        new = copy.deepcopy(st)
        new.pc += 1                                   # the NOP itself
        after_instruction(new, st.pc)
    else:
        kind = {"do_lce": "imm", "do_lce_r": "ureg"}[row["op"]]
        try:
            new = do_loop(st, kind, int(row["imm"], 16), int(row["count"], 16), row["rx"])
        except Fail as e:
            out["status"] = e.error
            return out
    out.update(status="ok", stack_out=[f"{a:06x}" for a in new.stack], loops_out=_loops_fmt(new),
               next={"pc": f"{new.pc:08x}", "slots": 0, "target": None})
    return out


# ---------------------------------------------------------------- listings

P_DO = re.compile(r"^LCNTR = (?:(\d+)|R(\d+)), DO (?:\(PC, (-?\d+)\)|(\w+)) UNTIL LCE$")


def parse_instr(text):
    m = P_DO.match(text)
    if m:
        data, reg, rel, label = m.groups()
        return ("do", "imm" if data is not None else "ureg", int(data) if data is not None else 0,
                int(reg) if reg is not None else 0, int(rel) if rel is not None else None, label)
    if text.startswith("LCNTR") or "UNTIL" in text:
        raise ValueError(f"unsupported loop form {text!r}")
    return s6.parse_instr(text)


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


def do_field(ins, p, labels):
    """The RELADDR field the assembler emits for a DO at address p."""
    _, _, _, _, rel, label = ins
    if rel is None:
        rel = ENTRY + labels[label] - p                # absolute end -> relative (TR p. A-59)
    if not -(1 << 23) <= rel < (1 << 23):
        raise ValueError("RELADDR out of 24 bits")
    return rel & 0xFFFFFF


class Machine(s6.Machine):
    """The v6 listing interpreter plus DO lines, an explicit loop stack and
    the loop test after each instruction."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.ls = State(self.pc, [], [])
        self.do_fields = []

    def step(self):
        idx = self.pc - ENTRY
        if not 0 <= idx < len(self.prog):
            raise ValueError(f"pc {self.pc:#x} outside the kernel")
        ins = self.prog[idx]
        at, pending_before = self.pc, self.pending
        if ins[0] == "do":
            self.trace.append(idx)
            field = do_field(ins, at, self.labels)
            self.do_fields.append((idx, field))
            self.ls.pc, self.ls.pending, self.ls.r = at, self.pending, self.r
            self.ls.stack = self.cpu.stack                # one PC stack shared with calls
            try:
                new = do_loop(self.ls, ins[1], field, ins[2], ins[3])
            except Fail as e:
                return e.error
            self.ls = new
            self.cpu.stack = new.stack
            self.cpu.max_depth = max(self.cpu.max_depth, len(new.stack))
            self.steps += 1
            self.pc = new.pc
            return None
        if ins[0] == "br" and self.ls.loops:
            if self.pending:
                return "bad_sequence"
            return "unsupported_state"                    # DOMAIN_V7 section 3: no branch in a loop
        err = super().step()
        if err:
            return err
        if pending_before == 0 and ins[0] != "br":
            self.ls.stack = self.cpu.stack
            self.ls.pc = self.pc
            after_instruction(self.ls, at)
            self.pc = self.ls.pc
        return None


_KERNELS = None


def kernels():
    global _KERNELS
    if _KERNELS is None:
        _KERNELS = load_kernels()
    return _KERNELS


def run_kernel(name, inputs, max_steps=MAX_STEPS):
    """-> dict(result, out, state, steps, st0, st1, trace, max_depth,
    max_loops, do_fields). A float out of domain gives result
    'unsupported_number'. I7 in {0, 1} x start status {00000, 7ffff}; all
    four runs must agree; both stacks must be empty at `ok`."""
    slots, prog, labels = kernels()[name]
    runs = []
    for i7 in (0, 1):
        for st in (0, (1 << 19) - 1):
            mem = {}
            for s, (a, kind) in slots.items():
                if kind in ("sync in", "param", "state"):
                    mem[a + i7 if kind == "sync in" else a] = inputs[s]
            m = Machine(prog, labels, mem, i7, s2.from_mask(st))
            try:
                res = m.run(max_steps)
            except Reject as e:
                res = e.error
            if res == "ok" and (m.cpu.stack or m.ls.loops):
                raise AssertionError(f"{name}: stacks not empty at the end: {m.cpu.stack} {m.ls.loops}")
            out = {s: m.mem.get(a + i7) for s, (a, kind) in slots.items() if kind == "sync out"}
            state = {s: m.mem[a] for s, (a, kind) in slots.items() if kind == "state"}
            runs.append((res, out, state, m.steps, s2.to_mask(m.flags), tuple(m.trace), m.cpu.max_depth,
                         m.ls.max_loops, tuple(m.do_fields)))
    base = runs[0]
    for r in runs[1:]:
        if r[:4] + r[5:] != base[:4] + base[5:]:
            raise AssertionError(f"{name}: I7 or start status changes the run")
    if runs[0][4] != runs[2][4] or runs[1][4] != runs[3][4]:
        raise AssertionError(f"{name}: I7 changes the status")
    return {"result": base[0], "out": base[1], "state": base[2], "steps": base[3], "st0": runs[0][4],
            "st1": runs[1][4], "trace": base[5], "max_depth": base[6], "max_loops": base[7],
            "do_fields": base[8]}
