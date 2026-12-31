#!/usr/bin/env python3
"""Checks of the D-053 contract v0.17 MODE1 asm21k table (fixtures/v17_mode1_words.tsv, DOMAIN_V17 s.1).

SHARC Lab original code (2026-12-31). Needs only Python 3.10+. Never runs asm21k: the table is the
committed fixture (regenerate it with build/assemble_v17mode1.sh, BUILD.md).
usage: check_v17mode1.py ROOT {probes|fields|compare} [LAB_ASM]

probes   fixtures/v17mode1/*.s are exactly what build/gen_v17mode1.py writes, and the table has the
         generator's rows (id, kind, text) in order: 10 pos / 12 enc / 3 ref / 8 neg
fields   every row assembled cleanly (ok, 0 warnings, no relocation) and its TR-only decode is the one
         the text names, from the word bits (TR pp. A-19, A-24..A-26, A-63, A-65, A-69, A-71/A-72):
           BIT op REG m   Type 18: 47:40 = 0x14, BOP 39:37 = Set 000 / Clear 001 / Toggle 010 /
                          Test 100 / XOR 101, bit 36 = 0, SREG 35:32 = MODE1 0xB / MODE2 0xA, DATA = m
           MODE1 = DM(a)  Type 14: 47:42 = 000100, G 41 = 0 (DM), D 40 = 0 (read), UREG 0x7B, ADDR = a
           DM(a) = MODE1  as above with D = 1 (write)
           neg loads      Type 15 (ae7b...), Type 17 (0f7b...), Type 14 with G = 1 (PM)
         every word equals build/tr_check.py's TR-only word (tr_agree); the BIT SET / BIT CLR words
         differ from each other in BOP only and are the mask-independent constant
         0x140b / 0x142b << 32 OR'd with the mask for every mask
compare  build/v17mode1_compare.py against LAB_ASM (else $LAB_ASM); exit 77 until lab-asm accepts
         --contract 17
Exit 0 on success, 1 with a message naming the first failing row, 77 = skipped.
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "build"))
import gen_v17mode1  # noqa: E402
import v17mode1_compare  # noqa: E402

SKIP = 77
TABLE = "research/g21k/fixtures/v17_mode1_words.tsv"
BOP = {"SET": 0b000, "CLR": 0b001, "TGL": 0b010, "TST": 0b100, "XOR": 0b101}  # TR p. A-19
SREG = {"MODE1": 0xB, "MODE2": 0xA}  # TR Table A-9 column 0111 (pp. A-24..A-26), low nibble
COUNTS = {"pos": 10, "enc": 12, "ref": 3, "neg": 8}


class Fail(Exception):
    pass


def load(root):
    with open(os.path.join(root, TABLE), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def b(w, hi, lo):
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


def probes(root):
    if gen_v17mode1.main(["--check", os.path.join(root, "research/g21k/fixtures/v17mode1")]) != 0:
        raise Fail("fixtures/v17mode1/*.s differ from build/gen_v17mode1.py")
    rows = load(root)
    if [(r["id"], r["kind"], r["text"]) for r in rows] != list(gen_v17mode1.ROWS):
        raise Fail("table rows differ from gen_v17mode1.ROWS")
    have = {k: sum(r["kind"] == k for r in rows) for k in COUNTS}
    if have != COUNTS:
        raise Fail("row counts %s != %s" % (have, COUNTS))
    return "probes: %d probe sources equal the generator, table rows in order %s" % (len(rows), have)


def expect(text):
    """(type checks) from the text alone: a list of (name, hi, lo, value)."""
    t = text.upper().replace(" ", "").rstrip(";")
    m = re.fullmatch(r"BIT(SET|CLR|TGL|TST|XOR)(MODE1|MODE2)(0X[0-9A-F]+)", t)
    if m:
        return [("opcode", 47, 40, 0x14), ("BOP", 39, 37, BOP[m.group(1)]), ("bit36", 36, 36, 0),
                ("SREG", 35, 32, SREG[m.group(2)]), ("DATA", 31, 0, int(m.group(3), 16))]
    m = re.fullmatch(r"MODE1=(DM|PM)\((0X[0-9A-F]+)\)", t)
    if m:
        return [("type14", 47, 42, 0b000100), ("G", 41, 41, m.group(1) == "PM"), ("D", 40, 40, 0),
                ("UREG", 39, 32, 0x7B), ("ADDR", 31, 0, int(m.group(2), 16))]
    m = re.fullmatch(r"DM\((0X[0-9A-F]+)\)=MODE1", t)
    if m:
        return [("type14", 47, 42, 0b000100), ("G", 41, 41, 0), ("D", 40, 40, 1),
                ("UREG", 39, 32, 0x7B), ("ADDR", 31, 0, int(m.group(1), 16))]
    m = re.fullmatch(r"MODE1=DM\((0X[0-9A-F]+),I(\d)\)", t)
    if m:  # Type 15 (TR pp. A-65/A-66): 101 | G 44 | I 43:41 | D 40 | UREG | DATA
        return [("type15", 47, 45, 0b101), ("G", 44, 44, 0), ("I", 43, 41, int(m.group(2))),
                ("D", 40, 40, 0), ("UREG", 39, 32, 0x7B), ("DATA", 31, 0, int(m.group(1), 16))]
    m = re.fullmatch(r"MODE1=(0X[0-9A-F]+)", t)
    if m:  # Type 17 (TR p. A-69): 0000 1111 | UREG | DATA
        return [("type17", 47, 40, 0x0F), ("UREG", 39, 32, 0x7B), ("DATA", 31, 0, int(m.group(1), 16))]
    raise Fail("no expected decode for %r" % text)


def fields(root):
    rows = load(root)
    for r in rows:
        if (r["status"], r["warnings"], r["message"]) != ("ok", "0", "-"):
            raise Fail("%s: not a clean assemble: %s %s %s" % (r["id"], r["status"], r["warnings"], r["message"]))
        w = int(r["word"], 16)
        for name, hi, lo, val in expect(r["text"]):
            if b(w, hi, lo) != int(val):
                raise Fail("%s: %s (bits %d:%d) = %x, expected %x: %s %s"
                           % (r["id"], name, hi, lo, b(w, hi, lo), int(val), r["word"], r["text"]))
        if r["tr_agree"] != "agree" or r["tr_word"] != r["word"].lower():
            raise Fail("%s: asm21k %s, TR encoder %s" % (r["id"], r["word"], r["tr_word"]))
        t = r["text"].upper()
        if re.match(r"BIT (SET|CLR) MODE1 ", t):
            base = 0x140B if " SET " in t else 0x142B
            if w != (base << 32) | b(w, 31, 0) or b(w, 31, 0) != int(t.split()[3].rstrip(";"), 16):
                raise Fail("%s: %s is not %04x<<32 | mask" % (r["id"], r["word"], base))
    nbit = sum(bool(re.match(r"BIT (SET|CLR) MODE1 ", r["text"].upper())) for r in rows)
    return ("fields: %d rows clean and decoded as named; %d BIT SET/CLR MODE1 words are 140b/142b<<32 | mask; "
            "SREG MODE1 = 0xB, BOP Set 000 Clear 001; all equal the TR encoder" % (len(rows), nbit))


def compare(root, lab_asm=None):
    lab_asm = lab_asm or os.environ.get("LAB_ASM", "")
    why = v17mode1_compare.unavailable(lab_asm)
    if why:
        print("SKIP compare: %s" % why)
        return None
    lines, ok = v17mode1_compare.compare(os.path.join(root, TABLE), lab_asm)
    if not ok:
        raise Fail("\n".join(ln for ln in lines if not ln.startswith(("equal", "refused"))))
    return lines[-1]


def main(argv):
    modes = {"probes": probes, "fields": fields, "compare": compare}
    if len(argv) not in (2, 3) or argv[1] not in modes or (len(argv) == 3 and argv[1] != "compare"):
        sys.stderr.write(__doc__)
        return 2
    try:
        msg = modes[argv[1]](argv[0], *argv[2:])
    except Fail as e:
        print("FAIL: %s" % e)
        return 1
    if msg is None:
        return SKIP
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
