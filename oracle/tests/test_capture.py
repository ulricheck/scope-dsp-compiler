"""oracle.capture: validate the SYNTHETIC capture example and mutated copies."""
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from common import ORACLE
import validate_capture as vc

GOOD = ORACLE / "capture-example"


def rehash(d):
    names = sorted(vc.DATA_FILES)
    (d / "SHA256SUMS").write_text(
        "".join(f"{hashlib.sha256((d / n).read_bytes()).hexdigest()}  {n}\n" for n in names if (d / n).exists()))


def edit_manifest(d, fn):
    p = d / "manifest.json"
    m = json.loads(p.read_text())
    fn(m)
    p.write_text(json.dumps(m))
    rehash(d)


def edit_json(d, name, fn):
    p = d / name
    v = json.loads(p.read_text())
    fn(v)
    p.write_text(json.dumps(v))
    rehash(d)


def set_sample(d, name, idx, bits):
    p = d / name
    raw = bytearray(p.read_bytes())
    raw[4 * idx:4 * idx + 4] = struct.pack("<I", bits)
    p.write_bytes(bytes(raw))
    rehash(d)


def truncate(d, name, n):
    p = d / name
    p.write_bytes(p.read_bytes()[:-n])
    rehash(d)


MUTATIONS = {
    "wrong_schema": (lambda d: edit_manifest(d, lambda m: m.update(schema="lab.capture.v0")), "wrong schema"),
    "missing_param_unit": (lambda d: edit_manifest(d, lambda m: m["parameters"][0].pop("unit")), "missing unit"),
    "empty_param_unit": (lambda d: edit_manifest(d, lambda m: m["parameters"][0].update(unit=" ")), "missing unit"),
    "missing_signal_unit": (lambda d: edit_manifest(d, lambda m: m.pop("signal_unit")), "signal_unit"),
    "missing_tolerance_unit": (lambda d: edit_manifest(d, lambda m: m["tolerance"].pop("unit")), "tolerance.unit"),
    "latency_unit": (lambda d: edit_manifest(d, lambda m: m["expected_latency"].update(unit="ms")), "expected_latency.unit"),
    "missing_run_id": (lambda d: edit_manifest(d, lambda m: m.pop("run_id")), "run_id"),
    "bool_rate": (lambda d: edit_manifest(d, lambda m: m.update(rate_hz=True)), "rate_hz"),
    "bad_timestamp": (lambda d: edit_manifest(d, lambda m: m.update(utc_timestamp="2026-12-26 00:00")), "utc_timestamp"),
    "count_mismatch": (lambda d: edit_manifest(d, lambda m: m.update(sample_count=15)), "manifest says 15"),
    "graph_hash": (lambda d: edit_manifest(d, lambda m: m.update(graph_hash="sha256:" + "0" * 64)), "graph_hash"),
    "odd_length": (lambda d: truncate(d, "response.f32le", 1), "not a multiple of 4"),
    "short_stimulus": (lambda d: truncate(d, "stimulus.f32le", 4), "has 15 samples"),
    "nan_response": (lambda d: set_sample(d, "response.f32le", 3, 0x7FC00000), "nonfinite"),
    "inf_stimulus": (lambda d: set_sample(d, "stimulus.f32le", 0, 0xFF800000), "nonfinite"),
    "event_out_of_range": (lambda d: edit_json(d, "events.json", lambda e: e["events"][1].update(sample=16)), "out of range"),
    "event_negative": (lambda d: edit_json(d, "events.json", lambda e: e["events"][0].update(sample=-1)), "out of range"),
    "event_unordered": (lambda d: edit_json(d, "events.json", lambda e: e["events"].reverse()), "out of order"),
    "event_unknown_param": (lambda d: edit_json(d, "events.json", lambda e: e["events"][0].update(param="cutoff")), "not a manifest parameter"),
    "hash_mismatch": (lambda d: (d / "events.json").write_text((d / "events.json").read_text() + " "), "hash mismatch events.json"),
    "sums_missing_entry": (lambda d: (d / "SHA256SUMS").write_text(
        "".join(l + "\n" for l in (d / "SHA256SUMS").read_text().splitlines() if "graph.json" not in l)), "must list exactly"),
    "sums_missing": (lambda d: (d / "SHA256SUMS").unlink(), "SHA256SUMS missing"),
    "nan_in_json": (lambda d: ((d / "events.json").write_text('{"events":[{"sample":0,"param":"gain","value":NaN}]}'),
                               rehash(d)), "invalid JSON"),
    "bad_manifest_json": (lambda d: ((d / "manifest.json").write_text("{"), rehash(d)), "manifest.json invalid JSON"),
}


class Capture(unittest.TestCase):
    def test_example_reproducible(self):
        subprocess.run([sys.executable, "-B", str(ORACLE / "make_capture_example.py"), "--check"], check=True)

    def test_good(self):
        self.assertEqual(vc.validate(GOOD), [])
        p = subprocess.run([sys.executable, "-B", str(ORACLE / "validate_capture.py"), str(GOOD)], capture_output=True)
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_synthetic_marking(self):
        m = json.loads((GOOD / "manifest.json").read_text())
        self.assertIs(m["synthetic"], True)
        for v in (m["run_id"], m["board"]["identity"], m["dsp"]["identity"], m["driver_version"],
                  m["daemon_version"], m["clock_source"], m["capture_path"], m["atom"]):
            self.assertTrue(v.startswith("SYNTHETIC"), v)
        self.assertEqual(m["board"]["identity"], "SYNTHETIC-not-a-real-board")

    def test_mutations(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, (mutate, reason) in MUTATIONS.items():
                with self.subTest(name):
                    d = Path(tmp) / name
                    shutil.copytree(GOOD, d)
                    mutate(d)
                    errors = vc.validate(d)
                    self.assertTrue(errors, f"{name} accepted")
                    self.assertTrue(any(reason in e for e in errors), (name, errors))
                    p = subprocess.run([sys.executable, "-B", str(ORACLE / "validate_capture.py"), str(d)],
                                       capture_output=True)
                    self.assertEqual(p.returncode, 1, name)
        self.assertEqual(vc.validate(GOOD), [], "original must stay untouched")


if __name__ == "__main__":
    unittest.main()
