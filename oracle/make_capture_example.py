#!/usr/bin/env python3
"""Write (or --check) oracle/capture-example/, an invented SYNTHETIC run.

Nothing here was measured. All identity fields are marked SYNTHETIC. The
response is computed, not captured, and must never be used as hardware
evidence (SPEC.md G5).
"""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent / "capture-example"
N = 16
LATENCY = 2
STEP_AT = 8
X = 0.25                     # constant stimulus, full-scale units
GAINS = (0.5, 1.0)           # gain step at sample STEP_AT; all values exact in binary32
SYN = "SYNTHETIC-not-a-real-board"


def dumps(obj):
    return json.dumps(obj, indent=2, sort_keys=True) + "\n"


def build():
    stim = [X] * N
    gain = [GAINS[0] if n < STEP_AT else GAINS[1] for n in range(N)]
    resp = [0.0 if n < LATENCY else stim[n - LATENCY] * gain[n - LATENCY] for n in range(N)]
    files = {
        "stimulus.f32le": struct.pack(f"<{N}f", *stim),
        "response.f32le": struct.pack(f"<{N}f", *resp),
        "events.json": dumps({"events": [
            {"sample": 0, "param": "gain", "value": GAINS[0]},
            {"sample": STEP_AT, "param": "gain", "value": GAINS[1]},
        ]}).encode(),
        "graph.json": dumps({
            "synthetic": True,
            "note": "SYNTHETIC example graph; not exported from any SCOPE project",
            "nodes": [
                {"id": "in", "atom": "SYNTHETIC-capture-source"},
                {"id": "gain", "atom": "SYNTHETIC-gain-atom"},
                {"id": "out", "atom": "SYNTHETIC-capture-sink"},
            ],
            "edges": [["in.out", "gain.in"], ["gain.out", "out.in"]],
        }).encode(),
    }
    manifest = {
        "schema": "lab.capture.v1",
        "synthetic": True,
        "run_id": "SYNTHETIC-run-0001",
        "utc_timestamp": "2026-12-26T00:00:00Z",
        "board": {"identity": SYN, "serial": SYN, "pci_slot": SYN},
        "dsp": {"identity": "SYNTHETIC-not-a-real-dsp", "index": 0, "chip_marking": "SYNTHETIC-not-observed"},
        "driver_version": "SYNTHETIC-not-a-real-driver",
        "daemon_version": "SYNTHETIC-not-a-real-daemon",
        "rate_hz": 48000,
        "clock_source": "SYNTHETIC-internal-not-measured",
        "graph_hash": "sha256:" + hashlib.sha256(files["graph.json"]).hexdigest(),
        "atom": "SYNTHETIC-gain-atom",
        "pins": {"input": "SYNTHETIC-in", "output": "SYNTHETIC-out"},
        "parameters": [{"name": "gain", "unit": "linear_ratio", "initial": GAINS[0]}],
        "reset_sequence": ["SYNTHETIC: load graph", "SYNTHETIC: set gain=0.5", "SYNTHETIC: start capture"],
        "capture_path": "SYNTHETIC-loopback-not-real",
        "sample_count": N,
        "signal_unit": "full_scale",
        "expected_latency": {"value": LATENCY, "unit": "samples"},
        "tolerance": {"max_abs": 0.0, "rms": 0.0, "unit": "full_scale"},
        "conversions": [],
    }
    files["manifest.json"] = dumps(manifest).encode()
    sums = "".join(f"{hashlib.sha256(files[k]).hexdigest()}  {k}\n" for k in sorted(files))
    files["SHA256SUMS"] = sums.encode()
    return files


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    files = build()
    if a.check:
        present = sorted(f.name for f in OUT.iterdir())
        if present != sorted(files):
            raise SystemExit(f"capture-example has {present}, expected {sorted(files)}")
        for k, v in files.items():
            if (OUT / k).read_bytes() != v:
                raise SystemExit(f"capture-example/{k} not reproduced")
    else:
        OUT.mkdir(exist_ok=True)
        for k, v in files.items():
            (OUT / k).write_bytes(v)
    print(("checked " if a.check else "wrote ") + str(OUT))


if __name__ == "__main__":
    main()
