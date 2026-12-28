"""oracle.a8v11.mutation: each mutation (one or more replacements in a copy of
a8v11_exact.py, in a tempfile directory; set TMPDIR to keep it in scratch)
must make the generator's model (generate_a8v11 with the mutated module)
(1) disagree with the second method and (2) differ from the committed
rows or studio predictions. The rows used are the committed ones without
the pow_n rows of n > 4096 (time); the committed rows equal the second
method (oracle.a8v11.second), so the committed files would change. The
committed files are never modified."""
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

from common_a8v11 import D, ORACLE, Z, committed, expect, model, second, studio, studio_model, studio_second
import generate_a8v11 as g

MUTATIONS = {
    "load_keeps_x": ("    return (w, 0)\n", "    return (w, 0x80)\n"),
    "store_rounds": ("    return reg[0]\n", "    return (reg[0] + (reg[1] >> 7)) & M32\n"),
    "rnd32_ignored": ("        self.rnd = v11.rnd32_of(mode1)", "        self.rnd = True"),
    "rnd32_inverted": ("        self.rnd = v11.rnd32_of(mode1)", "        self.rnd = not v11.rnd32_of(mode1)"),
    "no_mode1_check": ("        v11.check_mode1(mode1)\n        self.rnd", "        self.rnd"),
    "entry_pc_lost": ("        e.pc = ENTRY\n", "        pass\n"),
    "entry_pc_wrong": ("ENTRY = 0x9000", "ENTRY = 0x9001"),
    "gt_is_ge": ("return not st & (v11.B[\"az\"] | v11.B[\"an\"])", "return not st & v11.B[\"an\"]"),
    "clip_knee_d_stored": ("    d = f.sub(x, t)\n\n    def then_", "    d = L(S(f.sub(x, t)))\n\n    def then_"),
    "comp_knee_y_stored": ("return {\"out\": S(f.mul(y, g))}, arms", "return {\"out\": S(f.mul(L(S(y)), g))}, arms"),
    "biquad_term_stored": ("f.mul(a1, ya))), f.mul(a2, yb))", "f.mul(a1, ya))), L(S(f.mul(a2, yb))))"),
    "ms_width_ws_stored": ("    ws = f.mul(L(i[\"w\"]), gg)", "    ws = L(S(f.mul(L(i[\"w\"]), gg)))"),
    "smooth8_state_stored": ("y = f.add(y, f.mul(c, f.sub(x, y)))", "y = L(S(f.add(y, f.mul(c, f.sub(x, y)))))"),
    "decay_nest_stored": ("            y = f.mul(y, ca)", "            y = L(S(f.mul(y, ca)))"),
    "shaper2_square_stored": ("f.mul(x, f.mul(k, k))", "f.mul(x, L(S(f.mul(k, k))))"),
    "pow_n_stored": ("            z = f.mul(y, L(i[\"g\"]))", "            z = L(S(f.mul(y, L(i[\"g\"]))))"),
    "q31_pan_float_stored": ("    v = f.float_by(L(i[\"in\"]), NEG31)", "    v = L(S(f.float_by(L(i[\"in\"]), NEG31)))"),
    "q31_pan_aux_scale": ("outa = f.fix_by(f.mul(a, p), (0 - s) & M32)", "outa = f.fix_by(f.mul(a, p), s & M32)"),
    "quant_x_stored": ("    x = f.mul(L(i[\"in\"]), L(i[\"steps\"]))", "    x = L(S(f.mul(L(i[\"in\"]), L(i[\"steps\"]))))"),
    "quant_code_rounds": ("    n = S(f.trunc(x))", "    n = S(f.fix(x))"),
    "fir8_acc_stored": ("acc = _num(f.add, acc, _num(f.mul, L(i[\"c\"][k]), L(snap[k])))",
                        "acc = L(S(_num(f.add, acc, _num(f.mul, L(i[\"c\"][k]), L(snap[k])))))"),
    "blockgain_acc_stored": ("acc = _num(f.add, acc, _num(f.mul, L(buf[k]), L(w[15 - k])))",
                             "acc = L(S(_num(f.add, acc, _num(f.mul, L(buf[k]), L(w[15 - k])))))"),
    "comb_product_stored": ("y = _num(f.add, L(i[\"x\"]), _num(f.mul, L(i[\"g\"]), d))",
                            "y = _num(f.add, L(i[\"x\"]), L(S(_num(f.mul, L(i[\"g\"]), d))))"),
    "delayv_gain_x": ("    out = _num(f.mul, y, L(i[\"g\"]))", "    out = _num(f.mul, y, (i[\"g\"], 0 if f.rnd else 0xFF))"),
    "float_q31_rounded": ("    return S(f.float_by(L(x), NEG31))", "    return S(f.add(f.float_by(L(x), NEG31), (0, 0)))"),
    "mixer2_sum_stored": ("S(f.mul(f.add(L(i[\"a\"]), L(i[\"b\"])), L(i[\"level\"])))",
                          "S(f.mul(L(S(f.add(L(i[\"a\"]), L(i[\"b\"])))), L(i[\"level\"])))"),
    "muladd_product_stored": ("S(f.add(f.mul(L(i[\"a\"]), L(i[\"b\"])), L(i[\"c\"])))",
                              "S(f.add(L(S(f.mul(L(i[\"a\"]), L(i[\"b\"])))), L(i[\"c\"])))"),
}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fast(rows):
    return [r for r in rows if not (r["kernel"] == "pow_n" and int(r["inputs"].get("n", "0"), 16) > 4096)]


class MutationA8V11(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = fast(committed())
        cls.want = [second(r) for r in cls.rows]
        cls.have = [expect(r) for r in cls.rows]
        cls.studio = studio()["rows"]
        cls.s_want = [(*studio_second(r, Z), studio_second(r, D)[2]) for r in cls.studio]
        cls.s_have = [(r["outcome"], r["error"], r["out"], r["out_rnd32_1"]) for r in cls.studio]
        cls.src = (ORACLE / "a8v11_exact.py").read_text(encoding="utf-8")

    def test_count(self):
        self.assertGreaterEqual(len(MUTATIONS), 25)

    def test_unmutated_agrees(self):
        self.assertEqual(model(g, self.rows), self.want)
        self.assertEqual(self.want, self.have)
        self.assertEqual([studio_model(g, r) for r in self.studio], self.s_want)
        self.assertEqual(self.s_want, self.s_have)

    def test_each_mutation_is_caught(self):
        with tempfile.TemporaryDirectory(prefix="oracle-a8v11-mutation-") as td:
            tmp = Path(td)
            for name, pairs in MUTATIONS.items():
                with self.subTest(mutation=name):
                    src = self.src
                    for old, new in zip(pairs[::2], pairs[1::2]):
                        self.assertEqual(src.count(old), 1, (name, old))
                        src = src.replace(old, new)
                    path = tmp / f"a8v11_exact_{name}.py"
                    path.write_text(src, encoding="utf-8")
                    mod = load(path, "a8v11_exact_" + name)
                    saved = g.k11
                    g.k11 = mod
                    try:
                        try:
                            got = model(g, self.rows)
                        except (ValueError, ArithmeticError, KeyError, IndexError, TypeError, AssertionError):
                            got = None
                        try:
                            s_got = [studio_model(g, r) for r in self.studio]
                        except (ValueError, ArithmeticError, KeyError, IndexError, TypeError, AssertionError):
                            s_got = None
                    finally:
                        g.k11 = saved
                    self.assertTrue(got != self.want or s_got != self.s_want,
                                    f"{name}: second method does not see the mutation")
                    self.assertTrue(got != self.have or s_got != self.s_have, f"{name}: committed files unchanged")


if __name__ == "__main__":
    unittest.main()
