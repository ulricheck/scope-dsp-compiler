# SPDX-License-Identifier: GPL-2.0-or-later
"""Studio T3 rounds 1 and 2 replayed on contract v0.12 (CTest integration.studio.t3.replay_v12; D-039 acceptance).

Usage: replay_t3_v12.py ROOT LAB_ASM LAB_MODULE_ENCODE V11PROBE V12PROBE WORK

- Rebuilds the T3 round 1 and round 2 probe modules, unpinned, with build_kit.py (the same sources and
  writer as the kits that ran).
- Runs every row of both observed tables through its module on lab::v12 at the card's MODE1 0x000014FC
  (v11run.ModuleRunner: lab loader, DSP 3, two samples with I7 = 0 and 1).
- Compares both halves of every output with the measured words.

Required:
- Every row is reproduced (status ok, all outputs equal), except:
  - ENV: in the t3_dagc rows whose premodify read lies outside the probe's marker buffer, output 2 is an
    environment word (HARDWARE-VALIDATION T3 round 2); it is not compared.
  - STILL_OUT: rows whose module still uses a form v0.12 does not lift; these must stay unsupported_*.
- lab::v11 (V11PROBE) must reject at least one row of every lifted case, so the replay shows what v0.12
  added. The count is printed.
"""
import os
import shutil
import subprocess
import sys

root, labasm, encode, p11, p12, work = sys.argv[1:7]
MODE1 = 0x000014FC
ENV = {("t3_dagc.dsp", "wrap_down"): {2}, ("t3_dagc.dsp", "wrap_mm3"): {2}, ("t3_dagc.dsp", "wrap8"): {2}}
STILL_OUT = {("t3_fix.dsp", "prod_pos_m0"): "a -0 operand (b = 0x80000000) is outside N0_40"}
TABLES = [("t3", "t3-20261228-224105.tsv"), ("t3r2", "t3r2-20261229-094758.tsv")]
LIFT_HV = ("HV-shcount", "HV-shfill", "HV-rot", "HV-bitneg", "HV-fd", "HV-fix40edge", "HV-truncneg", "zero-sign",
           "HV-prec", "HV-circ", "HV-imm6wrap")

shutil.rmtree(work, ignore_errors=True)
os.makedirs(work)
sys.path.insert(0, os.path.join(root, "integration/studio_kit"))
from v11run import ModuleRunner  # noqa: E402

kits = {}
for d, _ in TABLES:
    out = os.path.join(work, "kit-" + d)
    subprocess.run([sys.executable, "-B", os.path.join(root, "integration/studio_kit/build_kit.py"), root, labasm, encode, p11,
                    "-", out, "--t3", p11, d], check=True, stdout=subprocess.DEVNULL)
    kits[d] = os.path.join(out, "sharc-lab-studio-kit-" + d, "modules")
r11 = ModuleRunner(root, p11, os.path.join(work, "v11"))
r12 = ModuleRunner(root, p12, os.path.join(work, "v12"))

fails, n, same, newly, still = [], 0, 0, {}, 0
for d, t in TABLES:
    for line in open(os.path.join(root, "integration/studio_kit/observed", t)):
        if line.startswith("#"):
            continue
        mod, tag, hv, ins, got, _ = line.rstrip("\n").split("\t")
        ins = [int(v, 16) for v in ins.split(",")]
        got = [[int(h, 16) for h in g.split("/")] for g in got.split(";")]
        path = os.path.join(kits[d], mod)
        s12, o12 = r12.run(path, ins, MODE1)
        s11, _ = r11.run(path, ins, MODE1)
        n += 1
        key = (mod, tag)
        if key in STILL_OUT:
            if s12 == "ok":
                fails.append("%s %s: expected still unsupported (%s), v12 ok" % (mod, tag, STILL_OUT[key]))
            still += 1
            continue
        if s12 != "ok":
            fails.append("%s %s (%s): v12 %s" % (mod, tag, hv, s12))
            continue
        skip = ENV.get(key, set())
        bad = [j for j, (a, b) in enumerate(zip(o12, got)) if j not in skip and a != b]
        if bad or len(o12) != len(got):
            fails.append("%s %s (%s): outputs %s differ: v12 %s, card %s" % (mod, tag, hv, bad, o12, got))
            continue
        same += 1
        if s11 != "ok":
            for h in LIFT_HV:
                if h in hv:
                    newly[h] = newly.get(h, 0) + 1
print("t3 replay on lab::v12 at MODE1 %08x: %d rows, %d reproduced, %d still outside v0.12 as declared" % (MODE1, n, same, still))
print("  rows v0.11 rejected that v0.12 reproduces, by item: %s" % ", ".join("%s %d" % (h, newly.get(h, 0)) for h in LIFT_HV))
for h in LIFT_HV:
    if not newly.get(h):
        fails.append("no row of %s is newly supported by v0.12" % h)
for f in fails:
    print("FAIL " + f)
sys.exit(1 if fails else 0)
