#!/usr/bin/env python3
"""Negative and out-of-contract forms for contract v0.4: what a21000 accepts.

SHARC Lab original code (2026-12-27).
usage: v4_reject.py REJECT_V4.tsv RAW.tsv OUT.tsv

REJECT_V4.tsv  fixtures/reject_v4.tsv: expect, text, reason. expect is our TR reading:
               accept (TR documents the form), reject (TR excludes it) or
               undefined (TR gives an encoding but no rule, or no row).
RAW.tsv        per row from assemble_v4.sh: got (accept|reject), warnings, word, message
OUT.tsv        expect, got, word, tr_word, tr_verdict, text, message, reason
For accepted rows, tr_word is the word tr_check.py builds from the TR alone.
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tr_check  # noqa: E402


def main(spec, raw, out):
    rows = list(csv.DictReader(open(spec, encoding="utf-8"), delimiter="\t"))
    got = [line.rstrip("\n").split("\t") for line in open(raw, encoding="utf-8")]
    if len(rows) != len(got):
        raise SystemExit("row count %d != %d" % (len(rows), len(got)))
    res, tally = [], {}
    for r, (g, nwarn, word, msg) in zip(rows, got):
        if g == "accept" and nwarn != "0":
            g = "accept+warning"
        trw, trv = "-", "-"
        if word != "-":
            try:
                e = tr_check.build(r["text"], 0x9000, {})
                trw = "%012x" % e
                trv = "agree" if trw == word else "DISAGREE"
            except tr_check.NotInTR as ex:
                trv = "not-in-tr: %s" % ex
            except tr_check.Uncovered as ex:
                trv = "uncovered: %s" % ex
        if r["expect"] == "undefined":
            match = "n/a"
        else:
            match = "as expected" if (r["expect"] == "accept") == g.startswith("accept") else "DIFFERS"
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
        raise SystemExit("usage: v4_reject.py REJECT_V4.tsv RAW.tsv OUT.tsv")
    sys.exit(main(*sys.argv[1:]))
