#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.17 (include/lab/DOMAIN_V17.md, D-053).

Usage:
  python3 -I -B oracle/generate_v17.py --seed 21717 --count 512 > ops.json

lab.v17ops.v1 = lab.v16ops.v1 with:
- ops "mode1_load_abs", "bit_set_mode1", "bit_clr_mode1" (imm = the address or the mask);
- rows: one more input key "settling" (Machine::mode1_settling before the instruction) after "status_in", and two
  more outcome keys "mode1_out" (MODE1 after, 8 hex digits) and "settling_out" (the flag after), both null on an
  error;
- program states: one more key "mode1_settling" after "mode1".
Sections:
- rows: hand (asserted), M (the three forms: every mask class, loaded words differing in RND32 / other bits /
  required-zero bits, addresses readable / not, several MODE1 values, settling before), T (every op of the v0.16
  slice below with settling = true: the safe forms as before with the flag cleared, the others unsupported_state),
  the v0.16 slice (rows of oracle/v16/ops.json with settling = false, tag "v16:<tag>": every changed row, the first
  of each tag and a seeded sample), then `count` drawn rows.
- programs: every lab.v16ops.v1 program (tag "v16:<tag>", mode1_settling = false), then "K:*": the full sequence
  (save, set, settle, body, restore, settle) with float results before, during and after; each safe form and each
  unsafe form after each MODE1 write; the refusals in delay slots and at DO loop ends; the domain refusals; the
  flag at entry; R15-5 at 0xFFFFFF; a kernel called as a subroutine.
- words: 48-bit words from the oracle's own encoder (oracle/v17_encode.py) with the expected decode outcome.
Schema, sections, seed and readings: oracle/ORACLE.md, "Contract v0.17".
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
import generate_v16 as g16  # noqa: E402
import v17_encode as enc  # noqa: E402
import v17_exact as v17  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

SCHEMA, MODE = "lab.v17ops.v1", "v17-ops"
SEED_XOR = 0x5631_3700_0000_0000                  # "V17": the drawn rows
SAMPLE_XOR = 0x5631_3753_0000_0000                # "V17S": the sample of unchanged v0.16 rows
SETTLE_XOR = 0x5631_3754_0000_0000                # "V17T": the sample of settling rows
SAMPLE_ONE_IN, SETTLE_ONE_IN = 8, 4
V16_FILE = HERE / "v16" / "ops.json"
M32 = 0xFFFFFFFF
ALL, B = v17.ALL, v17.B
RND32, REQ0 = v17.RND32, v17.REQUIRED_ZERO
Z, D, CARD = g12.Z, g12.D, g12.CARD
CARD1 = CARD | RND32                              # 0x000154FC: the card's MODE1 with RND32 = 1
ROW_IN = g12.ROW_IN + ("settling",)
ROW_OUT = g12.ROW_OUT + ("mode1_out", "settling_out")
NUM, US, BR, UNS, BA = g12.NUM, g12.US, g12.BR, g12.UNS, g12.BA
h8, h2, h6 = g12.h8, g12.h2, g12.h6
BUF, RW, dag3 = g13.BUF, g13.RW, g12.dag3
AZ, AN, AC, SZ = B["az"], B["an"], B["ac"], B["sz"]
SAVE, WORDS_AT = 0xC100, 0xC110                    # the save word; words for MODE1 loads
F1, F15 = 0x3F800001, 0x3FC00000                  # 1 + 2^-23, 1.5: their product is a tie at 24 bits
ONE = g12.ONE
RO = [{"first": "0000c000", "last": "0000c3ff", "readable": True, "writable": False}]
WO = [{"first": "0000c000", "last": "0000c3ff", "readable": False, "writable": True}]


# ------------------------------------------------------------------ rows

def mk(op, regs=None, settling=False, **kw):
    """generate_v13.mk plus `settling`; the three forms read no register."""
    if op in v17.NEW_OPS:
        row = g13.mk("modify", regs, **kw)                 # no register read; fields as given
        row["op"] = op
    else:
        row = g13.mk(op, regs, **kw)
    row["settling"] = settling
    return row


def m1(op, imm, mode1=CARD, **kw):
    return mk(op, imm=imm, mode1=mode1, **kw)


def load(word, mode1=CARD, addr=WORDS_AT, regions=None, dm=True, **kw):
    return mk("mode1_load_abs", imm=addr, mode1=mode1, dm_in=({addr: word} if dm else {}),
              regions=RW if regions is None else regions, **kw)


def machine(inp):
    ins, m = g12.machine(inp)
    m["settling"] = inp["settling"]
    return ins, m


def op_row(inp):
    """Full row: inputs plus the v17 primary's outcome. Raises v17.Ambiguous."""
    row = {k: inp[k] for k in ROW_IN}
    ins, m = machine(inp)
    try:
        out = v17.execute(ins, m)
    except v17.Rejected as e:
        row.update(status=e.error, computed=None, result=None, dag_out=None, dm_out=None, status_out=None,
                   mode1_out=None, settling_out=None)
        return row
    res = {}
    for k in sorted(out["result"]):
        r, x = out["result"][k]
        res[f"R{k}"], res[f"X{k}"] = h8(r), h2(x)
    res["unknown"] = v17.names(out["unknown"])
    row.update(status="ok", computed=out["computed"], result=res,
               dag_out={k: h8(v) for k, v in out["dag_out"].items()},
               dm_out={h8(a): h8(v) for a, v in sorted(out["dm_out"].items())}, status_out=h6(out["status"]),
               mode1_out=h8(out["mode1"]), settling_out=out["settling"])
    return row


def ok(result=None, st=None, unk=(), mode1=None, settling=False, dm=None):
    return ("ok", result, st, list(unk), dm, mode1, settling)


def err(e):
    return (e, None, None, None, None, None, None)


def check(idx, note, row, exp):
    g12.check(idx, note, row, exp[:5])
    if exp[0] == "ok":
        if (exp[5] is not None and row["mode1_out"] != h8(exp[5])) or row["settling_out"] is not exp[6]:
            raise AssertionError(f"hand row {idx} ({note}): mode1/settling {exp[5:]}, got {row['mode1_out']}, "
                                 f"{row['settling_out']}")


def fmul(rn=1, **kw):
    """mul_f32: Rn = R2 * R3 with R2 = 1 + 2^-23, R3 = 1.5 (RND32 = 0: 3fc00001 x 80; RND32 = 1: 3fc00002)."""
    return mk("mul_f32", {2: F1, 3: F15}, rn=rn, rx=2, ry=3, **kw)


def add_mk(**kw):
    return mk("add_i32", {2: 0x100, 3: 0x23}, rn=2, rx=2, ry=3, **kw)


HAND = [
    # section 1 / 2: the three forms
    (m1("bit_set_mode1", RND32), ok({}, 0, mode1=CARD1, settling=True), "BIT SET MODE1 RND32: 0x14FC -> 0x154FC"),
    (m1("bit_clr_mode1", RND32, mode1=CARD1), ok({}, 0, mode1=CARD, settling=True), "BIT CLR MODE1 RND32: back"),
    (m1("bit_set_mode1", RND32, mode1=CARD1), ok({}, 0, mode1=CARD1, settling=True), "BIT SET when set: a write"),
    (m1("bit_clr_mode1", RND32, mode1=CARD), ok({}, 0, mode1=CARD, settling=True), "BIT CLR when clear: a write"),
    (m1("bit_set_mode1", RND32, st=AZ | SZ, unk=["an", "sv"]), ok({}, AZ | SZ, ["an", "sv"], CARD1, True),
     "BIT SET leaves status and unknown flags"),
    (m1("bit_set_mode1", 0x00010001), err(US), "mask with another bit: unsupported_state"),
    (m1("bit_set_mode1", 0), err(US), "mask 0: unsupported_state"),
    (m1("bit_clr_mode1", 0x00008000, mode1=CARD1), err(US), "mask TRUNC: unsupported_state"),
    (m1("bit_set_mode1", M32), err(US), "mask 0xFFFFFFFF: unsupported_state"),
    (load(CARD1), ok({}, 0, mode1=CARD1, settling=True), "MODE1 = DM: only RND32 differs, set"),
    (load(CARD, mode1=CARD1), ok({}, 0, mode1=CARD, settling=True), "MODE1 = DM: only RND32 differs, clear"),
    (load(CARD), ok({}, 0, mode1=CARD, settling=True), "MODE1 = DM: the same word, still a write"),
    (load(CARD1 | 1), err(US), "loaded word with BR0 set (required zero): unsupported_state"),
    (load(CARD ^ 0x4), err(US), "loaded word differs in bit 2: unsupported_state"),
    (load(0), err(US), "loaded word 0 against 0x14FC: unsupported_state"),
    (load(CARD1, dm=False), err(BA), "address not in DM: bad_address"),
    (load(CARD1, regions=WO), err(BA), "region not readable: bad_address"),
    (load(CARD1, regions=RO), ok({}, 0, mode1=CARD1, settling=True), "read-only region: loads"),
    (load(CARD ^ 0x4, regions=WO), err(BA), "bad_address before the loaded value"),
    (m1("bit_set_mode1", RND32, mode1=CARD | 0x2000), err(US), "MODE1 with ALUSAT (required zero): unsupported_state"),
    # section 3: settling
    (add_mk(settling=True), ok({2: (0x123, 0)}, 0, mode1=Z, settling=False), "settling: add_i32 is safe, clears"),
    (mk("load_imm", rn=4, imm=0x55, settling=True), ok({4: (0x55, 0)}, 0, mode1=Z), "settling: load_imm safe"),
    (mk("lshift_r", {0: 1, 1: 4}, rn=3, rx=0, ry=1, settling=True), ok({3: (0x10, 0)}, None, ["sz"], Z), "settling: shifter safe"),
    (mk("dm_load_abs", rn=4, imm=BUF, dm_in=g13.MARK, regions=RW, settling=True), ok({4: (0x64, 0)}, 0, mode1=Z),
     "settling: dm_load_abs safe"),
    (mk("modify", ireg=1, mreg=1, dag_in=dag3(BUF, 1, 0), settling=True), ok({}, 0, mode1=Z),
     "settling: modify safe"),
    (fmul(settling=True, mode1=CARD1), err(US), "settling: mul_f32 unsupported_state"),
    (fmul(settling=True, mode1=CARD1, cond="eq"), err(US), "settling: IF EQ mul_f32 (false) still not safe"),
    (mk("mul_ssfr", {0: 1, 4: 1}, rn=9, rx=0, ry=4, settling=True), err(US), "settling: mul_ssfr not safe"),
    (mk("fix_f32", {2: ONE}, rn=1, rx=2, settling=True), err(US), "settling: fix_f32 not safe"),
    (mk("mode1_store_abs", imm=SAVE, regions=RW, mode1=CARD1, settling=True), err(US),
     "settling: DM(save) = MODE1 not safe"),
    (m1("bit_set_mode1", RND32, mode1=CARD1, settling=True), err(US), "settling: another MODE1 write not safe"),
    (load(CARD, mode1=CARD1, settling=True), err(US), "settling: MODE1 = DM not safe"),
    (m1("bit_set_mode1", 0, settling=True), err(US), "settling and a bad mask: both unsupported_state"),
    (mk("add_i32", {2: 1, 3: 1}, rn=2, rx=2, ry=3, mode1=0x1, settling=True), err(US),
     "settling with a required-zero MODE1: the MODE1 check"),
    # ruling R17-1: field and register errors keep their error while settling; the refusal before later errors
    (mk("add_f32", {2: ONE}, rn=1, rx=2, ry=16, settling=True), err(BR), "R17-1: settling, float bad register"),
    (mk("mf_mul_add", {0: ONE, 4: ONE, 8: ONE, 12: ONE}, rn=1, rx=0, ry=4, ra=16, rxa=8, rya=12, settling=True),
     err(BR), "R17-1: settling, multifunction bad register"),
    (mk("fix_f32", {2: 0x7FC00000}, rn=1, rx=2, settling=True), err(US), "R17-1: settling before unsupported_number"),
    (mk("fix_f32", {2: 0x7FC00000}, rn=1, rx=2), err(NUM), "control: FIX NaN without settling"),
    (mk("mode1_store_abs", imm=0xC400, regions=RW, settling=True), err(US), "R17-1: settling before bad_address"),
    (mk("mul_f32", {2: F1, 3: F15}, rn=1, rx=2, ry=3, cond="eq", unk=["az"], settling=True), err(US),
     "R17-1/R17-2: settling before the (unknown) condition"),
    (mk("add_i32", {2: 0x100, 3: 0x23}, rn=2, rx=2, ry=3, cond="eq", settling=True), ok({}, 0, mode1=Z),
     "R17-2: safe form with a false condition clears the flag"),
    (load(CARD ^ 0x4, mode1=CARD, settling=True), err(US), "settling: a load with a bad word (refusal)"),
    # float results before and after the switch
    (fmul(mode1=CARD), ok({1: (0x3FC00001, 0x80)}, 0, mode1=CARD), "mul_f32 under 0x14FC (RND32 = 0)"),
    (fmul(mode1=CARD1), ok({1: (0x3FC00002, 0)}, 0, mode1=CARD1), "mul_f32 under 0x154FC (RND32 = 1, tie to even)"),
]


def hand_rows():
    rows = []
    for idx, (inp, exp, note) in enumerate(HAND):
        row = op_row(dict(inp, tag="hand"))
        check(idx, note, row, exp)
        rows.append(row)
    return rows


# ------------------------------------------------------------------ M: the three forms

MODE1S = (CARD, CARD1, Z, D, M32 & ~REQ0, 0x00005FFC, 0x00010080)
MASKS = enc.MASKS + (RND32 | 0x8000, 0x80000000)
STATES = ((0, 0), (AZ | SZ | B["mvs"], 0), (0, B["an"] | B["sz"] | B["av"]), (ALL & ~B["mn"], B["mn"]))


def cov_m():
    rows = []
    i = 0
    for mode1 in MODE1S:
        for op in ("bit_set_mode1", "bit_clr_mode1"):
            for mask in MASKS:
                st, u = STATES[i % len(STATES)]
                rows.append(m1(op, mask, mode1=mode1, st=st, unk=u, settling=bool(i % 5 == 4), tag="M:bit"))
                i += 1
        others = (1 << 2, 1 << 15, 1 << 17, 1 << 31, 0x1, 0x2000, 0x8000)
        words = [mode1, mode1 ^ RND32, 0, M32]
        words += [mode1 ^ b for b in others] + [mode1 ^ RND32 ^ b for b in others]
        for w in words:
            st, u = STATES[i % len(STATES)]
            rows.append(load(w, mode1=mode1, st=st, unk=u, settling=bool(i % 5 == 4), tag="M:load"))
            i += 1
        for addr, regions, dm in ((0xC000, RW, True), (0xC3FF, RO, True), (0xC3FF, WO, True), (0xC400, RW, True),
                                  (0xC200, RW, False), (0xBFFF, RW, True), (0x00000000, [], True),
                                  (0xFFFFFFFF, [{"first": "ffffff00", "last": "ffffffff", "readable": True,
                                                 "writable": True}], True)):
            rows.append(load(mode1 ^ RND32, mode1=mode1, addr=addr, regions=regions, dm=dm, tag="M:address"))
    # every invalid MODE1 (a required-zero bit) and a non-canonical status: before anything else
    for bad in (CARD | 0x1, CARD | 0x2, CARD | 0x2000, CARD | 0x8000):
        for op in v17.NEW_OPS:
            for s in (False, True):
                if op == "mode1_load_abs":
                    rows.append(load(bad ^ RND32, mode1=bad, settling=s, tag="M:mode1_bad"))
                else:
                    rows.append(m1(op, RND32, mode1=bad, settling=s, tag="M:mode1_bad"))
    for op in v17.NEW_OPS:
        for s in (False, True):
            r = load(CARD1, st=AZ, unk=["az"], canonical=False, settling=s, tag="M:noncanonical") \
                if op == "mode1_load_abs" else m1(op, RND32, st=AZ, unk=["az"], canonical=False, settling=s,
                                                   tag="M:noncanonical")
            rows.append(r)
    return rows


def coverage_rows():
    return [op_row(r) for r in cov_m()]


# ------------------------------------------------------------------ the v0.16 slice and T (settling)

def outcome(row, keys=g12.ROW_OUT):
    return {k: row[k] for k in keys}


def v16_rows(seed):
    """Rows of oracle/v16/ops.json under v0.17 with settling = false (tag "v16:<tag>"): every changed row (none is
    expected), the first of each v0.16 tag and one in SAMPLE_ONE_IN drawn with SplitMix64(seed ^ SAMPLE_XOR); and the
    same instruction with settling = true (tag "T:<op>") for the first row of each op (of the whole file) and one in
    SETTLE_ONE_IN (SplitMix64(seed ^ SETTLE_XOR), drawn for every row) of the picked rows. Ambiguous settling rows (Q17-1) are left out."""
    data = json.loads(V16_FILE.read_text(encoding="utf-8"))
    rng, rng_t = SplitMix64(seed ^ SAMPLE_XOR), SplitMix64(seed ^ SETTLE_XOR)
    tags, ops = set(), set()
    rows, trows = [], []
    for r in data["rows"]:
        inp = {k: r[k] for k in g12.ROW_IN}
        inp["tag"], inp["settling"] = "v16:" + r["tag"], False
        pick = rng.below(SAMPLE_ONE_IN) == 0
        row = op_row(inp)
        picked = outcome(row) != outcome(r) or r["tag"] not in tags or pick
        if picked:
            rows.append(row)
        tpick = rng_t.below(SETTLE_ONE_IN) == 0          # drawn for every row, so the stream is fixed
        if r["op"] not in ops or (picked and tpick):
            try:
                trows.append(op_row(dict(inp, tag="T:" + r["op"], settling=True)))
                ops.add(r["op"])
            except v17.Ambiguous:
                pass
        tags.add(r["tag"])
    return trows, rows


# ------------------------------------------------------------------ programs

W = v17.word
P0 = g13.P0
SUB = P0 + 0x40
PROG_IN = g16.PROG_IN
PROG_STATE = ("r", "x", "mode1", "mode1_settling", "dag", "status", "unknown", "pc", "slots", "target", "dm",
              "regions", "pc_stack", "loop_stack")


def enc_state(M):
    s = g13.enc_state(M)
    return {k: (M["settling"] if k == "mode1_settling" else s[k]) for k in PROG_STATE}


def dec_state(s, pm):
    M = g13.dec_state({k: v for k, v in s.items() if k != "mode1_settling"}, pm)
    M["settling"] = s["mode1_settling"]
    return M


def prog(tag, M, stop, max_steps):
    return {"tag": tag, "source": None, "pm": [[h6(a), g13.enc_word(M["pm"][a])] for a in sorted(M["pm"])],
            "state_in": enc_state(M), "stop_pc": h6(stop), "max_steps": max_steps}


def prog_row(inp):
    pm = g13.dec_pm(inp["pm"])
    M = dec_state(inp["state_in"], pm)
    e, steps, pc = v17.run(M, int(inp["stop_pc"], 16), inp["max_steps"])
    return dict(inp, status=e, steps=steps, pc=h6(pc), state_out=enc_state(M))


def v16_programs():
    data = json.loads(V16_FILE.read_text(encoding="utf-8"))
    out = []
    for p in data["programs"]:
        s = p["state_in"]
        state = {k: (False if k == "mode1_settling" else s[k]) for k in PROG_STATE}
        out.append(dict({k: p[k] for k in PROG_IN}, tag="v16:" + p["tag"], state_in=state))
    return out


def k_regs():
    """R2 = 1 + 2^-23, R3 = 1.5 (the RND32 probe), R4 = 0x10, R5 = 3, R6 = 1, R7 = 1.5, R11 = 1.0, R15 = 1.5;
    R0 = a NaN (FIX: unsupported_number); R8, R9, R10, R12, R13, R14 = 0."""
    r = [0] * 16
    r[0] = 0x7FC00000
    r[2], r[3], r[4], r[5], r[6], r[7], r[11], r[15] = F1, F15, 0x10, 3, 1, F15, ONE, F15
    return r


def k_machine(pm, mode1=CARD, **kw):
    kw.setdefault("unknown", 0)
    kw.setdefault("dm", {**g13.MARK, SAVE: 0x5A5A5A5A, WORDS_AT: CARD1, WORDS_AT + 1: CARD,
                         WORDS_AT + 2: CARD ^ 0x4})
    kw.setdefault("dag", g13.dag_all(I1=BUF, B1=BUF, M1=1, I2=BUF + 4, M2=1))
    kw.setdefault("regions", [{"first": 0xC000, "last": 0xC3FF, "readable": True, "writable": True}])
    settling = kw.pop("settling", False)
    M = v17.machine(pm=pm, r=k_regs(), pc=kw.pop("pc", P0), mode1=mode1, settling=settling, **kw)
    return M


PROBE = lambda rn: W(op="mul_f32", rn=rn, rx=2, ry=3)            # noqa: E731
SET = W(op="bit_set_mode1", imm=RND32)
CLR = W(op="bit_clr_mode1", imm=RND32)
STORE = W(op="mode1_store_abs", imm=SAVE)
RESTORE = W(op="mode1_load_abs", imm=SAVE)
LOAD1 = W(op="mode1_load_abs", imm=WORDS_AT)                     # loads 0x154FC
LOAD0 = W(op="mode1_load_abs", imm=WORDS_AT + 1)                 # loads 0x14FC
WRITERS = {"set": (SET, CARD), "clr": (CLR, CARD1), "load1": (LOAD1, CARD), "load0": (LOAD0, CARD1)}

SAFE_FORMS = {
    "nop": W(),
    "load_imm": W(op="load_imm", rn=13, imm=0x1234),
    "add_i32": W(op="add_i32", rn=14, rx=14, ry=6), "sub_i32": W(op="sub_i32", rn=14, rx=4, ry=6),
    "add_ci_i32": W(op="add_ci_i32", rn=14, rx=4, ry=6), "sub_ci_i32": W(op="sub_ci_i32", rn=14, rx=4, ry=6),
    "pass_i32": W(op="pass_i32", rn=14, rx=4), "comp_i32": W(op="comp_i32", rx=4, ry=5),
    "and_i32": W(op="and_i32", rn=14, rx=4, ry=5), "or_i32": W(op="or_i32", rn=14, rx=4, ry=5),
    "xor_i32": W(op="xor_i32", rn=14, rx=4, ry=5), "not_i32": W(op="not_i32", rn=14, rx=4),
    "min_i32": W(op="min_i32", rn=14, rx=4, ry=5), "max_i32": W(op="max_i32", rn=14, rx=4, ry=5),
    "clip_i32": W(op="clip_i32", rn=14, rx=4, ry=5),
    "dm_load": W(op="dm_load", rn=13, ireg=1, imm=0), "dm_store": W(op="dm_store", rn=4, ireg=1, imm=8),
    "dm_load_abs": W(op="dm_load_abs", rn=13, imm=BUF), "dm_store_abs": W(op="dm_store_abs", rn=4, imm=BUF + 9),
    "dm_load_post": W(op="dm_load_post", rn=13, ireg=1, mreg=1),
    "dm_store_post": W(op="dm_store_post", rn=4, ireg=2, mreg=1),
    "dm_load_pre": W(op="dm_load_pre", rn=13, ireg=1, mreg=1),
    "dm_store_pre": W(op="dm_store_pre", rn=4, ireg=2, mreg=1),
    "dm_load_post6": W(op="dm_load_post6", rn=13, ireg=1, imm=1),
    "dm_store_post6": W(op="dm_store_post6", rn=4, ireg=2, imm=1),
    "dm_load_pre6": W(op="dm_load_pre6", rn=13, ireg=1, imm=0),
    "dm_store_pre6": W(op="dm_store_pre6", rn=4, ireg=2, imm=2),
    "dag_load_imm": W(op="dag_load_imm", ireg=3, dag="i", imm=BUF),
    "dag_load_abs": W(op="dag_load_abs", ireg=3, dag="m", imm=BUF),
    "dag_store_abs": W(op="dag_store_abs", ireg=1, dag="i", imm=BUF + 10),
    "modify": W(op="modify", ireg=1, mreg=1),
    "cond_add_true": W(op="add_i32", cond="ne", rn=14, rx=14, ry=6),
    "cond_add_false": W(op="add_i32", cond="eq", rn=14, rx=14, ry=6),
    "cond_dm_load": W(op="dm_load_post", cond="ne", rn=13, ireg=1, mreg=1),
}
for _op in v17.v10.OP_NAMES:
    if _op.endswith("_r"):
        SAFE_FORMS[_op] = W(op=_op, rn=0 if _op == "btst_r" else 15, rx=4, ry=5)
    else:
        kind = v17.v10.kind_of(_op)
        SAFE_FORMS[_op] = W(op=_op, rn=0 if _op == "btst_i" else 15, rx=4,
                            imm={"shift": 3, "bit": 5, "field": g13.spec(4, 8)}[kind])

UNSAFE_FORMS = {
    "add_f32": W(op="add_f32", rn=9, rx=2, ry=3), "sub_f32": W(op="sub_f32", rn=9, rx=2, ry=3),
    "mul_f32": PROBE(9), "pass_f32": W(op="pass_f32", rn=9, rx=2), "comp_f32": W(op="comp_f32", rx=2, ry=3),
    "abs_f32": W(op="abs_f32", rn=9, rx=2), "neg_f32": W(op="neg_f32", rn=9, rx=2),
    "min_f32": W(op="min_f32", rn=9, rx=2, ry=3), "max_f32": W(op="max_f32", rn=9, rx=2, ry=3),
    "fix_f32": W(op="fix_f32", rn=9, rx=3), "trunc_f32": W(op="trunc_f32", rn=9, rx=3),
    "fix_by_f32": W(op="fix_by_f32", rn=9, rx=3, ry=6), "trunc_by_f32": W(op="trunc_by_f32", rn=9, rx=3, ry=6),
    "float_i32": W(op="float_i32", rn=9, rx=5), "float_by_i32": W(op="float_by_i32", rn=9, rx=5, ry=6),
    "mul_ssfr": W(op="mul_ssfr", rn=9, rx=4, ry=5),
    "mf_mul_add": W(op="mf_mul_add", rn=1, rx=2, ry=7, ra=9, rxa=11, rya=15),
    "mf_mul_sub": W(op="mf_mul_sub", rn=1, rx=2, ry=7, ra=9, rxa=11, rya=15),
    "mf_mul_addsub": W(op="mf_mul_addsub", rn=1, rx=2, ry=7, ra=9, rs=10, rxa=11, rya=15),
    "addsub_f32": W(op="addsub_f32", ra=9, rs=10, rxa=11, rya=15),
    "cond_mul_false": W(op="mul_f32", cond="eq", rn=9, rx=2, ry=3),
    "mode1_store_abs": STORE, "mode1_store": W(op="mode1_store", ireg=1, imm=3),
    "bit_set_mode1": SET, "bit_clr_mode1": CLR, "mode1_load_abs": LOAD1,
    "jump": W(op="jump", imm=P0 + 6), "jump_db": W(op="jump", imm=P0 + 6, delayed=True),
    "jump_pc": W(op="jump_pc", imm=4), "call": W(op="call", imm=SUB), "call_pc": W(op="call_pc", imm=0x3F),
    "rts": W(op="rts"), "jump_pc6": W(op="jump_pc6", imm=4), "call_pc6": W(op="call_pc6", imm=0x3E),
    "jump_pc6_cop": W(op="jump_pc6", imm=4, cop="add_i32", rn=14, rx=14, ry=6),
    "do_lce": W(op="do_lce", imm=3, count=2), "do_lce_r": W(op="do_lce_r", imm=3, rx=5),
    "do_until": W(op="do_until", imm=3, cond="eq"),
}


def tail(pm, a):
    """Markers after a: R13 += R6, R14 += R6, R13 += R6 (no float); the subroutine at SUB: R14 += R6; RTS."""
    for k in range(3):
        pm[a + k] = W(op="add_i32", rn=13 + k % 2, rx=13 + k % 2, ry=6)
    pm[SUB] = W(op="add_i32", rn=14, rx=14, ry=6)
    pm[SUB + 1] = W(op="rts")
    return a + 3


def k_follow(tag, writer, follower, probe=True, mode1=None, **kw):
    """P0: writer, P0 + 1: follower, P0 + 2: the RND32 probe R12 = R2 * R3 (optional), markers."""
    w, m0 = WRITERS[writer]
    pm = {P0: w, P0 + 1: follower}
    a = P0 + 2
    if probe:
        pm[a] = PROBE(12)
        a += 1
    stop = tail(pm, a)
    return prog(tag, k_machine(pm, mode1=m0 if mode1 is None else mode1, **kw), stop, 12)


SETTLES = ("nop", "load_imm", "add_i32", "lshift_i", "dm_load_post", "dm_store_abs", "modify", "dag_load_imm",
           "btst_r", "cond_add_false")


def k_sequence(tag, settle1, settle2, setter="set", restorer="load", body=None, extra_exit=None, mode1=CARD):
    """The DOMAIN_V17 section 4 sequence: before (R8 = probe), save, set, settle, body (R9 = probe, R10 = R9 + R7,
    R11 = mf), restore, settle, after (R12 = probe)."""
    pm, a = {}, P0
    seq = [PROBE(8), STORE, SET if setter == "set" else LOAD1, SAFE_FORMS[settle1]]
    seq += body if body is not None else [PROBE(9), W(op="add_f32", rn=10, rx=9, ry=7),
                                          W(op="mf_mul_add", rn=1, rx=2, ry=7, ra=11, rxa=9, rya=12)]
    seq += [RESTORE if restorer == "load" else CLR, SAFE_FORMS[settle2], PROBE(12)]
    if extra_exit is not None:
        seq += extra_exit
    for w in seq:
        pm[a] = w
        a += 1
    stop = tail(pm, a)
    return prog(tag, k_machine(pm, mode1=mode1), stop, 40)


def k_programs():
    out = []
    # the full sequence: settle forms in both positions, set by BIT SET or by a load, restored by a load or BIT CLR
    for i, s1 in enumerate(SETTLES):
        for j, s2 in enumerate(SETTLES):
            if (i + j) % 3 == 0 or i == j:
                out.append(k_sequence("K:seq", s1, s2, ("set", "load")[(i + j) % 2], ("load", "clr")[i % 2]))
    out.append(k_sequence("K:seq", "nop", "nop", mode1=Z))                  # MODE1 0: RND32 = 0, other bits 0
    out.append(k_sequence("K:seq", "nop", "nop", mode1=CARD1))              # already RND32 = 1 at entry
    out.append(k_sequence("K:seq", "nop", "nop", restorer="clr", mode1=CARD1))
    # the sequence broken: no settle after the set / after the restore (the body / the probe directly after)
    for s1, s2 in (("nop", None), (None, "nop"), (None, None)):
        pm, a = {}, P0
        seq = [PROBE(8), STORE, SET] + ([SAFE_FORMS[s1]] if s1 else []) + [PROBE(9), RESTORE] \
            + ([SAFE_FORMS[s2]] if s2 else []) + [PROBE(12)]
        for w in seq:
            pm[a] = w
            a += 1
        out.append(prog("K:seq_broken", k_machine(pm), tail(pm, a), 40))
    # a kernel called as a subroutine: CALL; kernel = save, set, nop, body, restore, nop, RTS / RTS (DB) with the
    # settle in front; the caller probes after the return (RND32 back to 0)
    for name, exit_ in (("rts", [W(), W(op="rts")]), ("rts_db", [W(), W(op="rts", delayed=True), W(), W()]),
                        ("rts_direct", [W(op="rts")]), ("rts_db_restore_in_slot", None)):
        pm = {P0: PROBE(8), P0 + 1: W(op="call", imm=SUB), P0 + 2: PROBE(12)}
        stop = tail(pm, P0 + 3)
        k = [STORE, SET, W(), PROBE(9)]
        if exit_ is None:
            k += [W(op="rts", delayed=True), RESTORE, W()]
        else:
            k += [RESTORE] + exit_
        pm.pop(SUB + 1)
        for i, w in enumerate(k):
            pm[SUB + i] = w
        out.append(prog(f"K:call:{name}", k_machine(pm), stop, 30))
    # every safe form after every MODE1 write, then the probe (the new MODE1 counts there)
    for writer in WRITERS:
        for name, w in SAFE_FORMS.items():
            out.append(k_follow(f"K:safe:{writer}", writer, w))
    # every unsafe form after every MODE1 write: unsupported_state at the follower
    for writer in WRITERS:
        for name, w in UNSAFE_FORMS.items():
            out.append(k_follow(f"K:unsafe:{writer}", writer, w, probe=False, pc_stack=[P0 + 4]))
    # a safe follower failing on its own: its error, the flag stays set
    for writer in ("set", "load1"):
        for w, kw in ((W(op="dm_load_abs", rn=13, imm=0xC3F0), {}),
                      (W(op="add_ci_i32", rn=14, rx=4, ry=6), {"unknown": AC}),
                      (W(op="add_i32", cond="eq", rn=14, rx=4, ry=6), {"unknown": AZ}),
                      (W(op="add_i32", rn=16, rx=4, ry=6), {}),
                      (W(op="modify", ireg=7, mreg=1), {})):
            out.append(k_follow("K:safe_err", writer, w, **kw))
    # the flag at entry (mode1_settling = true in state_in)
    for name in ("nop", "add_i32", "dm_load_post", "lshift_r"):
        pm = {P0: SAFE_FORMS[name], P0 + 1: PROBE(12)}
        out.append(prog("K:entry", k_machine(pm, settling=True), tail(pm, P0 + 2), 8))
    for name in ("mul_f32", "fix_f32", "jump", "rts", "do_lce", "bit_set_mode1", "mode1_store_abs"):
        pm = {P0: UNSAFE_FORMS[name], P0 + 1: PROBE(12)}
        out.append(prog("K:entry", k_machine(pm, settling=True, pc_stack=[P0 + 3]), tail(pm, P0 + 2), 8))
    # domain refusals
    for op in ("bit_set_mode1", "bit_clr_mode1"):
        for mask in MASKS[1:]:
            pm = {P0: W(op=op, imm=mask), P0 + 1: W(), P0 + 2: PROBE(12)}
            out.append(prog("K:domain", k_machine(pm), tail(pm, P0 + 3), 8))
    for addr in (WORDS_AT + 2, WORDS_AT + 3, 0xC400, SAVE):
        pm = {P0: W(op="mode1_load_abs", imm=addr), P0 + 1: W(), P0 + 2: PROBE(12)}
        out.append(prog("K:domain", k_machine(pm), tail(pm, P0 + 3), 8))
    # delay slots: a MODE1 write in slot 1 or slot 2 of jump / call / rts / jump_pc6 / call_pc6 (DB)
    branches = (W(op="jump", imm=P0 + 8, delayed=True), W(op="call", imm=SUB, delayed=True),
                W(op="rts", delayed=True), W(op="jump_pc6", imm=8, delayed=True),
                W(op="call_pc6", imm=0x30, delayed=True), W(op="jump", cond="ne", imm=P0 + 8, delayed=True))
    for b in branches:
        for slot in (1, 2):
            for writer in ("set", "clr", "load1"):
                w, m0 = WRITERS[writer]
                pm = {P0: b, P0 + 1: W(), P0 + 2: W()}
                pm[P0 + slot] = w
                pm[P0 + 8] = PROBE(12)
                stop = tail(pm, P0 + 9)
                out.append(prog("K:slot", k_machine(pm, mode1=m0, pc_stack=[P0 + 8]), stop, 12))
    # a not-taken delayed branch: no slots, the next word is sequential and the write is allowed
    pm = {P0: W(op="jump", cond="eq", imm=P0 + 8, delayed=True), P0 + 1: SET, P0 + 2: W(), P0 + 3: PROBE(12)}
    out.append(prog("K:slot", k_machine(pm), tail(pm, P0 + 4), 12))
    # DO loops: the write as the last instruction (refused), at e - 1 with a safe / unsafe form at e, at e - 2 of a
    # DO UNTIL (the termination test there), at the body start, inside a nested loop
    loops = []
    for kind in ("lce", "until"):
        do = W(op="do_lce", imm=3, count=2) if kind == "lce" else W(op="do_until", imm=3, cond="eq")
        st = 0 if kind == "lce" else AZ
        for name, body in (("last", [W(), W(), SET]), ("last_load", [W(), W(), LOAD1]),
                           ("e1_safe", [W(), SET, W(op="add_i32", rn=14, rx=14, ry=6)]),
                           ("e1_unsafe", [W(), SET, PROBE(9)]), ("e1_store", [W(), CLR, STORE]),
                           ("e2", [SET, W(), W(op="add_i32", rn=14, rx=14, ry=6)]),
                           ("first", [SET, W(op="add_i32", rn=14, rx=14, ry=6), PROBE(9)])):
            loops.append((f"K:loop:{kind}:{name}", [do] + body, st))
    inner = W(op="do_lce", imm=2, count=2)
    loops.append(("K:loop:nested:last", [W(op="do_lce", imm=6, count=2), inner, W(), SET, W(), W(), W()], 0))
    loops.append(("K:loop:nested:outer_e1", [W(op="do_lce", imm=6, count=2), inner, W(), W(), W(), SET, W()], 0))
    for tag, words, st in loops:
        pm = {P0 + i: w for i, w in enumerate(words)}
        a = P0 + len(words)
        pm[a] = PROBE(12)
        out.append(prog(tag, k_machine(pm, status=st), tail(pm, a + 1), 40))
    # ruling R17-1 in programs: the follower's field / register / bad_sequence errors first, the refusal before
    # the rest; R17-3: the end of an outer loop
    for writer in ("set", "load1"):
        for w in (W(op="add_f32", rn=9, rx=2, ry=16), W(op="jump_pc6", imm=4, **{"else": True}),
                  W(op="jump", imm=1 << 24), W(op="mf_mul_add", rn=1, rx=2, ry=7, ra=16, rxa=11, rya=15),
                  W(op="do_until", imm=2, cond="eq"), W(op="do_lce", imm=3, count=0x10000),
                  W(op="fix_f32", rn=9, rx=0), W(op="rts"), W(op="jump_pc", imm=0xFF0000),
                  W(op="mode1_store_abs", imm=0xC400), W(op="do_lce", imm=3, count=0),
                  W(op="call", cond="eq", imm=SUB)):
            out.append(k_follow(f"K:order:{writer}", writer, w, probe=False, unknown=AZ if w["cond"] == "eq" else 0))
    # the flag at entry with a pending delay slot (a branch: bad_sequence; a float op: refused) or inside a loop
    for w in (W(op="jump", imm=P0), PROBE(9), W(op="rts"), W(op="do_lce", imm=3, count=2)):
        out.append(prog("K:order:entry_slot", k_machine({P0: w, P0 + 1: W(), P0 + 8: W()}, settling=True, slots=2,
                                                       target=P0 + 8, pc_stack=[P0]), P0 + 9, 6))
    loop = [{"end": P0 + 6, "remaining": 2, "term": "always", "ending": False}]
    for w in (W(op="jump", imm=P0), W(op="call", imm=SUB)):
        out.append(prog("K:order:entry_loop", k_machine({P0 + 2: w, P0 + 3: W(), P0 + 6: W()}, settling=True,
                                                       pc=P0 + 2, loop_stack=loop, pc_stack=[P0 + 1]), P0 + 9, 6))
    loops2 = [{"end": P0 + 6, "remaining": 2, "term": "always", "ending": False},
              {"end": P0 + 3, "remaining": 2, "term": "always", "ending": False}]
    for w in (SET, LOAD1, W()):
        out.append(prog("K:loop:outer_end_entry", k_machine({P0 + 6: w, P0 + 7: W()}, pc=P0 + 6, loop_stack=loops2,
                                                           pc_stack=[P0 + 1, P0 + 2]), P0 + 8, 6))
    # R15-5 at 0xFFFFFF: the write there (bad_address); the settling word there (safe: bad_address; a nondelayed
    # jump known taken: unsupported_state)
    top = 0xFFFFFF
    for pm, pc in (({top: SET}, top), ({top - 1: SET, top: W()}, top - 1), ({top - 1: SET, top: W(op="jump", imm=P0)},
                                                                              top - 1),
                   ({top - 1: LOAD1, top: W(op="add_i32", rn=14, rx=14, ry=6)}, top - 1)):
        pm = {**pm, P0: W()}
        out.append(prog("K:r15_5", k_machine(pm, pc=pc), 0xFFFFFFF, 3))
    return out


def programs():
    return [prog_row(p) for p in v16_programs() + k_programs()]


# ------------------------------------------------------------------ words (the oracle's own encoder)

def word_rows():
    return [{"form": form, "text": text, "word": f"{w:012x}", "decode": dec,
             "ins": None if ins is None else g13.enc_word(ins)} for form, text, w, dec, ins in enc.words()]


# ------------------------------------------------------------------ drawn rows

DRAW_KINDS = ("mode1", "settle", "v16")


def draw_mode1(rng):
    c = rng.below(4)
    if c < 3:
        return (CARD, CARD1, Z, D)[rng.below(4)]
    return rng.below(1 << 32) & ~REQ0


def draw_row(rng, kind):
    st, u = g13.draw_state(rng)
    settling = rng.below(4) == 0
    if kind == "mode1":
        op = v17.NEW_OPS[rng.below(3)]
        mode1 = draw_mode1(rng)
        if op == "mode1_load_abs":
            w = mode1 ^ (RND32 if rng.below(2) else 0)
            if rng.below(3) == 0:
                w ^= 1 << rng.below(32)
            c = rng.below(6)
            addr = 0xC000 + rng.below(0x400)
            regions, dm = (RW, True) if c < 4 else ((WO, True) if c == 4 else (RW, False))
            return load(w, mode1=mode1, addr=addr, regions=regions, dm=dm, st=st, unk=u, settling=settling,
                        tag="draw")
        mask = RND32 if rng.below(2) else (1 << rng.below(32)) if rng.below(2) else rng.below(1 << 32)
        return m1(op, mask, mode1=mode1, st=st, unk=u, settling=settling, tag="draw")
    inp = g16.draw_row(rng, g16.DRAW_KINDS[rng.below(len(g16.DRAW_KINDS))])
    return dict(inp, settling=kind == "settle")


def gen(seed, count):
    trows, srows = v16_rows(seed)
    rows = hand_rows() + coverage_rows() + trows + srows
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
        except v17.Ambiguous:
            continue
        seen.add(key)
        out.append(row)
    return rows + out, programs(), word_rows()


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
