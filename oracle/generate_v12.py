#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.12 (include/lab/DOMAIN_V12.md, D-039).

Usage:
  python3 -I -B oracle/generate_v12.py --seed 21065 --count 1024 > ops.json

lab.v12ops.v1: lab.v11ops.v1 plus an `unknown` list of Status field names in
`in` and in `result` (DOMAIN_V12 section 4), and a `source` field (null, or
the observed T3 row a replay row reproduces). Sections, in order: hand rows
(asserted), seed-independent coverage rows (L1-L10, unknown flags,
conditions, not lifted, RND32 = 1), the T3 replays, the v0.11 regression
slice (asserted equal to v0.11), then `count` drawn rows.
Schema, sections, seed and readings: oracle/ORACLE.md, "Contract v0.12".
"""
import argparse
import itertools
import json
import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import v11_exact as v11  # noqa: E402
import v12_exact as v12  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

SCHEMA, MODE = "lab.v12ops.v1", "v12-ops"
SEED_XOR = 0x5631_3200_0000_0000                  # "V12": not the v3-v11 streams
V11_SEED, V11_COUNT = 21065, 1024                 # the regression slice is the pinned v0.11 output
M32, SIGN, TWO32 = 0xFFFFFFFF, 0x80000000, 1 << 32
ALL = v12.ALL
D, Z, CARD = 0x00010000, 0x00000000, 0x000014FC   # RND32 = 1, RND32 = 0, the card's MODE1 (D-034)
MODES = (Z, D)
ROW_IN = ("tag", "source", "op", "cond", "rn", "rx", "ry", "ra", "rs", "rxa", "rya", "ireg", "mreg", "imm", "dag",
          "mode1", "in", "dag_in", "dm_in", "regions", "status_in")
ROW_OUT = ("status", "computed", "result", "dag_out", "dm_out", "status_out")
FIELDS = ("rn", "rx", "ry", "ra", "rs", "rxa", "rya", "ireg", "mreg")
RW = [{"first": "0000c000", "last": "0000c3ff", "readable": True, "writable": True}]
NUM, US, BR, BA, UNS = "unsupported_number", "unsupported_state", "bad_register", "bad_address", "unsupported"
B = v12.B
ONE, ONE5, HALF, TWO = 0x3F800000, 0x3FC00000, 0x3F000000, 0x40000000
NEG_ONE = 0xBF800000
T3_TABLES = {"t3": "t3-20261228-224105.tsv", "t3r2": "t3r2-20261229-094758.tsv"}


def h8(a):
    return f"{a:08x}"


def h2(a):
    return f"{a:02x}"


def h6(a):
    return f"{a:06x}"


def f40(v):
    return v11.exact40(Fraction(v))


def pow2(k):
    return Fraction(2) ** k


def neg(reg):
    return (reg[0] ^ SIGN, reg[1])


def umask(u):
    return u if isinstance(u, int) else v12.mask_of(u)


# ------------------------------------------------------------------ rows

def mk(op, regs=None, *, tag="fixed", source=None, cond="always", mode1=Z, st=0, unk=0, imm=0, dag="none",
       dag_in=None, dm_in=None, regions=None, canonical=True, **fields):
    """Input part of a row. regs: index -> (r, x) or r (x = 0), exactly the
    registers the op reads. unk: mask or names (canonical: st & unk = 0)."""
    unk = umask(unk)
    if st & unk and canonical:
        raise ValueError(f"{op}: non-canonical status/unknown")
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
    inmap["unknown"] = v12.names(unk)
    row = {"tag": tag, "source": source, "op": op, "cond": cond}
    row.update({f: ins[f] for f in FIELDS[:-2]})
    row.update(ireg=ins["ireg"], mreg=ins["mreg"], imm=h8(imm), dag=dag, mode1=h8(mode1), **{"in": inmap},
               dag_in={k: h8(v) for k, v in (dag_in or {}).items()},
               dm_in={h8(a): h8(v) for a, v in sorted((dm_in or {}).items())},
               regions=list(regions if regions is not None else []), status_in=h6(st))
    return row


def machine(inp):
    ins = {k: inp[k] for k in ("op", "cond", "dag") + FIELDS}
    ins["imm"] = int(inp["imm"], 16)
    regs = {k: v for k, v in inp["in"].items() if k != "unknown"}
    r = {int(k[1:]): int(v, 16) for k, v in regs.items() if k[0] == "R"}
    x = {int(k[1:]): int(v, 16) for k, v in regs.items() if k[0] == "X"}
    m = {"mode1": int(inp["mode1"], 16), "r": r, "x": x, "status": int(inp["status_in"], 16),
         "unknown": v12.mask_of(inp["in"]["unknown"]),
         "dag": {k: int(v, 16) for k, v in inp["dag_in"].items()},
         "dm": {int(a, 16): int(v, 16) for a, v in inp["dm_in"].items()},
         "regions": [{"first": int(g["first"], 16), "last": int(g["last"], 16), "readable": g["readable"],
                      "writable": g["writable"]} for g in inp["regions"]]}
    return ins, m


def op_row(inp):
    """Full row: inputs plus the primary's outcome. Raises v12.Ambiguous."""
    row = {k: inp[k] for k in ROW_IN}
    ins, m = machine(inp)
    try:
        out = v12.execute(ins, m)
    except v12.Rejected as e:
        row.update(status=e.error, computed=None, result=None, dag_out=None, dm_out=None, status_out=None)
        return row
    res = {}
    for k in sorted(out["result"]):
        r, x = out["result"][k]
        res[f"R{k}"], res[f"X{k}"] = h8(r), h2(x)
    res["unknown"] = v12.names(out["unknown"])
    row.update(status="ok", computed=out["computed"], result=res,
               dag_out={k: h8(v) for k, v in out["dag_out"].items()},
               dm_out={h8(a): h8(v) for a, v in sorted(out["dm_out"].items())}, status_out=h6(out["status"]))
    return row


def outcome(row):
    return {k: row[k] for k in ROW_OUT}


def ok(result, st=None, unk=(), dm=None):
    """Expected outcome: result {k: (r, x)} (None: not checked), status_out, unknown names."""
    return ("ok", result, st, list(unk), dm)


def err(e):
    return (e, None, None, None, None)


def check(idx, note, row, exp):
    status, result, st, unk, dm = exp
    bad = row["status"] != status
    if status == "ok" and not bad:
        got = {k: v for k, v in row["result"].items() if k != "unknown"}
        want = {}
        for k, (r, x) in (result or {}).items():
            want[f"R{k}"], want[f"X{k}"] = h8(r), h2(x)
        bad = (result is not None and got != want) or (st is not None and row["status_out"] != h6(st)) \
            or row["result"]["unknown"] != v12.names(v12.mask_of(unk)) \
            or (dm is not None and row["dm_out"] != {h8(a): h8(v) for a, v in dm.items()})
    if bad:
        raise AssertionError(f"hand row {idx} ({note}): expected {exp}, got {outcome(row)}")


# ------------------------------------------------------------------ hand rows

AZ, AN, AV, AF, AC = B["az"], B["an"], B["av"], B["af"], B["ac"]
SV, SZ = B["sv"], B["sz"]
F31H = (0x4EFFFFFF, 0xFF)                         # 2^31 - 1/2 (40 bits)
F31 = (0x4F000000, 0)                             # 2^31
FM31 = (0xCF000000, 0)                            # -2^31
BUF = 0xC200
MARK = {BUF + k: 0x64 + k for k in range(8)}


def dag3(i, m, ln, b=BUF, a=1, mreg=1):
    return {f"I{a}": i, f"M{mreg}": m & M32, f"L{a}": ln, f"B{a}": b}


def dag4(i, ln, b=BUF, a=1):
    return {f"I{a}": i, f"L{a}": ln, f"B{a}": b}


HAND = [
    # L1
    (mk("lshift_r", {0: 0x12345678, 1: 0x100}, rn=2, rx=0, ry=1), ok({2: (0, 0)}, SZ, ["sv"]),
     "L1: LSHIFT BY 0x100 = 0, sv unknown (T3 cnt_100)"),
    (mk("ashift_r", {0: SIGN, 1: (-32) & M32}, rn=2, rx=0, ry=1), ok({2: (M32, 0)}, 0, ["sv"]),
     "L1: ASHIFT 0x80000000 BY -32 = sign fill"),
    (mk("ashift_r", {0: 0x7FFFFFFF, 1: (-40) & M32}, rn=2, rx=0, ry=1), ok({2: (0, 0)}, SZ, ["sv"]),
     "L1: ASHIFT positive BY -40 = 0"),
    (mk("rot_r", {0: 0x12345678, 1: (-40) & M32}, rn=2, rx=0, ry=1), ok({2: (0x78123456, 0)}, 0),
     "L1: ROT BY -40 = ROT BY 24, sv = 0 known"),
    (mk("or_lshift_r", {0: 0x12345678, 1: 32, 2: 0x00FF0000}, rn=2, rx=0, ry=1), ok({2: (0x00FF0000, 0)}, 0, ["sv"]),
     "L1: OR LSHIFT BY 32 keeps Rn"),
    (mk("lshift_r", {0: 1, 1: 31}, rn=2, rx=0, ry=1), ok({2: (SIGN, 0)}, SV), "L1 inside: n = 31, sv = 1 (V10)"),
    (mk("lshift_i", {0: 1}, rn=2, rx=0, imm=0x020), err(NUM), "not lifted: LSHIFT BY 32 immediate"),
    # L2
    (mk("bset_r", {0: 0, 1: M32}, rn=2, rx=0, ry=1), ok({2: (0, 0)}, SZ, ["sv"]), "L2: BSET BY -1 = Rx, sv unknown"),
    (mk("btgl_r", {0: 5, 1: 0x100}, rn=2, rx=0, ry=1), ok({2: (5, 0)}, 0, ["sv"]), "L2: BTGL BY 0x100 = Rx"),
    (mk("bclr_r", {0: 5, 1: 127}, rn=2, rx=0, ry=1), ok({2: (5, 0)}, SV), "L2 inside: BCLR BY 127, sv = 1"),
    (mk("btst_r", {0: 5, 1: M32}, rn=0, rx=0, ry=1), err(NUM), "not lifted: BTST BY -1"),
    (mk("bset_i", {0: 5}, rn=2, rx=0, imm=0xFFF), err(NUM), "not lifted: BSET BY -1 immediate"),
    # L3
    (mk("fdep_r", {0: 0xA5C3F00F, 1: 0x21C}, rn=3, rx=0, ry=1), ok({3: (0xF0000000, 0)}, 0, ["sv"]),
     "L3: FDEP 28:8 clipped (T3 over_28_8)"),
    (mk("fext_se_r", {0: 0xA5C3F00F, 1: 0x21C}, rn=3, rx=0, ry=1), ok({3: (0x0000000A, 0)}, 0, ["sv"]),
     "L3: FEXT 28:8 (SE): k < w, no extension"),
    (mk("fext_se_r", {0: 0xA5C3F00F, 1: 0xFFFFF218}, rn=3, rx=0, ry=1), ok({3: (0xFFFFFFA5, 0)}, 0, ["sv"]),
     "L3: y[31:12] ignored, value as 24:8 (SE), sv unknown"),
    (mk("or_fdep_r", {0: 0xA5C3F00F, 1: 0x004, 3: 0x0F000000}, rn=3, rx=0, ry=1), ok({3: (0x0F000000, 0)}, 0, ["sv"]),
     "L3: len6 = 0 -> z"),
    (mk("fext_r", {0: 0xA5C3F00F, 1: 0xA00}, rn=3, rx=0, ry=1), ok({3: (0xA5C3F00F, 0)}, 0, ["sv"]),
     "L3: len6 = 40 acts as 32"),
    (mk("fdep_i", {0: 0xA5C3F00F}, rn=3, rx=0, imm=0x004), err(NUM), "not lifted: FDEP immediate len6 = 0"),
    # L4
    (mk("fix_f32", {1: F31H}, rn=2, rx=1), ok({2: (M32, 0)}, AF, ["av", "an", "ai", "avs", "ais"]),
     "L4: FIX(2^31 - 1/2) -> 0xFFFFFFFF; an, av, ai, avs, ais unknown (T3 edge_p, D12-1)"),
    (mk("fix_f32", {1: neg(F31H)}, rn=2, rx=1, st=B["avs"]), ok({2: (SIGN, 0)}, AF | AN | B["avs"], ["av", "ai", "ais"]),
     "L4: FIX(-(2^31 - 1/2)) -> 0x80000000; avs stays 1"),
    (mk("trunc_f32", {1: F31}, rn=2, rx=1), ok({2: (M32, 0)}, AF, ["av", "an", "ai", "avs", "ais"]), "L4: TRUNC(2^31)"),
    (mk("trunc_f32", {1: FM31}, rn=2, rx=1, mode1=D), ok({2: (SIGN, 0)}, AF | AN, ["av", "ai", "avs", "ais"]),
     "L4: TRUNC(-2^31), RND32 = 1"),
    (mk("fix_by_f32", {1: ONE, 2: 31}, rn=2, rx=1, ry=2), ok({2: (M32, 0)}, AF, ["av", "an", "ai", "avs", "ais"]),
     "L4: FIX 1.0 BY 31"),
    (mk("fix_f32", {1: (0x4F000000, 0x01)}, rn=2, rx=1), err(NUM), "not lifted: FIX(2^31 + 1)"),
    (mk("fix_by_f32", {1: ONE, 2: 32}, rn=2, rx=1, ry=2), err(NUM), "not lifted: FIX 1.0 BY 32"),
    # L5
    (mk("trunc_f32", {1: 0xBF400000}, rn=2, rx=1, st=ALL & ~(AZ | AN | AV | AF | AC | B["as"] | B["ai"])),
     ok({2: (0, 0)}, (ALL & ~(AZ | AN | AV | AF | AC | B["as"] | B["ai"])) | AZ | AF),
     "L5: TRUNC(-0.75) = 0, STKY unchanged"),
    (mk("trunc_by_f32", {1: NEG_ONE, 2: (-1) & M32}, rn=2, rx=1, ry=2), ok({2: (0, 0)}, AZ | AF),
     "L5: TRUNC -1 BY -1"),
    (mk("trunc_f32", {1: NEG_ONE}, rn=2, rx=1), ok({2: (M32, 0)}, AN | AF), "L5 inside: TRUNC(-1) = -1"),
    # L6
    (mk("add_f32", {1: 0x40A00000, 2: 0xC0A00000}, rn=0, rx=1, ry=2), ok({0: (0, 0)}, AZ | AF),
     "L6: 5 + (-5) = +0 (T3 sum_x_negx)"),
    (mk("sub_f32", {1: (ONE, 0x01), 2: (ONE, 0x01)}, rn=0, rx=1, ry=2), ok({0: (0, 0)}, AZ | AF),
     "L6: x - x, 40-bit"),
    (mk("add_f32", {1: 0}, rn=0, rx=1, ry=1), ok({0: (0, 0)}, AZ | AF), "L6: +0 + +0"),
    (mk("add_f32", {1: 0x40A00000, 2: 0xC0A00000}, rn=0, rx=1, ry=2, mode1=D), err(NUM),
     "L6 not lifted under RND32 = 1"),
    (mk("add_f32", {1: 0x40A00000, 2: 0x80000000}, rn=0, rx=1, ry=2), err(NUM), "not lifted: -0 operand"),
    (mk("addsub_f32", {8: 0x40A00000, 12: 0x40A00000}, ra=9, rs=10, rxa=8, rya=12),
     ok({9: (0x41200000, 0), 10: (0, 0)}, AZ | AF), "L6: dual add/sub with a zero difference, az ORed"),
    # L7
    (mk("mul_f32", {1: 0xC0A00000, 2: 0}, rn=0, rx=1, ry=2, st=B["mn"]), ok({0: (SIGN, 0)}, 0, ["mn"]),
     "L7: -5 * +0 = -0, mn unknown (T3 prod_neg_p0)"),
    (mk("mul_f32", {1: 0, 2: NEG_ONE}, rn=0, rx=1, ry=2, st=B["mv"] | B["mvs"]), ok({0: (SIGN, 0)}, B["mvs"], ["mn"]),
     "L7: +0 * -1, mv = 0 known, STKY unchanged"),
    (mk("mul_f32", {1: 0x40A00000, 2: 0x80000000}, rn=0, rx=1, ry=2), err(NUM), "not lifted: 5 * (-0)"),
    (mk("mul_f32", {1: 0xC0A00000, 2: 0}, rn=0, rx=1, ry=2, mode1=D), err(NUM), "L7 not lifted under RND32 = 1"),
    (mk("pass_f32", {1: SIGN}, rn=0, rx=1), err(NUM), "-0 still rejected by a float consumer"),
    # L8
    (mk("mf_mul_add", {0: 0x7E967699, 4: 0x7E967699, 8: ONE, 12: ONE}, rn=8, rx=0, ry=4, ra=8, rxa=8, rya=12),
     ok({8: (TWO, 0)}, AF, ["mn", "mv", "mu", "mi", "mvs", "mus", "mis"]), "L8: discarded overflow (T3 ovf)"),
    (mk("mf_mul_add", {0: 0x7E967699, 4: 0x7E967699, 8: ONE, 12: ONE}, rn=8, rx=0, ry=4, ra=8, rxa=8, rya=12,
        st=B["mvs"] | B["mos"]), ok({8: (TWO, 0)}, AF | B["mvs"] | B["mos"], ["mn", "mv", "mu", "mi", "mus", "mis"]),
     "L8: mvs already 1 stays known, mos unchanged"),
    (mk("mf_mul_add", {0: NEG_ONE, 4: 0, 8: ONE, 12: ONE}, rn=8, rx=0, ry=4, ra=8, rxa=8, rya=12),
     ok({8: (TWO, 0)}, AF, ["mn"]), "L8/L7: discarded -0 product (T3 negzero)"),
    (mk("mf_mul_add", {0: 0x7E967699, 4: 0x7E967699, 8: ONE, 12: ONE}, rn=1, rx=0, ry=4, ra=8, rxa=8, rya=12),
     err(NUM), "not lifted: overflow product written (no overlap)"),
    (mk("mf_mul_add", {0: 0x7E967699, 4: 0x7E967699, 8: ONE, 12: ONE}, rn=8, rx=0, ry=4, ra=8, rxa=8, rya=12,
        mode1=D), err(NUM), "L8 not lifted under RND32 = 1"),
    (mk("mf_mul_add", {0: 0x00800000, 4: 0x00800000, 8: ONE, 12: ONE}, rn=8, rx=0, ry=4, ra=8, rxa=8, rya=12),
     err(NUM), "not lifted: discarded tiny product"),
    # L9 / L10
    (mk("dm_load_post", rn=2, ireg=1, mreg=1, dag_in=dag3(BUF + 1, 4, 4), dm_in=MARK, regions=RW),
     ok({2: (0x65, 0)}, 0), "L9: M = L leaves I (T3 m_eq_l)"),
    (mk("dm_load_post", rn=2, ireg=1, mreg=1, dag_in=dag3(BUF + 1, -4, 4), dm_in=MARK, regions=RW), err(US),
     "not lifted: M = -L"),
    (mk("dm_load_post6", rn=2, ireg=1, imm=0x3F, dag_in=dag4(BUF, 4), dm_in=MARK, regions=RW),
     ok({2: (0x64, 0)}, 0), "L10: DM(I1, -1) with L = 4 (T3 imm_l4_0)"),
    (mk("dm_load_post6", rn=2, ireg=7, imm=0x01, dag_in=dag4(BUF, 4, a=7), dm_in=MARK, regions=RW), err(US),
     "not lifted: I7 postmodify"),
    (mk("dm_load_post6", rn=2, ireg=1, imm=0x04, dag_in=dag4(BUF, 4), dm_in=MARK, regions=RW), err(US),
     "L10: |M| = L is not in domain for Type 4"),
    # unknown flags: conditions, absorption
    (mk("add_i32", {1: 1, 2: 2}, rn=0, rx=1, ry=2, cond="eq", st=AF, unk=["an", "av", "avs"]),
     ok({}, AF, ["av", "an", "avs"]), "condition: EQ after FIX +2^31 is false (az known)"),
    (mk("add_i32", {1: 1, 2: 2}, rn=0, rx=1, ry=2, cond="lt", st=AF, unk=["an", "av", "avs"]), err(US),
     "condition: LT after FIX +2^31 is unsupported_state"),
    (mk("add_i32", {1: 1, 2: 2}, rn=0, rx=1, ry=2, st=AF, unk=["an", "av", "avs"]), ok({0: (3, 0)}, 0, ["avs"]),
     "absorb: a fixed-point write clears an and av, avs stays unknown"),
    (mk("lshift_r", {0: 1, 1: 1}, rn=2, rx=0, ry=1, unk=["sv"]), ok({2: (2, 0)}, SV), "absorb: a known sv write"),
    (mk("mul_f32", {1: ONE, 2: ONE}, rn=0, rx=1, ry=2, unk=["mn", "mv", "mu", "mi", "mvs"]), ok({0: (ONE, 0)}, 0,
                                                                                            ["mvs"]),
     "absorb: mul_f32 clears mn mv mu mi"),
    (mk("load_imm", rn=3, imm=7, unk=["sv", "an"]), ok({3: (7, 0)}, 0, ["an", "sv"]), "unknown carried by a load"),
    # rulings (DOMAIN_V12 at 7b06b53)
    (mk("addsub_f32", {8: NEG_ONE, 12: NEG_ONE}, ra=9, rs=10, rxa=8, rya=12),
     ok({9: (0xC0000000, 0), 10: (0, 0)}, AZ | AN | AF), "A12-4: -1 +- -1 = -2 and +0, az = an = 1"),
    (mk("add_ci_i32", {1: 1, 2: 2}, rn=0, rx=1, ry=2, unk=["ac"]), err(US), "O12-1: carry op with ac unknown"),
    (mk("sub_ci_i32", {1: 1, 2: 2}, rn=0, rx=1, ry=2, cond="ne", st=AZ, unk=["ac"]), ok({}, AZ, ["ac"]),
     "O12-1: behind a false condition ac is not read"),
    (mk("add_i32", {1: 0x7FFFFFFF, 2: 1}, rn=0, rx=1, ry=2, unk=["aos"]), ok({0: (SIGN, 0)}, AN | AV | B["aos"]),
     "O12-2: a known 1 into an unknown aos gives a known 1"),
    (mk("add_i32", {1: 1, 2: 1}, rn=0, rx=1, ry=2, unk=["aos"]), ok({0: (2, 0)}, 0, ["aos"]),
     "O12-2: a known 0 leaves aos unknown"),
    (mk("add_i32", {1: 1, 2: 2}, rn=0, rx=1, ry=2, st=AZ, unk=["az"], canonical=False), err(US),
     "A12-1: non-canonical input"),
    (mk("add_i32", {1: 1}, rn=16, rx=1, ry=1, st=AZ, unk=["az"], canonical=False), err(US),
     "A12-1: before bad_register"),
    (mk("trunc_by_f32", {1: NEG_ONE, 2: (-127) & M32}, rn=2, rx=1, ry=2), err(NUM),
     "A12-5: TRUNC -1.0 BY -127 is tiny"),
]


def hand_rows():
    rows = []
    for idx, (inp, exp, note) in enumerate(HAND):
        row = op_row(dict(inp, tag="hand"))
        check(idx, note, row, exp)
        rows.append(row)
    return rows


# ------------------------------------------------------------------ coverage rows (seed-independent)

XW = (0x12345678, 0x80000001, 0xFFFFFFFF, 0, 0xA5C3F00F, 0x7FFFFFFF)
ZW = 0x0F000000


def cov_shift():
    rows = []
    counts = (0, 1, 31, -31, 32, -32, 33, -33, 40, -40, 63, -64, 0x100, 0x101, 0x1FF, 0xFFFFFF00, 0x7FFFFFFF,
              -0x80000000, 255, -255)
    for mode1 in MODES:
        for op in v12.LIFT_SHIFT:
            for j, n in enumerate(counts):
                side = "inside" if -31 <= n <= 31 else "lifted"
                x = XW[j % len(XW)]
                regs = {0: x, 1: n & M32}
                rn = 2 if op.startswith("or_") else 3
                if op.startswith("or_"):
                    regs[2] = ZW if j % 2 else 0
                rows.append(mk(op, regs, rn=rn, rx=0, ry=1, mode1=mode1, st=ALL if j % 3 == 0 else 0,
                               tag=f"L1:{side}"))
        for op in ("lshift_i", "ashift_i", "rot_i", "or_lshift_i", "or_ashift_i"):
            for n in (31, -31, 32, -32, 127, -128):
                regs = {0: 0x12345678}
                if op.startswith("or_"):
                    regs[2] = ZW
                side = "inside" if -31 <= n <= 31 else "notlifted"
                rows.append(mk(op, regs, rn=2, rx=0, imm=n & 0xFFF, mode1=mode1, tag=f"L1:{side}"))
    return rows


def cov_bit():
    rows = []
    pos = (0, 5, 31, 32, 127, 128, -1, -32, 0x100, 0x101, 0x7FFFFFFF, -0x80000000)
    for mode1 in MODES:
        for op in v12.LIFT_BIT:
            for j, p in enumerate(pos):
                side = "inside" if 0 <= p <= 127 else "lifted"
                rows.append(mk(op, {0: XW[j % len(XW)], 1: p & M32}, rn=2, rx=0, ry=1, mode1=mode1,
                               st=ALL if j % 2 else 0, tag=f"L2:{side}"))
        for p in (0, 127, 128, -1, 0x100):
            side = "inside" if 0 <= p <= 127 else "notlifted"
            rows.append(mk("btst_r", {0: 0x12345678, 1: p & M32}, rn=0, rx=0, ry=1, mode1=mode1, tag=f"L2:{side}"))
        for op in ("bset_i", "bclr_i", "btgl_i", "btst_i"):
            for p in (127, -1, -128):
                side = "inside" if 0 <= p <= 127 else "notlifted"
                rows.append(mk(op, {0: 0x12345678}, rn=0 if op == "btst_i" else 2, rx=0, imm=p & 0xFFF, mode1=mode1,
                               tag=f"L2:{side}"))
    return rows


def spec(bit6, len6, hi=0):
    return (hi << 12) | (len6 << 6) | bit6


FIELD_SPECS = (spec(4, 8), spec(24, 8), spec(0, 32), spec(1, 31), spec(31, 1), spec(0, 1),     # inside
               spec(4, 0), spec(0, 33), spec(0, 40), spec(0, 63), spec(28, 8), spec(2, 31), spec(1, 32),
               spec(32, 1), spec(63, 1), spec(40, 8), spec(4, 8, 1), spec(4, 8, 0xFFFFF), spec(24, 8, 0x80000),
               spec(31, 2), spec(20, 20), spec(0, 0), spec(63, 63))


def cov_field():
    rows = []
    for mode1 in MODES:
        for op in v12.LIFT_FIELD:
            for j, y in enumerate(FIELD_SPECS):
                side = "inside" if v12.in_v10_domain(op, y) else "lifted"
                x = (0xA5C3F00F, 0x80000001, 0xFFFFFFFF, 0x12345678)[j % 4]
                regs = {0: x, 1: y}
                rn = 3
                if op.startswith("or_"):
                    regs[3] = ZW if j % 2 == 0 else 0x00000F00
                rows.append(mk(op, regs, rn=rn, rx=0, ry=1, mode1=mode1, st=ALL if j % 3 == 1 else 0,
                               tag=f"L3:{side}"))
        for op in ("fdep_i", "fext_se_i", "or_fdep_se_i"):
            for imm in (spec(4, 8), spec(4, 0), spec(28, 8), spec(32, 1)):
                regs = {0: 0xA5C3F00F}
                if op.startswith("or_"):
                    regs[3] = ZW
                side = "inside" if v12.in_v10_domain(op, 0, imm) else "notlifted"
                rows.append(mk(op, regs, rn=3, rx=0, imm=imm, mode1=mode1, tag=f"L3:{side}"))
    return rows


def cov_fix():
    rows = []
    ops1 = ("fix_f32", "trunc_f32")
    vals = [
        (f40((1 << 31) - 1), "inside"), (F31H, "fix_lifted"), (F31, "lifted"), (FM31, "lifted"),
        (neg(F31H), "fix_lifted"), (f40(-(1 << 31) + 1), "inside"), (f40((1 << 31) - Fraction(3, 2)), "inside"),
        ((0x4F000000, 0x01), "notlifted"), ((0xCF000000, 0x01), "notlifted"), (f40(1 << 32), "notlifted"),
        ((0x4EFFFFFF, 0xFE), "inside"), (f40(-(1 << 31) + Fraction(1, 2)), "fix_lifted"),
    ]
    stickies = (0, B["avs"], ALL & ~v12.ALU_ASTAT)
    for mode1 in MODES:
        for i, (a, side) in enumerate(vals):
            for op in ops1:
                s = side
                if side == "fix_lifted":
                    s = "lifted" if op.startswith("fix") else "inside"
                rows.append(mk(op, {1: a}, rn=2, rx=1, mode1=mode1, st=stickies[i % 3], tag=f"L4:{s}"))
        for a, sc in ((ONE, 31), (NEG_ONE, 31), ((0x3F7FFFFF, 0xFF), 31), ((0xBF7FFFFF, 0xFF), 31), (ONE, 30),
                      (ONE, 32), (NEG_ONE, 32), (0x3F7FFFFF, 31), (0x40000000, 30), ((0x3F800000, 0x01), 31)):
            for op in ("fix_by_f32", "trunc_by_f32"):
                rows.append(mk(op, {1: a, 2: sc & M32}, rn=2, rx=1, ry=2, mode1=mode1, tag="L4"))
    return rows


def cov_trunc():
    rows = []
    vals = [(NEG_ONE, "inside"), (f40(-1 + pow2(-31)), "lifted"), (0xBF7FFFFF, "lifted"), (0xBF000000, "lifted"),
            (0xBE800000, "lifted"), (0xBF400000, "lifted"), (0x80800000, "lifted"), (f40(-1 - pow2(-31)), "inside"),
            (0, "inside"), (0x3F000000, "inside")]
    for mode1 in MODES:
        for i, (a, side) in enumerate(vals):
            rows.append(mk("trunc_f32", {1: a}, rn=2, rx=1, mode1=mode1, st=ALL if i % 2 else 0, tag=f"L5:{side}"))
            rows.append(mk("fix_f32", {1: a}, rn=2, rx=1, mode1=mode1, tag="L5:inside"))
        for a, sc in ((NEG_ONE, -1), (NEG_ONE, -126), (NEG_ONE, -127), (0xBFC00000, -1), (0xBFC00000, 0),
                      (0xC0000000, -1)):
            rows.append(mk("trunc_by_f32", {1: a, 2: sc & M32}, rn=2, rx=1, ry=2, mode1=mode1, tag="L5"))
    return rows


def mf_row(op, xm, ym, xa, ya, mode1, tag, st=0, unk=0, rn=1, ra=9, rs=10, cond="always", source=None):
    kw = dict(ra=ra, rxa=8, rya=12)
    if op != "addsub_f32":
        kw.update(rn=rn, rx=0, ry=4)
        regs = {0: xm, 4: ym, 8: xa, 12: ya}
    else:
        regs = {8: xa, 12: ya}
    if op in ("addsub_f32", "mf_mul_addsub"):
        kw["rs"] = rs
    return mk(op, regs, tag=tag, mode1=mode1, st=st, unk=unk, cond=cond, source=source, **kw)


ZERO_SUMS = [(0x40A00000, 0xC0A00000), (0xC0A00000, 0x40A00000), (ONE5, 0xBFC00000), (0, 0), (0x7F7FFFFF, 0xFF7FFFFF),
             ((0x7F7FFFFF, 0xFF), (0xFF7FFFFF, 0xFF)), (0x00800000, 0x80800000), ((0x00800000, 0x01), (0x80800000, 0x01)),
             ((0x40490FDB, 0xA5), (0xC0490FDB, 0xA5))]


def cov_sum():
    rows = []
    for mode1 in MODES:
        side = "lifted" if mode1 == Z else "rnd32_1"
        for i, (a, b) in enumerate(ZERO_SUMS):
            a = a if isinstance(a, tuple) else (a, 0)
            b = b if isinstance(b, tuple) else (b, 0)
            st = ALL & ~v12.ALU_ASTAT if i % 2 else 0
            rows.append(mk("add_f32", {1: a, 2: b}, rn=0, rx=1, ry=2, mode1=mode1, st=st, tag=f"L6:{side}"))
            rows.append(mk("sub_f32", {1: a, 2: neg(b) if b != (0, 0) else b}, rn=0, rx=1, ry=2, mode1=mode1,
                           tag=f"L6:{side}"))
            rows.append(mk("sub_f32", {1: a}, rn=0, rx=1, ry=1, mode1=mode1, tag=f"L6:{side}"))
        # the old bound from the other side: nonzero exact results next to zero
        for a, b in (((ONE, 0x01), NEG_ONE), (0x00800001, 0x80800000), ((0x00800000, 0x02), (0x80800000, 0x01))):
            a = a if isinstance(a, tuple) else (a, 0)
            b = b if isinstance(b, tuple) else (b, 0)
            rows.append(mk("add_f32", {1: a, 2: b}, rn=0, rx=1, ry=2, mode1=mode1, tag="L6"))
        for a, b in (((0x40A00000, 0x80000000)), ((0x80000000, 0x80000000)), ((0, 0x01), ONE)):
            a = a if isinstance(a, tuple) else (a, 0)
            b = b if isinstance(b, tuple) else (b, 0)
            rows.append(mk("add_f32", {1: a, 2: b}, rn=0, rx=1, ry=2, mode1=mode1, tag="L6:notlifted"))
        # nonzero results next to zero, every L6 op
        for a, b in (((ONE, 0x01), ONE), (0x00800001, 0x00800000), ((0x7F7FFFFF, 0xFF), (0x7F7FFFFF, 0xFE))):
            a = a if isinstance(a, tuple) else (a, 0)
            b = b if isinstance(b, tuple) else (b, 0)
            rows.append(mk("sub_f32", {1: a, 2: b}, rn=0, rx=1, ry=2, mode1=mode1, tag="L6"))
            for op in ("mf_mul_add", "mf_mul_sub", "addsub_f32", "mf_mul_addsub"):
                yb = b if op in ("mf_mul_sub", "addsub_f32", "mf_mul_addsub") else neg(b)
                rows.append(mf_row(op, ONE5, 0x40000000, a, yb, mode1, "L6"))
        # multifunction ALU parts
        for op in ("mf_mul_add", "mf_mul_sub", "addsub_f32", "mf_mul_addsub"):
            for xa, ya in ((0x40A00000, 0xC0A00000), (0x40A00000, 0x40A00000), (0, 0), ((ONE, 0x07), (NEG_ONE, 0x07))):
                rows.append(mf_row(op, ONE5, 0x40000000, xa, ya, mode1, f"L6:{side}"))
                if op != "addsub_f32":
                    rows.append(mf_row(op, ONE5, 0x40000000, xa, ya, mode1, f"L6:{side}", rn=9))
    return rows


def cov_mul():
    rows = []
    for mode1 in MODES:
        side = "lifted" if mode1 == Z else "rnd32_1"
        for a, b in ((0, 0xC0A00000), (0xC0A00000, 0), (0, NEG_ONE), ((0xBF800000, 0x5A), 0), (0, 0xFF7FFFFF),
                     (0x80800000, 0)):
            for st in (0, B["mn"] | B["mv"] | B["mvs"]):
                rows.append(mk("mul_f32", {1: a, 2: b}, rn=0, rx=1, ry=2, mode1=mode1, st=st, tag=f"L7:{side}"))
        for a, b in ((0, 0), (0, ONE), (ONE5, 0), ((ONE, 0x01), 0)):
            rows.append(mk("mul_f32", {1: a, 2: b}, rn=0, rx=1, ry=2, mode1=mode1, tag="L7:inside"))
        for a, b in ((0x40A00000, 0x80000000), (0x80000000, 0), (0x80000000, NEG_ONE), (0, 0x80000000),
                     ((0, 0x01), NEG_ONE)):
            rows.append(mk("mul_f32", {1: a, 2: b}, rn=0, rx=1, ry=2, mode1=mode1, tag="L7:notlifted"))
        for op in ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub"):
            rows.append(mf_row(op, NEG_ONE, 0, ONE, ONE5, mode1, f"L7:{side}"))            # -0 written to Rn
            rows.append(mf_row(op, 0, 0xC0000000, ONE, ONE5, mode1, f"L7:{side}", rn=9))   # -0 discarded
            if op == "mf_mul_addsub":
                rows.append(mf_row(op, 0, 0xC0000000, ONE, ONE5, mode1, f"L7:{side}", rn=10))
            rows.append(mf_row(op, 0, ONE, ONE, ONE5, mode1, "L7:inside"))
            rows.append(mf_row(op, 0x80000000, ONE, ONE, ONE5, mode1, "L7:notlifted", rn=9))
    return rows


BIG = 0x7E967699                                  # BIG^2 overflows every format
P127 = (0x7F000000, 0)                            # 2^127
MAXM = (0x3FFFFFFF, 0xFF)                         # 2 - 2^-31: 2^127 * this = the largest finite F40


def cov_prec():
    rows = []
    for mode1 in MODES:
        side = "lifted" if mode1 == Z else "rnd32_1"
        for op in ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub"):
            dests = [9] + ([10] if op == "mf_mul_addsub" else [])
            for rn in dests:
                for xm, ym in ((BIG, BIG), (0xFF000000, 0x40000000), ((0x7F000000, 0x01), (0x3FFFFFFF, 0xFE))):
                    for st in (0, B["mvs"] | B["mos"], B["mus"] | B["mis"] | B["mn"]):
                        rows.append(mf_row(op, xm, ym, ONE, ONE5, mode1, f"L8:{side}", st=st, rn=rn))
                # the old bound from inside: the largest finite product, discarded and kept
                rows.append(mf_row(op, P127, MAXM, ONE, ONE5, mode1, "L8:inside", rn=rn))
                rows.append(mf_row(op, P127, MAXM, ONE, ONE5, mode1, "L8:inside"))
                # not lifted: tiny or invalid discarded products, overflow with an ALU rejection
                rows.append(mf_row(op, 0x00800000, 0x00800000, ONE, ONE5, mode1, "L8:notlifted", rn=rn))
                rows.append(mf_row(op, 0x7F800000, ONE, ONE, ONE5, mode1, "L8:notlifted", rn=rn))
                rows.append(mf_row(op, BIG, BIG, 0x7F7FFFFF, 0x7F7FFFFF, mode1, "L8:notlifted", rn=rn))
            # overflow kept (no overlap): still rejected
            rows.append(mf_row(op, BIG, BIG, ONE, ONE5, mode1, "L8:notlifted"))
    return rows


def cov_dag():
    rows = []
    for mode1 in (Z, CARD):
        for op in ("dm_load_post", "dm_store_post"):
            for ln, off, m, side in ((4, 1, 3, "inside"), (4, 1, 4, "lifted"), (4, 0, 4, "lifted"),
                                     (4, 3, 4, "lifted"), (4, 1, -3, "inside"), (4, 1, -4, "notlifted"),
                                     (4, 1, 5, "notlifted"), (1, 0, 1, "lifted"), (1, 0, 0, "inside"),
                                     (8, 7, 8, "lifted"), (8, 7, 7, "inside"), (0, 0, 4, "inside")):
                kw = dict(rn=4, ireg=1, mreg=2, dag_in=dag3(BUF + off, m, ln, mreg=2), regions=RW, mode1=mode1,
                          tag=f"L9:{side}")
                if op == "dm_load_post":
                    rows.append(mk(op, dm_in=MARK, **kw))
                else:
                    rows.append(mk(op, {4: (0x3F800001, 0x7F)}, **kw))
            big = (1 << 31) - 1
            kw = dict(rn=4, ireg=3, mreg=0, dag_in=dag3(0x40000000, big, big, b=0x10000000, a=3, mreg=0),
                      regions=[{"first": "40000000", "last": "40000000", "readable": True, "writable": True}],
                      mode1=mode1, tag="L9:lifted")
            if op == "dm_load_post":
                rows.append(mk(op, dm_in={0x40000000: 9}, **kw))
            else:
                rows.append(mk(op, {4: 9}, **kw))
            # I7 with M = L: not lifted
            kw = dict(rn=4, ireg=7, mreg=2, dag_in=dag3(BUF + 1, 4, 4, a=7, mreg=2), regions=RW, mode1=mode1,
                      tag="L9:notlifted")
            rows.append(mk(op, dm_in=MARK, **kw) if op == "dm_load_post" else mk(op, {4: 1}, **kw))
        for op in ("dm_load_post6", "dm_store_post6"):
            for ln, off, imm, side in ((0, 2, 0x01, "inside"), (0, 2, 0x3F, "inside"), (4, 3, 0x01, "lifted"),
                                       (4, 0, 0x3F, "lifted"), (4, 1, 0x03, "lifted"), (4, 1, 0x04, "notlifted"),
                                       (4, 1, 0x3C, "notlifted"), (4, 2, 0x3D, "lifted"), (1, 0, 0x00, "lifted"),
                                       (40, 39, 0x1F, "lifted"), (40, 0, 0x20, "lifted"), (33, 0, 0x20, "lifted"),
                                       (32, 0, 0x20, "notlifted"), (4, 4, 0x01, "notlifted"), (8, 7, 0x01, "lifted")):
                base = BUF if ln <= 8 else 0xC300
                dm = MARK if ln <= 8 else {0xC300 + k: 0x100 + k for k in range(40)}
                kw = dict(rn=4, ireg=1, imm=imm, dag_in=dag4(base + off, ln, b=base), regions=RW, mode1=mode1,
                          tag=f"L10:{side}")
                if op == "dm_load_post6":
                    rows.append(mk(op, dm_in=dm, **kw))
                else:
                    rows.append(mk(op, {4: (0xBF800000, 0x11)}, **kw))
            kw = dict(rn=4, ireg=7, imm=0x01, dag_in=dag4(BUF, 4, a=7), regions=RW, mode1=mode1, tag="L10:notlifted")
            rows.append(mk(op, dm_in=MARK, **kw) if op == "dm_load_post6" else mk(op, {4: 1}, **kw))
    return rows


# unknown flags: produced (above), absorbed, carried, sticky already 1

def cov_unknown():
    rows = []
    t = "unk"
    groups = {
        "alu": ["an", "av"], "mul": ["mn", "mv", "mu", "mi"], "shf": ["sv"],
        "astk": ["avs"], "mstk": ["mvs", "mus", "mis"], "all": [f for f in v12.FLAG_NAMES],
    }
    writers = [
        lambda u, st: mk("add_i32", {1: 5, 2: 7}, rn=0, rx=1, ry=2, st=st, unk=u, tag=f"{t}:absorb"),
        lambda u, st: mk("sub_i32", {1: 5, 2: 7}, rn=0, rx=1, ry=2, st=st, unk=u, tag=f"{t}:absorb"),
        lambda u, st: mk("fix_f32", {1: 0x40200000}, rn=0, rx=1, st=st, unk=u, tag=f"{t}:absorb"),
        lambda u, st: mk("add_f32", {1: ONE, 2: ONE}, rn=0, rx=1, ry=2, st=st, unk=u, tag=f"{t}:absorb"),
        lambda u, st: mk("mul_f32", {1: ONE5, 2: NEG_ONE}, rn=0, rx=1, ry=2, st=st, unk=u, tag=f"{t}:absorb"),
        lambda u, st: mk("mul_ssfr", {1: 0x40000000, 2: 0x40000000}, rn=0, rx=1, ry=2, st=st, unk=u,
                         tag=f"{t}:absorb"),
        lambda u, st: mk("lshift_r", {0: 3, 1: 2}, rn=2, rx=0, ry=1, st=st, unk=u, tag=f"{t}:absorb"),
        lambda u, st: mk("btst_i", {0: 3}, rn=0, rx=0, imm=40, st=st, unk=u, tag=f"{t}:absorb"),
        lambda u, st: mf_row("mf_mul_addsub", ONE5, 0x40000000, ONE, ONE5, Z, f"{t}:absorb", st=st, unk=u),
        lambda u, st: mf_row("addsub_f32", None, None, ONE, ONE5, Z, f"{t}:absorb", st=st, unk=u),
        lambda u, st: mk("pass_f32", {1: (ONE, 0x3)}, rn=0, rx=1, st=st, unk=u, tag=f"{t}:absorb"),
        lambda u, st: mk("comp_i32", {1: 1, 2: 2}, rx=1, ry=2, st=st, unk=u, tag=f"{t}:absorb"),
        # writers of nothing: the unknown set is carried
        lambda u, st: mk("load_imm", rn=3, imm=0x1234, st=st, unk=u, tag=f"{t}:carry"),
        lambda u, st: mk("dm_load_abs", rn=5, imm=0xC200, dm_in={0xC200: 0x77}, regions=RW, st=st, unk=u,
                         tag=f"{t}:carry"),
        lambda u, st: mk("dm_store_post6", {4: 1}, rn=4, ireg=1, imm=0x01, dag_in=dag4(BUF + 3, 4), regions=RW, st=st,
                         unk=u, tag=f"{t}:carry"),
        lambda u, st: mk("dag_load_imm", ireg=2, imm=0xC000, dag="l", st=st, unk=u, tag=f"{t}:carry"),
        lambda u, st: mk("mode1_store_abs", imm=0xC2A0, regions=RW, st=st, unk=u, tag=f"{t}:carry"),
        # errors leave the state (unknown included) unchanged
        lambda u, st: mk("add_f32", {1: 0x7F800000, 2: ONE}, rn=0, rx=1, ry=2, st=st, unk=u, tag=f"{t}:error"),
        lambda u, st: mk("add_i32", {1: 1}, rn=16, rx=1, ry=1, st=st, unk=u, tag=f"{t}:error"),
    ]
    for g, u in groups.items():
        um = v12.mask_of(u)
        for st in sorted({0, ALL & ~um}):
            for w in writers:
                rows.append(w(u, st))
    # sticky: an unknown contribution with the flag already 1, 0 and unknown (L4 avs, L8 mvs/mus/mis)
    for st_s, u_s, tag in ((B["avs"], 0, "sticky1"), (0, 0, "sticky0"), (0, B["avs"], "stickyU")):
        for a in (F31H, FM31):
            rows.append(mk("fix_f32", {1: a}, rn=2, rx=1, st=st_s, unk=u_s, tag=f"{t}:{tag}"))
    for st_s, u_s, tag in ((B["mvs"] | B["mus"] | B["mis"], 0, "sticky1"), (B["mus"], 0, "sticky1"),
                           (0, 0, "sticky0"), (0, B["mvs"] | B["mis"], "stickyU"), (B["mos"], B["mus"], "stickyU")):
        rows.append(mf_row("mf_mul_add", BIG, BIG, ONE, ONE, Z, f"{t}:{tag}", st=st_s, unk=u_s, rn=9))
    # sticky with a known contribution: a known 0 changes nothing, a known 1 gives a known 1 (O12-2)
    for u in (["aos"], ["aos", "av"], ["avs", "aos", "ais", "aus"]):
        rows.append(mk("add_i32", {1: 1, 2: 1}, rn=0, rx=1, ry=2, unk=u, tag=f"{t}:sticky_known0"))
        rows.append(mk("add_i32", {1: 0x7FFFFFFF, 2: 1}, rn=0, rx=1, ry=2, unk=u, tag=f"{t}:sticky_known1"))
        rows.append(mk("sub_i32", {1: SIGN, 2: 1}, rn=0, rx=1, ry=2, unk=u, tag=f"{t}:sticky_known1"))
        rows.append(mk("sub_i32", {1: 0x7FFFFFFF, 2: 0x80000000}, rn=0, rx=1, ry=2, st=v12.B["aos"], unk=[f for f in u if f != "aos"],
                       tag=f"{t}:sticky1"))
    # chains: produce, then absorb in the next row (the next row's input is the previous row's outcome)
    chains = [
        [mk("lshift_r", {0: 1, 1: 40}, rn=2, rx=0, ry=1), ("lshift_r", {0: 1, 1: 3}, dict(rn=2, rx=0, ry=1)),
         ("add_i32", {1: 1, 2: 2}, dict(rn=0, rx=1, ry=2))],
        [mk("fix_f32", {1: F31H}, rn=2, rx=1), ("add_i32", {1: 1, 2: 2}, dict(rn=0, rx=1, ry=2)),
         ("mul_f32", {1: ONE, 2: ONE}, dict(rn=0, rx=1, ry=2))],
        [mk("trunc_f32", {1: FM31}, rn=2, rx=1), ("pass_f32", {1: ONE}, dict(rn=0, rx=1)),
         ("fix_f32", {1: F31}, dict(rn=0, rx=1))],
        [mk("mul_f32", {1: NEG_ONE, 2: 0}, rn=0, rx=1, ry=2), ("add_f32", {1: ONE, 2: ONE}, dict(rn=0, rx=1, ry=2)),
         ("mul_f32", {1: ONE, 2: ONE}, dict(rn=0, rx=1, ry=2))],
        [mf_row("mf_mul_sub", BIG, BIG, ONE, ONE, Z, "x", rn=9), ("mul_f32", {1: ONE, 2: ONE}, dict(rn=0, rx=1, ry=2)),
         ("mul_ssfr", {1: 0x40000000, 2: 0x40000000}, dict(rn=0, rx=1, ry=2))],
        [mk("bset_r", {0: 1, 1: M32}, rn=2, rx=0, ry=1), ("btst_r", {0: 1, 1: 3}, dict(rn=0, rx=0, ry=1))],
        [mk("fext_r", {0: 1, 1: 0x7F}, rn=2, rx=0, ry=1), ("fext_r", {0: 1, 1: 0x41}, dict(rn=2, rx=0, ry=1))],
    ]
    for n, ch in enumerate(chains):
        first = op_row(dict(ch[0], tag=f"{t}:chain:{n}:0"))
        rows.append(dict(ch[0], tag=f"{t}:chain:{n}:0"))
        st, u = int(first["status_out"], 16), v12.mask_of(first["result"]["unknown"])
        for j, (op, regs, kw) in enumerate(ch[1:], 1):
            r = mk(op, regs, st=st, unk=u, tag=f"{t}:chain:{n}:{j}", **kw)
            rr = op_row(r)
            rows.append(r)
            st, u = int(rr["status_out"], 16), v12.mask_of(rr["result"]["unknown"])
    return rows


COND_PROBES = [
    lambda c, st, u: mk("add_i32", {1: 1, 2: 2}, rn=0, rx=1, ry=2, cond=c, st=st, unk=u),
    lambda c, st, u: mk("pass_f32", {1: (ONE, 0x01)}, rn=0, rx=1, cond=c, st=st, unk=u),
    lambda c, st, u: mk("lshift_r", {0: 1, 1: 40}, rn=2, rx=0, ry=1, cond=c, st=st, unk=u),
    lambda c, st, u: mf_row("mf_mul_add", BIG, BIG, ONE, ONE, Z, "x", st=st, unk=u, rn=9, cond=c),
    lambda c, st, u: mk("fix_f32", {1: F31H}, rn=2, rx=1, cond=c, st=st, unk=u),
    lambda c, st, u: mk("add_f32", {1: 0x40A00000, 2: 0xC0A00000}, rn=0, rx=1, ry=2, cond=c, st=st, unk=u),
]


def cond_label(cond, st, u):
    """same: every assignment of the unknown condition flags gives one
    supported outcome; differ: otherwise (unsupported_state)."""
    try:
        v12.cond_true(cond, st, u)
        return "same"
    except v12.Rejected:
        return "differ"


def cov_cond():
    rows = []
    cf = v12.COND_FLAGS
    n = 0
    for cond in v12.CONDS:
        for k in (1, 2, 4):
            subsets = list(itertools.combinations(cf, k))
            for sub in subsets:
                u = v12.mask_of(sub)
                others = [f for f in cf if f not in sub]
                for bits in range(1 << len(others)):
                    st = 0
                    for i, f in enumerate(others):
                        if bits >> i & 1:
                            st |= B[f]
                    if k > 1 and bits % 2:
                        continue                          # pairs and the full set: half the assignments
                    probe = COND_PROBES[n % len(COND_PROBES)]
                    n += 1
                    lab = "fixed" if cond == "always" else cond_label(cond, st, u)
                    rows.append(dict(probe(cond, st | (B["sv"] if n % 3 == 0 else 0), u),
                                     tag=f"cond:{cond}:{'+'.join(sub)}:{lab}"))
    # flags a condition does not read: never unsupported_state
    for cond in v12.CONDS:
        for u in (["sv"], ["mn", "mv", "mu", "mi"], ["avs", "mvs", "aos"], ["ac", "as", "ai"]):
            rows.append(dict(COND_PROBES[0](cond, AF, u), tag=f"cond:{cond}:unread:same"))
    # carry ops with AC unknown behind a false condition: AC is never read
    rows.append(mk("add_ci_i32", {1: 1, 2: 2}, rn=0, rx=1, ry=2, cond="eq", st=0, unk=["ac"], tag="cond:eq:unread:same"))
    return rows


def classify(row):
    """The side of an L-case coverage row, from the outcomes: inside (v0.11
    accepts), lifted (v0.11 rejects, v0.12 accepts), rnd32_1 (rejected, and
    the same row with RND32 = 0 is accepted), notlifted (rejected by both
    with the same error)."""
    ins, m = machine(row)
    try:
        v11.execute(ins, dict(m))
        return "inside"
    except v11.Rejected as e:
        v11_error = e.error
    if row["status"] == "ok":
        return "lifted"
    if row["status"] != v11_error:
        raise AssertionError(f"not lifted, but the error changed: {row}")
    if m["mode1"] & v11.RND32:
        try:
            v12.execute(ins, dict(m, mode1=m["mode1"] & ~v11.RND32))
            return "rnd32_1"
        except v12.Rejected:
            pass
    return "notlifted"


def cov_rulings():
    """O12-1 (carry ops with ac unknown) and A12-1 (non-canonical input)."""
    rows = []
    for op in ("add_ci_i32", "sub_ci_i32"):
        for cond, st in (("always", 0), ("always", ALL & ~AC), ("eq", AZ), ("eq", 0), ("lt", AF | AN), ("ge", AF | AN)):
            for u in (["ac"], ["ac", "sv"], ["az", "ac"] if cond == "always" else ["ac", "mn"]):
                um = v12.mask_of(u)
                rows.append(mk(op, {1: 0xFFFFFFFF, 2: 1}, rn=0, rx=1, ry=2, cond=cond, st=st & ~um, unk=u,
                               tag="rule:O12-1"))
        rows.append(mk(op, {1: 0xFFFFFFFF, 2: 1}, rn=0, rx=1, ry=2, st=AC, tag="rule:O12-1"))
    for st, u, kw in ((AZ, ["az"], {}), (ALL, ["sv"], {}), (B["avs"], ["avs", "an"], {}),
                      (AZ, ["az"], {"mode1": 0x00008000}), (AZ, ["az"], {"rn": 16}), (AZ, ["az"], {"cond": "eq"})):
        kw = dict(kw)
        rows.append(mk("add_i32", {1: 1, 2: 2}, rn=kw.pop("rn", 0), rx=1, ry=2, st=st, unk=u, canonical=False,
                       tag="rule:A12-1", **kw))
    rows.append(mk("load_imm", rn=3, imm=1, st=B["sv"], unk=["sv"], canonical=False, tag="rule:A12-1"))
    rows.append(mk("dm_load_post6", rn=2, ireg=1, imm=0x01, dag_in=dag4(BUF, 4), dm_in=MARK, regions=RW,
                   st=B["mn"], unk=["mn"], canonical=False, tag="rule:A12-1"))
    return rows


def coverage_rows():
    rows = cov_rulings() + cov_shift() + cov_bit() + cov_field() + cov_fix() + cov_trunc() + cov_sum() + cov_mul() + cov_prec() + \
        cov_dag() + cov_unknown() + cov_cond()
    out = []
    for r in rows:
        row = op_row(r)
        if row["tag"].startswith("L"):
            row["tag"] = row["tag"].split(":")[0] + ":" + classify(row)
        out.append(row)
    return out


# ------------------------------------------------------------------ T3 replays (OBS inputs)
# Measured inputs copied from integration/studio_kit/observed/<table>; oracle.v12.studio re-reads the tables
# and checks both the inputs and that every replayed output equals both observed halves. The probe dataflow
# is read from the observed words and HARDWARE-VALIDATION.md (ORACLE.md, "T3 replays"); the probe listings
# were not read.

T3_IN = {
    ("t3", "t3_shift.dsp"): [
        ("c_l4", (0x12345678, 0x00000004, 0)), ("c_r4", (0x12345678, 0xFFFFFFFC, 0)),
        ("c_ash_r1", (0x80000000, 0xFFFFFFFF, 0)), ("c_l31", (0xF0F0F0F0, 0x0000001F, 0x0000000F)),
        ("c_r31", (0xF0F0F0F0, 0xFFFFFFE1, 0x0F000000)), ("cnt_100", (0x12345678, 0x00000100, 0)),
        ("cnt_ffffff00", (0x12345678, 0xFFFFFF00, 0)), ("cnt_1ff", (0x12345678, 0x000001FF, 0)),
        ("cnt_104", (0x12345678, 0x00000104, 0)), ("cnt_120", (0x12345678, 0x00000120, 0)),
        ("fill_a_m32", (0x80000000, 0xFFFFFFE0, 0)), ("fill_a_m40", (0x80000000, 0xFFFFFFD8, 0)),
        ("fill_p32", (0xFFFFFFFF, 0x00000020, 0)), ("fill_p40", (0xFFFFFFFF, 0x00000028, 0)),
        ("fill_m32", (0xFFFFFFFF, 0xFFFFFFE0, 0)), ("fill_m40", (0xFFFFFFFF, 0xFFFFFFD8, 0)),
        ("rot_32", (0x12345678, 0x00000020, 0)), ("rot_33", (0x12345678, 0x00000021, 0)),
        ("rot_m40", (0x12345678, 0xFFFFFFD8, 0)), ("orsz", (0x00000000, 0x00000004, 0x00FF0000)),
    ],
    ("t3", "t3_bit.dsp"): [
        ("c_set5", (0, 5)), ("c_clr31", (0xFFFFFFFF, 0x1F)), ("c_set40", (0, 0x28)), ("neg1_0", (0, 0xFFFFFFFF)),
        ("neg1_1", (0xFFFFFFFF, 0xFFFFFFFF)), ("neg32", (0, 0xFFFFFFE0)), ("cnt_100", (0, 0x100)),
        ("cnt_101", (0, 0x101)),
    ],
    ("t3", "t3_fd.dsp"): [
        (tag, (0xA5C3F00F, y, 0x0F000000)) for tag, y in
        (("c_4_8", 0x204), ("c_24_8", 0x218), ("c_0_32", 0x800), ("len0", 0x004), ("len33", 0x840), ("len40", 0xA00),
         ("over_28_8", 0x21C), ("over_63_1", 0x07F), ("hi_1204", 0x1204), ("hi_fffff204", 0xFFFFF204))
    ],
    ("t3", "t3_fix.dsp"): [
        ("c_1000", (0x000003E8, 0x3E800000)), ("c_f40", (0x01000001, 0x3F800000)), ("c_max", (0x7FFFFFFF, 0)),
        ("c_even", (0x7FFFFF80, 0x3F000000)), ("c_m15", (0x7FFFFFFF, 0xBF000000)),
        ("edge_p", (0x7FFFFFFF, 0x3F000000)), ("edge_n", (0x80000001, 0xBF000000)),
        ("over_p", (0x7FFFFFFF, 0x3F800000)), ("min", (0x80000000, 0)),
    ],
    ("t3r2", "t3_dagc.dsp"): [
        ("wrap_up", (3, 1, 4)), ("wrap_down", (0, 0xFFFFFFFF, 4)), ("wrap_m3", (1, 3, 4)),
        ("wrap_mm3", (2, 0xFFFFFFFD, 4)), ("c_inside", (1, 1, 4)), ("c_linear", (0, 1, 0)), ("wrap8", (7, 1, 8)),
        ("m_eq_l", (1, 4, 4)),
    ],
    ("t3r2", "t3_dagi.dsp"): [
        ("imm_l4_3", (3, 0, 4)), ("imm_l4_0", (0, 0, 4)), ("imm_l4_1", (1, 0, 4)), ("c_l0", (2, 0, 0)),
    ],
    ("t3r2", "t3_fadd.dsp"): [
        ("tie32_up", (ONE, 0x2F800000)), ("tie32_even", (ONE, 0x30400000)), ("below_half", (ONE, 0x2F000000)),
        ("neg_tie", (NEG_ONE, 0xAF800000)), ("c_half", (ONE, HALF)), ("prod_ulp", (0x3F800001, 0x3F800001)),
    ],
    ("t3r2", "t3_fix.dsp"): [
        ("tie_2p5", (2, HALF)), ("tie_3p5", (3, HALF)), ("tie_m2p5", (0xFFFFFFFD, HALF)),
        ("trunc_m0p5", (0, 0xBF000000)), ("trunc_m0p25", (0, 0xBE800000)), ("trunc_m0p75", (0, 0xBF400000)),
        ("sum_x_negx", (5, 0xC0A00000)), ("sum_negx_x", (0xFFFFFFFB, 0x40A00000)), ("prod_neg_p0", (0xFFFFFFFB, 0)),
        ("prod_pos_m0", (5, SIGN)),
    ],
    ("t3r2", "t3_prec.dsp"): [
        ("c_sum", (0x40000000, 0x40400000, ONE, ONE)), ("negzero", (NEG_ONE, 0, ONE, ONE)),
        ("ovf", (BIG, BIG, ONE, ONE)),
    ],
}


def src(table, module, tag, outputs):
    return {"table": T3_TABLES[table], "module": module, "tag": tag, "outputs": outputs}


def reg_of(row, k):
    return (int(row["result"][f"R{k}"], 16), int(row["result"][f"X{k}"], 16))


def t3_rows():
    rows = []
    t = "obs"

    for (table, module), entries in T3_IN.items():
        def add(inp, table=table):
            r = op_row(dict(inp, mode1=h8(CARD), tag=f"{t}:{table}"))
            rows.append(r)
            return r
        for tag, ins in entries:
            def S(outputs):
                return src(table, module, tag, outputs)
            if module == "t3_shift.dsp":
                x, y, z = ins
                for k, op in enumerate(("lshift_r", "ashift_r", "rot_r"), 1):
                    add(mk(op, {0: x, 1: y}, rn=3, rx=0, ry=1, source=S({f"out{k}": "R3"})))
                for k, op in ((4, "or_lshift_r"), (5, "or_ashift_r")):
                    add(mk(op, {0: x, 1: y, 2: z}, rn=2, rx=0, ry=1, source=S({f"out{k}": "R2"})))
            elif module == "t3_bit.dsp":
                x, p = ins
                for k, op in enumerate(("bset_r", "bclr_r", "btgl_r"), 1):
                    add(mk(op, {0: x, 1: p}, rn=2, rx=0, ry=1, source=S({f"out{k}": "R2"})))
            elif module == "t3_fd.dsp":
                x, y, z = ins
                for k, op in enumerate(("fdep_r", "fdep_se_r", "fext_r", "fext_se_r"), 1):
                    add(mk(op, {0: x, 1: y}, rn=3, rx=0, ry=1, source=S({f"out{k}": "R3"})))
                for k, op in ((5, "or_fdep_r"), (6, "or_fdep_se_r")):
                    add(mk(op, {0: x, 1: y, 2: z}, rn=2, rx=0, ry=1, source=S({f"out{k}": "R2"})))
            elif module == "t3_fix.dsp":
                a, b = ins
                f = add(mk("float_i32", {0: a}, rn=2, rx=0, source=S({"out6": "R2"})))
                F = reg_of(f, 2)
                s = add(mk("add_f32", {2: F, 1: b}, rn=3, rx=2, ry=1, source=S({"out3": "R3"})))
                add(mk("mul_f32", {2: F, 1: b}, rn=4, rx=2, ry=1, source=S({"out4": "R4"})))
                if s["status"] == "ok":
                    Sv = reg_of(s, 3)
                    add(mk("fix_f32", {3: Sv}, rn=5, rx=3, source=S({"out1": "R5"})))
                    add(mk("trunc_f32", {3: Sv}, rn=6, rx=3, source=S({"out2": "R6"})))
                add(mk("fix_f32", {2: F}, rn=7, rx=2, source=S({"out5": "R7"})))
            elif module == "t3_fadd.dsp":
                a, b = ins
                s = add(mk("add_f32", {0: a, 1: b}, rn=2, rx=0, ry=1, source=S({"out1": "R2"})))
                add(mk("sub_f32", {2: reg_of(s, 2), 0: a}, rn=3, rx=2, ry=0, source=S({"out2": "R3"})))
                p = add(mk("mul_f32", {0: a, 1: b}, rn=4, rx=0, ry=1, source=S({"out3": "R4"})))
                add(mk("sub_f32", {4: reg_of(p, 4), 0: a}, rn=5, rx=4, ry=0, source=S({"out4": "R5"})))
            elif module == "t3_prec.dsp":
                xm, ym, xa, ya = ins
                add(mk("mf_mul_add", {0: xm, 4: ym, 8: xa, 12: ya}, rn=8, rx=0, ry=4, ra=8, rxa=8, rya=12,
                       source=S({"out1": "R8"})))
            elif module == "t3_dagc.dsp":
                off, m, ln = ins
                add(mk("dm_load_post", rn=2, ireg=1, mreg=1, dag_in=dag3(BUF + off, m, ln), dm_in=MARK, regions=RW,
                       source=S({"out1": "I1-B1", "out2": "R2"})))
            elif module == "t3_dagi.dsp":
                off, _, ln = ins
                for k, imm in ((1, 0x01), (3, 0x3F), (5, 0x03)):
                    add(mk("dm_load_post6", rn=2, ireg=1, imm=imm, dag_in=dag4(BUF + off, ln), dm_in=MARK,
                           regions=RW, source=S({f"out{k}": "I1-B1", f"out{k + 1}": "R2"})))
    return rows


# ------------------------------------------------------------------ v0.11 regression slice

def v11_input(r):
    """The inputs of a lab.v11ops.v1 row as v0.12 inputs (unknown empty)."""
    inp = {"tag": "v11:" + r["tag"], "source": None}
    for k in ROW_IN[2:]:
        inp[k] = r[k]
    inp["in"] = dict(r["in"], unknown=[])
    return inp


def from_v11(r):
    """lab.v11ops.v1 row -> (v12 inputs, expected outcome)."""
    inp = v11_input(r)
    want = {k: r[k] for k in ROW_OUT}
    if r["status"] == "ok":
        want["result"] = dict(r["result"], unknown=[])
    return inp, want


def v11_rows():
    import generate_v11 as g11
    rows = []
    for r in g11.generate(V11_SEED, V11_COUNT):
        if r["status"] in (NUM, US):
            continue                                      # outside the section 5 equivalence
        inp, want = from_v11(r)
        row = op_row(inp)
        if outcome(row) != want:
            raise AssertionError(f"v0.11 row differs under v0.12: {r} -> {outcome(row)}")
        rows.append(row)
    return rows


# ------------------------------------------------------------------ drawn rows

DRAW_KINDS = ("shift", "bit", "field", "fix", "trunc", "sum", "mul0", "prec", "dag3", "dag4", "v11", "cond")
UNK_POOL = ("az", "an", "af", "av", "sv", "mn", "mv", "mu", "mi", "avs", "mvs", "mus", "mis", "aos", "ac")


def draw_state(rng, cond_ok=True):
    """(cond, status, unknown), canonical."""
    cond = "always" if rng.below(3) else v12.CONDS[1 + rng.below(6)]
    c = rng.below(4)
    st = 0 if c == 0 else ALL if c == 1 else rng.below(ALL + 1)
    u = 0
    if rng.below(2):
        for f in UNK_POOL:
            if rng.below(5) == 0:
                u |= B[f]
    return (cond if cond_ok else "always"), st & ~u, u


def draw_count(rng):
    c = rng.below(6)
    if c == 0:
        return rng.between(-31, 31) & M32
    if c == 1:
        return rng.between(-64, 64) & M32
    if c == 2:
        return rng.between(32, 300) * (1 if rng.below(2) else -1) & M32
    return rng.below(TWO32)


def draw_f40_near(rng, v):
    """A 40-bit pattern within a few ulps of v (v != 0)."""
    rx = f40(v)
    k = rng.between(-3, 3)
    sig = ((rx[0] & 0x7FFFFF) << 8 | rx[1]) + k
    if not 0 <= sig < 1 << 31:
        return rx
    return (rx[0] & 0xFF800000) | (sig >> 8), sig & 0xFF


def draw_row(rng, kind):
    mode1 = (Z, Z, D, CARD, Z | 0x00001800)[rng.below(5)]
    cond, st, u = draw_state(rng)
    if kind in ("shift", "bit", "field"):
        op = {"shift": v12.LIFT_SHIFT, "bit": v12.LIFT_BIT, "field": v12.LIFT_FIELD}[kind]
        op = op[rng.below(len(op))]
        y = draw_count(rng) if kind != "field" else (rng.below(1 << 12) if rng.below(2) else rng.below(TWO32))
        if kind == "bit" and rng.below(2):
            y = rng.between(-200, 200) & M32
        regs = {0: rng.below(TWO32), 1: y}
        if op.startswith("or_"):
            regs[2] = rng.below(TWO32)
        return mk(op, regs, rn=2 if op.startswith("or_") else 3, rx=0, ry=1, cond=cond, mode1=mode1, st=st, unk=u,
                  tag="draw")
    if kind in ("fix", "trunc"):
        op = (("fix_f32", "fix_by_f32") if kind == "fix" else ("trunc_f32", "trunc_by_f32"))[rng.below(2)]
        if kind == "fix":
            v = (1 << 31) * (1 if rng.below(2) else -1)
        else:
            v = -Fraction(rng.between(1, 1 << 20), 1 << 20) if rng.below(2) else (1 << 31) * (1 - 2 * rng.below(2))
        if op.endswith("_by_f32"):
            sc = rng.between(-3, 3)
            a = draw_f40_near(rng, v / pow2(sc))
            return mk(op, {1: a, 2: sc & M32}, rn=2, rx=1, ry=2, cond=cond, mode1=mode1, st=st, unk=u, tag="draw")
        return mk(op, {1: draw_f40_near(rng, v)}, rn=2, rx=1, cond=cond, mode1=mode1, st=st, unk=u, tag="draw")
    if kind == "sum":
        e = rng.between(1, 254)
        a = ((rng.below(2) << 31) | (e << 23) | rng.below(1 << 23), rng.below(256) if rng.below(2) else 0)
        b = neg(a) if rng.below(4) else draw_f40_near(rng, -v11.value40(*a))
        op = ("add_f32", "sub_f32", "mf_mul_add", "addsub_f32")[rng.below(4)]
        if op == "sub_f32":
            b = neg(b)
        if op in ("mf_mul_add", "addsub_f32"):
            return mf_row(op, ONE, ONE5, a, b, mode1, "draw", st=st, unk=u, cond=cond, rn=1 + 8 * rng.below(2))
        return mk(op, {1: a, 2: b}, rn=0, rx=1, ry=2, cond=cond, mode1=mode1, st=st, unk=u, tag="draw")
    if kind == "mul0":
        e = rng.between(1, 254)
        a = ((rng.below(2) << 31) | (e << 23) | rng.below(1 << 23), rng.below(256) if rng.below(2) else 0)
        regs = {1: a, 2: 0} if rng.below(2) else {1: 0, 2: a}
        return mk("mul_f32", regs, rn=0, rx=1, ry=2, cond=cond, mode1=mode1, st=st, unk=u, tag="draw")
    if kind == "prec":
        op = ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub")[rng.below(3)]
        big = lambda: ((rng.below(2) << 31) | (rng.between(190, 254) << 23) | rng.below(1 << 23),  # noqa: E731
                       rng.below(256))
        xm, ym = big(), big()
        if rng.below(4) == 0:
            xm = (0, 0)
        xa, ya = draw_f40_near(rng, rng.between(1, 1000)), draw_f40_near(rng, -rng.between(1, 1000))
        rn = (9, 9, 10, 1)[rng.below(4)] if op == "mf_mul_addsub" else (9, 9, 1)[rng.below(3)]
        return mf_row(op, xm, ym, xa, ya, mode1, "draw", st=st, unk=u, cond=cond, rn=rn)
    if kind in ("dag3", "dag4"):
        ln = rng.between(1, 40) if rng.below(4) else 0
        base = 0xC100
        i = base + (rng.below(ln) if ln and rng.below(8) else rng.between(-2, 42))
        dm = {base + k - 2: 0x200 + k for k in range(46)}
        a = 1 + rng.below(7)
        load = rng.below(2)
        if kind == "dag3":
            m = rng.between(-ln - 1, ln + 1) if ln and rng.below(4) else rng.between(-50, 50)
            op = "dm_load_post" if load else "dm_store_post"
            b = rng.below(8)
            kw = dict(rn=4, ireg=a, mreg=b, dag_in={f"I{a}": i, f"M{b}": m & M32, f"L{a}": ln, f"B{a}": base})
        else:
            imm = rng.below(64)
            op = "dm_load_post6" if load else "dm_store_post6"
            kw = dict(rn=4, ireg=a, imm=imm, dag_in={f"I{a}": i, f"L{a}": ln, f"B{a}": base})
        if load:
            return mk(op, dm_in=dm, regions=RW, mode1=mode1, st=st, unk=u, tag="draw", **kw)
        return mk(op, {4: (rng.below(TWO32), rng.below(256))}, regions=RW, mode1=mode1, st=st, unk=u, tag="draw",
                  **kw)
    if kind == "v11":
        import generate_v11 as g11
        r = g11.draw_row(rng, g11.DRAW_OPS[rng.below(len(g11.DRAW_OPS))])
        stv = int(r["status_in"], 16)
        inp = v11_input(r)
        inp["tag"] = "draw"
        inp["status_in"] = h6(stv & ~u)
        inp["in"]["unknown"] = v12.names(u)
        return inp
    # cond: one of the condition probes with a random status and unknown set over the condition flags
    cond = v12.CONDS[1 + rng.below(6)]
    u = 0
    for f in v12.COND_FLAGS:
        if rng.below(3) == 0:
            u |= B[f]
    st = rng.below(ALL + 1) & ~u
    return dict(COND_PROBES[rng.below(len(COND_PROBES))](cond, st, u), tag="draw")


def gen_rows(seed, count):
    rows = hand_rows() + coverage_rows() + t3_rows() + v11_rows()
    seen = {json.dumps([r[k] for k in ROW_IN[2:]], sort_keys=True) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR)
    out = []
    while len(out) < count:
        inp = draw_row(rng, DRAW_KINDS[len(out) % len(DRAW_KINDS)])          # round robin
        key = json.dumps([inp[k] for k in ROW_IN[2:]], sort_keys=True)
        if key in seen:
            continue
        try:
            row = op_row(inp)
        except v12.Ambiguous:
            continue                                                         # open points: never emitted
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
