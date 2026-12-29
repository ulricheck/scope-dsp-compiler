# SPDX-License-Identifier: GPL-2.0-or-later
"""Studio T3 round 2 (D-038) observation model: one hypothesis per HV item, checked on every row.

Reads observed/t3r2-*.tsv (lab.studio.t3.v1) and recomputes every output word from the inputs,
independently of lab::v11. Usage: t3r2_model.py TABLE. Exit 1 on any miss or on any alternative
reading that no row rules out. Both halves (I7 = 0 and 1) are checked.
  flow  HV-pcrel: JUMP (PC, P+2) lands on P+2. HV-call: a nondelayed CALL returns to P+1, a delayed
        one to P+3 (the two delay slots run once). HV-short: 1- and 2-instruction counter loops run
        the body exactly n times.
  fadd  HV-tie: add/multiply round to a 32-bit significand, nearest even (RND32 = 0); a DM store keeps
        the top 24 significand bits (truncation, as in round 1).
  prec  HV-prec: in F8 = F0 * F4, F8 = F8 + F12 the sum is written; the product value does not matter
        (also for a -0 or an overflowing product).
  fix   HV-fixtie / HV-truncneg: FIX rounds to nearest even, TRUNC toward zero (TRUNC -0.75 = 0).
        Zero sign: x + (-x) = +0; a zero product has the sign xor (stored as 0x80000000 for -0).
  dagc  HV-circ: postmodify I' = I + M, then -L if I' >= B + L, +L if I' < B (L != 0), also for
        |M| = L. HV-premod: DM(M, I) reads I + M without wrap and leaves I unchanged. HV-lwrite:
        writing L changes neither I nor B.
  dagi  HV-imm6wrap: a Type 4 immediate postmodify DM(I, imm) wraps like a register M when L != 0.
A premodify address outside the marker buffer B+0..7 reads a word of the environment (the word
before the private area, or the saved OS I1 at B+8); the model only requires that it is not a marker.
"""
import os
import sys
from fractions import Fraction as Fr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from t3_model import M, f32, fix, rnd, s32, store, to_int  # noqa: E402

ENV = None  # an environment word: must not be a marker value 100..107


def flow(b, *_):
    return [(b + d) & M for d in (2, 7, 7, 1, 2, 3, 3, 6, 9)]


def fadd(x, y):
    fx, fy = f32(x), f32(y)
    f2 = rnd(fx + fy, 32)
    f4 = rnd(fx * fy, 32)
    return [store(f2), store(rnd(f2 - fx, 32)), store(f4), store(rnd(f4 - fx, 32))]


def prec(a, b, c, d):
    return [store(rnd(f32(c) + f32(d), 32))]


def mem(k):
    return 100 + k if 0 <= k < 8 else ENV


def circ(i, m, ln):
    n = i + m
    if ln:
        if n >= ln:
            n -= ln
        elif n < 0:
            n += ln
    return n


def dagc(off, m, ln, premod_wraps=False, post_wraps=True, lw_resets=False):
    m = s32(m)
    pre = circ(off, m, ln) if premod_wraps else off + m
    return [circ(off, m, ln if post_wraps else 0) & M, mem(off), mem(pre), off, 0 if lw_resets else off, 0]


def dagi(off, _m, ln, wraps=True):
    l = ln if wraps else 0
    return [circ(off, 1, l) & M, mem(off), circ(off, -1, l) & M, mem(off), circ(off, 3, l) & M, mem(off)]


MODEL = {"t3_flow.dsp": flow, "t3_fadd.dsp": fadd, "t3_prec.dsp": prec, "t3_fix.dsp": fix,
         "t3_dagc.dsp": dagc, "t3_dagi.dsp": dagi}


def fix_floor(a, b):
    w = fix(a, b)
    f3 = rnd(rnd(Fr(s32(a)), 32) + f32(b), 32)
    return w[:1] + [(f3.numerator // f3.denominator) & M] + w[2:]


def fix_negsum(a, b):
    w = fix(a, b)
    return w[:2] + [0x80000000 if w[2] == 0 and b & 0x80000000 else w[2]] + w[3:]


def fix_poszero(a, b):
    w = fix(a, b)
    return w[:3] + [0 if w[3] == 0x80000000 else w[3]] + w[4:]


ALTERNATIVES = {  # readings the rows must rule out (each must miss at least one row)
    "JUMP (PC, 2) lands on P+3": ("t3_flow.dsp", lambda b, *_: [b & M] + flow(b)[1:]),
    "delayed CALL returns to P+1": ("t3_flow.dsp", lambda b, *_: flow(b)[:2] + [(b + 10) & M] + flow(b)[3:]),
    "1-instruction loop runs once": ("t3_flow.dsp", lambda b, *_: flow(b)[:3] + [(b + 1) & M] * 3 + flow(b)[6:]),
    "add rounds to 24 bits": ("t3_fadd.dsp", lambda x, y: [store(rnd(v, 24)) for v in (
        rnd(f32(x) + f32(y), 24), rnd(rnd(f32(x) + f32(y), 24) - f32(x), 24), rnd(f32(x) * f32(y), 24),
        rnd(rnd(f32(x) * f32(y), 24) - f32(x), 24))]),
    "the product wins": ("t3_prec.dsp", lambda a, b, c, d: [store(rnd(f32(a) * f32(b), 32)) if f32(a) * f32(b) else 0]),
    "TRUNC rounds toward -inf": ("t3_fix.dsp", fix_floor),
    "x + (-x) = -0": ("t3_fix.dsp", fix_negsum),
    "a zero product is +0": ("t3_fix.dsp", fix_poszero),
    "postmodify does not wrap": ("t3_dagc.dsp", lambda o, m, l: dagc(o, m, l, post_wraps=False)),
    "premodify wraps": ("t3_dagc.dsp", lambda o, m, l: dagc(o, m, l, premod_wraps=True)),
    "writing L resets I to B": ("t3_dagc.dsp", lambda o, m, l: dagc(o, m, l, lw_resets=True)),
    "Type 4 does not wrap": ("t3_dagi.dsp", lambda o, m, l: dagi(o, m, l, wraps=False)),
}


def match(want, got):
    for w, g in zip(want, got):
        if w is ENV:
            if any(100 <= h <= 107 for h in g):
                return False
        elif any(h != w for h in g):
            return False
    return len(want) == len(got)


def main():
    alt = {k: 0 for k in ALTERNATIVES}
    n = bad = 0
    for line in open(sys.argv[1]):
        if line.startswith("#"):
            continue
        mod, tag, hv, ins, got, judged = line.rstrip("\n").split("\t")
        ins = [int(v, 16) for v in ins.split(",")]
        got = [[int(h, 16) for h in g.split("/")] for g in got.split(";")]
        want = MODEL[mod](*ins)
        for k, (am, af) in ALTERNATIVES.items():
            alt[k] += am == mod and not match(af(*ins), got)
        n += 1
        if not match(want, got):
            bad += 1
            print("MISS %s %s (%s): model %s, card %s" % (mod, tag, hv, ["env" if w is ENV else "%08x" % w for w in want],
                                                         ["/".join("%08x" % h for h in g) for g in got]))
    print("t3r2 model: %d rows, %d reproduced" % (n, n - bad))
    for k, v in alt.items():
        print("  alternative %-32s misses %d rows%s" % (k, v, "" if v else "  <-- not ruled out"))
    return 1 if bad or not all(alt.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
