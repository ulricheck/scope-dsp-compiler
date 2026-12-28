#!/usr/bin/env python3
"""Checks of the contract v0.11 (D-033) MODE1-store tables (fixtures/v11_mode1_*.tsv).

SHARC Lab original code (2026-12-28). Needs only Python 3.10+; g21k is run only by `fixture`
when LAB_G21K_BUILD names a route-2 build and the local image sharc-lab-g21k-multilib:1 exists.
usage: check_v11.py ROOT {fixture|consistency|fields|findings}

fixture      with the toolchain: rerun build/assemble_v11.sh into a temporary directory and
             require all 6 committed tables byte-identical; without it: say so and run
             consistency
consistency  tests/check_reloc.py consistency on the v11 table set (one status row per
             fixtures/v11/*.s, words/relocs/symbols/linked agree with each other, field and
             addend recomputed, link_check recomputed against the G4 stub)
fields       v11_mode1_fields.tsv regenerates byte-identically from the committed words and
             linked tables (build/v11_mode1.py, TR-only decode + tr_check.py encoder); every
             `DM(...) = MODE1` row decodes as G = dm, D = write, UREG 0x7B (Table A-9 MODE1),
             Type 15 iff it names an index register, I field = that register, imm = the written
             operand (linked value for relocated rows); 0 DISAGREE
findings     the words and asm21k behaviour reported in REPORT.md "Contract v0.11 MODE1 stores":
             pinned words of the task's forms and neighbours, the relocation of
             DM(_out0, I7) = MODE1, the rejected spellings with their messages, and the forms
             the TR excludes that asm21k accepts silently (saturating / negative operands)
Exit 0 on success, 1 with a message naming the first failing row.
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
import v11_mode1  # noqa: E402

TABLES = ("status", "words", "relocs", "symbols", "linked", "fields")
V11 = dict(prefix="v11_mode1", src="research/g21k/fixtures/v11", stub=check_reloc.STUB_G4,
           driver="assemble_v11.sh")

# (source, text) -> (object word, linked word): the task's forms (OBS of asm21k)
PINNED = {
    ("m01_abs", "DM(0xC106)=MODE1;"): ("117b0000c106", "117b0000c106"),
    ("m02_i7", "DM(0xC106,I7)=MODE1;"): ("af7b0000c106", "af7b0000c106"),
    ("m03_i0_zero", "DM(0,I0)=MODE1;"): ("a17b00000000", "a17b00000000"),
    ("m04_i7_max", "DM(0xFFFFFFFF,I7)=MODE1;"): ("af7bffffffff", "af7bffffffff"),
    ("m05_ext_i7", "DM(_out0,I7)=MODE1;"): ("af7b00000000", "af7b0000c010"),
    ("m06_ext_abs", "DM(_out0)=MODE1;"): ("117b00000000", "117b0000c010"),
    ("m06_ext_abs", "DM(_out0+1,I7)=MODE1;"): ("af7b00000001", "af7b0000c011"),
    ("c01_mode2_abs", "DM(0xC106)=MODE2;"): ("117a0000c106", "117a0000c106"),
    ("c02_astat_abs", "DM(0xC106)=ASTAT;"): ("117c0000c106", "117c0000c106"),
    ("c03_r1_i7", "DM(0xC106,I7)=R1;"): ("af010000c106", "af010000c106"),
    ("c04_mode1_load_abs", "MODE1=DM(0xC106);"): ("107b0000c106", "107b0000c106"),
    ("c05_mode1_load_i7", "MODE1=DM(0xC106,I7);"): ("ae7b0000c106", "ae7b0000c106"),
    ("c06_mode1_pm_abs", "PM(0xC106)=MODE1;"): ("137b0000c106", "137b0000c106"),
    ("c07_mode1_pm_i8", "PM(0xC106,I8)=MODE1;"): ("b17b0000c106", "b17b0000c106"),
    ("c08_mode1_type3", "DM(I7,M7)=MODE1;"): ("5ffebd800000", "5ffebd800000"),
    ("c09_mode1_type17", "MODE1=0x00010000;"): ("0f7b00010000", "0f7b00010000"),
    ("c10_small_data", "DM(5,I7)=MODE1;"): ("af7b00000005", "af7b00000005"),
}
# (source, index, r_type, r_name, symbol, field_bits, field, addend, linked_field)
RELOCS = [
    ("m05_ext_i7", "0", "3", "R_ADDR32", "_out0", "31:0", "00000000", "0", "0000c010"),
    ("m06_ext_abs", "0", "3", "R_ADDR32", "_out0", "31:0", "00000000", "0", "0000c010"),
    ("m06_ext_abs", "1", "3", "R_ADDR32", "_out0", "31:0", "00000001", "1", "0000c011"),
]
# rejected spellings (all TR-excluded too): source -> a21000 message fragment
REJECTED = {
    "x01_dm_i8": "Illegal data memory index register",
    "x02_pm_i7": "Illegal program memory index register",
    "x03_cond_abs": "Syntax error",
    "x04_cond_i7": "Illegal data file register",
    "x05_compute_abs": "Syntax error",
    "x06_compute_i7": "Syntax error",
    "x10_postmod_imm": "Illegal data file register",
    "x11_m_index": "Syntax error",
    "x12_db": "Syntax error",
    "x13_dm_i15": "Illegal data memory index register",
}
# accepted with 0 warnings although the TR range 0..2^32-1 (A-63, A-65) excludes the operand:
# (source, text) -> word (ADDR/DATA = 0xFFFFFFFF: hex > 2^32-1 saturates, -1 is two's complement)
TR_EXCLUDED_ACCEPTED = {
    ("x07_addr33_abs", "DM(0x100000000)=MODE1;"): "117bffffffff",
    ("x08_data33_i7", "DM(0x100000000,I7)=MODE1;"): "af7bffffffff",
    ("x09_neg_abs", "DM(-1)=MODE1;"): "117bffffffff",
    ("x14_neg_i7", "DM(-1,I7)=MODE1;"): "af7bffffffff",
    ("x15_wrap", "DM(0x10000C106)=MODE1;"): "117bffffffff",
    ("x15_wrap", "DM(0x10000C106,I7)=MODE1;"): "af7bffffffff",
}


class Fail(Exception):
    pass


def load(root, name):
    p = os.path.join(root, "research/g21k/fixtures", "v11_mode1_%s.tsv" % name)
    with open(p, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def consistency(root):
    check_reloc.CFG = V11
    try:
        return check_reloc.consistency(root)
    except check_reloc.Fail as e:
        raise Fail(str(e))


def fields(root):
    fix = os.path.join(root, "research/g21k/fixtures")
    tmp = tempfile.mkdtemp(prefix="g21k-v11-")
    try:
        out = os.path.join(tmp, "fields.tsv")
        save = sys.stderr
        sys.stderr = open(os.devnull, "w")
        try:
            rc = v11_mode1.main([os.path.join(fix, "v11_mode1_words.tsv"),
                                 os.path.join(fix, "v11_mode1_linked.tsv"), out])
        finally:
            sys.stderr.close()
            sys.stderr = save
        with open(out, "rb") as a, open(os.path.join(fix, "v11_mode1_fields.tsv"), "rb") as b:
            if a.read() != b.read():
                raise Fail("v11_mode1_fields.tsv does not regenerate from words + linked")
        if rc != 0:
            raise Fail("v11_mode1.py reports a DISAGREE row")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    n = {"T14": 0, "T15": 0}
    for r in load(root, "fields"):
        key = (r["source"], r["index"], r["text"])
        if r["agree"] == "DISAGREE":
            raise Fail("%s: TR word %s != %s" % (key, r["tr_word"], r["linked"]))
        t = r["tr_text"].upper().replace(" ", "").rstrip(";")  # externs written as stub values
        m = re.fullmatch(r"DM\(([^,()]+)(?:,I(\d+))?\)=MODE1", t)
        if not m:
            continue
        want_type = "T15" if m.group(2) else "T14"
        if (r["type"], r["g"], r["d"], r["ureg"], r["ureg_name"]) != (want_type, "dm", "write", "7b", "MODE1"):
            raise Fail("%s: decodes as %s %s %s %s %s" % (key, r["type"], r["g"], r["d"], r["ureg"], r["ureg_name"]))
        if m.group(2) and r["i"] != str(int(m.group(2)) & 7):
            raise Fail("%s: I field %s" % (key, r["i"]))
        op = m.group(1)
        want = int(op, 0) & 0xFFFFFFFF if int(op, 0) < (1 << 32) else 0xFFFFFFFF  # saturation: findings
        if int(r["imm"], 16) != want:
            raise Fail("%s: imm %s != %08x" % (key, r["imm"], want))
        n[want_type] += 1
    return "fields: regenerates; %d Type 14 and %d Type 15 MODE1 stores decode as G=DM D=write UREG=0x7B" % (
        n["T14"], n["T15"])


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
    rel = [tuple(r[c] for c in ("source", "index", "r_type", "r_name", "symbol", "field_bits", "field",
                                "addend", "linked_field")) for r in load(root, "relocs")]
    if rel != RELOCS:
        raise Fail("relocations %s != %s" % (rel, RELOCS))
    if any(r["link_check"] != "agree" or r["scnum"] != "0" or r["sclass"] != "2" for r in load(root, "relocs")):
        raise Fail("a relocation is not an extern with link_check agree")
    for src, frag in REJECTED.items():
        r = st.get(src)
        if r is None or r["status"] != "reject" or frag not in r["message"]:
            raise Fail("%s: expected reject with '%s', got %s" % (src, frag, r))
    for key, w in TR_EXCLUDED_ACCEPTED.items():
        r = byt.get(key)
        if r is None or r["word"] != w:
            raise Fail("%s: expected silent accept as %s, got %s" % (key, w, r and r["word"]))
    for src, r in st.items():
        if src in REJECTED:
            continue
        if (r["status"], r["warnings"], r["message"], r["link"]) != ("ok", "0", "-", "ok"):
            raise Fail("%s: not a clean assemble + link: %s" % (src, r))
    m7 = [r["word"] for r in words if r["source"] == "m07_ireg"]
    if m7 != ["%02x7b0000c106" % (0xA1 + 2 * i) for i in range(8)]:
        raise Fail("m07_ireg: I0..I7 words %s" % m7)
    return "findings: %d pinned words, %d relocations, %d rejects, %d TR-excluded accepted, I0..I7 ok" % (
        len(PINNED), len(RELOCS), len(REJECTED), len(TR_EXCLUDED_ACCEPTED))


def fixture(root):
    build = os.environ.get("LAB_G21K_BUILD", "")
    have = bool(build) and os.path.isfile(os.path.join(build, "binutils/asm/a21000")) and shutil.which("docker")
    if have:
        have = subprocess.run(["docker", "image", "inspect", "sharc-lab-g21k-multilib:1"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if not have:
        return "fixture: toolchain not available (LAB_G21K_BUILD unset or image missing); " + consistency(root)
    tmp = tempfile.mkdtemp(prefix="g21k-v11-")
    try:
        p = subprocess.run(["bash", os.path.join(root, "research/g21k/build/assemble_v11.sh"), build,
                            os.path.join(tmp, "out")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        same = [ln for ln in p.stdout.splitlines() if ln.startswith("same: ")]
        if p.returncode != 0 or len(same) != len(TABLES):
            raise Fail("assemble_v11.sh rc=%d:\n%s" % (p.returncode, p.stdout))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "fixture: all %d tables byte-identical; " % len(TABLES) + consistency(root)


def main(argv):
    modes = {"fixture": fixture, "consistency": consistency, "fields": fields, "findings": findings}
    if len(argv) != 2 or argv[1] not in modes:
        sys.stderr.write(__doc__)
        return 2
    try:
        print(modes[argv[1]](argv[0]))
    except Fail as e:
        print("FAIL: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
