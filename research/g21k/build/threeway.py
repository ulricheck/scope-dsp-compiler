#!/usr/bin/env python3
"""Three-way word extraction for one reloc_table.sh work directory: the object word (our COFF
reader, build/reloc_coff.py), the g21k cdump word and the a21000 listing word, per PM word.

SHARC Lab original code (2026-12-30). OBS of asm21k; no TR input.
usage: threeway.py WORK_DIR STATUS.tsv OUT.tsv
OUT.tsv: source section index object cdump listing agree
  agree = agree if the three are equal, else DIFFERS. Only sources with status ok.
Exit 1 if any row DIFFERS or a word is missing from a view.
"""
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reloc_coff  # noqa: E402


def cdump_words(path):
    with open(path, encoding="latin-1") as f:
        txt = f.read()
    sd = txt.split("Section Data", 1)[1].split("Relocation Information", 1)[0]
    blocks = re.split(r"section: '(\w+)'", sd)
    return {blocks[k]: [int(t, 16) for t in blocks[k + 1].split()] for k in range(1, len(blocks), 2)}


def listing_words(path):
    """(section, index) -> word for 12-hex rows of an a21000 listing (PM)."""
    out, seg = {}, None
    with open(path, encoding="latin-1") as f:
        for ln in f:
            ln = ln.rstrip("\n")
            m = re.match(r"^\s*(?:[0-9a-f]{6}\s+\S*\s+)?(\d+)  (.*)$", ln)
            if m:
                s = reloc_coff.LST_SEG.search(m.group(2))
                if s:
                    seg = s.group(2)
            m = reloc_coff.LST_ROW.match(ln)
            if m and m.group(2) and len(m.group(2)) == 12 and seg:
                out[(seg, int(m.group(1), 16))] = int(m.group(2), 16)
    return out


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(__doc__)
        return 2
    work = argv[0]
    with open(argv[1], encoding="utf-8", newline="") as f:
        status = list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
    rows, bad = [], 0
    for st in status:
        if st["status"] != "ok":
            continue
        src = st["source"]
        obj = reloc_coff.read_coff(os.path.join(work, src + ".obj"))
        cd = cdump_words(os.path.join(work, src + ".cdump"))
        ls = listing_words(os.path.join(work, src + ".lst"))
        for s in obj["secs"]:
            if s["space"] != "pm":
                continue
            cw = cd.get(s["name"], [])
            for idx, w in enumerate(s["words"]):
                c = cw[idx] if idx < len(cw) else None
                lw = ls.get((s["name"], idx))
                ok = c == w and lw == w
                bad += not ok
                rows.append((src, s["name"], str(idx), "%012x" % w, "-" if c is None else "%012x" % c,
                             "-" if lw is None else "%012x" % lw, "agree" if ok else "DIFFERS"))
    with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
        f.write("source\tsection\tindex\tobject\tcdump\tlisting\tagree\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    sys.stderr.write("threeway: %d words, %d agree, %d differ\n" % (len(rows), len(rows) - bad, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
