#!/usr/bin/env python3
"""SHARC Lab assembler lane (D-028): acceptance checks of lab-asm against the g21k fixtures.

usage: check.py <repo root> <lab-asm binary> corpus|reject|kernels

corpus   every research/g21k/fixtures corpus table (words = unlinked object, linked = PM 0x9000):
         an accepted statement must reproduce the asm21k word bit for bit; the accepted/rejected
         counts per table are pinned (each rejection was reviewed as outside contract v0.8).
reject   every row of asm21k_reject{,_v4..v8}.tsv as a probe "<text> / neg_end: NOP;" at 0x9000:
         expected rejections are rejected, accepted rows equal the TR word.
kernels  V4..V8 kernel .asm files and integration/kernels V*-KERNELS.md listings, the 11 A8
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
    "v1 words": (268, 102), "v1 linked": (268, 102), "v4 words": (57, 57),
    "v5 words": (76, 76), "v5 linked": (76, 76), "v6 words": (126, 126), "v6 linked": (126, 126),
    "v7 words": (176, 176), "v7 linked": (176, 176),
    # v8: the 44 rejected rows are the conditional branch + parallel compute (no ELSE) probes, HV-par.
    "v8 words": (695, 651), "v8 linked": (695, 651),
}
RELOCS = ["asm21k_relocs.tsv", "asm21k_relocs_v5.tsv", "asm21k_relocs_v6.tsv", "asm21k_relocs_v7.tsv", "asm21k_relocs_v8.tsv"]


def check_corpus(verbose: bool) -> None:
    cache: dict[tuple[str, bool], dict[int, dict[str, str]]] = {}
    total_acc = total_rows = 0
    for label, table, obj, has_addr in CORPUS:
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
    for table in RELOCS:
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
                 "asm21k_reject_v7.tsv", "asm21k_reject_v8.tsv"]
# asm21k_reject.tsv (v1) has no TR word column; accepted rows there are pinned to the TR word
# worked out by hand (TR p. B-101 / Table B-10: 1 011000 FM=0000 FA=0100 11 11 11 11).
V1_ACCEPT = {"F0 = F3 * F7, F4 = F11 + F15;": "013e005804ff"}
# Pinned (rows, accepted) per table after review of every row (see HANDOFF.md).
REJECT_PINNED = {"asm21k_reject.tsv": (12, 1), "asm21k_reject_v4.tsv": (66, 10), "asm21k_reject_v5.tsv": (45, 9),
                 "asm21k_reject_v6.tsv": (60, 2), "asm21k_reject_v7.tsv": (56, 7), "asm21k_reject_v8.tsv": (85, 14)}


def check_reject(verbose: bool) -> None:
    for table in REJECT_TABLES:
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
        if REJECT_PINNED.get(table) != (total, n["accepted"]):
            fail(f"{table}: pinned (rows, accepted) {REJECT_PINNED.get(table)}, got {(total, n['accepted'])}")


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
    # 1. g21k kernel sources and V*-KERNELS.md listings vs v4..v8_words.tsv (linked at 0x9000).
    for v in (4, 5, 6, 7, 8):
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


def main() -> int:
    verbose = "-v" in sys.argv[4:]
    {"corpus": check_corpus, "reject": check_reject, "kernels": check_kernels}[MODE](verbose)
    for f in failures[:60]:
        print("FAIL", f)
    if failures:
        print(f"{len(failures)} failure(s)")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
