"""oracle.v7.mutation: mutation sensitivity of the v0.7 checks.

Each mutation is a small semantic change (one or two replacements) to a
scratch copy of v7_exact.py. For each, (1) the mutated model must disagree
with the second method (v7_second) on at least one canonical row, and (2)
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

from common_v7 import ORACLE, kernel_second, outcome, rows_v7
import v7_second as s7
import generate_v7 as g7

MUTATIONS = {
    "body_runs_n_plus_1": ("return range(n)", "return range(n + 1)",
                           "if loops[-1][1] > 1:", "if loops[-1][1] > 0:"),
    "body_runs_n_minus_1": ("return range(n)", "return range(n - 1)",
                            "if loops[-1][1] > 1:", "if loops[-1][1] > 2:"),
    "end_p_plus_1_rel": ('e = p + s24(ins["imm"])', 'e = p + 1 + s24(ins["imm"])'),
    "inner_pop_pops_outer": ("        loops.pop()\n", "        loops.pop(0)\n"),
    "loop_back_to_outer_top": ("        pc = stack[-1]\n", "        pc = stack[0]\n"),
    "nesting_end_limit_off_by_one": ("if e > e_out - 3 or", "if e > e_out - 2 or"),
    "nesting_top_limit_off_by_one": ("or p < b_out or", "or p < b_out - 1 or"),
    "count_0_accepted": ("if not 1 <= n <= COUNT_MAX:", "if not 0 <= n <= COUNT_MAX:"),
    "count_32_bit_register": ("if not 1 <= n <= COUNT_MAX:", "if not 1 <= n <= 0xFFFFFFFF:"),
    "loop_stack_7_levels": ("if len(loops) >= LOOP_MAX:", "if len(loops) > LOOP_MAX:"),
    "pc_stack_29": ("if len(stack) >= STACK_MAX:", "if len(stack) > STACK_MAX:"),
    "end_equal_p_accepted": ("if e <= p or e >= ADDR:", "if e < p or e >= ADDR:"),
    "slot_before_fields": ('    if ins["imm"] >= ADDR or ins["count"] >= DATA_FIELD:\n'
                           '        raise Rejected("field", UNSUPPORTED)\n',
                           '    if m["slots"]:\n        raise Rejected("slot", BAD_SEQUENCE)\n'
                           '    if ins["imm"] >= ADDR or ins["count"] >= DATA_FIELD:\n'
                           '        raise Rejected("field", UNSUPPORTED)\n'),
    "nest_acc_max_loops_1": ("return {\"out\": acc}, {}, 2 * m + 18, st, {\"m\": m}, 2, 2",
                             "return {\"out\": acc}, {}, 2 * m + 18, st, {\"m\": m}, 2, 1"),
    "mf_loop_d_not_updated": ('d, st = _op(f"d{k + 1}", v3.sub_f32, d, i["k"], st)',
                              '_, st = _op(f"d{k + 1}", v3.sub_f32, d, i["k"], st)'),
}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def model_ops(gen, r):
    """The mutated model through the (scratch) generator's row builder."""
    return outcome(gen.op_row({k: r[k] for k in r if k in g7.ROW_IN}))


def model_kernel(mod, r):
    try:
        x = mod.run_kernel(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()})
    except mod.Rejected as e:
        return ("error", e.error)
    except ValueError:
        return ("model_error",)
    return ({k: f"{v:08x}" for k, v in x["out"].items()}, {k: f"{v:08x}" for k, v in x["state"].items()},
            x["steps"], x["max_depth"], x["max_loops"], f"{x['st0']:05x}", f"{x['st1']:05x}")


class MutationV7(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = rows_v7(21065, 1024, "ops")
        cls.kernels = rows_v7(21065, 1024, "kernels")
        cls.want_ops = [s7.row_outcome(r) for r in cls.ops]
        cls.want_k = [kernel_second(s7, r) for r in cls.kernels]
        cls.src = (ORACLE / "v7_exact.py").read_text(encoding="utf-8")
        cls.sha = {m: hashlib.sha256(subprocess.run(
            [sys.executable, "-I", "-B", str(ORACLE / "generate_v7.py"), "--seed", "21065", "--count", "1024",
             "--mode", m], capture_output=True, check=True).stdout).hexdigest() for m in ("ops", "kernels")}

    def test_unmutated_agrees(self):
        mod = load(ORACLE / "v7_exact.py", "v7_exact_ref")
        self.assertEqual([model_ops(g7, r) for r in self.ops], self.want_ops)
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
                    (tmp / "v7_exact.py").write_text(src, encoding="utf-8")
                    mod = load(tmp / "v7_exact.py", "v7_exact_" + name)
                    saved = g7.v7
                    g7.v7 = mod
                    try:
                        diff = sum(model_ops(g7, r) != w for r, w in zip(self.ops, self.want_ops))
                    finally:
                        g7.v7 = saved
                    diff += sum(model_kernel(mod, r) != w for r, w in zip(self.kernels, self.want_k))
                    self.assertGreater(diff, 0, f"{name}: second method does not see the mutation")
                    changed = False
                    for m in ("ops", "kernels"):
                        p = subprocess.run([sys.executable, "-I", "-B", str(tmp / "generate_v7.py"), "--seed",
                                            "21065", "--count", "1024", "--mode", m], capture_output=True)
                        if p.returncode != 0 or hashlib.sha256(p.stdout).hexdigest() != self.sha[m]:
                            changed = True
                    self.assertTrue(changed, f"{name}: generator output unchanged")


if __name__ == "__main__":
    unittest.main()
