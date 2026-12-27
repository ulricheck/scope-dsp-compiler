#!/usr/bin/env python3
"""Linked words and TR meaning check for the contract v0.9 kernels (D-029).

SHARC Lab original code (2026-12-27).
usage: v9_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv

SRC_DIR   fixtures/v9 (K.asm, verbatim listings of integration/kernels/V9-KERNELS.md)
WORK_DIR  output of assemble_v9.sh kernels step: K.is, K.obj, K.lst, K.cdump, K.exe, K.asm.log

The hard checks and the table layout are those of v7_tsv.main (run with this module's
ORDER, decode and intended). The decoder adds, from the TR only (Appendix A figures,
Table A-5 field states, Table A-9 universal register codes):
  Type 3   010 U(44) I(43:41) M(40:38) COND(37:33) G(32) D(31) UREG(30:23) COMPUTE(22:0)  A-33/A-34
  Type 4   011 0 I(43:41) G(40) D(39) U(38) COND(37:33) DATA(32:27) DREG(26:23) COMPUTE   A-35/A-36
  Type 14  000 100 G(41) D(40) UREG(39:32) ADDR(31:0)                                     A-63
  Type 15  101 G(44) I(43:41) D(40) UREG(39:32) DATA(31:0)                                A-65
  Type 17  000 01111 UREG(39:32) DATA(31:0)                                               A-69
  Type 7   000 00100 blank(39) G(38) COND(37:33) I(32:30) M(29:27) COMPUTE                A-42
  Type 19  000 10110 BR(39) G(38) blank(37:35) I(34:32) DATA(31:0)                        A-73
  Type 1   001 DMD(44) DMI DMM PMD(37) DMDREG(36:33) PMI PMM PMDREG(26:23) COMPUTE        A-30
  U 0 = premodify without update, 1 = postmodify with update; G 0 = DAG1/DM, 1 = DAG2/PM;
  D 0 = read, 1 = write (Table A-5 DMD/PMD states; the type figures say only "access type").
Meanings are semantic, not type names: a premodify address is "DM[Ia + 0x<32-bit modify>]"
for Type 15 and for Type 4 U = 0 alike (the tr_ref column names the type); a postmodify
is "DM[Ia]; Ia += Mb" or "DM[Ia]; Ia += <d>" (d = sext6(DATA)).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tr_check  # noqa: E402
import v4_tsv  # noqa: E402
import v6_tsv  # noqa: E402
import v7_tsv  # noqa: E402
import v8_tsv  # noqa: E402

ORDER = ["delay4", "fir4", "echo4"]  # V9-KERNELS.md listing order
COND = {v: k for k, v in tr_check.COND.items() if k not in ("FOREVER", "LCE")}  # UM Table 3-4
UREG_NAME = {}
for _n, _c in tr_check.UREG.items():  # TR Table A-9/A-10 codes; R (not F) names for 0x00-0x0F
    if not _n.startswith("F"):
        UREG_NAME.setdefault(_c, _n)


def uname(code):
    if code not in UREG_NAME:
        raise ValueError("ureg code 0x%02x not in TR Table A-9/A-10" % code)
    return UREG_NAME[code]


def pre(cond):
    return "" if cond == 31 else "if %s: " % COND[cond]


def comp(c):
    return " || " + v8_tsv.compute(c) if c else ""


def xfer(d, reg, mem, upd):
    s = ("%s <- %s" % (mem, reg)) if d else ("%s <- %s" % (reg, mem))
    return s + ("; %s" % upd if upd else "")


def decode(w, p):
    t3 = w >> 45
    if t3 == 0b010:                                       # Type 3, TR A-33/A-34
        u, i, m, cond, g, d = w >> 44 & 1, w >> 41 & 7, w >> 38 & 7, w >> 33 & 0x1F, w >> 32 & 1, w >> 31 & 1
        sp, ix, mx = "PM" if g else "DM", i + 8 * g, m + 8 * g
        mem, upd = ("%s[I%d]" % (sp, ix), "I%d += M%d" % (ix, mx)) if u else ("%s[I%d + M%d]" % (sp, ix, mx), "")
        return "T3", pre(cond) + xfer(d, uname(w >> 23 & 0xFF), mem, upd) + comp(w & 0x7FFFFF)
    if t3 == 0b011 and not w >> 44 & 1:                   # Type 4, TR A-35/A-36
        i, g, d, u, cond = w >> 41 & 7, w >> 40 & 1, w >> 39 & 1, w >> 38 & 1, w >> 33 & 0x1F
        dm = v6_tsv.sext6(w >> 27 & 0x3F)
        sp, ix = "PM" if g else "DM", i + 8 * g
        mem, upd = ("%s[I%d]" % (sp, ix), "I%d += %d" % (ix, dm)) if u else \
            ("%s[I%d + 0x%08x]" % (sp, ix, dm & 0xFFFFFFFF), "")
        return "T4", pre(cond) + xfer(d, "R%d" % (w >> 23 & 0xF), mem, upd) + comp(w & 0x7FFFFF)
    if t3 == 0b101:                                       # Type 15, TR A-65
        g, i, d = w >> 44 & 1, w >> 41 & 7, w >> 40 & 1
        mem = "%s[I%d + 0x%08x]" % ("PM" if g else "DM", i + 8 * g, w & 0xFFFFFFFF)
        return "T15", xfer(d, uname(w >> 32 & 0xFF), mem, "")
    if t3 == 0b001:                                       # Type 1, TR A-30
        def one(dd, r, sp, ix, mx):
            return xfer(dd, "R%d" % r, "%s[I%d]" % (sp, ix), "I%d += M%d" % (ix, mx))
        a = one(w >> 44 & 1, w >> 33 & 0xF, "DM", w >> 41 & 7, w >> 38 & 7)
        b = one(w >> 37 & 1, w >> 23 & 0xF, "PM", 8 + (w >> 30 & 7), 8 + (w >> 27 & 7))
        return "T1", a + " || " + b + comp(w & 0x7FFFFF)
    top = w >> 40
    if w >> 42 == 0b000100:                               # Type 14, TR A-63
        g, d = w >> 41 & 1, w >> 40 & 1
        return "T14", xfer(d, uname(w >> 32 & 0xFF), "%s[abs 0x%08x]" % ("PM" if g else "DM", w & 0xFFFFFFFF), "")
    if top == 0x0F:                                       # Type 17, TR A-69
        return "T17", "%s <- imm 0x%08x" % (uname(w >> 32 & 0xFF), w & 0xFFFFFFFF)
    if top == 0x04:                                       # Type 7, TR A-42
        if w >> 39 & 1:
            raise ValueError("Type 7 bit 39 set")
        g = w >> 38 & 1
        return "T7", pre(w >> 33 & 0x1F) + "modify I%d by M%d" % ((w >> 30 & 7) + 8 * g, (w >> 27 & 7) + 8 * g) + \
            comp(w & 0x7FFFFF)
    if top == 0x16:                                       # Type 19, TR A-73
        if w >> 35 & 7:
            raise ValueError("Type 19 bits 37:35 set")
        return "T19", "%s I%d by 0x%08x" % ("bitrev" if w >> 39 & 1 else "modify", (w >> 32 & 7) + 8 * (w >> 38 & 1),
                                             w & 0xFFFFFFFF)
    return v8_tsv.decode(w, p)


NUM = r"-?(?:0x[0-9A-Fa-f]+|\d+)"
CND = r"(?:IF (\w+) )?"


def _reg(r):
    return "R" + r[1:] if re.fullmatch(r"F\d+", r) else r


def _mem(sp, inner):
    """Text inside DM(...)/PM(...) -> (memory string, update string)."""
    m = re.fullmatch(r"I(\d+), M(\d+)", inner)
    if m:
        return "%s[I%s]" % (sp, m[1]), "I%s += M%s" % (m[1], m[2])
    m = re.fullmatch(r"M(\d+), I(\d+)", inner)
    if m:
        return "%s[I%s + M%s]" % (sp, m[2], m[1]), ""
    m = re.fullmatch(r"I(\d+), (%s)" % NUM, inner)
    if m:
        return "%s[I%s]" % (sp, m[1]), "I%s += %d" % (m[1], int(m[2], 0))
    m = re.fullmatch(r"(%s), I(\d+)" % NUM, inner)
    if m:
        return "%s[I%s + 0x%08x]" % (sp, m[2], int(m[1], 0) & 0xFFFFFFFF), ""
    m = re.fullmatch(NUM, inner)
    if m:
        return "%s[abs 0x%08x]" % (sp, int(inner, 0)), ""
    return None


def _move(t):
    m = re.fullmatch(r"(\w+) = (DM|PM)\((.+)\)", t)
    if m and _mem(m[2], m[3]):
        return xfer(0, _reg(m[1]), *_mem(m[2], m[3]))
    m = re.fullmatch(r"(DM|PM)\((.+)\) = (\w+)", t)
    if m and _mem(m[1], m[2]):
        return xfer(1, _reg(m[3]), *_mem(m[1], m[2]))
    return None


def _compute(c):
    return v8_tsv.compute_text(c) or v4_tsv.intended(c + ";", {})


def intended(text, labels, p):
    m = re.fullmatch(CND + r"(.*);", text)
    cp = "if %s: " % m[1] if m[1] and m[1] != "TRUE" else ""
    body = m[2]
    mv = _move(body)
    if mv:
        return cp + mv
    mm = re.fullmatch(r"(.+?), ((?:\w+ = )?(?:DM|PM)\(.*)", body)
    if mm and _move(mm[2]):
        if re.fullmatch(r"\w+ = DM\(I\d+, M\d+\)|DM\(I\d+, M\d+\) = \w+", mm[1]):   # Type 1 pair
            return cp + _move(mm[1]) + " || " + _move(mm[2])
        return cp + _move(mm[2]) + " || " + _compute(mm[1])
    mm = re.fullmatch(r"(?:(.+), )?MODIFY\(I(\d+), (M\d+|%s)\)" % NUM, body)
    if mm:
        by = mm[3] if mm[3].startswith("M") else "0x%08x" % (int(mm[3], 0) & 0xFFFFFFFF)
        return cp + "modify I%s by %s" % (mm[2], by) + (" || " + _compute(mm[1]) if mm[1] else "")
    mm = re.fullmatch(r"(\w+) = (%s)" % NUM, body)
    if mm and not text.startswith("IF "):
        return "%s <- imm 0x%08x" % (_reg(mm[1]), int(mm[2], 0) & 0xFFFFFFFF)
    return v8_tsv.intended(text, labels, p)


def main(srcdir, workdir, words_tsv, check_tsv):
    v7_tsv.ORDER, v7_tsv.decode, v7_tsv.intended = ORDER, decode, intended
    return v7_tsv.main(srcdir, workdir, words_tsv, check_tsv)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("usage: v9_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv")
    sys.exit(main(*sys.argv[1:]))
