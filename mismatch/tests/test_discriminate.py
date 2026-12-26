"""mismatch.discriminate: analyze.py classifies every SYNTHETIC hypothesis correctly.

Each case fabricates a SYNTHETIC set (step 0 + sweeps pos/neg at offsets 1, 4, 7)
under one law/timing/defect and checks the verdict, the rejection of every other
law, the timing class and that the audio latency is recovered exactly in every run.
Prints a confusion summary. TEST evidence only, never hardware evidence.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script directory
from mmtest import AN, L, MS, make_set, tmpdir  # noqa: E402

# name: (spec, expected law verdict, expected timing mode, expected flags subset)
CASES = {
    "L1_ssfr_digital":  ({"law": "linear_ssfr", "latency": 37}, "linear", "sync", []),
    "L1_analog_noisy":  ({"law": "linear", "latency": 211, "path_class": "analog", "scale": 0.8,
                          "offset": 2e-5, "noise": 1e-6, "noise_seed": 7}, "linear", "sync", []),
    "square":           ({"law": "square", "latency": 5}, "square", "sync", []),
    "u4_zero_latency":  ({"law": "u4", "latency": 0}, "u4", "sync", []),
    "exp50":            ({"law": "exp50", "latency": 128}, "exp50", "sync", []),
    "L4_block32":       ({"law": "linear", "latency": 64, "timing": {"mode": "block", "B": 32}},
                         "linear", "block_quantised", []),
    "L4_block4":        ({"law": "square", "latency": 9, "timing": {"mode": "block", "B": 4, "phase": 1}},
                         "square", "block_quantised", []),
    "L4_async_jitter":  ({"law": "linear", "latency": 64, "timing": {"mode": "jitter", "max": 200, "seed": 3}},
                         "linear", "async_jitter", []),
    "vol_async_sync_atom": ({"law": "linear", "latency": 64, "vol_channel": "applied",
                             "timing": {"mode": "jitter", "max": 200, "seed": 5}}, "linear", "sync", []),
    "vol_nominal_block32": ({"law": "u4", "latency": 30, "vol_channel": "nominal",
                             "timing": {"mode": "block", "B": 32}}, "u4", "block_quantised", []),
    "fixed_ctrl_delay": ({"law": "linear", "latency": 20, "timing": {"mode": "delay", "c": 3}},
                         "linear", "sync_fixed_control_delay", []),
    "clipping_analog":  ({"law": "linear", "latency": 12, "path_class": "analog", "scale": 2.5, "clip": True},
                         "INCONCLUSIVE", None, ["CLIPPING"]),
    "noise_excess_dig": ({"law": "linear", "latency": 12, "noise": 1e-5}, "INCONCLUSIVE", None,
                         ["CALIBRATION_FAILED"]),
    "rectifier":        ({"law": "rectify_linear", "latency": 12}, "INCONCLUSIVE", None,
                         ["CALIBRATION_FAILED", "SIGN_NOT_PRESERVED"]),
    "ac_coupled":       ({"law": "linear", "latency": 12, "path_class": "analog", "ac_alpha": 0.9995},
                         "INCONCLUSIVE", None, ["DC_DROOP"]),
}


class Discriminate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tmpdir()
        cls.base = Path(cls.td.name)
        MS.generate(cls.base / "stim", "digital_loopback")
        cls.reports = {}
        for name, (spec, *_rest) in CASES.items():
            cls.reports[name] = AN.analyse(make_set(cls.base / "stim", cls.base / name, spec))
        rows = []
        for name, rep in cls.reports.items():
            passing = [k for k, v in rep["laws"].items() if v["pass"]]
            rows.append(f"  {name:20s} truth={CASES[name][0]['law']:14s} verdict={rep['verdict_law']:38.38s} "
                        f"passing={','.join(passing) or '-':10s} timing={rep['timing'].get('mode')} "
                        f"latency={rep['latency']['min']}..{rep['latency']['max']}")
        print("MM-001 confusion summary (SYNTHETIC):\n" + "\n".join(rows), file=sys.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def test_cases(self):
        for name, (spec, verdict, mode, flags) in CASES.items():
            rep = self.reports[name]
            with self.subTest(case=name):
                self.assertEqual(rep["evidence"]["headline"], L.SYNTHETIC_HEADLINE)
                self.assertEqual(rep["evidence"]["class"], "TEST")
                self.assertTrue(rep["verdict_law"].startswith(verdict), rep["verdict_law"])
                for f in flags:
                    self.assertIn(f, rep["flags"])
                lat = spec["latency"]
                self.assertEqual(set(rep["latency"]["per_run"].values()), {lat})
                for s in rep["sweeps"] + rep["calibration"]["runs"]:
                    li = s["latency"]
                    self.assertTrue(li["agree"], (s["run"], li))
                    self.assertEqual((li["impulse"], li["xcorr"]), (lat, lat))
                    self.assertEqual(set(li["edge"]), {lat})
                if mode is not None:
                    self.assertEqual(rep["timing"]["mode"], mode)
                    self.assertEqual(rep["flags"], [])
                    passing = [k for k, v in rep["laws"].items() if v["pass"]]
                    self.assertEqual(passing, [verdict])  # exactly the true law; all others rejected
                    self.assertTrue(rep["sign_preserved"])
                if mode is None:  # defect cases: never reported as a passing law
                    self.assertTrue(rep["flags"])

    def test_timing_details(self):
        t = self.reports["L4_block32"]["timing"]
        self.assertIn(32, t["block_size_candidates"])
        self.assertEqual((t["delay_min"], t["delay_max"]), (25, 31))
        self.assertEqual(self.reports["L4_block4"]["timing"]["block_size_candidates"], [4])
        self.assertEqual(self.reports["fixed_ctrl_delay"]["timing"]["control_delay"], 3)
        j = self.reports["L4_async_jitter"]["timing"]
        self.assertGreater(j["jitter"], 0)
        self.assertLessEqual(j["delay_max"], 200)
        v = self.reports["vol_async_sync_atom"]["timing"]
        self.assertEqual(v["timing_reference"], "measured_vol")
        self.assertEqual((v["delay_min"], v["delay_max"]), (0, 0))   # atom follows measured Vol at once
        self.assertGreater(v["vol_delivery"]["jitter"], 0)            # Vol delivery itself jittered
        b = self.reports["vol_nominal_block32"]["timing"]
        self.assertEqual(b["timing_reference"], "measured_vol")
        self.assertIn(32, b["block_size_candidates"])
        self.assertEqual(self.reports["L4_async_jitter"]["timing"]["timing_reference"], "nominal_events")
        for name in ("L1_ssfr_digital", "square", "exp50"):
            self.assertEqual(self.reports[name]["timing"]["hyp_l4"], "rejected")

    def test_margins(self):
        # rejected laws miss the digital tolerance by many orders of magnitude
        rep = self.reports["L1_ssfr_digital"]
        self.assertEqual(rep["laws"]["linear"]["max_abs"], 0.0)
        for law in ("square", "u4", "exp50"):
            self.assertGreater(rep["laws"][law]["max_abs"], 1e-2)
        cal = self.reports["L1_analog_noisy"]["calibration"]["summary"]
        self.assertAlmostEqual(cal["scale"], 0.8, places=6)
        self.assertAlmostEqual(cal["offset"], 2e-5, places=7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
