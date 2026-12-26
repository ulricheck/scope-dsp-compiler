"""oracle.v2.repeat: determinism, pinned hashes, seeds, count, fixed rows, widths, schema."""
import hashlib
import json
import re
import unittest

from common_v2 import ORACLE, gen_v2, run_script
import generate_v2 as g2

# Canonical hashes of `--seed 21065 --count 1024`, also recorded in ORACLE.md.
SHA = {
    "ssfr": "1622258eae3adf55e2aeaad914daf5b356633ee45d5cefcafbe32c30301caa14",
    "kernel": "5494fe935806ed4d6af4fe4a388b5704c704a9bb587ca12b0a7c40a53e2e449a",
}
SHA_F32STATUS = "745fd575fdfeda03eadfdeca2bd9ba6165e3c3c5a8921399f5e82ae89432b678"
HEX8 = re.compile(r"^[0-9a-f]{8}$")
HEX2 = re.compile(r"^[0-9a-f]{2}$")
SCHEMA = {"ssfr": ("lab.ssfr.v1", "ssfr-1.31"), "kernel": ("lab.gainkernel.v1", "sync-gain-1.31")}
FIXED = {"ssfr": g2.FIXED_SSFR, "kernel": g2.FIXED_KERNEL}


class RepeatV2(unittest.TestCase):
    def test_byte_identical_and_pinned(self):
        for mode in SCHEMA:
            a, b = gen_v2(21065, 1024, mode), gen_v2(21065, 1024, mode)
            self.assertEqual(a, b)
            self.assertEqual(hashlib.sha256(a).hexdigest(), SHA[mode], mode)
        f = run_script("f32_status.py", "--seed", 21065, "--count", 1024).stdout
        self.assertEqual(f, run_script("f32_status.py", "--seed", 21065, "--count", 1024).stdout)
        self.assertEqual(hashlib.sha256(f).hexdigest(), SHA_F32STATUS)

    def test_documented_hashes(self):
        text = (ORACLE / "ORACLE.md").read_text(encoding="utf-8")
        for h in (*SHA.values(), SHA_F32STATUS):
            self.assertIn(h, text)

    def test_seeds_and_modes_differ(self):
        for mode in SCHEMA:
            self.assertNotEqual(gen_v2(21065, 64, mode), gen_v2(21066, 64, mode))
            self.assertNotEqual(gen_v2(0, 64, mode), gen_v2(1, 64, mode))
        ssfr = json.loads(gen_v2(21065, 64, "ssfr"))["rows"]
        kern = json.loads(gen_v2(21065, 64, "kernel"))["rows"]
        self.assertNotEqual(ssfr, kern)

    def test_prefix_stable(self):
        for mode in SCHEMA:
            short = json.loads(gen_v2(21065, 100, mode))["rows"]
            long = json.loads(gen_v2(21065, 1024, mode))["rows"]
            self.assertEqual(short, long[:len(short)])

    def test_count_fixed_rows_format(self):
        for mode, (schema, m) in SCHEMA.items():
            fixed = [[x, y, r, st] for x, y, r, st, _ in FIXED[mode]]
            for count in (0, 1, 7, 1024):
                out = gen_v2(21065, count, mode)
                self.assertTrue(out.startswith(('{"schema":"%s","mode":"%s","rows":[\n' % (schema, m)).encode()))
                self.assertTrue(out.endswith(b"]}\n"))
                data = json.loads(out)
                self.assertEqual(list(data), ["schema", "mode", "rows"])
                self.assertEqual((data["schema"], data["mode"]), (schema, m))
                rows = data["rows"]
                self.assertEqual(len(rows), len(fixed) + count)
                self.assertEqual(rows[:len(fixed)], fixed)
                self.assertEqual(len({(r[0], r[1]) for r in rows}), len(rows))   # distinct pairs
                for r in rows:
                    self.assertEqual(len(r), 4)
                    for h in r[:3]:
                        self.assertRegex(h, HEX8)
                    self.assertRegex(r[3], HEX2)

    def test_fixed_rows_required_cases(self):
        s = {(x, y) for x, y, *_ in g2.FIXED_SSFR}
        for pair in [("00000000", "00000000"), ("40000000", "40000000"), ("c0000000", "40000000"),
                     ("80000000", "7fffffff"), ("7fffffff", "00000003"), ("80000001", "00000003"),
                     ("7fffffff", "7fffffff"), ("12345678", "00000000"), ("12345678", "7fffffff")]:
            self.assertIn(pair, s)
        k = {(x, y) for x, y, *_ in g2.FIXED_KERNEL}
        self.assertTrue(any(y == "00000000" for _, y in k))
        self.assertTrue(any(y == "7fffffff" for _, y in k))

    def test_bad_arguments(self):
        for args in (("--seed", "-1", "--count", "1", "--mode", "ssfr"),
                     ("--seed", "1", "--count", "-1", "--mode", "ssfr"),
                     ("--seed", str(2 ** 64), "--count", "1", "--mode", "kernel"),
                     ("--seed", "x", "--count", "1", "--mode", "ssfr"),
                     ("--seed", "1", "--count", "1", "--mode", "f32"),
                     ("--seed", "1", "--count", "1"),
                     ("--count", "1", "--mode", "ssfr")):
            p = run_script("generate_v2.py", *args, check=False)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertEqual(p.stdout, b"", args)

    def test_g1_untouched(self):
        p = run_script("generate.py", "--seed", 21065, "--count", 1024)
        self.assertEqual(hashlib.sha256(p.stdout).hexdigest(),
                         "e2eb62f186d50e16f32363f8dfebf289e6cc9b647225b7b75ec972cdb7978141")


if __name__ == "__main__":
    unittest.main()
