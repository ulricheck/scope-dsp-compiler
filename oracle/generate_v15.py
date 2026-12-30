#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.15 (include/lab/DOMAIN_V15.md, D-046).

Usage:
  python3 -I -B oracle/generate_v15.py --seed 21515 --count 512 > ops.json

lab.v15ops.v1 = lab.v14ops.v1 (same keys, row and program encodings) with the
expected results of v0.15 (H1: the written overflowing product). Sections:
- rows: hand (asserted; the DOMAIN_V15 OBS cells and HYP neighbours), H1
  coverage (section 4: each op, sign pair and prior STKY state), the rule-4
  boundary on both sides (exact rational arithmetic), consumers of the +-Inf
  register, nc (neighbours that keep their v0.14 outcome: discarded products,
  RND32 = 1, ALU part out of domain, non-overflowing products), the v0.14 slice
  (rows of oracle/v14/ops.json under v0.15, tag "v14:<tag>": every row whose
  outcome changes, plus a seeded regression sample of the unchanged rows), then
  `count` drawn rows.
- programs: every lab.v14ops.v1 program under v0.15 (tag "v14:<tag>"), then
  H1 inside programs (tag "H:*").
Schema, sections, seed and readings: oracle/ORACLE.md, "Contract v0.15".
"""
import argparse
import json
import sys
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_v12 as g12  # noqa: E402
import generate_v13 as g13  # noqa: E402
import generate_v14 as g14  # noqa: E402
import v15_exact as v15  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

SCHEMA, MODE = "lab.v15ops.v1", "v15-ops"
SEED_XOR = 0x5631_3500_0000_0000                  # "V15": the drawn rows (not the v3-v14 streams)
SAMPLE_XOR = 0x5631_3553_0000_0000                # "V15S": the regression sample of unchanged v0.14 rows
BOUND_XOR = 0x5631_3542_0000_0000                 # "V15B": the drawn boundary significands
SAMPLE_ONE_IN = 8
V14_FILE = HERE / "v14" / "ops.json"
M32, SIGN, TWO32 = 0xFFFFFFFF, 0x80000000, 1 << 32
ALL, B = v15.ALL, v15.B
Z, D, CARD = g12.Z, g12.D, g12.CARD
ROW_IN, ROW_OUT = g12.ROW_IN, g12.ROW_OUT
NUM = g12.NUM
h8, h2, h6 = g12.h8, g12.h2, g12.h6
ok, err, check = g12.ok, g12.err, g12.check
ONE, ONE5, TWO, NEG_ONE, BIG = g12.ONE, g12.ONE5, g12.TWO, g12.NEG_ONE, g12.BIG
mk, mf_row = g13.mk, g12.mf_row
BUF, RW, dag3 = g13.BUF, g13.RW, g12.dag3
AF, AZ, AN, MN, MV = B["af"], B["az"], B["an"], B["mn"], B["mv"]
MOS, MVS, MUS, MIS = B["mos"], B["mvs"], B["mus"], B["mis"]
NBIG = BIG | SIGN                                  # -1e38
PINF, NINF = 0x7F800000, 0xFF800000
MAXF = (0x7F7FFFFF, 0xFF)                          # the largest finite F40
H1_OPS = v15.H1_OPS
MF_OPS = H1_OPS[1:]


# ------------------------------------------------------------------ op rows

def op_row(inp):
    """Full row: inputs plus the v15 primary's outcome."""
    row = {k: inp[k] for k in ROW_IN}
    ins, m = g12.machine(inp)
    try:
        out = v15.execute(ins, m)
    except v15.Rejected as e:
        row.update(status=e.error, computed=None, result=None, dag_out=None, dm_out=None, status_out=None)
        return row
    res = {}
    for k in sorted(out["result"]):
        r, x = out["result"][k]
        res[f"R{k}"], res[f"X{k}"] = h8(r), h2(x)
    res["unknown"] = v15.names(out["unknown"])
    row.update(status="ok", computed=out["computed"], result=res,
               dag_out={k: h8(v) for k, v in out["dag_out"].items()},
               dm_out={h8(a): h8(v) for a, v in sorted(out["dm_out"].items())}, status_out=h6(out["status"]))
    return row


def mul(xm, ym, rn=9, rx=0, ry=4, **kw):
    """mul_f32: F[rn] = F[rx] * F[ry]."""
    regs = {rx: xm, ry: ym}
    return mk("mul_f32", regs, rn=rn, rx=rx, ry=ry, **kw)


def mfw(op, xm, ym, **kw):
    """The OBS form F9 = F0 * F4, F10 = F8 + F12 (mf_mul_addsub: F11 = F8 - F12); product written."""
    kw.setdefault("rn", 9)
    kw.setdefault("ra", 10)
    kw.setdefault("rs", 11)
    xa, ya = kw.pop("xa", ONE), kw.pop("ya", ONE)
    mode1, tag = kw.pop("mode1", Z), kw.pop("tag", "x")
    return mf_row(op, xm, ym, xa, ya, mode1, tag, **kw)


HAND = [
    # OBS t4_mvw / t5_mvw: F9 = F0 * F4, F10 = F8 + F12 (mf_mul_add, product written), F8 = F12 = 1.0
    (mfw("mf_mul_add", BIG, BIG), ok({9: (PINF, 0), 10: (TWO, 0)}, AF | MV | MVS),
     "H1: 1e38 * 1e38 written: +Inf, mn = 0, mv = 1, mvs 0 -> 1, F10 = 2.0 (OBS t5_mvw pos)"),
    (mfw("mf_mul_add", BIG, NBIG), ok({9: (NINF, 0), 10: (TWO, 0)}, AF | MN | MV | MVS),
     "H1: 1e38 * -1e38 written: -Inf, mn = 1 (OBS; mvs HYP)"),
    (mfw("mf_mul_add", NBIG, BIG), ok({9: (NINF, 0), 10: (TWO, 0)}, AF | MN | MV | MVS),
     "H1: -1e38 * 1e38 written: -Inf, mn = 1 (OBS; mvs HYP)"),
    (mfw("mf_mul_add", NBIG, NBIG), ok({9: (PINF, 0), 10: (TWO, 0)}, AF | MV | MVS),
     "H1: -1e38 * -1e38 written: +Inf, mn = 0 (OBS; mvs HYP)"),
    (mfw("mf_mul_add", BIG, BIG, st=MVS), ok({9: (PINF, 0), 10: (TWO, 0)}, AF | MV | MVS),
     "H1: mvs already 1 stays 1"),
    # OBS t5_mvx: F9 = F0 * F4 (mul_f32)
    (mul(BIG, BIG, st=MVS), ok({9: (PINF, 0)}, MV | MVS), "H1: mul_f32 1e38 * 1e38: +Inf, mv = 1 (OBS t5_mvx)"),
    (mul(BIG, NBIG, st=MVS), ok({9: (NINF, 0)}, MN | MV | MVS),
     "H1: mul_f32 1e38 * -1e38: -Inf, mn = 1 (OBS t5_mvx)"),
    (mul(BIG, BIG), ok({9: (PINF, 0)}, MV | MVS), "H1: mul_f32, mvs 0 -> 1 (HYP)"),
    (mul(NBIG, NBIG, st=AZ | AN | AF | MUS), ok({9: (PINF, 0)}, AZ | AN | AF | MV | MVS | MUS),
     "H1: mul_f32 leaves the ALU flags and mus alone"),
    (mul(BIG, NBIG, st=MOS | MIS, unk=["mus"]), ok({9: (NINF, 0)}, MOS | MIS | MN | MV | MVS, ["mus"]),
     "H1: mos, mis 1 unchanged; mus unknown stays unknown"),
    (mul(BIG, BIG, unk=["mn", "mv", "mu", "mi", "mvs"]), ok({9: (PINF, 0)}, MV | MVS),
     "H1: overwrites unknown mn mv mu mi; mvs unknown -> 1"),
    (mul(BIG, BIG, rn=0, rx=0, ry=0), ok({0: (PINF, 0)}, MV | MVS), "H1: F0 = F0 * F0"),
    # mf_mul_sub / mf_mul_addsub (HYP: the same multiplier result and flags)
    (mfw("mf_mul_sub", BIG, NBIG, ya=ONE5), ok({9: (NINF, 0), 10: (0xBF000000, 0)}, AF | AN | MN | MV | MVS),
     "H1: mf_mul_sub: -Inf, F10 = 1 - 1.5 (HYP)"),
    (mfw("mf_mul_addsub", NBIG, NBIG), ok({9: (PINF, 0), 10: (TWO, 0), 11: (0, 0)}, AF | AZ | MV | MVS),
     "H1: mf_mul_addsub: +Inf, F10 = 2, F11 = +0 (HYP)"),
    # boundary (rule 4, HYP rounding): exact values
    (mul((0x7F000000, 0), (0x3FFFFFFF, 0xFF)), ok({9: MAXF}, 0), "boundary: 2^127 * (2 - 2^-31) = largest finite"),
    (mul((0x7F000000, 0), TWO), ok({9: (PINF, 0)}, MV | MVS), "boundary: 2^127 * 2 = 2^128 overflows"),
    (mul((0x5F800000, 0), (0x5F800000, 0)), ok({9: (PINF, 0)}, MV | MVS), "boundary: 2^64 * 2^64 overflows"),
    (mul((0x5F800000, 0), (0x5F000000, 0)), ok({9: (0x7F000000, 0)}, 0), "boundary: 2^64 * 2^63 = 2^127"),
    # not changed
    (mfw("mf_mul_add", BIG, BIG, mode1=D), err(NUM), "not changed: RND32 = 1 written overflow"),
    (mul(BIG, BIG, mode1=D), err(NUM), "not changed: RND32 = 1 mul_f32 overflow"),
    (mfw("mf_mul_add", BIG, NBIG, rn=10), ok({10: (TWO, 0)}, AF | MN | MV | MVS),
     "not changed: product discarded (rn = ra): G3"),
    (mfw("mf_mul_addsub", BIG, NBIG, rn=11), ok({10: (TWO, 0), 11: (0, 0)}, AF | AZ | MN | MV | MVS),
     "not changed: product discarded (rn = rs): G3"),
    (mfw("mf_mul_add", BIG, BIG, xa=(PINF, 0)), err(NUM), "not changed: the ALU part reads +Inf"),
    (mul((PINF, 0), ONE), err(NUM), "consumer: a float read of +Inf"),
    (mk("pass_i32", {9: PINF}, rn=1, rx=9), ok({1: (PINF, 0)}, 0), "consumer: an integer read of +Inf"),
    (mk("dm_store_post", {9: NINF}, rn=9, ireg=1, mreg=1, dag_in=dag3(BUF, 1, 0), regions=RW),
     ok({}, 0, [], {BUF: NINF}), "consumer: DM store of -Inf writes 0xFF800000"),
    (mul(0x7E800000, 0x40000000), ok({9: (0x7F000000, 0)}, 0), "not changed: 2^126 * 2 is finite"),
]


def hand_rows():
    rows = []
    for idx, (inp, exp, note) in enumerate(HAND):
        row = op_row(dict(inp, tag="hand"))
        check(idx, note, row, exp)
        rows.append(row)
    return rows


# ------------------------------------------------------------------ coverage (DOMAIN_V15 section 4)

H1_PAIRS = g14.G3_PAIRS                           # products that overflow every format, each sign pair
hi = g14.hi


def h1_states():
    """Prior (status, unknown): mvs, mus, mis 0 / 1 / unknown, mos 0 / 1 / unknown, MUL ASTAT set or unknown."""
    return g14.g3_states() + ((MOS, 0), (0, MOS), (MOS | MVS | MUS | MIS, 0))


def h1_tag(xm, ym):
    return "H1:" + ("neg" if (hi(xm) ^ hi(ym)) & SIGN else "pos")


def cov_h1():
    rows = []
    for mode1 in (Z, CARD, D):
        for op in H1_OPS:
            for xm, ym in H1_PAIRS:
                tag = "nc:rnd32_1" if mode1 == D else h1_tag(xm, ym)
                for st, u in (h1_states() if mode1 != D else h1_states()[:2]):
                    if op == "mul_f32":
                        rows.append(mul(xm, ym, mode1=mode1, st=st, unk=u, tag=tag))
                    else:
                        rows.append(mf_row(op, xm, ym, ONE, ONE5, mode1, tag, st=st, unk=u, rn=1))
    # other written destinations: an operand register of the multiplier or of the ALU part
    for op in MF_OPS:
        for rn in (0, 4, 8, 12, 15):
            for xm, ym in ((BIG, NBIG), (NBIG, NBIG)):
                rows.append(mf_row(op, xm, ym, ONE, ONE5, Z, h1_tag(xm, ym), rn=rn))
    for rn, rx, ry in ((0, 0, 4), (4, 0, 4), (15, 3, 3), (2, 7, 2)):
        for xm, ym in ((BIG, NBIG), (BIG, BIG)):
            regs_same = rx == ry
            rows.append(mul(xm, xm if regs_same else ym, rn=rn, rx=rx, ry=ry, tag=h1_tag(xm, xm if regs_same else ym)))
    # with a true condition (the condition decides before the product)
    for cond, st in (("eq", AZ), ("ge", 0), ("lt", AN | AF)):
        rows.append(mul(BIG, NBIG, cond=cond, st=st, tag="H1:neg"))
        rows.append(mf_row("mf_mul_add", BIG, BIG, ONE, ONE5, Z, "H1:pos", cond=cond, st=st, rn=1))
    for cond, st in (("eq", 0), ("lt", 0)):
        rows.append(mul(BIG, NBIG, cond=cond, st=st, tag="nc:cond_false"))
        rows.append(mf_row("mf_mul_add", BIG, BIG, ONE, ONE5, Z, "nc:cond_false", cond=cond, st=st, rn=1))
    return rows


def cov_nc():
    rows = []
    for mode1 in (Z, CARD):
        for op in MF_OPS:
            for rn in [9] + ([10] if op == "mf_mul_addsub" else []):          # m = a, m = s: G3
                for xm, ym in H1_PAIRS[:4]:
                    for st, u in ((0, 0), (MVS | MUS, 0), (0, MVS | MIS)):
                        rows.append(mf_row(op, xm, ym, ONE, ONE5, mode1, "nc:discarded", st=st, unk=u, rn=rn))
            # the ALU part out of the domain: still rejected (an Inf / -0 operand, a tiny or overflowing sum)
            big_sum = (0x7F7FFFFF, 0xFF7FFFFF if op == "mf_mul_sub" else 0x7F7FFFFF)   # the sum / difference overflows
            tiny = (0x00800000, 0x00800001 if op == "mf_mul_sub" else 0x80800001)      # the result is tiny
            for xa, ya in (((PINF, 0), ONE), (ONE, (NINF, 0)), (SIGN, ONE), big_sum, tiny):
                rows.append(mf_row(op, BIG, NBIG, xa, ya, mode1, "nc:alu_outside", rn=1))
            for xm, ym in ((ONE, NEG_ONE), (NBIG, ONE), (0x5E000000, 0xDE000000), (NEG_ONE, 0), (0, NEG_ONE)):
                rows.append(mf_row(op, xm, ym, ONE, ONE5, mode1, "nc:no_overflow", rn=1))
        for xm, ym in ((ONE, NEG_ONE), (NBIG, ONE), (0x5E000000, 0xDE000000), (NEG_ONE, 0), (0, NEG_ONE),
                       (0x00800000, 0x00800000), ((PINF, 0), ONE), (ONE, (NINF, 0)), (SIGN, BIG), ((0, 1), BIG)):
            rows.append(mul(xm, ym, mode1=mode1, tag="nc:mul_f32"))
    return rows


# --- the rule-4 boundary, exact

LIMIT = Fraction((1 << 33) - 1) * Fraction(2) ** 95      # |e| >= LIMIT  <=>  |RN_32(e)| > the largest finite F40
P_TIE = ((1 << 33) - 1) << 30                            # sa * sb at e = LIMIT when Ea + Eb = 127
SPLITS = ((64, 63), (127, 0), (0, 127), (100, 27))       # Ea + Eb = 127: the band where the boundary lies


def value(sig, E):
    return Fraction(sig) * Fraction(2) ** (E - 31)


def reg_of(neg, E, sig):
    return v15.v11.encode(neg, E, sig, 32)


def boundary_sigs(seed):
    """Significand pairs (sa, sb_finite, sb_overflow): sa * sb_overflow >= P_TIE > sa * sb_finite."""
    sas = [(1 << 31) + 1, (1 << 31) + 3, 0xB504F333, 0xB504F334, 0xC0000000, 0xFFFFFFFF, 0xFFFFFFFE, 0xE0000001,
           599479 << 12]
    rng = SplitMix64(seed ^ BOUND_XOR)
    while len(sas) < 16:
        sa = (1 << 31) + 2 + rng.below((1 << 31) - 2)
        if sa not in sas:
            sas.append(sa)
    out = []
    for sa in sas:
        sb = -(-P_TIE // sa)                              # ceil
        if not (1 << 31) < sb < (1 << 32):
            raise AssertionError("boundary significand out of range")
        out.append((sa, sb - 1, sb))
    return out


def boundary_rows(seed):
    rows = []
    for j, (sa, sbf, sbo) in enumerate(boundary_sigs(seed)):
        ea, eb = SPLITS[j % len(SPLITS)]
        for side, sb in (("finite", sbf), ("overflow", sbo)):
            e = value(sa, ea) * value(sb, eb)
            if (e >= LIMIT) != (side == "overflow"):
                raise AssertionError("boundary side")
            for k, (na, nb) in enumerate(((0, 0), (0, 1), (1, 0), (1, 1))):
                xm, ym = reg_of(na, ea, sa), reg_of(nb, eb, sb)
                op = H1_OPS[(j + k) % 4]
                tag = f"bound:{side}"
                st, u = ((0, 0), (MVS, 0), (MUS | MIS, 0), (0, MVS))[(j + k) % 4]
                if op == "mul_f32":
                    rows.append(mul(xm, ym, st=st, unk=u, tag=tag))
                else:
                    rows.append(mf_row(op, xm, ym, ONE, ONE5, Z, tag, st=st, unk=u, rn=1))
                    rows.append(mf_row(op, xm, ym, ONE, ONE5, Z, f"nc:bound_discarded_{side}", st=st, unk=u, rn=9))
            rows.append(mul(reg_of(0, ea, sa), reg_of(1, eb, sb), mode1=D, tag="nc:rnd32_1"))
    # 2^k splits of exact values around the largest finite F40 and 2^128
    for ea in (0, 1, 64, 126, 127):
        eb = 127 - ea
        for sa, sb, side in (((1 << 31), (1 << 32) - 1, "finite"), ((1 << 31) + 1, (1 << 32) - 1, "overflow")):
            for na, nb in ((0, 0), (1, 0)):
                rows.append(mul(reg_of(na, ea, sa), reg_of(nb, eb, sb), tag=f"bound:{side}"))
        if ea < 127:
            rows.append(mul(reg_of(0, ea + 1, 1 << 31), reg_of(1, eb, (1 << 31)), tag="bound:overflow"))  # -2^128
    # the exact tie between the largest finite F40 and 2^128: rounds to even (2^128), overflows
    sa, sb = 599479 << 12, 14329 << 18
    if sa * sb != P_TIE:
        raise AssertionError("tie factors")
    for na, nb in ((0, 0), (0, 1), (1, 0), (1, 1)):
        for op in H1_OPS:
            xm, ym = reg_of(na, 64, sa), reg_of(nb, 63, sb)
            if op == "mul_f32":
                rows.append(mul(xm, ym, tag="bound:tie"))
            else:
                rows.append(mf_row(op, xm, ym, ONE, ONE5, Z, "bound:tie", rn=1))
        rows.append(mul(reg_of(na, 64, sa), reg_of(nb, 63, sb - 1), tag="bound:finite"))
    return rows


# --- consumers of the +-Inf register

def consumer_rows():
    rows = []
    for w in (PINF, NINF):
        for op in ("add_f32", "sub_f32", "mul_f32", "min_f32", "comp_f32"):
            rows.append(mk(op, {9: w, 8: ONE}, rn=1, rx=9, ry=8, tag="C:float_read"))
            rows.append(mk(op, {9: w, 8: ONE}, rn=1, rx=8, ry=9, tag="C:float_read"))
        for op in ("pass_f32", "abs_f32", "neg_f32", "fix_f32", "trunc_f32"):
            rows.append(mk(op, {9: w}, rn=1, rx=9, tag="C:float_read"))
        for op in MF_OPS:
            rows.append(mf_row(op, w, ONE, ONE, ONE5, Z, "C:float_read", rn=1))
            rows.append(mf_row(op, ONE, ONE, w, ONE5, Z, "C:float_read", rn=1))
        for op in ("pass_i32", "not_i32", "float_i32"):
            rows.append(mk(op, {9: w}, rn=1, rx=9, tag="C:int_read"))
        for op in ("add_i32", "and_i32", "or_i32"):
            rows.append(mk(op, {9: w, 8: 1}, rn=1, rx=9, ry=8, tag="C:int_read"))
        rows.append(mk("lshift_r", {9: w, 8: 1}, rn=1, rx=9, ry=8, tag="C:int_read"))
        for ln, i in ((0, BUF), (4, BUF + 3)):
            rows.append(mk("dm_store_post", {9: w}, rn=9, ireg=1, mreg=1, dag_in=dag3(i, 1, ln), regions=RW,
                           tag="C:store"))
    return rows


def coverage_rows(seed):
    return [op_row(r) for r in cov_h1() + cov_nc() + boundary_rows(seed) + consumer_rows()]


# ------------------------------------------------------------------ the v0.14 slice

def outcome(row):
    return {k: row[k] for k in ROW_OUT}


def v14_rows(seed):
    """Rows of oracle/v14/ops.json under v0.15: every changed row; unchanged rows: the first of each v0.14 tag
    plus one in SAMPLE_ONE_IN drawn with SplitMix64(seed ^ SAMPLE_XOR), in file order."""
    data = json.loads(V14_FILE.read_text(encoding="utf-8"))
    rng = SplitMix64(seed ^ SAMPLE_XOR)
    tags = set()
    rows = []
    for r in data["rows"]:
        inp = {k: r[k] for k in ROW_IN}
        inp["tag"] = "v14:" + r["tag"]
        row = op_row(inp)
        pick = rng.below(SAMPLE_ONE_IN) == 0               # drawn for every row, so the stream is fixed
        if outcome(row) != outcome(r) or r["tag"] not in tags or pick:
            rows.append(row)
        tags.add(r["tag"])
    return rows


# ------------------------------------------------------------------ programs

W = v15.word
P0 = g13.P0
enc_state, dec_state, dec_pm, prog = g13.enc_state, g13.dec_state, g13.dec_pm, g13.prog
base_machine = g13.base_machine
PROG_IN = g14.PROG_IN


def prog_row(inp):
    pm = dec_pm(inp["pm"])
    M = dec_state(inp["state_in"], pm)
    e, steps, pc = v15.run(M, int(inp["stop_pc"], 16), inp["max_steps"])
    return dict(inp, status=e, steps=steps, pc=h6(pc), state_out=enc_state(M))


def v14_programs():
    data = json.loads(V14_FILE.read_text(encoding="utf-8"))
    return [dict({k: p[k] for k in PROG_IN}, tag="v14:" + p["tag"]) for p in data["programs"]]


H_COPS = [
    dict(cop="mul_f32", rn=9, rx=0, ry=4),                          # -1e38 * 1e38 written: -Inf
    dict(cop="mf_mul_add", rn=9, rx=0, ry=4, ra=10, rxa=8, rya=12),  # written (H1)
    dict(cop="mf_mul_add", rn=9, rx=0, ry=4, ra=9, rxa=8, rya=12),   # discarded (G3)
]


def h_regs():
    return [NBIG, 0, 0x00F00000, 1, BIG, NBIG, 0, 0, ONE, 0, 0, 0, ONE, 0x40000000, 0xC0000000, 0]


def h_programs():
    out = []
    for cond, st in (("eq", B["az"]), ("eq", 0), ("ge", 0), ("lt", B["an"] | AF)):
        for cop in H_COPS:
            for u in (0, MN | MVS, MOS | MUS):
                pm = {P0: W(op="jump_pc6", cond=cond, imm=2, **cop), P0 + 1: W(op="add_i32", rn=15, rx=15, ry=3)}
                M = base_machine(pm, h_regs(), status=st, unknown=u & ~st)
                out.append(prog(f"H:b1:{cop['cop']}:{'w' if cop['rn'] != cop.get('ra', -1) else 'd'}", M,
                                0xFFFFFF, 1))
    # straight line: H1 (mul_f32), DM store of -Inf, an integer read, H1 (mf), a float read of -Inf (rejected)
    seq = [W(op="mul_f32", rn=9, rx=0, ry=4), W(op="dm_store_post", rn=9, ireg=1, mreg=1),
           W(op="pass_i32", rn=7, rx=9), W(op="mf_mul_add", rn=11, rx=0, ry=5, ra=10, rxa=8, rya=12),
           W(op="dm_store_post", rn=11, ireg=1, mreg=1), W(op="add_f32", rn=6, rx=9, ry=8)]
    for k in range(1, len(seq) + 1):
        pm = {P0 + i: w for i, w in enumerate(seq[:k])}
        for st, u in ((0, 0), (MVS | MOS, 0), (0, v15.ALL & ~v15.STICKY)):
            M = base_machine(pm, h_regs(), status=st, unknown=u)
            out.append(prog("H:line", M, P0 + k, 10))
    # R15-1: H1 lifts only rule 4; the later target check of the same word still applies (Machine unchanged)
    for pc, imm in ((0, 0x3F), (0, 0x20), (0xFFFFFF, 1), (0xFFFFFE, 0x1F), (P0, 0x3F)):   # the last: in range
        for cop in H_COPS[:2] + [dict(cop="mf_mul_addsub", rn=9, rx=0, ry=4, ra=10, rs=11, rxa=8, rya=12)]:
            for cond, st in (("always", 0), ("eq", B["az"]), ("eq", 0)):
                pm = {pc: W(op="jump_pc6", cond=cond, imm=imm, **cop)}
                M = base_machine(pm, h_regs(), pc=pc, status=st, unknown=0)
                out.append(prog("H:r15_1", M, 0xFFFFFFF, 1))
    # R15-5: step() returns bad_address before execute() when the next pc would be the sequential pc + 1 >= 2^24
    top = 0xFFFFFF
    for w in (W(), W(op="mul_f32", rn=9, rx=0, ry=4), W(op="pass_i32", rn=7, rx=9),
              W(op="dm_store_post", rn=9, ireg=1, mreg=1), W(op="add_f32", rn=6, rx=9, ry=8),
              W(op="jump_pc6", cond="eq", imm=0x3F), W(op="jump_pc6", cond="always", imm=0x3F, delayed=True),
              W(op="jump_pc6", cond="always", imm=0x3F),
              W(op="jump_pc6", cond="eq", imm=0x3F, **H_COPS[0])):
        for st, u in ((0, 0), (B["az"], 0), (0, B["az"])):
            M = base_machine({top: w}, h_regs(), pc=top, status=st, unknown=u)
            out.append(prog("H:r15_5:top", M, 0xFFFFFFF, 2))
    for slots, target in ((2, P0), (1, P0), (1, 0xFFFFFF)):
        for w in (W(), W(op="mul_f32", rn=9, rx=0, ry=4)):
            M = base_machine({top: w, P0: W()}, h_regs(), pc=top, slots=slots, target=target, unknown=0)
            out.append(prog("H:r15_5:slot", M, 0xFFFFFFF, 2))
    pm = {top - 2: W(op="do_lce", imm=2, count=2), top - 1: W(), top: W(op="mul_f32", rn=9, rx=0, ry=4)}
    out.append(prog("H:r15_5:loop", base_machine(pm, h_regs(), pc=top - 2, unknown=0), 0xFFFFFFF, 10))
    pm = {top - 1: W(op="mul_f32", rn=9, rx=0, ry=4), top: W(op="dm_store_post", rn=9, ireg=1, mreg=1)}
    out.append(prog("H:r15_5:line", base_machine(pm, h_regs(), pc=top - 1, unknown=0), 0xFFFFFFF, 10))
    # RND32 = 1: the first instruction is rejected
    pm = {P0: W(op="mul_f32", rn=9, rx=0, ry=4)}
    out.append(prog("H:rnd32_1", base_machine(pm, h_regs(), mode1=D), P0 + 1, 4))
    # a counter loop and a DO UNTIL body writing +-Inf and storing it
    pm = {P0: W(op="do_lce", imm=2, count=3), P0 + 1: W(op="mul_f32", rn=9, rx=0, ry=4),
          P0 + 2: W(op="dm_store_post", rn=9, ireg=1, mreg=1)}
    out.append(prog("H:loop", base_machine(pm, h_regs(), unknown=0, status=0), P0 + 3, 20))
    pm = {P0: W(op="pass_i32", rn=1, rx=3), P0 + 1: W(op="do_until", imm=3, cond="eq"),
          P0 + 2: W(op="mf_mul_add", rn=9, rx=0, ry=4, ra=10, rxa=8, rya=12),
          P0 + 3: W(op="dm_store_post", rn=9, ireg=1, mreg=1), P0 + 4: W(op="sub_i32", rn=1, rx=1, ry=3)}
    out.append(prog("H:until", base_machine(pm, h_regs()), P0 + 5, 30))
    return out


def programs():
    return [prog_row(p) for p in v14_programs() + h_programs()]


# ------------------------------------------------------------------ drawn rows

DRAW_KINDS = ("mul", "mf", "boundary", "v14")


def draw_big(rng):
    return ((rng.below(2) << 31) | (rng.between(190, 254) << 23) | rng.below(1 << 23), rng.below(256))


def draw_row(rng, kind):
    mode1 = (Z, Z, CARD, D)[rng.below(4)]
    st, u = g13.draw_state(rng)
    cond = "always" if rng.below(3) else v15.TERMS[rng.below(6)]
    if kind == "mul":
        return mul(draw_big(rng), draw_big(rng), tag="draw", cond=cond, mode1=mode1, st=st, unk=u)
    if kind == "mf":
        op = MF_OPS[rng.below(3)]
        xa, ya = g12.draw_f40_near(rng, rng.between(1, 1000)), g12.draw_f40_near(rng, -rng.between(1, 1000))
        rn = (1, 1, 9, 10)[rng.below(4)] if op == "mf_mul_addsub" else (1, 1, 9)[rng.below(3)]
        return mf_row(op, draw_big(rng), draw_big(rng), xa, ya, mode1, "draw", st=st, unk=u, cond=cond, rn=rn)
    if kind == "boundary":
        sa = (1 << 31) + 1 + rng.below((1 << 31) - 1)
        sb = -(-P_TIE // sa) + rng.between(-2, 1)
        sb = min(max(sb, 1 << 31), (1 << 32) - 1)
        ea, eb = SPLITS[rng.below(len(SPLITS))]
        xm, ym = reg_of(rng.below(2), ea, sa), reg_of(rng.below(2), eb, sb)
        op = H1_OPS[rng.below(4)]
        if op == "mul_f32":
            return mul(xm, ym, tag="draw", cond=cond, mode1=mode1, st=st, unk=u)
        return mf_row(op, xm, ym, ONE, ONE5, mode1, "draw", st=st, unk=u, cond=cond, rn=(1, 9)[rng.below(2)])
    return g14.draw_row(rng, g14.DRAW_KINDS[rng.below(len(g14.DRAW_KINDS))])


def gen(seed, count):
    rows = hand_rows() + coverage_rows(seed) + v14_rows(seed)
    seen = {json.dumps([r[k] for k in ROW_IN[2:]], sort_keys=True) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR)
    out = []
    while len(out) < count:
        inp = draw_row(rng, DRAW_KINDS[len(out) % len(DRAW_KINDS)])
        key = json.dumps([inp[k] for k in ROW_IN[2:]], sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        out.append(op_row(inp))
    return rows + out, programs()


def generate(seed, count):
    if isinstance(seed, bool) or not (0 <= seed <= M64):
        raise ValueError("seed must be in [0, 2^64)")
    if not (0 <= count <= MAX_COUNT):
        raise ValueError(f"count must be in [0, {MAX_COUNT}]")
    return gen(seed, count)


def render(rows, progs):
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows)
    pbody = ",\n".join(json.dumps(p, separators=(",", ":")) for p in progs)
    return ('{"schema":"' + SCHEMA + '","mode":"' + MODE + '","rows":[\n' + body + '],"programs":[\n' + pbody
            + "]}\n")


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
