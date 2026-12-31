"""Primary model for contract v0.17 (include/lab/DOMAIN_V17.md, D-053).

The v0.16 model (oracle/v16_exact.py) with:
- the three forms (section 1): mode1_load_abs (MODE1 = DM(<addr32>), imm = address), bit_set_mode1 and
  bit_clr_mode1 (BIT SET / CLR MODE1 <data32>, imm = mask); cond = always, never a cop;
- the domain (section 2): BIT SET / CLR need mask == 0x00010000 exactly; a loaded word may differ from the current
  MODE1 only in RND32 (bit 16); otherwise unsupported_state, nothing changed;
- the effect latency (section 3): after a MODE1 write the next executed instruction is settling. It must be one of
  the settling-safe forms (SAFE below), otherwise unsupported_state and nothing changed. The flag is set by the
  three forms and cleared by the next instruction that executes;
- the refusals (section 1): the three forms in a delay slot and as the last instruction of a DO loop: unsupported.

Order. DOMAIN_V11 section 2 (MODE1 required-zero bits, "before anything else") and ruling A12-1 (a non-canonical
status, right after) stay first. Ruling R17-1 (DOMAIN_V17 section 3.1): field (unsupported) and register
(bad_register) errors keep their v0.16 error while settling; the settling refusal comes after the branch / DO
bad_sequence and loop-active checks and before the condition (so before every later error); bad_address of
mode1_load_abs before the domain check. R17-2: a false condition does not make an unsafe form safe; a safe form
with a false condition clears the flag. R17-3: the loop-end refusal holds at the end of any loop on the stack.
R17-4: a write that leaves MODE1 unchanged sets the flag.
Not ruled (Ambiguous, never emitted; questions Q17-1, Q17-2 in oracle/ORACLE.md): the settling refusal against the
R15-5 bound; the delay-slot / loop-end refusal against the form's own error of another class or the bound; a
loop-end refusal meeting the settling refusal.

Exact integers only. Nothing under machine/, decoder/, assembler/ or research/g21k was read. Readings:
oracle/ORACLE.md, "Contract v0.17".
"""
import copy

import v16_exact as v16

v15, v14, v13, v12, v11, v10, v9, v3 = v16.v15, v16.v14, v16.v13, v16.v12, v16.v11, v16.v10, v16.v13.v12.v11.v9, \
    v16.v3
Rejected = v16.Rejected
B, ALL = v16.B, v16.ALL
M32 = v16.M32
FLAG_NAMES, names, mask_of = v16.FLAG_NAMES, v16.names, v16.mask_of
NUMBER, STATE, UNSUPPORTED = v16.NUMBER, v16.STATE, v16.UNSUPPORTED
BAD_ADDRESS = v13.BAD_ADDRESS
CONDS, TERMS, SZ_CONDS, ADDR = v16.CONDS, v16.TERMS, v16.SZ_CONDS, v16.ADDR
INS_FIELDS = v16.INS_FIELDS
RND32 = 0x00010000
REQUIRED_ZERO = 0x0000A003
NEW_OPS = ("mode1_load_abs", "bit_set_mode1", "bit_clr_mode1")
INT_ALU = ("add_i32", "sub_i32", "add_ci_i32", "sub_ci_i32", "pass_i32", "comp_i32", "and_i32", "or_i32", "xor_i32",
           "not_i32", "min_i32", "max_i32", "clip_i32")
DM_FORMS = ("dm_load", "dm_store", "dm_load_abs", "dm_store_abs", "dm_load_post", "dm_store_post", "dm_load_pre",
            "dm_store_pre", "dm_load_post6", "dm_store_post6", "dm_load_pre6", "dm_store_pre6")
DAG_FORMS = ("dag_load_imm", "dag_load_abs", "dag_store_abs", "modify")
SAFE = frozenset(("nop", "load_imm") + INT_ALU + tuple(v10.OP_NAMES) + DM_FORMS + DAG_FORMS)


class Ambiguous(v16.Ambiguous):
    """DOMAIN_V17 does not settle the outcome (Q17-1 / Q17-2). Never emitted."""


def settling_safe(op):
    return op in SAFE


# ---------------------------------------------------------------- the three forms (no settling, no position)

def mode1_write(ins, m):
    """mode1_load_abs / bit_set_mode1 / bit_clr_mode1 on an explicit state (checks before: MODE1, canonical).
    -> the new MODE1 word, or raise Rejected."""
    op, cur = ins["op"], m["mode1"]
    if ins["cond"] != "always":
        raise ValueError(f"{op} has cond = always (DOMAIN_V17 section 1)")
    if op in ("bit_set_mode1", "bit_clr_mode1"):
        if ins["imm"] != RND32:
            raise Rejected("mode1_mask", STATE)
        return cur | RND32 if op == "bit_set_mode1" else cur & ~RND32 & M32
    a = ins["imm"]
    if not 0 <= a <= M32:
        raise ValueError("address is a 32-bit word")
    if 0x10000 <= a <= 0x1FFFF:
        raise ValueError("address in the short-word space (outside the domain)")
    if not v9.readable(a, m["dm"], m["regions"]):
        raise Rejected("address", BAD_ADDRESS)
    w = m["dm"][a]
    if (w ^ cur) & ~RND32 & M32:
        raise Rejected("mode1_domain", STATE)
    return w


def core(ins, m):
    """One v0.17 instruction without the settling rule: -> the v0.16 out dict plus mode1 (the MODE1 after)."""
    if ins["op"] not in NEW_OPS:
        return dict(v16.execute(ins, m), mode1=m["mode1"])
    v11.check_mode1(m["mode1"])
    st, unk = m["status"], m.get("unknown", 0)
    if not (0 <= st <= ALL and 0 <= unk <= ALL):
        raise ValueError("status/unknown out of range")
    if st & unk:
        raise Rejected("non_canonical", STATE)
    new = mode1_write(ins, m)
    return {"computed": True, "result": {}, "status": st, "unknown": unk, "dm_out": {}, "dag_out": {}, "mode1": new}


FIRST = (UNSUPPORTED, v13.BAD_REGISTER, v13.BAD_SEQUENCE)   # R17-1: field, register, slot errors keep theirs


def refuse_settling(other, bound=False):
    """R17-1. other: the outcome without the settling rule; bound: the R15-5 bound fires before the instruction."""
    if other in FIRST:
        raise Rejected("own", other)
    if bound and other == BAD_ADDRESS:
        raise Ambiguous("the settling refusal against the R15-5 bound (Q17-1)")
    raise Rejected("settling", STATE)


def refuse_position(rule, other):
    """The delay-slot / loop-end refusal (unsupported) of a form. other: the outcome without it."""
    if other not in ("ok", UNSUPPORTED):
        raise Ambiguous(f"{rule} (unsupported) against the form's own {other} (Q17-2)")
    raise Rejected(rule, UNSUPPORTED)


def execute(ins, m):
    """One v0.17 instruction on an explicit state. m may carry `settling` (bool, default False).
    -> {computed, result, status, unknown, dm_out, dag_out, mode1, settling} or raise Rejected / Ambiguous."""
    settling = bool(m.get("settling", False))
    v11.check_mode1(m["mode1"])
    st, unk = m["status"], m.get("unknown", 0)
    if not (0 <= st <= ALL and 0 <= unk <= ALL):
        raise ValueError("status/unknown out of range")
    if st & unk:
        raise Rejected("non_canonical", STATE)
    if settling and not settling_safe(ins["op"]):
        try:
            core(ins, m)
            other = "ok"
        except Rejected as e:
            other = e.error
        refuse_settling(other)
    out = core(ins, m)
    return dict(out, settling=ins["op"] in NEW_OPS)


# ---------------------------------------------------------------- programs

def extra_execute(ins, N):
    """The three forms inside v13_exact.step (hooks.extra_ops): fields, then core, committed into N."""
    if ins["cop"] != "nop" or ins["else"] or ins["delayed"] or ins["count"]:
        raise Rejected("field", UNSUPPORTED)
    out = core({k: ins[k] for k in INS_FIELDS[:13]}, v13.view(N))
    v13.apply(N, out)
    N["mode1"] = out["mode1"]


class _Hooks:
    pass


HOOKS = _Hooks()
HOOKS.branch_ops = v16.HOOKS.branch_ops
HOOKS.branch_execute = v16.HOOKS.branch_execute
HOOKS.sequential_bound = v16.HOOKS.sequential_bound
HOOKS.extra_ops = NEW_OPS
HOOKS.extra_execute = extra_execute


def exe(ins, m):
    """The v0.16 execute for the ops v13_exact.step dispatches (no settling: handled by step)."""
    return v16.execute(ins, m)


def inner_step(M):
    """v13_exact.step with the v0.16 hooks and the three forms; no settling flag, no v0.17 refusals."""
    if any(L["term"] in SZ_CONDS for L in M["loop_stack"]):
        raise Ambiguous("a Loop with term sz / not_sz (never produced, contract_v16.hpp)")
    return v13.step(M, exe, True, HOOKS)


def position_refusal(M, ins):
    """The rule name if one of the three forms is in a delay slot or at the end of any active loop (R17-3)."""
    if ins["op"] not in NEW_OPS:
        return None
    if M["slots"]:
        return "mode1_in_slot"
    if any(M["pc"] == L["end"] for L in M["loop_stack"]):
        return "mode1_at_loop_end"
    return None


def step(M):
    """One step on the program Machine M (v13 machine dict plus `settling`). -> "ok" (M replaced) or the error (M
    unchanged)."""
    try:
        v11.check_mode1(M["mode1"])
        if M["status"] & M["unknown"]:
            raise Rejected("non_canonical", STATE)
    except Rejected as e:
        return e.error
    p = M["pc"]
    if p not in M["pm"]:
        return BAD_ADDRESS
    ins = M["pm"][p]
    pos = position_refusal(M, ins)
    settle = M["settling"] and not settling_safe(ins["op"])
    if pos and settle:
        raise Ambiguous(f"{pos} (unsupported) and the settling refusal (Q17-2)")
    try:
        if settle:
            bound = HOOKS.sequential_bound(M, ins, M["status"], M["unknown"])
            refuse_settling(inner_step(copy.deepcopy(M)), bound)
        if pos:
            refuse_position(pos, inner_step(copy.deepcopy(M)))
    except Rejected as e:
        return e.error
    N = copy.deepcopy(M)
    e = inner_step(N)
    if e != "ok":
        return e
    N["settling"] = ins["op"] in NEW_OPS
    M.clear()
    M.update(N)
    return "ok"


def run(M, stop_pc, max_steps):
    """DOMAIN_V2 run(): -> (error, steps, pc). M holds the final state."""
    steps = 0
    while True:
        if M["pc"] == stop_pc and M["slots"] == 0:
            return "ok", steps, M["pc"]
        if steps == max_steps:
            return "step_limit", steps, M["pc"]
        e = step(M)
        if e != "ok":
            return e, steps, M["pc"]
        steps += 1


def machine(**kw):
    settling = kw.pop("settling", False)
    M = v13.machine(**kw)
    M["settling"] = settling
    return M


word = v16.word
