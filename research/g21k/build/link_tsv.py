#!/usr/bin/env python3
"""Pair object words with the words of the ld21k executable linked at BASE.
SHARC Lab original (2026-12-26).
usage: link_tsv.py WORDS.tsv OUTDIR BASE LINKED.tsv
Checks that the executable PM section starts at BASE and has as many words as the object,
and that every word without a relocation is unchanged by linking."""
import csv, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coff21k
words, outdir, base, dst = sys.argv[1], sys.argv[2], int(sys.argv[3], 0), sys.argv[4]
rows = list(csv.DictReader(open(words, encoding="utf-8"), delimiter="\t"))
relocs = {(r["source"], r["line"]) for r in csv.DictReader(open(os.path.join(outdir, "relocs.tsv"), encoding="utf-8"), delimiter="\t")}
by = {}
for r in rows:
    by.setdefault(r["source"], []).append(r)
out = []
for src, rs in by.items():
    exe = coff21k.parse(open(os.path.join(outdir, src[:-4] + ".exe"), "rb").read())
    pm = [s for s in exe["sections"] if s["flags"] & coff21k.SECTION_PM and s["size"]]
    if len(pm) != 1 or pm[0]["vaddr"] != base:
        raise SystemExit("%s: PM section not at 0x%x" % (src, base))
    ws = coff21k.pm_words(pm[0])
    if len(ws) != len(rs):
        raise SystemExit("%s: linked word count %d != %d" % (src, len(ws), len(rs)))
    for i, (r, w) in enumerate(zip(rs, ws)):
        lw = "%012x" % w
        if (src, r["line"]) not in relocs and lw != r["word"]:
            raise SystemExit("%s:%s unrelocated word changed by linking" % (src, r["line"]))
        out.append((src, r["line"], "%06x" % (base + i), r["text"], lw))
with open(dst, "w", encoding="utf-8", newline="\n") as f:
    f.write("source\tline\tpm_addr\ttext\tword\n")
    for o in out:
        f.write("\t".join(o) + "\n")
print("linked rows=%d" % len(out))
