"""oracle.v6.mutation: mutation sensitivity of the v0.6 checks.

Each mutation is a small semantic change (one or two replacements) to a
scratch copy of v6_exact.py. For each, (1) the mutated model must disagree
with the second method (v6_second) on at least one canonical row, and (2)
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

from common_v6 import ORACLE, kernel_second, outcome, rows_v6
import v6_second as s6
import generate_v6 as g6

MUTATIONS = {
    "delayed_return_p_plus_1": ('ret = p + (3 if delayed else 1)', 'ret = p + 1'),
    "else_compute_when_true": ('computed = not taken', 'computed = True'),
    "parallel_compute_skipped": ('    else:\n        computed = True', '    else:\n        computed = False'),
    "stack_limit_off_by_one": ('if len(stack) >= STACK_MAX:', 'if len(stack) > STACK_MAX:'),
    "pop_order": ('target = stack[-1]', 'target = stack[0]', 'stack.pop()', 'stack.pop(0)'),
    "cond_after_compute_flags": ('    stack = list(m["stack"])\n    nxt =',
                                 '    taken = cond_true(ins["cond"], st)\n    stack = list(m["stack"])\n    nxt ='),
    "no_target_range": ('if not 0 <= target < ADDR:', 'if False:'),
    "slot_check_after_cond": ('    if m["slots"]:\n        raise Rejected("slot", BAD_SEQUENCE)\n'
                              '    # 2. condition on the status before the instruction\n'
                              '    taken = cond_true(ins["cond"], m["status"])',
                              '    taken = cond_true(ins["cond"], m["status"])\n'
                              '    if m["slots"] and taken:\n        raise Rejected("slot", BAD_SEQUENCE)'),
    "loop6_else_skipped": ('y, st = _op("else", v3.add_f32, y, i["g"], st)', 'y, st = y, st'),
    "nest_db_else_keeps_u": ('w, st = _op("pass2", v3.pass_f32, f3, st)', 'w, st = u, st'),
    "cond_call_depth_0": ('return {"out": o}, {}, 14, st, {"taken": True}, 1',
                          'return {"out": o}, {}, 14, st, {"taken": True}, 0'),
}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def model_ops(gen, r):
    """The mutated model through the (scratch) generator's row builder."""
    return outcome(gen.op_row({k: r[k] for k in r if k in g6.ROW_IN}))


def model_kernel(mod, r):
    try:
        x = mod.run_kernel(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()})
    except mod.Rejected:
        return None
    return ({k: f"{v:08x}" for k, v in x["out"].items()}, {k: f"{v:08x}" for k, v in x["state"].items()},
            x["steps"], x["max_depth"], f"{x['st0']:05x}", f"{x['st1']:05x}")


class MutationV6(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = rows_v6(21065, 1024, "ops")
        cls.kernels = rows_v6(21065, 1024, "kernels")
        cls.want_ops = [s6.row_outcome(r) for r in cls.ops]
        cls.want_k = [kernel_second(s6, r) for r in cls.kernels]
        cls.src = (ORACLE / "v6_exact.py").read_text(encoding="utf-8")
        cls.sha = {m: hashlib.sha256(subprocess.run(
            [sys.executable, "-I", "-B", str(ORACLE / "generate_v6.py"), "--seed", "21065", "--count", "1024",
             "--mode", m], capture_output=True, check=True).stdout).hexdigest() for m in ("ops", "kernels")}

    def test_unmutated_agrees(self):
        mod = load(ORACLE / "v6_exact.py", "v6_exact_ref")
        self.assertEqual([model_ops(g6, r) for r in self.ops], self.want_ops)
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
                    (tmp / "v6_exact.py").write_text(src, encoding="utf-8")
                    mod = load(tmp / "v6_exact.py", "v6_exact_" + name)
                    saved = g6.v6
                    g6.v6 = mod
                    try:
                        diff = sum(model_ops(g6, r) != w for r, w in zip(self.ops, self.want_ops))
                    finally:
                        g6.v6 = saved
                    diff += sum(model_kernel(mod, r) != w for r, w in zip(self.kernels, self.want_k))
                    self.assertGreater(diff, 0, f"{name}: second method does not see the mutation")
                    changed = False
                    for m in ("ops", "kernels"):
                        p = subprocess.run([sys.executable, "-I", "-B", str(tmp / "generate_v6.py"), "--seed",
                                            "21065", "--count", "1024", "--mode", m], capture_output=True)
                        if p.returncode != 0 or hashlib.sha256(p.stdout).hexdigest() != self.sha[m]:
                            changed = True
                    self.assertTrue(changed, f"{name}: generator output unchanged")


if __name__ == "__main__":
    unittest.main()
