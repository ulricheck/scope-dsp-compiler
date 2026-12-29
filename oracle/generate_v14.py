#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.14 (include/lab/DOMAIN_V14.md, D-044).

Usage:
  python3 -I -B oracle/generate_v14.py --seed 21414 --count 512 > ops.json

lab.v14ops.v1 = lab.v13ops.v1 (same keys, row and program encodings) with the
expected flags of v0.14 (G1-G3). Sections:
- rows: hand (asserted; the DOMAIN_V14 OBS cells), G1/G2/G3 coverage (section 4),
  nc (neighbours that keep their v0.13 rule), the v0.13 slice (rows of
  oracle/v13/ops.json under v0.14, tag "v13:<tag>": every row whose outcome
  changes, plus a seeded regression sample of the unchanged rows), then `count`
  drawn rows.
- programs: every lab.v13ops.v1 program under v0.14 (tag "v13:<tag>"), then
  G1-G3 inside programs (tag "G:*").
Schema, sections, seed and readings: oracle/ORACLE.md, "Contract v0.14".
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
import v14_exact as v14  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

SCHEMA, MODE = "lab.v14ops.v1", "v14-ops"
SEED_XOR = 0x5631_3400_0000_0000                  # "V14": the drawn rows (not the v3-v13 streams)
SAMPLE_XOR = 0x5631_3453_0000_0000                # "V14S": the regression sample of unchanged v0.13 rows
SAMPLE_ONE_IN = 8
V13_FILE = HERE / "v13" / "ops.json"
M32, SIGN, TWO32 = 0xFFFFFFFF, 0x80000000, 1 << 32
ALL, B = v14.ALL, v14.B
Z, D, CARD = g12.Z, g12.D, g12.CARD
ROW_IN, ROW_OUT, FIELDS = g12.ROW_IN, g12.ROW_OUT, g12.FIELDS
NUM = g12.NUM
h8, h2, h6 = g12.h8, g12.h2, g12.h6
ok, err, check = g12.ok, g12.err, g12.check
ONE, ONE5, TWO, NEG_ONE, BIG = g12.ONE, g12.ONE5, g12.TWO, g12.NEG_ONE, g12.BIG
mk, sh, mf_row = g13.mk, g13.sh, g12.mf_row
AF, SV, SZ, MN, MV = B["af"], B["sv"], B["sz"], B["mn"], B["mv"]
MVS, MUS, MIS = B["mvs"], B["mus"], B["mis"]
NBIG = BIG | SIGN                                  # -1e38


# ------------------------------------------------------------------ op rows

def op_row(inp):
    """Full row: inputs plus the v14 primary's outcome."""
    row = {k: inp[k] for k in ROW_IN}
    ins, m = g12.machine(inp)
    try:
        out = v14.execute(ins, m)
    except v14.Rejected as e:
        row.update(status=e.error, computed=None, result=None, dag_out=None, dm_out=None, status_out=None)
        return row
    res = {}
    for k in sorted(out["result"]):
        r, x = out["result"][k]
        res[f"R{k}"], res[f"X{k}"] = h8(r), h2(x)
    res["unknown"] = v14.names(out["unknown"])
    row.update(status="ok", computed=out["computed"], result=res,
               dag_out={k: h8(v) for k, v in out["dag_out"].items()},
               dm_out={h8(a): h8(v) for a, v in sorted(out["dm_out"].items())}, status_out=h6(out["status"]))
    return row


def shi(op, x, n, z=None, **kw):
    """ashift_i / or_ashift_i: R2 = [R2 OR] ASHIFT R0 BY n (imm = n as 12 bits, DATAEX = sign extension)."""
    regs = {0: x}
    if op.startswith("or_"):
        regs[2] = z if z is not None else 0
    return mk(op, regs, rn=2, rx=0, imm=n & 0xFFF, **kw)


HAND = [
    # G1: or_ashift_r (OBS t4_shz, x . n; OR'ed register 0)
    (sh("or_ashift_r", 0x87654321, 32, 0), ok({2: (0, 0)}, SV | SZ), "G1: OR ASHIFT 0x87654321 BY 32: sv = 1 (OBS)"),
    (sh("or_ashift_r", 0x40000000, 1, 0), ok({2: (SIGN, 0)}, SV), "G1: OR ASHIFT 0x40000000 BY 1: sv = 1 (OBS)"),
    (sh("or_ashift_r", 3, 31, 0), ok({2: (SIGN, 0)}, SV), "G1: OR ASHIFT 3 BY 31: sv = 1 (OBS)"),
    (sh("or_ashift_r", 0xC0000000, 1, 0), ok({2: (SIGN, 0)}, 0), "G1: OR ASHIFT 0xC0000000 BY 1: sv = 0 (OBS)"),
    (sh("or_ashift_r", 0, 4, 0), ok({2: (0, 0)}, SZ), "G1: OR ASHIFT 0 BY 4: sv = 0 (OBS)"),
    (sh("or_ashift_r", 0, 32, 0), ok({2: (0, 0)}, SZ), "G1: OR ASHIFT 0 BY 32: sv = 0 (OBS)"),
    (sh("or_ashift_r", 0, 33, 0), ok({2: (0, 0)}, SZ), "G1: OR ASHIFT 0 BY 33: sv = 0 (OBS)"),
    (sh("or_ashift_r", 0, 256, 0), ok({2: (0, 0)}, SZ), "G1: OR ASHIFT 0 BY 256: sv = 0 (OBS)"),
    (sh("or_ashift_r", 0, -32, 0), ok({2: (0, 0)}, SZ), "G1: OR ASHIFT 0 BY -32: sv = 0 (OBS)"),
    (sh("or_ashift_r", SIGN, -32, 0), ok({2: (M32, 0)}, 0), "G1: OR ASHIFT 0x80000000 BY -32: sv = 0 (OBS)"),
    (sh("or_ashift_r", M32, -40, 0), ok({2: (M32, 0)}, 0), "G1: OR ASHIFT 0xFFFFFFFF BY -40: sv = 0 (OBS)"),
    (sh("or_ashift_r", SIGN, -31, 0), ok({2: (M32, 0)}, 0), "G1: OR ASHIFT 0x80000000 BY -31: sv = 0 (OBS)"),
    # G1: the OR'ed register does not enter sv (HYP)
    (sh("or_ashift_r", 0x40000000, 1, 0x0000FF00), ok({2: (0x8000FF00, 0)}, SV), "G1: OR'ed register != 0, sv = 1"),
    (sh("or_ashift_r", 0, 40, M32), ok({2: (M32, 0)}, 0), "G1: OR ASHIFT 0 BY 40 into 0xFFFFFFFF: sv = 0, sz = 0"),
    (sh("or_ashift_r", 1, 40, M32), ok({2: (M32, 0)}, SV), "G1: OR ASHIFT 1 BY 40 into 0xFFFFFFFF: sv = 1"),
    (sh("or_ashift_r", 0x3FFFFFFF, 1, 0, st=SV), ok({2: (0x7FFFFFFE, 0)}, 0), "G1: just inside, sv 1 -> 0"),
    (sh("or_ashift_r", 0x12345678, -0x80000000, 0, unk=["sv"]), ok({2: (0, 0)}, SZ),
     "G1: OR ASHIFT BY -2^31: sv = 0 (v0.13: unknown, A13-1)"),
    # G2: ashift_i, or_ashift_i (OBS t4_ashi for n = 1, 4, 31)
    (shi("ashift_i", 0, 1), ok({2: (0, 0)}, SZ), "G2: ASHIFT 0 BY 1 imm: sv = 0 (OBS)"),
    (shi("ashift_i", 1, 1), ok({2: (2, 0)}, 0), "G2: ASHIFT 1 BY 1 imm: sv = 0 (OBS)"),
    (shi("ashift_i", 0x40000000, 1), ok({2: (SIGN, 0)}, SV), "G2: ASHIFT 0x40000000 BY 1 imm: sv = 1 (OBS)"),
    (shi("ashift_i", 0xC0000000, 1), ok({2: (SIGN, 0)}, 0), "G2: ASHIFT 0xC0000000 BY 1 imm: sv = 0 (OBS)"),
    (shi("ashift_i", 0x80000001, 1), ok({2: (2, 0)}, SV), "G2: ASHIFT 0x80000001 BY 1 imm: sv = 1 (OBS)"),
    (shi("ashift_i", 0x12345678, 4), ok({2: (0x23456780, 0)}, SV), "G2: ASHIFT 0x12345678 BY 4 imm: sv = 1 (OBS)"),
    (shi("ashift_i", M32, 4), ok({2: (0xFFFFFFF0, 0)}, 0), "G2: ASHIFT 0xFFFFFFFF BY 4 imm: sv = 0 (OBS)"),
    (shi("ashift_i", 3, 31), ok({2: (SIGN, 0)}, SV), "G2: ASHIFT 3 BY 31 imm: sv = 1 (OBS)"),
    (shi("ashift_i", 1, 31), ok({2: (SIGN, 0)}, SV), "G2: ASHIFT 1 BY 31 imm: sv = 1 (OBS)"),
    (shi("ashift_i", M32, 31), ok({2: (SIGN, 0)}, 0), "G2: ASHIFT 0xFFFFFFFF BY 31 imm: -2^31 fits, sv = 0 (OBS)"),
    (shi("ashift_i", 0, 31), ok({2: (0, 0)}, SZ), "G2: ASHIFT 0 BY 31 imm: sv = 0 (OBS)"),
    (shi("or_ashift_i", 1, 1, 0), ok({2: (2, 0)}, 0), "G2: OR ASHIFT 1 BY 1 imm: sv = 0 (OBS)"),
    (shi("or_ashift_i", 0x40000000, 1, 0), ok({2: (SIGN, 0)}, SV), "G2: OR ASHIFT 0x40000000 BY 1 imm: sv = 1 (OBS)"),
    (shi("or_ashift_i", 0x80000001, 1, 0), ok({2: (2, 0)}, SV), "G2: OR ASHIFT 0x80000001 BY 1 imm: sv = 1 (OBS)"),
    (shi("ashift_i", SIGN, -31), ok({2: (M32, 0)}, 0), "G2: ASHIFT 0x80000000 BY -31 imm: sv = 0 (V10)"),
    (shi("ashift_i", 1, 32), err(NUM), "not changed: ASHIFT BY 32 imm stays outside the V10 domain (flags only)"),
    (shi("or_ashift_i", 0, -32, 0), err(NUM), "not changed: OR ASHIFT BY -32 imm stays outside the V10 domain"),
    # G3 (OBS t4_mvneg: F8 = F0 * F4, F8 = F8 + F12)
    (mf_row("mf_mul_add", BIG, NBIG, ONE, ONE, Z, "x", rn=8, ra=8), ok({8: (TWO, 0)}, AF | MN | MV | MVS),
     "G3: 1e38 * -1e38 discarded: mn = mv = 1, mu = mi = 0, mvs = 1 (OBS, MVS attributed)"),
    (mf_row("mf_mul_add", NBIG, BIG, ONE, ONE, Z, "x", rn=8, ra=8), ok({8: (TWO, 0)}, AF | MN | MV | MVS),
     "G3: -1e38 * 1e38 discarded (OBS)"),
    (mf_row("mf_mul_add", BIG, BIG, ONE, ONE, Z, "x", rn=8, ra=8), ok({8: (TWO, 0)}, AF | MV | MVS),
     "G3: 1e38 * 1e38 discarded: mn = 0, mvs = 1 (OBS; mvs HYP)"),
    (mf_row("mf_mul_add", NBIG, NBIG, ONE, ONE, Z, "x", rn=8, ra=8), ok({8: (TWO, 0)}, AF | MV | MVS),
     "G3: -1e38 * -1e38 discarded: mn = 0, mvs = 1 (OBS; mvs HYP)"),
    (mf_row("mf_mul_add", BIG, NBIG, ONE, ONE, Z, "x", rn=8, ra=8, st=MVS | MUS | MIS),
     ok({8: (TWO, 0)}, AF | MN | MV | MVS | MUS | MIS), "G3: mvs already 1; mus, mis 1 unchanged"),
    (mf_row("mf_mul_add", BIG, NBIG, ONE, ONE, Z, "x", rn=8, ra=8, unk=["mus"]),
     ok({8: (TWO, 0)}, AF | MN | MV | MVS, ["mus"]), "G3: mus unknown stays unknown, mis known 0 stays 0"),
    (mf_row("mf_mul_add", 0xFF000000, TWO, ONE, ONE, Z, "x", rn=8, ra=8, st=MUS | MIS),
     ok({8: (TWO, 0)}, AF | MN | MV | MVS | MUS | MIS), "G3: -2^127 * 2 (v0.13 unknown)"),
    (mf_row("mf_mul_add", BIG, NBIG, ONE, ONE, Z, "x", rn=8, ra=8, unk=["mn", "mv", "mu", "mi"]),
     ok({8: (TWO, 0)}, AF | MN | MV | MVS), "G3: the product overwrites unknown mn, mv, mu, mi"),
    (mf_row("mf_mul_add", NBIG, NBIG, ONE, ONE, Z, "x", rn=8, ra=8, unk=["mvs", "mis"]),
     ok({8: (TWO, 0)}, AF | MV | MVS, ["mis"]), "G3: mvs unknown before becomes 1; mis unknown stays unknown"),
    (mf_row("mf_mul_add", BIG, NBIG, ONE, ONE, Z, "x", rn=1, ra=8), err(NUM), "not changed: overflow product written"),
    (mf_row("mf_mul_add", ONE, NEG_ONE, ONE, ONE, Z, "x", rn=8, ra=8), ok({8: (TWO, 0)}, AF | MN),
     "not changed: -1 * 1 discarded, no overflow"),
]


def hand_rows():
    rows = []
    for idx, (inp, exp, note) in enumerate(HAND):
        row = op_row(dict(inp, tag="hand"))
        check(idx, note, row, exp)
        rows.append(row)
    return rows


# ------------------------------------------------------------------ coverage (DOMAIN_V14 section 4)

def edge_words(n):
    """x just inside and just outside the signed range of ashift by n (1 <= n <= 31), positive and negative."""
    lim = 1 << (31 - n)                                  # ashift(x, n) fits iff -lim <= s32(x) < lim
    return ((lim - 1, "in_pos"), (lim & M32, "out_pos"), ((-lim) & M32, "in_neg"), ((-lim - 1) & M32, "out_neg"))


G_EDGE_NS = (1, 2, 30, 31)
G_BIG_NS = (32, 33, 40, 63, 64, 127, 256, 0x7FFFFFFF)
G_NEG_NS = (0, -1, -4, -31, -32, -33, -40, -128, -256, -0x80000000)
G_XS = (0, 1, 0x80000000, M32, 0x87654321, 0x12345678, 0x7FFFFFFF, 0xC0000000)
ZS = (0, 0x00F00000, M32)


def g_side(sv, n):
    return "sv1" if sv else "nle0" if -31 <= n <= 0 else "le_m32" if n < -31 else "sv0"


def g1_cases():
    out = []
    for n in G_EDGE_NS:
        for x, _ in edge_words(n):
            out.append((x, n))
        for x in (0, 0x12345678, 0x87654321):
            out.append((x, n))
    for n in G_BIG_NS + G_NEG_NS:
        for x in G_XS:
            out.append((x, n))
    return out


def cov_g1():
    rows = []
    for k, mode1 in enumerate((Z, CARD, D)):
        for j, (x, n) in enumerate(g1_cases()):
            if mode1 == D and j % 3:
                continue
            z = ZS[(j + k) % 3]
            st, u = ((0, 0), (SV, 0), (0, ["sv"]), (ALL & ~v14.SHF, 0))[(j + k) % 4]
            sv = v14.sv_f1(x, n)
            rows.append(sh("or_ashift_r", x, n, z, mode1=mode1, st=st, unk=u, tag=f"G1:{g_side(sv, n)}"))
            if mode1 == Z:
                rows.append(sh("ashift_r", x, n, mode1=mode1, st=st, unk=u, tag="nc:ashift_r"))
    return rows


def cov_g2():
    rows = []
    ns = G_EDGE_NS + (32, 33, 64, 127) + (0, -1, -31, -32, -128)
    for k, mode1 in enumerate((Z, CARD)):
        for n in ns:
            xs = [x for x, _ in edge_words(n)] if 1 <= n <= 31 else []
            for j, x in enumerate(xs + [0, 1, 0x80000001, M32, 0x12345678]):
                st, u = ((0, 0), (SV, 0), (0, ["sv"]), (ALL & ~v14.SHF, 0))[(j + k) % 4]
                sv = v14.sv_f1(x, n)
                for op in ("ashift_i", "or_ashift_i"):
                    z = ZS[(j + k) % 3] if op == "or_ashift_i" else None
                    side = g_side(sv, n) if -31 <= n <= 31 else "outside_v10"
                    rows.append(shi(op, x, n, z, mode1=mode1, st=st, unk=u, tag=f"G2:{side}"))
                if j < 2:
                    for op in ("lshift_i", "rot_i"):
                        rows.append(shi(op, x, n, mode1=mode1, st=st, unk=u, tag="nc:imm"))
    return rows


G3_PAIRS = (  # (xm, ym): products that overflow every format, each sign pair
    (BIG, BIG), (NBIG, BIG), (BIG, NBIG), (NBIG, NBIG),
    (0xFF000000, TWO), (0x7F000000, 0xC0000000),
    ((0x7F000000, 0x01), (0xBFFFFFFF, 0xFE)), ((0xFF000000, 0x01), (0x3FFFFFFF, 0xFE)),
    (0xFF000000, 0xC0000000), ((0x7F000000, 0x01), (0x3FFFFFFF, 0xFE)), ((0xFF000000, 0x01), (0xBFFFFFFF, 0xFE)),
    (0x7F000000, 0x40000000),
)
def hi(v):
    return v if isinstance(v, int) else v[0]


def g3_states():
    mul_astat = v14.MUL_ASTAT
    return ((0, 0), (MVS, 0), (MUS | MIS, 0), (MVS | MUS | MIS, 0), (0, MVS), (0, MUS), (MIS, MUS),
            (0, MVS | MUS | MIS), (MUS, 0), (B["mos"] | B["aos"], 0),
            (ALL & ~(v14.v13.ALU_ASTAT | mul_astat), 0), (mul_astat, 0), (0, mul_astat))


def cov_g3():
    rows = []
    for mode1 in (Z, CARD, D):
        for op in ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub"):
            for rn in [9] + ([10] if op == "mf_mul_addsub" else []):     # m = a, m = s: the product discarded
                for xm, ym in G3_PAIRS:
                    neg = bool((hi(xm) ^ hi(ym)) & SIGN)
                    tag = "nc:rnd32_1" if mode1 == D else f"G3:{'neg' if neg else 'pos'}"
                    for st, u in (g3_states() if mode1 != D else g3_states()[:2]):
                        rows.append(mf_row(op, xm, ym, ONE, ONE5, mode1, tag, st=st, unk=u, rn=rn))
            for xm, ym in ((BIG, NBIG), (NBIG, NBIG), (BIG, BIG)):
                rows.append(mf_row(op, xm, ym, ONE, ONE5, mode1, "nc:overflow_written", rn=1))
            for xm, ym in ((ONE, NEG_ONE), (NBIG, ONE), (0x5E000000, 0xDE000000), (NEG_ONE, 0)):
                for st, u in ((0, 0), (MVS | MUS, 0), (0, MVS)):
                    rows.append(mf_row(op, xm, ym, ONE, ONE5, mode1, "nc:no_overflow", st=st, unk=u, rn=9))
    for xm, ym in ((BIG, NBIG), (ONE, NEG_ONE)):
        rows.append(mk("mul_f32", {1: xm, 2: ym}, rn=0, rx=1, ry=2, tag="nc:mul_f32"))
    return rows


def coverage_rows():
    return [op_row(r) for r in cov_g1() + cov_g2() + cov_g3()]


# ------------------------------------------------------------------ the v0.13 slice

def outcome(row):
    return {k: row[k] for k in ROW_OUT}


def v13_rows(seed):
    """Rows of oracle/v13/ops.json under v0.14: every changed row; unchanged rows: the first of each v0.13 tag
    plus one in SAMPLE_ONE_IN drawn with SplitMix64(seed ^ SAMPLE_XOR), in file order."""
    data = json.loads(V13_FILE.read_text(encoding="utf-8"))
    rng = SplitMix64(seed ^ SAMPLE_XOR)
    tags = set()
    rows = []
    for r in data["rows"]:
        inp = {k: r[k] for k in ROW_IN}
        inp["tag"] = "v13:" + r["tag"]
        row = op_row(inp)
        pick = rng.below(SAMPLE_ONE_IN) == 0               # drawn for every row, so the stream is fixed
        if outcome(row) != outcome(r) or r["tag"] not in tags or pick:
            rows.append(row)
        tags.add(r["tag"])
    return rows


# ------------------------------------------------------------------ programs

W = v14.word
P0 = g13.P0
enc_state, dec_state, dec_pm, prog = g13.enc_state, g13.dec_state, g13.dec_pm, g13.prog
base_machine, regs16 = g13.base_machine, g13.regs16
PROG_IN = ("tag", "source", "pm", "state_in", "stop_pc", "max_steps")


def prog_row(inp):
    pm = dec_pm(inp["pm"])
    M = dec_state(inp["state_in"], pm)
    e, steps, pc = v14.run(M, int(inp["stop_pc"], 16), inp["max_steps"])
    return dict(inp, status=e, steps=steps, pc=h6(pc), state_out=enc_state(M))


def v13_programs():
    data = json.loads(V13_FILE.read_text(encoding="utf-8"))
    return [dict({k: p[k] for k in PROG_IN}, tag="v13:" + p["tag"]) for p in data["programs"]]


G_COPS = [
    dict(cop="or_ashift_r", rn=2, rx=13, ry=3),                     # R2 = R2 OR ASHIFT 0x40000000 BY 1: sv = 1
    dict(cop="or_ashift_r", rn=2, rx=14, ry=3),                     # R14 = 0xC0000000: sv = 0
    dict(cop="mf_mul_add", rn=9, rx=0, ry=4, ra=9, rxa=8, rya=12),  # -1e38 * 1e38 discarded (G3)
]


def g_regs():
    return [NBIG, 0, 0x00F00000, 1, BIG, 0, 0, 0, ONE, 0, 0, 0, ONE, 0x40000000, 0xC0000000, 0]


def g_programs():
    out = []
    for cond, st in (("eq", B["az"]), ("eq", 0), ("ge", 0), ("lt", B["an"] | AF)):
        for cop in G_COPS:
            for u in (0, SV, MN | MVS):
                pm = {P0: W(op="jump_pc6", cond=cond, imm=2, **cop), P0 + 1: W(op="add_i32", rn=15, rx=15, ry=3)}
                M = base_machine(pm, g_regs(), status=st, unknown=u & ~st)
                out.append(prog(f"G:b1:{cop['cop']}", M, 0xFFFFFF, 1))
    # straight line: or_ashift_r, ashift_i, or_ashift_i, the discarded negative product, then a counter loop
    seq = [W(op="or_ashift_r", rn=2, rx=13, ry=3), W(op="ashift_i", rn=5, rx=14, imm=1),
           W(op="or_ashift_i", rn=6, rx=13, imm=31), W(op="mf_mul_add", rn=9, rx=0, ry=4, ra=9, rxa=8, rya=12),
           W(op="ashift_i", rn=7, rx=3, imm=0xFF1)]
    for k in range(1, len(seq) + 1):
        pm = {P0 + i: w for i, w in enumerate(seq[:k])}
        M = base_machine(pm, g_regs())
        out.append(prog("G:line", M, P0 + k, 10))
    pm = {P0: W(op="do_lce", imm=2, count=3), P0 + 1: W(op="or_ashift_r", rn=2, rx=2, ry=3),
          P0 + 2: W(op="mf_mul_add", rn=9, rx=0, ry=4, ra=9, rxa=8, rya=12)}
    M = base_machine(pm, g_regs(), unknown=0, status=MVS)
    out.append(prog("G:loop", M, P0 + 3, 20))
    pm = {P0: W(op="pass_i32", rn=1, rx=3), P0 + 1: W(op="do_until", imm=3, cond="eq"),
          P0 + 2: W(op="or_ashift_r", rn=2, rx=13, ry=3),
          P0 + 3: W(op="mf_mul_add", rn=9, rx=0, ry=4, ra=9, rxa=8, rya=12), P0 + 4: W(op="sub_i32", rn=1, rx=1, ry=3)}
    M = base_machine(pm, g_regs())
    out.append(prog("G:until", M, P0 + 5, 30))
    return out


def programs():
    return [prog_row(p) for p in v13_programs() + g_programs()]


# ------------------------------------------------------------------ drawn rows

DRAW_KINDS = ("or_ashift", "ashift_imm", "prec", "shift")
UNK_POOL = g13.UNK_POOL


def draw_row(rng, kind):
    mode1 = (Z, Z, D, CARD)[rng.below(4)]
    st, u = g13.draw_state(rng)
    cond = "always" if rng.below(3) else v14.TERMS[rng.below(6)]
    c = rng.below(4)
    n = rng.between(-40, 40) if c < 2 else rng.between(-300, 300) if c == 2 else v14.s32(rng.below(TWO32))
    x = (rng.below(TWO32), 0, 0x80000000, rng.below(1 << rng.between(1, 31)),
         (-rng.below(1 << rng.between(1, 31))) & M32)[rng.below(5)]
    z = rng.below(TWO32) if rng.below(2) else 0
    if kind == "or_ashift":
        return sh("or_ashift_r", x, n, z, tag="draw", cond=cond, mode1=mode1, st=st, unk=u)
    if kind == "ashift_imm":
        op = ("ashift_i", "or_ashift_i")[rng.below(2)]
        return shi(op, x, rng.between(-31, 31) if rng.below(8) else rng.between(-128, 127), z, tag="draw", cond=cond, mode1=mode1, st=st, unk=u)
    if kind == "shift":
        op = ("ashift_r", "lshift_r", "or_lshift_r", "rot_r", "lshift_i", "rot_i")[rng.below(6)]
        if op.endswith("_i"):
            return shi(op, x, rng.between(-128, 127), tag="draw", cond=cond, mode1=mode1, st=st, unk=u)
        return sh(op, x, n, z, tag="draw", cond=cond, mode1=mode1, st=st, unk=u)
    op = ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub")[rng.below(3)]

    def big():
        return ((rng.below(2) << 31) | (rng.between(190, 254) << 23) | rng.below(1 << 23), rng.below(256))
    xm, ym = big(), big()
    xa, ya = g12.draw_f40_near(rng, rng.between(1, 1000)), g12.draw_f40_near(rng, -rng.between(1, 1000))
    rn = (9, 9, 10, 1)[rng.below(4)] if op == "mf_mul_addsub" else (9, 9, 1)[rng.below(3)]
    return mf_row(op, xm, ym, xa, ya, mode1, "draw", st=st, unk=u, cond=cond, rn=rn)


def gen(seed, count):
    rows = hand_rows() + coverage_rows() + v13_rows(seed)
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
