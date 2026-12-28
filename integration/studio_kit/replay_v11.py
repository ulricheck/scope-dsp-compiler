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
sys.path.insert(0, os.path.join(root, "integration"))
from g3v10 import Probe  # noqa: E402  (line protocol; the v11 probe speaks the same plus MODE1/X<k>)

shutil.rmtree(work, ignore_errors=True)
os.makedirs(work)
subprocess.run([sys.executable, "-B", os.path.join(root, "integration/studio_kit/build_kit.py"), root, labasm, encode, probe,
                os.path.join(root, "../sharc-lab-external/studio/fork/tools"), os.path.join(work, "kit")],
               check=True, stdout=subprocess.DEVNULL)
kit = os.path.join(work, "kit", "sharc-lab-studio-kit")
pr = Probe(probe)
RET, NULL, VAL = 0x8192, 0xC514, 0xD800
images = {}


def image(mod, nin):
    if mod not in images:
        a = [sys.executable, "-B", os.path.join(root, "module/loader/link_image.py"), os.path.join(kit, "modules", mod),
             "--dsp", "3", "--loader", "reimpl", "--work", os.path.join(work, mod)]
        os.makedirs(os.path.join(work, mod), exist_ok=True)
        for i in range(nin):
            a += ["--input", "input%d=%#x" % (i, VAL + 2 * i)]
        images[mod] = json.loads(subprocess.run(a, capture_output=True, text=True, check=True).stdout)
    return images[mod]


def run(mod, ins, mode1):
    img = image(mod, len(ins))
    pm = int(img["seg_sync"]["base"], 16)
    dm = {int(img["seg_mod"]["base"], 16) + j: int(w, 16) for j, w in enumerate(img["seg_mod"]["words"])}
    for i, v in enumerate(ins):
        dm[VAL + 2 * i] = dm[VAL + 2 * i + 1] = v
    if img.get("private") and img["private"].get("base"):
        pass  # T2 kernels are stateless (no private words)
    for i7 in (0, 1):
        t = ["pc=%x stop=%x max=100000 MODE1=%08x I7=%x L7=0 pm:%x=000000000000 region:c000:dfff:rw" % (pm, RET, mode1, i7, RET)]
        t += ["pm:%x=%s" % (pm + a, w) for a, w in enumerate(img["seg_sync"]["words"])]
        t += ["dm:%x=%x" % (a, v) for a, v in dm.items()]
        head, kv = pr.state("run " + " ".join(t))
        if head["S"] != "ok":
            return head["S"], None
        dm.update({int(k[3:], 16): v for k, v in kv.items() if k.startswith("dm:")})
    outs = [int(img["outputs"]["_out%d" % j], 16) for j in range(len(img["outputs"]))]
    return "ok", [[dm.get(s, 0), dm.get(s + 1, 0)] for s in outs]


rows = []
for line in open(obs):
    if line.startswith("#"):
        continue
    m, tag, src, ins, want, got, ok = line.rstrip("\n").split("\t")
    rows.append((m, tag, [int(x, 16) for x in ins.split(",")], [[int(y, 16) for y in g.split("/")] for g in got.split(";")], ok == "1"))
fails = []
eq0 = eq1 = rej = 0
judged_ok = sum(r[4] for r in rows)
for m, tag, ins, got, ok in rows:
    s0, o0 = run(m, ins, 0x00000000)
    s1, o1 = run(m, ins, 0x00010000)
    st, _ = run(m, ins, 0x00008000)
    if s0 == "ok" and o0 == got:
        eq0 += 1
    else:
        fails.append("RND32=0 %s %s: %s %s, hardware %s" % (m, tag, s0, o0, got))
    if s1 == "ok" and o1 == got:
        eq1 += 1
        if not ok:
            fails.append("RND32=1 reproduces a row the kit judged unequal: %s %s" % (m, tag))
    elif ok:
        fails.append("RND32=1 misses a row the kit judged equal: %s %s" % (m, tag))
    rej += st == "unsupported_state"
print("rows %d: MODE1=00000000 reproduces %d; MODE1=00010000 reproduces %d (kit judged %d equal); TRUNC=1 rejected %d"
      % (len(rows), eq0, eq1, judged_ok, rej))
for f in fails[:30]:
    print("FAIL", f)
ok_all = eq0 == len(rows) and eq1 == judged_ok and rej == len(rows) and not fails
sys.exit(0 if ok_all else 1)
