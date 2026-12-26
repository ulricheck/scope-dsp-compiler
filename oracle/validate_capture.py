#!/usr/bin/env python3
"""Validate one lab.capture.v1 exchange directory (SPEC.md G5).

Usage: python3 oracle/validate_capture.py DIR
Exit 0 and print PASS on success; exit 1 with one reason per line otherwise.

Optional manifest key `extra_files` (G3 extension, see ORACLE.md): a list of
{"name", "sha256", "format": "f32le"|"json"|"bytes", "unit" (f32le only)}.
Declared extras must exist, match their manifest sha256, and be listed in
SHA256SUMS. Any other file in DIR or in SHA256SUMS is rejected. Without
`extra_files` the rules are exactly the original five-file rules.
Treats every file as untrusted data: nothing is executed, no network access,
the directory is never modified.
"""
import hashlib
import json
import math
import re
import struct
import sys
from pathlib import Path

DATA_FILES = ("manifest.json", "stimulus.f32le", "response.f32le", "events.json", "graph.json")
MAX_SAMPLES = 1 << 26
HEX64 = re.compile(r"^[0-9a-f]{64}$")
NAME = re.compile(r"^[A-Za-z0-9._-]+$")
EXTRA_FORMATS = ("f32le", "json", "bytes")
MAX_EXTRA = 16
UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")
REQUIRED = {
    "schema": str, "run_id": str, "utc_timestamp": str, "board": dict, "dsp": dict,
    "driver_version": str, "daemon_version": str, "rate_hz": int, "clock_source": str,
    "graph_hash": str, "atom": str, "pins": dict, "parameters": list,
    "reset_sequence": list, "capture_path": str, "sample_count": int,
    "signal_unit": str, "expected_latency": dict, "tolerance": dict, "conversions": list,
    "synthetic": bool,
}


class Invalid(Exception):
    pass


def need(ok, msg, errors):
    if not ok:
        errors.append(msg)
    return ok


def unit_ok(v):
    return isinstance(v, str) and v.strip() != ""


def check_extras(m, errors):
    """Validate the manifest's extra_files declaration; return {name: entry}."""
    if "extra_files" not in m:
        return {}
    ex = m["extra_files"]
    if not need(isinstance(ex, list) and len(ex) <= MAX_EXTRA,
                f"manifest.extra_files must be a list of at most {MAX_EXTRA} entries", errors):
        return None
    out = {}
    for i, e in enumerate(ex):
        if not need(isinstance(e, dict) and isinstance(e.get("name"), str), f"extra_files[{i}].name missing", errors):
            return None
        n = e["name"]
        ok = need(NAME.match(n) is not None and n not in (".", ".."), f"extra_files[{i}].name {n!r} invalid", errors)
        ok &= need(n not in DATA_FILES and n != "SHA256SUMS", f"extra_files[{i}].name {n!r} is a reserved file", errors)
        ok &= need(n not in out, f"extra_files duplicate {n}", errors)
        ok &= need(isinstance(e.get("sha256"), str) and HEX64.match(e["sha256"]) is not None,
                   f"extra_files[{i}].sha256 must be 64 lowercase hex", errors)
        ok &= need(e.get("format") in EXTRA_FORMATS, f"extra_files[{i}].format must be one of {list(EXTRA_FORMATS)}", errors)
        if e.get("format") == "f32le":
            ok &= need(unit_ok(e.get("unit")), f"extra_files[{i}] ({n}) missing unit", errors)
        if not ok:
            return None
        out[n] = e
    return out


def check_extra_contents(d, extras, count, errors):
    for n, e in extras.items():
        f = d / n
        if not need(f.is_file(), f"declared extra {n} missing", errors):
            continue
        need(hashlib.sha256(f.read_bytes()).hexdigest() == e["sha256"], f"hash mismatch extra {n} (manifest)", errors)
        if e["format"] == "f32le":
            read_f32(f, count, errors)
        elif e["format"] == "json":
            load_json(f, errors)


def check_no_undeclared(d, allowed, errors):
    for p in sorted(d.iterdir(), key=lambda q: q.name):
        need(p.name in allowed, f"undeclared file {p.name}", errors)


def read_sums(d, errors, extras=()):
    p = d / "SHA256SUMS"
    if not need(p.is_file(), "SHA256SUMS missing", errors):
        return
    seen = {}
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        m = re.match(r"^([0-9a-f]{64})  ([A-Za-z0-9._-]+)$", line)
        if not need(m is not None, f"SHA256SUMS line {n} malformed", errors):
            continue
        digest, name = m.groups()
        need(name not in seen, f"SHA256SUMS duplicate {name}", errors)
        need(name != "SHA256SUMS", "SHA256SUMS must not list itself", errors)
        seen[name] = digest
    expected = set(DATA_FILES) | set(extras)
    need(set(seen) == expected, f"SHA256SUMS must list exactly {sorted(expected)}", errors)
    for name, digest in seen.items():
        f = d / name
        if need(f.is_file(), f"{name} listed but missing", errors):
            need(hashlib.sha256(f.read_bytes()).hexdigest() == digest, f"hash mismatch {name}", errors)


def read_f32(path, count, errors):
    if not need(path.is_file(), f"{path.name} missing", errors):
        return None
    raw = path.read_bytes()
    if not need(len(raw) % 4 == 0, f"{path.name} length {len(raw)} not a multiple of 4", errors):
        return None
    need(len(raw) == 4 * count, f"{path.name} has {len(raw) // 4} samples, manifest says {count}", errors)
    vals = [v for (v,) in struct.iter_unpack("<f", raw)]
    bad = [i for i, v in enumerate(vals) if not math.isfinite(v)]
    need(not bad, f"{path.name} nonfinite sample at index {bad[0] if bad else -1}", errors)
    return vals


def _reject_constant(c):
    raise ValueError(f"non-standard constant {c}")


def load_json(path, errors):
    if not need(path.is_file(), f"{path.name} missing", errors):
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)
    except (ValueError, UnicodeDecodeError) as e:
        errors.append(f"{path.name} invalid JSON: {e}")
        return None


def check_manifest(m, d, errors):
    if not need(isinstance(m, dict), "manifest is not an object", errors):
        return None
    before = len(errors)
    for k, t in REQUIRED.items():
        v = m.get(k)
        ok = isinstance(v, t) and not (t is int and isinstance(v, bool))
        need(ok, f"manifest.{k} missing or not {t.__name__}", errors)
    if len(errors) > before:
        return None
    need(m["schema"] == "lab.capture.v1", f"wrong schema {m['schema']!r}", errors)
    need(UTC.match(m["utc_timestamp"]) is not None, "utc_timestamp must be ISO-8601 UTC ending in Z", errors)
    for k in ("board", "dsp"):
        need(unit_ok(m[k].get("identity")), f"manifest.{k}.identity missing", errors)
    need(0 < m["rate_hz"] <= 1_000_000, "rate_hz out of range", errors)
    need(0 < m["sample_count"] <= MAX_SAMPLES, "sample_count out of range", errors)
    need(unit_ok(m["signal_unit"]), "signal_unit missing", errors)
    need(unit_ok(m["pins"].get("input")) and unit_ok(m["pins"].get("output")), "pins.input/output missing", errors)
    names = set()
    for i, prm in enumerate(m["parameters"]):
        if not need(isinstance(prm, dict) and unit_ok(prm.get("name")), f"parameters[{i}].name missing", errors):
            continue
        need(unit_ok(prm.get("unit")), f"parameters[{i}] ({prm['name']}) missing unit", errors)
        names.add(prm["name"])
    lat = m["expected_latency"]
    need(isinstance(lat.get("value"), int) and not isinstance(lat.get("value"), bool) and lat["value"] >= 0,
         "expected_latency.value must be a non-negative integer", errors)
    need(lat.get("unit") == "samples", "expected_latency.unit must be 'samples'", errors)
    tol = m["tolerance"]
    need(unit_ok(tol.get("unit")), "tolerance.unit missing", errors)
    for k in ("max_abs", "rms"):
        v = tol.get(k)
        need(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0,
             f"tolerance.{k} must be finite and >= 0", errors)
    gh = m["graph_hash"]
    need(gh.startswith("sha256:") and HEX64.match(gh[7:]) is not None, "graph_hash must be sha256:<64 hex>", errors)
    g = d / "graph.json"
    if g.is_file():
        need(m["graph_hash"] == "sha256:" + hashlib.sha256(g.read_bytes()).hexdigest(),
             "graph_hash does not match graph.json", errors)
    return names


def check_events(ev, names, count, errors):
    if not need(isinstance(ev, dict) and isinstance(ev.get("events"), list), "events.json must have an events list", errors):
        return
    last = -1
    for i, e in enumerate(ev["events"]):
        if not need(isinstance(e, dict), f"events[{i}] not an object", errors):
            continue
        s = e.get("sample")
        if not need(isinstance(s, int) and not isinstance(s, bool), f"events[{i}].sample not an integer", errors):
            continue
        need(0 <= s < count, f"events[{i}].sample {s} out of range [0,{count})", errors)
        need(s >= last, f"events[{i}].sample {s} out of order", errors)
        last = max(last, s)
        need(e.get("param") in names, f"events[{i}].param {e.get('param')!r} not a manifest parameter", errors)
        v = e.get("value")
        need(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v),
             f"events[{i}].value not finite", errors)


def validate(d):
    d = Path(d)
    errors = []
    if not d.is_dir():
        return [f"{d} is not a directory"]
    m = load_json(d / "manifest.json", errors)
    names = check_manifest(m, d, errors) if m is not None else None
    extras = check_extras(m, errors) if names is not None else None
    if extras is None:
        read_sums(d, errors)
    else:
        read_sums(d, errors, extras)
        check_no_undeclared(d, set(DATA_FILES) | {"SHA256SUMS"} | set(extras), errors)
    if names is None or extras is None:
        return errors or ["manifest invalid"]
    n = m["sample_count"]
    check_extra_contents(d, extras, n, errors)
    read_f32(d / "stimulus.f32le", n, errors)
    read_f32(d / "response.f32le", n, errors)
    ev = load_json(d / "events.json", errors)
    if ev is not None:
        check_events(ev, names, n, errors)
    load_json(d / "graph.json", errors)
    return errors


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    errors = validate(argv[1])
    if errors:
        for e in errors:
            print("FAIL:", e)
        return 1
    print("PASS: capture directory structurally valid (not hardware evidence by itself)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
