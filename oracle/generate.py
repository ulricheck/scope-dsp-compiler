#!/usr/bin/env python3
"""Deterministic exact binary32 gain vectors (lab.gain.v1, synthetic-f32).

Usage: python3 oracle/generate.py --seed 21065 --count 1024 > rows.json
Algorithm and proof of domain membership: oracle/ORACLE.md.
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import f32exact as fx  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "gain.json"
M64 = (1 << 64) - 1
MAX_COUNT = 1 << 20


class SplitMix64:
    """SplitMix64 (Steele, Lea, Flood 2014), explicit 64-bit masking."""

    def __init__(self, seed):
        self.state = seed & M64

    def next64(self):
        self.state = (self.state + 0x9E3779B97F4A7C15) & M64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M64
        return z ^ (z >> 31)

    def below(self, n):
        """Uniform integer in [0, n), bitmask rejection (no modulo bias)."""
        if n <= 0:
            raise ValueError("n must be positive")
        if n == 1:
            return 0
        k = (n - 1).bit_length()
        while True:
            v = self.next64() >> (64 - k)
            if v < n:
                return v

    def between(self, lo, hi):
        return lo + self.below(hi - lo + 1)


def fixed_rows():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if data.get("schema") != "lab.gain.v1" or data.get("mode") != "synthetic-f32" or len(data["rows"]) != 5:
        raise SystemExit("fixtures/gain.json does not match lab.gain.v1 contract")
    rows = [list(r) for r in data["rows"]]
    for r in rows:
        fx.check_row(r)
    return rows


def odd_with_bits(rng, n):
    """Uniform odd integer with bit length exactly n (n >= 1)."""
    if n == 1:
        return 1
    return (1 << (n - 1)) | (rng.below(1 << (n - 2)) << 1) | 1


def draw_product_exponent(rng):
    mode = rng.below(8)
    if mode == 0:
        return rng.between(fx.EMIN, fx.EMIN + 7)     # near min normal
    if mode == 1:
        return rng.between(fx.EMAX - 7, fx.EMAX)     # near max normal
    if mode in (2, 3):
        return rng.between(-8, 8)                    # near unity
    return rng.between(fx.EMIN, fx.EMAX)


def draw_zero_row(rng):
    """+0 * positive normal, positive normal * +0, or +0 * +0."""
    k = rng.below(3)
    pos = (rng.between(1, 254) << 23) | rng.below(1 << 23)
    if k == 0:
        return 0, pos
    if k == 1:
        return pos, 0
    return 0, 0


def draw_normal_row(rng):
    # Odd parts a, b with bit lengths la, lb; la + lb <= 25 is not enough, so
    # require bitlen(a*b) <= 24 directly (redraw b otherwise).
    la = rng.between(1, 24)
    a = odd_with_bits(rng, la)
    while True:
        lb = rng.between(1, max(1, 25 - la))
        b = odd_with_bits(rng, lb)
        if (a * b).bit_length() <= 24:
            break
    lp = (a * b).bit_length()
    c = lp - la - lb + 1                 # carry, 0 or 1
    ep = draw_product_exponent(rng)      # unbiased exponent of the product
    lo = max(fx.EMIN, ep - c - fx.EMAX)
    hi = min(fx.EMAX, ep - c - fx.EMIN)
    if rng.below(16) == 0:
        ex = (lo, hi)[rng.below(2)]      # extreme split of the exponent
    else:
        ex = rng.between(lo, hi)
    eg = ep - c - ex
    sx, sg = rng.below(2), rng.below(2)
    x = fx.Fraction(a) * fx.Fraction(2) ** (ex - (la - 1))
    g = fx.Fraction(b) * fx.Fraction(2) ** (eg - (lb - 1))
    if sx:
        x = -x
    if sg:
        g = -g
    return fx.encode_exact_normal(x), fx.encode_exact_normal(g)


def generate(seed, count):
    if not (0 <= seed <= M64):
        raise ValueError("seed must be in [0, 2^64)")
    if not (0 <= count <= MAX_COUNT):
        raise ValueError(f"count must be in [0, {MAX_COUNT}]")
    rows = fixed_rows()
    seen = {tuple(r[:2]) for r in rows}
    rng = SplitMix64(seed)
    out = []
    while len(out) < count:
        if rng.below(64) == 0:
            xb, gb = draw_zero_row(rng)
        else:
            xb, gb = draw_normal_row(rng)
        key = (fx.fmt_hex(xb), fx.fmt_hex(gb))
        if key in seen:                 # rows are distinct (x, gain) pairs
            continue
        seen.add(key)
        row = [key[0], key[1], fx.fmt_hex(fx.gain_product(xb, gb))]
        fx.check_row(row)
        out.append(row)
    return rows + out


def render(rows):
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows)
    return '{"schema":"lab.gain.v1","mode":"synthetic-f32","rows":[\n' + body + "]}\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--count", type=int, required=True)
    a = p.parse_args(argv)
    try:
        text = render(generate(a.seed, a.count))
    except ValueError as e:
        p.error(str(e))
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
