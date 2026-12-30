#!/usr/bin/env python3
"""SHARC Lab assembler lane: lab-asm --probe-ext (include/lab/PROBE-EXT.md, D-040), command-line checks.

usage: probe_ext.py <repo root> <lab-asm binary> fixture|obj|reject|normal
       probe_ext.py <repo root> - write        (rewrite tests/probe_ext_expected.tsv from rows() below)

fixture  tests/probe_ext_expected.tsv (id, text, word) equals rows() below, whose words are built here
         from the TR field layouts (independent of the C++ encoder), and lab-asm --probe-ext reproduces
         every word in --format words, listing, tsv, with --object, with --base 0, and in --format obj
         (the text inside a seg_sync section). `word` is the word of the first statement of `text`
         assembled at PM 0x9000 (lab-asm default frame); the other statements only place labels.
obj      lab.obj.v1 objects with probe forms: P1 symbolic operands give type 3 relocations exactly as the
         MODE1 stores do; P2/P5 labels are PC-relative and carry none.
reject   contract v0.13 (D-042): without --probe-ext, every P1 fixture text is rejected (exit 1) with the
         pre-D-040 diagnostic, and every P5 text whose loop body is under 3 instructions with the
         DOMAIN_V13 B4 diagnostic, both pinned in full; every other P2-P5 text gives the same word as
         with the option. Out-of-range and non-probe texts are rejected with and without the option.
normal   every .s/.asm source in assembler/tests, experimental/, integration/ and module/ gives
         byte-identical stdout, stderr and exit status with and without --probe-ext, in 7 option sets,
         except where the flag is needed: then the source must be declared `<module> probe-ext` in
         integration/studio_kit/*/modules.txt (source = <dir>/<module>.s), be rejected without the flag
         only with a P1 or short-DO-UNTIL diagnostic, and every declared source must be accepted with the
         flag in --format obj (they are lab.obj.v1 module sources); a declared module without its source
         fails. Since v0.13 a declared module that uses only P2-P5 needs no flag (counted, not a failure).
         (research/g21k is left out on purpose: this lane derives the probe words without reading it;
         its corpora stay covered by assembler.corpus/reject/kernels.)

TR rev 2.0 fields (pages cited in assembler/ENCODING.md, "Probe-only extension"):
  Type 14 p. A-63   000 100 | G 41 = 0 | D 40 = 1 | UREG 39-32 | ADDR 31-0
  Type 15 p. A-66   101 | G 44 = 0 | I 43-41 | D 40 = 1 | UREG 39-32 | DATA 31-0
  Type 9  p. A-50   000 01001 | B 39 = 0 | A 38 = 0 | COND 37-33 | RELADDR 32-27 | J 26 | E 25 | CI 24 | COMPUTE 22-0
  Type 7  p. A-42   000 00100 | 39 blank | G 38 = 0 | COND 37-33 = TRUE | I 32-30 | M 29-27 | COMPUTE 22-0 = 0
  Type 3  p. A-34   010 | U 44 = 1 | I 43-41 | M 40-38 | COND 37-33 | G 32 = 0 | D 31 | UREG 30-23 | COMPUTE = 0
  Type 13 p. A-60   000 01110 | TERM 37-33 | RELADDR 23-0
  UREG (Table A-9 p. A-26): ASTAT 0x7C, STKY 0x7E, CURLCNTR 0x67, LCNTR 0x68, IRPTL 0x79, IMASK 0x7D,
  IMASKP 0x7F (the last three since D-045); R0-R15 0x00-0x0F.
  COND/TERM (UM Table 3-4): EQ 0, LT 1, LE 2, NE 16, GE 17, GT 18, TRUE 31.

Python 3.10+, standard library only.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
ASM = sys.argv[2] if len(sys.argv) > 2 else "lab-asm"
MODE = sys.argv[3] if len(sys.argv) > 3 else "fixture"
TSV = ROOT / "assembler" / "tests" / "probe_ext_expected.tsv"

UREG = {"ASTAT": 0x7C, "STKY": 0x7E, "CURLCNTR": 0x67, "LCNTR": 0x68,
        "IRPTL": 0x79, "IMASK": 0x7D, "IMASKP": 0x7F}  # the interrupt registers since D-045 (stores only)
COND = {"EQ": 0, "NE": 16, "LT": 1, "GE": 17, "LE": 2, "GT": 18}
CONDS = ["EQ", "NE", "LT", "GE", "LE", "GT"]
# P2 computes and their COMPUTE fields (single function TR p. B-2, Tables B-1/B-2/B-3/B-6; multifunction p. B-101).
COMPUTE = {
    "R1 = R2 + R3": 0x01123,
    "F0 = F1 * F4": 0x130014,
    "R6 = R6 - R1": 0x02661,
    "COMP(R1, R2)": 0x0A012,
    "F15 = PASS F14": 0xA1FE0,
    "R0 = LSHIFT R1 BY R2": 0x200012,
    "F0 = F1 * F4, F8 = F8 + F12": 0x580840,
}

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)


def t14(ureg: int, addr: int) -> int:
    return (0b000100 << 42) | (1 << 40) | (ureg << 32) | (addr & 0xFFFFFFFF)


def t15(ureg: int, i: int, data: int) -> int:
    return (0b101 << 45) | (i << 41) | (1 << 40) | (ureg << 32) | (data & 0xFFFFFFFF)


def t9(cond: int, rel: int, compute: int) -> int:
    return (0b00001001 << 40) | (cond << 33) | ((rel & 0x3F) << 27) | compute


def t7(i: int, m: int) -> int:
    return (0b00000100 << 40) | (31 << 33) | (i << 30) | (m << 27)


def t3(cond: int, i: int, m: int, store: bool, rn: int) -> int:
    return (0b010 << 45) | (1 << 44) | (i << 41) | (m << 38) | (cond << 33) | (int(store) << 31) | (rn << 23)


def t13(term: int, rel: int) -> int:
    return (0b00001110 << 40) | (term << 33) | (rel & 0xFFFFFF)


def hexval(v: int) -> str:
    return f"-0x{-v:X}" if v < 0 else f"0x{v:X}"


def rows() -> list[tuple[str, str, int]]:
    """(id, text, word). Every form, every S, every I/M index, every condition, field extremes."""
    out: list[tuple[str, str, int]] = []
    # P1, Type 14: each S at three addresses.
    for s, u in UREG.items():
        for k, a in enumerate([0xC106, 0x0, 0xFFFFFFFF]):
            out.append((f"p1a_{s.lower()}_{k}", f"DM({hexval(a)}) = {s};", t14(u, a)))
    # P1, Type 15: each S with every I0-I7, data extremes and signed values.
    datas = [0x1, -1, 0x7FFFFFFF, -0x80000000, 0xC106, 0x0, 0xFFFFFFFF, 0x10]
    for s, u in UREG.items():
        for i in range(8):
            d = datas[(i + len(s)) % 8]
            out.append((f"p1i_{s.lower()}_i{i}", f"DM({hexval(d)}, I{i}) = {s};", t15(u, i, d)))
    # D-045: DM(0x1, I7) = S for the interrupt registers (the T3 round 5 probe texts).
    for s in ("IRPTL", "IMASK", "IMASKP"):
        out.append((f"p1x_{s.lower()}_i7", f"DM(0x1, I7) = {s};", t15(UREG[s], 7, 1)))
    # P2: every condition, two computes each, reladdr extremes; plus label forms.
    comps = list(COMPUTE.items())
    rels = [-32, 31, 0, 1, -1, 5, 17, -17, 3, -2, 30, -31]
    for n, c in enumerate(CONDS):
        for j in range(2):
            text, field = comps[(2 * n + j) % len(comps)]
            rel = rels[2 * n + j]
            out.append((f"p2_{c.lower()}_{j}", f"IF {c} JUMP (PC, {rel}), {text};", t9(COND[c], rel, field)))
    out.append(("p2_label_fwd", "IF NE JUMP (PC, p2l), R1 = R2 + R3; NOP; NOP; p2l: NOP;", t9(16, 3, 0x01123)))
    out.append(("p2_label_self", "p2s: IF GT JUMP (PC, p2s), F0 = F1 * F4, F8 = F8 + F12;", t9(18, 0, 0x580840)))
    # P3: every I and every M (two diagonals), no condition.
    for i in range(8):
        out.append((f"p3_i{i}_m{7 - i}", f"MODIFY (I{i}, M{7 - i});", t7(i, 7 - i)))
    out.append(("p3_i0_m0", "MODIFY (I0, M0);", t7(0, 0)))
    out.append(("p3_i7_m7", "MODIFY (I7, M7);", t7(7, 7)))
    # P4: every condition, load and store, every I/M/R index across the rows.
    for n, c in enumerate(CONDS):
        i, m, r = n % 8, (n + 3) % 8, (5 * n) % 16
        out.append((f"p4_{c.lower()}_load", f"IF {c} R{r} = DM(I{i}, M{m});", t3(COND[c], i, m, False, r)))
        i2, m2, r2 = 7 - n, (6 - n) % 8, 15 - n
        out.append((f"p4_{c.lower()}_store", f"IF {c} DM(I{i2}, M{m2}) = R{r2};", t3(COND[c], i2, m2, True, r2)))
    out.append(("p4_eq_i7_m7_r15", "IF EQ R15 = DM(I7, M7);", t3(0, 7, 7, False, 15)))
    out.append(("p4_gt_i0_m0_r0", "IF GT DM(I0, M0) = R0;", t3(18, 0, 0, True, 0)))
    out.append(("p4_lt_i6_m7_r8", "IF LT R8 = DM(I6, M7);", t3(1, 6, 7, False, 8)))
    out.append(("p4_ge_i5_m6_r12", "IF GE DM(I5, M6) = R12;", t3(17, 5, 6, True, 12)))
    # P5: every termination with a forward end label; one loop of one instruction (RELADDR 0).
    for n, c in enumerate(CONDS):
        body = " ".join(["NOP;"] * n)
        text = f"DO p5e{n} UNTIL {c};{' ' + body if body else ''} p5e{n}: NOP;"
        out.append((f"p5_{c.lower()}", text, t13(COND[c], n + 1)))
    out.append(("p5_self", "p5s: DO p5s UNTIL NE;", t13(16, 0)))
    return out


def run(args: list[str], src: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([ASM] + args + ["-"], input=src, capture_output=True, text=True, timeout=60)


def source(text: str) -> str:
    return "\n".join(s.strip() + ";" for s in text.split(";") if s.strip()) + "\n"


def first_word(args: list[str], src: str, fmt: str) -> str | None:
    p = run(args + ["--format", fmt], src)
    if p.returncode != 0:
        return None
    lines = p.stdout.splitlines()
    if fmt == "words":
        return lines[0] if lines else None
    if fmt == "listing":
        return lines[0].split()[1] if lines else None
    if fmt == "tsv":
        return lines[1].split("\t")[2] if len(lines) > 1 else None
    obj = json.loads(p.stdout)
    return obj["words"][0]


def read_tsv() -> list[dict[str, str]]:
    with TSV.open(newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def check_fixture() -> None:
    want = rows()
    got = read_tsv()
    if [(r["id"], r["text"], r["word"]) for r in got] != [(i, t, f"{w:012x}") for i, t, w in want]:
        fail(f"{TSV.name} differs from rows() (rewrite with: probe_ext.py <root> - write)")
    ids = [r["id"] for r in got]
    if len(set(ids)) != len(ids):
        fail("duplicate ids in the fixture")
    if len(got) < 60:
        fail(f"only {len(got)} fixture rows")
    forms = {r["id"].split("_")[0][:2] for r in got}
    if forms != {"p1", "p2", "p3", "p4", "p5"}:
        fail(f"fixture forms {sorted(forms)}")
    for r in got:
        src = source(r["text"])
        for args, fmt in [([], "words"), ([], "listing"), (["--keep-going"], "tsv"), (["--object"], "words"),
                          (["--base", "0"], "words")]:
            w = first_word(["--probe-ext"] + args, src, fmt)
            if w != r["word"]:
                fail(f"{r['id']}: {r['text']!r} {' '.join(args)} --format {fmt}: lab-asm {w}, want {r['word']}")
        obj_src = ".SEGMENT /PM seg_sync;\n.GLOBAL sync;\nsync:\n" + src + ".ENDSEG;\n"
        w = first_word(["--probe-ext"], obj_src, "obj")
        if w != r["word"]:
            fail(f"{r['id']}: --format obj: lab-asm {w}, want {r['word']}")
    print(f"fixture: {len(got)} rows x 6 output variants")


def check_obj() -> None:
    src = (".SEGMENT /PM seg_sync;\n.GLOBAL sync;\n.EXTERN _out, _stat;\n"
           "sync: DM(_out) = ASTAT;\n"
           "DM(_stat + 4, I7) = STKY;\n"
           "DM(_out - 1) = CURLCNTR;\n"
           "DM(_stat + 0x7FFFFFFF, I0) = LCNTR;\n"
           "DM(_out) = MODE1;\n"
           "DO end UNTIL LT;\n"
           "IF EQ JUMP (PC, end), R1 = R2 + R3;\n"
           "MODIFY (I3, M5);\n"
           "IF NE R4 = DM(I3, M5);\n"
           "end: IF GE DM(I3, M5) = R4;\n"
           ".ENDSEG;\n")
    p = run(["--probe-ext", "--format", "obj"], src)
    if p.returncode != 0:
        fail(f"obj: exit {p.returncode}: {p.stderr}")
        return
    o = json.loads(p.stdout)
    want_words = [t14(0x7C, 0), t15(0x7E, 7, 4), t14(0x67, 0xFFFFFFFF), t15(0x68, 0, 0x7FFFFFFF), t14(0x7B, 0),
                  t13(1, 4), t9(0, 3, 0x01123), t7(3, 5), t3(16, 3, 5, False, 4), t3(17, 3, 5, True, 4)]
    if o["words"] != [f"{w:012x}" for w in want_words]:
        fail(f"obj words {o['words']}")
    want_relocs = [{"word": 0, "type": 3, "symbol": "_out", "addend": 0},
                   {"word": 1, "type": 3, "symbol": "_stat", "addend": 4},
                   {"word": 2, "type": 3, "symbol": "_out", "addend": -1},
                   {"word": 3, "type": 3, "symbol": "_stat", "addend": 0x7FFFFFFF},
                   {"word": 4, "type": 3, "symbol": "_out", "addend": 0}]
    if o["relocs"] != want_relocs:
        fail(f"obj relocs {o['relocs']}")
    if o["externs"] != ["_out", "_stat"] or o["entry"] != "sync":
        fail(f"obj externs/entry {o['externs']} {o['entry']}")
    # Same source in --format words with addresses: value + k, and the relocs listing.
    wsrc = src.replace(".SEGMENT /PM seg_sync;\n", "").replace(".ENDSEG;\n", "").replace(".GLOBAL sync;\n", "")
    p = run(["--probe-ext", "--extern", "_out=0xC100", "--extern", "_stat=0x20", "--format", "words"], wsrc)
    want = [t14(0x7C, 0xC100), t15(0x7E, 7, 0x24), t14(0x67, 0xC0FF), t15(0x68, 0, 0x8000001F), t14(0x7B, 0xC100)]
    if p.returncode != 0 or p.stdout.split()[:5] != [f"{w:012x}" for w in want]:
        fail(f"words with --extern: {p.returncode} {p.stdout.split()[:5]} {p.stderr}")
    p = run(["--probe-ext", "--extern", "_out=0xC100", "--extern", "_stat=0x20", "--format", "relocs"], wsrc)
    kinds = [ln.split("\t")[1] for ln in p.stdout.splitlines()[1:]]
    if kinds != ["abs32"] * 5 + ["pcrel24", "pcrel6"]:
        fail(f"relocs kinds {kinds}")
    # A symbolic P1 operand that overflows its field, a label in a DM field, an extern as a P5/P2 end.
    bad = [
        ("DM(_out - 1) = ASTAT;", ["--extern", "_out=0"], "outside 0..0xFFFFFFFF"),
        ("DM(_out + 0x80000000, I1) = STKY;", ["--extern", "_out=0"], "outside the 32-bit two's-complement range"),
        ("l: DM(l) = ASTAT;", [], "only .EXTERN symbols are relocated"),
    ]
    for text, args, msg in bad:
        p = run(["--probe-ext", "--format", "words"] + args, text + "\n")
        if p.returncode != 1 or msg not in p.stderr:
            fail(f"{text!r}: exit {p.returncode}, stderr {p.stderr.strip()!r}, want {msg!r}")
    for text in ["sync: DO _x UNTIL EQ;", "sync: IF EQ JUMP (PC, _x), R1 = R2 + R3;"]:
        p = run(["--probe-ext", "--format", "obj"], f".GLOBAL sync;\n.EXTERN _x;\n{text}\n")
        if p.returncode != 1 or p.stdout:
            fail(f"obj {text!r}: exit {p.returncode}, stdout {p.stdout!r}")
    # D-045: the interrupt registers relocate as every other P1 source.
    src = (".SEGMENT /PM seg_sync;\n.GLOBAL sync;\n.EXTERN _out0;\n"
           "sync: DM(_out0, I7) = IMASKP;\nDM(_out0 + 2) = IRPTL;\nDM(_out0 - 3, I0) = IMASK;\n.ENDSEG;\n")
    p = run(["--probe-ext", "--format", "obj"], src)
    o = json.loads(p.stdout) if p.returncode == 0 else {}
    if o.get("words") != [f"{w:012x}" for w in (t15(0x7F, 7, 0), t14(0x79, 2), t15(0x7D, 0, -3))]:
        fail(f"obj D-045 words: exit {p.returncode} {o.get('words')} {p.stderr.strip()}")
    if o.get("relocs") != [{"word": 0, "type": 3, "symbol": "_out0", "addend": 0},
                           {"word": 1, "type": 3, "symbol": "_out0", "addend": 2},
                           {"word": 2, "type": 3, "symbol": "_out0", "addend": -3}]:
        fail(f"obj D-045 relocs {o.get('relocs')}")
    p = run(["--format", "obj"], src)
    if p.returncode != 1 or "store of IMASKP is not in the contract" not in p.stderr:
        fail(f"obj D-045 without --probe-ext: exit {p.returncode} {p.stderr.strip()!r}")
    print("obj: 10 words, 5 type 3 relocations, rejections; D-045: 3 words, 3 type 3 relocations")


# The pre-D-040 diagnostics (lab-asm built from 27281e1), pinned in full. {s} = the P1 source register.
NO_PROBE = {
    "p1": "store of {s} is not in the contract: a v0.11 DM store moves R0-R15, MODE1 (Type 14/15) or DAG1 I/M/L/B0-7 "
          "(Type 14); every other system register is unsupported (DOMAIN_V11 s.1)",
    "p2": "conditional branch with a parallel compute (no ELSE) is outside the contract (DOMAIN_V6 s.2, HV-par)",
    "p3": "MODIFY is outside the contract",
    "p4": "conditional Type 3 move (COND != TRUE) is outside contract v0.9 (DOMAIN_V9 s.1, A9-6)",
    "p5": "DO ... UNTIL without an LCNTR load (Type 13) is outside the contract (DOMAIN_V7 s.1)",
}

# Rejected with --probe-ext as well (outside P1-P5, or an operand out of range).
PROBE_REJECT = [
    "DM(0x100000000) = ASTAT;", "DM(-1) = STKY;", "DM(0x100000000, I0) = LCNTR;", "DM(-0x80000001, I7) = CURLCNTR;",
    "DM(1, I8) = ASTAT;", "DM(I1, M1) = ASTAT;", "DM(M1, I1) = STKY;", "DM(I1, 2) = LCNTR;", "IF TRUE DM(2, I1) = ASTAT;",
    "IF EQ DM(0x10) = ASTAT;", "ASTAT = DM(0x10);", "STKY = DM(0x1, I1);", "PM(0x10) = ASTAT;", "DM(0x10) = MODE2;",
    "DM(0x10) = USTAT1;", "DM(0x10) = USTAT2;", "DM(0x1, I7) = PX;", "DM(0x10) = PC;", "DM(0x10) = PCSTK;",
    "DM(0x1, I7) = LADDR;", "R0 = ASTAT;",
    # D-045: IRPTL, IMASK, IMASKP are stored only; every load or write stays rejected.
    "IRPTL = DM(0x10);", "IMASK = DM(0x1, I7);", "IMASKP = DM(I1, M1);", "R0 = IMASK;", "R1 = IRPTL;",
    "IMASK = R0;", "IRPTL = 0x1;", "IMASKP = MODE1;", "BIT SET IMASK 0x1;", "BIT CLR IRPTL 0x1;",
    "PM(0x10) = IMASK;", "IF EQ DM(0x10) = IRPTL;", "DM(I1, M1) = IMASKP;",
    "IF EQ JUMP (PC, 32), R1 = R2 + R3;", "IF EQ JUMP (PC, -33), R1 = R2 + R3;", "IF EQ CALL (PC, 3), R1 = R2 + R3;",
    "IF EQ RTS, R1 = R2 + R3;", "IF EQ JUMP (PC, 3) (DB), R1 = R2 + R3;", "IF EQ JUMP 0x9000, R1 = R2 + R3;",
    "IF EQ JUMP (PC, 3), R1 = LSHIFT R2 BY 4;", "IF SV JUMP (PC, 3), R1 = R2 + R3;", "IF AC JUMP (PC, 3), R1 = R2 + R3;",
    "IF NOT EQ JUMP (PC, 3), R1 = R2 + R3;", "IF EQ JUMP (M8, I12), R1 = R2 + R3;",
    "MODIFY (I8, M8);", "MODIFY (I0, M8);", "MODIFY (I1, 5);", "MODIFY (M1, I1);", "IF EQ MODIFY (I1, M1);",
    "IF TRUE MODIFY (I1, M1);", "MODIFY (I1, M1), R0 = R1 + R2;", "R0 = R1 + R2, MODIFY (I1, M1);",
    "IF EQ F1 = DM(I1, M1);", "IF EQ DM(I1, M1) = F1;", "IF EQ R1 = DM(M1, I1);", "IF EQ R1 = DM(I1, 2);",
    "IF EQ R1 = DM(I8, M8);", "IF EQ R16 = DM(I1, M1);", "IF EQ I2 = DM(I1, M1);", "IF EQ R1 = PM(I8, M8);",
    "IF EQ R1 = DM(I1, M1), R2 = R3 + R4;", "IF SZ R1 = DM(I1, M1);", "IF NOT LCE R1 = DM(I1, M1);",
    "DO e UNTIL LCE; e: NOP;", "DO e UNTIL FOREVER; e: NOP;", "DO e UNTIL TRUE; e: NOP;", "DO e UNTIL AC; e: NOP;",
    "DO e UNTIL NOT EQ; e: NOP;", "DO (PC, 2) UNTIL EQ;", "DO 0x9002 UNTIL EQ;", "IF EQ DO e UNTIL EQ; e: NOP;",
    "DO e UNTIL EQ (DB); e: NOP;", "DO e UNTIL EQ, R1 = R2 + R3; e: NOP;", "DO nowhere UNTIL EQ;",
    "LCNTR = 5, DO e UNTIL EQ; e: NOP;",
]


# Contract v0.13 (D-042, DOMAIN_V13 B4): a DO UNTIL with end - DO < 3, without --probe-ext.
SHORT_DO = ("DO {lbl} UNTIL: the loop body must hold at least 3 instructions (end label >= DO address + 3, "
            "DOMAIN_V13 B4); here end - DO = {rel}")


def check_reject() -> None:
    n = n_same = 0
    for r in read_tsv():
        form = r["id"][:2]
        src = source(r["text"])
        p = run(["--format", "words"], src)
        word = int(r["word"], 16)
        rel = word & 0xFFFFFF
        rel = rel - (1 << 24) if rel & 0x800000 else rel
        if form in ("p2", "p3", "p4") or (form == "p5" and rel >= 3):
            # A v0.13 contract form: the same word without the option.
            if p.returncode != 0 or p.stdout.split()[:1] != [r["word"]] or p.stderr:
                fail(f"{r['id']} without --probe-ext: exit {p.returncode}, {p.stdout.split()[:1]}, want {r['word']} {p.stderr!r}")
            n += 1
            n_same += 1
            continue
        if form == "p5":
            lbl = r["text"].split(": ", 1)[-1].split()[1] if r["text"].split()[0].endswith(":") else r["text"].split()[1]
            want = SHORT_DO.format(lbl=lbl, rel=rel)
        else:
            s = next((k for k in UREG if r["text"].endswith(f"= {k};")), "")
            want = NO_PROBE[form].format(s=s)
        line = r["text"].split(";")[0].strip() + ";"
        line = line.split(": ", 1)[1] if ": " in line.split("(")[0] else line
        expect = f"-:1: error: {want}  [{line}]\n"
        if p.returncode != 1 or p.stdout != "" or not p.stderr.startswith(expect):
            fail(f"{r['id']} without --probe-ext: exit {p.returncode}, stderr {p.stderr!r}, want prefix {expect!r}")
        n += 1
    for text in PROBE_REJECT:
        p = run(["--probe-ext", "--format", "words"], source(text))
        if p.returncode != 1 or "error:" not in p.stderr or p.stdout != "":
            fail(f"--probe-ext {text!r}: exit {p.returncode}, stdout {p.stdout!r}, stderr {p.stderr!r}")
        p0 = run(["--format", "words"], source(text))
        if p0.returncode != 1:
            fail(f"without --probe-ext {text!r}: exit {p0.returncode}")
        n += 1
    print(f"reject: {n} texts ({n_same} fixture texts are v0.13 contract forms with the same word without the option)")


OPTION_SETS = [
    ["--format", "words"],
    ["--keep-going", "--format", "words"],
    ["--keep-going", "--format", "listing"],
    ["--keep-going", "--object", "--format", "words"],
    ["--keep-going", "--format", "relocs"],
    ["--keep-going", "--format", "tsv"],
    ["--format", "obj"],
]


def probe_ext_sources() -> tuple[set[Path], list[str]]:
    """Sources declared probe-ext: `<module> probe-ext ...` in integration/studio_kit/*/modules.txt."""
    exempt: set[Path] = set()
    missing: list[str] = []
    for mt in sorted((ROOT / "integration" / "studio_kit").glob("*/modules.txt")):
        for ln in mt.read_text().splitlines():
            tok = ln.split("#", 1)[0].split()
            if len(tok) < 2 or "probe-ext" not in tok[1:]:
                continue
            src = mt.parent / f"{tok[0]}.s"
            if src.is_file():
                exempt.add(src.resolve())
            else:
                missing.append(f"{mt.relative_to(ROOT)}: {tok[0]} (probe-ext) has no source {src.name}")
    return exempt, missing


def check_normal() -> None:
    srcs = []
    for d in ["assembler/tests", "experimental", "integration", "module"]:
        srcs += sorted(p for p in (ROOT / d).rglob("*") if p.suffix in (".s", ".asm") and p.is_file())
    if len(srcs) < 50:
        fail(f"only {len(srcs)} sources found")
    exempt, missing = probe_ext_sources()
    for m in missing:
        fail(m)
    runs = 0
    n_exempt = 0
    needs_flag: set[Path] = set()
    for path in srcs:
        declared = path.resolve() in exempt
        n_exempt += declared
        for opts in OPTION_SETS:
            a = subprocess.run([ASM] + opts + [str(path)], capture_output=True, text=True, timeout=60)
            b = subprocess.run([ASM, "--probe-ext"] + opts + [str(path)], capture_output=True, text=True, timeout=60)
            runs += 1
            # Probe modules are lab.obj.v1 sources (externs without addresses): they must assemble with the
            # flag in --format obj; the absolute formats may still fail on the externs.
            if declared and opts == ["--format", "obj"] and b.returncode != 0:
                fail(f"{path.relative_to(ROOT)} {' '.join(opts)}: declared probe-ext but rejected with it: {b.stderr.strip()[:200]}")
            if (a.returncode, a.stdout, a.stderr) == (b.returncode, b.stdout, b.stderr):
                continue
            # The flag made a difference: only a declared source may need it, and only for P1 or a short
            # DO UNTIL (the only probe-only forms left in v0.13), never for a different word.
            # Per source line: an error that changes or disappears with the flag must be a probe-only
            # diagnostic without it (with the flag the line may still fail, e.g. on an extern without an
            # address); the flag must not add an error on a line that had none.
            ea = dict(ln.split(": error: ", 1) for ln in a.stderr.splitlines() if ": error: " in ln)
            eb = dict(ln.split(": error: ", 1) for ln in b.stderr.splitlines() if ": error: " in ln)
            why = [f"{k}: error: {v}" for k, v in ea.items() if eb.get(k) != v]
            probe_only = bool(why) and all(k in ea for k in eb) and all(("is not in the contract" in ln and
                                            any(f"= {u};" in ln or f"={u};" in ln for u in UREG)) or
                                           "at least 3 instructions" in ln for ln in why)
            if not declared:
                fail(f"{path.relative_to(ROOT)} {' '.join(opts)}: output differs with --probe-ext")
            elif a.returncode != 1 or not probe_only:
                fail(f"{path.relative_to(ROOT)} {' '.join(opts)}: differs with --probe-ext beyond P1 / short DO UNTIL: "
                     f"exit {a.returncode} {a.stderr.strip()[:200]}")
            else:
                needs_flag.add(path)
    if n_exempt != len(exempt):
        fail(f"{len(exempt) - n_exempt} declared probe-ext sources outside the scanned directories")
    print(f"normal: {len(srcs)} sources ({n_exempt} declared probe-ext: {len(needs_flag)} need the flag for P1 or a short "
          f"DO UNTIL, {n_exempt - len(needs_flag)} use only v0.13 forms) x {len(OPTION_SETS)} option sets = {runs} runs")


def write() -> None:
    with TSV.open("w", newline="") as f:
        f.write("id\ttext\tword\n")
        for i, t, w in rows():
            f.write(f"{i}\t{t}\t{w:012x}\n")
    print(f"wrote {TSV} ({len(rows())} rows)")


def main() -> int:
    if MODE == "write":
        write()
        return 0
    {"fixture": check_fixture, "obj": check_obj, "reject": check_reject, "normal": check_normal}[MODE]()
    for f in failures[:40]:
        print("FAIL", f)
    if failures:
        print(f"{len(failures)} failures")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
