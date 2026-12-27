"""oracle.a8.mutation: mutation sensitivity of the A8 kernel oracle.

Each mutation is one small replacement in a scratch copy of a8_exact.py (the
C-semantics model) or generate_a8.py (the row writer), in a temporary
directory; the committed files are never modified. A model mutation is
caught when (1) the mutated model disagrees with the second method
(tests/a8_second.py) on at least one committed row and (2) the mutated
generator no longer reproduces the committed TSV bytes of the kernels it
touches. A generator mutation is caught by (2).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from common_a8 import A8_DIR, COUNT, ORACLE, ROOT, SEED

TESTS = Path(__file__).resolve().parent
# name -> (file, old, new, kernels)
MUTATIONS = {
    "clip_knee_else_uses_hi": ("a8_exact.py", "fmul(x, sl))", "fmul(x, sh))", ("clip_knee", "clip_knee_abs")),
    "clip_knee_compare_flipped": ("a8_exact.py", "    if fgt(x, t):\n        return", "    if flt(x, t):\n        return",
                                  ("clip_knee",)),
    "comp_knee_arm_not_probed": ("a8_exact.py", "y, arms = x, [then_]", "y, arms = x, []", ("comp_knee",)),
    "biquad_reassociated": ("a8_exact.py",
                            "fadd(fadd(fmul(i[\"b0\"], x), fmul(i[\"b1\"], xa)), fsub(fmul(i[\"b2\"], xb), fmul(i[\"a1\"], ya)))",
                            "fadd(fmul(i[\"b0\"], x), fadd(fmul(i[\"b1\"], xa), fsub(fmul(i[\"b2\"], xb), fmul(i[\"a1\"], ya))))",
                            ("biquad",)),
    "biquad_state_shift": ("a8_exact.py", "\"x2'\": xa", "\"x2'\": xb", ("biquad",)),
    "ms_width_or_swapped": ("a8_exact.py", "\"or\": fsub(mg, sg)", "\"or\": fsub(sg, mg)", ("ms_width",)),
    "pow_n_guard_65534": ("a8_exact.py", "if 1 <= k <= 65535:", "if 1 <= k <= 65534:", ("pow_n",)),
    "smooth8_seven_steps": ("a8_exact.py", "for _ in range(8):", "for _ in range(7):", ("smooth8",)),
    "decay_nest_inner_two": ("a8_exact.py", "for _ in range(3):", "for _ in range(2):", ("decay_nest",)),
    "shaper2_reassociated": ("a8_exact.py", "fmul(x, fmul(k, k))", "fmul(fmul(x, k), k)", ("shaper2",)),
    "q31_pan_float_rn": ("a8_exact.py", "v = float_by(i[\"in\"], NEG31)",
                         "v = v3.rn(Fraction(s32(i[\"in\"]), 1 << 31)) if i[\"in\"] else 0", ("q31_pan",)),
    "q31_pan_fix_scale_30": ("a8_exact.py", "POS31 = 31", "POS31 = 30", ("q31_pan",)),
    "q31_pan_no_negated_scale": ("a8_exact.py", "(0 - s) & M32", "s", ("q31_pan",)),
    "iclamp_mask_inverted": ("a8_exact.py", "(x & ~m)", "(x & m)", ("iclamp",)),
    "iclamp_sel_ge": ("a8_exact.py", "(m if x > lim else d)", "(m if x >= lim else d)", ("iclamp",)),
    "iclamp_unsigned": ("a8_exact.py", "x, lo, hi, m, lim = (s32(i[k])", "x, lo, hi, m, lim = ((i[k])",
                        ("iclamp",)),
    "phase64_no_carry": ("a8_exact.py", "p = (p + inc) % (1 << 64)",
                         "p = (((p + inc) & M32) | ((((p >> 32) + (inc >> 32)) & M32) << 32))", ("phase64",)),
    "phase64_det_added": ("a8_exact.py", "p2 = (p - det) % (1 << 64)", "p2 = (p + det) % (1 << 64)", ("phase64",)),
    "rect_limit_neg_not_probed": ("a8_exact.py", "out, arms = lv, [lambda: fneg(lv)]", "out, arms = lv, []",
                                  ("rect_limit",)),
    "rect_limit_env_min": ("a8_exact.py", "env = fmax(a,", "env = fmin(a,", ("rect_limit",)),
    "quant_fptosi_as_fix": ("a8_exact.py", "n = trunc(x)", "n = fix(x)", ("quant",)),
    "quant_clamp_2^24-1": ("a8_exact.py", "QCLAMP = 1 << 24", "QCLAMP = (1 << 24) - 1", ("quant",)),
    "quant_soft_constant": ("a8_exact.py", "F075 = 0x3F400000", "F075 = 0x3F000000", ("quant",)),
    "quant_knee_ge": ("a8_exact.py", "if c > s32(i[\"knee\"]):", "if c >= s32(i[\"knee\"]):", ("quant",)),
    "arms_ignored": ("a8_exact.py", "    for arm in arms:", "    for arm in []:",
                     ("comp_knee", "rect_limit", "quant")),
    "gen_out_columns_reversed": ("generate_a8.py", "for c in out_cols] if outs", "for c in out_cols[::-1]] if outs",
                                 ("biquad",)),
    "gen_fixed_rows_dropped": ("generate_a8.py", "    for tag, d in fixed():\n", "    for tag, d in fixed()[1:]:\n",
                               ("phase64",)),
}

DRIVER = r"""
import json, sys
sys.dont_write_bytecode = True
oracle, tests, a8dir, seed, count = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
kernels = sys.argv[6].split(",")
sys.path[:0] = [oracle, tests]
import generate_a8 as g, a8_exact as a8, a8_second as s2
from common_a8 import load, io_columns
res = {"bytes_differ": [], "disagree": 0}
for k in kernels:
    try:
        same = g.render(k, seed, count) == open(f"{a8dir}/{k}.tsv", "rb").read()
    except Exception as e:                  # the generator's own assertions fired
        same = False
        res.setdefault("generator_error", []).append(f"{k}: {type(e).__name__}")
    if not same:
        res["bytes_differ"].append(k)
    comments, _, rows = load(k, a8dir)
    ins, outs = io_columns(comments)
    for r in rows:
        d = {c: int(r[c], 16) for c in ins}
        try:
            o, v, _ = a8.evaluate(k, d)
        except Exception:
            res["disagree"] += 1
            continue
        o2, v2 = s2.evaluate(k, d)
        if o != o2 or (o != "rejected" and {c: v[c] for c in outs} != {c: v2[c] for c in outs}):
            res["disagree"] += 1
print(json.dumps(res))
"""


def run_mutant(tmp, name, spec):
    fname, old, new, kernels = spec
    work = Path(tmp) / name
    (work / "oracle").mkdir(parents=True)
    for p in ORACLE.glob("*.py"):
        shutil.copy(p, work / "oracle" / p.name)
    os.symlink(ROOT / "experimental", work / "experimental")
    target = work / "oracle" / fname
    text = target.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise AssertionError(f"{name}: pattern found {text.count(old)} times")
    target.write_text(text.replace(old, new), encoding="utf-8")
    out = subprocess.run([sys.executable, "-I", "-B", "-c", DRIVER, str(work / "oracle"), str(TESTS), str(A8_DIR),
                          str(SEED), str(COUNT), ",".join(kernels)], capture_output=True, text=True)
    if out.returncode != 0:
        raise AssertionError(f"{name}: driver crashed: {out.stderr[-400:]}")
    return json.loads(out.stdout)


class MutationA8(unittest.TestCase):
    def test_all_caught(self):
        report, missed = [], []
        with tempfile.TemporaryDirectory() as tmp:
            for name, spec in MUTATIONS.items():
                r = run_mutant(tmp, name, spec)
                model = spec[0] == "a8_exact.py"
                caught = bool(r["bytes_differ"]) and (r["disagree"] != 0 or not model)
                report.append(f"{name}: bytes_differ={r['bytes_differ']} disagree={r['disagree']}"
                              f"{' generator_error=' + str(r['generator_error']) if 'generator_error' in r else ''}"
                              f"{' CAUGHT' if caught else ' MISSED'}")
                if not caught:
                    missed.append(name)
        print("\n".join(report), file=sys.stderr)
        self.assertEqual(missed, [])


if __name__ == "__main__":
    unittest.main()
