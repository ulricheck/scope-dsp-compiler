#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.11 (include/lab/DOMAIN_V11.md, D-033).

Usage:
  python3 -I -B oracle/generate_v11.py --seed 21065 --count 1024 > ops.json

lab.v11ops.v1: one row per instruction executed on an explicit state with
MODE1 and the 40-bit register file (R<k> = bits 39:8, X<k> = bits 7:0).
Sections, in order: hand rows (asserted), the v0.3/v0.5/v0.8/v0.9/v0.10
fixed rows converted to v0.11 under MODE1 = 0x00010000 (asserted equal to
their source rows), seed-independent coverage rows, then `count` drawn rows.
Schema, sections and the drawing: oracle/V11-SCHEMA.md.
"""
import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import v11_exact as v11  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

SCHEMA, MODE = "lab.v11ops.v1", "v11-ops"
SEED_XOR = 0x5631_3100_0000_0000                  # "V11": not the v3-v10 streams
M32, SIGN, TWO32 = 0xFFFFFFFF, 0x80000000, 1 << 32
ALL = v11.ALL
D, Z = 0x00010000, 0x00000000                     # MODE1: RND32 = 1 (default), RND32 = 0
MODES = (Z, D)
CARRIED = (0x00001800, 0x00011800, 0x000744FC, 0x000604FC, 0xFFFF5FFC, 0xFFFE5FFC)
ROW_IN = ("tag", "op", "cond", "rn", "rx", "ry", "ra", "rs", "rxa", "rya", "ireg", "mreg", "imm", "dag", "mode1",
          "in", "dag_in", "dm_in", "regions", "status_in")
ROW_OUT = ("status", "computed", "result", "dag_out", "dm_out", "status_out")
FIELDS = ("rn", "rx", "ry", "ra", "rs", "rxa", "rya", "ireg", "mreg")
RW = [{"first": "0000c000", "last": "0000c3ff", "readable": True, "writable": True}]
NUM, US, BR, BA, UNS = "unsupported_number", "unsupported_state", "bad_register", "bad_address", "unsupported"
AZ, AN, AV, AF = v11.B["az"], v11.B["an"], v11.B["av"], v11.B["af"]

ONE, ONE5, HALF, TWO = 0x3F800000, 0x3FC00000, 0x3F000000, 0x40000000


def h8(a):
    return f"{a:08x}"


def h2(a):
    return f"{a:02x}"


def h6(a):
    return f"{a:06x}"


def f40(v):
    """Exact 40-bit pattern of a Fraction / int value (must be exact)."""
    return v11.exact40(Fraction(v))


def pow2(k):
    return Fraction(2) ** k


# ------------------------------------------------------------------ rows

def mk(op, regs=None, *, tag="fixed", cond="always", mode1=D, st=0, imm=0, dag="none", dag_in=None, dm_in=None,
       regions=None, **fields):
    """Input part of a row. regs: index -> (r, x) or r (x = 0), exactly the
    registers the op reads."""
    ins = {"op": op, "cond": cond, "imm": imm, "dag": dag}
    for f in FIELDS:
        ins[f] = fields.pop(f, 0)
    if fields:
        raise ValueError(f"unknown fields {fields}")
    regs = {k: (v if isinstance(v, tuple) else (v, 0)) for k, v in (regs or {}).items()}
    need = v11.reads(ins)
    if sorted(regs) != sorted(need):
        raise ValueError(f"{op}: registers {sorted(regs)} != read set {sorted(need)}")
    inmap = {}
    for k in sorted(need):
        inmap[f"R{k}"] = h8(regs[k][0])
        inmap[f"X{k}"] = h2(regs[k][1])
    row = {"tag": tag, "op": op, "cond": cond}
    row.update({f: ins[f] for f in FIELDS[:-2]})
    row.update(ireg=ins["ireg"], mreg=ins["mreg"], imm=h8(imm), dag=dag, mode1=h8(mode1), **{"in": inmap},
               dag_in={k: h8(v) for k, v in (dag_in or {}).items()},
               dm_in={h8(a): h8(v) for a, v in sorted((dm_in or {}).items())},
               regions=list(regions if regions is not None else []), status_in=h6(st))
    return row


def machine(inp):
    ins = {k: inp[k] for k in ("op", "cond", "dag") + FIELDS}
    ins["imm"] = int(inp["imm"], 16)
    r = {int(k[1:]): int(v, 16) for k, v in inp["in"].items() if k[0] == "R"}
    x = {int(k[1:]): int(v, 16) for k, v in inp["in"].items() if k[0] == "X"}
    m = {"mode1": int(inp["mode1"], 16), "r": r, "x": x, "status": int(inp["status_in"], 16),
         "dag": {k: int(v, 16) for k, v in inp["dag_in"].items()},
         "dm": {int(a, 16): int(v, 16) for a, v in inp["dm_in"].items()},
         "regions": [{"first": int(g["first"], 16), "last": int(g["last"], 16), "readable": g["readable"],
                      "writable": g["writable"]} for g in inp["regions"]]}
    return ins, m


def op_row(inp):
    """Full row: inputs plus the primary's outcome. Raises v11.Ambiguous."""
    row = {k: inp[k] for k in ROW_IN}
    ins, m = machine(inp)
    try:
        out = v11.execute(ins, m)
    except v11.Rejected as e:
        row.update(status=e.error, computed=None, result=None, dag_out=None, dm_out=None, status_out=None)
        return row
    res = {}
    for k in sorted(out["result"]):
        r, x = out["result"][k]
        res[f"R{k}"], res[f"X{k}"] = h8(r), h2(x)
    row.update(status="ok", computed=out["computed"], result=res,
               dag_out={k: h8(v) for k, v in out["dag_out"].items()},
               dm_out={h8(a): h8(v) for a, v in sorted(out["dm_out"].items())}, status_out=h6(out["status"]))
    return row


def outcome(row):
    return {k: row[k] for k in ROW_OUT}


def ok(result, st=None, dm=None):
    """Expected outcome (partial): result {"R<k>": (r, x)}, status_out, dm_out."""
    return ("ok", result, st, dm)


def err(e):
    return (e, None, None, None)


def check(idx, note, row, exp):
    status, result, st, dm = exp
    bad = row["status"] != status
    if status == "ok" and not bad:
        want = {}
        for k, (r, x) in (result or {}).items():
            want[f"R{k}"], want[f"X{k}"] = h8(r), h2(x)
        bad = (result is not None and row["result"] != want) or (st is not None and row["status_out"] != h6(st)) \
            or (dm is not None and row["dm_out"] != {h8(a): h8(v) for a, v in dm.items()})
    if bad:
        raise AssertionError(f"hand row {idx} ({note}): expected {exp}, got {outcome(row)}")


# ------------------------------------------------------------------ hand rows

P32 = (ONE, 0x01)                                 # 1 + 2^-31
H32 = 0x2F800000                                  # 2^-32: half an F40 ulp of 1.0
Q30 = (0x40200000, 0x01)                          # 2.5 + 2^-30
MAX31 = (0x4EFFFFFF, 0xFE)                        # 2^31 - 1
QMIN = 0x30000000                                 # 2^-31
REG = {"first": "0000c200", "last": "0000c2ff", "readable": True, "writable": True}
RO = {"first": "0000c200", "last": "0000c2ff", "readable": True, "writable": False}

# (inputs, expected, note)
HAND = [
    (mk("add_f32", {1: ONE, 2: H32}, rx=1, ry=2, mode1=Z), ok({0: (ONE, 0)}, AF),
     "RND32 = 0: 1 + 2^-32 is a 32-bit tie, even -> 1.0"),
    (mk("add_f32", {1: P32, 2: H32}, rx=1, ry=2, mode1=Z), ok({0: (ONE, 0x02)}, AF),
     "RND32 = 0: (1 + 2^-31) + 2^-32 tie, odd -> up"),
    (mk("add_f32", {1: P32, 2: H32}, rx=1, ry=2, mode1=D), ok({0: (ONE, 0)}, AF),
     "RND32 = 1: x flushed, 1 + 2^-32 -> 1.0, x = 0"),
    (mk("mul_f32", {1: ONE5, 2: P32}, rx=1, ry=2, mode1=Z), ok({0: (ONE5, 0x02)}, 0),
     "RND32 = 0: 1.5 (1 + 2^-31) is a tie, even -> 1.5 + 2^-30"),
    (mk("mul_f32", {1: ONE5, 2: P32}, rx=1, ry=2, mode1=D), ok({0: (ONE5, 0)}, 0), "RND32 = 1: 1.5 * 1"),
    (mk("mul_f32", {1: (ONE, 0xFF), 2: (ONE, 0xFF)}, rx=1, ry=2, mode1=Z), ok({0: (0x3F800001, 0xFE)}, 0),
     "RND32 = 0: (1 + 255 2^-31)^2 -> 1 + 510 2^-31"),
    (mk("mul_f32", {1: (ONE, 0xFF), 2: (ONE, 0xFF)}, rx=1, ry=2, mode1=D), ok({0: (ONE, 0)}, 0),
     "RND32 = 1: 1 * 1"),
    (mk("sub_f32", {1: P32, 2: ONE}, rx=1, ry=2, mode1=Z), ok({0: (QMIN, 0)}, AF),
     "RND32 = 0: (1 + 2^-31) - 1 = 2^-31"),
    (mk("sub_f32", {1: P32, 2: ONE}, rx=1, ry=2, mode1=D), err(NUM), "RND32 = 1: 1 - 1 is a zero sum"),
    (mk("pass_f32", {1: (0xBF800000, 0x5A)}, rx=1, mode1=Z), ok({0: (0xBF800000, 0x5A)}, AN | AF),
     "RND32 = 0: PASS keeps 40 bits"),
    (mk("pass_f32", {1: (0xBF800000, 0x5A)}, rx=1, mode1=D), ok({0: (0xBF800000, 0)}, AN | AF),
     "RND32 = 1: PASS flushes x"),
    (mk("pass_f32", {1: (0, 0x01)}, rx=1, mode1=Z), err(NUM), "RND32 = 0: r = 0, x != 0 is outside N0_40"),
    (mk("pass_f32", {1: (0, 0x01)}, rx=1, mode1=D), ok({0: (0, 0)}, AZ | AF), "RND32 = 1: r = 0, x != 0 is +0"),
    (mk("comp_f32", {1: P32, 2: ONE}, rx=1, ry=2, mode1=Z), ok({}, AF), "RND32 = 0: COMP sees x: greater"),
    (mk("comp_f32", {1: ONE, 2: P32}, rx=1, ry=2, mode1=Z), ok({}, AN | AF), "RND32 = 0: COMP sees x: less"),
    (mk("comp_f32", {1: P32, 2: ONE}, rx=1, ry=2, mode1=D), ok({}, AZ | AF), "RND32 = 1: equal after the flush"),
    (mk("min_f32", {1: (ONE, 2), 2: (ONE, 1)}, rx=1, ry=2, mode1=Z), ok({0: (ONE, 1)}, AF), "MIN by x"),
    (mk("max_f32", {1: (ONE, 2), 2: (ONE, 1)}, rx=1, ry=2, mode1=Z), ok({0: (ONE, 2)}, AF), "MAX by x"),
    (mk("min_f32", {1: (ONE, 2), 2: (ONE, 1)}, rx=1, ry=2, mode1=D), ok({0: (ONE, 0)}, AF), "MIN, RND32 = 1"),
    (mk("min_f32", {1: (0xBF800000, 1), 2: (0xBF800000, 2)}, rx=1, ry=2, mode1=Z),
     ok({0: (0xBF800000, 2)}, AN | AF), "MIN of negatives by x"),
    (mk("abs_f32", {1: (0xBF800000, 0x7F)}, rx=1, mode1=Z), ok({0: (ONE, 0x7F)}, AF | v11.B["as"]), "ABS 40-bit"),
    (mk("neg_f32", {1: (ONE, 0x7F)}, rx=1, mode1=Z), ok({0: (0xBF800000, 0x7F)}, AN | AF), "NEG 40-bit"),
    (mk("fix_f32", {1: Q30}, rx=1, mode1=Z), ok({0: (3, 0)}, AF), "FIX 2.5 + 2^-30 -> 3"),
    (mk("fix_f32", {1: Q30}, rx=1, mode1=D), ok({0: (2, 0)}, AF), "FIX 2.5 (flushed) -> 2 (tie, even)"),
    (mk("trunc_f32", {1: Q30}, rx=1, mode1=Z), ok({0: (2, 0)}, AF), "TRUNC 2.5 + 2^-30 -> 2"),
    (mk("fix_f32", {1: MAX31}, rx=1, mode1=Z), ok({0: (0x7FFFFFFF, 0)}, AF), "FIX 2^31 - 1 (40-bit)"),
    (mk("fix_f32", {1: MAX31}, rx=1, mode1=D), ok({0: (0x7FFFFF80, 0)}, AF), "FIX 2^31 - 128 (flushed)"),
    (mk("fix_f32", {1: (0x4EFFFFFF, 0xFF)}, rx=1, mode1=Z), err(NUM),
     "O11-1 ruling: FIX 2^31 - 1/2 ties to even 2^31: unsupported_number"),
    (mk("fix_f32", {1: (0xCEFFFFFF, 0xFF)}, rx=1, mode1=Z), err(NUM),
     "O11-1 ruling: FIX -(2^31 - 1/2) rounds to -2^31: unsupported_number"),
    (mk("trunc_f32", {1: (0x4EFFFFFF, 0xFF)}, rx=1, mode1=Z), ok({0: (0x7FFFFFFF, 0)}, AF),
     "O11-1 ruling: TRUNC 2^31 - 1/2 -> 2^31 - 1 (unaffected)"),
    (mk("trunc_f32", {1: (0xCEFFFFFF, 0xFF)}, rx=1, mode1=Z), ok({0: (0x80000001, 0)}, AN | AF),
     "O11-1 ruling: TRUNC -(2^31 - 1/2) -> -(2^31 - 1)"),
    (mk("fix_f32", {1: (0x4EFFFFFF, 0xFF)}, rx=1, mode1=D), ok({0: (0x7FFFFF80, 0)}, AF),
     "O11-1 operand under RND32 = 1: flushed to 2^31 - 128"),
    (mk("fix_by_f32", {1: (0x3F7FFFFF, 0xFF), 2: 31}, rx=1, ry=2, mode1=Z), err(NUM),
     "O11-1 ruling: FIX (1 - 2^-32) BY 31 = 2^31 - 1/2 -> 2^31: unsupported_number"),
    (mk("fix_by_f32", {1: (0xBF7FFFFF, 0xFF), 2: 31}, rx=1, ry=2, mode1=Z), err(NUM),
     "O11-1 ruling: FIX -(1 - 2^-32) BY 31 -> -2^31: unsupported_number"),
    (mk("fix_by_f32", {1: P32, 2: 30}, rx=1, ry=2, mode1=Z), ok({0: (1 << 30, 0)}, AF),
     "FIX (1 + 2^-31) BY 30 = 2^30 + 1/2 -> 2^30 (tie, even)"),
    (mk("float_i32", {1: 0x01000003}, rx=1, mode1=D), ok({0: (0x4B800001, 0x80)}, AF),
     "FLOAT 2^24 + 3: 40 bits even under RND32 = 1"),
    (mk("float_i32", {1: 0x7FFFFFFF}, rx=1, mode1=Z), ok({0: MAX31}, AF), "FLOAT 2^31 - 1"),
    (mk("float_i32", {1: SIGN}, rx=1, mode1=Z), ok({0: (0xCF000000, 0)}, AN | AF), "FLOAT -2^31"),
    (mk("float_by_i32", {1: 0x7FFFFFFF, 2: (-31) & M32}, rx=1, ry=2, mode1=Z), ok({0: (0x3F7FFFFF, 0xFE)}, AF),
     "FLOAT (2^31 - 1) BY -31 = 1 - 2^-31"),
    (mk("mul_f32", {1: (0x3F7FFFFF, 0xFE), 2: ONE5}, rx=1, ry=2, mode1=Z), ok({0: (0x3FBFFFFF, 0xFE)}, 0),
     "(1 - 2^-31) 1.5 -> 1.5 - 1.5 2^-31: tie, even"),
    (mk("mf_mul_add", {0: ONE5, 4: P32, 8: ONE, 12: H32}, rn=1, rx=0, ry=4, ra=9, rxa=8, rya=12, mode1=Z),
     ok({1: (ONE5, 2), 9: (ONE, 0)}, AF), "multifunction, RND32 = 0: both ties"),
    (mk("mf_mul_add", {0: ONE5, 4: P32, 8: ONE, 12: H32}, rn=1, rx=0, ry=4, ra=9, rxa=8, rya=12, mode1=D),
     ok({1: (ONE5, 0), 9: (ONE, 0)}, AF), "multifunction, RND32 = 1"),
    (mk("addsub_f32", {8: P32, 12: H32}, ra=9, rs=10, rxa=8, rya=12, mode1=Z),
     ok({9: (ONE, 2), 10: (ONE, 0)}, AF), "dual add/subtract: (1 + 2^-31) +- 2^-32, both ties"),
    (mk("add_f32", {1: P32, 2: H32}, rx=1, ry=2, mode1=0x00001800), ok({0: (ONE, 2)}, AF),
     "carried IRPTEN | NESTM: as RND32 = 0"),
    (mk("add_f32", {1: P32, 2: H32}, rx=1, ry=2, mode1=0x00011800), ok({0: (ONE, 0)}, AF),
     "carried IRPTEN | NESTM: as RND32 = 1"),
    # fixed point: x ignored, result x = 0
    (mk("add_i32", {1: (5, 0xAB), 2: (7, 0x01)}, rx=1, ry=2, mode1=Z), ok({0: (12, 0)}, 0), "add_i32 ignores x"),
    (mk("lshift_r", {0: (1, 0xFF), 1: (4, 0x80)}, rn=2, rx=0, ry=1, mode1=Z), ok({2: (16, 0)}, v11.B["sv"]),
     "LSHIFT ignores x, writes x = 0"),
    (mk("mul_ssfr", {1: (0x40000000, 0x33), 2: (0x40000000, 0x44)}, rx=1, ry=2, mode1=Z),
     ok({0: (0x20000000, 0)}, 0), "SSFR 0.5 * 0.5 ignores x"),
    (mk("xor_i32", {1: (0xFF00FF00, 0x11), 2: (0xFF00FF00, 0x22)}, rx=1, ry=2, mode1=Z), ok({0: (0, 0)}, AZ),
     "XOR equal r, different x: 0"),
    # DM: loads zero-fill, stores truncate
    (mk("dm_store_abs", {5: (ONE, 0xFF)}, rn=5, imm=0xC200, regions=RW, mode1=Z), ok({}, 0, {0xC200: ONE}),
     "store drops x (truncation)"),
    (mk("dm_load_abs", rn=5, imm=0xC200, dm_in={0xC200: 0x3F800001}, regions=RW, mode1=Z),
     ok({5: (0x3F800001, 0)}, 0), "load zero-fills x"),
    (mk("load_imm", rn=3, imm=0x12345678, mode1=Z), ok({3: (0x12345678, 0)}, 0), "load_imm: x = 0"),
    (mk("dm_store", {2: (0xC0490FDB, 0xA5)}, rn=2, ireg=3, imm=0x10, dag_in={"I3": 0xC1F0, "L3": 0, "B3": 0},
        regions=RW, mode1=Z), ok({}, 0, {0xC200: 0xC0490FDB}), "Type 15 store drops x"),
    # MODE1 required-0 bits: unsupported_state before anything else
    (mk("add_f32", {1: ONE, 2: ONE}, rx=1, ry=2, mode1=0x00008000), err(US), "TRUNC = 1"),
    (mk("add_i32", {1: 1, 2: 2}, rx=1, ry=2, mode1=0x00012000), err(US), "ALUSAT = 1"),
    (mk("dm_load_abs", rn=1, imm=0xC200, dm_in={0xC200: 1}, regions=RW, mode1=0x00000001), err(US), "BR8 = 1"),
    (mk("mode1_store_abs", imm=0xC200, regions=RW, mode1=0x00010002), err(US), "BR0 = 1"),
    (mk("lshift_i", {0: 1}, rn=2, imm=0x1000, mode1=0x00018000), err(US), "TRUNC before unsupported (imm 4096)"),
    (mk("add_i32", {1: 1}, rn=16, rx=1, ry=1, mode1=0x00002000), err(US), "ALUSAT before bad_register"),
    (mk("add_f32", {1: ONE, 2: ONE}, rx=1, ry=2, cond="eq", mode1=0x00008000), err(US),
     "TRUNC before a false condition"),
    (mk("mode1_store_abs", imm=0xC200, regions=[], mode1=0x00000003), err(US), "BR8 | BR0 before bad_address"),
    # MODE1 stores
    (mk("mode1_store_abs", imm=0xC200, regions=RW, mode1=0x000744FC), ok({}, 0, {0xC200: 0x000744FC}),
     "DM(0xC200) = MODE1, carried bits"),
    (mk("mode1_store_abs", imm=0xC200, regions=RW, mode1=Z, st=ALL), ok({}, ALL, {0xC200: 0}),
     "MODE1 = 0, status unchanged"),
    (mk("mode1_store_abs", imm=0xC201, regions=[REG], mode1=0xFFFF5FFC), ok({}, 0, {0xC201: 0xFFFF5FFC}),
     "every carried and reserved bit"),
    (mk("mode1_store_abs", imm=0xC200, regions=[RO], mode1=D), err(BA), "read-only region"),
    (mk("mode1_store_abs", imm=0xC300, regions=[REG], mode1=D), err(BA), "no region"),
    (mk("mode1_store", ireg=3, imm=0x10, dag_in={"I3": 0xC100, "L3": 0, "B3": 0}, regions=RW, mode1=0x00011800),
     ok({}, 0, {0xC110: 0x00011800}), "DM(0x10, I3) = MODE1"),
    (mk("mode1_store", ireg=0, imm=0xC210, dag_in={"I0": 0xFFFFFFF0, "L0": 4, "B0": 0xFFFFFFF0}, regions=RW,
        mode1=0x00001800), ok({}, 0, {0xC200: 0x00001800}), "Type 15 wraps mod 2^32, L ignored"),
    (mk("mode1_store", ireg=7, imm=0, dag_in={"I7": 0xC2FF, "L7": 0, "B7": 0}, regions=RW, mode1=D),
     ok({}, 0, {0xC2FF: D}), "I7 premodify is allowed"),
    (mk("mode1_store", ireg=8, imm=0, regions=RW, mode1=D), err(BR), "ireg 8"),
    (mk("mode1_store", ireg=8, imm=0, regions=RW, mode1=0x00008000), err(US), "TRUNC before bad_register"),
    (mk("mode1_store", ireg=2, imm=1, dag_in={"I2": 0xC2FF, "L2": 0, "B2": 0}, regions=[REG], mode1=Z),
     err(BA), "address C300 outside the region"),
]


def hand_rows():
    rows = []
    for idx, (inp, exp, note) in enumerate(HAND):
        row = op_row(inp)
        check(idx, note, row, exp)
        rows.append(row)
    return rows


# ------------------------------------------------------------------ earlier fixed rows under MODE1 = 0x00010000

def _st6(s):
    return s if s is None else f"{int(s, 16):06x}"


def _empty(op, **kw):
    base = {"tag": None, "op": op, "cond": "always", "rn": 0, "rx": 0, "ry": 0, "ra": 0, "rs": 0, "rxa": 0,
            "rya": 0, "ireg": 0, "mreg": 0, "imm": "00000000", "dag": "none", "mode1": h8(D), "in": {},
            "dag_in": {}, "dm_in": {}, "regions": [], "status_in": "000000"}
    base.update(kw)
    return base


def _with_x(regs):
    out = {}
    for k in sorted(regs, key=lambda s: int(s[1:])):
        out[k] = regs[k]
        out["X" + k[1:]] = "00"
    return out


def _bad(status):
    return {"status": status, "computed": None, "result": None, "dag_out": None, "dm_out": None, "status_out": None}


def from_v3(r):
    """lab.v3ops.v1 row -> (v11 inputs, expected outcome)."""
    op = r["op"]
    one = op == "pass_f32"
    regs = {"R1": r["x"]} if one else {"R1": r["x"], "R2": r["y"]}
    inp = _empty(op, tag="v3", rn=0 if op != "comp_f32" else 0, rx=1, ry=0 if one else 2, **{"in": _with_x(regs)},
                 status_in=_st6(r["status_in"]))
    if r.get("error"):
        return inp, _bad(r["error"])
    res = {} if op == "comp_f32" else {"R0": r["result"], "X0": "00"}
    return inp, {"status": "ok", "computed": True, "result": res, "dag_out": {}, "dm_out": {},
                 "status_out": _st6(r["status_out"])}


def from_v5(r):
    """lab.v5ops.v1 row -> (v11 inputs, expected outcome); xm R0, ym R4, xa R8, ya R12."""
    op = r["op"]
    rn, ra, rs = {"none": (1, 9, 10), "m=a": (9, 9, 10), "m=s": (10, 9, 10)}[r["overlap"]]
    if op == "addsub_f32":
        rn, regs = 0, {"R8": r["xa"], "R12": r["ya"]}
    else:
        regs = {"R0": r["xm"], "R4": r["ym"], "R8": r["xa"], "R12": r["ya"]}
    inp = _empty(op, tag="v5", rn=rn, rx=0 if op == "addsub_f32" else 0, ry=0 if op == "addsub_f32" else 4, ra=ra,
                 rs=rs if op in ("addsub_f32", "mf_mul_addsub") else 0, rxa=8, rya=12, **{"in": _with_x(regs)},
                 status_in=_st6(r["status_in"]))
    if r.get("error"):
        return inp, _bad(r["error"])
    dest = {"m": rn, "a": ra, "s": rs}
    res = {}
    for k in sorted(r["written"], key=lambda c: dest[c]):
        res[f"R{dest[k]}"], res[f"X{dest[k]}"] = r["written"][k], "00"
    return inp, {"status": "ok", "computed": True, "result": res, "dag_out": {}, "dm_out": {},
                 "status_out": _st6(r["status_out"])}


def _x_result(res, x="00"):
    out = {}
    for k in sorted(res, key=lambda s: int(s[1:])):
        out[k] = res[k]
        out["X" + k[1:]] = x
    return out


def float_ext(word):
    """DOMAIN_V11 section 3.3: the 8 significand bits below binary32 of the
    exact FLOAT value of int32 `word` (the scale does not change them)."""
    m = abs(word - (1 << 32) if word & SIGN else word)
    return 0 if m == 0 else (m << (32 - m.bit_length())) & 0xFF


def from_v8(r):
    """The one change from v0.10: FLOAT writes x = the remaining 8 bits."""
    op = r["op"]
    inp = _empty(op, tag="v8", cond=r["cond"], rn=r["rn"], rx=r["rx"], ry=r["ry"], **{"in": _with_x(r["in"])},
                 status_in=_st6(r["status_in"]))
    if r["status"] != "ok":
        return inp, _bad(r["status"])
    res = _x_result(r["result"])
    if op in ("float_i32", "float_by_i32") and r["computed"]:
        res[f"X{r['rn']}"] = h2(float_ext(int(r["in"][f"R{r['rx']}"], 16)))
    return inp, {"status": "ok", "computed": r["computed"], "result": res, "dag_out": {},
                 "dm_out": {}, "status_out": _st6(r["status_out"])}


def from_v10(r):
    inp = _empty(r["op"], tag="v10", cond=r["cond"], rn=r["rn"], rx=r["rx"], ry=r["ry"], imm=r["imm"],
                 **{"in": _with_x(r["in"])}, status_in=r["status_in"])
    if r["status"] != "ok":
        return inp, _bad(r["status"])
    return inp, {"status": "ok", "computed": r["result"] != {} or not (r["cond"] != "always" and
                                                                       r["status_out"] == r["status_in"]),
                 "result": _x_result(r["result"]), "dag_out": {}, "dm_out": {}, "status_out": r["status_out"]}


def from_v9(r):
    inp = _empty(r["op"], tag="v9", rn=r["rn"], ireg=r["ireg"], mreg=r["mreg"], imm=r["imm"], dag=r["dag"],
                 **{"in": _with_x(r["in"])}, dag_in=r["dag_in"], dm_in=r["dm_in"], regions=r["regions"])
    if r["status"] != "ok":
        return inp, _bad(r["status"])
    return inp, {"status": "ok", "computed": True, "result": _x_result(r["result"]), "dag_out": r["dag_out"],
                 "dm_out": r["dm_out"], "status_out": "000000"}


CONVERT = {"v3": from_v3, "v5": from_v5, "v8": from_v8, "v9": from_v9, "v10": from_v10}


def same_v10_outcome(want, got):
    """v0.10 rows do not record `computed`; a false condition is ok with no
    write and the status unchanged. Compare everything else exactly."""
    a, b = dict(want), dict(got)
    if a["status"] == "ok" and a["result"] == {} and a["status_out"] == b.get("status_out"):
        a.pop("computed"), b.pop("computed")
    return a == b


def earlier_rows(seed=21065):
    """The fixed rows of the v0.3, v0.5, v0.8, v0.9 and v0.10 generators
    (count 0; v0.10 only its FIXED_OPS), converted and asserted equal."""
    import generate_v3 as g3
    import generate_v5 as g5
    import generate_v8 as g8
    import generate_v9 as g9
    import generate_v10 as g10
    src = {"v3": g3.generate(seed, 0, "ops"), "v5": g5.generate(seed, 0, "ops"), "v8": g8.generate(seed, 0, "ops"),
           "v9": g9.generate(seed, 0, "ops"), "v10": g10.generate(seed, 0, "ops")[:len(g10.FIXED_OPS)]}
    rows = []
    for tag, old in src.items():
        for r in old:
            inp, want = CONVERT[tag](r)
            row = op_row(inp)
            if not (same_v10_outcome(want, outcome(row)) if tag == "v10" else want == outcome(row)):
                raise AssertionError(f"{tag} row differs under MODE1 = 0x00010000: {r} -> {outcome(row)}")
            rows.append(row)
    return rows


# ------------------------------------------------------------------ coverage rows (seed-independent)

# 40-bit normal operands with x != 0 (and a few with x = 0)
XV = [(ONE, 0x01), (ONE, 0x80), (ONE, 0xFF), (0xBFC00000, 0x7F), (0x40490FDB, 0xA5), (0xC2F6E979, 0x12),
      (0x3EAAAAAA, 0xAB), (0x4B000000, 0x40), (0x00800000, 0x01), (0x7F7FFFFF, 0xFF), (0xBF7FFFFF, 0xFE),
      (0x3F000000, 0x03)]
X0 = [(ONE, 0), (0x40400000, 0), (0xBF000000, 0), (0x3DCCCCCD, 0), (0, 0)]
ODD = [(0, 0x01), (0x80000000, 0), (0x80000000, 0x10), (0x7F800000, 0), (0x7FC00000, 0x01), (0x00000001, 0x00)]
BIN_FLOAT = ("mul_f32", "add_f32", "sub_f32", "comp_f32", "min_f32", "max_f32")
ONE_FLOAT = ("pass_f32", "abs_f32", "neg_f32", "fix_f32", "trunc_f32")
MF = ("mf_mul_add", "mf_mul_sub", "addsub_f32", "mf_mul_addsub")


def value(reg):
    return v11.value40(*reg)


def neighbour_tie(a, p, up):
    """(r, x) operand b so that a + b (up) or a - b is exactly halfway between
    two p-bit significands; a's own parity then decides the rounding."""
    va = value(a)
    E = v11.v8.exponent(abs(va))
    return f40(pow2(E - p)) if up else f40(pow2(E - p))


def mf_regs(op, xm, ym, xa, ya):
    if op == "addsub_f32":
        return {8: xa, 12: ya}
    return {0: xm, 4: ym, 8: xa, 12: ya}


def mf_row(op, xm, ym, xa, ya, mode1, tag, st=0, rn=1, ra=9, rs=10):
    kw = dict(ra=ra, rxa=8, rya=12)
    if op != "addsub_f32":
        kw.update(rn=rn, rx=0, ry=4)
    if op in ("addsub_f32", "mf_mul_addsub"):
        kw["rs"] = rs
    return mk(op, mf_regs(op, xm, ym, xa, ya), tag=tag, mode1=mode1, st=st, **kw)


def float_rows():
    """Per float op and RND32 value: x != 0 operands, ties at the 32-bit (and
    24-bit) boundary, equal r with different x, invalid 40-bit patterns."""
    rows = []
    for mode1 in MODES:
        t = "rnd32_%d" % (mode1 >> 16)
        for j, op in enumerate(BIN_FLOAT):
            for i, a in enumerate(XV):
                b = XV[(i + j + 1) % len(XV)] if i % 3 else X0[i % len(X0)]
                rows.append(mk(op, {1: a, 2: b}, rx=1, ry=2, mode1=mode1, tag=f"cov:{t}:x", st=ALL if i % 2 else 0))
            for a in (ODD + [(ONE, 0)])[:7]:
                rows.append(mk(op, {1: a, 2: (ONE, 0x01)}, rx=1, ry=2, mode1=mode1, tag=f"cov:{t}:invalid"))
            # equal r, different x (both orders, both signs)
            for r0 in (ONE, 0xC0490FDB, 0x00800000):
                for xa, xb in ((0x01, 0x02), (0xFF, 0x00), (0x00, 0x80)):
                    rows.append(mk(op, {1: (r0, xa), 2: (r0, xb)}, rx=1, ry=2, mode1=mode1, tag=f"cov:{t}:same_r"))
            rows.append(mk(op, {1: (ONE, 0x40)}, rx=1, ry=1, mode1=mode1, tag=f"cov:{t}:same_reg"))
        for op in ("mul_f32", "add_f32", "sub_f32"):
            for a in XV[:8] + X0[:4]:
                for p in (32, 24):
                    if op == "mul_f32":
                        k = v11.v8.exponent(abs(value(a))) if value(a) else 0
                        a2 = f40(Fraction(3, 2) * pow2(k) * (-1 if value(a) < 0 else 1))
                        b = f40(1 + pow2(1 - p) * (1 if a[1] % 2 else 3))     # 1.5 (1 + odd 2^(1-p)): a tie
                        rows.append(mk(op, {1: a2, 2: b}, rx=1, ry=2, mode1=mode1, tag=f"cov:{t}:tie{p}"))
                    elif value(a) != 0:
                        b = neighbour_tie(a, p, True)
                        if value(a) < 0:
                            b = (b[0] | SIGN, b[1])
                        rows.append(mk(op, {1: a, 2: b}, rx=1, ry=2, mode1=mode1, tag=f"cov:{t}:tie{p}"))
        for j, op in enumerate(ONE_FLOAT):
            for a in XV + X0 + ODD:
                rows.append(mk(op, {1: a}, rx=1, mode1=mode1, tag=f"cov:{t}:x"))
        for op in MF:
            for i in range(6):
                xm, ym = XV[i % 4] if op != "addsub_f32" else None, XV[4 + i % 4] if op != "addsub_f32" else None
                xm = (xm[0] & 0x80FFFFFF | 0x3F000000, xm[1]) if xm else None
                xa, ya = XV[(i + 1) % len(XV)], XV[(i + 5) % len(XV)]
                rows.append(mf_row(op, xm, ym, xa, ya, mode1, f"cov:{t}:x", st=ALL if i % 2 else 0))
            for p in (32, 24):
                b = f40(1 + pow2(1 - p))
                rows.append(mf_row(op, (ONE5, 0), b, P32, f40(pow2(-p)), mode1, f"cov:{t}:tie{p}"))
                rows.append(mf_row(op, (ONE5, 0), (ONE, 0x01), (ONE, 0x03), f40(pow2(-p)), mode1, f"cov:{t}:tie{p}"))
            rows.append(mf_row(op, (ONE, 1), (ONE, 1), (ONE, 1), (ONE, 1), mode1, f"cov:{t}:same_r"))
            rows.append(mf_row(op, (0, 1), (ONE, 0), (ONE, 0), (0x40000000, 0), mode1, f"cov:{t}:invalid"))
            if op != "addsub_f32":
                rows.append(mf_row(op, (ONE5, 0), (ONE, 1), (ONE, 3), (0x2F800000, 0), mode1, f"cov:{t}:overlap",
                                   rn=9))
    return rows


def cvt_rows():
    """FIX/TRUNC of 40-bit operands near halves and the domain bounds, FLOAT of
    int32 values with more than 24 significant bits (with and without scale)."""
    rows = []
    halves = []
    for n in (0, 1, 2, 3, 7, 1 << 20, (1 << 30) - 1):
        for sgn in (1, -1):
            base = Fraction(2 * n + 1, 2)
            E = v11.v8.exponent(base)
            for d in (0, 1, -1):
                v = sgn * (base + d * pow2(E - 31))
                if v != 0 and abs(v) >= v11.MIN_NORMAL:
                    halves.append(f40(v))
    bounds = [MAX31, (0x4EFFFFFF, 0xFF), (0xCEFFFFFF, 0xFF), (0xCEFFFFFF, 0xFE), f40((1 << 31) - Fraction(3, 2)), f40(-(1 << 31) + Fraction(1, 2)), f40(-(1 << 31) + 1),
              (0x4F000000, 0), (0xCF000000, 0), (0xCF000000, 0x01), (0x00800000, 0x01), (0x00800000, 0),
              f40(Fraction(-1, 2) - pow2(-32)), f40(-1 + pow2(-31)), f40(Fraction(-1, 2)), (0x4EFFFFFF, 0xFC)]
    for mode1 in MODES:
        t = "rnd32_%d" % (mode1 >> 16)
        for a in halves + bounds:
            for op in ("fix_f32", "trunc_f32"):
                rows.append(mk(op, {1: a}, rx=1, mode1=mode1, tag=f"cov:{t}:cvt"))
        for a, s in ((P32, 30), (P32, 31), ((ONE, 0x80), 0), ((0x3F7FFFFF, 0xFE), 31),
                     ((0xBF7FFFFF, 0xFF), 31), ((0x3F7FFFFF, 0xFF), 31), ((ONE, 0x01), -128), ((ONE, 0x01), 127), ((ONE, 0x01), 128),
                     ((0x40400000, 0x40), 29), (f40(Fraction(5, 2) + pow2(-30)), 0)):
            for op in ("fix_by_f32", "trunc_by_f32"):
                rows.append(mk(op, {1: a, 2: s & M32}, rx=1, ry=2, mode1=mode1, tag=f"cov:{t}:cvt"))
        for a in halves[::2]:
            for s in (0, -1):
                for op in ("fix_by_f32", "trunc_by_f32"):
                    rows.append(mk(op, {1: a, 2: s & M32}, rx=1, ry=2, mode1=mode1, tag=f"cov:{t}:cvt"))
        for i, w in enumerate((0x01000003, 0x7FFFFFFF, 0x80000001, 0xFFFFFFFF, 0x12345679, 0x80000000, 0x00FFFFFF,
                               0x5FFFFFFF, 0xC0000001, 0)):
            rows.append(mk("float_i32", {1: w}, rx=1, mode1=mode1, tag=f"cov:{t}:float"))
            for s in (-31, -1, 5, -128, 127):
                rows.append(mk("float_by_i32", {1: w, 2: s & M32}, rx=1, ry=2, mode1=mode1, tag=f"cov:{t}:float"))
    return rows


def chain_rows():
    """FLOAT of an int32 with more than 24 significant bits, then a float
    consumer that reads the 40-bit result (q31_pan's path, HV-float40). The
    consumer's R3/X3 inputs are the FLOAT row's result."""
    rows = []
    consumers = (("mul_f32", (0x3F400000, 0)), ("mul_f32", (ONE5, 0)), ("add_f32", (0x2F800000, 0)),
                 ("fix_by_f32", (31, 0)), ("comp_f32", None), ("pass_f32", None), ("trunc_by_f32", (31, 0)),
                 ("min_f32", None))
    n = 0
    for mode1 in MODES:
        t = "rnd32_%d" % (mode1 >> 16)
        for w, s in ((0x7FFFFFFF, -31), (0x5FFFFFFF, -31), (0x01000003, 0), (0x80000001, -31), (0x12345679, -31),
                     (0xC0000001, -31), (0x7FFFFF7F, -31), (0x00FFFFFF, 0)):
            for op, other in consumers:
                tag = f"chain:{t}:{n}"
                f = mk("float_by_i32", {1: w, 2: s & M32}, rn=3, rx=1, ry=2, mode1=mode1, tag=tag + ":0")
                fr = op_row(f)
                if fr["status"] != "ok":
                    raise AssertionError("chain FLOAT rejected")
                r3 = (int(fr["result"]["R3"], 16), int(fr["result"]["X3"], 16))
                if op in ("comp_f32", "min_f32"):
                    other = (r3[0], 0)                  # the same r, x = 0: equal only under RND32 = 1
                if op == "pass_f32":
                    c = mk(op, {3: r3}, rn=4, rx=3, mode1=mode1, tag=tag + ":1")
                else:
                    c = mk(op, {3: r3, 5: other}, rn=4, rx=3, ry=5, mode1=mode1, tag=tag + ":1")
                rows += [f, c]
                n += 1
    return rows


FIXED_PT = ("add_i32", "mul_ssfr") + tuple(op for op in v11.V8_OPS if op not in v11.FLOAT_FN)


def fixed_rows():
    """Every fixed-point op (ALU, SSFR, shifter) on registers with x != 0, both
    RND32 values: x is ignored and the result has x = 0."""
    rows = []
    vals = [(0x12345678, 0xAB), (0x80000001, 0x01), (0x7FFFFFFF, 0xFF), (0x00000005, 0x80), (0xFFFFFFF0, 0x7F)]
    for mode1 in MODES + (0x000744FC,):
        t = "rnd32_%d" % (mode1 >> 16 & 1)
        for j, op in enumerate(FIXED_PT):
            a, b = vals[j % len(vals)], vals[(j + 2) % len(vals)]
            if op == "mul_ssfr":
                a, b = (0x40000000, 0xAB), (0x20000000, 0xCD)
            if op == "clip_i32":
                a = (0x00000123, 0xAB)
            used = v11.V3_OPS[op][1] if op in v11.V3_OPS else v11.V8_OPS[op][1]
            regs = {1: a} if used == ("rx",) else {1: a, 2: b}
            rows.append(mk(op, regs, rn=3, rx=1, ry=2 if len(regs) == 2 else 0, mode1=mode1,
                           st=v11.B["ac"] if j % 2 else 0, tag=f"cov:{t}:fixed_x"))
        for j, op in enumerate(v11.SHIFTER_OPS):
            a = vals[j % len(vals)]
            if op.endswith("_r"):
                y = (j % 31 + 1 if "shift" in op or op.startswith("rot") else
                     (j % 31) if op[:4] in ("bclr", "bset", "btgl", "btst") else 4 | 8 << 6, 0x5A)
                regs = {0: a, 1: y}
                kw = dict(rn=2, rx=0, ry=1)
                imm = 0
            else:
                regs = {0: a}
                kw = dict(rn=2, rx=0)
                imm = 3 if not ("fdep" in op or "fext" in op) else 4 | 8 << 6
            if v11.v10.is_or(op):
                regs[2] = (0x00F00000, 0x33)
            if v11.v10.base_of(op) == "btst":
                kw["rn"] = 0
            rows.append(mk(op, regs, imm=imm, mode1=mode1, tag=f"cov:{t}:fixed_x", **kw))
    return rows


def mem_rows():
    """DM loads (x = 0 in the result) and stores (r only) in every form, with
    x != 0 in the stored register, both RND32 values."""
    rows = []
    dm = {0xC200 + k: 0x3F800000 + k for k in range(8)}
    for mode1 in MODES:
        t = "rnd32_%d" % (mode1 >> 16)
        for op, kw in (("dm_load_abs", {"imm": 0xC203}), ("dm_load", {"ireg": 1, "imm": 2}),
                       ("dm_load_post", {"ireg": 1, "mreg": 2}), ("dm_load_pre", {"ireg": 1, "mreg": 2}),
                       ("dm_load_post6", {"ireg": 1, "imm": 0x3F}), ("dm_load_pre6", {"ireg": 1, "imm": 5})):
            dag = {"I1": 0xC200, "L1": 0, "B1": 0}
            if "mreg" in kw:
                dag = {"I1": 0xC200, "M2": 1, "L1": 0, "B1": 0}
            rows.append(mk(op, rn=4, mode1=mode1, dm_in=dm, regions=RW, dag_in={} if op == "dm_load_abs" else dag,
                           tag=f"cov:{t}:mem", **kw))
        for op, kw in (("dm_store_abs", {"imm": 0xC203}), ("dm_store", {"ireg": 1, "imm": 2}),
                       ("dm_store_post", {"ireg": 1, "mreg": 2}), ("dm_store_pre", {"ireg": 1, "mreg": 2}),
                       ("dm_store_post6", {"ireg": 1, "imm": 0x3F}), ("dm_store_pre6", {"ireg": 1, "imm": 5})):
            dag = {"I1": 0xC200, "L1": 0, "B1": 0}
            if "mreg" in kw:
                dag = {"I1": 0xC200, "M2": 1, "L1": 0, "B1": 0}
            for reg in ((0x3F800001, 0xFF), (0xBF7FFFFF, 0x80), (0x00000000, 0x01)):
                rows.append(mk(op, {4: reg}, rn=4, mode1=mode1, regions=RW,
                               dag_in={} if op == "dm_store_abs" else dag, tag=f"cov:{t}:mem", **kw))
        rows.append(mk("load_imm", rn=6, imm=0xDEADBEEF, mode1=mode1, tag=f"cov:{t}:mem"))
    return rows


def mode1_rows():
    """Each required-0 bit (alone, with RND32, with carried bits) on one op per
    family; MODE1 stores with carried bits."""
    rows = []
    probes = [
        lambda m: mk("mul_f32", {1: ONE, 2: ONE}, rx=1, ry=2, mode1=m, tag="mode1:required0"),
        lambda m: mk("fix_f32", {1: (0x40200000, 0x01)}, rx=1, mode1=m, tag="mode1:required0"),
        lambda m: mk("add_i32", {1: 1, 2: 2}, rx=1, ry=2, mode1=m, tag="mode1:required0"),
        lambda m: mk("lshift_r", {0: 1, 1: 1}, rn=2, rx=0, ry=1, mode1=m, tag="mode1:required0"),
        lambda m: mk("mf_mul_add", {0: ONE, 4: ONE, 8: ONE, 12: ONE}, rn=1, rx=0, ry=4, ra=9, rxa=8, rya=12,
                     mode1=m, tag="mode1:required0"),
        lambda m: mk("dm_store_abs", {4: (ONE, 0x80)}, rn=4, imm=0xC200, regions=RW, mode1=m, tag="mode1:required0"),
        lambda m: mk("load_imm", rn=1, imm=5, mode1=m, tag="mode1:required0"),
        lambda m: mk("mode1_store_abs", imm=0xC200, regions=RW, mode1=m, tag="mode1:required0"),
        lambda m: mk("mode1_store", ireg=1, imm=0, dag_in={"I1": 0xC200, "L1": 0, "B1": 0}, regions=RW, mode1=m,
                     tag="mode1:required0"),
        lambda m: mk("dm_load_post", rn=4, ireg=1, mreg=0, dag_in={"I1": 0xC200, "M0": 1, "L1": 0, "B1": 0},
                     dm_in={0xC200: 1}, regions=RW, mode1=m, tag="mode1:required0"),
    ]
    for name, bit in v11.REQUIRED_BITS.items():
        for extra in (0, D, 0x000744FC, 0xFFFF5FFC):
            for p in probes:
                rows.append(p(bit | extra))
    for m in (0, D) + CARRIED + tuple(v11.CARRIED_BITS.values()) + (0x80000000, 0x7FF80000):
        rows.append(mk("mode1_store_abs", imm=0xC2A0, regions=RW, mode1=m, tag="mode1:store", st=ALL if m & 4 else 0))
        rows.append(mk("mode1_store", ireg=5, imm=0xFFFFFFFF, dag_in={"I5": 0xC2A1, "L5": 0, "B5": 0}, regions=RW,
                       mode1=m, tag="mode1:store"))
        rows.append(mk("add_f32", {1: P32, 2: (H32, 0)}, rx=1, ry=2, mode1=m, tag="mode1:carried"))
    return rows


def coverage_rows():
    return [op_row(r) for r in float_rows() + cvt_rows() + chain_rows() + fixed_rows() + mem_rows() + mode1_rows()]


# ------------------------------------------------------------------ drawn rows

DRAW_OPS = tuple(v11.FLOAT_OPS) * 2 + FIXED_PT + ("lshift_r", "fext_i", "or_ashift_r", "btst_i") + \
    ("dm_load_abs", "dm_store_abs", "dm_store", "load_imm", "mode1_store_abs", "mode1_store")


def draw_mode1(rng):
    c = rng.below(32)
    if c == 0:
        return list(v11.REQUIRED_BITS.values())[rng.below(4)] | (D if rng.below(2) else 0)
    base = D if c % 2 else 0
    if c < 8:
        base |= rng.below(TWO32) & ~v11.REQUIRED_ZERO & ~v11.RND32 & M32
    return base


def draw_f40(rng):
    c = rng.below(32)
    if c == 0:
        return ODD[rng.below(len(ODD))]
    if c == 1:
        return (0, 0)
    if c == 2:
        return XV[rng.below(len(XV))]
    e = 127 + rng.between(-8, 8) if c < 28 else rng.between(1, 254)
    r = (rng.below(2) << 31) | (e << 23) | rng.below(1 << 23)
    x = rng.below(256) if rng.below(4) else 0
    return (r, x)


def draw_word(rng):
    c = rng.below(8)
    if c == 0:
        return (0x80000000, 0x7FFFFFFF, 0xFFFFFFFF, 0, 1, 0x01000003)[rng.below(6)]
    if c == 1:
        return rng.below(1 << 25)
    return rng.below(TWO32)


def draw_status(rng, cond):
    c = rng.below(8)
    st = 0 if c == 0 else ALL if c == 1 else rng.below(ALL + 1)
    if cond not in ("always", "eq", "ne") and rng.below(4):
        if st & AZ and st & AN:
            st &= ~AN
        if st & AV and not st & AF:
            st |= AF
    return st


def draw_row(rng, op):
    mode1 = draw_mode1(rng)
    fam = v11.family(op)
    x8 = lambda: rng.below(256) if rng.below(2) else 0  # noqa: E731
    if fam in ("v3", "v8", "mf", "shifter"):
        cond = "always" if rng.below(4) else v11.CONDS[1 + rng.below(6)]
        st = draw_status(rng, cond)
    if fam in ("v3", "v8"):
        used = (v11.V3_OPS if fam == "v3" else v11.V8_OPS)[op]
        rn, rx, ry = rng.below(16), rng.below(16), rng.below(16)
        if rng.below(64) == 0:
            rn = 16 + rng.below(16)
        ins = {"op": op, "rn": rn, "rx": rx, "ry": ry}
        regs = {}
        for f in used[1]:
            k = ins[f]
            if k in regs:
                continue
            if op in v11.FLOAT_FN and not (op in ("float_i32", "float_by_i32") or (f == "ry" and "_by" in op)):
                regs[k] = draw_f40(rng)
            elif f == "ry" and "_by" in op:
                regs[k] = ((rng.between(-40, 40) if rng.below(8) else rng.between(-130, 130)) & M32, x8())
            else:
                regs[k] = (draw_word(rng), x8())
        kw = {f: ins[f] for f in ("rn", "rx", "ry")}
        return mk(op, regs, cond=cond, mode1=mode1, st=st, tag="draw", **kw)
    if fam == "mf":
        if op == "addsub_f32":
            rxa, rya = rng.below(16), rng.below(16)
            ra, rs = rng.below(16), rng.below(16)
            if ra == rs and rng.below(8):
                rs = (ra + 1) % 16
            regs = {rxa: draw_f40(rng)}
            if rya not in regs:
                regs[rya] = draw_f40(rng)
            return mk(op, regs, ra=ra, rs=rs, rxa=rxa, rya=rya, cond=cond, mode1=mode1, st=st, tag="draw")
        rx, ry, rxa, rya = rng.below(4), 4 + rng.below(4), 8 + rng.below(4), 12 + rng.below(4)
        rn, ra = rng.below(16), rng.below(16)
        rs = rng.below(16) if op == "mf_mul_addsub" else 0
        if op == "mf_mul_addsub" and ra == rs and rng.below(8):
            rs = (ra + 1) % 16
        regs = {k: draw_f40(rng) for k in (rx, ry, rxa, rya)}
        return mk(op, regs, rn=rn, rx=rx, ry=ry, ra=ra, rs=rs, rxa=rxa, rya=rya, cond=cond, mode1=mode1, st=st,
                  tag="draw")
    if fam == "shifter":
        rn, rx, ry = rng.below(16), rng.below(16), rng.below(16)
        if op.endswith("_r"):
            y = rng.between(-31, 31) & M32 if "shift" in op else rng.between(1, 31) << 6 if "fext" in op \
                else rng.below(40)
            imm = 0
        else:
            imm = (4 | 12 << 6) if "fext" in op else rng.below(32)
            ry = 0
        if v11.v10.base_of(op) == "btst":
            rn = 0
        ins = {"op": op, "rn": rn, "rx": rx, "ry": ry}
        regs = {rx: (draw_word(rng), x8())}
        for k in v11.reads(ins):
            if k not in regs:
                regs[k] = ((y if k == ry and op.endswith("_r") else draw_word(rng)), x8())
        if op.endswith("_r") and ry == rx:
            pass
        return mk(op, regs, rn=rn, rx=rx, ry=ry, imm=imm, cond=cond, mode1=mode1, st=st, tag="draw")
    st = rng.below(ALL + 1)
    a = 0xC000 + rng.below(0x400)
    region = RW if rng.below(8) else [RO | {"first": h8(a & ~0xFF), "last": h8(a | 0xFF)}]
    if op == "load_imm":
        return mk(op, rn=rng.below(16), imm=draw_word(rng), mode1=mode1, st=st, tag="draw")
    if op == "dm_load_abs":
        dm = {a: draw_word(rng)} if rng.below(8) else {}
        return mk(op, rn=rng.below(16), imm=a, dm_in=dm, regions=region, mode1=mode1, st=st, tag="draw")
    if op == "dm_store_abs":
        rn = rng.below(16)
        return mk(op, {rn: draw_f40(rng)}, rn=rn, imm=a, regions=region, mode1=mode1, st=st, tag="draw")
    k = rng.below(8)
    i = rng.below(TWO32)
    imm = (a - i) % TWO32
    dag = {f"I{k}": i, f"L{k}": rng.below(16) if rng.below(4) == 0 else 0, f"B{k}": rng.below(TWO32)}
    if op == "dm_store":
        rn = rng.below(16)
        return mk(op, {rn: draw_f40(rng)}, rn=rn, ireg=k, imm=imm, dag_in=dag, regions=region, mode1=mode1, st=st,
                  tag="draw")
    if op == "mode1_store":
        return mk(op, ireg=k, imm=imm, dag_in=dag, regions=region, mode1=mode1, st=st, tag="draw")
    return mk(op, imm=a, regions=region, mode1=mode1, st=st, tag="draw")


def gen_rows(seed, count):
    rows = hand_rows() + earlier_rows() + coverage_rows()
    seen = {json.dumps([r[k] for k in ROW_IN[1:]], sort_keys=True) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR)
    out = []
    while len(out) < count:
        inp = draw_row(rng, DRAW_OPS[len(out) % len(DRAW_OPS)])          # round robin
        key = json.dumps([inp[k] for k in ROW_IN[1:]], sort_keys=True)
        if key in seen:
            continue
        try:
            row = op_row(inp)
        except v11.Ambiguous:
            continue                                                     # open cases: never emitted
        seen.add(key)
        out.append(row)
    return rows + out


def generate(seed, count):
    if isinstance(seed, bool) or not (0 <= seed <= M64):
        raise ValueError("seed must be in [0, 2^64)")
    if not (0 <= count <= MAX_COUNT):
        raise ValueError(f"count must be in [0, {MAX_COUNT}]")
    return gen_rows(seed, count)


def render(rows):
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows)
    return '{"schema":"' + SCHEMA + '","mode":"' + MODE + '","rows":[\n' + body + "]}\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--count", type=int, required=True)
    a = p.parse_args(argv)
    try:
        text = render(generate(a.seed, a.count))
    except ValueError as e:
        p.error(str(e))
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
