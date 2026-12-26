#!/usr/bin/env python3
"""Deterministic exact SSFR 1.31 vectors for contract v0.2.

Usage:
  python3 oracle/generate_v2.py --seed 21065 --count 1024 --mode ssfr   > ssfr.json
  python3 oracle/generate_v2.py --seed 21065 --count 1024 --mode kernel > kernel.json

mode ssfr:   lab.ssfr.v1 / ssfr-1.31,           rows [x, y, r, status]
mode kernel: lab.gainkernel.v1 / sync-gain-1.31, rows [in, vol, out, status],
             vol in [0, 2^31-1], out = SSFR(in, vol)
Algorithm, fixed rows and domain: oracle/ORACLE.md (G3 section).
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ssfr_exact as sx  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

MODES = {
    "ssfr": ("lab.ssfr.v1", "ssfr-1.31"),
    "kernel": ("lab.gainkernel.v1", "sync-gain-1.31"),
}

# Hand-chosen rows (x, y, expected r, expected status, note). The expected
# values were worked by hand (see ORACLE.md G3) and are re-asserted against the
# model at every run. M = 2*x*y is the MR value, T = M >> 32, F = M mod 2^32.
FIXED_SSFR = [
    ("00000000", "00000000", "00000000", "00", "zero * zero"),
    ("40000000", "40000000", "20000000", "00", "0.5 * 0.5 = 0.25, F = 0"),
    ("c0000000", "40000000", "e0000000", "01", "-0.5 * 0.5 = -0.25"),
    ("40000000", "c0000000", "e0000000", "01", "0.5 * -0.5 (operand order)"),
    ("c0000000", "c0000000", "20000000", "00", "-0.5 * -0.5 = 0.25"),
    ("80000000", "7fffffff", "80000001", "01", "-1 * (2^31-1)/2^31, exact"),
    ("7fffffff", "80000000", "80000001", "01", "(2^31-1)/2^31 * -1 (operand order)"),
    ("7fffffff", "7fffffff", "7ffffffe", "00", "max positive operands: T = 2^31-2, F = 2, round down"),
    ("80000000", "80000001", "7fffffff", "00", "-1 * -(2^31-1)/2^31: largest result 2^31-1, exact"),
    ("80000001", "7fffffff", "80000002", "01", "-(max)^2: F = 2^32-2, round up toward +inf"),
    ("7fffffff", "00000003", "00000003", "00", "T = 2, F = 2^32-6: round up"),
    ("80000001", "00000003", "fffffffd", "01", "T = -3, F = 6: round down"),
    ("7fffffff", "40000001", "40000000", "00", "T = 2^30, F = 2^31-2: just below tie, round down"),
    ("80000000", "00000001", "ffffffff", "01", "-1 * 2^-31: T = -1, F = 0 (MU-adjacent, exact)"),
    ("fffffffe", "40000000", "ffffffff", "01", "-2^-30 * 0.5: T = -1, F = 0 (MU-adjacent, exact)"),
    ("00000002", "40000000", "00000001", "00", "2^-30 * 0.5: T = 1, F = 0 (just above MU region)"),
    ("12345678", "00000000", "00000000", "00", "vol = 0"),
    ("12345678", "7fffffff", "12345678", "00", "vol = 2^31-1, in < 2^30: T = in-1, round up -> in"),
]

FIXED_KERNEL = [
    ("00000000", "00000000", "00000000", "00", "zero in, vol = 0"),
    ("40000000", "40000000", "20000000", "00", "0.5 * 0.5"),
    ("c0000000", "40000000", "e0000000", "01", "-0.5 * 0.5"),
    ("80000000", "7fffffff", "80000001", "01", "in = -1, vol = 2^31-1"),
    ("7fffffff", "7fffffff", "7ffffffe", "00", "max in, max vol: round down"),
    ("12345678", "00000000", "00000000", "00", "vol = 0"),
    ("80000000", "00000000", "00000000", "00", "in = -1, vol = 0"),
    ("12345678", "7fffffff", "12345678", "00", "vol = 2^31-1, 0 < in < 2^30: round up -> in"),
    ("60000000", "7fffffff", "5fffffff", "00", "vol = 2^31-1, in > 2^30: round down -> in-1"),
    ("edcba988", "7fffffff", "edcba988", "01", "vol = 2^31-1, -2^30 < in < 0: T = in, F = 2|in| < 2^31 -> in"),
    ("7fffffff", "00000003", "00000003", "00", "round up"),
    ("80000001", "00000003", "fffffffd", "01", "round down, negative"),
    ("7fffffff", "40000001", "40000000", "00", "just below tie, round down"),
    ("80000000", "00000001", "ffffffff", "01", "MU-adjacent exact: T = -1, F = 0"),
    ("00000002", "40000000", "00000001", "00", "just above MU region, exact"),
]


def fixed_rows(mode):
    table = FIXED_SSFR if mode == "ssfr" else FIXED_KERNEL
    rows = []
    for x, y, r, st, _note in table:
        row = [x, y, r, st]
        sx.check_row(row, kernel=(mode == "kernel"))
        rows.append(row)
    if len({tuple(r[:2]) for r in rows}) != len(rows):
        raise AssertionError("fixed rows not distinct")
    return rows


# Special operand pools (category 7).
SPECIAL = [0, 1, -1, 2, -2, 3, sx.INT_MAX, sx.INT_MIN, sx.INT_MIN + 1, 1 << 30, -(1 << 30),
           (1 << 30) - 1, (1 << 30) + 1, 0x55555555, -0x55555555, 0x12345678, 0x00010000, -0x00010000]
SPECIAL_VOL = [v for v in SPECIAL if v >= 0]


def draw_uniform(rng, nonneg):
    return rng.below(1 << 31) if nonneg else rng.below(1 << 32) + sx.INT_MIN


def with_bits(rng, n):
    """Uniform magnitude with bit length exactly n (n >= 1)."""
    return (1 << (n - 1)) | rng.below(1 << (n - 1))


def draw_magnitude(rng, nonneg):
    """Operand of random bit length 0..31; -2^31 when l == 32 (signed only)."""
    l = rng.between(0, 31 if nonneg else 32)
    if l == 32:
        return sx.INT_MIN
    m = 0 if l == 0 else with_bits(rng, l)
    if not nonneg and rng.below(2):
        m = -m
    return m


def draw_near_tie(rng, a_nonneg):
    """(a, b0, b1) with 2*a*b mod 2^32 = 2^31 + 2e, 0 < |e| < 2^30, for b in {b0, b1}.

    Near the rounding boundary but never a tie. a is odd (invertible mod 2^31);
    b0 = (2^30 + e) * a^-1 mod 2^31 in [1, 2^31), so a*b0 = 2^30 + e (mod 2^31)
    and 2*a*b0 mod 2^32 = 2^31 + 2e. b1 = b0 - 2^31 has the same residue.
    """
    k = rng.between(0, 28)
    e = with_bits(rng, k + 1)                  # 2^k <= e < 2^(k+1) <= 2^29
    if rng.below(2):
        e = -e
    a = 2 * rng.below(1 << 30) + 1             # odd in [1, 2^31-1]
    if not a_nonneg and rng.below(2):
        a = -a
    b0 = ((1 << 30) + e) * pow(a, -1, 1 << 31) % (1 << 31)
    return a, b0, b0 - (1 << 31)


def draw_row(rng, kernel):
    """One candidate (x, y); kernel mode keeps y = vol in [0, 2^31-1]."""
    cat = rng.below(8)
    if cat in (0, 1):
        return draw_uniform(rng, False), draw_uniform(rng, kernel)
    if cat in (2, 3):
        return draw_magnitude(rng, False), draw_magnitude(rng, kernel)
    if cat in (4, 5):
        swap = rng.below(2)
        a, b0, b1 = draw_near_tie(rng, a_nonneg=kernel and bool(swap))
        b = b1 if rng.below(2) else b0
        if kernel:
            # vol must be nonnegative: vol = b0 (in = a, signed), or vol = a > 0 (in = b).
            return (b, a) if swap else (a, b0)
        return (b, a) if swap else (a, b)
    if cat == 6:
        # |x*y| around 2^31, i.e. M around 2^32: the MU boundary from both sides.
        lx = rng.between(1, 31)
        ly = min(31, max(1, 31 - lx + rng.between(-1, 2)))
        x, y = with_bits(rng, lx), with_bits(rng, ly)
        if rng.below(2):
            x = -x
        if not kernel and rng.below(2):
            y = -y
        return (y, x) if (not kernel and rng.below(2)) else (x, y)
    pool_y = SPECIAL_VOL if kernel else SPECIAL
    x = SPECIAL[rng.below(len(SPECIAL))] if rng.below(2) else draw_uniform(rng, False)
    y = pool_y[rng.below(len(pool_y))] if rng.below(2) else draw_uniform(rng, kernel)
    return x, y


def generate(seed, count, mode):
    if mode not in MODES:
        raise ValueError(f"mode must be one of {sorted(MODES)}")
    if isinstance(seed, bool) or not (0 <= seed <= M64):
        raise ValueError("seed must be in [0, 2^64)")
    if not (0 <= count <= MAX_COUNT):
        raise ValueError(f"count must be in [0, {MAX_COUNT}]")
    kernel = mode == "kernel"
    rows = fixed_rows(mode)
    seen = {(sx.parse_hex(r[0]), sx.parse_hex(r[1])) for r in rows}
    rng = SplitMix64(seed)
    out = []
    while len(out) < count:
        x, y = draw_row(rng, kernel)
        if (x, y) in seen or sx.classify(x, y) is not None:
            continue                    # duplicates and excluded pairs are redrawn
        seen.add((x, y))
        r, st = sx.ssfr(x, y)
        row = [sx.fmt_hex(x), sx.fmt_hex(y), sx.fmt_hex(r), sx.fmt_status(st)]
        sx.check_row(row, kernel=kernel)
        out.append(row)
    return rows + out


def render(mode, rows):
    schema, m = MODES[mode]
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows)
    return '{"schema":"' + schema + '","mode":"' + m + '","rows":[\n' + body + "]}\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--count", type=int, required=True)
    p.add_argument("--mode", choices=sorted(MODES), required=True)
    a = p.parse_args(argv)
    try:
        text = render(a.mode, generate(a.seed, a.count, a.mode))
    except ValueError as e:
        p.error(str(e))
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
