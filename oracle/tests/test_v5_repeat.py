"""oracle.v5.repeat: determinism, pinned hashes (also under python3.12 when
installed), seeds, count, fixed rows, widths, schema; older outputs
(v1 to v4) unchanged."""
import hashlib
import json
import re
import shutil
import subprocess
import unittest

from common_v5 import ORACLE, gen_v5
from common_v2 import run_script
import generate_v5 as g5

SHA = {
    "ops": "723ce5949d55254883831bcffee75f4282871bb7fe56919c70b35f1193183474",
    "kernels": "8018e41f783d739b3633307b4bb57f983b0f17145319dfd9c05bf90aed5a5b1d",
}
PINNED_OLD = {
    ("generate.py",): "e2eb62f186d50e16f32363f8dfebf289e6cc9b647225b7b75ec972cdb7978141",
    ("generate_v2.py", "--mode", "ssfr"): "1622258eae3adf55e2aeaad914daf5b356633ee45d5cefcafbe32c30301caa14",
    ("generate_v2.py", "--mode", "kernel"): "5494fe935806ed4d6af4fe4a388b5704c704a9bb587ca12b0a7c40a53e2e449a",
    ("generate_v3.py", "--mode", "ops"): "5cecf5a3549b4781e2fca718c85b97dd31aa56961e1dd3e9ae3b2149fd5c1927",
    ("generate_v3.py", "--mode", "kernels"): "2be4cd8f8c46e5feaf27b75a7586b1f700a6d36a9e7441778e66deb0ba6fcc37",
    ("generate_v4.py", "--mode", "ops"): "16f8a2689c64af6b8776721dba2888c71765d5064ee05c21a84b0e2cde6eb9dc",
    ("generate_v4.py", "--mode", "kernels"): "91ab443609c5682740e445f7e78176454e72931e0414619e8944b85d2639a3a1",
}
HEX8 = re.compile(r"^[0-9a-f]{8}$")
HEX5 = re.compile(r"^[0-7][0-9a-f]{4}$")
SCHEMA = {"ops": ("lab.v5ops.v1", "v5-ops"), "kernels": ("lab.v5kernels.v1", "v5-kernels")}
NFIXED = {"ops": 2 * (len(g5.g4.FIXED_OPS) + len(g5.FIXED_OVERLAP)), "kernels": len(g5.FIXED_KERNELS)}


class RepeatV5(unittest.TestCase):
    def test_byte_identical_and_pinned(self):
        for mode in SCHEMA:
            a, b = gen_v5(21065, 1024, mode), gen_v5(21065, 1024, mode)
            self.assertEqual(a, b)
            self.assertEqual(hashlib.sha256(a).hexdigest(), SHA[mode], mode)

    def test_other_python(self):
        exe = shutil.which("python3.12")
        if not exe:
            self.skipTest("python3.12 not installed")
        for mode in SCHEMA:
            out = subprocess.run([exe, "-I", "-B", str(ORACLE / "generate_v5.py"), "--seed", "21065",
                                  "--count", "1024", "--mode", mode], capture_output=True, check=True).stdout
            self.assertEqual(hashlib.sha256(out).hexdigest(), SHA[mode], mode)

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
            self.assertNotEqual(gen_v5(21065, 64, mode), gen_v5(21066, 64, mode))
            self.assertNotEqual(gen_v5(0, 64, mode), gen_v5(1, 64, mode))
            short = json.loads(gen_v5(21065, 100, mode))["rows"]
            long = json.loads(gen_v5(21065, 1024, mode))["rows"]
            self.assertEqual(short, long[:len(short)])

    def test_count_format(self):
        for mode, (schema, m) in SCHEMA.items():
            for count in (0, 1, 7, 1024):
                out = gen_v5(21065, count, mode)
                self.assertTrue(out.startswith(('{"schema":"%s","mode":"%s","rows":[\n' % (schema, m)).encode()))
                self.assertTrue(out.endswith(b"]}\n"))
                data = json.loads(out)
                self.assertEqual(list(data), ["schema", "mode", "rows"])
                rows = data["rows"]
                self.assertEqual(len(rows), NFIXED[mode] + count)
                for r in rows:
                    if mode == "ops":
                        for k in ("xm", "ym", "xa", "ya"):
                            if not (k in ("xm", "ym") and r["op"] == "addsub_f32"):
                                self.assertRegex(r[k], HEX8)
                        self.assertRegex(r["status_in"], HEX5)
                        self.assertIn(r["overlap"], ("none", "m=a", "m=s"))
                        if r["result"] is not None:
                            self.assertRegex(r["status_out"], HEX5)
                            for v in list(r["result"].values()) + list(r["written"].values()):
                                self.assertRegex(v, HEX8)
                        else:
                            self.assertIsNone(r["written"])
                            self.assertIsNone(r["status_out"])
                            self.assertEqual(r["error"], "unsupported_number")
                    else:
                        self.assertIn(r["kernel"], ("clip_hi_pc", "repeat_gain_pc", "mf_overlap"))
                        for v in r["inputs"].values():
                            self.assertRegex(v, HEX8)
                        if r["out"] is None:
                            self.assertEqual([r[k] for k in ("state", "steps", "status_out_00000",
                                                             "status_out_7ffff")], [None] * 4)
                            self.assertEqual(r["error"], "unsupported_number")
                            continue
                        for v in r["out"].values():
                            self.assertRegex(v, HEX8)
                        self.assertIs(type(r["steps"]), int)
                        for k in ("status_out_00000", "status_out_7ffff"):
                            self.assertRegex(r[k], HEX5)

    def test_bad_arguments(self):
        for args in (("--seed", "-1", "--count", "1", "--mode", "ops"),
                     ("--seed", "1", "--count", "-1", "--mode", "kernels"),
                     ("--seed", str(2 ** 64), "--count", "1", "--mode", "ops"),
                     ("--seed", "1", "--count", "1", "--mode", "ssfr"),
                     ("--seed", "1", "--count", "1")):
            p = run_script("generate_v5.py", *args, check=False)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertEqual(p.stdout, b"", args)


if __name__ == "__main__":
    unittest.main()
