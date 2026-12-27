#!/usr/bin/env python3
"""Deterministic C-semantics oracle rows for the 14 A8 (LLVM sharc-kc) kernels.

Schema lab.a8kernels.v1 (oracle/A8-KERNELS-SCHEMA.md): one TSV per kernel
plus a sha256 manifest.

Usage:
  python3 -I -B oracle/generate_a8.py --seed 21065 --count 150 --out DIR    # write DIR/<k>.tsv, DIR/MANIFEST.sha256
  python3 -I -B oracle/generate_a8.py --seed 21065 --count 150 --check DIR  # compare with DIR byte for byte
  python3 -I -B oracle/generate_a8.py --seed 21065 --count 150 --kernel quant   # one TSV on stdout
  python3 -I -B oracle/generate_a8.py --seed 21065 --count 150 --stats      # outcome / tie counts

--count is the number of drawn rows per kernel; the fixed edge rows come
first and are extra.
"""
import argparse
import hashlib
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ORACLE = Path(__file__).resolve().parent
ROOT = ORACLE.parent
sys.path.insert(0, str(ORACLE))
import a8_exact as a8  # noqa: E402
from generate import M64, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

SCHEMA = "lab.a8kernels.v1"
ABI_DIR = ROOT / "experimental" / "llvm-sharc" / "abi"
SEED_XOR = 0x4138_0000_0000_0000            # "A8"
M32, SIGN = 0xFFFFFFFF, 0x80000000
INT_MIN_W, INT_MAX_W = 0x80000000, 0x7FFFFFFF
INVALID = (0x80000000, 0x7FC00000, 0x7F800000, 0xFF800000, 0x00000001, 0x807FFFFF)
ONE, HALF = 0x3F800000, 0x3F000000
KERNEL_NAMES = tuple(a8.KERNELS)
IN_KINDS, OUT_KINDS = ("sync_in", "param", "state"), ("state", "sync_out")


# ------------------------------------------------------------------ ABI

def read_abi(stem):
    """-> list of (name, kind, type, addr) in argument order."""
    slots = []
    for line in (ABI_DIR / f"{stem}.abi").read_text(encoding="utf-8").splitlines():
        f = line.split()
        if f and f[0] == "slot":
            if int(f[1]) != len(slots):
                raise ValueError(f"{stem}.abi: slot numbering")
            slots.append((f[2], f[3], f[4], int(f[5], 16)))
    return slots


def columns(slots):
    ins = [n for n, k, _, _ in slots if k in IN_KINDS]
    outs = [n + "'" if k == "state" else n for n, k, _, _ in slots if k in OUT_KINDS]
    return ins, outs


# ------------------------------------------------------------------ value helpers

def f32(sign, e, mant=0):
    if not -126 <= e <= 127:
        raise ValueError("exponent")
    return (sign << 31) | ((e + 127) << 23) | mant


def nf(rng, emin, emax, sign=None):
    s = rng.below(2) if sign is None else sign
    return f32(s, rng.between(emin, emax), rng.below(1 << 23))


def coarse(rng, emin, emax, sign=None):
    """Normal value with only 3 random significand bits (exact sums and cancellations)."""
    s = rng.below(2) if sign is None else sign
    return f32(s, rng.between(emin, emax), rng.below(8) << 20)


def pm1(rng):
    """|k| in [2^-12, 1), random sign (a stand-in for uniform in [-1, 1))."""
    return nf(rng, -12, -1)


def bump(bits, k):
    """Move a normal value k ulps away from zero (k may be negative)."""
    return bits + k


def word(rng):
    return rng.next64() & M32


def small(rng, n):
    return (rng.between(-n, n)) & M32


def bitlen_word(rng):
    """Signed int32 with a random bit length 1..31."""
    b = rng.between(1, 31)
    v = (1 << (b - 1)) | rng.below(1 << (b - 1)) if b > 1 else 1
    return (-v if rng.below(2) else v) & M32


def pick(rng, seq):
    return seq[rng.below(len(seq))]


def maybe_invalid(rng, d, names, p=32):
    """With probability 1/p replace one random slot with an invalid binary32."""
    if rng.below(p) == 0:
        d[pick(rng, names)] = pick(rng, INVALID)
    return d


def maybe_zero(rng, d, names, p=16):
    if rng.below(p) == 0:
        d[pick(rng, names)] = 0
    return d


# ------------------------------------------------------------------ per-kernel draws
# Each draw returns (tag, {input column: bits}); FIXED[k] lists (tag, dict).

def d_knee(slots_extra):
    """clip_knee / comp_knee: x, t near each other, other slots normal."""
    def draw(rng):
        b = rng.below(16)
        x = nf(rng, -6, 6)
        if b < 4:
            t, tag = bump(x, pick(rng, (1, -1))), "t_ulp"
        elif b == 4:
            t, tag = x, "t_eq_x"
        elif b < 7:
            x, t, tag = coarse(rng, -3, 3), coarse(rng, -3, 3), "coarse"
        else:
            t, tag = nf(rng, -6, 6), "rand"
        d = {"in": x, "thr": t}
        for n in slots_extra:
            d[n] = coarse(rng, -3, 3) if tag == "coarse" else nf(rng, -6, 6)
        maybe_zero(rng, d, list(d))
        maybe_invalid(rng, d, list(d))
        return tag, d
    return draw


def fixed_knee(extra):
    one, two, three = ONE, 0x40000000, 0x40400000
    base = {n: (HALF if i == 0 else 0x3FC00000) for i, n in enumerate(extra)}
    rows = [
        ("edge:x_gt_t", {"in": three, "thr": two, **base}),
        ("edge:x_lt_t", {"in": one, "thr": two, **base}),
        ("edge:t_eq_x", {"in": two, "thr": two, **base}),
        ("edge:t_ulp_above", {"in": two, "thr": two + 1, **base}),
        ("edge:t_ulp_below", {"in": two, "thr": two - 1, **base}),
        ("edge:neg", {"in": 0xC0400000, "thr": 0xBF800000, **base}),
        ("edge:in_zero", {"in": 0, "thr": one, **base}),
        ("edge:thr_zero", {"in": one, "thr": 0, **base}),
        ("edge:in_nan", {"in": 0x7FC00000, "thr": one, **base}),
        ("edge:in_minus0", {"in": 0x80000000, "thr": one, **base}),
    ]
    for n in extra:
        rows.append((f"edge:{n}_zero_hi", {"in": three, "thr": two, **{**base, n: 0}}))
        rows.append((f"edge:{n}_zero_lo", {"in": one, "thr": two, **{**base, n: 0}}))
        rows.append((f"edge:{n}_nan_hi", {"in": three, "thr": two, **{**base, n: 0x7FC00000}}))
        rows.append((f"edge:{n}_nan_lo", {"in": one, "thr": two, **{**base, n: 0x7FC00000}}))
    return rows


def d_biquad(rng):
    b = rng.below(16)
    coef = ("b0", "b1", "b2", "a1", "a2")
    st = ("x1", "x2", "y1", "y2")
    if b < 2:
        tag = "coarse"
        d = {"in": coarse(rng, -3, 3), **{c: coarse(rng, -6, -2) for c in coef}, **{s: coarse(rng, -3, 3) for s in st}}
    else:
        tag = "rand"
        d = {"in": nf(rng, -6, 6), **{c: nf(rng, -10, -2) for c in coef}, **{s: nf(rng, -6, 6) for s in st}}
    if b in (2, 3):
        tag += "+state0"
        for s in st:
            d[s] = 0
    order = ["in", *coef, *st]
    d = {k: d[k] for k in order}
    maybe_zero(rng, d, order)
    maybe_invalid(rng, d, order)
    return tag, d


def fixed_biquad():
    pos = {"b0": HALF, "b1": 0x3E800000, "b2": 0x3E000000, "a1": 0x3D800000, "a2": 0x3D000000}
    st = {"x1": ONE, "x2": 0x40000000, "y1": 0x3FC00000, "y2": 0xBF800000}
    z = {s: 0 for s in st}
    return [
        ("edge:state0_poscoef", {"in": ONE, **pos, **z}),
        ("edge:state0_negcoef", {"in": ONE, **{**pos, "b1": 0xBE800000}, **z}),
        ("edge:state0_in0", {"in": 0, **pos, **z}),
        ("edge:simple", {"in": ONE, **pos, **st}),
        ("edge:in_nan", {"in": 0x7FC00000, **pos, **st}),
        ("edge:x2_inf", {"in": ONE, **pos, **{**st, "x2": 0x7F800000}}),
        ("edge:cancel", {"in": ONE, **{**pos, "b0": ONE, "b1": 0, "b2": 0, "a1": 0, "a2": 0x3F800000},
                         **{**st, "y2": ONE, "x1": ONE, "x2": ONE, "y1": ONE}}),
    ]


def d_ms_width(rng):
    b = rng.below(16)
    l = nf(rng, -6, 6)
    if b == 0:
        r, tag = l, "r_eq_l"
    elif b == 1:
        r, tag = l ^ SIGN, "r_eq_minus_l"
    elif b < 4:
        l, r, tag = coarse(rng, -3, 3), coarse(rng, -3, 3), "coarse"
    else:
        r, tag = nf(rng, -6, 6), "rand"
    d = {"l": l, "r": r, "g": nf(rng, -4, 4), "w": nf(rng, -4, 4)}
    maybe_zero(rng, d, ["g", "w", "l", "r"])
    maybe_invalid(rng, d, list(d))
    return tag, d


def fixed_ms_width():
    return [
        ("edge:simple", {"l": 0x40000000, "r": ONE, "g": HALF, "w": 0x40000000}),
        ("edge:r_eq_l", {"l": ONE, "r": ONE, "g": HALF, "w": ONE}),
        ("edge:r_eq_minus_l", {"l": ONE, "r": 0xBF800000, "g": HALF, "w": ONE}),
        ("edge:w_zero_spos", {"l": 0x40000000, "r": ONE, "g": HALF, "w": 0}),
        ("edge:w_zero_sneg", {"l": ONE, "r": 0x40000000, "g": HALF, "w": 0}),
        ("edge:g_zero", {"l": 0x40000000, "r": ONE, "g": 0, "w": ONE}),
        ("edge:tie", {"l": 0x3F800001, "r": 0x3F800000, "g": 0x3FC00000, "w": ONE}),
        ("edge:overflow", {"l": 0x7F000000, "r": 0x7F000000, "g": ONE, "w": ONE}),
    ]


POW_EDGES = (0, 1, 2, 0xFFFE, 65535, 65536, 0x10001, M32, INT_MIN_W, INT_MAX_W, 0xFFFF0001, 0x7FFF0000)


def near_one(rng):
    return (ONE + rng.between(1, 1024)) if rng.below(2) else (ONE - rng.between(1, 1024))


def d_pow_n(rng):
    b = rng.below(16)
    if b < 2:
        n, tag = pick(rng, (0, 1, 2, 65536, M32, INT_MIN_W, INT_MAX_W, 0xFFFF0001, 0x7FFF0000)), "n_edge"
    elif b < 11:
        n, tag = rng.between(1, 40), "n_small"
    elif b < 14:
        n, tag = word(rng), "n_word"
    else:
        n, tag = rng.between(41, 600), "n_mid"
    c = rng.below(16)
    if c < 10:
        g = near_one(rng)
    elif c < 14:
        g, tag = nf(rng, -2, 2), tag + "+g_wide"
    elif c == 14:
        g = pick(rng, (0, ONE, 0xBF800000))
    else:
        g, tag = pick(rng, INVALID), tag + "+g_invalid"
    x = nf(rng, -6, 6)
    if 1 <= a8.s32(n) <= 65535 and rng.below(32) == 0:
        x, tag = pick(rng, INVALID + (0,)), tag + "+in_special"
    return tag, {"in": x, "g": g, "n": n}


def fixed_pow_n():
    up, dn = ONE + 1024, ONE - 1024                 # 1 +- 2^-13
    rows = [(f"edge:n={n:08x}", {"in": 0x40400000, "g": up, "n": n}) for n in POW_EDGES]
    rows += [
        ("edge:n_max_down", {"in": ONE, "g": dn, "n": 65535}),
        ("edge:n1_g_zero", {"in": ONE, "g": 0, "n": 1}),
        ("edge:n1_neg_in_g_zero", {"in": 0xBF800000, "g": 0, "n": 1}),
        ("edge:n0_in_zero", {"in": 0, "g": up, "n": 0}),
        ("edge:n3_overflow", {"in": 0x7E000000, "g": 0x41000000, "n": 3}),
        ("edge:n3_tiny", {"in": 0x02000000, "g": 0x3D000000, "n": 3}),
        ("edge:n0_g_nan", {"in": ONE, "g": 0x7FC00000, "n": 0}),
        ("edge:n1_g_nan", {"in": ONE, "g": 0x7FC00000, "n": 1}),
    ]
    return rows


def d_smooth8(rng):
    b = rng.below(16)
    x, y, k, tag = nf(rng, -6, 6), nf(rng, -6, 6), pm1(rng), "rand"
    if b == 0:
        y, tag = x, "state_eq_in"
    elif b == 1:
        k, tag = 0, "k_zero"
    elif b == 2:
        k, tag = ONE, "k_one"
    elif b == 3:
        x, y, k, tag = coarse(rng, -3, 3), coarse(rng, -3, 3), HALF, "coarse_k_half"
    elif b < 6:
        x, y, k, tag = coarse(rng, -3, 3), coarse(rng, -3, 3), coarse(rng, -4, -1), "coarse"
    d = {"in": x, "k": k, "state": y}
    maybe_invalid(rng, d, list(d))
    return tag, d


def fixed_smooth8():
    return [
        ("edge:simple", {"in": ONE, "k": HALF, "state": 0}),
        ("edge:state_eq_in", {"in": ONE, "k": HALF, "state": ONE}),
        ("edge:k_zero_up", {"in": 0x40000000, "k": 0, "state": ONE}),
        ("edge:k_zero_down", {"in": ONE, "k": 0, "state": 0x40000000}),
        ("edge:k_one", {"in": 0x40000000, "k": ONE, "state": ONE}),
        ("edge:k_neg", {"in": 0x40000000, "k": 0xBF000000, "state": ONE}),
        ("edge:in_zero", {"in": 0, "k": HALF, "state": ONE}),
        ("edge:state_nan", {"in": ONE, "k": HALF, "state": 0x7FC00000}),
    ]


def d_decay_nest(rng):
    b = rng.below(16)
    y, a, c, tag = nf(rng, -6, 6), pm1(rng), nf(rng, -6, 6), "rand"
    if b == 0:
        a, tag = 0, "a_zero"
    elif b == 1:
        a, tag = pick(rng, (ONE, 0xBF800000)), "a_unit"
    elif b < 4:
        y, a, c, tag = coarse(rng, -3, 3), coarse(rng, -3, -1), coarse(rng, -3, 3), "coarse"
    elif b == 4:
        c, tag = 0, "b_zero"
    d = {"in": y, "a": a, "b": c}
    maybe_invalid(rng, d, list(d))
    return tag, d


def fixed_decay_nest():
    return [
        ("edge:simple", {"in": ONE, "a": HALF, "b": ONE}),
        ("edge:a_zero_in_pos", {"in": ONE, "a": 0, "b": ONE}),
        ("edge:a_zero_in_neg", {"in": 0xBF800000, "a": 0, "b": ONE}),
        ("edge:a_zero_b_zero", {"in": ONE, "a": 0, "b": 0}),
        ("edge:a_one", {"in": ONE, "a": ONE, "b": HALF}),
        ("edge:a_minus_one", {"in": ONE, "a": 0xBF800000, "b": 0x3E800000}),
        ("edge:cancel", {"in": ONE, "a": ONE, "b": 0xBF800000}),
        ("edge:b_nan", {"in": ONE, "a": HALF, "b": 0x7FC00000}),
    ]


def d_shaper2(rng):
    b = rng.below(16)
    a, bb, k, tag = nf(rng, -6, 6), nf(rng, -6, 6), nf(rng, -6, 6), "rand"
    if b == 0:
        k, tag = 0, "k_zero"
    elif b == 1:
        k, tag = 0xBF800000, "k_minus_one"
    elif b == 2:
        a, k, tag = ONE + rng.between(1, 1 << 10), 0x3FC00000, "tie_try"
    elif b < 5:
        a, bb, k, tag = coarse(rng, -3, 3), coarse(rng, -3, 3), coarse(rng, -3, 3), "coarse"
    elif b == 5:
        a, tag = 0, "a_zero"
    d = {"a": a, "b": bb, "k": k}
    maybe_invalid(rng, d, list(d))
    return tag, d


def fixed_shaper2():
    return [
        ("edge:simple", {"a": ONE, "b": 0x40000000, "k": HALF}),
        ("edge:tie", {"a": 0x3F800001, "b": ONE, "k": 0x3FC00000}),
        ("edge:k_zero", {"a": ONE, "b": 0x40000000, "k": 0}),
        ("edge:k_minus_one", {"a": ONE, "b": 0x40000000, "k": 0xBF800000}),
        ("edge:a_zero", {"a": 0, "b": ONE, "k": HALF}),
        ("edge:b_neg_k_neg", {"a": ONE, "b": 0xC0000000, "k": 0xBF000000}),
        ("edge:overflow", {"a": 0x7E800000, "b": ONE, "k": 0x41000000}),
        ("edge:b_inf", {"a": ONE, "b": 0x7F800000, "k": HALF}),
    ]


Q31_IN_EDGES = (0, 1, M32, INT_MAX_W, INT_MIN_W, 1 << 30, (-(1 << 30)) & M32, (1 << 24) - 1, (1 << 24) + 1,
                0x01000003, 3, 5, (-3) & M32)
SH_EDGES = (-128, 127, 128, -129, 0, 31, -31, -1, 1, -127, INT_MIN_W, INT_MAX_W)


def d_q31_pan(rng):
    b = rng.below(16)
    x = pick(rng, Q31_IN_EDGES) if b < 3 else bitlen_word(rng)
    tag = "in_edge" if b < 3 else "in_rand"
    c = rng.below(32)
    if c < 16:
        p = nf(rng, -24, -1, 0)
    elif c < 21:
        p, tag = HALF, tag + "+pan_half"
        if rng.below(2):
            x = (rng.below(1 << 20) * 2 + 1) * pick(rng, (1, -1)) & M32       # odd: FIX ties
    elif c < 23:
        p, tag = 0x3F7FFFFF, tag + "+pan_max"
    elif c < 25:
        p, tag = nf(rng, -126, -25, 0), tag + "+pan_tiny"
    elif c < 31:
        p, tag = pick(rng, (0, ONE, 0x3FC00000, 0xBE800000, 0x33000000, 0x33800000)), tag + "+pan_edge"
    else:
        p, tag = pick(rng, INVALID), tag + "+pan_invalid"
    e = rng.below(16)
    if e < 6:
        s = 0
    elif e < 9:
        s, tag = pick(rng, SH_EDGES), tag + "+sh_edge"
    else:
        s = rng.between(-40, 40)
    return tag, {"in": x, "pan": p, "aux": bitlen_word(rng) if rng.below(16) else 0, "sh": s & M32}


def fixed_q31_pan():
    rows = []
    for x in Q31_IN_EDGES:
        rows.append((f"edge:in={x:08x}", {"in": x, "pan": 0x3E800000, "aux": 0x00012345, "sh": 0}))
    for x in (1, 3, 5, (-3) & M32, (-1) & M32, 0x00FFFFFF):
        rows.append((f"edge:tie_in={x:08x}", {"in": x, "pan": HALF, "aux": x, "sh": 0}))
    for s in SH_EDGES:
        rows.append((f"edge:sh={s & M32:08x}", {"in": 1 << 20, "pan": HALF, "aux": 1, "sh": s & M32}))
    rows += [
        ("edge:pan_zero_in_pos", {"in": 1 << 20, "pan": 0, "aux": 5, "sh": 0}),
        ("edge:pan_zero_in_neg", {"in": (-(1 << 20)) & M32, "pan": 0, "aux": 5, "sh": 0}),
        ("edge:pan_one", {"in": 1 << 20, "pan": ONE, "aux": 5, "sh": 0}),
        ("edge:pan_max_int_min", {"in": INT_MIN_W, "pan": 0x3F7FFFFF, "aux": 5, "sh": 0}),
        ("edge:pan_1.5_int_min", {"in": INT_MIN_W, "pan": 0x3FC00000, "aux": 5, "sh": 0}),
        ("edge:pan_min_normal", {"in": INT_MAX_W, "pan": 0x00800000, "aux": 5, "sh": 0}),
        ("edge:aux_zero_sh_128", {"in": 1, "pan": HALF, "aux": 0, "sh": 128}),
        ("edge:aux_zero_sh_-128", {"in": 1, "pan": HALF, "aux": 0, "sh": (-128) & M32}),
        ("edge:aux_int_min_sh_96", {"in": 1, "pan": HALF, "aux": INT_MIN_W, "sh": 96}),
        ("edge:aux_int_min_sh_97", {"in": 1, "pan": HALF, "aux": INT_MIN_W, "sh": 97}),
        ("edge:pan_nan", {"in": 1, "pan": 0x7FC00000, "aux": 1, "sh": 0}),
    ]
    return rows


I_EDGES = (INT_MIN_W, INT_MAX_W, 0, 1, M32)


def d_iclamp(rng):
    b = rng.below(16)
    if b < 4:
        x, tag = pick(rng, I_EDGES), "in_edge"
    elif b < 10:
        x, tag = word(rng), "in_word"
    else:
        x, tag = small(rng, 1000), "in_small"
    sx = a8.s32(x)
    c = rng.below(16)
    if c < 5:
        u, v = sorted((a8.s32(word(rng)), a8.s32(word(rng))))
        lo, hi = u & M32, v & M32
    elif c < 7:
        lo, hi = (x, word(rng)) if rng.below(2) else (word(rng), x)
        tag += "+bound_eq_in"
    elif c < 9:
        u, v = sorted((a8.s32(word(rng)), a8.s32(word(rng))))
        lo, hi, tag = v & M32, u & M32, tag + "+lo_gt_hi"
    elif c < 11:
        lo, hi, tag = INT_MIN_W, INT_MAX_W, tag + "+full"
    else:
        lo, hi = sorted((sx + rng.between(-500, 500), sx + rng.between(-500, 500)))
        lo, hi = max(lo, -(1 << 31)) & M32, min(hi, (1 << 31) - 1) & M32
    m = pick(rng, (0, M32, word(rng), word(rng)))
    e = rng.below(16)
    if e < 2:
        lim, tag = x, tag + "+lim_eq_in"
    elif e < 4:
        lim, tag = (-sx) & M32, tag + "+lim_minus_in"
    elif e == 4:
        lim = 0
    elif e == 5:
        lim, tag = INT_MIN_W, tag + "+lim_int_min"
    elif e == 6:
        lim = INT_MAX_W
    elif e < 11:
        lim = small(rng, 2000)
    else:
        lim = word(rng)
    return tag, {"in": x, "lo": lo, "hi": hi, "mask": m, "lim": lim}


def fixed_iclamp():
    rows = []
    for x in I_EDGES:
        rows.append((f"edge:in={x:08x}", {"in": x, "lo": (-100) & M32, "hi": 100, "mask": 0x0000FFFF, "lim": 50}))
    rows += [
        ("edge:lo_eq_in", {"in": 7, "lo": 7, "hi": 9, "mask": 0, "lim": 7}),
        ("edge:hi_eq_in", {"in": 9, "lo": 7, "hi": 9, "mask": M32, "lim": (-9) & M32}),
        ("edge:lo_gt_hi", {"in": 5, "lo": 9, "hi": 7, "mask": 0xF0F0F0F0, "lim": 0}),
        ("edge:full_range", {"in": 0x12345678, "lo": INT_MIN_W, "hi": INT_MAX_W, "mask": 0xFF00FF00, "lim": INT_MAX_W}),
        ("edge:lim_int_min", {"in": 5, "lo": 0, "hi": 9, "mask": 0, "lim": INT_MIN_W}),
        ("edge:in_int_min", {"in": INT_MIN_W, "lo": INT_MIN_W, "hi": 0, "mask": 0, "lim": 5}),
        ("edge:lim_zero_in_zero", {"in": 0, "lo": 0, "hi": 0, "mask": 0, "lim": 0}),
        ("edge:lim_minus_in", {"in": 1000, "lo": 0, "hi": 10, "mask": 1, "lim": (-1000) & M32}),
        ("edge:over_max", {"in": INT_MAX_W, "lo": 0, "hi": 0, "mask": 0, "lim": 1}),
    ]
    return rows


def d_phase64(rng):
    b = rng.below(16)
    w = lambda: word(rng)  # noqa: E731
    d = {"inc_lo": w(), "inc_hi": w(), "det_lo": w(), "det_hi": w(), "ph_lo": w(), "ph_hi": w()}
    tag = "rand"
    if b < 2:
        d["ph_lo"], tag = (1 << 32) - rng.between(1, max(1, d["inc_lo"])), "carry_lo"
        d["ph_lo"] &= M32
    elif b == 2:
        d["ph_lo"], tag = ((1 << 32) - d["inc_lo"]) & M32, "carry_exact"
    elif b < 5:
        d["ph_hi"], tag = M32, "wrap64"
    elif b < 7:
        d["det_lo"], tag = M32 - rng.below(16), "borrow"
    elif b == 7:
        d["inc_lo"], d["inc_hi"], tag = 0, 0, "inc_zero"
    elif b == 8:
        d["det_lo"], d["det_hi"], tag = 1, 0, "det_one"
    elif b == 9:
        d["det_lo"], d["det_hi"], tag = 0, 0, "det_zero"
    elif b < 12:
        d, tag = {k: rng.below(4) for k in d}, "small"
    return tag, d


def fixed_phase64():
    z = {"inc_lo": 0, "inc_hi": 0, "det_lo": 0, "det_hi": 0, "ph_lo": 0, "ph_hi": 0}
    return [
        ("edge:zero", dict(z)),
        ("edge:carry_exact", {**z, "inc_lo": 1, "ph_lo": M32}),
        ("edge:carry_hi_wrap", {**z, "inc_lo": 1, "ph_lo": M32, "ph_hi": M32}),
        ("edge:wrap64", {**z, "inc_hi": 1, "ph_hi": M32}),
        ("edge:p_minus_1", {**z, "det_lo": 1, "ph_lo": 0, "ph_hi": 5}),
        ("edge:borrow_all", {**z, "det_lo": 1}),
        ("edge:det_max", {**z, "det_lo": M32, "det_hi": M32, "ph_lo": 7, "ph_hi": 7}),
        ("edge:all_ones", {k: M32 for k in z}),
    ]


def d_rect_limit(rng):
    b = rng.below(32)
    x, tag = nf(rng, -10, 10), "rand"
    if b == 0:
        x, tag = 0, "in_zero"
    elif b == 1:
        x, tag = 0x80000000, "in_minus0"
    elif b == 2:
        x, tag = pick(rng, INVALID[1:]), "in_invalid"
    ax = x & 0x7FFFFFFF
    c = rng.below(16)
    if c < 8 or ax in (0, ) or ax >= 0x7F800000 or ax < 0x00800000:
        ceil = nf(rng, -10, 10, 0)
    elif c < 10:
        ceil, tag = ax, tag + "+ceil_eq"
    elif c < 12:
        ceil, tag = bump(ax, pick(rng, (1, -1))), tag + "+ceil_ulp"
    elif c == 12:
        ceil, tag = 0, tag + "+ceil_zero"
    elif c == 13:
        ceil, tag = nf(rng, -10, 10, 1), tag + "+ceil_neg"
    else:
        ceil = nf(rng, -10, 10, 0)
    e = rng.below(16)
    decay = nf(rng, -8, -1, 0)
    if e == 0:
        decay, tag = nf(rng, -8, -1, 1), tag + "+decay_neg"
    elif e == 1:
        decay, tag = nf(rng, 0, 2, 0), tag + "+decay_gt1"
    f = rng.below(16)
    env = nf(rng, -10, 10, 0)
    if f < 2:
        env, tag = 0, tag + "+env_zero"
    elif f < 4 and 0x00800000 <= ax < 0x7F800000:
        env, tag = ax, tag + "+env_eq"
    elif f == 4:
        env, tag = nf(rng, -126, -119, 0), tag + "+env_tiny"
    return tag, {"in": x, "ceil": ceil, "decay": decay, "env": env}


def fixed_rect_limit():
    one, two = ONE, 0x40000000
    return [
        ("edge:pos_below", {"in": HALF, "ceil": one, "decay": HALF, "env": 0}),
        ("edge:pos_above", {"in": two, "ceil": one, "decay": HALF, "env": 0}),
        ("edge:neg_above", {"in": 0xC0000000, "ceil": one, "decay": HALF, "env": two}),
        ("edge:neg_below", {"in": 0xBF000000, "ceil": one, "decay": HALF, "env": 0x40800000}),
        ("edge:ceil_eq_abs", {"in": 0xBFC00000, "ceil": 0x3FC00000, "decay": HALF, "env": 0x3FC00000}),
        ("edge:ceil_abs_plus_ulp", {"in": 0xBFC00000, "ceil": 0x3FC00001, "decay": HALF, "env": 0}),
        ("edge:env_eq_abs", {"in": 0x3FC00000, "ceil": two, "decay": one, "env": 0x3FC00000}),
        ("edge:in_plus0", {"in": 0, "ceil": one, "decay": HALF, "env": one}),
        ("edge:in_plus0_env0", {"in": 0, "ceil": one, "decay": HALF, "env": 0}),
        ("edge:in_minus0", {"in": 0x80000000, "ceil": one, "decay": HALF, "env": one}),
        ("edge:ceil_zero_neg_in", {"in": 0xBF800000, "ceil": 0, "decay": HALF, "env": 0}),
        ("edge:ceil_zero_pos_in", {"in": one, "ceil": 0, "decay": HALF, "env": 0}),
        ("edge:ceil_neg", {"in": one, "ceil": 0xBF000000, "decay": HALF, "env": 0}),
        ("edge:env0_decay_neg", {"in": one, "ceil": one, "decay": 0xBF000000, "env": 0}),
        ("edge:env_tiny", {"in": one, "ceil": one, "decay": 0x3E800000, "env": 0x00800000}),
        ("edge:in_nan", {"in": 0x7FC00000, "ceil": one, "decay": HALF, "env": 0}),
    ]


Q_TIE_IN = (0x3F000000, 0x3FC00000, 0x40200000, 0xC0200000, 0xBF000000, 0xBF800000, 0x40400000, 0xBFC00000,
            0x3F400000, 0xBF400000, 0x40600000, 0xC0600000, 0x40900000)
Q_SH_EDGES = (-128, 127, 128, -129, -1, 1)


def d_quant(rng):
    b = rng.below(16)
    steps = nf(rng, 0, 16, 0)
    if b < 4:
        x, steps, tag = pick(rng, Q_TIE_IN), ONE, "tie_list"
    elif b < 10:
        x, tag = nf(rng, -8, 8), "rand"
    elif b == 10:
        x, tag = 0, "in_zero"
    elif b == 11:
        x, steps, tag = nf(rng, 14, 17), nf(rng, 13, 15, 0), "big"
    elif b == 12:
        x, tag = nf(rng, -8, 8), "steps_neg"
        steps |= SIGN
    elif b == 13:
        x, steps, tag = nf(rng, -8, -1, 1), ONE, "neg_fraction"
    else:
        x, steps, tag = coarse(rng, -3, 3), coarse(rng, 0, 4, 0), "coarse"
    c = rng.below(16)
    step = nf(rng, -12, 0, 0)
    if c == 0:
        step, tag = nf(rng, -12, 0, 1), tag + "+step_neg"
    elif c == 1:
        step, tag = 0, tag + "+step_zero"
    # knee: relative to the C code n = (int)(in * steps), computed exactly (input crafting only)
    try:
        nn = a8.s32(a8.trunc(a8.fmul(x, steps)))
        cc = max(-(1 << 24), min(1 << 24, nn))
    except a8.Rejected:
        cc = 0
    e = rng.below(16)
    if e < 4:
        knee = 0
    elif e < 6:
        knee, tag = pick(rng, (1 << 24, -(1 << 24))), tag + "+knee_2^24"
    elif e < 11:
        knee, tag = cc + rng.between(-1, 1), tag + "+knee_near_c"
    else:
        knee = rng.between(-(1 << 20), 1 << 20)
    f = rng.below(16)
    if f < 5:
        sh = 0
    elif f < 7:
        sh, tag = pick(rng, Q_SH_EDGES), tag + "+sh_edge"
    elif f < 13 and x & 0x7FFFFFFF:
        ex = ((x >> 23) & 0xFF) - 127                 # |in * 2^sh| in [1, 2^31) mostly
        sh = rng.between(max(-20, -ex), min(20, 30 - ex))
    else:
        sh = rng.between(-20, 20)
    return tag, {"in": x, "steps": steps, "step": step, "knee": knee & M32, "sh": sh & M32}


def fixed_quant():
    rows = []
    for x in Q_TIE_IN:
        rows.append((f"edge:tie_in={x:08x}", {"in": x, "steps": ONE, "step": HALF, "knee": 1 << 24, "sh": 0}))
    for k in (0, 1 << 24, (-(1 << 24)) & M32):
        rows.append((f"edge:knee={k:08x}", {"in": 0x40200000, "steps": ONE, "step": HALF, "knee": k, "sh": 2}))
    for s in Q_SH_EDGES:
        rows.append((f"edge:sh={s & M32:08x}", {"in": 0x40200000, "steps": ONE, "step": HALF, "knee": 0,
                                                "sh": s & M32}))
    rows += [
        ("edge:v_2^31-128", {"in": 0x4EFFFFFF, "steps": ONE, "step": 0x3A800000, "knee": 0, "sh": (-8) & M32}),
        ("edge:v_2^31", {"in": 0x4F000000, "steps": ONE, "step": 0x3A800000, "knee": 0, "sh": (-8) & M32}),
        ("edge:v_-2^31", {"in": 0xCF000000, "steps": ONE, "step": 0x3A800000, "knee": 0, "sh": (-8) & M32}),
        ("edge:v_-2^31+128", {"in": 0xCEFFFFFF, "steps": ONE, "step": 0x3A800000, "knee": 0, "sh": (-8) & M32}),
        ("edge:clamp_hi", {"in": 0x4C000000, "steps": ONE, "step": 0x33800000, "knee": 0, "sh": (-8) & M32}),
        ("edge:clamp_lo", {"in": 0xCC000000, "steps": ONE, "step": 0x33800000, "knee": 0, "sh": (-8) & M32}),
        ("edge:r_eq_step", {"in": ONE, "steps": ONE, "step": HALF, "knee": 0, "sh": 0}),
        ("edge:r_eq_step_knee1", {"in": ONE, "steps": ONE, "step": HALF, "knee": 1, "sh": 0}),
        ("edge:in_zero", {"in": 0, "steps": ONE, "step": HALF, "knee": (-1) & M32, "sh": 0}),
        ("edge:in_zero_step_neg", {"in": 0, "steps": ONE, "step": 0xBF000000, "knee": 0, "sh": 0}),
        ("edge:in_zero_step_zero", {"in": 0, "steps": ONE, "step": 0, "knee": (-1) & M32, "sh": 0}),
        ("edge:steps_neg", {"in": 0x40200000, "steps": 0xBF800000, "step": HALF, "knee": 0, "sh": 0}),
        ("edge:trunc_by_neg_frac", {"in": 0x40200000, "steps": ONE, "step": HALF, "knee": 0, "sh": (-4) & M32}),
        ("edge:trunc_by_neg_frac2", {"in": 0xC0200000, "steps": ONE, "step": HALF, "knee": 0, "sh": (-4) & M32}),
        ("edge:in_nan", {"in": 0x7FC00000, "steps": ONE, "step": HALF, "knee": 0, "sh": 0}),
    ]
    return rows


KNEE = ("hi", "lo", "makeup")
DRAW = {
    "clip_knee": (d_knee(KNEE), lambda: fixed_knee(KNEE)),
    "clip_knee_abs": (d_knee(KNEE), lambda: fixed_knee(KNEE)),
    "comp_knee": (d_knee(("slope", "makeup")), lambda: fixed_knee(("slope", "makeup"))),
    "biquad": (d_biquad, fixed_biquad),
    "ms_width": (d_ms_width, fixed_ms_width),
    "pow_n": (d_pow_n, fixed_pow_n),
    "smooth8": (d_smooth8, fixed_smooth8),
    "decay_nest": (d_decay_nest, fixed_decay_nest),
    "shaper2": (d_shaper2, fixed_shaper2),
    "q31_pan": (d_q31_pan, fixed_q31_pan),
    "iclamp": (d_iclamp, fixed_iclamp),
    "phase64": (d_phase64, fixed_phase64),
    "rect_limit": (d_rect_limit, fixed_rect_limit),
    "quant": (d_quant, fixed_quant),
}


# ------------------------------------------------------------------ rows

def kernel_seed(seed, index):
    return (seed ^ SEED_XOR ^ ((index + 1) * 0x9E3779B97F4A7C15)) & M64


def make_rows(name, seed, count):
    """-> (slots, in_cols, out_cols, rows); row = (tag, inputs, outcome, outputs, error)."""
    stem = a8.KERNELS[name][0]
    slots = read_abi(stem)
    in_cols, out_cols = columns(slots)
    draw, fixed = DRAW[name]
    rng = SplitMix64(kernel_seed(seed, KERNEL_NAMES.index(name)))
    rows, seen = [], set()

    def add(tag, d, strict):
        if list(d) != in_cols:
            raise AssertionError(f"{name}: input columns {list(d)} != {in_cols}")
        key = tuple(d.values())
        if key in seen:
            if strict:
                raise AssertionError(f"{name}: duplicate fixed row {tag}")
            return False
        try:
            outcome, outs, err = a8.evaluate(name, d)
        except a8.Excluded:
            if strict:
                raise AssertionError(f"{name}: fixed row {tag} is C undefined behaviour")
            return False
        if outs is not None and set(outs) != set(out_cols):
            raise AssertionError(f"{name}: output columns {list(outs)} != {out_cols}")
        seen.add(key)
        rows.append((tag, d, outcome, outs, err))
        return True

    for tag, d in fixed():
        add(tag, {k: d[k] for k in in_cols}, True)
    made = 0
    while made < count:
        tag, d = draw(rng)
        if add(tag, {k: d[k] for k in in_cols}, False):
            made += 1
    return slots, in_cols, out_cols, rows


def render(name, seed, count):
    stem = a8.KERNELS[name][0]
    slots, in_cols, out_cols, rows = make_rows(name, seed, count)
    lines = [
        f"# {SCHEMA}",
        f"# kernel {name} c=experimental/llvm-sharc/kernels/{stem}.c abi=experimental/llvm-sharc/abi/{stem}.abi",
        f"# generator oracle/generate_a8.py seed {seed} count {count} fixed {len(rows) - count}",
    ]
    for n, k, t, addr in slots:
        lines.append(f"# slot {n} {k} {t} 0x{addr:04X}")
    lines.append("\t".join(["idx", "tag", "outcome", *in_cols, *out_cols, "error"]))
    for idx, (tag, d, outcome, outs, err) in enumerate(rows):
        ins = [f"{d[c]:08x}" for c in in_cols]
        o = [f"{outs[c]:08x}" for c in out_cols] if outs is not None else ["-"] * len(out_cols)
        lines.append("\t".join([str(idx), tag, outcome, *ins, *o, err or "-"]))
    return ("\n".join(lines) + "\n").encode("ascii")


def render_all(seed, count):
    files = {f"{k}.tsv": render(k, seed, count) for k in KERNEL_NAMES}
    man = "".join(f"{hashlib.sha256(files[f]).hexdigest()}  {f}\n" for f in sorted(files))
    files["MANIFEST.sha256"] = man.encode("ascii")
    return files


def stats(seed, count):
    out = []
    for k in KERNEL_NAMES:
        _, _, _, rows = make_rows(k, seed, count)
        cnt = {"ok": 0, "ok_or_rejected": 0, "rejected": 0}
        ties = 0
        for tag, d, outcome, _, _ in rows:
            cnt[outcome] += 1
            a8.TRACE = []
            try:
                a8.evaluate(k, d)
            finally:
                t, a8.TRACE = a8.TRACE, None
            ties += bool(t) and outcome != "rejected"
        out.append(f"{k}\trows {len(rows)}\tok {cnt['ok']}\tok_or_rejected {cnt['ok_or_rejected']}"
                   f"\trejected {cnt['rejected']}\trows_with_tie {ties}")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=21065)
    ap.add_argument("--count", type=int, default=150)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path)
    g.add_argument("--check", type=Path)
    g.add_argument("--kernel", choices=KERNEL_NAMES)
    g.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    if not (0 <= a.seed < 1 << 64) or not 1 <= a.count <= 100000:
        ap.error("seed or count out of range")
    if a.kernel:
        sys.stdout.buffer.write(render(a.kernel, a.seed, a.count))
        return 0
    if a.stats:
        sys.stdout.write(stats(a.seed, a.count))
        return 0
    files = render_all(a.seed, a.count)
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        for f, data in files.items():
            (a.out / f).write_bytes(data)
        return 0
    bad = [f for f, data in files.items() if not (a.check / f).is_file() or (a.check / f).read_bytes() != data]
    extra = sorted(p.name for p in a.check.iterdir() if p.name not in files)
    for f in bad:
        print(f"differs: {f}", file=sys.stderr)
    for f in extra:
        print(f"unexpected file: {f}", file=sys.stderr)
    return 1 if bad or extra else 0


if __name__ == "__main__":
    sys.exit(main())
