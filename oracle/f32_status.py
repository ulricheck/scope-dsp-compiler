#!/usr/bin/env python3
"""Expected multiplier status for the G1 binary32 vectors (contract v0.2 mul_f32).

Usage: python3 oracle/f32_status.py --seed 21065 --count 1024 > f32status.json

Rows [x, gain, expected, status] are exactly the lab.gain.v1 rows of
`generate.py --seed S --count N` (same order) plus a status byte. Per
include/lab/DOMAIN_V2.md (mul_f32), starting from all-clear status:
MN = sign bit of the result (+0 -> 0); MV = MU = MI = 0; sticky bits stay 0.
Status bitmask: mn=01 mv=02 mu=04 mi=08 mos=10 mvs=20 mus=40 mis=80.
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import f32exact as fx  # noqa: E402
import generate as g1  # noqa: E402
import ssfr_exact as sx  # noqa: E402


def status_for(row):
    """row = [x, gain, expected] hex; re-checks the product exactly, returns status."""
    fx.check_row(row)
    y = fx.parse_hex(row[2])
    return sx.MN if (y >> 31) & 1 else 0


def rows(seed, count):
    return [r + [sx.fmt_status(status_for(r))] for r in g1.generate(seed, count)]


def render(rs):
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rs)
    return '{"schema":"lab.f32status.v1","mode":"synthetic-f32","rows":[\n' + body + "]}\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--count", type=int, required=True)
    a = p.parse_args(argv)
    try:
        text = render(rows(a.seed, a.count))
    except ValueError as e:
        p.error(str(e))
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
