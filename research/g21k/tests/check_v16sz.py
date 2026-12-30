#!/usr/bin/env python3
"""Checks of the D-051 SZ / NOT SZ asm21k table (fixtures/v16_sz_words.tsv, include/lab/DOMAIN_V16.md s.2).

SHARC Lab original code (2026-12-30). Needs only Python 3.10+; g21k is run only by `fixture`
when LAB_G21K_BUILD names a route-2 build and the local image sharc-lab-g21k-multilib:1 exists.
usage: check_v16sz.py ROOT {probes|fixture|fields|compare}

probes   fixtures/v16sz/*.s are exactly what build/gen_v16sz.py writes; asm_text = text on every row
         not listed in gen_v16sz.ADAPTED
fixture  with the toolchain: rerun build/assemble_v16sz.sh and require v16_sz_words.tsv byte-identical;
         without it: exit 77 (CTest SKIP_RETURN_CODE)
fields   the table has the 26 pos / 2 neg / 12 nbr rows of ROWS; every row assembled cleanly; COND
         bits 37:33 equal the condition the text names (UM Table 3-4 / DOMAIN_V16 s.2: EQ 0, SV 7,
         SZ 8, NE 16, NOT SV 23, NOT SZ 24); every IF EQ/NE/NOT SV control differs from its SZ twin
         in bits 37:33 only; the one relocation is the DO row's R_PCRLONG end1
compare  build/v16sz_compare.py against the lab-asm table: $LAB_V16SZ_TABLE, else
         ROOT/assembler/V16_SZ_WORDS.tsv; exit 77 if neither exists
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
sys.path.insert(0, os.path.join(HERE, "..", "build"))
import gen_v16sz  # noqa: E402
import v16sz_compare  # noqa: E402

SKIP = 77
TABLE = "research/g21k/fixtures/v16_sz_words.tsv"
COND = {"EQ": 0x00, "SV": 0x07, "SZ": 0x08, "NE": 0x10, "NOT SV": 0x17, "NOT SZ": 0x18}
COND_MASK = 0x1F << 33


class Fail(Exception):
    pass


def load(root):
    with open(os.path.join(root, TABLE), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def probes(root):
    rc = gen_v16sz.main(["--check", os.path.join(root, "research/g21k/fixtures/v16sz")])
    if rc != 0:
        raise Fail("fixtures/v16sz/*.s differ from build/gen_v16sz.py")
    for r in load(root):
        if r["asm_text"] != r["text"] and r["id"] not in gen_v16sz.ADAPTED:
            raise Fail("%s: asm_text differs from text without an ADAPTED entry" % r["id"])
    return "probes: %d probe sources equal the generator, %d adaptations" % (
        len(gen_v16sz.ROWS), len(gen_v16sz.ADAPTED))


def cond_of(text):
    m = re.match(r"(?:IF\s+(NOT\s+\w+|\w+)\s|DO\s+\w+\s+UNTIL\s+(NOT\s+\w+|\w+)\s*;)", text)
    if not m:
        raise Fail("no condition in %r" % text)
    return COND[re.sub(r"\s+", " ", m.group(1) or m.group(2))]


def body_of(text):
    return re.sub(r"^IF\s+(NOT\s+)?\w+\s+", "", text)


def fields(root):
    rows = load(root)
    if [(r["id"], r["kind"], r["text"]) for r in rows] != list(gen_v16sz.ROWS):
        raise Fail("table rows differ from gen_v16sz.ROWS")
    kinds = [r["kind"] for r in rows]
    if (kinds.count("pos"), kinds.count("neg"), kinds.count("nbr")) != (26, 2, 12):
        raise Fail("row counts pos/neg/nbr %d/%d/%d != 26/2/12" % (
            kinds.count("pos"), kinds.count("neg"), kinds.count("nbr")))
    for r in rows:
        if (r["status"], r["warnings"], r["message"]) != ("ok", "0", "-"):
            raise Fail("%s: not a clean assemble: %s %s %s" % (r["id"], r["status"], r["warnings"], r["message"]))
        w = int(r["word"], 16)
        if r["cond"] != "%02x" % ((w >> 33) & 0x1F) or int(r["cond"], 16) != cond_of(r["text"]):
            raise Fail("%s: COND %s, text %r" % (r["id"], r["cond"], r["text"]))
        want_rel = "R_PCRLONG end1" if r["id"] == "neg_do_until_sz" else "-"
        if r["reloc"] != want_rel:
            raise Fail("%s: reloc %s, expected %s" % (r["id"], r["reloc"], want_rel))
    twins = {}
    for r in rows:
        if r["kind"] != "nbr":
            twins.setdefault(body_of(r["text"]), r)
    n = 0
    for r in rows:
        if r["kind"] == "nbr":
            t = twins.get(body_of(r["text"]))
            if t is None:
                raise Fail("%s: no SZ twin" % r["id"])
            x = int(r["word"], 16) ^ int(t["word"], 16)
            if x == 0 or x & ~COND_MASK:
                raise Fail("%s %s vs %s %s: differ outside bits 37:33" % (r["id"], r["word"], t["id"], t["word"]))
            n += 1
    return "fields: %d rows clean, COND as named, %d controls differ from their twin in COND only" % (len(rows), n)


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
    tmp = tempfile.mkdtemp(prefix="g21k-v16sz-")
    try:
        p = subprocess.run(["bash", os.path.join(root, "research/g21k/build/assemble_v16sz.sh"), build,
                            os.path.join(tmp, "out")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if p.returncode != 0 or "same: v16_sz_words.tsv" not in p.stdout.splitlines():
            raise Fail("assemble_v16sz.sh rc=%d:\n%s" % (p.returncode, p.stdout))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "fixture: v16_sz_words.tsv byte-identical"


def compare(root):
    theirs = os.environ.get("LAB_V16SZ_TABLE") or os.path.join(root, "assembler/V16_SZ_WORDS.tsv")
    if not os.path.isfile(theirs):
        print("SKIP compare: no lab-asm table (%s)" % theirs)
        return None
    lines, ok = v16sz_compare.compare(os.path.join(root, TABLE), theirs)
    if not ok:
        raise Fail("\n".join(ln for ln in lines if not ln.startswith(("equal", "neg"))))
    return lines[-1]


def main(argv):
    modes = {"probes": probes, "fixture": fixture, "fields": fields, "compare": compare}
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
