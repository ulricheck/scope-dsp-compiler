#!/usr/bin/env python3
"""Checks of the D-045 probe-ext IRQ tables (fixtures/probe_ext_irq_*.tsv; PROBE-EXT.md P1 stores of
IMASK, IRPTL, IMASKP).

SHARC Lab original code (2026-12-30). Needs only Python 3.10+; g21k is run only by `fixture`
when LAB_G21K_BUILD names a route-2 build and the local image sharc-lab-g21k-multilib:1 exists.
usage: check_probe_ext_irq.py ROOT {probes|fixture|consistency|fields|findings}

probes       fixtures/probe_ext_irq/*.s are exactly what build/gen_probe_ext_irq.py writes
fixture      with the toolchain: rerun build/assemble_probe_ext_irq.sh and require all 8 tables
             byte-identical; without it: exit 77 (CTest SKIP_RETURN_CODE)
consistency  tests/check_reloc.py consistency on this table set; every threeway row agrees
             (object = cdump = listing) and covers every PM word of the words table
fields       probe_ext_irq_fields/departures regenerate (build/probe_ext.py); each of the 87 P1 rows
             decodes, from TR bit positions alone (TR Table A-9 p. A-26, Type 14 p. A-63, Type 15
             p. A-66), as its text says and equals the tr_check.py word; the ASTAT/STKY/MODE1
             anchors equal probe_ext_words.tsv / v11_mode1_words.tsv
findings     pinned words, the rejects with their messages, the departures and relocations
Exit 0 on success, 1 with a message naming the first failing row, 77 = skipped.
"""
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "build"))
import check_probe_ext as cpe  # noqa: E402
import check_reloc  # noqa: E402
import gen_probe_ext_irq  # noqa: E402
import probe_ext  # noqa: E402

P = "probe_ext_irq"
TABLES = ("status", "words", "relocs", "symbols", "linked", "threeway", "fields", "departures")
CFG = dict(prefix=P, src="research/g21k/fixtures/probe_ext_irq", stub=check_reloc.STUB_G4,
           driver="assemble_probe_ext_irq.sh")
# TR Table A-9 (p. A-26), group 0111: IRPTL 1001, IMASK 1101, IMASKP 1111
SREG = {"IMASK": 0x7D, "IRPTL": 0x79, "IMASKP": 0x7F}
PINNED = {  # (source, text) -> (object word, linked word), OBS of asm21k
    ("p1_irptl_abs", "DM(0xC106)=IRPTL;"): ("11790000c106", "11790000c106"),
    ("p1_imask_abs", "DM(0xC106)=IMASK;"): ("117d0000c106", "117d0000c106"),
    ("p1_imaskp_abs", "DM(0xC106)=IMASKP;"): ("117f0000c106", "117f0000c106"),
    ("p1_irptl_ireg", "DM(0x1,I7)=IRPTL;"): ("af7900000001", "af7900000001"),
    ("p1_imask_ireg", "DM(0x1,I7)=IMASK;"): ("af7d00000001", "af7d00000001"),
    ("p1_imaskp_ireg", "DM(0x1,I7)=IMASKP;"): ("af7f00000001", "af7f00000001"),
    ("p1_irptl_abs", "DM(0x0000C10E)=IRPTL;"): ("11790000c10e", "11790000c10e"),
    ("p1_imask_abs", "DM(_out0)=IMASK;"): ("117d00000000", "117d0000c010"),
    ("p1_imaskp_data", "DM(_out0+3,I1)=IMASKP;"): ("a37f00000003", "a37f0000c013"),
    ("c_loads", "IRPTL=DM(0xC106);"): ("10790000c106", "10790000c106"),
    ("c_loads", "IMASK=DM(0x1,I7);"): ("ae7d00000001", "ae7d00000001"),
}
DEPARTURES = {("x_irq_addr33", "DM(0x100000000)=IMASK;"): ("ACCEPTED-TR-EXCLUDES", "117dffffffff")}
REJECTED = {
    "x_irq_compute": "Syntax Error", "x_irq_cond_abs": "Syntax Error",
    "x_irq_cond_i": "Illegal data file register", "x_irq_i8": "Illegal data memory index register",
    "x_irq_imaskx": "Syntax Error", "x_irq_pm_i7": "Illegal program memory index register",
    "x_irq_postmod": "Illegal data file register",
}
Fail = cpe.Fail


def load(root, name, prefix=P):
    return cpe.load(root, name, prefix)


def probes(root):
    with open(os.devnull, "w") as dn:
        save, sys.stdout = sys.stdout, dn
        try:
            rc = gen_probe_ext_irq.main(["--check", os.path.join(root, CFG["src"])])
        finally:
            sys.stdout = save
    if rc != 0:
        raise Fail("fixtures/probe_ext_irq/*.s differ from build/gen_probe_ext_irq.py")
    return "probes: %d probe sources equal the generator" % len(gen_probe_ext_irq.probes())


def consistency(root):
    check_reloc.CFG = CFG
    try:
        msg = check_reloc.consistency(root)
    except check_reloc.Fail as e:
        raise Fail(str(e))
    tw = load(root, "threeway")
    pm = {(r["source"], r["index"]): r["word"] for r in load(root, "words") if r["space"] == "pm"}
    got = {(r["source"], r["index"]): r["object"] for r in tw}
    if got != pm:
        raise Fail("threeway rows do not cover the words table exactly")
    bad = [r for r in tw if not (r["object"] == r["cdump"] == r["listing"]) or r["agree"] != "agree"]
    if bad:
        raise Fail("threeway %s/%s: object %s cdump %s listing %s" % (
            bad[0]["source"], bad[0]["index"], bad[0]["object"], bad[0]["cdump"], bad[0]["listing"]))
    return "%s; threeway: %d words, object = cdump = listing" % (msg, len(tw))


def check_p1(r):
    t = r["text"].upper().replace(" ", "").rstrip(";")
    m = re.fullmatch(r"DM\(([^,]+?)(?:,I(\d))?\)=(\w+)", t)
    if not m or m.group(3) not in SREG:
        raise Fail("p1 text %s" % t)
    op = m.group(1)
    sym = re.fullmatch(r"_OUT0(?:\+(\d+))?", op)
    imm = 0xC010 + int(sym.group(1) or 0) if sym else cpe.num(op)
    w = int(r["linked"], 16)
    # independent TR bit layout (Type 14 p. A-63 / Type 15 p. A-66; D = 1 write, G = 0 DM)
    if m.group(2):
        tw = (0b101 << 45) | (int(m.group(2)) << 41) | (1 << 40) | (SREG[m.group(3)] << 32) | imm
    else:
        tw = (0b000100 << 42) | (1 << 40) | (SREG[m.group(3)] << 32) | imm
    want = dict(type="T15" if m.group(2) else "T14", g="dm", d="write", ureg="%02x" % SREG[m.group(3)],
                ureg_name=m.group(3), imm="%08x" % imm, i=m.group(2) or "-", rsv="000000000000",
                agree="agree", tr_word="%012x" % tw)
    for k, v in want.items():
        if r[k] != v:
            raise Fail("%s/%s %s: %s = %s, expected %s" % (r["source"], r["index"], r["text"], k, r[k], v))
    if w != tw:
        raise Fail("%s/%s %s: linked %s != TR %012x" % (r["source"], r["index"], r["text"], r["linked"], tw))


def fields(root):
    fix = cpe.fixdir(root)
    tmp = tempfile.mkdtemp(prefix="g21k-probeextirq-")
    try:
        out = [os.path.join(tmp, "fields.tsv"), os.path.join(tmp, "departures.tsv")]
        save, sys.stderr = sys.stderr, open(os.devnull, "w")
        try:
            rc = probe_ext.main([os.path.join(fix, "%s_%s.tsv" % (P, n)) for n in ("words", "linked", "status")] +
                                [os.path.join(root, CFG["src"])] + out)
        finally:
            sys.stderr.close()
            sys.stderr = save
        for p, n in zip(out, ("fields", "departures")):
            with open(p, "rb") as a, open(os.path.join(fix, "%s_%s.tsv" % (P, n)), "rb") as b:
                if a.read() != b.read():
                    raise Fail("%s_%s.tsv does not regenerate from words + linked + status" % (P, n))
        if rc != 0:
            raise Fail("probe_ext.py reports a DISAGREE form row")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    n = 0
    for r in load(root, "fields"):
        if r["form"] == "p1":
            check_p1(r)
            n += 1
        elif r["form"] == "nbr" and r["agree"] != "agree":
            raise Fail("neighbour %s %s: %s" % (r["source"], r["text"], r["agree"]))
    if n != 3 * (7 + 16 + 6):
        raise Fail("P1 row count %d != 87" % n)
    words = {r["text"]: r["word"] for r in load(root, "words")}
    d040 = {r["text"]: r["word"] for r in load(root, "words", "probe_ext")}
    v11 = {r["text"]: r["word"] for r in load(root, "words", "v11_mode1")}
    for t in ("DM(0xC106)=ASTAT;", "DM(0xC106,I7)=STKY;", "DM(0xC106,I0)=ASTAT;"):
        if words.get(t) is None or words.get(t) != d040.get(t):
            raise Fail("%s: irq %s != D-040 %s" % (t, words.get(t), d040.get(t)))
    for t in ("DM(0xC106)=MODE1;", "DM(0xC106,I7)=MODE1;", "DM(0xC106)=ASTAT;"):
        if words.get(t) is None or words.get(t) != v11.get(t):
            raise Fail("%s: irq %s != v11 %s" % (t, words.get(t), v11.get(t)))
    return "fields: regenerates; %d P1 rows decode as their text and equal the TR word; anchors equal" % n


def findings(root):
    st = {r["source"]: r for r in load(root, "status")}
    words = load(root, "words")
    linked = {(r["source"], r["index"]): r["word"] for r in load(root, "linked")}
    byt = {(r["source"], r["text"]): r for r in words}
    for key, (w, lw) in PINNED.items():
        r = byt.get(key)
        if r is None or r["word"] != w or linked.get((key[0], r["index"])) != lw:
            raise Fail("%s: word %s / linked %s, expected %s / %s" % (
                key, r and r["word"], r and linked.get((key[0], r["index"])), w, lw))
    deps = load(root, "departures")
    got = {(r["source"], r["text"]): (r["class"], r["word"]) for r in deps
           if r["class"] not in ("agree", "agree-reject")}
    if got != DEPARTURES:
        raise Fail("departures differ: %s" % sorted(set(got.items()) ^ set(DEPARTURES.items()))[:4])
    for src, frag in REJECTED.items():
        r = st.get(src)
        if r is None or r["status"] != "reject" or frag not in r["message"]:
            raise Fail("%s: expected reject with '%s', got %s" % (src, frag, r))
    for src, r in st.items():
        if src in REJECTED:
            continue
        if (r["status"], r["warnings"], r["message"], r["link"]) != ("ok", "0", "-", "ok"):
            raise Fail("%s: not a clean assemble + link: %s" % (src, r))
    rel = load(root, "relocs")
    if len(rel) != 12 or any((r["r_name"], r["symbol"], r["field_bits"], r["link_check"]) !=
                             ("R_ADDR32", "_out0", "31:0", "agree") or not r["source"].startswith("p1_")
                             for r in rel):
        raise Fail("relocations: %d, expected 12 P1 R_ADDR32 _out0 31:0" % len(rel))
    return "findings: %d pinned words, %d departures, %d rejects, %d relocations" % (
        len(PINNED), len(DEPARTURES), len(REJECTED), len(rel))


def fixture(root):
    cpe.CFG, cpe.TABLES = CFG, TABLES
    return cpe.fixture(root)


def main(argv):
    modes = {"probes": probes, "fixture": fixture, "consistency": consistency, "fields": fields,
             "findings": findings}
    if len(argv) != 2 or argv[1] not in modes:
        sys.stderr.write(__doc__)
        return 2
    try:
        msg = modes[argv[1]](argv[0])
    except Fail as e:
        print("FAIL: %s" % e)
        return 1
    if msg is None:
        return cpe.SKIP
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
