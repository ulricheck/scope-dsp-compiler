#!/usr/bin/env python3
"""Builds fixtures/v17_mode1_words.tsv (D-053 contract v0.17 MODE1 forms, asm21k OBS words).

SHARC Lab original code (2026-12-31). Needs only Python 3.10+.
usage: v17mode1_tsv.py RUN_DIR OUT_TSV
  RUN_DIR  OUT_DIR of build/reloc_table.sh over fixtures/v17mode1 (reloc_status/words/relocs.tsv)
Columns (tab separated, one header line, rows in build/gen_v17mode1.py ROWS order):
  id kind text status warnings message word type bop b36 reg reg_name imm tr_word tr_agree
  status/warnings/message as reloc_status.tsv; word = the one PM object word (12 hex);
  TR-only decode of the word (bit positions read from the ADSP-21065L Technical Reference):
    Type 18 (TR pp. A-71/A-72): 47:45 000 | 44:40 10100 | 39:37 BOP | 36 blank | 35:32 SREG | 31:0 DATA
            type T18, bop = BOP (TR p. A-19: 000 Set, 001 Clear, 010 Toggle, 100 Test, 101 XOR),
            b36 = bit 36, reg = SREG (1 hex digit), reg_name = the column-0111 register of TR
            Table A-9 with that low nibble, imm = DATA
    Type 14/15/17 (TR pp. A-63, A-65/A-66, A-69): type, reg = UREG (2 hex), reg_name from Table A-9,
            imm = ADDR/DATA; bop and b36 '-'. The decode of these is build/v11_mode1.py's.
  tr_word = the word build/tr_check.py (the lane's TR-only encoder) builds from the text;
  tr_agree = agree | DISAGREE.
No relocation is expected (every operand is a number); a row with one is an error.
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_v17mode1  # noqa: E402
import v11_mode1  # noqa: E402

COLS = ("id kind text status warnings message word type bop b36 reg reg_name imm tr_word tr_agree").split()


def rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def decode(w):
    b = v11_mode1.bits
    if b(w, 47, 40) == 0x14:
        s = b(w, 35, 32)
        return dict(type="T18", bop="%d%d%d" % (b(w, 39, 39), b(w, 38, 38), b(w, 37, 37)),
                    b36=str(b(w, 36, 36)), reg="%x" % s, reg_name=v11_mode1.a9_name(0x70 | s),
                    imm="%08x" % b(w, 31, 0))
    d = v11_mode1.decode(w)
    return dict(type=d["type"], bop="-", b36="-", reg=d["ureg"], reg_name=d["ureg_name"], imm=d["imm"])


def build(run):
    st = {r["source"]: r for r in rows(os.path.join(run, "reloc_status.tsv"))}
    words = {}
    for r in rows(os.path.join(run, "reloc_words.tsv")):
        words.setdefault(r["source"], []).append(r)
    rel = {r["source"] for r in rows(os.path.join(run, "reloc_relocs.tsv"))}
    out = []
    for rid, kind, text in gen_v17mode1.ROWS:
        s = st[rid]
        w = words.get(rid, [])
        if s["status"] != "ok" or len(w) != 1 or w[0]["space"] != "pm" or rid in rel:
            raise SystemExit("%s: status %s, %d words, reloc %s: expected one clean PM word"
                             % (rid, s["status"], len(w), rid in rel))
        word = w[0]["word"]
        trw, why = v11_mode1.tr_word(text, 0x9000)
        if trw is None:
            raise SystemExit("%s: no TR word (%s)" % (rid, why))
        trw = "%012x" % trw
        r = dict(id=rid, kind=kind, text=text, status=s["status"], warnings=s["warnings"],
                 message=s["message"], word=word, tr_word=trw,
                 tr_agree="agree" if trw == word.lower() else "DISAGREE")
        r.update(decode(int(word, 16)))
        out.append(r)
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
