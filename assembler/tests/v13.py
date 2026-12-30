#!/usr/bin/env python3
"""SHARC Lab assembler lane: contract v0.13 (D-042, include/lab/DOMAIN_V13.md s.2), command-line checks.

usage: v13.py <repo root> <lab-asm binary> fixture|corpus|cli

fixture  tests/probe_ext_expected.tsv without --probe-ext: every P2-P4 row, and every P5 row whose loop body
         has at least 3 instructions, gives the same word in --format words, listing, tsv, with --object, with
         --base 0 and in --format obj; every P1 row and every shorter P5 row is rejected (exit 1).
corpus   the g21k probe corpus (research/g21k/fixtures/probe_ext/*.s and probe_ext_*.tsv, asm21k OBS), placed
         like integration.probeext.asm (seg_sync at 0x9000, _out0 = 0xC010, ret_sync = 0x8192). Without
         --probe-ext, a source is either rejected, or accepted with exactly the words it gets with the option;
         an accepted source equals the asm21k linked words (TR word where the departure table says
         VALUE-DIFFERS), and is never one the TR or asm21k excludes. A rejection must name P1, a short DO
         UNTIL, or one of the forms lab-asm leaves out with the option too. Counts are pinned. Exit 77 (SKIP)
         without the corpus.
cli      lab-asm --encode with the lab::v13 names: modify, do_until, conditional dm_*_post and jump_pc6 with
         a cop give the TR words; the v0.13 rejections give their error class.

TR rev 2.0 fields (assembler/ENCODING.md): Type 9 p. A-50, Type 7 p. A-42, Type 3 p. A-34, Type 13 p. A-60;
COND/TERM codes UM Table 3-4. Python 3.10+, standard library only.
"""
from __future__ import annotations

import collections
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
ASM = sys.argv[2] if len(sys.argv) > 2 else "lab-asm"
MODE = sys.argv[3] if len(sys.argv) > 3 else "fixture"
TSV = ROOT / "assembler" / "tests" / "probe_ext_expected.tsv"
FX = ROOT / "research" / "g21k" / "fixtures"

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)


def run(args: list[str], src: str | None = None, path: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run([ASM] + args + [str(path) if path else "-"], input=src, capture_output=True, text=True,
                          timeout=60)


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
    return json.loads(p.stdout)["words"][0]


def p5_rel(word: str) -> int:
    rel = int(word, 16) & 0xFFFFFF
    return rel - (1 << 24) if rel & 0x800000 else rel


def check_fixture() -> None:
    with TSV.open(newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
    count = collections.Counter()
    for r in rows:
        form = r["id"][:2]
        src = source(r["text"])
        contract = form in ("p2", "p3", "p4") or (form == "p5" and p5_rel(r["word"]) >= 3)
        if not contract:
            p = run(["--format", "words"], src)
            if p.returncode != 1 or p.stdout:
                fail(f"{r['id']}: {r['text']!r} accepted without --probe-ext")
            want = "is not in the contract" if form == "p1" else "at least 3 instructions"
            if want not in p.stderr:
                fail(f"{r['id']}: diagnostic {p.stderr.strip()!r}, want {want!r}")
            count[f"{form} rejected"] += 1
            continue
        for args, fmt in [([], "words"), ([], "listing"), (["--keep-going"], "tsv"), (["--object"], "words"),
                          (["--base", "0"], "words")]:
            w = first_word(args, src, fmt)
            if w != r["word"]:
                fail(f"{r['id']}: {r['text']!r} {' '.join(args)} --format {fmt}: lab-asm {w}, want {r['word']}")
        w = first_word([], ".SEGMENT /PM seg_sync;\n.GLOBAL sync;\nsync:\n" + src + ".ENDSEG;\n", "obj")
        if w != r["word"]:
            fail(f"{r['id']}: --format obj: lab-asm {w}, want {r['word']}")
        count[f"{form} same word"] += 1
    want = {"p1 rejected": 80, "p2 same word": 14, "p3 same word": 10, "p4 same word": 16, "p5 same word": 4,
            "p5 rejected": 3}
    if dict(count) != want:
        fail(f"counts {dict(count)}, pinned {want}")
    print("fixture: " + ", ".join(f"{k} {v}" for k, v in sorted(count.items())) + " (x 6 output variants)")


# integration.probeext.asm placement and reject classes (coordinator's check, read-only here).
ARGS = ["--base", "0x9000", "--extern", "_out0=0xC010", "--extern", "ret_sync=0x8192", "--format", "words"]
REJECT_CLASSES = {"ACCEPTED-TR-EXCLUDES", "ACCEPTED-UNDEFINED", "LINK-FAIL", "HANG", "agree-reject"}
# Rejection diagnostics allowed without --probe-ext: P1, a short DO UNTIL, and the forms left out with the
# option as well (asm21k accepts them; lab-asm is narrower, PROBE-EXT.md / DOMAIN_V13).
ALLOWED = [
    ("P1", re.compile(r"store of (ASTAT|STKY|CURLCNTR|LCNTR|IRPTL|IMASK|IMASKP) is not in the contract", re.I)),
    ("short DO UNTIL", re.compile(r"at least 3 instructions \(end label >= DO address \+ 3, DOMAIN_V13 B4\)")),
]
# Pinned after review of every source (HANDOFF.md, v0.13 section).
PINNED = {"accepted, equal to asm21k": 27, "rejected: P1": 17, "rejected: short DO UNTIL": 8,
          "rejected with and without --probe-ext": 56}


def tsv(name: str) -> list[dict[str, str]]:
    lines = (FX / name).read_text().splitlines()
    head = lines[0].split("\t")
    return [dict(zip(head, ln.split("\t"))) for ln in lines[1:] if ln]


def check_corpus() -> int:
    srcs = sorted((FX / "probe_ext").glob("*.s")) if (FX / "probe_ext").is_dir() else []
    if not srcs or not (FX / "probe_ext_status.tsv").is_file():
        print("SKIP corpus: research/g21k/fixtures/probe_ext is not in this tree")
        return 77
    status = {r["source"]: r for r in tsv("probe_ext_status.tsv")}
    linked = collections.defaultdict(list)
    for r in tsv("probe_ext_linked.tsv"):
        if r["section"] == "seg_sync":
            linked[r["source"]].append((int(r["index"]), r["word"]))
    line_index = {(r["source"], r["line"]): int(r["index"]) for r in tsv("probe_ext_words.tsv") if r["section"] == "seg_sync"}
    dep = collections.defaultdict(list)
    for r in tsv("probe_ext_departures.tsv"):
        dep[r["source"]].append(r)
    count = collections.Counter()
    other: list[str] = []
    for src in srcs:
        k = src.stem
        st = status.get(k)
        if st is None:
            fail(f"{k}: no asm21k status row")
            continue
        plain = run(ARGS, path=src)
        ext = run(["--probe-ext"] + ARGS, path=src)
        rows = dep.get(k, [])
        must_reject = (st["status"] != "ok" or st["link"] != "ok"
                       or any(r["class"] in REJECT_CLASSES or r["tr_status"] != "word" for r in rows))
        if plain.returncode == 0:
            got = plain.stdout.split()
            if ext.returncode != 0 or ext.stdout.split() != got:
                fail(f"{k}: accepted without --probe-ext, but the words differ with it")
            if must_reject:
                fail(f"{k}: accepted without --probe-ext, but the TR excludes it or asm21k did not link it")
                continue
            want = [w for _, w in sorted(linked[k])]
            for r in rows:
                if r["class"] == "VALUE-DIFFERS":
                    want[line_index[(k, r["line"])]] = r["tr_word"]
                    count["TR word over asm21k"] += 1
            if got != want:
                diff = next(i for i, (a, b) in enumerate(zip(got + ["-"] * len(want), want + ["-"] * len(got))) if a != b)
                fail(f"{k}: word {diff}: lab-asm {got[diff] if diff < len(got) else '-'}, "
                     f"asm21k/TR {want[diff] if diff < len(want) else '-'}")
            else:
                count["accepted, equal to asm21k"] += 1
                count["equal words"] += len(got)
            continue
        if plain.returncode != 1 or plain.stdout:
            fail(f"{k}: exit {plain.returncode} without --probe-ext")
            continue
        msgs = [ln.split(": error: ", 1)[1] for ln in plain.stderr.splitlines() if ": error: " in ln]
        if ext.returncode != 0:
            # Rejected with the option too: lab-asm leaves the form out (or the TR / asm21k exclude it).
            ext_msgs = [ln.split(": error: ", 1)[1] for ln in ext.stderr.splitlines() if ": error: " in ln]
            if ext_msgs != msgs and not all(any(p.search(m) for _, p in ALLOWED) for m in msgs if m not in ext_msgs):
                fail(f"{k}: rejected both ways, but with different diagnostics: {msgs[:1]} / {ext_msgs[:1]}")
            count["rejected with and without --probe-ext"] += 1
            other.append(f"{k}: {msgs[0][:100] if msgs else '?'}")
            continue
        # Accepted only with the option: every diagnostic must be P1 or a short DO UNTIL.
        kinds = set()
        for m in msgs:
            hit = next((name for name, p in ALLOWED if p.search(m)), None)
            if hit is None:
                fail(f"{k}: needs --probe-ext for a v0.13 form: {m[:160]}")
                continue
            kinds.add("P1" if hit.startswith("P1") else hit)
        if kinds:
            count["rejected: " + "+".join(sorted(kinds))] += 1
    for k, v in PINNED.items():
        if count[k] != v:
            fail(f"pinned {k!r} = {v}, got {count[k]}")
    print(f"corpus: {len(srcs)} sources; " + ", ".join(f"{k} {v}" for k, v in sorted(count.items())))
    for o in other:
        print("  rejected both ways: " + o)
    return 0


def check_cli() -> None:
    f = "{op} {cond} {rn} {rx} {ry} {ireg} {imm:x} 0 0 0 0 0 {cop} 0 0 {mreg} none"
    lines = [
        (f.format(op="modify", cond="always", rn=0, rx=0, ry=0, ireg=1, imm=0, cop="nop", mreg=2), "043e50000000"),
        (f.format(op="modify", cond="always", rn=0, rx=0, ry=0, ireg=7, imm=0, cop="nop", mreg=0), "043fc0000000"),
        (f.format(op="do_until", cond="ge", rn=0, rx=0, ry=0, ireg=0, imm=3, cop="nop", mreg=0), "0e2200000003"),
        (f.format(op="dm_load_post", cond="ne", rn=3, rx=0, ry=0, ireg=1, imm=0, cop="nop", mreg=2), "52a001800000"),
        (f.format(op="dm_store_post", cond="lt", rn=15, rx=0, ry=0, ireg=7, imm=0, cop="nop", mreg=7), "5fc287800000"),
        (f.format(op="jump_pc6", cond="eq", rn=1, rx=2, ry=3, ireg=0, imm=3, cop="add_i32", mreg=0), "090018001123"),
        (f.format(op="jump_pc6", cond="always", rn=1, rx=2, ry=3, ireg=0, imm=3, cop="add_i32", mreg=0), "093e18001123"),
    ]
    p = subprocess.run([ASM, "--encode"], input="\n".join(t for t, _ in lines) + "\n", capture_output=True, text=True)
    if p.returncode != 0 or p.stdout.split() != [w for _, w in lines]:
        fail(f"--encode v13: exit {p.returncode} {p.stdout.split()} want {[w for _, w in lines]}")
    bad = [
        (f.format(op="modify", cond="eq", rn=0, rx=0, ry=0, ireg=1, imm=0, cop="nop", mreg=2), "bad_cond"),
        (f.format(op="modify", cond="always", rn=0, rx=0, ry=0, ireg=8, imm=0, cop="nop", mreg=2), "bad_register"),
        (f.format(op="modify", cond="always", rn=0, rx=0, ry=0, ireg=1, imm=5, cop="nop", mreg=2), "bad_field"),
        (f.format(op="do_until", cond="always", rn=0, rx=0, ry=0, ireg=0, imm=3, cop="nop", mreg=0), "bad_cond"),
        (f.format(op="do_until", cond="eq", rn=0, rx=0, ry=0, ireg=0, imm=0x1000000, cop="nop", mreg=0), "bad_range"),
        (f.format(op="dm_load_pre", cond="ne", rn=3, rx=0, ry=0, ireg=1, imm=0, cop="nop", mreg=2), "bad_cond"),
        (f.format(op="call_pc6", cond="eq", rn=1, rx=2, ry=3, ireg=0, imm=3, cop="add_i32", mreg=0), "bad_else"),
        (f.format(op="rts", cond="eq", rn=1, rx=2, ry=3, ireg=0, imm=0, cop="add_i32", mreg=0), "bad_else"),
        (f.format(op="rts", cond="always", rn=0, rx=0, ry=0, ireg=0, imm=0, cop="modify", mreg=0), "bad_cop"),
    ]
    p = subprocess.run([ASM, "--encode"], input="\n".join(t for t, _ in bad) + "\n", capture_output=True, text=True)
    got = [ln.split()[1] if ln.startswith("error ") else ln for ln in p.stdout.splitlines()]
    if p.returncode != 1 or got != [e for _, e in bad]:
        fail(f"--encode v13 rejections: exit {p.returncode} {got}")
    # A DB variant of B1 through --encode: the 15-field form has delayed in column 8.
    p = subprocess.run([ASM, "--encode"], input="jump_pc6 eq 1 2 3 0 3 1 0 0 0 0 add_i32 0 0\n", capture_output=True, text=True)
    if p.returncode != 1 or not p.stdout.startswith("error bad_else"):
        fail(f"--encode B1 (DB): {p.stdout!r}")
    print(f"cli: {len(lines)} words, {len(bad) + 1} rejections")


def main() -> int:
    if MODE == "corpus":
        rc = check_corpus()
        if rc == 77:
            return 77
    else:
        {"fixture": check_fixture, "cli": check_cli}[MODE]()
    for f in failures[:40]:
        print("FAIL", f)
    if failures:
        print(f"{len(failures)} failures")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
