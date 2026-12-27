"""oracle.v8.repeat: determinism, pinned hashes (also under python3.11 and
python3.12 when installed), seeds, count, fixed rows, widths, schema; older
outputs (v1 to v7, 13 hashes) unchanged."""
import hashlib
import json
import re
import shutil
import subprocess
import unittest

from common_v8 import KEYS, ORACLE, ROW_IN, ROW_OUT, gen_v8
from common_v2 import run_script
import generate_v8 as g8

SHA = {
    "ops": "787a05ff2a548cae2e406e2be3cfed444ef44abfbf0a7f18c5a2a6a8afea9111",
    "kernels": "e5514965be3b0e40a2b4338d2e86a4e9ff60104ab6cc0508551a25e3c35d3941",
}
PINNED_OLD = {
    ("generate.py",): "e2eb62f186d50e16f32363f8dfebf289e6cc9b647225b7b75ec972cdb7978141",
    ("generate_v2.py", "--mode", "ssfr"): "1622258eae3adf55e2aeaad914daf5b356633ee45d5cefcafbe32c30301caa14",
    ("generate_v2.py", "--mode", "kernel"): "5494fe935806ed4d6af4fe4a388b5704c704a9bb587ca12b0a7c40a53e2e449a",
    ("generate_v3.py", "--mode", "ops"): "5cecf5a3549b4781e2fca718c85b97dd31aa56961e1dd3e9ae3b2149fd5c1927",
    ("generate_v3.py", "--mode", "kernels"): "2be4cd8f8c46e5feaf27b75a7586b1f700a6d36a9e7441778e66deb0ba6fcc37",
    ("generate_v4.py", "--mode", "ops"): "16f8a2689c64af6b8776721dba2888c71765d5064ee05c21a84b0e2cde6eb9dc",
    ("generate_v4.py", "--mode", "kernels"): "91ab443609c5682740e445f7e78176454e72931e0414619e8944b85d2639a3a1",
    ("generate_v5.py", "--mode", "ops"): "723ce5949d55254883831bcffee75f4282871bb7fe56919c70b35f1193183474",
    ("generate_v5.py", "--mode", "kernels"): "8018e41f783d739b3633307b4bb57f983b0f17145319dfd9c05bf90aed5a5b1d",
    ("generate_v6.py", "--mode", "ops"): "a05b382a07110e0739284b8cd9b0901da0bee2a178b4c575e07d2dcb86c6bfad",
    ("generate_v6.py", "--mode", "kernels"): "f561a0a00ebf2379f26b3cd4d709c39bcb3178bde6498614ffe9f42290ba4fcc",
    ("generate_v7.py", "--mode", "ops"): "e56aa39358d49a83a3e68469fbffcedd07975179e060c1d5d05386d94ace4bd3",
    ("generate_v7.py", "--mode", "kernels"): "d6e0ebe0072e39bf956a9828a7fb67154165ca2e8b3217bbbe228eba1d931486",
}
HEX8 = re.compile(r"^[0-9a-f]{8}$")
HEX5 = re.compile(r"^[0-7][0-9a-f]{4}$")
SCHEMA = {"ops": ("lab.v8ops.v1", "v8-ops"), "kernels": ("lab.v8kernels.v1", "v8-kernels")}
NFIXED = {"ops": len(g8.FIXED_OPS), "kernels": len(g8.FIXED_KERNELS)}
ERRORS = ("unsupported", "bad_register", "unsupported_state", "unsupported_number")
CONDS = ("always", "eq", "ne", "lt", "ge", "le", "gt")


class RepeatV8(unittest.TestCase):
    def test_byte_identical_and_pinned(self):
        for mode in SCHEMA:
            a, b = gen_v8(21065, 1024, mode), gen_v8(21065, 1024, mode)
            self.assertEqual(a, b)
            self.assertEqual(hashlib.sha256(a).hexdigest(), SHA[mode], mode)

    def test_other_python(self):
        exes = [e for e in (shutil.which("python3.11"), shutil.which("python3.12")) if e]
        if not exes:
            self.skipTest("neither python3.11 nor python3.12 installed")
        for exe in exes:
            for mode in SCHEMA:
                out = subprocess.run([exe, "-I", "-B", str(ORACLE / "generate_v8.py"), "--seed", "21065",
                                      "--count", "1024", "--mode", mode], capture_output=True, check=True).stdout
                self.assertEqual(hashlib.sha256(out).hexdigest(), SHA[mode], (exe, mode))

    def test_documented_hashes(self):
        for f in ("ORACLE.md", "HANDOFF.md"):
            text = (ORACLE / f).read_text(encoding="utf-8")
            for h in SHA.values():
                self.assertIn(h, text, f)

    def test_old_outputs_unchanged(self):
        for args, h in PINNED_OLD.items():
            out = run_script(args[0], "--seed", 21065, "--count", 1024, *args[1:]).stdout
            self.assertEqual(hashlib.sha256(out).hexdigest(), h, args)

    def test_seeds_differ_and_prefix(self):
        for mode in SCHEMA:
            self.assertNotEqual(gen_v8(21065, 64, mode), gen_v8(21066, 64, mode))
            self.assertNotEqual(gen_v8(0, 64, mode), gen_v8(1, 64, mode))
            short = json.loads(gen_v8(21065, 100, mode))["rows"]
            long = json.loads(gen_v8(21065, 1024, mode))["rows"]
            self.assertEqual(short, long[:len(short)])

    def test_count_format(self):
        for mode, (schema, m) in SCHEMA.items():
            for count in (0, 1, 7, 1024):
                out = gen_v8(21065, count, mode)
                self.assertTrue(out.startswith(('{"schema":"%s","mode":"%s","rows":[\n' % (schema, m)).encode()))
                self.assertTrue(out.endswith(b"]}\n"))
                data = json.loads(out)
                self.assertEqual(list(data), ["schema", "mode", "rows"])
                rows = data["rows"]
                self.assertEqual(len(rows), NFIXED[mode] + count)
                for r in rows:
                    if mode == "ops":
                        self.check_ops_row(r)
                    else:
                        self.check_kernel_row(r)

    def check_kernel_row(self, r):
        self.assertIn(r["kernel"], g8.KERNEL_NAMES)
        self.assertEqual(list(r["inputs"]), list(g8.v8.KERNELS[r["kernel"]][0]))
        for v in r["inputs"].values():
            self.assertRegex(v, HEX8)
        if r["out"] is None:
            self.assertEqual(list(r), KEYS + ["error"])
            self.assertEqual([r[k] for k in KEYS[2:]], [None] * 7)
            self.assertEqual(r["error"], "unsupported_number")
            return
        self.assertEqual(list(r), KEYS)
        self.assertEqual(list(r["out"]), list(g8.v8.KERNELS[r["kernel"]][1]))
        self.assertEqual(list(r["state"]), list(g8.v8.KERNELS[r["kernel"]][2]))
        for v in list(r["out"].values()) + list(r["state"].values()):
            self.assertRegex(v, HEX8)
        self.assertIs(type(r["steps"]), int)
        self.assertEqual((r["max_depth"], r["max_loops"]), (0, 0))
        for k in ("status_out_00000", "status_out_7ffff"):
            self.assertRegex(r[k], HEX5)

    def check_ops_row(self, r):
        self.assertEqual(list(r), list(ROW_IN + ROW_OUT))
        self.assertIn(r["op"], g8.v8.OP_NAMES)
        self.assertIn(r["cond"], CONDS)
        for k in ("rn", "rx", "ry"):
            self.assertIs(type(r[k]), int)
            self.assertTrue(0 <= r[k] <= 31)
        self.assertRegex(r["status_in"], HEX5)
        for k, v in r["in"].items():
            self.assertRegex(k, r"^R([0-9]|1[0-5])$")
            self.assertRegex(v, HEX8)
        if r["status"] != "ok":
            self.assertIn(r["status"], ERRORS)
            return
        self.assertIn(r["computed"], (True, False))
        self.assertRegex(r["status_out"], HEX5)
        for k, v in r["result"].items():
            self.assertEqual(k, f"R{r['rn']}")
            self.assertRegex(v, HEX8)

    def test_bad_arguments(self):
        for args in (("--seed", "-1", "--count", "1", "--mode", "ops"),
                     ("--seed", "1", "--count", "-1", "--mode", "kernels"),
                     ("--seed", str(2 ** 64), "--count", "1", "--mode", "ops"),
                     ("--seed", "1", "--count", "1", "--mode", "ssfr"),
                     ("--seed", "1", "--count", "1")):
            p = run_script("generate_v8.py", *args, check=False)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertEqual(p.stdout, b"", args)


if __name__ == "__main__":
    unittest.main()
