#!/usr/bin/env python3
"""SHARC Lab T3 round 5 (D-045): check the conclusions drawn from the observed table (OBS).

Reads integration/studio_kit/observed/t3r5-*.tsv (untrusted data: parsed as hex words only) and asserts each fact
that HARDWARE-VALIDATION.md states for round 5. Bits: TR Table E-5 pp. E-14/E-15 (IMASK/IRPTL), STKY and ASTAT as
DOMAIN_V13. Exit 0 if every fact holds, 1 otherwise.
"""
import sys

RSTI, IRQ2I, IRQ0I, EP1I, CB7I, FIXI, FLTOI, FLTUI, FLTII = 1, 6, 8, 17, 21, 24, 25, 26, 27
AOS, MOS, MVS, MUS, MIS, CB7S, LSEM = 2, 6, 7, 8, 9, 17, 26
AZ, AV, AN, AC, MN, MV, MU, MI = 0, 1, 2, 3, 6, 7, 8, 9
IRPTEN, NESTM = 12, 11


def bit(w, b):
    return (w >> b) & 1


def load(path):
    rows = {}
    for line in open(path, encoding="ascii"):
        if line.startswith("#") or not line.strip():
            continue
        f = line.rstrip("\n").split("\t")
        outs = [tuple(int(h, 16) for h in o.split("/")) for o in f[4].split(";")]
        if any(len(o) != 2 for o in outs):
            raise SystemExit("bad row: %s %s" % (f[0], f[1]))
        rows[(f[0].removesuffix(".dsp"), f[1])] = outs
    return rows


def main():
    rows = load(sys.argv[1])
    fails = []

    def check(name, ok):
        print(("ok   " if ok else "FAIL ") + name)
        if not ok:
            fails.append(name)

    def same(m, t):  # both halves equal, per output
        return all(a == b for a, b in rows[(m, t)])

    def w(m, t, k):
        return rows[(m, t)][k][0]

    for m, ts in (("t5_irq", ("base", "base2")), ("t5_post", ("post", "post2"))):
        for t in ts:
            check("%s %s: halves equal" % (m, t), same(m, t))
            mode1, imask, irptl, imaskp, stky, echo = (w(m, t, k) for k in range(6))
            check("%s %s: MODE1 = 0x14FC (IRPTEN 1, NESTM 0)" % (m, t),
                  mode1 == 0x14FC and bit(mode1, IRPTEN) and not bit(mode1, NESTM))
            check("%s %s: IMASK = 0x00020003 (only bits 0, RSTI, EP1I unmasked)" % (m, t), imask == 0x00020003)
            check("%s %s: CB7I, FIXI, FLTOI, FLTUI, FLTII masked" % (m, t),
                  not any(bit(imask, b) for b in (CB7I, FIXI, FLTOI, FLTUI, FLTII)))
            check("%s %s: IMASKP = 0" % (m, t), imaskp == 0)
            check("%s %s: EP1I not latched while the chain runs" % (m, t), not bit(irptl, EP1I))
            check("%s %s: echo" % (m, t), echo == {"base": 1, "base2": 2, "post": 3, "post2": 4}[t])
    # baseline: no float overflow yet, FIXI/AOS already set (source not attributed)
    b_irptl, b_stky = w("t5_irq", "base", 2), w("t5_irq", "base", 4)
    check("baseline IRPTL = 0x01000140 (IRQ2I, IRQ0I, FIXI)", b_irptl == (1 << IRQ2I | 1 << IRQ0I | 1 << FIXI))
    check("baseline STKY = 0x04000004 (LSEM, AOS; MVS, CB7S clear)", b_stky == (1 << LSEM | 1 << AOS))
    # after the overflows: FLTOI latched while masked, MVS set
    p_irptl, p_stky = w("t5_post", "post", 2), w("t5_post", "post", 4)
    check("post IRPTL = baseline + FLTOI", p_irptl == b_irptl | 1 << FLTOI)
    check("post STKY = baseline + MVS", p_stky == b_stky | 1 << MVS)
    # t5_mvw: outputs s_in, i_in, a_wr, s_out, i_out, f9, f10
    for t in ("small_neg", "pos", "neg", "neg_swap", "pos_negneg"):
        check("t5_mvw %s: halves equal" % t, same("t5_mvw", t))
    g = rows[("t5_mvw", "small_neg")]
    check("t5_mvw gate: s_out MVS clear, IRPTL FLTOI clear", not bit(g[3][0], MVS) and not bit(g[4][0], FLTOI))
    p = rows[("t5_mvw", "pos")]
    check("t5_mvw pos: MVS set by the written product (MOS, MUS, MIS clear)",
          bit(p[3][0], MVS) and not any(bit(p[3][0], b) for b in (MOS, MUS, MIS)) and p[3][0] == g[3][0] | 1 << MVS)
    check("t5_mvw pos: FLTOI latched", bit(p[4][0], FLTOI))
    sign = {"pos": 0, "neg": 1, "neg_swap": 1, "pos_negneg": 0}
    for t, s in sign.items():
        r = rows[("t5_mvw", t)]
        a = r[2][0]
        check("t5_mvw %s: mn = %d, mv = 1, mu = mi = 0" % (t, s),
              bit(a, MN) == s and bit(a, MV) and not bit(a, MU) and not bit(a, MI))
        check("t5_mvw %s: F9 = %sInf, F10 = 2.0" % (t, "-" if s else "+"),
              r[5][0] == (0xFF800000 if s else 0x7F800000) and r[6][0] == 0x40000000)
    a = w("t5_mvw", "small_neg", 2)
    check("t5_mvw small_neg: mn = 1, mv = 0, F9 = -6.0", bit(a, MN) and not bit(a, MV) and w("t5_mvw", "small_neg", 5) == 0xC0C00000)
    # t5_mvx (single function): outputs a_wr, s_out, f9. Multiplier flags in both halves; ALU flags and CACC stale.
    for t, s, v in (("small_neg", 1, 0xC0C00000), ("pos", 0, 0x7F800000), ("neg", 1, 0xFF800000)):
        r = rows[("t5_mvx", t)]
        ov = t != "small_neg"
        for h in (0, 1):
            a = r[0][h]
            check("t5_mvx %s half %d: mn = %d, mv = %d, mu = mi = 0" % (t, h, s, ov),
                  bit(a, MN) == s and bit(a, MV) == ov and not bit(a, MU) and not bit(a, MI))
        mask = 0x3C0  # MN, MV, MU, MI
        check("t5_mvx %s: halves differ only outside the multiplier flags" % t, (r[0][0] ^ r[0][1]) & mask == 0)
        check("t5_mvx %s: F9" % t, r[2] == (v, v))
    print("%d facts failed" % len(fails) if fails else "all facts hold")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
