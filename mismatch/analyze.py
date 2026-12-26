#!/usr/bin/env python3
"""MM-001 analysis of returned lab.capture.v1 run directories.

  python3 -I mismatch/analyze.py RUN_OR_PARENT [...] --out REPORT_DIR

Steps per run: structural validation (oracle/validate_capture.py), plan conformance
(stimulus bytes and events regenerated from mm001/plan.json), independent latency
measurement (step-edge midpoint, impulse peak, cross-correlation of first
differences; all must agree), latency-aligned per-segment gain, error versus every
hypothesis with the thresholds fixed in plan.json, Vol-change timing (HYP-L4).
Writes REPORT_DIR/mm001-report.json and mm001-report.md. Run directories are only
read. Exit 0: analysed (any verdict); 1: input rejected; 2: usage.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from functools import reduce
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mm001lib as L  # noqa: E402
from make_stimulus import find_required  # noqa: E402

L.add_paths()
import validate_capture  # noqa: E402  (oracle, merged on main; not modified)

REPORT_SCHEMA = "lab.mm001.report.v1"


class Rejected(Exception):
    pass


def mean(v):
    return sum(v) / len(v) if v else float("nan")


# ------------------------------------------------------------------ loading

def load_run(d: Path, plan: dict, plan_sha: str) -> dict:
    errs = validate_capture.validate(d)
    if errs:
        raise Rejected(f"{d}: validate_capture: " + "; ".join(errs))
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    g = json.loads((d / "graph.json").read_text(encoding="utf-8"))
    mm = m.get("mm001")
    if not isinstance(mm, dict):
        raise Rejected(f"{d}: manifest.mm001 missing")
    if mm.get("plan_sha256") != plan_sha:
        raise Rejected(f"{d}: plan_sha256 {mm.get('plan_sha256')!r} does not match mm001/plan.json {plan_sha}")
    try:
        key = mm["run_key"]
        info = L.parse_key(key)
    except (KeyError, ValueError) as e:
        raise Rejected(f"{d}: bad run_key: {e}")
    if key not in L.run_keys(plan):
        raise Rejected(f"{d}: run_key {key} not in plan")
    if m["rate_hz"] != plan["rate_hz"] or m["sample_count"] != plan["sample_count"]:
        raise Rejected(f"{d}: rate_hz/sample_count differ from plan")
    if m["atom"] != plan["atom"]:
        raise Rejected(f"{d}: atom {m['atom']!r} is not {plan['atom']}")
    vp = plan["vol_parameter"]
    if not any(p.get("name") == vp["name"] and p.get("unit") == vp["unit"] for p in m["parameters"]):
        raise Rejected(f"{d}: parameter {vp['name']} with unit {vp['unit']} missing")
    if (d / "stimulus.f32le").read_bytes() != L.pack_f32(L.stimulus(plan, key)):
        raise Rejected(f"{d}: stimulus.f32le differs from the plan stimulus for {key}")
    ev = json.loads((d / "events.json").read_text(encoding="utf-8"))["events"]
    if [(e["param"], e["sample"], e["value"]) for e in ev] != \
            [(e["param"], e["sample"], e["value"]) for e in L.events(plan, key)]:
        raise Rejected(f"{d}: events.json differs from the plan events for {key}")
    pc = mm.get("path_class")
    if pc not in plan["tolerances"]:
        raise Rejected(f"{d}: mm001.path_class {pc!r} not one of {sorted(plan['tolerances'])}")
    want = {k: v for k, v in plan["tolerances"][pc].items() if k != "comment"}
    if m["tolerance"] != want:
        raise Rejected(f"{d}: manifest.tolerance {m['tolerance']} differs from the pre-fixed plan tolerance {want}")
    vol, extras = None, [e["name"] for e in m.get("extra_files", [])]
    vc = plan["vol_channel"]
    for e in m.get("extra_files", []):
        if e["name"] == vc["name"]:
            if e["format"] != vc["format"] or e.get("unit") != vc["unit"]:
                raise Rejected(f"{d}: {vc['name']} must be format {vc['format']} with unit {vc['unit']}")
            vol = L.read_f32(d / vc["name"])
    return {
        "dir": str(d), "key": key, "info": info, "manifest": m, "path_class": pc, "vol": vol, "extras": extras,
        "synthetic": bool(m["synthetic"]) or bool(g.get("synthetic", False)),
        "required": find_required(m) + [f"graph.json:{p}" for p in find_required(g)],
        "x": L.read_f32(d / "stimulus.f32le"), "y": L.read_f32(d / "response.f32le"),
        "events": ev, "sums_sha256": L.sha256_file(d / "SHA256SUMS"),
    }


def collect(paths) -> list[Path]:
    out = []
    for p in map(Path, paths):
        if (p / "manifest.json").is_file():
            out.append(p)
        elif p.is_dir():
            out += sorted(q for q in p.iterdir() if (q / "manifest.json").is_file())
        else:
            raise Rejected(f"{p}: not a run directory")
    if not out:
        raise Rejected("no run directories found")
    return out


# ------------------------------------------------------------------ latency

def latency(x, y, plan, kind, pc):
    a = plan["analysis"]
    lm = a["max_lag_samples"]
    n = len(x)
    lo = 1 if kind == "calibration" else plan["markers"]["first_marker_sample"]
    ch = L.step_edges(x)
    imp = plan["markers"]["impulse_sample"]
    edges = []
    for i, e in enumerate(ch):
        if e < lo or e in (imp, imp + 1):
            continue
        prev = ch[i - 1] if i > 0 else 0
        nxt = ch[i + 1] if i + 1 < len(ch) else n
        if e - prev < lm + 16 or nxt - e < lm + 16:
            continue
        old = mean(y[prev + lm:e])
        new = mean(y[e + lm:nxt])
        if abs(new - old) < 1e-9:
            continue
        hit = next((k for k in range(e, min(n, e + lm + 1)) if abs(y[k] - new) < abs(y[k] - old)), None)
        edges.append(None if hit is None else hit - e)
    pi = ch.index(imp)
    base = mean(y[ch[pi - 1] + lm:imp])
    win = range(imp, min(n, imp + lm + 1))
    imp_lat = max(win, key=lambda k: (abs(y[k] - base), -k)) - imp
    dxs = [(e, x[e] - x[e - 1]) for e in ch if e >= lo]
    best, best_l = -1.0, None
    for l in range(0, lm + 1):
        r = abs(sum(dv * (y[e + l] - y[e + l - 1]) for e, dv in dxs if e + l < n))
        if r > best:
            best, best_l = r, l
    vals = [v for v in edges if v is not None] + [imp_lat, best_l]
    tol = a["latency_agreement_samples"][pc]
    agree = None not in edges and bool(edges) and max(vals) - min(vals) <= tol
    return {"edge": edges, "impulse": imp_lat, "xcorr": best_l, "agree": agree, "value": best_l}


def steady(start, end, lat, a, n):
    s, e = start + lat + a["steady_guard_after"], min(n, end + lat - a["steady_guard_before"])
    return range(s, max(s, e))


def droop(y, w):
    q = max(1, len(w) // 4)
    return abs(mean([y[i] for i in w[:q]]) - mean([y[i] for i in w[-q:]]))


def clipping(y, plan):
    thr = plan["analysis"]["clip_threshold_fs"]
    return sum(1 for v in y if abs(v) >= thr)


# ------------------------------------------------------------------ calibration

def analyse_cal(run, plan):
    a = plan["analysis"]
    x, y, pc = run["x"], run["y"], run["path_class"]
    tol = plan["tolerances"][pc]
    lat = latency(x, y, plan, "calibration", pc)
    L0 = lat["value"]
    lay = plan["calibration"]["layout"]
    lv = {}
    worst_droop = 0.0
    err = []
    g1 = L.law_gain("linear", plan["calibration"]["vol_code"])
    for i, (start, level) in enumerate(lay[:-1]):
        w = steady(start, lay[i + 1][0], L0, a, len(y))
        lv[level] = mean([y[k] for k in w])
        worst_droop = max(worst_droop, droop(y, w))
        err += [y[k] - g1 * x[k - L0] for k in w]
    scale = (lv[0.5] - lv[-0.5]) / 1.0
    offset = (lv[0.5] + lv[-0.5]) / 2.0
    max_abs = max(abs(e) for e in err)
    rms = math.sqrt(mean([e * e for e in err]))
    if pc == "digital_loopback":
        ok = max_abs <= tol["max_abs"] and rms <= tol["rms"]
    else:
        ok = scale > 0 and abs(offset) <= tol["offset_max_fs"] and abs(lv[0.0] - offset) <= tol["offset_max_fs"]
    return {"run": run["key"], "latency": lat, "scale": scale, "offset": offset, "offset_zero_plateau": lv[0.0],
            "level_pos": lv[0.5], "level_neg": lv[-0.5], "residual_vs_unity": {"max_abs": max_abs, "rms": rms},
            "droop_max": worst_droop, "clipped_samples": clipping(y, plan), "pass": ok}


# ------------------------------------------------------------------ sweep

def segments(plan, run, lat):
    starts = [e["sample"] for e in run["events"]]
    ends = starts[1:] + [plan["dc_end"]]
    return [(s, e, int(ev["value"])) for s, e, ev in zip(starts, ends, run["events"])]


def law_predictions(law, code, xv, pc):
    """Allowed noiseless outputs (before scale/offset) for one input sample."""
    g = L.law_gain(law, code)
    if law == "linear" and pc == "digital_loopback":
        return (g * xv,) + L.ssfr_f32_candidates(xv, code)
    return (g * xv,)


def analyse_sweep(run, plan, cal):
    a = plan["analysis"]
    x, y, pc = run["x"], run["y"], run["path_class"]
    tol = plan["tolerances"][pc]
    n = len(y)
    lat = latency(x, y, plan, "sweep", pc)
    L0 = lat["value"]
    sc, off = (1.0, 0.0) if pc == "digital_loopback" else (cal["scale"], cal["offset"])
    segs = []
    for s, e, code in segments(plan, run, L0):
        w = steady(s, e, L0, a, n)
        xl = mean([x[k - L0] for k in w])
        my = mean([y[k] for k in w])
        segs.append({"start": s, "end": e, "code": code, "u": code / L.TWO31, "x": xl, "mean_y": my,
                     "gain": (my - off) / (sc * xl), "droop": droop(y, w), "window": [w.start, w.stop]})
    laws = {}
    for law in L.LAWS:
        errs, seg_res = [], []
        for sg in segs:
            g = L.law_gain(law, sg["code"])
            se = []
            for k in range(*sg["window"]):
                preds = law_predictions(law, sg["code"], x[k - L0], pc)
                se.append(min((y[k] - (sc * p + off) for p in preds), key=abs))
            errs += se
            r = {"code": sg["code"], "G": g, "max_abs": max(map(abs, se))}
            if pc == "analog":
                if g > 0:
                    r["db_err"] = 20 * math.log10(sg["gain"] / g) if sg["gain"] > 0 else math.inf
                else:
                    r["offset_err"] = abs(sg["mean_y"] - off)
            seg_res.append(r)
        mx = max(map(abs, errs))
        rms = math.sqrt(mean([e * e for e in errs]))
        if pc == "digital_loopback":
            ok = mx <= tol["max_abs"] and rms <= tol["rms"]
        else:
            dbs = [r["db_err"] for r in seg_res if "db_err" in r]
            ok = all(abs(v) <= tol["max_abs"] for v in dbs) and \
                math.sqrt(mean([v * v for v in dbs])) <= tol["rms"] and \
                all(r["offset_err"] <= tol["offset_max_fs"] for r in seg_res if "offset_err" in r)
        laws[law] = {"pass": ok, "max_abs": mx, "rms": rms, "segments": seg_res}
    # Vol-change timing relative to event + audio latency
    trans = []
    for j in range(1, len(segs)):
        ev = segs[j]["start"]
        old, new = segs[j - 1]["mean_y"], segs[j]["mean_y"]
        lo_, hi_ = max(0, ev + L0 - a["transition_search_before"]), min(n - 4, ev + L0 + a["transition_search_after"])
        hit = None
        for k in range(lo_, hi_):
            if all(abs(y[k + i] - new) < abs(y[k + i] - old) for i in range(4)):
                hit = k
                break
        t = {"event": ev, "code": segs[j]["code"], "ref": ev, "delay": None if hit is None else hit - ev - L0}
        vol = run["vol"]
        if vol is not None:
            # measured Vol channel (same capture timebase as Out): delay of the gain change
            # relative to the measured Vol change, not to the nominal event
            vo, vn = L.f32(segs[j - 1]["code"] / L.TWO31), L.f32(segs[j]["code"] / L.TWO31)
            nv = next((k for k in range(lo_, hi_) if all(abs(vol[k + i] - vn) < abs(vol[k + i] - vo)
                                                         for i in range(4))), None)
            t["vol_change"] = nv
            t["vol_delay"] = None if nv is None else nv - ev - L0
            t["delay"] = None if hit is None or nv is None else hit - nv
            t["ref"] = None if nv is None else nv - L0
        trans.append(t)
    sign_ok = all((sg["mean_y"] - off) * sc * sg["x"] > 0 for sg in segs if sg["code"] > 0)
    return {"run": run["key"], "sign": run["info"]["sign"], "offset": run["info"]["offset"], "latency": lat,
            "timing_reference": "measured_vol" if run["vol"] is not None else "nominal_events",
            "segments": segs, "laws": laws, "transitions": trans, "sign_preserved": sign_ok,
            "droop_max": max(sg["droop"] for sg in segs), "clipped_samples": clipping(y, plan)}


def divisors(v):
    return [d for d in range(1, v + 1) if v % d == 0] if v > 0 else []


def timing(sweeps, plan, pc):
    a = plan["analysis"]
    rows = [(s["offset"], t["ref"], t["delay"]) for s in sweeps for t in s["transitions"]]
    offs = sorted({s["offset"] for s in sweeps})
    refs = sorted({s["timing_reference"] for s in sweeps})
    res = {"distinct_offsets": offs, "transitions": len(rows),
           "timing_reference": refs[0] if len(refs) == 1 else "mixed"}
    vd = [t["vol_delay"] for s in sweeps for t in s["transitions"] if t.get("vol_delay") is not None]
    if vd:
        res["vol_delivery"] = {"delay_min": min(vd), "delay_max": max(vd), "jitter": max(vd) - min(vd)}
    if res["timing_reference"] == "mixed":
        res.update(mode="unresolved", hyp_l4="undecided", note="Vol channel present in some sweeps only")
        return res
    if any(d is None for _, _, d in rows):
        res.update(mode="unresolved", hyp_l4="unresolved")
        return res
    ds = [d for _, _, d in rows]
    res.update(delay_min=min(ds), delay_max=max(ds), delay_mean=mean(ds), jitter=max(ds) - min(ds))
    per = {}
    for s in sweeps:
        for j, t in enumerate(s["transitions"]):
            per.setdefault(j, []).append(t["delay"])
    res["jitter_per_transition"] = [max(v) - min(v) for _, v in sorted(per.items())]
    if len(offs) < a["min_distinct_offsets_for_timing"]:
        res.update(mode="insufficient_trials", hyp_l4="undecided")
        return res
    if max(ds) - min(ds) <= a["timing_sync_spread_samples"][pc]:
        c = round(mean(ds))
        res.update(mode="sync" if c == 0 else "sync_fixed_control_delay", control_delay=c, hyp_l4="rejected")
        return res
    t = [e + d for _, e, d in rows]
    gcd = reduce(math.gcd, [abs(v - t[0]) for v in t[1:]], 0)
    cands = [b for b in divisors(gcd) if max(ds) - min(ds) < b <= a["block_size_max"]]
    if cands:
        res.update(mode="block_quantised", block_size_candidates=cands, change_residue=t[0] % cands[-1],
                   hyp_l4="supported (block-rate update)",
                   note="change time independent of event offset; offsets 1..7 bound B from below only")
    else:
        res.update(mode="async_jitter", hyp_l4="supported (asynchronous / jittered update)")
    return res


# ------------------------------------------------------------------ aggregate

def analyse(dirs, plan_path=L.PLAN_PATH):
    plan, plan_sha = L.load_plan(plan_path)
    runs = [load_run(d, plan, plan_sha) for d in dirs]
    keys = [r["key"] for r in runs]
    if len(set(keys)) != len(keys):
        raise Rejected("duplicate run_key in input set")
    pcs = {r["path_class"] for r in runs}
    if len(pcs) != 1:
        raise Rejected(f"mixed path classes {sorted(pcs)}")
    pc = pcs.pop()
    cals = [r for r in runs if r["info"]["kind"] == "calibration"]
    sws = [r for r in runs if r["info"]["kind"] == "sweep"]
    synthetic = any(r["synthetic"] for r in runs)
    required = {r["key"]: r["required"] for r in runs if r["required"]}
    flags = []
    missing = []
    if len(cals) < plan["calibration"]["required_trials"]:
        missing.append("calibration (step 0)")
    for s in plan["signs"]:
        have = {r["info"]["offset"] for r in sws if r["info"]["sign"] == s}
        for k in plan["required_trial_offsets"]:
            if k not in have:
                missing.append(f"sweep-{'pos' if s > 0 else 'neg'}-k{k}")
    if missing:
        flags.append("INCOMPLETE_SET")
    cal_res = [analyse_cal(r, plan) for r in cals]
    cal = None
    if cal_res:
        cal = {"scale": mean([c["scale"] for c in cal_res]), "offset": mean([c["offset"] for c in cal_res]),
               "scale_spread": max(c["scale"] for c in cal_res) - min(c["scale"] for c in cal_res),
               "pass": all(c["pass"] for c in cal_res)}
    sw_res = [analyse_sweep(r, plan, cal or {"scale": 1.0, "offset": 0.0}) for r in sws]
    allres = cal_res + sw_res
    lats = [r["latency"]["value"] for r in allres]
    if not all(r["latency"]["agree"] for r in allres):
        flags.append("LATENCY_METHODS_DISAGREE")
    if any(r["clipped_samples"] for r in allres):
        flags.append("CLIPPING")
    if pc == "analog" and any(r["droop_max"] > plan["tolerances"]["analog"]["droop_max_fs"] for r in allres):
        flags.append("DC_DROOP")
    lo_s, hi_s = plan["analysis"]["scale_range"]
    if cal and not (cal["pass"] and lo_s <= cal["scale"] <= hi_s):
        flags.append("CALIBRATION_FAILED")
    if sw_res and not all(s["sign_preserved"] for s in sw_res):
        flags.append("SIGN_NOT_PRESERVED")
    law_pass = {law: bool(sw_res) and all(s["laws"][law]["pass"] for s in sw_res) for law in L.LAWS}
    passing = [k for k, v in law_pass.items() if v]
    blocking = [f for f in ("INCOMPLETE_SET", "LATENCY_METHODS_DISAGREE", "CLIPPING", "DC_DROOP",
                            "CALIBRATION_FAILED") if f in flags]
    if blocking:
        verdict = "INCONCLUSIVE: " + ", ".join(blocking)
    elif len(passing) == 1:
        verdict = passing[0]
    elif not passing:
        verdict = "NONE (no pre-fixed hypothesis within tolerance)"
    else:
        verdict = "AMBIGUOUS: " + ", ".join(passing)
    hyp = {"linear": "HYP-L1", "square": "HYP-L2/L3", "u4": "HYP-L2/L3", "exp50": "HYP-L2/L3"}
    if synthetic:
        evidence = {"class": "TEST", "headline": L.SYNTHETIC_HEADLINE}
    elif required:
        evidence = {"class": None, "headline": "INCOMPLETE METADATA – not hardware evidence"}
    else:
        evidence = {"class": "OBS",
                    "headline": "Hardware capture (OBS candidate) – requires coordinator review before any claim"}
    tm = timing(sw_res, plan, pc) if sw_res else {"mode": "no_sweeps", "hyp_l4": "undecided"}
    return {
        "schema": REPORT_SCHEMA, "plan_id": plan["plan_id"], "plan_sha256": plan_sha,
        "evidence": evidence, "synthetic": synthetic, "unfilled_required": required,
        "path_class": pc, "tolerance": plan["tolerances"][pc],
        "inputs": [{"run": r["key"], "dir": r["dir"], "sha256sums_sha256": r["sums_sha256"],
                    "run_id": r["manifest"]["run_id"], "extra_files": r["extras"]} for r in runs],
        "missing_runs": missing, "flags": flags,
        "calibration": {"summary": cal, "runs": cal_res},
        "latency": {"per_run": dict(zip([r["run"] for r in allres], lats)),
                    "min": min(lats) if lats else None, "max": max(lats) if lats else None},
        "laws": {law: {"hypothesis": hyp[law], "pass": law_pass[law],
                       "max_abs": max((s["laws"][law]["max_abs"] for s in sw_res), default=None),
                       "rms": max((s["laws"][law]["rms"] for s in sw_res), default=None)} for law in L.LAWS},
        "verdict_law": verdict,
        "timing": tm,
        "sign_preserved": all(s["sign_preserved"] for s in sw_res) if sw_res else None,
        "sweeps": sw_res,
    }


def finite_json(o):
    """Replace non-finite floats (e.g. -inf dB) by strings so the report is strict JSON."""
    if isinstance(o, dict):
        return {k: finite_json(v) for k, v in o.items()}
    if isinstance(o, list):
        return [finite_json(v) for v in o]
    if isinstance(o, float) and not math.isfinite(o):
        return repr(o)
    return o


def _fmt(v):
    return "-" if v is None else (f"{v:.3e}" if isinstance(v, float) else str(v))


def markdown(rep) -> str:
    out = [f"# MM-001 analysis report", "", f"**{rep['evidence']['headline']}**", "",
           f"- evidence class: {rep['evidence']['class']}", f"- plan sha256: `{rep['plan_sha256']}`",
           f"- path class: {rep['path_class']}; tolerance: {json.dumps(rep['tolerance'], sort_keys=True)}",
           f"- runs: {len(rep['inputs'])}; missing: {', '.join(rep['missing_runs']) or 'none'}",
           f"- flags: {', '.join(rep['flags']) or 'none'}",
           f"- latency (samples): min {rep['latency']['min']}, max {rep['latency']['max']}", ""]
    c = rep["calibration"]["summary"]
    if c:
        out.append(f"Step 0: scale {c['scale']:.9f}, offset {c['offset']:.3e}, pass {c['pass']}")
        out.append("")
    out += ["| law | hypothesis | pass | max abs err | rms err |", "|---|---|---|---|---|"]
    for k, v in rep["laws"].items():
        out.append(f"| {k} | {v['hypothesis']} | {v['pass']} | {_fmt(v['max_abs'])} | {_fmt(v['rms'])} |")
    t = rep["timing"]
    out += ["", f"**Law verdict:** {rep['verdict_law']}", "",
            f"**Vol update timing** (reference: {t.get('timing_reference')}): {t.get('mode')}; "
            f"HYP-L4 {t.get('hyp_l4')}; delay "
            f"{t.get('delay_min')}..{t.get('delay_max')} samples, jitter {t.get('jitter')}"
            + (f", block candidates {t['block_size_candidates']}" if "block_size_candidates" in t else ""), "",
            f"**Sign preserved:** {rep['sign_preserved']}", ""]
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--plan", type=Path, default=L.PLAN_PATH)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    try:
        rep = analyse(collect(a.runs), a.plan)
    except Rejected as e:
        rep = {"schema": REPORT_SCHEMA, "status": "REJECTED", "reason": str(e),
               "evidence": {"class": None, "headline": "REJECTED – not evidence"}}
        (a.out / "mm001-report.json").write_text(L.dump_json(rep), encoding="utf-8")
        (a.out / "mm001-report.md").write_text(f"# MM-001 analysis report\n\n**REJECTED**\n\n{e}\n", encoding="utf-8")
        print(f"REJECTED: {e}")
        return 1
    rep["status"] = "ANALYSED"
    (a.out / "mm001-report.json").write_text(L.dump_json(finite_json(rep)), encoding="utf-8")
    (a.out / "mm001-report.md").write_text(markdown(rep), encoding="utf-8")
    print(rep["evidence"]["headline"])
    print(f"law: {rep['verdict_law']}; timing: {rep['timing'].get('mode')}; latency {rep['latency']['min']}"
          f"..{rep['latency']['max']}; flags: {','.join(rep['flags']) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
