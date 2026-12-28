"""oracle.a8v10.mutation: each mutation (one or more replacements in a copy of
a8v10_exact.py, in a tempfile directory; set TMPDIR to keep it in scratch)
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

from common_a8v10 import COUNT, ORACLE, ROWS, committed, expect
import a8v10_second as s2
import generate_a8v10 as g

MUTATIONS = {
    "count_32_allowed": ("if not 0 <= n <= 31:", "if not 0 <= n <= 32:"),
    "negative_count_reverses": ("def shl(x, n):\n    return (x << _count(n)) & M32",
                                "def shl(x, n):\n    return (x << n) & M32 if n >= 0 else (x & M32) >> -n",
                                "def ashr(x, n):\n    return (s32(x) >> _count(n)) & M32",
                                "def ashr(x, n):\n    return (s32(x) >> n) & M32 if n >= 0 else (x << -n) & M32",
                                "def lshr(x, n):\n    return (x & M32) >> _count(n)",
                                "def lshr(x, n):\n    return (x & M32) >> n if n >= 0 else (x << -n) & M32"),
    "bitcrush_count_mod_32": ("x, s = i[\"in\"], s32(i[\"drop\"])", "x, s = i[\"in\"], i[\"drop\"] & 31"),
    "bitcrush_wrong_class": ("raise Rejected(\"shift_count\", NUMBER)", "raise Rejected(\"shift_count\", \"unsupported_state\")"),
    "bitcrush_q_not_shifted_back": ("        c = shl(a, s)", "        c = a"),
    "bitcrush_u_arith": ("        u = lshr(x, s)", "        u = ashr(x, s)"),
    "bitcrush_g_by_2": ("\"g\": ashr(x, 3)", "\"g\": ashr(x, 2)"),
    "bitcrush_qf_of_x": ("\"qf\": float_q31(c)", "\"qf\": float_q31(x)"),
    "float_round_nearest": ("        m >>= bl - 24                            # truncate",
                            "        m = (m + (1 << (bl - 25))) >> (bl - 24)  # truncate"),
    "float_scale_2_30": ("    e = (bl - 1) - 31", "    e = (bl - 1) - 30"),
    "float_no_normalise": ("        m <<= 24 - bl", "        pass"),
    "float_magnitude_unsigned": ("    sign, m = (1, -v) if v < 0 else (0, v)", "    sign, m = (1, x & M32) if v < 0 else (0, v)"),
    "xorshift_shift_12": ("    x ^= shl(x, 13)", "    x ^= shl(x, 12)"),
    "xorshift_right_arith": ("    x ^= lshr(x, 17)", "    x ^= ashr(x, 17)"),
    "xorshift_state_not_saved": ("    return out, {\"state\": x}", "    return out, {\"state\": i[\"state\"]}"),
    "noise24_logical": ("\"noise24\": ashr(x, 8)", "\"noise24\": lshr(x, 8)"),
    "field_ua_11_bits": ("\"ua\": lshr(w, 4) & 0xFFF,", "\"ua\": lshr(w, 4) & 0x7FF,"),
    "field_sb_unsigned": ("\"sb\": ashr(shl(w, 8), 20),", "\"sb\": lshr(shl(w, 8), 20),"),
    "field_s16_at_bit_0": ("\"s16\": sext(lshr(w, 4), 16),", "\"s16\": sext(w, 16),"),
    "field_s8_unsigned": ("\"s8\": sext(w, 8),", "\"s8\": w & 0xFF,"),
    "field_b_unmasked": ("    p |= shl(i[\"b\"] & 0xFFF, 8)", "    p |= shl(i[\"b\"], 8)"),
    "field_flag_bit_3": ("    p |= shl(1, 2)", "    p |= shl(1, 3)"),
    "field_pk2_shift_15": ("shl(i[\"c\"], 16) | (w & 0xFFFF)", "shl(i[\"c\"], 15) | (w & 0xFFFF)"),
    "flag_clr_bit_16": ("\"clr\": x & ~shl(1, 17) & M32,", "\"clr\": x & ~shl(1, 16) & M32,"),
    "flag_tgl_bit_30": ("    t = x ^ shl(1, 31)", "    t = x ^ shl(1, 30)"),
    "rot7_as_rot8": ("\"r7\": shl(x, 7) | lshr(x, 25),", "\"r7\": shl(x, 7) | lshr(x, 24),"),
    "rr_as_rl": ("\"rr\": lshr(x, k & 31) | shl(x, (0 - k) & 31),", "\"rr\": shl(x, k & 31) | lshr(x, (0 - k) & 31),"),
    "rotate_mask_63": ("\"rl\": shl(x, k & 31) | lshr(x, (0 - k) & 31),", "\"rl\": shl(x, k & 63) | lshr(x, (0 - k) & 31),"),
    "rotate_k_signed_mod": ("\"rl\": shl(x, k & 31) | lshr(x, (0 - k) & 31),",
                            "\"rl\": shl(x, abs(s32(k)) % 32) | lshr(x, (32 - abs(s32(k)) % 32) % 32),"),
    "mix_shift_8": ("\"mix\": t | lshr(x, 9),", "\"mix\": t | lshr(x, 8),"),
}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def model(gen, r):
    slots = gen.k10.KERNELS[r["kernel"]][0]
    row, _ = gen.make_row(r["kernel"], {s: int(r["inputs"][s], 16) for s in slots}, r["tag"], r["chain"], r["seq"],
                          r["i7"])
    return expect(row)


class MutationA8V10(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = committed()
        cls.want = [s2.outcome(r) for r in cls.rows]
        cls.src = (ORACLE / "a8v10_exact.py").read_text(encoding="utf-8")
        cls.sha = hashlib.sha256(ROWS.read_bytes()).hexdigest()

    def test_count(self):
        self.assertGreaterEqual(len(MUTATIONS), 25)

    def test_unmutated_agrees(self):
        self.assertEqual([model(g, r) for r in self.rows], self.want)

    def test_each_mutation_is_caught(self):
        with tempfile.TemporaryDirectory(prefix="oracle-a8v10-mutation-") as td:
            tmp = Path(td)
            for f in ORACLE.glob("*.py"):
                shutil.copy(f, tmp / f.name)
            for name, pairs in MUTATIONS.items():
                with self.subTest(mutation=name):
                    src = self.src
                    for old, new in zip(pairs[::2], pairs[1::2]):
                        self.assertEqual(src.count(old), 1, (name, old))
                        src = src.replace(old, new)
                    (tmp / "a8v10_exact.py").write_text(src, encoding="utf-8")
                    mod = load(tmp / "a8v10_exact.py", "a8v10_exact_" + name)
                    saved = g.k10
                    g.k10 = mod
                    diff = 0
                    try:
                        for r, w in zip(self.rows, self.want):
                            try:
                                diff += model(g, r) != w
                            except (ValueError, ArithmeticError, KeyError, IndexError, TypeError):
                                diff += 1
                    finally:
                        g.k10 = saved
                    self.assertGreater(diff, 0, f"{name}: second method does not see the mutation")
                    p = subprocess.run([sys.executable, "-I", "-B", str(tmp / "generate_a8v10.py"), "--seed", "21065",
                                        "--count", str(COUNT)], capture_output=True)
                    self.assertTrue(p.returncode != 0 or hashlib.sha256(p.stdout).hexdigest() != self.sha,
                                    f"{name}: generator output unchanged")


if __name__ == "__main__":
    unittest.main()
