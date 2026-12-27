"""Second, independent exact method for contract v0.3.1 (tests only).

Floats: integer significand/exponent arithmetic with explicit bit shifting
(no fractions.Fraction). Status: sets of flag names, mapped to the 19-bit
mask only at the end. SSFR: the v0.2 80-bit MR emulation. Kernels are
re-written from V3-KERNELS.md on top of these ops.
"""
from common_v2 import mr_emulate, s32

ORDER = "az av an ac as ai af mn mv mu mi aus avs aos ais mos mvs mus mis".split()
ALU = {"az", "av", "an", "ac", "as", "ai", "af"}
MUL = {"mn", "mv", "mu", "mi"}


class Reject(Exception):
    def __init__(self, cls, error="unsupported_number"):
        super().__init__(cls)
        self.cls, self.error = cls, error


def to_mask(flags):
    return sum(1 << ORDER.index(f) for f in flags)


def from_mask(m):
    return {f for i, f in enumerate(ORDER) if m >> i & 1}


def unpack(bits):
    """-> (sign, sig, exp) with value (-1)^sign * sig * 2^exp; sig = 0 for +0."""
    if bits == 0:
        return 0, 0, 0
    e = (bits >> 23) & 0xFF
    if e in (0, 0xFF):
        raise Reject("operand")
    return bits >> 31, (bits & 0x7FFFFF) + 0x800000, e - 150


def pack_rounded(sign, V, ex):
    """Round (-1)^sign * V * 2^ex (V > 0 integer) to binary32 with integer shifts."""
    L = V.bit_length()
    lead = L - 1 + ex                      # exponent of the leading bit
    if lead < -126:
        raise Reject("tiny")
    if lead > 127:
        raise Reject("overflow")           # even the truncated value is >= 2^128
    if L > 24:
        sh = L - 24
        q, rem, half = V >> sh, V & ((1 << sh) - 1), 1 << (sh - 1)
        if rem > half or (rem == half and q & 1):      # ties to even (v0.3.1)
            q += 1
        ex += sh
        if q == 1 << 24:
            q, ex = q >> 1, ex + 1
    else:
        q, ex = V << (24 - L), ex - (24 - L)
    biased = ex + 23 + 127
    if biased > 254:
        raise Reject("overflow")
    return (sign << 31) | (biased << 23) | (q - 0x800000)


def mul_f32(x, y):
    s1, m1, e1 = unpack(x)
    s2, m2, e2 = unpack(y)
    if m1 == 0 or m2 == 0:                 # v0.3.1: +0 times (+0 or positive) -> +0
        other_sign = s2 if m1 == 0 else s1
        if other_sign:
            raise Reject("neg_zero")
        return 0
    return pack_rounded(s1 ^ s2, m1 * m2, e1 + e2)


def add_f32(x, y):
    a, b = unpack(x), unpack(y)
    terms = [t for t in (a, b) if t[1]]
    if not terms:
        raise Reject("zero")
    lo = min(t[2] for t in terms)
    A = sum((-1 if s else 1) * (m << (e - lo)) for s, m, e in terms)
    if A == 0:
        raise Reject("zero")
    return pack_rounded(1 if A < 0 else 0, abs(A), lo)


def sub_f32(x, y):
    unpack(y)                              # operand check before negation (-0 stays invalid)
    return add_f32(x, (y ^ 0x80000000) if y else 0)     # x - (+0) = x + (+0)


def order_key(bits):
    unpack(bits)
    return -(bits & 0x7FFFFFFF) if bits >> 31 else bits


def set_alu(flags, new):
    return (flags - ALU) | new


def set_mul(flags, new):
    return (flags - MUL) | new


def op(name, x, y, flags):
    """-> (result or None, flags). Raises Reject."""
    if name == "mul_f32":
        r = mul_f32(x, y)
        return r, set_mul(flags, {"mn"} if r >> 31 else set())
    if name in ("add_f32", "sub_f32"):
        r = add_f32(x, y) if name == "add_f32" else sub_f32(x, y)
        return r, set_alu(flags, {"af"} | ({"an"} if r >> 31 else set()))
    if name == "pass_f32":
        unpack(x)
        return x, set_alu(flags, {"af"} | ({"az"} if x == 0 else set()) | ({"an"} if x >> 31 else set()))
    if name == "comp_f32":
        kx, ky = order_key(x), order_key(y)
        return None, set_alu(flags, {"af"} | ({"az"} if kx == ky else set()) | ({"an"} if kx < ky else set()))
    if name == "add_i32":
        r = (x + y) & 0xFFFFFFFF
        av = ((x ^ r) & (y ^ r)) >> 31 & 1
        ac = ((x & y) | ((x | y) & ~r)) >> 31 & 1
        new = ({"az"} if r == 0 else set()) | ({"an"} if r & 0x80000000 else set()) \
            | ({"av"} if av else set()) | ({"ac"} if ac else set())
        out = set_alu(flags, new)
        return r, out | ({"aos"} if av else set())
    if name == "mul_ssfr":
        res = mr_emulate(s32(x), s32(y))
        if res[0] == "reject":
            raise Reject("ssfr_" + res[1])
        return res[1], set_mul(flags, {"mn"} if res[2] else set())
    raise ValueError(name)


ONE, HALF = 0x3F800000, 0x3F000000


def kernel(name, i, flags):
    """-> (out, new_state or None, flags); i: slot -> int bits."""
    def f(o, a, b=None):
        nonlocal flags
        r, flags = op(o, a, b, flags)
        return r

    if name in ("gain_f32",):
        return f("mul_f32", i["a"], i["b"]), None, flags
    if name == "attenuverter":
        return f("mul_f32", i["in"], i["att"]), None, flags
    if name == "gain_q31":
        return f("mul_ssfr", i["in"], i["vol"]), None, flags
    if name == "mixer2":
        s = f("add_f32", i["a"], i["b"])
        return f("mul_f32", s, i["level"]), None, flags
    if name == "muladd":
        p = f("mul_f32", i["a"], i["b"])
        return f("add_f32", p, i["c"]), None, flags
    if name == "onepole":
        d = f("sub_f32", i["x"], i["y1"])
        t = f("mul_f32", i["k"], d)
        y = f("add_f32", i["y1"], t)
        return y, y, flags
    if name == "phase_acc":
        s = f("add_f32", i["phase"], i["dp"])
        t = f("sub_f32", s, ONE)
        f("comp_f32", s, ONE)
        if "az" in flags and "an" in flags:
            raise Reject("cond", "unsupported_state")
        v = f("pass_f32", s) if "an" in flags else t
        return v, v, flags
    if name == "phase_u32":
        v = f("add_i32", i["dp"], i["phase"])
        return v, v, flags
    if name in ("graph_att_mix", "graph_att_mix_const"):
        p1 = f("mul_f32", i["in1"], i["att1"])
        p2 = f("mul_f32", i["in2"], i["att2"])
        s = f("add_f32", p1, p2)
        return f("mul_f32", s, i["level"] if name == "graph_att_mix" else HALF), None, flags
    if name == "graph_fb_comb":
        p = f("mul_f32", i["z"], i["g"])
        y = f("add_f32", i["x"], p)
        return y, y, flags
    raise ValueError(name)
