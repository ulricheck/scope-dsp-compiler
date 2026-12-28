"""oracle.a8v11.repeat: the committed lab.a8v11.v1 rows and studio file have
their pinned hashes (also documented), the studio file regenerates
byte-identically (also under python3.11 / python3.12 when installed), and
the inputs (A8 manifest, a8v9 and a8v10 rows) are unchanged."""
import hashlib
import shutil
import subprocess
import unittest

from common_a8v11 import ORACLE, ROWS, SHA, STUDIO, STUDIO_SHA
from common_v2 import run_script
from test_a8v10_repeat import A8_MANIFEST_SHA, A8V9_SHA, SHA as A8V10_SHA


def sha(b):
    return hashlib.sha256(b).hexdigest()


class RepeatA8V11(unittest.TestCase):
    def test_pinned(self):
        self.assertEqual(sha(ROWS.read_bytes()), SHA)
        self.assertEqual(sha(STUDIO.read_bytes()), STUDIO_SHA)

    def test_documented(self):
        for f in ("A8V11-SCHEMA.md", "HANDOFF.md"):
            text = (ORACLE / f).read_text(encoding="utf-8")
            self.assertIn(SHA, text, f)
            self.assertIn(STUDIO_SHA, text, f)

    def test_studio_repeat(self):
        a = run_script("generate_a8v11.py", "--studio").stdout
        self.assertEqual(a, run_script("generate_a8v11.py", "--studio").stdout)
        self.assertEqual(sha(a), STUDIO_SHA)
        exes = [e for e in (shutil.which("python3.11"), shutil.which("python3.12")) if e]
        for exe in exes:
            out = subprocess.run([exe, "-I", "-B", str(ORACLE / "generate_a8v11.py"), "--studio"],
                                 capture_output=True, check=True).stdout
            self.assertEqual(sha(out), STUDIO_SHA, exe)

    def test_inputs_unchanged(self):
        self.assertEqual(sha((ORACLE / "a8" / "MANIFEST.sha256").read_bytes()), A8_MANIFEST_SHA)
        self.assertEqual(sha((ORACLE / "a8v9" / "rows.json").read_bytes()), A8V9_SHA)
        self.assertEqual(sha((ORACLE / "a8v10" / "rows.json").read_bytes()), A8V10_SHA)


if __name__ == "__main__":
    unittest.main()
