"""Exact binary32 decoding/encoding and the lab restricted gain domain.

Pure integer and fractions.Fraction arithmetic. No host floating point is used
as a source of truth. Contract: SPEC.md G1 "Restricted domain".
"""
from fractions import Fraction

MASK32 = 0xFFFFFFFF
BIAS = 127
EMIN = -126          # smallest normal unbiased exponent
EMAX = 127           # largest normal unbiased exponent
MANT_BITS = 23
MIN_NORMAL = Fraction(1, 2 ** 126)
MAX_NORMAL = Fraction((2 ** 24 - 1) * 2 ** 104)   # (2 - 2^-23) * 2^127
UNSUPPORTED = "unsupported_number"


class Unsupported(ValueError):
    """Raised for any value or product outside the restricted domain.

    `cls` names the excluded class (documentation only; the wire error string
    is always unsupported_number)."""

    def __init__(self, cls, detail=""):
        super().__init__(f"{UNSUPPORTED}: {cls} {detail}".rstrip())
        self.cls = cls


def parse_hex(s):
    if not (isinstance(s, str) and len(s) == 8 and all(c in "0123456789abcdef" for c in s)):
        raise ValueError(f"not 8 lowercase hex digits: {s!r}")
    return int(s, 16)


def fmt_hex(bits):
    if not (0 <= bits <= MASK32):
        raise ValueError("bits out of range")
    return f"{bits:08x}"


def fields(bits):
    return bits >> 31, (bits >> 23) & 0xFF, bits & 0x7FFFFF


def classify_bits(bits):
    """Return one of: pos_zero, neg_zero, normal, subnormal, inf, qnan, snan."""
    s, e, m = fields(bits)
    if e == 0xFF:
        if m == 0:
            return "inf"
        return "qnan" if m & 0x400000 else "snan"
    if e == 0:
        if m == 0:
            return "neg_zero" if s else "pos_zero"
        return "subnormal"
    return "normal"


def decode_normal(bits):
    """Exact rational value of a normal binary32 (or +0). Raises otherwise."""
    c = classify_bits(bits)
    if c == "pos_zero":
        return Fraction(0)
    if c != "normal":
        raise Unsupported(c, f"operand {bits:08x}")
    s, e, m = fields(bits)
    v = Fraction((1 << MANT_BITS) | m) * Fraction(2) ** (e - BIAS - MANT_BITS)
    return -v if s else v


def encode_exact_normal(v):
    """Encode a rational as normal binary32 (or +0) exactly; raise otherwise."""
    v = Fraction(v)
    if v == 0:
        return 0
    sign = 1 if v < 0 else 0
    a = -v if sign else v
    # Find E with 2^E <= a < 2^(E+1) using exact integer arithmetic.
    n, d = a.numerator, a.denominator
    E = n.bit_length() - d.bit_length()
    if Fraction(2) ** E > a:
        E -= 1
    assert Fraction(2) ** E <= a < Fraction(2) ** (E + 1)
    if E > EMAX:
        raise Unsupported("overflow", str(v))
    if E < EMIN:
        exact_sub = (a * 2 ** 149).denominator == 1
        if a < Fraction(1, 2 ** 149):
            raise Unsupported("underflow_to_zero", str(v))
        raise Unsupported("underflow_exact_subnormal" if exact_sub else "underflow_inexact_subnormal", str(v))
    sig = a / Fraction(2) ** (E - MANT_BITS)      # in [2^23, 2^24)
    if sig.denominator != 1:
        raise Unsupported("inexact", str(v))
    sig = sig.numerator
    assert (1 << MANT_BITS) <= sig < (1 << (MANT_BITS + 1))
    return (sign << 31) | ((E + BIAS) << MANT_BITS) | (sig & 0x7FFFFF)


def gain_product(x_bits, g_bits):
    """Expected bits of x*g under the lab restricted domain; raise Unsupported.

    Zero rule: +0 * positive normal (either order) and +0 * +0 give +0.
    -0 and +0 * negative normal are rejected."""
    cx, cg = classify_bits(x_bits), classify_bits(g_bits)
    for c, b in ((cx, x_bits), (cg, g_bits)):
        if c not in ("normal", "pos_zero"):
            raise Unsupported(c, f"operand {b:08x}")
    if cx == "pos_zero" or cg == "pos_zero":
        other = g_bits if cx == "pos_zero" else x_bits
        if classify_bits(other) == "normal" and other >> 31:
            raise Unsupported("pos_zero_times_negative", f"{x_bits:08x}*{g_bits:08x}")
        return 0
    p = decode_normal(x_bits) * decode_normal(g_bits)
    out = encode_exact_normal(p)
    if decode_normal(out) != p:      # paranoia: round-trip
        raise AssertionError("encoder round-trip failure")
    return out


def check_row(row):
    """Validate a [x, gain, expected] hex row; return True or raise."""
    x, g, y = (parse_hex(t) for t in row)
    got = gain_product(x, g)
    if got != y:
        raise AssertionError(f"row {row}: exact product is {got:08x}")
    return True
