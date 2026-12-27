"""oracle.v5.mutation: mutation sensitivity of the v0.5 checks.

Each mutation is a small semantic change (one or two replacements) to a scratch copy of
v5_exact.py. For each, (1) the mutated model must disagree with the second
method (v5_second) on at least one canonical row, and (2) the mutated
generator, run from the scratch copy, must fail its fixed-row assertions or
change its output bytes. The committed files are never modified.
"""
import hashlib
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from common_v5 import ORACLE, opnd, rows_v5
import v3_exact as v3
import v3_second as s2
import v5_second as s5

MUTATIONS = {
    "written_keeps_product": ('return {k: v for k, v in result.items() if k != "m"}',
                              'return dict(result)'),
    "mul_wins_over_alu": ('return {k: v for k, v in result.items() if k != "m"}',
                          'return {(("a" if overlap == "m=a" else "s") if k == "m" else k): v\n'
                          '            for k, v in result.items() if k != ("a" if overlap == "m=a" else "s")}'),
    "none_drops_product": ('    if overlap == "none":\n        return dict(result)',
                           '    if overlap == "nothing":\n        return dict(result)'),
    # Both multifunction lines compute the same product a*b, so a product
    # check is only lost when both are replaced by ALU-only operations.
    "overlap_skips_product_check": (
        '    r1, st = v4._mf("mf1", v4.mf_mul_add, i["a"], i["b"], i["x"], i["y"], st)',
        '    r1, st = {"a": v3.add_f32(i["x"], i["y"], 0)[0]}, v3.add_f32(i["x"], i["y"], st)[1]',
        '    r2, st = v4._mf("mf2", v4.mf_mul_addsub, i["a"], i["b"], s1, i["y"], st)',
        '    r2, st = v4._mf("mf2", v4.addsub_f32, None, None, s1, i["y"], st)'),
    "s1_from_product": ('s1 = written("mf_mul_add", "m=a", r1)["a"]', 's1 = r1["m"]'),
    "d_from_sum": ('return {"s1": s1, "d": w2["s"]}', 'return {"s1": s1, "d": w2["a"]}'),
    "overlap_steps": ('return {"s1": s1, "d": w2["s"]}, {}, 9,', 'return {"s1": s1, "d": w2["s"]}, {}, 10,'),
    "second_mf_uses_x": ('i["a"], i["b"], s1, i["y"], st)', 'i["a"], i["b"], i["x"], i["y"], st)'),
    "clip_pc_as_lo_gain_cond": ('"clip_hi_pc": (("x", "lim"), ("out",), (), v4.k_clip_hi)',
                                '"clip_hi_pc": (("x", "lim"), ("out",), (), lambda i, st: v4.k_clip_hi('
                                '{"x": i["lim"], "lim": i["x"]}, st))'),
}
KEYS = {"mf_mul_add": ("m", "a"), "mf_mul_sub": ("m", "a"), "addsub_f32": ("a", "s"),
        "mf_mul_addsub": ("m", "a", "s")}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def model_ops(mod, r):
    try:
        res, w, st = mod.op5(r["op"], r["overlap"], opnd(r["xm"]), opnd(r["ym"]), opnd(r["xa"]), opnd(r["ya"]),
                             int(r["status_in"], 16))
        return dict(res), dict(w), st
    except v3.Rejected:
        return None


def second_ops(r):
    try:
        res, w, st = s5.op(r["op"], r["overlap"], opnd(r["xm"]), opnd(r["ym"]), opnd(r["xa"]), opnd(r["ya"]),
                           int(r["status_in"], 16))
        return dict(res), dict(w), st
    except s2.Reject:
        return None


def model_kernel(mod, r):
    try:
        x = mod.run_kernel(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()})
        return x["out"], x["state"], x["steps"], x["st0"], x["st1"]
    except v3.Rejected:
        return None


def second_kernel(r):
    try:
        x = s5.run_kernel(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()})
        return x["out"], x["state"], x["steps"], x["st0"], x["st1"]
    except s2.Reject:
        return None


class MutationV5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = rows_v5(21065, 1024, "ops")
        cls.kernels = rows_v5(21065, 1024, "kernels")
        cls.want_ops = [second_ops(r) for r in cls.ops]
        cls.want_k = [second_kernel(r) for r in cls.kernels]
        cls.src = (ORACLE / "v5_exact.py").read_text(encoding="utf-8")
        cls.sha = {m: hashlib.sha256(subprocess.run(
            [sys.executable, "-I", "-B", str(ORACLE / "generate_v5.py"), "--seed", "21065", "--count", "1024",
             "--mode", m], capture_output=True, check=True).stdout).hexdigest() for m in ("ops", "kernels")}

    def test_unmutated_agrees(self):
        mod = load(ORACLE / "v5_exact.py", "v5_exact_ref")
        self.assertEqual([model_ops(mod, r) for r in self.ops], self.want_ops)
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
                        self.assertEqual(src.count(old), 1, name)
                        src = src.replace(old, new)
                    (tmp / "v5_exact.py").write_text(src, encoding="utf-8")
                    mod = load(tmp / "v5_exact.py", "v5_exact_" + name)
                    diff = sum(model_ops(mod, r) != w for r, w in zip(self.ops, self.want_ops))
                    diff += sum(model_kernel(mod, r) != w for r, w in zip(self.kernels, self.want_k))
                    self.assertGreater(diff, 0, f"{name}: second method does not see the mutation")
                    changed = False
                    for m in ("ops", "kernels"):
                        p = subprocess.run([sys.executable, "-I", "-B", str(tmp / "generate_v5.py"), "--seed",
                                            "21065", "--count", "1024", "--mode", m], capture_output=True)
                        if p.returncode != 0 or hashlib.sha256(p.stdout).hexdigest() != self.sha[m]:
                            changed = True
                    self.assertTrue(changed, f"{name}: generator output unchanged")


if __name__ == "__main__":
    unittest.main()
