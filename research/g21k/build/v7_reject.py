#!/usr/bin/env python3
"""Negative and out-of-contract forms for contract v0.7 (D-025): what a21000/ld21k emit.

SHARC Lab original code (2026-12-27).
usage: v7_reject.py REJECT_V7.tsv NEG_DIR OUT.tsv

REJECT_V7.tsv  fixtures/reject_v7.tsv: expect, text, reason (expect as v4_reject.py).
NEG_DIR        assemble_v7.sh step 3: raw.tsv rows `got nwarn listing_word message link`
               (got = accept, reject or hang: a21000 killed after 20 s),
               and exe/NNN.exe (1-based row number) for every row that assembled and linked.
Each text is assembled as
    .SEGMENT/PM seg_pmco; <text> / neg_end: NOP; / .ENDSEG;
and linked with lab9000.ach, so the text sits at P = 0x9000 and neg_end = 0x9001.
`word` is the first linked PM word (label fields resolved by ld21k); when the link
fails (undefined label) it is the listing word and the message says `link failed`.
OUT.tsv        expect, got, match, word, tr_word, tr_verdict, text, message, reason
tr_word is tr_check.build(text, 0x9000, {NEG_END: 0x9001}), from the TR only.
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import coff21k  # noqa: E402
import tr_check  # noqa: E402

P, LABELS = 0x9000, {"NEG_END": 0x9001}


def linked_word(path):
    exe = coff21k.parse(open(path, "rb").read())
    pm = [s for s in exe["sections"] if s["flags"] & coff21k.SECTION_PM and s["size"]]
    if len(pm) != 1 or pm[0]["vaddr"] != P:
        raise SystemExit("%s: PM layout" % path)
    w = coff21k.pm_words(pm[0])
    if len(w) != 2 or w[1] != 0:
        raise SystemExit("%s: expected <text>, NOP" % path)
    return w[0]


def main(spec, negdir, out):
    rows = list(csv.DictReader(open(spec, encoding="utf-8"), delimiter="\t"))
    got = [line.rstrip("\n").split("\t") for line in open(os.path.join(negdir, "raw.tsv"), encoding="utf-8")]
    if len(rows) != len(got):
        raise SystemExit("row count %d != %d" % (len(rows), len(got)))
    res, tally = [], {}
    for n, (r, (g, nwarn, word, msg, link)) in enumerate(zip(rows, got), 1):
        if g == "accept" and nwarn != "0":
            g = "accept+warning"
        exe = os.path.join(negdir, "exe", "%03d.exe" % n)
        if link == "ok":
            word = "%012x" % linked_word(exe)
        elif link == "fail":
            msg = ("link failed" if msg == "-" else msg + "; link failed")
        trw, trv = "-", "-"
        if word != "-":
            try:
                exp = tr_check.build(r["text"], P, LABELS)
                if isinstance(exp, tuple):  # Type 6: ("MASK", don't-care bits, word); v0.8 rows only
                    _, mask, exp = exp
                    trw = "%012x" % exp
                    trv = ("agree (DATAEX bits 30:27 masked)" if int(word, 16) & ~mask == exp & ~mask
                           else "DISAGREE")
                else:
                    trw = "%012x" % exp
                    trv = "agree" if trw == word else "DISAGREE"
            except tr_check.NotInTR as ex:
                trv = "not-in-tr: %s" % ex
            except tr_check.Uncovered as ex:
                trv = "uncovered: %s" % ex
        if g == "hang":
            match = "assembler hang"
        elif r["expect"] == "undefined":
            match = "n/a"
        else:
            ok = g.startswith("accept") and link != "fail"
            match = "as expected" if (r["expect"] == "accept") == ok else "DIFFERS"
        tally[(r["expect"], g, match)] = tally.get((r["expect"], g, match), 0) + 1
        res.append((r["expect"], g, match, word, trw, trv, r["text"], msg, r["reason"]))
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("expect\tgot\tmatch\tword\ttr_word\ttr_verdict\ttext\tmessage\treason\n")
        for x in res:
            f.write("\t".join(x) + "\n")
    print("%s rows=%d accepted=%d rejected=%d" % (os.path.basename(spec),
          len(res), sum(x[1].startswith("accept") for x in res), sum(x[1] == "reject" for x in res)))
    for k in sorted(tally):
        print("  expect=%s got=%s %s: %d" % (k[0], k[1], k[2], tally[k]))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: v7_reject.py REJECT_V7.tsv NEG_DIR OUT.tsv")
    sys.exit(main(*sys.argv[1:]))
