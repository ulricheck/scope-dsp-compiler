"""oracle.v3.repeat: determinism, pinned hashes, seeds, count, fixed rows, widths, schema."""
import hashlib
import json
import re
import unittest

from common_v3 import ORACLE, gen_v3
from common_v2 import run_script
import generate_v3 as g3

SHA = {
    "ops": "5cecf5a3549b4781e2fca718c85b97dd31aa56961e1dd3e9ae3b2149fd5c1927",
    "kernels": "2be4cd8f8c46e5feaf27b75a7586b1f700a6d36a9e7441778e66deb0ba6fcc37",
}
PINNED_OLD = {   # v1 and v2 outputs must stay byte-identical
    ("generate.py",): "e2eb62f186d50e16f32363f8dfebf289e6cc9b647225b7b75ec972cdb7978141",
    ("generate_v2.py", "--mode", "ssfr"): "1622258eae3adf55e2aeaad914daf5b356633ee45d5cefcafbe32c30301caa14",
    ("generate_v2.py", "--mode", "kernel"): "5494fe935806ed4d6af4fe4a388b5704c704a9bb587ca12b0a7c40a53e2e449a",
}
HEX8 = re.compile(r"^[0-9a-f]{8}$")
HEX5 = re.compile(r"^[0-7][0-9a-f]{4}$")
SCHEMA = {"ops": ("lab.v3ops.v1", "v3-ops"), "kernels": ("lab.v3kernels.v1", "v3-kernels")}
NFIXED = {"ops": 2 * len(g3.FIXED_OPS), "kernels": len(g3.FIXED_KERNELS)}


class RepeatV3(unittest.TestCase):
    def test_byte_identical_and_pinned(self):
        for mode in SCHEMA:
            a, b = gen_v3(21065, 1024, mode), gen_v3(21065, 1024, mode)
            self.assertEqual(a, b)
            self.assertEqual(hashlib.sha256(a).hexdigest(), SHA[mode], mode)

    def test_documented_hashes(self):
        text = (ORACLE / "ORACLE.md").read_text(encoding="utf-8")
        for h in SHA.values():
            self.assertIn(h, text)

    def test_old_outputs_unchanged(self):
        for args, h in PINNED_OLD.items():
            out = run_script(args[0], "--seed", 21065, "--count", 1024, *args[1:]).stdout
            self.assertEqual(hashlib.sha256(out).hexdigest(), h, args)

    def test_seeds_differ_and_prefix(self):
        for mode in SCHEMA:
            self.assertNotEqual(gen_v3(21065, 64, mode), gen_v3(21066, 64, mode))
            self.assertNotEqual(gen_v3(0, 64, mode), gen_v3(1, 64, mode))
            short = json.loads(gen_v3(21065, 100, mode))["rows"]
            long = json.loads(gen_v3(21065, 1024, mode))["rows"]
            self.assertEqual(short, long[:len(short)])

    def test_count_format_fixed_first(self):
        for mode, (schema, m) in SCHEMA.items():
            for count in (0, 1, 7, 1024):
                out = gen_v3(21065, count, mode)
                self.assertTrue(out.startswith(('{"schema":"%s","mode":"%s","rows":[\n' % (schema, m)).encode()))
                self.assertTrue(out.endswith(b"]}\n"))
                data = json.loads(out)
                self.assertEqual(list(data), ["schema", "mode", "rows"])
                rows = data["rows"]
                self.assertEqual(len(rows), NFIXED[mode] + count)
                for r in rows:
                    if mode == "ops":
                        for k in ("x", "status_in"):
                            self.assertRegex(r[k], HEX8 if k == "x" else HEX5)
                        if r["op"] == "pass_f32":
                            self.assertEqual(r["y"], "-")
                        else:
                            self.assertRegex(r["y"], HEX8)
                        if r["result"] is not None:
                            self.assertRegex(r["status_out"], HEX5)
                            if r["op"] == "comp_f32":
                                self.assertEqual(r["result"], "-")
                            else:
                                self.assertRegex(r["result"], HEX8)
                    else:
                        for v in r["inputs"].values():
                            self.assertRegex(v, HEX8)
                        for k in ("out", "state"):
                            if r[k] is not None:
                                self.assertRegex(r[k], HEX8)
                        for k in ("status_out_00000", "status_out_7ffff"):
                            if r[k] is not None:
                                self.assertRegex(r[k], HEX5)
            fixed = json.loads(gen_v3(21065, 0, mode))["rows"]
            if mode == "ops":
                want = [(op, x, y, st) for op, x, y, _, _ in g3.FIXED_OPS for st in ("00000", "7ffff")]
                self.assertEqual([(r["op"], r["x"], r["y"], r["status_in"]) for r in fixed], want)
            else:
                self.assertEqual([(r["kernel"], r["inputs"]) for r in fixed],
                                 [(k, i) for k, i, _, _ in g3.FIXED_KERNELS])

    def test_bad_arguments(self):
        for args in (("--seed", "-1", "--count", "1", "--mode", "ops"),
                     ("--seed", "1", "--count", "-1", "--mode", "kernels"),
                     ("--seed", str(2 ** 64), "--count", "1", "--mode", "ops"),
                     ("--seed", "1", "--count", "1", "--mode", "ssfr"),
                     ("--seed", "1", "--count", "1")):
            p = run_script("generate_v3.py", *args, check=False)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertEqual(p.stdout, b"", args)


if __name__ == "__main__":
    unittest.main()
