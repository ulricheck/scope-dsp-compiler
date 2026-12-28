#!/usr/bin/env python3
"""SHIFTOP = OPCODE[7:2] observation table for contract v0.10 (DOMAIN_V10 s.1, HV-shiftop).

SHARC Lab original code (2026-12-28).
usage: v10_shiftop.py F16_V10.asm LINKED_V10.tsv OUT.tsv

For every in-scope TR Table B-6 op the op is named from the TEXT (v10_tsv.shift_text),
never from the bits. Over the corpus rows of that op it records the set of Type 2
compute OPCODE fields (19:12, register form, sections R/COND/COP) and the set of Type 6
SHIFTOP fields (21:16, immediate form, sections D8/FLD/RANGE/COND), then compares them
with the TR opcode and with OPCODE[7:2]. TR A-40 names SHIFTOP without a mapping, so the
`shiftop_is_opcode_7_2` column is OBS of asm21k, not DOC.
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v10_tsv  # noqa: E402


def sections(path):
    out, sec = [], None
    for raw in open(path, encoding="utf-8"):
        t = raw.strip()
        if t.startswith("! section "):
            sec = t[len("! section "):]
        elif t and not t.startswith("!") and not t.startswith("."):
            out.append((sec, t))
    return out


def table(asm, linked):
    lk = list(csv.DictReader(open(linked, encoding="utf-8"), delimiter="\t"))
    secs = sections(asm)
    if [t for _s, t in secs] != [r["text"] for r in lk]:
        raise SystemExit("linked rows differ from %s" % asm)
    obs = {name: (set(), set(), [0], [0]) for _op, name, _syn in v10_tsv.TABLE_B6}
    for (sec, t), r in zip(secs, lk):
        if sec not in ("R", "D8", "FLD", "RANGE", "COND", "COP"):
            continue
        w = int(r["word"], 16)
        body = t.split(", ELSE ")[-1].split("), ")[-1].split("RTS, ")[-1].split("(DB), ")[-1]
        body = body[3:].split(" ", 1)[1] if body.startswith("IF ") else body
        m = v10_tsv.shift_text(body.rstrip(";"))
        if m is None:
            raise SystemExit("no shifter op in %r" % t)
        name, form = m.split(":")[0].rsplit("_", 1)
        o = obs[name]
        if form == "r":
            o[0].add(w >> 12 & 0xFF)
            o[2][0] += 1
        else:
            o[1].add(w >> 16 & 0x3F)
            o[3][0] += 1
    rows = []
    for op, name, syn in v10_tsv.TABLE_B6:
        t2, t6, nr, ni = obs[name]
        ok = t2 == {op} and t6 == {op >> 2} and nr[0] and ni[0]
        rows.append((name, syn.replace("@", "Ry|imm"), "%02x" % op, "%d%d%d%d %d%d%d%d" % tuple(op >> (7 - i) & 1 for i in range(8)),
                     ",".join("%02x" % v for v in sorted(t2)), ",".join("%02x" % v for v in sorted(t6)),
                     "%02x" % (op >> 2), "%d" % (op & 3), str(nr[0]), str(ni[0]), "yes" if ok else "NO"))
    return rows


def main(asm, linked, out):
    rows = table(asm, linked)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("op\ttr_syntax\ttr_opcode\ttr_opcode_bits\ttype2_opcode_seen\ttype6_shiftop_seen\topcode_7_2\t"
                "opcode_1_0\trows_r\trows_i\tshiftop_is_opcode_7_2\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    bad = [r[0] for r in rows if r[-1] != "yes"]
    print("shiftop_v10: %d ops, %d with SHIFTOP = OPCODE[7:2]%s" % (len(rows), len(rows) - len(bad),
                                                                   "; NOT: " + ",".join(bad) if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: v10_shiftop.py F16_V10.asm LINKED_V10.tsv OUT.tsv")
    sys.exit(main(*sys.argv[1:]))
