#!/usr/bin/env python3
"""TEST ONLY: fabricate SYNTHETIC MM-001 response captures from a stimulus template.

Every output is marked synthetic (manifest.synthetic = true, graph.json synthetic,
all operator fields 'SYNTHETIC-...'). It exists to prove that analyze.py
discriminates the hypotheses; it is never hardware evidence.

  python3 -I mismatch/synth_capture.py TEMPLATE_RUN OUT_RUN --spec '{"law": "square", "latency": 5}'

spec keys (defaults in DEFAULT_SPEC):
  law        linear | linear_ssfr | square | u4 | exp50 | rectify_linear
  latency    audio path latency in samples (integer >= 0)
  timing     {"mode": "sync"} | {"mode": "delay", "c": int} | {"mode": "block", "B": int, "phase": int}
             | {"mode": "jitter", "max": int, "seed": int}
  path_class digital_loopback | analog
  scale, offset, noise, noise_seed, clip (saturate at +-1 FS), ac_alpha (one-pole high-pass, 0 = off)
  vol_channel null | "applied" | "nominal": also write a declared vol.f32le (code/2^31, output
             timebase = delayed by latency). "applied": Vol itself arrives with the timing above
             and the atom follows it at once (sync atom, late/jittered Vol delivery);
             "nominal": Vol arrives at the event samples and the timing is in the atom.
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mm001lib as L  # noqa: E402
import make_stimulus as MS  # noqa: E402

DEFAULT_SPEC = {"law": "linear", "latency": 0, "timing": {"mode": "sync"}, "path_class": "digital_loopback",
                "scale": 1.0, "offset": 0.0, "noise": 0.0, "noise_seed": 1, "clip": False, "ac_alpha": 0.0, "vol_channel": None}


def effective_events(ev: list[dict], timing: dict, key: str) -> list[tuple[int, int]]:
    mode = timing.get("mode", "sync")
    rng = random.Random(f"{timing.get('seed', 0)}:{key}")
    out = []
    for i, e in enumerate(ev):
        t = e["sample"]
        if i > 0:
            if mode == "delay":
                t += timing["c"]
            elif mode == "block":
                b, ph = timing["B"], timing.get("phase", 0)
                t = ((t - ph + b - 1) // b) * b + ph
            elif mode == "jitter":
                t += rng.randint(0, timing["max"])
            elif mode != "sync":
                raise ValueError(mode)
        out.append((t, int(e["value"])))
    return out


def vol_channel(n: int, ev: list[dict], spec: dict, key: str) -> list[float]:
    timing = spec["timing"] if spec["vol_channel"] == "applied" else {"mode": "sync"}
    eff = effective_events(ev, timing, key)
    out, j, code = [], 0, eff[0][1]
    for m in range(-spec["latency"], n - spec["latency"]):
        while j < len(eff) and eff[j][0] <= m:
            code = eff[j][1]
            j += 1
        out.append(L.f32(code / L.TWO31))
    return out


def response(x: list[float], ev: list[dict], spec: dict, key: str) -> list[float]:
    n = len(x)
    eff = effective_events(ev, spec["timing"], key)
    lat = spec["latency"]
    law = spec["law"]
    rng = random.Random(f"noise:{spec['noise_seed']}:{key}")
    a, b = spec["scale"], spec["offset"]
    y = []
    j = 0
    code = eff[0][1]
    for m in range(-lat, n - lat):
        while j < len(eff) and eff[j][0] <= m:
            code = eff[j][1]
            j += 1
        xv = x[m] if m >= 0 else 0.0
        if law == "linear_ssfr":
            v = L.ssfr_f32_candidates(xv, code)[-1]
        elif law == "rectify_linear":
            v = L.law_gain("linear", code) * abs(xv)
        else:
            v = L.law_gain(law, code) * xv
        v = a * v + b
        if spec["noise"]:
            v += rng.gauss(0.0, spec["noise"])
        y.append(v)
    if spec["ac_alpha"]:
        al, prev_in, prev_out = spec["ac_alpha"], 0.0, 0.0
        for i, v in enumerate(y):
            prev_out = al * (prev_out + v - prev_in)
            prev_in = v
            y[i] = prev_out
    if spec["clip"]:
        y = [max(-1.0, min(1.0, v)) for v in y]
    return [L.f32(v) for v in y]


def _fill(obj, tag):
    if isinstance(obj, dict):
        return {k: _fill(v, tag) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_fill(v, tag) for v in obj]
    if isinstance(obj, str) and obj.startswith(L.REQUIRED_PREFIX):
        return f"SYNTHETIC-{tag}"
    return obj


def synthesize(template: Path, out: Path, spec: dict, plan_path: Path = L.PLAN_PATH) -> Path:
    s = dict(DEFAULT_SPEC)
    s.update(spec)
    plan, _ = L.load_plan(plan_path)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(template, out)
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    key = m["mm001"]["run_key"]
    x = L.read_f32(out / "stimulus.f32le")
    ev = json.loads((out / "events.json").read_text(encoding="utf-8"))["events"]
    (out / "response.f32le").write_bytes(L.pack_f32(response(x, ev, s, key)))
    if s["vol_channel"]:
        if s["vol_channel"] not in ("applied", "nominal"):
            raise ValueError("vol_channel must be null, 'applied' or 'nominal'")
        vc = plan["vol_channel"]
        (out / vc["name"]).write_bytes(L.pack_f32(vol_channel(len(x), ev, s, key)))
        m["extra_files"] = [{"name": vc["name"], "format": vc["format"], "unit": vc["unit"],
                             "sha256": "filled-by-seal"}]
    m = _fill(m, "not-real")
    m["utc_timestamp"] = "2026-12-26T00:00:00Z"
    m["synthetic"] = True
    m["expected_latency"]["value"] = s["latency"]
    m["mm001"]["path_class"] = s["path_class"]
    m["mm001"]["vol_event_source"] = "dsp_sample_accurate"
    m["mm001"]["synthetic_spec"] = s
    m["conversions"] = ["SYNTHETIC: binary64 model rounded to binary32 (round to nearest); no hardware"]
    (out / "manifest.json").write_text(L.dump_json(m), encoding="utf-8")
    g = _fill(json.loads((out / "graph.json").read_text(encoding="utf-8")), "not-real")
    g["synthetic"] = True
    (out / "graph.json").write_text(L.dump_json(g), encoding="utf-8")
    MS.seal(out, plan_path)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("template", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--spec", default="{}")
    a = ap.parse_args(argv)
    synthesize(a.template, a.out, json.loads(a.spec))
    print(f"SYNTHETIC capture written to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
