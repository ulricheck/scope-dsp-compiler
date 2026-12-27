#!/usr/bin/env python3
"""Offline checks of the committed contract v0.6 g21k tables (no g21k needed).

SHARC Lab original code (2026-12-27).
usage: check_v6.py ROOT {kernels|corpus|reject|fields}

kernels  fixtures/v6/K.asm hold the V6-KERNELS.md listings verbatim; v6_words.tsv
         rows are the instruction lines in order from 0x9000, and every linked word
         decodes (TR field layouts, build/v6_tsv.py) to the meaning of its text.
corpus   asm21k_words_v6.tsv / asm21k_linked_v6.tsv cover f14_v6.asm in order; every
         word (linked word for relocated rows) equals the TR-built word (build/tr_check.py),
         and tr_check_v6.tsv says agree on every row.
reject   asm21k_reject_v6.tsv rows are reject_v6.tsv in order; every accepted word
         either equals the TR-built word or is marked not-in-tr.
fields   the OBS bit positions reported in REPORT.md (Type 9: RELADDR 32:27, J 26,
         E 25, CI 24, B 39, A 38; Type 11: J 26, E 25, LR 24) and the 6-bit wrap,
         asserted on committed assembler words.
Exit 0 on success, 1 with a message naming the first failing row.
"""
import csv
import os
import re
import sys


def rows(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def fail(msg):
    print("FAIL: " + msg)
    sys.exit(1)


def kernels(root, g):
    import v4_tsv
    import v6_tsv
    md = open(os.path.join(root, "integration/kernels/V6-KERNELS.md"), encoding="utf-8").read()
    lists = {m[1]: m[2] for m in re.finditer(r"### (\w+) .*?\n```\n(.*?)```", md, re.S)}
    if sorted(lists) != sorted(v6_tsv.ORDER):
        fail("V6-KERNELS.md kernels %r" % sorted(lists))
    words = rows(os.path.join(g, "fixtures/v6_words.tsv"))
    n = 0
    for k in v6_tsv.ORDER:
        path = os.path.join(g, "fixtures/v6", k + ".asm")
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
            have = v6_tsv.decode(int(r["linked_word"], 16), p)[1]
            want = v6_tsv.intended(text, labels, p)
            if have != want:
                fail("%s:%d %s: TR %r != listing %r" % (k, line, text, have, want))
            n += 1
    if n != len(words):
        fail("v6_words.tsv has %d rows, kernels %d" % (len(words), n))
    print("kernels ok: %d rows" % n)


def corpus(root, g):
    import tr_check
    from make_tsv import instruction_lines
    fx = os.path.join(g, "fixtures")
    src = instruction_lines(os.path.join(fx, "f14_v6.asm"))
    w = rows(os.path.join(fx, "asm21k_words_v6.tsv"))
    lk = rows(os.path.join(fx, "asm21k_linked_v6.tsv"))
    rel = {r["line"] for r in rows(os.path.join(fx, "asm21k_relocs_v6.tsv"))}
    if [(int(r["line"]), r["text"]) for r in w] != src or [(r["line"], r["text"]) for r in lk] != \
            [(r["line"], r["text"]) for r in w]:
        fail("corpus rows differ from f14_v6.asm")
    labels = tr_check.source_labels(fx, w, {(r["source"], r["line"]): r for r in lk})["f14_v6.asm"]
    for i, (a, b) in enumerate(zip(w, lk)):
        if int(b["pm_addr"], 16) != 0x9000 + i:
            fail("pm_addr row %d" % i)
        if a["line"] not in rel and a["word"] != b["word"]:
            fail("unrelocated row %s changed by linking" % a["line"])
        exp = tr_check.build(a["text"], 0x9000 + i, labels)
        if "%012x" % exp != b["word"]:
            fail("line %s %s: g21k %s TR %012x" % (a["line"], a["text"], b["word"], exp))
    tc = rows(os.path.join(fx, "tr_check_v6.tsv"))
    if len(tc) != len(w) or any(r["verdict"] != "agree" for r in tc):
        fail("tr_check_v6.tsv not all agree")
    print("corpus ok: %d rows, %d relocated" % (len(w), len(rel)))


def reject(root, g):
    import tr_check
    fx = os.path.join(g, "fixtures")
    spec = rows(os.path.join(fx, "reject_v6.tsv"))
    out = rows(os.path.join(fx, "asm21k_reject_v6.tsv"))
    if [(r["expect"], r["text"]) for r in spec] != [(r["expect"], r["text"]) for r in out]:
        fail("asm21k_reject_v6.tsv rows differ from reject_v6.tsv")
    for r in out:
        if r["got"].startswith("accept"):
            try:
                exp = "%012x" % tr_check.build(r["text"], 0x9000, {})
            except tr_check.NotInTR:
                if not r["tr_verdict"].startswith("not-in-tr"):
                    fail("%s: expected not-in-tr" % r["text"])
                continue
            if exp != r["word"] or r["tr_verdict"] != "agree":
                fail("%s: g21k %s TR %s" % (r["text"], r["word"], exp))
        elif r["word"] != "-":
            fail("%s: rejected row with a word" % r["text"])
    print("reject ok: %d rows, %d accepted" % (len(out), sum(r["got"].startswith("accept") for r in out)))


def fields(root, g):
    fx = os.path.join(g, "fixtures")
    words = {r["text"]: int(r["word"], 16) for r in rows(os.path.join(fx, "asm21k_linked_v6.tsv"))}
    words.update({r["text"]: int(r["word"], 16) for r in rows(os.path.join(fx, "asm21k_reject_v6.tsv"))
                  if r["word"] != "-"})

    def bit(t, b):
        return words[t] >> b & 1

    def rel6(t):
        v = words[t] >> 27 & 0x3F
        return v - 64 if v & 32 else v
    checks = [
        # Type 9: top 000 01001, B 39, A 38, RELADDR 32:27, J 26, E 25, CI 24
        (words["JUMP (PC, 0), F0 = F1 * F2;"] >> 40 == 0x09, "Type 9 opcode 01001"),
        (bit("CALL (PC, 0), F0 = F0 + F3;", 39) == 1 and bit("JUMP (PC, 0), F0 = F1 * F2;", 39) == 0, "B = bit 39"),
        (bit("JUMP (PC, 2) (LA), F0 = F1 + F2;", 38) == 1, "A (LA) = bit 38"),
        (rel6("JUMP (PC, 31), F9 = PASS F10;") == 31 and rel6("JUMP (PC, -32), COMP(F11, F12);") == -32,
         "RELADDR = bits 32:27, two's complement"),
        (bit("JUMP (PC, 0) (DB), F13 = F14 * F15;", 26) == 1 and bit("JUMP (PC, 0), F0 = F1 * F2;", 26) == 0, "J = bit 26"),
        (bit("IF EQ JUMP (PC, 0), ELSE F0 = F1 * F2;", 25) == 1 and bit("JUMP (PC, 0), F0 = F1 * F2;", 25) == 0,
         "E = bit 25"),
        (bit("JUMP (PC, 2) (CI), F0 = F1 + F2;", 24) == 1, "CI = bit 24"),
        (words["IF EQ JUMP (PC, 0), ELSE F0 = F1 * F2;"] & 0x7FFFFF == 0x130012, "Type 9 COMPUTE = bits 22:0"),
        # Type 11: top 000 01010, J 26, E 25, LR 24, COMPUTE 22:0
        (words["RTS;"] == 0x0A3E00000000, "plain RTS"),
        (bit("RTS (DB);", 26) == 1, "Type 11 J = bit 26"),
        (bit("IF EQ RTS, ELSE F0 = F1 * F2;", 25) == 1 and bit("RTS, F0 = F0 * F1;", 25) == 0, "Type 11 E = bit 25"),
        (bit("RTS (LR);", 24) == 1, "Type 11 LR = bit 24"),
        (words["RTS (DB), F0 = F0 * F1;"] & 0x7FFFFF == 0x130001, "Type 11 COMPUTE = bits 22:0"),
        # 6-bit offsets out of range wrap modulo 64 and stay Type 9 (no Type 8 switch)
        (rel6("JUMP (PC, 32), F0 = F1 + F2;") == -32 and rel6("JUMP (PC, -33), F0 = F1 + F2;") == 31
         and rel6("JUMP (PC, 64), F0 = F1 + F2;") == 0
         and all(words[t] >> 40 == 0x09 for t in ("JUMP (PC, 32), F0 = F1 + F2;", "JUMP (PC, 64), F0 = F1 + F2;")),
         "6-bit RELADDR wraps mod 64, stays Type 9"),
        # no compute -> always Type 8 PC-relative, even for a 6-bit offset
        (words["IF EQ JUMP (PC, 2);"] >> 40 == 0x07 and words["CALL (PC, -1) (DB);"] >> 40 == 0x07 and words["IF EQ CALL (PC, 1);"] >> 40 == 0x07, "no compute -> Type 8"),
        # ELSE without a condition: E set with COND = TRUE (31), silently
        (words["JUMP (PC, 2), ELSE R1 = R1 + R2;"] >> 33 & 0x1F == 31 and bit("JUMP (PC, 2), ELSE R1 = R1 + R2;", 25),
         "ELSE without condition encodes E = 1, COND = TRUE"),
    ]
    for ok, what in checks:
        if not ok:
            fail(what)
    print("fields ok: %d checks" % len(checks))


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ("kernels", "corpus", "reject", "fields"):
        raise SystemExit("usage: check_v6.py ROOT {kernels|corpus|reject|fields}")
    root = os.path.abspath(sys.argv[1])
    g = os.path.join(root, "research/g21k")
    sys.path.insert(0, os.path.join(g, "build"))
    globals()[sys.argv[2]](root, g)


if __name__ == "__main__":
    main()
