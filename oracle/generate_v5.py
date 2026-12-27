#!/usr/bin/env python3
"""Deterministic exact vectors for contract v0.5 (DOMAIN_V5.md, V5-KERNELS.md).

Usage:
  python3 oracle/generate_v5.py --seed 21065 --count 1024 --mode ops     > ops.json
  python3 oracle/generate_v5.py --seed 21065 --count 1024 --mode kernels > kernels.json

mode ops:     lab.v5ops.v1, rows {op, xm, ym, xa, ya, status_in, overlap,
              result, written, status_out[, error]}; overlap in
              {"none", "m=a", "m=s"}; written = result without "m" when
              the product register is shared with an ALU result.
mode kernels: lab.v5kernels.v1 (= lab.v4kernels.v1), the 3 V5 kernels.
Rejected rows carry null result/written/status and error = "unsupported_number".
Algorithm and fixed rows: oracle/ORACLE.md (contract v0.5 section).
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import v3_exact as v3  # noqa: E402
import v5_exact as v5  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)
import generate_v3 as g3  # noqa: E402  (v0.3.1 operand drawers, unchanged)
import generate_v4 as g4  # noqa: E402  (v0.4 fixed rows and drawers, unchanged)

MODES = {"ops": ("lab.v5ops.v1", "v5-ops"), "kernels": ("lab.v5kernels.v1", "v5-kernels")}
OP_NAMES = tuple(v5.OPS)
KERNEL_NAMES = tuple(v5.KERNELS)
f32_bits = g3.f32_bits
SIGN = 0x80000000
# Seed tweak so the v5 streams are not the v4 streams with the same seed.
SEED_XOR = 0x5635_0000_0000_0000

# ------------------------------------------------------------------ fixed rows
# (op, overlap, xm, ym, xa, ya, expect, note). expect: {"m"/"a"/"s": hex}
# (the full result) or "reject:<v4_exact class>". Hand-derived; each row is
# emitted with status_in 00000 and 7ffff. The v4 fixed rows are emitted
# first with overlap "none".
FIXED_OVERLAP = [
    ("mf_mul_add", "m=a", "3f800000", "40000000", "3f800000", "40400000",
     {"m": "40000000", "a": "40800000"}, "1*2 || 1+3, rn = ra: register holds 4"),
    ("mf_mul_add", "m=a", "00000000", "3f800000", "40000000", "3f800000",
     {"m": "00000000", "a": "40400000"}, "+0 product discarded, mn = 0"),
    ("mf_mul_add", "m=a", "bf800000", "40000000", "3f800000", "3f800000",
     {"m": "c0000000", "a": "40000000"}, "negative product discarded: mn = 1, an = 0"),
    ("mf_mul_add", "m=a", "00000000", "bf800000", "40000000", "3f800000", "reject:m:neg_zero",
     "discarded product -0 still rejects"),
    ("mf_mul_add", "m=a", "7f7fffff", "40000000", "3f800000", "3f800000", "reject:m:overflow",
     "discarded product overflow still rejects"),
    ("mf_mul_add", "m=a", "3f800000", "40000000", "3f800000", "bf800000", "reject:a:zero",
     "ALU zero sum"),
    ("mf_mul_sub", "m=a", "40400000", "40400000", "40a00000", "40400000",
     {"m": "41100000", "a": "40000000"}, "3*3 || 5-3"),
    ("mf_mul_sub", "m=a", "bf000000", "3f000000", "3f800000", "40000000",
     {"m": "be800000", "a": "bf800000"}, "-0.5*0.5 || 1-2: mn = an = 1"),
    ("mf_mul_sub", "m=a", "3f000000", "00800000", "3f800000", "3f000000", "reject:m:tiny",
     "discarded product 2^-127 still rejects"),
    ("mf_mul_addsub", "m=a", "40000000", "40400000", "40000000", "3f800000",
     {"m": "40c00000", "a": "40400000", "s": "3f800000"}, "rn = ra"),
    ("mf_mul_addsub", "m=s", "40000000", "40400000", "40000000", "3f800000",
     {"m": "40c00000", "a": "40400000", "s": "3f800000"}, "rn = rs"),
    ("mf_mul_addsub", "m=s", "00000000", "00000000", "bf800000", "c0000000",
     {"m": "00000000", "a": "c0400000", "s": "3f800000"}, "+0 product || an-OR: sum < 0"),
    ("mf_mul_addsub", "m=a", "bf800000", "40000000", "3f800000", "40000000",
     {"m": "c0000000", "a": "40400000", "s": "bf800000"}, "negative product || an-OR: difference < 0"),
    ("mf_mul_addsub", "m=a", "bf800000", "00000000", "40000000", "3f800000", "reject:m:neg_zero",
     "discarded product -0"),
    ("mf_mul_addsub", "m=s", "7f7fffff", "40000000", "40000000", "3f800000", "reject:m:overflow",
     "discarded product overflow"),
    ("mf_mul_addsub", "m=s", "3f800000", "3f800000", "40000000", "40000000", "reject:s:zero",
     "ALU zero difference in the shared register"),
]

# (index in FIXED_OVERLAP, status_in) -> status_out. az 1, an 4, af 40, mn 80.
FIXED_OVERLAP_STATUS = {
    (0, "00000"): "00040", (0, "7ffff"): "7f840",
    (1, "00000"): "00040", (1, "7ffff"): "7f840",
    (2, "00000"): "000c0", (2, "7ffff"): "7f8c0",
    (7, "00000"): "000c4", (7, "7ffff"): "7f8c4",
    (11, "00000"): "00044", (11, "7ffff"): "7f844",
    (12, "00000"): "000c4", (12, "7ffff"): "7f8c4",
}

RENAME = {"clip_hi": "clip_hi_pc", "repeat_gain": "repeat_gain_pc"}
# V5-KERNELS.md: clip_hi_pc and repeat_gain_pc have the dataflow and steps of
# clip_hi and repeat_gain, so the v4 fixed rows are reused under the new names.
FIXED_KERNELS = [(RENAME[r[0]],) + tuple(r[1:]) for r in g4.FIXED_KERNELS if r[0] in RENAME] + [
    ("mf_overlap", {"a": "3f800000", "b": "40000000", "x": "3f800000", "y": "40000000"},
     {"s1": "40400000", "d": "3f800000"}, 9, ("00040", "7f840"), "s1 = 3, t = 5, d = 1"),
    ("mf_overlap", {"a": "3f800000", "b": "40000000", "x": "3f800000", "y": "c0000000"},
     {"s1": "bf800000", "d": "3f800000"}, 9, ("00044", "7f844"), "an-OR via t = -3; d = 1 > 0"),
    ("mf_overlap", {"a": "3f800000", "b": "40000000", "x": "40400000", "y": "bf800000"},
     {"s1": "40000000", "d": "40400000"}, 9, ("00040", "7f840"), "s1 = 2, t = 1, d = 3: all > 0"),
    ("mf_overlap", {"a": "3f800000", "b": "40000000", "x": "bf800000", "y": "40000000"},
     {"s1": "3f800000", "d": "bf800000"}, 9, ("00044", "7f844"), "an-OR via d = -1; t = 3 > 0"),
    ("mf_overlap", {"a": "bf800000", "b": "40000000", "x": "3f800000", "y": "40000000"},
     {"s1": "40400000", "d": "3f800000"}, 9, ("000c0", "7f8c0"), "negative discarded product: mn = 1"),
    ("mf_overlap", {"a": "00000000", "b": "40000000", "x": "3f800000", "y": "40000000"},
     {"s1": "40400000", "d": "3f800000"}, 9, ("00040", "7f840"), "+0 discarded product"),
    ("mf_overlap", {"a": "bf800000", "b": "00000000", "x": "3f800000", "y": "40000000"},
     "reject:mf1[m:neg_zero]", None, None, "discarded -0 product rejects; ALU all in domain"),
    ("mf_overlap", {"a": "7f7fffff", "b": "40000000", "x": "3f800000", "y": "40000000"},
     "reject:mf1[m:overflow]", None, None, "discarded product overflow"),
    ("mf_overlap", {"a": "3f800000", "b": "40000000", "x": "3f800000", "y": "bf800000"},
     "reject:mf1[a:zero]", None, None, "s1 = 1 + (-1)"),
    ("mf_overlap", {"a": "3f800000", "b": "40000000", "x": "40000000", "y": "bf800000"},
     "reject:mf2[a:zero]", None, None, "s1 = 1, t = 1 + (-1)"),
    ("mf_overlap", {"a": "3f800000", "b": "40000000", "x": "00000000", "y": "3f800000"},
     "reject:mf2[s:zero]", None, None, "x = +0: s1 = y, d = 0"),
    ("mf_overlap", {"a": "3f800000", "b": "40000000", "x": "3f800000", "y": "4c000000"},
     "reject:mf2[s:zero]", None, None, "x absorbed: 2^25 + 1 rounds to 2^25, d = 0"),
    ("mf_overlap", {"a": "3f800000", "b": "40000000", "x": "40400000", "y": "4b800000"},
     {"s1": "4b800002", "d": "40800000"}, 9, ("00040", "7f840"),
     "2^24 + 3 ties to even 2^24 + 4; d = 4 != x"),
]

def _got(fn):
    try:
        return fn()
    except v3.Rejected as e:
        return "reject:" + e.cls


def _check(expect, got, what):
    if got != expect:
        raise AssertionError(f"fixed row {what}: expected {expect}, got {got}")


# ------------------------------------------------------------------ op rows

parse_opnd = g4.parse_opnd


def op_row(op, overlap, xm, ym, xa, ya, st):
    row = {"op": op, "xm": xm, "ym": ym, "xa": xa, "ya": ya, "status_in": v3.fmt_status(st),
           "overlap": overlap}
    try:
        r, w, so = v5.op5(op, overlap, parse_opnd(xm), parse_opnd(ym), v3.parse_hex(xa), v3.parse_hex(ya), st)
        row["result"] = {k: v3.fmt_hex(r[k]) for k in v5.RESULT_KEYS[op]}
        row["written"] = {k: v3.fmt_hex(w[k]) for k in v5.RESULT_KEYS[op] if k in w}
        row["status_out"] = v3.fmt_status(so)
    except v3.Rejected as e:
        row.update(result=None, written=None, status_out=None, error=e.error)
    return row


def fixed_op_rows():
    rows = []
    plain = [(op, "none", xm, ym, xa, ya, ex, note) for op, xm, ym, xa, ya, ex, note in g4.FIXED_OPS]
    status = {(k, s): v for (k, s), v in g4.FIXED_OP_STATUS.items()}
    status.update({(k + len(plain), s): v for (k, s), v in FIXED_OVERLAP_STATUS.items()})
    for idx, (op, ov, xm, ym, xa, ya, expect, _) in enumerate(plain + FIXED_OVERLAP):
        if (op == "addsub_f32") != (xm == "-" and ym == "-"):
            raise AssertionError(f"fixed op row {idx}: multiplier operands")

        def res(op=op, xm=xm, ym=ym, xa=xa, ya=ya):
            r, _ = v5.OPS[op](parse_opnd(xm), parse_opnd(ym), v3.parse_hex(xa), v3.parse_hex(ya), 0)
            return {k: v3.fmt_hex(r[k]) for k in v5.RESULT_KEYS[op]}
        _check(expect, _got(res), idx)
        for st in (0, v3.ALL):
            row = op_row(op, ov, xm, ym, xa, ya, st)
            want = status.get((idx, row["status_in"]))
            if want is not None:
                _check(want, row["status_out"], f"{idx} status")
            if row["result"] is not None:
                want_w = dict(row["result"]) if ov == "none" else {
                    k: v for k, v in row["result"].items() if k != "m"}
                _check(want_w, row["written"], f"{idx} written")
            rows.append(row)
    return rows


# Overlap draw tables (of 8) per op: the shared-destination cases are
# weighted up so each mf op has >= 48 in-domain overlap rows at count 1024.
OVERLAP_DRAW = {
    "mf_mul_add": ("none",) * 3 + ("m=a",) * 5,
    "mf_mul_sub": ("none",) * 3 + ("m=a",) * 5,
    "addsub_f32": ("none",) * 8,
    "mf_mul_addsub": ("none",) * 2 + ("m=a",) * 3 + ("m=s",) * 3,
}


def gen_ops(seed, count):
    rows = fixed_op_rows()
    seen = {(r["op"], r["xm"], r["ym"], r["xa"], r["ya"], r["status_in"], r["overlap"]) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR)
    out = []
    while len(out) < count:
        name = OP_NAMES[len(out) % len(OP_NAMES)]       # round robin
        ov = OVERLAP_DRAW[name][rng.below(8)]
        op, xm, ym, xa, ya, st = g4.draw_op(rng, name)
        key = (op, xm, ym, xa, ya, v3.fmt_status(st), ov)
        if key in seen:
            continue
        seen.add(key)
        out.append(op_row(op, ov, xm, ym, xa, ya, st))
    return rows + out


# ------------------------------------------------------------------ kernel rows

def kernel_row(name, inputs):
    row = {"kernel": name, "inputs": dict(inputs)}
    try:
        r = v5.run_kernel(name, {k: v3.parse_hex(v) for k, v in inputs.items()})
        row.update(out={k: v3.fmt_hex(v) for k, v in r["out"].items()},
                   state={k: v3.fmt_hex(v) for k, v in r["state"].items()},
                   steps=r["steps"],
                   status_out_00000=v3.fmt_status(r["st0"]), status_out_7ffff=v3.fmt_status(r["st1"]))
    except v3.Rejected as e:
        row.update(out=None, state=None, steps=None, status_out_00000=None, status_out_7ffff=None,
                   error=e.error)
    return row


def fixed_kernel_rows():
    rows = []
    for idx, (name, inputs, expect, steps, sts, _) in enumerate(FIXED_KERNELS):
        bits = {k: v3.parse_hex(v) for k, v in inputs.items()}
        _check(expect, _got(lambda: {k: v3.fmt_hex(v) for k, v in v5.run_kernel(name, bits)["out"].items()}),
               f"kernel {idx}")
        row = kernel_row(name, inputs)
        if steps is not None:
            _check(steps, row["steps"], f"kernel {idx} steps")
        if sts is not None:
            _check(sts, (row["status_out_00000"], row["status_out_7ffff"]), f"kernel {idx} status")
        rows.append(row)
    return rows


draw_signal, nonzero_signal, norm, big = g4.draw_signal, g4.nonzero_signal, g4.norm, g4.big
INVALID = g4.INVALID


def draw_mf_overlap(rng):
    d = {"a": draw_signal(rng), "b": g4.draw_coef(rng, signed=True), "x": draw_signal(rng),
         "y": draw_signal(rng)}
    c = rng.below(16)
    if c == 6:                                # +0 discarded product (in domain)
        if rng.below(2):
            d["b"], d["a"] = 0, d["a"] & 0x7FFFFFFF
        else:
            d["a"], d["b"] = 0, d["b"] & 0x7FFFFFFF
    elif c in (7, 8):                         # discarded product out of domain, ALU usually fine
        k = rng.below(4)
        if k == 0:                            # -x * +0 = -0
            d["b"], d["a"] = 0, nonzero_signal(rng) | SIGN
        elif k == 1:                          # +0 * -y = -0
            d["a"], d["b"] = 0, nonzero_signal(rng) | SIGN
        elif k == 2:                          # overflow
            d["a"], d["b"] = big(rng, 64, 127, rng.below(2)), big(rng, 64, 127, rng.below(2))
        else:                                 # tiny
            d["a"], d["b"] = big(rng, -126, -64, rng.below(2)), big(rng, -126, -64, rng.below(2))
        if rng.below(4) == 0:
            d["a" if rng.below(2) else "b"] = INVALID[rng.below(len(INVALID))]
    elif c in (9, 10):                        # signs of t and d differ (the an-OR matters)
        sx = 0 if c == 9 else 1               # c = 9: d > 0 > t; c = 10: d < 0 < t (usually)
        Ex = rng.between(-20, 2)
        d["x"] = norm(rng, Ex, Ex, sign=sx)
        d["y"] = norm(rng, Ex - 1, Ex + 1, sign=1 - sx)
    elif c == 11:                             # s1 = 0
        d["x"] = nonzero_signal(rng)
        d["y"] = d["x"] ^ SIGN
    elif c == 12:                             # t = 0: x = -2y
        d["y"] = norm(rng, -20, 2)
        d["x"] = (d["y"] + (1 << 23)) ^ SIGN
    elif c == 13:                             # d = 0: x = +0 or x absorbed by y
        if rng.below(2):
            d["x"] = 0
        else:
            Ey = rng.between(-20, 3)
            d["y"] = norm(rng, Ey, Ey)
            d["x"] = norm(rng, Ey - 60, Ey - 26)
    elif c == 14:
        d[("x", "y")[rng.below(2)]] = INVALID[rng.below(len(INVALID))]
    elif c == 15:                             # rounding tie in s1
        d["x"] = nonzero_signal(rng)
        d["y"] = g3.tie_partner(rng, d["x"])
    return d


DRAW = {
    "clip_hi_pc": g4.draw_clip_hi,
    "repeat_gain_pc": g4.draw_repeat_gain,
    "mf_overlap": draw_mf_overlap,
}


def gen_kernels(seed, count):
    rows = fixed_kernel_rows()
    seen = {(r["kernel"], tuple(r["inputs"].values())) for r in rows}
    rng = SplitMix64(seed ^ SEED_XOR)
    out = []
    while len(out) < count:
        name = KERNEL_NAMES[len(out) % len(KERNEL_NAMES)]      # round robin
        d = DRAW[name](rng)
        slots = v5.KERNELS[name][0]
        inputs = {k: v3.fmt_hex(d[k]) for k in slots}
        key = (name, tuple(inputs.values()))
        if key in seen:
            continue
        seen.add(key)
        out.append(kernel_row(name, inputs))
    return rows + out


def generate(seed, count, mode):
    if mode not in MODES:
        raise ValueError(f"mode must be one of {sorted(MODES)}")
    if isinstance(seed, bool) or not (0 <= seed <= M64):
        raise ValueError("seed must be in [0, 2^64)")
    if not (0 <= count <= MAX_COUNT):
        raise ValueError(f"count must be in [0, {MAX_COUNT}]")
    return gen_ops(seed, count) if mode == "ops" else gen_kernels(seed, count)


def render(mode, rows):
    schema, m = MODES[mode]
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows)
    return '{"schema":"' + schema + '","mode":"' + m + '","rows":[\n' + body + "]}\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--count", type=int, required=True)
    p.add_argument("--mode", choices=sorted(MODES), required=True)
    a = p.parse_args(argv)
    try:
        text = render(a.mode, generate(a.seed, a.count, a.mode))
    except ValueError as e:
        p.error(str(e))
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
