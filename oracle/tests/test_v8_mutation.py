"""oracle.v8.mutation: mutation sensitivity of the v0.8 checks.

Each mutation is a small semantic change (one or two replacements) to a
scratch copy of v8_exact.py. For each, (1) the mutated model must disagree
with the second method (v8_second) on at least one canonical row, and (2)
the mutated generator, run from the scratch copy, must fail its fixed-row
assertions or change its output bytes. The committed files are never
modified.
"""
import hashlib
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from common_v8 import ORACLE, kernel_second, outcome, rows_v8
import v8_second as s8
import generate_v8 as g8

MUTATIONS = {
    "float_rn_instead_of_rz": ("    r = rz32(v)\n", "    r = v3.rn(v)\n"),
    "fix_ties_up": ("if rem > HALF or (rem == HALF and n % 2 == 1):", "if rem >= HALF:"),
    "fix_ties_to_odd": ("if rem > HALF or (rem == HALF and n % 2 == 1):",
                        "if rem > HALF or (rem == HALF and n % 2 == 0):"),
    "trunc_toward_minus_inf": ("return math.trunc(v)", "return math.floor(v)"),
    "sub_ac_is_borrow": ("    ac = total >> 32\n", "    ac = (total >> 32) ^ sub\n"),
    "sub_ci_carry_inverted": ("    return _adder(x, y, c, st, True)", "    return _adder(x, y, 1 - c, st, True)"),
    "add_ci_ignores_carry": ("    return _adder(x, y, c, st, False)", "    return _adder(x, y, 0, st, False)"),
    "sub_av_from_add": ("exact = s32(x) + (-s32(y) - 1 if sub else s32(y)) + cin",
                        "exact = s32(x) + s32(y) + cin"),
    "aos_not_sticky": ("    return st | (B[\"aos\"] if av else 0)", "    return st"),
    "fix_af_0": ("    r = rounder(v) & M32\n    return r, float_status(st, r)",
                 "    r = rounder(v) & M32\n    return r, fixed_status(st, r)"),
    "float_af_0": ("    r = rz32(v)\n    return r, float_status(st, r)",
                   "    r = rz32(v)\n    return r, fixed_status(st, r)"),
    "fix_accepts_minus_2_31": ("if v != 0 and not MIN_NORMAL <= abs(v) < TWO31:",
                               "if v != 0 and not (MIN_NORMAL <= abs(v) < TWO31 or v == -TWO31):"),
    "fix_no_lower_bound": ("if v != 0 and not MIN_NORMAL <= abs(v) < TWO31:", "if v != 0 and not abs(v) < TWO31:"),
    "scale_bound_128": ("if not SCALE_MIN <= s <= SCALE_MAX:", "if not SCALE_MIN <= s <= SCALE_MAX + 1:"),
    "float_lower_bound_2_127": ("if not MIN_NORMAL <= abs(v) < TWO128:", "if not MIN_NORMAL / 2 <= abs(v) < TWO128:"),
    "float_upper_bound_inclusive": ("if not MIN_NORMAL <= abs(v) < TWO128:", "if not MIN_NORMAL <= abs(v) <= TWO128:"),
    "trunc_negative_fraction_accepted": ("if rounder is rz_int and -1 < v < 0:", "if False:"),
    "clip_accepts_int_min": ("if x == SIGN or y == SIGN:", "if False:"),
    "comp_i32_unsigned": ("(B[\"an\"] if s32(x) < s32(y) else 0)", "(B[\"an\"] if x < y else 0)"),
    "min_i32_unsigned": ("x if s32(x) <= s32(y) else y", "x if x <= y else y"),
    "abs_as_cleared": ("return r, float_status(st, r, v < 0)", "return r, float_status(st, r)"),
    "neg_accepts_plus_zero": ("if v3.value_n0(x) == 0:\n        raise Rejected(\"neg_zero\")",
                              "if v3.value_n0(x) is None:\n        raise Rejected(\"neg_zero\")"),
    "min_f32_picks_larger": ("r = x if v3.value_n0(x) <= v3.value_n0(y) else y",
                             "r = x if v3.value_n0(x) >= v3.value_n0(y) else y"),
    "cond_false_checks_domain": ("    if not v6.cond_true(ins[\"cond\"], st):\n",
                                 "    fn(*[regs[ins[f]] for f in used if f != \"rn\"], st)\n"
                                 "    if not v6.cond_true(ins[\"cond\"], st):\n"),
    "unused_field_rejected": ("    # 1. fields the op does not use are ignored (DOMAIN_V8 section 1: a decoder rule only)\n",
                              "    if any(ins[f] != 0 for f in FIELDS if f not in used):\n"
                              "        raise Rejected(\"field\", UNSUPPORTED)\n"),
    "rect_lim_no_pass": ("    if taken:", "    if False:"),
    "cvt_gain_scale_minus_32": ("NEG31 = 0xFFFFFFE1", "NEG31 = 0xFFFFFFE0"),
}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def model_ops(gen, r):
    """The mutated model through the (scratch) generator's row builder."""
    return outcome(gen.op_row({k: r[k] for k in r if k in g8.ROW_IN}))


def model_kernel(mod, r):
    try:
        x = mod.run_kernel(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()})
    except mod.Rejected as e:
        return ("error", e.error)
    except (ValueError, AssertionError):
        return ("model_error",)
    return ({k: f"{v:08x}" for k, v in x["out"].items()}, {k: f"{v:08x}" for k, v in x["state"].items()},
            x["steps"], x["max_depth"], x["max_loops"], f"{x['st0']:05x}", f"{x['st1']:05x}")


class MutationV8(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = rows_v8(21065, 1024, "ops")
        cls.kernels = rows_v8(21065, 1024, "kernels")
        cls.want_ops = [s8.row_outcome(r) for r in cls.ops]
        cls.want_k = [kernel_second(s8, r) for r in cls.kernels]
        cls.src = (ORACLE / "v8_exact.py").read_text(encoding="utf-8")
        cls.sha = {m: hashlib.sha256(subprocess.run(
            [sys.executable, "-I", "-B", str(ORACLE / "generate_v8.py"), "--seed", "21065", "--count", "1024",
             "--mode", m], capture_output=True, check=True).stdout).hexdigest() for m in ("ops", "kernels")}

    def test_count(self):
        self.assertGreaterEqual(len(MUTATIONS), 12)

    def test_unmutated_agrees(self):
        mod = load(ORACLE / "v8_exact.py", "v8_exact_ref")
        self.assertEqual([model_ops(g8, r) for r in self.ops], self.want_ops)
        self.assertEqual([model_kernel(mod, r) for r in self.kernels], self.want_k)

    def test_each_mutation_is_caught(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for f in ORACLE.glob("*.py"):
                shutil.copy(f, tmp / f.name)
            for name, pairs in MUTATIONS.items():
                with self.subTest(mutation=name):
                    src = self.src
                    for old, new in zip(pairs[::2], pairs[1::2]):
                        self.assertEqual(src.count(old), 1, (name, old))
                        src = src.replace(old, new)
                    (tmp / "v8_exact.py").write_text(src, encoding="utf-8")
                    mod = load(tmp / "v8_exact.py", "v8_exact_" + name)
                    saved = g8.v8
                    g8.v8 = mod
                    diff = 0
                    try:
                        for r, w in zip(self.ops, self.want_ops):
                            try:
                                diff += model_ops(g8, r) != w
                            except (ValueError, ArithmeticError, KeyError):
                                diff += 1
                    finally:
                        g8.v8 = saved
                    diff += sum(model_kernel(mod, r) != w for r, w in zip(self.kernels, self.want_k))
                    self.assertGreater(diff, 0, f"{name}: second method does not see the mutation")
                    changed = False
                    for m in ("ops", "kernels"):
                        p = subprocess.run([sys.executable, "-I", "-B", str(tmp / "generate_v8.py"), "--seed",
                                            "21065", "--count", "1024", "--mode", m], capture_output=True)
                        if p.returncode != 0 or hashlib.sha256(p.stdout).hexdigest() != self.sha[m]:
                            changed = True
                    self.assertTrue(changed, f"{name}: generator output unchanged")


if __name__ == "__main__":
    unittest.main()
