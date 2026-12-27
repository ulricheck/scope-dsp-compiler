"""Exact primary model for contract v0.3.1 (include/lab/DOMAIN_V3.md, D-021).

All float arithmetic is fractions.Fraction; rounding to binary32 is done on the
exact rational value. The second, differently written method (integer
significand/exponent arithmetic, flag-name sets) is tests/v3_second.py.
Kernel dataflow: integration/kernels/V3-KERNELS.md.
"""
import math
from fractions import Fraction

import ssfr_exact as sx

UNSUPPORTED = "unsupported_number"
UNSUPPORTED_STATE = "unsupported_state"
MIN_NORMAL = Fraction(1, 1 << 126)
MAX_F32 = Fraction((1 << 24) - 1) * (Fraction(2) ** 104)
ONE = 0x3F800000
HALF_F32 = 0x3F000000

# Status mask, DOMAIN_V3 "Text encodings": bit 0 upward.
FLAGS = ("az", "av", "an", "ac", "as", "ai", "af", "mn", "mv", "mu", "mi",
         "aus", "avs", "aos", "ais", "mos", "mvs", "mus", "mis")
B = {n: 1 << i for i, n in enumerate(FLAGS)}
ALL = (1 << len(FLAGS)) - 1                      # 0x7ffff
ALU_ASTAT = B["az"] | B["av"] | B["an"] | B["ac"] | B["as"] | B["ai"] | B["af"]
MUL_ASTAT = B["mn"] | B["mv"] | B["mu"] | B["mi"]


class Rejected(ValueError):
    def __init__(self, cls, error=UNSUPPORTED):
        super().__init__(f"{error} ({cls})")
        self.error = error
        self.cls = cls


def fmt_hex(bits):
    if not (0 <= bits <= 0xFFFFFFFF):
        raise ValueError("not a 32-bit word")
    return f"{bits:08x}"


def parse_hex(s):
    if not (isinstance(s, str) and len(s) == 8 and all(c in "0123456789abcdef" for c in s)):
        raise ValueError(f"bad hex word {s!r}")
    return int(s, 16)


def fmt_status(st):
    if not (0 <= st <= ALL):
        raise ValueError("status out of range")
    return f"{st:05x}"


def parse_status(s):
    if not (isinstance(s, str) and len(s) == 5 and all(c in "0123456789abcdef" for c in s)):
        raise ValueError(f"bad status {s!r}")
    v = int(s, 16)
    if v > ALL:
        raise ValueError("status has bits above 18")
    return v


# ---------------------------------------------------------------- binary32

def value_n0(bits):
    """Exact value of an N0 operand (normal finite or +0); Rejected otherwise."""
    s, e, m = bits >> 31, (bits >> 23) & 0xFF, bits & 0x7FFFFF
    if bits == 0:
        return Fraction(0)
    if e == 0 or e == 0xFF:              # -0, subnormal, inf, NaN
        raise Rejected("operand")
    v = Fraction((1 << 23) | m) * Fraction(2) ** (e - 150)
    return -v if s else v


def rn(e):
    """Round exact e to binary32 per DOMAIN_V3 v0.3.1; return bits or raise Rejected.

    Class precedence: zero, tiny, overflow (even the lower neighbour exceeds
    MAX), overflow (the rounded value exceeds MAX). An exact halfway e rounds
    to the neighbour with LSB 0 (UM p.2-8); MAX + 2^103 therefore rounds to
    2^128 and is overflow.
    """
    if e == 0:
        raise Rejected("zero")
    a = abs(e)
    if a < MIN_NORMAL:
        raise Rejected("tiny")
    E = a.numerator.bit_length() - a.denominator.bit_length()
    while Fraction(2) ** E > a:
        E -= 1
    while Fraction(2) ** (E + 1) <= a:
        E += 1
    q = a / Fraction(2) ** (E - 23)      # in [2^23, 2^24)
    n = math.floor(q)
    rem = q - n
    if n * Fraction(2) ** (E - 23) > MAX_F32:
        raise Rejected("overflow")
    if rem > Fraction(1, 2) or (rem == Fraction(1, 2) and n % 2 == 1):
        n += 1
    if n == 1 << 24:
        n, E = 1 << 23, E + 1
    if E > 127:
        raise Rejected("overflow")
    return (0x80000000 if e < 0 else 0) | ((E + 127) << 23) | (n - (1 << 23))


def is_tie(e):
    """True iff nonzero exact e lies exactly halfway between two adjacent binary32
    values (unbounded exponent). Used by the generators and tests to count ties."""
    a = abs(e)
    if a == 0:
        return False
    E = a.numerator.bit_length() - a.denominator.bit_length()
    while Fraction(2) ** E > a:
        E -= 1
    while Fraction(2) ** (E + 1) <= a:
        E += 1
    q = a / Fraction(2) ** (E - 23)
    return q - math.floor(q) == Fraction(1, 2)


def f32_value(bits):
    """Exact value of any finite normal or zero bits (helper for generators)."""
    if bits & 0x7FFFFFFF == 0:
        return Fraction(0)
    return value_n0(bits)


def floor_f32(v):
    """Largest binary32 normal <= v for v >= 2^-126 (input construction only)."""
    E = v.numerator.bit_length() - v.denominator.bit_length()
    while Fraction(2) ** E > v:
        E -= 1
    while Fraction(2) ** (E + 1) <= v:
        E += 1
    n = math.floor(v / Fraction(2) ** (E - 23))
    return ((E + 127) << 23) | (n - (1 << 23))


# ---------------------------------------------------------------- status

def upd(st, clear, setm):
    return (st & ~clear) | setm


def alu_float(st, neg):
    """add/sub: az=0, an=sign, av=ac=as=ai=0, af=1; MUL and STKY unchanged."""
    return upd(st, ALU_ASTAT, B["af"] | (B["an"] if neg else 0))


def mul_status(st, neg):
    """mul_f32 / mul_ssfr: mn=sign, mv=mu=mi=0; ALU and STKY unchanged."""
    return upd(st, MUL_ASTAT, B["mn"] if neg else 0)


# ---------------------------------------------------------------- ops
# Each op: (x, y, st) -> (result bits or None, new status); raises Rejected.

def mul_f32(x, y, st):
    vx, vy = value_n0(x), value_n0(y)
    if vx == 0 or vy == 0:
        # v0.3.1 zero product: +0 if the other operand is +0 or positive,
        # rejected (IEEE -0, MN not stated) if it is negative.
        if vx < 0 or vy < 0:
            raise Rejected("neg_zero")
        return 0, mul_status(st, 0)                 # mn = mv = mu = mi = 0
    r = rn(vx * vy)
    return r, mul_status(st, r >> 31)


def add_f32(x, y, st):
    r = rn(value_n0(x) + value_n0(y))
    return r, alu_float(st, r >> 31)


def sub_f32(x, y, st):
    r = rn(value_n0(x) - value_n0(y))
    return r, alu_float(st, r >> 31)


def pass_f32(x, st):
    v = value_n0(x)
    s = upd(st, ALU_ASTAT, B["af"] | (B["az"] if v == 0 else 0) | (B["an"] if v < 0 else 0))
    return x, s


def comp_f32(x, y, st):
    vx, vy = value_n0(x), value_n0(y)
    return None, upd(st, ALU_ASTAT, B["af"] | (B["az"] if vx == vy else 0) | (B["an"] if vx < vy else 0))


def add_i32(x, y, st):
    sxv, syv = sx.to_signed(x), sx.to_signed(y)
    r = (x + y) & 0xFFFFFFFF
    ov = not (sx.INT_MIN <= sxv + syv <= sx.INT_MAX)
    carry = x + y >= 1 << 32
    setm = (B["az"] if r == 0 else 0) | (B["an"] if r >> 31 else 0) | (B["av"] if ov else 0) \
        | (B["ac"] if carry else 0) | (B["aos"] if ov else 0)
    return r, upd(st, ALU_ASTAT, setm)


def mul_ssfr(x, y, st):
    xs, ys = sx.to_signed(x), sx.to_signed(y)
    cls = sx.classify(xs, ys)
    if cls is not None:
        raise Rejected("ssfr_" + cls)
    r, _ = sx.ssfr(xs, ys)
    return r & 0xFFFFFFFF, mul_status(st, r < 0)


OPS = {
    "mul_f32": mul_f32, "add_f32": add_f32, "sub_f32": sub_f32,
    "pass_f32": lambda x, y, st: pass_f32(x, st), "comp_f32": comp_f32,
    "add_i32": add_i32, "mul_ssfr": mul_ssfr,
}


# ---------------------------------------------------------------- kernels
# name -> (slots in listing order, state slot name or None, function)
# function(inputs: dict slot->bits, st) -> (out, new_state or None, st)

def _cond_lt(st):
    if st & B["az"] and st & B["an"]:
        raise Rejected("cond_az_an", UNSUPPORTED_STATE)
    return bool(st & B["an"])


def k_gain_f32(i, st):
    o, st = mul_f32(i["a"], i["b"], st)
    return o, None, st


def k_attenuverter(i, st):
    o, st = mul_f32(i["in"], i["att"], st)
    return o, None, st


def k_gain_q31(i, st):
    o, st = mul_ssfr(i["in"], i["vol"], st)
    return o, None, st


def k_mixer2(i, st):
    s, st = add_f32(i["a"], i["b"], st)
    o, st = mul_f32(s, i["level"], st)
    return o, None, st


def k_muladd(i, st):
    p, st = mul_f32(i["a"], i["b"], st)
    o, st = add_f32(p, i["c"], st)
    return o, None, st


def k_onepole(i, st):
    d, st = sub_f32(i["x"], i["y1"], st)
    t, st = mul_f32(i["k"], d, st)
    y, st = add_f32(i["y1"], t, st)
    return y, y, st


def k_phase_acc(i, st):
    s, st = add_f32(i["phase"], i["dp"], st)
    one = ONE                                      # load_imm, status unchanged
    t, st = sub_f32(s, one, st)
    _, st = comp_f32(s, one, st)
    if _cond_lt(st):                               # IF LT F1 = PASS F2
        v, st = pass_f32(s, st)
    else:
        v = t
    return v, v, st


def k_phase_u32(i, st):
    v, st = add_i32(i["dp"], i["phase"], st)
    return v, v, st


def _att_mix(i, level, st):
    p1, st = mul_f32(i["in1"], i["att1"], st)
    p2, st = mul_f32(i["in2"], i["att2"], st)
    s, st = add_f32(p1, p2, st)
    o, st = mul_f32(s, level, st)
    return o, None, st


def k_graph_att_mix(i, st):
    return _att_mix(i, i["level"], st)


def k_graph_att_mix_const(i, st):
    return _att_mix(i, HALF_F32, st)


def k_graph_fb_comb(i, st):
    p, st = mul_f32(i["z"], i["g"], st)
    y, st = add_f32(i["x"], p, st)
    return y, y, st


KERNELS = {
    "gain_f32": (("a", "b"), None, k_gain_f32),
    "attenuverter": (("in", "att"), None, k_attenuverter),
    "gain_q31": (("in", "vol"), None, k_gain_q31),
    "mixer2": (("a", "b", "level"), None, k_mixer2),
    "muladd": (("a", "b", "c"), None, k_muladd),
    "onepole": (("x", "k", "y1"), "y1", k_onepole),
    "phase_acc": (("dp", "phase"), "phase", k_phase_acc),
    "phase_u32": (("dp", "phase"), "phase", k_phase_u32),
    "graph_att_mix": (("in1", "att1", "in2", "att2", "level"), None, k_graph_att_mix),
    "graph_att_mix_const": (("in1", "att1", "in2", "att2"), None, k_graph_att_mix_const),
    "graph_fb_comb": (("x", "g", "z"), "z", k_graph_fb_comb),
}


def run_kernel(name, inputs):
    """Return dict(out, state, st0, st1) or raise Rejected (for either start status).

    The domain decision does not depend on the initial status (no condition
    reads a flag that the kernel has not written before), so a rejection for
    one start status is a rejection for both; this is asserted.
    """
    slots, state, fn = KERNELS[name]
    if tuple(inputs) != slots:
        raise ValueError(f"{name}: slots {tuple(inputs)} != {slots}")
    res = []
    errs = []
    for st0 in (0, ALL):
        try:
            res.append(fn(inputs, st0))
        except Rejected as e:
            errs.append(e)
    if errs:
        if len(errs) != 2 or errs[0].error != errs[1].error:
            raise AssertionError(f"{name}: domain depends on initial status")
        raise errs[0]
    (o0, s0, st_a), (o1, s1, st_b) = res
    if (o0, s0) != (o1, s1):
        raise AssertionError(f"{name}: data depends on initial status")
    return {"out": o0, "state": s0 if state else None, "st0": st_a, "st1": st_b}
