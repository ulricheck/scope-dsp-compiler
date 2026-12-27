#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.7 (DOMAIN_V7.md, V7-KERNELS.md).

Usage:
  python3 oracle/generate_v7.py --seed 21065 --count 1024 --mode ops     > ops.json
  python3 oracle/generate_v7.py --seed 21065 --count 1024 --mode kernels > kernels.json

mode ops:     lab.v7ops.v1, rows for do_lce, do_lce_r and step_end on an
              explicit machine state:
              {op, imm, count, rx, in, pc, stack_in, loops_in, slots_in,
               status, stack_out, loops_out, next}.
mode kernels: lab.v7kernels.v1 (= lab.v6kernels.v1 plus max_loops), the 4
              V7 kernels.
Key meanings, fixed rows and the drawing: oracle/ORACLE.md (contract v0.7).
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import v3_exact as v3  # noqa: E402
import v7_exact as v7  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)
import generate_v3 as g3  # noqa: E402  (v0.3.1 drawers, unchanged)
import generate_v4 as g4  # noqa: E402  (v0.4 drawers, unchanged)

MODES = {"ops": ("lab.v7ops.v1", "v7-ops"), "kernels": ("lab.v7kernels.v1", "v7-kernels")}
KERNEL_NAMES = tuple(v7.KERNELS)
ADDR = v7.ADDR
SIGN = 0x80000000
# Seed tweak so the v7 streams are not the v3-v6 streams with the same seed.
SEED_XOR = 0x5637_0000_0000_0000
ROW_IN = ("op", "imm", "count", "rx", "in", "pc", "stack_in", "loops_in", "slots_in")
ROW_OUT = ("status", "stack_out", "loops_out", "next")


def h6(a):
    return f"{a:06x}"


def h8(a):
    return f"{a:08x}"


def fmt_loops(loops):
    return [{"end": h6(e), "remaining": h8(n)} for e, n in loops]


# ------------------------------------------------------------------ op rows

def make_ins(op, imm=0, count=0, rx=0, vals=None, pc=0x100, stack=(), loops=(), slots=0):
    """Input part of a row (keys ROW_IN, formatted)."""
    return {"op": op, "imm": h8(imm), "count": h8(count), "rx": rx,
            "in": {f"R{k}": h8(v) for k, v in (vals or {}).items()}, "pc": h8(pc),
            "stack_in": [h6(a) for a in stack], "loops_in": fmt_loops(loops), "slots_in": slots}


def op_row(inp):
    m = {"pc": int(inp["pc"], 16), "stack": [int(a, 16) for a in inp["stack_in"]],
         "loops": [[int(x["end"], 16), int(x["remaining"], 16)] for x in inp["loops_in"]],
         "slots": inp["slots_in"], "r": {int(k[1:]): int(v, 16) for k, v in inp["in"].items()}}
    row = dict(inp)
    try:
        if inp["op"] == "step_end":
            o = v7.step_end(m)
        else:
            o = v7.execute_do({"op": inp["op"], "imm": int(inp["imm"], 16), "count": int(inp["count"], 16),
                               "rx": inp["rx"]}, m)
    except v3.Rejected as e:
        row.update({"status": e.error}, **{k: None for k in ROW_OUT[1:]})
        return row
    n = o["next"]
    row.update(status="ok", stack_out=[h6(a) for a in o["stack"]], loops_out=fmt_loops(o["loops"]),
               next={"pc": h8(n["pc"]), "slots": n["slots"], "target": None})
    return row


S27 = tuple(0x1000 + 0x10 * k for k in range(27))
S28 = S27 + (0x2000,)
# One active loop: DO at 0x200, b = 0x201, e_out = 0x220; one call entry below.
OUT1 = dict(stack=(0x5555, 0x201), loops=((0x220, 7),))
# Five nested loops (b, e): (0x101, 0x140) (0x102, 0x13d) (0x103, 0x13a) (0x104, 0x137) (0x105, 0x134).
NEST5 = dict(stack=tuple(0x101 + k for k in range(5)), loops=tuple((0x140 - 3 * k, 2 + k) for k in range(5)))
NEST6 = dict(stack=NEST5["stack"] + (0x106,), loops=NEST5["loops"] + ((0x131, 9),))
US, ERR = "unsupported_state", (None, None)

# (note, make_ins kwargs, expect (status, next pc, loops_out, stack_out)).
# Hand-derived from DOMAIN_V7 sections 2 and 3; asserted when the rows are built.
FIXED_OPS = [
    ("count 1, one-instruction loop", dict(op="do_lce", imm=1, count=1),
     ("ok", 0x101, [(0x101, 1)], [0x101])),
    ("count 0xffff", dict(op="do_lce", imm=5, count=0xFFFF), ("ok", 0x101, [(0x105, 0xFFFF)], [0x101])),
    ("count 0 (2^32 passes) excluded", dict(op="do_lce", imm=5, count=0), (US, None) + ERR),
    ("count field 2^16", dict(op="do_lce", imm=5, count=0x10000), ("unsupported", None) + ERR),
    ("register count 1", dict(op="do_lce_r", imm=2, rx=3, vals={3: 1}), ("ok", 0x101, [(0x102, 1)], [0x101])),
    ("register count 0xffff", dict(op="do_lce_r", imm=2, rx=15, vals={15: 0xFFFF}),
     ("ok", 0x101, [(0x102, 0xFFFF)], [0x101])),
    ("register count 0x10000", dict(op="do_lce_r", imm=2, rx=3, vals={3: 0x10000}), (US, None) + ERR),
    ("register count 0", dict(op="do_lce_r", imm=2, rx=0, vals={0: 0}), (US, None) + ERR),
    ("register count 0xffffffff", dict(op="do_lce_r", imm=2, rx=7, vals={7: 0xFFFFFFFF}), (US, None) + ERR),
    ("rx 16", dict(op="do_lce_r", imm=2, rx=16), ("bad_register", None) + ERR),
    ("end offset 0 (e = P)", dict(op="do_lce", imm=0, count=2), (US, None) + ERR),
    ("end offset -1", dict(op="do_lce", imm=0xFFFFFF, count=2), (US, None) + ERR),
    ("end offset -2^23", dict(op="do_lce", imm=0x800000, count=2, pc=0x900000), (US, None) + ERR),
    ("end 0xffffff", dict(op="do_lce", imm=1, count=2, pc=0xFFFFFE),
     ("ok", 0xFFFFFF, [(0xFFFFFF, 2)], [0xFFFFFF])),
    ("end 2^24", dict(op="do_lce", imm=1, count=2, pc=0xFFFFFF), (US, None) + ERR),
    ("end offset 2^23 - 1 to 0xffffff", dict(op="do_lce", imm=0x7FFFFF, count=2, pc=0x800000),
     ("ok", 0x800001, [(0xFFFFFF, 2)], [0x800001])),
    ("end offset 2^23 - 1 to 2^24", dict(op="do_lce", imm=0x7FFFFF, count=2, pc=0x800001), (US, None) + ERR),
    ("imm field 2^24", dict(op="do_lce", imm=0x1000001, count=2), ("unsupported", None) + ERR),
    ("depth 5 -> 6", dict(op="do_lce", imm=0x2A, count=3, pc=0x106, **NEST5),
     ("ok", 0x107, list(NEST5["loops"]) + [(0x130, 3)], list(NEST5["stack"]) + [0x107])),
    ("depth 6", dict(op="do_lce", imm=0x20, count=3, pc=0x107, **NEST6), (US, None) + ERR),
    ("pc stack 27 -> 28", dict(op="do_lce", imm=4, count=2, pc=0x400, stack=S27),
     ("ok", 0x401, [(0x404, 2)], list(S27) + [0x401])),
    ("pc stack 28", dict(op="do_lce", imm=4, count=2, pc=0x400, stack=S28), (US, None) + ERR),
    ("pc stack 27 with a loop -> 28",
     dict(op="do_lce", imm=2, count=2, pc=0x401, stack=S27[:26] + (0x401,), loops=((0x410, 5),)),
     ("ok", 0x402, [(0x410, 5), (0x403, 2)], list(S27[:26]) + [0x401, 0x402])),
    ("nesting: P = b_out, e = e_out - 3", dict(op="do_lce", imm=0x1C, count=2, pc=0x201, **OUT1),
     ("ok", 0x202, [(0x220, 7), (0x21D, 2)], [0x5555, 0x201, 0x202])),
    ("nesting: e = e_out - 2", dict(op="do_lce", imm=0x1D, count=2, pc=0x201, **OUT1), (US, None) + ERR),
    ("nesting: same end", dict(op="do_lce", imm=0x1F, count=2, pc=0x201, **OUT1), (US, None) + ERR),
    ("nesting: P = b_out - 1", dict(op="do_lce", imm=0x10, count=2, pc=0x200, **OUT1), (US, None) + ERR),
    ("nesting: P = e_out - 4, e = e_out - 3", dict(op="do_lce", imm=1, count=2, pc=0x21C, **OUT1),
     ("ok", 0x21D, [(0x220, 7), (0x21D, 2)], [0x5555, 0x201, 0x21D])),
    ("nesting: P = e_out - 3", dict(op="do_lce", imm=1, count=2, pc=0x21D, **OUT1), (US, None) + ERR),
    ("nesting: P after e_out", dict(op="do_lce", imm=1, count=2, pc=0x221, **OUT1), (US, None) + ERR),
    ("register count nested", dict(op="do_lce_r", imm=3, rx=9, vals={9: 4}, pc=0x205, **OUT1),
     ("ok", 0x206, [(0x220, 7), (0x208, 4)], [0x5555, 0x201, 0x206])),
    ("DO in delay slot 1", dict(op="do_lce", imm=2, count=2, slots=1), ("bad_sequence", None) + ERR),
    ("DO in delay slot 2", dict(op="do_lce_r", imm=2, rx=1, vals={1: 2}, slots=2), ("bad_sequence", None) + ERR),
    ("slot and count 0: bad_sequence first", dict(op="do_lce", imm=2, count=0, slots=2),
     ("bad_sequence", None) + ERR),
    ("slot and count field: fields first", dict(op="do_lce", imm=2, count=0x10000, slots=1),
     ("unsupported", None) + ERR),
    ("slot and rx 16: fields first", dict(op="do_lce_r", imm=2, rx=16, slots=1), ("bad_register", None) + ERR),
    ("step_end remaining 1 exits", dict(op="step_end", pc=0x105, stack=(0x101,), loops=((0x105, 1),)),
     ("ok", 0x106, [], [])),
    ("step_end remaining 2 loops", dict(op="step_end", pc=0x105, stack=(0x101,), loops=((0x105, 2),)),
     ("ok", 0x101, [(0x105, 1)], [0x101])),
    ("step_end remaining 0xffff", dict(op="step_end", pc=0x101, stack=(0x101,), loops=((0x101, 0xFFFF),)),
     ("ok", 0x101, [(0x101, 0xFFFE)], [0x101])),
    ("step_end inner exits, outer kept",
     dict(op="step_end", pc=0x21D, stack=(0x5555, 0x201, 0x202), loops=((0x220, 7), (0x21D, 1))),
     ("ok", 0x21E, [(0x220, 7)], [0x5555, 0x201])),
    ("step_end inner loops back",
     dict(op="step_end", pc=0x21D, stack=(0x5555, 0x201, 0x202), loops=((0x220, 1), (0x21D, 3))),
     ("ok", 0x202, [(0x220, 1), (0x21D, 2)], [0x5555, 0x201, 0x202])),
    ("step_end outer end after inner exit",
     dict(op="step_end", pc=0x220, stack=(0x5555, 0x201), loops=((0x220, 7),)),
     ("ok", 0x201, [(0x220, 6)], [0x5555, 0x201])),
    ("step_end keeps call entries", dict(op="step_end", pc=0x300, stack=(0x5555, 0x2FF), loops=((0x300, 1),)),
     ("ok", 0x301, [], [0x5555])),
    ("step_end at 0xffffff exits to 2^24", dict(op="step_end", pc=0xFFFFFF, stack=(0xFFFFFF,),
                                                loops=((0xFFFFFF, 1),)), ("ok", 0x1000000, [], [])),
    ("step_end depth 6 -> 5", dict(op="step_end", pc=0x131, loops=NEST6["loops"][:5] + ((0x131, 1),),
                                   stack=NEST6["stack"]),
     ("ok", 0x132, list(NEST5["loops"]), list(NEST5["stack"]))),
]


def fixed_op_rows():
    rows = []
    for idx, (note, kw, expect) in enumerate(FIXED_OPS):
        row = op_row(make_ins(**kw))
        got = (row["status"], None if row["next"] is None else int(row["next"]["pc"], 16),
               None if row["loops_out"] is None else
               [(int(x["end"], 16), int(x["remaining"], 16)) for x in row["loops_out"]],
               None if row["stack_out"] is None else [int(a, 16) for a in row["stack_out"]])
        if got != expect:
            raise AssertionError(f"fixed op row {idx} ({note}): expected {expect}, got {got}")
        rows.append(row)
    return rows


OP_TABLE = ("do_lce", "do_lce_r", "step_end", "do_lce", "do_lce_r")


def draw_remaining(rng):
    c = rng.below(8)
    return 1 if c <= 1 else 2 if c == 2 else 0xFFFF if c == 3 else rng.between(1, 0xFFFF)


def draw_nest(rng, depth, near_top=False):
    """A reachable loop nesting: list of (b, e), outermost first, with
    b_k = P_k + 1, b_(k-1) <= P_k, e_k <= e_(k-1) - 3, b_k <= e_k."""
    if depth == 0:
        return []
    c = rng.below(8)
    span = 0 if c == 0 else rng.between(1, 3) if c == 1 else rng.between(4, 40)
    gaps = []
    for _ in range(depth - 1):
        a, d = rng.below(4), rng.below(4)
        gaps.append((a, d))
        span += 4 + a + d
    if near_top:
        e0 = ADDR - 1 - rng.below(3)
        b0 = e0 - span
    else:
        b0 = rng.between(1, ADDR - 1 - span)
    nest = [(b0, b0 + span)]
    for a, d in reversed(gaps):
        b, e = nest[-1]
        nest.append((b + a + 1, e - 3 - d))
    return nest


def draw_state(rng, depth, total=None):
    """-> (stack, loops, nest) with `depth` loops and `total` PC stack entries."""
    if total is None:
        c = rng.below(16)
        total = 27 if c <= 1 else 28 if c == 2 else depth + rng.below(4)
    total = max(total, depth)
    nest = draw_nest(rng, depth, rng.below(16) == 0)
    calls = [rng.below(ADDR) for _ in range(total - depth)]
    loops = [(e, draw_remaining(rng)) for _, e in nest]
    return calls + [b for b, _ in nest], loops, nest


def draw_depth(rng):
    c = rng.below(16)
    return 0 if c <= 4 else rng.between(1, 4) if c <= 11 else 5 if c <= 13 else 6


def draw_end(rng, nest):
    """-> (pc, imm) for a DO, by bucket."""
    c = rng.below(16)
    if nest:
        b, e = nest[-1]
        if c <= 7 and e - b >= 4:                     # in domain inside the innermost body
            p = rng.between(b, e - 4)
            return p, rng.between(p + 1, e - 3) - p
        if c in (8, 9) and e - b >= 4:                # e = e_in - 3 (limit), e = e_in - 2 (one past)
            p = rng.between(b, e - 4)
            return p, e - (3 if c == 8 else 2) - p
        if c == 10:                                   # P = b_in (limit)
            return b, rng.between(1, max(1, e - 3 - b))
        if c == 11:                                   # P = b_in - 1 (one past)
            return b - 1, rng.between(1, max(1, e - 3 - b))
        if c == 12:                                   # P = e_in - 3 (one past the P limit)
            return e - 3, rng.between(1, 3)
        if c == 13:                                   # same end
            p = rng.between(b, e - 1) if e > b else b
            return p, e - p if e > p else 1
        p = rng.between(max(0, b - 8), min(ADDR - 1, e + 8))
        return p, (rng.between(-8, 40)) % ADDR
    if c <= 8:
        p = rng.between(0, ADDR - 0x101)
        return p, rng.between(1, 0x100) if rng.below(4) else rng.between(1, (1 << 23) - 1)
    if c == 9:
        return rng.below(ADDR), 0
    if c == 10:
        return rng.below(ADDR), (-rng.between(1, 1 << 23)) % ADDR
    if c in (11, 12):                                 # e = 2^24 - 1 or 2^24
        rel = rng.between(1, 1 << 12) if rng.below(2) else rng.between(1, (1 << 23) - 1)
        e = ADDR - 1 if c == 11 else ADDR
        return e - rel, rel
    if c == 13:
        imm = (0x7FFFFF, 0x800000)[rng.below(2)]
        return rng.between(0x7FFF00, 0x800100), imm
    p = rng.below(40) if rng.below(2) else ADDR - 1 - rng.below(40)
    return p, rng.between(1, 64)


def draw_count(rng):
    c = rng.below(16)
    if c == 0:
        return 0
    if c <= 2:
        return 1
    if c == 3:
        return 0xFFFF
    if c <= 7:
        return rng.between(2, 16)
    return rng.between(1, 0xFFFF)


def draw_reg_count(rng):
    c = rng.below(16)
    if c in (0, 1, 2, 3):
        return (0, 1, 0xFFFF, 0x10000)[c]
    if c == 4:
        return (0xFFFFFFFF, 0x80000000)[rng.below(2)]
    if c == 5:
        return rng.between(0x10001, 0xFFFFFFFF)
    if c <= 9:
        return rng.between(1, 16)
    return rng.between(1, 0xFFFF)


def draw_op_row(rng, op):
    depth = draw_depth(rng)
    if op == "step_end":
        stack, loops, nest = draw_state(rng, max(1, depth))
        r = rng.below(8)
        rem = 1 if r <= 3 else 2 if r == 4 else 0xFFFF if r == 5 else rng.between(3, 0xFFFF)
        loops[-1] = (loops[-1][0], rem)
        return make_ins(op, pc=loops[-1][0], stack=stack, loops=loops)
    stack, loops, nest = draw_state(rng, depth)
    pc, imm = draw_end(rng, nest)
    pc = min(max(pc, 0), ADDR - 1)
    imm %= ADDR
    if rng.below(64) == 0:
        imm += ADDR * rng.between(1, 255)             # field check: imm >= 2^24
    count, rx, vals = 0, 0, {}
    if op == "do_lce":
        count = draw_count(rng)
        if rng.below(64) == 0:
            count = rng.between(0x10000, 0xFFFFFFFF)  # field check: DATA >= 2^16
    else:
        rx = rng.below(16)
        if rng.below(64) == 0:
            rx = rng.between(16, 31)                  # bad_register
        else:
            vals = {rx: draw_reg_count(rng)}
    s = rng.below(32)
    slots = 1 if s == 0 else 2 if s == 1 else 0
    return make_ins(op, imm, count, rx, vals, pc, stack, loops, slots)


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
        r = v7.run_kernel(name, {k: v3.parse_hex(v) for k, v in inputs.items()})
        row.update(out={k: v3.fmt_hex(v) for k, v in r["out"].items()},
                   state={k: v3.fmt_hex(v) for k, v in r["state"].items()},
                   steps=r["steps"], max_depth=r["max_depth"], max_loops=r["max_loops"],
                   status_out_00000=v3.fmt_status(r["st0"]), status_out_7ffff=v3.fmt_status(r["st1"]))
    except v3.Rejected as e:
        row.update({k: None for k in KOUT}, error=e.error)
    return row


# (kernel, inputs, expect out or "reject:<error>", steps, max_depth, max_loops, statuses or None, note)
# Hand-derived from the V7-KERNELS.md dataflow; max_depth counts the PC stack entries the DOs push.
FIXED_KERNELS = [
    ("pow_loop", {"x": "3f800000", "g": "40000000", "n": "00000003"}, {"out": "41000000"}, 11, 1, 1,
     ("00000", "7f87f"), "1 * 2^3"),
    ("pow_loop", {"x": "3fc00000", "g": "40000000", "n": "00000001"}, {"out": "40400000"}, 9, 1, 1,
     ("00000", "7f87f"), "n = 1: 1.5 * 2"),
    ("pow_loop", {"x": "c0400000", "g": "3f000000", "n": "00000008"}, {"out": "bc400000"}, 16, 1, 1,
     ("00080", "7f8ff"), "n = 8: -3 * 2^-8, mn"),
    ("pow_loop", {"x": "3f800000", "g": "40000000", "n": "00000000"}, "reject:unsupported_state",
     None, None, None, None, "n = 0 (2^32 passes)"),
    ("pow_loop", {"x": "3f800000", "g": "40000000", "n": "00010000"}, "reject:unsupported_state",
     None, None, None, None, "n = 2^16"),
    ("pow_loop", {"x": "3f800000", "g": "40000000", "n": "ffffffff"}, "reject:unsupported_state",
     None, None, None, None, "n = -1"),
    ("pow_loop", {"x": "bf800000", "g": "00000000", "n": "00000001"}, "reject:unsupported_number",
     None, None, None, None, "-1 * +0"),
    ("two_step", {"x": "3f800000", "a": "40000000", "b": "3f800000"}, {"out": "41700000"}, 14, 1, 1,
     ("00040", "7f840"), "1 -> 3 -> 7 -> 15"),
    ("two_step", {"x": "3f800000", "a": "bf800000", "b": "3f800000"}, "reject:unsupported_number",
     None, None, None, None, "1 * -1 + 1 = 0"),
    ("nest_acc", {"x": "3f800000", "g": "40000000", "c": "3f800000", "m": "00000001"}, {"out": "41300000"},
     20, 2, 2, None, "m = 1: acc 1 + 3 + 7 = 11"),
    ("nest_acc", {"x": "3f800000", "g": "40000000", "c": "3f800000", "m": "00000003"}, {"out": "42a60000"},
     24, 2, 2, None, "m = 3: acc 1 + 9 + 73 = 83"),
    ("nest_acc", {"x": "3f800000", "g": "40000000", "c": "3f800000", "m": "00000006"}, {"out": "45841800"},
     30, 2, 2, None, "m = 6: acc 1 + 65 + 4161 = 4227"),
    ("nest_acc", {"x": "3f800000", "g": "40000000", "c": "3f800000", "m": "00000000"},
     "reject:unsupported_state", None, None, None, None, "m = 0 at the inner DO"),
    ("nest_acc", {"x": "7fc00000", "g": "40000000", "c": "3f800000", "m": "00000000"},
     "reject:unsupported_number", None, None, None, None, "NaN x: the PASS comes before the inner DO"),
    ("mf_loop", {"a": "3f800000", "s": "3f800000", "k": "3f800000", "d": "41000000"},
     {"a_out": "3f800000", "s_out": "41d80000"}, 22, 1, 1, None, "s = 1 + 8 + 7 + 6 + 5 = 27"),
    ("mf_loop", {"a": "3f800000", "s": "3f000000", "k": "40000000", "d": "41800000"},
     {"a_out": "41800000", "s_out": "42520000"}, 22, 1, 1, None, "a = 2^4, s = 0.5 + 16 + 14 + 12 + 10"),
    ("mf_loop", {"a": "3f800000", "s": "3f800000", "k": "3f800000", "d": "40000000"},
     "reject:unsupported_number", None, None, None, None, "d = 2 - 1 - 1 = 0 in pass 2"),
]


def fixed_kernel_rows():
    rows = []
    for idx, (name, inputs, expect, steps, depth, nloops, sts, note) in enumerate(FIXED_KERNELS):
        row = kernel_row(name, inputs)
        got = ("reject:" + row["error"]) if row["out"] is None else row["out"]
        if (got, row["steps"], row["max_depth"], row["max_loops"]) != (expect, steps, depth, nloops):
            raise AssertionError(f"fixed kernel row {idx} ({note}): {(expect, steps, depth, nloops)} != "
                                 f"{(got, row['steps'], row['max_depth'], row['max_loops'])}")
        if sts is not None and (row["status_out_00000"], row["status_out_7ffff"]) != sts:
            raise AssertionError(f"fixed kernel row {idx} ({note}) status: {sts} != "
                                 f"{(row['status_out_00000'], row['status_out_7ffff'])}")
        rows.append(row)
    return rows


draw_signal, nonzero_signal, big = g4.draw_signal, g4.nonzero_signal, g4.big
INVALID = g4.INVALID
f32_bits = g3.f32_bits
BAD_COUNTS = (0, 0x10000, 0xFFFFFFFF, 0x80000000)


def bad_count(rng):
    return BAD_COUNTS[rng.below(4)] if rng.below(4) else rng.between(0x10001, 0xFFFFFFFF)


def draw_gain(rng):
    return f32_bits(1 if rng.below(4) == 0 else 0, rng.between(-1, 1), rng.below(1 << 23))


def draw_pow_loop(rng):
    n = rng.between(1, 8)
    d = {"x": draw_signal(rng), "g": draw_gain(rng), "n": n}
    c = rng.below(16)
    if c in (8, 9):                           # 2^k gain toward overflow / tiny within or after n
        k = rng.between(8, 40)
        up = rng.below(2) == 0
        d["g"] = f32_bits(0, k if up else -k, 0)
        j = rng.between(1, n)
        ex = (127 - k * j + rng.between(1 - k, k)) if up else (-126 + k * j + rng.between(-k, k - 1))
        d["x"] = f32_bits(rng.below(2), max(-126, min(127, ex)), rng.below(1 << 23))
    elif c == 10:
        d["x"] = 0                            # +0 products (g > 0) or -0 rejected (g < 0)
    elif c == 11:
        d[("x", "g")[rng.below(2)]] = INVALID[rng.below(len(INVALID))]
    elif c in (12, 13):
        d["n"] = bad_count(rng)
    elif c == 14:
        d["x"], d["g"] = g3.tie_mul(rng, rng.between(-20, 3), rng.between(-3, 0), rng.below(2), rng.below(2))
    return d


def draw_two_step(rng):
    d = {"x": draw_signal(rng), "a": draw_gain(rng), "b": draw_signal(rng)}
    c = rng.below(16)
    if c == 8:                                # y1 = 0: a = +-1, b = -(x * a)
        d["x"] = nonzero_signal(rng)
        d["a"] = (0x3F800000, 0xBF800000)[rng.below(2)]
        d["b"] = d["x"] ^ (SIGN if d["a"] == 0x3F800000 else 0)
    elif c == 9:                              # b = +0
        d["b"] = 0
    elif c == 10:                             # overflow in a later pass
        d["a"] = f32_bits(0, rng.between(30, 60), rng.below(1 << 23))
        d["x"] = big(rng, 0, 40, rng.below(2))
    elif c == 11:
        d[("x", "a", "b")[rng.below(3)]] = INVALID[rng.below(len(INVALID))]
    elif c == 12:                             # x = +0: first product +0 or -0
        d["x"] = 0
    elif c == 13:                             # exact small values
        d["x"], d["a"], d["b"] = (f32_bits(rng.below(2), rng.between(-2, 2), 0) for _ in range(3))
    return d


def draw_nest_acc(rng):
    m = rng.between(1, 6)
    d = {"x": draw_signal(rng), "g": draw_gain(rng), "c": draw_signal(rng), "m": m}
    c = rng.below(16)
    if c in (8, 9):                           # gain 2^k, 2m products in total
        k = rng.between(4, 30)
        up = rng.below(2) == 0
        d["g"] = f32_bits(0, k if up else -k, 0)
        d["x"] = f32_bits(rng.below(2), rng.between(-20, 20), rng.below(1 << 23))
    elif c == 10:                             # y + c = 0 after the first inner loop (g = +-1)
        d["g"] = (0x3F800000, 0xBF800000)[rng.below(2)]
        d["x"] = nonzero_signal(rng)
        y = d["x"] ^ (SIGN if d["g"] == 0xBF800000 and m % 2 else 0)
        d["c"] = y ^ SIGN
    elif c == 11:
        d[("x", "g", "c")[rng.below(3)]] = INVALID[rng.below(len(INVALID))]
    elif c in (12, 13):
        d["m"] = bad_count(rng)
        if rng.below(4) == 0:
            d["x"] = INVALID[rng.below(len(INVALID))]
    elif c == 14:                             # exact small values
        d["x"], d["g"], d["c"] = (f32_bits(rng.below(2), rng.between(-1, 1), 0) for _ in range(3))
    return d


def draw_mf_loop(rng):
    d = {"a": draw_signal(rng), "s": draw_signal(rng), "k": draw_gain(rng), "d": draw_signal(rng)}
    c = rng.below(16)
    if c in (8, 9):                           # d = j * k: d reaches 0 in pass j (j <= 4) or later
        j = rng.between(1, 6)
        d["k"] = f32_bits(rng.below(2), rng.between(-3, 2), 0)
        d["d"] = v3.mul_f32(d["k"], f32_bits(0, 0, 0) if j == 1 else
                            {2: 0x40000000, 3: 0x40400000, 4: 0x40800000, 5: 0x40A00000,
                             6: 0x40C00000}[j], 0)[0]
    elif c == 10:                             # s + d = 0 in pass 1
        d["s"] = nonzero_signal(rng)
        d["d"] = d["s"] ^ SIGN
    elif c == 11:
        d[("a", "s", "k", "d")[rng.below(4)]] = INVALID[rng.below(len(INVALID))]
    elif c == 12:                             # a growing toward overflow
        d["k"] = f32_bits(0, rng.between(20, 40), 0)
        d["a"] = big(rng, 0, 60, rng.below(2))
    elif c == 13:                             # exact small values
        d = {k: f32_bits(rng.below(2), rng.between(-2, 3), 0) for k in ("a", "s", "k", "d")}
    elif c == 14:
        d["a"] = 0                            # +0 products
    return d


DRAW = {"pow_loop": draw_pow_loop, "two_step": draw_two_step, "nest_acc": draw_nest_acc,
        "mf_loop": draw_mf_loop}


def gen_kernels(seed, count):
    rows = fixed_kernel_rows()
    seen = {(r["kernel"], tuple(r["inputs"].values())) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR)
    out = []
    while len(out) < count:
        name = KERNEL_NAMES[len(out) % len(KERNEL_NAMES)]      # round robin
        d = DRAW[name](rng)
        inputs = {k: v3.fmt_hex(d[k]) for k in v7.KERNELS[name][0]}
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
