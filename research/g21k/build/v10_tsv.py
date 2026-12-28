#!/usr/bin/env python3
"""Linked words and TR meaning check for the contract v0.10 kernels (D-030, the shifter).

SHARC Lab original code (2026-12-28).
usage: v10_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv

SRC_DIR   fixtures/v10 (K.asm, verbatim listings of integration/kernels/V10-KERNELS.md)
WORK_DIR  output of assemble_v10.sh kernels step: K.is, K.obj, K.lst, K.cdump, K.exe, K.asm.log

The hard checks and the table layout are those of v7_tsv.main (run with this module's
ORDER, decode and intended). The decoder adds, from the TR only:
  COMPUTE CU = 10  Table B-6 (TR pp. B-63/B-64) syntax/opcode, fields as TR p. B-2:
                   bit 22 = 0, CU 21:20 = 10, OPCODE 19:12, RN 11:8, RX 7:4, RY 3:0
  Type 6           000 00010 blank(39:38) COND(37:33) blank(32:31) DATAEX(30:27)
                   blank(26:23) 0(22) SHIFTOP(21:16) DATA(15:8) RN(7:4) RX(3:0)  (TR A-40)
  Type 6 + access  100 0 I(43:41) M(40:38) COND G(32) D(31) DATAEX DREG(26:23) 0 SHIFTOP ...
The one non-TR element: SHIFTOP is read as OPCODE[7:2] of the Table B-6 row (TR A-40
names the field only; asm21k OBS, DOMAIN_V10 s.1, HV-shiftop). <data8> is s8(DATA) and
DATAEX must be sext(DATA[7]) (DOMAIN_V10 s.1; ValueError otherwise); <bit6>:<len6> =
imm[5:0]:imm[11:6] with imm = DATAEX:DATA (TR A-40 text).
The meaning of a shifter op is "<op>: <TR syntax with register numbers and operand>",
<op> the DOMAIN_V10 s.1 name with _r (Ry) or _i (immediate), or "excluded".
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tr_check  # noqa: E402
import v7_tsv  # noqa: E402
import v8_tsv  # noqa: E402
import v9_tsv  # noqa: E402

ORDER = ["shifts", "fields", "bits"]  # V10-KERNELS.md listing order
# (OPCODE, DOMAIN_V10 op name, TR Table B-6 syntax with "@" for Ry|<data8>|<bit6>:<len6>)
TABLE_B6 = [
    (0x00, "lshift", "Rn = LSHIFT Rx BY @"), (0x20, "or_lshift", "Rn = Rn OR LSHIFT Rx BY @"),
    (0x04, "ashift", "Rn = ASHIFT Rx BY @"), (0x24, "or_ashift", "Rn = Rn OR ASHIFT Rx BY @"),
    (0x08, "rot", "Rn = ROT Rx BY @"), (0xC4, "bclr", "Rn = BCLR Rx BY @"),
    (0xC0, "bset", "Rn = BSET Rx BY @"), (0xC8, "btgl", "Rn = BTGL Rx BY @"), (0xCC, "btst", "BTST Rx BY @"),
    (0x44, "fdep", "Rn = FDEP Rx BY @"), (0x64, "or_fdep", "Rn = Rn OR FDEP Rx BY @"),
    (0x4C, "fdep_se", "Rn = FDEP Rx BY @ (SE)"), (0x6C, "or_fdep_se", "Rn = Rn OR FDEP Rx BY @ (SE)"),
    (0x40, "fext", "Rn = FEXT Rx BY @"), (0x48, "fext_se", "Rn = FEXT Rx BY @ (SE)"),
]
EXCLUDED_B6 = [(0x80, "Rn = EXP Rx"), (0x84, "Rn = EXP Rx (EX)"), (0x88, "Rn = LEFTZ Rx"),
               (0x8C, "Rn = LEFTO Rx"), (0x90, "Rn = FPACK Fx"), (0x94, "Fn = FUNPACK Rx")]
B6 = {op: (name, syn) for op, name, syn in TABLE_B6}
B6X = dict(EXCLUDED_B6)
FIELD_OPS = {0x44, 0x64, 0x4C, 0x6C, 0x40, 0x48}
V3_COND = {0, 1, 2, 16, 17, 18, 31}  # EQ LT LE NE GE GT TRUE (DOMAIN_V3, UM Table 3-4)
COND = v9_tsv.COND
_V8_COMPUTE, _V8_COMPUTE_TEXT = v8_tsv.compute, v8_tsv.compute_text


def s8(v):
    return v - 256 if v & 0x80 else v


def fill(syn, rn, rx, y):
    return syn.replace("Rn", "R%d" % rn).replace("Rx", "R%d" % rx).replace("@", y)


def shift_compute(c):
    """CU = 10 compute field -> meaning (TR Table B-6), or ValueError."""
    if c >> 22 & 1 or c >> 20 & 3 != 2:
        raise ValueError("not a shifter compute")
    op, rn, rx, ry = c >> 12 & 0xFF, c >> 8 & 0xF, c >> 4 & 0xF, c & 0xF
    if op in B6:
        name, syn = B6[op]
        if name == "btst" and rn:
            raise ValueError("BTST with Rn field %d" % rn)
        return "%s_r: %s" % (name, fill(syn, rn, rx, "R%d" % ry))
    if op in B6X:
        syn = B6X[op]
        if ry:
            raise ValueError("unused Ry field %d for %s" % (ry, syn))
        return "excluded: " + re.sub(r"([RF])([nx])\b", lambda m: "%s%d" % (m[1], rn if m[2] == "n" else rx), syn)
    raise ValueError("shifter opcode 0x%02x not in TR Table B-6" % op)


def compute(c):
    if not c >> 22 & 1 and c >> 20 & 3 == 2:
        return shift_compute(c)
    return _V8_COMPUTE(c)


def shiftimm(w):
    """Type 6 shift fields (bits 30:27 and 22:0) -> meaning, or ValueError."""
    if w >> 22 & 1:
        raise ValueError("Type 6 bit 22 set")
    op, dx, data, rn, rx = (w >> 16 & 0x3F) << 2, w >> 27 & 0xF, w >> 8 & 0xFF, w >> 4 & 0xF, w & 0xF
    if op not in B6:
        raise ValueError("SHIFTOP 0x%02x: no TR Table B-6 row with OPCODE[7:2] = SHIFTOP" % (op >> 2))
    name, syn = B6[op]
    if op in FIELD_OPS:
        imm = dx << 8 | data
        y = "%d:%d" % (imm & 0x3F, imm >> 6)
    else:
        if dx != (0xF if data & 0x80 else 0):
            raise ValueError("DATAEX %x is not sext(DATA[7]) for <data8> 0x%02x" % (dx, data))
        y = "%d" % s8(data)
    if name == "btst" and rn:
        raise ValueError("BTST with Rn field %d" % rn)
    return "%s_i: %s" % (name, fill(syn, rn, rx, y))


def pre(cond):
    return "" if cond == 31 else "if %s: " % COND[cond]


def decode(w, p):
    top = w >> 40
    if top == 0x01:                                       # Type 2, TR A-32
        if w >> 38 & 3 or w >> 23 & 0x3FF:
            raise ValueError("Type 2 blank bits set")
        return "T2", pre(w >> 33 & 0x1F) + compute(w & 0x7FFFFF)
    if top == 0x02:                                       # Type 6 without data access, TR A-40
        if w >> 38 & 3 or w >> 31 & 3 or w >> 23 & 0xF:
            raise ValueError("Type 6 blank bits set")
        return "T6", pre(w >> 33 & 0x1F) + shiftimm(w)
    if w >> 44 == 0b1000:                                 # Type 6 with data access, TR A-40
        i, m, cond, g, d, r = w >> 41 & 7, w >> 38 & 7, w >> 33 & 0x1F, w >> 32 & 1, w >> 31 & 1, w >> 23 & 0xF
        sp, ix, mx = "PM" if g else "DM", i + 8 * g, m + 8 * g
        return "T6dm", pre(cond) + shiftimm(w) + " || " + v9_tsv.xfer(d, "R%d" % r, "%s[I%d]" % (sp, ix),
                                                                     "I%d += M%d" % (ix, mx))
    return v9_tsv.decode(w, p)


NUM = r"-?(?:0x[0-9A-Fa-f]+|\d+)"


def _syn_re(syn, imm):
    out = ""
    for tok in re.split(r"(R[nx]\b|@)", syn):
        if tok == "Rn":
            out += r"R(?P<n>\d+)" if "(?P<n>" not in out else r"R(?P=n)"
        elif tok == "Rx":
            out += r"R(?P<x>\d+)"
        elif tok == "@":
            out += r"(?P<y>%s)" % (imm if imm else r"R\d+")
        else:
            out += re.escape(tok)
    return re.compile(out)


SYNTAX = []
for _op, _name, _syn in TABLE_B6:
    _imm = r"%s:%s" % (NUM, NUM) if _op in FIELD_OPS else NUM
    SYNTAX.append((_name + "_r", _syn, _syn_re(_syn, None)))
    SYNTAX.append((_name + "_i", _syn, _syn_re(_syn, _imm)))
SYNTAX_X = [(syn, re.compile(re.escape(syn).replace("Rn", r"R(?P<n>\d+)").replace("Rx", r"R(?P<x>\d+)")
                             .replace("Fn", r"F(?P<n>\d+)").replace("Fx", r"F(?P<x>\d+)"))) for _o, syn in EXCLUDED_B6]


def shift_text(c):
    """Listing text of one shifter operation -> meaning, or None."""
    for name, syn, rx in SYNTAX:
        m = rx.fullmatch(c)
        if m:
            y = m["y"]
            if name.endswith("_i"):
                y = ":".join("%d" % int(v, 0) for v in y.split(":"))
            return "%s: %s" % (name, fill(syn, int(m.groupdict().get("n") or 0), int(m["x"]), y))
    for syn, rx in SYNTAX_X:
        m = rx.fullmatch(c)
        if m:
            return "excluded: " + re.sub(r"([RF])([nx])\b", lambda q: "%s%s" % (q[1], m[q[2]]), syn)
    return None


def compute_text(c):
    return shift_text(c) or _V8_COMPUTE_TEXT(c)


def _cond(c):
    if not c or c == "TRUE":
        return ""
    return "if %s: " % c.replace("NOT ", "NOT")


CND = r"(?:IF ((?:NOT )?\w+) )?"


def intended(text, labels, p):
    m = re.fullmatch(CND + r"(.*);", text)
    body = m[2]
    a = shift_text(body)
    if a:
        return _cond(m[1]) + a
    mm = re.fullmatch(r"(.+), (?:(R\d+) = (DM|PM)\(I(\d+), M(\d+)\)|(DM|PM)\(I(\d+), M(\d+)\) = (R\d+))", body)
    if mm and shift_text(mm[1]) and shift_text(mm[1]).split(":")[0].endswith("_i"):
        if mm[2]:
            x = v9_tsv.xfer(0, mm[2], "%s[I%s]" % (mm[3], mm[4]), "I%s += M%s" % (mm[4], mm[5]))
        else:
            x = v9_tsv.xfer(1, mm[9], "%s[I%s]" % (mm[6], mm[7]), "I%s += M%s" % (mm[7], mm[8]))
        return _cond(m[1]) + shift_text(mm[1]) + " || " + x
    mm = re.fullmatch(r"(JUMP|CALL) \(PC, (%s|[A-Za-z_]\w*)\)( \(DB\))?, (ELSE )?(.*)" % NUM, body)
    if mm and shift_text(mm[5]):
        t = p + int(mm[2], 0) if re.fullmatch(NUM, mm[2]) else labels[mm[2]]
        return "%s%s pc6 %+d -> 0x%06x%s%s%s" % (_cond(m[1]), mm[1].lower(), t - p, t, " delayed" if mm[3] else "",
                                                " else " if mm[4] else " || ", shift_text(mm[5]))
    mm = re.fullmatch(r"RTS( \(DB\))?, (ELSE )?(.*)", body)
    if mm and shift_text(mm[3]):
        return "%srts%s%s%s" % (_cond(m[1]), " delayed" if mm[1] else "", " else " if mm[2] else " || ",
                                shift_text(mm[3]))
    return v9_tsv.intended(text, labels, p)


def install():
    """Route the older decoders' compute fields (Type 9/11 tails, Type 3) through compute()."""
    v8_tsv.compute, v8_tsv.compute_text = compute, compute_text
    v8_tsv.COND = COND  # every UM Table 3-4 name (the SV/SZ neighbours), v0.3 names unchanged


def main(srcdir, workdir, words_tsv, check_tsv):
    install()
    v7_tsv.ORDER, v7_tsv.decode, v7_tsv.intended = ORDER, decode, intended
    return v7_tsv.main(srcdir, workdir, words_tsv, check_tsv)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("usage: v10_tsv.py SRC_DIR WORK_DIR WORDS.tsv CHECK.tsv")
    sys.exit(main(*sys.argv[1:]))
