"""oracle.v11.mutation: mutation sensitivity of the v0.11 checks.

Each mutation is a small semantic change (one or more replacements) to a
copy of v11_exact.py in a temporary directory (tempfile; set TMPDIR to keep
it in a scratch area). For each, (1) the mutated model must disagree with
the second method (v11_second) on at least one canonical row, and (2) the
mutated generator, run from the copy, must fail its hand-row or regression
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

from common_v11 import ORACLE, gen_v11, rows_v11
import generate_v11 as g11
import v11_second as s11

REG = "            raise Rejected(\"register\", BAD_REGISTER)\n        if not v6.cond_true(ins[\"cond\"], st):\n" \
      "            return none\n        if op in FLOAT_FN:\n"
MUTATIONS = {
    "rnd32_0_rounds_to_24": ("    return 24 if rnd else 32\n", "    return 24\n"),
    "rnd32_1_no_flush": ("    return value40(r, 0 if rnd else x)\n", "    return value40(r, x)\n"),
    "rnd32_0_flushes": ("    sig = (1 << 31) | ((r & 0x7FFFFF) << 8) | x  # 1.31",
                        "    sig = (1 << 31) | ((r & 0x7FFFFF) << 8)  # 1.31"),
    "kept_x_under_rnd32_1": ("    return (reg[0], 0 if rnd else reg[1])\n", "    return (reg[0], reg[1])\n"),
    "ties_away": ("    if rem > HALF or (rem == HALF and n % 2 == 1):\n        n += 1\n    if n == 1 << p:",
                  "    if rem >= HALF:\n        n += 1\n    if n == 1 << p:"),
    "round_toward_zero": ("    if rem > HALF or (rem == HALF and n % 2 == 1):\n        n += 1\n    if n == 1 << p:",
                          "    if False:\n        n += 1\n    if n == 1 << p:"),
    "f40_max_is_binary32_max": ("    if E > 127:                                   # |RN(e)| > the largest finite value",
                                "    if E > 127 or (E == 127 and n > (1 << p) - (1 << (p - 24))):"),
    "result_x_dropped": ("    return r, frac & 0xFF\n", "    return r, 0\n"),
    "float_x_zero": ("    return exact40(v), alu_float(st, False, v < 0)", "    return (exact40(v)[0], 0), alu_float(st, False, v < 0)"),
    "float_rnd32_1_drops_x": ("def float_i32(a, rnd, st):\n    return _to_float(a, 0, st)",
                              "def float_i32(a, rnd, st):\n    r, s2 = _to_float(a, 0, st)\n"
                              "    return ((r[0], 0) if rnd else r), s2"),
    "fixed_result_keeps_x": ("            r = None if v is None else (v, 0)    # fixed-point result: x = 0",
                             "            r = None if v is None else (v, m[\"x\"].get(ins[\"rx\"], 0))"),
    "shifter_result_keeps_x": ("        res = {ins[\"rn\"]: (v, 0) for v in r10[\"result\"].values()}",
                               "        res = {ins[\"rn\"]: (v, m[\"x\"].get(ins[\"rx\"], 0)) for v in r10[\"result\"].values()}"),
    "load_abs_no_zero_fill": ("result={ins[\"rn\"]: (m[\"dm\"][a], 0)})", "result={ins[\"rn\"]: (m[\"dm\"][a], 1)})"),
    "load_v9_no_zero_fill": ("    res = {int(k[1:]): (v, 0) for k, v in out[\"result\"].items()}",
                             "    res = {int(k[1:]): (v, 0x80) for k, v in out[\"result\"].items()}"),
    "store_rounds": ("dm_out={a: m[\"r\"][ins[\"rn\"]]})",
                     "dm_out={a: (m[\"r\"][ins[\"rn\"]] + (m[\"x\"][ins[\"rn\"]] >> 7)) & M32})"),
    "trunc_bit_allowed": ("REQUIRED_ZERO = 0x0000A003", "REQUIRED_ZERO = 0x00002003"),
    "alusat_allowed": ("REQUIRED_ZERO = 0x0000A003", "REQUIRED_ZERO = 0x00008003"),
    "bit_reverse_allowed": ("REQUIRED_ZERO = 0x0000A003", "REQUIRED_ZERO = 0x0000A000"),
    "rnd32_required_zero": ("REQUIRED_ZERO = 0x0000A003", "REQUIRED_ZERO = 0x0001A003"),
    "irpten_read_as_rnd32": ("    return bool(mode1 & RND32)\n", "    return bool(mode1 & (RND32 | 0x1000))\n"),
    "mode1_after_bad_register": ("    check_mode1(m[\"mode1\"])\n    rnd = rnd32_of", "    rnd = rnd32_of",
                                 REG, REG.replace("        if op in FLOAT_FN:\n",
                                                  "        check_mode1(m[\"mode1\"])\n        if op in FLOAT_FN:\n")),
    "comp_flushes": ("    va, vb = operand(a, rnd), operand(b, rnd)\n    return None, alu_float(st, va == vb, va < vb)",
                     "    va, vb = operand(a, True), operand(b, True)\n    return None, alu_float(st, va == vb, va < vb)"),
    "min_flushes": ("    res = kept(a, rnd) if operand(a, rnd) <= operand(b, rnd) else kept(b, rnd)",
                    "    res = kept(a, rnd) if operand(a, True) <= operand(b, True) else kept(b, rnd)"),
    "fix_reads_r_only": ("    v = operand(a, rnd) * Fraction(2) ** s\n", "    v = operand(a, True) * Fraction(2) ** s\n"),
    "fix_ties_away": ("    n = v8.rne_int(v) if nearest else v8.rz_int(v)",
                      "    n = math.floor(v + HALF) if nearest else v8.rz_int(v)"),
    "mf_alu_flags_not_ored": ("    neg = sign_of(out[\"a\"]) or (\"s\" in out and sign_of(out[\"s\"]))",
                              "    neg = sign_of(out[\"a\"])"),
    "mf_product_24_bits": ("        return fn(*args, rnd, 0)[0]", "        return fn(*args, rnd or tag == \"m\", 0)[0]"),
    "mode1_store_drops_carried": ("            return dict(none, computed=True, dm_out={a: m[\"mode1\"]})\n        k = ",
                                  "            return dict(none, computed=True, dm_out={a: m[\"mode1\"] & 0x1A003})\n"
                                  "        k = "),
    "mode1_store_updates_i": ("dm_out={a: m[\"mode1\"]}, dag_out=dict(m[\"dag\"]))",
                              "dm_out={a: m[\"mode1\"]}, dag_out=dict(m[\"dag\"], **{f\"I{k}\": a}))"),
    "mode1_store_no_premodify": ("        a = (m[\"dag\"][f\"I{k}\"] + ins[\"imm\"]) % (1 << 32)",
                                 "        a = m[\"dag\"][f\"I{k}\"]"),
    "o11_1_negative_kept": ("    if abs(n) >= 1 << 31:\n", "    if n >= 1 << 31:\n"),
    "o11_1_wraps": ("    if abs(n) >= 1 << 31:\n", "    if False:\n"),
    "exponent_0_accepted": ("    if e in (0, 0xFF):                            # -0",
                            "    if e == 0xFF:                            # -0"),
}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def model(r):
    return g11.outcome(g11.op_row({k: r[k] for k in g11.ROW_IN}))


class MutationV11(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = rows_v11()
        cls.want = [s11.row_outcome(r) for r in cls.rows]
        cls.src = (ORACLE / "v11_exact.py").read_text(encoding="utf-8")
        cls.sha = hashlib.sha256(gen_v11()).hexdigest()

    def test_count(self):
        self.assertGreaterEqual(len(MUTATIONS), 30)

    def test_unmutated_agrees(self):
        self.assertEqual([model(r) for r in self.rows], self.want)

    def test_each_mutation_is_caught(self):
        with tempfile.TemporaryDirectory(prefix="oracle-v11-mutation-") as td:
            tmp = Path(td)
            for f in ORACLE.glob("*.py"):
                shutil.copy(f, tmp / f.name)
            for name, pairs in MUTATIONS.items():
                with self.subTest(mutation=name):
                    src = self.src
                    for old, new in zip(pairs[::2], pairs[1::2]):
                        self.assertEqual(src.count(old), 1, (name, old))
                        src = src.replace(old, new)
                    (tmp / "v11_exact.py").write_text(src, encoding="utf-8")
                    mod = load(tmp / "v11_exact.py", "v11_exact_" + name)
                    saved = g11.v11
                    g11.v11 = mod
                    diff = 0
                    try:
                        for r, w in zip(self.rows, self.want):
                            try:
                                diff += model(r) != w
                            except (ValueError, ArithmeticError, KeyError, IndexError, TypeError, AssertionError):
                                diff += 1
                    finally:
                        g11.v11 = saved
                    self.assertGreater(diff, 0, f"{name}: second method does not see the mutation")
                    p = subprocess.run([sys.executable, "-I", "-B", str(tmp / "generate_v11.py"), "--seed", "21065",
                                        "--count", "1024"], capture_output=True)
                    self.assertTrue(p.returncode != 0 or hashlib.sha256(p.stdout).hexdigest() != self.sha,
                                    f"{name}: generator output unchanged")


if __name__ == "__main__":
    unittest.main()
