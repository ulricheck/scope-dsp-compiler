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


# SHA-256 of the committed five-file example; extra_files support must not change it.
GOOD_SUMS_SHA = "9064bdcb7ef07292d80453e483a2a5a80995e5110afc17be1c5e5a9856c5da15"


def add_extra(d, name, data, fmt="f32le", unit="FS", declare=True, list_in_sums=True, entry=None):
    (d / name).write_bytes(data)
    if declare:
        m = json.loads((d / "manifest.json").read_text())
        e = entry if entry is not None else {"name": name, "sha256": hashlib.sha256(data).hexdigest(), "format": fmt}
        if fmt == "f32le" and entry is None:
            e["unit"] = unit
        m.setdefault("extra_files", []).append(e)
        (d / "manifest.json").write_text(json.dumps(m))
    names = sorted(vc.DATA_FILES) + ([name] if list_in_sums else [])
    old = (d / "SHA256SUMS").read_text().splitlines()
    keep = [l for l in old if l.split("  ")[1] not in names]
    (d / "SHA256SUMS").write_text("".join(l + "\n" for l in keep) + "".join(
        f"{hashlib.sha256((d / n).read_bytes()).hexdigest()}  {n}\n" for n in names))


def vol_bytes(n=16):
    return b"".join(struct.pack("<f", 0.5 if i < 8 else 1.0) for i in range(n))


class CaptureExtras(unittest.TestCase):
    def run_case(self, prep):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "run"
            shutil.copytree(GOOD, d)
            prep(d)
            errs = vc.validate(d)
            p = subprocess.run([sys.executable, "-I", "-B", str(ORACLE / "validate_capture.py"), str(d)],
                               capture_output=True)
            self.assertEqual(p.returncode, 1 if errs else 0, (errs, p.stdout))
            return errs

    def test_declared_extras_pass(self):
        self.assertEqual(self.run_case(lambda d: add_extra(d, "vol.f32le", vol_bytes())), [])
        self.assertEqual(self.run_case(lambda d: (add_extra(d, "vol.f32le", vol_bytes()),
                                                  add_extra(d, "notes.json", b'{"a":1}', fmt="json"),
                                                  add_extra(d, "raw.bin", b"\x00\x01", fmt="bytes"))), [])

    def expect(self, prep, reason):
        errs = self.run_case(prep)
        self.assertTrue(any(reason in e for e in errs), errs)

    def test_undeclared_extra_fails(self):
        # in SHA256SUMS but not in the manifest
        self.expect(lambda d: add_extra(d, "vol.f32le", vol_bytes(), declare=False), "must list exactly")
        # present in the directory only
        self.expect(lambda d: (d / "vol.f32le").write_bytes(vol_bytes()), "undeclared file vol.f32le")
        # declared, but not listed in SHA256SUMS
        self.expect(lambda d: add_extra(d, "vol.f32le", vol_bytes(), list_in_sums=False), "must list exactly")

    def test_tampered_extra_fails(self):
        def tamper(d):
            add_extra(d, "vol.f32le", vol_bytes())
            (d / "vol.f32le").write_bytes(vol_bytes()[:-4] + struct.pack("<f", 0.25))
        self.expect(tamper, "hash mismatch vol.f32le")
        self.expect(tamper, "hash mismatch extra vol.f32le (manifest)")

        def tamper_rehashed(d):   # attacker rewrites SHA256SUMS but not the manifest
            tamper(d)
            lines = [l for l in (d / "SHA256SUMS").read_text().splitlines() if not l.endswith("vol.f32le")]
            lines.append(hashlib.sha256((d / "vol.f32le").read_bytes()).hexdigest() + "  vol.f32le")
            (d / "SHA256SUMS").write_text("\n".join(lines) + "\n")
        errs = self.run_case(tamper_rehashed)
        self.assertEqual(errs, ["hash mismatch extra vol.f32le (manifest)"])

    def test_bad_declarations(self):
        h = "0" * 64
        cases = [
            ({"name": "manifest.json", "sha256": h, "format": "json"}, "reserved"),
            ({"name": "../x", "sha256": h, "format": "bytes"}, "invalid"),
            ({"name": "v.f32le", "sha256": h, "format": "f32le"}, "missing unit"),
            ({"name": "v.bin", "sha256": "XYZ", "format": "bytes"}, "sha256 must be"),
            ({"name": "v.bin", "sha256": h, "format": "wav"}, "format must be"),
        ]
        for entry, reason in cases:
            with self.subTest(reason):
                self.expect(lambda d: add_extra(d, "v.bin", b"\x00", entry=entry), reason)
        self.expect(lambda d: add_extra(d, "vol.f32le", vol_bytes(15)), "vol.f32le has 15 samples")
        self.expect(lambda d: add_extra(d, "vol.f32le", vol_bytes(15) + struct.pack("<I", 0x7FC00000)), "nonfinite")

    def test_old_example_unchanged(self):
        sums = dict(reversed(l.split("  ")) for l in (GOOD / "SHA256SUMS").read_text().splitlines())
        self.assertEqual(set(sums), set(vc.DATA_FILES))
        for n, h in sums.items():
            self.assertEqual(hashlib.sha256((GOOD / n).read_bytes()).hexdigest(), h)
        self.assertNotIn("extra_files", json.loads((GOOD / "manifest.json").read_text()))
        self.assertEqual(hashlib.sha256((GOOD / "SHA256SUMS").read_bytes()).hexdigest(), GOOD_SUMS_SHA)
        self.assertEqual(vc.validate(GOOD), [])


if __name__ == "__main__":
    unittest.main()
