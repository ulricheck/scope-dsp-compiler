"""Primary model for contract v0.8 (include/lab/DOMAIN_V8.md, D-027).

Builds on v3_exact (Fraction values, status masks) and v6_exact (the
condition rules). It adds:
- the 22 v0.8 Type 2 ALU ops (fixed-point add/subtract with carry, COMP,
  PASS, logic, MIN/MAX/CLIP; float ABS/NEG/MIN/MAX; FIX, TRUNC and FLOAT with
  and without scale), each `(operands..., st) -> (result or None, st)`;
- `execute`: one v0.8 compute in the DOMAIN_V8 section 5 order (field checks,
  bad_register, condition with its unsupported_state cases, domain);
- the 4 V8 kernels, written from the *dataflow* of
  integration/kernels/V8-KERNELS.md. The second method (tests/v8_second.py)
  instead parses and interprets the listings with integer arithmetic.

All conversions are exact: the value v = x * 2^s is a Fraction, FIX rounds it
to the nearest integer with ties to even, TRUNC toward zero, FLOAT toward zero
to binary32 (DOMAIN_V8 section 4).
"""
import math
from fractions import Fraction

import v3_exact as v3
import v4_exact as v4
import v6_exact as v6

Rejected = v3.Rejected
B, ALL, ALU_ASTAT = v3.B, v3.ALL, v3.ALU_ASTAT
UNSUPPORTED = "unsupported"
BAD_REGISTER = "bad_register"
M32 = 0xFFFFFFFF
SIGN = 0x80000000
INT_MIN, INT_MAX = -(1 << 31), (1 << 31) - 1
TWO31 = Fraction(1 << 31)
TWO128 = Fraction(2) ** 128
MIN_NORMAL = v3.MIN_NORMAL                       # 2^-126
SCALE_MIN, SCALE_MAX = -128, 127                 # DOMAIN_V8 section 4 (lab bound)
HALF = Fraction(1, 2)


def s32(x):
    return x - (1 << 32) if x & SIGN else x


# ---------------------------------------------------------------- status

def fixed_status(st, r, av=0, ac=0):
    """DOMAIN_V8 section 2: az, an from r; av, ac as given; as = ai = af = 0;
    aos |= av; MUL and the other STKY bits unchanged."""
    setm = (B["az"] if r == 0 else 0) | (B["an"] if r & SIGN else 0) | (B["av"] if av else 0) \
        | (B["ac"] if ac else 0)
    st = v3.upd(st, ALU_ASTAT, setm)
    return st | (B["aos"] if av else 0)


def float_status(st, r, sign_in=0):
    """Float ALU ops and conversions (DOMAIN_V8 sections 3, 4): af = 1,
    av = ac = ai = 0, az/an from the result bits r (a float pattern or an
    int32), as = sign_in (ABS only); STKY unchanged."""
    setm = B["af"] | (B["az"] if r == 0 else 0) | (B["an"] if r & SIGN else 0) | (B["as"] if sign_in else 0)
    return v3.upd(st, ALU_ASTAT, setm)


def carry_in(st):
    return 1 if st & B["ac"] else 0


# ---------------------------------------------------------------- fixed-point

def _adder(x, y, cin, st, sub):
    """x + y + cin, or x + NOT y + cin for the subtract forms (the HV-sub
    reading). The flags come from the 32-bit adder."""
    yy = (~y & M32) if sub else y
    total = x + yy + cin
    r = total & M32
    exact = s32(x) + (-s32(y) - 1 if sub else s32(y)) + cin
    av = not INT_MIN <= exact <= INT_MAX
    ac = total >> 32
    return r, fixed_status(st, r, av, ac)


def sub_i32(x, y, st):
    return _adder(x, y, 1, st, True)


def add_ci_i32(x, y, st):
    c = carry_in(st)
    return _adder(x, y, c, st, False)


def sub_ci_i32(x, y, st):
    c = carry_in(st)
    return _adder(x, y, c, st, True)


def comp_i32(x, y, st):
    setm = (B["az"] if x == y else 0) | (B["an"] if s32(x) < s32(y) else 0)
    return None, v3.upd(st, ALU_ASTAT, setm)


def _plain(r, st):
    r &= M32
    return r, fixed_status(st, r)


def pass_i32(x, st):
    return _plain(x, st)


def and_i32(x, y, st):
    return _plain(x & y, st)


def or_i32(x, y, st):
    return _plain(x | y, st)


def xor_i32(x, y, st):
    return _plain(x ^ y, st)


def not_i32(x, st):
    return _plain(~x, st)


def min_i32(x, y, st):
    return _plain(x if s32(x) <= s32(y) else y, st)


def max_i32(x, y, st):
    return _plain(x if s32(x) >= s32(y) else y, st)


def clip_i32(x, y, st):
    if x == SIGN or y == SIGN:
        raise Rejected("clip_int_min")
    a, b = s32(x), s32(y)
    if abs(a) < abs(b):
        r = a
    elif a > 0:
        r = abs(b)
    elif a < 0:
        r = -abs(b)
    else:
        r = 0                                    # then b = 0 as well (TR p. B-25)
    return _plain(r, st)


# ---------------------------------------------------------------- float ALU

def abs_f32(x, st):
    v = v3.value_n0(x)
    r = x & ~SIGN & M32
    return r, float_status(st, r, v < 0)


def neg_f32(x, st):
    if v3.value_n0(x) == 0:
        raise Rejected("neg_zero")               # the result would be -0
    r = x ^ SIGN
    return r, float_status(st, r)


def min_f32(x, y, st):
    r = x if v3.value_n0(x) <= v3.value_n0(y) else y
    return r, float_status(st, r)


def max_f32(x, y, st):
    r = x if v3.value_n0(x) >= v3.value_n0(y) else y
    return r, float_status(st, r)


# ---------------------------------------------------------------- conversions

def scale(y):
    s = s32(y)
    if not SCALE_MIN <= s <= SCALE_MAX:
        raise Rejected("scale")
    return s


def rne_int(v):
    n = math.floor(v)
    rem = v - n
    if rem > HALF or (rem == HALF and n % 2 == 1):
        n += 1
    return n


def rz_int(v):
    return math.trunc(v)


def _to_fixed(x, s, st, rounder):
    v = v3.value_n0(x) * Fraction(2) ** s
    if v != 0 and not MIN_NORMAL <= abs(v) < TWO31:
        raise Rejected("fix_range")
    if rounder is rz_int and -1 < v < 0:
        raise Rejected("trunc_neg")              # DOMAIN_V8 section 4 amendment (HV-truncneg)
    r = rounder(v) & M32
    return r, float_status(st, r)


def fix_f32(x, st):
    return _to_fixed(x, 0, st, rne_int)


def trunc_f32(x, st):
    return _to_fixed(x, 0, st, rz_int)


def fix_by_f32(x, y, st):
    return _to_fixed(x, scale(y), st, rne_int)


def trunc_by_f32(x, y, st):
    return _to_fixed(x, scale(y), st, rz_int)


def exponent(a):
    """floor(log2 a) for a Fraction a > 0, exactly."""
    e = a.numerator.bit_length() - a.denominator.bit_length()
    while Fraction(2) ** e > a:
        e -= 1
    while Fraction(2) ** (e + 1) <= a:
        e += 1
    return e


def rz32(v):
    """v (2^-126 <= |v| < 2^128) rounded toward zero to binary32 bits."""
    a = abs(v)
    e = exponent(a)
    n = math.floor(a / Fraction(2) ** (e - 23))  # in [2^23, 2^24)
    return (SIGN if v < 0 else 0) | ((e + 127) << 23) | (n - (1 << 23))


def _to_float(x, s, st):
    if x == 0:
        return 0, float_status(st, 0)
    v = Fraction(s32(x)) * Fraction(2) ** s
    if not MIN_NORMAL <= abs(v) < TWO128:
        raise Rejected("float_range")
    r = rz32(v)
    return r, float_status(st, r)


def float_i32(x, st):
    return _to_float(x, 0, st)


def float_by_i32(x, y, st):
    return _to_float(x, scale(y), st)


# ---------------------------------------------------------------- one compute

TWO_OP, ONE_OP, CMP_OP = ("rn", "rx", "ry"), ("rn", "rx"), ("rx", "ry")
FIELDS = ("rn", "rx", "ry")
# op -> (fields used, function); the function takes the values of the used
# source fields (rx, then ry) and the status.
OPS = {
    "sub_i32": (TWO_OP, sub_i32), "add_ci_i32": (TWO_OP, add_ci_i32), "sub_ci_i32": (TWO_OP, sub_ci_i32),
    "comp_i32": (CMP_OP, comp_i32), "pass_i32": (ONE_OP, pass_i32),
    "and_i32": (TWO_OP, and_i32), "or_i32": (TWO_OP, or_i32), "xor_i32": (TWO_OP, xor_i32),
    "not_i32": (ONE_OP, not_i32), "min_i32": (TWO_OP, min_i32), "max_i32": (TWO_OP, max_i32),
    "clip_i32": (TWO_OP, clip_i32),
    "abs_f32": (ONE_OP, abs_f32), "neg_f32": (ONE_OP, neg_f32),
    "min_f32": (TWO_OP, min_f32), "max_f32": (TWO_OP, max_f32),
    "fix_f32": (ONE_OP, fix_f32), "trunc_f32": (ONE_OP, trunc_f32),
    "fix_by_f32": (TWO_OP, fix_by_f32), "trunc_by_f32": (TWO_OP, trunc_by_f32),
    "float_i32": (ONE_OP, float_i32), "float_by_i32": (TWO_OP, float_by_i32),
}
OP_NAMES = tuple(OPS)
CARRY_OPS = ("add_ci_i32", "sub_ci_i32")
ADDER_OPS = ("sub_i32", "add_ci_i32", "sub_ci_i32")


def sources(op):
    return tuple(f for f in OPS[op][0] if f != "rn")


def execute(ins, regs, st):
    """ins: {op, cond, rn, rx, ry}; regs: index -> bits (every register the
    op reads); st: status mask before. -> {computed, result, status} or
    raise Rejected. result is {"R<rn>": bits}, or {} for comp_i32 and when
    the condition is false."""
    used, fn = OPS[ins["op"]]
    # 1. field checks: a field the op does not use must be 0
    for f in FIELDS:
        if f not in used and ins[f] != 0:
            raise Rejected("field", UNSUPPORTED)
    # 2. every used register field names R0-R15
    if any(ins[f] > 15 for f in used):
        raise Rejected("register", BAD_REGISTER)
    # 4./5. the condition on the status before (unsupported_state cases first)
    if not v6.cond_true(ins["cond"], st):
        return {"computed": False, "result": {}, "status": st}
    # 6. the numeric domain
    r, so = fn(*[regs[ins[f]] for f in used if f != "rn"], st)
    return {"computed": True, "result": {} if r is None else {f"R{ins['rn']}": r}, "status": so}


# ---------------------------------------------------------------- kernels
# (inputs slot -> bits, st) -> (out, state, steps, st, info, max_depth, max_loops)

_op = v4._op
NEG31 = 0xFFFFFFE1                                # R2 = -31 (cvt_gain)


def k_cvt_gain(i, st):
    v, st = _op("v", float_by_i32, i["x"], NEG31, st)       # v = RZ32(sx * 2^-31)
    p, st = _op("p", v3.mul_f32, v, i["g"], st)             # p = v (x) g
    out, st = _op("out", fix_by_f32, p, 31, st)             # out = RNE(p * 2^31)
    return {"out": out}, {}, 11, st, {}, 0, 0


def k_clamp_i(i, st):
    t, st = _op("max", max_i32, i["x"], i["lo"], st)
    t, st = _op("t", min_i32, t, i["hi"], st)               # t = min(max(sx, lo), hi)
    a, st = _op("and", and_i32, t, i["k"], st)
    b, st = _op("xor", xor_i32, t, i["k"], st)
    b, st = _op("not", not_i32, b, st)
    q, st = _op("q", or_i32, a, b, st)                      # q = (t & k) | ~(t ^ k)
    c, st = _op("c", clip_i32, t, i["k"], st)               # c = CLIP t BY k
    return {"q": q, "c": c}, {}, 16, st, {}, 0, 0


def k_carry64(i, st):
    lo, st = _op("lo", v3.add_i32, i["lo"], i["a"], st)
    hi, st = _op("hi", add_ci_i32, i["hi"], i["b"], st)     # (hi:lo) += (b:a)
    old_lo, st = _op("old_lo", sub_i32, lo, i["a"], st)     # AC = no borrow
    d, st = _op("d", sub_ci_i32, hi, i["b"], st)            # d = old hi
    if (old_lo, d) != (i["lo"], i["hi"]):
        raise AssertionError("carry64: the inverse does not give the old words")
    return {"d": d}, {"lo": lo, "hi": hi}, 14, st, {}, 0, 0


def k_rect_lim(i, st):
    m, st = _op("abs", abs_f32, i["x"], st)
    m, st = _op("m", min_f32, m, i["lim"], st)              # m = min(|x|, lim)
    y, st = _op("neg", neg_f32, m, st)
    y, st = _op("y", max_f32, y, i["x"], st)                # y = max(-m, x)
    _, st = _op("comp", v3.comp_f32, i["x"], i["lim"], st)
    taken = v6.cond_true("gt", st)
    if taken:                                               # IF GT F3 = PASS F2
        y, st = _op("pass", v3.pass_f32, m, st)
    q, st = _op("q", trunc_by_f32, y, i["s"], st)           # q = RZI(y * 2^s)
    f, st = _op("f", float_i32, q, st)                      # f = RZ32(q)
    return {"y": y, "q": q, "f": f}, {}, 17, st, {"taken": taken}, 0, 0


KERNELS = {
    "cvt_gain": (("x", "g"), ("out",), (), k_cvt_gain),
    "clamp_i": (("x", "lo", "hi", "k"), ("q", "c"), (), k_clamp_i),
    "carry64": (("a", "b", "lo", "hi"), ("d",), ("lo", "hi"), k_carry64),
    "rect_lim": (("x", "lim", "s"), ("y", "q", "f"), (), k_rect_lim),
}


def run_kernel(name, inputs):
    """-> dict(out, state, steps, st0, st1, info, max_depth, max_loops) or
    raise Rejected. Both start statuses; the domain, data, steps and depths
    must not depend on them."""
    slots, outs, states, fn = KERNELS[name]
    if tuple(inputs) != slots:
        raise ValueError(f"{name}: slots {tuple(inputs)} != {slots}")
    res, errs = [], []
    for st0 in (0, ALL):
        try:
            res.append(fn(inputs, st0))
        except Rejected as e:
            errs.append(e)
    if errs:
        if len(errs) != 2 or (errs[0].error, errs[0].cls) != (errs[1].error, errs[1].cls):
            raise AssertionError(f"{name}: domain depends on the initial status")
        raise errs[0]
    (o0, s0, n0, st_a, i0, d0, l0), (o1, s1, n1, st_b, i1, d1, l1) = res
    if (o0, s0, n0, i0, d0, l0) != (o1, s1, n1, i1, d1, l1):
        raise AssertionError(f"{name}: data depends on the initial status")
    if tuple(o0) != outs or tuple(s0) != states:
        raise AssertionError(f"{name}: slot layout")
    return {"out": o0, "state": s0, "steps": n0, "st0": st_a, "st1": st_b, "info": i0,
            "max_depth": d0, "max_loops": l0}
