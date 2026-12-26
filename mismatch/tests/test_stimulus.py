"""mismatch.stimulus: deterministic MM-001 stimulus templates, layout, SSFR and law sources."""
import filecmp
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script directory
from mmtest import AN, L, MS, MISMATCH, ROOT, SC, tmpdir  # noqa: E402

import validate_capture as vc  # noqa: E402  oracle (added to sys.path by mm001lib.add_paths)

PLAN, PLAN_SHA = L.load_plan()


def tree_equal(a: Path, b: Path) -> bool:
    fa = sorted(p.relative_to(a) for p in a.rglob("*"))
    fb = sorted(p.relative_to(b) for p in b.rglob("*"))
    return fa == fb and all((a / p).is_dir() or filecmp.cmp(a / p, b / p, shallow=False) for p in fa)


class Stimulus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tmpdir()
        cls.base = Path(cls.td.name)
        MS.generate(cls.base / "a", "digital_loopback")
        MS.generate(cls.base / "b", "digital_loopback")

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def test_deterministic_and_pinned(self):
        self.assertTrue(tree_equal(self.base / "a", self.base / "b"))
        self.assertEqual(MS.set_digest(self.base / "a", PLAN), PLAN["stimulus_set_sha256"])
        self.assertEqual(len(L.run_keys(PLAN)), 3 + 2 * 7)

    def test_cli_generate_matches(self):
        out = self.base / "cli"
        r = subprocess.run([sys.executable, "-I", "-B", str(MISMATCH / "make_stimulus.py"), "generate", str(out)],
                           capture_output=True, text=True, check=True)
        self.assertIn(PLAN["stimulus_set_sha256"], r.stdout)
        self.assertTrue(tree_equal(self.base / "a", out))

    def test_layout(self):
        x = L.stimulus(PLAN, "sweep-neg-k4")
        self.assertEqual(len(x), 15360)
        self.assertEqual((x[0], x[5759], x[5760], x[7680], x[7681], x[9600], x[11520]),
                         (-0.5, -0.5, 0.0, -0.25, 0.0, 0.5, 0.0))
        ev = L.events(PLAN, "sweep-pos-k7")
        self.assertEqual([e["sample"] for e in ev], [0, 967, 1927, 2887, 3847])
        self.assertEqual([e["value"] for e in ev], [0, 1 << 29, 1 << 30, 3 << 29, (1 << 31) - 1])
        c = L.stimulus(PLAN, "cal-t2")
        self.assertEqual((c[1919], c[1920], c[3840], c[5760]), (0.0, 0.5, -0.5, 0.0))
        self.assertEqual(L.events(PLAN, "cal-t1"), [{"param": "Vol", "sample": 0, "value": (1 << 31) - 1}])

    def test_template_fails_only_for_documented_reasons(self):
        errs = vc.validate(self.base / "a" / "sweep-pos-k1")
        self.assertEqual(sorted(errs), sorted([
            "SHA256SUMS must list exactly ['events.json', 'graph.json', 'manifest.json', 'response.f32le', "
            "'stimulus.f32le']",
            "utc_timestamp must be ISO-8601 UTC ending in Z",
            "response.f32le missing"]))

    def test_filled_template_passes_validator(self):
        out = SC.synthesize(self.base / "a" / "cal-t1", self.base / "filled", {"law": "linear", "latency": 3})
        self.assertEqual(vc.validate(out), [])
        r = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "oracle" / "validate_capture.py"), str(out)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_plan_digest_unchanged_by_vol_channel(self):
        # the optional Vol channel (plan.json vol_channel) must not alter the stimulus set
        self.assertEqual(PLAN["stimulus_set_sha256"],
                         "3b45b1bd002b89a951bb9e36055f1afccf58cd329ca86bf045b0baf5896d7540")
        self.assertEqual(MS.set_digest(self.base / "a", PLAN), PLAN["stimulus_set_sha256"])

    def test_seal_with_vol_channel_passes_validator(self):
        out = SC.synthesize(self.base / "a" / "sweep-neg-k4", self.base / "vol",
                            {"law": "linear", "latency": 3, "vol_channel": "nominal"})
        m = json.loads((out / "manifest.json").read_text())
        self.assertEqual(m["extra_files"][0]["sha256"], L.sha256_file(out / "vol.f32le"))
        self.assertIn("vol.f32le", (out / "SHA256SUMS").read_text())
        self.assertEqual(vc.validate(out), [])
        # vol.f32le rewritten and resealed: still valid; rewritten without reseal: rejected
        v = L.read_f32(out / "vol.f32le")
        v[0] = 0.5
        (out / "vol.f32le").write_bytes(L.pack_f32(v))
        self.assertTrue(any("vol.f32le" in e for e in vc.validate(out)))
        MS.seal(out)
        self.assertEqual(vc.validate(out), [])

    def test_undeclared_stray_file_rejected(self):
        out = SC.synthesize(self.base / "a" / "cal-t1", self.base / "stray", {"law": "linear", "latency": 3})
        (out / "notes.txt").write_text("operator scribble")
        self.assertIn("undeclared file notes.txt", vc.validate(out))
        MS.seal(out)   # sealing does not legitimise an undeclared file
        self.assertIn("undeclared file notes.txt", vc.validate(out))

    def test_seal_refuses_unfilled(self):
        import shutil
        d = self.base / "seal"
        shutil.copytree(self.base / "a" / "sweep-pos-k1", d)
        (d / "response.f32le").write_bytes((d / "stimulus.f32le").read_bytes())
        with self.assertRaises(SystemExit):
            MS.seal(d)
        missing = MS.seal(d, allow_required=True)
        self.assertIn("utc_timestamp", missing)
        self.assertIn("mm001.vol_event_source", missing)

    def test_ssfr_contract(self):
        h = 1 << 30
        self.assertEqual(L.ssfr(h, h), (1 << 29,))
        self.assertEqual(L.ssfr(h, (1 << 31) - 1), ((1 << 30) - 1, 1 << 30))   # exact tie: ambiguous
        self.assertEqual(L.ssfr(-h, 1 << 29), (-(1 << 28),))
        self.assertEqual(L.ssfr(1 << 29, (1 << 31) - 1), (1 << 29,))                # F > 2^31 rounds up
        with self.assertRaises(ValueError):
            L.ssfr(-(1 << 31), -(1 << 31))
        self.assertEqual(L.ssfr_f32_candidates(0.5, (1 << 31) - 1), (0.5,))

    def test_law_sources(self):
        half = 1 << 30
        self.assertEqual(L.law_gain("linear", half), 0.5)
        self.assertEqual(L.law_gain("square", half), 0.25)
        self.assertEqual(L.law_gain("u4", half), 0.0625)
        self.assertAlmostEqual(L.law_gain("exp50", half), (50 ** 0.5 - 1) / 49, places=15)
        for law in L.LAWS:
            self.assertEqual(L.law_gain(law, 0), 0.0)

    def test_plan_thresholds_fixed(self):
        t = PLAN["tolerances"]
        self.assertEqual(t["digital_loopback"]["max_abs"], 2.0 ** -20)
        self.assertEqual(t["analog"]["max_abs"], 0.05)
        self.assertEqual(t["analog"]["offset_max_fs"], 1e-4)
        self.assertEqual(PLAN["segment_starts"], [0, 960, 1920, 2880, 3840])
        self.assertEqual(PLAN["trial_offsets"], list(range(1, 8)))
        self.assertIsNotNone(AN.REPORT_SCHEMA)


if __name__ == "__main__":
    unittest.main(verbosity=2)
