"""Primary model for contract v0.14 (include/lab/DOMAIN_V14.md, D-044).

The v0.13 model (oracle/v13_exact.py) with the three flag rules of
DOMAIN_V14 section 1; everything else is v0.13 (section 2: no new op, form or
state):
- G1 (F2): or_ashift_r sv as F1 for every n: sv = 1 iff n > 0 and ashift(x, n)
  overflows (n >= 32: iff x != 0); sv = 0 for n <= 0. x is the shifted register
  (rx), not the register OR'ed in.
- G2 (F2i): ashift_i, or_ashift_i sv as F1 with n = s8(DATA).
- G3 (F10, as amended): a discarded overflowing product (L8) of either sign
  gives mn = the sign of the product, mv = 1, mu = mi = 0, mvs = 1; mus, mis
  unchanged. (v0.13: negative all unknown; positive mvs unknown unless 1.)
The rules are written as v13 functions that the v0.13 `execute` takes as
`rules`; programs run through v13_exact.step/run with this module's execute.

Exact integers only. Nothing under machine/ was read.
Readings: oracle/ORACLE.md, "Contract v0.14".
"""
import v13_exact as v13

v12, v10, v3 = v13.v12, v13.v10, v13.v3
Rejected, Ambiguous = v13.Rejected, v13.Ambiguous
B, ALL = v13.B, v13.ALL
MUL_ASTAT, SHF, STICKY = v13.MUL_ASTAT, v13.SHF, v13.STICKY
M32, SIGN = v13.M32, v13.SIGN
CONDS, TERMS, FLAG_NAMES = v13.CONDS, v13.TERMS, v13.FLAG_NAMES
names, mask_of, cond_true = v13.names, v13.mask_of, v13.cond_true
s32 = v13.s32
word, machine, INS_FIELDS = v13.word, v13.machine, v13.INS_FIELDS
G1_OPS = ("or_ashift_r",)
G2_OPS = ("ashift_i", "or_ashift_i")
G3_OPS = ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub")


# ---------------------------------------------------------------- G1, G2: shifter sv as F1

def sv_f1(x, n):
    """F1 (DOMAIN_V13 section 1) for a signed count n: 1 iff n > 0 and ashift(x, n) overflows."""
    if n <= 0:
        return 0
    if n >= 32:
        return int(x != 0)
    return int(v10.ashift(v10.ashift(x, n), -n) != x)


def sv_v14(op, x, y):
    """sv of a register-form (_r) shifter op: 0, 1 or None (unknown). G1 for or_ashift_r, else v0.13."""
    if op in G1_OPS:
        return sv_f1(x, s32(y))
    return v13.sv_v13(op, x, y)


def shifter_execute(ins, m, st, unk):
    """v13_exact.shifter_execute with G1 and G2. -> None (false condition) or (result, st_new, unk_w, stk_u)."""
    op = ins["op"]
    r = v13.shifter_execute(ins, m, st, unk)
    if r is None:
        return None
    res, so, uw, su = r
    if op in G1_OPS:
        sv = sv_f1(m["r"][ins["rx"]], s32(m["r"][ins["ry"]]))
    elif op in G2_OPS:
        sv = sv_f1(m["r"][ins["rx"]], v10.data8(ins["imm"]))
    else:
        return r
    so = (so & ~B["sv"]) | (B["sv"] if sv else 0)
    return res, so, uw & ~B["sv"], su


# ---------------------------------------------------------------- G3: discarded overflowing product

def multifunction(op, xm, ym, xa, ya, rnd, st, unk, overlap):
    """v13_exact.multifunction with G3. -> (parts, st_new, unk_w, stk_u)."""
    if op == "addsub_f32":
        return v13.multifunction(op, xm, ym, xa, ya, rnd, st, unk, overlap)
    parts, so, uw, su = v12.multifunction(op, xm, ym, xa, ya, rnd, st, overlap)
    if not uw or (uw == B["mn"] and not su):                # no unknown, or the -0 product (F9)
        return v13.multifunction(op, xm, ym, xa, ya, rnd, st, unk, overlap)
    if uw != MUL_ASTAT or su != B["mvs"] | B["mus"] | B["mis"] or "m" in parts:
        raise AssertionError("L8 groups")
    neg = bool((xm[0] ^ ym[0]) & SIGN)
    # G3 (amended): mn = the sign of the product, mv = 1, mu = mi = 0, mvs = 1; mus, mis unchanged
    return parts, v3.upd(so, MUL_ASTAT, B["mv"] | (B["mn"] if neg else 0)) | B["mvs"], 0, 0


class _Rules:
    pass


RULES = _Rules()
RULES.shifter_execute = shifter_execute
RULES.multifunction = multifunction


def execute(ins, m):
    """One v0.14 instruction on an explicit state (v13_exact.execute with G1-G3)."""
    return v13.execute(ins, m, RULES)


def step(M):
    return v13.step(M, execute)


def run(M, stop_pc, max_steps):
    return v13.run(M, stop_pc, max_steps, execute)
