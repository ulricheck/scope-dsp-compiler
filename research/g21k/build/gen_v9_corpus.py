#!/usr/bin/env python3
"""Generate fixtures/f16_v9.asm, the contract v0.9 (D-029) g21k corpus.

SHARC Lab original code (2026-12-27). Deterministic: no randomness, no inputs.
usage: gen_v9_corpus.py OUT.asm

Sections (one instruction per line, `! ` comment headers; tests/check_v9.py reads them):
  in contract (DOMAIN_V9 s.1, G = 0, COMPUTE = 0, COND = TRUE, R0-R15):
    T3     Rn = DM(Ia, Mb) / DM(Ia, Mb) = Rn / Rn = DM(Mb, Ia) / DM(Mb, Ia) = Rn,
           R0-R15 in every form and the full 8 x 8 I x M grid in every form
    T4post Rn = DM(Ia, d) / DM(Ia, d) = Rn for every d in -32..31, plus hex spellings
    T4pre  IF TRUE Rn = DM(d, Ia) / IF TRUE DM(d, Ia) = Rn for every d in -32..31
           (the only spelling for which a21000 emits Type 4 U = 0 with COND = TRUE)
    T15    Rn = DM(n, Ia) / DM(n, Ia) = Rn, n inside and outside 6 bits
    T17    Ia/Ma/La/Ba = <data32>, every DAG1 register, edge values
    T14    Ia/Ma/La/Ba = DM(<addr32>) and DM(<addr32>) = Ia/Ma/La/Ba, every DAG1 register
  neighbours (assemble cleanly, outside v0.9: decoder `unsupported`):
    DAG2/PM, conditional moves, MODIFY (Types 7/19), compute plus move, other ureg classes
"""
import sys

CONDS = ("EQ", "NE", "LT", "GE", "LE", "GT")


def lines():
    out = []

    def sec(name):
        out.append("! section %s" % name)

    sec("T3")
    for k in range(16):                                   # R0-R15 in every form
        i, m = k % 8, (k + 3) % 8
        out += ["R%d = DM(I%d, M%d);" % (k, i, m), "DM(I%d, M%d) = R%d;" % (i, m, k),
                "R%d = DM(M%d, I%d);" % (k, m, i), "DM(M%d, I%d) = R%d;" % (m, i, k)]
    for i in range(8):                                    # full I x M grid in every form
        for m in range(8):
            r = (i * 8 + m) % 16
            out += ["R%d = DM(I%d, M%d);" % (r, i, m), "DM(I%d, M%d) = R%d;" % (i, m, (r + 1) % 16),
                    "R%d = DM(M%d, I%d);" % ((r + 2) % 16, m, i), "DM(M%d, I%d) = R%d;" % (m, i, (r + 3) % 16)]
    sec("T4post")
    for d in range(-32, 32):
        k = (d + 32) % 16
        i = (d + 32) % 8
        out += ["R%d = DM(I%d, %d);" % (k, i, d), "DM(I%d, %d) = R%d;" % ((i + 3) % 8, d, (k + 5) % 16)]
    out += ["R3 = DM(I2, 0x1F);", "R3 = DM(I2, -0x20);", "DM(I6, 0x0) = R9;", "F4 = DM(I5, 2);"]
    sec("T4pre")
    for d in range(-32, 32):
        k = (d + 32) % 16
        i = (d + 35) % 8
        out += ["IF TRUE R%d = DM(%d, I%d);" % (k, d, i), "IF TRUE DM(%d, I%d) = R%d;" % (d, (i + 5) % 8, (k + 7) % 16)]
    sec("T15")
    for n in ("-32", "-1", "0", "1", "2", "31", "0x1F"):           # inside 6 bits
        out += ["R4 = DM(%s, I5);" % n, "DM(%s, I3) = R11;" % n]
    for n in ("32", "-33", "63", "64", "0xC100", "0x7FFFFFFF", "0x80000000", "0xFFFFFFFF", "-0x80000000"):
        out += ["R4 = DM(%s, I5);" % n, "DM(%s, I3) = R11;" % n]  # outside 6 bits
    for k in range(16):
        out.append("R%d = DM(0xC100, I%d);" % (k, k % 8))
    sec("T17")
    vals = ("0", "1", "0xC220", "0xFFFFFFFF", "-1", "0x80000000", "0x7FFFFFFF", "-0x80000000", "4")
    for c in "IMLB":
        for k in range(8):
            out.append("%s%d = %s;" % (c, k, vals[(k + "IMLB".index(c)) % len(vals)]))
    for v in vals:
        out.append("M3 = %s;" % v)
    sec("T14")
    addrs = ("0xC210", "0x0", "0xFFFFFFFF", "0xC3FF", "0x80000000", "0x12345678", "0xC000", "0x1")
    for c in "IMLB":
        for k in range(8):
            a = addrs[(k + 2 * "IMLB".index(c)) % len(addrs)]
            out += ["%s%d = DM(%s);" % (c, k, a), "DM(%s) = %s%d;" % (a, c, k)]
    sec("neighbour-DAG2-PM")
    out += ["R4 = PM(I13, M10);", "PM(I8, M15) = R0;", "R1 = PM(M9, I12);", "PM(M8, I15) = R2;",
            "R4 = PM(I13, 2);", "PM(I9, -32) = R5;", "IF TRUE R6 = PM(-4, I10);", "R7 = PM(7, I12);",
            "PM(0xC100, I14) = R8;", "I8 = 0x10;", "M15 = -1;", "L9 = 4;", "B12 = 0xC000;",
            "I8 = DM(0xC210);", "DM(0xC210) = M9;", "I12 = PM(0x9000);", "PM(0x9001) = B8;",
            "I9 = DM(I0, M0);", "DM(I1, M2) = B15;", "R4 = DM(I5, M2), R5 = PM(I12, M12);"]
    sec("neighbour-cond")
    for c in CONDS:
        out += ["IF %s R4 = DM(I5, M2);" % c, "IF %s DM(M1, I0) = R0;" % c,
                "IF %s R4 = DM(I5, 2);" % c, "IF %s DM(-1, I5) = R4;" % c]
    sec("neighbour-modify")
    out += ["MODIFY(I1, M2);", "MODIFY(I7, M0);", "MODIFY(I1, 5);", "MODIFY(I1, -32);",
            "MODIFY(I7, 0xFFFFFFFF);", "MODIFY(I9, M12);", "MODIFY(I15, 3);"]
    sec("neighbour-compute")
    out += ["R1 = R2 + R3, R4 = DM(I5, M2);", "R1 = R2 + R3, R4 = DM(M2, I5);",
            "R1 = R2 + R3, DM(I0, M0) = R4;", "F1 = F2 * F3, R4 = DM(I5, 2);",
            "R1 = R2 + R3, R4 = DM(2, I5);", "F8 = F8 + F3, DM(-1, I5) = R4;",
            "IF EQ R1 = R2 + R3, DM(-1, I5) = R4;", "IF NE F1 = F2 * F3, R4 = DM(I5, M2);"]
    sec("neighbour-ureg")
    out += ["ASTAT = DM(I0, M0);", "MODE1 = DM(I0, M0);", "DM(I3, M1) = USTAT1;", "LCNTR = DM(M2, I1);",
            "ASTAT = DM(0xC100, I4);", "STKY = DM(0xC100);", "DM(0xC100) = MODE1;", "USTAT1 = 0x5;"]
    return out


def main(path):
    body = lines()
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("! SHARC Lab original synthetic fixture f16_v9: contract v0.9 forms (D-029).\n"
                "! Original lab work (2026-12-27), generated by build/gen_v9_corpus.py; do not edit.\n"
                "! Linked at PM 0x9000 with fixtures/lab9000.ach. Assembled only, never executed.\n"
                ".SEGMENT/PM seg_pmco;\n")
        for t in body:
            f.write(t + "\n")
        f.write(".ENDSEG;\n")
    print("%s: %d instructions" % (path, sum(not t.startswith("!") for t in body)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: gen_v9_corpus.py OUT.asm")
    main(sys.argv[1])
