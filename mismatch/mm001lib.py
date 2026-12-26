"""Shared MM-001 helpers: plan loading, deterministic stimulus layout, binary32 I/O,
gain laws and the SSFR 1.31 product (include/lab/DOMAIN_V2.md).

Standard library only. No network, no hardware, no randomness.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PLAN_PATH = HERE / "mm001" / "plan.json"
REQUIRED_PREFIX = "REQUIRED"
SYNTHETIC_HEADLINE = "SYNTHETIC – not hardware evidence"
TWO31 = 1 << 31
DATA_FILES = ("manifest.json", "stimulus.f32le", "response.f32le", "events.json", "graph.json")


def add_paths(root: Path = ROOT) -> None:
    """Make reference-models (vcvref) and oracle (validate_capture) importable under -I."""
    for p in (root / "reference-models", root / "oracle"):
        s = str(p)
        if s not in sys.path:
            sys.path.insert(0, s)


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def dump_json(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def load_plan(path: Path = PLAN_PATH) -> tuple[dict, str]:
    raw = Path(path).read_bytes()
    return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()


# ---------------------------------------------------------------- binary32 I/O

def f32(v: float) -> float:
    return struct.unpack("<f", struct.pack("<f", v))[0]


def pack_f32(vals) -> bytes:
    return struct.pack("<%df" % len(vals), *vals)


def read_f32(p: Path) -> list[float]:
    raw = Path(p).read_bytes()
    if len(raw) % 4:
        raise ValueError(f"{p}: length not a multiple of 4")
    return [v for (v,) in struct.iter_unpack("<f", raw)]


# ---------------------------------------------------------------- run layout

def run_keys(plan: dict) -> list[str]:
    keys = [f"cal-t{t}" for t in range(1, plan["calibration"]["trials"] + 1)]
    for s in plan["signs"]:
        for k in plan["trial_offsets"]:
            keys.append(f"sweep-{'pos' if s > 0 else 'neg'}-k{k}")
    return keys


def parse_key(key: str) -> dict:
    parts = key.split("-")
    if len(parts) == 2 and parts[0] == "cal" and parts[1].startswith("t") and parts[1][1:].isdigit():
        return {"kind": "calibration", "sign": 1, "offset": 0, "trial": int(parts[1][1:])}
    if len(parts) == 3 and parts[0] == "sweep" and parts[1] in ("pos", "neg") and parts[2].startswith("k") \
            and parts[2][1:].isdigit():
        return {"kind": "sweep", "sign": 1 if parts[1] == "pos" else -1, "offset": int(parts[2][1:]), "trial": None}
    raise ValueError(f"unknown run key {key!r}")


def _piecewise(n: int, layout) -> list[float]:
    """layout: [[start, level], ...] ascending; level holds until next start."""
    out = [0.0] * n
    for i, (start, level) in enumerate(layout):
        end = layout[i + 1][0] if i + 1 < len(layout) else n
        for j in range(start, end):
            out[j] = float(level)
    return out


def input_layout(plan: dict, key: str) -> list[list]:
    info = parse_key(key)
    s = info["sign"]
    if info["kind"] == "calibration":
        lay = [list(x) for x in plan["calibration"]["layout"]]
    else:
        lay = [[0, s * plan["dc_level_fs"]]]
    lay += [[a, s * b] for a, b in plan["markers"]["layout"]]
    return lay


def stimulus(plan: dict, key: str) -> list[float]:
    return _piecewise(plan["sample_count"], input_layout(plan, key))


def events(plan: dict, key: str) -> list[dict]:
    info = parse_key(key)
    name = plan["vol_parameter"]["name"]
    if info["kind"] == "calibration":
        return [{"param": name, "sample": 0, "value": plan["calibration"]["vol_code"]}]
    ev = [{"param": name, "sample": 0, "value": plan["vol_codes"][0]}]
    for start, code in zip(plan["segment_starts"][1:], plan["vol_codes"][1:]):
        ev.append({"param": name, "sample": start + info["offset"], "value": code})
    return ev


def step_edges(x: list[float], lo: int = 1) -> list[int]:
    return [n for n in range(max(1, lo), len(x)) if x[n] != x[n - 1]]


# ---------------------------------------------------------------- gain laws

def law_gain(law: str, code: int) -> float:
    """Gain predicted by each hypothesis for a raw Vol code (independent sources only)."""
    add_paths()
    from vcvref.vca import vca1_gain, vca2_exp_curve  # reference-models (A7)
    u = code / TWO31
    if law == "linear":
        return vca1_gain(1.0, 10.0 * u, "linear")
    if law == "square":
        return u * u
    if law == "u4":
        return vca1_gain(1.0, 10.0 * u, "exponential")
    if law == "exp50":
        return vca2_exp_curve(u)
    raise ValueError(law)


LAWS = ("linear", "square", "u4", "exp50")


def ssfr(x: int, y: int) -> tuple[int, ...]:
    """Rn = Rx * Ry (SSFR) per DOMAIN_V2.md. Returns the candidate results: one
    value when the contract defines it, two (T, T+1) when the case is manual-ambiguous
    (tie, MU region). x = y = -2^31 raises (excluded, never guessed)."""
    if not (-TWO31 <= x < TWO31 and -TWO31 <= y < TWO31):
        raise ValueError("operand out of int32 range")
    if x == y == -TWO31:
        raise ValueError("unsupported_number: x = y = -2^31")
    m = 2 * x * y
    t = m >> 32
    f = m & 0xFFFFFFFF
    if f == 1 << 31 or (t in (0, -1) and f != 0):
        return (t, t + 1)
    return (t + (1 if f > (1 << 31) else 0),)


def to_q31(v: float) -> int:
    q = v * TWO31
    if q != int(q) or not (-TWO31 <= q < TWO31):
        raise ValueError(f"{v!r} is not an exact 1.31 value")
    return int(q)


def ssfr_f32_candidates(xv: float, code: int) -> tuple[float, ...]:
    """Binary32 capture values allowed by HYP-L1 with SSFR rounding (int32/2^31 -> f32)."""
    return tuple(sorted({f32(r / TWO31) for r in ssfr(to_q31(xv), code)}))
