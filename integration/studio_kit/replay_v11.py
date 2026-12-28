"""Studio T2 replay on contract v0.11 (CTest integration.studio.t2.replay_v11; D-033 acceptance).

Usage: replay_v11.py ROOT LAB_ASM LAB_MODULE_ENCODE V11PROBE OBSERVED.tsv WORK

Builds the kit's 17 T2 modules exactly as build_kit.py does (same sources, same writer). Each observed row
is run on lab::v11 through the module as the card ran it:
- the module is relocated by the lab loader (module/loader/link_image.py, reimpl) at DSP 3, first fit on the
  lab OS stub (placement does not change the arithmetic; T0 checked relocation at the real placement);
- input pads point at 2-word value slots holding the measured input words (pulsard `set` writes both
  halves);
- two samples run, with I7 = 0 and then 1, from MODE1 = M;
- both halves of each output slot are compared with the measured words.

Required:
- M = 0x00000000 (RND32 = 0, finding R1) reproduces all 136 rows;
- M = 0x00010000 (the v0.10 assumption) reproduces exactly the 103 rows the kit judged equal on hardware.
  This shows that the replay machinery is the one that produced the kit's expectations.
- Negative control: M = 0x00008000 (TRUNC = 1, a required-0 bit) must be unsupported_state for every
  row.
"""
import json
import os
import shutil
import subprocess
import sys

root, labasm, encode, probe, obs, work = sys.argv[1:7]
T2B = "--t2b" in sys.argv[7:]  # obs is a T2b result: rebuild the T2b kit (build_kit.py --t2b)
MEASURED = 0x000014FC  # MODE1 read on the card by the T2b mode1 step (observed/mode1-20261228-205414.tsv)
sys.path.insert(0, os.path.join(root, "integration"))

shutil.rmtree(work, ignore_errors=True)
os.makedirs(work)
subprocess.run([sys.executable, "-B", os.path.join(root, "integration/studio_kit/build_kit.py"), root, labasm, encode, probe,
                os.path.join(os.environ.get("LAB_SNDPULSAR_FORK_DIR") or os.path.join(root, "../sharc-lab-external/studio/fork-739a2a6"), "tools"), os.path.join(work, "kit")]
               + (["--t2b", probe] if T2B else []),
               check=True, stdout=subprocess.DEVNULL)
kit = os.path.join(work, "kit", "sharc-lab-studio-kit-t2b" if T2B else "sharc-lab-studio-kit")
sys.path.insert(0, os.path.join(root, "integration/studio_kit"))
from v11run import ModuleRunner  # noqa: E402

mr = ModuleRunner(root, probe, work)


def run(mod, ins, mode1):
    return mr.run(os.path.join(kit, "modules", mod), ins, mode1)


rows = []
for line in open(obs):
    if line.startswith("#"):
        continue
    m, tag, src, ins, want, got, ok = line.rstrip("\n").split("\t")
    rows.append((m, tag, [int(x, 16) for x in ins.split(",")], [[int(y, 16) for y in g.split("/")] for g in got.split(";")],
                 ok == "1", "modes differ" in src))
fails = []
eq0 = eq1 = rej = eqm = 0
judged_ok = sum(r[4] for r in rows)
for m, tag, ins, got, ok, differ in rows:
    sm, om = run(m, ins, MEASURED)
    eqm += sm == "ok" and om == got
    s0, o0 = run(m, ins, 0x00000000)
    s1, o1 = run(m, ins, 0x00010000)
    st, _ = run(m, ins, 0x00008000)
    if s0 == "ok" and o0 == got:
        eq0 += 1
    else:
        fails.append("RND32=0 %s %s: %s %s, hardware %s" % (m, tag, s0, o0, got))
    same1 = s1 == "ok" and o1 == got
    eq1 += same1
    if T2B:  # rows were predicted at RND32 = 0; RND32 = 1 must miss exactly the rows marked "modes differ"
        if same1 == differ:
            fails.append("RND32=1 %s a row %smarked modes differ: %s %s" % ("reproduces" if same1 else "misses", "" if differ else "not ", m, tag))
    elif same1 and not ok:
        fails.append("RND32=1 reproduces a row the kit judged unequal: %s %s" % (m, tag))
    elif ok and not same1:
        fails.append("RND32=1 misses a row the kit judged equal: %s %s" % (m, tag))
    rej += st == "unsupported_state"
print("rows %d: MODE1=00000000 reproduces %d; measured MODE1=%08x reproduces %d; MODE1=00010000 reproduces %d "
      "(kit judged %d equal, %d marked modes differ); TRUNC=1 rejected %d"
      % (len(rows), eq0, MEASURED, eqm, eq1, judged_ok, sum(r[5] for r in rows), rej))
for f in fails[:30]:
    print("FAIL", f)
ok_all = eq0 == eqm == len(rows) and (T2B or eq1 == judged_ok) and rej == len(rows) and not fails
sys.exit(0 if ok_all else 1)
