"""oracle.v10.mutation: mutation sensitivity of the v0.10 checks.

Each mutation is a small semantic change (one or more replacements) to a
copy of v10_exact.py in a temporary directory (tempfile; set TMPDIR to keep
it in a scratch area). For each, (1) the mutated model must disagree with
the second method (v10_second) on at least one canonical row, and (2) the
mutated generator, run from the copy, must fail its fixed-row assertions or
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

from common_v10 import ORACLE, ROW_IN, kernel_second, outcome, rows_v10
import v10_second as s10
import generate_v10 as g10

SV_LINE = "        sv = core != \"rot\" and arg > 0              # TR B-65/B-67 (HYP, HV-shsv); rot: 0\n"
SHF_LINE = "    return (st & ~SHF) | (B[\"sv\"] if sv else 0) | (B[\"sz\"] if sz else 0)\n"
REG = ("    if any(ins[f] > 15 for f in used_fields(op)):\n        raise Rejected(\"register\", BAD_REGISTER)\n")
COND = "    if not v6.cond_true(ins[\"cond\"], st & v3.ALL):\n"
MUTATIONS = {
    "lshift_sign_fill": ("return (x << n) & M32 if n >= 0 else x >> -n",
                         "return (x << n) & M32 if n >= 0 else (s32(x) >> -n) & M32"),
    "ashift_zero_fill": ("return (x << n) & M32 if n >= 0 else (s32(x) >> -n) & M32",
                         "return (x << n) & M32 if n >= 0 else x >> -n"),
    "rot_right": ("    k = n % 32\n", "    k = -n % 32\n"),
    "sv_rot": (SV_LINE, "        sv = arg > 0\n"),
    "sv_count_zero": (SV_LINE, "        sv = core != \"rot\" and arg >= 0\n"),
    "sv_bits_lost": (SV_LINE, "        sv = core != \"rot\" and arg > 0 and (x >> (32 - arg)) != 0\n"),
    "orsz_shifted_value": ("        return r, sv, r == 0                        # sz of the OR forms",
                           "        return r, sv, v == 0                        # sz of the OR forms"),
    "count_domain_32": ("        if not -31 <= v <= 31:\n", "        if not -32 <= v <= 32:\n"),
    "count_8bit_reading": ("    v = s32(y) if op.endswith(\"_r\") else data8(imm)",
                           "    v = s8(y & 0xFF) if op.endswith(\"_r\") else data8(imm)"),
    "position_max_31": ("    if not 0 <= v <= 127:\n", "    if not 0 <= v <= 31:\n"),
    "position_max_255": ("    if not 0 <= v <= 127:\n", "    if not 0 <= v <= 255:\n"),
    "big_position_clears": ("            r = x                                    # \"no bits",
                            "            r = 0                                    # \"no bits"),
    "big_position_wraps": ("            r = x                                    # \"no bits",
                           "            r = x ^ 1 << (p % 32)                    # \"no bits"),
    "bit_sv_never": ("        sv = p > 31\n", "        sv = False\n"),
    "btst_sz_inverted": ("            return None, sv, p > 31 or not x >> p & 1",
                         "            return None, sv, p <= 31 and x >> p & 1 == 1"),
    "btst_writes": ("            return None, sv, p > 31 or not x >> p & 1",
                    "            return x, sv, p > 31 or not x >> p & 1"),
    "field_width_33": ("        if bit6 + len6 > 32:\n", "        if bit6 + len6 > 33:\n"),
    "spec_high_ignored": ("            if y >> 12:\n", "            if False:\n"),
    "spec_high_bit31_only": ("            if y >> 12:\n", "            if y >> 31:\n"),
    "fdep_se_no_fill": ("    if se and f >> (len6 - 1) & 1:\n", "    if False:\n"),
    "fdep_se_fill_from_bit31": ("    if se and f >> (len6 - 1) & 1:\n", "    if se and x >> 31:\n"),
    "fext_se_from_x31": ("    if se and r >> (len6 - 1) & 1:\n", "    if se and x >> 31:\n"),
    "fdep_keeps_low_bits": ("    r = f << bit6\n", "    r = (f << bit6) | (x & mask(bit6))\n"),
    "fext_no_mask": ("    r = (x >> bit6) & mask(len6)\n", "    r = x >> bit6\n"),
    "ss_kept": (SHF_LINE, "    return (st & ~(B[\"sv\"] | B[\"sz\"])) | (B[\"sv\"] if sv else 0) | (B[\"sz\"] if sz else 0)\n"),
    "alu_flags_cleared": (SHF_LINE, "    return (st & ~SHF & ~v3.ALU_ASTAT) | (B[\"sv\"] if sv else 0) | (B[\"sz\"] if sz else 0)\n"),
    "condition_before_register": (REG, "", COND, "    if any(ins[f] > 15 for f in used_fields(op)) and v6.cond_true(ins[\"cond\"], st & v3.ALL):\n"
                                  "        raise Rejected(\"register\", BAD_REGISTER)\n" + COND),
    "false_condition_checks_domain": (COND, "    operand(op, regs[ins[\"ry\"]] if op.endswith(\"_r\") else 0, ins[\"imm\"])\n" + COND),
    "no_dataex_rule": ("    if op.endswith(\"_i\") and kind_of(op) != \"field\" and not dataex_ok(ins[\"imm\"]):\n",
                       "    if False:\n"),
    "dataex_rule_on_fields": ("    if op.endswith(\"_i\") and kind_of(op) != \"field\" and not dataex_ok(ins[\"imm\"]):\n",
                              "    if op.endswith(\"_i\") and not dataex_ok(ins[\"imm\"]):\n"),
    "dataex_ignores_sign": ("    return imm >> 8 == (0xF if imm & 0x80 else 0)", "    return imm >> 8 in (0, 0xF)"),
    "imm_limit_256": ("ins[\"imm\"] >= 4096", "ins[\"imm\"] >= 256"),
    "register_before_imm": ("    if op.endswith(\"_i\") and ins[\"imm\"] >= 4096:\n        raise Rejected(\"imm12\", UNSUPPORTED)\n", "",
                            REG, REG + "    if op.endswith(\"_i\") and ins[\"imm\"] >= 4096:\n        raise Rejected(\"imm12\", UNSUPPORTED)\n"),
    "shifts_d_no_or": ("    d, st = _sh(\"or_lshift_i\", x, 16, st, z=d)", "    d, st = _sh(\"lshift_i\", x, 16, st)"),
    "shifts_xor_no_flags": ("    f, st = v8.xor_i32(a, c, st)", "    f = a ^ c"),
    "shifts_e_from_a": ("    t, st = _sh(\"ashift_i\", b, -4, st)", "    t, st = _sh(\"ashift_i\", a, -4, st)"),
    "fields_t_no_se": ("    t, st = _sh(\"or_fdep_se_i\", p, (4, 12), st, z=t)", "    t, st = _sh(\"or_fdep_i\", p, (4, 12), st, z=t)"),
    "fields_q_se": ("    q, st = _sh(\"or_fdep_i\", r4, (16, 8), st, z=q)", "    q, st = _sh(\"or_fdep_se_i\", r4, (16, 8), st, z=q)"),
    "fields_r_from_r3": ("    r, st = _sh(\"fdep_se_r\", r4, s, st)", "    r, st = _sh(\"fdep_se_r\", r3, s, st)"),
    "bits_else_pc": ("        raise reject(ENTRY + 8, \"count\")", "        raise reject(ENTRY + 9, \"count\")"),
    "bits_s_checked_on_both_paths": ("    if v6.cond_true(\"lt\", st & v3.ALL):",
                                     "    if not -31 <= s32(s) <= 31:\n        raise reject(ENTRY + 8, \"count\")\n"
                                     "    if v6.cond_true(\"lt\", st & v3.ALL):"),
    "bits_neg_ashift": ("        v, st = _sh(\"lshift_i\", x, -1, st)          # bits_neg",
                        "        v, st = _sh(\"ashift_i\", x, -1, st)          # bits_neg"),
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
        x = mod.run_kernel(r["kernel"], {k: int(v, 16) for k, v in r["inputs"].items()})
    except mod.Rejected as e:
        return ("error", e.error, f"{e.pc:08x}" if isinstance(e.pc, int) else None) if hasattr(e, "pc") \
            else ("model_error",)
    except (ValueError, AssertionError, IndexError, KeyError, TypeError):
        return ("model_error",)
    return ({k: f"{v:08x}" for k, v in x["out"].items()}, x["steps"], f"{x['st0']:06x}", f"{x['st1']:06x}")


class MutationV10(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = rows_v10(21065, 1024, "ops")
        cls.kernels = rows_v10(21065, 1024, "kernels")
        cls.want_ops = [s10.row_outcome(r) for r in cls.ops]
        cls.want_k = [kernel_second(s10, r) for r in cls.kernels]
        cls.src = (ORACLE / "v10_exact.py").read_text(encoding="utf-8")
        cls.sha = {m: hashlib.sha256(subprocess.run(
            [sys.executable, "-I", "-B", str(ORACLE / "generate_v10.py"), "--seed", "21065", "--count", "1024",
             "--mode", m], capture_output=True, check=True).stdout).hexdigest() for m in ("ops", "kernels")}

    def test_count(self):
        self.assertGreaterEqual(len(MUTATIONS), 30)

    def test_unmutated_agrees(self):
        mod = load(ORACLE / "v10_exact.py", "v10_exact_ref")
        self.assertEqual([model_ops(g10, r) for r in self.ops], self.want_ops)
        self.assertEqual([model_kernel(mod, r) for r in self.kernels], self.want_k)

    def test_each_mutation_is_caught(self):
        with tempfile.TemporaryDirectory(prefix="oracle-v10-mutation-") as td:
            tmp = Path(td)
            for f in ORACLE.glob("*.py"):
                shutil.copy(f, tmp / f.name)
            for name, pairs in MUTATIONS.items():
                with self.subTest(mutation=name):
                    src = self.src
                    for old, new in zip(pairs[::2], pairs[1::2]):
                        self.assertEqual(src.count(old), 1, (name, old))
                        src = src.replace(old, new)
                    (tmp / "v10_exact.py").write_text(src, encoding="utf-8")
                    mod = load(tmp / "v10_exact.py", "v10_exact_" + name)
                    saved = g10.v10
                    g10.v10 = mod
                    diff = 0
                    try:
                        for r, w in zip(self.ops, self.want_ops):
                            try:
                                diff += model_ops(g10, r) != w
                            except (ValueError, ArithmeticError, KeyError, IndexError, TypeError):
                                diff += 1
                    finally:
                        g10.v10 = saved
                    diff += sum(model_kernel(mod, r) != w for r, w in zip(self.kernels, self.want_k))
                    self.assertGreater(diff, 0, f"{name}: second method does not see the mutation")
                    changed = False
                    for m in ("ops", "kernels"):
                        p = subprocess.run([sys.executable, "-I", "-B", str(tmp / "generate_v10.py"), "--seed",
                                            "21065", "--count", "1024", "--mode", m], capture_output=True)
                        if p.returncode != 0 or hashlib.sha256(p.stdout).hexdigest() != self.sha[m]:
                            changed = True
                    self.assertTrue(changed, f"{name}: generator output unchanged")


if __name__ == "__main__":
    unittest.main()
