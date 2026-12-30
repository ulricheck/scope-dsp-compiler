"""Primary model for contract v0.15 (include/lab/DOMAIN_V15.md, D-046).

The v0.14 model (oracle/v14_exact.py) with one lifted case, H1 (DOMAIN_V15
section 1): a *written* overflowing product under RND32 = 0. The product's
operands are in N0_40 and it would be rejected only by DOMAIN_V12 L8's rule 4
(|RN_32(e)| above the largest finite F40); v0.14 rejects it with
unsupported_number. v0.15:
- the product register gets +-Inf: r = sign | 0x7F800000, x = 0
  (sign = sign(a) XOR sign(b));
- mn = sign, mv = 1, mu = mi = 0, mvs = 1; mos, mus, mis unchanged;
- ops: mul_f32 (ALU flags unchanged, as for every multiply) and the multiplier
  part of mf_mul_add / mf_mul_sub / mf_mul_addsub when its destination is not
  the ALU destination (v11 overlap "none"); the ALU part is v0.14, unaffected
  by the product. An ALU part outside the domain still rejects the
  instruction (unsupported_number).
- RND32 = 1: unchanged (unsupported_number). A discarded product: G3, unchanged.
Programs: ruling R15-5 (step() returns bad_address before execute() when the
next pc would be the sequential pc + 1 >= 2^24; v13_exact.sequential_bound).
Everything else is v0.14 (section 5). Consumers need no change: +-Inf is
outside N0_40, so v11.value40 rejects every later float read; integer reads and
DM stores see the bits.

The multifunction H1 flags are exactly the v0.14 G3 flags (DOMAIN_V14 section
1 vs DOMAIN_V15 section 1: mn = sign, mv = 1, mu = mi = 0, mvs = 1, mus/mis/mos
unchanged), so it runs the G3 path for the ALU part and the flags and adds the
written +-Inf. Exact integers and fractions only. Nothing under machine/ was
read. Readings: oracle/ORACLE.md, "Contract v0.15".
"""
import v14_exact as v14

v13, v12, v11, v3 = v14.v13, v14.v12, v14.v12.v11, v14.v3
Rejected, Ambiguous = v14.Rejected, v14.Ambiguous
B, ALL = v14.B, v14.ALL
MUL_ASTAT, SHF, STICKY = v14.MUL_ASTAT, v14.SHF, v14.STICKY
M32, SIGN = v14.M32, v14.SIGN
CONDS, TERMS, FLAG_NAMES = v14.CONDS, v14.TERMS, v14.FLAG_NAMES
names, mask_of, cond_true = v14.names, v14.mask_of, v14.cond_true
s32 = v14.s32
word, machine, INS_FIELDS = v14.word, v14.machine, v14.INS_FIELDS
INF = 0x7F800000
H1_OPS = ("mul_f32", "mf_mul_add", "mf_mul_sub", "mf_mul_addsub")


def inf(neg):
    """The H1 result register (r, x): +-Inf, x = 0."""
    return ((SIGN if neg else 0) | INF, 0)


def rule4_only(a, b, rnd):
    """The product of a and b would be rejected only by L8's rule 4 under RND32 = 0 (operands in N0_40, nonzero,
    |RN_32(a*b)| above the largest finite F40)."""
    if rnd:
        return False
    try:
        v12.mul_f32(a, b, 0, 0)
    except Rejected as e:
        return e.cls == "overflow"
    return False


def h1_flags(st, neg):
    """mn = sign, mv = 1, mu = mi = 0 (MUL ASTAT), mvs = 1 (a known 1 contribution); mos, mus, mis unchanged."""
    return v3.upd(st, MUL_ASTAT, B["mv"] | (B["mn"] if neg else 0)) | B["mvs"]


def mul_f32(a, b, rnd, st):
    """v13_exact.mul_f32 with H1. -> ((r, x), st_new, unk_w, stk_u)."""
    if rule4_only(a, b, rnd):
        neg = bool((a[0] ^ b[0]) & SIGN)
        return inf(neg), h1_flags(st, neg), 0, 0
    return v13.mul_f32(a, b, rnd, st)


def multifunction(op, xm, ym, xa, ya, rnd, st, unk, overlap):
    """v14_exact.multifunction with H1. -> (parts, st_new, unk_w, stk_u)."""
    if op != "addsub_f32" and overlap == "none" and rule4_only(xm, ym, rnd):
        parts, so, uw, su = v14.multifunction(op, xm, ym, xa, ya, rnd, st, unk, "m=a")   # the G3 path
        if "m" in parts or uw or su:
            raise AssertionError("G3 groups")
        neg = bool((xm[0] ^ ym[0]) & SIGN)
        if so & MUL_ASTAT != (B["mv"] | (B["mn"] if neg else 0)) or not so & B["mvs"]:
            raise AssertionError("H1 flags = G3 flags")
        return dict(parts, m=inf(neg)), so, 0, 0
    return v14.multifunction(op, xm, ym, xa, ya, rnd, st, unk, overlap)


FLOAT_FN = dict(v13.FLOAT_FN)
FLOAT_FN["mul_f32"] = mul_f32


class _Rules:
    pass


RULES = _Rules()
RULES.shifter_execute = v14.shifter_execute
RULES.multifunction = multifunction
RULES.float_fn = FLOAT_FN


def execute(ins, m):
    """One v0.15 instruction on an explicit state (v13_exact.execute with G1-G3 and H1)."""
    return v13.execute(ins, m, RULES)


def step(M):
    """v13_exact.step with this execute (it applies ruling R15-5, the sequential address bound before execute())."""
    return v13.step(M, execute)


def run(M, stop_pc, max_steps):
    return v13.run(M, stop_pc, max_steps, execute)
