#!/usr/bin/env python3
"""module.encoder.g21k: encoder vs historical asm21k output (external reference, D-018).

Reads research/g21k/fixtures/asm21k_words.tsv (columns source, line, text,
word). Rows whose source text is exactly one of the five contract v0.2 forms
with a numeric operand are mapped to a logical instruction by this lane's own
strict parser, encoded with lab_module_encode and compared with asm21k's word.
Rows with labels, other forms or modifiers are out of scope and only counted.
g21k divergences listed in D-018 (e.g. the silent (SSF) default) cannot reach
this subset: only an explicit "(SSFR)" is accepted for mul_ssfr.
Exit 77 when the fixture is absent (older base).
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

NUM = r"(0x[0-9A-Fa-f]+|\d+)"
FORMS = [
    ("mul_f32", re.compile(r"F(\d+) = F(\d+) \* F(\d+);")),
    ("mul_ssfr", re.compile(r"R(\d+) = R(\d+) \* R(\d+) \(SSFR\);")),
    ("dm_load", re.compile(rf"R(\d+) = DM\({NUM}, I([0-7])\);")),
    ("dm_store", re.compile(rf"DM\({NUM}, I([0-7])\) = R(\d+);")),
    ("jump", re.compile(rf"JUMP {NUM} \(DB\);")),
]


def to_row(op, m):
    g = m.groups()
    if op in ("mul_f32", "mul_ssfr"):
        return (op, g[0], g[1], g[2], "-", "-", 0)
    if op == "dm_load":
        return (op, g[0], "-", "-", g[2], f"{int(g[1], 0):08x}", 0)
    if op == "dm_store":
        return (op, g[2], "-", "-", g[1], f"{int(g[0], 0):08x}", 0)
    return (op, "-", "-", "-", "-", f"{int(g[0], 0):08x}", 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--encode", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    path = os.path.join(a.root, "research/g21k/fixtures/asm21k_words.tsv")
    if not os.path.exists(path):
        print("SKIP: research/g21k/fixtures/asm21k_words.tsv not on this base")
        return 77
    rows, words, texts, skipped = [], [], [], 0
    with open(path, encoding="utf-8") as fh:
        if fh.readline().rstrip("\n") != "source\tline\ttext\tword":
            print("FAIL: unexpected header")
            return 1
        for line in fh:
            src, ln, text, word = line.rstrip("\n").split("\t")
            for op, rx in FORMS:
                m = rx.fullmatch(text.strip())
                if m:
                    rows.append(to_row(op, m))
                    words.append(word)
                    texts.append(f"{src}:{ln} {text}")
                    break
            else:
                skipped += 1
    os.makedirs(a.work, exist_ok=True)
    k = os.path.join(a.work, "g21k.kernel.tsv")
    with open(k, "w", encoding="utf-8") as fh:
        fh.write("idx\top\trn\trx\try\tireg\timm\tdelayed\treloc\tsymbol\tsource\n")
        for i, r in enumerate(rows):
            fh.write(f"{i}\t" + "\t".join(str(x) for x in r) + "\t-\t-\t-\n")
    res = subprocess.run([a.encode, k], capture_output=True, text=True)
    if res.returncode:
        print("FAIL: encoder rejected a row:", res.stderr.strip())
        return 1
    got = [ln.split("\t")[1] for ln in res.stdout.splitlines()[1:]]
    bad = [(t, w, g) for t, w, g in zip(texts, words, got, strict=True) if w != g]
    per = {}
    for r in rows:
        per[r[0]] = per.get(r[0], 0) + 1
    print(f"asm21k agreements: {len(rows) - len(bad)}/{len(rows)} in-scope rows {per}; {skipped} rows out of scope")
    for t, w, g in bad[:10]:
        print(f"FAIL: {t}: asm21k {w} encoder {g}")
    if len(rows) < 20:
        print("FAIL: too few in-scope rows; fixture format changed?")
        return 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
