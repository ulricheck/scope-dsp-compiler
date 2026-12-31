"""SHARC Lab T3 round 8 model (D-053): the expected output words of the round 8 modules, written from the C sources
(experimental/llvm-sharc/kernels/<k>.c) with exact rational arithmetic, independent of lab::v17, sharc-kc and the
module writer.

Two rounding models (as integration/studio_kit/rnd32_check.py, which pinned finding R1 on the T2 card data):
- M24 (RND32 = 1): every float op rounds to nearest even with a 24-bit significand, as IEEE single on the host.
  This is what a `--contract 17` module must give on the card (IR-SUBSET-V16, DOMAIN_V17 HV-rnd32-switch).
- M32 (RND32 = 0, the card's MODE1 0x000014FC): every float op rounds to nearest even with a 32-bit significand
  (40-bit format); a load fills the low 8 bits with 0; the store to 32-bit DM keeps the upper 32 bits (truncation).
  This is what a `--contract 16` float module gives on the card (the control).
Every value must stay in the models' domain: inputs are normal single words (no zero unless stated, no denormal,
inf or NaN), and no op result may be zero, denormal or overflow. Anything else raises Domain, and the kit builder
refuses the row.

Integer and compare-only kernels (chordtab, median5, the integer parts of stress13) are exact in both models.
"""
import struct
from fractions import Fraction as F

MODE1_CARD = 0x000014FC
RND32 = 0x00010000


class Domain(Exception):
    pass


def dec(w):
    """A float input word as an exact rational. +0.0 is allowed (constants and selects), -0.0 and specials not."""
    w &= 0xFFFFFFFF
    e, m = (w >> 23) & 0xFF, w & 0x7FFFFF
    if w == 0:
        return F(0)
    if e == 0 or e == 0xFF:
        raise Domain("input word %08x is not a normal float" % w)
    v = F((1 << 23) | m, 1 << 23) * F(2) ** (e - 127)
    return -v if w >> 31 else v


def quant(x, p, mode):
    """x rounded to a p-bit significand: "rn" nearest even, "tz" toward zero."""
    if x == 0:
        return F(0)
    s, x, e = (-1 if x < 0 else 1), abs(x), 0
    while x >= 2:
        x, e = x / 2, e + 1
    while x < 1:
        x, e = x * 2, e - 1
    q = x * (1 << (p - 1))
    n = q.numerator // q.denominator
    r = q - n
    if mode == "rn" and (r > F(1, 2) or (r == F(1, 2) and n % 2)):
        n += 1
    return s * F(n, 1 << (p - 1)) * F(2) ** e


def normal(x, what="result"):
    if x == 0 or not F(2) ** -126 <= abs(x) < F(2) ** 128:
        raise Domain("%s %s outside the normal single range (or zero)" % (what, float(x)))
    return x


def enc(x):
    """An exact 24-bit-significand value as its single word (+0.0 for zero)."""
    if x == 0:
        return 0
    normal(x, "stored value")
    return struct.unpack(">I", struct.pack(">f", float(x)))[0]


class Model:
    """One rounding model: op() rounds an op result, store() turns a register value into the stored word."""

    def __init__(self, rnd32):
        self.p = 24 if rnd32 else 32
        self.rnd32 = rnd32

    def op(self, x):
        return quant(normal(x), self.p, "rn")

    def store(self, x):
        return enc(x if self.rnd32 else quant(x, 24, "tz"))

    def mul(self, a, b):
        return self.op(a * b)

    def add(self, a, b):
        return self.op(a + b)

    def sub(self, a, b):
        return self.op(a - b)


M24, M32 = Model(True), Model(False)


def s32(w):
    w &= 0xFFFFFFFF
    return w - (1 << 32) if w >> 31 else w


def gain_f32(m, i):
    return {"out": m.store(m.mul(dec(i["in"]), dec(i["gain"])))}


def modesel(m, i):
    mode, a, b = s32(i["mode"]), dec(i["x"]), dec(i["y"])
    if mode == 0:
        v, lamp = a, 1
    elif mode == 1:
        v, lamp = m.mul(a, b), 2
    elif mode == 2:
        v, lamp = -a, 4
    elif mode == 3:
        v, lamp = m.mul(a, F(1, 2)), 8
    elif mode == 4:
        v, lamp = (-a if a < 0 else a), 16
    elif mode == 5:
        v, lamp = (a if a < b else b), 32
    elif mode == 6:
        v, lamp = m.mul(b, b), 64
    elif mode == 7:
        v, lamp = F(2), 128
    else:
        v, lamp = F(0), 0
    return {"out": m.store(v), "lamp": lamp}


def shaper2(m, i):
    k = dec(i["k"])
    kk = m.mul(k, k)

    def shape(x):
        return m.add(m.mul(x, k), m.mul(x, kk))
    return {"oa": m.store(shape(dec(i["a"]))), "ob": m.store(shape(dec(i["b"])))}


def clip_knee(m, i):
    x, t, sh, sl, g = (dec(i[n]) for n in ("in", "thr", "hi", "lo", "makeup"))
    d = m.sub(x, t)
    if x > t:
        y = m.mul(m.add(t, m.mul(d, sh)), g)
    else:
        y = m.add(m.mul(m.add(t, m.mul(d, sl)), g), m.mul(x, sl))
    return {"out": m.store(y)}


def decay_nest(m, i):
    y, ca, cb = dec(i["in"]), dec(i["a"]), dec(i["b"])
    for _ in range(4):
        for _ in range(3):
            y = m.mul(y, ca)
        y = m.add(y, cb)
    return {"out": m.store(y)}


DRUM = {35: (1, None), 36: (1, None), 38: (2, F(3, 4)), 40: (2, F(3, 4)), 42: (3, F(1, 2)), 44: (3, F(1, 2)),
        46: (4, F(5, 8)), 49: (5, F(7, 8)), 57: (5, F(7, 8))}


def drumsw(m, i):
    note, g = s32(i["note"]), dec(i["vel"])
    if note in DRUM:
        v, c = DRUM[note]
        k = g if c is None else m.mul(g, c)
    elif note == -1:
        v, k = 0, F(0)
    elif note == 0x7FFFFFFF:
        v, k = 7, F(1)
    elif note == -0x80000000:
        v, k = 6, F(-1)
    else:
        v, k = 15, m.mul(g, F(1, 8))
    return {"voice": v, "gain": m.store(k), "gate": 1 if 1 <= v <= 7 else 0}


def stress13(m, i):
    a = [dec(i["f%d" % j]) for j in range(8)]
    x = [i["i%d" % j] & 0xFFFFFFFF for j in range(6)]
    h0, h1 = dec(i["g0"]), dec(i["g1"])
    y0, y1 = i["j0"] & 0xFFFFFFFF, i["j1"] & 0xFFFFFFFF
    M = 0xFFFFFFFF
    q = lambda c: F(c)  # noqa: E731
    for _ in range(6):
        b = [m.add(m.mul(a[0], q(F(1, 2))), m.mul(a[1], q(F(1, 4)))),
             m.sub(m.mul(a[1], q(F(1, 2))), m.mul(a[2], q(F(1, 8)))),
             m.add(m.mul(a[2], q(F(3, 4))), m.mul(a[3], q(F(1, 8)))),
             m.sub(m.mul(a[3], q(F(1, 2))), m.mul(a[4], q(F(1, 4)))),
             m.add(m.mul(a[4], q(F(5, 8))), m.mul(a[5], q(F(1, 4)))),
             m.add(m.mul(a[5], q(F(1, 2))), m.mul(a[6], q(F(3, 8)))),
             m.sub(m.mul(a[6], q(F(3, 4))), m.mul(a[7], q(F(1, 8)))),
             m.add(m.mul(a[7], q(F(1, 2))), m.mul(a[0], q(F(1, 4))))]
        a = b
        x = [(x[0] + x[1]) & M, x[1] ^ ((x[2] << 3) & M), (x[2] - x[3]) & M, x[3] ^ (x[4] >> 5),
             (x[4] + (x[5] << 1)) & M, x[5] ^ x[0]]
    if s32(i["sel"]) > 0:
        s = [m.add(m.add(a[0], a[4]), h0), m.sub(a[1], a[5]), m.add(m.mul(a[2], h1), a[6]), m.sub(a[3], m.mul(a[7], h0))]
        p = [x[0] ^ x[3] ^ y0, (x[1] + x[4]) & M, ((x[2] - x[5]) + y1) & M]
    else:
        s = [m.sub(a[0], a[7]), m.add(a[1], m.mul(a[6], h1)), m.add(m.sub(a[2], a[5]), h0), m.mul(a[3], a[4])]
        p = [(x[0] + x[5] + y1) & M, x[1] ^ x[4] ^ y0, x[2] ^ ((x[3] << 2) & M)]
    out = {"o%d" % j: m.store(s[j]) for j in range(4)}
    out.update({"p%d" % j: p[j] for j in range(3)})
    out["p3"] = 1 if s32(p[0] ^ p[1] ^ p[2]) > 0 else 0
    return out


CHORDS = {0: (4, 7), 1: (3, 7), 2: (3, 6), 3: (4, 8), 4: (5, 7), 5: (2, 7)}


def chordtab(m, i):
    t, f = CHORDS.get(s32(i["chord"]), (0, 0))
    r = i["root"] & 127
    return {"third": r + t, "fifth": r + f}


def median5(m, i):
    v = [dec(i[n]) for n in ("a", "b", "c", "d", "e")]
    if len(set(v)) != 5 or F(0) in v:
        raise Domain("median5: the model takes five distinct non-zero inputs")
    w = sorted(v)
    return {"med": enc(w[2]), "pick": enc(w[i["rank"] & 3])}


KERNELS = {"gain_f32": gain_f32, "modesel": modesel, "shaper2": shaper2, "clip_knee": clip_knee,
           "decay_nest": decay_nest, "drumsw": drumsw, "stress13": stress13, "chordtab": chordtab, "median5": median5}
FLOAT_RND = {"gain_f32", "modesel", "shaper2", "clip_knee", "decay_nest", "drumsw", "stress13"}  # results depend on RND32


def expect(kernel, ins, rnd32):
    """Output words {output slot name: word} of `kernel` for pad words `ins` {slot name: word}, under RND32 = 1
    (rnd32 True, M24) or 0 (M32). Raises Domain outside the models' domain."""
    return KERNELS[kernel](M24 if rnd32 else M32, ins)
