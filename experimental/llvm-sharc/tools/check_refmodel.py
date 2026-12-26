#!/usr/bin/env python3
"""llvm_sharc.refmodel: the compiled kernels' IR semantics (sharc-kc
--interpret) against the independent VCV reference models
(reference-models/vcvref, lane A7) and strict binary32 recurrences.
Usage: check_refmodel.py <sharc-kc> <llvm-sharc dir> <reference-models dir>"""
import os
import re
import struct
import subprocess
import sys

kc, root, refdir = sys.argv[1:4]
sys.path.insert(0, os.path.abspath(refdir))
from vcvref.attenuverter import attenuvert  # noqa: E402
from vcvref.binary32 import phase_after  # noqa: E402
from vcvref.common import f32_bits, to_f32  # noqa: E402
from vcvref.mixer import mix6  # noqa: E402

fails = 0


def run(kernel, sets, samples=1):
    cmd = [kc, os.path.join(root, "kernels", kernel + ".ll"), "--abi", os.path.join(root, "abi", kernel + ".abi"),
           "--interpret", "--samples", str(samples)]
    for k, v in sets.items():
        cmd += ["--set", f"{k}=0x{f32_bits(v)}" if isinstance(v, float) else f"{k}={v}"]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.splitlines()
    rows = []
    for line in out:
        if "OUT-OF-DOMAIN" in line:
            raise SystemExit(f"FAIL: vector left the domain: {line}")
        rows.append({m.group(1): m.group(2) for m in re.finditer(r"(\w+)=([0-9a-f]{8})", line)})
    return rows


def check(name, got_hex, want):
    global fails
    want_hex = f32_bits(want)
    ok = got_hex == want_hex
    print(f"{'ok  ' if ok else 'FAIL'} {name}: kernel {got_hex} reference {want_hex} ({want!r})")
    fails += not ok


dyadic = [0.5, -0.75, 1.25, 3.0, -2.5, 0.125, 4.75, -0.0625]
for x in dyadic:
    for g in (1.0, -1.0, 0.5, -0.25, 0.75):
        check(f"attenuverter x={x} att={g}", run("attenuverter", {"in": x, "att": g})[0]["out"], to_f32(attenuvert([x], g)[0]))
for a, b, lv in [(0.5, 0.25, 1.0), (-1.5, 3.25, 0.5), (2.0, -0.125, 0.75), (4.5, 4.5, 0.25)]:
    want = mix6([[a], [b], None, None, None, None], level=lv)[0]
    check(f"mixer2 a={a} b={b} level={lv}", run("mixer2", {"a": a, "b": b, "level": lv})[0]["out"], to_f32(want))

# Phase accumulator: 440 Hz at 48 kHz for 1000 samples, binary32 recurrence
# of vcvref.binary32.phase_after (wrap by subtracting 1 when p >= 1).
sr, freq, n = 48000.0, 440.0, 1000
dp = to_f32(to_f32(freq) * to_f32(1.0 / sr))
p_ref, wraps = phase_after(n / sr, freq, sr)
rows = run("phase_acc", {"dp": dp, "phase": 0.0}, samples=n)
check(f"phase_acc {n} samples ({wraps} wraps)", rows[-1]["phase"], p_ref)
# First sample starts from phase 0: 0 + dp is an exact non-zero sum.

# One-pole low-pass: y += k*(x - y), strict binary32 per operation.
k, y = to_f32(0.1), 0.0
xs = [1.0] * 40
rows = run("onepole", {"x": 1.0, "k": k, "y1": 0.5}, samples=40)
y = 0.5
for i, x in enumerate(xs):
    y = to_f32(y + to_f32(k * to_f32(x - y)))
check("onepole step response, 40 samples", rows[-1]["y1"], y)

# Multiply-add without contraction: (a*b) rounds before the add.
a = 1.0 + 2.0 ** -12
c = -1.0
sep = to_f32(to_f32(a * a) + c)
fused = to_f32(a * a + c)  # what an FMA would return
check("muladd keeps two roundings", run("muladd", {"a": a, "b": a, "c": c})[0]["out"], sep)
if f32_bits(sep) == f32_bits(fused):
    print("FAIL: muladd discriminating vector does not discriminate")
    fails += 1
else:
    print(f"ok   muladd: fused result {f32_bits(fused)} differs, so contraction would be detected")

sys.exit(1 if fails else 0)
