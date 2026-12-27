#!/usr/bin/env python3
"""Offline checks of the committed contract v0.9 g21k tables (no g21k needed).

SHARC Lab original code (2026-12-27).
usage: check_v9.py ROOT {kernels|corpus|reject|fields}

kernels  fixtures/v9/K.asm hold the V9-KERNELS.md listings verbatim; v9_words.tsv rows
         are the instruction lines in order from 0x9000 (line = listing line + 5), every
         linked word decodes (TR field layouts, build/v9_tsv.py) to the meaning of its
         text, and echo4 `R4 = DM(2, I5);` is the Type 15 word aa0400000002 (OBS).
corpus   asm21k_words_v9.tsv / asm21k_linked_v9.tsv cover f16_v9.asm (= gen_v9_corpus.py
         output) in order, no row is relocated, every word equals the TR-built word
         (build/tr_check.py with the same-DAG rule) and tr_check_v9.tsv says agree on
         every row. Coverage: every v0.9 form with R0-R15, I0-I7, M0-M7, every data6
         value -32..31 in both Type 4 directions, every DAG1 I/M/L/B register in Type 17
         and in Type 14 load and store, DM(<n>, Ia) inside and outside 6 bits, and the
         neighbours (DAG2/PM, conditional moves, MODIFY, compute plus move, other ureg).
         The in-contract sections classify (DOMAIN_V9 s.1 decoder rules, from bits) as
         their v0.9 op, every neighbour as unsupported.
reject   asm21k_reject_v9.tsv rows are reject_v9.tsv in order; every accepted word equals
         the TR-built word, or is one of KNOWN_ACCEPTED (asm21k accepts a form the TR
         excludes) or KNOWN_UNDEFINED (expression spellings); rejected rows are expected.
fields   the TR-only decode (v9_tsv.decode) gives the meaning of every corpus word; bit
         positions of Types 3, 4, 14, 15 and 17 and the Table A-9 ureg codes are asserted
         field by field against the text, plus the wrap of accepted out-of-range data6.
Exit 0 on success, 1 with a message naming the first failing row.
"""
import csv
import os
import re
import sys

KNOWN_ACCEPTED = {  # text -> asm21k word; the TR excludes the form (not-in-tr), asm21k accepts it
    "R4 = DM(I5, 32);": "6a7f02000000",            # warning, wraps to -32
    "R4 = DM(I5, 33);": "6a7f0a000000",            # warning, -31
    "R4 = DM(I5, 63);": "6a7ffa000000",            # warning, -1
    "R4 = DM(I5, 0x20);": "6a7f02000000",          # warning, -32
    "DM(I5, 40) = R4;": "6aff42000000",            # warning, -24
    "IF TRUE R4 = DM(32, I5);": "6a3f02000000",    # warning, Type 4 U = 0, -32
    "IF TRUE R4 = DM(40, I5);": "6a3f42000000",    # warning, -24
    "R1 = R2 + R3, DM(40, I5) = R4;": "6abf42001123",  # warning, -24
    "R4 = DM(0x100000000, I5);": "aa04ffffffff",   # silent: saturates to 0xFFFFFFFF
    "R4 = DM(-0x80000001, I5);": "aa047fffffff",   # silent: saturates to 0x7FFFFFFF
    "I0 = DM(0x100000000);": "1010ffffffff",       # silent saturation
    "L0 = 0x100000000;": "0f30ffffffff",           # silent saturation
    "M0 = -0x80000001;": "0f207fffffff",           # silent saturation
    "I1 = DM(M0, I0);": "403e08800000",            # same DAG: premodify read allowed by asm21k
    "B1 = DM(M3, I2);": "44fe20800000",
    "M12 = PM(M9, I10);": "447f16000000",
    "I1 = DM(2, I0);": "a01100000002",             # same DAG, Type 15 read
    "L7 = DM(0, I7);": "ae3700000000",
}
KNOWN_UNDEFINED = {  # expression spellings asm21k evaluates (expect = undefined)
    "R4 = DM(I5, +2);": "6a7e12000000", "R4 = DM(I5, 1+1);": "6a7e12000000",
    "R4 = DM(I5, 0x02);": "6a7e12000000", "R4 = DM(I5, -0);": "6a7e02000000",
    "R4 = DM(+2, I5);": "aa0400000002", "R4 = DM(2+0xC0FE, I5);": "aa040000c100",
}
WRAP = {  # accepted out-of-range data6 -> DATA field value asm21k put (6-bit wrap)
    "R4 = DM(I5, 32);": -32, "R4 = DM(I5, 33);": -31, "R4 = DM(I5, 63);": -1, "R4 = DM(I5, 0x20);": -32,
    "DM(I5, 40) = R4;": -24, "IF TRUE R4 = DM(32, I5);": -32, "IF TRUE R4 = DM(40, I5);": -24,
    "R1 = R2 + R3, DM(40, I5) = R4;": -24,
}
INSIDE = {"T3", "T4post", "T4pre", "T15", "T17", "T14"}
NEIGHBOURS = {"neighbour-DAG2-PM", "neighbour-cond", "neighbour-modify", "neighbour-compute", "neighbour-ureg"}
UCLASS = {"I": 0x10, "M": 0x20, "L": 0x30, "B": 0x40}  # TR Table A-9 columns


def rows(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def fail(msg):
    print("FAIL: " + msg)
    sys.exit(1)


def kernels(root, g):
    import v4_tsv
    import v9_tsv
    md = open(os.path.join(root, "integration/kernels/V9-KERNELS.md"), encoding="utf-8").read()
    lists = {m[1]: m[2] for m in re.finditer(r"### (\w+) .*?\n```\n(.*?)```", md, re.S)}
    if sorted(lists) != sorted(v9_tsv.ORDER):
        fail("V9-KERNELS.md kernels %r" % sorted(lists))
    words = rows(os.path.join(g, "fixtures/v9_words.tsv"))
    count = {"delay4": 13, "fir4": 19, "echo4": 26}  # instruction lines of each listing
    n = 0
    for k in v9_tsv.ORDER:
        path = os.path.join(g, "fixtures/v9", k + ".asm")
        body = open(path, encoding="utf-8").read().split("\n")
        if "\n".join(body[5:-2]) + "\n" != lists[k]:
            fail("%s.asm is not the verbatim listing" % k)
        src, labels = v4_tsv.source(path)
        mine = [r for r in words if r["kernel"] == k]
        if len(mine) != len(src) or len(src) != count[k]:
            fail("%s: %d rows, %d instructions" % (k, len(mine), len(src)))
        for i, (r, (line, text)) in enumerate(zip(mine, src)):
            p = 0x9000 + i
            if (int(r["line"]), r["text"], int(r["pm_addr"], 16)) != (line, text, p):
                fail("%s row %d: %r" % (k, i, r))
            if body[line - 1].strip() != text or lists[k].split("\n")[line - 6].strip() != text:
                fail("%s row %d: line is not listing line + 5" % (k, i))
            have = v9_tsv.decode(int(r["linked_word"], 16), p)[1]
            want = v9_tsv.intended(text, labels, p)
            if have != want:
                fail("%s:%d %s: TR %r != listing %r" % (k, line, text, have, want))
            n += 1
    if n != len(words):
        fail("v9_words.tsv has %d rows, kernels %d" % (len(words), n))
    chk = rows(os.path.join(g, "fixtures/v9_check.tsv"))
    if len(chk) != n or any(r["verdict"] != "agree" or r["asm_warnings"] != "-" for r in chk):
        fail("v9_check.tsv: not all agree without warnings")
    obs = [r for r in chk if r["kernel"] == "echo4" and r["text"] == "R4 = DM(2, I5);"]
    if len(obs) != 1 or obs[0]["linked_word"] != "aa0400000002" or obs[0]["tr_ref"] != "T15":
        fail("echo4 R4 = DM(2, I5): no longer Type 15 aa0400000002")
    print("kernels ok: %d rows; R4 = DM(2, I5) -> Type 15" % n)


def sections(g):
    """f16_v9.asm instruction texts -> section name, in file order."""
    out, sec = [], None
    for raw in open(os.path.join(g, "fixtures/f16_v9.asm"), encoding="utf-8"):
        t = raw.strip()
        if t.startswith("! section "):
            sec = t[len("! section "):]
        elif t and not t.startswith("!") and not t.startswith("."):
            out.append((sec, t))
    return out


def classify(w):
    """DOMAIN_V9 s.1 decoder rules, from bits only: the v0.9 op, or 'unsupported: why'."""
    t3, top = w >> 45, w >> 40
    if t3 == 0b010:
        u, g, d, cond, ur, c = w >> 44 & 1, w >> 32 & 1, w >> 31 & 1, w >> 33 & 31, w >> 23 & 0xFF, w & 0x7FFFFF
        if g or c or cond != 31 or ur > 15:
            return "unsupported: Type 3 G/COMPUTE/COND/ureg"
        return "dm_%s_%s" % ("store" if d else "load", "post" if u else "pre")
    if t3 == 0b011 and not w >> 44 & 1:
        g, d, u, cond, c = w >> 40 & 1, w >> 39 & 1, w >> 38 & 1, w >> 33 & 31, w & 0x7FFFFF
        if g or c or cond != 31:
            return "unsupported: Type 4 G/COMPUTE/COND"
        return "dm_%s_%s6" % ("store" if d else "load", "post" if u else "pre")
    if t3 == 0b101:
        if w >> 44 & 1 or w >> 32 & 0xFF > 15:
            return "unsupported: Type 15 G/ureg"
        return "dm_store" if w >> 40 & 1 else "dm_load"
    if w >> 42 == 0b000100:
        g, d, ur = w >> 41 & 1, w >> 40 & 1, w >> 32 & 0xFF
        if g:
            return "unsupported: Type 14 G"
        if ur <= 15:
            return "dm_store_abs" if d else "dm_load_abs"
        if 0x10 <= ur < 0x50 and ur & 0xF < 8:
            return "dag_store_abs" if d else "dag_load_abs"
        return "unsupported: Type 14 ureg"
    if top == 0x0F:
        ur = w >> 32 & 0xFF
        if ur <= 15:
            return "load_imm"
        if 0x10 <= ur < 0x50 and ur & 0xF < 8:
            return "dag_load_imm"
        return "unsupported: Type 17 ureg"
    return "unsupported: type"


def expected_op(sec, t):
    store = re.match(r"(?:IF TRUE )?(?:DM|PM)\(", t) is not None
    ls = "store" if store else "load"
    if sec == "T3":
        return "dm_%s_%s" % (ls, "post" if re.search(r"\(I\d", t) else "pre")
    if sec == "T4post":
        return "dm_%s_post6" % ls
    if sec == "T4pre":
        return "dm_%s_pre6" % ls
    if sec == "T15":
        return "dm_" + ls
    if sec == "T17":
        return "dag_load_imm"
    if sec == "T14":
        return "dag_%s_abs" % ls
    raise KeyError(sec)


def corpus_rows(g):
    fx = os.path.join(g, "fixtures")
    return rows(os.path.join(fx, "asm21k_words_v9.tsv")), rows(os.path.join(fx, "asm21k_linked_v9.tsv"))


def corpus(root, g):
    import tempfile
    import gen_v9_corpus
    import tr_check
    from make_tsv import instruction_lines
    tr_check.SAME_DAG_RULE = True
    fx = os.path.join(g, "fixtures")
    with tempfile.TemporaryDirectory() as td:
        gp = os.path.join(td, "f16_v9.asm")
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            gen_v9_corpus.main(gp)
        if open(gp, encoding="utf-8").read() != open(os.path.join(fx, "f16_v9.asm"), encoding="utf-8").read():
            fail("f16_v9.asm is not the gen_v9_corpus.py output")
    src = instruction_lines(os.path.join(fx, "f16_v9.asm"))
    w, lk = corpus_rows(g)
    if rows(os.path.join(fx, "asm21k_relocs_v9.tsv")):
        fail("asm21k_relocs_v9.tsv is not empty")
    if [(int(r["line"]), r["text"]) for r in w] != src or [(r["line"], r["text"], r["word"]) for r in lk] != \
            [(r["line"], r["text"], r["word"]) for r in w]:
        fail("corpus rows differ from f16_v9.asm")
    for i, b in enumerate(lk):
        if int(b["pm_addr"], 16) != 0x9000 + i:
            fail("pm_addr row %d" % i)
        exp = tr_check.build(b["text"], 0x9000 + i, {})
        if "%012x" % exp != b["word"]:
            fail("line %s %s: g21k %s TR %012x" % (b["line"], b["text"], b["word"], exp))
    tc = rows(os.path.join(fx, "tr_check_v9.tsv"))
    if len(tc) != len(w) or any(r["verdict"] != "agree" for r in tc):
        fail("tr_check_v9.tsv not all agree")
    secs = sections(g)
    if [t for _s, t in secs] != [r["text"] for r in w] or {s for s, _t in secs} != INSIDE | NEIGHBOURS:
        fail("f16_v9.asm sections")
    word = [int(r["word"], 16) for r in w]
    ops = {}
    for (sec, t), x in zip(secs, word):
        got = classify(x)
        if sec in INSIDE:
            if got != expected_op(sec, t):
                fail("%s %r: classified %s, expected %s" % (sec, t, got, expected_op(sec, t)))
            ops.setdefault(got, []).append(t)
        elif not got.startswith("unsupported"):
            fail("neighbour %r classified %s" % (t, got))
    want_ops = {"dm_load_post", "dm_store_post", "dm_load_pre", "dm_store_pre", "dm_load_post6", "dm_store_post6",
                "dm_load_pre6", "dm_store_pre6", "dm_load", "dm_store", "dag_load_imm", "dag_load_abs", "dag_store_abs"}
    if set(ops) != want_ops:
        fail("ops covered %r" % sorted(ops))
    for op in ("dm_load_post", "dm_store_post", "dm_load_pre", "dm_store_pre"):
        f = [re.findall(r"R(\d+)|I(\d)|M(\d)", t) for t in ops[op]]
        rr = {int(a) for x in f for a, _b, _c in x if a}
        ii = {int(b) for x in f for _a, b, _c in x if b}
        mm = {int(c) for x in f for _a, _b, c in x if c}
        pairs = {tuple(re.search(r"I(\d), M(\d)|M(\d), I(\d)", t).groups()) for t in ops[op]}
        if rr != set(range(16)) or ii != set(range(8)) or mm != set(range(8)) or len(pairs) != 64:
            fail("coverage %s: R %r I %r M %r, %d I/M pairs" % (op, rr, ii, mm, len(pairs)))
    for op in ("dm_load_post6", "dm_store_post6", "dm_load_pre6", "dm_store_pre6"):
        ds = {int(m) for t in ops[op] for m in re.findall(r"(-?\d+)(?=\)|, I)", t.replace("0x", "x"))}
        rr = {int(x) for t in ops[op] for x in re.findall(r"R(\d+)", t)}
        ii = {int(x) for t in ops[op] for x in re.findall(r"I(\d)", t)}
        if not set(range(-32, 32)) <= ds or rr != set(range(16)) or ii != set(range(8)):
            fail("coverage %s: data6 %d values, R %d, I %d" % (op, len(ds & set(range(-32, 32))), len(rr), len(ii)))
    for op in ("dag_load_imm", "dag_load_abs", "dag_store_abs"):
        regs = {m for t in ops[op] for m in re.findall(r"\b([IMLB][0-7])\b", t)}
        if regs != {"%s%d" % (c, k) for c in "IMLB" for k in range(8)}:
            fail("coverage %s: %d DAG1 registers" % (op, len(regs)))
    t15 = [t for t in ops["dm_load"] + ops["dm_store"]]
    vals = {int(m, 0) for t in t15 for m in re.findall(r"DM\((-?(?:0x[0-9A-F]+|\d+)), I", t)}
    if not ({-32, 0, 31} <= vals and {32, -33, 0xC100, 0xFFFFFFFF} <= vals):
        fail("coverage: DM(<n>, Ia) inside and outside 6 bits")
    texts = [t for s, t in secs if s in NEIGHBOURS]
    for what, rx in (("PM", r".*PM\("), ("DAG2 register", r".*\b[IMLB](?:8|9|1[0-5])\b"),
                     ("conditional move", r"IF (?:EQ|NE|LT|GE|LE|GT) .*DM\("), ("MODIFY", r"MODIFY\("),
                     ("compute plus move", r".+, (?:\w+ = )?DM\(")):
        if not any(re.match(rx, t) for t in texts):
            fail("coverage: neighbour %s" % what)
    print("corpus ok: %d rows, %d in-contract, %d v0.9 ops" % (len(w), sum(len(v) for v in ops.values()), len(ops)))


def reject(root, g):
    import tr_check
    tr_check.SAME_DAG_RULE = True
    fx = os.path.join(g, "fixtures")
    spec = rows(os.path.join(fx, "reject_v9.tsv"))
    out = rows(os.path.join(fx, "asm21k_reject_v9.tsv"))
    if [(r["expect"], r["text"]) for r in spec] != [(r["expect"], r["text"]) for r in out]:
        fail("asm21k_reject_v9.tsv rows differ from reject_v9.tsv")
    seen = set()
    for r in out:
        t = r["text"]
        if r["got"] == "hang":
            fail("%s: assembler hang" % t)
        if r["got"].startswith("accept"):
            if t in KNOWN_UNDEFINED:
                if r["word"] != KNOWN_UNDEFINED[t] or r["expect"] != "undefined":
                    fail("%s: undefined spelling now %s" % (t, r["word"]))
                seen.add(t)
                continue
            try:
                exp = tr_check.build(t, 0x9000, {"NEG_END": 0x9001})
            except tr_check.NotInTR:
                if t not in KNOWN_ACCEPTED or r["word"] != KNOWN_ACCEPTED[t] or \
                        not r["tr_verdict"].startswith("not-in-tr") or r["match"] != "DIFFERS":
                    fail("%s: unexpected not-in-tr row (word %s)" % (t, r["word"]))
                if (r["got"] == "accept+warning") != (t in WRAP):
                    fail("%s: warning state %s" % (t, r["got"]))
                seen.add(t)
                continue
            except tr_check.Uncovered:
                if t != "IF NOT LCE MODIFY(I3, M1);" or r["word"] != "041ec8000000":
                    fail("%s: uncovered" % t)
                continue
            if "%012x" % exp != r["word"] or r["tr_verdict"] != "agree":
                fail("%s: g21k %s TR %012x" % (t, r["word"], exp))
            if r["expect"] != "accept" or r["match"] != "as expected" or r["got"] != "accept":
                fail("%s: accepted but expected %s" % (t, r["expect"]))
        elif r["got"] != "reject" or r["word"] != "-" or r["expect"] != "reject" or r["match"] != "as expected":
            fail("%s: rejected row %r" % (t, r))
    if seen != set(KNOWN_ACCEPTED) | set(KNOWN_UNDEFINED):
        fail("known acceptances not all present: %r" % sorted(set(KNOWN_ACCEPTED) | set(KNOWN_UNDEFINED) - seen))
    print("reject ok: %d rows, %d accepted (%d the TR excludes), %d rejected" % (
        len(out), sum(r["got"].startswith("accept") for r in out), len(KNOWN_ACCEPTED),
        sum(r["got"] == "reject" for r in out)))


def ucode(name):
    name = "R" + name[1:] if name[0] == "F" else name
    if name[0] == "R":
        return int(name[1:])
    return UCLASS[name[0]] + int(name[1:])


def field_check(sec, t, w):
    """Assert the TR bit positions of one in-contract word against its text."""
    num = r"(-?(?:0x[0-9A-Fa-f]+|\d+))"
    if sec == "T3":
        m = re.fullmatch(r"(?:(\w+) = )?DM\((I|M)(\d), (I|M)(\d)\)(?: = (\w+))?;", t)
        post = m[2] == "I"
        i, mm = (int(m[3]), int(m[5])) if post else (int(m[5]), int(m[3]))
        d, u = (1, m[6]) if m[6] else (0, m[1])
        return (w >> 45 == 0b010 and w >> 44 & 1 == post and w >> 41 & 7 == i and w >> 38 & 7 == mm and
                w >> 33 & 31 == 31 and w >> 32 & 1 == 0 and w >> 31 & 1 == d and w >> 23 & 0xFF == ucode(u) and
                w & 0x7FFFFF == 0)
    if sec in ("T4post", "T4pre"):
        m = re.fullmatch(r"(?:IF TRUE )?(?:(\w+) = )?DM\((?:I(\d), %s|%s, I(\d))\)(?: = (\w+))?;" % (num, num), t)
        post = m[2] is not None
        i, dv = (int(m[2]), int(m[3], 0)) if post else (int(m[5]), int(m[4], 0))
        d, r = (1, m[6]) if m[6] else (0, m[1])
        return (w >> 45 == 0b011 and w >> 44 & 1 == 0 and w >> 41 & 7 == i and w >> 40 & 1 == 0 and
                w >> 39 & 1 == d and w >> 38 & 1 == post and w >> 33 & 31 == 31 and
                w >> 27 & 0x3F == dv & 0x3F and w >> 23 & 0xF == ucode(r) and w & 0x7FFFFF == 0)
    if sec == "T15":
        m = re.fullmatch(r"(?:(\w+) = )?DM\(%s, I(\d)\)(?: = (\w+))?;" % num, t)
        d, r = (1, m[4]) if m[4] else (0, m[1])
        return (w >> 45 == 0b101 and w >> 44 & 1 == 0 and w >> 41 & 7 == int(m[3]) and w >> 40 & 1 == d and
                w >> 32 & 0xFF == ucode(r) and w & 0xFFFFFFFF == int(m[2], 0) & 0xFFFFFFFF)
    if sec == "T17":
        m = re.fullmatch(r"(\w+) = %s;" % num, t)
        return w >> 40 == 0x0F and w >> 32 & 0xFF == ucode(m[1]) and w & 0xFFFFFFFF == int(m[2], 0) & 0xFFFFFFFF
    if sec == "T14":
        m = re.fullmatch(r"(?:(\w+) = )?DM\((0x[0-9A-F]+)\)(?: = (\w+))?;", t)
        d, r = (1, m[3]) if m[3] else (0, m[1])
        return (w >> 42 == 0b000100 and w >> 41 & 1 == 0 and w >> 40 & 1 == d and w >> 32 & 0xFF == ucode(r) and
                w & 0xFFFFFFFF == int(m[2], 16))
    raise KeyError(sec)


def fields(root, g):
    import v9_tsv
    _w, lk = corpus_rows(g)
    for i, r in enumerate(lk):
        p = 0x9000 + i
        try:
            have = v9_tsv.decode(int(r["word"], 16), p)[1]
        except (ValueError, KeyError) as e:
            fail("line %s %s: decode error %s" % (r["line"], r["text"], e))
        want = v9_tsv.intended(r["text"], {}, p)
        if have != want:
            fail("line %s %s: TR decode %r != text %r" % (r["line"], r["text"], have, want))
    n = 0
    for (sec, t), r in zip(sections(g), lk):
        if sec in INSIDE:
            if not field_check(sec, t, int(r["word"], 16)):
                fail("%s %s: field positions (word %s)" % (sec, t, r["word"]))
            n += 1
    words = {r["text"]: int(r["word"], 16) for r in lk}
    rej = {r["text"]: r["word"] for r in rows(os.path.join(g, "fixtures/asm21k_reject_v9.tsv"))}
    for t, dv in WRAP.items():
        x = int(rej[t], 16)
        if x >> 45 != 0b011 or v9_tsv.v6_tsv.sext6(x >> 27 & 0x3F) != dv:
            fail("%s: DATA field %d, expected the 6-bit wrap %d" % (t, x >> 27 & 0x3F, dv))
    checks = [
        (words["R0 = DM(I0, M3);"] == 0x50FE00000000 and words["R0 = DM(M3, I0);"] == 0x40FE00000000,
         "Type 3 U bit 44: 1 = postmodify (Ia, Mb), 0 = premodify (Mb, Ia) (TR Table A-5)"),
        (words["DM(I0, M3) = R0;"] >> 31 & 1 == 1 and words["R0 = DM(I0, M3);"] >> 31 & 1 == 0,
         "Type 3 D bit 31: 1 = write"),
        (words["R4 = PM(I13, M10);"] >> 32 & 1 == 1 and words["R4 = PM(I13, 2);"] >> 40 & 1 == 1 and
         words["R7 = PM(7, I12);"] >> 44 & 1 == 1 and words["I12 = PM(0x9000);"] >> 41 & 1 == 1,
         "G = 1 for PM: Type 3 bit 32, Type 4 bit 40, Type 15 bit 44, Type 14 bit 41"),
        (words["IF TRUE R2 = DM(2, I5);"] == 0x6A3E11000000 and words["R2 = DM(I2, 2);"] == 0x647E11000000,
         "Type 4 U bit 38: 0 for (<data6>, Ia) (IF TRUE spelling), 1 for (Ia, <data6>)"),
        (words["R4 = DM(2, I5);"] == 0xAA0400000002 and words["R4 = DM(-32, I5);"] == 0xAA04FFFFFFE0,
         "DM(<data6>, Ia) without IF or compute is Type 15 (32-bit DATA, sign-extended)"),
        (words["R1 = R2 + R3, R4 = DM(2, I5);"] == 0x6A3E12001123,
         "DM(<data6>, Ia) with a compute is Type 4 U = 0 with the compute in 22:0"),
        (all(words["%s%d = DM(0xC210);" % (c, k)] >> 32 & 0xFF == UCLASS[c] + k
             for c in "IMLB" for k in range(8) if "%s%d = DM(0xC210);" % (c, k) in words) and
         words["B0 = DM(0xC000);"] >> 32 & 0xFF == 0x40 and words["M3 = 0xFFFFFFFF;"] == 0x0F23FFFFFFFF,
         "Table A-9 ureg codes I 0x10+k, M 0x20+k, L 0x30+k, B 0x40+k"),
        (all(words["IF %s R4 = DM(I5, M2);" % c] >> 33 & 31 == v9_tsv.tr_check.COND[c]
             for c in ("EQ", "NE", "LT", "GE", "LE", "GT")), "Type 3 COND 37:33 (UM Table 3-4)"),
        (all(words["IF %s R4 = DM(I5, 2);" % c] >> 33 & 31 == v9_tsv.tr_check.COND[c]
             for c in ("EQ", "NE", "LT", "GE", "LE", "GT")), "Type 4 COND 37:33"),
    ]
    for ok, what in checks:
        if not ok:
            fail(what)
    print("fields ok: %d corpus words decoded, %d field-checked, %d wraps, %d checks" % (
        len(lk), n, len(WRAP), len(checks)))


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ("kernels", "corpus", "reject", "fields"):
        raise SystemExit("usage: check_v9.py ROOT {kernels|corpus|reject|fields}")
    root = os.path.abspath(sys.argv[1])
    g = os.path.join(root, "research/g21k")
    sys.path.insert(0, os.path.join(g, "build"))
    globals()[sys.argv[2]](root, g)


if __name__ == "__main__":
    main()
