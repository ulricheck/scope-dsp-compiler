"""oracle.v4.mutation: mutation sensitivity of the v0.4 checks.

Each mutation is a one-line semantic change to a scratch copy of
v4_exact.py (the primary model). For each, (1) the rows the mutated model
computes for the canonical inputs must disagree with the second method on at
least one row, and (2) the mutated generator, run from the scratch copy, must
fail its fixed-row assertions or change its output bytes. The committed files
are never modified.
"""
import hashlib
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from common_v4 import ORACLE, opnd, rows_v4
import v3_exact as v3
import v3_second as s2
import v4_second as s4

MUTATIONS = {
    "addsub_no_an_or": ('return r, _alu_flags(st, _sign(r["a"]) | _sign(r["s"]))',
                        'return r, _alu_flags(st, _sign(r["a"]))'),
    "mf_addsub_no_an_or": ('return r, _alu_flags(_mul_flags(st, r["m"]), _sign(r["a"]) | _sign(r["s"]))',
                           'return r, _alu_flags(_mul_flags(st, r["m"]), _sign(r["s"]))'),
    "mf_add_keeps_mul_flags": ('def mf_mul_add(xm, ym, xa, ya, st):\n'
                               '    r = _check_all((("m", v3.mul_f32, (xm, ym)), ("a", v3.add_f32, (xa, ya))))\n'
                               '    return r, _alu_flags(_mul_flags(st, r["m"]), _sign(r["a"]))',
                               'def mf_mul_add(xm, ym, xa, ya, st):\n'
                               '    r = _check_all((("m", v3.mul_f32, (xm, ym)), ("a", v3.add_f32, (xa, ya))))\n'
                               '    return r, _alu_flags(st, _sign(r["a"]))'),
    "partial_domain": ("            bad.append(e.cls)", "            out[tag] = 0"),
    "mf_sub_is_add": ('("a", v3.sub_f32, (xa, ya))))\n    return r, _alu_flags(_mul_flags(st, r["m"]), _sign(r["a"]))',
                      '("a", v3.add_f32, (xa, ya))))\n    return r, _alu_flags(_mul_flags(st, r["m"]), _sign(r["a"]))'),
    "nondelayed_counts_slots": ('return {"out": i["x"]}, {}, 8, st, {"taken": True}',
                                'return {"out": i["x"]}, {}, 10, st, {"taken": True}'),
    "clip_lo_ge_as_gt": ('if _cond(st, "GE"):', 'if _cond(st, "GT"):'),
    "phase_wrap_lt_as_le": ('if _cond(st, "LT"):', 'if _cond(st, "LE"):'),
    "repeat_steps": ("4 + 4 * n + 3", "4 + 4 * n + 1"),
    "repeat_extra_iteration": ("for k in range(1, n + 1):", "for k in range(1, n + 2):"),
    "skipped_path_checked": ('    o, st = _op("o", v3.mul_f32, v, i["h"], st)',
                             '    _op("o", v3.mul_f32, i["floor"], i["h"], st)\n'
                             '    o, st = _op("o", v3.mul_f32, v, i["h"], st)'),
    "pass_not_suppressed": ('    if _cond(st, "LE"):                       # taken, nondelayed: PASS suppressed\n'
                            '        return {"out": i["x"]}, {}, 8, st, {"taken": True}',
                            '    if _cond(st, "LE"):                       # taken, nondelayed: PASS suppressed\n'
                            '        _, st = _op("pass", v3.pass_f32, i["lim"], st)\n'
                            '        return {"out": i["x"]}, {}, 8, st, {"taken": True}'),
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
        res, st = mod.OPS[r["op"]](opnd(r["xm"]), opnd(r["ym"]), opnd(r["xa"]), opnd(r["ya"]),
                                   int(r["status_in"], 16))
        return {k: res[k] for k in KEYS[r["op"]]}, st
    except v3.Rejected:
        return None


def second_ops(r):
    try:
        return s4.op(r["op"], opnd(r["xm"]), opnd(r["ym"]), opnd(r["xa"]), opnd(r["ya"]), int(r["status_in"], 16))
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
        x = s4.run_kernel(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()})
        return x["out"], x["state"], x["steps"], x["st0"], x["st1"]
    except s2.Reject:
        return None


class MutationV4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = rows_v4(21065, 1024, "ops")
        cls.kernels = rows_v4(21065, 1024, "kernels")
        cls.want_ops = [second_ops(r) for r in cls.ops]
        cls.want_k = [second_kernel(r) for r in cls.kernels]
        cls.src = (ORACLE / "v4_exact.py").read_text(encoding="utf-8")
        cls.sha = {m: hashlib.sha256(subprocess.run(
            [sys.executable, "-I", "-B", str(ORACLE / "generate_v4.py"), "--seed", "21065", "--count", "1024",
             "--mode", m], capture_output=True, check=True).stdout).hexdigest() for m in ("ops", "kernels")}

    def test_unmutated_agrees(self):
        mod = load(ORACLE / "v4_exact.py", "v4_exact_ref")
        self.assertEqual([model_ops(mod, r) for r in self.ops], self.want_ops)
        self.assertEqual([model_kernel(mod, r) for r in self.kernels], self.want_k)

    def test_each_mutation_is_caught(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for f in ORACLE.glob("*.py"):
                shutil.copy(f, tmp / f.name)
            for name, (old, new) in MUTATIONS.items():
                with self.subTest(mutation=name):
                    self.assertEqual(self.src.count(old), 1, name)
                    (tmp / "v4_exact.py").write_text(self.src.replace(old, new), encoding="utf-8")
                    mod = load(tmp / "v4_exact.py", "v4_exact_" + name)
                    diff = sum(model_ops(mod, r) != w for r, w in zip(self.ops, self.want_ops))
                    diff += sum(model_kernel(mod, r) != w for r, w in zip(self.kernels, self.want_k))
                    self.assertGreater(diff, 0, f"{name}: second method does not see the mutation")
                    changed = False
                    for m in ("ops", "kernels"):
                        p = subprocess.run([sys.executable, "-I", "-B", str(tmp / "generate_v4.py"), "--seed",
                                            "21065", "--count", "1024", "--mode", m], capture_output=True)
                        if p.returncode != 0 or hashlib.sha256(p.stdout).hexdigest() != self.sha[m]:
                            changed = True
                    self.assertTrue(changed, f"{name}: generator output unchanged")
            (tmp / "v4_exact.py").write_text(self.src, encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
