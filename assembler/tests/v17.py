#!/usr/bin/env python3
"""SHARC Lab assembler lane: contract v0.17 MODE1 writes through the lab-asm command line (D-053).

usage: v17.py <repo root> <lab-asm binary> cli|normal

cli     assembler/V17_MODE1_WORDS.tsv through lab-asm: with --contract 17 every accepted row gives its word in
        --format words, tsv, listing and obj (lab.obj.v1, with a symbolic MODE1 load relocated as type 3); every
        negative row is rejected; without --contract 17 (default, 13..16, --probe-ext) every row is rejected with
        the pre-v0.17 diagnostic; delay-slot and DO-end placements are refused; --contract 17 --encode takes
        mode1_load_abs / bit_set_mode1 / bit_clr_mode1 with any mask and reproduces the asm21k BIT SET / CLR MODE1
        rows of research/g21k/fixtures/asm21k_words.tsv; plain --encode and --contract 16 --encode do not take the
        names; bad --contract values are usage errors (exit 2).
normal  every repository .s / .asm source (assembler/tests, experimental, integration, module) gives byte-identical
        output (exit status, stdout, stderr) with --contract 16 and 17 in three output modes (default vs 16 is
        assembler.v16.normal; no repository source has a BIT or MODE1 load statement).

Python 3.10+, standard library only. Nothing is written.
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
ASM = sys.argv[2] if len(sys.argv) > 2 else "lab-asm"
MODE = sys.argv[3] if len(sys.argv) > 3 else "cli"
TSV = ROOT / "assembler" / "V17_MODE1_WORDS.tsv"
G21K = ROOT / "research" / "g21k" / "fixtures" / "asm21k_words.tsv"
LOAD_DIAG = ("MODE1 = ... is not in the contract: loads into MODE1 (any type) are outside contract v0.11, which only "
             "stores MODE1 with DM(<addr32>) = MODE1 and DM(<data32>, Ia) = MODE1 (DOMAIN_V11 s.1)")

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)


def run(args: list[str], src: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([ASM] + args, input=src, capture_output=True, text=True, timeout=60)


def table() -> list[dict[str, str]]:
    with TSV.open(newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def obj_words(stdout: str) -> list[str]:
    try:
        return [str(x).lower().removeprefix("0x").zfill(12) for x in json.loads(stdout)["words"]]
    except (ValueError, KeyError, TypeError) as e:
        fail(f"obj: unreadable ({e})")
        return []


def check_cli() -> None:
    rows = table()
    pos = [r for r in rows if r["word"] != "-"]
    neg = [r for r in rows if r["word"] == "-"]
    if len(pos) < 8 or len(neg) < 16:
        fail(f"table: {len(pos)} accepted, {len(neg)} negative rows")
    src = "".join(r["text"] + "\n" for r in pos)
    want = [r["word"] for r in pos]
    w = run(["--contract", "17", "--format", "words", "-"], src)
    if w.returncode != 0 or w.stdout.split() != want:
        fail(f"--contract 17 words: exit {w.returncode} {w.stderr.strip()[:300]} {w.stdout.split()[:4]}")
    t = run(["--contract", "17", "--format", "tsv", "-"], src)
    got = [ln.split("\t") for ln in t.stdout.splitlines()[1:]]
    if t.returncode != 0 or [g[2] for g in got] != want or [g[3] for g in got] != [r["text"] for r in pos]:
        fail(f"--contract 17 tsv: exit {t.returncode}")
    ls = run(["--contract", "17", "--format", "listing", "-"], src)
    if ls.returncode != 0 or any(wd not in ls.stdout for wd in want):
        fail(f"--contract 17 listing: exit {ls.returncode}")
    obj_src = ".SEGMENT /PM seg_sync;\n.GLOBAL m_sync;\nm_sync:\n" + src + ".ENDSEG;\n"
    o = run(["--contract", "17", "--format", "obj", "-"], obj_src)
    if o.returncode != 0 or obj_words(o.stdout) != want:
        fail(f"--contract 17 obj: exit {o.returncode} {o.stderr.strip()[:300]}")
    # The DOMAIN_V17 s.4 sequence with a module-private save word as an extern: type 3 relocations on both words.
    seq = (".SEGMENT /PM seg_sync;\n.GLOBAL m_sync;\n.EXTERN _m1save;\nm_sync: DM(_m1save) = MODE1;\n"
           "BIT SET MODE1 0x00010000;\nNOP;\nR0 = R1 + R2;\nMODE1 = DM(_m1save);\nNOP;\nRTS;\n.ENDSEG;\n")
    s = run(["--contract", "17", "--format", "obj", "-"], seq)
    try:
        j = json.loads(s.stdout) if s.returncode == 0 else {}
    except ValueError:
        j = {}
    relocs = [(r["word"], r["type"], r["symbol"], r["addend"]) for r in j.get("relocs", [])]
    if (s.returncode != 0 or relocs != [(0, 3, "_m1save", 0), (4, 3, "_m1save", 0)] or
            obj_words(s.stdout)[:5] != ["117b00000000", "140b00010000", "000000000000", obj_words(s.stdout)[3],
                                        "107b00000000"]):
        fail(f"save/restore object: exit {s.returncode} {s.stderr.strip()[:200]} {relocs}")
    linked = run(["--contract", "17", "--extern", "_m1save=0xC010", "--format", "words", "-"],
                 seq.replace(".SEGMENT /PM seg_sync;\n.GLOBAL m_sync;\n", "").replace(".ENDSEG;\n", ""))
    if linked.returncode != 0 or linked.stdout.split()[4] != "107b0000c010":
        fail(f"--extern MODE1 load: exit {linked.returncode} {linked.stdout.split()[:5]}")
    # Negative rows, alone, at 17.
    for r in neg:
        n = run(["--contract", "17", "--format", "words", "-"], r["text"] + "\n")
        if n.returncode != 1 or ": error: " not in n.stderr or ("v0.17" not in n.stderr and "Type 18" not in n.stderr):
            fail(f"{r['id']}: exit {n.returncode} {n.stderr.strip()[:200]}")
    # Placement refusals (DOMAIN_V17 s.1) in the CLI.
    for prog, line, why in (("JUMP (PC, 4) (DB);\nNOP;\nBIT SET MODE1 0x10000;\nNOP;\n", 3, "delay slot 2"),
                            ("LCNTR = 3, DO e UNTIL LCE;\nNOP;\ne: MODE1 = DM(0xC000);\n", 3, "last instruction of a DO loop")):
        p = run(["--contract", "17", "--keep-going", "--format", "tsv", "-"], prog)
        errs = [ln for ln in p.stderr.splitlines() if ": error: " in ln]
        if p.returncode != 1 or len(errs) != 1 or f"-:{line}: error: " not in errs[0] or why not in errs[0]:
            fail(f"placement {why}: exit {p.returncode} {errs}")
    # Without 17: every row refused with the pre-v0.17 diagnostic.
    every = "".join(r["text"] + "\n" for r in rows)
    for opts in ([], ["--contract", "13"], ["--contract", "14"], ["--contract", "15"], ["--contract", "16"], ["--probe-ext"]):
        d = run(opts + ["--keep-going", "--format", "words", "-"], every)
        errs = [ln.split(": error: ", 1)[1] for ln in d.stderr.splitlines() if ": error: " in ln]
        ok = d.returncode == 1 and len(errs) == len(rows)
        for r, e in zip(rows, errs):
            msg = e.split("  [", 1)[0]
            if r["text"].upper().startswith("BIT") and msg != f"{r['text'][:3]} is outside the contract":
                ok = False
            if r["text"].startswith("MODE1 =") and r["id"] != "neg_par" and msg != LOAD_DIAG:
                ok = False
        if not ok or d.stdout.split() != ["------------"] * len(rows):
            fail(f"{' '.join(opts) or 'default'}: rows not refused with the pre-v0.17 diagnostics (exit {d.returncode})")
    # --encode: runner fields op cond rn rx ry ireg imm8 delayed ra rs rxa rya cop else count8.
    enc = ("mode1_load_abs always 0 0 0 0 c000 0 0 0 0 0 nop 0 0\n"
           "bit_set_mode1 always 0 0 0 0 10000 0 0 0 0 0 nop 0 0\n"
           "bit_clr_mode1 always 0 0 0 0 10000 0 0 0 0 0 nop 0 0 0 none\n"
           "bit_set_mode1 always 0 0 0 0 ffffffff 0 0 0 0 0 nop 0 0\n"
           "bit_set_mode1 eq 0 0 0 0 10000 0 0 0 0 0 nop 0 0\n"
           "rts always 0 0 0 0 0 0 0 0 0 0 bit_clr_mode1 0 0\n"
           "rts sz 0 0 0 0 0 0 0 0 0 0 nop 0 0\n"
           "mode1_store_abs always 0 0 0 0 c000 0 0 0 0 0 nop 0 0\n")
    e17 = run(["--contract", "17", "--encode"], enc)
    want17 = ["107b0000c000", "140b00010000", "142b00010000", "140bffffffff", "error bad_cond", "error bad_cop",
              "0a1000000000", "117b0000c000"]
    lines = e17.stdout.splitlines()
    if e17.returncode != 1 or len(lines) != len(want17) or any(not ln.startswith(wt) for ln, wt in zip(lines, want17)):
        fail(f"--contract 17 --encode: exit {e17.returncode} {lines}")
    for opts in ([], ["--contract", "16"]):
        e = run(opts + ["--encode"], enc)
        lines = e.stdout.splitlines()
        if (e.returncode != 1 or len(lines) != len(want17) or lines[7] != "117b0000c000" or
                any(ln != "error usage malformed fields" for ln in lines[:4])):
            fail(f"--encode {' '.join(opts)}: exit {e.returncode} {lines}")
    # The asm21k rows for BIT SET / CLR MODE1 (TEST evidence for the Type 18 layout and the MODE1 SREG code).
    g = []
    with G21K.open(newline="") as f:
        for row in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(row) >= 4 and row[2].upper().startswith("BIT ") and " MODE1 " in row[2].upper():
                g.append(row)
    if len(g) < 2:
        fail(f"asm21k BIT MODE1 rows: {len(g)}")
    lines_in = []
    for row in g:
        parts = row[2].rstrip(";").split()
        op = {"SET": "bit_set_mode1", "CLR": "bit_clr_mode1"}[parts[1].upper()]
        lines_in.append(f"{op} always 0 0 0 0 {int(parts[3], 0):x} 0 0 0 0 0 nop 0 0\n")
    ge = run(["--contract", "17", "--encode"], "".join(lines_in))
    if ge.returncode != 0 or ge.stdout.split() != [row[3].lower() for row in g]:
        fail(f"asm21k BIT rows: {ge.stdout.split()} != {[row[3] for row in g]}")
    for bad in (["--contract", "18"], ["--contract", "12"], ["--contract", "x"], ["--contract"]):
        b = run(bad + ["-"], "NOP;\n")
        if b.returncode != 2:
            fail(f"{' '.join(bad)}: exit {b.returncode}")
    print(f"cli: {len(pos)} words in 4 formats, save/restore object, {len(neg)} negatives, 2 placements, "
          f"6 refusing option sets, --encode, {len(g)} asm21k rows, usage")


OPTION_SETS = [
    ["--format", "words"],
    ["--keep-going", "--format", "tsv"],
    ["--keep-going", "--format", "obj"],
]


def check_normal() -> None:
    srcs = []
    for d in ["assembler/tests", "experimental", "integration", "module"]:
        srcs += sorted(p for p in (ROOT / d).rglob("*") if p.suffix in (".s", ".asm") and p.is_file())
    if len(srcs) < 50:
        fail(f"only {len(srcs)} sources found")
    runs = same_default = 0
    for path in srcs:
        for opts in OPTION_SETS:
            a = run(opts + [str(path)])
            b16 = run(["--contract", "16"] + opts + [str(path)])
            b17 = run(["--contract", "17"] + opts + [str(path)])
            runs += 1
            r16 = (b16.returncode, b16.stdout, b16.stderr)
            if (b17.returncode, b17.stdout, b17.stderr) != r16:
                fail(f"{path.relative_to(ROOT)} {' '.join(opts)}: output differs between --contract 16 and 17")
            # Default vs 16 is assembler.v16.normal's check (SZ lines may differ there); count the identical ones.
            same_default += (a.returncode, a.stdout, a.stderr) == r16
    print(f"normal: {len(srcs)} sources x {len(OPTION_SETS)} option sets = {runs} runs, --contract 17 == 16 in all, "
          f"default == 16 == 17 in {same_default}")


def main() -> int:
    if MODE == "cli":
        check_cli()
    elif MODE == "normal":
        check_normal()
    else:
        print(f"unknown mode {MODE}")
        return 2
    for f in failures[:40]:
        print("FAIL", f)
    if failures:
        print(f"{len(failures)} failures")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
