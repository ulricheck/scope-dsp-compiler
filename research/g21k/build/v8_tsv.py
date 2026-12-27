#!/usr/bin/env python3
"""Linked words and TR meaning check for the contract v0.8 kernels (D-027).

SHARC Lab original code (2026-12-27).
usage: v8_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv

SRC_DIR   fixtures/v8 (K.asm, verbatim listings of integration/kernels/V8-KERNELS.md)
WORK_DIR  output of assemble_v8.sh kernels step: K.is, K.obj, K.lst, K.cdump, K.exe, K.asm.log

The hard checks and the table layout are those of v7_tsv.main (it is run with this
module's ORDER, decode and intended). The decoder adds, from the TR only:
  Type 2   000 00001 COND(37:33) COMPUTE(22:0), bits 39:38 and 32:23 blank (TR A-32)
  Type 9   PC-relative with compute (TR A-48..A-51), Type 11 RTS with compute (TR A-55)
  COMPUTE  single-function ALU: tr_check.alu_decode (TR Table B-1/B-2 syntax/opcode,
           fields CU 21:20, OPCODE 19:12, RN 11:8, RX 7:4, RY 3:0, unused fields 0);
           every other compute (multiplier, multifunction, dual add/sub) via v4_tsv.
The meaning of an ALU compute is "<op>: <TR syntax with register numbers>", where
<op> is the DOMAIN_V8 s.1 op name (or the older contract name, or "excluded").
The listing side parses the text against the same TR syntax column, so a word agrees
only if a21000 put the TR opcode and fields for the TR spelling.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tr_check  # noqa: E402
import v4_tsv  # noqa: E402
import v6_tsv  # noqa: E402
import v7_tsv  # noqa: E402

ORDER = ["cvt_gain", "clamp_i", "carry64", "rect_lim"]  # V8-KERNELS.md listing order
COND = {0: "EQ", 1: "LT", 2: "LE", 16: "NE", 17: "GE", 18: "GT", 31: "TRUE"}  # UM Table 3-4
NAME = {  # opcode -> contract op name (DOMAIN_V8 s.1; add/sub/comp/pass_f32 and add_i32 from v0.3)
    0x02: "sub_i32", 0x05: "add_ci_i32", 0x06: "sub_ci_i32", 0x0A: "comp_i32", 0x21: "pass_i32",
    0x40: "and_i32", 0x41: "or_i32", 0x42: "xor_i32", 0x43: "not_i32", 0x61: "min_i32", 0x62: "max_i32",
    0x63: "clip_i32", 0xA2: "neg_f32", 0xB0: "abs_f32", 0xE1: "min_f32", 0xE2: "max_f32",
    0xC9: "fix_f32", 0xD9: "fix_by_f32", 0xCD: "trunc_f32", 0xDD: "trunc_by_f32",
    0xCA: "float_i32", 0xDA: "float_by_i32",
    0x01: "add_i32", 0x81: "add_f32", 0x82: "sub_f32", 0x8A: "comp_f32", 0xA1: "pass_f32",
}
V8_OPS = [k for k in NAME if k not in (0x01, 0x81, 0x82, 0x8A, 0xA1)]
_V7_DECODE, _V7_INTENDED = v7_tsv.decode, v7_tsv.intended  # before main() rebinds them


def _syn_re(syn):
    """TR syntax -> regex over listing text (spaces as printed, register numbers captured)."""
    out = ""
    for tok in re.split(r"([RF][nxy]\b)", syn):
        if re.fullmatch(r"[RF][nxy]", tok):
            out += "%s(?P<%s>\\d+)" % (tok[0], tok[1])
        else:
            out += re.escape(tok)
    return re.compile(out)


SYNTAX = [(op, syn, _syn_re(syn)) for op, syn in tr_check.TABLE_B1_B2]


def alu_meaning(op, text):
    return "%s: %s" % (NAME.get(op, "excluded"), text)


def compute(c):
    if not c >> 22 & 1 and not c >> 20 & 3 and (c >> 12 & 0xF0) != 0xF0:
        return alu_meaning(c >> 12 & 0xFF, tr_check.alu_decode(c))
    return v4_tsv.compute(c, "TRUE")[1]


def pre(cond):
    return "" if cond == 31 else "if %s: " % COND[cond]


def tail(w):
    j, e, c = w >> 26 & 1, w >> 25 & 1, w & 0x7FFFFF
    s = " delayed" if j else ""
    if c:
        s += (" else " if e else " || ") + compute(c)
    elif e:
        raise ValueError("E set with an all-zero compute")
    return s


def decode(w, p):
    top = w >> 40
    if top == 0x01:                                       # Type 2, TR A-32
        if w >> 38 & 3 or w >> 23 & 0x3FF:
            raise ValueError("Type 2 blank bits set")
        return "T2", pre(w >> 33 & 0x1F) + compute(w & 0x7FFFFF)
    if top == 0x09:                                       # Type 9 PC-relative, TR A-48..A-51
        if w >> 38 & 1 or w >> 24 & 1 or w >> 23 & 1:
            raise ValueError("Type 9 A/CI or bit 23 set")
        rel = v6_tsv.sext6(w >> 27 & 0x3F)
        return "T9pc", "%s%s pc6 %+d -> 0x%06x%s" % (pre(w >> 33 & 0x1F), "call" if w >> 39 & 1 else "jump",
                                                     rel, p + rel, tail(w))
    if top == 0x0A:                                       # Type 11 RTS, TR A-55
        if (w >> 38 & 3) or (w >> 27 & 0x3F) or (w >> 24 & 1) or (w >> 23 & 1):
            raise ValueError("Type 11 LR or blank bits set")
        return "T11", "%srts%s" % (pre(w >> 33 & 0x1F), tail(w))
    if top == 0x0F:                                       # Type 17, TR A-69 (decimal or hex text)
        return "T17", "R%d <- imm 0x%08x" % (v4_tsv.reg(w >> 32 & 0xFF), w & 0xFFFFFFFF)
    return _V7_DECODE(w, p)


def compute_text(c):
    for op, _syn, rx in SYNTAX:
        if rx.fullmatch(c):
            return alu_meaning(op, c)
    return None


CND = r"(?:IF (EQ|NE|LT|GE|LE|GT|TRUE) )?"


def intended(text, labels, p):
    def cpre(c):
        return "if %s: " % c if c and c != "TRUE" else ""

    m = re.fullmatch(CND + r"(.*);", text)
    if m:
        a = compute_text(m[2])
        if a:
            return cpre(m[1]) + a
    m = re.fullmatch(CND + r"(JUMP|CALL) \(PC, (-?\d+)\)( \(DB\))?, (ELSE )?(.*);", text)
    if m:
        a = compute_text(m[6]) or v4_tsv.intended(m[6] + ";", labels)
        rel = int(m[3])
        return "%s%s pc6 %+d -> 0x%06x%s%s%s" % (cpre(m[1]), m[2].lower(), rel, p + rel,
                                                " delayed" if m[4] else "", " else " if m[5] else " || ", a)
    m = re.fullmatch(CND + r"RTS( \(DB\))?, (ELSE )?(.*);", text)
    if m:
        a = compute_text(m[4]) or v4_tsv.intended(m[4] + ";", labels)
        return "%srts%s%s%s" % (cpre(m[1]), " delayed" if m[2] else "", " else " if m[3] else " || ", a)
    m = re.fullmatch(r"R(\d+) = (-?\d+);", text)
    if m:
        return "R%s <- imm 0x%08x" % (m[1], int(m[2]) & 0xFFFFFFFF)
    return _V7_INTENDED(text, labels, p)


def main(srcdir, workdir, words_tsv, check_tsv):
    # v7_tsv.main holds the object/cdump/listing/link hard checks; run it on the v0.8 set.
    v7_tsv.ORDER, v7_tsv.decode, v7_tsv.intended = ORDER, decode, intended
    return v7_tsv.main(srcdir, workdir, words_tsv, check_tsv)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("usage: v8_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv")
    sys.exit(main(*sys.argv[1:]))
