#!/usr/bin/env python3
"""Contract v0.11 (D-033) MODE1 stores: TR-only field decode of the asm21k words.

SHARC Lab original code (2026-12-28). It reads only the lab tables written by reloc_table.sh /
reloc_coff.py (v11_mode1_words.tsv, v11_mode1_linked.tsv) and decodes every word with the bit
positions of the ADSP-21065L Technical Reference (TR), read for this task from pdftotext -layout
of the TR (manuals.sha256 copy):
  Type 14 (TR p. A-63):  47:45 000 | 44:42 100 | 41 G | 40 D | 39:32 UREG | 31:0 ADDR
  Type 15 (TR pp. A-65/A-66): 47:45 101 | 44 G | 43:41 I | 40 D | 39:32 UREG | 31:0 DATA
  Type 3  (TR A-33, neighbour): 47:45 010 | 44 U | 43:41 I | 40:38 M | 37:33 COND | 32 G | 31 D |
                                30:23 UREG | 22:0 COMPUTE
  Type 17 (TR A-69, neighbour): 47:40 0000 1111 | 39:32 UREG | 31:0 DATA
  Table A-5 (pp. A-19..A-22): G 0 = DAG1 or data memory, 1 = DAG2 or program memory. The TR has
  no plain D entry; DMD/PMD give 0 = read, 1 = write (the reading used for every D bit since v0.9).
  Table A-9 (p. A-25, Map 1 universal register codes): UREG = group (7:4) : register (3:0).
The I field is the low 3 bits of the index register (Type 15: Ia = I0..I7 with G = DM, Ic =
I8..I15 with G = PM; the TR states this through the syntax and the A-65 G text, not a table).

Every word is also built from its text by build/tr_check.py (the lane's TR-only encoder, with the
v0.9 same-DAG rule on); a relocated word is compared at the ld21k-linked address, with the stub
value of the symbol (fixtures/reloc/link: _out0 = 0xC010) written into the text.

usage: v11_mode1.py WORDS.tsv LINKED.tsv OUT.tsv
OUT.tsv columns (tab separated, one header line, rows in words order):
  source index text word linked type g d i ureg ureg_name imm tr_text tr_word tr_status agree
  type T14 | T15 | T3 | T17 | other; g dm|pm; d read|write; i = I field (0..7) or '-';
  ureg = UREG hex, ureg_name from Table A-9; imm = ADDR/DATA (8 hex) or '-';
  tr_status word | not-in-tr: <why> | uncovered: <why>; agree = agree | DISAGREE | - (no TR word)
"""
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tr_check  # noqa: E402  (the lane's own TR-only encoder)

STUB = {"_out0": 0xC010}  # fixtures/reloc/link/reloc_stub.asm
COLS = ("source index text word linked type g d i ureg ureg_name imm tr_text tr_word "
        "tr_status agree").split()

# TR Table A-9 (p. A-25), Map 1: group (bits 7:4) -> {register (bits 3:0): name}
A9 = {g: {r: "%s%d" % (p, r) for r in range(16)} for g, p in enumerate("RIMLB")}
A9[6] = {0: "FADDR", 1: "DADDR", 3: "PC", 4: "PCSTK", 5: "PCSTKP", 6: "LADDR", 7: "CURLCNTR",
         8: "LCNTR"}
A9[7] = {0: "USTAT1", 1: "USTAT2", 9: "IRPTL", 10: "MODE2", 11: "MODE1", 12: "ASTAT",
         13: "IMASK", 14: "STKY", 15: "IMASKP"}


def bits(w, hi, lo):
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


def a9_name(u):
    return A9.get(u >> 4, {}).get(u & 0xF, "-")


def decode(w):
    """TR-only decode -> dict of the type/g/d/i/ureg/imm columns."""
    if bits(w, 47, 42) == 0b000100:
        t, g, d, i, u, imm = "T14", bits(w, 41, 41), bits(w, 40, 40), None, bits(w, 39, 32), bits(w, 31, 0)
    elif bits(w, 47, 45) == 0b101:
        t, g, d, i, u, imm = "T15", bits(w, 44, 44), bits(w, 40, 40), bits(w, 43, 41), bits(w, 39, 32), bits(w, 31, 0)
    elif bits(w, 47, 45) == 0b010:
        t, g, d, i, u, imm = "T3", bits(w, 32, 32), bits(w, 31, 31), bits(w, 43, 41), bits(w, 30, 23), None
    elif bits(w, 47, 40) == 0x0F:
        t, g, d, i, u, imm = "T17", None, None, None, bits(w, 39, 32), bits(w, 31, 0)
    else:
        return dict(type="other", g="-", d="-", i="-", ureg="-", ureg_name="-", imm="-")
    return dict(type=t, g="-" if g is None else ("pm" if g else "dm"),
                d="-" if d is None else ("write" if d else "read"),
                i="-" if i is None else str(i), ureg="%02x" % u, ureg_name=a9_name(u),
                imm="-" if imm is None else "%08x" % imm)


def substitute(text):
    """Write the stub value of each extern (+ k) into the text, as linked."""
    return re.sub(r"\b(_out0)\s*(?:\+\s*(\d+))?",
                  lambda m: "0x%X" % (STUB[m.group(1)] + int(m.group(2) or "0")), text)


def tr_word(text, addr):
    tr_check.SAME_DAG_RULE = True
    try:
        return tr_check.build(text, addr, {}), "word"
    except tr_check.NotInTR as e:
        return None, "not-in-tr: %s" % e
    except tr_check.Uncovered as e:
        return None, "uncovered: %s" % e


def load(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(__doc__)
        return 2
    words, linked = load(argv[0]), load(argv[1])
    lk = {(r["source"], r["section"], r["index"]): r for r in linked}
    out = []
    for r in words:
        l = lk.get((r["source"], r["section"], r["index"]))
        lw = l["word"] if l else "-"
        w = int(lw if l else r["word"], 16)
        row = dict(source=r["source"], index=r["index"], text=r["text"], word=r["word"], linked=lw)
        row.update(decode(w))
        tt = substitute(r["text"])
        tw, st = tr_word(tt, int(l["address"], 16) if l else 0)
        row.update(tr_text=tt, tr_word="-" if tw is None else "%012x" % tw, tr_status=st,
                   agree="-" if tw is None else ("agree" if tw == w else "DISAGREE"))
        out.append(row)
    with open(argv[2], "w", encoding="utf-8", newline="") as f:
        f.write("\t".join(COLS) + "\n")
        for row in out:
            f.write("\t".join(row[c] for c in COLS) + "\n")
    n = {}
    for row in out:
        n[row["agree"]] = n.get(row["agree"], 0) + 1
    sys.stderr.write("v11_mode1: %d words, %s\n" % (len(out), ", ".join("%s %d" % kv for kv in sorted(n.items()))))
    return 1 if n.get("DISAGREE") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
