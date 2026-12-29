#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.13 (include/lab/DOMAIN_V13.md, D-042).

Usage:
  python3 -I -B oracle/generate_v13.py --seed 21065 --count 1024 > ops.json

lab.v13ops.v1 = {"schema", "mode", "rows": [...], "programs": [...]}.
- rows: lab.v12ops.v1 rows (same keys, same encodings) for single
  instructions, now also with op `modify` and dm_load_post / dm_store_post
  with a condition. Sections: hand (asserted), F1-F11 and "not changed"
  coverage, B2/B3 coverage, the T3 round 3 flag replays (obs:t3r3), the v0.12
  slice (every row of oracle/v12/ops.json re-evaluated under v0.13, tag
  "v12:<tag>"), then `count` drawn rows.
- programs: small programs (PM as logical instruction words plus a full
  initial Machine) run with run(stop_pc, max_steps): jump_pc6 IF cond with a
  compute (B1), DO UNTIL (B4), and the T3 round 3 form replays.
Schema, sections, seed and readings: oracle/ORACLE.md, "Contract v0.13".
"""
import argparse
import copy
import itertools
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generate_v12 as g12  # noqa: E402
import v11_exact as v11  # noqa: E402
import v12_exact as v12  # noqa: E402
import v13_exact as v13  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

SCHEMA, MODE = "lab.v13ops.v1", "v13-ops"
SEED_XOR = 0x5631_3300_0000_0000                  # "V13": not the v3-v12 streams
V12_FILE = HERE / "v12" / "ops.json"
T3R3_TABLE = "t3r3-20261229-142157.tsv"
M32, SIGN, TWO32 = 0xFFFFFFFF, 0x80000000, 1 << 32
ALL, B = v13.ALL, v13.B
Z, D, CARD = g12.Z, g12.D, g12.CARD
MODES = (Z, D, CARD)
ROW_IN, ROW_OUT, FIELDS = g12.ROW_IN, g12.ROW_OUT, g12.FIELDS
NUM, US, BR, BA, UNS, BS = g12.NUM, g12.US, g12.BR, g12.BA, g12.UNS, "bad_sequence"
h8, h2, h6 = g12.h8, g12.h2, g12.h6
ok, err, check, outcome = g12.ok, g12.err, g12.check, g12.outcome
ONE, ONE5, HALF, TWO, NEG_ONE = g12.ONE, g12.ONE5, g12.HALF, g12.TWO, g12.NEG_ONE
F31H, F31, FM31, BIG = g12.F31H, g12.F31, g12.FM31, g12.BIG
BUF, MARK, RW = g12.BUF, g12.MARK, g12.RW
dag3, dag4, neg, f40, mf_row = g12.dag3, g12.dag4, g12.neg, g12.f40, g12.mf_row
AZ, AN, AV, AF, AC, AI = B["az"], B["an"], B["av"], B["af"], B["ac"], B["ai"]
SV, SZ, MN, MV = B["sv"], B["sz"], B["mn"], B["mv"]


# ------------------------------------------------------------------ op rows

def mk(op, regs=None, **kw):
    """g12.mk plus `modify` (no register read; fields ireg, mreg)."""
    if op == "modify":
        row = g12.mk("dm_load_post", regs, **kw)
        row["op"] = "modify"
        return row
    return g12.mk(op, regs, **kw)


def op_row(inp):
    """Full row: inputs plus the v13 primary's outcome. Raises v13.Ambiguous."""
    row = {k: inp[k] for k in ROW_IN}
    ins, m = g12.machine(inp)
    try:
        out = v13.execute(ins, m)
    except v13.Rejected as e:
        row.update(status=e.error, computed=None, result=None, dag_out=None, dm_out=None, status_out=None)
        return row
    res = {}
    for k in sorted(out["result"]):
        r, x = out["result"][k]
        res[f"R{k}"], res[f"X{k}"] = h8(r), h2(x)
    res["unknown"] = v13.names(out["unknown"])
    row.update(status="ok", computed=out["computed"], result=res,
               dag_out={k: h8(v) for k, v in out["dag_out"].items()},
               dm_out={h8(a): h8(v) for a, v in sorted(out["dm_out"].items())}, status_out=h6(out["status"]))
    return row


def sh(op, x, y, z=None, tag="fixed", **kw):
    regs = {0: x, 1: y & M32}
    if v12.v10.is_or(op):
        regs[2] = z if z is not None else 0
        return mk(op, regs, rn=2, rx=0, ry=1, tag=tag, **kw)
    return mk(op, regs, rn=0 if op == "btst_r" else 3, rx=0, ry=1, tag=tag, **kw)


def spec(bit6, len6, hi=0):
    return (hi << 12) | (len6 << 6) | bit6


HAND = [
    # F1 (MM-002)
    (sh("ashift_r", 0x80000001, 1), ok({3: (2, 0)}, SV), "F1: ASHIFT 0x80000001 BY 1 overflows, sv = 1 (OBS n1)"),
    (sh("ashift_r", 0xC0000000, 1), ok({3: (SIGN, 0)}, 0), "F1: ASHIFT 0xC0000000 BY 1 keeps the sign, sv = 0 (OBS lost1)"),
    (sh("ashift_r", 0, 4), ok({3: (0, 0)}, SZ), "F1: ASHIFT 0 BY 4, sv = 0 (MM-002: v0.12 said 1)"),
    (sh("ashift_r", 0x40000000, 1), ok({3: (SIGN, 0)}, SV), "F1: ASHIFT 0x40000000 BY 1, sv = 1 (OBS lost0)"),
    (sh("ashift_r", 0x12345678, 32), ok({3: (0, 0)}, SV | SZ), "F1: ASHIFT BY 32, x != 0: sv = 1 (OBS n32)"),
    (sh("ashift_r", 0, 33), ok({3: (0, 0)}, SZ), "F1: ASHIFT 0 BY 33: sv = 0 (HYP)"),
    (sh("ashift_r", 0x80000000, -32), ok({3: (M32, 0)}, 0), "F1: ASHIFT BY -32: sv = 0 (OBS m32)"),
    # F2
    (sh("or_ashift_r", 1, 1, 0), ok({2: (2, 0)}, 0, ["sv"]), "F2: OR ASHIFT BY 1: sv unknown"),
    (sh("or_ashift_r", 0x80000000, -1, 0), ok({2: (0xC0000000, 0)}, 0), "F2: OR ASHIFT BY -1: sv = 0"),
    (sh("or_ashift_r", 0x80000000, -32, 0), ok({2: (M32, 0)}, 0, ["sv"]), "A13-1: OR ASHIFT BY -32: sv unknown"),
    (sh("or_ashift_r", 0x80000000, -31, 0), ok({2: (M32, 0)}, 0), "A13-1: OR ASHIFT BY -31: sv = 0"),
    (mk("ashift_i", {0: 0}, rn=2, rx=0, imm=1), ok({2: (0, 0)}, SZ, ["sv"]), "A13-2 (F2i): ASHIFT 0 BY 1 imm: sv unknown"),
    (mk("or_ashift_i", {0: 1, 2: 0}, rn=2, rx=0, imm=0xFFF), ok({2: (0, 0)}, SZ), "A13-2 (F2i): OR ASHIFT BY -1 imm: sv = 0"),
    (mk("lshift_i", {0: 0}, rn=2, rx=0, imm=1), ok({2: (0, 0)}, SV | SZ), "not changed: LSHIFT 0 BY 1 imm: sv = 1 (V10)"),
    # F3
    (sh("lshift_r", 0, 1), ok({3: (0, 0)}, SV | SZ), "F3: LSHIFT 0 BY 1: sv = 1 (OBS x0)"),
    (sh("lshift_r", 0x12345678, 0x100), ok({3: (0, 0)}, SV | SZ), "F3: LSHIFT BY 0x100: sv = 1 (OBS c100)"),
    (sh("lshift_r", 0, 40), ok({3: (0, 0)}, SV | SZ), "F3: LSHIFT 0 BY 40: sv = 1 (HYP)"),
    (sh("or_lshift_r", 1, -40, 0), ok({2: (0, 0)}, SZ), "F3: OR LSHIFT BY -40: sv = 0"),
    # F4
    (sh("bset_r", 0, -1), ok({3: (0, 0)}, SV | SZ), "F4: BSET BY -1: sv = 1 (OBS pm1)"),
    (sh("btgl_r", 5, 128), ok({3: (5, 0)}, SV), "F4: BTGL BY 128: sv = 1 (OBS p128)"),
    (sh("bclr_r", 5, 31), ok({3: (5, 0)}, 0), "F4: BCLR BY 31: sv = 0"),
    # F5
    (sh("btst_r", 0, 128), ok({}, SV | SZ), "F5: BTST BY 128: sz = sv = 1, nothing written (OBS p128)"),
    (sh("btst_r", M32, -32), ok({}, SV | SZ), "F5: BTST 0xFFFFFFFF BY -32 (OBS pm32)"),
    (sh("btst_r", M32, 31), ok({}, 0), "F5 inside: BTST BY 31 of a set bit"),
    (mk("btst_i", {0: 5}, rn=0, rx=0, imm=0xFFF), err(NUM), "not changed: BTST BY -1 immediate"),
    # F6 / F7
    (sh("fdep_r", 0xA5C3F00F, 0x1204), ok({3: (0xF0, 0)}, 0), "F6: y[31:12] ignored, sv = 0 (OBS hi_1204)"),
    (sh("fdep_r", 0xA5C3F00F, 0x004), ok({3: (0, 0)}, SZ), "F6: len6 = 0, bit6 = 4: sv = 0 (OBS len0)"),
    (sh("fdep_r", 0xA5C3F00F, 0x020), ok({3: (0, 0)}, SZ), "F6: len6 = 0, bit6 = 32: sv = 0"),
    (sh("fdep_r", 0xA5C3F00F, 0x021), ok({3: (0, 0)}, SZ, ["sv"]), "F6: len6 = 0, bit6 = 33: sv unknown"),
    (sh("fext_r", 0xA5C3F00F, 0x840), ok({3: (0xA5C3F00F, 0)}, SV), "F6: len6 = 33: sv = 1 (OBS len33)"),
    (sh("fext_se_r", 0xA5C3F00F, 0x07F), ok({3: (0, 0)}, SV | SZ), "F6: 63 + 1: sv = 1 (OBS over_63_1)"),
    (sh("or_fdep_se_r", 0xA5C3F00F, 0x840, 0), ok({2: (0xA5C3F00F, 0)}, 0, ["sv"]), "F7: unchanged, sv unknown"),
    # F8
    (mk("fix_f32", {1: F31H}, rn=2, rx=1), ok({2: (M32, 0)}, AF | AV | AI, ["avs", "ais"]),
     "F8: FIX -> +2^31: an = 0, av = ai = 1; avs, ais unknown (OBS edge_p)"),
    (mk("fix_f32", {1: F31H}, rn=2, rx=1, st=B["avs"] | B["ais"]),
     ok({2: (M32, 0)}, AF | AV | AI | B["avs"] | B["ais"]), "F8: avs, ais already 1 stay known"),
    (mk("trunc_f32", {1: FM31}, rn=2, rx=1), ok({2: (SIGN, 0)}, AF | AN), "F8: TRUNC -> -2^31: av = ai = 0 (OBS min)"),
    (mk("trunc_by_f32", {1: ONE, 2: 31}, rn=2, rx=1, ry=2, mode1=D), ok({2: (M32, 0)}, AF | AV | AI, ["avs", "ais"]),
     "F8: TRUNC 1.0 BY 31 under RND32 = 1"),
    (mk("fix_f32", {1: (0x4F000000, 0x01)}, rn=2, rx=1), err(NUM), "not changed: FIX above 2^31"),
    # F9
    (mk("mul_f32", {1: 0xC0A00000, 2: 0}, rn=0, rx=1, ry=2), ok({0: (SIGN, 0)}, MN), "F9: -5 * +0: mn = 1 (OBS)"),
    (mk("mul_f32", {1: 0xC0A00000, 2: 0}, rn=0, rx=1, ry=2, mode1=D), err(NUM), "F9 not lifted under RND32 = 1"),
    (mf_row("mf_mul_add", NEG_ONE, 0, ONE, ONE, Z, "x", rn=8, ra=8), ok({8: (TWO, 0)}, AF | MN),
     "F9: discarded -0 product: mn = 1 (OBS prec_neg0)"),
    # F10
    (mf_row("mf_mul_add", BIG, BIG, ONE, ONE, Z, "x", rn=8, ra=8), ok({8: (TWO, 0)}, AF | MV, ["mvs"]),
     "F10: positive discarded overflow: mv = 1; mvs unknown; mus, mis unchanged (OBS prec_ovf)"),
    (mf_row("mf_mul_add", BIG, BIG, ONE, ONE, Z, "x", rn=8, ra=8, st=B["mvs"] | B["mis"]),
     ok({8: (TWO, 0)}, AF | MV | B["mvs"] | B["mis"]), "F10: mvs already 1 stays known"),
    (mf_row("mf_mul_add", 0xFF000000, TWO, ONE, ONE, Z, "x", rn=8, ra=8, st=B["mus"] | B["mis"]),
     ok({8: (TWO, 0)}, AF | B["mus"] | B["mis"], ["mn", "mv", "mu", "mi", "mvs"]),
     "F10: negative discarded overflow: unchanged (unknown)"),
    (mf_row("mf_mul_add", BIG, BIG, ONE, ONE, Z, "x", rn=1, ra=8), err(NUM), "not changed: overflow product written"),
    # F11
    (mk("add_f32", {1: 0x40A00000, 2: 0xC0A00000}, rn=0, rx=1, ry=2), ok({0: (0, 0)}, AZ | AF), "F11: 5 + (-5) = +0"),
    # B2
    (mk("modify", ireg=1, mreg=1, dag_in=dag3(BUF + 3, 1, 4)), ok({}, 0), "B2: MODIFY wraps up (OBS wrap_up)"),
    (mk("modify", ireg=1, mreg=1, dag_in=dag3(BUF, -1, 4)), ok({}, 0), "B2: MODIFY wraps down (OBS wrap_down)"),
    (mk("modify", ireg=1, mreg=1, dag_in=dag3(BUF + 1, 4, 4)), ok({}, 0), "B2: M = L keeps I (OBS m_eq_l)"),
    (mk("modify", ireg=1, mreg=1, dag_in=dag3(BUF + 1, -4, 4)), err(US), "B2: M = -L"),
    (mk("modify", ireg=7, mreg=1, dag_in=dag3(BUF + 1, 1, 0, a=7)), err(US), "B2: I7"),
    (mk("modify", ireg=1, mreg=8, dag_in={"I1": BUF, "L1": 0, "B1": BUF}), err(BR), "B2: M8"),
    (mk("modify", ireg=2, mreg=3, dag_in=dag3(0, -1, 0, b=0, a=2, mreg=3), unk=["az", "sv"]), ok({}, 0, ["az", "sv"]),
     "B2: L = 0 wraps mod 2^32; unknown flags carried"),
    (mk("modify", ireg=1, mreg=1, rn=5, rx=3, ry=4, ra=6, rs=7, rxa=8, rya=12, imm=0x1234,
        dag_in=dag3(BUF + 3, 1, 4)), ok({}, 0), "A13-6: MODIFY ignores rn rx ry ra rs rxa rya imm"),
    (mk("modify", ireg=1, mreg=1, cond="eq", st=AZ, dag_in=dag3(BUF + 3, 1, 4)), err(UNS), "A13-6: MODIFY with a condition"),
    (mk("modify", ireg=1, mreg=1, dag="i", dag_in=dag3(BUF + 3, 1, 4)), err(UNS), "A13-6: MODIFY with dag set"),
    # B3
    (mk("dm_load_post", rn=2, ireg=1, mreg=1, cond="eq", st=AZ, dag_in=dag3(BUF + 2, 1, 0, b=0), dm_in=MARK,
        regions=RW), ok({2: (0x66, 0)}, AZ), "B3: IF EQ load, true (OBS t_2)"),
    (mk("dm_load_post", rn=2, ireg=1, mreg=1, cond="eq", dag_in=dag3(BUF + 2, 1, 0, b=0), dm_in=MARK, regions=RW),
     ok({}, 0), "B3: IF EQ load, false: nothing (OBS f_2)"),
    (mk("dm_load_post", rn=2, ireg=1, mreg=1, cond="eq", unk=["az"], dag_in=dag3(BUF + 2, 1, 0, b=0), dm_in=MARK,
        regions=RW), err(US), "B3: condition on an unknown flag"),
    (mk("dm_store_post", {2: 5}, rn=2, ireg=1, mreg=1, cond="ne", st=AZ, dag_in=dag3(BUF + 9, 1, 4), regions=RW),
     ok({}, AZ, [], {}), "B3: false condition skips the DAG checks (I outside the buffer)"),
    (mk("dm_store_post", {2: 5}, rn=2, ireg=1, mreg=1, cond="eq", st=AZ, dag_in=dag3(BUF + 9, 1, 4), regions=RW),
     err(US), "B3: true condition: I outside the buffer"),
    (mk("dm_store_post", rn=16, ireg=1, mreg=1, cond="ne", st=AZ, dag_in=dag3(BUF, 1, 0), regions=RW), err(BR),
     "B3: bad_register before the condition"),
]


HAND_DAG = {  # note -> the expected dag_out entries (I after MODIFY / the B3 postmodify)
    "A13-6: MODIFY ignores rn rx ry ra rs rxa rya imm": {"I1": BUF},
    "B2: MODIFY wraps up (OBS wrap_up)": {"I1": BUF}, "B2: MODIFY wraps down (OBS wrap_down)": {"I1": BUF + 3},
    "B2: M = L keeps I (OBS m_eq_l)": {"I1": BUF + 1},
    "B2: L = 0 wraps mod 2^32; unknown flags carried": {"I2": M32},
    "B3: IF EQ load, true (OBS t_2)": {"I1": BUF + 3},
}


def hand_rows():
    if set(HAND_DAG) - {note for _, _, note in HAND}:
        raise AssertionError("HAND_DAG names a missing hand row")
    rows = []
    for idx, (inp, exp, note) in enumerate(HAND):
        row = op_row(dict(inp, tag="hand"))
        check(idx, note, row, exp)
        for k, v in HAND_DAG.get(note, {}).items():
            if row["dag_out"].get(k) != h8(v):
                raise AssertionError(f"hand row {idx} ({note}): {k} = {row['dag_out'].get(k)}, expected {h8(v)}")
        rows.append(row)
    return rows


# ------------------------------------------------------------------ coverage: Part A

XS = (0x80000001, 0x12345678, 3, 0x40000000, 0, 0xC0000000, 0xFFFFFFFF, 0x7FFFFFFF, 1, 0x80000000, 0x00010000)
NS = (1, 2, 4, 15, 30, 31, 32, 33, 40, 63, 64, 256, 0x7FFFFFFF, 0, -1, -4, -31, -32, -33, -40, -256, -0x80000000)


def tag_by(row, label):
    return dict(row, tag=label)


def cov_shift():
    rows = []
    for mode1 in (Z, CARD):
        for j, x in enumerate(XS):
            for n in NS:
                st = ALL & ~v13.SHF if (j + n) % 3 == 0 else 0
                r = sh("ashift_r", x, n, mode1=mode1, st=st)
                sv = v13.sv_v13("ashift_r", x, n & M32)
                lab = "nle0" if n <= 0 else ("sv1" if sv else "sv0")
                rows.append(tag_by(r, f"F1:{lab}"))
                for op in ("lshift_r", "or_lshift_r"):
                    rows.append(tag_by(sh(op, x, n, 0x0F000000 if j % 2 else 0, mode1=mode1, st=st),
                                       f"F3:{'pos' if n > 0 else 'nle0'}{':big' if abs(n) >= 32 else ''}"))
                rows.append(tag_by(sh("or_ashift_r", x, n, 0x00F00000 if j % 2 else 0, mode1=mode1, st=st),
                                   f"F2:{'unknown' if n > 0 else 'nle0' if n >= -31 else 'le_m32'}"))
                if j < 3:
                    rows.append(tag_by(sh("rot_r", x, n, mode1=mode1), "nc:rot"))
    # F2i (A13-2): ashift_i, or_ashift_i sv unknown for n > 0, 0 for n <= 0; the other _i forms unchanged
    for x in (0, 0xC0000000, 0x80000001, 0x12345678):
        for n in (1, 2, 4, 30, 31, 0, -1, -4, -31):
            for op in ("ashift_i", "lshift_i", "or_ashift_i", "or_lshift_i", "rot_i"):
                regs = {0: x}
                if op.startswith("or_"):
                    regs[2] = 0x0F000000 if n % 2 else 0
                tag = f"F2i:{'pos' if n > 0 else 'nle0'}" if op in ("ashift_i", "or_ashift_i") else "nc:imm"
                rows.append(mk(op, regs, rn=2, rx=0, imm=n & 0xFFF, st=ALL & ~v13.SHF if n % 3 == 0 else 0,
                               tag=tag))
    return rows


PS = (0, 1, 5, 31, 32, 33, 63, 64, 127, 128, 255, 256, 0x7FFFFFFF, -1, -2, -31, -32, -33, -128, -0x80000000)


def cov_bit():
    rows = []
    for mode1 in (Z, CARD):
        for j, p in enumerate(PS):
            for x in (0, 0xFFFFFFFF, 0x80000001, 0x00000020):
                st = ALL if (j + x) % 2 else 0
                for op in ("bclr_r", "bset_r", "btgl_r"):
                    rows.append(tag_by(sh(op, x, p, mode1=mode1, st=st & ~v13.SHF if st else 0),
                                       f"F4:{'out' if p < 0 or p > 31 else 'in'}"))
                rows.append(tag_by(sh("btst_r", x, p, mode1=mode1, st=st),
                                   f"F5:{'lifted' if p < 0 or p > 127 else 'inside'}"))
    for p in (-1, 128, 31):
        rows.append(mk("btst_i", {0: 5}, rn=0, rx=0, imm=p & 0xFFF, tag="nc:imm"))
        rows.append(mk("bset_i", {0: 5}, rn=2, rx=0, imm=p & 0xFFF, tag="nc:imm"))
    return rows


SPECS = (spec(4, 8), spec(24, 8), spec(0, 32), spec(1, 31), spec(31, 1), spec(0, 1), spec(28, 8), spec(2, 31),
         spec(1, 32), spec(32, 1), spec(63, 1), spec(40, 8), spec(0, 33), spec(0, 40), spec(0, 63), spec(20, 20),
         spec(31, 2), spec(63, 63), spec(4, 8, 1), spec(4, 8, 0xFFFFF), spec(24, 8, 0x80000),
         spec(0, 0), spec(4, 0), spec(31, 0), spec(32, 0), spec(33, 0), spec(40, 0), spec(63, 0), spec(4, 0, 1),
         spec(33, 0, 0xFFFFF))


def cov_field():
    rows = []
    for mode1 in (Z, CARD):
        for j, y in enumerate(SPECS):
            bit6, len6 = v13.field_spec(y)
            lab = "len_ge1" if len6 >= 1 else ("len0_le32" if bit6 <= 32 else "len0_gt32")
            for k, op in enumerate(("fdep_r", "fdep_se_r", "or_fdep_r", "fext_r", "fext_se_r", "or_fdep_se_r")):
                x = (0xA5C3F00F, 0, 0xFFFFFFFF, 0x80000001)[(j + k) % 4]
                st = ALL & ~v13.SHF if (j + k) % 3 == 0 else 0
                f = "F7" if op == "or_fdep_se_r" else "F6"
                lab7 = ("inside" if v12.in_v10_domain(op, y) else "unknown") if f == "F7" else lab
                rows.append(tag_by(sh(op, x, y, 0x0F000000 if j % 2 else 0, mode1=mode1, st=st), f"{f}:{lab7}"))
    for imm in (spec(4, 8), spec(4, 0), spec(28, 8)):
        rows.append(mk("fdep_i", {0: 0xA5C3F00F}, rn=3, rx=0, imm=imm, tag="nc:imm"))
    return rows


def cov_fix():
    rows = []
    vals = [(F31H, "fixpos"), (F31, "pos"), (FM31, "neg"), (neg(F31H), "fixneg"), (f40((1 << 31) - 1), "inside"),
            (f40(-(1 << 31) + 1), "inside"), ((0x4EFFFFFF, 0xFE), "inside"), ((0x4F000000, 0x01), "above"),
            ((0xCF000000, 0x01), "above"), (f40(1 << 32), "above")]
    stickies = [(0, 0), (B["avs"], 0), (B["ais"], 0), (B["avs"] | B["ais"], 0), (ALL & ~v13.ALU_ASTAT, 0),
                (0, B["avs"]), (B["ais"], B["avs"]), (0, B["avs"] | B["ais"])]
    for mode1 in MODES:
        for i, (a, side) in enumerate(vals):
            if side == "above" and mode1 == D:
                continue                                  # RND32 = 1 flushes x: 2^31 + 1 reads as 2^31
            for op in ("fix_f32", "trunc_f32"):
                s = side
                if side.startswith("fix"):
                    s = side[3:] if op == "fix_f32" else "inside"
                for st, u in (stickies if s in ("pos", "neg") else stickies[:2]):
                    rows.append(mk(op, {1: a}, rn=2, rx=1, mode1=mode1, st=st, unk=u,
                                   tag=f"F8:{s}" if s in ("pos", "neg", "inside") else "nc:fix_above"))
        for a, sc in ((ONE, 31), (NEG_ONE, 31), ((0x3F7FFFFF, 0xFF), 31), ((0xBF7FFFFF, 0xFF), 31), (ONE, 30),
                      (ONE, 32), (0x40000000, 30)):
            for op in ("fix_by_f32", "trunc_by_f32"):
                for st, u in stickies[:4:3]:
                    rows.append(mk(op, {1: a, 2: sc & M32}, rn=2, rx=1, ry=2, mode1=mode1, st=st, unk=u, tag="F8"))
    return rows


def cov_mul():
    rows = []
    for mode1 in MODES:
        side = "rnd32_1" if mode1 == D else "lifted"
        for a, b in ((0, 0xC0A00000), (0xC0A00000, 0), (0, NEG_ONE), ((0xBF800000, 0x5A), 0), (0x80800000, 0),
                     (0xCF000000, 0)):
            for st, u in ((0, 0), (MN | MV | B["mvs"], 0), (0, MN)):
                rows.append(mk("mul_f32", {1: a, 2: b}, rn=0, rx=1, ry=2, mode1=mode1, st=st, unk=u, tag=f"F9:{side}"))
        for a, b in ((0, 0), (0, ONE), ((ONE, 0x01), 0)):
            rows.append(mk("mul_f32", {1: a, 2: b}, rn=0, rx=1, ry=2, mode1=mode1, st=MN, tag="F9:inside"))
        for a, b in ((0x40A00000, 0x80000000), (0x80000000, NEG_ONE)):
            rows.append(mk("mul_f32", {1: a, 2: b}, rn=0, rx=1, ry=2, mode1=mode1, tag="nc:neg0_operand"))
        for op in ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub"):
            rows.append(mf_row(op, NEG_ONE, 0, ONE, ONE5, mode1, f"F9:{side}"))
            rows.append(mf_row(op, 0, 0xC0000000, ONE, ONE5, mode1, f"F9:{side}", rn=9))
            if op == "mf_mul_addsub":
                rows.append(mf_row(op, 0, 0xC0000000, ONE, ONE5, mode1, f"F9:{side}", rn=10))
            rows.append(mf_row(op, 0, ONE, ONE, ONE5, mode1, "F9:inside", rn=9))
    return rows


def cov_prec():
    rows = []
    pos = ((BIG, BIG), (0xFF000000, 0xC0000000), ((0x7F000000, 0x01), (0x3FFFFFFF, 0xFE)))
    negs = ((0xFF000000, 0x40000000), (BIG, BIG | SIGN))
    known1 = B["mus"] | B["mis"]
    for mode1 in MODES:
        side = "rnd32_1" if mode1 == D else None
        for op in ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub"):
            for rn in [9] + ([10] if op == "mf_mul_addsub" else []):
                for xm, ym in pos:
                    for st, u in ((0, 0), (B["mvs"] | B["mos"], 0), (B["mus"] | B["mis"] | MN, 0), (0, B["mvs"]),
                                  (B["mis"], B["mus"]), (ALL & ~(v13.ALU_ASTAT | v13.MUL_ASTAT), 0)):
                        rows.append(mf_row(op, xm, ym, ONE, ONE5, mode1, f"F10:{side or 'pos'}", st=st, unk=u, rn=rn))
                for xm, ym in negs:
                    # ruling Q13-2: mus, mis known 0, known 1, unknown, mixed (the v0.12 L8 rule)
                    for st, u, q in ((known1, 0, ""), (B["mus"], B["mis"], ""), (0, known1, ""),
                                     (known1 | B["mvs"], 0, ""), (0, 0, ":q13_2"), (B["mvs"], 0, ":q13_2"),
                                     (B["mus"], 0, ":q13_2"), (0, B["mus"], ":q13_2"),
                                     (ALL & ~(v13.ALU_ASTAT | v13.MUL_ASTAT | known1), 0, ":q13_2")):
                        tag = f"F10:{side}" if side else f"F10:neg{q}"
                        rows.append(mf_row(op, xm, ym, ONE, ONE5, mode1, tag, st=st, unk=u, rn=rn))
            rows.append(mf_row(op, BIG, BIG, ONE, ONE5, mode1, "nc:overflow_written"))
    return rows


def cov_sum():
    rows = []
    sums = [(0x40A00000, 0xC0A00000, "obs"), (0xC0A00000, 0x40A00000, "obs"), (ONE5, 0xBFC00000, "hyp"),
            (0, 0, "hyp"), (0x7F7FFFFF, 0xFF7FFFFF, "hyp"), (0x00800000, 0x80800000, "hyp")]
    for mode1 in MODES:
        for a, b, ev in sums:
            t = "nc:rnd32_1" if mode1 == D else f"F11:{ev}"
            rows.append(mk("add_f32", {1: a, 2: b}, rn=0, rx=1, ry=2, mode1=mode1, tag=t))
        rows.append(mf_row("mf_mul_addsub", 0x40000000, 0x40400000, ONE, ONE, mode1,
                           "nc:rnd32_1" if mode1 == D else "F11:obs", rn=1, ra=2, rs=3))
    return rows


def cov_notchanged():
    rows = []
    for op in ("dm_load_post", "modify"):
        rows.append(mk(op, rn=2, ireg=1, mreg=1, dag_in=dag3(BUF + 1, -4, 4), dm_in=MARK if op != "modify" else None,
                       regions=RW, tag="nc:m_minus_l"))
        rows.append(mk(op, rn=2, ireg=7, mreg=1, dag_in=dag3(BUF + 1, 1, 4, a=7), dm_in=MARK if op != "modify" else None,
                       regions=RW, tag="nc:i7"))
    rows.append(mk("dm_load_post6", rn=2, ireg=7, imm=0x01, dag_in=dag4(BUF, 4, a=7), dm_in=MARK, regions=RW,
                   tag="nc:i7"))
    rows.append(mk("add_f32", {1: 0x40A00000, 2: 0x80000000}, rn=0, rx=1, ry=2, tag="nc:neg0_operand"))
    return rows


# ------------------------------------------------------------------ coverage: Part B (op rows)

def cov_modify():
    rows = []
    cases = [  # (off, m, ln, label)
        (0, 1, 0, "linear"), (0, -1, 0, "linear"), (5, 7, 0, "linear"), (3, 1, 4, "wrap_up"), (0, -1, 4, "wrap_down"),
        (1, 1, 4, "inside"), (2, -3, 4, "wrap_down"), (1, 3, 4, "wrap_up"), (1, 4, 4, "m_eq_l"), (0, 4, 4, "m_eq_l"),
        (3, 4, 4, "m_eq_l"), (0, 1, 1, "m_eq_l"), (0, 0, 1, "inside"), (7, 1, 8, "wrap_up"), (7, 7, 8, "wrap_up"),
        (0, -7, 8, "wrap_down"), (1, -4, 4, "m_minus_l"), (0, -1, 1, "m_minus_l"), (1, 5, 4, "m_range"),
        (1, -5, 4, "m_range"), (4, 1, 4, "i_outside"), (-1, 1, 4, "i_outside")]
    for mode1 in (Z, CARD):
        for a, b in ((1, 1), (0, 7), (6, 2)):
            for j, (off, m, ln, lab) in enumerate(cases):
                u = ["az", "mn"] if j % 5 == 0 else []
                st = AZ | SV if j % 3 == 0 and not u else 0
                rows.append(mk("modify", ireg=a, mreg=b, dag_in=dag3((BUF + off) & M32, m, ln, a=a, mreg=b),
                               mode1=mode1, st=st, unk=u, tag=f"B2:{lab}"))
        big = (1 << 31) - 1
        rows.append(mk("modify", ireg=3, mreg=0, dag_in=dag3(0x40000000, big, big, b=0x10000000, a=3, mreg=0),
                       mode1=mode1, tag="B2:m_eq_l"))
        rows.append(mk("modify", ireg=3, mreg=0, dag_in=dag3(0x40000000, 1, 1 << 31, b=0x10000000, a=3, mreg=0),
                       mode1=mode1, tag="B2:l_max"))
        rows.append(mk("modify", ireg=3, mreg=0, dag_in=dag3(0xFFFFFFF0, 1, 0x20, b=0xFFFFFFF0, a=3, mreg=0),
                       mode1=mode1, tag="B2:b_plus_l"))
        rows.append(mk("modify", ireg=7, mreg=7, dag_in=dag3(BUF, 1, 0, a=7, mreg=7), mode1=mode1, tag="B2:i7"))
        rows.append(mk("modify", ireg=7, mreg=1, dag_in=dag3(BUF, 1, 4, a=7), mode1=mode1, tag="B2:i7"))
        rows.append(mk("modify", ireg=8, mreg=1, dag_in={"M1": 1}, mode1=mode1, tag="B2:bad_register"))
        rows.append(mk("modify", ireg=1, mreg=9, dag_in={"I1": BUF, "L1": 0, "B1": BUF}, mode1=mode1,
                       tag="B2:bad_register"))
    rows.append(mk("modify", ireg=1, mreg=1, dag_in=dag3(BUF, 1, 0), mode1=0x00008000, tag="B2:mode1"))
    rows.append(mk("modify", ireg=1, mreg=1, dag_in=dag3(BUF, 1, 0), st=AZ, unk=["az"], canonical=False,
                   tag="B2:noncanonical"))
    return rows


COND_STATES = [  # (status, unknown names)
    (0, []), (AZ, []), (AN, []), (AF, []), (AZ | AF, []), (AN | AF, []), (AV, []), (AV | AF, []), (AZ | AN, []),
    (0, ["az"]), (AF, ["an"]), (AZ, ["an"]), (0, ["af", "av"]), (AN | AF, ["az"]), (0, ["az", "an", "af", "av"]),
    (AZ, ["sv", "mn"]),
]


def cond_label(cond, st, u):
    try:
        return "true" if v13.cond_true(cond, st, v13.mask_of(u)) else "false"
    except v13.Rejected as e:
        return "unknown" if e.cls == "cond_unknown" else "unsupported"


def cov_condmove():
    rows = []
    for cond in v13.TERMS:
        for j, (st, u) in enumerate(COND_STATES):
            lab = cond_label(cond, st, u)
            ln, off, m = ((0, 2, 1), (4, 3, 1), (4, 1, 4), (8, 0, -3))[j % 4]
            kw = dict(rn=5, ireg=1, mreg=1, cond=cond, st=st, unk=u, regions=RW,
                      dag_in=dag3(BUF + off, m, ln, b=BUF if ln else 0), tag=f"B3:{cond}:{lab}")
            rows.append(mk("dm_load_post", dm_in=MARK, mode1=CARD, **kw))
            rows.append(mk("dm_store_post", {5: (0x37, 0x11)}, mode1=Z, **kw))
    # false conditions never fail a DAG check; true ones do
    for cond, st in (("eq", 0), ("eq", AZ), ("lt", AF), ("lt", AN | AF)):
        lab = cond_label(cond, st, [])
        for dagin, dm, regions, what in ((dag3(BUF + 9, 1, 4), MARK, RW, "i_outside"),
                                         (dag3(BUF + 1, -4, 4), MARK, RW, "m_minus_l"),
                                         (dag3(0x8000, 1, 0, b=0), {}, RW, "bad_address"),
                                         (dag3(BUF + 1, 5, 4), MARK, RW, "m_range")):
            rows.append(mk("dm_load_post", rn=5, ireg=1, mreg=1, cond=cond, st=st, dag_in=dagin, dm_in=dm,
                           regions=regions, tag=f"B3:{cond}:{lab}:{what}"))
            rows.append(mk("dm_store_post", {5: 9}, rn=5, ireg=1, mreg=1, cond=cond, st=st, dag_in=dagin,
                           regions=regions, tag=f"B3:{cond}:{lab}:{what}"))
        rows.append(mk("dm_load_post", rn=5, ireg=7, mreg=1, cond=cond, st=st, dag_in=dag3(BUF, 1, 0, a=7),
                       dm_in=MARK, regions=RW, tag=f"B3:{cond}:{lab}:i7"))
        rows.append(mk("dm_load_post", rn=16, ireg=1, mreg=1, cond=cond, st=st, dag_in=dag3(BUF, 1, 0), dm_in=MARK,
                       regions=RW, tag=f"B3:{cond}:{lab}:bad_register"))
    return rows


def f8_side(row):
    """F8 rows: the side from the outcome (RND32 = 1 flushes x, so 2^31 - 1/2 reads as 2^31 - 128)."""
    if row["status"] != "ok" or not row["tag"].startswith("F8:"):
        return row["tag"]
    r = row["result"]["R2"]
    return "F8:pos" if r == "ffffffff" else "F8:neg" if r == "80000000" else "F8:inside"


def coverage_rows():
    rows = (cov_shift() + cov_bit() + cov_field() + cov_fix() + cov_mul() + cov_prec() + cov_sum() + cov_notchanged()
            + cov_modify() + cov_condmove())
    out = []
    for r in rows:
        row = op_row(r)
        row["tag"] = f8_side(row)
        out.append(row)
    return out


# ------------------------------------------------------------------ T3 round 3 flag replays (OBS)
# Inputs copied from integration/studio_kit/observed/t3r3-20261229-142157.tsv; the dataflow from the
# probe sources integration/studio_kit/t3r3/<module>.s. oracle.v13.studio re-reads the table and compares
# every flag v0.13 reports known (and every value) with both halves.

T3R3_FLAGS = {
    "t3_shfl.dsp": [("n0", (0x12345678, 0, 0)), ("n1", (0x80000001, 1, 0)), ("n4", (0x12345678, 4, 0xF0)),
                    ("n31", (3, 31, 0)), ("n32", (0x12345678, 32, 0)), ("n33", (0x12345678, 33, 0)),
                    ("m1", (0x80000001, M32, 0)), ("m31", (SIGN, 0xFFFFFFE1, 0)), ("m32", (SIGN, 0xFFFFFFE0, 0)),
                    ("m40", (M32, 0xFFFFFFD8, 0)), ("c100", (0x12345678, 0x100, 0)), ("orsz", (0, 4, 0x00FF0000)),
                    ("x0", (0, 1, 0)), ("lost0", (0x40000000, 1, 0)), ("lost1", (0xC0000000, 1, 0))],
    "t3_btfl.dsp": [("p0", (0, 0)), ("p31", (M32, 31)), ("p32", (0, 32)), ("p127", (M32, 127)), ("p128", (0, 128)),
                    ("p100", (M32, 0x100)), ("pm1", (0, M32)), ("pm32", (M32, 0xFFFFFFE0))],
    "t3_fdfl.dsp": [("in_204", (0xA5C3F00F, 0x204, 0)), ("len0", (0xA5C3F00F, 0x004, 0x0F000000)),
                    ("len33", (0xA5C3F00F, 0x840, 0)), ("over_28_8", (0xA5C3F00F, 0x21C, 0)),
                    ("over_63_1", (0xA5C3F00F, 0x07F, 0)), ("hi_1204", (0xA5C3F00F, 0x1204, 0)),
                    ("zero_or", (0, 0x204, 0x0F000000))],
    "t3_fixfl.dsp": [("c_1000", (0x3E8, 0x3E800000)), ("edge_p", (0x7FFFFFFF, HALF)), ("over_p", (0x7FFFFFFF, ONE)),
                     ("edge_n", (0x80000001, 0xBF000000)), ("min", (SIGN, 0)), ("trunc_m0p5", (0, 0xBF000000)),
                     ("zsum", (5, 0xC0A00000)), ("zsum_neg", (0xFFFFFFFB, 0x40A00000)),
                     ("prod_neg0", (0xFFFFFFFB, 0)), ("prod_pos0", (5, 0)), ("float_big", (0x01000003, ONE))],
    "t3_alufl.dsp": [("s_1_2", (1, 2)), ("s_2_1", (2, 1)), ("s_max", (0x7FFFFFFF, 1)), ("s_min", (SIGN, 1)),
                     ("s_0_0", (0, 0)), ("s_5_5", (5, 5)), ("s_m1_1", (M32, 1))],
    "t3_mffl.dsp": [("mfor", (ONE, ONE, NEG_ONE, 0xC0000000)), ("c_pos", (TWO, 0x40400000, ONE, ONE)),
                    ("zdiff", (ONE, ONE, ONE, ONE)), ("prec_neg0", (NEG_ONE, 0, ONE, ONE)),
                    ("prec_ovf", (BIG, BIG, ONE, ONE))],
}


class Chain:
    """A probe's straight-line dataflow as rows; each row's input is the previous row's outcome. A row that
    fails (not modelled) makes the flags it would write unknown for the next row (stickies known 1 stay)."""

    def __init__(self, module, tag, regs, st=0, unk=ALL):
        self.module, self.tag = module, tag
        self.r = dict(regs)                         # index -> (r, x)
        self.st, self.unk = st, unk
        self.rows = []

    def add(self, op, outputs, **f):
        ins = {"op": op, "cond": "always", "imm": 0, "dag": "none"}
        for k in FIELDS:
            ins[k] = f.get(k, 0)
        need = v11.reads(ins)
        src = {"table": T3R3_TABLE, "module": self.module, "tag": self.tag, "outputs": outputs}
        inp = mk(op, {k: self.r[k] for k in need}, tag="obs:t3r3", source=src, mode1=CARD, st=self.st,
                 unk=self.unk, **f)
        row = op_row(inp)
        self.rows.append(row)
        if row["status"] == "ok":
            for k, v in row["result"].items():
                if k[0] == "R":
                    self.r[int(k[1:])] = (int(v, 16), int(row["result"]["X" + k[1:]], 16))
            self.st, self.unk = int(row["status_out"], 16), v13.mask_of(row["result"]["unknown"])
        else:
            grp = v13.written_group(op) | v13.STICKY
            self.unk |= grp & ~(self.st & v13.STICKY)
            self.st &= ~self.unk
        return row


STKY_FLAGS = ("aus", "avs", "aos", "ais", "mos", "mvs", "mus", "mis")
STKY_BIT = {"aus": 0, "avs": 1, "aos": 2, "ais": 5, "mos": 6, "mvs": 7, "mus": 8, "mis": 9}
ASTAT_BIT = {"az": 0, "av": 1, "an": 2, "ac": 3, "as": 4, "ai": 5, "mn": 6, "mv": 7, "mu": 8, "mi": 9, "af": 10,
             "sv": 11, "sz": 12, "ss": 13}


def stky_status(word):
    return sum(B[f] for f, b in STKY_BIT.items() if word >> b & 1)


def t3r3_entry_stky():
    """STKY at entry (out0) per (module, tag), read from the observed table (half 0; both halves equal)."""
    out = {}
    path = HERE.parent / "integration" / "studio_kit" / "observed" / T3R3_TABLE
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        mod, tag, _hv, _ins, got, _ = line.split("\t")
        if mod in ("t3_fixfl.dsp", "t3_alufl.dsp", "t3_mffl.dsp"):
            w = [g.split("/") for g in got.split(";")][0]
            if w[0] != w[1]:
                raise AssertionError(f"{mod} {tag}: STKY halves differ")
            out[(mod, tag)] = int(w[0], 16)
    return out


def t3r3_rows():
    rows = []
    entry = t3r3_entry_stky()
    for module, entries in T3R3_FLAGS.items():
        for tag, ins in entries:
            if module in ("t3_shfl.dsp", "t3_btfl.dsp", "t3_fdfl.dsp"):
                regs = {0: ins[0], 1: ins[1], 14: 1}
                if module == "t3_shfl.dsp":
                    regs[2] = ins[2]
                if module == "t3_fdfl.dsp":
                    regs[7] = ins[2]
                c = Chain(module, tag, {k: (v, 0) for k, v in regs.items()})
                c.add("pass_i32", {"out0": "ASTAT"}, rn=14, rx=14)
                if module == "t3_shfl.dsp":
                    c.add("lshift_r", {"out1": "ASTAT", "out5": "R4"}, rn=4, rx=0, ry=1)
                    c.add("ashift_r", {"out2": "ASTAT", "out6": "R5"}, rn=5, rx=0, ry=1)
                    c.add("rot_r", {"out3": "ASTAT", "out7": "R6"}, rn=6, rx=0, ry=1)
                    c.add("or_lshift_r", {"out4": "ASTAT", "out8": "R2"}, rn=2, rx=0, ry=1)
                elif module == "t3_btfl.dsp":
                    c.add("bset_r", {"out1": "ASTAT", "out5": "R2"}, rn=2, rx=0, ry=1)
                    c.add("bclr_r", {"out2": "ASTAT", "out6": "R3"}, rn=3, rx=0, ry=1)
                    c.add("btgl_r", {"out3": "ASTAT", "out7": "R4"}, rn=4, rx=0, ry=1)
                    c.add("btst_r", {"out4": "ASTAT"}, rx=0, ry=1)
                else:
                    c.add("fdep_r", {"out1": "ASTAT", "out6": "R2"}, rn=2, rx=0, ry=1)
                    c.add("fdep_se_r", {"out2": "ASTAT", "out7": "R3"}, rn=3, rx=0, ry=1)
                    c.add("fext_r", {"out3": "ASTAT", "out8": "R4"}, rn=4, rx=0, ry=1)
                    c.add("fext_se_r", {"out4": "ASTAT", "out9": "R5"}, rn=5, rx=0, ry=1)
                    c.add("or_fdep_r", {"out5": "ASTAT", "out10": "R7"}, rn=7, rx=0, ry=1)
            elif module == "t3_fixfl.dsp":
                st = stky_status(entry[(module, tag)])
                c = Chain(module, tag, {0: (ins[0], 0), 1: (ins[1], 0)}, st=st, unk=ALL & ~v13.STICKY)
                c.add("float_i32", {"out1": "ASTAT"}, rn=2, rx=0)
                c.add("add_f32", {"out2": "ASTAT", "out9": "R3"}, rn=3, rx=2, ry=1)
                c.add("fix_f32", {"out3": "ASTAT", "out7": "R4"}, rn=4, rx=3)
                c.add("trunc_f32", {"out4": "ASTAT", "out8": "R5"}, rn=5, rx=3)
                c.add("mul_f32", {"out5": "ASTAT", "out6": "STKY", "out10": "R6"}, rn=6, rx=2, ry=1)
            elif module == "t3_alufl.dsp":
                st = stky_status(entry[(module, tag)])
                c = Chain(module, tag, {0: (ins[0], 0), 1: (ins[1], 0)}, st=st, unk=ALL & ~v13.STICKY)
                c.add("sub_i32", {"out1": "ASTAT", "out6": "R2"}, rn=2, rx=0, ry=1)
                c.add("add_i32", {"out2": "ASTAT", "out7": "R3"}, rn=3, rx=0, ry=1)
                c.add("sub_ci_i32", {"out3": "ASTAT", "out8": "R4"}, rn=4, rx=0, ry=1)
                c.add("comp_i32", {"out4": "ASTAT", "out5": "STKY"}, rx=0, ry=1)
            else:
                st = stky_status(entry[(module, tag)])
                c = Chain(module, tag, {0: (ins[0], 0), 4: (ins[1], 0), 8: (ins[2], 0), 12: (ins[3], 0)}, st=st,
                          unk=ALL & ~v13.STICKY)
                c.add("mf_mul_addsub", {"out1": "ASTAT", "out4": "R1", "out5": "R2", "out6": "R3"}, rn=1, rx=0, ry=4,
                      ra=2, rs=3, rxa=8, rya=12)
                c.add("mf_mul_add", {"out2": "ASTAT", "out3": "STKY", "out7": "R8"}, rn=8, rx=0, ry=4, ra=8, rxa=8,
                      rya=12)
            rows += c.rows
    return rows


# ------------------------------------------------------------------ v0.12 slice

def v12_rows():
    """Every lab.v12ops.v1 row (oracle/v12/ops.json) under v0.13; rows on a Q13 open point are skipped."""
    data = json.loads(V12_FILE.read_text(encoding="utf-8"))
    rows = []
    for r in data["rows"]:
        inp = {k: r[k] for k in ROW_IN}
        inp["tag"] = "v12:" + r["tag"]
        try:
            rows.append(op_row(inp))
        except v13.Ambiguous:
            continue
    return rows


# ------------------------------------------------------------------ programs

W = v13.word
P0 = 0x9000
BODY = {"pass": W(op="pass_i32", rn=2, rx=1), "modify": W(op="modify", ireg=1, mreg=1),
        "shift": W(op="lshift_r", rn=1, rx=1, ry=9), "nop": W(), "dec": W(op="sub_i32", rn=1, rx=1, ry=4)}
PROG_STATE = ("r", "x", "mode1", "dag", "status", "unknown", "pc", "slots", "target", "dm", "regions", "pc_stack",
              "loop_stack")


def dag_all(**kw):
    d = {f"{g}{k}": 0 for g in "IMLB" for k in range(8)}
    d.update(kw)
    return d


def enc_word(w):
    out = {}
    for k in v13.INS_FIELDS:
        out[k] = h8(w[k]) if k in ("imm", "count") else w[k]
    return out


def enc_state(M):
    return {"r": [h8(v) for v in M["r"]], "x": [h2(v) for v in M["x"]], "mode1": h8(M["mode1"]),
            "dag": {k: h8(M["dag"][k]) for k in sorted(M["dag"], key=lambda n: ("IMLB".index(n[0]), int(n[1:])))},
            "status": h6(M["status"]), "unknown": v13.names(M["unknown"]), "pc": h6(M["pc"]), "slots": M["slots"],
            "target": h6(M["target"]), "dm": {h8(a): h8(v) for a, v in sorted(M["dm"].items())},
            "regions": [{"first": h8(g["first"]), "last": h8(g["last"]), "readable": g["readable"],
                         "writable": g["writable"]} for g in M["regions"]], "pc_stack": [h6(v) for v in M["pc_stack"]],
            "loop_stack": [{"end": h6(L["end"]), "remaining": h8(L["remaining"]), "term": L["term"],
                            "ending": L["ending"]} for L in M["loop_stack"]]}


def dec_state(s, pm):
    return {"r": [int(v, 16) for v in s["r"]], "x": [int(v, 16) for v in s["x"]], "mode1": int(s["mode1"], 16),
            "dag": {k: int(v, 16) for k, v in s["dag"].items()}, "status": int(s["status"], 16),
            "unknown": v13.mask_of(s["unknown"]), "pc": int(s["pc"], 16), "slots": s["slots"],
            "target": int(s["target"], 16), "pm": pm, "dm": {int(a, 16): int(v, 16) for a, v in s["dm"].items()},
            "regions": [{"first": int(g["first"], 16), "last": int(g["last"], 16), "readable": g["readable"],
                         "writable": g["writable"]} for g in s["regions"]],
            "pc_stack": [int(v, 16) for v in s["pc_stack"]],
            "loop_stack": [{"end": int(L["end"], 16), "remaining": int(L["remaining"], 16), "term": L["term"],
                            "ending": L["ending"]} for L in s["loop_stack"]]}


def dec_pm(pm):
    out = {}
    for a, w in pm:
        d = dict(w)
        d["imm"], d["count"] = int(w["imm"], 16), int(w["count"], 16)
        out[int(a, 16)] = d
    return out


def prog(tag, M, stop, max_steps, source=None):
    """Program input part. M: v13 machine dict (pm: addr -> word)."""
    return {"tag": tag, "source": source, "pm": [[h6(a), enc_word(M["pm"][a])] for a in sorted(M["pm"])],
            "state_in": enc_state(M), "stop_pc": h6(stop), "max_steps": max_steps}


def prog_row(inp):
    pm = dec_pm(inp["pm"])
    M = dec_state(inp["state_in"], pm)
    e, steps, pc = v13.run(M, int(inp["stop_pc"], 16), inp["max_steps"])
    return dict(inp, status=e, steps=steps, pc=h6(pc), state_out=enc_state(M))


def regs16(**kw):
    r = [0] * 16
    for k, v in kw.items():
        r[int(k[1:])] = v & M32
    return r


def base_machine(pm, r, **kw):
    kw.setdefault("unknown", ALL)
    kw.setdefault("dag", dag_all(I1=BUF, B1=BUF, M1=1))
    kw.setdefault("regions", [{"first": 0xC000, "last": 0xC3FF, "readable": True, "writable": True}])
    return v13.machine(pm=pm, r=r, pc=kw.pop("pc", P0), **kw)


def dot_machine(body, k, term="eq", pre=("pass",), **kw):
    """DO UNTIL term over `body` (kinds), R1 = 1 << (k - 1), R9 = -1 (the t3_dot probes)."""
    pm, a = {}, P0
    for p in pre:
        pm[a] = BODY[p]
        a += 1
    pm[a] = W(op="do_until", imm=len(body), cond=term)
    for i, b in enumerate(body):
        pm[a + 1 + i] = BODY[b]
    r = regs16(R1=1 << (k - 1), R9=-1, R4=1)
    return base_machine(pm, r, **kw), a + 1 + len(body)


T3R3_FORMS = {
    "t3_dot.dsp": ["pass", "modify", "shift"], "t3_dote1.dsp": ["shift", "pass", "modify"],
    "t3_dot4.dsp": ["pass", "modify", "shift", "nop"],
}


def clamp(v, lo, hi):
    return max(lo, min(hi, v11.v10.s32(v)))


def t3r3_programs():
    out = []

    def src(module, tag, outputs):
        return {"table": T3R3_TABLE, "module": module, "tag": tag, "outputs": outputs}

    # t3_par: COMP(R0, R1); IF EQ JUMP (PC, 2), R2 = R2 + R3; R2 = R2 + R4
    for tag, a, b in (("eq_false", 1, 2), ("eq_true", 3, 3)):
        pm = {P0: W(op="comp_i32", rx=0, ry=1),
              P0 + 1: W(op="jump_pc6", cond="eq", imm=2, cop="add_i32", rn=2, rx=2, ry=3),
              P0 + 2: W(op="add_i32", rn=2, rx=2, ry=4)}
        M = base_machine(pm, regs16(R0=a, R1=b, R2=10, R3=1, R4=100))
        out.append(prog("obs:t3r3", M, P0 + 3, 10, src("t3_par.dsp", tag, {"out0": "R2"})))
    # t3_modw: MODIFY; DM(T) = I1; MODIFY  (outputs: DM(T) - B, I1 - B)
    for tag, off, m, ln in (("wrap_up", 3, 1, 4), ("wrap_down", 0, M32, 4), ("inside", 1, 1, 4), ("linear", 0, 1, 0),
                            ("m3", 2, 0xFFFFFFFD, 4), ("m_eq_l", 1, 4, 4)):
        pm = {P0: W(op="modify", ireg=1, mreg=1), P0 + 1: W(op="dag_store_abs", dag="i", ireg=1, imm=0xC010),
              P0 + 2: W(op="modify", ireg=1, mreg=1)}
        M = base_machine(pm, regs16(), dag=dag_all(I1=BUF + off, M1=m, L1=ln, B1=BUF))
        out.append(prog("obs:t3r3", M, P0 + 3, 10,
                        src("t3_modw.dsp", tag, {"out0": "DM(0000c010)-B1", "out1": "I1-B1"})))
    # t3_cmov: COMP; IF EQ R5 = DM(I1, M1); DM(T1) = I1; COMP; IF EQ DM(I1, M1) = R9; DM(T2) = I1
    for tag, a, b, off in (("f_2", 1, 2, 2), ("t_2", 3, 3, 2), ("f_5", 1, 2, 5), ("t_5", 3, 3, 5),
                           ("t_offneg", 3, 3, M32), ("t_offbig", 3, 3, 0x7FFFFFFF)):
        o = clamp(off, 0, 5)                         # the probe clamps off to 0..5 before the moves
        pm = {P0: W(op="comp_i32", rx=0, ry=1),
              P0 + 1: W(op="dm_load_post", cond="eq", rn=5, ireg=1, mreg=1),
              P0 + 2: W(op="dag_store_abs", dag="i", ireg=1, imm=0xC010),
              P0 + 3: W(op="comp_i32", rx=0, ry=1),
              P0 + 4: W(op="dm_store_post", cond="eq", rn=9, ireg=1, mreg=1),
              P0 + 5: W(op="dag_store_abs", dag="i", ireg=1, imm=0xC011)}
        M = base_machine(pm, regs16(R0=a, R1=b, R5=77, R9=55), dag=dag_all(I1=BUF + o, M1=1, L1=0, B1=BUF),
                         dm={BUF + i: 100 + i for i in range(8)})
        outs = {"out0": "R5", "out1": "DM(0000c010)-B1", "out2": "DM(0000c011)-B1",
                "out3": f"DM({h8(BUF + o)})", "out4": f"DM({h8(BUF + o + 1)})", "out5": f"DM({h8(BUF + o + 2)})"}
        out.append(prog("obs:t3r3", M, P0 + 6, 20, src("t3_cmov.dsp", tag, outs)))
    # t3_dot, t3_dote1, t3_dot4: passes = I1 - B1, final R1
    for module, body in T3R3_FORMS.items():
        tags = (("k1", 1), ("k2", 2), ("k3", 3))
        if module == "t3_dot.dsp":
            tags += (("k0_clamp", 0), ("kneg_clamp", M32), ("kmin_clamp", SIGN))
        for tag, k in tags:
            M, stop = dot_machine(body, clamp(k, 1, 3))
            out.append(prog("obs:t3r3", M, stop, 200, src(module, tag, {"out0": "I1-B1", "out1": "R1"})))
    return out


def b4_programs():
    out = []
    # every placement of the AZ writer (pass), the counter (modify) and the halving shift in 3-, 4- and
    # 5-instruction bodies, k = 1..3: the flag written at e - 4 ... e
    for n in (3, 4, 5):
        seen = set()
        for perm in itertools.permutations(["pass", "modify", "shift"] + ["nop"] * (n - 3)):
            if perm in seen:
                continue
            seen.add(perm)
            d = n - 1 - perm.index("pass")
            for k in (1, 2, 3):
                M, stop = dot_machine(list(perm), k)
                out.append(prog(f"B4:flag_e-{d}:len{n}" if d else f"B4:flag_e:len{n}", M, stop, 300))
    # the other five conditions (HYP): a decrement (R1 = R1 - R4) or increment (R4 = -1) writer
    for term in v13.TERMS:
        for start, step_ in ((3, 1), (1, 1), (0, 1), (-3, -1), (-1, -1), (2, -1)):
            for body in (["dec", "modify", "nop"], ["modify", "dec", "nop"], ["dec", "nop", "modify", "nop"]):
                M, stop = dot_machine(body, 1, term=term, pre=("dec",))
                M["r"][1] = (start + step_) & M32
                M["r"][4] = step_ & M32
                out.append(prog(f"B4:cond:{term}", M, stop, 120))
    # unknown flag at the e - 2 test; the D-020 unsupported cases; flags the test does not read
    for body, lab in ((["pass", "modify", "shift"], "unknown_at_test"), (["shift", "pass", "modify"], "unknown_at_test"),
                      (["pass", "modify", "shift", "nop"], "known_at_test")):
        M, stop = dot_machine(body, 2, pre=())
        M["unknown"], M["status"] = B["az"] | B["mn"], AN
        out.append(prog(f"B4:{lab}", M, stop, 100))
    for term, st, u in (("eq", 0, ["an", "av", "sv"]), ("lt", AZ | AN, []), ("gt", AV, []), ("le", AF, ["an"]),
                        ("ge", AF | AZ, ["an"])):
        M, stop = dot_machine(["modify", "dec", "nop"], 1, term=term, pre=())
        M["r"][1], M["status"], M["unknown"] = 2, st, v13.mask_of(u)
        lab = "unread_unknown" if term == "eq" else "cond_state"
        out.append(prog(f"B4:{lab}", M, stop, 100))
    # an unknown produced inside the loop body and read by the test: no in-scope v0.13 op writes az/an/af/av
    # unknown, so the unknown comes from the input and is overwritten by the body (known in pass 2)
    M, stop = dot_machine(["modify", "nop", "pass"], 1, pre=())
    M["unknown"] = B["az"]
    out.append(prog("B4:unknown_at_test", M, stop, 100))
    # stop inside the loop: the recorded `ending`; step_limit (a loop that never ends)
    for ms in range(1, 12):
        M, stop = dot_machine(["pass", "modify", "shift"], 1)
        out.append(prog("B4:partial", M, stop, ms))
    M, stop = dot_machine(["shift", "modify", "nop"], 1, pre=("pass",))
    out.append(prog("B4:step_limit", M, stop, 40))
    M, stop = dot_machine(["pass", "modify", "shift"], 1)
    out.append(prog("B4:stop_inside", M, P0 + 3, 50))
    # nesting: DO UNTIL inside a counter loop; a counter loop inside DO UNTIL
    for cnt in (1, 2, 3):
        a = P0
        pm = {a: W(op="do_lce", imm=9, count=cnt), a + 1: W(op="load_imm", rn=1, imm=2),
              a + 2: W(op="pass_i32", rn=2, rx=1), a + 3: W(op="do_until", imm=3, cond="eq"), a + 4: BODY["pass"],
              a + 5: BODY["modify"], a + 6: BODY["shift"], a + 7: W(op="add_i32", rn=6, rx=6, ry=7), a + 8: W(),
              a + 9: W()}
        M = base_machine(pm, regs16(R9=-1, R7=1))
        out.append(prog("B4:nest_in_counter", M, a + 10, 400))
        pm = {a: W(op="pass_i32", rn=2, rx=1), a + 1: W(op="do_until", imm=5, cond="eq"),
              a + 2: W(op="do_lce", imm=1, count=cnt), a + 3: W(op="lshift_r", rn=10, rx=10, ry=7),
              a + 4: BODY["pass"], a + 5: BODY["modify"], a + 6: BODY["shift"]}
        M = base_machine(pm, regs16(R1=2, R9=-1, R7=1, R10=1))
        out.append(prog("B4:counter_in_until", M, a + 7, 400))
        pm = {a: W(op="pass_i32", rn=2, rx=1), a + 1: W(op="do_until", imm=9, cond="eq"),
              a + 2: W(op="load_imm", rn=5, imm=cnt), a + 3: W(op="do_until", imm=3, cond="eq"),
              a + 4: W(op="sub_i32", rn=5, rx=5, ry=7), a + 5: W(op="lshift_r", rn=10, rx=10, ry=7), a + 6: W(),
              a + 7: BODY["pass"], a + 8: BODY["modify"], a + 9: W(), a + 10: BODY["shift"]}
        M = base_machine(pm, regs16(R1=2, R9=-1, R7=1, R10=1))
        out.append(prog("B4:until_in_until", M, a + 11, 400))
    # DO errors
    def single(word_, tag, pc=P0, extra=None, **kw):
        pm = {pc + k: W() for k in range(1, 5) if pc + k < 1 << 24}
        pm[pc] = word_
        if extra:
            pm.update(extra)
        M = base_machine(pm, regs16(), pc=pc, **kw)
        out.append(prog(tag, M, 0xFFFFFF, 1))
    for imm in (1, 2):
        single(W(op="do_until", imm=imm, cond="eq"), "B4:short_body")
    single(W(op="do_until", imm=3, cond="eq"), "B4:do")
    single(W(op="do_until", imm=0x20, cond="ne"), "B4:end_range", pc=0xFFFFF0)
    single(W(op="do_until", imm=3, cond="always"), "B4:field")
    single(W(op="do_until", imm=1 << 24, cond="eq"), "B4:field")
    single(W(op="do_until", imm=3, cond="eq", count=1), "B4:field")
    single(W(op="do_until", imm=3, cond="eq"), "B4:end_range", pc=0xFFFFFE)
    six = [{"end": 0xA000 - 3 * k, "remaining": 2, "term": "always", "ending": False} for k in range(6)]
    single(W(op="do_until", imm=3, cond="eq"), "B4:loop_stack_full", loop_stack=six,
           pc_stack=[P0 - 6 + k for k in range(6)])
    one = [{"end": P0 + 5, "remaining": 2, "term": "always", "ending": False}]
    single(W(op="do_until", imm=3, cond="eq"), "B4:nesting", loop_stack=copy.deepcopy(one), pc_stack=[P0])
    single(W(op="do_until", imm=2, cond="eq"), "B4:do", loop_stack=[{"end": P0 + 5, "remaining": 2, "term": "always",
                                                                      "ending": False}], pc_stack=[P0])
    single(W(op="do_until", imm=3, cond="eq"), "B4:pc_stack_full", pc_stack=[0x100 + k for k in range(28)])
    single(W(op="do_until", imm=3, cond="eq"), "B4:mode1", mode1=0x00002000)
    # a DO in a delay slot
    pm = {P0: W(op="jump_pc6", imm=8, delayed=True), P0 + 1: W(op="do_until", imm=3, cond="eq"), P0 + 2: W(),
          P0 + 3: W(), P0 + 4: W()}
    out.append(prog("B4:slot", base_machine(pm, regs16()), 0xFFFFFF, 5))
    # an error at e - 2: Machine unchanged, `ending` not recorded
    pm = {P0: W(op="do_until", imm=3, cond="eq"), P0 + 1: W(op="add_f32", rn=2, rx=3, ry=3),
          P0 + 2: BODY["modify"], P0 + 3: W()}
    out.append(prog("B4:error_at_e-2", base_machine(pm, regs16(R3=0x7F800000), status=AZ, unknown=0), P0 + 4, 20))
    # a branch inside the loop
    pm = {P0: W(op="do_until", imm=3, cond="eq"), P0 + 1: W(op="jump_pc6", imm=2), P0 + 2: W(), P0 + 3: W()}
    out.append(prog("B4:branch_in_loop", base_machine(pm, regs16(), status=AZ, unknown=0), P0 + 4, 20))
    # the loop end at the top of PM (V7 address bound)
    pm = {0xFFFFFB: W(op="do_until", imm=4, cond="eq"), 0xFFFFFC: W(), 0xFFFFFD: W(), 0xFFFFFE: W(), 0xFFFFFF: W()}
    out.append(prog("B4:end_top", base_machine(pm, regs16(), pc=0xFFFFFB, status=AZ, unknown=0), 0, 20))
    pm = {0xFFFFFC: W(op="do_until", imm=3, cond="eq"), 0xFFFFFD: W(), 0xFFFFFE: W(), 0xFFFFFF: W()}
    out.append(prog("B4:end_top", base_machine(pm, regs16(), pc=0xFFFFFC, status=0, unknown=0), 0, 20))
    return out


B1_COPS = [
    dict(cop="add_i32", rn=2, rx=2, ry=3), dict(cop="mul_f32", rn=5, rx=6, ry=7),
    dict(cop="lshift_r", rn=8, rx=8, ry=3), dict(cop="mf_mul_add", rn=1, rx=0, ry=4, ra=9, rxa=8, rya=12),
    dict(cop="fix_f32", rn=10, rx=11), dict(cop="ashift_r", rn=8, rx=13, ry=3),
]


def b1_regs():
    """R0/R4/R8/R12: an mf operand set; R2 += R3; R6 * R7 = -4.5; LSHIFT R8 BY 1; FIX R11 = +2^31 (F8);
    ASHIFT R13 BY 1 overflows (F1)."""
    return [ONE, 0, 10, 1, TWO, 0, ONE5, 0xC0000000, ONE, 0, 0, 0x4F000000, ONE5, 0x80000001, 0, 0]


def b1_programs():
    out = []
    for cond in v13.TERMS:
        for j, (st, u) in enumerate(COND_STATES):
            lab = cond_label(cond, st, u)
            cop = B1_COPS[j % len(B1_COPS)]
            imm = (2, 0x3E, 5)[j % 3]                     # +2, -2, +5
            pm = {P0: W(op="jump_pc6", cond=cond, imm=imm, **cop), P0 + 1: W(op="add_i32", rn=14, rx=14, ry=3)}
            M = base_machine(pm, b1_regs(), status=st, unknown=v13.mask_of(u), x=[0] * 8 + [0x5A] + [0] * 7)
            out.append(prog(f"B1:{cond}:{lab}", M, 0xFFFFFF, 1))
    # the cop's own errors happen only when it executes; target range after the compute
    for cond, st in (("eq", AZ), ("eq", 0), ("ge", 0), ("ge", AN)):
        lab = cond_label(cond, st, [])
        pm = {P0: W(op="jump_pc6", cond=cond, imm=2, cop="add_f32", rn=2, rx=3, ry=3)}
        M = base_machine(pm, regs16(R3=0x7F800000), status=st, unknown=0)
        out.append(prog(f"B1:{cond}:{lab}:cop_error", M, 0xFFFFFF, 1))
        pm = {1: W(op="jump_pc6", cond=cond, imm=0x3D, cop="add_i32", rn=2, rx=2, ry=3)}
        M = base_machine(pm, regs16(R2=10, R3=1), status=st, unknown=0, pc=1)
        out.append(prog(f"B1:{cond}:{lab}:target_range", M, 0xFFFFFF, 1))
        pm = {P0: W(op="jump_pc6", cond=cond, imm=2, cop="add_i32", rn=16, rx=2, ry=3)}
        out.append(prog(f"B1:{cond}:{lab}:bad_register", base_machine(pm, regs16(), status=st, unknown=0),
                        0xFFFFFF, 1))
        pm = {P0: W(op="jump_pc6", cond=cond, imm=2, cop="add_i32", rn=2, rx=2, ry=3, delayed=True)}
        out.append(prog(f"B1:{cond}:{lab}:delayed", base_machine(pm, regs16(), status=st, unknown=0), 0xFFFFFF, 1))
    # in a delay slot; inside a loop
    pm = {P0: W(op="jump_pc6", imm=8, delayed=True),
          P0 + 1: W(op="jump_pc6", cond="eq", imm=2, cop="add_i32", rn=2, rx=2, ry=3), P0 + 2: W()}
    out.append(prog("B1:slot", base_machine(pm, regs16(), status=AZ, unknown=0), 0xFFFFFF, 3))
    pm = {P0: W(op="do_lce", imm=4, count=2), P0 + 1: W(op="jump_pc6", cond="eq", imm=2, cop="add_i32", rn=2, rx=2,
                                                       ry=3), P0 + 2: W(), P0 + 3: W(), P0 + 4: W()}
    out.append(prog("B1:in_loop", base_machine(pm, regs16(), status=AZ, unknown=0), 0xFFFFFF, 3))
    # unchanged v0.6 forms next to B1: TRUE with a compute, ELSE
    for cond, els, st in (("always", False, 0), ("eq", True, AZ), ("eq", True, 0), ("lt", True, AN | AF)):
        pm = {P0: W(op="jump_pc6", cond=cond, imm=2, cop="add_i32", rn=2, rx=2, ry=3, **{"else": els})}
        out.append(prog("B1:v6_form", base_machine(pm, regs16(R2=10, R3=1), status=st, unknown=0), 0xFFFFFF, 1))
    # a short program: compute, branch, fall-through (as t3_par) for every condition
    for cond in v13.TERMS:
        for a, b in ((3, 3), (1, 2), (2, 1)):
            pm = {P0: W(op="comp_i32", rx=0, ry=1),
                  P0 + 1: W(op="jump_pc6", cond=cond, imm=2, cop="add_i32", rn=2, rx=2, ry=3),
                  P0 + 2: W(op="add_i32", rn=2, rx=2, ry=4)}
            M = base_machine(pm, regs16(R0=a, R1=b, R2=10, R3=1, R4=100))
            out.append(prog(f"B1:prog:{cond}", M, P0 + 3, 10))
    return out


def ruling_programs():
    """Rows that pin rulings A13-3 ... A13-6 (DOMAIN_V13 "Rulings")."""
    out = []

    def single(word_, tag, pc=P0, max_steps=1, words=None, **kw):
        pm = {pc + k: W() for k in range(1, 6) if pc + k < 1 << 24}
        pm[pc] = word_
        pm.update(words or {})
        out.append(prog(tag, base_machine(pm, regs16(R3=1), pc=pc, **kw), 0xFFFFFF, max_steps))
    # A13-3: e < P + 3, e <= P included, is bad_sequence, before the loop-stack, PC-stack and nesting checks
    for imm in (0, 0xFFFFFF, 0x800000, 1, 2):
        single(W(op="do_until", imm=imm, cond="eq"), "A13-3:short_body")
    six = [{"end": 0xA000 - 3 * k, "remaining": 2, "term": "always", "ending": False} for k in range(6)]
    single(W(op="do_until", imm=2, cond="eq"), "A13-3:before_loop_stack", loop_stack=copy.deepcopy(six),
           pc_stack=[P0 - 6 + k for k in range(6)])
    single(W(op="do_until", imm=0, cond="ne"), "A13-3:before_pc_stack", pc_stack=[0x100 + k for k in range(28)])
    single(W(op="do_until", imm=1, cond="eq"), "A13-3:before_nesting",
           loop_stack=[{"end": P0 + 2, "remaining": 2, "term": "always", "ending": False}], pc_stack=[P0 + 1])
    single(W(op="do_until", imm=3, cond="eq"), "A13-3:end_range", pc=0xFFFFFE)
    # A13-4: the e - 2 test before the e - 2 instruction's own checks
    for bad, tag in ((W(op="add_i32", rn=16, rx=1, ry=2), "A13-4:bad_register"),
                     (W(op="add_f32", rn=2, rx=3, ry=3), "A13-4:unsupported_number"),
                     (W(op="modify", ireg=1, mreg=1, cond="eq"), "A13-4:unsupported")):
        for unk, st in ((B["az"], 0), (0, AZ)):
            pm = {P0: W(op="do_until", imm=3, cond="eq"), P0 + 1: bad, P0 + 2: W(), P0 + 3: W()}
            M = base_machine(pm, regs16(R3=0x7F800000), status=st, unknown=unk)
            out.append(prog(tag, M, P0 + 4, 10))
    # A13-5: input loop fields that are ignored; a term outside the Cond values; no test with a slot pending
    loops = {"counter_ending": {"end": P0 + 3, "remaining": 2, "term": "always", "ending": True},
             "until_remaining": {"end": P0 + 3, "remaining": 7, "term": "eq", "ending": False},
             "until_remaining_ending": {"end": P0 + 3, "remaining": 0xFFFF, "term": "ne", "ending": True},
             "invalid_term": {"end": P0 + 3, "remaining": 0, "term": "invalid", "ending": False}}
    for name, L in loops.items():
        for pc in (P0 + 1, P0 + 3):
            pm = {P0 + k: W(op="add_i32", rn=4, rx=4, ry=3) if k == 2 else W() for k in range(0, 5)}
            M = base_machine(pm, regs16(R3=1), pc=pc, status=AZ, unknown=0, loop_stack=[dict(L)], pc_stack=[P0 + 1])
            out.append(prog(f"A13-5:{name}", M, P0 + 4, 12))
    pm = {P0 + k: W() for k in range(0, 8)}
    M = base_machine(pm, regs16(), pc=P0 + 1, unknown=B["az"], slots=1, target=P0 + 6,
                     loop_stack=[{"end": P0 + 3, "remaining": 0, "term": "eq", "ending": False}], pc_stack=[P0])
    out.append(prog("A13-5:slot_pending", M, 0xFFFFFF, 1))
    M = base_machine(dict(pm), regs16(), pc=P0 + 1, unknown=B["az"], slots=0,
                     loop_stack=[{"end": P0 + 3, "remaining": 0, "term": "eq", "ending": False}], pc_stack=[P0])
    out.append(prog("A13-5:no_slot", M, 0xFFFFFF, 1))
    # A13-6: modify and do_until fields
    for w, tag in ((W(op="modify", ireg=1, mreg=1, cop="add_i32"), "A13-6:modify_cop"),
                   (W(op="modify", ireg=1, mreg=1, delayed=True), "A13-6:modify_delayed"),
                   (W(op="modify", ireg=1, mreg=1, count=1), "A13-6:modify_count"),
                   (W(op="modify", ireg=1, mreg=1, **{"else": True}), "A13-6:modify_else"),
                   (W(op="modify", ireg=1, mreg=1, dag="m"), "A13-6:modify_dag"),
                   (W(op="modify", ireg=1, mreg=1, cond="ne"), "A13-6:modify_cond"),
                   (W(op="modify", ireg=1, mreg=1, rn=3, rx=4, ry=5, ra=6, rs=7, rxa=8, rya=12, imm=99),
                    "A13-6:modify_ignored"),
                   (W(op="do_until", imm=3, cond="eq", rx=1), "A13-6:do_until_rx"),
                   (W(op="do_until", imm=3, cond="eq", rn=3, ry=4, ra=5, rs=6, rxa=7, rya=8, ireg=2, mreg=3),
                    "A13-6:do_until_ignored")):
        single(w, tag, status=AZ, unknown=0)
    return out


def programs():
    return [prog_row(p) for p in t3r3_programs() + b4_programs() + b1_programs() + ruling_programs()]


# ------------------------------------------------------------------ drawn rows

DRAW_KINDS = ("shift", "bit", "field", "fix", "mul0", "prec", "modify", "cmove")
UNK_POOL = ("az", "an", "af", "av", "sv", "mn", "mv", "mu", "mi", "avs", "ais", "mvs", "mus", "mis", "aos")


def draw_state(rng):
    c = rng.below(4)
    st = 0 if c == 0 else ALL if c == 1 else rng.below(ALL + 1)
    u = 0
    if rng.below(2):
        for f in UNK_POOL:
            if rng.below(5) == 0:
                u |= B[f]
    return st & ~u, u


def draw_row(rng, kind):
    mode1 = (Z, Z, D, CARD)[rng.below(4)]
    st, u = draw_state(rng)
    cond = "always" if rng.below(3) else v13.TERMS[rng.below(6)]
    if kind in ("shift", "bit", "field"):
        ops = {"shift": ("lshift_r", "ashift_r", "or_lshift_r", "or_ashift_r", "rot_r"),
               "bit": ("bclr_r", "bset_r", "btgl_r", "btst_r"),
               "field": ("fdep_r", "fdep_se_r", "or_fdep_r", "or_fdep_se_r", "fext_r", "fext_se_r")}[kind]
        op = ops[rng.below(len(ops))]
        if kind == "field":
            y = rng.below(1 << 12) if rng.below(2) else rng.below(TWO32)
        else:
            c = rng.below(4)
            y = (rng.between(-40, 40) if c < 2 else rng.between(-300, 300) if c == 2 else rng.below(TWO32)) & M32
        x = (rng.below(TWO32), 0, 0x80000000, 0xC0000000 | rng.below(1 << 20))[rng.below(4)]
        z = rng.below(TWO32)
        return sh(op, x, y, z, tag="draw", cond=cond, mode1=mode1, st=st, unk=u)
    if kind == "fix":
        op = ("fix_f32", "trunc_f32", "fix_by_f32", "trunc_by_f32")[rng.below(4)]
        v = (1 << 31) * (1 if rng.below(2) else -1)
        if op.endswith("_by_f32"):
            sc = rng.between(-3, 3)
            a = g12.draw_f40_near(rng, v / g12.pow2(sc))
            return mk(op, {1: a, 2: sc & M32}, rn=2, rx=1, ry=2, cond=cond, mode1=mode1, st=st, unk=u, tag="draw")
        return mk(op, {1: g12.draw_f40_near(rng, v)}, rn=2, rx=1, cond=cond, mode1=mode1, st=st, unk=u, tag="draw")
    if kind == "mul0":
        e = rng.between(1, 254)
        a = ((rng.below(2) << 31) | (e << 23) | rng.below(1 << 23), rng.below(256) if rng.below(2) else 0)
        regs = {1: a, 2: 0} if rng.below(2) else {1: 0, 2: a}
        return mk("mul_f32", regs, rn=0, rx=1, ry=2, cond=cond, mode1=mode1, st=st, unk=u, tag="draw")
    if kind == "prec":
        op = ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub")[rng.below(3)]

        def big():
            return ((rng.below(2) << 31) | (rng.between(190, 254) << 23) | rng.below(1 << 23), rng.below(256))
        xm, ym = big(), big()
        xa, ya = g12.draw_f40_near(rng, rng.between(1, 1000)), g12.draw_f40_near(rng, -rng.between(1, 1000))
        rn = (9, 9, 10, 1)[rng.below(4)] if op == "mf_mul_addsub" else (9, 9, 1)[rng.below(3)]
        return mf_row(op, xm, ym, xa, ya, mode1, "draw", st=st, unk=u, cond=cond, rn=rn)
    ln = rng.between(1, 12) if rng.below(4) else 0
    base = 0xC100
    i = base + (rng.below(ln) if ln and rng.below(6) else rng.between(-2, 14))
    m = rng.between(-ln - 1, ln + 1) if ln and rng.below(3) else rng.between(-20, 20)
    a, b = rng.below(8), rng.below(8)
    dagin = {f"I{a}": i, f"M{b}": m & M32, f"L{a}": ln, f"B{a}": base}
    if kind == "modify":
        return mk("modify", ireg=a, mreg=b, dag_in=dagin, mode1=mode1, st=st, unk=u, tag="draw")
    dm = {base + k - 2: 0x200 + k for k in range(16)}
    if rng.below(2):
        return mk("dm_load_post", rn=4, ireg=a, mreg=b, cond=cond, dag_in=dagin, dm_in=dm, regions=RW, mode1=mode1,
                  st=st, unk=u, tag="draw")
    return mk("dm_store_post", {4: (rng.below(TWO32), rng.below(256))}, rn=4, ireg=a, mreg=b, cond=cond,
              dag_in=dagin, regions=RW, mode1=mode1, st=st, unk=u, tag="draw")


def gen(seed, count):
    rows = hand_rows() + coverage_rows() + t3r3_rows() + v12_rows()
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
        except v13.Ambiguous:
            continue
        seen.add(key)
        out.append(row)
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
