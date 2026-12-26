#!/usr/bin/env python3
"""Compare assemble_fixtures.sh results of two build routes byte for byte.
SHARC Lab original (2026-12-26). Masks only the COFF f_timdat field (bytes 4..7).
usage: compare_routes.py OUT_A OUT_B"""
import pathlib, sys
a, b = map(pathlib.Path, sys.argv[1:3])
n = bad = 0
for oa in sorted(a.glob("*.obj")):
    x, y = bytearray(oa.read_bytes()), bytearray((b / oa.name).read_bytes())
    x[4:8] = y[4:8] = b"\0\0\0\0"
    n += 1
    if x != y:
        bad += 1
        print("DIFF", oa.name)
for name in ("words.tsv", "relocs.tsv", "reject.out"):
    if (a / name).read_bytes() != (b / name).read_bytes():
        bad += 1
        print("DIFF", name)
print("objects=%d differences=%d" % (n, bad))
sys.exit(1 if bad else 0)
