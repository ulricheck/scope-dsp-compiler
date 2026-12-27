#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.9 (DOMAIN_V9.md, V9-KERNELS.md).

Usage:
  python3 -I -B oracle/generate_v9.py --seed 21065 --count 1024 --mode ops     > ops.json
  python3 -I -B oracle/generate_v9.py --seed 21065 --count 1024 --mode kernels > kernels.json

mode ops:     lab.v9ops.v1, one row per v0.9 DAG1 move (single instruction).
mode kernels: lab.v9kernels.v1, the 3 V9 kernels (lab.v8kernels.v1 with
              pointer and buffer slots, and the rejection PC).
Schema, fixed rows and the drawing: oracle/V9-SCHEMA.md.
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import v3_exact as v3  # noqa: E402
import v9_exact as v9  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

MODES = {"ops": ("lab.v9ops.v1", "v9-ops"), "kernels": ("lab.v9kernels.v1", "v9-kernels")}
KERNEL_NAMES = tuple(v9.KERNELS)
SIGN, M32, TWO32 = 0x80000000, 0xFFFFFFFF, 1 << 32
SEED_XOR = 0x5639_0000_0000_0000                  # "V9": not the v3-v8 streams
ROW_IN = ("op", "rn", "ireg", "mreg", "imm", "dag", "dag_in", "in", "dm_in", "regions")
ROW_OUT = ("status", "rule", "address", "dag_out", "result", "dm_out")
INVALID = (0x80000000, 0x7FC00000, 0x7F800000, 0xFF800000, 0x00000001, 0x807FFFFF)
ONE = 0x3F800000


def h8(a):
    return f"{a:08x}"


def region(first, last, readable=True, writable=True):
    return {"first": h8(first), "last": h8(last), "readable": readable, "writable": writable}


RW = [region(0xC000, 0xC3FF)]


# ------------------------------------------------------------------ op rows

def make_row(op, rn=0, ireg=0, mreg=0, imm=0, dag="none", I=0, M=0, L=0, B=0, R=0, dm=None, regions=None):
    """Input part of a row. I, M, L, B: the values of the listed DAG
    registers (dag_keys); R: R[rn] of a store."""
    names = v9.dag_keys(op, ireg, mreg, dag)
    vals = {"I": I, "M": M, "L": L, "B": B}
    dag_in = {n: h8(vals[n[0]]) for n in names}
    access = v9.OPS[op][1]
    is_store = access == "store" and op != "dag_store_abs"
    return {"op": op, "rn": rn, "ireg": ireg, "mreg": mreg, "imm": h8(imm), "dag": dag, "dag_in": dag_in,
            "in": {f"R{rn}": h8(R)} if is_store and rn <= 15 else {},
            "dm_in": {h8(a): h8(v) for a, v in sorted((dm or {}).items())},
            "regions": RW if regions is None else regions}


def op_row(inp):
    row = {k: inp[k] for k in ROW_IN}
    ins = {"op": inp["op"], "rn": inp["rn"], "ireg": inp["ireg"], "mreg": inp["mreg"],
           "imm": int(inp["imm"], 16), "dag": inp["dag"]}
    dag = {k: int(v, 16) for k, v in inp["dag_in"].items()}
    rval = int(next(iter(inp["in"].values())), 16) if inp["in"] else None
    dm = {int(a, 16): int(v, 16) for a, v in inp["dm_in"].items()}
    regions = [{"first": int(r["first"], 16), "last": int(r["last"], 16), "readable": r["readable"],
                "writable": r["writable"]} for r in inp["regions"]]
    try:
        r = v9.execute(ins, dag, rval, dm, regions)
    except v9.Fail as e:
        row.update(status=e.status, rule=e.rule, address=None, dag_out=None, result=None, dm_out=None)
        return row
    row.update(status="ok", rule=None, address=None if r["address"] is None else h8(r["address"]),
               dag_out={k: h8(v) for k, v in r["dag_out"].items()},
               result={k: h8(v) for k, v in r["result"].items()},
               dm_out={h8(a): h8(v) for a, v in r["dm_out"].items()})
    return row


US, BA, BR, UN = "unsupported_state", "bad_address", "bad_register", "unsupported"
TOP = [region(0xFFFFFF00, 0xFFFFFFFF)]
LOW = [region(0x0, 0xFF)]
W = {a: 0xA0000000 | a & 0xFFFF for a in range(0xC220, 0xC224)}       # an initialised buffer
WT = {a: 0x5A000000 | a & 0xFF for a in range(0xFFFFFFFC, 1 << 32)}
CB = dict(B=0xC220, L=4)                          # a 4-word circular buffer at C220
LP, SP = "dm_load_post", "dm_store_post"

# (note, make_row kwargs, expect: {status, rule?, I?, dag_out?, result?, dm_out?, address?})
FIXED_OPS = [
    # --- UM 4-10 wrap edges (Type 3 postmodify, L != 0)
    ("I = B + L - 1, M = +1", dict(op=LP, mreg=1, I=0xC223, M=1, dm=W, **CB),
     {"status": "ok", "I": 0xC220, "address": 0xC223, "result": {"R0": W[0xC223]}}),
    ("I = B, M = -1", dict(op=LP, mreg=1, I=0xC220, M=M32, dm=W, **CB), {"status": "ok", "I": 0xC223}),
    ("store: I = B, M = -1", dict(op=SP, rn=5, mreg=1, I=0xC220, M=M32, R=0x12345678, **CB),
     {"status": "ok", "I": 0xC223, "dm_out": {0xC220: 0x12345678}}),
    ("store: I = B + L - 1, M = +1", dict(op=SP, mreg=2, I=0xC223, M=1, R=7, **CB), {"status": "ok", "I": 0xC220}),
    ("M = L - 1 wraps up", dict(op=LP, mreg=1, I=0xC221, M=3, dm=W, **CB), {"status": "ok", "I": 0xC220}),
    ("M = -(L - 1) wraps down", dict(op=LP, mreg=1, I=0xC222, M=-3 & M32, dm=W, **CB),
     {"status": "ok", "I": 0xC223}),
    ("M = L - 1, no wrap", dict(op=LP, mreg=1, I=0xC220, M=3, dm=W, **CB), {"status": "ok", "I": 0xC223}),
    ("M = -(L - 1), no wrap", dict(op=LP, mreg=1, I=0xC223, M=-3 & M32, dm=W, **CB), {"status": "ok", "I": 0xC220}),
    ("M = 0, L = 4", dict(op=LP, mreg=1, I=0xC222, M=0, dm=W, **CB), {"status": "ok", "I": 0xC222}),
    ("|M| = L", dict(op=LP, mreg=1, I=0xC221, M=4, dm=W, **CB), {"status": US, "rule": "m_range"}),
    ("|M| = L, negative", dict(op=LP, mreg=1, I=0xC221, M=-4 & M32, dm=W, **CB), {"status": US, "rule": "m_range"}),
    ("M = 0x80000000 circular", dict(op=LP, mreg=1, I=0xC221, M=SIGN, dm=W, **CB), {"status": US, "rule": "m_range"}),
    ("L = 1, M = 0", dict(op=LP, mreg=1, I=0xC220, M=0, B=0xC220, L=1, dm=W), {"status": "ok", "I": 0xC220}),
    ("L = 1, M = 1", dict(op=LP, mreg=1, I=0xC220, M=1, B=0xC220, L=1, dm=W), {"status": US, "rule": "m_range"}),
    ("B + L = 2^32, I = top, M = +1", dict(op=LP, mreg=1, I=M32, M=1, B=0xFFFFFFFC, L=4, dm=WT, regions=TOP),
     {"status": "ok", "I": 0xFFFFFFFC, "address": M32}),
    ("B + L = 2^32, I = B, M = -1", dict(op=SP, mreg=1, I=0xFFFFFFFC, M=M32, B=0xFFFFFFFC, L=4, R=9, regions=TOP),
     {"status": "ok", "I": M32}),
    ("B + L = 2^32, M = +3 wraps", dict(op=LP, mreg=1, I=0xFFFFFFFE, M=3, B=0xFFFFFFFC, L=4, dm=WT, regions=TOP),
     {"status": "ok", "I": 0xFFFFFFFD}),
    ("B + L = 2^32 + 1", dict(op=LP, mreg=1, I=0xFFFFFFFD, M=1, B=0xFFFFFFFD, L=4, dm=WT, regions=TOP),
     {"status": US, "rule": "b_plus_l"}),
    ("B + L > 2^32 (B = top)", dict(op=SP, mreg=1, I=M32, M=0, B=M32, L=2, regions=TOP),
     {"status": US, "rule": "b_plus_l"}),
    ("L = 2^31 - 1 accepted", dict(op=LP, mreg=1, I=0x7FFFFFFE, M=1, B=0, L=0x7FFFFFFF, dm={0x7FFFFFFE: 3},
                                   regions=[region(0x7FFFFF00, 0x7FFFFFFF)]),
     {"status": "ok", "I": 0}),
    ("L = 2^31", dict(op=LP, mreg=1, I=0, M=1, B=0, L=SIGN, dm={0: 1}, regions=LOW), {"status": US, "rule": "l_max"}),
    ("L = 2^32 - 1", dict(op=SP, mreg=1, I=0, M=1, B=0, L=M32, regions=LOW), {"status": US, "rule": "l_max"}),
    # --- section 3 order
    ("order: l_max before b_plus_l", dict(op=LP, mreg=1, I=0x80000001, M=1, B=0x80000001, L=SIGN, dm={},
                                          regions=TOP), {"status": US, "rule": "l_max"}),
    ("order: b_plus_l before i_outside", dict(op=LP, mreg=1, I=0, M=1, B=0xFFFFFFFD, L=4, dm={0: 1}, regions=LOW),
     {"status": US, "rule": "b_plus_l"}),
    ("order: i_outside before m_range", dict(op=LP, mreg=1, I=0xC224, M=4, dm=W, **CB),
     {"status": US, "rule": "i_outside"}),
    ("I = B + L (above)", dict(op=LP, mreg=1, I=0xC224, M=1, dm={0xC224: 1}, **CB), {"status": US, "rule": "i_outside"}),
    ("I = B - 1 (below)", dict(op=SP, mreg=1, I=0xC21F, M=1, **CB), {"status": US, "rule": "i_outside"}),
    ("order: m_range before bad_address", dict(op=LP, mreg=1, I=0xC220, M=4, dm={}, regions=[], **CB),
     {"status": US, "rule": "m_range"}),
    ("order: i_outside before bad_address", dict(op=SP, mreg=1, I=0xC21F, M=1, regions=[], **CB),
     {"status": US, "rule": "i_outside"}),
    ("order: i7_post before l_max", dict(op=LP, ireg=7, mreg=1, I=0, M=1, B=0, L=SIGN, dm={0: 1}, regions=LOW),
     {"status": US, "rule": "i7_post"}),
    ("order: i7_post before imm6_circular", dict(op="dm_load_post6", ireg=7, imm=1, I=0xC220, dm=W, **CB),
     {"status": US, "rule": "i7_post"}),
    ("order: imm6_circular with I outside", dict(op="dm_store_post6", imm=1, I=0xC100, **CB),
     {"status": US, "rule": "imm6_circular"}),
    ("order: bad_register before unsupported_state", dict(op=LP, rn=16, ireg=7, mreg=1, I=0xC220, M=1),
     {"status": BR}),
    ("order: mreg 8 before i7_post", dict(op=SP, ireg=7, mreg=8, I=0xC220), {"status": BR}),
    ("order: ireg 8 (bad_register)", dict(op="dm_load_pre", ireg=8, mreg=1, M=1), {"status": BR}),
    ("order: unsupported before bad_register", dict(op="dm_load_post6", rn=16, ireg=8, imm=64), {"status": UN}),
    ("order: unsupported imm6 = 64 before unsupported_state", dict(op="dm_store_post6", ireg=7, imm=64, I=0xC220),
     {"status": UN}),
    ("order: bad_address last (circular load, no region)", dict(op=LP, mreg=1, I=0xC221, M=1, regions=[], **CB),
     {"status": BA}),
    # --- I7
    ("I7 Type 3 post load", dict(op=LP, ireg=7, mreg=0, I=0xC100, M=1, dm={0xC100: 1}), {"status": US, "rule": "i7_post"}),
    ("I7 Type 3 post store, M = 0", dict(op=SP, ireg=7, mreg=0, I=0xC100, M=0), {"status": US, "rule": "i7_post"}),
    ("I7 Type 4 post load", dict(op="dm_load_post6", ireg=7, imm=0, I=0xC100, dm={0xC100: 1}),
     {"status": US, "rule": "i7_post"}),
    ("I7 Type 4 post store", dict(op="dm_store_post6", ireg=7, imm=1, I=1), {"status": US, "rule": "i7_post"}),
    ("I7 Type 3 pre", dict(op="dm_load_pre", ireg=7, mreg=7, I=1, M=0xC100, dm={0xC101: 0x77}),
     {"status": "ok", "I": 1, "result": {"R0": 0x77}, "address": 0xC101}),
    ("I7 Type 4 pre", dict(op="dm_store_pre6", rn=15, ireg=7, imm=0x1F, I=0xC100, R=3), {"status": "ok", "I": 0xC100,
                                                                                         "dm_out": {0xC11F: 3}}),
    ("I7 Type 15 (sync ABI)", dict(op="dm_load", rn=1, ireg=7, imm=0xC100, I=1, dm={0xC101: 0x42}),
     {"status": "ok", "I": 1, "result": {"R1": 0x42}}),
    # --- Type 4
    ("Type 4 post L != 0 load", dict(op="dm_load_post6", imm=1, I=0xC220, dm=W, **CB),
     {"status": US, "rule": "imm6_circular"}),
    ("Type 4 post L != 0 store", dict(op="dm_store_post6", rn=3, imm=0x3F, I=0xC221, R=1, **CB),
     {"status": US, "rule": "imm6_circular"}),
    ("Type 4 post L = 1, d = 0", dict(op="dm_store_post6", imm=0, I=0xC220, B=0xC220, L=1),
     {"status": US, "rule": "imm6_circular"}),
    ("Type 4 pre L != 0 ignored", dict(op="dm_load_pre6", imm=0x3F, I=0xC300, dm={0xC2FF: 5}, **CB),
     {"status": "ok", "I": 0xC300, "address": 0xC2FF, "result": {"R0": 5}}),
    ("Type 4 post L = 0, d = -1", dict(op="dm_load_post6", rn=2, imm=0x3F, I=0xC000, dm={0xC000: 6}),
     {"status": "ok", "I": 0xBFFF, "result": {"R2": 6}}),
    ("Type 4 post d = +31", dict(op="dm_store_post6", imm=0x1F, I=0xC000, R=1), {"status": "ok", "I": 0xC01F}),
    ("Type 4 post d = -32", dict(op="dm_store_post6", imm=0x20, I=0xC000, R=1), {"status": "ok", "I": 0xBFE0}),
    ("Type 4 post linear wrap", dict(op="dm_load_post6", imm=1, I=M32, dm={M32: 8}, regions=TOP),
     {"status": "ok", "I": 0}),
    ("Type 4 pre d = -32", dict(op="dm_store_pre6", imm=0x20, I=0xC020, R=2), {"status": "ok", "I": 0xC020,
                                                                               "dm_out": {0xC000: 2}}),
    ("Type 4 pre wrap below 0", dict(op="dm_load_pre6", imm=0x3F, I=0, dm={M32: 4}, regions=TOP),
     {"status": "ok", "address": M32}),
    # --- Type 3 linear and premodify
    ("Type 3 post linear M = -2^31", dict(op=SP, mreg=1, I=0xC000, M=SIGN, R=1), {"status": "ok", "I": 0x8000C000}),
    ("Type 3 post linear wrap", dict(op=LP, mreg=1, I=5, M=-6 & M32, dm={5: 1}, regions=LOW),
     {"status": "ok", "I": M32}),
    ("Type 3 post linear, B ignored", dict(op=LP, mreg=3, I=0xC300, M=2, B=0xC220, L=0, dm={0xC300: 2}),
     {"status": "ok", "I": 0xC302}),
    ("Type 3 pre ignores L and B", dict(op="dm_load_pre", mreg=1, I=0xC300, M=1, dm={0xC301: 9}, **CB),
     {"status": "ok", "I": 0xC300, "address": 0xC301}),
    ("Type 3 pre, L = 2^31 ignored", dict(op="dm_store_pre", mreg=1, I=0xC300, M=0, B=0xFFFFFFFF, L=SIGN, R=1),
     {"status": "ok", "I": 0xC300}),
    ("Type 3 pre wrap", dict(op="dm_load_pre", mreg=1, I=M32, M=2, dm={1: 3}, regions=LOW),
     {"status": "ok", "address": 1}),
    ("Type 3 pre ireg = mreg", dict(op="dm_store_pre", rn=4, ireg=2, mreg=2, I=0xC010, M=5, R=4),
     {"status": "ok", "I": 0xC010, "dm_out": {0xC015: 4}}),
    # --- Type 15 with L != 0 (now accepted)
    ("Type 15 load with L != 0", dict(op="dm_load", rn=3, imm=0x10, I=0xC300, dm={0xC310: 0xAB}, **CB),
     {"status": "ok", "I": 0xC300, "result": {"R3": 0xAB}}),
    ("Type 15 store with L != 0", dict(op="dm_store", rn=3, imm=0x10, I=0xC300, R=0xCD, **CB),
     {"status": "ok", "dm_out": {0xC310: 0xCD}}),
    ("Type 15 with L = 2^31", dict(op="dm_store", imm=0xC000, I=0, B=1, L=SIGN, R=1), {"status": "ok"}),
    ("Type 15 wrap", dict(op="dm_load", imm=0xFFFFFFF0, I=0x10, dm={0: 7}, regions=LOW), {"status": "ok", "address": 0}),
    # --- bad_address
    ("load: uninitialised", dict(op="dm_load_pre", mreg=1, I=0xC000, M=1, dm={0xC000: 1}), {"status": BA}),
    ("load: write-only region", dict(op="dm_load", imm=0, I=0xC000, dm={0xC000: 1},
                                     regions=[region(0xC000, 0xC3FF, readable=False)]), {"status": BA}),
    ("load: no region", dict(op="dm_load_post6", imm=1, I=0xD000, dm={0xD000: 1}), {"status": BA}),
    ("load: circular post, uninitialised", dict(op=LP, mreg=1, I=0xC222, M=1, dm={}, **CB), {"status": BA}),
    ("store: read-only region", dict(op="dm_store_pre6", imm=0, I=0xC000, R=1,
                                     regions=[region(0xC000, 0xC3FF, writable=False)]), {"status": BA}),
    ("store: no region", dict(op=SP, mreg=1, I=0xC400, M=1, R=1), {"status": BA}),
    ("store: circular post, read-only", dict(op=SP, mreg=1, I=0xC220, M=1, R=1,
                                             regions=[region(0xC000, 0xC3FF, writable=False)], **CB), {"status": BA}),
    ("store: Type 15, below the region", dict(op="dm_store", imm=0xBFFF, I=0, R=1), {"status": BA}),
    ("load: read-only region ok", dict(op="dm_load_pre", mreg=1, I=0xC000, M=0, dm={0xC000: 1},
                                       regions=[region(0xC000, 0xC3FF, writable=False)]), {"status": "ok"}),
    ("store: write-only region ok", dict(op="dm_store_post6", imm=1, I=0xC3FF, R=1,
                                         regions=[region(0xC000, 0xC3FF, readable=False)]),
     {"status": "ok", "I": 0xC400}),
    ("region edges", dict(op="dm_load_pre", mreg=1, I=0xC3FE, M=1, dm={0xC3FF: 1}), {"status": "ok"}),
    # --- dag_load_imm / dag_load_abs / dag_store_abs
    ("I = imm leaves B", dict(op="dag_load_imm", ireg=3, dag="i", imm=0xC223, I=1, M=2, L=3, B=4),
     {"status": "ok", "dag_out": {"I3": 0xC223, "M3": 2, "L3": 3, "B3": 4}}),
    ("M = imm", dict(op="dag_load_imm", ireg=3, dag="m", imm=M32, I=1, M=2, L=3, B=4),
     {"status": "ok", "dag_out": {"I3": 1, "M3": M32, "L3": 3, "B3": 4}}),
    ("L = imm leaves I and B", dict(op="dag_load_imm", ireg=3, dag="l", imm=4, I=0xC300, M=2, L=0, B=0xC220),
     {"status": "ok", "dag_out": {"I3": 0xC300, "M3": 2, "L3": 4, "B3": 0xC220}}),
    ("B = imm loads I", dict(op="dag_load_imm", ireg=3, dag="b", imm=0xC220, I=0xC300, M=2, L=4, B=0),
     {"status": "ok", "dag_out": {"I3": 0xC220, "M3": 2, "L3": 4, "B3": 0xC220}}),
    ("I7 = imm (no postmodify)", dict(op="dag_load_imm", ireg=7, dag="i", imm=1), {"status": "ok"}),
    ("B7 = imm", dict(op="dag_load_imm", ireg=7, dag="b", imm=0xC100), {"status": "ok",
                                                                        "dag_out": {"I7": 0xC100, "B7": 0xC100}}),
    ("dag_load_imm ireg 8", dict(op="dag_load_imm", ireg=8, dag="i", imm=1), {"status": BR}),
    ("B = DM loads I", dict(op="dag_load_abs", ireg=0, dag="b", imm=0xC210, I=5, L=4, dm={0xC210: 0xC222}),
     {"status": "ok", "dag_out": {"I0": 0xC222, "M0": 0, "L0": 4, "B0": 0xC222}, "address": 0xC210}),
    ("I = DM", dict(op="dag_load_abs", ireg=0, dag="i", imm=0xC210, B=0xC220, dm={0xC210: 0xC223}),
     {"status": "ok", "dag_out": {"I0": 0xC223, "M0": 0, "L0": 0, "B0": 0xC220}}),
    ("L = DM leaves I", dict(op="dag_load_abs", ireg=6, dag="l", imm=0xC214, I=0xC241, dm={0xC214: 4}),
     {"status": "ok", "dag_out": {"I6": 0xC241, "M6": 0, "L6": 4, "B6": 0}}),
    ("M = DM", dict(op="dag_load_abs", ireg=1, dag="m", imm=0xC215, dm={0xC215: M32}), {"status": "ok"}),
    ("dag_load_abs uninitialised", dict(op="dag_load_abs", dag="i", imm=0xC210, dm={0xC211: 1}), {"status": BA}),
    ("dag_load_abs write-only", dict(op="dag_load_abs", dag="b", imm=0xC210, dm={0xC210: 1},
                                     regions=[region(0xC000, 0xC3FF, readable=False)]), {"status": BA}),
    ("dag_load_abs ireg 9 before bad_address", dict(op="dag_load_abs", ireg=9, dag="l", imm=0xD000), {"status": BR}),
    ("DM = I", dict(op="dag_store_abs", ireg=0, dag="i", imm=0xC210, I=0xC221, B=0xC220, L=4),
     {"status": "ok", "dm_out": {0xC210: 0xC221}, "dag_out": {"I0": 0xC221, "M0": 0, "L0": 4, "B0": 0xC220}}),
    ("DM = M", dict(op="dag_store_abs", ireg=3, dag="m", imm=0xC215, M=M32), {"status": "ok", "dm_out": {0xC215: M32}}),
    ("DM = L", dict(op="dag_store_abs", ireg=4, dag="l", imm=0xC214, L=4), {"status": "ok", "dm_out": {0xC214: 4}}),
    ("DM = B", dict(op="dag_store_abs", ireg=7, dag="b", imm=0xC213, B=0xC240, I=1),
     {"status": "ok", "dm_out": {0xC213: 0xC240}}),
    ("dag_store_abs read-only", dict(op="dag_store_abs", dag="i", imm=0xC210,
                                     regions=[region(0xC000, 0xC3FF, writable=False)]), {"status": BA}),
    ("dag_store_abs no region", dict(op="dag_store_abs", dag="m", imm=0x20000), {"status": BA}),
]


def check_fixed(idx, note, row, exp):
    got = {"status": row["status"], "rule": row["rule"]}
    want = {"status": exp["status"], "rule": exp.get("rule")}
    if got != want:
        raise AssertionError(f"fixed op row {idx} ({note}): {want} != {got}")
    if row["status"] != "ok":
        return
    if "I" in exp and row["dag_out"][f"I{row['ireg']}"] != h8(exp["I"]):
        raise AssertionError(f"fixed op row {idx} ({note}): I {h8(exp['I'])} != {row['dag_out']}")
    for k in ("dag_out", "result", "dm_out"):
        if k in exp:
            want = {(h8(a) if isinstance(a, int) else a): h8(v) for a, v in exp[k].items()}
            have = {a: row[k][a] for a in want if a in row[k]} if k == "dag_out" else row[k]
            if have != want:
                raise AssertionError(f"fixed op row {idx} ({note}): {k} {want} != {row[k]}")
    if "address" in exp and row["address"] != h8(exp["address"]):
        raise AssertionError(f"fixed op row {idx} ({note}): address {exp['address']:x} != {row['address']}")


def fixed_op_rows():
    rows = []
    for idx, (note, kw, exp) in enumerate(FIXED_OPS):
        row = op_row(make_row(**kw))
        check_fixed(idx, note, row, exp)
        rows.append(row)
    return rows


def short(a):
    return v9.SHORT_FIRST <= a <= v9.SHORT_LAST


def draw_u32(rng):
    c = rng.below(8)
    if c == 0:
        return (0, 1, M32, SIGN, 0x7FFFFFFF, 0xC000, 0xC3FF)[rng.below(7)]
    if c <= 2:
        return rng.between(0xC000, 0xC3FF)
    return rng.below(TWO32)


def draw_env(rng, addr, need_value):
    """dm and regions around the address the op would access."""
    def clip(first, last):
        if addr < v9.SHORT_FIRST:
            last = min(last, v9.SHORT_FIRST - 1)
        elif addr > v9.SHORT_LAST:
            first = max(first, v9.SHORT_LAST + 1)
        return first, last
    first, last = clip(max(0, addr - rng.below(64)), min(M32, addr + rng.below(64)))
    c = rng.below(16)
    dm = {}
    for _ in range(rng.below(3)):
        a = rng.between(first, last)
        dm[a] = rng.below(TWO32)
    if c <= 10 or need_value is False:
        dm[addr] = rng.below(TWO32)
    regs = [region(first, last)]
    if c == 11:
        regs = [region(first, last, writable=False)]
    elif c == 12:
        regs = [region(first, last, readable=False)]
    elif c == 13:
        dm.pop(addr, None)
    elif c == 14:                                 # no region holds addr
        regs = [] if addr < 0x100 or rng.below(2) else [region(*clip(max(0, addr - 0x100), addr - 1))]
    elif c == 15:                                 # addr on a region edge, a second region elsewhere
        e = (addr, min(M32, addr + 3)) if rng.below(2) else (max(0, addr - 3), addr)
        regs = [region(*clip(*e)), region(0xC000, 0xC3FF, readable=bool(rng.below(2)))]
    return dm, regs


def draw_circ(rng):
    """(I, M (signed), L, B) for Type 3 postmodify near the section 3 edges."""
    c = rng.below(16)
    if c < 4:                                     # linear
        return draw_u32(rng), rng.between(-64, 64) if rng.below(2) else s32(draw_u32(rng)), 0, draw_u32(rng)
    if c == 4:
        ln = (SIGN, M32, 0x7FFFFFFF, rng.between(SIGN, M32))[rng.below(4)]
    elif c == 5:
        ln = rng.between(1, 0x7FFFFFFF)
    else:
        ln = rng.between(1, 16) if rng.below(4) else rng.between(17, 4096)
    cb = rng.below(8)
    if cb == 0:                                   # B + L = 2^32 or just above
        b = (TWO32 - ln + rng.between(-1, 1)) if ln > 1 else M32
        b = min(max(b, 0), M32)
    elif cb == 1:
        b = rng.below(TWO32)
    else:
        b = rng.between(0xC000, 0xC300)
    ci = rng.below(8)
    if ci == 0:
        i = b - 1 if b else b + ln
    elif ci == 1:
        i = b + ln
    elif ci == 2:
        i = b
    elif ci == 3:
        i = b + ln - 1
    else:
        i = b + rng.below(ln) if ln < 4096 else b + rng.below(min(ln, 1 << 20))
    i &= M32
    cm = rng.below(8)
    if cm == 0:
        m = (ln - 1, -(ln - 1), ln, -ln, 0)[rng.below(5)]
    elif cm == 1:
        m = s32(draw_u32(rng))
    else:
        m = rng.between(-(ln - 1), ln - 1) if ln < (1 << 31) else rng.between(-64, 64)
    return i, m, ln, b


def regs_fields(rng, op):
    rn, ireg, mreg = rng.below(16), rng.below(7), rng.below(8)
    c = rng.below(64)
    if c == 0:
        rn = rng.between(16, 31)
    elif c == 1:
        ireg = rng.between(8, 15)
    elif c == 2:
        mreg = rng.between(8, 15)
    elif c < 7:
        ireg = 7
    return rn, ireg, mreg


def draw_op_row(rng, op):
    kind, access, mode = v9.OPS[op]
    for _ in range(1000):
        rn, ireg, mreg = regs_fields(rng, op)
        if kind != "t3":
            mreg = 0                              # unused fields stay at their defaults
        imm, dag = 0, "none"
        if kind == "t3":
            if mode == "post":
                i, m, ln, b = draw_circ(rng)
            else:                                 # premodify: L and B are ignored
                i = draw_u32(rng)
                m = s32(draw_u32(rng)) if rng.below(2) else rng.between(-64, 64)
                ln = (0, 4, rng.below(TWO32))[rng.below(3)]
                b = draw_u32(rng)
            addr = (i + m) % TWO32 if mode == "pre" else i
        elif kind == "t4":
            imm = rng.below(64) if rng.below(32) else rng.between(64, 255)
            i, m, b = draw_u32(rng), 0, draw_u32(rng)
            ln = 0 if rng.below(4) else (rng.between(1, 16), rng.below(TWO32))[rng.below(2)]
            if ln and rng.below(2):
                b = (i - rng.below(ln)) & M32
            addr = (i + v9.sext6(imm & 63)) % TWO32 if mode == "pre" else i
        elif kind == "t15":
            i, m, b = draw_u32(rng), 0, draw_u32(rng)
            ln = (0, 4, rng.between(1, 0x7FFFFFFF), rng.below(TWO32))[rng.below(4)]
            imm = draw_u32(rng) if rng.below(2) else (rng.between(0xC000, 0xC3FF) - i) % TWO32
            addr = (i + imm) % TWO32
        else:
            dag, rn = v9.DAGS[rng.below(4)], 0
            ireg = rng.below(8) if rng.below(32) else rng.between(8, 15)
            i, m, ln, b = draw_u32(rng), draw_u32(rng), draw_u32(rng) if rng.below(2) else rng.below(64), draw_u32(rng)
            imm = draw_u32(rng)
            addr = imm
        if short(addr):
            continue
        need = access == "load"
        dm, regs = draw_env(rng, addr, need if access else False)
        return make_row(op, rn=rn, ireg=ireg, mreg=mreg, imm=imm, dag=dag, I=i & M32, M=m & M32, L=ln, B=b,
                        R=rng.below(TWO32), dm=dm if access else {}, regions=regs)
    raise AssertionError("draw_op_row: no in-domain address")


def s32(x):
    return v9.s32(x & M32)


OP_TABLE = v9.OP_NAMES + ("dm_load_post", "dm_store_post")      # Type 3 postmodify twice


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


def fmt(v):
    return [h8(x) for x in v] if isinstance(v, list) else h8(v)


def parse(v):
    return [int(x, 16) for x in v] if isinstance(v, list) else int(v, 16)


def kernel_row(name, inputs):
    row = {"kernel": name, "inputs": dict(inputs)}
    try:
        r = v9.run_kernel(name, {k: parse(v) for k, v in inputs.items()})
        row.update(out={k: fmt(v) for k, v in r["out"].items()}, state={k: fmt(v) for k, v in r["state"].items()},
                   steps=r["steps"], max_depth=r["max_depth"], max_loops=r["max_loops"],
                   status_out_00000=v3.fmt_status(r["st0"]), status_out_7ffff=v3.fmt_status(r["st1"]))
    except v3.Rejected as e:
        row.update({k: None for k in KOUT}, error=e.error, reject_pc=h8(e.pc))
    return row


F1, F2, F3, F4, F5, F8 = 0x3F800000, 0x40000000, 0x40400000, 0x40800000, 0x40A00000, 0x41000000
BUF = ["a0000000", "a1111111", "a2222222", "a3333333"]
H1234 = [h8(v) for v in (F1, F2, F3, F4)]
C1248 = [h8(v) for v in (F1, F2, F4, F8)]
BIG = "7f000000"                                  # 2^127


def rej(err, pc):
    return f"reject:{err}@{pc:08x}"


# (kernel, inputs, expect out or "reject:<error>@<pc>", state, statuses or None, note)
FIXED_KERNELS = [
    ("delay4", {"x": "11111111", "p": "0000c220", "buf": BUF}, {"out": "a0000000"},
     {"p": "0000c221", "buf": ["11111111"] + BUF[1:]}, ("00000", "7ffff"), "p = C220"),
    ("delay4", {"x": "11111111", "p": "0000c221", "buf": BUF}, {"out": "a1111111"},
     {"p": "0000c222", "buf": BUF[:1] + ["11111111"] + BUF[2:]}, None, "p = C221"),
    ("delay4", {"x": "11111111", "p": "0000c222", "buf": BUF}, {"out": "a2222222"},
     {"p": "0000c223", "buf": BUF[:2] + ["11111111"] + BUF[3:]}, None, "p = C222"),
    ("delay4", {"x": "11111111", "p": "0000c223", "buf": BUF}, {"out": "a3333333"},
     {"p": "0000c220", "buf": BUF[:3] + ["11111111"]}, None, "p = C223 wraps to C220"),
    ("delay4", {"x": "11111111", "p": "0000c210", "buf": BUF}, rej(US, 0x9007), None, None,
     "p = C210 (initialised, below the buffer): circular store"),
    ("delay4", {"x": "11111111", "p": "0000c21f", "buf": BUF}, rej(BA, 0x9006), None, None, "p = C21F uninitialised"),
    ("delay4", {"x": "11111111", "p": "0000c224", "buf": BUF}, rej(BA, 0x9006), None, None, "p = C224 uninitialised"),
    ("delay4", {"x": "11111111", "p": "0000c400", "buf": BUF}, rej(BA, 0x9006), None, None, "p outside the region"),
    ("delay4", {"x": "11111111", "p": "ffffffff", "buf": BUF}, rej(BA, 0x9006), None, None, "p = 2^32 - 1"),
    ("fir4", {"x": h8(F5), "h": "0000c232", "hist": H1234, "c": C1248}, {"y": "42580000"},
     {"h": "0000c233", "hist": H1234[:2] + [h8(F5)] + H1234[3:]}, ("00040", "7f840"),
     "oldest first: 4*1 + 1*2 + 2*4 + 5*8 = 54"),
    ("fir4", {"x": h8(F5), "h": "0000c233", "hist": H1234, "c": C1248}, {"y": "42640000"},
     {"h": "0000c230", "hist": H1234[:3] + [h8(F5)]}, None, "h = C233 wraps: 1 + 4 + 12 + 40 = 57"),
    ("fir4", {"x": h8(F2), "h": "0000c230", "hist": [h8(F1)] * 4, "c": ["3f000000", "3e800000", "3e000000",
                                                                         "3d800000"]},
     {"y": "3f800000"}, {"h": "0000c231", "hist": [h8(F2)] + [h8(F1)] * 3}, None, "0.5 + 0.25 + 0.125 + 2/16"),
    ("fir4", {"x": h8(F1), "h": "0000c22f", "hist": H1234, "c": C1248}, rej(US, 0x9008), None, None, "h = C22F"),
    ("fir4", {"x": h8(F1), "h": "0000c234", "hist": H1234, "c": C1248}, rej(US, 0x9008), None, None, "h = C234"),
    ("fir4", {"x": h8(F1), "h": "0000c300", "hist": H1234, "c": C1248}, rej(US, 0x9008), None, None,
     "h = C300 (initialised param)"),
    ("fir4", {"x": BIG, "h": "0000c230", "hist": [BIG] * 4, "c": [h8(F1)] * 4}, rej("unsupported_number", 0x900D),
     None, None, "sum 2^128 overflows"),
    ("fir4", {"x": h8(F1), "h": "0000c233", "hist": ["00800001", "80800000", h8(F1), h8(F1)], "c": [h8(F1)] * 4},
     rej("unsupported_number", 0x900D), None, None, "sum 2^-149 below the normal range"),
    ("fir4", {"x": h8(F1), "h": "0000c230", "hist": H1234, "c": ["7fc00000"] + C1248[1:]},
     rej("unsupported_number", 0x900C), None, None, "NaN coefficient"),
    ("echo4", {"x": h8(F5), "p": "0000c241", "buf": H1234, "g": "3f000000", "k": "3e800000"},
     {"out": "3fc00000", "q": "0000c242", "l": "00000004", "m": "ffffffff"},
     {"p": "0000c240", "buf": [h8(F1), h8(F5), h8(F3), h8(F4)]}, ("00040", "7f840"), "a = 1, b = 4: 0.5 + 1"),
    ("echo4", {"x": h8(F5), "p": "0000c240", "buf": H1234, "g": "3f000000", "k": "3e800000"},
     {"out": "40300000", "q": "0000c241", "l": "00000004", "m": "ffffffff"},
     {"p": "0000c243", "buf": [h8(F5), h8(F2), h8(F3), h8(F4)]}, None, "p = C240 wraps to C243: 2 + 0.75"),
    ("echo4", {"x": h8(F1), "p": "0000c23f", "buf": H1234, "g": "3f000000", "k": "3e800000"}, rej(US, 0x9008), None,
     None, "p = C23F"),
    ("echo4", {"x": h8(F1), "p": "0000c244", "buf": H1234, "g": "3f000000", "k": "3e800000"}, rej(US, 0x9008), None,
     None, "p = C244"),
    ("echo4", {"x": h8(F1), "p": "0000c212", "buf": H1234, "g": "3f000000", "k": "3e800000"}, rej(US, 0x9008), None,
     None, "p = C212 (the pointer slot)"),
    ("echo4", {"x": h8(F1), "p": "0000c242", "buf": [h8(F1)] * 4, "g": BIG, "k": BIG},
     rej("unsupported_number", 0x9012), None, None, "sum 2^128 overflows"),
]


def fixed_kernel_rows():
    rows = []
    for idx, (name, inputs, expect, state, sts, note) in enumerate(FIXED_KERNELS):
        row = kernel_row(name, inputs)
        got = f"reject:{row['error']}@{row['reject_pc']}" if row["out"] is None else row["out"]
        if (got, row["state"]) != (expect, state):
            raise AssertionError(f"fixed kernel row {idx} ({note}): {(expect, state)} != {(got, row['state'])}")
        if sts is not None and (row["status_out_00000"], row["status_out_7ffff"]) != sts:
            raise AssertionError(f"fixed kernel row {idx} ({note}) status: {sts} != "
                                 f"{(row['status_out_00000'], row['status_out_7ffff'])}")
        rows.append(row)
    return rows


def f32(sign, e, mant=0):
    return (sign << 31) | ((e + 127) << 23) | mant


def draw_f32(rng, lo=-6, hi=6):
    c = rng.below(64)
    if c == 0:
        return INVALID[rng.below(len(INVALID))]
    if c == 1:
        return 0
    return f32(rng.below(2), rng.between(lo, hi), rng.below(1 << 23))


def draw_pointer(rng, base, init_outside):
    """In-buffer 3/4 (every position), else outside on either side."""
    c = rng.below(16)
    if c < 12:
        return base + rng.below(4)
    if c == 12:
        return base - 1 - rng.below(16)
    if c == 13:
        return base + 4 + rng.below(16)
    if c == 14:
        return init_outside[rng.below(len(init_outside))]
    while True:
        p = (0, M32, 0xC000, 0xC3FF, 0xC400, 0xBFFF, rng.below(TWO32))[rng.below(7)]
        if not short(p):
            return p


def big_or_tiny(rng):
    """Two binary32 values whose products make the sum leave the domain."""
    if rng.below(2):
        return f32(rng.below(2), 127, rng.below(1 << 23)), f32(0, rng.between(126, 127), rng.below(1 << 23))
    m = rng.below(1 << 23)
    return f32(0, -126, m | 1), f32(1, -126, m)   # sum 2^-149 (m | 1 - m)


def draw_delay4(rng):
    p = draw_pointer(rng, 0xC220, (0xC210,))
    return {"x": rng.below(TWO32), "p": p, "buf": [rng.below(TWO32) for _ in range(4)]}


def draw_fir4(rng):
    h = draw_pointer(rng, 0xC230, (0xC211, 0xC300, 0xC301, 0xC302, 0xC303))
    d = {"x": draw_f32(rng), "h": h, "hist": [draw_f32(rng) for _ in range(4)],
         "c": [draw_f32(rng, -4, 0) for _ in range(4)]}
    c = rng.below(8)
    if c <= 1:                                    # the sum leaves the domain
        a, b = big_or_tiny(rng)
        k = h - 0xC230 if 0xC230 <= h <= 0xC233 else 0
        j = rng.below(3)                          # s_j, s_{j+1} oldest first
        pos = [(k + 1 + j) % 4, (k + 2 + j) % 4]
        for q, v in zip(pos, (a, b)):
            if q == k:
                d["x"] = v
            else:
                d["hist"][q] = v
        d["c"][j] = d["c"][j + 1] = ONE
    elif c == 2:                                  # large products
        d["hist"] = [draw_f32(rng, 60, 66) for _ in range(4)]
        d["c"] = [draw_f32(rng, 60, 66) for _ in range(4)]
    return d


def draw_echo4(rng):
    p = draw_pointer(rng, 0xC240, (0xC212, 0xC302, 0xC304))
    d = {"x": draw_f32(rng), "p": p, "buf": [draw_f32(rng) for _ in range(4)], "g": draw_f32(rng, -4, 0),
         "k": draw_f32(rng, -4, 0)}
    c = rng.below(8)
    if c <= 1 and 0xC240 <= p <= 0xC243:          # a (x) g + b (x) k leaves the domain
        a, b = big_or_tiny(rng)
        k = p - 0xC240
        pa, pb = (k - 1) % 4, (k + 2) % 4
        d["buf"][pa], d["buf"][pb] = a, b
        d["g"] = d["k"] = ONE
    elif c == 2:
        d["g"] = draw_f32(rng, 100, 127)
    return d


DRAW = {"delay4": draw_delay4, "fir4": draw_fir4, "echo4": draw_echo4}


def gen_kernels(seed, count):
    rows = fixed_kernel_rows()
    seen = {(r["kernel"], json.dumps(r["inputs"])) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR ^ 0x4B)
    out = []
    while len(out) < count:
        name = KERNEL_NAMES[len(out) % len(KERNEL_NAMES)]      # round robin
        d = DRAW[name](rng)
        inputs = {k: fmt(d[k]) for k in v9.KERNELS[name][0]}
        key = (name, json.dumps(inputs))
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
