"""integration.studio.t3r4.condl_v13 (D-043): the round 4 conditional Type 3 probe replayed on lab::v13.

Usage: t3r4_condl.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE V11PROBE V13PROBE OBSERVED.tsv WORK [--contract 14]

With --contract 14 (D-044) the probe given as V13PROBE is integration/v14probe and the run is on lab::v14.

Builds the round 4 kit from the committed sources (build_kit.py --t3 V11PROBE t3r4). It checks that t4_condl and
the t3_fix control are byte-identical to the modules the card ran: the draft kit's hashes are below, and the
observed rows come from that draft run (observed/t3r4draft-*.tsv). Each row then runs through the whole linked
module on lab::v13 (v11run.ModuleRunner over integration/v13probe), for the halves I7 = 0 and 1, from the
measured MODE1 0x000014FC. Every output word of both halves must equal the card's.

t4_condl (HV-condL, DOMAIN_V13 B3): IF EQ load and IF GE store through I1 with L1 = 4, B1 = the private buffer.
The rows separate the readings: no access and no postmodify when false (gt_wrap, lt_off3), circular wrap of the
postmodify when true (eq_wrap, gt_wrap), and the in-code clamps of offset and modifier (clamp_*).
Guard against a vacuous match: the card's own words for lt_off3 (both conditions false) must show the buffer
100..104 untouched and I1 still at offset 3 after both ops.
"""
import hashlib
import os
import shutil
import subprocess
import sys

root, labasm, encode, v10, v11, v13, obs, work = sys.argv[1:9]
CONTRACT = sys.argv[sys.argv.index("--contract") + 1] if "--contract" in sys.argv else "13"
NAME = f"integration.studio.t3r4.condl_v{CONTRACT}"
RAN = {  # sha256 of the linked modules in the draft kit the card ran (results 20261229-173218)
    "t4_condl.dsp": "c8ee8b3108b1bf88750d45be60cc8912c243ca43b6a645ce0ff31bab22fbe4ec",
    "t3_fix.dsp": "89e7e5da7b46ea35cebd99364da135c67f8fee870af70770b42120f9e1149322",
}
MODE1 = 0x000014FC
sys.path.insert(0, os.path.join(root, "integration"))
sys.path.insert(0, os.path.join(root, "integration/studio_kit"))
from v11run import ModuleRunner  # noqa: E402

shutil.rmtree(work, ignore_errors=True)
os.makedirs(work)
subprocess.run([sys.executable, "-B", os.path.join(root, "integration/studio_kit/build_kit.py"), root, labasm, encode, v10,
                "-", os.path.join(work, "kit"), "--t3", v11, "t3r4"], check=True, stdout=subprocess.DEVNULL)
mods = os.path.join(work, "kit", "sharc-lab-studio-kit-t3r4", "modules")
fail = []
for m, h in RAN.items():
    got = hashlib.sha256(open(os.path.join(mods, m), "rb").read()).hexdigest()
    if got != h:
        fail.append(f"{m}: rebuilt module {got[:12]} is not the module the card ran ({h[:12]})")

mr = ModuleRunner(root, v13, os.path.join(work, "run"))
rows = 0
for line in open(obs):
    if line.startswith("#"):
        continue
    mod, tag, hv, ins, got, _ = line.rstrip("\n").split("\t")
    if mod not in RAN:
        continue
    card = [[int(h, 16) for h in g.split("/")] for g in got.split(";")]
    st, out = mr.run(os.path.join(mods, mod), [int(x, 16) for x in ins.split(",")], MODE1)
    rows += 1
    if out is None:
        fail.append(f"{mod} {tag}: lab::v{CONTRACT} {st}")
    elif out != card:
        fail.append(f"{mod} {tag}: card {card} lab::v{CONTRACT} {out}")
    else:
        print(f"{mod} {tag}: equal ({hv})")

# The rows must distinguish the B3 semantics from 'condition ignored': with both conditions always true the false
# rows (gt_wrap: load false; lt_off3: both false) give other words. Checked on the card's words alone.
words = {l.split("\t")[1]: l.split("\t")[4] for l in open(obs) if l.startswith("t4_condl.dsp\t")}
lt = [int(g.split("/")[0], 16) for g in words.get("lt_off3", "").split(";")] if "lt_off3" in words else []
if not lt or lt[3:8] != [100, 101, 102, 103, 104] or lt[1] != 3 or lt[2] != 3:
    fail.append("lt_off3: the card's words do not show 'no access, no postmodify' for two false conditions")
if rows != 11:
    fail.append(f"{rows} rows replayed, 11 expected (t3_fix 2, t4_condl 9)")
for f in fail:
    print("FAIL " + f)
print(f"{NAME}: {rows} rows, " + ("FAIL" if fail else "PASS"))
sys.exit(1 if fail else 0)
