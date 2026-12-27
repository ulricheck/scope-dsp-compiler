"""oracle.a8.rows: lab.a8kernels.v1 rows regenerate byte for byte (also under
python3.11 and python3.12 when installed), match the committed oracle/a8 files
and their sha256 manifest, and follow the schema (A8-KERNELS-SCHEMA.md)."""
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from common_a8 import A8_DIR, COUNT, KERNELS, OUTCOMES, ORACLE, ROOT, SEED, io_columns, load

HEX8 = re.compile(r"^[0-9a-f]{8}$")
# Domain edges from experimental/llvm-sharc/HANDOFF.md that must be present (tag prefixes).
REQUIRED_TAGS = {
    "clip_knee": ["edge:t_eq_x", "edge:t_ulp_above", "edge:t_ulp_below"],
    "comp_knee": ["edge:t_eq_x", "edge:t_ulp_above"],
    "pow_n": [f"edge:n={n:08x}" for n in (0, 1, 2, 0xFFFE, 65535, 65536, 0xFFFFFFFF, 0x80000000, 0x7FFFFFFF,
                                          0xFFFF0001, 0x7FFF0000)],
    "q31_pan": ["edge:in=00000000", "edge:in=00000001", "edge:in=ffffffff", "edge:in=7fffffff", "edge:in=80000000",
                "edge:in=40000000", "edge:in=c0000000", "edge:in=00ffffff", "edge:tie_in=00000003",
                "edge:sh=ffffff80", "edge:sh=0000007f", "edge:sh=00000080", "edge:sh=ffffff7f", "edge:sh=00000000",
                "edge:sh=0000001f", "edge:sh=ffffffe1", "edge:sh=ffffffff", "edge:pan_one", "edge:pan_zero_in_neg"],
    "iclamp": ["edge:in=80000000", "edge:in=7fffffff", "edge:in=00000000", "edge:in=00000001", "edge:in=ffffffff",
               "edge:lo_eq_in", "edge:hi_eq_in", "edge:lo_gt_hi", "edge:full_range", "edge:lim_int_min",
               "edge:lim_minus_in"],
    "phase64": ["edge:carry_exact", "edge:wrap64", "edge:carry_hi_wrap", "edge:p_minus_1", "edge:zero"],
    "rect_limit": ["edge:in_plus0", "edge:in_minus0", "edge:ceil_eq_abs", "edge:ceil_abs_plus_ulp",
                   "edge:env_eq_abs"],
    "quant": [f"edge:tie_in={x:08x}" for x in (0x3F000000, 0x3FC00000, 0x40200000, 0xC0200000, 0xBF000000,
                                                0xBF800000, 0x40400000, 0xBFC00000)]
             + ["edge:knee=00000000", "edge:knee=01000000", "edge:knee=ff000000", "edge:sh=ffffff80",
                "edge:sh=0000007f", "edge:sh=00000080", "edge:v_2^31", "edge:v_-2^31"],
}


def generate(exe, out):
    subprocess.run([exe, "-I", "-B", str(ORACLE / "generate_a8.py"), "--seed", str(SEED), "--count", str(COUNT),
                    "--out", str(out)], check=True, capture_output=True)


def tree(d):
    return {p.name: p.read_bytes() for p in sorted(Path(d).iterdir())}


class RowsA8(unittest.TestCase):
    def test_regenerate_byte_identical(self):
        # twice with this interpreter, then python3.11 / python3.12 when installed
        exes = [sys.executable, sys.executable] + [e for e in (shutil.which("python3.11"), shutil.which("python3.12")) if e]
        committed = tree(A8_DIR)
        self.assertEqual(sorted(committed), sorted([f"{k}.tsv" for k in KERNELS] + ["MANIFEST.sha256"]))
        with tempfile.TemporaryDirectory() as tmp:
            for i, exe in enumerate(exes):
                out = Path(tmp) / f"r{i}"
                generate(exe, out)
                self.assertEqual(tree(out), committed, exe)
        rc = subprocess.run([sys.executable, "-I", "-B", str(ORACLE / "generate_a8.py"), "--check", str(A8_DIR)],
                            capture_output=True)
        self.assertEqual(rc.returncode, 0, rc.stderr)

    def test_manifest(self):
        lines = (A8_DIR / "MANIFEST.sha256").read_text(encoding="ascii").splitlines()
        self.assertEqual(len(lines), len(KERNELS))
        for line in lines:
            digest, name = line.split("  ")
            self.assertEqual(hashlib.sha256((A8_DIR / name).read_bytes()).hexdigest(), digest, name)

    def test_schema(self):
        for k in KERNELS:
            comments, header, rows = load(k)
            self.assertEqual(comments[0], "# lab.a8kernels.v1")
            ins, outs = io_columns(comments)
            stem = "clip_knee" if k == "clip_knee_abs" else k
            abi = [ln.split() for ln in (ROOT / "experimental/llvm-sharc/abi" / f"{stem}.abi").read_text().splitlines()
                   if ln.startswith("slot ")]
            self.assertEqual([(f[2], f[3], f[4], int(f[5], 16)) for f in abi],
                             [tuple(c.split()[2:5]) + (int(c.split()[5], 16),) for c in comments if c.startswith("# slot ")])
            self.assertEqual(header, ["idx", "tag", "outcome", *ins, *outs, "error"], k)
            self.assertGreaterEqual(len(rows), 150, k)
            seen = set()
            for i, r in enumerate(rows):
                self.assertEqual(r["idx"], str(i))
                self.assertIn(r["outcome"], OUTCOMES)
                key = tuple(r[c] for c in ins)
                self.assertNotIn(key, seen, (k, i))
                seen.add(key)
                for c in ins:
                    self.assertRegex(r[c], HEX8)
                if r["outcome"] == "rejected":
                    self.assertTrue(all(r[c] == "-" for c in outs), (k, i))
                    self.assertEqual(r["error"], "unsupported_number")
                else:
                    for c in outs:
                        self.assertRegex(r[c], HEX8)
                    self.assertEqual(r["error"], "-" if r["outcome"] == "ok" else "unsupported_number")
            tags = [r["tag"] for r in rows]
            for t in REQUIRED_TAGS.get(k, []):
                self.assertIn(t, tags, (k, t))
            n_ok = sum(r["outcome"] == "ok" for r in rows)
            self.assertGreaterEqual(n_ok, 100, k)


if __name__ == "__main__":
    unittest.main()
