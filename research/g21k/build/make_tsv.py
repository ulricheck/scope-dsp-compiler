#!/usr/bin/env python3
"""Build fixtures/asm21k_words.tsv from assembled fixture objects.

SHARC Lab original code (2026-12-26).

Inputs (all produced by assemble_fixtures.sh):
  FIXDIR/*.asm            original synthetic sources, one instruction per line
  OUTDIR/<stem>.obj       a21000 object (COFF, read with coff21k.py)
  OUTDIR/<stem>.lst       a21000 listing (0-based line numbers)
  OUTDIR/<stem>.cdump     cdump text output

For every fixture the script checks three independent views agree:
  1. instruction lines in the .asm (comment/directive/label lines skipped),
  2. PM words from the object (our own COFF reader),
  3. 'Section Data' words printed by g21k cdump, and the listing's
     address/word/line columns (the listing shows 0 in relocated address fields,
     so relocated rows are compared on the object/cdump words only).
Any disagreement is a hard error.

Outputs:
  asm21k_words.tsv   source, line, text, word          (word = object word)
  asm21k_relocs.tsv  source, line, text, word, r_type  (rows with a relocation)
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coff21k  # noqa: E402

LST_RE = re.compile(r"^([0-9a-f]{6})  ([0-9a-f]{12}) +(\d+)  ")


def instruction_lines(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for n, raw in enumerate(f, 1):
            text = raw.split("!", 1)[0].strip()
            if not text or text.startswith(".") or text.endswith(":"):
                continue
            if "\t" in text:
                raise SystemExit("%s:%d: tab in instruction text" % (path, n))
            rows.append((n, text))
    return rows


def cdump_words(path):
    words, on = [], False
    with open(path, encoding="latin-1") as f:
        for line in f:
            if line.startswith("Section Data"):
                on = True
                continue
            if on and line.startswith("Relocation Information"):
                break
            if on and not line.startswith("section:"):
                words += [int(t, 16) for t in line.split()]
    return words


RELADDR6 = 0x3F << 27


def short_pcrel_pending(lw, w):
    """True if the listing word is the object word with a 6-bit PC-relative field still 0.

    2026-12-27 (contract v0.6, OBS): for Type 9 PC-relative (000 01001) and Type 10
    (111) words whose RELADDR (bits 32:27) is a label, a21000 lists the word with
    RELADDR = 0 and writes the resolved field into the object without a relocation
    entry. Only that field may differ.
    """
    return (w >> 40 == 0x09 or w >> 45 == 0b111) and lw & RELADDR6 == 0 and (lw ^ w) & ~RELADDR6 == 0


def listing(path):
    out = []
    with open(path, encoding="latin-1") as f:
        for line in f:
            m = LST_RE.match(line)
            if m:
                out.append((int(m.group(1), 16), int(m.group(2), 16), int(m.group(3)) + 1))
    return out


def main(fixdir, outdir, tsv, reloc_tsv):
    rows, rrows = [], []
    for name in sorted(os.listdir(fixdir)):
        if not name.endswith(".asm"):
            continue
        stem = name[:-4]
        src = instruction_lines(os.path.join(fixdir, name))
        obj = coff21k.parse(open(os.path.join(outdir, stem + ".obj"), "rb").read())
        pm = [s for s in obj["sections"] if s["flags"] & coff21k.SECTION_PM]
        if len(pm) != 1:
            raise SystemExit("%s: expected exactly one PM section, got %d" % (stem, len(pm)))
        words = coff21k.pm_words(pm[0])
        relocs = {v: t for v, _sym, t in pm[0]["relocs"]}
        cd = cdump_words(os.path.join(outdir, stem + ".cdump"))
        lst = listing(os.path.join(outdir, stem + ".lst"))
        if not (len(src) == len(words) == len(cd) == len(lst)):
            raise SystemExit("%s: count mismatch src=%d obj=%d cdump=%d lst=%d"
                             % (stem, len(src), len(words), len(cd), len(lst)))
        for i, ((line, text), w, c, (addr, lw, lline)) in enumerate(zip(src, words, cd, lst)):
            if w != c:
                raise SystemExit("%s:%d object %012x != cdump %012x" % (stem, line, w, c))
            if addr != i or lline != line:
                raise SystemExit("%s:%d listing addr/line %d/%d mismatch" % (stem, line, addr, lline))
            if i in relocs:
                rrows.append((name, line, text, "%012x" % w, relocs[i]))
            elif lw != w and not short_pcrel_pending(lw, w):
                raise SystemExit("%s:%d listing %012x != object %012x" % (stem, line, lw, w))
            rows.append((name, line, text, "%012x" % w))
    with open(tsv, "w", encoding="utf-8", newline="\n") as f:
        f.write("source\tline\ttext\tword\n")
        for r in rows:
            f.write("%s\t%d\t%s\t%s\n" % r)
    with open(reloc_tsv, "w", encoding="utf-8", newline="\n") as f:
        f.write("source\tline\ttext\tword\tr_type\n")
        for r in rrows:
            f.write("%s\t%d\t%s\t%s\t%d\n" % r)
    print("rows=%d relocated=%d" % (len(rows), len(rrows)))


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("usage: make_tsv.py FIXDIR OUTDIR WORDS.tsv RELOCS.tsv")
    main(*sys.argv[1:])
