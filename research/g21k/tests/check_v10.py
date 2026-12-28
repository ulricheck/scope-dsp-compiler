#!/usr/bin/env python3
"""Offline checks of the committed contract v0.10 (shifter) g21k tables (no g21k needed).

SHARC Lab original code (2026-12-28).
usage: check_v10.py ROOT {kernels|corpus|reject|fields}

kernels  fixtures/v10/K.asm hold the V10-KERNELS.md listings verbatim; v10_words.tsv rows
         are the instruction lines in order from 0x9000 (line = listing line + 5), every
         linked word decodes (TR field layouts, build/v10_tsv.py) to the meaning of its
         text, and a few words are pinned (Type 6 data8 with DATAEX, bit6:len6, the
         Type 9 ELSE with a shifter compute).
corpus   asm21k_words_v10.tsv / asm21k_linked_v10.tsv cover f16_v10.asm (= gen_v10_corpus.py
         output) in order, no row is relocated, every word equals the TR-built word
         (build/tr_check.py with V10) and tr_check_v10.tsv says agree on every row. The
         in-contract sections classify from their bits (DOMAIN_V10 s.1 decoder rules) as the
         op their text names, every neighbour as unsupported. Coverage: R0-R15 in every
         field of every op in both forms, data8 -128..127, the bit6:len6 edges, every v0.3
         condition for every op in both forms, every op as the cop of RTS/JUMP/CALL (PC, n)
         with and without ELSE, and the neighbours.
reject   asm21k_reject_v10.tsv rows are reject_v10.tsv in order; every accepted word equals
         the TR-built word, or is one of KNOWN_ACCEPTED / KNOWN_UNDEFINED; hangs are exactly
         KNOWN_HANG; the data8 wrap rule (imm12 = value mod 4096) holds for every accepted
         out-of-range data8, and the v0.10 decoder rejects exactly those whose DATAEX is
         not sext(DATA[7]).
fields   the TR-only decode (v10_tsv.decode) gives the meaning of every corpus word; Type 2
         CU/OPCODE/RN/RX/RY, Type 6 COND/DATAEX/SHIFTOP/DATA/RN/RX and Type 9/11 fields are
         asserted against the text; shiftop_v10.tsv regenerates from the committed corpus
         and says SHIFTOP = OPCODE[7:2] for all 15 ops.
Exit 0 on success, 1 with a message naming the first failing row.
"""
import csv
import os
import re
import sys

KNOWN_HANG = {"R1 = FEXT R2 BY 8;", "R1 = FDEP R2 BY 8;", "R1 = LSHIFT R2 BY;"}
# text -> asm21k word; the TR excludes the form (not-in-tr), asm21k accepts it silently
KNOWN_ACCEPTED = {
    "R1 = LSHIFT R2 BY 128;": "023e00008012", "R1 = LSHIFT R2 BY 255;": "023e0000ff12",
    "R1 = LSHIFT R2 BY 0x80;": "023e00008012", "R1 = LSHIFT R2 BY 0xFF;": "023e0000ff12",
    "R1 = LSHIFT R2 BY 256;": "023e08000012", "R1 = LSHIFT R2 BY 1000;": "023e1800e812",
    "R1 = LSHIFT R2 BY 2047;": "023e3800ff12", "R1 = LSHIFT R2 BY 2048;": "023e40000012",
    "R1 = LSHIFT R2 BY 4095;": "023e7800ff12", "R1 = LSHIFT R2 BY 4096;": "023e00000012",
    "R1 = LSHIFT R2 BY -129;": "023e78007f12", "R1 = LSHIFT R2 BY -200;": "023e78003812",
    "R1 = LSHIFT R2 BY -256;": "023e78000012", "R1 = LSHIFT R2 BY -2048;": "023e40000012",
    "R1 = LSHIFT R2 BY -2049;": "023e3800ff12", "R1 = LSHIFT R2 BY 0xFFFFFFFF;": "023e7800ff12",
    "R1 = LSHIFT R2 BY 0x100000000;": "023e7800ff12", "R1 = ROT R2 BY 300;": "023e08022c12",
    "R1 = BSET R2 BY 200;": "023e0030c812", "R1 = BSET R2 BY 0x80;": "023e00308012",
    "BTST R2 BY 255;": "023e0033ff02", "BTST R2 BY 128;": "023e00338002",
    "R1 = FDEP R2 BY -1:8;": "023e10113f12", "R1 = FDEP R2 BY 8:-1;": "023e7811c812",
    "R1 = FDEP R2 BY -64:8;": "023e10110012", "R1 = FDEP R2 BY 0:-64;": "023e00110012",
    "R1 = FDEP R2 BY -65:8;": "023e10113f12", "R1 = FDEP R2 BY 63:-1;": "023e7811ff12",
    "R1 = FEXT R2 BY 8:8 (EX);": "023e10100812", "R1 = FEXT R2 BY R3 (EX);": "013e00240123",
    "JUMP (PC, 3), ELSE R1 = LSHIFT R2 BY R3;": "093e1a200123", "RTS, ELSE R1 = LSHIFT R2 BY R3;": "0a3e02200123",
}
KNOWN_UNDEFINED = {  # expression / spacing spellings asm21k evaluates (expect = undefined)
    "R1 = LSHIFT R2 BY +3;": "023e00000312", "R1 = LSHIFT R2 BY 1+2;": "023e00000312",
    "R1 = LSHIFT R2 BY -0;": "023e00000012", "R1 = LSHIFT R2 BY 2*3;": "023e00000612",
    "R1 = FDEP R2 BY 8 : 8;": "023e10110812", "R1 = FDEP R2 BY 4+4:8;": "023e10110812",
    "R1 = FDEP R2 BY 0x08:010;": "023e10118812", "R1 = LSHIFT R2 BY -3 ;": "023e7800fd12",
    "R1=LSHIFT R2 BY-3;": "023e7800fd12", "r1 = lshift r2 by -3;": "023e7800fd12",
}
INSIDE = {"R", "D8", "FLD", "RANGE", "COND", "COP"}
NEIGHBOURS = {"X-EXP", "X-T6DM", "X-SVSZ", "X-T3"}
V3 = {"EQ": 0, "LT": 1, "LE": 2, "NE": 16, "GE": 17, "GT": 18, "TRUE": 31}
D8_NAMES = ("lshift", "or_lshift", "ashift", "or_ashift", "rot", "bclr", "bset", "btgl", "btst")
FLD_NAMES = ("fdep", "or_fdep", "fdep_se", "or_fdep_se", "fext", "fext_se")


def rows(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def fail(msg):
    print("FAIL: " + msg)
    sys.exit(1)


def setup():
    import tr_check
    import v10_tsv
    tr_check.V10 = tr_check.SAME_DAG_RULE = True
    v10_tsv.install()
    return tr_check, v10_tsv


def kernels(root, g):
    import v4_tsv
    _tc, v10_tsv = setup()
    md = open(os.path.join(root, "integration/kernels/V10-KERNELS.md"), encoding="utf-8").read()
    lists = {m[1]: m[2] for m in re.finditer(r"### (\w+) .*?\n```\n(.*?)```", md, re.S)}
    if sorted(lists) != sorted(v10_tsv.ORDER):
        fail("V10-KERNELS.md kernels %r" % sorted(lists))
    words = rows(os.path.join(g, "fixtures/v10_words.tsv"))
    count = {"shifts": 19, "fields": 17, "bits": 18}  # instruction lines of each listing
    n = 0
    for k in v10_tsv.ORDER:
        path = os.path.join(g, "fixtures/v10", k + ".asm")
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
            have = v10_tsv.decode(int(r["linked_word"], 16), p)[1]
            want = v10_tsv.intended(text, labels, p)
            if have != want:
                fail("%s:%d %s: TR %r != listing %r" % (k, line, text, have, want))
            n += 1
    if n != len(words):
        fail("v10_words.tsv has %d rows, kernels %d" % (len(words), n))
    chk = rows(os.path.join(g, "fixtures/v10_check.tsv"))
    if len(chk) != n or any(r["verdict"] != "agree" or r["asm_warnings"] != "-" for r in chk):
        fail("v10_check.tsv: not all agree without warnings")
    pin = {(r["kernel"], r["text"]): r["linked_word"] for r in words}
    for key, w in ((("shifts", "R5 = LSHIFT R0 BY -16;"), "023e7800f050"),
                   (("shifts", "R6 = R6 OR ASHIFT R7 BY 1;"), "023e00090167"),
                   (("fields", "R4 = FEXT R0 BY 24:8 (SE);"), "023e10121840"),
                   (("fields", "R8 = R8 OR FDEP R2 BY 4:12 (SE);"), "023e181b0482"),
                   (("bits", "BTST R4 BY 31;"), "023e00331f04"),
                   (("bits", "IF LT JUMP (PC, bits_neg), ELSE R6 = ASHIFT R0 BY R7;"), "090212204607")):
        if pin.get(key) != w:
            fail("%s %s: linked word %s, pinned %s" % (key[0], key[1], pin.get(key), w))
    print("kernels ok: %d rows, %d pinned words" % (n, 6))


def sections(g):
    out, sec = [], None
    for raw in open(os.path.join(g, "fixtures/f16_v10.asm"), encoding="utf-8"):
        t = raw.strip()
        if t.startswith("! section "):
            sec = t[len("! section "):]
        elif t and not t.startswith("!") and not t.startswith("."):
            out.append((sec, t))
    return out


def shifter_class(c, v10_tsv):
    if c >> 22 & 1 or c >> 20 & 3 != 2:
        return "unsupported: not a shifter compute"
    op = c >> 12 & 0xFF
    if op not in v10_tsv.B6:
        return "unsupported: opcode 0x%02x" % op
    name = v10_tsv.B6[op][0]
    if name == "btst" and c >> 8 & 0xF:
        return "unsupported: btst RN"
    return name + "_r"


def classify(w, v10_tsv):
    """DOMAIN_V10 s.1 (with DOMAIN_V6 for the cop forms), from bits only."""
    top, cond = w >> 40, w >> 33 & 0x1F
    if w >> 45 == 0b100:
        return "unsupported: Type 6 with data access"
    if top in (0x01, 0x02, 0x09, 0x0A) and cond not in V3.values():
        return "unsupported: COND %d" % cond
    if top == 0x01:
        if w >> 38 & 3 or w >> 23 & 0x3FF:
            return "unsupported: Type 2 blank bits"
        return shifter_class(w & 0x7FFFFF, v10_tsv)
    if top == 0x02:
        if w >> 38 & 3 or w >> 31 & 3 or w >> 22 & 0x1F:
            return "unsupported: Type 6 blank bits"
        op, dx, data = (w >> 16 & 0x3F) << 2, w >> 27 & 0xF, w >> 8 & 0xFF
        if op not in v10_tsv.B6:
            return "unsupported: SHIFTOP"
        name = v10_tsv.B6[op][0]
        if op not in v10_tsv.FIELD_OPS and dx != (0xF if data & 0x80 else 0):
            return "unsupported: DATAEX != sext(DATA[7])"
        if name == "btst" and w >> 4 & 0xF:
            return "unsupported: btst RN"
        return name + "_i"
    if top in (0x09, 0x0A):
        if w >> 38 & 1 or w >> 23 & 3 or (top == 0x0A and (w >> 39 & 1 or w >> 27 & 0x3F)):
            return "unsupported: A/CI/LR/blank bits"
        if w >> 25 & 1 and cond == 31:
            return "unsupported: ELSE with TRUE"
        comp = shifter_class(w & 0x7FFFFF, v10_tsv)
        if comp.startswith("unsupported"):
            return comp
        kind = "rts" if top == 0x0A else ("call_pc6" if w >> 39 & 1 else "jump_pc6")
        return kind + "|" + comp
    return "unsupported: type"


def text_op(sec, t, v10_tsv):
    m = re.fullmatch(r"(?:IF ((?:NOT )?\w+) )?(.*);", t)
    body = m[2]
    kind = None
    mm = re.fullmatch(r"(RTS|JUMP|CALL)(?: \(PC, -?\d+\))?(?: \(DB\))?, (?:ELSE )?(.*)", body)
    if mm:
        kind = {"RTS": "rts", "JUMP": "jump_pc6", "CALL": "call_pc6"}[mm[1]]
        body = mm[2]
    a = v10_tsv.shift_text(body)
    if a is None:
        return None, m[1]
    name = a.split(":")[0]
    return (kind + "|" + name if kind else name), m[1]


def corpus_rows(g):
    fx = os.path.join(g, "fixtures")
    return rows(os.path.join(fx, "asm21k_words_v10.tsv")), rows(os.path.join(fx, "asm21k_linked_v10.tsv"))


def corpus(root, g):
    import contextlib
    import io
    import tempfile
    import gen_v10_corpus
    from make_tsv import instruction_lines
    tr_check, v10_tsv = setup()
    fx = os.path.join(g, "fixtures")
    with tempfile.TemporaryDirectory() as td:
        gp = os.path.join(td, "f16_v10.asm")
        with contextlib.redirect_stdout(io.StringIO()):
            gen_v10_corpus.main(gp)
        if open(gp, encoding="utf-8").read() != open(os.path.join(fx, "f16_v10.asm"), encoding="utf-8").read():
            fail("f16_v10.asm is not the gen_v10_corpus.py output")
    src = instruction_lines(os.path.join(fx, "f16_v10.asm"))
    w, lk = corpus_rows(g)
    if rows(os.path.join(fx, "asm21k_relocs_v10.tsv")):
        fail("asm21k_relocs_v10.tsv is not empty")
    if [(int(r["line"]), r["text"]) for r in w] != src or [(r["line"], r["text"], r["word"]) for r in lk] != \
            [(r["line"], r["text"], r["word"]) for r in w]:
        fail("corpus rows differ from f16_v10.asm")
    for i, b in enumerate(lk):
        if int(b["pm_addr"], 16) != 0x9000 + i:
            fail("pm_addr row %d" % i)
        exp = tr_check.build(b["text"], 0x9000 + i, {})
        if isinstance(exp, tuple) or "%012x" % exp != b["word"]:
            fail("line %s %s: g21k %s TR %r" % (b["line"], b["text"], b["word"], exp))
    tc = rows(os.path.join(fx, "tr_check_v10.tsv"))
    if len(tc) != len(w) or any(r["verdict"] != "agree" for r in tc):
        fail("tr_check_v10.tsv not all agree")
    secs = sections(g)
    if [t for _s, t in secs] != [r["text"] for r in w] or {s for s, _t in secs} != INSIDE | NEIGHBOURS:
        fail("f16_v10.asm sections")
    got_ops = {}
    for (sec, t), r in zip(secs, w):
        x = int(r["word"], 16)
        got = classify(x, v10_tsv)
        if sec in INSIDE:
            want, cond = text_op(sec, t, v10_tsv)
            if got != want:
                fail("%s %r: classified %s, expected %s" % (sec, t, got, want))
            got_ops.setdefault((sec, want), []).append((t, cond))
        elif not got.startswith("unsupported"):
            fail("neighbour %r classified %s" % (t, got))
    names = D8_NAMES + FLD_NAMES
    for name in names:                                     # R0-R15 in every used field, both forms
        for form, secs_ in (("_r", ("R",)), ("_i", ("D8", "FLD"))):
            ts = [t for s in secs_ for t, _c in got_ops.get((s, name + form), [])]
            regs = {}
            for t in ts:
                body = re.sub(r"^IF \S+ ", "", t)
                for role, v in zip(("n", "x", "y") if name != "btst" else ("x", "y"), re.findall(r"R(\d+)", body)):
                    regs.setdefault(role, set()).add(int(v))
            if name.startswith("or_"):
                regs.pop("x", None)                        # Rn = Rn OR ... : 2nd R is Rn again
                regs = {"n": regs.get("n", set()), "x": {int(re.findall(r"R(\d+)", t)[2]) for t in ts}}
                if form == "_r":
                    regs["y"] = {int(re.findall(r"R(\d+)", t)[3]) for t in ts}
            want_roles = {"n", "x", "y"} if form == "_r" else {"n", "x"}
            if name == "btst":
                want_roles -= {"n"}
            if {k for k in regs} < want_roles or any(regs[k] != set(range(16)) for k in want_roles):
                fail("coverage %s%s: registers %r" % (name, form, {k: sorted(v) for k, v in regs.items()}))
    for name in ("lshift", "bclr"):
        vals = {int(re.search(r"BY (-?\d+);", t)[1]) for t, _c in got_ops[("D8", name + "_i")]
                if re.search(r"BY (-?\d+);", t)}
        if not set(range(-128, 128)) <= vals:
            fail("coverage: data8 -128..127 for %s" % name)
    for name in D8_NAMES:
        vals = {int(m, 0) for t, _c in got_ops[("D8", name + "_i")] for m in re.findall(r"BY (-?\w+);", t)}
        if not ({0, -1, 31, -31} <= vals):
            fail("coverage: data8 edges for %s" % name)
    for name in FLD_NAMES:
        pairs = {tuple(int(v) for v in m) for t, _c in got_ops[("FLD", name + "_i")]
                 for m in re.findall(r"BY (\d+):(\d+)", t)}
        if not ({(0, 1), (31, 1), (0, 32), (1, 31), (16, 16)} <= pairs and any(b + ln == 32 for b, ln in pairs)):
            fail("coverage: bit6:len6 edges for %s" % name)
        rng = {tuple(int(v) for v in m) for t, _c in got_ops[("RANGE", name + "_i")]
               for m in re.findall(r"BY (\d+):(\d+)", t)}
        if not {(0, 0), (63, 63), (32, 32), (31, 2)} <= rng:
            fail("coverage: out-of-domain fields for %s" % name)
    for name in names:
        for form in ("_r", "_i"):
            conds = {c or "TRUE" for t, c in got_ops.get(("COND", name + form), [])}
            if conds != set(V3):
                fail("coverage: IF c for %s%s: %r" % (name, form, sorted(conds)))
        cops = got_ops
        for kind in ("rts", "jump_pc6", "call_pc6"):
            ts = [t for t, _c in cops.get(("COP", "%s|%s_r" % (kind, name)), [])]
            if not any(", ELSE " in t for t in ts) or not any(", ELSE " not in t for t in ts):
                fail("coverage: %s as the cop of %s with and without ELSE" % (name, kind))
    for name in D8_NAMES[:5]:
        if not got_ops.get(("RANGE", name + "_i")):
            fail("coverage: out-of-domain count for %s" % name)
    texts = {s: [t for s2, t in secs if s2 == s] for s in NEIGHBOURS}
    for what, s, rx in (("EXP", "X-EXP", r"R\d+ = EXP R\d+;"), ("EXP (EX)", "X-EXP", r".*EXP R\d+ \(EX\);"),
                        ("LEFTZ", "X-EXP", r".*LEFTZ"), ("LEFTO", "X-EXP", r".*LEFTO"),
                        ("FPACK", "X-EXP", r".*FPACK"), ("FUNPACK", "X-EXP", r".*FUNPACK"),
                        ("Type 6 DM", "X-T6DM", r".*, (?:R\d+ = )?DM\("), ("Type 6 PM", "X-T6DM", r".*, (?:R\d+ = )?PM\("),
                        ("SV", "X-SVSZ", r"IF SV "), ("NOT SV", "X-SVSZ", r"IF NOT SV "),
                        ("SZ", "X-SVSZ", r"IF SZ "), ("NOT SZ", "X-SVSZ", r"IF NOT SZ ")):
        if not any(re.match(rx, t) for t in texts[s]):
            fail("coverage: neighbour %s" % what)
    print("corpus ok: %d rows, %d in-contract, %d op/section groups" % (
        len(w), sum(len(v) for v in got_ops.values()), len(got_ops)))


def wrap12(text):
    """The value asm21k writes into DATAEX:DATA for an out-of-range data8 text (OBS rule)."""
    v = int(re.search(r"BY (-?(?:0x[0-9A-Fa-f]+|\d+));", text)[1], 0)
    v = max(-(1 << 31), min(v, (1 << 32) - 1))          # 32-bit saturation (as v0.9 Types 14/15/17)
    return v & 0xFFF


def reject(root, g):
    tr_check, v10_tsv = setup()
    fx = os.path.join(g, "fixtures")
    spec = rows(os.path.join(fx, "reject_v10.tsv"))
    out = rows(os.path.join(fx, "asm21k_reject_v10.tsv"))
    if [(r["expect"], r["text"]) for r in spec] != [(r["expect"], r["text"]) for r in out]:
        fail("asm21k_reject_v10.tsv rows differ from reject_v10.tsv")
    seen, hangs, wraps = set(), set(), 0
    for r in out:
        t = r["text"]
        if r["got"] == "hang":
            if t not in KNOWN_HANG:
                fail("%s: assembler hang" % t)
            hangs.add(t)
            continue
        if r["got"].startswith("accept"):
            if r["got"] != "accept":
                fail("%s: warning %s" % (t, r["message"]))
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
                seen.add(t)
                x = int(r["word"], 16)
                if re.fullmatch(r"(?:R\d+ = )?(?:LSHIFT|ROT|BSET|BTST) R\d+ BY -?(?:0x[0-9A-Fa-f]+|\d+);", t):
                    if (x >> 27 & 0xF) << 8 | (x >> 8 & 0xFF) != wrap12(t):
                        fail("%s: DATAEX:DATA %03x, wrap rule %03x" % (t, (x >> 27 & 0xF) << 8 | (x >> 8 & 0xFF),
                                                                     wrap12(t)))
                    sext_ok = (x >> 27 & 0xF) == (0xF if x >> 15 & 1 else 0)
                    if classify(x, v10_tsv).startswith("unsupported") == sext_ok:
                        fail("%s: v0.10 decoder class %s" % (t, classify(x, v10_tsv)))
                    wraps += 1
                continue
            if isinstance(exp, tuple) or "%012x" % exp != r["word"] or r["tr_verdict"] != "agree":
                fail("%s: g21k %s TR %r" % (t, r["word"], exp))
            if r["expect"] != "accept" or r["match"] != "as expected":
                fail("%s: accepted but expected %s" % (t, r["expect"]))
        elif r["got"] != "reject" or r["word"] != "-" or r["expect"] != "reject" or r["match"] != "as expected":
            fail("%s: rejected row %r" % (t, r))
    if seen != set(KNOWN_ACCEPTED) | set(KNOWN_UNDEFINED) or hangs != KNOWN_HANG:
        fail("known rows not all present: %r" % sorted((set(KNOWN_ACCEPTED) | set(KNOWN_UNDEFINED) | KNOWN_HANG)
                                                      - seen - hangs))
    print("reject ok: %d rows, %d accepted (%d the TR excludes, %d data8 wraps), %d rejected, %d hangs" % (
        len(out), sum(r["got"].startswith("accept") for r in out), len(KNOWN_ACCEPTED), wraps,
        sum(r["got"] == "reject" for r in out), len(hangs)))


def field_check(sec, t, w, v10_tsv):
    """Assert the TR bit positions of one in-contract word against its text."""
    m = re.fullmatch(r"(?:IF ((?:NOT )?\w+) )?(.*);", t)
    cond = V3[m[1] or "TRUE"]
    body = m[2]
    head = None
    mm = re.fullmatch(r"(RTS|JUMP|CALL)(?: \(PC, (-?\d+)\))?( \(DB\))?, (ELSE )?(.*)", body)
    if mm:
        head, body = mm, mm[5]
    a = v10_tsv.shift_text(body)
    name, form = a.split(":")[0].rsplit("_", 1)
    op = {n: o for o, n, _s in v10_tsv.TABLE_B6}[name]
    regs = [int(v) for v in re.findall(r"R(\d+)", body)]
    if name.startswith("or_"):
        if regs[0] != regs[1]:
            return False
        regs = regs[1:]
    n, x = (0, regs[0]) if name == "btst" else (regs[0], regs[1])
    if form == "r":
        y = regs[-1]
        c = w & 0x7FFFFF
        ok = c >> 22 & 1 == 0 and c >> 20 & 3 == 2 and c >> 12 & 0xFF == op and c >> 8 & 0xF == n and \
            c >> 4 & 0xF == x and c & 0xF == y
        if head is None:
            return ok and w >> 40 == 0x01 and w >> 33 & 0x1F == cond and not w >> 23 & 0x3FF and not w >> 38 & 3
        if head[1] == "RTS":
            top_ok = w >> 40 == 0x0A and not w >> 27 & 0x3F
        else:
            top_ok = w >> 40 == 0x09 and w >> 39 & 1 == (head[1] == "CALL") and \
                v10_tsv.v9_tsv.v6_tsv.sext6(w >> 27 & 0x3F) == int(head[2])
        return ok and top_ok and w >> 33 & 0x1F == cond and w >> 26 & 1 == bool(head[3]) and \
            w >> 25 & 1 == bool(head[4]) and not w >> 24 & 1 and not w >> 38 & 1
    imm = re.search(r"BY (-?\w+)(?::(-?\w+))?", body)
    if op in v10_tsv.FIELD_OPS:
        v12 = int(imm[2], 0) << 6 | int(imm[1], 0)
    else:
        d = int(imm[1], 0)
        v12 = d & 0xFFF                                    # DATAEX = sext(DATA[7]) for -128..127
    return (w >> 40 == 0x02 and not w >> 38 & 3 and w >> 33 & 0x1F == cond and not w >> 31 & 3 and
            w >> 27 & 0xF == v12 >> 8 and not w >> 23 & 0xF and not w >> 22 & 1 and w >> 16 & 0x3F == op >> 2 and
            w >> 8 & 0xFF == v12 & 0xFF and w >> 4 & 0xF == n and w & 0xF == x)


def fields(root, g):
    import tempfile
    import v10_shiftop
    _tc, v10_tsv = setup()
    _w, lk = corpus_rows(g)
    for i, r in enumerate(lk):
        p = 0x9000 + i
        try:
            have = v10_tsv.decode(int(r["word"], 16), p)[1]
        except (ValueError, KeyError) as e:
            fail("line %s %s: decode error %s" % (r["line"], r["text"], e))
        want = v10_tsv.intended(r["text"], {}, p)
        if have != want:
            fail("line %s %s: TR decode %r != text %r" % (r["line"], r["text"], have, want))
    n = 0
    for (sec, t), r in zip(sections(g), lk):
        if sec in INSIDE:
            if not field_check(sec, t, int(r["word"], 16), v10_tsv):
                fail("%s %s: field positions (word %s)" % (sec, t, r["word"]))
            n += 1
    fx = os.path.join(g, "fixtures")
    with tempfile.TemporaryDirectory() as td:
        sp = os.path.join(td, "shiftop_v10.tsv")
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            rc = v10_shiftop.main(os.path.join(fx, "f16_v10.asm"), os.path.join(fx, "asm21k_linked_v10.tsv"), sp)
        if rc or open(sp, encoding="utf-8").read() != open(os.path.join(fx, "shiftop_v10.tsv"), encoding="utf-8").read():
            fail("shiftop_v10.tsv does not regenerate, or an op has SHIFTOP != OPCODE[7:2]")
    words = {r["text"]: int(r["word"], 16) for r in lk}
    checks = [
        (words["R1 = LSHIFT R2 BY 3, DM(I0, M0) = R4;"] == 0x803E82000312 and
         words["R9 = ROT R10 BY 8, R11 = PM(I8, M8);"] >> 44 == 0b1000 and
         words["R9 = ROT R10 BY 8, R11 = PM(I8, M8);"] >> 32 & 1 == 1,
         "Type 6 with access: 100 0, G bit 32 = 1 for PM, D bit 31 = 1 for a write"),
        (words["R0 = LSHIFT R3 BY -128;"] >> 27 & 0xF == 0xF and words["R15 = LSHIFT R2 BY 127;"] >> 27 & 0xF == 0,
         "Type 6 data8: DATAEX 1111 for negative, 0000 for positive"),
        (words["IF SV R1 = LSHIFT R2 BY R3;"] >> 33 & 0x1F == 7 and words["IF NOT SZ R1 = LSHIFT R2 BY R3;"] >> 33 & 0x1F == 24,
         "SV = 00111, NOT SZ = 11000 (UM Table 3-4)"),
        (all(words["R%d = EXP R%d;" % ((5 * k + 1) % 16, (3 * k + 2) % 16)] >> 12 & 0xFF == 0x80 for k in range(4)),
         "EXP opcode 1000 0000"),
    ]
    for ok, what in checks:
        if not ok:
            fail(what)
    print("fields ok: %d corpus words decoded, %d field-checked, shiftop table 15/15, %d checks" % (
        len(lk), n, len(checks)))


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ("kernels", "corpus", "reject", "fields"):
        raise SystemExit("usage: check_v10.py ROOT {kernels|corpus|reject|fields}")
    root = os.path.abspath(sys.argv[1])
    g = os.path.join(root, "research/g21k")
    sys.path.insert(0, os.path.join(g, "build"))
    globals()[sys.argv[2]](root, g)


if __name__ == "__main__":
    main()
