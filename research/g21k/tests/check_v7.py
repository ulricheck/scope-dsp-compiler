#!/usr/bin/env python3
"""Offline checks of the committed contract v0.7 g21k tables (no g21k needed).

SHARC Lab original code (2026-12-27).
usage: check_v7.py ROOT {kernels|corpus|reject|fields}

kernels  fixtures/v7/K.asm hold the V7-KERNELS.md listings verbatim; v7_words.tsv
         rows are the instruction lines in order from 0x9000, and every linked word
         decodes (TR field layouts, build/v7_tsv.py) to the meaning of its text.
corpus   asm21k_words_v7.tsv / asm21k_linked_v7.tsv cover f15_v7.asm in order; every
         linked word equals the TR-built word (build/tr_check.py), every label-end DO
         row is relocated, and tr_check_v7.tsv says agree on every row. Coverage:
         counts 1, 2, 3, 0x7FFF, 0xFFFF, R0-R15, label and numeric ends.
reject   asm21k_reject_v7.tsv rows are reject_v7.tsv in order; every accepted word
         equals the TR-built word, or is marked not-in-tr, or is one of the known
         g21k disagreements (KNOWN_DISAGREE: absolute numeric end not converted).
fields   the OBS bit positions reported in REPORT.md (Type 12: DATA 39:24, UREG 39:32,
         RELADDR 23:0, blank 31:24 in the ureg form; UREG codes) asserted on
         committed assembler words.
Exit 0 on success, 1 with a message naming the first failing row.
"""
import csv
import os
import re
import sys

KNOWN_DISAGREE = {  # text -> g21k word (TR A-59 says the absolute address is converted to relative)
    "LCNTR = 5, DO 0x9005 UNTIL LCE;": "0c0005009005",
    "LCNTR = R4, DO 0x8FFF UNTIL LCE;": "0d0400008fff",
}


def rows(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def fail(msg):
    print("FAIL: " + msg)
    sys.exit(1)


def kernels(root, g):
    import v4_tsv
    import v7_tsv
    md = open(os.path.join(root, "integration/kernels/V7-KERNELS.md"), encoding="utf-8").read()
    lists = {m[1]: m[2] for m in re.finditer(r"### (\w+) .*?\n```\n(.*?)```", md, re.S)}
    if sorted(lists) != sorted(v7_tsv.ORDER):
        fail("V7-KERNELS.md kernels %r" % sorted(lists))
    words = rows(os.path.join(g, "fixtures/v7_words.tsv"))
    n = 0
    for k in v7_tsv.ORDER:
        path = os.path.join(g, "fixtures/v7", k + ".asm")
        body = open(path, encoding="utf-8").read().split("\n")
        if "\n".join(body[5:-2]) + "\n" != lists[k]:
            fail("%s.asm is not the verbatim listing" % k)
        src, labels = v4_tsv.source(path)
        mine = [r for r in words if r["kernel"] == k]
        if len(mine) != len(src):
            fail("%s: %d rows, %d instructions" % (k, len(mine), len(src)))
        for i, (r, (line, text)) in enumerate(zip(mine, src)):
            p = 0x9000 + i
            if (int(r["line"]), r["text"], int(r["pm_addr"], 16)) != (line, text, p):
                fail("%s row %d: %r" % (k, i, r))
            have = v7_tsv.decode(int(r["linked_word"], 16), p)[1]
            want = v7_tsv.intended(text, labels, p)
            if have != want:
                fail("%s:%d %s: TR %r != listing %r" % (k, line, text, have, want))
            n += 1
    if n != len(words):
        fail("v7_words.tsv has %d rows, kernels %d" % (len(words), n))
    do_rows = [r for r in words if r["text"].startswith("LCNTR")]
    if len(do_rows) != 5:
        fail("expected 5 DO rows in the V7 kernels, got %d" % len(do_rows))
    print("kernels ok: %d rows, %d DO rows" % (n, len(do_rows)))


def corpus(root, g):
    import tr_check
    from make_tsv import instruction_lines
    fx = os.path.join(g, "fixtures")
    src = instruction_lines(os.path.join(fx, "f15_v7.asm"))
    w = rows(os.path.join(fx, "asm21k_words_v7.tsv"))
    lk = rows(os.path.join(fx, "asm21k_linked_v7.tsv"))
    rel = {r["line"]: r["r_type"] for r in rows(os.path.join(fx, "asm21k_relocs_v7.tsv"))}
    if [(int(r["line"]), r["text"]) for r in w] != src or [(r["line"], r["text"]) for r in lk] != \
            [(r["line"], r["text"]) for r in w]:
        fail("corpus rows differ from f15_v7.asm")
    labels = tr_check.source_labels(fx, w, {(r["source"], r["line"]): r for r in lk})["f15_v7.asm"]
    lbl_do = re.compile(r"LCNTR = \w+, DO (\(PC, [a-z_]\w*\)|[a-z_]\w*) UNTIL LCE;")
    for i, (a, b) in enumerate(zip(w, lk)):
        if int(b["pm_addr"], 16) != 0x9000 + i:
            fail("pm_addr row %d" % i)
        if a["line"] not in rel and a["word"] != b["word"]:
            fail("unrelocated row %s changed by linking" % a["line"])
        if bool(lbl_do.fullmatch(a["text"])) != (a["line"] in rel) or rel.get(a["line"], "6") != "6":
            fail("line %s %s: label-end DO rows (only) carry R_PCRLONG" % (a["line"], a["text"]))
        exp = tr_check.build(a["text"], 0x9000 + i, labels)
        if "%012x" % exp != b["word"]:
            fail("line %s %s: g21k %s TR %012x" % (a["line"], a["text"], b["word"], exp))
    tc = rows(os.path.join(fx, "tr_check_v7.tsv"))
    if len(tc) != len(w) or any(r["verdict"] != "agree" for r in tc):
        fail("tr_check_v7.tsv not all agree")
    texts = [r["text"] for r in w]
    for c in ("1", "2", "3", "0x7FFF", "0xFFFF"):
        for o in ("1", "2", "3", "0x7FFFFF", "-1"):
            if "LCNTR = %s, DO (PC, %s) UNTIL LCE;" % (c, o) not in texts:
                fail("coverage: count %s offset %s" % (c, o))
    for k in range(16):
        if not any(t.startswith("LCNTR = R%d, DO (PC," % k) for t in texts) or \
                not any(re.fullmatch(r"LCNTR = R%d, DO [a-z_]\w* UNTIL LCE;" % k, t) for t in texts):
            fail("coverage: R%d numeric and label forms" % k)
    print("corpus ok: %d rows, %d relocated" % (len(w), len(rel)))


def reject(root, g):
    import tr_check
    fx = os.path.join(g, "fixtures")
    spec = rows(os.path.join(fx, "reject_v7.tsv"))
    out = rows(os.path.join(fx, "asm21k_reject_v7.tsv"))
    if [(r["expect"], r["text"]) for r in spec] != [(r["expect"], r["text"]) for r in out]:
        fail("asm21k_reject_v7.tsv rows differ from reject_v7.tsv")
    seen = set()
    for r in out:
        if r["got"].startswith("accept"):
            try:
                exp = "%012x" % tr_check.build(r["text"], 0x9000, {"NEG_END": 0x9001})
            except tr_check.NotInTR:
                if not r["tr_verdict"].startswith("not-in-tr"):
                    fail("%s: expected not-in-tr" % r["text"])
                continue
            except tr_check.Uncovered:
                if "link failed" not in r["message"] or not r["tr_verdict"].startswith("uncovered"):
                    fail("%s: uncovered row that linked" % r["text"])
                continue
            if r["text"] in KNOWN_DISAGREE:
                if r["word"] != KNOWN_DISAGREE[r["text"]] or exp == r["word"] or r["tr_verdict"] != "DISAGREE":
                    fail("%s: known disagreement changed (g21k %s, TR %s)" % (r["text"], r["word"], exp))
                seen.add(r["text"])
            elif exp != r["word"] or r["tr_verdict"] != "agree":
                fail("%s: g21k %s TR %s" % (r["text"], r["word"], exp))
        elif r["word"] != "-":
            fail("%s: rejected row with a word" % r["text"])
    if seen != set(KNOWN_DISAGREE):
        fail("known disagreements not all present: %r" % sorted(set(KNOWN_DISAGREE) - seen))
    print("reject ok: %d rows, %d accepted" % (len(out), sum(r["got"].startswith("accept") for r in out)))


def fields(root, g):
    fx = os.path.join(g, "fixtures")
    words = {r["text"]: int(r["word"], 16) for r in rows(os.path.join(fx, "asm21k_linked_v7.tsv"))}
    rej = {r["text"]: r for r in rows(os.path.join(fx, "asm21k_reject_v7.tsv"))}
    words.update({t: int(r["word"], 16) for t, r in rej.items() if r["word"] != "-"})

    def s24(v):
        return v - (1 << 24) if v & 0x800000 else v
    ureg = {"I0": 0x10, "M3": 0x23, "L5": 0x35, "B2": 0x42, "I15": 0x1F, "USTAT1": 0x70, "MODE1": 0x7B,
            "ASTAT": 0x7C, "PX": 0xDB, "LCNTR": 0x68, "CURLCNTR": 0x67, "PCSTK": 0x64, "F2": 0x02}
    checks = [
        (words["LCNTR = 1, DO (PC, 1) UNTIL LCE;"] >> 40 == 0x0C, "Type 12 immediate opcode 000 01100"),
        (words["LCNTR = R0, DO (PC, 1) UNTIL LCE;"] >> 40 == 0x0D, "Type 12 ureg opcode 000 01101"),
        (all(words["LCNTR = %s, DO (PC, 1) UNTIL LCE;" % c] >> 24 & 0xFFFF == int(c, 0)
             for c in ("1", "2", "3", "0x7FFF", "0xFFFF")), "DATA = bits 39:24"),
        (all(words["LCNTR = R%d, DO (PC, %d) UNTIL LCE;" % (k, k + 1)] >> 32 & 0xFF == k for k in range(16)),
         "UREG = bits 39:32, R0-R15 = 0x00-0x0F"),
        (all(words["LCNTR = R%d, DO (PC, %d) UNTIL LCE;" % (k, k + 1)] >> 24 & 0xFF == 0 for k in range(16)),
         "ureg form bits 31:24 = 0"),
        (all(words["LCNTR = %s, DO (PC, 2) UNTIL LCE;" % u] >> 32 & 0xFF == c and
             words["LCNTR = %s, DO (PC, 2) UNTIL LCE;" % u] >> 40 == 0x0D for u, c in ureg.items()),
         "other uregs accepted with their TR Table A-9/A-10 codes"),
        (all(s24(words["LCNTR = 1, DO (PC, %s) UNTIL LCE;" % o] & 0xFFFFFF) == int(o, 0)
             for o in ("1", "2", "3", "0x1000", "0x7FFFFF", "-1", "-2", "-0x800000")),
         "RELADDR = bits 23:0, two's complement"),
        (words["LCNTR = 5, DO neg_end UNTIL LCE;"] & 0xFFFFFF == 1 and
         words["LCNTR = 5, DO (PC, neg_end) UNTIL LCE;"] & 0xFFFFFF == 1, "label end: RELADDR = lbl - P"),
        # silent acceptances
        (words["LCNTR = 0, DO (PC, 2) UNTIL LCE;"] == 0x0C0000000002, "LCNTR = 0 accepted"),
        (words["LCNTR = -1, DO (PC, 2) UNTIL LCE;"] == 0x0CFFFF000002, "LCNTR = -1 accepted as 0xFFFF"),
        (rej["LCNTR = 0x10000, DO (PC, 2) UNTIL LCE;"]["got"] == "reject", "LCNTR = 0x10000 rejected"),
        (words["LCNTR = 5, DO (PC, 0x800000) UNTIL LCE;"] & 0xFFFFFF == 0x800000 and
         words["LCNTR = 5, DO (PC, 0x1000000) UNTIL LCE;"] & 0xFFFFFF == 0 and
         words["LCNTR = 5, DO (PC, -0x800001) UNTIL LCE;"] & 0xFFFFFF == 0x7FFFFF, "24-bit RELADDR wraps mod 2^24"),
        (words["LCNTR = 5, DO (PC, 2) UNTIL NOT LCE;"] == 0x0C0005000002 and
         words["LCNTR = R2, DO (PC, 2) UNTIL NOT LCE;"] == 0x0D0200000002, "UNTIL NOT LCE encodes as UNTIL LCE"),
        (words["LCNTR = 5, DO 0x9005 UNTIL LCE;"] & 0xFFFFFF == 0x009005, "absolute numeric end stored unconverted"),
        (words["DO (PC, 2) UNTIL EQ;"] >> 40 == 0x0E and words["DO neg_end UNTIL FOREVER;"] >> 33 & 0x1F == 31,
         "Type 13 opcode 000 01110, TERM 37:33"),
    ]
    for ok, what in checks:
        if not ok:
            fail(what)
    print("fields ok: %d checks" % len(checks))


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ("kernels", "corpus", "reject", "fields"):
        raise SystemExit("usage: check_v7.py ROOT {kernels|corpus|reject|fields}")
    root = os.path.abspath(sys.argv[1])
    g = os.path.join(root, "research/g21k")
    sys.path.insert(0, os.path.join(g, "build"))
    globals()[sys.argv[2]](root, g)


if __name__ == "__main__":
    main()
