#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.4 (DOMAIN_V4.md, V4-KERNELS.md).

Usage:
  python3 oracle/generate_v4.py --seed 21065 --count 1024 --mode ops     > ops.json
  python3 oracle/generate_v4.py --seed 21065 --count 1024 --mode kernels > kernels.json

mode ops:     lab.v4ops.v1, rows {op, xm, ym, xa, ya, status_in, result,
              status_out[, error]}; result = {"m"|"a"|"s": hex8}
mode kernels: lab.v4kernels.v1, rows {kernel, inputs, out, state, steps,
              status_out_00000, status_out_7ffff[, error]}
Rejected rows carry null results and error = "unsupported_number".
Algorithm and fixed rows: oracle/ORACLE.md (contract v0.4 section).
"""
import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import v3_exact as v3  # noqa: E402
import v4_exact as v4  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)
import generate_v3 as g3  # noqa: E402  (v0.3.1 operand drawers, unchanged)

MODES = {"ops": ("lab.v4ops.v1", "v4-ops"), "kernels": ("lab.v4kernels.v1", "v4-kernels")}
OP_NAMES = tuple(v4.OPS)
KERNEL_NAMES = tuple(v4.KERNELS)
f32_bits = g3.f32_bits
SIGN = 0x80000000

# ------------------------------------------------------------------ fixed rows
# (op, xm, ym, xa, ya, expect, note). expect: {"m"/"a"/"s": hex} or
# "reject:<class>" with the v4_exact class ('+'-joined failing components).
# Hand-derived (ORACLE.md); each row is emitted with status_in 00000 and 7ffff.
FIXED_OPS = [
    ("mf_mul_add", "3f800000", "40000000", "3f800000", "40400000",
     {"m": "40000000", "a": "40800000"}, "1*2 || 1+3"),
    ("mf_mul_add", "bf800000", "40000000", "3f800000", "c0400000",
     {"m": "c0000000", "a": "c0000000"}, "-1*2 || 1-3: mn = an = 1"),
    ("mf_mul_add", "3fc00000", "3f800001", "3f800000", "33800000",
     {"m": "3fc00002", "a": "3f800000"}, "mul tie up to even || 1+2^-24 tie down to even"),
    ("mf_mul_add", "00000000", "3f800000", "40000000", "3f800000",
     {"m": "00000000", "a": "40400000"}, "+0 product (mn = 0) || 2+1"),
    ("mf_mul_add", "00000000", "bf800000", "40000000", "3f800000", "reject:m:neg_zero",
     "only m out: +0*-1"),
    ("mf_mul_add", "3f800000", "40000000", "3f800000", "bf800000", "reject:a:zero", "only a out: 1-1"),
    ("mf_mul_add", "7f7fffff", "40000000", "3f800000", "3f800000", "reject:m:overflow", "only m out: MAX*2"),
    ("mf_mul_add", "3f800000", "3f800000", "7f7fffff", "7f7fffff", "reject:a:overflow", "only a out: MAX+MAX"),
    ("mf_mul_add", "3f800000", "3f800000", "3f800000", "7fc00000", "reject:a:operand", "only a out: NaN"),
    ("mf_mul_add", "80000000", "3f800000", "3f800000", "3f800000", "reject:m:operand", "only m out: -0"),
    ("mf_mul_add", "7f7fffff", "40000000", "3f800000", "bf800000", "reject:m:overflow+a:zero",
     "both out"),
    ("mf_mul_sub", "40400000", "40400000", "40a00000", "40400000",
     {"m": "41100000", "a": "40000000"}, "3*3 || 5-3"),
    ("mf_mul_sub", "3f000000", "3f000000", "3f800000", "40000000",
     {"m": "3e800000", "a": "bf800000"}, "0.5*0.5 || 1-2: an = 1"),
    ("mf_mul_sub", "3f800000", "00000000", "3f800000", "b3800000",
     {"m": "00000000", "a": "3f800000"}, "1*+0 || 1-(-2^-24) tie down to even"),
    ("mf_mul_sub", "3f800000", "3f800000", "40000000", "40000000", "reject:a:zero", "only a out: 2-2"),
    ("mf_mul_sub", "3f000000", "00800000", "3f800000", "3f000000", "reject:m:tiny", "only m out: 2^-127"),
    ("mf_mul_sub", "3f800000", "3f800000", "00c00000", "00800000", "reject:a:tiny",
     "only a out: 1.5*2^-126 - 2^-126 = 2^-127"),
    ("addsub_f32", "-", "-", "40000000", "3f800000", {"a": "40400000", "s": "3f800000"}, "2+1, 2-1"),
    ("addsub_f32", "-", "-", "3f800000", "40000000", {"a": "40400000", "s": "bf800000"},
     "an-OR: sum > 0, difference < 0 -> an = 1"),
    ("addsub_f32", "-", "-", "bf800000", "c0000000", {"a": "c0400000", "s": "3f800000"},
     "an-OR: sum < 0, difference > 0 -> an = 1"),
    ("addsub_f32", "-", "-", "c0000000", "3f800000", {"a": "bf800000", "s": "c0400000"}, "both negative"),
    ("addsub_f32", "-", "-", "00000000", "3f800000", {"a": "3f800000", "s": "bf800000"}, "+0 +- 1"),
    ("addsub_f32", "-", "-", "3f800000", "00000000", {"a": "3f800000", "s": "3f800000"}, "1 +- +0"),
    ("addsub_f32", "-", "-", "3f800000", "33800000", {"a": "3f800000", "s": "3f7fffff"},
     "1+2^-24 tie down to even; 1-2^-24 exact"),
    ("addsub_f32", "-", "-", "3f800000", "bf800000", "reject:a:zero", "only a out: 1+(-1)"),
    ("addsub_f32", "-", "-", "3f800000", "3f800000", "reject:s:zero", "only s out: 1-1"),
    ("addsub_f32", "-", "-", "7f7fffff", "7f7ffffe", "reject:a:overflow", "only a out; s = 2^104"),
    ("addsub_f32", "-", "-", "7f7fffff", "ff7ffffe", "reject:s:overflow", "only s out; a = 2^104"),
    ("addsub_f32", "-", "-", "00c00000", "80800000", "reject:a:tiny", "only a out: sum 2^-127"),
    ("addsub_f32", "-", "-", "00000000", "00000000", "reject:a:zero+s:zero", "both zero"),
    ("addsub_f32", "-", "-", "80000000", "3f800000", "reject:a:operand+s:operand", "-0 operand"),
    ("mf_mul_addsub", "40000000", "40400000", "40000000", "3f800000",
     {"m": "40c00000", "a": "40400000", "s": "3f800000"}, "2*3 || 2+1 || 2-1"),
    ("mf_mul_addsub", "40000000", "40400000", "3f800000", "40000000",
     {"m": "40c00000", "a": "40400000", "s": "bf800000"}, "an-OR: sum > 0, difference < 0"),
    ("mf_mul_addsub", "00000000", "00000000", "bf800000", "c0000000",
     {"m": "00000000", "a": "c0400000", "s": "3f800000"}, "+0*+0 || an-OR: sum < 0, difference > 0"),
    ("mf_mul_addsub", "3fc00000", "3f800001", "3f800000", "33800000",
     {"m": "3fc00002", "a": "3f800000", "s": "3f7fffff"}, "mul tie || add tie"),
    ("mf_mul_addsub", "bf800000", "00000000", "40000000", "3f800000", "reject:m:neg_zero", "only m out"),
    ("mf_mul_addsub", "3f800000", "3f800000", "3f800000", "bf800000", "reject:a:zero", "only a out"),
    ("mf_mul_addsub", "3f800000", "3f800000", "40000000", "40000000", "reject:s:zero", "only s out"),
    ("mf_mul_addsub", "3f800000", "3f800000", "00c00000", "00800000", "reject:s:tiny",
     "only s out: 2^-127; a = 2.5*2^-126 = 01200000"),
    ("mf_mul_addsub", "3f800000", "3f800000", "00c00000", "80800000", "reject:a:tiny", "only a out"),
]

# Explicit hand-derived statuses for some fixed op rows: (index in FIXED_OPS,
# status_in) -> status_out. Bits: az 1, an 4, af 40, mn 80; MUL ASTAT 780.
FIXED_OP_STATUS = {
    (0, "00000"): "00040", (0, "7ffff"): "7f840",
    (1, "00000"): "000c4", (1, "7ffff"): "7f8c4",
    (3, "00000"): "00040", (3, "7ffff"): "7f840",
    (17, "00000"): "00040", (17, "7ffff"): "7ffc0",     # addsub: MUL ASTAT unchanged
    (18, "00000"): "00044", (18, "7ffff"): "7ffc4",
    (19, "00000"): "00044", (19, "7ffff"): "7ffc4",
    (32, "00000"): "00044", (32, "7ffff"): "7f844",
}

# (kernel, {slot: hex}, expect out dict or "reject:<class>", steps or None,
#  (status_out_00000, status_out_7ffff) or None, note)
FIXED_KERNELS = [
    ("mf_mac3", {"a": "3f800000", "b": "40000000", "c": "40400000", "d": "40800000", "e": "40a00000"},
     {"out": "41980000"}, 11, ("00040", "7f840"), "1*2 + 5 + 3*4 = 19"),
    ("mf_mac3", {"a": "3f800000", "b": "00000000", "c": "40000000", "d": "40000000", "e": "3f800000"},
     {"out": "40a00000"}, 11, None, "p1 = +0: t = 1, o = 1 + 4"),
    ("mf_mac3", {"a": "3f800000", "b": "40000000", "c": "bf800000", "d": "00000000", "e": "3f800000"},
     "reject:mf[m:neg_zero]", None, None, "p2 = -1 * +0 inside the multifunction"),
    ("mf_mac3", {"a": "3f800000", "b": "40000000", "c": "3f800000", "d": "3f800000", "e": "c0000000"},
     "reject:mf[a:zero]", None, None, "t = 2 + (-2) inside the multifunction"),
    ("mf_mac3", {"a": "3f800000", "b": "3f800000", "c": "bf800000", "d": "40000000", "e": "3f800000"},
     "reject:o:zero", None, None, "t = 2, p2 = -2: final zero sum"),
    ("mf_mac3_sub", {"a": "3f800000", "b": "40000000", "c": "40400000", "d": "40800000", "e": "40a00000"},
     {"out": "41100000"}, 11, ("00040", "7f840"), "(2 - 5) + 12 = 9"),
    ("mf_mac3_sub", {"a": "3f800000", "b": "40000000", "c": "40400000", "d": "40800000", "e": "40000000"},
     "reject:mf[a:zero]", None, None, "t = 2 - 2"),
    ("mf_mac3_sub", {"a": "3f800000", "b": "40000000", "c": "3f800000", "d": "3f800000", "e": "40400000"},
     "reject:o:zero", None, None, "t = 2 - 3 = -1, p2 = 1: final zero sum"),
    ("midside", {"l": "3f800000", "r": "40000000"}, {"mid": "40400000", "side": "bf800000"}, 6,
     ("00044", "7ffc4"), "an-OR, MUL unchanged"),
    ("midside", {"l": "40400000", "r": "3f800000"}, {"mid": "40800000", "side": "40000000"}, 6,
     ("00040", "7ffc0"), "both positive"),
    ("midside", {"l": "00000000", "r": "3f800000"}, {"mid": "3f800000", "side": "bf800000"}, 6, None, "l = +0"),
    ("midside", {"l": "3f800000", "r": "3f800000"}, "reject:mf[s:zero]", None, None, "l = r"),
    ("midside", {"l": "3f800000", "r": "bf800000"}, "reject:mf[a:zero]", None, None, "l = -r"),
    ("ms_gain", {"l": "40000000", "r": "3f800000", "x": "3f800000", "g": "3f000000"},
     {"mid": "40400000", "side": "3f800000", "y": "3f000000"}, 9, ("00040", "7f840"), "plain"),
    ("ms_gain", {"l": "40000000", "r": "3f800000", "x": "3f800000", "g": "00000000"},
     {"mid": "40400000", "side": "3f800000", "y": "00000000"}, 9, None, "g = +0, x > 0"),
    ("ms_gain", {"l": "40000000", "r": "3f800000", "x": "bf800000", "g": "00000000"},
     "reject:mf[m:neg_zero]", None, None, "g = +0, x < 0"),
    ("ms_gain", {"l": "40000000", "r": "40000000", "x": "3f800000", "g": "3f000000"},
     "reject:mf[s:zero]", None, None, "l = r"),
    ("clip_hi", {"x": "3f800000", "lim": "40000000"}, {"out": "3f800000"}, 8, ("00044", "7ffc4"),
     "x < lim: jump taken, PASS suppressed, COMP flags"),
    ("clip_hi", {"x": "40400000", "lim": "40000000"}, {"out": "40000000"}, 9, ("00040", "7ffc0"),
     "x > lim: PASS lim"),
    ("clip_hi", {"x": "3f800000", "lim": "3f800000"}, {"out": "3f800000"}, 8, ("00041", "7ffc1"),
     "x = lim: LE via az"),
    ("clip_hi", {"x": "3f800000", "lim": "00000000"}, {"out": "00000000"}, 9, ("00041", "7ffc1"),
     "PASS +0: az = 1"),
    ("clip_hi", {"x": "bf800000", "lim": "00000000"}, {"out": "bf800000"}, 8, None, "x < +0"),
    ("clip_hi", {"x": "7fc00000", "lim": "3f800000"}, "reject:comp:operand", None, None, "NaN x"),
    ("clip_hi", {"x": "3f800000", "lim": "80000000"}, "reject:comp:operand", None, None, "-0 lim"),
    ("clip_lo_gain", {"x": "3f800000", "floor": "00000000", "h": "40000000"}, {"out": "40000000"}, 10,
     ("00040", "7f840"), "x >= floor: v = x"),
    ("clip_lo_gain", {"x": "bf800000", "floor": "00000000", "h": "40000000"}, {"out": "00000000"}, 11,
     ("00041", "7f841"), "x < floor: v = PASS +0 (az = 1), o = +0 * 2"),
    ("clip_lo_gain", {"x": "3f800000", "floor": "bf800000", "h": "00000000"}, {"out": "00000000"}, 10,
     None, "taken; floor * +0 would be -0 but PASS floor is skipped"),
    ("clip_lo_gain", {"x": "bf800000", "floor": "00000000", "h": "00000000"}, {"out": "00000000"}, 11,
     None, "not taken; x * +0 would be -0 but v = floor"),
    ("clip_lo_gain", {"x": "3f800000", "floor": "ff7fffff", "h": "40000000"}, {"out": "40000000"}, 10,
     None, "taken; floor * 2 would overflow"),
    ("clip_lo_gain", {"x": "bf800000", "floor": "c0000000", "h": "00000000"}, "reject:o:neg_zero", None,
     None, "taken path: x * +0 = -0"),
    ("clip_lo_gain", {"x": "3f800000", "floor": "7f7fffff", "h": "40000000"}, "reject:o:overflow", None,
     None, "not-taken path: MAX * 2"),
    ("clip_lo_gain", {"x": "3f800000", "floor": "3f800000", "h": "3f000000"}, {"out": "3f000000"}, 10,
     None, "x = floor: GE"),
    ("repeat_gain", {"x": "3f800000", "g": "40000000", "n": "00000001"}, {"out": "40000000"}, 11,
     ("00009", "7f809"), "n = 1: last add_i32 az = ac = 1, af = 0"),
    ("repeat_gain", {"x": "3f800000", "g": "40000000", "n": "00000003"}, {"out": "41000000"}, 19, None, "2^3"),
    ("repeat_gain", {"x": "3f800000", "g": "40000000", "n": "00000008"}, {"out": "43800000"}, 39, None, "2^8"),
    ("repeat_gain", {"x": "40800000", "g": "3f000000", "n": "00000002"}, {"out": "3f800000"}, 15, None,
     "4 * 0.5^2"),
    ("repeat_gain", {"x": "c0000000", "g": "3f000000", "n": "00000001"}, {"out": "bf800000"}, 11,
     ("00089", "7f889"), "negative product: mn = 1"),
    ("repeat_gain", {"x": "00000000", "g": "3f000000", "n": "00000008"}, {"out": "00000000"}, 39, None,
     "+0 stays +0"),
    ("repeat_gain", {"x": "bf800000", "g": "00000000", "n": "00000001"}, "reject:y1:neg_zero", None, None,
     "-1 * +0"),
    ("repeat_gain", {"x": "7e800000", "g": "40000000", "n": "00000001"}, {"out": "7f000000"}, 11, None,
     "2^126 * 2 = 2^127; a 2nd product (not executed) would overflow"),
    ("repeat_gain", {"x": "7e800000", "g": "40000000", "n": "00000002"}, "reject:y2:overflow", None, None,
     "2^128 on iteration 2"),
    ("phase_wrap", {"phase": "3e800000", "dp": "3e800000"}, {"out": "3f000000"}, 9, ("00044", "7ffc4"),
     "s = 0.5 < 1: jump taken, subtraction suppressed"),
    ("phase_wrap", {"phase": "3f600000", "dp": "3e800000"}, {"out": "3e000000"}, 10, ("00040", "7ffc0"),
     "s = 1.125: o = 0.125"),
    ("phase_wrap", {"phase": "3f400000", "dp": "3e800000"}, "reject:t:zero", None, None,
     "s = 1.0: zero difference"),
    ("phase_wrap", {"phase": "00000000", "dp": "3dcccccd"}, {"out": "3dcccccd"}, 9, None, "phase = +0"),
    ("phase_wrap", {"phase": "3f7fffff", "dp": "3dcccccd"}, {"out": "3dccccc0"}, 10, None,
     "v3 wrap example"),
    ("phase_wrap", {"phase": "be800000", "dp": "3e800000"}, "reject:s:zero", None, None, "phase = -dp"),
]


def _got(fn):
    try:
        return fn()
    except v3.Rejected as e:
        return "reject:" + e.cls


def _check(expect, got, what):
    if got != expect:
        raise AssertionError(f"fixed row {what}: expected {expect}, got {got}")


# ------------------------------------------------------------------ op rows

def parse_opnd(s):
    return None if s == "-" else v3.parse_hex(s)


def op_row(op, xm, ym, xa, ya, st):
    row = {"op": op, "xm": xm, "ym": ym, "xa": xa, "ya": ya, "status_in": v3.fmt_status(st)}
    try:
        r, so = v4.OPS[op](parse_opnd(xm), parse_opnd(ym), v3.parse_hex(xa), v3.parse_hex(ya), st)
        row["result"] = {k: v3.fmt_hex(r[k]) for k in v4.RESULT_KEYS[op]}
        row["status_out"] = v3.fmt_status(so)
    except v3.Rejected as e:
        row.update(result=None, status_out=None, error=e.error)
    return row


def fixed_op_rows():
    rows = []
    for idx, (op, xm, ym, xa, ya, expect, _) in enumerate(FIXED_OPS):
        if (op == "addsub_f32") != (xm == "-" and ym == "-"):
            raise AssertionError(f"fixed op row {idx}: multiplier operands")

        def res(op=op, xm=xm, ym=ym, xa=xa, ya=ya):
            r, _ = v4.OPS[op](parse_opnd(xm), parse_opnd(ym), v3.parse_hex(xa), v3.parse_hex(ya), 0)
            return {k: v3.fmt_hex(r[k]) for k in v4.RESULT_KEYS[op]}
        _check(expect, _got(res), idx)
        for st in (0, v3.ALL):
            row = op_row(op, xm, ym, xa, ya, st)
            want = FIXED_OP_STATUS.get((idx, row["status_in"]))
            if want is not None:
                _check(want, row["status_out"], f"{idx} status")
            rows.append(row)
    return rows


def ok(fn, x, y):
    try:
        fn(x, y, 0)
        return True
    except v3.Rejected:
        return False


def mul_ok(x, y):
    return ok(v3.mul_f32, x, y)


def add_ok(x, y):
    return ok(v3.add_f32, x, y)


def sub_ok(x, y):
    return ok(v3.sub_f32, x, y)


def draw_mul_kind(rng, kind):
    """(xm, ym) of the requested kind: ok, bad, tie or zero (+0 product in domain)."""
    if kind == "tie":
        return g3.tie_mul(rng, rng.between(-60, 60), rng.between(-60, 60), rng.below(2), rng.below(2))
    if kind == "zero":
        o = 0 if rng.below(8) == 0 else f32_bits(0, rng.between(-126, 127), rng.below(1 << 23))
        return (0, o) if rng.below(2) else (o, 0)
    while True:
        x, y = g3.draw_mul(rng)
        if mul_ok(x, y) == (kind == "ok"):
            return x, y


def norm(rng, lo=-100, hi=100, sign=None):
    return f32_bits(rng.below(2) if sign is None else sign, rng.between(lo, hi), rng.below(1 << 23))


def draw_alu_kind(rng, op, kind):
    """(xa, ya) for a single add or sub component: ok, bad or tie."""
    fn = v3.add_f32 if op == "add" else v3.sub_f32
    while True:
        if kind == "tie":
            x = norm(rng)
            y = g3.tie_partner(rng, x)
            if op == "sub":
                y ^= SIGN                    # x - (-y) = x + y
            if ok(fn, x, y) and v3.is_tie(v3.f32_value(x) + v3.f32_value(y if op == "add" else y ^ SIGN)):
                return x, y
            continue
        x, y = g3.draw_addsub(rng, "add_f32" if op == "add" else "sub_f32")
        if ok(fn, x, y) == (kind == "ok"):
            return x, y


def draw_dual_kind(rng, kind):
    """(xa, ya) for a dual add/subtract: ok, a_bad, s_bad, tie, anor (an-OR matters)."""
    while True:
        c = rng.below(4)
        if kind == "ok":
            x, y = g3.draw_addsub(rng, "add_f32")
        elif kind == "tie":
            x = norm(rng)
            y = g3.tie_partner(rng, x)
            if rng.below(2):
                y ^= SIGN                    # tie in the difference instead
        elif kind == "anor":                 # |y| > |x|: sign(x+y) = sign(y) != sign(x-y)
            Ex = rng.between(-100, 100)
            x = norm(rng, Ex, Ex)
            y = norm(rng, Ex, min(127, Ex + rng.between(0, 30)))
            if (y & 0x7FFFFFFF) <= (x & 0x7FFFFFFF):
                continue
        elif kind in ("a_bad", "s_bad"):
            flip = SIGN if kind == "a_bad" else 0      # a_bad: opposite signs cancel in the sum
            if c == 0:                        # zero
                x = norm(rng)
                y = x ^ flip
            elif c == 1:                      # overflow
                x = norm(rng, 127, 127)
                y = norm(rng, 126, 127, sign=(x >> 31) ^ (1 if kind == "s_bad" else 0))
            elif c == 2:                      # tiny: |x| and |y| in [2^-126, 2^-125)
                x = norm(rng, -126, -126)
                y = norm(rng, -126, -126, sign=(x >> 31) ^ (1 if kind == "a_bad" else 0))
            else:
                x, y = g3.draw_addsub(rng, "add_f32")
        else:
            raise ValueError(kind)
        a, s = add_ok(x, y), sub_ok(x, y)
        want = {"ok": (True, True), "tie": (True, True), "anor": (True, True),
                "a_bad": (False, True), "s_bad": (True, False)}[kind]
        if (a, s) != want:
            continue
        if kind == "tie" and not (v3.is_tie(v3.f32_value(x) + v3.f32_value(y))
                                  or v3.is_tie(v3.f32_value(x) - v3.f32_value(y))):
            continue
        if kind == "anor":
            ra, _ = v3.add_f32(x, y, 0)
            rs, _ = v3.sub_f32(x, y, 0)
            if ra >> 31 == rs >> 31:
                continue
        return x, y


# Per-op bucket tables (of 16): (mul kind or None, alu kind).
BUCKETS = {
    "mf_mul_add": ["ok/ok"] * 4 + ["tie/ok"] * 2 + ["ok/tie", "zero/ok", "zero/ok", "tie/tie",
                                                    "bad/ok", "bad/ok", "bad/ok", "ok/bad", "ok/bad", "ok/bad"],
    "addsub_f32": ["-/ok"] * 5 + ["-/tie", "-/tie", "-/anor", "-/anor", "-/a_bad", "-/a_bad", "-/a_bad",
                                  "-/s_bad", "-/s_bad", "-/s_bad", "-/any"],
    "mf_mul_addsub": ["ok/ok"] * 3 + ["tie/ok", "zero/ok", "ok/tie", "ok/anor", "zero/anor", "bad/ok",
                                      "bad/ok", "ok/a_bad", "ok/a_bad", "ok/s_bad", "ok/s_bad", "any/any",
                                      "tie/anor"],
}
BUCKETS["mf_mul_sub"] = BUCKETS["mf_mul_add"]


def draw_status(rng):
    c = rng.below(4)
    return 0 if c == 0 else v3.ALL if c == 1 else rng.below(1 << 19)


def draw_op(rng, op):
    st = draw_status(rng)
    mk, ak = BUCKETS[op][rng.below(16)].split("/")
    if mk == "-":
        xm = ym = None
    elif mk == "any":
        xm, ym = g3.draw_mul(rng)
    else:
        xm, ym = draw_mul_kind(rng, mk)
    if ak == "any":
        xa, ya = g3.draw_addsub(rng, "add_f32")
    elif op in ("mf_mul_add", "mf_mul_sub"):
        xa, ya = draw_alu_kind(rng, "add" if op == "mf_mul_add" else "sub", ak)
    else:
        xa, ya = draw_dual_kind(rng, ak)
    h = (lambda v: "-" if v is None else v3.fmt_hex(v))
    return op, h(xm), h(ym), h(xa), h(ya), st


def gen_ops(seed, count):
    rows = fixed_op_rows()
    seen = {(r["op"], r["xm"], r["ym"], r["xa"], r["ya"], r["status_in"]) for r in rows}
    rng = SplitMix64(seed)
    out = []
    while len(out) < count:
        op, xm, ym, xa, ya, st = draw_op(rng, OP_NAMES[len(out) % len(OP_NAMES)])   # round robin
        key = (op, xm, ym, xa, ya, v3.fmt_status(st))
        if key in seen:
            continue
        seen.add(key)
        out.append(op_row(op, xm, ym, xa, ya, st))
    return rows + out


# ------------------------------------------------------------------ kernel rows

def kernel_row(name, inputs):
    row = {"kernel": name, "inputs": dict(inputs)}
    try:
        r = v4.run_kernel(name, {k: v3.parse_hex(v) for k, v in inputs.items()})
        row.update(out={k: v3.fmt_hex(v) for k, v in r["out"].items()},
                   state={k: v3.fmt_hex(v) for k, v in r["state"].items()},
                   steps=r["steps"],
                   status_out_00000=v3.fmt_status(r["st0"]), status_out_7ffff=v3.fmt_status(r["st1"]))
    except v3.Rejected as e:
        row.update(out=None, state=None, steps=None, status_out_00000=None, status_out_7ffff=None,
                   error=e.error)
    return row


def fixed_kernel_rows():
    rows = []
    for idx, (name, inputs, expect, steps, sts, _) in enumerate(FIXED_KERNELS):
        bits = {k: v3.parse_hex(v) for k, v in inputs.items()}
        _check(expect, _got(lambda: {k: v3.fmt_hex(v) for k, v in v4.run_kernel(name, bits)["out"].items()}),
               f"kernel {idx}")
        row = kernel_row(name, inputs)
        if steps is not None:
            _check(steps, row["steps"], f"kernel {idx} steps")
        if sts is not None:
            _check(sts, (row["status_out_00000"], row["status_out_7ffff"]), f"kernel {idx} status")
        rows.append(row)
    return rows


draw_signal, draw_coef, draw_dp, draw_phase = g3.draw_signal, g3.draw_coef, g3.draw_dp, g3.draw_phase
INVALID = (0x80000000, 0x7FC00000, 0x7F800000, 0xFF800000, 0x00000001, 0x807FFFFF)


def nonzero_signal(rng):
    while True:
        v = draw_signal(rng)
        if v:
            return v


def mul_val(x, y):
    return v3.mul_f32(x, y, 0)[0]


def add_val(x, y):
    return v3.add_f32(x, y, 0)[0]


def sub_val(x, y):
    return v3.sub_f32(x, y, 0)[0]


def tie_pair(rng, signed=True):
    return g3.tie_mul(rng, rng.between(-20, 2), rng.between(-24, -1), rng.below(2),
                      rng.below(2) if signed else 0)


def draw_mac3(rng, sub):
    d = {"a": draw_signal(rng), "b": draw_coef(rng, signed=True), "c": draw_signal(rng),
         "d": draw_coef(rng, signed=True), "e": draw_signal(rng)}
    c = rng.below(16)
    if c in (7, 8):                           # +0 product (in domain)
        if rng.below(2):
            d["b"], d["a"] = 0, d["a"] & 0x7FFFFFFF
        else:
            d["d"], d["c"] = 0, d["c"] & 0x7FFFFFFF
    elif c == 9:                              # p2 tie (multiplier component)
        d["c"], d["d"] = tie_pair(rng)
    elif c == 10:                             # t tie (ALU component)
        d["a"], d["b"] = nonzero_signal(rng), d["b"] or 0x3F000000
        p1 = mul_val(d["a"], d["b"]) if mul_ok(d["a"], d["b"]) else 0x3F800000
        if p1:
            y = g3.tie_partner(rng, p1)
            d["e"] = y ^ SIGN if sub else y
    elif c == 11:                             # m component out of domain
        if rng.below(2):
            d["d"], d["c"] = 0, nonzero_signal(rng) | SIGN          # -x * +0
        else:
            d["d"] = INVALID[rng.below(len(INVALID))]
    elif c == 12:                             # a component out of domain
        if rng.below(4) and mul_ok(d["a"], d["b"]):
            p1 = mul_val(d["a"], d["b"])
            if p1:
                d["e"] = p1 if sub else p1 ^ SIGN                     # t = 0
            else:
                d["e"] = 0                                            # +0 op +0 = 0
        else:
            d["e"] = INVALID[rng.below(len(INVALID))]
    elif c == 13:                             # final o = t + p2 = 0
        if mul_ok(d["a"], d["b"]):
            p1 = mul_val(d["a"], d["b"])
            fn = v3.sub_f32 if sub else v3.add_f32
            if ok(fn, p1, d["e"]):
                t = fn(p1, d["e"], 0)[0]
                d["c"], d["d"] = t ^ SIGN, 0x3F800000
    return d


def draw_midside(rng):
    d = {"l": draw_signal(rng), "r": draw_signal(rng)}
    c = rng.below(16)
    if c == 8:
        d["l" if rng.below(2) else "r"] = 0
    elif c == 9:                              # tie in mid or side
        d["l"] = nonzero_signal(rng)
        y = g3.tie_partner(rng, d["l"])
        d["r"] = y ^ SIGN if rng.below(2) else y
    elif c == 10:                             # an-OR: |r| > |l|
        lo, hi = sorted((nonzero_signal(rng), nonzero_signal(rng)), key=lambda v: v & 0x7FFFFFFF)
        d["l"], d["r"] = lo, hi
    elif c == 11:
        d["l"] = nonzero_signal(rng)
        d["r"] = d["l"] ^ SIGN                # mid = 0
    elif c == 12:
        d["l"] = nonzero_signal(rng)
        d["r"] = d["l"]                       # side = 0
    elif c == 13:
        if rng.below(2):
            d["l"] = d["r"] = 0
        else:
            d["l" if rng.below(2) else "r"] = INVALID[rng.below(len(INVALID))]
    return d


def draw_ms_gain(rng):
    d = {"l": draw_signal(rng), "r": draw_signal(rng), "x": draw_signal(rng), "g": draw_coef(rng, signed=True)}
    c = rng.below(16)
    if c in (7, 8):                           # y = +0
        d["g"] = 0
        d["x"] = 0 if rng.below(8) == 0 else d["x"] & 0x7FFFFFFF
    elif c == 9:
        d["x"], d["g"] = tie_pair(rng)
    elif c == 10:                             # m out
        if rng.below(2):
            d["g"], d["x"] = 0, nonzero_signal(rng) | SIGN
        else:
            d["g"] = INVALID[rng.below(len(INVALID))]
    elif c == 11:                             # a out
        d["l"] = nonzero_signal(rng)
        d["r"] = d["l"] ^ SIGN
    elif c == 12:                             # s out
        d["l"] = nonzero_signal(rng)
        d["r"] = d["l"]
    elif c == 13:                             # mid/side tie
        d["l"] = nonzero_signal(rng)
        y = g3.tie_partner(rng, d["l"])
        d["r"] = y ^ SIGN if rng.below(2) else y
    return d


def draw_limit(rng):
    """Positive limit in [0.5, 10]."""
    E = rng.between(-1, 3)
    return f32_bits(0, E, rng.below(0x200001) if E == 3 else rng.below(1 << 23))


def ordered(rng, strict_gt):
    """(x, y) with x > y (strict_gt) or x < y, both signals, distinct."""
    while True:
        x, y = draw_signal(rng), draw_signal(rng)
        vx, vy = v3.f32_value(x), v3.f32_value(y)
        if vx == vy:
            continue
        return (x, y) if (vx > vy) == strict_gt else (y, x)


def draw_clip_hi(rng):
    c = rng.below(16)
    d = {"x": draw_signal(rng), "lim": draw_limit(rng)}
    if c in (6, 7):
        d["lim"] = d["x"]                     # equal: LE via az
    elif c in (2, 3, 8, 9, 10):
        d["x"], d["lim"] = ordered(rng, True)
    elif c == 11:
        d["x"], d["lim"] = ordered(rng, False)
    elif c == 12:
        d["lim"] = 0
    elif c == 13:
        d["x"] = 0
    elif c == 14:
        d["x" if rng.below(2) else "lim"] = INVALID[rng.below(len(INVALID))]
    elif c == 15:
        d["lim"] = draw_signal(rng)
    return d


def big(rng, lo, hi, sign=0):
    return f32_bits(sign, rng.between(lo, hi), rng.below(1 << 23))


def draw_clip_lo_gain(rng):
    c = rng.below(16)
    taken = rng.below(2) == 0
    d = {"x": draw_signal(rng), "floor": draw_signal(rng), "h": draw_coef(rng, signed=True)}
    if c in (5, 6):
        d["x"], d["floor"] = ordered(rng, True)
    elif c in (7, 8):
        d["x"], d["floor"] = ordered(rng, False)
    elif c == 9:                              # +0 gain; the skipped value would give -0
        d["h"] = 0
        if taken:
            d["x"], d["floor"] = nonzero_signal(rng) & 0x7FFFFFFF, nonzero_signal(rng) | SIGN
            if rng.below(4) == 0:
                d["x"] = 0
        else:
            d["x"], d["floor"] = nonzero_signal(rng) | SIGN, nonzero_signal(rng) & 0x7FFFFFFF
            if rng.below(4) == 0:
                d["floor"] = 0
    elif c == 10:                             # large gain; the skipped value would overflow
        d["h"] = big(rng, 100, 120)
        hv = (d["h"] >> 23) - 127
        if taken:
            d["x"], d["floor"] = draw_signal(rng), big(rng, 128 - hv, 127, sign=1)
        else:
            d["x"], d["floor"] = big(rng, 128 - hv, 127, sign=1), draw_signal(rng)
    elif c == 11:                             # rejected on the path taken: -0 product
        d["h"] = 0
        neg = nonzero_signal(rng) | SIGN
        twice = neg + (1 << 23)               # twice as negative
        # taken: x = neg >= floor = twice, x * +0 = -0; not taken: v = floor = neg
        d["x"], d["floor"] = (neg, twice) if taken else (twice, neg)
    elif c == 12:                             # rejected on the path taken: overflow
        d["h"] = big(rng, 100, 120)
        hv = (d["h"] >> 23) - 127
        if taken:
            d["x"], d["floor"] = big(rng, 128 - hv, 127), draw_signal(rng)
        else:
            d["x"], d["floor"] = draw_signal(rng), big(rng, 128 - hv, 127)
    elif c == 13:
        d["floor"] = d["x"]
    elif c == 14:
        k = ("x", "floor", "h")[rng.below(3)]
        d[k] = INVALID[rng.below(len(INVALID))]
    return d


def draw_repeat_gain(rng):
    n = rng.between(1, 8)
    c = rng.below(16)
    g = f32_bits(1 if rng.below(8) == 0 else 0, rng.between(-1, 0), rng.below(1 << 23))
    d = {"x": draw_signal(rng), "g": g, "n": n}
    if c == 7:
        d["x"], d["g"] = 0, g & 0x7FFFFFFF
    elif c == 8:                              # first product an exact tie
        d["x"], d["g"] = g3.tie_mul(rng, rng.between(-20, 3), rng.between(-1, 0), rng.below(2), 0)
    elif c in (9, 10):                        # g = 2^+-k: boundary after n (c = 9, in domain) or within n
        k = rng.between(1, 30)
        up = rng.below(2) == 0
        d["g"] = f32_bits(0, k if up else -k, 0)
        j = n if c == 9 else rng.between(1, n)        # last in-domain product index for c = 9
        if up:   # exponent of x such that x * 2^(k j) <= MAX < x * 2^(k (j + 1))
            ex = 127 - k * j - rng.between(0, k - 1)
            if c == 10:
                ex = 127 - k * j + rng.between(1, k)  # y_j overflows
        else:    # x * 2^(-k j) >= 2^-126 > x * 2^(-k (j + 1))
            ex = -126 + k * j + rng.between(0, k - 1)
            if c == 10:
                ex = -126 + k * j - rng.between(1, k)  # y_j is tiny
        if not -126 <= ex <= 127:
            ex = max(-126, min(127, ex))
        d["x"] = f32_bits(rng.below(2), ex, rng.below(1 << 23))
    elif c == 11:
        if rng.below(2):
            d["g"], d["x"] = 0, nonzero_signal(rng) | SIGN
        else:
            d["x"], d["g"] = 0, d["g"] | SIGN
    elif c == 12:
        d["x" if rng.below(2) else "g"] = INVALID[rng.below(len(INVALID))]
    return d


def draw_phase_wrap(rng):
    c = rng.below(16)
    dp = draw_dp(rng)
    if c < 6:                                 # s >= 1 (almost always)
        u = Fraction(rng.below(1 << 20) + 1, 1 << 20)
        phase = v3.floor_f32(1 - v3.f32_value(dp) * u)
    elif c < 12:
        phase = draw_phase(rng)
    elif c == 12:                             # s = 1 exactly: zero difference
        dp = f32_bits(0, -rng.between(1, 24), 0)
        phase = v3.floor_f32(1 - v3.f32_value(dp))
    elif c == 13:
        phase = 0
    elif c == 14:
        if rng.below(2):
            phase = dp ^ SIGN                 # zero sum
        else:
            phase = INVALID[rng.below(len(INVALID))]
    else:
        phase = 0x3F7FFFFF
    return {"phase": phase, "dp": dp}


DRAW = {
    "mf_mac3": lambda rng: draw_mac3(rng, False),
    "mf_mac3_sub": lambda rng: draw_mac3(rng, True),
    "midside": draw_midside,
    "ms_gain": draw_ms_gain,
    "clip_hi": draw_clip_hi,
    "clip_lo_gain": draw_clip_lo_gain,
    "repeat_gain": draw_repeat_gain,
    "phase_wrap": draw_phase_wrap,
}


def gen_kernels(seed, count):
    rows = fixed_kernel_rows()
    seen = {(r["kernel"], tuple(r["inputs"].values())) for r in rows}
    rng = SplitMix64(seed)
    out = []
    while len(out) < count:
        name = KERNEL_NAMES[len(out) % len(KERNEL_NAMES)]      # round robin
        d = DRAW[name](rng)
        slots = v4.KERNELS[name][0]
        inputs = {k: v3.fmt_hex(d[k]) for k in slots}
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
