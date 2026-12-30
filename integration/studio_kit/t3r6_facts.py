#!/usr/bin/env python3
"""SHARC Lab T3 round 6 (D-049, D-051): check the conclusions drawn from the observed table (OBS).

Reads integration/studio_kit/observed/t3r6-*.tsv (untrusted data: parsed as hex words only) and asserts each fact
that HARDWARE-VALIDATION.md "T3 round 6" states. ASTAT bits: AZ 0, AN 2, AC 3, MN 6, MV 7, MU 8, MI 9, SV 11,
SZ 12, SS 13; CACC 24-31; STKY MUS 8. The SSFR reference is computed here from the inputs alone (DOMAIN_V2 steps
1-2, round to nearest at bit 32 with ties to even). Exit 0 if every fact holds, 1 otherwise.
"""
import sys

MN, MV, MU, MI, SV, SZ, SS = 6, 7, 8, 9, 11, 12, 13
MUS = 8
INHERITED = 0x0D00000D  # AZ, AN, AC and CACC bits 24, 26, 27: carried from code before the module
BTST_COUNTS = (None, 0, 1, 15, 30, 31, 32, 63, 127)  # t6_btst outputs: BY R1, then BY n


def bit(w, b):
    return (w >> b) & 1


def s32(v):
    return v - (1 << 32) if v >> 31 else v


def load(path):
    rows = {}
    for line in open(path, encoding="ascii"):
        if line.startswith("#") or not line.strip():
            continue
        f = line.rstrip("\n").split("\t")
        outs = [tuple(int(h, 16) for h in o.split("/")) for o in f[4].split(";")]
        if any(len(o) != 2 for o in outs):
            raise SystemExit("bad row: %s %s" % (f[0], f[1]))
        ins = [int(h, 16) for h in f[3].split(",")]
        rows[(f[0].removesuffix(".dsp"), f[1])] = (ins, outs, f[5])
    return rows


def ssfr(x, y):
    """(region, R) for Rn = Rx * Ry (SSFR): region a, b, c, bc or in; R with ties to even."""
    m = 2 * s32(x) * s32(y)
    t, f = m >> 32, m & 0xFFFFFFFF
    if s32(x) == s32(y) == -(1 << 31):
        return "a", None
    reg = ("b" if f == 1 << 31 else "") + ("c" if t in (0, -1) and f else "")
    r = t + (1 if f > 1 << 31 or (f == 1 << 31 and t & 1) else 0)
    return reg or "in", r & 0xFFFFFFFF


def main():
    rows = load(sys.argv[1])
    fails = []

    def check(name, ok):
        print(("ok   " if ok else "FAIL ") + name)
        if not ok:
            fails.append(name)

    gate = [v for k, v in rows.items() if k[0] == "gate_hyst"]
    check("gate_hyst: 25 judged rows, all equal on the card", len(gate) == 25 and all(j == "1" for _, _, j in gate))
    judged = [v for v in rows.values() if v[2] in ("0", "1")]
    check("35 judged rows in total, all equal", len(judged) == 35 and all(j == "1" for _, _, j in judged))

    halves = [(k, o) for k, (_, outs, _) in rows.items() for o in outs if o[0] != o[1]]
    check("every half difference is confined to the inherited ASTAT bits 0x0D00000D",
          all((a ^ b) & ~INHERITED == 0 for _, (a, b) in halves))
    check("23 rows have differing halves, all in t6_btst / t6_ssfr ASTAT outputs",
          len({k for k, _ in halves}) == 23 and all(k[0] in ("t6_btst", "t6_ssfr") for k, _ in halves))

    sr = {k[1]: v for k, v in rows.items() if k[0] == "t6_ssfr"}
    sv = {k[1]: v for k, v in rows.items() if k[0] == "t6_ssfrv"}
    check("t6_ssfr and t6_ssfrv ran the same 22 rows", len(sr) == 22 and set(sr) == set(sv))
    regions = {t: ssfr(*ins[:2]) for t, (ins, _, _) in sr.items()}
    for t, (ins, outs, _) in sr.items():
        reg, r = regions[t]
        if reg == "a":
            continue
        astat, s_in, s_out, got = outs[1][0], outs[0][0], outs[2][0], outs[3][0]
        if got != r or sv[t][1][0][0] != r:
            check(f"SSFR {t} ({reg}): R = ties-to-even rule", False)
    check("SSFR: R equals the ties-to-even rule in every non-(a) row of both modules",
          not any(f.startswith("SSFR ") for f in fails))
    c_rows = [t for t, (reg, _) in regions.items() if "c" in reg]
    check("region (c): 9 rows (7 c, 2 b∩c)", len(c_rows) == 9)
    check("region (c): MU = 0 in ASTAT and MUS clear in STKY (before and after) in every row",
          all(bit(sr[t][1][1][0], MU) == 0 and bit(sr[t][1][0][0], MUS) == 0 and bit(sr[t][1][2][0], MUS) == 0
              for t in c_rows))
    check("non-(a) rows: MN = sign of R, MV = MU = MI = 0",
          all(bit(sr[t][1][1][0], MN) == bit(sr[t][1][3][0], 31) and not any(bit(sr[t][1][1][0], b) for b in (MV, MU, MI))
              for t, (reg, _) in regions.items() if reg != "a"))
    ties = [t for t, (reg, _) in regions.items() if "b" in reg]
    check("ties: 6 rows; ±0.5 -> 0, ±2.5 -> ±2, ±3.5 -> ±4",
          len(ties) == 6 and sorted(s32(sr[t][1][3][0]) for t in ties) == [-4, -2, 0, 0, 2, 4])
    old = [t for t in ties if (lambda m: (m >> 32) + ((m & 0xFFFFFFFF) > 1 << 31))(2 * s32(sr[t][0][0]) * s32(sr[t][0][1]))
           & 0xFFFFFFFF != sr[t][1][3][0]]
    check("ties: the step 4 rule F > 2^31 is wrong for 3 of them (3.5, -2.5, -0.5)", len(old) == 3)
    a = sr["a_minmin"][1]
    check("(a) -1 x -1: R = 0x80000000, MV = 1, MN = 0", a[3][0] == 0x80000000 and bit(a[1][0], MV) and not bit(a[1][0], MN))
    check("STKY is 0x04000045 at entry and exit of every t6_ssfr row (MOS already set: (a) not attributed)",
          all(o[0][0] == o[2][0] == 0x04000045 for _, o, _ in sr.values()))

    bt = {k[1]: v for k, v in rows.items() if k[0] == "t6_btst"}
    n_in, n_neg = 0, 0
    ok = True
    for t, (ins, outs, _) in bt.items():
        x, p = ins
        for j, n in enumerate(BTST_COUNTS):
            q = s32(p) if n is None else n
            w = outs[j][0]
            sh = (bit(w, SV), bit(w, SZ), bit(w, SS))
            if q < 0:
                n_neg += 1
                ok &= sh == (1, 1, 0)
                continue
            n_in += 1
            ok &= sh == (int(q > 31), int(q > 31 or not (x >> q) & 1), 0)
    check("BTST: all 151 in-domain outputs give SZ = (p > 31 or bit clear), SV = (p > 31), SS = 0; p = -1, -128 give "
          "SV = SZ = 1, SS = 0", ok and n_in == 151 and n_neg == 2)

    if fails:
        print(f"{len(fails)} facts do not hold")
        return 1
    print("all facts hold")
    return 0


if __name__ == "__main__":
    sys.exit(main())
