#!/usr/bin/env python3
"""Compares fixtures/v16_sz_words.tsv (asm21k OBS) with the assembler lane's V16_SZ_WORDS.tsv (lab-asm).

SHARC Lab original code (2026-12-30). Needs only Python 3.10+. D-051 (include/lab/DOMAIN_V16.md s.2).
usage: v16sz_compare.py OURS THEIRS
  OURS    research/g21k/fixtures/v16_sz_words.tsv
  THEIRS  assembler/V16_SZ_WORDS.tsv (columns id form text word; read only)
Rows are joined on id; a joined row must also have the same text. For every `pos` row the
lab-asm word must equal the asm21k word (case-insensitive hex). `neg` rows are reported, never
compared: the contract refuses them whatever asm21k does. Prints one line per row and a summary.
Exit 0 iff every pos row is present in both tables and equal, and both tables have the same id set
for pos/neg rows; 1 otherwise.
"""
import csv
import sys


def rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def compare(ours_path, theirs_path):
    ours = {r["id"]: r for r in rows(ours_path) if r["kind"] in ("pos", "neg")}
    theirs = {r["id"]: r for r in rows(theirs_path)}
    lines, eq, diff, bad = [], 0, 0, []
    for rid in sorted(set(ours) | set(theirs), key=lambda k: (k not in ours, list(ours).index(k) if k in ours else 0, k)):
        o, t = ours.get(rid), theirs.get(rid)
        if o is None or t is None:
            bad.append("%s: only in %s" % (rid, "lab-asm table" if o is None else "asm21k table"))
            continue
        if o["text"] != t["text"]:
            bad.append("%s: text differs: asm21k %r, lab-asm %r" % (rid, o["text"], t["text"]))
            continue
        tw = t.get("word", "").strip().lower()
        if o["kind"] == "neg":
            lines.append("neg    %-16s asm21k %s %s; lab-asm %s  %s" % (
                rid, o["status"], o["word"], tw or "-", o["text"]))
        elif tw == o["word"].lower():
            eq += 1
            lines.append("equal  %-16s %s  %s" % (rid, o["word"], o["text"]))
        else:
            diff += 1
            lines.append("DIFF   %-16s asm21k %s lab-asm %s  %s" % (rid, o["word"], tw or "-", o["text"]))
    npos = sum(r["kind"] == "pos" for r in ours.values())
    lines.append("summary: %d/%d pos rows equal, %d different, %d structural problems" % (eq, npos, diff, len(bad)))
    return lines + bad, diff == 0 and not bad and eq == npos


def main(argv):
    if len(argv) != 2:
        sys.stderr.write(__doc__)
        return 2
    lines, ok = compare(*argv)
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
