"""mismatch.reject: corrupt / non-conforming captures are rejected; synthetic and
incomplete metadata can never be reported as hardware evidence."""
import hashlib
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script directory
from mmtest import AN, L, MISMATCH, MS, SC, make_set, tmpdir  # noqa: E402

KEYS = ["cal-t1", "sweep-pos-k1", "sweep-pos-k4", "sweep-pos-k7",
        "sweep-neg-k1", "sweep-neg-k4", "sweep-neg-k7"]


def rehash(d: Path):
    MS.write_sums(d, L.DATA_FILES)


def edit_manifest(d: Path, fn, reseal=False):
    p = d / "manifest.json"
    m = json.loads(p.read_text())
    fn(m)
    p.write_text(L.dump_json(m))
    MS.seal(d, allow_required=True) if reseal else rehash(d)


def cli(*args):
    return subprocess.run([sys.executable, "-I", "-B", str(MISMATCH / "analyze.py"), *map(str, args)],
                          capture_output=True, text=True)


class Reject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tmpdir()
        cls.base = Path(cls.td.name)
        MS.generate(cls.base / "stim", "digital_loopback")
        make_set(cls.base / "stim", cls.base / "good", {"law": "linear", "latency": 10}, KEYS)

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def copy(self, name):
        d = self.base / name
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(self.base / "good", d)
        return d

    def assert_rejected(self, d, needle):
        out = self.base / ("rep-" + d.name)
        r = cli(d, "--out", out)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        rep = json.loads((out / "mm001-report.json").read_text())
        self.assertEqual(rep["status"], "REJECTED")
        self.assertIsNone(rep["evidence"]["class"])
        self.assertIn(needle, rep["reason"])

    def test_good_set_is_synthetic_not_evidence(self):
        out = self.base / "rep-good"
        r = cli(self.base / "good", "--out", out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(L.SYNTHETIC_HEADLINE, r.stdout)
        rep = json.loads((out / "mm001-report.json").read_text())
        self.assertEqual(rep["evidence"], {"class": "TEST", "headline": L.SYNTHETIC_HEADLINE})
        self.assertEqual(rep["verdict_law"], "linear")
        self.assertIn(L.SYNTHETIC_HEADLINE, (out / "mm001-report.md").read_text())

    def test_missing_unit(self):
        d = self.copy("nounit")
        edit_manifest(d / "sweep-pos-k4", lambda m: m["parameters"][0].pop("unit"))
        self.assert_rejected(d, "missing unit")

    def test_bad_hash(self):
        d = self.copy("badhash")
        p = d / "sweep-neg-k1" / "response.f32le"
        b = bytearray(p.read_bytes())
        b[4000] ^= 1
        p.write_bytes(bytes(b))
        self.assert_rejected(d, "hash mismatch response.f32le")

    def test_template_without_response(self):
        self.assert_rejected(self.base / "stim" / "sweep-pos-k1", "response.f32le missing")

    def test_stimulus_not_plan(self):
        d = self.copy("stim-mod")
        p = d / "sweep-pos-k1" / "stimulus.f32le"
        x = L.read_f32(p)
        x[100] = 0.25
        p.write_bytes(L.pack_f32(x))
        rehash(d / "sweep-pos-k1")
        self.assert_rejected(d, "stimulus.f32le differs from the plan")

    def test_events_not_plan(self):
        d = self.copy("ev-mod")
        p = d / "sweep-pos-k1" / "events.json"
        ev = json.loads(p.read_text())
        ev["events"][2]["sample"] += 1
        p.write_text(json.dumps(ev))
        rehash(d / "sweep-pos-k1")
        self.assert_rejected(d, "events.json differs from the plan")

    def test_undeclared_stray_file(self):
        d = self.copy("stray")
        (d / "sweep-pos-k7" / "vol.f32le").write_bytes((d / "sweep-pos-k7" / "stimulus.f32le").read_bytes())
        self.assert_rejected(d, "undeclared file vol.f32le")

    def test_vol_channel_wrong_unit(self):
        d = self.copy("volunit")
        k = d / "sweep-pos-k1"
        SC.synthesize(self.base / "stim" / "sweep-pos-k1", k, {"law": "linear", "latency": 10,
                                                                "vol_channel": "nominal"})
        edit_manifest(k, lambda m: m["extra_files"][0].update(unit="volts"), reseal=True)
        self.assert_rejected(d, "unit vol_code_over_2^31")

    def test_tolerance_changed_after_collection(self):
        d = self.copy("tol")
        edit_manifest(d / "cal-t1", lambda m: m["tolerance"].update(max_abs=1e-3))
        self.assert_rejected(d, "pre-fixed plan tolerance")

    def test_plan_hash_mismatch(self):
        d = self.copy("plan")
        edit_manifest(d / "cal-t1", lambda m: m["mm001"].update(plan_sha256="0" * 64))
        self.assert_rejected(d, "plan_sha256")

    def test_duplicate_and_mixed(self):
        with self.assertRaises(AN.Rejected):
            AN.analyse([self.base / "good" / "cal-t1", self.base / "good" / "cal-t1"])
        d = self.copy("mixed")
        edit_manifest(d / "cal-t1", lambda m: m["mm001"].update(path_class="analog"), reseal=True)
        self.assert_rejected(d, "mixed path classes")

    def test_graph_synthetic_flag_wins(self):
        d = self.copy("graphsyn")
        for k in KEYS:
            edit_manifest(d / k, lambda m: m.update(synthetic=False))
        rep = AN.analyse(AN.collect([d]))
        self.assertEqual(rep["evidence"]["headline"], L.SYNTHETIC_HEADLINE)   # graph.json still synthetic

    def test_required_marker_blocks_evidence(self):
        d = self.copy("required")
        for k in KEYS:
            edit_manifest(d / k, lambda m: m.update(synthetic=False))
            g = json.loads((d / k / "graph.json").read_text())
            g["synthetic"] = False
            (d / k / "graph.json").write_text(L.dump_json(g))
            edit_manifest(d / k, lambda m: m["mm001"].update(operator="REQUIRED: operator id"), reseal=True)
        rep = AN.analyse(AN.collect([d]))
        self.assertIsNone(rep["evidence"]["class"])
        self.assertTrue(rep["evidence"]["headline"].startswith("INCOMPLETE METADATA"))
        self.assertIn("mm001.operator", rep["unfilled_required"]["cal-t1"])

    def test_incomplete_set(self):
        rep = AN.analyse([self.base / "good" / k for k in KEYS[:4]])
        self.assertIn("INCOMPLETE_SET", rep["flags"])
        self.assertTrue(rep["verdict_law"].startswith("INCONCLUSIVE"))
        self.assertIn("sweep-neg-k1", rep["missing_runs"])

    def test_inputs_never_modified(self):
        before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.base / "good").rglob("*") if p.is_file()}
        cli(self.base / "good", "--out", self.base / "rep-ro")
        after = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.base / "good").rglob("*") if p.is_file()}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main(verbosity=2)
