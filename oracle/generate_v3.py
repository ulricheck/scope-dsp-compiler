#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.3 (DOMAIN_V3.md, V3-KERNELS.md).

Usage:
  python3 oracle/generate_v3.py --seed 21065 --count 1024 --mode ops     > ops.json
  python3 oracle/generate_v3.py --seed 21065 --count 1024 --mode kernels > kernels.json

mode ops:     lab.v3ops.v1, rows {op, x, y, status_in, result, status_out[, error]}
mode kernels: lab.v3kernels.v1, rows {kernel, inputs, out, state,
              status_out_00000, status_out_7ffff[, error]}
Rejected rows carry null results and error = "unsupported_number".
Algorithm and fixed rows: oracle/ORACLE.md (G3 v0.3 section).
"""
import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import v3_exact as v3  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)
import generate_v2 as g2  # noqa: E402  (v0.2 SSFR candidate draw, unchanged)

MODES = {"ops": ("lab.v3ops.v1", "v3-ops"), "kernels": ("lab.v3kernels.v1", "v3-kernels")}
OP_NAMES = ("mul_f32", "add_f32", "sub_f32", "pass_f32", "comp_f32", "add_i32", "mul_ssfr")
KERNEL_NAMES = tuple(v3.KERNELS)

# ------------------------------------------------------------------ fixed rows
# (op, x, y, expect, note): expect = result hex, "-" (comp), or "reject:<class>".
# Hand-derived (ORACLE.md); each is emitted with status_in 00000 and 7ffff.
FIXED_OPS = [
    ("mul_f32", "3f800000", "3f800000", "3f800000", "1*1"),
    ("mul_f32", "3f800001", "3f800001", "3f800002", "(1+u)^2 = 1+2u+u^2, round down (u = 2^-23)"),
    ("mul_f32", "3fc00001", "3f800001", "3fc00003", "1.5+2.5u+u^2: just above tie, round up"),
    ("mul_f32", "3fbfffff", "3f800001", "3fc00000", "1.5+0.5u-u^2: just below tie, round down"),
    ("mul_f32", "3fc00000", "3f800001", "3fc00002", "1.5+1.5u: tie, up to even 1.5+2u (v0.3.1)"),
    ("mul_f32", "3f800001", "3fc00000", "3fc00002", "operand order"),
    ("mul_f32", "bfc00000", "3f800001", "bfc00002", "negative tie, up to even, mn = 1"),
    ("mul_f32", "3fc00000", "3f800003", "3fc00004", "1.5+4.5u: tie, down to even 1.5+4u"),
    ("mul_f32", "40400000", "3f800001", "40400002", "3+3u (ulp 2u): tie, up to even 3+4u"),
    ("mul_f32", "655a1700", "59964000", "reject:overflow",
     "55831*2^60 * 601*2^43 = (2^25-1)*2^103 = MAX + 2^103: tie to even is 2^128"),
    ("mul_f32", "e55a1700", "59964000", "reject:overflow", "-(MAX + 2^103)"),
    ("mul_f32", "00000000", "3f800000", "00000000", "+0 * 1 = +0, mn = mv = mu = mi = 0 (v0.3.1)"),
    ("mul_f32", "3f800000", "00000000", "00000000", "1 * +0"),
    ("mul_f32", "00000000", "00000000", "00000000", "+0 * +0"),
    ("mul_f32", "00000000", "7f7fffff", "00000000", "+0 * MAX"),
    ("mul_f32", "00800000", "00000000", "00000000", "2^-126 * +0: not tiny"),
    ("mul_f32", "00000000", "bf800000", "reject:neg_zero", "+0 * -1 = -0: MN not stated"),
    ("mul_f32", "bf800000", "00000000", "reject:neg_zero", "-1 * +0"),
    ("mul_f32", "00000000", "ff7fffff", "reject:neg_zero", "+0 * -MAX"),
    ("mul_f32", "80800000", "00000000", "reject:neg_zero", "-2^-126 * +0"),
    ("mul_f32", "00000000", "80000000", "reject:operand", "+0 * -0: -0 is not in N0"),
    ("mul_f32", "80000000", "3f800000", "reject:operand", "-0"),
    ("mul_f32", "00000001", "3f800000", "reject:operand", "subnormal"),
    ("mul_f32", "7f800000", "3f800000", "reject:operand", "+inf"),
    ("mul_f32", "7fc00000", "3f800000", "reject:operand", "NaN"),
    ("mul_f32", "3f000000", "00800000", "reject:tiny", "2^-127"),
    ("mul_f32", "3f7ffffe", "00800001", "reject:tiny", "2^-126(1-2^-46): tiny before rounding, RN would give 2^-126"),
    ("mul_f32", "3f000000", "01000000", "00800000", "exactly 2^-126"),
    ("mul_f32", "7f7fffff", "3f800000", "7f7fffff", "MAX * 1"),
    ("mul_f32", "7f7fffff", "40000000", "reject:overflow", "MAX * 2"),
    ("mul_f32", "7f7fffff", "3f800001", "reject:overflow", "MAX(1+u)"),
    ("mul_f32", "c0400000", "3f000000", "bfc00000", "-3 * 0.5, mn = 1"),
    ("add_f32", "3f800000", "33800000", "3f800000", "1 + 2^-24: tie, down to even (HV-tie)"),
    ("add_f32", "33800000", "3f800000", "3f800000", "operand order"),
    ("add_f32", "bf800000", "b3800000", "bf800000", "-1 - 2^-24: tie, down to even, an = 1"),
    ("add_f32", "3f800000", "33800001", "3f800001", "1 + 2^-24(1+u): just above tie"),
    ("add_f32", "3f800001", "33800000", "3f800002", "1+u + 2^-24: tie, up to even (HV-tie)"),
    ("add_f32", "3f800000", "337fffff", "3f800000", "1 + 2^-24(1-u/2): just below tie"),
    ("add_f32", "3f800000", "bf800000", "reject:zero", "1 + -1"),
    ("add_f32", "00000000", "3f800000", "3f800000", "+0 + 1"),
    ("add_f32", "00000000", "00000000", "reject:zero", "+0 + +0"),
    ("add_f32", "00800001", "80800000", "reject:tiny", "2^-149 by cancellation"),
    ("add_f32", "7f7fffff", "72800000", "7f7fffff", "MAX + 2^102: rounds down to MAX"),
    ("add_f32", "7f7fffff", "73000000", "reject:overflow", "MAX + 2^103: tie, even neighbour is 2^128"),
    ("add_f32", "ff7fffff", "f3000000", "reject:overflow", "-MAX - 2^103"),
    ("add_f32", "7f7fffff", "73000001", "reject:overflow", "MAX + 2^103(1+u): rounds to 2^128"),
    ("add_f32", "7f7fffff", "7f7fffff", "reject:overflow", "MAX + MAX"),
    ("add_f32", "c0000000", "3f800000", "bf800000", "-2 + 1 = -1, an = 1"),
    ("sub_f32", "3f800000", "33800000", "3f7fffff", "1 - 2^-24 exact"),
    ("sub_f32", "3f800000", "33000000", "3f800000", "1 - 2^-25 (ulp 2^-24): tie, up to even 1.0"),
    ("sub_f32", "bf800000", "b3000000", "bf800000", "-1 + 2^-25: tie, to even -1.0"),
    ("sub_f32", "3f800001", "33800000", "3f800000", "1+u - u/2: tie, down to even 1.0"),
    ("sub_f32", "3f800002", "33800000", "3f800002", "1+2u - u/2: tie, up to even 1+2u"),
    ("sub_f32", "3f800000", "40000000", "bf800000", "1 - 2 = -1"),
    ("sub_f32", "3f800000", "3f800000", "reject:zero", "x - x"),
    ("sub_f32", "00000000", "3f800000", "bf800000", "+0 - 1"),
    ("sub_f32", "3f800000", "80000000", "reject:operand", "1 - (-0)"),
    ("pass_f32", "00000000", "-", "00000000", "+0: az = 1"),
    ("pass_f32", "3f800000", "-", "3f800000", "1"),
    ("pass_f32", "bf800000", "-", "bf800000", "-1: an = 1"),
    ("pass_f32", "80000000", "-", "reject:operand", "-0"),
    ("pass_f32", "007fffff", "-", "reject:operand", "subnormal"),
    ("comp_f32", "3f800000", "3f800000", "-", "x = y: az = 1"),
    ("comp_f32", "00000000", "00000000", "-", "+0 = +0: az = 1"),
    ("comp_f32", "3f800000", "40000000", "-", "x < y: an = 1"),
    ("comp_f32", "40000000", "3f800000", "-", "x > y"),
    ("comp_f32", "00000000", "bf800000", "-", "+0 > -1"),
    ("comp_f32", "bf800000", "00000000", "-", "-1 < +0"),
    ("comp_f32", "3f800000", "3f800001", "-", "1 < 1+u"),
    ("comp_f32", "80000000", "00000000", "reject:operand", "-0"),
    ("comp_f32", "7fc00000", "3f800000", "reject:operand", "NaN"),
    ("add_i32", "7fffffff", "00000001", "80000000", "signed overflow: av, an, aos"),
    ("add_i32", "ffffffff", "00000001", "00000000", "carry: az, ac"),
    ("add_i32", "80000000", "80000000", "00000000", "overflow and carry: az, av, ac, aos"),
    ("add_i32", "80000000", "ffffffff", "7fffffff", "negative overflow: av, ac, aos"),
    ("add_i32", "00000001", "00000002", "00000003", "plain"),
    ("add_i32", "fffffffe", "00000001", "ffffffff", "-1: an"),
    ("mul_ssfr", "7fffffff", "7fffffff", "7ffffffe", "v0.2 fixed row"),
    ("mul_ssfr", "80000000", "7fffffff", "80000001", "v0.2 fixed row, mn = 1"),
    ("mul_ssfr", "80000000", "80000000", "reject:ssfr_a", "(-1)(-1)"),
    ("mul_ssfr", "40000000", "7fffffff", "reject:ssfr_b", "SSFR tie"),
    ("mul_ssfr", "00000001", "00000001", "reject:ssfr_c", "MU region"),
]

# (kernel, {slot: hex}, expect, note): expect = out hex or "reject:<class>".
FIXED_KERNELS = [
    ("gain_f32", {"a": "3f800000", "b": "40000000"}, "40000000", "1*2"),
    ("gain_f32", {"a": "00000000", "b": "3f800000"}, "00000000", "+0 input: +0 (v0.3.1)"),
    ("gain_f32", {"a": "3f800000", "b": "00000000"}, "00000000", "+0 gain"),
    ("gain_f32", {"a": "bf800000", "b": "00000000"}, "reject:neg_zero", "negative input, +0 gain: -0"),
    ("gain_f32", {"a": "80000000", "b": "3f800000"}, "reject:operand", "-0 input"),
    ("gain_f32", {"a": "3fc00000", "b": "3f800001"}, "3fc00002", "tie, up to even"),
    ("gain_f32", {"a": "3fc00000", "b": "3f800003"}, "3fc00004", "tie, down to even"),
    ("gain_f32", {"a": "7f7fffff", "b": "40000000"}, "reject:overflow", "overflow"),
    ("attenuverter", {"in": "41200000", "att": "bf800000"}, "c1200000", "10 V * -1"),
    ("attenuverter", {"in": "c1200000", "att": "3f000000"}, "c0a00000", "-10 V * 0.5"),
    ("attenuverter", {"in": "41200000", "att": "00000000"}, "00000000", "10 V, att = +0: +0 (v0.3.1)"),
    ("attenuverter", {"in": "c1200000", "att": "00000000"}, "reject:neg_zero", "-10 V, att = +0: -0"),
    ("gain_q31", {"in": "12345678", "vol": "7fffffff"}, "12345678", "vol max"),
    ("gain_q31", {"in": "7fffffff", "vol": "00000000"}, "00000000", "vol 0 (SSFR zero is valid)"),
    ("gain_q31", {"in": "40000000", "vol": "7fffffff"}, "reject:ssfr_b", "SSFR tie"),
    ("gain_q31", {"in": "00000001", "vol": "00000001"}, "reject:ssfr_c", "MU region"),
    ("mixer2", {"a": "3f800000", "b": "3f800000", "level": "3f000000"}, "3f800000", "(1+1)*0.5"),
    ("mixer2", {"a": "41200000", "b": "41200000", "level": "3f800000"}, "41a00000", "10+10"),
    ("mixer2", {"a": "3f800000", "b": "bf800000", "level": "3f000000"}, "reject:zero", "a = -b"),
    ("mixer2", {"a": "3f800000", "b": "3f800000", "level": "00000000"}, "00000000", "s = 2, level +0"),
    ("mixer2", {"a": "bf800000", "b": "bf800000", "level": "00000000"}, "reject:neg_zero", "s = -2, level +0"),
    ("muladd", {"a": "3f800000", "b": "40000000", "c": "bf800000"}, "3f800000", "1*2-1"),
    ("muladd", {"a": "40400000", "b": "40400000", "c": "3f800000"}, "41200000", "3*3+1 = 10"),
    ("muladd", {"a": "3f800000", "b": "40000000", "c": "c0000000"}, "reject:zero", "1*2-2"),
    ("muladd", {"a": "00000000", "b": "3f000000", "c": "bf800000"}, "bf800000", "p = +0, o = +0 + -1"),
    ("muladd", {"a": "3f800000", "b": "00000000", "c": "00000000"}, "reject:zero", "p = +0, o = +0 + +0"),
    ("muladd", {"a": "3f800000", "b": "3f000000", "c": "33000000"}, "3f000000",
     "0.5 + 2^-25: tie (ulp 2^-24), down to even 0.5"),
    ("onepole", {"x": "3f800000", "k": "3f000000", "y1": "00000000"}, "3f000000", "from rest: y = 0.5"),
    ("onepole", {"x": "bf800000", "k": "3e800000", "y1": "3f800000"}, "3f000000", "d = -2, t = -0.5, y = 0.5"),
    ("onepole", {"x": "3f800000", "k": "3f000000", "y1": "3f800000"}, "reject:zero", "x = y1: d = 0"),
    ("onepole", {"x": "40000000", "k": "00000000", "y1": "3f800000"}, "3f800000", "k = +0, d = 1 > 0: y = y1"),
    ("onepole", {"x": "3f800000", "k": "00000000", "y1": "40000000"}, "reject:neg_zero",
     "k = +0, d = -1 < 0: t = -0"),
    ("onepole", {"x": "3fc00000", "k": "3f800001", "y1": "00000000"}, "3fc00002",
     "from rest, d = 1.5: t = 1.5(1+u) tie, up to even"),
    ("phase_acc", {"dp": "3e800000", "phase": "3f600000"}, "3e000000", "0.875+0.25 = 1.125: wrap -> 0.125"),
    ("phase_acc", {"dp": "3e800000", "phase": "3e800000"}, "3f000000", "0.25+0.25 = 0.5: no wrap"),
    ("phase_acc", {"dp": "3e800000", "phase": "3f400000"}, "reject:zero", "s = 1.0: t = 0"),
    ("phase_acc", {"dp": "3e800000", "phase": "00000000"}, "3e800000", "phase +0: no wrap"),
    ("phase_acc", {"dp": "3dcccccd", "phase": "3f7fffff"}, "3dccccc0",
     "wrap: s = RN(1 + dp - 2^-24) = 1 + 0xccccc*2^-23 (rem 0.3125 ulp), t = s - 1 exact"),
    ("phase_u32", {"dp": "01000000", "phase": "ff800000"}, "00800000", "wrap: ac = 1"),
    ("phase_u32", {"dp": "7fffffff", "phase": "00000001"}, "80000000", "signed overflow: av, aos"),
    ("phase_u32", {"dp": "00000000", "phase": "00000000"}, "00000000", "az = 1"),
    ("graph_att_mix", {"in1": "3f800000", "att1": "3f000000", "in2": "3f800000", "att2": "3f000000",
                       "level": "3f800000"}, "3f800000", "0.5+0.5"),
    ("graph_att_mix", {"in1": "3f800000", "att1": "3f000000", "in2": "3f800000", "att2": "bf000000",
                       "level": "3f800000"}, "reject:zero", "p1 = -p2"),
    ("graph_att_mix", {"in1": "3f800000", "att1": "00000000", "in2": "3f800000", "att2": "3f000000",
                       "level": "3f800000"}, "3f000000", "p1 = +0: s = p2"),
    ("graph_att_mix", {"in1": "3f800000", "att1": "00000000", "in2": "3f800000", "att2": "00000000",
                       "level": "3f800000"}, "reject:zero", "p1 = p2 = +0: zero sum"),
    ("graph_att_mix", {"in1": "3f800000", "att1": "3f000000", "in2": "3f800000", "att2": "3f000000",
                       "level": "00000000"}, "00000000", "level = +0"),
    ("graph_att_mix_const", {"in1": "40000000", "att1": "3f800000", "in2": "40000000", "att2": "3f800000"},
     "40000000", "(2+2)*0.5"),
    ("graph_att_mix_const", {"in1": "7f7fffff", "att1": "3f800000", "in2": "7f7fffff", "att2": "3f800000"},
     "reject:overflow", "s overflows before the 0.5 scaling"),
    ("graph_att_mix_const", {"in1": "40000000", "att1": "00000000", "in2": "40000000", "att2": "3f800000"},
     "3f800000", "p1 = +0: (0+2)*0.5"),
    ("graph_att_mix_const", {"in1": "c0000000", "att1": "00000000", "in2": "40000000", "att2": "3f800000"},
     "reject:neg_zero", "in1 < 0, att1 = +0"),
    ("graph_fb_comb", {"x": "3f800000", "g": "3f000000", "z": "3f800000"}, "3fc00000", "1 + 1*0.5"),
    ("graph_fb_comb", {"x": "3f800000", "g": "3f000000", "z": "00000000"}, "3f800000",
     "z = +0 (state at rest): p = +0, y = x (v0.3.1)"),
    ("graph_fb_comb", {"x": "3f800000", "g": "00000000", "z": "3f000000"}, "3f800000", "g = +0: y = x"),
    ("graph_fb_comb", {"x": "3f800000", "g": "bf000000", "z": "00000000"}, "reject:neg_zero", "z = +0, g < 0"),
    ("graph_fb_comb", {"x": "00000000", "g": "3f000000", "z": "00000000"}, "reject:zero", "x = z = +0: zero sum"),
]


def _check_expect(expect, fn):
    try:
        got = fn()
    except v3.Rejected as e:
        got = "reject:" + e.cls
    if got != expect:
        raise AssertionError(f"fixed row expectation {expect} != {got}")


# ------------------------------------------------------------------ op rows

def op_row(op, x, y, st):
    xb = v3.parse_hex(x)
    yb = None if y == "-" else v3.parse_hex(y)
    row = {"op": op, "x": x, "y": y, "status_in": v3.fmt_status(st)}
    try:
        r, so = v3.OPS[op](xb, yb, st)
        row["result"] = "-" if op == "comp_f32" else v3.fmt_hex(r)
        row["status_out"] = v3.fmt_status(so)
    except v3.Rejected as e:
        row.update(result=None, status_out=None, error=e.error)
    return row


def fixed_op_rows():
    rows = []
    for op, x, y, expect, _ in FIXED_OPS:
        xb, yb = v3.parse_hex(x), (None if y == "-" else v3.parse_hex(y))

        def res(op=op, xb=xb, yb=yb):
            r, _ = v3.OPS[op](xb, yb, 0)
            return "-" if op == "comp_f32" else v3.fmt_hex(r)
        _check_expect(expect, res)
        for st in (0, v3.ALL):
            rows.append(op_row(op, x, y, st))
    return rows


def with_bits(rng, n):
    return (1 << (n - 1)) | rng.below(1 << (n - 1))


def f32_bits(sign, E, mant):
    return (sign << 31) | ((E + 127) << 23) | mant


INVALID = (0x80000000, 0x7F800000, 0xFF800000, 0x7FC00000, 0x7F800001, 0xFFC00000)


def draw_f32(rng):
    cat = rng.below(32)
    if cat == 0:
        return 0
    if cat == 1:
        if rng.below(2):
            return rng.between(1, (1 << 23) - 1) | (rng.below(2) << 31)     # subnormal
        return INVALID[rng.below(len(INVALID))]
    E = rng.between(-8, 8) if cat in (2, 3, 4, 5) else rng.between(-126, 127)
    return f32_bits(rng.below(2), E, rng.below(1 << 23))


def odd_bits(rng, n):
    """Random odd integer with exactly n >= 1 bits."""
    return 1 if n == 1 else (1 << (n - 1)) | (rng.below(1 << (n - 2)) << 1) | 1


def tie_sigs(rng):
    """24-bit significands A, B whose product A*B is an exact binary32 tie.

    A = oa*2^i, B = ob*2^j with oa, ob odd: v2(A*B) = i+j. A tie needs
    v2 = sh-1, where sh = bitlen(A*B) - 24 is the number of dropped bits.
    i+j = 22 gives a tie iff oa*ob has 25 bits (sh = 23); i+j = 23 gives one
    iff oa*ob has 25 bits (sh = 24). Other draws are retried (deterministic).
    """
    while True:
        tot = 22 + rng.below(2)
        j = rng.between(0, tot)
        i = tot - j
        if i > 23 or j > 23:
            continue
        oa, ob = odd_bits(rng, 24 - i), odd_bits(rng, 24 - j)
        if (oa * ob).bit_length() == 25:
            return oa << i, ob << j


def tie_mul(rng, ea, eb, sa, sb):
    """(a, b) bits with a*b an exact tie; exponents ea, eb, signs sa, sb."""
    A, Bs = tie_sigs(rng)
    if rng.below(2):
        A, Bs = Bs, A
    return f32_bits(sa, ea, A - (1 << 23)), f32_bits(sb, eb, Bs - (1 << 23))


def tie_partner(rng, x, sign=None):
    """y with x + y an exact tie: y = k * 2^(Ex-24), k odd < 2^20 (retried)."""
    vx = v3.f32_value(x)
    Ex = ((x >> 23) & 0xFF) - 127
    for _ in range(64):
        k = odd_bits(rng, rng.between(1, 20))
        n = k.bit_length()
        E = Ex - 24 + n - 1
        if E < -126:
            break
        sg = rng.below(2) if sign is None else sign
        y = f32_bits(sg, E, (k << (24 - n)) - (1 << 23))
        if v3.is_tie(vx + v3.f32_value(y)):
            return y
    return f32_bits(0, max(Ex - 24, -126), 0)       # not reached for |x| >= 2^-100


def draw_zero_product(rng):
    """+0 with a random other operand (either order); 1/8 +0 * +0."""
    o = 0 if rng.below(8) == 0 else draw_f32(rng)
    return (0, o) if rng.below(2) else (o, 0)


def draw_mul(rng):
    cat = rng.below(16)
    if cat <= 6:
        return draw_f32(rng), draw_f32(rng)
    if cat in (7, 8):                    # exact tie (v0.3.1: rounds to even)
        return tie_mul(rng, rng.between(-60, 60), rng.between(-60, 60), rng.below(2), rng.below(2))
    if cat == 9:
        return draw_zero_product(rng)
    if cat == 10:                        # product near (or at) a rounding tie
        a = (1 << 23) | rng.below(1 << 23) | 1
        e = 0 if rng.below(8) == 0 else with_bits(rng, rng.between(0, 21) + 1) * (1 - 2 * rng.below(2))
        target = ((1 << 23) + e) % (1 << 24)
        b = target * pow(a, -1, 1 << 24) % (1 << 24)
        if b < 1 << 23:                  # keep a 24-bit significand; the residue changes, row still valid
            b |= 1 << 23
        ex, ey = rng.between(-20, 20), rng.between(-20, 20)
        return f32_bits(rng.below(2), ex, a - (1 << 23)), f32_bits(rng.below(2), ey, b - (1 << 23))
    if cat in (11, 12, 13, 14):          # tiny (11, 12) or overflow (13, 14) boundary of the product exponent
        tot = rng.between(-129, -124) if cat <= 12 else rng.between(125, 129)
        lo, hi = max(-126, tot - 127), min(127, tot + 126)
        ex = rng.between(lo, hi)
        ey = tot - ex
        return (f32_bits(rng.below(2), ex, rng.below(1 << 23)),
                f32_bits(rng.below(2), ey, rng.below(1 << 23)))
    special = (0, 0x3F800000, 0xBF800000, 0x7F7FFFFF, 0x00800000, 0x3F7FFFFF, 0x3F800001, 0x3F000000)
    s = special[rng.below(len(special))]
    o = draw_f32(rng)
    return (s, o) if rng.below(2) else (o, s)


def draw_addsub(rng, op):
    cat = rng.below(16)
    if cat <= 6:
        return draw_f32(rng), draw_f32(rng)
    if cat in (7, 8):                    # exact tie (v0.3.1: rounds to even)
        x = f32_bits(rng.below(2), rng.between(-100, 100), rng.below(1 << 23))
        y = tie_partner(rng, x)
        if op == "sub_f32":
            y ^= 0x80000000              # x - y = x + (tie partner)
        return (x, y) if rng.below(4) or op == "sub_f32" else (y, x)
    if cat in (9, 10, 11):               # y about half an ulp of x: near tie or tie
        Ex = rng.between(-100, 100)
        x = f32_bits(rng.below(2), Ex, rng.below(1 << 23))
        d = 0 if rng.below(8) == 0 else with_bits(rng, rng.between(0, 20) + 1) * (1 - 2 * rng.below(2))
        m = (1 << 23) + d                # y = m * 2^(Ex-47), exponent Ex-24 (or Ex-25 for d < 0)
        E = Ex - 24
        if m < 1 << 23:
            m, E = m << 1, E - 1
        if m >= 1 << 24:
            m, E = m >> 1, E + 1         # d < 2^21, so this never discards a bit
        y = f32_bits(rng.below(2), E, m - (1 << 23))
        return (x, y) if rng.below(4) else (y, x)
    if cat in (12, 13):                  # cancellation: y within a few ulps of x
        E = rng.between(-126, 127)
        mx = rng.below(1 << 23)
        my = min((1 << 23) - 1, max(0, mx + rng.between(-3, 3)))
        s = rng.below(2)
        return f32_bits(s, E, mx), f32_bits(s, E, my)
    return (f32_bits(rng.below(2), rng.between(125, 127), rng.below(1 << 23)),
            f32_bits(rng.below(2), rng.between(125, 127), rng.below(1 << 23)))


def draw_comp(rng):
    cat = rng.below(8)
    x = draw_f32(rng)
    if cat <= 1:
        return x, x
    if cat == 2 and 0 < (x & 0x7FFFFFFF) < 0x7F7FFFFF:
        return x, x + (1 if rng.below(2) else -1) if (x & 0x7FFFFF) else x + 1
    return x, draw_f32(rng)


def draw_i32(rng):
    cat = rng.below(8)
    if cat <= 2:
        return rng.below(1 << 32), rng.below(1 << 32)
    if cat == 3:                         # signed overflow boundary
        x = (0x7FFFFFFF - rng.below(1 << 8)) if rng.below(2) else (0x80000000 + rng.below(1 << 8))
        y = rng.below(1 << 9) if x < 0x80000000 else ((1 << 32) - rng.below(1 << 9)) % (1 << 32)
        return (x, y) if rng.below(2) else (y, x)
    if cat == 4:                         # carry boundary
        return (1 << 32) - 1 - rng.below(1 << 16), rng.below(1 << 17)
    if cat == 5:                         # zero result
        x = rng.below(1 << 32)
        return x, (-x) % (1 << 32)
    return rng.below(1 << 12), rng.below(1 << 12)


def draw_op(rng):
    op = OP_NAMES[rng.below(len(OP_NAMES))]
    c = rng.below(4)
    st = 0 if c == 0 else v3.ALL if c == 1 else rng.below(1 << 19)
    if op == "mul_f32":
        x, y = draw_mul(rng)
    elif op in ("add_f32", "sub_f32"):
        x, y = draw_addsub(rng, op)
    elif op == "pass_f32":
        x, y = draw_f32(rng), None
    elif op == "comp_f32":
        x, y = draw_comp(rng)
    elif op == "add_i32":
        x, y = draw_i32(rng)
    else:
        xs, ys = g2.draw_row(rng, False)
        x, y = xs & 0xFFFFFFFF, ys & 0xFFFFFFFF
    return op, v3.fmt_hex(x), ("-" if y is None else v3.fmt_hex(y)), st


def gen_ops(seed, count):
    rows = fixed_op_rows()
    seen = {(r["op"], r["x"], r["y"], r["status_in"]) for r in rows}
    rng = SplitMix64(seed)
    out = []
    while len(out) < count:
        op, x, y, st = draw_op(rng)
        key = (op, x, y, v3.fmt_status(st))
        if key in seen:
            continue
        seen.add(key)
        out.append(op_row(op, x, y, st))
    return rows + out


# ------------------------------------------------------------------ kernel rows

def kernel_row(name, inputs):
    row = {"kernel": name, "inputs": dict(inputs)}
    try:
        r = v3.run_kernel(name, {k: v3.parse_hex(v) for k, v in inputs.items()})
        row.update(out=v3.fmt_hex(r["out"]),
                   state=None if r["state"] is None else v3.fmt_hex(r["state"]),
                   status_out_00000=v3.fmt_status(r["st0"]), status_out_7ffff=v3.fmt_status(r["st1"]))
    except v3.Rejected as e:
        row.update(out=None, state=None, status_out_00000=None, status_out_7ffff=None, error=e.error)
    return row


def fixed_kernel_rows():
    rows = []
    for name, inputs, expect, _ in FIXED_KERNELS:
        _check_expect(expect, lambda: v3.fmt_hex(
            v3.run_kernel(name, {k: v3.parse_hex(v) for k, v in inputs.items()})["out"]))
        rows.append(kernel_row(name, inputs))
    return rows


def draw_signal(rng):
    """±10 V signal as binary32: +0, a few round values, or random |v| <= 10."""
    c = rng.below(16)
    if c == 0:
        return 0
    if c == 1:
        return (0x3F800000, 0xBF800000, 0x40A00000, 0xC0A00000, 0x41200000, 0xC1200000, 0x3F000000)[rng.below(7)]
    E = rng.between(-20, 3)
    m = rng.below(0x200001) if E == 3 else rng.below(1 << 23)      # 1.25 * 2^3 = 10
    return f32_bits(rng.below(2), E, m)


def draw_coef(rng, signed=False):
    """Coefficient in (0, 1) (signed: (-1, 1)), occasionally 0.5, 0.25 or 1-2^-24."""
    if rng.below(16) == 0:
        v = (0x3F000000, 0x3E800000, 0x3F7FFFFF)[rng.below(3)]
    else:
        v = f32_bits(0, rng.between(-24, -1), rng.below(1 << 23))
    return v | (rng.below(2) << 31 if signed else 0)


def draw_dp(rng):
    """Phase increment in (0, 0.1): exponent -20..-4, 1.6 * 2^-4 = 0.1."""
    E = rng.between(-20, -4)
    m = rng.below(0x4CCCCC) if E == -4 else rng.below(1 << 23)
    return f32_bits(0, E, m)


def draw_phase(rng):
    if rng.below(16) == 0:
        return 0
    return f32_bits(0, rng.between(-24, -1), rng.below(1 << 23))


MUL_KERNELS = ("gain_f32", "attenuverter", "mixer2", "muladd", "onepole",
               "graph_att_mix", "graph_att_mix_const", "graph_fb_comb")
# Slots that may be set to +0 in the zero-gain bucket, and for each the slots
# made non-negative with it (so that the +0 product is in domain).
ZERO_SLOTS = {
    "gain_f32": (("a", ("b",)), ("b", ("a",))),
    "attenuverter": (("att", ("in",)), ("in", ("att",))),
    "mixer2": (("level", ("a", "b")),),
    "muladd": (("a", ("b",)), ("b", ("a",))),
    "onepole": (("k", ()),),             # d > 0 is arranged by ordering x > y1
    "graph_att_mix": (("att1", ("in1",)), ("att2", ("in2",)), ("level", ("in1", "att1", "in2", "att2"))),
    "graph_att_mix_const": (("att1", ("in1",)), ("att2", ("in2",))),
    "graph_fb_comb": (("g", ("z",)), ("z", ("g",))),
}


def zero_bucket(rng, name, d):
    """v0.3.1: one gain/level/k slot = +0; 3/4 of rows make its partner(s) >= 0."""
    opts = ZERO_SLOTS[name]
    slot, partners = opts[rng.below(len(opts))]
    d[slot] = 0
    if rng.below(4):
        for p in partners:
            d[p] &= 0x7FFFFFFF
        if name == "onepole" and v3.f32_value(d["x"]) < v3.f32_value(d["y1"]):
            d["x"], d["y1"] = d["y1"], d["x"]
        if rng.below(8) == 0 and len(partners) == 1:
            d[partners[0]] = 0           # +0 * +0
    return d


def tie_bucket(rng, name, d):
    """Make the first mul_f32 (or for muladd / graph_fb_comb, sometimes the add) an exact tie."""
    sig_e, coef_e = rng.between(-20, 2), rng.between(-24, -1)
    if name == "onepole":
        sig_e = min(sig_e, 1)                # x = 2 d stays below 8 (signals are within 10 V)

    def pair(signed=True):
        return tie_mul(rng, sig_e, coef_e, rng.below(2), rng.below(2) if signed else 0)
    if name in ("gain_f32", "attenuverter"):
        k = ("a", "b") if name == "gain_f32" else ("in", "att")
        d[k[0]], d[k[1]] = pair()
    elif name == "mixer2":                   # s = a + a exact, s * level tie
        s_, d["level"] = pair(False)
        d["a"] = d["b"] = s_ - (1 << 23)     # s/2 (exponent - 1)
    elif name == "muladd":
        if rng.below(2):
            d["a"], d["b"] = pair()
        else:                                # p exact (b = +-0.5 or +-0.25), p + c tie
            d["b"] = (0x3F000000, 0x3E800000)[rng.below(2)] | (rng.below(2) << 31)
            if d["a"] == 0:
                d["a"] = 0x3F800000
            p, _ = v3.mul_f32(d["a"], d["b"], 0)
            d["c"] = tie_partner(rng, p)
    elif name == "onepole":                  # d = x - y1 exact, k * d tie
        dd, d["k"] = pair(False)
        if rng.below(2):
            d["x"], d["y1"] = dd, 0
        else:
            d["x"], d["y1"] = dd + (1 << 23), dd    # x = 2 d, y1 = d
    elif name in ("graph_att_mix", "graph_att_mix_const"):
        d["in1"], d["att1"] = pair()
    elif name == "graph_fb_comb":
        if rng.below(2):
            d["z"], d["g"] = pair()
        else:                                # p = z * 0.5 exact, x + p tie
            d["g"] = 0x3F000000 | (rng.below(2) << 31)
            if d["z"] == 0:
                d["z"] = 0x3F800000
            p, _ = v3.mul_f32(d["z"], d["g"], 0)
            d["x"] = tie_partner(rng, p)
    return d


def draw_kernel_inputs(rng, name):
    if name in MUL_KERNELS:
        c = rng.below(16)
        d = draw_kernel_base(rng, name)
        if c < 3:
            return zero_bucket(rng, name, d)
        if c < 5:
            return tie_bucket(rng, name, d)
        return d
    return draw_kernel_base(rng, name)


def draw_kernel_base(rng, name):
    if name == "gain_f32":
        return {"a": draw_signal(rng), "b": draw_coef(rng, signed=True)}
    if name == "attenuverter":
        return {"in": draw_signal(rng), "att": draw_coef(rng, signed=True)}
    if name == "gain_q31":
        x, _ = g2.draw_row(rng, True)
        vol = (0, 0x7FFFFFFF, 0x40000000)[rng.below(3)] if rng.below(8) == 0 else rng.below(1 << 31)
        return {"in": x & 0xFFFFFFFF, "vol": vol}
    if name == "mixer2":
        return {"a": draw_signal(rng), "b": draw_signal(rng), "level": draw_coef(rng)}
    if name == "muladd":
        return {"a": draw_signal(rng), "b": draw_coef(rng, signed=True), "c": draw_signal(rng)}
    if name == "onepole":
        return {"x": draw_signal(rng), "k": draw_coef(rng), "y1": draw_signal(rng)}
    if name == "phase_acc":
        dp = draw_dp(rng)
        if rng.below(2):                 # wrap bucket: phase in [1 - dp, 1), so s >= 1 (almost always)
            u = Fraction(rng.below(1 << 20) + 1, 1 << 20)
            phase = v3.floor_f32(1 - v3.f32_value(dp) * u)
        else:
            phase = draw_phase(rng)
        return {"dp": dp, "phase": phase}
    if name == "phase_u32":
        dp = rng.below(0x1999999A)       # < 0.1 * 2^32
        if rng.below(2):
            phase = ((1 << 32) - rng.below(2 * dp + 1)) % (1 << 32)   # near wrap
        else:
            phase = rng.below(1 << 32)
        return {"dp": dp, "phase": phase}
    if name in ("graph_att_mix", "graph_att_mix_const"):
        d = {"in1": draw_signal(rng), "att1": draw_coef(rng, signed=True),
             "in2": draw_signal(rng), "att2": draw_coef(rng, signed=True)}
        if name == "graph_att_mix":
            d["level"] = draw_coef(rng)
        return d
    if name == "graph_fb_comb":
        return {"x": draw_signal(rng), "g": draw_coef(rng, signed=True), "z": draw_signal(rng)}
    raise ValueError(name)


def gen_kernels(seed, count):
    rows = fixed_kernel_rows()
    seen = {(r["kernel"], tuple(r["inputs"].values())) for r in rows}
    rng = SplitMix64(seed)
    out = []
    while len(out) < count:
        name = KERNEL_NAMES[len(out) % len(KERNEL_NAMES)]      # round robin
        inputs = {k: v3.fmt_hex(v) for k, v in draw_kernel_inputs(rng, name).items()}
        key = (name, tuple(inputs.values()))
        if key in seen:
            continue
        seen.add(key)
        out.append(kernel_row(name, inputs))
    return rows + out


def generate(seed, count, mode):
    if mode not in MODES:
        raise ValueError(f"mode must be one of {sorted(MODES)}")
    if isinstance(seed, bool) or not (0 <= seed <= M64):
        raise ValueError("seed must be in [0, 2^64)")
    if not (0 <= count <= MAX_COUNT):
        raise ValueError(f"count must be in [0, {MAX_COUNT}]")
    return gen_ops(seed, count) if mode == "ops" else gen_kernels(seed, count)


def render(mode, rows):
    schema, m = MODES[mode]
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows)
    return '{"schema":"' + schema + '","mode":"' + m + '","rows":[\n' + body + "]}\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--count", type=int, required=True)
    p.add_argument("--mode", choices=sorted(MODES), required=True)
    a = p.parse_args(argv)
    try:
        text = render(a.mode, generate(a.seed, a.count, a.mode))
    except ValueError as e:
        p.error(str(e))
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
