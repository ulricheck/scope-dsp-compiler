"""Studio T2 (2026-12-28) rounding finding, pinned (CTest integration.studio.t2.rnd32).

Usage: rnd32_check.py OBSERVED.tsv

Independent exact model (fractions, no lab code) of the four kernels made only of loads, one or two float
ops and a store: gain_f32, attenuverter (a*b), muladd ((a*b)+c), mixer2 ((a+b)*level).
  M24: RND32=1 (assumption A-8): every op rounds to nearest even with a 24-bit significand.
  M32: RND32=0: every op rounds to nearest even with a 32-bit significand (40-bit format); a load fills
       the low 8 bits with 0; the store to 32-bit DM keeps the upper 32 bits (drops 8 bits = truncation).
Checks, against the measured words (OBS):
  1. every integer/fixed/shifter-only kernel (bitcrush, field12, flagrot, iclamp, gain_q31) is exact;
  2. M32 reproduces all 32 rows of the four float kernels, and M24 does not (it misses 9), so A-8 is
     contradicted for this card and OS (HYP-R1: modules run with MODE1 RND32 = 0);
  3. both halves of every output slot read the same word.
Negative control: M32 with round-to-nearest at the store instead of truncation must miss at least one row.
"""
import struct
import sys
from fractions import Fraction as F


def dec(w):
    e, m = (w >> 23) & 0xFF, w & 0x7FFFFF
    if e == 0:
        return F(0)
    assert e != 0xFF
    v = F((1 << 23) | m, 1 << 23) * F(2) ** (e - 127)
    return -v if w >> 31 else v


def quant(x, p, mode):
    if x == 0:
        return F(0)
    s, x, e = (-1 if x < 0 else 1), abs(x), 0
    while x >= 2:
        x, e = x / 2, e + 1
    while x < 1:
        x, e = x * 2, e - 1
    q = x * (1 << (p - 1))
    n, r = q.numerator // q.denominator, q - q.numerator // q.denominator
    if mode == "rn" and (r > F(1, 2) or (r == F(1, 2) and n % 2)):
        n += 1
    return s * F(n, 1 << (p - 1)) * F(2) ** e


def enc(x):
    return struct.unpack(">I", struct.pack(">f", float(x)))[0]  # exact: x already has 24 bits


def model(k, ins, p, store):
    op = lambda v: quant(v, p, "rn")
    if k in ("lab_gain_f32.dsp", "lab_attenuverter.dsp"):
        t = op(ins[0] * ins[1])
    elif k == "lab_muladd.dsp":
        t = op(op(ins[0] * ins[1]) + ins[2])
    elif k == "lab_mixer2.dsp":
        t = op(op(ins[0] + ins[1]) * ins[2])
    return enc(quant(t, 24, store))


def main():
    rows = []
    for line in open(sys.argv[1]):
        if line.startswith("#"):
            continue
        m, tag, src, ins, want, got, ok = line.rstrip("\n").split("\t")
        rows.append((m, tag, [int(x, 16) for x in ins.split(",")], [int(x, 16) for x in want.split(",")],
                     [[int(y, 16) for y in g.split("/")] for g in got.split(";")], ok == "1"))
    fail = []
    if len(rows) != 136:
        fail.append("expected 136 rows, got %d" % len(rows))
    if not all(g[0] == g[1] for r in rows for g in r[4]):
        fail.append("an output slot read different words in its two halves")
    for k in ("lab_bitcrush.dsp", "lab_field12.dsp", "lab_flagrot.dsp", "lab_iclamp.dsp", "lab_gain_q31.dsp"):
        rs = [r for r in rows if r[0] == k]
        if len(rs) != 8 or not all(r[5] for r in rs):
            fail.append("%s: integer kernel not exact on hardware" % k)
    fl = [r for r in rows if r[0] in ("lab_gain_f32.dsp", "lab_attenuverter.dsp", "lab_muladd.dsp", "lab_mixer2.dsp")]
    hit = {"M24": 0, "M32": 0, "M32rn": 0}
    for m, tag, ins, want, got, ok in fl:
        x = [dec(v) for v in ins]
        hit["M24"] += model(m, x, 24, "rn") == got[0][0]
        hit["M32"] += model(m, x, 32, "tz") == got[0][0]
        hit["M32rn"] += model(m, x, 32, "rn") == got[0][0]
        if model(m, x, 32, "tz") != got[0][0]:
            fail.append("M32 misses %s %s" % (m, tag))
    print("float rows %d: M24 (RND32=1) %d, M32 (RND32=0, truncating store) %d, control M32 rounding store %d"
          % (len(fl), hit["M24"], hit["M32"], hit["M32rn"]))
    if len(fl) != 32 or hit["M32"] != 32:
        fail.append("M32 does not reproduce all 32 float rows")
    if hit["M24"] == len(fl):
        fail.append("M24 reproduces every row: the finding would not hold")
    if hit["M32rn"] == len(fl):
        fail.append("negative control: the store rule is not discriminated")
    for f in fail:
        print("FAIL", f)
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
