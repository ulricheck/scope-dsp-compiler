#!/usr/bin/env python3
"""SHARC Lab assembler lane (D-028): acceptance checks of lab-asm against the g21k fixtures.

usage: check.py <repo root> <lab-asm binary> corpus|reject|kernels

corpus   every research/g21k/fixtures corpus table (words = unlinked object, linked = PM 0x9000):
         an accepted statement must reproduce the asm21k word bit for bit; the accepted/rejected
         counts per table are pinned (each rejection was reviewed as outside contract v0.10).
         The v0.9 tables (asm21k_words_v9.tsv, asm21k_linked_v9.tsv) and the v0.10 tables
         (asm21k_words_v10.tsv, asm21k_linked_v10.tsv, g21k lane, in progress) are checked when
         present and skipped with a SKIP line when they are not on this branch yet.
reject   every row of asm21k_reject{,_v4..v10}.tsv as a probe "<text> / neg_end: NOP;" at 0x9000:
         expected rejections are rejected, accepted rows equal the TR word (v9, v10: when present);
         plus the DOMAIN_V9 and DOMAIN_V10 exclusion probes (V9_REJECT, V10_REJECT), each rejected
         with a diagnostic, and the V10_ACCEPT words worked out by hand from the TR fields.
kernels  V4..V10 kernel .asm files and integration/kernels V*-KERNELS.md listings (V9/V10 words only
         when research/g21k/fixtures/v9_words.tsv / v10_words.tsv exist; the V9 and V10 listings must
         assemble always, with TR-derived words pinned), the 11 A8
         .s bodies (a8_words / a8_check) and the 17 sharc-kc programs (asm21k_words.tsv), plus
         the encoder path: sharc-kc logical fields (*.v7.tsv) -> lab-asm --encode -> same words.

Python 3.10+, standard library only. The fixtures are read, never written.
"""
from __future__ import annotations

import csv
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
ASM = sys.argv[2] if len(sys.argv) > 2 else "lab-asm"
MODE = sys.argv[3] if len(sys.argv) > 3 else "corpus"
FIX = ROOT / "research" / "g21k" / "fixtures"
EXP = ROOT / "experimental" / "llvm-sharc" / "expected"
KER = ROOT / "integration" / "kernels"

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text).upper()


def run_asm(source: str, *, obj: bool = False, base: int | None = None, keep: bool = True) -> list[dict[str, str]]:
    args = [ASM, "--format", "tsv"]
    if keep:
        args.append("--keep-going")
    if obj:
        args.append("--object")
    if base is not None:
        args += ["--base", hex(base)]
    args.append("-")
    p = subprocess.run(args, input=source, capture_output=True, text=True, timeout=60)
    if p.returncode not in (0, 1):
        raise RuntimeError(f"lab-asm failed ({p.returncode}): {p.stderr}")
    out = list(csv.DictReader(p.stdout.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE))
    return out


def run_relocs(source: str, *, obj: bool) -> list[dict[str, str]]:
    args = [ASM, "--format", "relocs", "--keep-going"] + (["--object"] if obj else []) + ["-"]
    p = subprocess.run(args, input=source, capture_output=True, text=True, timeout=60)
    return list(csv.DictReader(p.stdout.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE))


def by_line(items: list[dict[str, str]]) -> dict[int, dict[str, str]]:
    m: dict[int, dict[str, str]] = {}
    for it in items:
        ln = int(it["line"])
        if ln in m:
            raise RuntimeError(f"two statements on line {ln}")
        m[ln] = it
    return m


# ------------------------------------------------------------------ corpus
# (label, table, object_style, has_pm_addr). Pinned (rows, accepted) after review; see HANDOFF.md.
CORPUS = [
    ("v1 words", "asm21k_words.tsv", True, False),
    ("v1 linked", "asm21k_linked9000.tsv", False, True),
    ("v4 words", "asm21k_words_v4.tsv", True, False),
    ("v5 words", "asm21k_words_v5.tsv", True, False),
    ("v5 linked", "asm21k_linked_v5.tsv", False, True),
    ("v6 words", "asm21k_words_v6.tsv", True, False),
    ("v6 linked", "asm21k_linked_v6.tsv", False, True),
    ("v7 words", "asm21k_words_v7.tsv", True, False),
    ("v7 linked", "asm21k_linked_v7.tsv", False, True),
    ("v8 words", "asm21k_words_v8.tsv", True, False),
    ("v8 linked", "asm21k_linked_v8.tsv", False, True),
]
PINNED: dict[str, tuple[int, int]] = {
    # v1: v0.9 accepts 9 more rows (f05_memory.asm 16-19, 22, 23, 26: Types 3/4; f01_moves.asm 14, 16:
    # Type 17 L7/I0), all bit-exact against asm21k. v0.10 accepts 7 more (f04_fixed.asm 52-57 and 60:
    # LSHIFT/ASHIFT/ROT/BSET/BCLR/FEXT/BTST, Types 2 and 6); EXP, LEFTZ (58, 59), FPACK, FUNPACK
    # (f10_misc.asm 20, 21) stay rejected (DOMAIN_V10 s.1).
    # v0.13 (D-042, DOMAIN_V13 B2/B3) accepts 2 more: f05_memory.asm 30 `MODIFY (I0, M1);` -> 043e08000000 and
    # 33 `IF EQ R0 = DM(I0, M0);` -> 500000000000, both bit-exact against asm21k.
    "v1 words": (268, 120), "v1 linked": (268, 120), "v4 words": (57, 57),
    "v5 words": (76, 76), "v5 linked": (76, 76), "v6 words": (126, 126), "v6 linked": (126, 126),
    "v7 words": (176, 176), "v7 linked": (176, 176),
    # v8: the 44 rejected rows are the conditional branch + parallel compute (no ELSE) probes, HV-par. Under
    # v0.13 every one of them still has (DB), CALL or RTS, which B1 does not lift.
    "v8 words": (695, 651), "v8 linked": (695, 651),
    # v9 (g21k lane f70c830, applied only when the tables are present): the 67 rejected rows are PM/DAG2,
    # COND != TRUE, MODIFY, compute + move and non-DAG1 uregs (DOMAIN_V9 s.1), reviewed row by row.
    # v0.11 (D-033) accepts one more: f16_v9.asm 814 `DM(0xC100) = MODE1;` -> 117b0000c100, bit-exact
    # against asm21k (mode1_store_abs, Type 14 UREG 0x7B). `MODE1 = DM(I0, M0)` (809) stays rejected.
    # v0.13 (D-042) accepts 8 more, bit-exact against asm21k: f16_v9.asm 766-786 `IF <c> R4 = DM(I5, M2);` for
    # EQ NE LT GE LE GT (B3) and 791/792 `MODIFY(I1, M2);` / `MODIFY(I7, M0);` (B2).
    "v9 words": (800, 742), "v9 linked": (800, 742),
    # v10 (g21k lane af5e9e7, applied only when present): the 100 rejected rows are conditional branch +
    # parallel compute without ELSE (30, HV-par; all RTS, CALL or (DB) forms, still excluded in v0.13), shifter + data access (16), EXP/LEFTZ/LEFTO/FPACK/FUNPACK
    # (29) and the SV/SZ/NOT SV/NOT SZ conditions (25), DOMAIN_V10 s.1, reviewed by diagnostic class.
    "v10 words": (1625, 1525), "v10 linked": (1625, 1525),
}
# Optional corpus tables from the g21k lane, checked and pinned when present (v9 f70c830, v10 af5e9e7).
CORPUS_V9 = [("v9 words", "asm21k_words_v9.tsv", True, False), ("v9 linked", "asm21k_linked_v9.tsv", False, True),
             ("v10 words", "asm21k_words_v10.tsv", True, False), ("v10 linked", "asm21k_linked_v10.tsv", False, True)]
RELOCS = ["asm21k_relocs.tsv", "asm21k_relocs_v5.tsv", "asm21k_relocs_v6.tsv", "asm21k_relocs_v7.tsv", "asm21k_relocs_v8.tsv"]
OPTIONAL_RELOCS = ["asm21k_relocs_v10.tsv"]


def check_corpus(verbose: bool) -> None:
    cache: dict[tuple[str, bool], dict[int, dict[str, str]]] = {}
    total_acc = total_rows = 0
    corpus = list(CORPUS)
    for entry in CORPUS_V9:
        if (FIX / entry[1]).exists():
            corpus.append(entry)
        else:
            print(f"SKIP {entry[0]}: research/g21k/fixtures/{entry[1]} is not on this branch yet")
    for label, table, obj, has_addr in corpus:
        acc = rej = 0
        reasons: dict[str, int] = {}
        trows = rows(FIX / table)
        for r in trows:
            key = (r["source"], obj)
            if key not in cache:
                cache[key] = by_line(run_asm((FIX / r["source"]).read_text(), obj=obj))
            it = cache[key].get(int(r["line"]))
            if it is None:
                fail(f"{label}: {r['source']}:{r['line']} no statement assembled on that line")
                continue
            if norm(it["text"]) != norm(r["text"]):
                fail(f"{label}: {r['source']}:{r['line']} text mismatch: {it['text']!r} vs {r['text']!r}")
            if has_addr and int(it["addr"], 16) != int(r["pm_addr"], 16):
                fail(f"{label}: {r['source']}:{r['line']} address {it['addr']} vs {r['pm_addr']}")
            if it["word"] == "-":
                rej += 1
                reason = re.sub(r"\b(0x[0-9A-Fa-f]+|\d+)\b", "#", it["error"])[:90]
                reasons[reason] = reasons.get(reason, 0) + 1
                if verbose:
                    print(f"  rejected {r['source']}:{r['line']} {r['text']}  -- {it['error']}")
                continue
            acc += 1
            if it["word"] != r["word"].lower():
                fail(f"{label}: {r['source']}:{r['line']} {r['text']} -> {it['word']}, asm21k {r['word']}")
        total_acc += acc
        total_rows += len(trows)
        print(f"{label:10s} {table:24s} rows {len(trows):4d}  accepted+matched {acc:4d}  rejected {rej:4d}")
        if verbose:
            for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]):
                print(f"      {v:4d}  {k}")
        if label in PINNED and PINNED[label] != (len(trows), acc):
            fail(f"{label}: pinned (rows, accepted) {PINNED[label]}, got {(len(trows), acc)}")
    print(f"corpus total rows {total_rows}, accepted and bit-exact {total_acc}")

    # Relocation kinds in object mode: asm21k r_type 2 = absolute 24-bit, 6 = PC-relative 24-bit.
    nrel = 0
    relocs = list(RELOCS)
    for table in OPTIONAL_RELOCS:
        if (FIX / table).exists():
            relocs.append(table)
        else:
            print(f"SKIP {table}: not on this branch yet")
    for table in relocs:
        for r in rows(FIX / table):
            src = (FIX / r["source"]).read_text()
            items = cache.get((r["source"], True)) or by_line(run_asm(src, obj=True))
            it = items.get(int(r["line"]))
            if it is None or it["word"] == "-":
                continue  # outside the contract (e.g. CJUMP, Type 13), counted by the corpus tables
            rel = [x for x in run_relocs(src, obj=True) if int(x["addr"], 16) == int(it["addr"], 16)]
            want = {"2": "abs24", "6": "pcrel24"}.get(r["r_type"])
            if len(rel) != 1 or rel[0]["kind"] != want or it["word"] != r["word"].lower():
                fail(f"reloc {table}: {r['source']}:{r['line']} {r['text']} want {want} {r['word']}, got {rel} {it['word']}")
            nrel += 1
    print(f"relocations: {nrel} in-contract asm21k relocation rows match kind and object word")


# ------------------------------------------------------------------ reject
REJECT_TABLES = ["asm21k_reject.tsv", "asm21k_reject_v4.tsv", "asm21k_reject_v5.tsv", "asm21k_reject_v6.tsv",
                 "asm21k_reject_v7.tsv", "asm21k_reject_v8.tsv", "asm21k_reject_v9.tsv", "asm21k_reject_v10.tsv"]
# Checked (and pinned) only when present.
OPTIONAL_REJECT = {"asm21k_reject_v9.tsv", "asm21k_reject_v10.tsv"}
# DOMAIN_V9 s.1 exclusions: (probe, expected diagnostic substring, source).
V9_REJECT = [
    # `IF EQ R0 = DM(I0, M0);` and `MODIFY (I0, M1);` are contract v0.13 forms (DOMAIN_V13 B3/B2).
    ("IF EQ R0 = DM(M0, I0);", "COND != TRUE", "DOMAIN_V9 s.1 A9-6, TR p. A-33; DOMAIN_V13 B3 lifts postmodify only"),
    ("IF LT DM(M2, I1) = R3;", "COND != TRUE", "A9-6, TR p. A-33"),
    ("IF GE R1 = DM(I2, -4);", "COND != TRUE", "A9-6, TR p. A-35"),
    ("R0 = PM(I8, M8);", "PM data", "G = 1, TR p. A-33"),
    ("PM(M9, I9) = R1;", "PM data", "G = 1, TR p. A-33"),
    ("R0 = PM(I8, 1);", "PM data", "G = 1, TR p. A-35"),
    ("R0 = DM(I8, M8);", "DAG2", "TR p. A-20/A-22 DMI/DMM 0-7"),
    ("R0 = DM(I3, M12);", "DAG2", "TR p. A-22"),
    ("R0 = DM(I9, 2);", "DAG2", "TR p. A-35"),
    ("MODIFY (I8, M8);", "MODIFY", "Type 7 DAG2, DOMAIN_V13 B2 is DAG1 only"),
    ("MODIFY (I2, 5);", "MODIFY", "Type 19, A9-3"),
    ("BITREV (I1, 5);", "BITREV", "DOMAIN_V9 out of scope"),
    ("F0 = F1 * F2, F3 = DM(I0, M0);", "parallel data move", "COMPUTE = 0, TR p. A-33"),
    ("R0 = R1 + R2, DM(I1, 3) = R3;", "parallel data move", "COMPUTE = 0, TR p. A-35"),
    ("R0 = DM(I0, M0), R1 = PM(I8, M8);", "parallel data move", "Type 1"),
    ("I0 = DM(I1, M1);", "Type 3 move of I0", "ureg class, DOMAIN_V9 s.1"),
    ("DM(M0, I0) = B1;", "Type 3 move of B1", "ureg class"),
    ("ASTAT = DM(I0, M0);", "not in the contract", "ureg class"),
    ("DM(I0, M0) = MODE1;", "not in the contract", "ureg class"),
    ("I0 = DM(0x1, I1);", "Type 15 move of I0", "ureg class"),
    ("MODE1 = DM(0x2, I2);", "not in the contract", "ureg class"),
    ("USTAT1 = 0x1;", "DAG1 I/M/L/B0-7 only", "Type 17 ureg class"),
    ("I12 = 0x10;", "DAG2", "Type 17, DAG1 only"),
    ("L8 = DM(0xC000);", "DAG2", "Type 14, DAG1 only"),
    ("DM(0xC000) = B15;", "DAG2", "Type 14, DAG1 only"),
    ("MODE1 = DM(0xC000);", "not in the contract", "Type 14 ureg class"),
    ("R0 = DM(I0, 32);", "-32..31", "Type 4 DATA, TR p. A-36"),
    ("DM(I0, -33) = R0;", "-32..31", "Type 4 DATA, TR p. A-36"),
    ("DM(I0, M0) = 0x55AA;", "Type 16", "Type 16 out of scope"),
    ("I0 = M1;", "not in the contract", "Type 5 out of scope"),
    ("IF EQ I0 = 1;", "no condition field", "Type 17, TR p. A-69"),
    ("R4 = DM(I5, +2);", "unary '+'", "asm21k_reject_v9.tsv"),
    ("R4 = DM(+2, I5);", "unary '+'", "asm21k_reject_v9.tsv"),
    ("R4 = DM(I5, 33);", "-32..31", "asm21k wraps with a warning; TR p. A-36"),
    ("IF TRUE R4 = DM(40, I5);", "-32..31", "asm21k wraps with a warning; TR p. A-36"),
    ("R4 = DM(0x100000000, I5);", "32 bits", "asm21k clamps; TR p. A-65"),
    ("M0 = -0x80000001;", "32 bits", "asm21k clamps; TR p. A-69"),
    ("I1 = DM(M0, I0);", "Type 3 move of I1", "same DAG, TR p. A-33"),
    ("I1 = DM(2, I0);", "Type 15 move of I1", "same DAG, TR p. A-65"),
]
# DOMAIN_V10 s.1 exclusions and assembler range checks: (probe, expected diagnostic substring, source).
V10_REJECT = [
    ("R0 = EXP R1;", "EXP is outside contract v0.10", "TR Table B-6 1000 0000; DOMAIN_V10 s.1"),
    ("R0 = EXP R1 (EX);", "EXP is outside contract v0.10", "TR Table B-6 1000 0100"),
    ("R0 = LEFTZ R1;", "LEFTZ is outside contract v0.10", "TR Table B-6 1000 1000"),
    ("R0 = LEFTO R1;", "LEFTO is outside contract v0.10", "TR Table B-6 1000 1100"),
    ("R0 = FPACK F1;", "FPACK is outside contract v0.10", "TR Table B-6 1001 0000"),
    ("F0 = FUNPACK R1;", "FUNPACK is outside contract v0.10", "TR Table B-6 1001 0100"),
    ("R0 = LSHIFT R1 BY 3, DM(I0, M0) = R2;", "parallel data access", "Type 6 with access, TR p. A-40"),
    ("R2 = DM(I4, M4), R3 = FEXT R1 BY 8:4;", "parallel data access", "Type 6 with access, TR p. A-39"),
    ("R0 = ASHIFT R1 BY R2, DM(I1, M1) = R3;", "parallel data access", "Type 3 compute + move"),
    ("IF SV R0 = LSHIFT R1 BY 2;", "condition SV", "DOMAIN_V10 (HV-shsv)"),
    ("IF SZ R0 = LSHIFT R1 BY R2;", "condition SZ", "DOMAIN_V10"),
    ("IF NOT SV JUMP (PC, 2);", "condition NOT SV", "DOMAIN_V10"),
    ("IF NOT SZ R3 = FEXT R1 BY 8:4;", "condition NOT SZ", "TR p. A-39 example; DOMAIN_V10"),
    ("R1 = R2 OR LSHIFT R3 BY R4;", "same register on both sides", "TR Table B-6 Rn = Rn OR"),
    ("R1 = R2 OR FDEP R3 BY 4:8 (SE);", "same register on both sides", "TR Table B-6"),
    ("R1 = R1 OR ROT R3 BY R4;", "not a TR form", "TR Table B-6: OR forms of LSHIFT/ASHIFT/FDEP only"),
    ("R0 = LSHIFT R1 BY 128;", "-128..127", "TR p. B-65"),
    ("R0 = ASHIFT R1 BY -129;", "-128..127", "TR p. B-65"),
    ("BTST R1 BY 0x80;", "-128..127", "TR p. B-65"),
    ("R0 = FDEP R1 BY 64:4;", "0..63", "bit6, TR p. A-40"),
    ("R0 = FEXT R1 BY 4:64;", "0..63", "len6, TR p. A-40"),
    ("R0 = FEXT R1 BY -1:4;", "0..63", "bit6, TR p. A-40"),
    ("R0 = LSHIFT R1 BY 4:8;", "FDEP/FEXT operand", "TR Table B-6"),
    ("R0 = FEXT R1 BY 8;", "bit6", "TR Table B-6"),
    ("R0 = BSET R1 BY 3 (SE);", "(SE) applies to FDEP and FEXT", "TR Table B-6"),
    ("R0 = LSHIFT R1 BY R2, F3 = F4 + F5;", "never multifunction", "TR p. B-94"),
    ("JUMP (PC, 3), R2 = LSHIFT R3 BY 4;", "Type 6 only", "TR p. B-63"),
    ("IF EQ RTS, ELSE R0 = BSET R1 BY 2;", "Type 6 only", "TR p. B-63"),
    ("R0 = BTST R1 BY R2;", "BTST writes no register", "TR Table B-6"),
    ("F0 = LSHIFT F1 BY R2;", "fixed-point", "TR p. B-63"),
]
# Words worked out by hand from the TR fields (Type 2 TR p. A-32 + B-2 CU = 10, OPCODE TR Table B-6;
# Type 6 TR p. A-40 with SHIFTOP = OPCODE[7:2] (DOMAIN_V10 s.1, OBS) and DATAEX = sext(DATA[7])).
V10_ACCEPT = {
    "R3 = LSHIFT R1 BY R2;": "013e00200312",            # CU 10, OPCODE 0000 0000
    "R3 = R3 OR ASHIFT R1 BY R2;": "013e00224312",      # OPCODE 0010 0100
    "BTST R1 BY R2;": "013e002cc012",                   # OPCODE 1100 1100, RN = 0
    "R3 = FDEP R1 BY R2 (SE);": "013e0024c312",         # OPCODE 0100 1100
    "IF GT R3 = FEXT R1 BY R2 (SE);": "012400248312",  # COND GT = 18, OPCODE 0100 1000
    "R0 = ASHIFT R1 BY -3;": "023e7801fd01",            # corpus f04_fixed.asm:53
    "R3 = LSHIFT R1 BY 127;": "023e00007f31",           # DATAEX 0000
    "R3 = LSHIFT R1 BY -128;": "023e78008031",          # DATAEX 1111
    "R3 = ROT R1 BY -1;": "023e7802ff31",               # SHIFTOP 000010
    "IF EQ R2 = FEXT R1 BY 8:4;": "020008100821",       # imm = 8 | 4 << 6 = 0x108
    "R3 = R3 OR FDEP R1 BY 63:63 (SE);": "023e781bff31",  # imm = 0xFFF, SHIFTOP 011011
    "BTST R1 BY -1;": "023e7833ff01",                   # RN = 0 (execute-level domain, not text)
    "IF LT JUMP (PC, 2), ELSE R6 = ASHIFT R0 BY R7;": "090212204607",  # Type 9 E = 1, V10 bits
    "RTS, R1 = BCLR R2 BY R3;": "0a3e002c4123",         # Type 11 with a shifter compute
}
# asm21k_reject.tsv (v1) has no TR word column; accepted rows there are pinned to the TR word
# worked out by hand (TR p. B-101 / Table B-10: 1 011000 FM=0000 FA=0100 11 11 11 11).
V1_ACCEPT = {"F0 = F3 * F7, F4 = F11 + F15;": "013e005804ff"}
# Pinned (rows, accepted) per table after review of every row (see HANDOFF.md).
REJECT_PINNED = {"asm21k_reject.tsv": (12, 1), "asm21k_reject_v4.tsv": (66, 10), "asm21k_reject_v5.tsv": (45, 9),
                 "asm21k_reject_v6.tsv": (60, 2), "asm21k_reject_v7.tsv": (56, 7), "asm21k_reject_v8.tsv": (85, 14),
                 "asm21k_reject_v9.tsv": (89, 11)}
# v0.10 changes: asm21k_reject_v6.tsv accepts `JUMP (PC, 3), R2 = LSHIFT R3 BY R4;` (shifter cop, 093e18200234);
# asm21k_reject_v8.tsv accepts the 9 Type 2 shifter rows and the 2 Type 6 rows (LSHIFT BY 4, BCLR BY 3).
REJECT_PINNED["asm21k_reject_v6.tsv"] = (60, 3)
# v0.13 (D-042, DOMAIN_V13 B1): asm21k_reject_v6.tsv accepts `IF EQ JUMP (PC, 2), R1 = R1 + R2;` (090010001112 = TR word).
REJECT_PINNED["asm21k_reject_v6.tsv"] = (60, 4)
REJECT_PINNED["asm21k_reject_v8.tsv"] = (85, 25)
# v10 (g21k lane af5e9e7, applied when present): 15 accepted = data8/bit6:len6 edge values, IF TRUE, and
# spelling rows (`BY +3`, `BY -0`, `BY 8 : 8`, `BY 0x08:010`, spacing/case of `BY -3`), all equal to the TR word
# or, for the 2 `undefined` rows without one, the asm21k word. The 84 rejected rows include all 76 expected
# rejections; the 8 asm21k-accepted ones are Type 6 + move, SV/SZ conditions and expressions (`BY 1+2`).
REJECT_PINNED["asm21k_reject_v10.tsv"] = (99, 15)


def check_reject(verbose: bool) -> None:
    for table in REJECT_TABLES:
        if table in OPTIONAL_REJECT and not (FIX / table).exists():
            print(f"SKIP {table}: not on this branch yet")
            continue
        n = {"rejected": 0, "accepted": 0, "expect_reject_ok": 0}
        for r in rows(FIX / table):
            probe = f"{r['text']}\nneg_end: NOP;\n"
            items = run_asm(probe, base=0x9000)
            it = items[0] if items else {"word": "-", "error": "no statement", "text": r["text"]}
            accepted = it["word"] != "-"
            if r["expect"] == "reject":
                if accepted:
                    fail(f"{table}: {r['text']} expected rejection, lab-asm gave {it['word']}")
                else:
                    n["expect_reject_ok"] += 1
            if accepted:
                n["accepted"] += 1
                if table == "asm21k_reject.tsv":
                    want = V1_ACCEPT.get(r["text"])
                    if want is None or it["word"] != want:
                        fail(f"{table}: {r['text']} accepted as {it['word']}, no pinned TR word {want}")
                elif r["expect"] == "undefined" and r["tr_word"].strip() in ("-", ""):
                    # Spelling rows with no TR word (asm21k evaluates the expression/spacing, e.g.
                    # `BY +3`, `BY 0x08:010`): an accepted word must equal the asm21k word.
                    if it["word"] != r["word"].lower():
                        fail(f"{table}: {r['text']} (undefined, no TR word) accepted as {it['word']}, asm21k {r['word']}")
                else:
                    tr = r["tr_word"].lower()
                    if tr in ("-", "") or it["word"] != tr:
                        fail(f"{table}: {r['text']} accepted as {it['word']}, TR word {r['tr_word']}")
                    if r["tr_verdict"].startswith("agree") and it["word"] != r["word"].lower():
                        fail(f"{table}: {r['text']} accepted as {it['word']}, asm21k {r['word']}")
                if verbose:
                    print(f"  accept {it['word']}  {r['text']}")
            else:
                n["rejected"] += 1
                if verbose:
                    print(f"  reject [{r['expect']:9s}] {r['text']}  -- {it['error']}")
                if not it["error"]:
                    fail(f"{table}: {r['text']} rejected without a diagnostic")
        total = n["rejected"] + n["accepted"]
        print(f"{table:22s} rows {total:3d}: accepted {n['accepted']:3d} (word = TR word), rejected {n['rejected']:3d} "
              f"(incl. all {n['expect_reject_ok']} expected rejections)")
        if table not in REJECT_PINNED:
            print(f"  (unpinned: {table} is checked row by row until the g21k lane's table is reviewed)")
        elif REJECT_PINNED.get(table) != (total, n["accepted"]):
            fail(f"{table}: pinned (rows, accepted) {REJECT_PINNED.get(table)}, got {(total, n['accepted'])}")


def check_v10(verbose: bool) -> None:
    n = 0
    for text, want, src in V10_REJECT:
        items = run_asm(f"{text}\nneg_end: NOP;\n", base=0x9000)
        it = items[0] if items else {"word": "-", "error": "no statement"}
        if it["word"] != "-":
            fail(f"V10_REJECT {text} ({src}) accepted as {it['word']}")
        elif want not in it["error"]:
            fail(f"V10_REJECT {text} ({src}) diagnostic {it['error']!r} lacks {want!r}")
        else:
            n += 1
            if verbose:
                print(f"  reject {text}  -- {it['error']}")
    print(f"DOMAIN_V10 exclusion probes: {n}/{len(V10_REJECT)} rejected with the expected diagnostic")
    m = 0
    for text, want in V10_ACCEPT.items():
        items = run_asm(f"{text}\nneg_end: NOP;\n", base=0x9000)
        it = items[0] if items else {"word": "-", "error": "no statement"}
        if it["word"] != want:
            fail(f"V10_ACCEPT {text} -> {it['word']} {it.get('error', '')}, TR word {want}")
        else:
            m += 1
    print(f"v0.10 hand-derived TR words: {m}/{len(V10_ACCEPT)} match")


def check_v9_reject(verbose: bool) -> None:
    n = 0
    for text, want, src in V9_REJECT:
        items = run_asm(f"{text}\nneg_end: NOP;\n", base=0x9000)
        it = items[0] if items else {"word": "-", "error": "no statement"}
        if it["word"] != "-":
            fail(f"V9_REJECT {text} ({src}) accepted as {it['word']}")
        elif want not in it["error"]:
            fail(f"V9_REJECT {text} ({src}) diagnostic {it['error']!r} lacks {want!r}")
        else:
            n += 1
            if verbose:
                print(f"  reject {text}  -- {it['error']}")
    print(f"DOMAIN_V9 exclusion probes: {n}/{len(V9_REJECT)} rejected with the expected diagnostic")


# ------------------------------------------------------------------ kernels
def md_listings(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    name = None
    block: list[str] | None = None
    for line in path.read_text().splitlines():
        m = re.match(r"^###\s+(\w+)", line)
        if m and block is None:
            name = m.group(1)
            continue
        if line.startswith("```"):
            if block is None:
                block = []
            else:
                if name is None:
                    raise RuntimeError(f"{path}: code block without a ### heading")
                out[name] = "\n".join(block) + "\n"
                block = None
                name = None
            continue
        if block is not None:
            block.append(line)
    return out


def check_kernels(verbose: bool) -> None:
    # 0. V9-KERNELS.md listings must assemble (spellings of DOMAIN_V9 s.6) with the pinned word
    #    counts and the TR-derived v0.9 words below (Type 3 A-34, Type 4 A-36, Type 14 A-63, Type 17
    #    A-69, Table A-9 A-26). `R4 = DM(2, I5)` is Type 15 (asm21k choice, see ENCODING.md).
    v9 = md_listings(KER / "V9-KERNELS.md")
    v9_counts = {"delay4": 13, "fir4": 19, "echo4": 26}
    v9_words = {
        "delay4": {0: "0f400000c220", 1: "0f3000000004", 2: "10100000c210", 3: "0f2000000001", 6: "407e00800000",
                   7: "503e80000000", 8: "11100000c210"},
        "fir4": {8: "543e80000000", 10: "543e00800000", 11: "627e09000000", 14: "11120000c211"},
        "echo4": {3: "0f23ffffffff", 8: "56fe80000000", 11: "593e00800000", 15: "aa0400000002", 21: "11340000c214",
                  22: "11230000c215"},
    }
    if sorted(v9) != sorted(v9_counts):
        fail(f"V9-KERNELS.md listings {sorted(v9)}, expected {sorted(v9_counts)}")
    for k, src in v9.items():
        got = run_asm(src, keep=True)
        bad = [x for x in got if x["word"] == "-"]
        if bad:
            fail(f"V9-KERNELS.md {k}: rejected {[(x['text'], x['error']) for x in bad]}")
        if len(got) != v9_counts.get(k, -1):
            fail(f"V9-KERNELS.md {k}: {len(got)} words, pinned {v9_counts.get(k)}")
        for idx, w in v9_words.get(k, {}).items():
            if idx >= len(got) or got[idx]["word"] != w:
                fail(f"V9-KERNELS.md {k} word {idx}: {got[idx]['text'] if idx < len(got) else '-'} -> "
                     f"{got[idx]['word'] if idx < len(got) else '-'}, TR word {w}")
    print(f"V9-KERNELS.md: {len(v9)} listings assemble ({sum(v9_counts.values())} words, TR-derived v0.9 words pinned)")

    # 0b. V10-KERNELS.md listings (DOMAIN_V10) must assemble, with the pinned word counts and the
    #     TR-derived shifter words below (Type 2 A-32/B-2 CU = 10, Table B-6 B-63/B-64; Type 6 A-40,
    #     SHIFTOP = OPCODE[7:2]; Type 9 A-50 with a shifter ELSE compute).
    v10 = md_listings(KER / "V10-KERNELS.md")
    v10_counts = {"shifts": 19, "fields": 17, "bits": 18}
    v10_words = {
        "shifts": {2: "013e00200201", 5: "023e7800f050", 6: "023e00081050", 7: "023e7801fc63", 9: "023e00090167"},
        "fields": {2: "013e00240201", 3: "023e10100830", 4: "023e10121840", 7: "013e0024c641", 9: "023e181b0482"},
        "bits": {3: "013e002c0201", 4: "023e00310332", 6: "023e00331f04", 8: "090212204607", 10: "023e7800ff60"},
    }
    if sorted(v10) != sorted(v10_counts):
        fail(f"V10-KERNELS.md listings {sorted(v10)}, expected {sorted(v10_counts)}")
    for k, src in v10.items():
        got = run_asm(src, keep=True)
        bad = [x for x in got if x["word"] == "-"]
        if bad:
            fail(f"V10-KERNELS.md {k}: rejected {[(x['text'], x['error']) for x in bad]}")
        if len(got) != v10_counts.get(k, -1):
            fail(f"V10-KERNELS.md {k}: {len(got)} words, pinned {v10_counts.get(k)}")
        for idx, w in v10_words.get(k, {}).items():
            if idx >= len(got) or got[idx]["word"] != w:
                fail(f"V10-KERNELS.md {k} word {idx}: {got[idx]['text'] if idx < len(got) else '-'} -> "
                     f"{got[idx]['word'] if idx < len(got) else '-'}, TR word {w}")
    print(f"V10-KERNELS.md: {len(v10)} listings assemble ({sum(v10_counts.values())} words, TR-derived v0.10 words pinned)")

    # 1. g21k kernel sources and V*-KERNELS.md listings vs v4..v10_words.tsv (linked at 0x9000).
    for v in (4, 5, 6, 7, 8, 9, 10):
        if v >= 9 and not (FIX / f"v{v}_words.tsv").exists():
            print(f"SKIP V{v} kernels vs asm21k: research/g21k/fixtures/v{v}_words.tsv is not on this branch yet")
            continue
        table = rows(FIX / f"v{v}_words.tsv")
        listings = md_listings(KER / f"V{v}-KERNELS.md")
        kernels = sorted({r["kernel"] for r in table})
        nwords = 0
        for k in kernels:
            want = [r for r in table if r["kernel"] == k]
            got = run_asm((FIX / f"v{v}" / f"{k}.asm").read_text(), keep=False)
            bl = by_line(got)
            for r in want:
                it = bl.get(int(r["line"]))
                if it is None or it["word"] != r["linked_word"].lower() or int(it["addr"], 16) != int(r["pm_addr"], 16):
                    fail(f"v{v} kernel {k}:{r['line']} {r['text']} -> {it and it['word']}, want {r['linked_word']}")
            if len(got) != len(want):
                fail(f"v{v} kernel {k}: {len(got)} words, table has {len(want)}")
            if k not in listings:
                fail(f"V{v}-KERNELS.md has no listing for {k}")
                continue
            md = run_asm(listings[k], keep=False)
            if [x["word"] for x in md] != [r["linked_word"].lower() for r in want]:
                fail(f"V{v}-KERNELS.md listing {k} does not assemble to v{v}_words.tsv")
            nwords += len(want)
        extra = set(listings) - set(kernels)
        if extra:
            fail(f"V{v}-KERNELS.md listings without fixture words: {sorted(extra)}")
        # Pinned (kernels, words) for the optional tables: v9 f70c830, v10 af5e9e7 (V10-KERNELS.md 19 + 17 + 18).
        kpin = {9: (3, 58), 10: (3, 54)}.get(v)
        if kpin and kpin != (len(kernels), nwords):
            fail(f"V{v} kernels: pinned (kernels, words) {kpin}, got {(len(kernels), nwords)}")
        print(f"V{v} kernels: {len(kernels)} kernels, {nwords} words bit-exact (fixture .asm and V{v}-KERNELS.md listing)")

    # 2. A8 / V3 kernels: a8_words.tsv (object) and a8_check.tsv (linked at 0x9000).
    for table, obj, col in (("a8_words.tsv", True, "word"), ("a8_check.tsv", False, "linked_word")):
        n = 0
        cache: dict[str, dict[int, dict[str, str]]] = {}
        for r in rows(FIX / table):
            if r["source"] not in cache:
                cache[r["source"]] = by_line(run_asm((EXP / r["source"]).read_text(), obj=obj, keep=False))
            it = cache[r["source"]].get(int(r["line"]))
            if it is None or it["word"] != r[col].lower():
                fail(f"{table}: {r['source']}:{r['line']} {r['text']} -> {it and it['word']}, want {r[col]}")
            n += 1
        print(f"A8 {table}: {len(cache)} programs, {n} words bit-exact ({'object' if obj else 'linked'})")

    # 3. The 17 sharc-kc programs (experimental/llvm-sharc/expected/asm21k_words.tsv, linked).
    table = rows(EXP / "asm21k_words.tsv")
    progs = sorted({r["kernel"] for r in table})
    n = 0
    for k in progs:
        want = [r for r in table if r["kernel"] == k]
        got = run_asm((EXP / f"{k}.s").read_text(), keep=False)
        if [(x["addr"], x["word"]) for x in got] != [(r["pm_addr"], r["word"].lower()) for r in want]:
            fail(f"sharc-kc {k}.s does not assemble to asm21k_words.tsv")
        n += len(want)
    print(f"sharc-kc: {len(progs)} programs, {n} words bit-exact")

    # 3b. PC-relative probe (pcrel/pcrel_probe.asm, pcrel_probe.tsv): object and linked fields.
    #     Label arithmetic, Type 10 and Type 13 rows are outside the contract and must be rejected.
    src = (FIX / "pcrel" / "pcrel_probe.asm").read_text()
    lnk, obj = by_line(run_asm(src)), by_line(run_asm(src, obj=True))
    reject_lines = {12, 22, 23, 26, 27, 28}
    n = 0
    for r in rows(FIX / "pcrel_probe.tsv"):
        ln = int(r["line"])
        a, b = lnk.get(ln), obj.get(ln)
        if ln in reject_lines:
            if a is None or a["word"] != "-" or b is None or b["word"] != "-":
                fail(f"pcrel_probe line {ln} {r['text']} should be rejected")
            continue
        if a is None or a["word"] != r["linked_word"].lower() or b is None or b["word"] != r["object_word"].lower():
            fail(f"pcrel_probe line {ln} {r['text']} -> {a and a['word']}/{b and b['word']}, "
                 f"want {r['linked_word']}/{r['object_word']}")
        n += 1
    if n != 13:
        fail(f"pcrel_probe: {n} accepted rows, pinned 13")
    print(f"pcrel probe: {n} rows bit-exact (object and linked), {len(reject_lines)} out-of-contract rows rejected")

    # 4. Encoder path: sharc-kc logical fields (*.v7.tsv, lab::v7 field names) -> encode().
    words = {(r["kernel"], r["pm_addr"]): r["word"].lower() for r in table}
    lines, keys = [], []
    for path in sorted(EXP.glob("*.v7.tsv")):
        k = path.name[: -len(".v7.tsv")]
        for r in rows(path):
            if (k, r["pm_addr"]) not in words:
                continue
            lines.append(" ".join(r[f] for f in ("op", "cond", "rn", "rx", "ry", "ireg", "imm", "delayed", "ra", "rs",
                                                 "rxa", "rya", "cop", "else", "count")))
            keys.append((k, r["pm_addr"], r["source"]))
    p = subprocess.run([ASM, "--encode"], input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=60)
    out = p.stdout.splitlines()
    if len(out) != len(lines):
        fail(f"--encode returned {len(out)} lines for {len(lines)} inputs")
    for key, line, got in zip(keys, lines, out):
        if got != words[(key[0], key[1])]:
            fail(f"encode {key[0]}@{key[1]} {key[2]}: fields '{line}' -> {got}, asm21k {words[(key[0], key[1])]}")
    print(f"encoder path: {len(lines)} logical instructions from sharc-kc *.v7.tsv encode to the asm21k words")

    # 5. Encoder path for v0.9 fields (17-field --encode lines: ... count mreg dag): delay4 words.
    v9_enc = [
        ("dm_load_pre always 1 0 0 0 0 0 0 0 0 0 nop 0 0 1 none", "407e00800000"),   # R1 = DM(M1, I0)
        ("dm_store_post always 0 0 0 0 0 0 0 0 0 0 nop 0 0 0 none", "503e80000000"),  # DM(I0, M0) = R0
        ("dm_load_post6 always 2 0 0 1 1 0 0 0 0 0 nop 0 0 0 none", "627e09000000"),  # R2 = DM(I1, 1)
        ("dag_load_imm always 0 0 0 0 c220 0 0 0 0 0 nop 0 0 0 b", "0f400000c220"),   # B0 = 0xC220
        ("dag_store_abs always 0 0 0 0 c210 0 0 0 0 0 nop 0 0 0 i", "11100000c210"),  # DM(0xC210) = I0
        ("dm_load_pre always 1 0 0 0 0 0 0 0 0 0 nop 0 0 8 none", "error bad_register"),
        ("dm_load_pre eq 1 0 0 0 0 0 0 0 0 0 nop 0 0 1 none", "error bad_cond"),
    ]
    p = subprocess.run([ASM, "--encode"], input="\n".join(x for x, _ in v9_enc) + "\n", capture_output=True, text=True,
                       timeout=60)
    out = p.stdout.splitlines()
    for (line, want), got in zip(v9_enc, out + [""] * len(v9_enc)):
        if not got.startswith(want):
            fail(f"encode v0.9 '{line}' -> {got!r}, want {want}")
    print(f"encoder path: {len(v9_enc)} v0.9 field lines (mreg, dag) encode / reject as expected")

    # 6. Encoder path for v0.10 ops (lab::v10 names; Type 2 CU = 10, Type 6 imm = raw {DATAEX, DATA}).
    v10_enc = [
        ("lshift_r always 0 1 2 0 0 0 0 0 0 0 nop 0 0", "013e00200012"),          # corpus f04_fixed.asm:52
        ("ashift_i always 0 1 0 0 ffd 0 0 0 0 0 nop 0 0 0 none", "023e7801fd01"),  # corpus f04_fixed.asm:53
        ("btst_i always 0 1 0 0 3 0 0 0 0 0 nop 0 0", "023e00330301"),            # corpus f04_fixed.asm:60
        ("or_fdep_se_i always 8 2 0 0 304 0 0 0 0 0 nop 0 0", "023e181b0482"),    # V10 fields word 9
        ("jump_pc6 always 2 3 4 0 3 0 0 0 0 0 lshift_r 0 0", "093e18200234"),     # asm21k_reject_v6.tsv
        ("lshift_i always 3 1 0 0 0fd 0 0 0 0 0 nop 0 0", "error bad_range"),     # DATAEX != sext(DATA[7])
        ("btst_i always 1 1 0 0 3 0 0 0 0 0 nop 0 0", "error bad_field"),         # BTST: RN = 0
        ("jump_pc6 always 2 3 0 0 3 0 0 0 0 0 lshift_i 0 0", "error bad_cop"),    # Type 6 is never a cop
        ("fext_i always 1 2 0 0 1000 0 0 0 0 0 nop 0 0", "error bad_range"),      # imm >= 4096
    ]
    p = subprocess.run([ASM, "--encode"], input="\n".join(x for x, _ in v10_enc) + "\n", capture_output=True,
                       text=True, timeout=60)
    out = p.stdout.splitlines()
    for (line, want), got in zip(v10_enc, out + [""] * len(v10_enc)):
        if not got.startswith(want):
            fail(f"encode v0.10 '{line}' -> {got!r}, want {want}")
    print(f"encoder path: {len(v10_enc)} v0.10 shifter field lines encode / reject as expected")


def main() -> int:
    verbose = "-v" in sys.argv[4:]
    if MODE == "reject":
        check_reject(verbose)
        check_v9_reject(verbose)
        check_v10(verbose)
    else:
        {"corpus": check_corpus, "kernels": check_kernels}[MODE](verbose)
    for f in failures[:60]:
        print("FAIL", f)
    if failures:
        print(f"{len(failures)} failure(s)")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
