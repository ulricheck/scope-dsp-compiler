#!/usr/bin/env python3
"""Offline checks of the committed contract v0.8 g21k tables (no g21k needed).

SHARC Lab original code (2026-12-27).
usage: check_v8.py ROOT {kernels|corpus|reject|fields}

kernels  fixtures/v8/K.asm hold the V8-KERNELS.md listings verbatim; v8_words.tsv
         rows are the instruction lines in order from 0x9000, and every linked word
         decodes (TR field layouts, build/v8_tsv.py) to the meaning of its text.
corpus   asm21k_words_v8.tsv / asm21k_linked_v8.tsv cover f15_v8.asm in order, no row
         is relocated, every word equals the TR-built word (build/tr_check.py) and
         tr_check_v8.tsv says agree on every row. Coverage: every DOMAIN_V8 s.1 op with
         R0-R15 in every used field, IF EQ NE LT GE LE GT TRUE, the fixed/float pairs of
         COMP/PASS/MIN/MAX, and Type 9 JUMP/CALL (PC, n) / Type 11 RTS with the op as
         compute and as ELSE compute.
reject   asm21k_reject_v8.tsv rows are reject_v8.tsv in order; every accepted word
         equals the TR-built word or is marked not-in-tr (KNOWN_ACCEPTED: g21k accepts
         forms the TR excludes); the a21000 hang row is still a hang.
fields   the TR-only field decode (tr_check.alu_decode via v8_tsv.decode) gives the
         meaning of every corpus word and of every accepted Type 2 negative; bit
         positions CU 21:20, OPCODE 19:12, RN 11:8, RX 7:4, RY 3:0, COND 37:33, E 25,
         unused fields 0, and the min_f32/max_f32 opcodes 0xE1/0xE2, asserted on words.
Exit 0 on success, 1 with a message naming the first failing row.
"""
import csv
import os
import re
import sys

KNOWN_ACCEPTED = {  # text -> g21k word; the TR excludes the form (not-in-tr)
    "JUMP (PC, 3), ELSE R1 = R2 - R3;": "093e1a002123",
    "RTS, ELSE R1 = R2 - R3;": "0a3e02002123",
    "IF NE JUMP (PC, 32), ELSE R1 = CLIP R2 BY R3;": "092102063123",
}
HANG = "R3 = R1 - R2 + CI;"
BR_HEAD = r"^(?:IF \w+ )?(?:(?:JUMP|CALL) \(PC, -?\d+\)|RTS)(?: \(DB\))?, (?:ELSE )?"
CONDS = ("EQ", "NE", "LT", "GE", "LE", "GT", "TRUE")


def rows(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def fail(msg):
    print("FAIL: " + msg)
    sys.exit(1)


def kernels(root, g):
    import v4_tsv
    import v8_tsv
    md = open(os.path.join(root, "integration/kernels/V8-KERNELS.md"), encoding="utf-8").read()
    lists = {m[1]: m[2] for m in re.finditer(r"### (\w+) .*?\n```\n(.*?)```", md, re.S)}
    if sorted(lists) != sorted(v8_tsv.ORDER):
        fail("V8-KERNELS.md kernels %r" % sorted(lists))
    words = rows(os.path.join(g, "fixtures/v8_words.tsv"))
    steps = {"cvt_gain": 11, "clamp_i": 16, "carry64": 14, "rect_lim": 17}  # V8-KERNELS.md "Steps"
    n = 0
    for k in v8_tsv.ORDER:
        path = os.path.join(g, "fixtures/v8", k + ".asm")
        body = open(path, encoding="utf-8").read().split("\n")
        if "\n".join(body[5:-2]) + "\n" != lists[k]:
            fail("%s.asm is not the verbatim listing" % k)
        src, labels = v4_tsv.source(path)
        mine = [r for r in words if r["kernel"] == k]
        if len(mine) != len(src) or len(src) != steps[k]:
            fail("%s: %d rows, %d instructions, %d steps" % (k, len(mine), len(src), steps[k]))
        for i, (r, (line, text)) in enumerate(zip(mine, src)):
            p = 0x9000 + i
            if (int(r["line"]), r["text"], int(r["pm_addr"], 16)) != (line, text, p):
                fail("%s row %d: %r" % (k, i, r))
            if line != i + 7 or body[line - 1].strip() != text:
                fail("%s row %d: line is not listing line + 5" % (k, i))
            have = v8_tsv.decode(int(r["linked_word"], 16), p)[1]
            want = v8_tsv.intended(text, labels, p)
            if have != want:
                fail("%s:%d %s: TR %r != listing %r" % (k, line, text, have, want))
            n += 1
    if n != len(words):
        fail("v8_words.tsv has %d rows, kernels %d" % (len(words), n))
    chk = rows(os.path.join(g, "fixtures/v8_check.tsv"))
    if len(chk) != n or any(r["verdict"] != "agree" or r["asm_warnings"] != "-" for r in chk):
        fail("v8_check.tsv: not all agree without warnings")
    print("kernels ok: %d rows" % n)


def corpus_rows(g):
    fx = os.path.join(g, "fixtures")
    return rows(os.path.join(fx, "asm21k_words_v8.tsv")), rows(os.path.join(fx, "asm21k_linked_v8.tsv"))


def corpus(root, g):
    import tr_check
    import v8_tsv
    from make_tsv import instruction_lines
    fx = os.path.join(g, "fixtures")
    src = instruction_lines(os.path.join(fx, "f15_v8.asm"))
    w, lk = corpus_rows(g)
    if rows(os.path.join(fx, "asm21k_relocs_v8.tsv")):
        fail("asm21k_relocs_v8.tsv is not empty")
    if [(int(r["line"]), r["text"]) for r in w] != src or [(r["line"], r["text"], r["word"]) for r in lk] != \
            [(r["line"], r["text"], r["word"]) for r in w]:
        fail("corpus rows differ from f15_v8.asm")
    for i, b in enumerate(lk):
        if int(b["pm_addr"], 16) != 0x9000 + i:
            fail("pm_addr row %d" % i)
        exp = tr_check.build(b["text"], 0x9000 + i, {})
        if "%012x" % exp != b["word"]:
            fail("line %s %s: g21k %s TR %012x" % (b["line"], b["text"], b["word"], exp))
    tc = rows(os.path.join(fx, "tr_check_v8.tsv"))
    if len(tc) != len(w) or any(r["verdict"] != "agree" for r in tc):
        fail("tr_check_v8.tsv not all agree")
    texts = [r["text"] for r in w]
    syn = dict(tr_check.TABLE_B1_B2)
    for op in v8_tsv.V8_OPS:
        rx = v8_tsv._syn_re(syn[op])
        plain = [rx.fullmatch(t[:-1]) for t in texts]
        plain = [m for m in plain if m]
        for f in ("n", "x", "y"):
            if f in rx.groupindex and {int(m[f]) for m in plain} != set(range(16)):
                fail("coverage: %s field R%s not R0-R15" % (syn[op], f))
        for c in CONDS:
            if not any(t.startswith("IF %s " % c) and rx.fullmatch(t[len(c) + 4:-1]) for t in texts):
                fail("coverage: IF %s %s" % (c, syn[op]))
        for form in (r"IF \w+ JUMP \(PC, -?\d+\), ELSE ", r"IF \w+ JUMP \(PC, -?\d+\) \(DB\), ",
                     r"JUMP \(PC, -?\d+\) \(DB\), ", r"IF \w+ CALL \(PC, -?\d+\), ELSE ",
                     r"IF \w+ RTS, ELSE ", r"IF \w+ RTS \(DB\), ", r"RTS, "):
            if not any(re.fullmatch(form + rx.pattern + ";", t) for t in texts):
                fail("coverage: %r with %s" % (form, syn[op]))
    for op in (0x0A, 0x8A, 0x21, 0xA1, 0x61, 0xE1, 0x62, 0xE2):
        if not any(v8_tsv._syn_re(syn[op]).fullmatch(t[:-1]) for t in texts):
            fail("coverage: fixed/float pair %s" % syn[op])
    print("corpus ok: %d rows, %d v0.8 ops" % (len(w), len(v8_tsv.V8_OPS)))


def reject(root, g):
    import tr_check
    fx = os.path.join(g, "fixtures")
    spec = rows(os.path.join(fx, "reject_v8.tsv"))
    out = rows(os.path.join(fx, "asm21k_reject_v8.tsv"))
    if [(r["expect"], r["text"]) for r in spec] != [(r["expect"], r["text"]) for r in out]:
        fail("asm21k_reject_v8.tsv rows differ from reject_v8.tsv")
    seen = set()
    for r in out:
        if r["text"] == HANG:
            if r["got"] != "hang" or r["word"] != "-":
                fail("%s: no longer an assembler hang" % HANG)
            continue
        if r["got"].startswith("accept"):
            try:
                exp = tr_check.build(r["text"], 0x9000, {"NEG_END": 0x9001})
            except tr_check.NotInTR:
                if r["text"] not in KNOWN_ACCEPTED or r["word"] != KNOWN_ACCEPTED[r["text"]] or \
                        not r["tr_verdict"].startswith("not-in-tr") or r["match"] != "DIFFERS":
                    fail("%s: unexpected not-in-tr row (word %s)" % (r["text"], r["word"]))
                seen.add(r["text"])
                continue
            mask = 0
            if isinstance(exp, tuple):
                _, mask, exp = exp
            if int(r["word"], 16) & ~mask != exp & ~mask or not r["tr_verdict"].startswith("agree"):
                fail("%s: g21k %s TR %012x" % (r["text"], r["word"], exp))
            if r["expect"] != "accept" or r["match"] != "as expected":
                fail("%s: accepted but expected %s" % (r["text"], r["expect"]))
        elif r["got"] != "reject" or r["word"] != "-" or r["expect"] != "reject" or r["match"] != "as expected":
            fail("%s: rejected row %r" % (r["text"], r))
    if seen != set(KNOWN_ACCEPTED):
        fail("known acceptances not all present: %r" % sorted(set(KNOWN_ACCEPTED) - seen))
    print("reject ok: %d rows, %d accepted, %d rejected" % (
        len(out), sum(r["got"].startswith("accept") for r in out), sum(r["got"] == "reject" for r in out)))


def fields(root, g):
    import tr_check
    import v8_tsv
    _w, lk = corpus_rows(g)
    for i, r in enumerate(lk):
        p = 0x9000 + i
        try:
            have = v8_tsv.decode(int(r["word"], 16), p)[1]
        except (ValueError, KeyError) as e:
            fail("line %s %s: decode error %s" % (r["line"], r["text"], e))
        want = v8_tsv.intended(r["text"], {}, p)
        if have != want:
            fail("line %s %s: TR decode %r != text %r" % (r["line"], r["text"], have, want))
    words = {r["text"]: int(r["word"], 16) for r in lk}
    rej = rows(os.path.join(g, "fixtures/asm21k_reject_v8.tsv"))
    n_rej = 0
    for r in rej:  # every accepted Type 2 ALU negative decodes back to its own text (upper case)
        if r["word"] == "-" or int(r["word"], 16) >> 40 != 0x01:
            continue
        c = int(r["word"], 16) & 0x7FFFFF
        if c >> 20 & 3 or c >> 22 & 1:
            continue                                      # shifter rows: CU = 10
        t = r["text"].upper().replace(" ", "").rstrip(";")
        if t.startswith("IFTRUE"):
            t = t[6:]
        if tr_check.alu_decode(c).replace(" ", "") != t:
            fail("negative %s: alu_decode %r" % (r["text"], tr_check.alu_decode(c)))
        n_rej += 1
    syn = dict(tr_check.TABLE_B1_B2)
    v8 = [w for t, w in words.items() if w >> 40 == 0x01]

    branch = {t: w for t, w in words.items() if w >> 40 in (0x09, 0x0A)}

    def ops_with(op):
        return [w for w in v8 if w >> 12 & 0xFF == op]
    checks = [
        (all(w >> 20 & 3 == 0 and not w >> 22 & 1 for w in v8 if w >> 12 & 0xFF in v8_tsv.V8_OPS),
         "CU 21:20 = 00 and bit 22 = 0 for every v0.8 op"),
        (all(len(ops_with(op)) >= 23 for op in v8_tsv.V8_OPS), "every v0.8 opcode at bits 19:12"),
        (words["F0 = MIN(F2, F4);"] == 0x013E000E1024 and words["F9 = MAX(F11, F13);"] == 0x013E000E29BD,
         "min_f32 = 1110 0001 (0xE1), max_f32 = 1110 0010 (0xE2), TR Table B-2 p. B-5"),
        (words["R0 = MIN(R2, R4);"] >> 12 & 0xFF == 0x61 and words["R0 = MAX(R2, R4);"] >> 12 & 0xFF == 0x62,
         "min_i32 0x61 / max_i32 0x62 (TR Table B-1 p. B-4)"),
        (all(words["R%d = R%d - R%d;" % (k, (k + 5) % 16, (k + 11) % 16)] & 0xFFF ==
             (k << 8) | ((k + 5) % 16) << 4 | (k + 11) % 16 for k in range(16)), "RN 11:8, RX 7:4, RY 3:0"),
        (all(w & 0xF00 == 0 for w in ops_with(0x0A) + ops_with(0x8A)), "COMP: RN field 0"),
        (all(w & 0xF == 0 for op in v8_tsv.V8_OPS if "y" not in v8_tsv._syn_re(syn[op]).groupindex
             for w in ops_with(op)), "one-operand ops: RY field 0"),
        (all(w >> 33 & 0x1F == {"EQ": 0, "NE": 16, "LT": 1, "GE": 17, "LE": 2, "GT": 18, "TRUE": 31}[
            t.split()[1] if t.startswith("IF ") else "TRUE"] for t, w in words.items() if t != "NOP;") and
         {t.split()[1] for t in words if t.startswith("IF ")} == set(CONDS), "COND 37:33 (UM Table 3-4), all 7"),
        (all(w >> 40 == 0x01 and w >> 33 & 0x1F == 31 for t, w in words.items() if t.startswith("IF TRUE ")),
         "IF TRUE: Type 2 with COND 11111"),
        (all(w >> 25 & 1 == (", ELSE " in t) for t, w in words.items() if w >> 40 in (0x09, 0x0A)),
         "Type 9/11 E bit 25 = ELSE"),
        (all(w >> 26 & 1 == ("(DB)" in t) for t, w in words.items() if w >> 40 in (0x09, 0x0A)),
         "Type 9/11 J bit 26 = (DB)"),
        (len(branch) == 154 and all(w & 0x7FFFFF == tr_check.build(re.sub(BR_HEAD, "", t), 0, {})
                                    & 0x7FFFFF for t, w in branch.items()),
         "Type 9/11 COMPUTE 22:0 = the Type 2 compute of the same text (154 rows)"),
        (n_rej >= 18, "excluded Table B-1/B-2 neighbours decode by opcode (%d rows)" % n_rej),
    ]
    for ok, what in checks:
        if not ok:
            fail(what)
    print("fields ok: %d corpus words decoded, %d negatives, %d checks" % (len(lk), n_rej, len(checks)))


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ("kernels", "corpus", "reject", "fields"):
        raise SystemExit("usage: check_v8.py ROOT {kernels|corpus|reject|fields}")
    root = os.path.abspath(sys.argv[1])
    g = os.path.join(root, "research/g21k")
    sys.path.insert(0, os.path.join(g, "build"))
    globals()[sys.argv[2]](root, g)


if __name__ == "__main__":
    main()
