"""CTest integration.studio_kit.t3r6.guards (D-049 review S3): the round 6 builder guards stop the build.

Usage: t3r6_guards.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE FORK_TOOLS V11PROBE WORK

Runs build_kit.py --t3 ... t3r6 with a mutated copy of t3r6/rows.tsv or t3r6_model.py (test hooks
LAB_KIT_TEST_ROWS / LAB_KIT_TEST_MODEL_DIR; with them the builder never writes a kit). The unmutated copy
must pass the row checks (status 3, "no kit written"); each mutation must stop with its own message.
"""
import os
import shutil
import subprocess
import sys

root, labasm, encode, v10, fork, v11, work = sys.argv[1:8]
here = os.path.join(root, "integration/studio_kit")
if not os.path.exists(os.path.join(fork, "pulsar_modules.py")):
    print("SKIP: LAB_SNDPULSAR_FORK_DIR (read-only clone of the owner's fork, tools/) not set")
    sys.exit(77)
shutil.rmtree(work, ignore_errors=True)
os.makedirs(work)
rows = open(os.path.join(here, "t3r6/rows.tsv")).read()
model = open(os.path.join(here, "t3r6_model.py")).read()


def sub(text, old, new):
    if text.count(old) != 1:
        raise SystemExit("guard setup: %r is not unique" % old)
    return text.replace(old, new)


CASES = [
    ("control", rows, model, "no kit written"),
    ("order_dependent_hold", sub(rows, "gate_hyst\treclose\t", "gate_hyst\tambig\t0000012c,00000258,000000c8\tHV-gate (mutation)\n"
                                 "gate_hyst\treclose\t"), model, "depends on the order the pads change"),
    ("byte_tear_hold_hi", sub(rows, "gate_hyst\thold_hi\t00000164,", "gate_hyst\thold_hi\t0000012c,"), model,
     "half-written pad word"),
    ("model_gt", rows, sub(model, "n = 1 if x >= on else", "n = 1 if x > on else"), "formula"),
    ("c_row_labelled_in", sub(rows, "t6_ssfr\tc_neg_to1\td0000000,00000002\tc ", "t6_ssfr\tc_neg_to1\td0000000,00000002\tin "),
     model, "labelled in, region c"),
    ("first_c_both_pads", sub(rows, "t6_ssfr\tc_neg_to0\td0000000,00000001\t", "t6_ssfr\tc_neg_to0\t00000001,00000001\t"),
     model, "the first (c) row changes both pads"),
]
fails = 0
for name, r, m, want in CASES:
    d = os.path.join(work, name)
    os.makedirs(d)
    open(os.path.join(d, "rows.tsv"), "w").write(r)
    open(os.path.join(d, "t3r6_model.py"), "w").write(m)
    env = dict(os.environ, LAB_KIT_TEST_ROWS=os.path.join(d, "rows.tsv"), LAB_KIT_TEST_MODEL_DIR=d)
    p = subprocess.run([sys.executable, "-B", os.path.join(here, "build_kit.py"), root, labasm, encode, v10, fork,
                        os.path.join(d, "out"), "--t3", v11, "t3r6"], env=env, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip().splitlines()
    last = out[-1] if out else ""
    ok = (p.returncode == 3) if name == "control" else (p.returncode not in (0, 3))
    ok = ok and want in last and not os.path.exists(os.path.join(d, "out", "sharc-lab-studio-kit-t3r6.tar.gz"))
    fails += not ok
    print("%s %-22s rc %d: %s" % ("PASS" if ok else "FAIL", name, p.returncode, last))
sys.exit(1 if fails else 0)
