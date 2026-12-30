#!/usr/bin/env python3
"""Builds fixtures/v16_sz_words.tsv (D-051 SZ / NOT SZ, asm21k OBS words) from reloc_table.sh output.

SHARC Lab original code (2026-12-30). Needs only Python 3.10+.
usage: v16sz_tsv.py RUN_DIR OUT_TSV
  RUN_DIR  OUT_DIR of build/reloc_table.sh over fixtures/v16sz (reloc_status/words/relocs.tsv)
Columns (tab separated, one header line, rows in build/gen_v16sz.py ROWS order):
  id kind text asm_text status warnings message word reloc cond
  status/warnings/message as reloc_status.tsv; word = the one PM object word (12 hex) or '-';
  reloc = '<r_name> <symbol>' of a relocation on it or '-'; cond = COND bits 37:33 of the word as
  two hex digits (the field position of Types 2, 3, 6, 8, 9, 11 and 13: TR pp. A-31..A-60) or '-'.
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_v16sz  # noqa: E402

COLS = ("id", "kind", "text", "asm_text", "status", "warnings", "message", "word", "reloc", "cond")


def rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def build(run):
    st = {r["source"]: r for r in rows(os.path.join(run, "reloc_status.tsv"))}
    words = {}
    for r in rows(os.path.join(run, "reloc_words.tsv")):
        words.setdefault(r["source"], []).append(r)
    rel = {(r["source"], r["index"]): "%s %s" % (r["r_name"], r["symbol"])
           for r in rows(os.path.join(run, "reloc_relocs.tsv"))}
    out = []
    for rid, kind, text in gen_v16sz.ROWS:
        s = st[rid]
        w = words.get(rid, [])
        if s["status"] == "ok" and (len(w) != 1 or w[0]["space"] != "pm"):
            raise SystemExit("%s: %d words, expected one PM word" % (rid, len(w)))
        word = w[0]["word"] if w else "-"
        out.append(dict(id=rid, kind=kind, text=text, asm_text=gen_v16sz.asm_text(rid, text),
                        status=s["status"], warnings=s["warnings"], message=s["message"], word=word,
                        reloc=rel.get((rid, w[0]["index"]), "-") if w else "-",
                        cond="%02x" % ((int(word, 16) >> 33) & 0x1F) if w else "-"))
    return out


def main(argv):
    if len(argv) != 2:
        sys.stderr.write(__doc__)
        return 2
    with open(argv[1], "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(COLS) + "\n")
        for r in build(argv[0]):
            f.write("\t".join(r[c] for c in COLS) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
