#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.16 (include/lab/DOMAIN_V16.md, D-051).

Usage:
  python3 -I -B oracle/generate_v16.py --seed 21616 --count 512 > ops.json

lab.v16ops.v1 = lab.v15ops.v1 (same keys, row and program encodings; cond may also be "sz" / "not_sz") with the
expected results of v0.16, plus a third top-level array "words". Sections:
- rows: hand (asserted: the DOMAIN_V16 OBS cells and neighbours), S (mul_ssfr in every DOMAIN_V2 region, both
  signs, both tie parities, b and c, (a)), Z (every compute family and the conditional Type 3 moves under IF SZ /
  IF NOT SZ with sz 0, 1 and unknown; MODIFY with a condition), F (every shifter op with sz 0 / 1 / unknown
  before: sz unknown after, btst known), the v0.15 slice (rows of oracle/v15/ops.json under v0.16, tag
  "v15:<tag>": every row whose outcome changes, the first of each tag and a seeded sample), then `count` drawn
  rows.
- programs: every lab.v15ops.v1 program under v0.16 (tag "v15:<tag>"), then "Z:*": BTST (btst_r and btst_i,
  counts 0..127, seeded x) followed by IF SZ / IF NOT SZ on each allowed form (Type 2 compute incl. SSFR and a
  shifter op, Type 3 moves, jump / jump_pc / call / call_pc nondelayed and delayed, jump_pc6 plain / with a compute
  (B1) / ELSE / delayed, call_pc6, rts plain / delayed / ELSE), sz unknown (after another shifter op, at entry),
  DO UNTIL SZ / NOT SZ, and the R15-5 bound at 0xFFFFFF.
- words: 48-bit words from the oracle's own encoder (oracle/v16_encode.py) with the expected decode outcome.
Schema, sections, seed and readings: oracle/ORACLE.md, "Contract v0.16".
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_v12 as g12  # noqa: E402
import generate_v13 as g13  # noqa: E402
import generate_v15 as g15  # noqa: E402
import v16_encode as enc  # noqa: E402
import v16_exact as v16  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

SCHEMA, MODE = "lab.v16ops.v1", "v16-ops"
SEED_XOR = 0x5631_3600_0000_0000                  # "V16": the drawn rows (not the v3-v15 streams)
SAMPLE_XOR = 0x5631_3653_0000_0000                # "V16S": the regression sample of unchanged v0.15 rows
SSFR_XOR = 0x5631_3646_0000_0000                  # "V16F": the SSFR coverage operands
BTST_XOR = 0x5631_3654_0000_0000                  # "V16T": the BTST x words of the Z programs
SAMPLE_ONE_IN = 8
V15_FILE = HERE / "v15" / "ops.json"
M32, SIGN, TWO32 = 0xFFFFFFFF, 0x80000000, 1 << 32
ALL, B = v16.ALL, v16.B
Z, D, CARD = g12.Z, g12.D, g12.CARD
ROW_IN, ROW_OUT = g12.ROW_IN, g12.ROW_OUT
NUM, US, BR, UNS, BA = g12.NUM, g12.US, g12.BR, g12.UNS, g12.BA
h8, h2, h6 = g12.h8, g12.h2, g12.h6
ok, err, check = g12.ok, g12.err, g12.check
ONE, ONE5 = g12.ONE, g12.ONE5
mk, mf_row, sh = g13.mk, g12.mf_row, g13.sh
BUF, RW, dag3 = g13.BUF, g13.RW, g12.dag3
AZ, AN, AF, SV, SZ, SS = B["az"], B["an"], B["af"], B["sv"], B["sz"], B["ss"]
MN, MV, MOS, MVS, MUS, MIS = B["mn"], B["mv"], B["mos"], B["mvs"], B["mus"], B["mis"]
SZC = v16.SZ_CONDS
SHIFTER_OPS = tuple(v16.v10.OP_NAMES)


def ssfr_mk(x, y, **kw):
    """mul_ssfr: R9 = R0 * R4 (SSFR)."""
    kw.setdefault("rn", 9)
    return mk("mul_ssfr", {0: x & M32, 4: y & M32}, rx=0, ry=4, **kw)


def add_mk(**kw):
    """add_i32: R2 = R2 + R3 (R2 = 0x100, R3 = 0x23)."""
    return mk("add_i32", {2: 0x100, 3: 0x23}, rn=2, rx=2, ry=3, **kw)


# ------------------------------------------------------------------ op rows

def op_row(inp):
    """Full row: inputs plus the v16 primary's outcome. Raises v16.Ambiguous."""
    row = {k: inp[k] for k in ROW_IN}
    ins, m = g12.machine(inp)
    try:
        out = v16.execute(ins, m)
    except v16.Rejected as e:
        row.update(status=e.error, computed=None, result=None, dag_out=None, dm_out=None, status_out=None)
        return row
    res = {}
    for k in sorted(out["result"]):
        r, x = out["result"][k]
        res[f"R{k}"], res[f"X{k}"] = h8(r), h2(x)
    res["unknown"] = v16.names(out["unknown"])
    row.update(status="ok", computed=out["computed"], result=res,
               dag_out={k: h8(v) for k, v in out["dag_out"].items()},
               dm_out={h8(a): h8(v) for a, v in sorted(out["dm_out"].items())}, status_out=h6(out["status"]))
    return row


L = 1 << 15
HAND = [
    # S1, OBS ties (both round 6 SSFR modules): +-0.5, +-2.5, +-3.5 LSB -> 0, +-2, +-4 (ties to even)
    (ssfr_mk(L, L), ok({9: (0, 0)}, 0), "S1: 0.5 LSB tie -> 0 (b and c, T = 0 even)"),
    (ssfr_mk(-L, L), ok({9: (0, 0)}, 0), "S1: -0.5 LSB tie -> 0 (b and c, T = -1 odd), mn = 0"),
    (ssfr_mk(5 * L, L), ok({9: (2, 0)}, 0), "S1: 2.5 LSB tie -> 2 (T = 2 even)"),
    (ssfr_mk(-5 * L, L), ok({9: (M32 - 1, 0)}, MN), "S1: -2.5 LSB tie -> -2 (T = -3 odd)"),
    (ssfr_mk(7 * L, L), ok({9: (4, 0)}, 0), "S1: 3.5 LSB tie -> 4 (T = 3 odd)"),
    (ssfr_mk(7 * L, -L), ok({9: (M32 - 3, 0)}, MN), "S1: -3.5 LSB tie -> -4 (T = -4 even)"),
    # S1, region (c): results 0, +1, -1 LSB; mn = R < 0; mu = 0
    (ssfr_mk(1, 1), ok({9: (0, 0)}, 0), "S1 (c): 2^-62 -> 0, mu = 0"),
    (ssfr_mk(-1, 1), ok({9: (0, 0)}, 0), "S1 (c): -2^-62 -> 0, mn = 0"),
    (ssfr_mk(-0x7FFFFFFF, 1), ok({9: (M32, 0)}, MN), "S1 (c): -(1 - 2^-31) LSB -> -1 LSB, mn = 1 (c_neg_to1)"),
    (ssfr_mk(0x7FFFFFFF, 1), ok({9: (1, 0)}, 0), "S1 (c): (2^31 - 1) * 2^-62 -> +1 LSB"),
    (ssfr_mk(-L, L - 1), ok({9: (0, 0)}, 0), "S1 (c): -(0.5 - 2^-16) LSB -> 0, mn = 0 (c_neg_to0)"),
    (ssfr_mk(L + 1, L), ok({9: (1, 0)}, 0), "S1 (c): just above the 0.5 tie -> 1"),
    # flags: mv mu mi written 0, sticky unchanged (MUS stays clear in (c)), the ALU flags alone
    (ssfr_mk(1, 1, st=MN | MV | B["mu"] | B["mi"] | AZ | AN | AF), ok({9: (0, 0)}, AZ | AN | AF),
     "S1: mn mv mu mi cleared; ALU flags unchanged"),
    (ssfr_mk(-0x7FFFFFFF, 1, st=MOS | MVS, unk=["mus", "mis", "mn", "mu"]), ok({9: (M32, 0)}, MOS | MVS | MN, ["mus", "mis"]),
     "S1: sticky unchanged (known and unknown); mn, mu written"),
    (ssfr_mk(SIGN, SIGN), err(NUM), "S1: (a) -1 * -1 still unsupported_number"),
    (ssfr_mk(SIGN, SIGN + 1), ok({9: (0x7FFFFFFF, 0)}, 0), "S1: -1 * -(1 - 2^-31) = 1 - 2^-31 (in)"),
    # C1: IF SZ / IF NOT SZ
    (add_mk(cond="sz", st=SZ), ok({2: (0x123, 0)}, SZ), "C1: IF SZ true (sz = 1) computes"),
    (add_mk(cond="sz", st=0), ok({}, 0), "C1: IF SZ false (sz = 0): nothing"),
    (add_mk(cond="not_sz", st=0), ok({2: (0x123, 0)}, 0), "C1: IF NOT SZ true (sz = 0) computes"),
    (add_mk(cond="not_sz", st=SZ | AZ), ok({}, SZ | AZ), "C1: IF NOT SZ false"),
    (add_mk(cond="sz", unk=["sz"]), err(US), "C1: IF SZ with sz unknown: unsupported_state"),
    (add_mk(cond="not_sz", unk=["sz"]), err(US), "C1: IF NOT SZ with sz unknown: unsupported_state"),
    (add_mk(cond="sz", st=SZ, unk=["az", "an", "sv", "ss"]), ok({2: (0x123, 0)}, SZ, ["sv", "ss"]),
     "C1: IF SZ reads only sz (az, an, sv unknown do not matter)"),
    (mk("add_i32", {2: 0x100}, rn=2, rx=2, ry=16, cond="sz", unk=["sz"]), err(BR),
     "C1: bad_register before the unknown-sz condition"),
    (mk("dm_load_post", rn=4, ireg=1, mreg=1, cond="not_sz", st=SZ, dag_in=dag3(BUF - 9, 1, 0), regions=RW),
     ok({}, SZ), "C1 (B3): false IF NOT SZ: no access, no DAG check"),
    (mk("dm_load_post", rn=4, ireg=1, mreg=1, cond="sz", st=SZ, dag_in=dag3(BUF, 1, 0), dm_in=g13.MARK,
        regions=RW), ok({4: (0x64, 0)}, SZ), "C1 (B3): true IF SZ loads and postmodifies"),
    (mk("modify", ireg=1, mreg=1, cond="sz", st=SZ, dag_in=dag3(BUF, 1, 0)), err(UNS),
     "C1: MODIFY with a condition stays unsupported (A13-6)"),
    (ssfr_mk(5 * L, L, cond="not_sz", st=MN), ok({9: (2, 0)}, 0), "C1: IF NOT SZ SSFR tie, true"),
    # F1: sz after BTST known; after the other shifter ops unknown
    (sh("btst_r", 0x20, 5), ok({}, 0), "F1: BTST bit 5 set: sz = 0"),
    (sh("btst_r", 0x20, 4, st=SV | SS), ok({}, SZ), "F1: BTST bit 4 clear: sz = 1, sv = ss = 0"),
    (sh("btst_r", M32, 32), ok({}, SV | SZ), "F1: BTST p = 32: sz = 1, sv = 1"),
    (sh("btst_r", M32, 127, unk=["sz", "sv"]), ok({}, SV | SZ), "F1: BTST p = 127 makes sz known"),
    (mk("btst_i", {0: 0x80000000}, rx=0, imm=31, unk=["sz"]), ok({}, 0), "F1: BTST BY 31 (imm) bit set: sz = 0"),
    (mk("btst_i", {0: 0}, rx=0, imm=100), ok({}, SV | SZ), "F1: BTST BY 100 (imm): sz = 1, sv = 1"),
    (sh("btst_r", M32, M32, unk=["sz"]), ok({}, SV | SZ), "R16-1: BTST p = -1 (F5): sz = 1 known, sv = 1 (OBS r6)"),
    (sh("btst_r", 0, 128), ok({}, SV | SZ), "R16-1: BTST p = 128 (F5): sz = 1 known, sv = 1 (OBS r3)"),
    (sh("lshift_r", 0, 1, st=SZ), ok({3: (0, 0)}, SV, ["sz"]), "F1: LSHIFT 0 by 1 = 0: sz unknown (was HYP 1)"),
    (sh("lshift_r", 1, 1), ok({3: (2, 0)}, SV, ["sz"]), "F1: LSHIFT 1 by 1: sz unknown, sv = 1 (F3)"),
    (mk("lshift_i", {0: 5}, rn=3, rx=0, imm=2, st=SZ), ok({3: (20, 0)}, SV, ["sz"]), "F1: LSHIFT BY 2 (imm): sz unknown"),
    (sh("rot_r", 1, 3, st=SZ, cond="sz"), ok({3: (8, 0)}, 0, ["sz"]), "F1: IF SZ ROT: computes, then sz unknown"),
    (sh("rot_r", 1, 3, st=0, cond="sz"), ok({}, 0), "F1: IF SZ ROT false: sz stays known"),
    (add_mk(st=SZ), ok({2: (0x123, 0)}, SZ), "F1: an ALU op leaves sz known"),
]


def hand_rows():
    rows = []
    for idx, (inp, exp, note) in enumerate(HAND):
        row = op_row(dict(inp, tag="hand"))
        check(idx, note, row, exp)
        rows.append(row)
    return rows


# ------------------------------------------------------------------ S: mul_ssfr in every region

def ssfr_pairs(seed):
    """(x, y, tag) covering in, a, b (T even / odd), c (T = 0 / -1), b and c, near ties; both signs."""
    rng = SplitMix64(seed ^ SSFR_XOR)
    out = []

    def add(x, y):
        r = v16.ssfr_region(x & M32, y & M32)
        t, f = v16.ssfr_split(x & M32, y & M32)
        sub = {"b": "b:" + ("odd" if t & 1 else "even"), "c": "c:" + ("t0" if t == 0 else "tm1"),
               "bc": "bc:" + ("t0" if t == 0 else "tm1")}.get(r, r)
        out.append((x & M32, y & M32, "S:" + sub))

    # (b): x * y = (2k + 1) 2^30, factor splits, both signs, both parities of T
    for k in list(range(0, 8)) + [rng.below(1 << 20) for _ in range(12)]:
        odd = 2 * k + 1
        s = rng.below(31 - odd.bit_length() + 1) if odd.bit_length() <= 31 else 0
        if odd.bit_length() + s > 31:
            s = 31 - odd.bit_length()
        x, y = odd << s, 1 << (30 - s)
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            add(sx * x, sy * y)
    # (b) with a large product (T far from 0)
    for _ in range(12):
        x = (rng.below(1 << 14) | 1) << 16 | 0
        y = 1 << 14
        if x >= 1 << 31:
            continue
        for sx in (1, -1):
            add(sx * x, y)
    # near ties: F = 2^31 +- 2
    for k in (0, 1, 2, 3, 1000, 12345):
        for d in (-1, 1):
            v = (2 * k + 1) * (1 << 30) + d
            for sx in (1, -1):
                add(sx * v, 1)
    # (c): T = 0 (0 < xy < 2^31, xy not a multiple of 2^31) and T = -1, edges
    for x, y in ((1, 1), (3, 5), (L, L - 1), (L - 1, L + 1), (0x7FFFFFFF, 1), (0x3FFFFFFF, 2), (L, L + 1), (2, L * L - 1),
                 (0x40000000, 1), (0xFFFF, 0x8001)):
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            add(sx * x, sy * y)
    for _ in range(24):
        x = rng.between(1, (1 << 31) - 1)
        y = rng.between(1, max(1, ((1 << 31) - 1) // x))
        add(x if rng.below(2) else -x, y if rng.below(2) else -y)
    # T = -1, F = 0 (xy = -2^31: not c) and T = 0, F = 0 (xy = 0)
    for x, y in ((-(1 << 31), 1), (1 << 30, -2), (0, 12345), (-7, 0)):
        add(x, y)
    # in: random and extremes
    for x, y in ((0x7FFFFFFF, 0x7FFFFFFF), (-(1 << 31), 0x7FFFFFFF), (-(1 << 31), -(1 << 31) + 1), (1 << 30, 1 << 30)):
        add(x, y)
    for _ in range(24):
        add(rng.below(TWO32), rng.below(TWO32))
    # (a)
    add(-(1 << 31), -(1 << 31))
    return out


def cov_ssfr(seed):
    rows = []
    states = ((0, 0), (MN | MV | MOS | MVS | MUS | MIS, 0), (0, MN | B["mu"] | MUS), (AZ | SZ, 0))
    for i, (x, y, tag) in enumerate(ssfr_pairs(seed)):
        st, u = states[i % len(states)]
        rows.append(ssfr_mk(x, y, st=st, unk=u, tag=tag, mode1=(Z, CARD)[i % 2]))
    # rn = an operand, conditions, MODE1 with RND32 (fixed-point: unaffected)
    for x, y in ((L, L), (5 * L, -L), (1, -1), (0x7FFFFFFF, 1)):
        rows.append(mk("mul_ssfr", {0: x & M32, 4: y & M32}, rn=0, rx=0, ry=4, tag="S:rn_rx"))
        rows.append(mk("mul_ssfr", {3: x & M32}, rn=3, rx=3, ry=3, tag="S:square"))
        rows.append(ssfr_mk(x, y, mode1=D, tag="S:rnd32"))
        for cond, st in (("eq", AZ), ("eq", 0), ("lt", AN | AF), ("sz", SZ), ("not_sz", SZ)):
            rows.append(ssfr_mk(x, y, cond=cond, st=st, tag="S:cond"))
    return rows


# ------------------------------------------------------------------ Z: the SZ conditions on single instructions

def sz_states():
    """(status, unknown): sz 1, sz 0, sz unknown; with other flags set or unknown."""
    return ((SZ, 0), (0, 0), (0, SZ), (SZ | AZ | AN | SV, 0), (AZ | SV | SS, 0), (AZ, SZ | AN),
            (SZ, AZ | AN | AF | B["av"]), (0, SZ | AZ))


def cov_z():
    rows = []
    forms = [
        lambda **kw: add_mk(**kw),
        lambda **kw: mk("sub_i32", {2: 5, 3: 5}, rn=2, rx=2, ry=3, **kw),
        lambda **kw: mk("pass_i32", {3: 0x80000000}, rn=2, rx=3, **kw),
        lambda **kw: mk("add_f32", {2: ONE, 3: ONE5}, rn=1, rx=2, ry=3, **kw),
        lambda **kw: mk("mul_f32", {2: ONE5, 3: ONE5}, rn=1, rx=2, ry=3, **kw),
        lambda **kw: mk("fix_f32", {2: ONE5}, rn=1, rx=2, **kw),
        lambda **kw: mk("float_i32", {2: 7}, rn=1, rx=2, **kw),
        lambda **kw: mk("min_i32", {2: 7, 3: M32}, rn=1, rx=2, ry=3, **kw),
        lambda **kw: ssfr_mk(5 * L, L, **kw),
        lambda **kw: ssfr_mk(-1, 1, **kw),
        lambda **kw: mf_row("mf_mul_add", ONE5, ONE5, ONE, ONE5, Z, kw.pop("tag"), rn=1, **kw),
        lambda **kw: mf_row("addsub_f32", ONE5, ONE5, ONE, ONE5, Z, kw.pop("tag"), **kw),
        lambda **kw: sh("lshift_r", 0x10, 2, **kw),
        lambda **kw: sh("or_ashift_r", 0x10, (-2) & M32, 0x100, **kw),
        lambda **kw: sh("fext_r", 0xF0, g13.spec(4, 4), **kw),
        lambda **kw: sh("btst_r", 0x10, 4, **kw),
        lambda **kw: sh("btst_r", 0x10, 3, **kw),
        lambda **kw: mk("btst_i", {0: 0x10}, rx=0, imm=4, **kw),
        lambda **kw: mk("lshift_i", {0: 0x10}, rn=3, rx=0, imm=0xFFE, **kw),
        lambda **kw: mk("fdep_i", {0: 0xF}, rn=3, rx=0, imm=g13.spec(8, 4), **kw),
        lambda **kw: mk("dm_load_post", rn=4, ireg=1, mreg=1, dag_in=dag3(BUF, 1, 4), dm_in=g13.MARK, regions=RW,
                        **kw),
        lambda **kw: mk("dm_store_post", {4: 0x77}, rn=4, ireg=1, mreg=1, dag_in=dag3(BUF + 3, 1, 4), regions=RW,
                        **kw),
        lambda **kw: mk("dm_load_post", rn=4, ireg=1, mreg=1, dag_in=dag3(BUF - 5, 1, 4), regions=RW, **kw),
        lambda **kw: mk("dm_store_post", {4: 0x77}, rn=4, ireg=7, mreg=1, dag_in=dag3(BUF, 1, 0, a=7), regions=RW,
                        **kw),
    ]
    for cond in SZC:
        for f in forms:
            for st, u in sz_states():
                rows.append(f(cond=cond, st=st, unk=u, tag=f"Z:{cond}"))
    # bad_register / unsupported before the condition, whatever sz
    for cond in SZC:
        for st, u in ((SZ, 0), (0, 0), (0, SZ)):
            rows.append(mk("add_i32", {2: 1}, rn=2, rx=2, ry=16, cond=cond, st=st, unk=u, tag="Z:order"))
            rows.append(mk("dm_load_post", rn=16, ireg=1, mreg=1, dag_in=dag3(BUF, 1, 0), regions=RW, cond=cond,
                           st=st, unk=u, tag="Z:order"))
            rows.append(mk("lshift_i", {0: 1}, rn=3, rx=0, imm=0x0FE, cond=cond, st=st, unk=u, tag="Z:order"))
            rows.append(mk("modify", ireg=1, mreg=1, dag_in=dag3(BUF, 1, 0), cond=cond, st=st, unk=u,
                           tag="Z:order"))
            rows.append(mk("add_i32", {2: 1, 3: 1}, rn=2, rx=2, ry=3, cond=cond, st=st, unk=u, mode1=0x00000001,
                           tag="Z:order"))
    return rows


# ------------------------------------------------------------------ F: sz after each shifter op

F5_COUNTS = (-1, -128, 128, 256, -(1 << 31))     # R16-1 (p = 0x80000000 as s32: -2^31)


def cov_f():
    rows = []
    x_words = (0x12345678, 0, 0x80000000, M32)
    for op in SHIFTER_OPS:
        for j, (st, u) in enumerate(((SZ, 0), (0, 0), (0, SZ), (SZ | SV | SS, 0))):
            x = x_words[j]
            if op.endswith("_r"):
                y = {"shift": 3, "bit": 5, "field": g13.spec(4, 8)}[v16.v10.kind_of(op)]
                rows.append(sh(op, x, y, 0xF0, st=st, unk=u, tag="F:" + ("btst" if op == "btst_r" else "other")))
            else:
                imm = {"shift": 3, "bit": 5, "field": g13.spec(4, 8)}[v16.v10.kind_of(op)]
                regs = {0: x}
                if v16.v10.is_or(op):
                    regs[3] = 0xF0
                rn = 0 if op == "btst_i" else 3
                rows.append(mk(op, regs, rn=rn, rx=0, imm=imm, st=st, unk=u,
                               tag="F:" + ("btst" if op == "btst_i" else "other")))
    # BTST at every count 0..127, register and immediate, x with the bit set and clear
    for p in range(128):
        for x in ((1 << p) if p < 32 else M32, (M32 ^ (1 << p)) if p < 32 else 0):
            rows.append(sh("btst_r", x, p, unk=["sz"], tag="F:btst_count"))
            rows.append(mk("btst_i", {0: x}, rx=0, imm=p, st=SZ, tag="F:btst_count"))
    # R16-1: btst_r with p outside 0..127 keeps F5 (no register written, sz = 1 known, sv = 1, ss = 0)
    for p in F5_COUNTS:
        for j, (st, u) in enumerate(((0, 0), (SZ, 0), (0, SZ | SV), (SV | SS, SZ))):
            rows.append(sh("btst_r", x_words[j], p & M32, st=st, unk=u, tag="F:btst_f5"))
        for cond, st in (("sz", SZ), ("not_sz", 0), ("eq", AZ)):
            rows.append(sh("btst_r", 0xFFFFFFFF, p & M32, st=st, cond=cond, tag="F:btst_f5"))
    # results 0 and nonzero (the v0.15 sz value differs, v0.16 unknown either way)
    for op, x, y in (("lshift_r", 0, 3), ("lshift_r", 1, (-1) & M32), ("ashift_r", 1, (-1) & M32), ("rot_r", 0, 5),
                     ("bclr_r", 1, 0), ("bset_r", 0, 0), ("btgl_r", 1, 0), ("fext_r", 0xF, g13.spec(4, 4)),
                     ("fdep_r", 0, g13.spec(0, 8))):
        rows.append(sh(op, x, y, st=0, tag="F:zero_result"))
        rows.append(sh(op, x, y, st=SZ, tag="F:zero_result"))
    return rows


def coverage_rows(seed):
    return [op_row(r) for r in cov_ssfr(seed) + cov_z() + cov_f()]


# ------------------------------------------------------------------ the v0.15 slice

def outcome(row):
    return {k: row[k] for k in ROW_OUT}


def v15_rows(seed):
    """Rows of oracle/v15/ops.json under v0.16 (none is ambiguous after R16-1): every changed row; unchanged rows: the first of
    each v0.15 tag plus one in SAMPLE_ONE_IN drawn with SplitMix64(seed ^ SAMPLE_XOR), in file order."""
    data = json.loads(V15_FILE.read_text(encoding="utf-8"))
    rng = SplitMix64(seed ^ SAMPLE_XOR)
    tags = set()
    rows = []
    for r in data["rows"]:
        inp = {k: r[k] for k in ROW_IN}
        inp["tag"] = "v15:" + r["tag"]
        pick = rng.below(SAMPLE_ONE_IN) == 0               # drawn for every row, so the stream is fixed
        try:
            row = op_row(inp)
        except v16.Ambiguous:
            continue
        if outcome(row) != outcome(r) or r["tag"] not in tags or pick:
            rows.append(row)
        tags.add(r["tag"])
    return rows


# ------------------------------------------------------------------ programs

W = v16.word
P0 = g13.P0
SUB = P0 + 0x10
enc_state, dec_state, dec_pm, prog = g13.enc_state, g13.dec_state, g13.dec_pm, g13.prog
base_machine = g13.base_machine
PROG_IN = g15.PROG_IN


def prog_row(inp):
    pm = dec_pm(inp["pm"])
    M = dec_state(inp["state_in"], pm)
    e, steps, pc = v16.run(M, int(inp["stop_pc"], 16), inp["max_steps"])
    return dict(inp, status=e, steps=steps, pc=h6(pc), state_out=enc_state(M))


def v15_programs():
    data = json.loads(V15_FILE.read_text(encoding="utf-8"))
    return [dict({k: p[k] for k in PROG_IN}, tag="v15:" + p["tag"]) for p in data["programs"]]


ADD = dict(rn=2, rx=2, ry=3)
SSFR_OPS = dict(rn=2, rx=3, ry=5)
# reader forms at address a (P0 + 1, or P0 + 2 after an extra word): name -> (word(cond, a), stack_in)
READERS = {
    "compute": (lambda c, a: W(op="add_i32", cond=c, **ADD), []),
    "ssfr": (lambda c, a: W(op="mul_ssfr", cond=c, **SSFR_OPS), []),
    "shifter": (lambda c, a: W(op="lshift_r", cond=c, rn=4, rx=3, ry=6), []),
    "shifter_i": (lambda c, a: W(op="rot_i", cond=c, rn=4, rx=3, imm=4), []),
    "dm_load": (lambda c, a: W(op="dm_load_post", cond=c, rn=2, ireg=1, mreg=1), []),
    "dm_store": (lambda c, a: W(op="dm_store_post", cond=c, rn=3, ireg=1, mreg=1), []),
    "jump": (lambda c, a: W(op="jump", cond=c, imm=a + 4), []),
    "jump_db": (lambda c, a: W(op="jump", cond=c, imm=a + 5, delayed=True), []),
    "jump_pc": (lambda c, a: W(op="jump_pc", cond=c, imm=4), []),
    "jump_pc_db": (lambda c, a: W(op="jump_pc", cond=c, imm=5, delayed=True), []),
    "call": (lambda c, a: W(op="call", cond=c, imm=SUB), []),
    "call_db": (lambda c, a: W(op="call", cond=c, imm=SUB, delayed=True), []),
    "call_pc": (lambda c, a: W(op="call_pc", cond=c, imm=SUB - a), []),
    "call_pc_db": (lambda c, a: W(op="call_pc", cond=c, imm=SUB - a, delayed=True), []),
    "jump_pc6": (lambda c, a: W(op="jump_pc6", cond=c, imm=4), []),
    "jump_pc6_cop": (lambda c, a: W(op="jump_pc6", cond=c, imm=4, cop="add_i32", **ADD), []),
    "jump_pc6_else": (lambda c, a: W(op="jump_pc6", cond=c, imm=4, cop="mul_ssfr", **SSFR_OPS, **{"else": True}),
                      []),
    "jump_pc6_db": (lambda c, a: W(op="jump_pc6", cond=c, imm=5, delayed=True), []),
    "call_pc6": (lambda c, a: W(op="call_pc6", cond=c, imm=SUB - a), []),
    "call_pc6_db_else": (lambda c, a: W(op="call_pc6", cond=c, imm=SUB - a, delayed=True, cop="add_i32", **ADD,
                                        **{"else": True}), []),
    "rts": (lambda c, a: W(op="rts", cond=c), [P0 + 5]),
    "rts_db": (lambda c, a: W(op="rts", cond=c, delayed=True), [P0 + 6]),
    "rts_else": (lambda c, a: W(op="rts", cond=c, cop="add_i32", **ADD, **{"else": True}), [P0 + 5]),
}
READER_NAMES = tuple(READERS)


def z_regs(x, p):
    """R0 = x, R1 = p, R2 = 0x100, R3 = 5 * 2^15, R5 = 2^15 (R3 * R5 SSFR = the 2.5 LSB tie), R6 = 1,
    R7 = 1.5 (float), R8..R15 = 0 (markers)."""
    r = [0] * 16
    r[0], r[1], r[2], r[3], r[5], r[6], r[7] = x, p, 0x100, 5 * L, L, 1, ONE5
    return r


def z_pm(btst, p, reader_of, extra=None):
    """P0: btst (or `btst` as a word), [P0 + 1: extra], reader, markers R(8 + k) += R6 at P0 + 2 ... P0 + 7 (after
    the reader), the subroutine at SUB (R14 += R6; RTS)."""
    pm = {}
    a = P0
    if btst == "btst_r":
        pm[a] = W(op="btst_r", rx=0, ry=1)
    elif btst == "btst_i":
        pm[a] = W(op="btst_i", rx=0, imm=p)
    else:
        pm[a] = btst
    a += 1
    if extra is not None:
        pm[a] = extra
        a += 1
    pm[a] = reader_of(a)
    for k in range(2, 8):
        pm[a + k - 1] = W(op="add_i32", rn=8 + k - 2, rx=8 + k - 2, ry=6)
    pm[SUB] = W(op="add_i32", rn=14, rx=14, ry=6)
    pm[SUB + 1] = W(op="rts")
    return pm, a + 7


def z_prog(tag, btst, p, x, name, cond, status=0, unknown=0, extra=None):
    word_of, stack = READERS[name]
    pm, stop = z_pm(btst, p, lambda a: word_of(cond, a), extra)
    M = base_machine(pm, z_regs(x, p), status=status, unknown=unknown, pc_stack=list(stack), dm={BUF: 0x64})
    return prog(tag, M, stop, 24)


def x_for(rng, p, bit):
    x = rng.below(TWO32)
    if p < 32:
        x = (x | (1 << p)) if bit else (x & ~(1 << p))
    return x


def z_programs(seed):
    rng = SplitMix64(seed ^ BTST_XOR)
    out = []
    n = len(READER_NAMES)
    # every count 0..127, btst_r and btst_i, seeded x; reader and condition cycle
    for kind, off in (("btst_r", 0), ("btst_i", 7)):
        for p in range(128):
            j = p + off
            name = READER_NAMES[j % n]
            cond = SZC[(j // n + (kind == "btst_i")) % 2]
            x = x_for(rng, p, rng.below(2))
            out.append(z_prog(f"Z:count:{kind}", kind, p, x, name, cond, status=rng.below(ALL + 1) & ~(SZ | SV | SS),
                              unknown=0))
    # every reader x both conditions x sz 0 / 1, at counts 0, 31, 32, 127 (btst_r) and 5, 100 (btst_i)
    for kind, p in (("btst_r", 0), ("btst_r", 31), ("btst_r", 32), ("btst_r", 127), ("btst_i", 5), ("btst_i", 100)):
        for name in READER_NAMES:
            for cond in SZC:
                for bit in ((0, 1) if p < 32 else (0,)):
                    out.append(z_prog("Z:cross", kind, p, x_for(rng, p, bit), name, cond, unknown=SV | SS))
    # R16-1: btst_r with p outside 0..127 (F5, sz = 1 known) followed by an SZ reader
    for p in F5_COUNTS:
        names = READER_NAMES if p in (-1, 128) else ("compute", "jump", "call", "rts", "dm_load", "jump_pc6_cop")
        for name in names:
            for cond in SZC:
                out.append(z_prog("Z:f5", "btst_r", p & M32, rng.below(TWO32), name, cond, unknown=SZ))
    # sz unknown: another shifter op between (written or not by a condition), or unknown at entry
    for name in READER_NAMES:
        for cond in SZC:
            out.append(z_prog("Z:unknown:shift", "btst_r", 4, 0x10, name, cond,
                              extra=W(op="lshift_r", rn=4, rx=3, ry=6)))
            out.append(z_prog("Z:unknown:entry", W(op="add_i32", rn=12, rx=12, ry=6), 0, 0, name, cond,
                              unknown=SZ | AZ))
    for extra_cond, x in (("sz", 0x10), ("sz", 0), ("not_sz", 0x10), ("not_sz", 0)):
        for name in ("compute", "jump_pc6_cop", "call", "rts_else", "dm_load"):
            for cond in SZC:
                out.append(z_prog("Z:cond_shift", "btst_r", 4, x, name, cond,
                                  extra=W(op="rot_r", cond=extra_cond, rn=4, rx=3, ry=6)))
    # sz stays known across ops that do not write it
    for name in ("compute", "call_pc", "rts"):
        for cond in SZC:
            out.append(z_prog("Z:keep", "btst_i", 9, 0x200, name, cond, extra=W(op="add_f32", rn=11, rx=7, ry=7)))
            out.append(z_prog("Z:keep", "btst_i", 9, 0x200, name, cond,
                              extra=W(op="dm_store_post", rn=3, ireg=1, mreg=1)))
    # DO UNTIL SZ / NOT SZ: unsupported at the DO; DO UNTIL EQ with a btst in the body (control)
    for t in SZC:
        pm = {P0: W(op="btst_i", rx=0, imm=3), P0 + 1: W(op="do_until", imm=3, cond=t), P0 + 2: W(), P0 + 3: W(),
              P0 + 4: W()}
        out.append(prog("Z:do_until", base_machine(pm, z_regs(0, 3), unknown=0), P0 + 5, 10))
    pm = {P0: W(op="do_until", imm=3, cond="eq"), P0 + 1: W(op="btst_r", rx=0, ry=1),
          P0 + 2: W(op="add_i32", rn=15, rx=15, ry=6), P0 + 3: W(op="add_i32", cond="sz", rn=12, rx=12, ry=6)}
    out.append(prog("Z:do_body", base_machine(pm, z_regs(0x10, 4), unknown=0, status=AZ), P0 + 4, 10))
    # R15-5 at 0xFFFFFF: a nondelayed branch on sz known true is waived; false and unknown give bad_address
    top = 0xFFFFFF
    for w in (W(op="jump_pc6", cond="sz", imm=0x3F), W(op="jump_pc6", cond="not_sz", imm=0x3F, cop="add_i32", **ADD),
              W(op="jump", cond="sz", imm=P0), W(op="call", cond="not_sz", imm=P0), W(op="add_i32", cond="sz", **ADD),
              W(op="jump", cond="sz", imm=P0, delayed=True)):
        for st, u in ((SZ, 0), (0, 0), (0, SZ)):
            M = base_machine({top: w, P0: W()}, z_regs(0, 0), pc=top, status=st, unknown=u)
            out.append(prog("Z:r15_5", M, 0xFFFFFFF, 2))
    # in a delay slot / inside a loop: bad_sequence / unsupported_state before the condition
    pm = {P0: W(op="jump", imm=P0 + 8, delayed=True), P0 + 1: W(op="jump", cond="sz", imm=P0)}
    for u in (0, SZ):
        out.append(prog("Z:slot", base_machine(pm, z_regs(0, 0), unknown=u, status=0), P0 + 8, 6))
    pm = {P0: W(op="do_lce", imm=3, count=2), P0 + 1: W(op="call", cond="sz", imm=SUB), P0 + 2: W(), P0 + 3: W()}
    for u in (0, SZ):
        out.append(prog("Z:loop", base_machine(pm, z_regs(0, 0), unknown=u, status=0), P0 + 4, 10))
    # stack edges: rts with an empty stack, call with 28 entries (taken and not taken)
    for name, stack in (("rts", []), ("call", [P0] * 28)):
        for st in (SZ, 0):
            word_of, _ = READERS[name]
            pm, stop = z_pm(W(op="add_i32", rn=12, rx=12, ry=6), 0, lambda a: word_of("sz", a))
            out.append(prog("Z:stack", base_machine(pm, z_regs(0, 0), status=st, unknown=0, pc_stack=stack), stop, 24))
    return out


def programs(seed):
    return [prog_row(p) for p in v15_programs() + z_programs(seed)]


# ------------------------------------------------------------------ words (the oracle's own encoder)

def word_rows():
    out = []
    for form, text, w, dec, ins in enc.words():
        out.append({"form": form, "text": text, "word": f"{w:012x}", "decode": dec,
                    "ins": None if ins is None else g13.enc_word(ins)})
    return out


# ------------------------------------------------------------------ drawn rows

DRAW_KINDS = ("ssfr", "szcond", "shift", "v15")
COND_OPS_FAM = ("v3", "v8", "mf", "shifter")


def set_sz(inp, rng):
    """Put sz in a drawn state (1 / 0 / unknown) in a row input."""
    st = int(inp["status_in"], 16) & ~SZ
    unk = [f for f in inp["in"]["unknown"] if f != "sz"]
    c = rng.below(3)
    if c == 0:
        st |= SZ
    elif c == 2:
        unk = unk + ["sz"]
    inp = dict(inp, status_in=h6(st), **{"in": dict(inp["in"], unknown=v16.names(v16.mask_of(unk)))})
    return inp


def draw_row(rng, kind):
    st, u = g13.draw_state(rng)
    mode1 = (Z, Z, CARD, D)[rng.below(4)]
    if kind == "ssfr":
        c = rng.below(4)
        if c == 0:                                         # a tie
            odd = rng.below(1 << 15) * 2 + 1
            s = rng.below(31 - odd.bit_length() + 1)
            x, y = odd << s, 1 << (30 - s)
        elif c == 1:                                       # region c
            x = rng.between(1, (1 << 31) - 1)
            y = rng.between(1, max(1, ((1 << 31) - 1) // x))
        else:
            x, y = rng.below(TWO32), rng.below(1 << rng.between(1, 32))
        x, y = (x if rng.below(2) else -x) & M32, (y if rng.below(2) else -y) & M32
        cond = "always" if rng.below(2) else (v16.TERMS + SZC)[rng.below(8)]
        return ssfr_mk(x, y, cond=cond, mode1=mode1, st=st, unk=u, tag="draw")
    if kind == "szcond":
        while True:
            inp = g15.draw_row(rng, g15.DRAW_KINDS[rng.below(len(g15.DRAW_KINDS))])
            fam = v16.v11.family(inp["op"])
            if fam in COND_OPS_FAM or inp["op"] in ("dm_load_post", "dm_store_post"):
                break
        inp = dict(inp, cond=SZC[rng.below(2)])
        return set_sz(inp, rng)
    if kind == "shift":
        inp = g13.draw_row(rng, ("shift", "bit", "field")[rng.below(3)])
        return set_sz(inp, rng)
    return g15.draw_row(rng, g15.DRAW_KINDS[rng.below(len(g15.DRAW_KINDS))])


def gen(seed, count):
    rows = hand_rows() + coverage_rows(seed) + v15_rows(seed)
    seen = {json.dumps([r[k] for k in ROW_IN[2:]], sort_keys=True) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR)
    out = []
    while len(out) < count:
        inp = draw_row(rng, DRAW_KINDS[len(out) % len(DRAW_KINDS)])
        key = json.dumps([inp[k] for k in ROW_IN[2:]], sort_keys=True)
        if key in seen:
            continue
        try:
            row = op_row(inp)
        except v16.Ambiguous:
            continue
        seen.add(key)
        out.append(row)
    return rows + out, programs(seed), word_rows()


def generate(seed, count):
    if isinstance(seed, bool) or not (0 <= seed <= M64):
        raise ValueError("seed must be in [0, 2^64)")
    if not (0 <= count <= MAX_COUNT):
        raise ValueError(f"count must be in [0, {MAX_COUNT}]")
    return gen(seed, count)


def render(rows, progs, words):
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows)
    pbody = ",\n".join(json.dumps(p, separators=(",", ":")) for p in progs)
    wbody = ",\n".join(json.dumps(w, separators=(",", ":")) for w in words)
    return ('{"schema":"' + SCHEMA + '","mode":"' + MODE + '","rows":[\n' + body + '],"programs":[\n' + pbody
            + '],"words":[\n' + wbody + "]}\n")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--count", type=int, required=True)
    a = p.parse_args(argv)
    try:
        text = render(*generate(a.seed, a.count))
    except ValueError as e:
        p.error(str(e))
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
