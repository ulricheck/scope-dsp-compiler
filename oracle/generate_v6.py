#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.6 (DOMAIN_V6.md, V6-KERNELS.md).

Usage:
  python3 oracle/generate_v6.py --seed 21065 --count 1024 --mode ops     > ops.json
  python3 oracle/generate_v6.py --seed 21065 --count 1024 --mode kernels > kernels.json

mode ops:     lab.v6ops.v1, one row per branch op (rts, jump_pc6, call_pc6,
              call, call_pc) on an explicit machine state:
              {op, cond, delayed, else, cop, imm, regs, in, status_in,
               stack_in, slots_in, target_in, pc,
               status, taken, computed, result, written, status_out,
               stack_out, next}.
mode kernels: lab.v6kernels.v1 (= lab.v5kernels.v1 plus max_depth), the 4
              V6 kernels.
Key meanings, fixed rows and the drawing: oracle/ORACLE.md (contract v0.6).
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import v3_exact as v3  # noqa: E402
import v6_exact as v6  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)
import generate_v2 as g2  # noqa: E402  (v0.2 SSFR draw, unchanged)
import generate_v3 as g3  # noqa: E402  (v0.3.1 operand drawers, unchanged)
import generate_v4 as g4  # noqa: E402  (v0.4 drawers, unchanged)

MODES = {"ops": ("lab.v6ops.v1", "v6-ops"), "kernels": ("lab.v6kernels.v1", "v6-kernels")}
KERNEL_NAMES = tuple(v6.KERNELS)
ADDR = v6.ADDR
SIGN = 0x80000000
# Seed tweak so the v6 streams are not the v3-v5 streams with the same seed.
SEED_XOR = 0x5636_0000_0000_0000
ROW_IN = ("op", "cond", "delayed", "else", "cop", "imm", "regs", "in", "status_in", "stack_in",
          "slots_in", "target_in", "pc")
ROW_OUT = ("status", "taken", "computed", "result", "written", "status_out", "stack_out", "next")


def h6(a):
    return f"{a:06x}"


def h8(a):
    return f"{a:08x}"


# ------------------------------------------------------------------ op rows

def make_ins(op, cond="always", delayed=0, els=0, cop="nop", imm=0, regs=None, vals=None,
             status=0, stack=(), slots=0, target=0, pc=0x100):
    """Input part of a row (keys ROW_IN, formatted)."""
    regs = dict(regs or {})
    vals = dict(vals or {})
    return {"op": op, "cond": cond, "delayed": delayed, "else": els, "cop": cop, "imm": h8(imm),
            "regs": regs, "in": {f"R{k}": h8(v) for k, v in vals.items()}, "status_in": v3.fmt_status(status),
            "stack_in": [h6(a) for a in stack], "slots_in": slots, "target_in": h8(target), "pc": h8(pc)}


def op_row(inp):
    ins = {"op": inp["op"], "cond": inp["cond"], "delayed": bool(inp["delayed"]), "else": bool(inp["else"]),
           "cop": inp["cop"], "imm": int(inp["imm"], 16), "regs": inp["regs"]}
    m = {"pc": int(inp["pc"], 16), "status": v3.parse_status(inp["status_in"]),
         "stack": [int(a, 16) for a in inp["stack_in"]], "slots": inp["slots_in"],
         "target": int(inp["target_in"], 16), "r": {int(k[1:]): int(v, 16) for k, v in inp["in"].items()}}
    row = dict(inp)
    try:
        o = v6.execute(ins, m)
    except v3.Rejected as e:
        row.update({"status": e.error}, **{k: None for k in ROW_OUT[1:]})
        return row
    hx = (lambda d: None if d is None else {k: h8(v) for k, v in d.items()})
    n = o["next"]
    row.update(status="ok", taken=o["taken"], computed=o["computed"], result=hx(o["result"]),
               written=hx(o["written"]), status_out=v3.fmt_status(o["status"]),
               stack_out=[h6(a) for a in o["stack"]],
               next={"pc": h8(n["pc"]), "slots": n["slots"],
                     "target": None if n["target"] is None else h8(n["target"])})
    return row


ONE, TWO, THREE = 0x3F800000, 0x40000000, 0x40400000
AZ, AN, AF, AV = v3.B["az"], v3.B["an"], v3.B["af"], v3.B["av"]
ADD123 = {"cop": "add_f32", "regs": {"rn": 1, "rx": 2, "ry": 3}, "vals": {2: ONE, 3: TWO}}
ADDZERO = {"cop": "add_f32", "regs": {"rn": 1, "rx": 2, "ry": 3}, "vals": {2: ONE, 3: ONE | SIGN}}
PASS01 = {"cop": "pass_f32", "regs": {"rn": 0, "rx": 1}, "vals": {1: THREE}}
BADPASS = {"cop": "pass_f32", "regs": {"rn": 0, "rx": 1}, "vals": {1: 0x7FC00000}}
COMPEQ = {"cop": "comp_f32", "regs": {"rx": 4, "ry": 5}, "vals": {4: TWO, 5: TWO}}
S27 = tuple(0x1000 + 0x10 * k for k in range(27))
S28 = S27 + (0x2000,)

# (note, make_ins kwargs, expect (status, taken, computed, next pc, next slots, stack_out)).
# Hand-derived from DOMAIN_V6 section 3; asserted when the rows are built.
FIXED_OPS = [
    ("call nondelayed pushes P + 1",
     dict(op="call", imm=0x200, pc=0x100), ("ok", True, False, 0x200, 0, [0x101])),
    ("call delayed pushes P + 3, arms the slots",
     dict(op="call", delayed=1, imm=0x200, pc=0x100), ("ok", True, False, 0x101, 2, [0x103])),
    ("call at depth 27 fills entry 28",
     dict(op="call", imm=0x300, stack=S27, pc=0x400), ("ok", True, False, 0x300, 0, list(S27) + [0x401])),
    ("call at depth 28", dict(op="call", imm=0x300, stack=S28, pc=0x400), ("unsupported_state",) + (None,) * 5),
    ("not-taken call at depth 28 checks no stack",
     dict(op="call_pc", cond="eq", imm=0x000004, stack=S28, pc=0x400), ("ok", False, False, 0x401, 0, list(S28))),
    ("return address 0xffffff", dict(op="call", imm=0, pc=0xFFFFFE), ("ok", True, False, 0, 0, [0xFFFFFF])),
    ("return address 2^24", dict(op="call", imm=0, pc=0xFFFFFF), ("unsupported_state",) + (None,) * 5),
    ("delayed return address 0xffffff",
     dict(op="call", delayed=1, imm=5, pc=0xFFFFFC), ("ok", True, False, 0xFFFFFD, 2, [0xFFFFFF])),
    ("delayed return address 2^24",
     dict(op="call", delayed=1, imm=5, pc=0xFFFFFD), ("unsupported_state",) + (None,) * 5),
    ("call_pc target 0", dict(op="call_pc", imm=0xFFFFF0, pc=0x10), ("ok", True, False, 0, 0, [0x11])),
    ("call_pc target -1", dict(op="call_pc", imm=0xFFFFEF, pc=0x10), ("unsupported_state",) + (None,) * 5),
    ("call_pc +2^23 - 1", dict(op="call_pc", imm=0x7FFFFF, pc=0x800000), ("ok", True, False, 0xFFFFFF, 0, [0x800001])),
    ("rts on an empty stack", dict(op="rts"), ("unsupported_state",) + (None,) * 5),
    ("not-taken rts on an empty stack", dict(op="rts", cond="ne", status=AZ), ("ok", False, False, 0x101, 0, [])),
    ("rts pops the top (last) entry",
     dict(op="rts", stack=(0x123, 0x456)), ("ok", True, False, 0x456, 0, [0x123])),
    ("delayed rts pops at once, target in the slots",
     dict(op="rts", delayed=1, stack=(0x123, 0x456)), ("ok", True, False, 0x101, 2, [0x123])),
    ("jump_pc6 -1", dict(op="jump_pc6", imm=0x3F, pc=0x100), ("ok", True, False, 0xFF, 0, [])),
    ("jump_pc6 -32 to -1", dict(op="jump_pc6", imm=0x20, pc=0x1F), ("unsupported_state",) + (None,) * 5),
    ("jump_pc6 -32 to 0", dict(op="jump_pc6", imm=0x20, pc=0x20), ("ok", True, False, 0, 0, [])),
    ("jump_pc6 +31 to 0xffffff", dict(op="jump_pc6", imm=0x1F, pc=0xFFFFE0), ("ok", True, False, 0xFFFFFF, 0, [])),
    ("jump_pc6 +31 to 2^24", dict(op="jump_pc6", imm=0x1F, pc=0xFFFFE1), ("unsupported_state",) + (None,) * 5),
    ("call_pc6 delayed, parallel 1 + 2",
     dict(op="call_pc6", delayed=1, imm=4, pc=0x200, **ADD123), ("ok", True, True, 0x201, 2, [0x203])),
    ("parallel compute out of domain rejects the call",
     dict(op="call_pc6", imm=4, pc=0x200, **ADDZERO), ("unsupported_number",) + (None,) * 5),
    ("parallel compute in domain, target out of range",
     dict(op="jump_pc6", imm=0x30, pc=0x8, **ADD123), ("unsupported_state",) + (None,) * 5),
    ("ELSE runs when the condition is false",
     dict(op="rts", cond="eq", els=1, stack=(0x777,), **PASS01), ("ok", False, True, 0x101, 0, [0x777])),
    ("ELSE skipped (and unchecked) when the condition is true",
     dict(op="rts", cond="eq", els=1, status=AZ, stack=(0x777,), **BADPASS), ("ok", True, False, 0x777, 0, [])),
    ("ELSE compute sets az, the branch reads the old az",
     dict(op="jump_pc6", cond="eq", els=1, imm=2, **COMPEQ), ("ok", False, True, 0x101, 0, [])),
    ("ELSE compute clears az; NE was false before",
     dict(op="call_pc6", cond="ne", els=1, imm=2, status=AZ | AF, **ADD123), ("ok", False, True, 0x101, 0, [])),
    ("ELSE false at depth 28: the compute runs, no push",
     dict(op="call_pc6", cond="gt", els=1, imm=2, status=AN | AF, stack=S28, **ADD123),
     ("ok", False, True, 0x101, 0, list(S28))),
    ("ELSE true at depth 28", dict(op="call_pc6", cond="gt", els=1, imm=2, status=AF, stack=S28, **ADD123),
     ("unsupported_state",) + (None,) * 5),
    ("branch in a delay slot", dict(op="call", imm=0x200, slots=2, target=0x300), ("bad_sequence",) + (None,) * 5),
    ("branch in the second delay slot, false condition",
     dict(op="rts", cond="eq", slots=1, target=0x300, stack=(1,)), ("bad_sequence",) + (None,) * 5),
    ("lt with az and an", dict(op="jump_pc6", cond="lt", imm=1, status=AZ | AN | AF), ("unsupported_state",) + (None,) * 5),
    ("ge with fixed-point overflow", dict(op="rts", cond="ge", status=AV, stack=(5,)), ("unsupported_state",) + (None,) * 5),
]


def fixed_op_rows():
    rows = []
    for idx, (note, kw, expect) in enumerate(FIXED_OPS):
        row = op_row(make_ins(**kw))
        n = row["next"]
        got = (row["status"], row["taken"], row["computed"], None if n is None else int(n["pc"], 16),
               None if n is None else n["slots"],
               None if row["stack_out"] is None else [int(a, 16) for a in row["stack_out"]])
        if got != expect:
            raise AssertionError(f"fixed op row {idx} ({note}): expected {expect}, got {got}")
        rows.append(row)
    return rows


OP_TABLE = ("rts", "jump_pc6", "call_pc6", "rts", "jump_pc6", "call_pc6", "call", "call_pc")
# az, an, af, av combinations; the first 9 give a defined LT..GT, the rest unsupported_state.
FLAG_SETS = [(z, n, f, v) for z, n in ((0, 0), (1, 0), (0, 1)) for f, v in ((1, 0), (1, 1), (0, 0))]
BAD_FLAGS = [(1, 1, 1, 0), (1, 1, 0, 0), (0, 0, 0, 1), (1, 0, 0, 1), (1, 1, 0, 1)]


def draw_status(rng):
    st = rng.below(1 << 19)
    fs = BAD_FLAGS[rng.below(len(BAD_FLAGS))] if rng.below(12) == 0 else FLAG_SETS[rng.below(len(FLAG_SETS))]
    for bit, on in zip((AZ, AN, AF, AV), fs):
        st = (st | bit) if on else (st & ~bit)
    return st


def draw_regs(rng, cop):
    def other(*used):
        while True:
            r = rng.below(16)
            if r not in used:
                return r
    if cop in ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub"):
        rx, ry, rxa, rya = rng.below(4), 4 + rng.below(4), 8 + rng.below(4), 12 + rng.below(4)
        ra = rng.below(16)
        if cop == "mf_mul_addsub":
            rs = other(ra)
            k = rng.below(4)
            rn = ra if k == 0 else rs if k == 1 else other(ra, rs)
            return {"rn": rn, "rx": rx, "ry": ry, "ra": ra, "rs": rs, "rxa": rxa, "rya": rya}
        rn = ra if rng.below(3) == 0 else other(ra)
        return {"rn": rn, "rx": rx, "ry": ry, "ra": ra, "rxa": rxa, "rya": rya}
    if cop == "addsub_f32":
        ra = rng.below(16)
        rs = other(ra)
        rxa = rng.below(16)
        return {"ra": ra, "rs": rs, "rxa": rxa, "rya": other(rxa)}
    rx = rng.below(16)
    if cop == "pass_f32":
        return {"rn": rng.below(16), "rx": rx}
    ry = other(rx)
    if cop == "comp_f32":
        return {"rx": rx, "ry": ry}
    return {"rn": rng.below(16), "rx": rx, "ry": ry}


def draw_vals(rng, cop, regs):
    if cop in v6.v5.OPS:
        _, xm, ym, xa, ya, _ = g4.draw_op(rng, cop)
        v = {"rx": xm, "ry": ym, "rxa": xa, "rya": ya}
        return {regs[f]: int(v[f], 16) for f in v6.SOURCES if f in regs}
    if cop == "mul_f32":
        x, y = g3.draw_mul(rng)
    elif cop in ("add_f32", "sub_f32"):
        x, y = g3.draw_addsub(rng, cop)
    elif cop == "pass_f32":
        x, y = g3.draw_f32(rng), None
    elif cop == "comp_f32":
        x, y = g3.draw_comp(rng)
    elif cop == "add_i32":
        x, y = g3.draw_i32(rng)
    else:
        xs, ys = g2.draw_row(rng, False)
        x, y = xs & 0xFFFFFFFF, ys & 0xFFFFFFFF
    out = {regs["rx"]: x}
    if y is not None:
        out[regs["ry"]] = y
    return out


def draw_depth(rng):
    c = rng.below(16)
    if c <= 2:
        return 0
    if c <= 4:
        return 27
    if c <= 6:
        return 28
    if c == 7:
        return 26
    if c <= 12:
        return rng.between(1, 4)
    return rng.between(5, 25)


def draw_target_pc(rng, op):
    """-> (imm, pc, stack top or None). Buckets: ordinary, pc near 0, pc
    near 2^24, exact target / return-address edges."""
    c = rng.below(8)
    top = None
    if c <= 4:
        pc = rng.between(0x40, ADDR - 0x41)
    elif c == 5:
        pc = rng.below(40)
    elif c == 6:
        pc = ADDR - 1 - rng.below(40)
    if op == "rts":
        if c == 7:
            top = (0, ADDR - 1)[rng.below(2)]
            pc = rng.below(ADDR)
        return 0, pc, top
    if c == 7:
        if op != "jump_pc6" and rng.below(2):         # return-address edge: P + 1 or P + 3 near 2^24
            pc = ADDR - 1 - rng.below(4)
            if op == "call":
                return rng.below(ADDR), pc, None
            if op == "call_pc":
                return (-rng.between(1, 1 << 12)) % ADDR, pc, None
            return 0x20 + rng.below(32), pc, None      # call_pc6, backwards
        t = (-1, 0, ADDR - 1, ADDR)[rng.below(4)]
        if op == "call":
            return (0, ADDR - 1)[rng.below(2)], rng.below(ADDR - 4), None
        while True:
            if op == "call_pc":
                rel = rng.between(-(1 << 23), (1 << 23) - 1)
                imm = rel % ADDR
            else:
                imm = rng.below(64)
                rel = v6.s6(imm)
            pc = t - rel
            if 0 <= pc < ADDR:
                return imm, pc, None
    if op == "call":
        return rng.below(ADDR), pc, None
    if op == "call_pc":
        rel = rng.between(-(1 << 23), (1 << 23) - 1) if rng.below(4) == 0 else rng.between(-64, 64)
        return rel % ADDR, pc, None
    return rng.below(64), pc, None


def draw_op_row(rng, op):
    if op in v6.COMPUTE_BRANCHES:
        k = rng.below(8)
        form = "nop" if k <= 1 else "par" if k <= 4 else "else"
    else:
        form = "nop"
    cond = {"nop": lambda: v6.CONDS[rng.below(7)], "par": lambda: "always",
            "else": lambda: v6.CONDS[1 + rng.below(6)]}[form]()
    status = draw_status(rng)
    delayed = rng.below(2)
    cop, regs, vals = "nop", {}, {}
    if form != "nop":
        cop = v6.COPS[rng.below(len(v6.COPS))]
        regs = draw_regs(rng, cop)
        vals = draw_vals(rng, cop, regs)
    depth = draw_depth(rng)
    stack = [rng.below(ADDR) for _ in range(depth)]
    imm, pc, top = draw_target_pc(rng, op)
    if top is not None and stack:
        stack[-1] = top
    s = rng.below(32)
    slots, target = (1 if s == 0 else 2 if s == 1 else 0), 0
    if slots:
        target = rng.below(ADDR)
    return make_ins(op, cond, delayed, 1 if form == "else" else 0, cop, imm, regs, vals, status, stack,
                    slots, target, pc)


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

def kernel_row(name, inputs):
    row = {"kernel": name, "inputs": dict(inputs)}
    try:
        r = v6.run_kernel(name, {k: v3.parse_hex(v) for k, v in inputs.items()})
        row.update(out={k: v3.fmt_hex(v) for k, v in r["out"].items()},
                   state={k: v3.fmt_hex(v) for k, v in r["state"].items()},
                   steps=r["steps"], max_depth=r["max_depth"],
                   status_out_00000=v3.fmt_status(r["st0"]), status_out_7ffff=v3.fmt_status(r["st1"]))
    except v3.Rejected as e:
        row.update(out=None, state=None, steps=None, max_depth=None, status_out_00000=None,
                   status_out_7ffff=None, error=e.error)
    return row


# (kernel, inputs, expect out or "reject:<class>", steps, max_depth, (st 00000, st 7ffff), note)
# Hand-derived from the V6-KERNELS.md dataflow; az 1, an 4, af 40, mn 80.
FIXED_KERNELS = [
    ("call_gain", {"x": "40000000", "g": "3f000000"}, {"out": "3f800000"}, 9, 1, ("00000", "7f87f"), "2 * 0.5"),
    ("call_gain", {"x": "c0400000", "g": "40000000"}, {"out": "c0c00000"}, 9, 1, ("00080", "7f8ff"), "-3 * 2: mn"),
    ("call_gain", {"x": "bf800000", "g": "00000000"}, "reject:y:neg_zero", None, None, None, "-1 * +0"),
    ("nest_db", {"x": "40000000", "g": "40000000", "c": "3f800000"}, {"out": "41200000"}, 16, 2,
     ("00040", "7f840"), "t = 4, u = 5 > 1: w = 5, v = 10"),
    ("nest_db", {"x": "3f000000", "g": "3f000000", "c": "40000000"}, {"out": "3f900000"}, 16, 2,
     ("00040", "7f840"), "t = 0.25, u = 2.25 > 2: w = u, v = 1.125"),
    ("nest_db", {"x": "bf800000", "g": "3f800000", "c": "40000000"}, {"out": "40000000"}, 17, 2,
     ("00040", "7f840"), "t = -1, u = 1 < 2: ELSE w = PASS c = 2, v = 2"),
    ("nest_db", {"x": "00000000", "g": "3f000000", "c": "40000000"}, {"out": "3f800000"}, 17, 2,
     ("00040", "7f840"), "t = +0, u = c: COMP az, not GT: ELSE w = c, v = 1"),
    ("nest_db", {"x": "3f800000", "g": "3f800000", "c": "bf800000"}, "reject:u:zero", None, None, None,
     "u = 1 + (-1)"),
    ("loop6", {"x": "3f800000", "g": "40000000", "n": "00000001"}, {"out": "40800000"}, 11, 0,
     ("00040", "7f840"), "1 * 2, ELSE + 2"),
    ("loop6", {"x": "3f800000", "g": "40000000", "n": "00000003"}, {"out": "41200000"}, 17, 0,
     ("00040", "7f840"), "1 * 2^3, ELSE + 2"),
    ("loop6", {"x": "3f800000", "g": "bf800000", "n": "00000002"}, "reject:else:zero", None, None, None,
     "y = 1 * (-1)^2 = 1, ELSE 1 + (-1) = 0"),
    ("loop6", {"x": "c0000000", "g": "3f000000", "n": "00000008"}, {"out": "3efc0000"}, 32, 0,
     ("000c0", "7f8c0"), "n = 8: -2 * 2^-8 = -2^-7, ELSE + 0.5 = 0.4921875; mn from the last product"),
    ("cond_call", {"x": "40400000", "lim": "40000000"}, {"out": "40000000"}, 14, 1, ("00040", "7ffc0"),
     "3 > 2: clipped by the Type 9 parallel PASS"),
    ("cond_call", {"x": "3f800000", "lim": "40000000"}, {"out": "3f800000"}, 10, 0, ("00044", "7ffc4"),
     "1 < 2: an, not taken"),
    ("cond_call", {"x": "40000000", "lim": "40000000"}, {"out": "40000000"}, 10, 0, ("00041", "7ffc1"),
     "equal: az, not GT"),
    ("cond_call", {"x": "7fc00000", "lim": "40000000"}, "reject:comp:operand", None, None, None, "NaN x"),
]


def _got(fn):
    try:
        return fn()
    except v3.Rejected as e:
        return "reject:" + e.cls


def fixed_kernel_rows():
    rows = []
    for idx, (name, inputs, expect, steps, depth, sts, note) in enumerate(FIXED_KERNELS):
        bits = {k: v3.parse_hex(v) for k, v in inputs.items()}
        got = _got(lambda: {k: v3.fmt_hex(v) for k, v in v6.run_kernel(name, bits)["out"].items()})
        row = kernel_row(name, inputs)
        if (got, row["steps"], row["max_depth"]) != (expect, steps, depth):
            raise AssertionError(f"fixed kernel row {idx} ({note}): {(expect, steps, depth)} != "
                                 f"{(got, row['steps'], row['max_depth'])}")
        if sts is not None and (row["status_out_00000"], row["status_out_7ffff"]) != sts:
            raise AssertionError(f"fixed kernel row {idx} ({note}) status: {sts} != "
                                 f"{(row['status_out_00000'], row['status_out_7ffff'])}")
        rows.append(row)
    return rows


draw_signal, nonzero_signal, norm, big = g4.draw_signal, g4.nonzero_signal, g4.norm, g4.big
INVALID = g4.INVALID
f32_bits = g3.f32_bits


def draw_call_gain(rng):
    d = {"x": draw_signal(rng), "g": g4.draw_coef(rng, signed=True)}
    c = rng.below(16)
    if c == 12:                               # -x * +0 or +0 * -g
        if rng.below(2):
            d["x"], d["g"] = nonzero_signal(rng) | SIGN, 0
        else:
            d["x"], d["g"] = 0, d["g"] | SIGN
    elif c == 13:                             # overflow / tiny
        k = rng.below(2)
        d["x"], d["g"] = (big(rng, 64, 127), big(rng, 64, 127, rng.below(2))) if k else \
            (big(rng, -126, -64), big(rng, -126, -64, rng.below(2)))
    elif c == 14:
        d[("x", "g")[rng.below(2)]] = INVALID[rng.below(len(INVALID))]
    elif c == 15:
        d["x"], d["g"] = g3.tie_mul(rng, rng.between(-20, 3), rng.between(-3, 0), rng.below(2), rng.below(2))
    return d


def draw_nest_db(rng):
    d = {"x": draw_signal(rng), "g": g4.draw_coef(rng, signed=True), "c": draw_signal(rng)}
    c = rng.below(16)
    if c in (4, 5, 6):                        # u <= c likely: t <= 0 (x and g of opposite sign)
        d["x"] = nonzero_signal(rng) & ~SIGN
        d["g"] |= SIGN
    elif c in (7, 8):                         # u > c likely: t > 0
        d["x"] = nonzero_signal(rng) & ~SIGN
        d["g"] &= ~SIGN
    elif c == 9:                              # u = 0: c = -t (t exact: g a power of two)
        d["g"] = f32_bits(0, -rng.between(1, 4), 0)
        d["x"] = nonzero_signal(rng)
        t = v3.mul_f32(d["x"], d["g"], 0)[0]
        d["c"] = t ^ SIGN
    elif c == 10:                             # c = +0: F3 = +0, pass sets az
        d["c"] = 0
    elif c == 11:                             # t overflows (|g| < 1 is not enforced here)
        d["x"] = big(rng, 100, 127, rng.below(2))
        d["g"] = big(rng, 10, 27)
    elif c == 12:
        d[("x", "g", "c")[rng.below(3)]] = INVALID[rng.below(len(INVALID))]
    elif c == 13:                             # -0 product from +0 x and negative g
        d["x"], d["g"] = 0, d["g"] | SIGN
    elif c == 14:                             # u ties (rounding)
        d["x"], d["g"] = f32_bits(0, 0, rng.below(1 << 23)), 0x3F800000
        d["c"] = g3.tie_partner(rng, d["x"])
    return d


def draw_loop6(rng):
    n = rng.between(1, 8)
    g = f32_bits(1 if rng.below(4) == 0 else 0, rng.between(-1, 1), rng.below(1 << 23))
    d = {"x": draw_signal(rng), "g": g, "n": n}
    c = rng.below(16)
    if c == 8:                                # x = +0: products +0 (g > 0) or -0 rejected (g < 0)
        d["x"] = 0
    elif c in (9, 10):                        # 2^k gain toward overflow / tiny within or after n
        k = rng.between(8, 40)
        up = rng.below(2) == 0
        d["g"] = f32_bits(0, k if up else -k, 0)
        j = rng.between(1, n)
        ex = (127 - k * j + rng.between(1 - k, k)) if up else (-126 + k * j + rng.between(-k, k - 1))
        d["x"] = f32_bits(rng.below(2), max(-126, min(127, ex)), rng.below(1 << 23))
    elif c == 11:                             # ELSE sum zero: y_n = -g with g = +-1, x = -g^(1 - n)
        d["g"] = (0x3F800000, 0xBF800000)[rng.below(2)]
        d["x"] = (d["g"] ^ SIGN) if n % 2 == 0 else 0xBF800000
    elif c == 12:
        d[("x", "g")[rng.below(2)]] = INVALID[rng.below(len(INVALID))]
    return d


def draw_cond_call(rng):
    c = rng.below(16)
    d = {"x": draw_signal(rng), "lim": g4.draw_limit(rng)}
    if c in (2, 3, 4, 5, 6):
        d["x"], d["lim"] = g4.ordered(rng, True)
    elif c in (7, 8):
        d["lim"] = d["x"]
    elif c == 9:
        d["x"], d["lim"] = g4.ordered(rng, False)
    elif c == 10:
        d["lim"] = 0
    elif c == 11:
        d["x"] = 0
    elif c == 12:
        d["x" if rng.below(2) else "lim"] = INVALID[rng.below(len(INVALID))]
    elif c == 13:
        d["lim"] = draw_signal(rng)
    return d


DRAW = {"call_gain": draw_call_gain, "nest_db": draw_nest_db, "loop6": draw_loop6, "cond_call": draw_cond_call}


def gen_kernels(seed, count):
    rows = fixed_kernel_rows()
    seen = {(r["kernel"], tuple(r["inputs"].values())) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR)
    out = []
    while len(out) < count:
        name = KERNEL_NAMES[len(out) % len(KERNEL_NAMES)]      # round robin
        d = DRAW[name](rng)
        inputs = {k: v3.fmt_hex(d[k]) for k in v6.KERNELS[name][0]}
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
