"""Primary model for contract v0.16 (include/lab/DOMAIN_V16.md, D-051).

The v0.15 model (oracle/v15_exact.py) with:
- S1 (section 1): mul_ssfr in DOMAIN_V2 regions (b) and (c). Own big-integer
  model: M = 2xy, T = floor(M / 2^32), F = M mod 2^32; (a) x = y = -2^31 stays
  unsupported_number; otherwise R = T + 1 if F > 2^31 or (F = 2^31 and T odd),
  else R = T (round to nearest at bit 32, ties to even). mn = R < 0,
  mv = mu = mi = 0, sticky bits unchanged (v3_exact.mul_status).
- C1 (section 2): Cond sz (COND 8) and not_sz (COND 24) wherever eq..gt are
  accepted: the conditional compute (v3, v8, multifunction, shifter), the
  conditional Type 3 moves (B3), jump / jump_pc / call / call_pc / rts /
  jump_pc6 / call_pc6 (DOMAIN_V4-V7 and B1 rules, the condition only
  generalised) in the program model. Reading sz while unknown.sz is
  unsupported_state. The DO UNTIL termination never accepts them
  (`do_until` with cond sz / not_sz is unsupported, v13_exact.do_execute).
- F1 (section 3): sz is known only after btst_r / btst_i (0 <= p <= 127, the
  DOMAIN_V10 rule); every other shifter op (the only ops that write sz)
  leaves sz unknown.

Question Q16-1 (oracle/HANDOFF.md): btst_r with p = s32(y) outside 0..127 is
in the domain since v0.13 (F5: sz = sv = 1), but DOMAIN_V16 section 3 states
the known-sz rule for 0 <= p <= 127 only and says "btst with p < 0 stays outside
the domain". Such inputs raise Ambiguous and are never emitted.

Exact integers only. Nothing under machine/, decoder/, assembler/ or
research/g21k was read. Readings: oracle/ORACLE.md, "Contract v0.16".
"""
import copy

import v15_exact as v15

v14, v13, v12, v11, v10, v3, v6 = v15.v14, v15.v13, v15.v12, v15.v11, v15.v13.v10, v15.v3, v15.v13.v6
Rejected = v15.Rejected
B, ALL = v15.B, v15.ALL
MUL_ASTAT, SHF, STICKY = v15.MUL_ASTAT, v15.SHF, v15.STICKY
M32, SIGN = v15.M32, v15.SIGN
FLAG_NAMES = v15.FLAG_NAMES
names, mask_of = v15.names, v15.mask_of
s32 = v15.s32
word, machine, INS_FIELDS = v15.word, v15.machine, v15.INS_FIELDS
NUMBER, STATE, UNSUPPORTED = v13.NUMBER, v13.STATE, v13.UNSUPPORTED
BAD_SEQUENCE = v13.BAD_SEQUENCE
SZ_CONDS = ("sz", "not_sz")
CONDS = v13.CONDS + SZ_CONDS                      # always eq ne lt ge le gt sz not_sz
TERMS = v13.TERMS                                 # DO UNTIL: eq ne lt ge le gt only
ADDR, STACK_MAX = v13.ADDR, v13.STACK_MAX
BTST = ("btst_r", "btst_i")
BRANCH_OPS = ("jump", "jump_pc", "call", "call_pc", "rts", "jump_pc6", "call_pc6")
COMPUTE_BRANCHES = ("rts", "jump_pc6", "call_pc6")
s6, s24 = v13.s6, v13.s24


class Ambiguous(v15.Ambiguous):
    """DOMAIN_V16 does not settle the outcome (Q16-1). Never emitted."""


# ---------------------------------------------------------------- S1: mul_ssfr

def ssfr_split(x, y):
    """x, y: 32-bit words. -> (T, F) of the fractional MR value M = 2xy (exact integers)."""
    m = 2 * s32(x) * s32(y)
    return m >> 32, m & 0xFFFFFFFF


def ssfr_region(x, y):
    """The DOMAIN_V2 region of (x, y): 'a', 'b', 'c', 'bc' or 'in'."""
    if x == SIGN and y == SIGN:
        return "a"
    t, f = ssfr_split(x, y)
    tie, small = f == 1 << 31, t in (0, -1) and f != 0
    return "bc" if tie and small else "b" if tie else "c" if small else "in"


def ssfr_round(x, y):
    """R (signed) for every (x, y) outside (a)."""
    t, f = ssfr_split(x, y)
    return t + 1 if f > 1 << 31 or (f == 1 << 31 and t & 1) else t


def mul_ssfr(x, y, st):
    """v0.16 mul_ssfr (v3 signature): -> (R bits, status). (a) unsupported_number."""
    if x == SIGN and y == SIGN:
        raise Rejected("ssfr_a", NUMBER)
    r = ssfr_round(x, y)
    if not -(1 << 31) <= r < 1 << 31:
        raise AssertionError("SSFR result left int32")
    return r & M32, v3.mul_status(st, r < 0)


# ---------------------------------------------------------------- C1: conditions

def cond_true(cond, st, unk):
    """The v0.16 condition: sz / not_sz read sz (unsupported_state if unknown); the rest as DOMAIN_V12 section 1."""
    if cond in SZ_CONDS:
        if unk & B["sz"]:
            raise Rejected("cond_unknown", STATE)
        sz = bool(st & B["sz"])
        return sz if cond == "sz" else not sz
    return v13.cond_true(cond, st, unk)


# ---------------------------------------------------------------- F1: sz after the shifter ops

def btst_position(ins, m):
    return s32(m["r"][ins["ry"]]) if ins["op"] == "btst_r" else v10.data8(ins["imm"])


def shifter_execute(ins, m, st, unk):
    """v14_exact.shifter_execute (v0.15) with F1: sz unknown after every shifter op but btst_r / btst_i."""
    op = ins["op"]
    r = v14.shifter_execute(ins, m, st, unk)
    if r is None:
        return None
    if op == "btst_r" and not 0 <= btst_position(ins, m) <= 127:
        raise Ambiguous("Q16-1: btst_r with p outside 0..127")
    if op in BTST:
        return r
    res, so, uw, su = r
    return res, so & ~B["sz"], uw | B["sz"], su


class _Rules:
    pass


RULES = _Rules()
RULES.shifter_execute = shifter_execute
RULES.multifunction = v15.multifunction
RULES.float_fn = v15.FLOAT_FN
RULES.int_fn = {"mul_ssfr": mul_ssfr}


def execute(ins, m):
    """One v0.16 instruction on an explicit state. A condition sz / not_sz: every check v0.15 makes before the
    condition (MODE1, canonical status, fields, registers), then the condition, then the op as unconditional."""
    if ins["cond"] not in SZ_CONDS:
        return v13.execute(ins, m, RULES)
    v11.check_mode1(m["mode1"])
    st, unk = m["status"], m.get("unknown", 0)
    if not (0 <= st <= ALL and 0 <= unk <= ALL):
        raise ValueError("status/unknown out of range")
    if st & unk:
        raise Rejected("non_canonical", STATE)
    # the checks before the condition: the v0.15 path with a known false condition (eq with az known 0)
    probe = v13.execute(dict(ins, cond="eq"), dict(m, status=st & ~B["az"], unknown=unk & ~B["az"]), RULES)
    if probe["computed"]:
        raise AssertionError("a false condition computed")
    if not cond_true(ins["cond"], st, unk):
        return {"computed": False, "result": {}, "status": st, "unknown": unk, "dm_out": {}, "dag_out": {}}
    return v13.execute(dict(ins, cond="always"), m, RULES)


# ---------------------------------------------------------------- programs: branches with every condition

def branch_fields(ins):
    """DOMAIN_V6 section 3 step 0 (and V4, V5, B1): raise unsupported for a word decode never produces."""
    op, cond, cop, els, delayed = ins["op"], ins["cond"], ins["cop"], ins["else"], ins["delayed"]
    if cond not in CONDS or ins["count"]:
        raise Rejected("field", UNSUPPORTED)
    if op in ("jump", "jump_pc", "call", "call_pc"):
        if ins["imm"] >= ADDR or cop != "nop" or els:
            raise Rejected("field", UNSUPPORTED)
    elif op == "rts":
        if ins["imm"] != 0:
            raise Rejected("field", UNSUPPORTED)
    elif ins["imm"] >= 64:
        raise Rejected("field", UNSUPPORTED)
    if els and (cond == "always" or cop == "nop"):
        raise Rejected("else_form", UNSUPPORTED)
    if not els and cop != "nop" and cond != "always" and (op != "jump_pc6" or delayed):
        raise Rejected("b1", UNSUPPORTED)                  # B1 lifts only nondelayed jump_pc6


def target_of(ins, N):
    op, p = ins["op"], N["pc"]
    if op == "rts":
        return N["pc_stack"][-1] if N["pc_stack"] else None
    if op in ("jump", "call"):
        return ins["imm"]
    if op in ("jump_pc", "call_pc"):
        return p + s24(ins["imm"])
    return p + s6(ins["imm"])


def branch_execute(ins, N, st, unk, exe=None):
    """Every v0.16 branch op (DOMAIN_V6 section 3 order, V7 loop rule, B1, R15-1). Commits into N. -> True if the
    branch set pc / slots itself."""
    op, p = ins["op"], N["pc"]
    branch_fields(ins)
    c = None
    if ins["cop"] != "nop":
        c = v13.cop_fields(ins)
        v13.check_cop_registers(c)
    if N["slots"]:
        raise Rejected("slot", BAD_SEQUENCE)
    if N["loop_stack"]:
        raise Rejected("branch_in_loop", STATE)
    taken = cond_true(ins["cond"], st, unk)
    if c is not None and taken != ins["else"]:
        v13.apply(N, (exe or execute)(c, v13.view(N)))
    if not taken:
        return False
    target = target_of(ins, N)
    if target is None:
        raise Rejected("stack_empty", STATE)
    if not 0 <= target < ADDR:
        raise Rejected("target_range", STATE)
    if op.startswith("call"):
        ret = p + (3 if ins["delayed"] else 1)
        if not 0 <= ret < ADDR:
            raise Rejected("return_range", STATE)
        if len(N["pc_stack"]) >= STACK_MAX:
            raise Rejected("stack_full", STATE)
        N["pc_stack"].append(ret)
    elif op == "rts":
        N["pc_stack"].pop()
    if ins["delayed"]:
        N["slots"], N["target"], N["pc"] = 2, target, p + 1
    else:
        N["pc"] = target
    return True


def sequential_bound(M, ins, st, unk):
    """Ruling R15-5 / O15-2 for every branch op: bad_address before execute() when the next pc would be pc + 1 >= 2^24;
    waived in the last delay slot, at the innermost loop end, and for a nondelayed branch outside a slot with valid
    fields whose condition is known to be true."""
    p = M["pc"]
    if p + 1 < ADDR or M["slots"] == 1:
        return False
    if not M["slots"] and M["loop_stack"] and p == M["loop_stack"][-1]["end"]:
        return False
    if ins["op"] in BRANCH_OPS and not M["slots"] and not ins["delayed"]:
        try:
            branch_fields(ins)
        except Rejected:
            return False                                   # left to the branch's own checks
        try:
            return not cond_true(ins["cond"], st, unk)
        except Rejected:
            return True                                    # O15-2
    return True


class _Hooks:
    pass


HOOKS = _Hooks()
HOOKS.branch_ops = BRANCH_OPS
HOOKS.branch_execute = branch_execute
HOOKS.sequential_bound = sequential_bound


def step(M):
    if any(L["term"] in SZ_CONDS for L in M["loop_stack"]):
        raise Ambiguous("a Loop with term sz / not_sz (never produced, contract_v16.hpp)")
    return v13.step(M, execute, True, HOOKS)


def run(M, stop_pc, max_steps):
    if any(L["term"] in SZ_CONDS for L in M["loop_stack"]):
        raise Ambiguous("a Loop with term sz / not_sz (never produced, contract_v16.hpp)")
    return v13.run(M, stop_pc, max_steps, execute, True, HOOKS)


def copy_machine(M):
    return copy.deepcopy(M)
