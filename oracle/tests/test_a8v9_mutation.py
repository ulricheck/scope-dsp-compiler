"""oracle.a8v9.mutation: each mutation (one or more replacements in a copy of
a8v9_exact.py, in a tempfile directory; set TMPDIR to keep it in scratch)
must (1) disagree with the second method on at least one committed row and
(2) make the copied generator fail or change its output bytes. The committed
files are never modified."""
import hashlib
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from common_a8v9 import COUNT, ORACLE, ROWS, committed, expect
import a8v9_second as s2
import generate_a8v9 as g

MUTATIONS = {
    "no_pointer_check": ("        if not self.b <= self.p < self.b + self.ln:\n            raise",
                         "        if False:\n            raise"),
    "pointer_top_inclusive": ("if not self.b <= self.p < self.b + self.ln:", "if not self.b <= self.p <= self.b + self.ln:"),
    "offset_le_l": ("if not abs(m) < self.ln:", "if not abs(m) <= self.ln:"),
    "pointer_is_number_error": ("raise Rejected(\"i_outside\", STATE)", "raise Rejected(\"i_outside\", NUMBER)"),
    "read_no_wrap": ("return self.w[v9.circular(self.p, k, self.b, self.ln) - self.b]",
                     "return self.w[(self.p + k - self.b) % self.ln if self.p + k >= self.b else 0]"),
    "advance_no_save": ("        self.p = v9.circular(self.p, s, self.b, self.ln)\n", "        pass\n"),
    "delayv_write_after_advance": ("    buf.write(i[\"x\"])\n    try:\n        buf.advance(s32(i[\"step\"]))\n    except Rejected:",
                                   "    try:\n        buf.advance(s32(i[\"step\"]))\n        buf.write(i[\"x\"])\n    except Rejected:"),
    "delayv_d_unsigned": ("    y = buf.read(s32(i[\"d\"]))", "    y = buf.read(i[\"d\"] % 16)"),
    "fir8_no_first_advance": ("    hist.write(i[\"x\"])\n    hist.advance(1)\n", "    hist.write(i[\"x\"])\n"),
    "fir8_newest_first": ("        snap[k] = hist.read(0)\n        hist.advance(1)\n",
                          "        hist.advance(-1)\n        snap[k] = hist.read(0)\n"),
    "fir8_acc_from_first_product": ("    acc = 0                                       # 0.0f",
                                    "    acc = None                                    # 0.0f"),
    "comb_tap_offset_4": ("    m = buf.read(5)", "    m = buf.read(4)"),
    "comb_forward": ("    buf.advance(-1)", "    buf.advance(1)"),
    "comb_y_reassociated": ("    y = _num(fadd, i[\"x\"], _num(fmul, i[\"g\"], d))", "    y = _num(fmul, i[\"g\"], _num(fadd, i[\"x\"], d))"),
    "blockgain_w_forward": ("_num(fmul, buf[k], w[15 - k])", "_num(fmul, buf[k], w[k])"),
    "blockgain_x_not_stored": ("    buf[0] = i[\"x\"]\n", ""),
    "blockgain_edge_old_mat": ("    edge = _num(fadd, buf[15], mat[99])", "    edge = _num(fadd, buf[15], i[\"mat\"][99])"),
    "blockgain_mat_stride_31": ("mat[32 * r + 3] = _num(fmul, mat[32 * r + 3], gg)", "mat[31 * r + 3] = _num(fmul, mat[31 * r + 3], gg)"),
    "minus_zero_product_ok": ("    return v3.mul_f32(a, b, 0)[0]", "    return 0 if 0 in (a & 0x7FFFFFFF, b & 0x7FFFFFFF) else v3.mul_f32(a, b, 0)[0]"),
}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def model(gen, r):
    slots = gen.k9.KERNELS[r["kernel"]][0]
    row, _ = gen.make_row(r["kernel"], {s: gen.dec(r["inputs"][s]) for s in slots}, r["tag"], r["chain"], r["seq"],
                          r["i7"])
    return expect(row)


class MutationA8V9(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = committed()
        cls.want = [s2.outcome(r) for r in cls.rows]
        cls.src = (ORACLE / "a8v9_exact.py").read_text(encoding="utf-8")
        cls.sha = hashlib.sha256(ROWS.read_bytes()).hexdigest()

    def test_count(self):
        self.assertGreaterEqual(len(MUTATIONS), 18)

    def test_unmutated_agrees(self):
        self.assertEqual([model(g, r) for r in self.rows], self.want)

    def test_each_mutation_is_caught(self):
        with tempfile.TemporaryDirectory(prefix="oracle-a8v9-mutation-") as td:
            tmp = Path(td)
            for f in ORACLE.glob("*.py"):
                shutil.copy(f, tmp / f.name)
            for name, pairs in MUTATIONS.items():
                with self.subTest(mutation=name):
                    src = self.src
                    for old, new in zip(pairs[::2], pairs[1::2]):
                        self.assertEqual(src.count(old), 1, (name, old))
                        src = src.replace(old, new)
                    (tmp / "a8v9_exact.py").write_text(src, encoding="utf-8")
                    mod = load(tmp / "a8v9_exact.py", "a8v9_exact_" + name)
                    saved = g.k9
                    g.k9 = mod
                    diff = 0
                    try:
                        for r, w in zip(self.rows, self.want):
                            try:
                                diff += model(g, r) != w
                            except (ValueError, ArithmeticError, KeyError, IndexError, TypeError):
                                diff += 1
                    finally:
                        g.k9 = saved
                    self.assertGreater(diff, 0, f"{name}: second method does not see the mutation")
                    p = subprocess.run([sys.executable, "-I", "-B", str(tmp / "generate_a8v9.py"), "--seed", "21065",
                                        "--count", str(COUNT)], capture_output=True)
                    self.assertTrue(p.returncode != 0 or hashlib.sha256(p.stdout).hexdigest() != self.sha,
                                    f"{name}: generator output unchanged")


if __name__ == "__main__":
    unittest.main()
