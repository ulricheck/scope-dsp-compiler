"""oracle.v9.mutation: mutation sensitivity of the v0.9 checks.

Each mutation is a small semantic change (one or more replacements) to a
copy of v9_exact.py in a temporary directory (tempfile; set TMPDIR to keep it
in a scratch area). For each, (1) the mutated model must disagree with the
second method (v9_second) on at least one canonical row, and (2) the mutated
generator, run from the copy, must fail its fixed-row assertions or change
its output bytes. The committed files are never modified.
"""
import hashlib
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from common_v9 import ORACLE, ROW_IN, kernel_second, outcome, rows_v9
import v9_second as s9
import generate_v9 as g9

MUTATIONS = {
    "circular_up_inclusive": ("return i + m if i + m < b + ln else i + m - ln",
                              "return i + m if i + m <= b + ln else i + m - ln"),
    "circular_down_exclusive": ("return i + m if i + m >= b else i + m + ln", "return i + m if i + m > b else i + m + ln"),
    "circular_down_no_wrap": ("return i + m if i + m >= b else i + m + ln", "return i + m"),
    "circular_is_linear": ("            new_i = circular(i, mod, base, ln)\n",
                           "            new_i = (i + mod) % TWO32\n"),
    "no_i7_rule": ("        if a == 7:\n            raise Fail(UNSUPPORTED_STATE, \"i7_post\")\n", ""),
    "i7_rule_on_premodify": ("    if mode == \"pre\":\n        addr = (i + mod) % TWO32\n",
                             "    if mode == \"pre\" and a == 7 and kind != \"t15\":\n"
                             "        raise Fail(UNSUPPORTED_STATE, \"i7_post\")\n"
                             "    if mode == \"pre\":\n        addr = (i + mod) % TWO32\n"),
    "imm6_wraps": ("        if kind == \"t4\" and ln != 0:\n            raise Fail(UNSUPPORTED_STATE, \"imm6_circular\")\n",
                   ""),
    "l_max_inclusive_2_31": ("L_MAX = (1 << 31) - 1", "L_MAX = 1 << 31"),
    "b_plus_l_strict": ("if base + ln > TWO32:", "if base + ln >= TWO32:"),
    "b_plus_l_mod": ("if base + ln > TWO32:", "if (base + ln) % TWO32 < base:"),
    "i_range_inclusive_top": ("if not base <= i < base + ln:", "if not base <= i <= base + ln:"),
    "m_range_inclusive": ("if not abs(mod) < ln:", "if not abs(mod) <= ln:"),
    "m_unsigned": ("mod = s32(dag[f\"M{b}\"]) if kind", "mod = dag[f\"M{b}\"] if kind"),
    "sext6_5bit": ("return f - 64 if f & 0x20 else f", "return f - 32 if f & 0x10 else f"),
    "imm6_unsigned": ("return f - 64 if f & 0x20 else f", "return f"),
    "order_m_before_i": ("            if not base <= i < base + ln:\n                raise Fail(UNSUPPORTED_STATE, \"i_outside\")\n"
                         "            if not abs(mod) < ln:\n                raise Fail(UNSUPPORTED_STATE, \"m_range\")\n",
                         "            if not abs(mod) < ln:\n                raise Fail(UNSUPPORTED_STATE, \"m_range\")\n"
                         "            if not base <= i < base + ln:\n                raise Fail(UNSUPPORTED_STATE, \"i_outside\")\n"),
    "order_lmax_after_bpl": ("            if ln > L_MAX:\n                raise Fail(UNSUPPORTED_STATE, \"l_max\")\n"
                             "            if base + ln > TWO32:\n                raise Fail(UNSUPPORTED_STATE, \"b_plus_l\")\n",
                             "            if base + ln > TWO32:\n                raise Fail(UNSUPPORTED_STATE, \"b_plus_l\")\n"
                             "            if ln > L_MAX:\n                raise Fail(UNSUPPORTED_STATE, \"l_max\")\n"),
    "order_imm6_before_i7": ("        if a == 7:\n            raise Fail(UNSUPPORTED_STATE, \"i7_post\")\n"
                             "        if kind == \"t4\" and ln != 0:\n            raise Fail(UNSUPPORTED_STATE, \"imm6_circular\")\n",
                             "        if kind == \"t4\" and ln != 0:\n            raise Fail(UNSUPPORTED_STATE, \"imm6_circular\")\n"
                             "        if a == 7:\n            raise Fail(UNSUPPORTED_STATE, \"i7_post\")\n"),
    "order_bad_register_before_unsupported": ("    if kind == \"t4\" and imm >= 64:\n        raise Fail(UNSUPPORTED)\n", "",
                                              "        raise Fail(BAD_REGISTER)\n    out = dict(dag)\n",
                                              "        raise Fail(BAD_REGISTER)\n    if kind == \"t4\" and imm >= 64:\n"
                                              "        raise Fail(UNSUPPORTED)\n    out = dict(dag)\n"),
    "type15_rejects_l": ("    if mode == \"pre\":\n        addr = (i + mod) % TWO32\n",
                         "    if kind == \"t15\" and ln != 0:\n        raise Fail(UNSUPPORTED_STATE, \"t15_l\")\n"
                         "    if mode == \"pre\":\n        addr = (i + mod) % TWO32\n"),
    "premodify_circular": ("        addr = (i + mod) % TWO32\n        new_i = i\n",
                           "        addr = (i + mod) % TWO32 if ln == 0 or not base <= i < base + ln or abs(mod) >= ln "
                           "else circular(i, mod, base, ln)\n        new_i = i\n"),
    "premodify_updates_i": ("        addr = (i + mod) % TWO32\n        new_i = i\n",
                            "        addr = (i + mod) % TWO32\n        new_i = addr\n"),
    "postmodify_address_is_new_i": ("    if SHORT_FIRST <= addr <= SHORT_LAST:\n        raise ValueError(\"computed",
                                    "    addr = new_i if mode == \"post\" else addr\n"
                                    "    if SHORT_FIRST <= addr <= SHORT_LAST:\n        raise ValueError(\"computed"),
    "load_ignores_init": ("    return any(r[\"first\"] <= a <= r[\"last\"] and r[\"readable\"] for r in regions) and a in dm",
                          "    return any(r[\"first\"] <= a <= r[\"last\"] and r[\"readable\"] for r in regions)"),
    "store_ignores_writable": ("    return any(r[\"first\"] <= a <= r[\"last\"] and r[\"writable\"] for r in regions)",
                               "    return any(r[\"first\"] <= a <= r[\"last\"] for r in regions)"),
    "b_write_keeps_i": ("                out[f\"I{a}\"] = v                  # loading B", "                pass  # B"),
    "l_write_resets_i": ("            if ins[\"dag\"] == \"b\":\n", "            if ins[\"dag\"] == \"l\":\n"
                         "                out[f\"I{a}\"] = dag[f\"B{a}\"]\n            if ins[\"dag\"] == \"b\":\n"),
    "i_write_sets_b": ("            if ins[\"dag\"] == \"b\":\n", "            if ins[\"dag\"] == \"i\":\n"
                       "                out[f\"B{a}\"] = v\n            if ins[\"dag\"] == \"b\":\n"),
    "delay4_no_bad_address": ("    if not (REGION[0] <= p <= REGION[1] and p in init):", "    if False:"),
    "fir4_newest_first": ("    ptr = circular(h, 1, 0xC230, 4)                       # now the oldest sample",
                          "    ptr = h"),
    "fir4_sum_pc": ("_num(ENTRY + 13,", "_num(ENTRY + 12,"),
    "echo4_m4_2": ("    i4 = circular(p1, 3, 0xC240, 4)", "    i4 = circular(p1, 2, 0xC240, 4)"),
    "echo4_p_not_saved": ("{\"p\": p1, \"buf\": buf}, 26", "{\"p\": p, \"buf\": buf}, 26"),
}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def model_ops(gen, r):
    return outcome(gen.op_row({k: r[k] for k in ROW_IN}))


def model_kernel(mod, r):
    try:
        x = mod.run_kernel(r["kernel"], {k: g9.parse(v) for k, v in r["inputs"].items()})
    except mod.Rejected as e:
        return ("error", e.error, f"{e.pc:08x}")
    except (ValueError, AssertionError, IndexError):
        return ("model_error",)
    return ({k: g9.fmt(v) for k, v in x["out"].items()}, {k: g9.fmt(v) for k, v in x["state"].items()},
            x["steps"], x["max_depth"], x["max_loops"], f"{x['st0']:05x}", f"{x['st1']:05x}")


class MutationV9(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = rows_v9(21065, 1024, "ops")
        cls.kernels = rows_v9(21065, 1024, "kernels")
        cls.want_ops = [s9.row_outcome(r) for r in cls.ops]
        cls.want_k = [kernel_second(s9, r) for r in cls.kernels]
        cls.src = (ORACLE / "v9_exact.py").read_text(encoding="utf-8")
        cls.sha = {m: hashlib.sha256(subprocess.run(
            [sys.executable, "-I", "-B", str(ORACLE / "generate_v9.py"), "--seed", "21065", "--count", "1024",
             "--mode", m], capture_output=True, check=True).stdout).hexdigest() for m in ("ops", "kernels")}

    def test_count(self):
        self.assertGreaterEqual(len(MUTATIONS), 25)

    def test_unmutated_agrees(self):
        mod = load(ORACLE / "v9_exact.py", "v9_exact_ref")
        self.assertEqual([model_ops(g9, r) for r in self.ops], self.want_ops)
        self.assertEqual([model_kernel(mod, r) for r in self.kernels], self.want_k)

    def test_each_mutation_is_caught(self):
        with tempfile.TemporaryDirectory(prefix="oracle-v9-mutation-") as td:
            tmp = Path(td)
            for f in ORACLE.glob("*.py"):
                shutil.copy(f, tmp / f.name)
            for name, pairs in MUTATIONS.items():
                with self.subTest(mutation=name):
                    src = self.src
                    for old, new in zip(pairs[::2], pairs[1::2]):
                        self.assertEqual(src.count(old), 1, (name, old))
                        src = src.replace(old, new)
                    (tmp / "v9_exact.py").write_text(src, encoding="utf-8")
                    mod = load(tmp / "v9_exact.py", "v9_exact_" + name)
                    saved = g9.v9
                    g9.v9 = mod
                    diff = 0
                    try:
                        for r, w in zip(self.ops, self.want_ops):
                            try:
                                diff += model_ops(g9, r) != w
                            except (ValueError, ArithmeticError, KeyError, IndexError):
                                diff += 1
                    finally:
                        g9.v9 = saved
                    diff += sum(model_kernel(mod, r) != w for r, w in zip(self.kernels, self.want_k))
                    self.assertGreater(diff, 0, f"{name}: second method does not see the mutation")
                    changed = False
                    for m in ("ops", "kernels"):
                        p = subprocess.run([sys.executable, "-I", "-B", str(tmp / "generate_v9.py"), "--seed",
                                            "21065", "--count", "1024", "--mode", m], capture_output=True)
                        if p.returncode != 0 or hashlib.sha256(p.stdout).hexdigest() != self.sha[m]:
                            changed = True
                    self.assertTrue(changed, f"{name}: generator output unchanged")


if __name__ == "__main__":
    unittest.main()
