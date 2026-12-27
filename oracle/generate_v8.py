#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.8 (DOMAIN_V8.md, V8-KERNELS.md).

Usage:
  python3 oracle/generate_v8.py --seed 21065 --count 1024 --mode ops     > ops.json
  python3 oracle/generate_v8.py --seed 21065 --count 1024 --mode kernels > kernels.json

mode ops:     lab.v8ops.v1, one row per executed v0.8 compute:
              {op, cond, rn, rx, ry, in, status_in,
               status, computed, result, status_out}.
mode kernels: lab.v8kernels.v1 (= lab.v7kernels.v1), the 4 V8 kernels.
Key meanings, fixed rows and the drawing: oracle/ORACLE.md (contract v0.8).
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import v3_exact as v3  # noqa: E402
import v8_exact as v8  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

MODES = {"ops": ("lab.v8ops.v1", "v8-ops"), "kernels": ("lab.v8kernels.v1", "v8-kernels")}
KERNEL_NAMES = tuple(v8.KERNELS)
SIGN, M32 = 0x80000000, 0xFFFFFFFF
# Seed tweak so the v8 streams are not the v3-v7 streams with the same seed.
SEED_XOR = 0x5638_0000_0000_0000
ROW_IN = ("op", "cond", "rn", "rx", "ry", "in", "status_in")
ROW_OUT = ("status", "computed", "result", "status_out")
CONDS = ("always", "eq", "ne", "lt", "ge", "le", "gt")
INVALID = (0x80000000, 0x7FC00000, 0x7F800000, 0xFF800000, 0x00000001, 0x807FFFFF, 0xFFC00000, 0x00400000)


def h8(a):
    return f"{a:08x}"


def f32(sign, e, mant=0):
    """Normal binary32 bits with unbiased exponent e (-126..127)."""
    if not -126 <= e <= 127:
        raise ValueError("exponent")
    return (sign << 31) | ((e + 127) << 23) | mant


def i32(v):
    return v & M32


# ------------------------------------------------------------------ op rows

def default_regs(op):
    used = v8.OPS[op][0]
    return {f: d for f, d in (("rn", 0), ("rx", 1), ("ry", 2)) if f in used}


def make_ins(op, x=0, y=0, st=0, cond="always", **regs):
    """Input part of a row. x, y are the values of rx and ry (y = x when
    rx = ry); unused fields default to 0, used ones to rn 0, rx 1, ry 2."""
    f = {"rn": 0, "rx": 0, "ry": 0}
    f.update(default_regs(op))
    f.update(regs)
    vals = {}
    for k, v in zip(v8.sources(op), (x, y)):
        idx = f[k]
        if idx <= 15 and f"R{idx}" not in vals:
            vals[f"R{idx}"] = h8(v)
    return {"op": op, "cond": cond, "rn": f["rn"], "rx": f["rx"], "ry": f["ry"], "in": vals,
            "status_in": v3.fmt_status(st)}


def op_row(inp):
    regs = {int(k[1:]): int(v, 16) for k, v in inp["in"].items()}
    row = dict(inp)
    try:
        o = v8.execute({k: inp[k] for k in ("op", "cond", "rn", "rx", "ry")}, regs,
                       v3.parse_status(inp["status_in"]))
    except v3.Rejected as e:
        row.update({"status": e.error}, **{k: None for k in ROW_OUT[1:]})
        return row
    row.update(status="ok", computed=o["computed"], result={k: h8(v) for k, v in o["result"].items()},
               status_out=v3.fmt_status(o["status"]))
    return row


US, UN = "unsupported_state", "unsupported_number"
NEG = i32  # readability: NEG(-5) = 0xfffffffb

# (note, make_ins args (op, x, y, st) + keyword overrides, expect (status, result R<rn> bits or None,
# status_out or None)). Hand-derived from DOMAIN_V8 sections 2-5; asserted when the rows are built.
# Status bits: az 1, av 2, an 4, ac 8, as 10, af 40; aos 2000; 7ffff keeps 7ff80 outside ALU ASTAT.
FIXED_OPS = [
    # sub_i32: AC = no borrow (x >= y unsigned)
    ("sub 5 - 3", ("sub_i32", 5, 3), ("ok", 2, "00008")),
    ("sub 3 - 5 borrow", ("sub_i32", 3, 5), ("ok", 0xFFFFFFFE, "00004")),
    ("sub 7 - 7", ("sub_i32", 7, 7), ("ok", 0, "00009")),
    ("sub -2^31 - 1 overflow", ("sub_i32", SIGN, 1), ("ok", 0x7FFFFFFF, "0200a")),
    ("sub (2^31-1) - (-1) overflow", ("sub_i32", 0x7FFFFFFF, M32), ("ok", SIGN, "02006")),
    ("sub 0 - (-2^31) overflow", ("sub_i32", 0, SIGN), ("ok", SIGN, "02006")),
    ("sub status 7ffff", ("sub_i32", 3, 5, v3.ALL), ("ok", 0xFFFFFFFE, "7ff84")),
    # add_ci_i32: both carries
    ("add_ci c 0", ("add_ci_i32", 1, 2, 0x00000), ("ok", 3, "00000")),
    ("add_ci c 1", ("add_ci_i32", 1, 2, 0x00008), ("ok", 4, "00000")),
    ("add_ci -1 + 0 + 1", ("add_ci_i32", M32, 0, 0x00008), ("ok", 0, "00009")),
    ("add_ci -1 + 0 + 0", ("add_ci_i32", M32, 0, 0x00000), ("ok", M32, "00004")),
    ("add_ci (2^31-1) + 0 + 1 overflow", ("add_ci_i32", 0x7FFFFFFF, 0, 0x00008), ("ok", SIGN, "02006")),
    ("add_ci -1 + -1 + 1", ("add_ci_i32", M32, M32, 0x00008), ("ok", M32, "0000c")),
    ("add_ci c from 7ffff", ("add_ci_i32", 1, 2, v3.ALL), ("ok", 4, "7ff80")),
    # sub_ci_i32: x + NOT y + c
    ("sub_ci 5 - 3, c 1", ("sub_ci_i32", 5, 3, 0x00008), ("ok", 2, "00008")),
    ("sub_ci 5 - 3, c 0", ("sub_ci_i32", 5, 3, 0x00000), ("ok", 1, "00008")),
    ("sub_ci 3 - 3, c 0", ("sub_ci_i32", 3, 3, 0x00000), ("ok", M32, "00004")),
    ("sub_ci 3 - 3, c 1", ("sub_ci_i32", 3, 3, 0x00008), ("ok", 0, "00009")),
    ("sub_ci -2^31 - 0 - 1 overflow", ("sub_ci_i32", SIGN, 0, 0x00000), ("ok", 0x7FFFFFFF, "0200a")),
    ("sub_ci 0 - 0, c 0", ("sub_ci_i32", 0, 0, 0x00000), ("ok", M32, "00004")),
    # comp_i32 (signed), no write
    ("comp 3 < 5", ("comp_i32", 3, 5), ("ok", None, "00004")),
    ("comp 5 = 5", ("comp_i32", 5, 5), ("ok", None, "00001")),
    ("comp -2^31 < 1 signed", ("comp_i32", SIGN, 1), ("ok", None, "00004")),
    ("comp 1 > -2^31", ("comp_i32", 1, SIGN), ("ok", None, "00000")),
    ("comp from 7ffff", ("comp_i32", 5, 5, v3.ALL), ("ok", None, "7ff81")),
    # pass, logic
    ("pass 0", ("pass_i32", 0), ("ok", 0, "00001")),
    ("pass -2^31", ("pass_i32", SIGN), ("ok", SIGN, "00004")),
    ("and", ("and_i32", 0xF0F0F0F0, 0x0FF00FF0), ("ok", 0x00F000F0, "00000")),
    ("or", ("or_i32", SIGN, 1), ("ok", 0x80000001, "00004")),
    ("xor x x", ("xor_i32", 0x12345678, 0x12345678), ("ok", 0, "00001")),
    ("not -1", ("not_i32", M32), ("ok", 0, "00001")),
    ("not 0", ("not_i32", 0), ("ok", M32, "00004")),
    ("logic from 7ffff", ("or_i32", 1, 2, v3.ALL), ("ok", 3, "7ff80")),
    # min, max (signed)
    ("min -2^31, 1", ("min_i32", SIGN, 1), ("ok", SIGN, "00004")),
    ("max -1, 1", ("max_i32", M32, 1), ("ok", 1, "00000")),
    ("max -1, -2", ("max_i32", M32, 0xFFFFFFFE), ("ok", M32, "00004")),
    ("min 0, 0x7fffffff", ("min_i32", 0, 0x7FFFFFFF), ("ok", 0, "00001")),
    # clip
    ("clip 5 by 3", ("clip_i32", 5, 3), ("ok", 3, "00000")),
    ("clip -5 by 3", ("clip_i32", NEG(-5), 3), ("ok", NEG(-3), "00004")),
    ("clip 2 by -3", ("clip_i32", 2, NEG(-3)), ("ok", 2, "00000")),
    ("clip -7 by -3", ("clip_i32", NEG(-7), NEG(-3)), ("ok", NEG(-3), "00004")),
    ("clip 3 by 3", ("clip_i32", 3, 3), ("ok", 3, "00000")),
    ("clip -3 by 3", ("clip_i32", NEG(-3), 3), ("ok", NEG(-3), "00004")),
    ("clip 0 by 0", ("clip_i32", 0, 0), ("ok", 0, "00001")),
    ("clip 5 by 0", ("clip_i32", 5, 0), ("ok", 0, "00001")),
    ("clip 2^31-1 by -(2^31-1)", ("clip_i32", 0x7FFFFFFF, 0x80000001), ("ok", 0x7FFFFFFF, "00000")),
    ("clip -2^31 by 1", ("clip_i32", SIGN, 1), (UN, None, None)),
    ("clip 1 by -2^31", ("clip_i32", 1, SIGN), (UN, None, None)),
    # float ABS / NEG / MIN / MAX
    ("abs -1", ("abs_f32", 0xBF800000), ("ok", 0x3F800000, "00050")),
    ("abs 1", ("abs_f32", 0x3F800000), ("ok", 0x3F800000, "00040")),
    ("abs +0", ("abs_f32", 0), ("ok", 0, "00041")),
    ("abs -1 from 7ffff", ("abs_f32", 0xBF800000, 0, v3.ALL), ("ok", 0x3F800000, "7ffd0")),
    ("abs -0", ("abs_f32", 0x80000000), (UN, None, None)),
    ("abs NaN", ("abs_f32", 0x7FC00000), (UN, None, None)),
    ("abs denormal", ("abs_f32", 0x00000001), (UN, None, None)),
    ("abs inf", ("abs_f32", 0xFF800000), (UN, None, None)),
    ("neg 1", ("neg_f32", 0x3F800000), ("ok", 0xBF800000, "00044")),
    ("neg -max", ("neg_f32", 0xFF7FFFFF), ("ok", 0x7F7FFFFF, "00040")),
    ("neg +0", ("neg_f32", 0), (UN, None, None)),
    ("neg -0", ("neg_f32", 0x80000000), (UN, None, None)),
    ("min 1, -1", ("min_f32", 0x3F800000, 0xBF800000), ("ok", 0xBF800000, "00044")),
    ("max 1, -1", ("max_f32", 0x3F800000, 0xBF800000), ("ok", 0x3F800000, "00040")),
    ("min +0, 1", ("min_f32", 0, 0x3F800000), ("ok", 0, "00041")),
    ("max +0, -1", ("max_f32", 0, 0xBF800000), ("ok", 0, "00041")),
    ("min -2, -1", ("min_f32", 0xC0000000, 0xBF800000), ("ok", 0xC0000000, "00044")),
    ("max 2, 1", ("max_f32", 0x40000000, 0x3F800000), ("ok", 0x40000000, "00040")),
    ("min NaN", ("min_f32", 0x3F800000, 0x7FC00000), (UN, None, None)),
    ("max -0", ("max_f32", 0x80000000, 0x3F800000), (UN, None, None)),
    # FIX (ties to even) and TRUNC (toward zero)
    ("fix 2.5 tie", ("fix_f32", 0x40200000), ("ok", 2, "00040")),
    ("fix 3.5 tie", ("fix_f32", 0x40600000), ("ok", 4, "00040")),
    ("fix -2.5 tie", ("fix_f32", 0xC0200000), ("ok", NEG(-2), "00044")),
    ("fix 0.5 tie", ("fix_f32", 0x3F000000), ("ok", 0, "00041")),
    ("fix -0.5 tie", ("fix_f32", 0xBF000000), ("ok", 0, "00041")),
    ("fix 1.5 tie", ("fix_f32", 0x3FC00000), ("ok", 2, "00040")),
    ("fix -1.5 tie", ("fix_f32", 0xBFC00000), ("ok", NEG(-2), "00044")),
    ("fix 0.75", ("fix_f32", 0x3F400000), ("ok", 1, "00040")),
    ("trunc 2.5", ("trunc_f32", 0x40200000), ("ok", 2, "00040")),
    ("trunc 3.5", ("trunc_f32", 0x40600000), ("ok", 3, "00040")),
    ("trunc -2.5", ("trunc_f32", 0xC0200000), ("ok", NEG(-2), "00044")),
    ("trunc -1.5", ("trunc_f32", 0xBFC00000), ("ok", M32, "00044")),
    ("trunc 0.99999994", ("trunc_f32", 0x3F7FFFFF), ("ok", 0, "00041")),
    ("trunc -0.5 (HV-truncneg)", ("trunc_f32", 0xBF000000), (UN, None, None)),
    ("trunc -0.75 by 0 (HV-truncneg)", ("trunc_by_f32", 0xBF400000, 0), (UN, None, None)),
    ("trunc -1.0", ("trunc_f32", 0xBF800000), ("ok", M32, "00044")),
    ("trunc -2^-126 by 125 = -0.5 (HV-truncneg)", ("trunc_by_f32", 0x80800000, 125), (UN, None, None)),
    ("fix -0.75 (FIX unaffected)", ("fix_f32", 0xBF400000), ("ok", M32, "00044")),
    ("fix 2^31 - 2^7", ("fix_f32", 0x4EFFFFFF), ("ok", 0x7FFFFF80, "00040")),
    ("fix -(2^31 - 2^7)", ("fix_f32", 0xCEFFFFFF), ("ok", 0x80000080, "00044")),
    ("fix 2^31", ("fix_f32", 0x4F000000), (UN, None, None)),
    ("fix -2^31", ("fix_f32", 0xCF000000), (UN, None, None)),
    ("trunc 2^31", ("trunc_f32", 0x4F000000), (UN, None, None)),
    ("trunc -2^31", ("trunc_f32", 0xCF000000), (UN, None, None)),
    ("fix +0", ("fix_f32", 0), ("ok", 0, "00041")),
    ("fix 2^-126", ("fix_f32", 0x00800000), ("ok", 0, "00041")),
    ("fix -0", ("fix_f32", 0x80000000), (UN, None, None)),
    ("fix denormal", ("fix_f32", 0x00400000), (UN, None, None)),
    ("fix inf", ("fix_f32", 0x7F800000), (UN, None, None)),
    ("trunc NaN", ("trunc_f32", 0x7FC00000), (UN, None, None)),
    ("fix 1 by 30", ("fix_by_f32", 0x3F800000, 30), ("ok", 0x40000000, "00040")),
    ("fix 1 by 31", ("fix_by_f32", 0x3F800000, 31), (UN, None, None)),
    ("fix -1 by 31 (-2^31)", ("fix_by_f32", 0xBF800000, 31), (UN, None, None)),
    ("trunc -1 by 31 (-2^31)", ("trunc_by_f32", 0xBF800000, 31), (UN, None, None)),
    ("fix 2^127 by -128: 0.5 tie", ("fix_by_f32", 0x7F000000, NEG(-128)), ("ok", 0, "00041")),
    ("fix 1.5*2^127 by -128: 0.75", ("fix_by_f32", 0x7F400000, NEG(-128)), ("ok", 1, "00040")),
    ("fix 1 by 127", ("fix_by_f32", 0x3F800000, 127), (UN, None, None)),
    ("fix 2^-126 by 127", ("fix_by_f32", 0x00800000, 127), ("ok", 2, "00040")),
    ("fix 1 by 128", ("fix_by_f32", 0x3F800000, 128), (UN, None, None)),
    ("fix 1 by -129", ("fix_by_f32", 0x3F800000, NEG(-129)), (UN, None, None)),
    ("fix +0 by 128", ("fix_by_f32", 0, 128), (UN, None, None)),
    ("fix +0 by -128", ("fix_by_f32", 0, NEG(-128)), ("ok", 0, "00041")),
    ("fix 1 by -126", ("fix_by_f32", 0x3F800000, NEG(-126)), ("ok", 0, "00041")),
    ("fix 1 by -127 (below 2^-126)", ("fix_by_f32", 0x3F800000, NEG(-127)), (UN, None, None)),
    ("fix 3 by -1: 1.5", ("fix_by_f32", 0x40400000, M32), ("ok", 2, "00040")),
    ("fix 5 by -1: 2.5", ("fix_by_f32", 0x40A00000, M32), ("ok", 2, "00040")),
    ("fix -7 by -1: -3.5", ("fix_by_f32", 0xC0E00000, M32), ("ok", NEG(-4), "00044")),
    ("trunc 5 by -1", ("trunc_by_f32", 0x40A00000, M32), ("ok", 2, "00040")),
    ("trunc -5 by -1", ("trunc_by_f32", 0xC0A00000, M32), ("ok", NEG(-2), "00044")),
    ("trunc 1 by 30", ("trunc_by_f32", 0x3F800000, 30), ("ok", 0x40000000, "00040")),
    ("trunc max by -97", ("trunc_by_f32", 0x7F7FFFFF, NEG(-97)), ("ok", 0x7FFFFF80, "00040")),
    ("trunc max by -96", ("trunc_by_f32", 0x7F7FFFFF, NEG(-96)), (UN, None, None)),
    ("trunc by -2^31", ("trunc_by_f32", 0x3F800000, SIGN), (UN, None, None)),
    ("trunc 1 by 127", ("trunc_by_f32", 0x3F800000, 127), (UN, None, None)),
    ("trunc 1.5*2^127 by -128: 0.75", ("trunc_by_f32", 0x7F400000, NEG(-128)), ("ok", 0, "00041")),
    ("trunc 2^-126 by 127", ("trunc_by_f32", 0x00800000, 127), ("ok", 2, "00040")),
    ("trunc 1 by 128", ("trunc_by_f32", 0x3F800000, 128), (UN, None, None)),
    ("trunc 1 by -129", ("trunc_by_f32", 0x3F800000, NEG(-129)), (UN, None, None)),
    ("fix from 7ffff", ("fix_f32", 0xC0200000, 0, v3.ALL), ("ok", NEG(-2), "7ffc4")),
    # FLOAT: round toward zero to binary32
    ("float 2^24 + 3 (RN would be 4b800002)", ("float_i32", 0x01000003), ("ok", 0x4B800001, "00040")),
    ("float 2^31 - 1 (RN would be 4f000000)", ("float_i32", 0x7FFFFFFF), ("ok", 0x4EFFFFFF, "00040")),
    ("float -2^31", ("float_i32", SIGN), ("ok", 0xCF000000, "00044")),
    ("float -(2^31 - 1)", ("float_i32", 0x80000001), ("ok", 0xCEFFFFFF, "00044")),
    ("float -(2^24 + 3)", ("float_i32", NEG(-(2 ** 24 + 3))), ("ok", 0xCB800001, "00044")),
    ("float 2^24 + 1", ("float_i32", 0x01000001), ("ok", 0x4B800000, "00040")),
    ("float 2^24 - 1", ("float_i32", 0x00FFFFFF), ("ok", 0x4B7FFFFF, "00040")),
    ("float 0", ("float_i32", 0), ("ok", 0, "00041")),
    ("float 1", ("float_i32", 1), ("ok", 0x3F800000, "00040")),
    ("float -1", ("float_i32", M32), ("ok", 0xBF800000, "00044")),
    ("float 0 from 7ffff", ("float_i32", 0, 0, v3.ALL), ("ok", 0, "7ffc1")),
    ("float 1 by -126", ("float_by_i32", 1, NEG(-126)), ("ok", 0x00800000, "00040")),
    ("float 1 by -127", ("float_by_i32", 1, NEG(-127)), (UN, None, None)),
    ("float 3 by -127", ("float_by_i32", 3, NEG(-127)), ("ok", 0x00C00000, "00040")),
    ("float -1 by -128", ("float_by_i32", M32, NEG(-128)), (UN, None, None)),
    ("float 1 by 127", ("float_by_i32", 1, 127), ("ok", 0x7F000000, "00040")),
    ("float 2^31 - 1 by 97", ("float_by_i32", 0x7FFFFFFF, 97), ("ok", 0x7F7FFFFF, "00040")),
    ("float 2^31 - 1 by 98", ("float_by_i32", 0x7FFFFFFF, 98), (UN, None, None)),
    ("float -2^31 by 97 (-2^128)", ("float_by_i32", SIGN, 97), (UN, None, None)),
    ("float -2^31 by 96", ("float_by_i32", SIGN, 96), ("ok", 0xFF000000, "00044")),
    ("float 2^31 - 1 by -128", ("float_by_i32", 0x7FFFFFFF, NEG(-128)), ("ok", 0x0EFFFFFF, "00040")),
    ("float 1 by -129", ("float_by_i32", 1, NEG(-129)), (UN, None, None)),
    ("float 1 by 128", ("float_by_i32", 1, 128), (UN, None, None)),
    ("float 0 by 128", ("float_by_i32", 0, 128), (UN, None, None)),
    ("float 0 by -128", ("float_by_i32", 0, NEG(-128)), ("ok", 0, "00041")),
    ("float 2^24 + 3 by -24", ("float_by_i32", 0x01000003, NEG(-24)), ("ok", 0x3F800001, "00040")),
    ("float -2^31 by -31", ("float_by_i32", SIGN, NEG(-31)), ("ok", 0xBF800000, "00044")),
    # conditions
    ("cond eq true", ("sub_i32", 5, 3, 0x00001, "eq"), ("ok", 2, "00008")),
    ("cond eq false: no change", ("sub_i32", 5, 3, 0x00000, "eq"), ("ok", None, "00000")),
    ("cond ne false keeps 7ffff", ("fix_f32", 0x40200000, 0, v3.ALL, "ne"), ("ok", None, "7ffff")),
    ("cond false: no domain check", ("clip_i32", SIGN, 1, 0x00040, "lt"), ("ok", None, "00040")),
    ("cond false: no NaN check", ("neg_f32", 0, 0, 0x00004, "ge"), ("ok", None, "00004")),
    ("cond true then domain", ("neg_f32", 0, 0, 0x00044, "lt"), (UN, None, None)),
    ("cond gt after av = 1 (sub overflow status)", ("pass_i32", 1, 0, 0x0200A, "gt"), (US, None, None)),
    ("cond lt after av = 1", ("float_i32", 1, 0, 0x00002, "lt"), (US, None, None)),
    ("cond le after av = 1", ("and_i32", 1, 1, 0x02006, "le"), (US, None, None)),
    ("cond ge after av = 1", ("sub_ci_i32", 1, 1, 0x0000A, "ge"), (US, None, None)),
    ("cond eq after av = 1 is defined", ("pass_i32", 1, 0, 0x0200A, "eq"), ("ok", None, "0200a")),
    ("cond lt with af and av", ("pass_i32", 1, 0, 0x00042, "lt"), ("ok", None, "00042")),
    ("cond gt with az and an", ("min_f32", 0x3F800000, 0, 0x00005, "gt"), (US, None, None)),
    ("cond le true", ("max_f32", 0x3F800000, 0, 0x00001, "le"), ("ok", 0x3F800000, "00040")),
    ("unsupported_state before the domain", ("clip_i32", SIGN, SIGN, 0x00002, "lt"), (US, None, None)),
    # fields and registers
    ("comp with rn 3 ignored", ("comp_i32", 1, 2, 0, "always", {"rn": 3}), ("ok", None, "00004")),
    ("pass with ry 1 ignored", ("pass_i32", 1, 0, 0, "always", {"ry": 1}), ("ok", 1, "00000")),
    ("float with ry 4 ignored", ("float_i32", 1, 0, 0, "always", {"ry": 4}), ("ok", 0x3F800000, "00040")),
    ("not rx 16 bad_register, ry 17 ignored", ("not_i32", 1, 0, 0, "always", {"rx": 16, "ry": 17}),
     ("bad_register", None, None)),
    ("abs with ry 31 ignored", ("abs_f32", 0xBF800000, 0, 0, "always", {"ry": 31}), ("ok", 0x3F800000, "00050")),
    ("rx 16", ("sub_i32", 1, 2, 0, "always", {"rx": 16}), ("bad_register", None, None)),
    ("rn 20", ("fix_f32", 0x3F800000, 0, 0, "always", {"rn": 20}), ("bad_register", None, None)),
    ("scale ry 31", ("float_by_i32", 1, 0, 0, "always", {"ry": 31}), ("bad_register", None, None)),
    ("comp ry 16", ("comp_i32", 1, 0, 0, "always", {"ry": 16}), ("bad_register", None, None)),
    ("bad_register before unsupported_state", ("abs_f32", 0x3F800000, 0, 0x00002, "lt", {"rx": 16}),
     ("bad_register", None, None)),
    ("bad_register with a false condition", ("abs_f32", 0x3F800000, 0, 0x00000, "eq", {"rn": 16}),
     ("bad_register", None, None)),
    ("rx = ry", ("sub_ci_i32", 9, 9, 0x00008, "always", {"rn": 4, "rx": 7, "ry": 7}), ("ok", 0, "00009")),
    ("rn = rx = ry", ("xor_i32", 9, 9, 0, "always", {"rn": 15, "rx": 15, "ry": 15}), ("ok", 0, "00001")),
]



# op on (0x3f800000, 0x3f800000), or (1.0, 1) for the scaled forms, from status 00000.
COND_TRUE = {
    "sub_i32": (0, "00009"), "add_ci_i32": (0x7F000000, "00000"), "sub_ci_i32": (M32, "00004"),
    "comp_i32": (None, "00001"), "pass_i32": (0x3F800000, "00000"), "and_i32": (0x3F800000, "00000"),
    "or_i32": (0x3F800000, "00000"), "xor_i32": (0, "00001"), "not_i32": (0xC07FFFFF, "00004"),
    "min_i32": (0x3F800000, "00000"), "max_i32": (0x3F800000, "00000"), "clip_i32": (0x3F800000, "00000"),
    "abs_f32": (0x3F800000, "00040"), "neg_f32": (0xBF800000, "00044"), "min_f32": (0x3F800000, "00040"),
    "max_f32": (0x3F800000, "00040"), "fix_f32": (1, "00040"), "trunc_f32": (1, "00040"),
    "fix_by_f32": (2, "00040"), "trunc_by_f32": (2, "00040"), "float_i32": (0x4E7E0000, "00040"),
    "float_by_i32": (0x4EFE0000, "00040"),
}


def _per_op_rows():
    """For every op: a false condition, unsupported_state (GT after a
    fixed-point overflow), bad_register on each used field and, where the op
    has one, a nonzero unused field (ignored). Operands 1.0 / 0x3f800000 (in every
    domain)."""
    rows = []
    one = 0x3F800000
    for op in v8.OP_NAMES:
        used = v8.OPS[op][0]
        y = 1 if op.endswith("_by_f32") or op.endswith("_by_i32") else one
        res, st = COND_TRUE[op]
        rows.append((f"{op}: condition true", (op, one, y, 0x00000, "ge"), ("ok", res, st)))
        rows.append((f"{op}: condition false", (op, one, one, 0x00004, "ge"), ("ok", None, "00004")))
        rows.append((f"{op}: gt after av", (op, one, one, 0x00002, "gt"), (US, None, None)))
        for f in used:
            rows.append((f"{op}: {f} 16", (op, one, one, 0, "always", {f: 16}), ("bad_register", None, None)))
        for f in ("rn", "rx", "ry"):
            if f not in used:                      # ignored at execute level: same as the true condition
                rows.append((f"{op}: unused {f} 1 ignored", (op, one, one, 0, "always", {f: 1}),
                             ("ok", res, "00000" if st == "00000" else st)))
    return rows


FIXED_OPS += _per_op_rows()


def _fixed_ins(args):
    op, x = args[0], args[1]
    y = args[2] if len(args) > 2 else 0
    st = args[3] if len(args) > 3 else 0
    cond = args[4] if len(args) > 4 else "always"
    regs = args[5] if len(args) > 5 else {}
    return make_ins(op, x, y, st, cond, **regs)


def fixed_op_rows():
    rows = []
    for idx, (note, args, (status, res, st)) in enumerate(FIXED_OPS):
        row = op_row(_fixed_ins(args))
        r = row["result"]
        got = (row["status"], None if not r else int(r[f"R{row['rn']}"], 16), row["status_out"])
        if got != (status, res, st):
            raise AssertionError(f"fixed op row {idx} ({note}): expected {(status, res, st)}, got {got}")
        rows.append(row)
    return rows


SPECIAL_I = (0, 1, 2, 3, M32, 0xFFFFFFFE, 0x7FFFFFFF, SIGN, 0x80000001, 0x7FFFFFFE, 0x40000000, 0xC0000000,
             0x0000FFFF, 0xFFFF0000)


def draw_i32(rng):
    c = rng.below(16)
    if c <= 2:
        return SPECIAL_I[rng.below(len(SPECIAL_I))]
    if c <= 6:
        return i32(rng.between(-300, 300))
    if c <= 11:
        b = rng.between(1, 32)
        v = rng.between(1 << (b - 1), (1 << b) - 1)
        return i32(-v if rng.below(2) else v)
    return rng.below(1 << 32)


def draw_pair_i32(rng, op):
    x, y = draw_i32(rng), draw_i32(rng)
    c = rng.below(16)
    if c == 0:
        y = x
    elif c == 1:
        y = i32(-x)
    elif c == 2:
        y = ~x & M32
    elif c == 3 and op == "clip_i32":
        x, y = ((SIGN, y), (x, SIGN))[rng.below(2)]
    elif c == 4 and op == "clip_i32":
        y = i32(-x) if rng.below(2) else x                 # |x| = |y|
    elif c == 5 and op in ("clip_i32", "min_i32", "max_i32", "comp_i32"):
        y = i32(v8.s32(x) + rng.between(-2, 2))
    return x, y


def draw_f32(rng, zero=16, invalid=12):
    c = rng.below(256)
    if c < zero:
        return 0
    if c < zero + invalid:
        return INVALID[rng.below(len(INVALID))]
    e = rng.between(-10, 10) if rng.below(2) else rng.between(-126, 127)
    return f32(rng.below(2), e, rng.below(1 << 23))


def draw_float_alu(rng, op):
    if op == "abs_f32":
        return draw_f32(rng), 0
    if op == "neg_f32":
        return draw_f32(rng, zero=32), 0
    x, y = draw_f32(rng), draw_f32(rng)
    c = rng.below(16)
    if c == 0:
        y = x
    elif c == 1 and x:
        y = x ^ SIGN
    elif c == 2:
        y = (x + rng.between(-2, 2)) & M32 if x & 0x7FFFFFFF > 0x00800010 else x
    return x, y


SCALE_EDGES = (-128, 127, 128, -129, 200, -200, -(1 << 31), (1 << 31) - 1, 0, 31, 30, -31)


def draw_scale(rng):
    c = rng.below(16)
    if c <= 1:
        return SCALE_EDGES[rng.below(len(SCALE_EDGES))]
    if c <= 7:
        return rng.between(-40, 40)
    return rng.between(-128, 127)


def draw_fix(rng, op):
    """-> (x, y) for fix/trunc: y is the scale register (0 for the plain forms)."""
    by = op.endswith("_by_f32")
    s = draw_scale(rng) if by else 0
    c = rng.below(16)
    sign = rng.below(2)
    if c == 15:
        x = INVALID[rng.below(len(INVALID))] if rng.below(2) else 0
        return x, i32(s)
    if c == 13 and -150 < s < 150:                                     # a tie n + 1/2
        k = rng.between(0, 22)
        odd = 2 * rng.between(0, (1 << k) - 1) + 1 if k else 1
        e = odd.bit_length() - 1 - 1 - s
        if -126 <= e <= 127:
            mant = (odd << (24 - odd.bit_length())) & 0x7FFFFF
            return f32(sign, e, mant), i32(s)
    if c == 12 and -160 < s < 160:                                     # +-2^31 and 2^31 - 2^7 edges
        e = 31 - s if rng.below(2) else 30 - s
        if -126 <= e <= 127:
            return f32(sign, e, 0 if rng.below(2) or e == 31 - s else 0x7FFFFF), i32(s)
    if c <= 8:
        lead = rng.between(-2, 30)
    elif c == 9:
        lead = rng.between(31, 33)
    elif c == 10:
        lead = rng.between(-130, -122)
    elif c == 11:
        lead = rng.between(-40, -3)
    else:
        lead = rng.between(-2, 30)
    e = max(-126, min(127, lead - (s if -1000 < s < 1000 else 0)))
    return f32(sign, e, rng.below(1 << 23)), i32(s)


SPECIAL_FLOAT = (0x01000003, 0x7FFFFFFF, SIGN, 0x80000001, 1, M32, 0x00FFFFFF, 0x01000001, i32(-(2 ** 24 + 3)),
                 0x7FFFFF80, 0x7FFFFFC0, 0x7FFFFF7F, 0x00FFFFFF + 2)


def draw_float(rng, op):
    c = rng.below(16)
    if c == 0:
        x = 0
    elif c <= 2:
        x = SPECIAL_FLOAT[rng.below(len(SPECIAL_FLOAT))]
    elif c <= 9:                                                       # more than 24 significant bits
        b = rng.between(25, 32)
        if b == 32:                                                    # |x| near 2^31
            x = i32(-((1 << 31) - rng.below(1 << 20)))
        else:
            v = rng.between(1 << (b - 1), (1 << b) - 1)
            x = i32(-v if rng.below(2) else v)
    else:
        b = rng.between(1, 31)
        v = rng.between(1 << (b - 1), (1 << b) - 1)
        x = i32(-v if rng.below(2) else v)
    if not op.endswith("_by_i32"):
        return x, 0
    bl = abs(v8.s32(x)).bit_length()
    c = rng.below(16)
    if c <= 1:
        s = SCALE_EDGES[rng.below(len(SCALE_EDGES))]
    elif c <= 4:
        s = 128 - bl + rng.between(-1, 1)                             # lead 126, 127 or 128
    elif c <= 7:
        s = -126 - (bl - 1) + rng.between(-1, 1)                      # lead -127, -126 or -125
    else:
        s = rng.between(-128, 127)
    return x, i32(s)


def draw_status(rng):
    c = rng.below(8)
    if c <= 1:
        return 0
    if c <= 3:
        return v3.ALL
    if c == 4:                                    # a fixed-point overflow: LT GE LE GT unsupported
        return (rng.below(1 << 19) | v3.B["av"]) & ~v3.B["af"]
    return rng.below(1 << 19)


FIXED_I = ("sub_i32", "add_ci_i32", "sub_ci_i32", "comp_i32", "pass_i32", "and_i32", "or_i32", "xor_i32",
           "not_i32", "min_i32", "max_i32", "clip_i32")
FLOAT_ALU = ("abs_f32", "neg_f32", "min_f32", "max_f32")
TO_FIXED = ("fix_f32", "trunc_f32", "fix_by_f32", "trunc_by_f32")
TO_FLOAT = ("float_i32", "float_by_i32")
OP_TABLE = v8.OP_NAMES + TO_FIXED + TO_FLOAT + v8.ADDER_OPS


def draw_op_row(rng, op):
    if op in FIXED_I:
        x, y = draw_pair_i32(rng, op)
    elif op in FLOAT_ALU:
        x, y = draw_float_alu(rng, op)
    elif op in TO_FIXED:
        x, y = draw_fix(rng, op)
    else:
        x, y = draw_float(rng, op)
    c = rng.below(16)
    cond = "always" if c < 10 else CONDS[1 + rng.below(6)]
    st = draw_status(rng)
    used = v8.OPS[op][0]
    regs = {f: rng.below(16) for f in used}
    r = rng.below(64)
    unused = [f for f in ("rn", "rx", "ry") if f not in used]
    if r == 0 and unused:
        regs[unused[rng.below(len(unused))]] = rng.between(1, 31)    # ignored unused field
    elif r == 1:
        regs[used[rng.below(len(used))]] = rng.between(16, 31)       # bad_register
    if "ry" in used and regs.get("rx") == regs["ry"]:
        y = x
    return make_ins(op, x, y, st, cond, **regs)


def gen_ops(seed, count):
    rows = fixed_op_rows()
    seen = {json.dumps([r[k] for k in ROW_IN], sort_keys=True) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR)
    out = []
    while len(out) < count:
        inp = draw_op_row(rng, OP_TABLE[len(out) % len(OP_TABLE)])       # round robin
        key = json.dumps([inp[k] for k in ROW_IN], sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        out.append(op_row(inp))
    return rows + out


# ------------------------------------------------------------------ kernel rows

KOUT = ("out", "state", "steps", "max_depth", "max_loops", "status_out_00000", "status_out_7ffff")


def kernel_row(name, inputs):
    row = {"kernel": name, "inputs": dict(inputs)}
    try:
        r = v8.run_kernel(name, {k: v3.parse_hex(v) for k, v in inputs.items()})
        row.update(out={k: v3.fmt_hex(v) for k, v in r["out"].items()},
                   state={k: v3.fmt_hex(v) for k, v in r["state"].items()},
                   steps=r["steps"], max_depth=r["max_depth"], max_loops=r["max_loops"],
                   status_out_00000=v3.fmt_status(r["st0"]), status_out_7ffff=v3.fmt_status(r["st1"]))
    except v3.Rejected as e:
        row.update({k: None for k in KOUT}, error=e.error)
    return row


# (kernel, inputs, expect out or "reject:<error>", state, statuses or None, note)
# Hand-derived from the V8-KERNELS.md dataflow.
R = "reject:unsupported_number"
FIXED_KERNELS = [
    ("cvt_gain", {"x": "40000000", "g": "3f000000"}, {"out": "20000000"}, {}, ("00040", "7f840"), "0.5 * 0.5"),
    ("cvt_gain", {"x": "80000000", "g": "3f000000"}, {"out": "c0000000"}, {}, ("000c4", "7f8c4"), "-1 * 0.5"),
    ("cvt_gain", {"x": "00000001", "g": "3f800000"}, {"out": "00000001"}, {}, ("00040", "7f840"), "2^-31 * 1"),
    ("cvt_gain", {"x": "7fffffff", "g": "3f800000"}, {"out": "7fffff80"}, {}, ("00040", "7f840"),
     "FLOAT RZ: 1 - 2^-24 (RN would give 1.0 and FIX would reject 2^31)"),
    ("cvt_gain", {"x": "00000003", "g": "3f000000"}, {"out": "00000002"}, {}, None, "1.5 ties to 2"),
    ("cvt_gain", {"x": "00000005", "g": "3f000000"}, {"out": "00000002"}, {}, None, "2.5 ties to 2"),
    ("cvt_gain", {"x": "00000000", "g": "3f800000"}, {"out": "00000000"}, {}, ("00041", "7f841"), "+0 * 1"),
    ("cvt_gain", {"x": "00000000", "g": "bf800000"}, R, None, None, "+0 * -1 (-0 product)"),
    ("cvt_gain", {"x": "40000000", "g": "40000000"}, R, None, None, "p = 1: FIX 2^31"),
    ("cvt_gain", {"x": "40000000", "g": "7fc00000"}, R, None, None, "NaN gain"),
    ("clamp_i", {"x": "00000005", "lo": "fffffff6", "hi": "0000000a", "k": "00000003"},
     {"q": "fffffff9", "c": "00000003"}, {}, ("00000", "7ff80"), "t = 5"),
    ("clamp_i", {"x": "ffffff9c", "lo": "fffffff6", "hi": "0000000a", "k": "fffffffb"},
     {"q": "fffffff2", "c": "fffffffb"}, {}, ("00004", "7ff84"), "t = lo = -10, k = -5"),
    ("clamp_i", {"x": "00000000", "lo": "00000014", "hi": "0000000a", "k": "00000000"},
     {"q": "fffffff5", "c": "00000000"}, {}, ("00001", "7ff81"), "lo > hi: t = hi; CLIP by 0"),
    ("clamp_i", {"x": "80000000", "lo": "80000000", "hi": "00000007", "k": "00000001"}, R, None, None,
     "t = -2^31"),
    ("clamp_i", {"x": "00000064", "lo": "fffffff6", "hi": "0000000a", "k": "80000000"}, R, None, None,
     "k = -2^31"),
    ("clamp_i", {"x": "00000001", "lo": "00000000", "hi": "80000000", "k": "00000001"}, R, None, None,
     "hi = -2^31"),
    ("carry64", {"a": "00000001", "b": "00000000", "lo": "ffffffff", "hi": "00000000"}, {"d": "00000000"},
     {"lo": "00000000", "hi": "00000001"}, ("00009", "7ff89"), "carry into hi"),
    ("carry64", {"a": "00000000", "b": "00000000", "lo": "00000005", "hi": "00000007"}, {"d": "00000007"},
     {"lo": "00000005", "hi": "00000007"}, ("00008", "7ff88"), "no carry"),
    ("carry64", {"a": "00000000", "b": "00000001", "lo": "00000000", "hi": "7fffffff"}, {"d": "7fffffff"},
     {"lo": "00000000", "hi": "80000000"}, ("0200a", "7ff8a"), "hi overflows: av, aos"),
    ("carry64", {"a": "ffffffff", "b": "ffffffff", "lo": "ffffffff", "hi": "ffffffff"}, {"d": "ffffffff"},
     {"lo": "fffffffe", "hi": "ffffffff"}, ("00004", "7ff84"), "all ones"),
    ("rect_lim", {"x": "3f000000", "lim": "3f800000", "s": "00000004"},
     {"y": "3f000000", "q": "00000008", "f": "41000000"}, {}, ("00040", "7ffc0"), "inside"),
    ("rect_lim", {"x": "40400000", "lim": "3f800000", "s": "00000000"},
     {"y": "3f800000", "q": "00000001", "f": "3f800000"}, {}, None, "x > lim: IF GT PASS"),
    ("rect_lim", {"x": "c0400000", "lim": "3f800000", "s": "00000001"},
     {"y": "bf800000", "q": "fffffffe", "f": "c0000000"}, {}, ("00044", "7ffc4"), "x < -lim"),
    ("rect_lim", {"x": "3fc00000", "lim": "40000000", "s": "00000000"},
     {"y": "3fc00000", "q": "00000001", "f": "3f800000"}, {}, None, "TRUNC 1.5"),
    ("rect_lim", {"x": "bfc00000", "lim": "40000000", "s": "00000000"},
     {"y": "bfc00000", "q": "ffffffff", "f": "bf800000"}, {}, None, "TRUNC -1.5"),
    ("rect_lim", {"x": "3f800000", "lim": "40000000", "s": "0000001e"},
     {"y": "3f800000", "q": "40000000", "f": "4e800000"}, {}, None, "1 * 2^30"),
    ("rect_lim", {"x": "3f000000", "lim": "3f800000", "s": "00000000"},
     {"y": "3f000000", "q": "00000000", "f": "00000000"}, {}, ("00041", "7ffc1"), "q = 0, f = +0"),
    ("rect_lim", {"x": "00000000", "lim": "3f800000", "s": "00000000"}, R, None, None, "x = +0: NEG +0"),
    ("rect_lim", {"x": "3f000000", "lim": "00000000", "s": "00000000"}, R, None, None, "lim = +0"),
    ("rect_lim", {"x": "40000000", "lim": "40000000", "s": "0000001e"}, R, None, None, "x = lim, 2^31"),
    ("rect_lim", {"x": "3f800000", "lim": "3f800000", "s": "00000080"}, R, None, None, "s = 128"),
    ("rect_lim", {"x": "3f800000", "lim": "40000000", "s": "ffffff81"}, R, None, None, "s = -127: 2^-127"),
]


def fixed_kernel_rows():
    rows = []
    for idx, (name, inputs, expect, state, sts, note) in enumerate(FIXED_KERNELS):
        row = kernel_row(name, inputs)
        got = ("reject:" + row["error"]) if row["out"] is None else row["out"]
        if (got, row["state"]) != (expect, state):
            raise AssertionError(f"fixed kernel row {idx} ({note}): {(expect, state)} != {(got, row['state'])}")
        if sts is not None and (row["status_out_00000"], row["status_out_7ffff"]) != sts:
            raise AssertionError(f"fixed kernel row {idx} ({note}) status: {sts} != "
                                 f"{(row['status_out_00000'], row['status_out_7ffff'])}")
        rows.append(row)
    return rows


def draw_q31(rng):
    c = rng.below(16)
    if c == 0:
        return SPECIAL_I[rng.below(len(SPECIAL_I))]
    if c <= 2:
        return i32(rng.between(-64, 64))
    b = rng.between(1, 32) if c <= 6 else 32
    v = rng.between(1 << (b - 1), (1 << b) - 1) if b < 32 else rng.below(1 << 31)
    return i32(-v if rng.below(2) else v)


def draw_cvt_gain(rng):
    d = {"x": draw_q31(rng), "g": f32(rng.below(2), rng.between(-12, -1), rng.below(1 << 23))}
    c = rng.below(16)
    if c in (8, 9):                               # |g| >= 1: FIX rejects when |v * g| >= 1
        d["g"] = f32(rng.below(2), rng.between(0, 3), rng.below(1 << 23))
    elif c == 10:
        d["g"] = 0 if rng.below(2) else INVALID[rng.below(len(INVALID))]
    elif c == 11:                                 # g = +-1: out = RNE(RZ32(x * 2^-31) * 2^31)
        d["g"] = (0x3F800000, 0xBF800000)[rng.below(2)]
    elif c == 12:                                 # tiny products
        d["g"] = f32(rng.below(2), rng.between(-126, -90), rng.below(1 << 23))
        d["x"] = i32(rng.between(-1000, 1000))
    elif c == 13:                                 # x = 0: p = +0 or -0
        d["x"] = 0
    elif c == 14:                                 # ties: v * g * 2^31 = n + 1/2
        d["x"] = i32(2 * rng.between(-1000, 1000) + 1)
        d["g"] = 0x3F000000
    return d


def draw_clamp_i(rng):
    lo, hi = draw_i32(rng), draw_i32(rng)
    if rng.below(4) and v8.s32(lo) > v8.s32(hi):
        lo, hi = hi, lo
    d = {"x": draw_i32(rng), "lo": lo, "hi": hi, "k": draw_i32(rng)}
    c = rng.below(16)
    if c == 8:
        d["k"] = SIGN
    elif c == 9:
        d["hi"] = SIGN
    elif c == 10:
        d["x"] = d["lo"] = SIGN
        d["hi"] = draw_i32(rng)
    elif c == 11:                                 # |t| = |k| or t near +-k
        d["k"] = d["x"] if rng.below(2) else i32(-v8.s32(d["x"]))
        d["lo"], d["hi"] = SIGN + 1, 0x7FFFFFFF
    elif c == 12:
        d["k"] = 0
    return d


def draw_carry64(rng):
    d = {"a": draw_i32(rng), "b": draw_i32(rng), "lo": draw_i32(rng), "hi": draw_i32(rng)}
    c = rng.below(8)
    if c == 0:                                    # carry out of lo
        d["lo"] = rng.between(0xFFFF0000, M32)
        d["a"] = rng.between(0x10000, M32)
    elif c == 1:                                  # hi overflows
        d["hi"] = rng.between(0x7FFF0000, 0x7FFFFFFF)
        d["b"] = rng.between(1, 0x10000)
    elif c == 2:                                  # lo + a = 2^32 exactly
        d["a"] = i32(-d["lo"]) if d["lo"] else 1
    return d


def draw_rect_lim(rng):
    lim = f32(0, rng.between(-8, 8), rng.below(1 << 23))
    x = f32(rng.below(2), rng.between(-10, 10), rng.below(1 << 23))
    s = rng.between(-8, 20)
    c = rng.below(16)
    if c == 8:
        x = 0 if rng.below(2) else INVALID[rng.below(len(INVALID))]
    elif c == 9:
        lim = (0, f32(1, rng.between(-4, 4), rng.below(1 << 23)), INVALID[rng.below(len(INVALID))])[rng.below(3)]
    elif c == 10:                                 # TRUNC beyond 2^31
        s = rng.between(25, 40)
    elif c == 11:                                 # below 2^-126, or the scale bound
        s = (rng.between(-140, -115), SCALE_EDGES[rng.below(len(SCALE_EDGES))])[rng.below(2)]
    elif c == 12:                                 # |x| = lim
        x = lim | (SIGN if rng.below(2) else 0)
    elif c == 13:                                 # small: q = 0, +-1
        s = rng.between(-3, 0)
        x = f32(rng.below(2), rng.between(-3, 1), rng.below(1 << 23))
    return {"x": x, "lim": lim, "s": i32(s)}


DRAW = {"cvt_gain": draw_cvt_gain, "clamp_i": draw_clamp_i, "carry64": draw_carry64, "rect_lim": draw_rect_lim}


def gen_kernels(seed, count):
    rows = fixed_kernel_rows()
    seen = {(r["kernel"], tuple(r["inputs"].values())) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR)
    out = []
    while len(out) < count:
        name = KERNEL_NAMES[len(out) % len(KERNEL_NAMES)]      # round robin
        d = DRAW[name](rng)
        inputs = {k: v3.fmt_hex(d[k]) for k in v8.KERNELS[name][0]}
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
