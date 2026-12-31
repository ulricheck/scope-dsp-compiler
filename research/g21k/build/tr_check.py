#!/usr/bin/env python3
"""TR-derived word builder used to cross-check g21k a21000 output.

SHARC Lab original code (2026-12-26). Every table and bit position here comes from
the ADSP-21065L Technical Reference Rev 2.0 (TR, sha256 2395faeb...): Appendix A
instruction figures (types 1-24, pp. A-30..A-82), Tables A-9/A-10 (universal
register codes, pp. A-26/A-27), Appendix B compute tables (B-1 ALU, B-3/B-4
multiplier and mod2, B-6 shifter, B-10 multifunction, dual add/sub B-96/B-98,
MR transfers B-60) and UM Table 3-4 (condition codes, UM pp. 3-13..3-15).
It does NOT read or copy g21k sources or any lab lane's code. It is a third
encoder for agreement checks only; it is not a lab deliverable and must not be
fed to the decoder/machine/oracle lanes.

For each fixture row the builder parses the assembly text and returns either
  ("word", int, note)       the word the TR implies,
  ("not-in-tr", None, why)  the TR (21065L) documents no such form/register,
  ("uncovered", None, why)  outside this checker's scope.
Rows whose object word carries a relocation are checked against the word linked
at 0x9000 (asm21k_linked9000.tsv).
2026-12-27 (contract v0.5): `(PC, lbl)` is built as lbl - the instruction's own
address (TR A-47 "current PC", DOMAIN_V5 s.1); Types 9/10 PC-relative (6-bit
RELADDR 32:27, TR A-50/A-53) were added, and modifier lists such as (DB, LA)
are parsed for Type 8. 2026-12-27 (contract v0.6): Type 11 RTS/RTI with a
compute or ELSE compute clause (E bit 25, COMPUTE 22:0, TR A-55) and modifier
lists such as (DB, LR). 2026-12-27 (contract v0.7): Type 12 with a UREG count
(000 01101, UREG 39:32, TR A-59), `(PC, n)`, `(PC, lbl)` and absolute numeric end
addresses (converted to end - own address, TR A-59), DATA and RELADDR range
checks, and UNTIL other than LCE marked not-in-tr. Type 10 D uses the same read 0 /
write 1 reading as the other types; the TR field text gives no values.
2026-12-27 (contract v0.8): TABLE_B1_B2 lists the TR Table B-1 (fixed point, pp.
B-3/B-4) and Table B-2 (floating point, pp. B-4/B-5) syntax/opcode pairs as printed,
and alu_decode() is the reverse, TR-only field decode of a single-function ALU
compute (bit 22 = 0, CU 21:20 = 00, OPCODE 19:12, RN 11:8, RX 7:4, RY 3:0, TR
p. B-1 / A-32). Register fields the syntax does not name must be 0 (DOMAIN_V8 s.1).
The TR prints "Fn = COMP(Fx, Fy)" for 1000 1010 and "FN = MAX(Fx, Fy)" for 1110 0010;
both are read as COMP(Fx, Fy) and Fn = MAX(Fx, Fy). The ALU encoder list above is
unchanged (it already carried every Table B-1/B-2 row), so the v0.1-v0.7 tr_check
tables regenerate byte-identically.
2026-12-27 (contract v0.9): DAG1 data addressing, TR A-33..A-36, A-63, A-65, A-69, Table
A-5 (U 0 = premodify without update, 1 = postmodify with update; G 0 = DAG1/DM, 1 =
DAG2/PM; DMD/PMD 0 = read, 1 = write, used for every D bit) and Table A-9 (I 0x10+k, M
0x20+k, L 0x30+k, B 0x40+k). Type 4 premodify `DM(<data6>, Ia)` was added and both Type 4
directions now take decimal or hex DATA and range-check it (-32..31, "6-bit twos
complement", TR A-36); Type 15 takes negative decimal DATA and range-checks <data32>.
`DM(<n>, Ia)` matches both Type 4 (U = 0) and Type 15 in the TR syntax: the builder
picks Type 4 only when the text needs a COND or COMPUTE field (an IF, a compute),
which Type 15 lacks, and Type 15 otherwise (tr_alternative() gives the other word).
The "ureg may not be from the same DAG as Ia/Mb" rule of Types 3 and 15 (TR A-33,
A-65) is enforced (not-in-tr) only when SAME_DAG_RULE is set (the v0.9 scripts set it):
the frozen v1 table has `I0 = DM(0x1, I1);` (f05_memory.asm line 12) as agree, and
it must regenerate byte-identically. Type 17 / Type 14 values outside 32 bits are not-in-tr. Type 16 also takes decimal <data32>.
2026-12-28 (contract v0.10): the shifter, TR Table B-6 (pp. B-63/B-64) and Type 6 (TR
A-39..A-41), enforced only when V10 is set (the v0.10 scripts set it; every older table
keeps the v0.8 Type 6 reading with DATAEX masked and regenerates byte-identically):
  * Type 2 compute CU = 10 gains the Table B-6 rows missing from SHIFT (the OR forms,
    which need the same Rn on both sides, and FDEP/FEXT (SE)); BTST takes no Rn.
  * an immediate shifter operand in a COMPUTE field (Type 2/9/11 cop, Type 3 compute)
    is not-in-tr: "instruction types must obtain the y-input from the Register File"
    (TR p. B-63); only Type 6 carries <data8> or <bit6>:<len6>.
  * Type 6 without data access: 000 00010 COND(37:33) DATAEX(30:27) 0(22) SHIFTOP(21:16)
    DATA(15:8) RN(7:4) RX(3:0); with data access: 100 0 I(43:41) M(40:38) COND G(32)
    D(31) DATAEX(30:27) DREG(26:23) 0 SHIFTOP DATA RN RX (G and D as v0.9).
    <data8> is read as an 8-bit two's complement value -128..127 (negative counts are
    TR syntax; the TR gives no signedness); DATAEX for <data8> is not defined by the
    TR, and the builder writes sext(DATA[7]) (the DOMAIN_V10 s.1 reading; asm21k OBS),
    so a word that differs only there is a DISAGREE, not masked. <bit6>:<len6> are two
    6-bit fields (0..63 each), imm = len6:bit6 = DATAEX:DATA (TR A-40 text).
  * SHIFTOP = OPCODE[7:2] of the Table B-6 row is NOT in the TR (A-40 says only
    "specifies the Shifter operation"); it is the OBS reading of asm21k (DOMAIN_V10,
    HV-shiftop), recorded per op in fixtures/shiftop_v10.tsv.

usage: tr_check.py WORDS.tsv LINKED.tsv RELOCS.tsv FIXDIR [--same-dag|--v10]  -> TSV on stdout + summary on stderr
"""
import csv
import re
import sys

COND = {"EQ": 0, "LT": 1, "LE": 2, "AC": 3, "AV": 4, "MV": 5, "MS": 6, "SV": 7, "SZ": 8,
        "FLAG0_IN": 9, "FLAG1_IN": 10, "FLAG2_IN": 11, "FLAG3_IN": 12, "TF": 13, "BM": 14,
        "NOTLCE": 15, "LCE": 15, "NE": 16, "GE": 17, "GT": 18, "NOTAC": 19, "NOTAV": 20,
        "NOTMV": 21, "NOTMS": 22, "NOTSV": 23, "NOTSZ": 24, "NOTFLAG0_IN": 25,
        "NOTFLAG1_IN": 26, "NOTFLAG2_IN": 27, "NOTFLAG3_IN": 28, "NOTTF": 29, "NOTBM": 30,
        "TRUE": 31, "FOREVER": 31}

UREG = {"FADDR": 0x60, "DADDR": 0x61, "PC": 0x63, "PCSTK": 0x64, "PCSTKP": 0x65,
        "LADDR": 0x66, "CURLCNTR": 0x67, "LCNTR": 0x68, "USTAT1": 0x70, "USTAT2": 0x71,
        "IRPTL": 0x79, "MODE2": 0x7A, "MODE1": 0x7B, "ASTAT": 0x7C, "IMASK": 0x7D,
        "STKY": 0x7E, "IMASKP": 0x7F, "PX": 0xDB, "PX1": 0xDC, "PX2": 0xDD}
for _i in range(16):
    UREG["R%d" % _i] = UREG["F%d" % _i] = _i
    for _k, _b in (("I", 0x10), ("M", 0x20), ("L", 0x30), ("B", 0x40)):
        UREG["%s%d" % (_k, _i)] = _b + _i
NOT_IN_TR_REGS = {"TPERIOD", "TCOUNT", "EMUCLK", "EMUCLK2"}  # absent from TR Tables A-9/A-10

ALU = [  # (regex over the spaceless upper-case text, opcode, operand roles)
    (r"R(?P<n>\d+)=R(?P<x>\d+)\+R(?P<y>\d+)", 0x01), (r"R(?P<n>\d+)=R(?P<x>\d+)-R(?P<y>\d+)", 0x02),
    (r"R(?P<n>\d+)=R(?P<x>\d+)\+R(?P<y>\d+)\+CI", 0x05), (r"R(?P<n>\d+)=R(?P<x>\d+)-R(?P<y>\d+)\+CI-1", 0x06),
    (r"R(?P<n>\d+)=\(R(?P<x>\d+)\+R(?P<y>\d+)\)/2", 0x09), (r"COMP\(R(?P<x>\d+),R(?P<y>\d+)\)", 0x0A),
    (r"R(?P<n>\d+)=R(?P<x>\d+)\+CI", 0x25), (r"R(?P<n>\d+)=R(?P<x>\d+)\+CI-1", 0x26),
    (r"R(?P<n>\d+)=R(?P<x>\d+)\+1", 0x29), (r"R(?P<n>\d+)=R(?P<x>\d+)-1", 0x2A),
    (r"R(?P<n>\d+)=-R(?P<x>\d+)", 0x22), (r"R(?P<n>\d+)=ABSR(?P<x>\d+)", 0x30),
    (r"R(?P<n>\d+)=PASSR(?P<x>\d+)", 0x21), (r"R(?P<n>\d+)=R(?P<x>\d+)ANDR(?P<y>\d+)", 0x40),
    (r"R(?P<n>\d+)=R(?P<x>\d+)ORR(?P<y>\d+)", 0x41), (r"R(?P<n>\d+)=R(?P<x>\d+)XORR(?P<y>\d+)", 0x42),
    (r"R(?P<n>\d+)=NOTR(?P<x>\d+)", 0x43), (r"R(?P<n>\d+)=MIN\(R(?P<x>\d+),R(?P<y>\d+)\)", 0x61),
    (r"R(?P<n>\d+)=MAX\(R(?P<x>\d+),R(?P<y>\d+)\)", 0x62), (r"R(?P<n>\d+)=CLIPR(?P<x>\d+)BYR(?P<y>\d+)", 0x63),
    (r"F(?P<n>\d+)=F(?P<x>\d+)\+F(?P<y>\d+)", 0x81), (r"F(?P<n>\d+)=F(?P<x>\d+)-F(?P<y>\d+)", 0x82),
    (r"F(?P<n>\d+)=ABS\(F(?P<x>\d+)\+F(?P<y>\d+)\)", 0x91), (r"F(?P<n>\d+)=ABS\(F(?P<x>\d+)-F(?P<y>\d+)\)", 0x92),
    (r"F(?P<n>\d+)=\(F(?P<x>\d+)\+F(?P<y>\d+)\)/2", 0x89), (r"COMP\(F(?P<x>\d+),F(?P<y>\d+)\)", 0x8A),
    (r"F(?P<n>\d+)=-F(?P<x>\d+)", 0xA2), (r"F(?P<n>\d+)=ABSF(?P<x>\d+)", 0xB0),
    (r"F(?P<n>\d+)=PASSF(?P<x>\d+)", 0xA1), (r"F(?P<n>\d+)=RNDF(?P<x>\d+)", 0xA5),
    (r"F(?P<n>\d+)=SCALBF(?P<x>\d+)BYR(?P<y>\d+)", 0xBD), (r"R(?P<n>\d+)=MANTF(?P<x>\d+)", 0xAD),
    (r"R(?P<n>\d+)=LOGBF(?P<x>\d+)", 0xC1), (r"R(?P<n>\d+)=FIXF(?P<x>\d+)BYR(?P<y>\d+)", 0xD9),
    (r"R(?P<n>\d+)=FIXF(?P<x>\d+)", 0xC9), (r"R(?P<n>\d+)=TRUNCF(?P<x>\d+)BYR(?P<y>\d+)", 0xDD),
    (r"R(?P<n>\d+)=TRUNCF(?P<x>\d+)", 0xCD), (r"F(?P<n>\d+)=FLOATR(?P<x>\d+)BYR(?P<y>\d+)", 0xDA),
    (r"F(?P<n>\d+)=FLOATR(?P<x>\d+)", 0xCA), (r"F(?P<n>\d+)=RECIPSF(?P<x>\d+)", 0xC4),
    (r"F(?P<n>\d+)=RSQRTSF(?P<x>\d+)", 0xC5), (r"F(?P<n>\d+)=F(?P<x>\d+)COPYSIGNF(?P<y>\d+)", 0xE0),
    (r"F(?P<n>\d+)=MIN\(F(?P<x>\d+),F(?P<y>\d+)\)", 0xE1), (r"F(?P<n>\d+)=MAX\(F(?P<x>\d+),F(?P<y>\d+)\)", 0xE2),
    (r"F(?P<n>\d+)=CLIPF(?P<x>\d+)BYF(?P<y>\d+)", 0xE3),
]
SHIFT = [
    (r"R(?P<n>\d+)=LSHIFTR(?P<x>\d+)BYR(?P<y>\d+)", 0x00), (r"R(?P<n>\d+)=ASHIFTR(?P<x>\d+)BYR(?P<y>\d+)", 0x04),
    (r"R(?P<n>\d+)=ROTR(?P<x>\d+)BYR(?P<y>\d+)", 0x08), (r"R(?P<n>\d+)=BCLRR(?P<x>\d+)BYR(?P<y>\d+)", 0xC4),
    (r"R(?P<n>\d+)=BSETR(?P<x>\d+)BYR(?P<y>\d+)", 0xC0), (r"R(?P<n>\d+)=BTGLR(?P<x>\d+)BYR(?P<y>\d+)", 0xC8),
    (r"BTSTR(?P<x>\d+)BYR(?P<y>\d+)", 0xCC), (r"R(?P<n>\d+)=FDEPR(?P<x>\d+)BYR(?P<y>\d+)", 0x44),
    (r"R(?P<n>\d+)=FEXTR(?P<x>\d+)BYR(?P<y>\d+)", 0x40), (r"R(?P<n>\d+)=EXPR(?P<x>\d+)", 0x80),
    (r"R(?P<n>\d+)=EXPR(?P<x>\d+)\(EX\)", 0x84), (r"R(?P<n>\d+)=LEFTZR(?P<x>\d+)", 0x88),
    (r"R(?P<n>\d+)=LEFTOR(?P<x>\d+)", 0x8C), (r"R(?P<n>\d+)=FPACKF(?P<x>\d+)", 0x90),
    (r"F(?P<n>\d+)=FUNPACKR(?P<x>\d+)", 0x94),
]
SHIFT_V10 = [  # TR Table B-6 rows not in SHIFT (V10 only); "n2" must equal "n" (Rn = Rn OR ...)
    (r"R(?P<n>\d+)=R(?P<n2>\d+)ORLSHIFTR(?P<x>\d+)BYR(?P<y>\d+)", 0x20),
    (r"R(?P<n>\d+)=R(?P<n2>\d+)ORASHIFTR(?P<x>\d+)BYR(?P<y>\d+)", 0x24),
    (r"R(?P<n>\d+)=FDEPR(?P<x>\d+)BYR(?P<y>\d+)\(SE\)", 0x4C),
    (r"R(?P<n>\d+)=R(?P<n2>\d+)ORFDEPR(?P<x>\d+)BYR(?P<y>\d+)", 0x64),
    (r"R(?P<n>\d+)=R(?P<n2>\d+)ORFDEPR(?P<x>\d+)BYR(?P<y>\d+)\(SE\)", 0x6C),
    (r"R(?P<n>\d+)=FEXTR(?P<x>\d+)BYR(?P<y>\d+)\(SE\)", 0x48),
]
V10 = False
D8 = r"-?(?:0X[0-9A-F]+|\d+)"
SHIFT_IMM_RE = (r"(?:R(?P<n>\d+)=(?:R(?P<n2>\d+)OR)?(?P<op>LSHIFT|ASHIFT|ROT|BCLR|BSET|BTGL)|(?P<op2>BTST))"
                r"R(?P<x>\d+)BY(?P<d>%s)" % D8)
FIELD_IMM_RE = (r"R(?P<n>\d+)=(?:R(?P<n2>\d+)OR)?(?P<op>FDEP|FEXT)R(?P<x>\d+)BY(?P<b>%s):(?P<l>%s)(?P<se>\(SE\))?"
                % (D8, D8))
FIELD_IMM = {("FDEP", False, False): 0x44, ("FDEP", True, False): 0x64, ("FDEP", False, True): 0x4C,
             ("FDEP", True, True): 0x6C, ("FEXT", False, False): 0x40, ("FEXT", False, True): 0x48}
SHIFT_IMM = {"LSHIFT": 0x00, "ASHIFT": 0x04, "ROT": 0x08, "BCLR": 0xC4, "BSET": 0xC0, "BTGL": 0xC8, "BTST": 0xCC}
MOD2 = {"SSI": 0x70, "SUI": 0x50, "USI": 0x60, "UUI": 0x40, "SSF": 0x78, "SUF": 0x58, "USF": 0x68,
        "UUF": 0x48, "SSFR": 0x79, "SUFR": 0x59, "USFR": 0x69, "UUFR": 0x49}  # TR Table B-4: 01yx f00r
MOD1 = {"SI": 1, "UI": 0, "SF": 9, "UF": 8}  # TR Table B-5 (f, x bits of 0000 f00x)
MR = {"MR0F": 0, "MR1F": 1, "MR2F": 2, "MR0B": 4, "MR1B": 5, "MR2B": 6}
MF_FLOAT_ALU = [(r"F(?P<a>\d+)=F(?P<xa>\d+)\+F(?P<ya>\d+)", 0x18), (r"F(?P<a>\d+)=F(?P<xa>\d+)-F(?P<ya>\d+)", 0x19),
                (r"F(?P<a>\d+)=MAX\(F(?P<xa>\d+),F(?P<ya>\d+)\)", 0x1E), (r"F(?P<a>\d+)=MIN\(F(?P<xa>\d+),F(?P<ya>\d+)\)", 0x1F)]

TABLE_B1_B2 = [  # (opcode, TR syntax), Table B-1 then Table B-2, in TR order
    (0x01, "Rn = Rx + Ry"), (0x02, "Rn = Rx - Ry"), (0x05, "Rn = Rx + Ry + CI"),
    (0x06, "Rn = Rx - Ry + CI - 1"), (0x09, "Rn = (Rx + Ry)/2"), (0x0A, "COMP(Rx, Ry)"),
    (0x25, "Rn = Rx + CI"), (0x26, "Rn = Rx + CI - 1"), (0x29, "Rn = Rx + 1"), (0x2A, "Rn = Rx - 1"),
    (0x22, "Rn = -Rx"), (0x30, "Rn = ABS Rx"), (0x21, "Rn = PASS Rx"),
    (0x40, "Rn = Rx AND Ry"), (0x41, "Rn = Rx OR Ry"), (0x42, "Rn = Rx XOR Ry"), (0x43, "Rn = NOT Rx"),
    (0x61, "Rn = MIN(Rx, Ry)"), (0x62, "Rn = MAX(Rx, Ry)"), (0x63, "Rn = CLIP Rx BY Ry"),
    (0x81, "Fn = Fx + Fy"), (0x82, "Fn = Fx - Fy"), (0x91, "Fn = ABS (Fx + Fy)"), (0x92, "Fn = ABS (Fx - Fy)"),
    (0x89, "Fn = (Fx + Fy)/2"), (0x8A, "COMP(Fx, Fy)"), (0xA2, "Fn = -Fx"), (0xB0, "Fn = ABS Fx"),
    (0xA1, "Fn = PASS Fx"), (0xA5, "Fn = RND Fx"), (0xBD, "Fn = SCALB Fx BY Ry"), (0xAD, "Rn = MANT Fx"),
    (0xC1, "Rn = LOGB Fx"), (0xD9, "Rn = FIX Fx BY Ry"), (0xC9, "Rn = FIX Fx"), (0xDD, "Rn = TRUNC Fx BY Ry"),
    (0xCD, "Rn = TRUNC Fx"), (0xDA, "Fn = FLOAT Rx BY Ry"), (0xCA, "Fn = FLOAT Rx"), (0xC4, "Fn = RECIPS Fx"),
    (0xC5, "Fn = RSQRTS Fx"), (0xE0, "Fn = Fx COPYSIGN Fy"), (0xE1, "Fn = MIN(Fx, Fy)"),
    (0xE2, "Fn = MAX(Fx, Fy)"), (0xE3, "Fn = CLIP Fx BY Fy"),
]
_B12 = dict(TABLE_B1_B2)
if len(_B12) != len(TABLE_B1_B2):
    raise SystemExit("TABLE_B1_B2: duplicate opcode")


def alu_decode(c):
    """Single-function ALU compute field -> TR syntax with register numbers, or ValueError."""
    if c >> 22 & 1 or c >> 20 & 3:
        raise ValueError("not a single-function ALU compute (bit 22 / CU 21:20)")
    op, rn, rx, ry = c >> 12 & 0xFF, c >> 8 & 0xF, c >> 4 & 0xF, c & 0xF
    if op not in _B12:
        raise ValueError("ALU opcode 0x%02x not in TR Table B-1/B-2" % op)
    syn = _B12[op]
    for k, v in (("n", rn), ("y", ry)):
        if not re.search(r"[RF]%s\b" % k, syn) and v:
            raise ValueError("unused R%s field = %d for %s" % (k, v, syn))
    return re.sub(r"([RF])([nxy])\b", lambda m: "%s%d" % (m[1], {"n": rn, "x": rx, "y": ry}[m[2]]), syn)


class NotInTR(Exception):
    pass


class Uncovered(Exception):
    pass


def fm(pat, s):
    return re.fullmatch(pat, s)


def reg(m, k, default=0):
    v = m.groupdict().get(k)
    return int(v) if v is not None else default


def single_compute(c):
    """Single-function compute field (bit 22 = 0) per TR B-1/B-3/B-6, or MR transfer (B-60)."""
    for pat, op in ALU:
        m = fm(pat, c)
        if m:
            return (op << 12) | (reg(m, "n") << 8) | (reg(m, "x") << 4) | reg(m, "y")
    m = fm(r"F(?P<n>\d+)=F(?P<x>\d+)\*F(?P<y>\d+)", c)
    if m:
        return (1 << 20) | (0x30 << 12) | (reg(m, "n") << 8) | (reg(m, "x") << 4) | reg(m, "y")
    m = fm(r"(?P<d>R\d+|MRF|MRB)=(?:(?P<acc>MRF|MRB)(?P<sign>[+-]))?R(?P<x>\d+)\*R(?P<y>\d+)(?:\((?P<mod>\w+)\))?", c)
    if m:
        if not m.group("mod"):
            raise Uncovered("no mod2: TR Table B-3 syntax always shows mod2; no default stated")
        if m.group("mod") in ("SSIR", "SUIR", "USIR", "UUIR"):
            raise NotInTR("mod2 (%s): TR Table B-4 lists no integer-rounding options" % m.group("mod"))
        base = MOD2[m.group("mod")]  # 01yx f00r
        d, acc = m.group("d"), m.group("acc")
        if acc and acc != (d if d in ("MRF", "MRB") else acc):
            raise Uncovered("cross-accumulator form")
        top = 0x40 if not acc else (0x80 if m.group("sign") == "+" else 0xC0)
        low = 0
        if d == "MRF":
            low = 0x04
        elif d == "MRB":
            low = 0x06
        elif acc == "MRB":
            low = 0x02
        op = top | (base & 0x39) | low
        n = 0 if d in ("MRF", "MRB") else int(d[1:])
        return (1 << 20) | (op << 12) | (n << 8) | (reg(m, "x") << 4) | reg(m, "y")
    m = fm(r"R(?P<n>\d+)=(?P<k>SAT|RND)(?P<mr>MRF|MRB)\((?P<mod>\w+)\)", c)
    if m:
        f_x = MOD1[m.group("mod")]
        if m.group("k") == "SAT":
            op = f_x | (0x02 if m.group("mr") == "MRB" else 0)       # 0000 f0bx
        else:
            if m.group("mod") not in ("SF", "UF"):
                raise NotInTR("RND takes SF/UF only")
            op = 0x18 | (f_x & 1) | (0x02 if m.group("mr") == "MRB" else 0)  # 0001 10bx
        return (1 << 20) | (op << 12) | (reg(m, "n") << 8)
    m = fm(r"(?P<mr>MRF|MRB)=0", c)
    if m:
        return (1 << 20) | ((0x14 if m.group("mr") == "MRF" else 0x16) << 12)
    m = fm(r"R(?P<n>\d+)=(?P<mr>MR[012][FB])", c)
    if m:
        return (1 << 22) | (MR[m.group("mr")] << 12) | (reg(m, "n") << 8)
    m = fm(r"(?P<mr>MR[012][FB])=R(?P<n>\d+)", c)
    if m:
        return (1 << 22) | (1 << 16) | (MR[m.group("mr")] << 12) | (reg(m, "n") << 8)
    if V10 and re.fullmatch(r".*(?:FDEP|FEXT).*\(EX\)", c):
        raise NotInTR("(EX) is an EXP modifier only (TR Table B-6, p. B-64)")
    for pat, op in SHIFT + (SHIFT_V10 if V10 else []):
        m = fm(pat, c)
        if m:
            if V10 and m.groupdict().get("n2") is not None and m.group("n2") != m.group("n"):
                raise NotInTR("TR Table B-6 OR form is Rn = Rn OR ... (same Rn)")
            return (2 << 20) | (op << 12) | (reg(m, "n") << 8) | (reg(m, "x") << 4) | reg(m, "y")
    if V10 and (fm(SHIFT_IMM_RE, c) or fm(FIELD_IMM_RE, c)):
        raise NotInTR("immediate shifter operand outside Type 6: a COMPUTE field takes the y-input "
                      "from the Register File (TR p. B-63)")
    if re.search(r"\b(SIN|COS|EXP2|LOG2|SQR)\b", c):
        raise NotInTR("function-unit operation")
    raise Uncovered("compute form not in checker: " + c)


def compute(c):
    """Any compute field: single, dual add/sub (B-96/B-98) or multifunction (B-101..B-104)."""
    parts = c.split(",")
    # re-join parenthesised commas (MIN(a,b), COMP(a,b))
    joined, depth = [], 0
    for p in parts:
        if depth:
            joined[-1] += "," + p
        else:
            joined.append(p)
        depth += p.count("(") - p.count(")")
    parts = joined
    if len(parts) == 1:
        return single_compute(parts[0])
    m1 = fm(r"(?P<t>[RF])(?P<a>\d+)=(?P=t)(?P<x>\d+)\+(?P=t)(?P<y>\d+)", parts[0])
    m2 = fm(r"(?P<t>[RF])(?P<s>\d+)=(?P=t)(?P<x>\d+)-(?P=t)(?P<y>\d+)", parts[1]) if len(parts) == 2 else None
    if m1 and m2 and m1.group("x") == m2.group("x") and m1.group("y") == m2.group("y"):
        op = 0x07 if m1.group("t") == "R" else 0x0F
        return (op << 16) | (reg(m2, "s") << 12) | (reg(m1, "a") << 8) | (reg(m1, "x") << 4) | reg(m1, "y")
    mul = fm(r"(?P<t>[RF])(?P<m>\d+)=(?P=t)(?P<xm>\d+)\*(?P=t)(?P<ym>\d+)(?:\((?P<mod>\w+)\))?", parts[0])
    mrf = fm(r"MRF=MRF(?P<sign>[+-])R(?P<xm>\d+)\*R(?P<ym>\d+)\(SSF\)", parts[0])
    if not (mul or mrf):
        raise Uncovered("multifunction form not in checker")
    mm = mul or mrf
    xm, ym = reg(mm, "xm"), reg(mm, "ym")
    if not (0 <= xm <= 3 and 4 <= ym <= 7):
        raise NotInTR("multiplier operand outside R3-0 / R7-4 (TR Table B-9)")
    sel = lambda xa, ya: ((xm & 3) << 6) | ((ym & 3) << 4) | ((xa & 3) << 2) | (ya & 3)
    if len(parts) == 3:  # multiplier + dual add/sub (B-104)
        a = fm(r"(?P<t>[RF])(?P<a>\d+)=(?P=t)(?P<xa>\d+)\+(?P=t)(?P<ya>\d+)", parts[1])
        s = fm(r"(?P<t>[RF])(?P<s>\d+)=(?P=t)(?P<xa>\d+)-(?P=t)(?P<ya>\d+)", parts[2])
        if not (mul and a and s):
            raise Uncovered("3-part multifunction")
        if mul.group("t") == "R" and mul.group("mod") != "SSFR":
            raise NotInTR("fixed multifunction requires (SSFR)")
        top = 2 if mul.group("t") == "R" else 3
        return (1 << 22) | (top << 20) | (reg(s, "s") << 16) | (reg(mul, "m") << 12) | (reg(a, "a") << 8) | sel(reg(a, "xa"), reg(a, "ya"))
    alu = parts[1]
    if mul and mul.group("t") == "F":
        for pat, op in MF_FLOAT_ALU:
            a = fm(pat, alu)
            if a:
                return (1 << 22) | (op << 16) | (reg(mul, "m") << 12) | (reg(a, "a") << 8) | sel(reg(a, "xa"), reg(a, "ya"))
        raise Uncovered("float multifunction ALU op")
    a = fm(r"R(?P<a>\d+)=R(?P<xa>\d+)(?P<sign>[+-])R(?P<ya>\d+)", alu)
    if not a:
        raise Uncovered("fixed multifunction ALU op")
    if mul:
        if mul.group("mod") != "SSFR":
            raise NotInTR("Rm= fixed multifunction lists only (SSFR) (TR Table B-10)")
        op = 0x04 if a.group("sign") == "+" else 0x05
        m_field = reg(mul, "m")
    else:
        op = (0x08 if mrf.group("sign") == "+" else 0x10) | (0 if a.group("sign") == "+" else 1)
        m_field = 0
    return (1 << 22) | (op << 16) | (m_field << 12) | (reg(a, "a") << 8) | sel(reg(a, "xa"), reg(a, "ya"))


def label(labels, name):
    if name not in labels:
        raise Uncovered("unknown label " + name)
    return labels[name]


def ureg(name):
    if name in NOT_IN_TR_REGS:
        raise NotInTR("register %s not in TR Tables A-9/A-10" % name)
    if name not in UREG and re.fullmatch(r"[RFIMLB]\d+", name):
        raise NotInTR("no register %s (TR Table A-9: numbers 0-15)" % name)
    if name not in UREG:
        raise Uncovered("register " + name)
    return UREG[name]


def num(s):
    v = int(s, 0)
    return v


def dag(i, m=None):
    """DAG register numbers -> (G, I field, M field); TR: DAG1 = I/M0-7, DAG2 = I/M8-15."""
    g = 1 if i >= 8 else 0
    if m is not None and (m >= 8) != bool(g):
        raise NotInTR("I and M from different DAGs")
    return g, i & 7, (m & 7 if m is not None else 0)


SAME_DAG_RULE = False


def same_dag(u, g, page):
    """TR A-33/A-65: the ureg may not be from the same DAG as the I/M registers."""
    c = ureg(u)
    if SAME_DAG_RULE and 0x10 <= c < 0x50 and (c & 0xF) >> 3 == g:
        raise NotInTR("ureg %s from the same DAG as the index register (TR %s)" % (u, page))


def tr_alternative(text):
    """The Type 4 premodify word for a COND-less, compute-less `DM(<data6>, Ia)` text that
    build() encodes as Type 15 (the TR syntax admits both), else None."""
    t = text.upper().replace(" ", "").rstrip(";")
    m = fm(r"([RF]\d+)=(DM|PM)\((-?0X[0-9A-F]+|-?\d+),I(\d+)\)|(DM|PM)\((-?0X[0-9A-F]+|-?\d+),I(\d+)\)=([RF]\d+)", t)
    if not m or not -32 <= num(m.group(3) or m.group(6)) < 32:
        return None
    return build("IF TRUE " + text, 0, {})


def build(text, pm_addr, labels):
    t = text.upper().replace(" ", "").rstrip(";")
    cond = 31
    has_if = t.startswith("IF")
    m = re.fullmatch(r"IF(NOT)?(\w+?)(JUMP|CALL|RTS|RTI|R\d|F\d|DM|MR|COMP|BTST)(.*)", t)
    if t.startswith("IF"):
        m = re.fullmatch(r"IF(NOT[A-Z0-9_]+%s|[A-Z0-9_]+?)(?=JUMP|CALL|RTS|RTI|[RF]\d|DM\(|PM\(|MRF|MRB|COMP%s)(.*)"
                         % (("?", "|BTST") if V10 else ("", "")), t)
        if not m or m.group(1) not in COND:
            raise Uncovered("condition")
        cond, t = COND[m.group(1)], m.group(2)
    if V10:
        w6 = type6(t, cond)
        if w6 is not None:
            return w6
    # ---- Group IV / misc -------------------------------------------------------
    simple = {"NOP": 0, "IDLE": 0x0080 << 32, "IDLE16": 0x00A0 << 32, "RFRAME": 0x1900 << 32}
    if t in simple:
        return simple[t]
    if t == "EMUIDLE":
        raise NotInTR("EMUIDLE: no such Type 21-23 form in TR (bits 47:37 = 000 00000 11x undocumented)")
    stk = {"PUSHLOOP": 39, "POPLOOP": 38, "PUSHSTS": 37, "POPSTS": 36, "PUSHPCSTK": 35, "POPPCSTK": 34, "FLUSHCACHE": 33}
    if t in stk:
        return (0x17 << 40) | (1 << stk[t])  # Type 20: 000 10111 LPU LPO SPU SPO PPU PPO FC
    m = fm(r"BIT(SET|CLR|TGL|TST|XOR)(\w+?)(0X[0-9A-F]+)", t)
    if m:  # Type 18: 000 10100 BOP(39:37) bit 36 blank SREG(35:32) DATA (TR p. A-72)
        bop = {"SET": 0, "CLR": 1, "TGL": 2, "TST": 4, "XOR": 5}[m.group(1)]
        u = ureg(m.group(2))
        if u & 0xF0 != 0x70:
            raise NotInTR("not a system register")
        return (0x14 << 40) | (bop << 37) | ((u & 0xF) << 32) | num(m.group(3))
    m = fm(r"(MODIFY|BITREV)\(I(\d+),(-?0X[0-9A-F]+|-?\d+)\)", t)
    if m:  # Type 19: 000 10110 BR(39) G(38) I(34:32) DATA32
        g, i, _ = dag(int(m.group(2)))
        return (0x16 << 40) | ((m.group(1) == "BITREV") << 39) | (g << 38) | (i << 32) | (num(m.group(3)) & 0xFFFFFFFF)
    m = fm(r"MODIFY\(I(\d+),M(\d+)\)", t)
    if m:  # Type 7: 000 00100 G(38) COND(37:33) I(32:30) M(29:27) COMPUTE
        g, i, mm = dag(int(m.group(1)), int(m.group(2)))
        return (0x04 << 40) | (g << 38) | (cond << 33) | (i << 30) | (mm << 27)
    # ---- Group II: flow control -------------------------------------------------
    m = fm(r"(JUMP|CALL)\(PC,(-?0X[0-9A-F]+|-?\d+|[A-Z_]\w*)\)((?:\((?:DB|LA|CI)(?:,(?:DB|LA|CI))*\))*),(ELSE)?(.+)", t)
    if m:  # 6-bit PC-relative with compute: Type 9 (TR A-48..A-51) or Type 10 (TR A-52..A-54)
        mods = set(re.findall(r"DB|LA|CI", m.group(3)))
        v = m.group(2)
        rel = num(v) if v[0] in "-0123456789" else label(labels, v) - pm_addr  # D-023: own address
        if not -32 <= rel < 32:
            raise NotInTR("RELADDR outside 6-bit two's complement range (TR A-51/A-54)")
        els = m.group(4) is not None
        if els and cond == 31:
            raise NotInTR("ELSE without a condition (TR A-48)")
        x = fm(r"(?:(?P<c>.*),)?(?:(?P<r1>[RF]\d+)=DM\(I(?P<i1>\d+),M(?P<m1>\d+)\)|DM\(I(?P<i2>\d+),M(?P<m2>\d+)\)=(?P<r2>[RF]\d+))", m.group(5))
        if x:  # Type 10: 111 D(44) DMI(43:41) DMM(40:38) COND(37:33) RELADDR(32:27) DREG(26:23) COMPUTE
            if m.group(1) != "JUMP" or mods or not els:
                raise NotInTR("Type 10 is IF COND JUMP ..., ELSE only, without DB/LA/CI (TR A-52)")
            if x.group("r1"):
                r, i, mm, d = x.group("r1"), int(x.group("i1")), int(x.group("m1")), 0
            else:
                r, i, mm, d = x.group("r2"), int(x.group("i2")), int(x.group("m2")), 1
            if i >= 8 or mm >= 8:
                raise NotInTR("Type 10 data access uses DAG1")
            comp = compute(x.group("c")) if x.group("c") else 0
            return (0b111 << 45) | (d << 44) | (i << 41) | (mm << 38) | (cond << 33) | ((rel & 0x3F) << 27) | \
                (int(r[1:]) << 23) | comp
        # Type 9 PC-relative: 000 01001 B A COND RELADDR(32:27) J(26) E(25) CI(24) COMPUTE
        return (0x09 << 40) | ((m.group(1) == "CALL") << 39) | (("LA" in mods) << 38) | (cond << 33) | \
            ((rel & 0x3F) << 27) | (("DB" in mods) << 26) | (els << 25) | (("CI" in mods) << 24) | compute(m.group(5))
    m = fm(r"(C?JUMP|CALL)(?:\(PC,(-?0X[0-9A-F]+|-?\d+|[A-Z_]\w*)\)|(0X[0-9A-F]+|[A-Z_]\w*))((?:\((?:DB|LA|CI)(?:,(?:DB|LA|CI))*\))*)", t)
    if m and not t.startswith("JUMP(M"):
        mods = set(re.findall(r"DB|LA|CI", m.group(4)))
        rel = m.group(2) is not None
        if m.group(1) == "CJUMP":  # Type 24: 0x18 04 / 0x18 44 + 24-bit field
            if mods != {"DB"}:
                raise NotInTR("CJUMP is (DB) only")
            addr = None
        else:
            addr = None
        if rel and m.group(2)[0] not in "-0123456789":
            # (PC, lbl): RELADDR = lbl - address of the jump itself. TR A-47 "added to the
            # current PC value", read as the jump's own address per DOMAIN_V5 s.1 (D-023).
            field = label(labels, m.group(2)) - pm_addr
            if not -(1 << 23) <= field < (1 << 23):
                raise NotInTR("RELADDR outside signed 24-bit range")
            field &= 0xFFFFFF
        elif rel:
            field = num(m.group(2))
            if not -(1 << 23) <= field < (1 << 23):
                raise NotInTR("RELADDR outside signed 24-bit range")
            field &= 0xFFFFFF
        elif m.group(3).startswith("0X"):
            field = num(m.group(3))
        else:
            field = label(labels, m.group(3))  # absolute (linked) address of the label
        if m.group(1) == "CJUMP":
            top = (0x1844 if rel else 0x1804) << 32
            return top | field
        b = 1 if m.group(1) == "CALL" else 0
        w = ((0x07 if rel else 0x06) << 40) | (b << 39) | (("LA" in mods) << 38) | (cond << 33) | \
            (("DB" in mods) << 26) | (("CI" in mods) << 24)
        return w | field
    m = fm(r"(JUMP|CALL)\(M(\d+),I(\d+)\)((?:\((?:DB|LA|CI)\))*)(?:,(ELSE)?(.*))?", t)
    if m:  # Type 9 indirect: 000 01000 B A COND PMI(32:30) PMM(29:27) J(26) E(25) CI(24) COMPUTE
        mods = set(re.findall(r"DB|LA|CI", m.group(4)))
        mi, ii = int(m.group(2)), int(m.group(3))
        if mi < 8 or ii < 8:
            raise NotInTR("indirect jump uses DAG2 (PMI/PMM)")
        comp = compute(m.group(6)) if m.group(6) else 0
        if m.group(5) and cond == 31:
            raise NotInTR("ELSE without a condition (TR A-48)")
        return (0x08 << 40) | ((m.group(1) == "CALL") << 39) | (("LA" in mods) << 38) | (cond << 33) | \
            ((ii & 7) << 30) | ((mi & 7) << 27) | (("DB" in mods) << 26) | ((m.group(5) is not None) << 25) | \
            (("CI" in mods) << 24) | comp
    m = fm(r"(RTS|RTI)((?:\((?:DB|LR)(?:,(?:DB|LR))*\))*)(?:,(ELSE)?(.+))?", t)
    if m:  # Type 11: 000 0101x COND(37:33) J(26) E(25) LR(24) COMPUTE(22:0), TR A-55
        mods = set(re.findall(r"DB|LR", m.group(2)))
        if m.group(1) == "RTI" and "LR" in mods:
            raise NotInTR("LR is an RTS modifier only (TR A-55)")
        els = m.group(3) is not None
        if els and cond == 31:
            raise NotInTR("ELSE without a condition (TR A-55)")
        comp = 0
        if m.group(4) is not None:
            if re.search(r"(DM|PM)\(", m.group(4)):
                raise NotInTR("Type 11 has no data access (TR A-55)")
            comp = compute(m.group(4))
        return ((0x0A if m.group(1) == "RTS" else 0x0B) << 40) | (cond << 33) | (("DB" in mods) << 26) | \
            (els << 25) | (("LR" in mods) << 24) | comp
    m = fm(r"LCNTR=(?P<c>-?0X[0-9A-F]+|-?\d+|[A-Z]\w*),DO(?:\(PC,(?P<r>-?0X[0-9A-F]+|-?\d+|[A-Z_]\w*)\)"
           r"|(?P<a>0X[0-9A-F]+|\d+)|(?P<l>[A-Z_]\w*))UNTIL(?P<t>\w+)", t)
    if m:  # Type 12 (TR A-58/A-59): 000 01100 DATA16(39:24) RELADDR(23:0)
        #                         000 01101 UREG(39:32) blank(31:24) RELADDR(23:0)
        if m.group("t") != "LCE":
            raise NotInTR("Type 12 terminates only on LCE (TR A-58 syntax)")
        r = m.group("r")
        if r is not None and r[0] in "-0123456789":
            rel = num(r)                                  # (PC, n): n itself
        elif r is not None:
            rel = label(labels, r) - pm_addr              # (PC, lbl)
        elif m.group("a") is not None:
            rel = num(m.group("a")) - pm_addr             # TR A-59: absolute converted to relative
        else:
            rel = label(labels, m.group("l")) - pm_addr   # label = absolute end address, same rule
        if not -(1 << 23) <= rel < (1 << 23):
            raise NotInTR("RELADDR outside signed 24-bit range (TR A-58)")
        c = m.group("c")
        if c[0] in "-0123456789":
            if not 0 <= num(c) <= 0xFFFF:
                raise NotInTR("LCNTR immediate is a 16-bit value (TR A-58 DATA)")
            return (0x0C << 40) | (num(c) << 24) | (rel & 0xFFFFFF)
        return (0x0D << 40) | (ureg(c) << 32) | (rel & 0xFFFFFF)
    m = fm(r"DO(?:\(PC,(-?\d+)\)|([A-Z_]\w*))UNTIL(\w+)", t)
    if m:  # Type 13: 000 01110 TERM(37:33) RELADDR
        if m.group(3) not in COND:
            raise Uncovered("term")
        w = (0x0E << 40) | (COND[m.group(3)] << 33)
        return w | ((num(m.group(1)) if m.group(1) else label(labels, m.group(2)) - pm_addr) & 0xFFFFFF)
    # ---- Group III: immediate moves --------------------------------------------
    m = fm(r"(\w+)=(-?0X[0-9A-F]+|-?\d+(?:\.\d+)?)", t)
    if m and m.group(1) not in ("MRF", "MRB"):  # Type 17: 000 01111 UREG DATA32
        v = m.group(2)
        if "." in v:
            import struct
            data = struct.unpack(">I", struct.pack(">f", float(v)))[0]
        else:
            if not -(1 << 31) <= num(v) < (1 << 32):
                raise NotInTR("<data32> outside 32 bits (TR A-69)")
            data = num(v) & 0xFFFFFFFF
        return (0x0F << 40) | (ureg(m.group(1)) << 32) | data
    m = fm(r"(\w+)=(DM|PM)\((-?0X[0-9A-F]+|-?\d+),I(\d+)\)|(DM|PM)\((-?0X[0-9A-F]+|-?\d+),I(\d+)\)=(\w+)", t)
    if m and has_if and -32 <= num(m.group(3) or m.group(6)) < 32:
        m = None  # v0.9: a COND needs Type 4 premodify (Type 15 has no COND field)
    if m:  # Type 15: 101 G(44) I(43:41) D(40) UREG(39:32) DATA32
        if m.group(1):
            u, sp, data, i, d = m.group(1), m.group(2), m.group(3), int(m.group(4)), 0
        else:
            sp, data, i, u, d = m.group(5), m.group(6), int(m.group(7)), m.group(8), 1
        if has_if:
            raise NotInTR("Type 15 has no COND field and <data6> is -32..31 (TR A-35/A-65)")
        if not -(1 << 31) <= num(data) < (1 << 32):
            raise NotInTR("<data32> outside 32 bits (TR A-65)")
        g, ii, _ = dag(i)
        if g != (sp == "PM"):
            raise NotInTR("DM uses DAG1, PM uses DAG2")
        same_dag(u, g, "A-65")
        return (0b101 << 45) | (g << 44) | (ii << 41) | (d << 40) | (ureg(u) << 32) | (num(data) & 0xFFFFFFFF)
    m = fm(r"(\w+)=(DM|PM)\((0X[0-9A-F]+)\)|(DM|PM)\((0X[0-9A-F]+)\)=(\w+)", t)
    if m:  # Type 14: 000 100 G(41) D(40) UREG(39:32) ADDR32
        if m.group(1):
            u, sp, a, d = m.group(1), m.group(2), m.group(3), 0
        else:
            sp, a, u, d = m.group(4), m.group(5), m.group(6), 1
        if num(a) >= (1 << 32) or (sp == "PM" and num(a) >= (1 << 24)):
            raise NotInTR("address outside <addr32>/<addr24> (TR A-63)")
        return (0b100 << 42) | ((sp == "PM") << 41) | (d << 40) | (ureg(u) << 32) | num(a)
    m = fm(r"(DM|PM)\(I(\d+),M(\d+)\)=(-?0X[0-9A-F]+|-?\d+)", t)
    if m:  # Type 16: 100 1 I(43:41) M(40:38) G(37) DATA32
        g, i, mm = dag(int(m.group(2)), int(m.group(3)))
        return (0b1001 << 44) | (i << 41) | (mm << 38) | (g << 37) | (num(m.group(4)) & 0xFFFFFFFF)
    # ---- Group I: compute and move ----------------------------------------------
    m = fm(r"(?P<c>.*?),?(?P<a>(?:[RF]\d+=DM\(I\d+,M\d+\)|DM\(I\d+,M\d+\)=[RF]\d+)),(?P<b>(?:[RF]\d+=PM\(I\d+,M\d+\)|PM\(I\d+,M\d+\)=[RF]\d+))", t)
    if m:  # Type 1: 001 DMD(44) DMI(43:41) DMM(40:38) PMD(37) DMDREG(36:33) PMI(32:30) PMM(29:27) PMDREG(26:23) COMPUTE
        def xfer(x):
            mm2 = fm(r"([RF])(\d+)=(?:DM|PM)\(I(\d+),M(\d+)\)", x)
            if mm2:
                return 0, int(mm2.group(2)), int(mm2.group(3)), int(mm2.group(4))
            mm2 = fm(r"(?:DM|PM)\(I(\d+),M(\d+)\)=([RF])(\d+)", x)
            return 1, int(mm2.group(4)), int(mm2.group(1)), int(mm2.group(2))
        dd, dr, di, dmm = xfer(m.group("a"))
        pd, pr, pi, pmm = xfer(m.group("b"))
        if di >= 8 or dmm >= 8 or pi < 8 or pmm < 8:
            raise NotInTR("Type 1 DAG assignment")
        comp = compute(m.group("c")) if m.group("c") else 0
        return (0b001 << 45) | (dd << 44) | (di << 41) | (dmm << 38) | (pd << 37) | (dr << 33) | \
            ((pi & 7) << 30) | ((pmm & 7) << 27) | (pr << 23) | comp
    m = fm(r"(?:(?P<c>.*),)?(?:(?P<u1>\w+)=(?P<s1>DM|PM)\((?P<p1>[IM]\d+),(?P<q1>[IM]\d+)\)|(?P<s2>DM|PM)\((?P<p2>[IM]\d+),(?P<q2>[IM]\d+)\)=(?P<u2>\w+))", t)
    if m:  # Type 3: 010 U(44) I(43:41) M(40:38) COND(37:33) G(32) D(31) UREG(30:23) COMPUTE
        if m.group("u1"):
            u, sp, p, q, d = m.group("u1"), m.group("s1"), m.group("p1"), m.group("q1"), 0
        else:
            u, sp, p, q, d = m.group("u2"), m.group("s2"), m.group("p2"), m.group("q2"), 1
        post = p.startswith("I")
        i, mm = (int(p[1:]), int(q[1:])) if post else (int(q[1:]), int(p[1:]))
        g, ii, mf = dag(i, mm)
        if g != (sp == "PM"):
            raise NotInTR("DM uses DAG1, PM uses DAG2")
        same_dag(u, g, "A-33")
        comp = compute(m.group("c")) if m.group("c") else 0
        return (0b010 << 45) | (post << 44) | (ii << 41) | (mf << 38) | (cond << 33) | (g << 32) | (d << 31) | (ureg(u) << 23) | comp
    D6 = r"-?0X[0-9A-F]+|-?\d+"
    m = fm(r"(?:(?P<c>.*),)?(?:(?P<r1>\w+)=(?P<s1>DM|PM)\((?P<a1>I\d+,(?:%s)|(?:%s),I\d+)\)"
           r"|(?P<s2>DM|PM)\((?P<a2>I\d+,(?:%s)|(?:%s),I\d+)\)=(?P<r2>\w+))" % (D6, D6, D6, D6), t)
    if m:  # Type 4: 011 0 I(43:41) G(40) D(39) U(38) COND DATA6(32:27) DREG(26:23) COMPUTE
        #        (Ia, <data6>) = postmodify U = 1, (<data6>, Ia) = premodify U = 0 (TR A-35, Table A-5)
        if m.group("r1"):
            r, sp, a, d = m.group("r1"), m.group("s1"), m.group("a1"), 0
        else:
            r, sp, a, d = m.group("r2"), m.group("s2"), m.group("a2"), 1
        x, y = a.split(",")
        post = x.startswith("I")
        i, data = (int(x[1:]), num(y)) if post else (int(y[1:]), num(x))
        if not fm(r"[RF]\d+", r) or int(r[1:]) > 15:
            raise NotInTR("Type 4 transfers a dreg R0-R15 only (TR A-35)")
        if not -32 <= data < 32:
            raise NotInTR("<data6> outside -32..31 (TR A-36 6-bit twos complement)")
        g, ii, _ = dag(i)
        if g != (sp == "PM"):
            raise NotInTR("DM uses DAG1, PM uses DAG2")
        comp = compute(m.group("c")) if m.group("c") else 0
        return (0b0110 << 44) | (ii << 41) | (g << 40) | (d << 39) | (post << 38) | (cond << 33) | ((data & 0x3F) << 27) | (int(r[1:]) << 23) | comp
    m = fm(r"R(?P<n>\d+)=(?P<op>LSHIFT|ASHIFT|ROT|BCLR|BSET|BTGL)R(?P<x>\d+)BY(?P<d>-?\d+)|BTSTR(?P<x2>\d+)BY(?P<d2>-?\d+)", t)
    if m:  # Type 6 without data access: 000 00010 COND DATAEX(30:27) 0 SHIFTOP(21:16) DATA(15:8) RN(7:4) RX(3:0)
        if m.group("op"):
            op, n, x, d = SHIFT_IMM[m.group("op")], int(m.group("n")), int(m.group("x")), int(m.group("d"))
        else:
            op, n, x, d = SHIFT_IMM["BTST"], 0, int(m.group("x2")), int(m.group("d2"))
        # DATAEX (bits 30:27) is defined only for 12-bit <bit6>:<len6> operands (TR A-40);
        # MASK marks it don't-care here.
        return ("MASK", 0xF << 27, (0x02 << 40) | (cond << 33) | ((op >> 2) << 16) | ((d & 0xFF) << 8) | (n << 4) | x)
    m = fm(r"(\w+)=(\w+)", t)
    known = set(UREG) | NOT_IN_TR_REGS
    if m and m.group(1) in known and m.group(2) in known:
        src, dst = ureg(m.group(2)), ureg(m.group(1))
        # Type 5: 011 1 SRC(43:36) COND(35:31) DEST(30:23) COMPUTE
        return (0b0111 << 44) | (src << 36) | (cond << 31) | (dst << 23)
    # Type 2: 000 00001 COND(37:33) COMPUTE
    return (0x01 << 40) | (cond << 33) | compute(t)


def shiftimm(c):
    """Type 6 shiftimm text (spaceless) -> (OPCODE, DATAEX, DATA, RN, RX), or None (V10 reading)."""
    m = fm(SHIFT_IMM_RE, c)
    if m:
        op = m.group("op") or m.group("op2")
        if m.group("n2") is not None:
            if op not in ("LSHIFT", "ASHIFT"):
                raise NotInTR("TR Table B-6 has no Rn = Rn OR %s" % op)
            if m.group("n2") != m.group("n"):
                raise NotInTR("TR Table B-6 OR form is Rn = Rn OR ... (same Rn)")
        code = SHIFT_IMM[op] | (0x20 if m.group("n2") is not None else 0)
        try:
            d = num(m.group("d"))
        except ValueError:
            raise Uncovered("operand spelling " + m.group("d"))
        if not -128 <= d <= 127:
            raise NotInTR("<data8> outside -128..127 (8-bit two's complement, TR A-40 DATA)")
        n = 0 if op == "BTST" else int(m.group("n"))
        return code, 0xF if d < 0 else 0, d & 0xFF, n, int(m.group("x"))
    m = fm(FIELD_IMM_RE, c)
    if m:
        orf = m.group("n2") is not None
        key = (m.group("op"), orf, m.group("se") is not None)
        if key not in FIELD_IMM:
            raise NotInTR("TR Table B-6 has no Rn = Rn OR FEXT")
        if orf and m.group("n2") != m.group("n"):
            raise NotInTR("TR Table B-6 OR form is Rn = Rn OR ... (same Rn)")
        try:
            b, ln = num(m.group("b")), num(m.group("l"))
        except ValueError:
            raise Uncovered("operand spelling %s:%s" % (m.group("b"), m.group("l")))
        if not (0 <= b < 64 and 0 <= ln < 64):
            raise NotInTR("<bit6>/<len6> outside 0..63 (two 6-bit values, TR A-40 DATA)")
        imm = ln << 6 | b
        return FIELD_IMM[key], imm >> 8, imm & 0xFF, int(m.group("n")), int(m.group("x"))
    return None


def type6(t, cond):
    """Type 6 (TR A-39..A-41), with or without a DM|PM(Ia, Mb) dreg access; None if t is not."""
    m = fm(r"(?P<s>.+?)(?:,(?:(?P<r1>[RF]\d+)=(?P<sp1>DM|PM)\(I(?P<i1>\d+),M(?P<m1>\d+)\)"
           r"|(?P<sp2>DM|PM)\(I(?P<i2>\d+),M(?P<m2>\d+)\)=(?P<r2>[RF]\d+)))?", t)
    if not m:
        return None
    si = shiftimm(m.group("s"))
    if si is None:
        return None
    op, dx, data, n, x = si
    if n > 15 or x > 15:
        raise NotInTR("no register R%d (TR Table A-9: numbers 0-15)" % max(n, x))
    low = ((op >> 2) << 16) | (data << 8) | (n << 4) | x
    if m.group("sp1") is None and m.group("sp2") is None:
        return (0x02 << 40) | (cond << 33) | (dx << 27) | low
    if m.group("r1"):
        r, sp, i, mm, d = m.group("r1"), m.group("sp1"), int(m.group("i1")), int(m.group("m1")), 0
    else:
        r, sp, i, mm, d = m.group("r2"), m.group("sp2"), int(m.group("i2")), int(m.group("m2")), 1
    g, ii, mf = dag(i, mm)
    if g != (sp == "PM"):
        raise NotInTR("DM uses DAG1, PM uses DAG2")
    if int(r[1:]) > 15:
        raise NotInTR("no register %s" % r)
    return (0b1000 << 44) | (ii << 41) | (mf << 38) | (cond << 33) | (g << 32) | (d << 31) | (dx << 27) | \
        (int(r[1:]) << 23) | low


def source_labels(fixdir, rows, lk):
    """label -> linked PM address of the next instruction line (labels on their own line)."""
    import os
    out = {}
    for src in {r["source"] for r in rows}:
        pending, lab = [], {}
        lines = {int(r["line"]): lk[(r["source"], r["line"])]["pm_addr"] for r in rows if r["source"] == src}
        for n, raw in enumerate(open(os.path.join(fixdir, src), encoding="utf-8"), 1):
            t = raw.split("!", 1)[0].strip()
            if t.endswith(":"):
                pending.append(t[:-1].upper())
            elif n in lines:
                for p in pending:
                    lab[p] = int(lines[n], 16)
                pending = []
        out[src] = lab
    return out


def main(words, linked, relocs, fixdir, strict=False, v10=False):
    global SAME_DAG_RULE, V10
    SAME_DAG_RULE, V10 = strict, v10
    rel = {(r["source"], r["line"]) for r in csv.DictReader(open(relocs, encoding="utf-8"), delimiter="\t")}
    lk = {(r["source"], r["line"]): r for r in csv.DictReader(open(linked, encoding="utf-8"), delimiter="\t")}
    counts = {}
    rows = list(csv.DictReader(open(words, encoding="utf-8"), delimiter="\t"))
    labels = source_labels(fixdir, rows, lk)
    print("source\tline\ttext\tword\ttr_word\tverdict\tnote")
    for r in rows:
        key = (r["source"], r["line"])
        w = int(r["word"], 16)
        note = ""
        if key in rel:
            w = int(lk[key]["word"], 16)
            note = "relocated; compared with word linked at 0x9000"
        try:
            exp = build(r["text"], int(lk[key]["pm_addr"], 16), labels.get(r["source"], {}))
            mask = 0
            if isinstance(exp, tuple):
                _, mask, exp = exp
                note = (note + "; " if note else "") + "DATAEX bits 30:27 masked (g21k sets 0x%x)" % ((w >> 27) & 0xF)
            verdict = "agree" if (w & ~mask) == (exp & ~mask) else "DISAGREE"
            trw = "%012x" % (exp & (1 << 48) - 1)
        except NotInTR as e:
            verdict, trw, note = "not-in-tr", "-", str(e)
        except Uncovered as e:
            verdict, trw, note = "uncovered", "-", str(e)
        counts[verdict] = counts.get(verdict, 0) + 1
        print("\t".join([r["source"], r["line"], r["text"], "%012x" % w, trw, verdict, note]))
    sys.stderr.write(" ".join("%s=%d" % kv for kv in sorted(counts.items())) + "\n")


if __name__ == "__main__":
    if len(sys.argv) == 6 and sys.argv[5] == "--same-dag":
        main(*sys.argv[1:5], strict=True)
    elif len(sys.argv) == 6 and sys.argv[5] == "--v10":
        main(*sys.argv[1:5], strict=True, v10=True)
    else:
        main(*sys.argv[1:5])
