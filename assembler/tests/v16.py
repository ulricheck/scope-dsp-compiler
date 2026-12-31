#!/usr/bin/env python3
"""SHARC Lab assembler lane: contract v0.16 SZ / NOT SZ through the lab-asm command line (D-051).

usage: v16.py <repo root> <lab-asm binary> cli|normal

cli     assembler/V16_SZ_WORDS.tsv through lab-asm: with --contract 16 every accepted row gives its word in
        --format words, tsv, listing and obj (lab.obj.v1), the negative rows are rejected with their
        diagnostics; without --contract (and with 13, 14, 15) every SZ row is rejected with the v0.10
        diagnostic; --contract 16 --encode takes the cond names sz / not_sz, plain --encode does not;
        bad --contract values are usage errors (exit 2).
normal  every repository .s / .asm source (assembler/tests, experimental, integration, module) gives
        byte-identical output (exit status, stdout, stderr) without --contract and with --contract 13, 14,
        15 and 16 in three output modes, except lines whose only error without 16 is the SZ diagnostic.

Python 3.10+, standard library only. Nothing is written.
"""
from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
ASM = sys.argv[2] if len(sys.argv) > 2 else "lab-asm"
MODE = sys.argv[3] if len(sys.argv) > 3 else "cli"
TSV = ROOT / "assembler" / "V16_SZ_WORDS.tsv"
SZ_DIAG = re.compile(r"condition (NOT )?SZ is outside contract v0\.10 \(DOMAIN_V10: the SV/SZ conditions wait for the HV checks\)")

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)


def run(args: list[str], src: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([ASM] + args, input=src, capture_output=True, text=True, timeout=60)


def table() -> list[dict[str, str]]:
    with TSV.open(newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def check_cli() -> None:
    rows = table()
    pos = [r for r in rows if r["word"] != "-"]
    neg = [r for r in rows if r["word"] == "-"]
    if len(pos) < 26 or len(neg) != 2:
        fail(f"table: {len(pos)} accepted, {len(neg)} negative rows")
    src = "".join(r["text"] + "\n" for r in pos)
    want = [r["word"] for r in pos]
    w = run(["--contract", "16", "--format", "words", "-"], src)
    if w.returncode != 0 or w.stdout.split() != want:
        fail(f"--contract 16 words: exit {w.returncode} {w.stderr.strip()[:300]}")
        for r, got in zip(pos, w.stdout.split()):
            if got != r["word"]:
                fail(f"  {r['id']}: {got} != {r['word']}")
    t = run(["--contract", "16", "--format", "tsv", "-"], src)
    got = [ln.split("\t") for ln in t.stdout.splitlines()[1:]]
    if t.returncode != 0 or [g[2] for g in got] != want or [g[3] for g in got] != [r["text"] for r in pos]:
        fail(f"--contract 16 tsv: exit {t.returncode}")
    ls = run(["--contract", "16", "--format", "listing", "-"], src)
    if ls.returncode != 0 or any(wd not in ls.stdout for wd in want):
        fail(f"--contract 16 listing: exit {ls.returncode}")
    obj_src = ".SEGMENT /PM seg_sync;\n.GLOBAL m_sync;\nm_sync:\n" + src + ".ENDSEG;\n"
    o = run(["--contract", "16", "--format", "obj", "-"], obj_src)
    try:
        words = [f"{x:012x}" if isinstance(x, int) else str(x) for x in json.loads(o.stdout)["words"]] if o.returncode == 0 else []
    except (ValueError, KeyError, TypeError) as e:
        words = []
        fail(f"--contract 16 obj: unreadable ({e})")
    if o.returncode != 0 or [x.lower().removeprefix("0x").zfill(12) for x in words] != want:
        fail(f"--contract 16 obj: exit {o.returncode} {o.stderr.strip()[:300]} {words[:3]}")
    # Negative rows, alone, at 16.
    for r in neg:
        n = run(["--contract", "16", "--format", "words", "-"], r["text"] + "\n")
        if n.returncode != 1:
            fail(f"{r['id']}: exit {n.returncode} at --contract 16")
        elif r["id"] == "neg_do_until_sz" and "DOMAIN_V16 s.2" not in n.stderr:
            fail(f"{r['id']}: {n.stderr.strip()}")
        elif r["id"] == "neg_sv" and "condition SV is outside contract v0.10" not in n.stderr:
            fail(f"{r['id']}: {n.stderr.strip()}")
    # Without 16: every row refused with the v0.10 diagnostic, one per line, the same text as before.
    for opts in ([], ["--contract", "13"], ["--contract", "14"], ["--contract", "15"], ["--probe-ext"]):
        d = run(opts + ["--keep-going", "--format", "words", "-"], src)
        errs = [ln for ln in d.stderr.splitlines() if ": error: " in ln]
        if d.returncode != 1 or len(errs) != len(pos) or not all(SZ_DIAG.search(e) for e in errs):
            fail(f"{' '.join(opts) or 'default'}: SZ rows not refused with the v0.10 diagnostic (exit {d.returncode}, "
                 f"{len(errs)} errors)")
        if d.stdout.split() != ["------------"] * len(pos):
            fail(f"{' '.join(opts) or 'default'}: words output {d.stdout.split()[:3]}")
    # --encode: runner fields op cond rn rx ry ireg imm8 delayed ra rs rxa rya cop else count8.
    enc = ("rts sz 0 0 0 0 0 0 0 0 0 0 nop 0 0\n"
           "rts not_sz 0 0 0 0 0 1 0 0 0 0 nop 0 0\n"
           "dm_load_post not_sz 1 0 0 1 0 0 0 0 0 0 nop 0 0 2 none\n"
           "do_until sz 0 0 0 0 10 0 0 0 0 0 nop 0 0\n"
           "rts eq 0 0 0 0 0 0 0 0 0 0 nop 0 0\n")
    e16 = run(["--contract", "16", "--encode"], enc)
    want16 = ["0a1000000000", "0a3004000000", "52b000800000", "error bad_cond", "0a0000000000"]
    lines = e16.stdout.splitlines()
    if e16.returncode != 1 or len(lines) != 5 or any(not ln.startswith(wt) for ln, wt in zip(lines, want16)):
        fail(f"--contract 16 --encode: exit {e16.returncode} {lines}")
    e15 = run(["--encode"], enc)
    lines = e15.stdout.splitlines()
    if (e15.returncode != 1 or len(lines) != 5 or lines[4] != "0a0000000000" or
            any(ln != "error usage malformed fields" for ln in lines[:4])):
        fail(f"--encode without 16: exit {e15.returncode} {lines}")
    for bad in (["--contract", "18"], ["--contract", "12"], ["--contract", "x"], ["--contract"]):
        b = run(bad + ["-"], "NOP;\n")
        if b.returncode != 2:
            fail(f"{' '.join(bad)}: exit {b.returncode}")
    print(f"cli: {len(pos)} words in 4 formats, {len(neg)} negatives, 5 refusing option sets, --encode, usage")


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
    runs = differ = 0
    for path in srcs:
        for opts in OPTION_SETS:
            a = run(opts + [str(path)])
            for c in ("13", "14", "15", "16"):
                b = run(["--contract", c] + opts + [str(path)])
                runs += 1
                if (a.returncode, a.stdout, a.stderr) == (b.returncode, b.stdout, b.stderr):
                    continue
                ea = dict(ln.split(": error: ", 1) for ln in a.stderr.splitlines() if ": error: " in ln)
                eb = dict(ln.split(": error: ", 1) for ln in b.stderr.splitlines() if ": error: " in ln)
                why = [f"{k}: {v}" for k, v in ea.items() if eb.get(k) != v]
                if c == "16" and why and all(k in ea for k in eb) and all(SZ_DIAG.search(w) for w in why):
                    differ += 1
                    continue
                fail(f"{path.relative_to(ROOT)} {' '.join(opts)}: output differs with --contract {c}")
    print(f"normal: {len(srcs)} sources x {len(OPTION_SETS)} option sets x 4 contract values = {runs} runs "
          f"({differ} differ only on SZ lines)")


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
