#!/usr/bin/env python3
"""MM-001 stimulus generator and run sealer (lab.capture.v1 exchange format).

  python3 -I mismatch/make_stimulus.py generate OUTDIR [--path-class digital_loopback|analog]
  python3 -I mismatch/make_stimulus.py digest OUTDIR      # stimulus-set digest (compare with plan.json)
  python3 -I mismatch/make_stimulus.py seal RUNDIR        # operator: recompute graph_hash, tolerance, SHA256SUMS

generate writes one directory per run (cal-t1..t3, sweep-{pos,neg}-k1..k7) holding
stimulus.f32le, events.json, manifest.json and graph.json templates and SHA256SUMS.
Templates intentionally fail oracle/validate_capture.py until the operator adds
response.f32le, fills every REQUIRED field and reseals (see README.md).
Deterministic: identical bytes on every run; no randomness, clock or network.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mm001lib as L  # noqa: E402

PATH_CLASSES = ("digital_loopback", "analog")


def req(what: str) -> str:
    return f"{L.REQUIRED_PREFIX}: {what}"


def graph_template(plan: dict) -> dict:
    return {
        "note": req("replace this template with the SCOPE graph export actually loaded (LINVOL In/Vol/Out pads); keep "
                    "the file as exported, then run 'make_stimulus.py seal'"),
        "synthetic": True,
        "nodes": [
            {"id": "src", "atom": req("stimulus source atom/pad")},
            {"id": "vol", "atom": req("Vol driver (sample-accurate sequencer on DSP, or bridge/host control)")},
            {"id": "linvol", "atom": plan["atom"], "pads": {"In": req("pad index"), "Vol": req("pad index"),
                                                           "Out": req("pad index")}},
            {"id": "cap", "atom": req("muted capture sink")},
        ],
        "edges": [["src.out", "linvol.In"], ["vol.out", "linvol.Vol"], ["linvol.Out", "cap.in"]],
    }


def manifest_template(plan: dict, plan_sha: str, key: str, path_class: str, graph_bytes: bytes) -> dict:
    info = L.parse_key(key)
    tol = dict(plan["tolerances"][path_class])
    tol.pop("comment", None)
    return {
        "schema": "lab.capture.v1",
        "run_id": f"MM001-{key}",
        "utc_timestamp": req("capture start, ISO-8601 UTC ending in Z"),
        "board": {"identity": req("board model, recheck live (candidate PCI 04:01.0 Pulsar2)"),
                  "pci_slot": req("PCI slot"), "serial": req("board serial or 'not visible'")},
        "dsp": {"identity": req("DSP type from chip marking or board documentation"),
                "chip_marking": req("full marking of the DSP running LINVOL"),
                "index": req("DSP index in the runtime")},
        "driver_version": req("Linux driver version (pin commit)"),
        "daemon_version": req("daemon version"),
        "rate_hz": plan["rate_hz"],
        "clock_source": req("clock source (internal/ADAT/word clock) and lock status"),
        "graph_hash": "sha256:" + hashlib.sha256(graph_bytes).hexdigest(),
        "atom": plan["atom"],
        "pins": {"input": req("LINVOL In pad index"), "output": req("LINVOL Out pad index"),
                 "vol": req("LINVOL Vol pad index")},
        "parameters": [{"name": plan["vol_parameter"]["name"], "unit": plan["vol_parameter"]["unit"],
                        "initial": L.events(plan, key)[0]["value"]}],
        "reset_sequence": [req("exact steps: load graph, set Vol, arm capture, start stimulus")],
        "capture_path": req("e.g. 'DSP-internal digital loopback to host capture' or 'DAC->ADC analog'"),
        "sample_count": plan["sample_count"],
        "signal_unit": "full_scale",
        "expected_latency": {"value": 0, "unit": "samples"},
        "tolerance": tol,
        "conversions": [req("every conversion, e.g. 'SCOPE int32 1.31 -> binary32 by division by 2^31, round to "
                            "nearest, no dither, no resampling'")],
        "synthetic": True,
        "mm001": {
            "plan_id": plan["plan_id"],
            "plan_sha256": plan_sha,
            "run_key": key,
            "kind": info["kind"],
            "sign": info["sign"],
            "offset": info["offset"],
            "path_class": path_class,
            "path_class_confirmed": req("'digital_loopback' or 'analog' as actually wired"),
            "expected_latency_confirmed": req("operator's expected latency in samples (also set "
                                              "expected_latency.value)"),
            "vol_event_source": req("'dsp_sample_accurate' or 'host_async'"),
            "vol_driver": req("how Vol codes are applied at the event samples"),
            "bridge_scaling": req("VCV-on-SCOPE volt<->code mapping if the bridge is in the path, else 'none'"),
            "rack_version": req("Rack version installed with VCV on SCOPE, or 'not used'"),
            "fundamental_version": req("Fundamental version, or 'not used'"),
            "isolated_muted_path": req("yes/no"),
            "monitoring_disconnected": req("yes/no"),
            "restore_procedure_tried": req("yes/no, reference"),
            "operator": req("operator id"),
            "synthetic_flag_note": "set top-level 'synthetic' to false only for a real hardware capture",
        },
    }


def write_sums(d: Path, names) -> None:
    lines = [f"{L.sha256_file(d / n)}  {n}\n" for n in sorted(names) if (d / n).is_file()]
    (d / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")


def generate(out: Path, path_class: str, plan_path: Path = L.PLAN_PATH) -> list[Path]:
    plan, plan_sha = L.load_plan(plan_path)
    out.mkdir(parents=True, exist_ok=True)
    dirs = []
    for key in L.run_keys(plan):
        d = out / key
        d.mkdir(exist_ok=True)
        (d / "stimulus.f32le").write_bytes(L.pack_f32(L.stimulus(plan, key)))
        (d / "events.json").write_text(L.dump_json({"events": L.events(plan, key)}), encoding="utf-8")
        g = L.dump_json(graph_template(plan)).encode("utf-8")
        (d / "graph.json").write_bytes(g)
        (d / "manifest.json").write_text(L.dump_json(manifest_template(plan, plan_sha, key, path_class, g)),
                                         encoding="utf-8")
        write_sums(d, L.DATA_FILES)
        dirs.append(d)
    (out / "STIMULUS-SET.sha256").write_text(set_digest(out, plan) + "\n", encoding="utf-8")
    return dirs


def set_digest(out: Path, plan: dict) -> str:
    """Digest over stimulus.f32le and events.json of all runs (manifest excluded: it carries the plan hash)."""
    h = hashlib.sha256()
    for key in L.run_keys(plan):
        for n in ("stimulus.f32le", "events.json"):
            h.update(f"{key}/{n}\0".encode())
            h.update(hashlib.sha256((out / key / n).read_bytes()).digest())
    return h.hexdigest()


def find_required(obj, path="") -> list[str]:
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            hits += find_required(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits += find_required(v, f"{path}[{i}]")
    elif isinstance(obj, str) and obj.startswith(L.REQUIRED_PREFIX):
        hits.append(path)
    return hits


def seal(d: Path, plan_path: Path = L.PLAN_PATH, allow_required: bool = False) -> list[str]:
    """Operator step after adding response.f32le and filling the manifest: recompute
    graph_hash, set tolerance from the confirmed path class, fill the sha256 of every
    declared manifest.extra_files entry (e.g. a captured vol.f32le), rewrite SHA256SUMS
    over the five data files plus the declared extras."""
    plan, _ = L.load_plan(plan_path)
    mpath = d / "manifest.json"
    m = json.loads(mpath.read_text(encoding="utf-8"))
    pc = m.get("mm001", {}).get("path_class")
    if pc not in PATH_CLASSES:
        raise SystemExit(f"mm001.path_class must be one of {PATH_CLASSES}")
    tol = dict(plan["tolerances"][pc])
    tol.pop("comment", None)
    m["tolerance"] = tol
    m["graph_hash"] = "sha256:" + L.sha256_file(d / "graph.json")
    extras = []
    for e in m.get("extra_files", []):
        f = d / e["name"]
        if not f.is_file():
            raise SystemExit(f"declared extra file {e['name']} missing")
        e["sha256"] = L.sha256_file(f)
        extras.append(e["name"])
    missing = find_required(m) + [f"graph.json:{p}" for p in
                                  find_required(json.loads((d / "graph.json").read_text(encoding="utf-8")))]
    if missing and not allow_required:
        raise SystemExit("unfilled REQUIRED fields:\n  " + "\n  ".join(missing))
    mpath.write_text(L.dump_json(m), encoding="utf-8")
    write_sums(d, tuple(L.DATA_FILES) + tuple(extras))
    return missing


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", type=Path, default=L.PLAN_PATH)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("outdir", type=Path)
    g.add_argument("--path-class", choices=PATH_CLASSES, default="digital_loopback")
    dg = sub.add_parser("digest")
    dg.add_argument("outdir", type=Path)
    s = sub.add_parser("seal")
    s.add_argument("rundir", type=Path)
    s.add_argument("--allow-required", action="store_true", help="test use only")
    a = ap.parse_args(argv)
    if a.cmd == "generate":
        dirs = generate(a.outdir, a.path_class, a.plan)
        print(f"wrote {len(dirs)} run templates to {a.outdir}")
        print((a.outdir / "STIMULUS-SET.sha256").read_text().strip())
    elif a.cmd == "digest":
        plan, _ = L.load_plan(a.plan)
        print(set_digest(a.outdir, plan))
    else:
        seal(a.rundir, a.plan, a.allow_required)
        print(f"sealed {a.rundir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
