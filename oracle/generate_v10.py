#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.10 (DOMAIN_V10.md, V10-KERNELS.md).

Usage:
  python3 -I -B oracle/generate_v10.py --seed 21065 --count 1024 --mode ops     > ops.json
  python3 -I -B oracle/generate_v10.py --seed 21065 --count 1024 --mode kernels > kernels.json

mode ops:     lab.v10ops.v1, one row per v0.10 shifter instruction (_r and _i forms).
mode kernels: lab.v10kernels.v1, the 3 V10 kernels (shifts, fields, bits) with the
              rejection PC and the final status for both start statuses.
Schema, fixed and sweep rows and the drawing: oracle/V10-SCHEMA.md.
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import v10_exact as v10  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

MODES = {"ops": ("lab.v10ops.v1", "v10-ops"), "kernels": ("lab.v10kernels.v1", "v10-kernels")}
KERNEL_NAMES = tuple(v10.KERNELS)
SIGN, M32, TWO32 = 0x80000000, 0xFFFFFFFF, 1 << 32
ALL = v10.ALL
SEED_XOR = 0x5631_3000_0000_0000                  # "V10": not the v3-v9 streams
ROW_IN = ("op", "cond", "rn", "rx", "ry", "imm", "in", "status_in")
ROW_OUT = ("status", "result", "status_out")
PAT = (0x12345678, 0x80000001, 0xDEADBEEF, 0xFFFFFFFF, 0x7FFFFFFF, 0x00000001, 0x80000000, 0x0F0F00F0,
       0xA5A5A5A5, 0x00010000, 0xC0000003)
PATZ = (0x00000100, 0x40000000, 0x0000FFFF, 0x80000000, 0x00000005)
SH_OOD_R = (32, -32, 128, -128, 0x100, 1 << 31)
SH_OOD_I = (32, -32, -128, 127)
BIT_POS = (0, 1, 3, 30, 31, 32, 33, 127)
BIT_OOD_R = (-1, 128, 0x100, 1 << 31)
BIT_OOD_I = (-1, -128)
SPECS = ((0, 1), (31, 1), (0, 32), (20, 12), (16, 16), (4, 12), (8, 8), (24, 8), (1, 31), (5, 3))
SPEC_OOD = ((0, 0), (5, 0), (1, 32), (31, 2), (63, 63), (0, 33))
SPEC_HIGH = (0x1000 | 0x104, SIGN | 0x104, 0xFFFFF104)


def h8(a):
    return f"{a:08x}"


def spec(bit6, len6):
    return bit6 | len6 << 6


# ------------------------------------------------------------------ op rows

def make_row(op, x=0, y=0, z=0, imm=None, arg=None, cond="always", st=0, rn=2, rx=0, ry=1):
    """Input part of a row. arg: the operand (n, p or (bit6, len6)); for _r it
    becomes y (= R[ry]), for _i the canonical 12-bit imm. imm/y given
    explicitly override."""
    k = v10.kind_of(op)
    if arg is not None:
        val = spec(*arg) if k == "field" else arg & (M32 if op.endswith("_r") else 0xFFF)
        if op.endswith("_r"):
            y = val
        else:
            imm = val
    if op.endswith("_i") and ry == 1:
        ry = 0
    regs = {}

    def put(idx, v):
        if idx <= 15:
            if idx in regs and regs[idx] != v:
                raise ValueError(f"{op}: R{idx} given two values")
            regs[idx] = v
    put(rx, x)
    if op.endswith("_r"):
        put(ry, y)
    if v10.is_or(op) and rn not in regs:
        put(rn, z)                                # Rn = Rx or Ry: z is that value
    rn = 0 if v10.base_of(op) == "btst" and rn == 2 else rn
    return {"op": op, "cond": cond, "rn": rn, "rx": rx, "ry": ry, "imm": h8(0 if imm is None else imm),
            "in": {f"R{i}": h8(v) for i, v in sorted(regs.items())}, "status_in": v10.fmt_status(st)}


def op_row(inp):
    row = {k: inp[k] for k in ROW_IN}
    ins = {k: inp[k] for k in ("op", "cond", "rn", "rx", "ry")}
    ins["imm"] = int(inp["imm"], 16)
    regs = {int(k[1:]): int(v, 16) for k, v in inp["in"].items()}
    try:
        r = v10.execute(ins, regs, int(inp["status_in"], 16))
    except v10.Rejected as e:
        row.update(status=e.error, result=None, status_out=None)
        return row
    row.update(status="ok", result={k: h8(v) for k, v in r["result"].items()},
               status_out=v10.fmt_status(r["status"]))
    return row


NUM, US, BR, UNS = "unsupported_number", "unsupported_state", "bad_register", "unsupported"
AZ, AN, AV, AF = v10.B["az"], v10.B["an"], v10.B["av"], v10.B["af"]


def ok(res, st):
    return ("ok", res, st)


# (inputs, expected (status, result, status_out), note)
FIXED_OPS = [
    (make_row("lshift_r", x=1, arg=1), ok({"R2": "00000002"}, "080000"), "LSHIFT 1 BY 1: sv = 1 (HV-shsv)"),
    (make_row("lshift_r", x=0, arg=1), ok({"R2": "00000000"}, "180000"), "LSHIFT 0 BY 1: sv = sz = 1"),
    (make_row("ashift_r", x=1, arg=1), ok({"R2": "00000002"}, "080000"), "ASHIFT 1 BY 1: sv = 1"),
    (make_row("lshift_r", x=SIGN, arg=-31), ok({"R2": "00000001"}, "000000"), "LSHIFT BY -31 zero fill"),
    (make_row("ashift_r", x=SIGN, arg=-31), ok({"R2": "ffffffff"}, "000000"), "ASHIFT BY -31 sign fill"),
    (make_row("ashift_i", x=SIGN, arg=-1), ok({"R2": "c0000000"}, "000000"), "ASHIFT BY -1"),
    (make_row("lshift_i", x=0xFFFFFFFF, arg=31), ok({"R2": "80000000"}, "080000"), "LSHIFT BY 31"),
    (make_row("rot_r", x=0x80000001, arg=1), ok({"R2": "00000003"}, "000000"), "ROT BY 1: sv = 0"),
    (make_row("rot_r", x=1, arg=-1), ok({"R2": "80000000"}, "000000"), "ROT BY -1"),
    (make_row("rot_i", x=0x12345678, arg=-31), ok({"R2": "2468acf0"}, "000000"), "ROT BY -31 = ROT BY 1"),
    (make_row("rot_r", x=0, arg=5, st=ALL), ok({"R2": "00000000"}, "17ffff"), "ROT 0: sz = 1, sv and ss cleared"),
    (make_row("lshift_r", x=0x12345678, arg=0, st=ALL), ok({"R2": "12345678"}, "07ffff"),
     "BY 0, start 3fffff: only sv/sz/ss change"),
    (make_row("or_lshift_r", x=0, z=5, arg=3), ok({"R2": "00000005"}, "080000"),
     "OR LSHIFT, shifted value 0, Rn != 0: sz from the final value (HV-orsz)"),
    (make_row("or_lshift_r", x=0, z=0, arg=3), ok({"R2": "00000000"}, "180000"), "OR LSHIFT, all 0"),
    (make_row("or_ashift_i", x=SIGN, z=1, arg=-4), ok({"R2": "f8000001"}, "000000"), "OR ASHIFT BY -4"),
    (make_row("or_ashift_r", x=0x00000003, rn=3, rx=3, ry=4, arg=4), ok({"R3": "00000033"}, "080000"),
     "OR ASHIFT with Rn = Rx (z = x)"),
    (make_row("or_lshift_i", x=0x00010000, z=0x00000100, arg=-16), ok({"R2": "00000101"}, "000000"),
     "OR LSHIFT BY -16"),
    (make_row("lshift_r", x=1, arg=32), (NUM, None, None), "count 32"),
    (make_row("lshift_r", x=1, arg=-32), (NUM, None, None), "count -32"),
    (make_row("ashift_r", x=1, arg=0x100), (NUM, None, None), "count 0x100 (data8 reading would give 0)"),
    (make_row("rot_r", x=1, arg=1 << 31), (NUM, None, None), "count 2^31"),
    (make_row("rot_i", x=1, arg=-128), (NUM, None, None), "data8 -128"),
    (make_row("ashift_i", x=1, arg=127), (NUM, None, None), "data8 127"),
    (make_row("bset_r", x=0, arg=31), ok({"R2": "80000000"}, "000000"), "BSET 31"),
    (make_row("bset_r", x=0, arg=32), ok({"R2": "00000000"}, "180000"), "BSET 32: unchanged, sv = 1"),
    (make_row("bclr_i", x=0xFFFFFFFF, arg=0), ok({"R2": "fffffffe"}, "000000"), "BCLR 0"),
    (make_row("btgl_r", x=5, arg=127), ok({"R2": "00000005"}, "080000"), "BTGL 127: unchanged, sv = 1"),
    (make_row("btgl_i", x=5, arg=127), ok({"R2": "00000005"}, "080000"), "BTGL BY 127 (data8)"),
    (make_row("bclr_r", x=1, arg=0, st=ALL), ok({"R2": "00000000"}, "17ffff"), "BCLR to 0: sz = 1"),
    (make_row("btst_r", x=SIGN, arg=31), ok({}, "000000"), "BTST 31 set: sz = 0, no write"),
    (make_row("btst_r", x=SIGN, arg=30), ok({}, "100000"), "BTST 30 clear: sz = 1"),
    (make_row("btst_i", x=0xFFFFFFFF, arg=32), ok({}, "180000"), "BTST 32: sz = sv = 1"),
    (make_row("btst_i", x=0xFFFFFFFF, arg=0, st=ALL), ok({}, "07ffff"), "BTST 0 set, start 3fffff"),
    (make_row("btst_r", x=1, arg=0, rn=16), ok({}, "000000"), "btst_r: rn unused (ignored by execute)"),
    (make_row("bset_r", x=0, arg=-1), (NUM, None, None), "position -1"),
    (make_row("bset_r", x=0, arg=128), (NUM, None, None), "position 128"),
    (make_row("btst_i", x=0, arg=-1), (NUM, None, None), "data8 position -1"),
    (make_row("fext_r", x=0xF0, arg=(4, 4)), ok({"R2": "0000000f"}, "000000"), "FEXT 4:4"),
    (make_row("fext_se_r", x=0xF0, arg=(4, 4)), ok({"R2": "ffffffff"}, "000000"), "FEXT 4:4 (SE), sign 1"),
    (make_row("fext_se_i", x=0x70, arg=(4, 4)), ok({"R2": "00000007"}, "000000"), "FEXT 4:4 (SE), sign 0"),
    (make_row("fext_i", x=0x12345678, arg=(0, 32)), ok({"R2": "12345678"}, "000000"), "FEXT 0:32"),
    (make_row("fext_se_r", x=SIGN, arg=(31, 1)), ok({"R2": "ffffffff"}, "000000"), "FEXT 31:1 (SE)"),
    (make_row("fdep_r", x=0xFF, arg=(28, 4)), ok({"R2": "f0000000"}, "000000"), "FDEP 28:4, bit + len = 32"),
    (make_row("fdep_se_r", x=0x8, arg=(0, 4)), ok({"R2": "fffffff8"}, "000000"), "FDEP 0:4 (SE), sign 1"),
    (make_row("fdep_se_i", x=0xF7, arg=(4, 4)), ok({"R2": "00000070"}, "000000"), "FDEP 4:4 (SE), sign 0"),
    (make_row("fdep_i", x=0, arg=(31, 1)), ok({"R2": "00000000"}, "100000"), "FDEP 31:1 of 0: sz = 1"),
    (make_row("or_fdep_r", x=0, z=1, arg=(0, 8)), ok({"R2": "00000001"}, "000000"), "OR FDEP, field 0, Rn = 1"),
    (make_row("or_fdep_se_i", x=0x80, z=0x1, arg=(8, 8)), ok({"R2": "ffff8001"}, "000000"), "OR FDEP 8:8 (SE)"),
    (make_row("fext_r", x=1, arg=(0, 0)), (NUM, None, None), "len6 = 0"),
    (make_row("fext_r", x=1, arg=(1, 32)), (NUM, None, None), "bit6 + len6 = 33"),
    (make_row("fdep_i", x=1, arg=(63, 63)), (NUM, None, None), "bit6 = len6 = 63"),
    (make_row("fext_r", x=1, y=0x1000 | 0x104), (NUM, None, None), "y[31:12] != 0"),
    (make_row("fdep_se_r", x=1, y=SIGN | 0x104), (NUM, None, None), "y[31] set"),
    (make_row("lshift_r", x=1, arg=32, cond="eq"), ok({}, "000000"), "false IF EQ skips the domain check"),
    (make_row("fext_i", x=1, arg=(0, 0), cond="ne", st=AZ), ok({}, "000001"), "false IF NE, len6 = 0"),
    (make_row("bset_r", x=1, arg=-1, cond="lt", st=0), ok({}, "000000"), "false IF LT, position -1"),
    (make_row("btst_i", x=1, arg=-1, cond="gt", st=AN | AF), ok({}, "000044"), "false IF GT, btst -1"),
    (make_row("ashift_r", x=1, arg=1, cond="lt", st=AN), ok({"R2": "00000002"}, "080004"), "true IF LT"),
    (make_row("lshift_r", x=1, arg=32, cond="lt", st=AZ | AN), (US, None, None),
     "IF LT with AZ = AN = 1: unsupported_state before unsupported_number"),
    (make_row("rot_i", x=1, arg=1, cond="ge", st=AV), (US, None, None), "IF GE with AV, AF = 0"),
    (make_row("lshift_i", x=1, imm=0x1000), (UNS, None, None), "imm = 4096"),
    (make_row("fext_i", x=1, imm=0xFFFF, rn=16), (UNS, None, None), "imm >= 4096 before bad_register"),
    (make_row("lshift_r", x=1, arg=32, rn=16), (BR, None, None), "bad_register before unsupported_number"),
    (make_row("bset_r", x=1, arg=0, ry=16), (BR, None, None), "ry = 16"),
    (make_row("fdep_i", x=1, arg=(0, 0), rx=31), (BR, None, None), "rx = 31 before the domain"),
    (make_row("lshift_i", x=1, imm=0x0FD), (UNS, None, None), "O10-1: DATAEX 0 with DATA[7] = 1"),
    (make_row("lshift_i", x=8, imm=0xFFD), ok({"R2": "00000001"}, "000000"), "O10-1: imm ffd = n -3"),
    (make_row("ashift_i", x=1, imm=0xF7F), (UNS, None, None), "O10-1: DATAEX f with DATA[7] = 0"),
    (make_row("rot_i", x=1, imm=0x101), (UNS, None, None), "O10-1: DATAEX 1, DATA[7] = 0"),
    (make_row("bset_i", x=0, imm=0x180), (UNS, None, None), "O10-1: bit op, DATAEX 1, DATA[7] = 1"),
    (make_row("btst_i", x=0, imm=0x77F), (UNS, None, None), "O10-1: btst, DATAEX 7"),
    (make_row("or_lshift_i", x=1, z=2, imm=0x0FD, rn=16), (UNS, None, None),
     "O10-1 before bad_register (rn 16), DATA[7] = 1"),
    (make_row("bclr_i", x=1, imm=0x803, rx=20), (UNS, None, None), "O10-1 before bad_register (rx 20), DATA[7] = 0"),
    (make_row("lshift_i", x=1, imm=0x0FD, cond="eq"), (UNS, None, None), "O10-1 before a false condition"),
    (make_row("ashift_i", x=1, imm=0x020, rn=16), (BR, None, None), "canonical imm: bad_register as usual"),
    (make_row("fext_i", x=0x7F0, imm=0x1C4), ok({"R2": "0000007f"}, "000000"),
     "O10-1 does not apply to field ops: imm 1c4 = 4:7"),
    (make_row("lshift_i", x=1, arg=4, ry=17), ok({"R2": "00000010"}, "080000"), "_i: ry unused (ignored)"),
    (make_row("lshift_r", x=1, arg=4, imm=0x1234), ok({"R2": "00000010"}, "080000"), "_r: imm unused (ignored)"),
    (make_row("bclr_r", x=0x48, rn=5, rx=5, ry=5, y=0x48), ok({"R5": "00000048"}, "080000"),
     "BCLR R5 BY R5: x = p = 72 > 31, unchanged"),
]


def check_fixed(idx, note, row, exp):
    got = tuple(row[k] for k in ROW_OUT)
    if got != exp:
        raise AssertionError(f"fixed op row {idx} ({note}): expected {exp}, got {got}")


def sweep_rows():
    """Seed-independent coverage rows (no hand expectations; checked against
    the second method): every n in -31..31 per shift op and form, the
    out-of-domain counts, bit positions, field specs with both SE signs, and a
    false condition per op with an out-of-domain operand."""
    rows = []
    for op in v10.OP_NAMES:
        b, r_form = v10.base_of(op), op.endswith("_r")
        k = v10.kind_of(op)
        j = v10.OP_NAMES.index(op)
        if k == "shift":
            for n in range(-31, 32):
                rows.append(make_row(op, x=PAT[(n + j) % len(PAT)], z=PATZ[(n + j) % len(PATZ)], arg=n,
                                     st=ALL if n % 2 else 0))
            for n in SH_OOD_R if r_form else SH_OOD_I:
                rows.append(make_row(op, x=PAT[j % len(PAT)], z=PATZ[0], arg=n))
        elif k == "bit":
            for t, p in enumerate(BIT_POS):
                for x in (PAT[(t + j) % len(PAT)], ~PAT[(t + j) % len(PAT)] & M32):
                    rows.append(make_row(op, x=x, arg=p, st=ALL if t % 2 else 0))
            for p in BIT_OOD_R if r_form else BIT_OOD_I:
                rows.append(make_row(op, x=PAT[j % len(PAT)], arg=p))
        else:
            for t, sp in enumerate(SPECS):
                for x in (PAT[(t + j) % len(PAT)], ~PAT[(t + j) % len(PAT)] & M32):
                    rows.append(make_row(op, x=x, z=PATZ[t % len(PATZ)], arg=sp, st=ALL if t % 2 else 0))
            for sp in SPEC_OOD:
                rows.append(make_row(op, x=PAT[j % len(PAT)], z=PATZ[1], arg=sp))
            if r_form:
                for y in SPEC_HIGH:
                    rows.append(make_row(op, x=PAT[j % len(PAT)], z=PATZ[1], y=y))
        # a false condition skips the domain check
        bad = {"shift": 32 if r_form else -128, "bit": -1, "field": (0, 0)}[k]
        cond, st = (("eq", 0), ("ne", AZ), ("lt", AF), ("ge", AN), ("le", AF), ("gt", AZ))[j % 6]
        rows.append(make_row(op, x=PAT[j % len(PAT)], z=PATZ[2], arg=bad, cond=cond, st=st | (j % 3) << 19))
    return rows


def fixed_op_rows():
    rows = []
    for idx, (inp, exp, note) in enumerate(FIXED_OPS):
        row = op_row(inp)
        check_fixed(idx, note, row, exp)
        rows.append(row)
    return rows + [op_row(inp) for inp in sweep_rows()]


def draw_word(rng):
    c = rng.below(16)
    if c == 0:
        return 0
    if c == 1:
        return PAT[rng.below(len(PAT))]
    if c == 2:
        return (1 << rng.below(32)) ^ (M32 if rng.below(2) else 0)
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


def draw_arg(rng, op):
    """-> (y, imm) for the op's operand: in domain 7/8."""
    k, r_form = v10.kind_of(op), op.endswith("_r")
    ood = rng.below(8) == 0
    if k == "shift":
        if not ood:
            n = rng.between(-31, 31)
        elif r_form:
            c = rng.below(4)
            n = SH_OOD_R[rng.below(len(SH_OOD_R))] if c < 2 else \
                rng.between(32, (1 << 31) - 1) * (1 if c == 2 else -1)
        else:
            n = rng.between(32, 127) if rng.below(2) else rng.between(-128, -32)
        return (n & M32, 0) if r_form else (0, n & 0xFFF)
    if k == "bit":
        if not ood:
            c = rng.below(4)
            p = (0, 31, 32, 127)[rng.below(4)] if c == 0 else rng.between(0, 31) if c < 3 else rng.between(32, 127)
        elif r_form:
            c = rng.below(3)
            p = BIT_OOD_R[rng.below(len(BIT_OOD_R))] if c == 0 else rng.between(128, (1 << 31) - 1) if c == 1 \
                else -rng.between(1, 1 << 31)
        else:
            p = rng.between(-128, -1)
        return (p & M32, 0) if r_form else (0, p & 0xFFF)
    if not ood:
        ln = rng.between(1, 32)
        c = rng.below(4)
        bit = 32 - ln if c == 0 else 0 if c == 1 else rng.between(0, 32 - ln)
        s = spec(bit, ln)
    else:
        c = rng.below(4 if r_form else 3)
        if c == 0:
            s = spec(rng.below(64), 0)
        elif c in (1, 2):
            ln = rng.between(1, 63)
            s = spec(rng.between(max(0, 33 - ln), 63), ln)
        else:
            s = rng.below(TWO32) | (1 << (12 + rng.below(20)))
    return (s, 0) if r_form else (0, s)


def draw_op_row(rng, op):
    cond = "always" if rng.below(4) else v10.CONDS[1 + rng.below(6)]
    st = draw_status(rng, cond)
    regs = [rng.below(16) for _ in range(3)]
    for t in range(3):
        if rng.below(64) == 0:
            regs[t] = 16 + rng.below(16)
    rn, rx, ry = regs
    if v10.base_of(op) == "btst":
        rn = 0
    y, imm = draw_arg(rng, op)
    if op.endswith("_i"):
        ry = 0
        if rng.below(64) == 0:
            imm = 4096 + rng.below(TWO32 - 4096)
    x, z = draw_word(rng), draw_word(rng)
    # aliasing: a shared register holds one value (x wins, then y)
    if op.endswith("_r") and ry == rx:
        y = x
    if v10.is_or(op) and rn in (rx, ry if op.endswith("_r") else -1):
        z = x if rn == rx else y
    return make_row(op, x=x, y=y, z=z, imm=imm, cond=cond, st=st, rn=rn, rx=rx, ry=ry)


def gen_ops(seed, count):
    rows = fixed_op_rows()
    seen = {json.dumps([r[k] for k in ROW_IN], sort_keys=True) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR)
    out = []
    while len(out) < count:
        inp = draw_op_row(rng, v10.OP_NAMES[len(out) % len(v10.OP_NAMES)])   # round robin
        key = json.dumps([inp[k] for k in ROW_IN], sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        out.append(op_row(inp))
    return rows + out


# ------------------------------------------------------------------ kernel rows

KOUT = ("out", "state", "steps", "max_depth", "max_loops", "status_out_000000", "status_out_3fffff")


def kernel_row(name, inputs):
    row = {"kernel": name, "inputs": dict(inputs)}
    try:
        r = v10.run_kernel(name, {k: int(v, 16) for k, v in inputs.items()})
        row.update(out={k: h8(v) for k, v in r["out"].items()}, state={}, steps=r["steps"], max_depth=0,
                   max_loops=0, status_out_000000=v10.fmt_status(r["st0"]),
                   status_out_3fffff=v10.fmt_status(r["st1"]))
    except v10.Rejected as e:
        row.update({k: None for k in KOUT}, error=e.error, reject_pc=h8(e.pc))
    return row


def kin(**kw):
    return {k: h8(v & M32) for k, v in kw.items()}


def rej(pc):
    return f"reject:unsupported_number@{pc:08x}"


# (kernel, inputs, expect out or "reject:<error>@<pc>", statuses or None, note)
FIXED_KERNELS = [
    ("shifts", kin(x=0x12345678, n=0), {"a": "12345678", "b": "12345678", "c": "12345678", "d": "56781234",
                                         "e": "01234567", "f": "00000000"}, ("080001", "0fff81"),
     "n = 0: f = 0 (AZ), e = x >> 4"),
    ("shifts", kin(x=SIGN, n=-31), {"a": "00000001", "b": "ffffffff", "c": "00000001", "d": "00008000",
                                     "e": "ffffffff", "f": "00000000"}, ("080001", "0fff81"), "x = 2^31, n = -31"),
    ("shifts", kin(x=0, n=5), {k: "00000000" for k in "abcdef"}, ("180001", "1fff81"), "x = 0: e = 0, sz = 1"),
    ("shifts", kin(x=1, n=32), rej(0x9002), None, "n = 32"),
    ("shifts", kin(x=1, n=0x100), rej(0x9002), None, "n = 0x100"),
    ("fields", kin(x=0x12345678, s=spec(0, 32)), {"p": "12345678", "q": "00120056", "r": "00000012",
                                                   "t": "00006780"}, ("000000", "07ffff"), "s = 0:32"),
    ("fields", kin(x=0x8F000F00, s=spec(24, 4)), {"p": "0000000f", "q": "008f000f", "r": "ff000000",
                                                   "t": "000000f0"}, ("000000", "07ffff"),
     "s = 24:4, x[31] = 1 and the r field sign 1"),
    ("fields", kin(x=0, s=spec(31, 1)), {"p": "00000000", "q": "00000000", "r": "00000000", "t": "00000000"},
     ("100000", "17ffff"), "x = 0: t = 0, sz = 1"),
    ("fields", kin(x=1, s=spec(0, 0)), rej(0x9002), None, "len6 = 0"),
    ("fields", kin(x=1, s=spec(1, 32)), rej(0x9002), None, "bit6 + len6 = 33"),
    ("fields", kin(x=1, s=0x1000 | spec(0, 8)), rej(0x9002), None, "s[31:12] != 0"),
    ("bits", kin(x=0x10, k=0, s=2), {"g": "00000011", "h": "00000011", "u": "00000010", "v": "00000040"},
     ("080000", "0fff80"), "x >= 0: ELSE ashift by 2"),
    ("bits", kin(x=0xFFFFFFF0, k=31, s=2), {"g": "fffffff0", "h": "fffffff0", "u": "7ffffff0", "v": "7ffffff8"},
     ("000004", "07ff84"), "x < 0: bits_neg, LSHIFT BY -1"),
    ("bits", kin(x=0x10, k=32, s=-1), {"g": "00000010", "h": "00000010", "u": "00000010", "v": "00000008"},
     ("000000", "07ff80"), "k = 32: unchanged"),
    ("bits", kin(x=0x10, k=128, s=0), rej(0x9003), None, "k = 128"),
    ("bits", kin(x=0x10, k=-1, s=0), rej(0x9003), None, "k = -1"),
    ("bits", kin(x=0x10, k=3, s=32), rej(0x9008), None, "x >= 0, s = 32: the ELSE ashift"),
    ("bits", kin(x=SIGN, k=3, s=32), {"g": "80000008", "h": "80000000", "u": "80000008", "v": "40000000"},
     ("000004", "07ff84"), "x < 0, s = 32: not checked"),
]

SHIFT_OOD = (32, -32, 128, -128, 0x100, 1 << 31, -(1 << 31), 0xFFFFFF00)
KX = (0x12345678, 0x80000001, 0xDEADBEEF, 0xFFFFFFFF, 0x7FFFFFFF, 0x00000001, 0x80000000, 0)


def sweep_kernels():
    rows = []
    for t, n in enumerate(range(-31, 32)):
        rows.append(("shifts", kin(x=KX[t % len(KX)], n=n)))
    for t, n in enumerate(SHIFT_OOD):
        rows.append(("shifts", kin(x=KX[t % len(KX)], n=n)))
    t = 0
    for sp in ((0, 1), (31, 1), (0, 32), (20, 12), (24, 8), (4, 12), (8, 8), (1, 31), (12, 20), (16, 16)):
        for x in (0x7F7F7F7F, 0x80808080, 0xC0FFEE11, 0x3F00F00F, 0xFFFFFFFF, 0):
            rows.append(("fields", kin(x=x ^ (t * 0x01000193 & 0x00FFFF00), s=spec(*sp))))
            t += 1
    for t, s in enumerate((spec(0, 0), spec(5, 0), spec(1, 32), spec(31, 2), spec(63, 63), 0x1000 | spec(0, 8),
                           SIGN | spec(4, 4), 0xFFFFFFFF)):
        rows.append(("fields", kin(x=KX[t % len(KX)], s=s)))
    for t, k in enumerate((0, 3, 31, 32, 127, 1, 30, 64)):
        for x in (0x12345678, 0x92345678, 0, 0xFFFFFFFF):
            rows.append(("bits", kin(x=x, k=k, s=(t * 7) % 63 - 31)))
    for t, k in enumerate((-1, 128, 0x100, 1 << 31, -128)):
        rows.append(("bits", kin(x=KX[t % len(KX)], k=k, s=1)))
    for t, s in enumerate((32, -32, 0x100, 1 << 31)):
        for x in (0x01234567, 0x81234567):
            rows.append(("bits", kin(x=x, k=t, s=s)))
    return rows


def fixed_kernel_rows():
    rows = []
    for idx, (name, inputs, expect, sts, note) in enumerate(FIXED_KERNELS):
        row = kernel_row(name, inputs)
        got = f"reject:{row['error']}@{row['reject_pc']}" if row["out"] is None else row["out"]
        if got != expect:
            raise AssertionError(f"fixed kernel row {idx} ({note}): {expect} != {got}")
        if sts is not None and (row["status_out_000000"], row["status_out_3fffff"]) != sts:
            raise AssertionError(f"fixed kernel row {idx} ({note}) status: {sts} != "
                                 f"{(row['status_out_000000'], row['status_out_3fffff'])}")
        rows.append(row)
    return rows + [kernel_row(n, i) for n, i in sweep_kernels()]


def draw_shifts(rng):
    c = rng.below(8)
    if c == 0:
        n = SHIFT_OOD[rng.below(len(SHIFT_OOD))] if rng.below(2) else rng.below(TWO32)
    else:
        n = rng.between(-31, 31)
    return {"x": draw_word(rng), "n": n}


def draw_fields(rng):
    c = rng.below(8)
    if c == 0:
        k = rng.below(3)
        if k == 0:
            s = spec(rng.below(64), 0)
        elif k == 1:
            ln = rng.between(1, 63)
            s = spec(rng.between(max(0, 33 - ln), 63), ln)
        else:
            s = rng.below(TWO32) | (1 << (12 + rng.below(20)))
    else:
        ln = rng.between(1, 32)
        k = rng.below(4)
        s = spec(32 - ln if k == 0 else 0 if k == 1 else rng.between(0, 32 - ln), ln)
    return {"x": draw_word(rng), "s": s}


def draw_bits(rng):
    c = rng.below(16)
    if c == 0:
        k = BIT_OOD_R[rng.below(len(BIT_OOD_R))] if rng.below(2) else rng.between(128, TWO32 - 1)
    elif c < 4:
        k = (0, 3, 31, 32, 127)[rng.below(5)]
    else:
        k = rng.between(0, 127)
    s = rng.between(-31, 31) if rng.below(8) else rng.below(TWO32)
    return {"x": draw_word(rng), "k": k, "s": s}


DRAW = {"shifts": draw_shifts, "fields": draw_fields, "bits": draw_bits}


def gen_kernels(seed, count):
    rows = fixed_kernel_rows()
    seen = {(r["kernel"], json.dumps(r["inputs"])) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR ^ 0x4B)
    out = []
    while len(out) < count:
        name = KERNEL_NAMES[len(out) % len(KERNEL_NAMES)]      # round robin
        d = DRAW[name](rng)
        inputs = {k: h8(d[k] & M32) for k in v10.KERNELS[name][0]}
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
