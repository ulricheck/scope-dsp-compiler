#!/usr/bin/env python3
"""Checks of the D-040 probe-ext tables (fixtures/probe_ext_*.tsv, include/lab/PROBE-EXT.md P1-P5).

SHARC Lab original code (2026-12-29). Needs only Python 3.10+; g21k is run only by `fixture`
when LAB_G21K_BUILD names a route-2 build and the local image sharc-lab-g21k-multilib:1 exists.
usage: check_probe_ext.py ROOT {probes|fixture|consistency|fields|findings}

probes       fixtures/probe_ext/*.s are exactly what build/gen_probe_ext.py writes
fixture      with the toolchain: rerun build/assemble_probe_ext.sh into a temporary directory
             and require all 7 committed tables byte-identical; without it: exit 77 (CTest
             SKIP_RETURN_CODE), saying why
consistency  tests/check_reloc.py consistency on the probe-ext table set (one status row per
             probe, words/relocs/symbols/linked agree, field and addend recomputed,
             link_check recomputed against the G4 stub)
fields       probe_ext_fields.tsv and probe_ext_departures.tsv regenerate byte-identically
             (build/probe_ext.py); every P1-P5 row decodes, from TR bit positions alone, as its
             text says (type, G, D, U, I, M, COND/TERM, UREG, imm, RELADDR, compute, no reserved
             bit set) and equals the tr_check.py word; >= 150 form rows; the P1 ASTAT/MODE1
             anchors equal v11_mode1_words.tsv
findings     the asm21k behaviour reported in REPORT.md "Probe-ext": every departures-table
             class and word, the rejects with their messages, and the relocations
Exit 0 on success, 1 with a message naming the first failing row, 77 = skipped.
"""
import csv
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "build"))
import check_reloc  # noqa: E402
import gen_probe_ext  # noqa: E402
import probe_ext  # noqa: E402
import tr_check  # noqa: E402

SKIP = 77
TABLES = ("status", "words", "relocs", "symbols", "linked", "fields", "departures")
CFG = dict(prefix="probe_ext", src="research/g21k/fixtures/probe_ext", stub=check_reloc.STUB_G4,
           driver="assemble_probe_ext.sh")
SREG = {"ASTAT": 0x7C, "STKY": 0x7E, "CURLCNTR": 0x67, "LCNTR": 0x68}

# (source, text) -> (class, word) for every nbr/neg text that is not `agree` (OBS of asm21k)
DEPARTURES = {
    ("c_p2_ext", "IF EQ JUMP (PC, ret_sync), R1 = R2 + R3;"): ("ACCEPTED-TR-EXCLUDES", "090000001123"),
    ("x_p1_addr33", "DM(0x100000000)=ASTAT;"): ("ACCEPTED-TR-EXCLUDES", "117cffffffff"),
    ("x_p1_addr_neg", "DM(-1)=STKY;"): ("ACCEPTED-TR-EXCLUDES", "117effffffff"),
    ("x_p1_addr_wrap", "DM(0x10000C106)=CURLCNTR;"): ("ACCEPTED-TR-EXCLUDES", "1167ffffffff"),
    ("x_p1_data33", "DM(0x100000000,I3)=LCNTR;"): ("ACCEPTED-TR-EXCLUDES", "a768ffffffff"),
    ("x_p1_data_min", "DM(-2147483649,I6)=ASTAT;"): ("ACCEPTED-TR-EXCLUDES", "ad7c80000001"),
    ("x_p1_dec_2g", "DM(2147483648)=STKY;"): ("VALUE-DIFFERS", "117e7fffffff"),
    ("x_p1_dec_4g", "DM(4294967295,I0)=ASTAT;"): ("VALUE-DIFFERS", "a17c7fffffff"),
    ("x_p2_else_true", "JUMP (PC, 5), ELSE R1 = R2 + R3;"): ("ACCEPTED-TR-EXCLUDES", "093e2a001123"),
    ("x_p2_rel32", "IF EQ JUMP (PC, 32), R1 = R2 + R3;"): ("ACCEPTED-TR-EXCLUDES", "090100001123"),
    ("x_p2_rel_big", "IF LT JUMP (PC, 0x100), F1 = F2 + F3;"): ("ACCEPTED-TR-EXCLUDES", "090200081123"),
    ("x_p2_rel_m33", "IF NE JUMP (PC, -33), R1 = R2 + R3;"): ("ACCEPTED-TR-EXCLUDES", "0920f8001123"),
    ("x_p2_undef", "IF EQ JUMP (PC, nowhere), R1 = R2 + R3;"): ("ACCEPTED-UNDEFINED", "090000001123"),
    ("x_p3_m16", "MODIFY (I0, M16);"): ("LINK-FAIL", "160000000000"),
    ("x_p5_pc_big", "DO (PC, 0x800000) UNTIL EQ;"): ("ACCEPTED-TR-EXCLUDES", "0e0000800000"),
    ("x_p5_pc_small", "DO (PC, -8388609) UNTIL NE;"): ("ACCEPTED-TR-EXCLUDES", "0e20007fffff"),
    ("x_p5_undef", "DO nowhere UNTIL EQ;"): ("LINK-FAIL", "0e0000000000"),
    ("x_label_regname", "DO b0 UNTIL EQ;"): ("HANG", "-"),
}
# rejected sources -> a21000 message fragment (all agree-reject: the TR excludes them too)
REJECTED = {
    "c_p3_cop_after": "Syntax Error MODIFY (I1, M2), R1 = R2 + R3;",
    "c_p4_cop_after": "Syntax Error IF EQ R1 = DM(I0, M0), R2 = R3 + R4;",
    "x_p1_compute": "Syntax Error", "x_p1_cond_abs": "Syntax Error",
    "x_p1_cond_i": "Illegal data file register", "x_p1_i16": "Syntax Error",
    "x_p1_i8": "Illegal data memory index register", "x_p1_pm_i7": "Illegal program memory index register",
    "x_p1_postmod": "Illegal data file register", "x_p2_badcond": "Syntax Error", "x_p2_dm": "Syntax Error",
    "x_p2_label32": "PC relative short branch is out of range",
    "x_p2_label_m33": "PC relative short branch is out of range",
    "x_p2_shimm": "Syntax Error", "x_p3_i0_m8": "Illegal modify instruction", "x_p3_i16": "Syntax Error",
    "x_p3_i8_m0": "Illegal modify instruction", "x_p3_swap": "Syntax Error", "x_p4_badcond": "Syntax Error",
    "x_p4_dm_i8": "Illegal data memory index register", "x_p4_mixdag": "Illegal data memory modify register",
    "x_p4_pm_i0": "Illegal program memory index register", "x_p4_r16": "Syntax Error",
    "x_p5_badcond": "Syntax Error",
}
LINK_FAIL = {"x_p3_m16": "M16", "x_p5_undef": "nowhere"}
# (source, text) -> (object word, linked word): one or more per form, and the relocated forms
PINNED = {
    ("p1_astat_abs", "DM(0xC106)=ASTAT;"): ("117c0000c106", "117c0000c106"),
    ("p1_stky_abs", "DM(0xFFFFFFFF)=STKY;"): ("117effffffff", "117effffffff"),
    ("p1_curlcntr_abs", "DM(_out0)=CURLCNTR;"): ("116700000000", "11670000c010"),
    ("p1_lcntr_abs", "DM(_out0+1)=LCNTR;"): ("116800000001", "11680000c011"),
    ("p1_astat_ireg", "DM(0xC106,I0)=ASTAT;"): ("a17c0000c106", "a17c0000c106"),
    ("p1_lcntr_ireg", "DM(0xC106,I7)=LCNTR;"): ("af680000c106", "af680000c106"),
    ("p1_stky_data", "DM(_out0,I7)=STKY;"): ("af7e00000000", "af7e0000c010"),
    ("p1_curlcntr_data", "DM(_out0+3,I1)=CURLCNTR;"): ("a36700000003", "a3670000c013"),
    ("p2_eq_cops", "IF EQ JUMP (PC, 5), R1 = R2 + R3;"): ("090028001123", "090028001123"),
    ("p2_ne_cops", "IF NE JUMP (PC, 5), F1 = F2 + F3;"): ("092028081123", "092028081123"),
    ("p2_gt_cops", "IF GT JUMP (PC, 5), R1 = LSHIFT R2 BY R3;"): ("092428200123", "092428200123"),
    ("p2_lt_cops", "IF LT JUMP (PC, -32), R1 = R2 + R3;"): ("090300001123", "090300001123"),
    ("p2_ge_cops", "IF GE JUMP (PC, 31), F1 = F2 + F3;"): ("0922f8081123", "0922f8081123"),
    ("p2_labels", "IF EQ JUMP (PC, back2), R1 = R2 + R3;"): ("0901f0001123", "0901f0001123"),
    ("p2_label_bounds", "IF GE JUMP (PC, hi31), R1 = R2 + R3;"): ("0922f8001123", "0922f8001123"),
    ("p3_i0", "MODIFY (I0, M0);"): ("043e00000000", "043e00000000"),
    ("p3_i7", "MODIFY (I7, M7);"): ("043ff8000000", "043ff8000000"),
    ("p3_i3", "MODIFY (I3, M5);"): ("043ee8000000", "043ee8000000"),
    ("p4_eq", "IF EQ R0 = DM(I0, M0);"): ("500000000000", "500000000000"),
    ("p4_ne", "IF NE DM(I1, M2) = R5;"): ("52a082800000", "52a082800000"),
    ("p4_gt", "IF GT R15 = DM(I7, M7);"): ("5fe407800000", "5fe407800000"),
    ("p5_eq", "DO e_eq_1 UNTIL EQ;"): ("0e0000000001", "0e0000000001"),
    ("p5_ne", "DO e_ne_8 UNTIL NE;"): ("0e2000000011", "0e2000000008"),
    ("p5_far", "DO far40 UNTIL GT;"): ("0e2400000028", "0e2400000028"),
}


class Fail(Exception):
    pass


def fixdir(root):
    return os.path.join(root, "research/g21k/fixtures")


def load(root, name, prefix="probe_ext"):
    with open(os.path.join(fixdir(root), "%s_%s.tsv" % (prefix, name)), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def probes(root):
    with open(os.devnull, "w") as dn:
        save, sys.stdout = sys.stdout, dn
        try:
            rc = gen_probe_ext.main(["--check", os.path.join(root, CFG["src"])])
        finally:
            sys.stdout = save
    if rc != 0:
        raise Fail("fixtures/probe_ext/*.s differ from build/gen_probe_ext.py")
    return "probes: %d probe sources equal the generator" % len(gen_probe_ext.probes())


def consistency(root):
    check_reloc.CFG = CFG
    try:
        return check_reloc.consistency(root)
    except check_reloc.Fail as e:
        raise Fail(str(e))


def num(s):
    return int(s, 0) & 0xFFFFFFFF


def labels(root, src, rows):
    addr = {r["index"]: 0x9000 + int(r["index"]) for r in rows}
    return probe_ext.labels_of(os.path.join(root, CFG["src"]), src, rows, addr)


def check_form(r, lab):
    """Assert the decoded columns of one P1-P5 row against its text (TR bit positions)."""
    t = r["text"].upper().replace(" ", "").rstrip(";")
    f = r["form"]

    def want(**kw):
        for k, v in kw.items():
            if r[k] != v:
                raise Fail("%s/%s %s: %s = %s, expected %s" % (r["source"], r["index"], r["text"], k, r[k], v))

    if r["rsv"] != "000000000000" or r["agree"] != "agree":
        raise Fail("%s/%s %s: rsv %s, agree %s" % (r["source"], r["index"], r["text"], r["rsv"], r["agree"]))
    if f == "p1":
        m = re.fullmatch(r"DM\(([^,]+?)(?:,I(\d))?\)=(\w+)", t)
        if not m:
            raise Fail("p1 text %s" % t)
        op = m.group(1)
        sym = re.fullmatch(r"_OUT0(?:\+(\d+))?", op)
        imm = 0xC010 + int(sym.group(1) or 0) if sym else num(op)
        want(type="T15" if m.group(2) else "T14", g="dm", d="write", ureg="%02x" % SREG[m.group(3)],
             ureg_name=m.group(3), imm="%08x" % imm, i=m.group(2) or "-")
    elif f == "p2":
        m = re.fullmatch(r"IF(\w\w)JUMP\(PC,([^)]+)\),(.+)", t)
        if not m:
            raise Fail("p2 text %s" % t)
        v = m.group(2)
        rel = int(v, 0) if v[0] in "-0123456789" else lab[v] - (0x9000 + int(r["index"]))
        want(type="T9", cond=m.group(1), flags="-", reladdr=str(rel), compute="%06x" % tr_check.compute(m.group(3)))
    elif f == "p3":
        m = re.fullmatch(r"MODIFY\(I(\d),M(\d)\)", t)
        want(type="T7", g="dm", cond="TRUE", i=m.group(1), m=m.group(2), compute="000000")
    elif f == "p4":
        m = re.fullmatch(r"IF(\w\w)(?:R(\d+)=DM\(I(\d),M(\d)\)|DM\(I(\d),M(\d)\)=R(\d+))", t)
        if m.group(2):
            r_, i, mm, d = m.group(2), m.group(3), m.group(4), "read"
        else:
            r_, i, mm, d = m.group(7), m.group(5), m.group(6), "write"
        want(type="T3", u="1", i=i, m=mm, cond=m.group(1), g="dm", d=d, ureg="%02x" % int(r_),
             ureg_name="R" + r_, compute="000000")
    elif f == "p5":
        m = re.fullmatch(r"DO(\w+)UNTIL(\w\w)", t)
        dist = 40 if m.group(1) == "FAR40" else int(m.group(1).rsplit("_", 1)[1])
        want(type="T13", cond=m.group(2), reladdr=str(dist))


def fields(root):
    fix = fixdir(root)
    tmp = tempfile.mkdtemp(prefix="g21k-probeext-")
    try:
        out = [os.path.join(tmp, "fields.tsv"), os.path.join(tmp, "departures.tsv")]
        save, sys.stderr = sys.stderr, open(os.devnull, "w")
        try:
            rc = probe_ext.main([os.path.join(fix, "probe_ext_%s.tsv" % n) for n in ("words", "linked", "status")] +
                                [os.path.join(root, CFG["src"])] + out)
        finally:
            sys.stderr.close()
            sys.stderr = save
        for p, n in zip(out, ("fields", "departures")):
            with open(p, "rb") as a, open(os.path.join(fix, "probe_ext_%s.tsv" % n), "rb") as b:
                if a.read() != b.read():
                    raise Fail("probe_ext_%s.tsv does not regenerate from words + linked + status" % n)
        if rc != 0:
            raise Fail("probe_ext.py reports a DISAGREE form row")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    words = load(root, "words")
    by_src = {}
    for w in words:
        by_src.setdefault(w["source"], []).append(w)
    lab = {s: labels(root, s, rows) for s, rows in by_src.items() if s.startswith(("p2_", "p5_"))}
    n = {}
    for r in load(root, "fields"):
        if not r["form"].startswith("p") or r["type"] == "NOP":
            continue
        check_form(r, lab.get(r["source"], {}))
        n[r["form"]] = n.get(r["form"], 0) + 1
    need = {"p1": 4 * (5 + 8 + 5), "p2": 6 * 8 + 4, "p3": 64, "p4": 48, "p5": 25}
    if n != need:
        raise Fail("form row counts %s != %s" % (n, need))
    if sum(n.values()) < 150:
        raise Fail("fewer than 150 form rows")
    # P1 / MODE1 anchors against the v0.11 table
    v11 = {r["text"]: r["word"] for r in load(root, "words", "v11_mode1")}
    pe = {r["text"]: r["word"] for r in words}
    for t in ("DM(0xC106)=ASTAT;", "DM(0xC106)=MODE1;", "DM(0xC106,I7)=MODE1;"):
        if pe.get(t) != v11.get(t) or v11.get(t) is None:
            raise Fail("%s: probe-ext %s != v11 %s" % (t, pe.get(t), v11.get(t)))
    return "fields: regenerates; %s form rows decode as their text and equal tr_check (%s); v11 anchors equal" % (
        sum(n.values()), ", ".join("%s %d" % kv for kv in sorted(n.items())))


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
        diff = sorted(set(got.items()) ^ set(DEPARTURES.items()))
        raise Fail("departures differ: %s" % diff[:4])
    if any(r["class"] == "tr-uncovered" for r in deps):
        raise Fail("a departures row is tr-uncovered")
    for src, frag in REJECTED.items():
        r = st.get(src)
        if r is None or r["status"] != "reject" or frag not in r["message"]:
            raise Fail("%s: expected reject with '%s', got %s" % (src, frag, r))
    if st["x_label_regname"]["status"] != "hang" or "Syntax Error b0:" not in st["x_label_regname"]["message"]:
        raise Fail("x_label_regname: expected a syntax error at b0: and a hang")
    for src, sym in LINK_FAIL.items():
        r = st[src]
        if (r["status"], r["warnings"]) != ("ok", "0") or not r["link"].startswith("fail:") or sym not in r["link"]:
            raise Fail("%s: expected silent assembly and a link failure on %s, got %s" % (src, sym, r))
    for src, r in st.items():
        if src in REJECTED or src in LINK_FAIL or src == "x_label_regname":
            continue
        if (r["status"], r["warnings"], r["message"], r["link"]) != ("ok", "0", "-", "ok"):
            raise Fail("%s: not a clean assemble + link: %s" % (src, r))
    rel = load(root, "relocs")
    p1 = [r for r in rel if r["source"].startswith("p1_")]
    p5 = [r for r in rel if r["source"].startswith("p5_")]
    if len(p1) != 16 or any((r["r_name"], r["symbol"], r["field_bits"], r["link_check"]) !=
                            ("R_ADDR32", "_out0", "31:0", "agree") for r in p1):
        raise Fail("P1 relocations: %d, expected 16 R_ADDR32 _out0 31:0" % len(p1))
    if len(p5) != 25 or any((r["r_name"], r["field_bits"], r["link_check"], r["addend"]) !=
                            ("R_PCRLONG", "23:0", "agree", "0") for r in p5):
        raise Fail("P5 relocations: %d, expected 25 R_PCRLONG 23:0 internal" % len(p5))
    if any(r["source"].startswith(("p2_", "p3_", "p4_")) for r in rel):
        raise Fail("a P2/P3/P4 word carries a relocation (P2 labels resolve at assembly)")
    return "findings: %d pinned words, %d departures, %d rejects, 1 hang, %d link failures, %d+%d relocations" % (
        len(PINNED), len(DEPARTURES), len(REJECTED), len(LINK_FAIL), len(p1), len(p5))


def fixture(root):
    build = os.environ.get("LAB_G21K_BUILD", "")
    why = None
    if not build or not os.path.isfile(os.path.join(build, "binutils/asm/a21000")):
        why = "LAB_G21K_BUILD unset or not a route-2 build"
    elif not shutil.which("docker"):
        why = "docker not found"
    elif subprocess.run(["docker", "image", "inspect", "sharc-lab-g21k-multilib:1"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0:
        why = "image sharc-lab-g21k-multilib:1 missing"
    if why:
        print("SKIP fixture: external g21k toolchain not available (%s)" % why)
        return None
    tmp = tempfile.mkdtemp(prefix="g21k-probeext-")
    try:
        p = subprocess.run(["bash", os.path.join(root, "research/g21k/build", CFG["driver"]), build,
                            os.path.join(tmp, "out")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        same = [ln for ln in p.stdout.splitlines() if ln.startswith("same: ")]
        if p.returncode != 0 or len(same) != len(TABLES):
            raise Fail("%s rc=%d:\n%s" % (CFG["driver"], p.returncode, p.stdout))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "fixture: all %d tables byte-identical" % len(TABLES)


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
        return SKIP
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
