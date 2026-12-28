#!/usr/bin/env python3
"""Generate fixtures/f16_v10.asm, the contract v0.10 (D-030, shifter) g21k corpus.

SHARC Lab original code (2026-12-28). Deterministic: no randomness, no inputs.
usage: gen_v10_corpus.py OUT.asm

Sections (one instruction per line, `! section` headers; tests/check_v10.py reads them):
  in contract (DOMAIN_V10 s.1; words the v0.10 decoder accepts):
    R      every Table B-6 in-scope op in register form (Type 2 compute, CU = 10),
           16 rows per op, so R0-R15 appear in every used field
    D8     the 9 <data8> ops in Type 6 with R0-R15 in every used field, plus every
           data8 value -128..127 for LSHIFT and for BCLR and hex spellings
    FLD    the 6 field ops in Type 6 with R0-R15 and <bit6>:<len6> pairs including
           len6 = 1, len6 = 32, bit6 + len6 = 32, bit6 = 31 (every pair for every op)
    RANGE  immediates the TR encodes but DOMAIN_V10 s.3 puts outside the operand domain
           (execute-level unsupported_number): counts +-32..+-128, positions 32..127 and
           negative, fields 0:0, 63:63, 32:32, 31:2 ...
    COND   IF c, c in the v0.3 set (EQ NE LT GE LE GT TRUE), for every op in both forms
    COP    every op in register form as the compute of RTS, JUMP (PC, n) and CALL (PC, n),
           with and without ELSE and (DB)
  neighbours (assemble cleanly, decoder `unsupported`):
    X-EXP  EXP, EXP (EX), LEFTZ, LEFTO, FPACK, FUNPACK (excluded Table B-6 rows)
    X-T6DM Type 6 with a DM or PM access (47:45 = 100)
    X-SVSZ the SV / SZ / NOT SV / NOT SZ conditions on shifter ops
    X-T3   a register-form shifter compute with a DM move (Type 3 COMPUTE != 0)
"""
import sys

COND3 = ("EQ", "NE", "LT", "GE", "LE", "GT", "TRUE")
D8_OPS = ("LSHIFT", "OR LSHIFT", "ASHIFT", "OR ASHIFT", "ROT", "BCLR", "BSET", "BTGL", "BTST")
FLD_OPS = ("FDEP", "OR FDEP", "FDEP (SE)", "OR FDEP (SE)", "FEXT", "FEXT (SE)")
PAIRS = ((0, 1), (0, 32), (31, 1), (1, 31), (16, 16), (24, 8), (8, 8), (4, 12), (0, 8), (13, 14), (30, 2),
         (5, 27), (0, 31), (1, 1))
D8_EDGE = (0, 1, -1, 2, 7, -8, 16, -16, 30, 31, -31, -30, 3, -3, 24, -24)


def op_text(op, n, x, y):
    """One shifter operation in TR Table B-6 spelling; y is 'Rk', a data8 or 'b:l'."""
    se = op.endswith(" (SE)")
    base = op[:-5] if se else op
    orf = base.startswith("OR ")
    mn = base[3:] if orf else base
    if mn == "BTST":
        return "BTST R%d BY %s" % (x, y)
    return "R%d = %s%s R%d BY %s%s" % (n, "R%d OR " % n if orf else "", mn, x, y, " (SE)" if se else "")


ALL_OPS = D8_OPS + FLD_OPS


def lines():
    out = []

    def sec(name):
        out.append("! section %s" % name)

    sec("R")
    for op in ALL_OPS:
        for k in range(16):
            out.append(op_text(op, k, (k + 5) % 16, "R%d" % ((k + 11) % 16)) + ";")
    sec("D8")
    for j, op in enumerate(D8_OPS):
        for k in range(16):
            out.append(op_text(op, k, (k + 7 + j) % 16, "%d" % D8_EDGE[k]) + ";")
    for d in range(-128, 128):
        k = (d + 128) % 16
        out.append(op_text("LSHIFT", k, (k + 3) % 16, "%d" % d) + ";")
        out.append(op_text("BCLR", (k + 9) % 16, (k + 1) % 16, "%d" % d) + ";")
    out += ["R1 = LSHIFT R2 BY 0x1F;", "R1 = ASHIFT R2 BY -0x1F;", "R3 = BSET R4 BY 0x7F;",
            "R3 = ROT R4 BY -0x80;", "BTST R5 BY 0x0;"]
    sec("FLD")
    for j, op in enumerate(FLD_OPS):
        for k in range(16):
            b, ln = PAIRS[(k + j) % len(PAIRS)]
            out.append(op_text(op, k, (k + 9 + j) % 16, "%d:%d" % (b, ln)) + ";")
        for i, (b, ln) in enumerate(PAIRS):
            out.append(op_text(op, (i + j) % 16, (i + 2 * j + 1) % 16, "%d:%d" % (b, ln)) + ";")
    out += ["R1 = FDEP R2 BY 0x8:0x8;", "R1 = FEXT R2 BY 0x1F:0x1;"]
    sec("RANGE")
    for j, op in enumerate(("LSHIFT", "OR LSHIFT", "ASHIFT", "OR ASHIFT", "ROT")):
        for i, d in enumerate((32, -32, 33, -33, 40, -40, 64, -64, 127, -128)):
            out.append(op_text(op, (i + j) % 16, (i + 3) % 16, "%d" % d) + ";")
    for j, op in enumerate(("BCLR", "BSET", "BTGL", "BTST")):
        for i, d in enumerate((32, 33, 64, 100, 127, -1, -32, -128)):
            out.append(op_text(op, (i + j + 1) % 16, (i + 5) % 16, "%d" % d) + ";")
    for j, op in enumerate(FLD_OPS):
        for i, (b, ln) in enumerate(((0, 0), (63, 63), (32, 32), (31, 2), (0, 33), (32, 1), (1, 0), (0, 63),
                                     (63, 0), (17, 16))):
            out.append(op_text(op, (i + j) % 16, (i + 7) % 16, "%d:%d" % (b, ln)) + ";")
    sec("COND")
    for c, cond in enumerate(COND3):
        for j, op in enumerate(ALL_OPS):
            n, x, y = (c + j) % 16, (c + 2 * j + 1) % 16, (c + 3 * j + 2) % 16
            out.append("IF %s %s;" % (cond, op_text(op, n, x, "R%d" % y)))
            imm = "%d:%d" % PAIRS[(c + j) % len(PAIRS)] if op in FLD_OPS else "%d" % D8_EDGE[(c + j) % 16]
            out.append("IF %s %s;" % (cond, op_text(op, (n + 4) % 16, (x + 4) % 16, imm)))
    sec("COP")
    for j, op in enumerate(ALL_OPS):
        c = lambda i: COND3[(i + j) % 6]  # noqa: E731 (EQ..GT: ELSE needs a condition)
        comp = lambda i: op_text(op, (i + j) % 16, (2 * i + j + 3) % 16, "R%d" % ((3 * i + j + 5) % 16))  # noqa
        out += ["RTS, %s;" % comp(0),
                "IF %s RTS, %s;" % (c(1), comp(1)),
                "IF %s RTS (DB), ELSE %s;" % (c(2), comp(2)),
                "JUMP (PC, %d), %s;" % ((j % 63) - 31, comp(3)),
                "IF %s JUMP (PC, %d) (DB), %s;" % (c(4), 5 + j, comp(4)),
                "IF %s JUMP (PC, %d), ELSE %s;" % (c(5), -3 - j, comp(5)),
                "CALL (PC, %d), %s;" % (31 - j, comp(6)),
                "IF %s CALL (PC, %d) (DB), ELSE %s;" % (c(7), -32 + j, comp(7))]
    sec("X-EXP")
    for k in range(4):
        n, x = (5 * k + 1) % 16, (3 * k + 2) % 16
        out += ["R%d = EXP R%d;" % (n, x), "R%d = EXP R%d (EX);" % (x, n), "R%d = LEFTZ R%d;" % (n, x),
                "R%d = LEFTO R%d;" % (x, n), "R%d = FPACK F%d;" % (n, x), "F%d = FUNPACK R%d;" % (x, n)]
    out += ["IF EQ R1 = EXP R2;", "IF NE R3 = LEFTZ R4;", "IF LT RTS, R5 = LEFTO R6;",
            "JUMP (PC, 3), R7 = FPACK F8;", "IF GE JUMP (PC, -2), ELSE F9 = FUNPACK R10;"]
    sec("X-T6DM")
    out += ["R1 = LSHIFT R2 BY 3, DM(I0, M0) = R4;", "R1 = ASHIFT R2 BY -3, R4 = DM(I1, M2);",
            "R5 = R5 OR LSHIFT R6 BY 16, DM(I7, M7) = R8;", "R9 = ROT R10 BY 8, R11 = PM(I8, M8);",
            "R12 = BSET R13 BY 31, PM(I15, M12) = R14;", "BTST R15 BY 0, DM(I3, M4) = R0;",
            "R1 = FDEP R2 BY 8:8 (SE), DM(I0, M0) = R4;", "R3 = FEXT R4 BY 24:8, R5 = DM(I6, M5);",
            "R6 = R6 OR FDEP R7 BY 4:12, PM(I9, M10) = R8;", "IF EQ R1 = LSHIFT R2 BY -1, DM(I4, M4) = R0;",
            "IF GT R2 = LSHIFT R6 BY 30, DM(I4, M4) = R0;", "IF NE R1 = BCLR R2 BY 3, R4 = DM(I1, M2);"]
    sec("X-SVSZ")
    for c in ("SV", "NOT SV", "SZ", "NOT SZ"):
        out += ["IF %s R1 = LSHIFT R2 BY R3;" % c, "IF %s R4 = ASHIFT R5 BY -3;" % c,
                "IF %s R6 = FEXT R7 BY 8:4;" % c, "IF %s BTST R8 BY 31;" % c,
                "IF %s RTS, R9 = ROT R10 BY R11;" % c, "IF %s JUMP (PC, 4), ELSE R12 = BSET R13 BY R14;" % c]
    out.append("IF NOT SZ R3 = FEXT R1 BY 8:4;")                        # TR A-39 example
    sec("X-T3")
    out += ["R1 = LSHIFT R2 BY R3, DM(I0, M0) = R4;", "R1 = BTGL R2 BY R3, DM(I0, M0) = R4;",
            "R5 = FEXT R6 BY R7 (SE), R8 = DM(I1, M2);", "IF EQ R1 = ASHIFT R2 BY R3, DM(I0, M0) = R4;"]
    return out


def main(path):
    body = lines()
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("! SHARC Lab original synthetic fixture f16_v10: contract v0.10 shifter forms (D-030).\n"
                "! Original lab work (2026-12-28), generated by build/gen_v10_corpus.py; do not edit.\n"
                "! Linked at PM 0x9000 with fixtures/lab9000.ach. Assembled only, never executed.\n"
                ".SEGMENT/PM seg_pmco;\n")
        for t in body:
            f.write(t + "\n")
        f.write(".ENDSEG;\n")
    print("%s: %d instructions" % (path, sum(not t.startswith("!") for t in body)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: gen_v10_corpus.py OUT.asm")
    main(sys.argv[1])
