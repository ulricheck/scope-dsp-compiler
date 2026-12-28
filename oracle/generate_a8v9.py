#!/usr/bin/env python3
"""Rows lab.a8v9.v1 for the four A8 contract v0.9 kernels (delayv, fir8, comb, blockgain).

Usage:
  python3 -I -B oracle/generate_a8v9.py --seed 21065 --count 160            > rows.json
  python3 -I -B oracle/generate_a8v9.py --seed 21065 --count 160 --check oracle/a8v9/rows.json

--count is the number of drawn rows per kernel (after the fixed rows).
Schema, fixed rows and the drawing: oracle/A8V9-SCHEMA.md.
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import a8v9_exact as k9  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

SCHEMA = "lab.a8v9.v1"
SEED_XOR = 0x4138_5639_0000_0000                  # "A8V9"
NAMES = tuple(k9.KERNELS)
M32, TWO32 = 0xFFFFFFFF, 1 << 32
ONE, HALF, TWO = 0x3F800000, 0x3F000000, 0x40000000
INVALID = (0x80000000, 0x7FC00000, 0x7F800000, 0xFF800000, 0x00000001, 0x807FFFFF)
BIG = 0x7F000000                                  # 2^127
TINY = 0x00800000                                 # 2^-126
OOD_OFF = (16, -16, 17, 0x7FFFFFFF, -(1 << 31))
DEFAULT_COUNT = 160


def h8(v):
    return f"{v & M32:08x}"


def f32(sign, e, mant=0):
    return (sign << 31) | ((e + 127) << 23) | mant


def enc(kind, v):
    if kind == "circ":
        return {"ptr": h8(v["ptr"]), "buf": [h8(x) for x in v["buf"]]}
    if isinstance(v, list):
        return [h8(x) for x in v]
    return h8(v)


def dec(v):
    if isinstance(v, dict):
        return {"ptr": int(v["ptr"], 16), "buf": [int(x, 16) for x in v["buf"]]}
    if isinstance(v, list):
        return [int(x, 16) for x in v]
    return int(v, 16)


def make_row(name, inputs, tag, chain, seq, i7):
    slots, outs, states, kinds, _ = k9.KERNELS[name]
    row = {"kernel": name, "tag": tag, "chain": chain, "seq": seq, "i7": i7,
           "inputs": {s: enc(kinds[s], inputs[s]) for s in slots}}
    try:
        out, state = k9.run(name, {s: dec(row["inputs"][s]) for s in slots})   # the words as written
    except k9.Rejected as e:
        row.update(outcome="rejected", error=e.error, reject_pc="any", out=None, state=None)
        return row, None
    row.update(outcome="ok", error=None, reject_pc=None, out={s: h8(out[s]) for s in outs},
               state={s: enc(kinds[s], state[s]) for s in states})
    return row, state


# ------------------------------------------------------------------ value draws

def draw_f(rng, lo=-6, hi=6):
    return f32(rng.below(2), rng.between(lo, hi), rng.below(1 << 23))


def draw_gain(rng):
    return f32(rng.below(2), rng.between(-2, 0), rng.below(1 << 23))


def draw_any(rng):
    return rng.below(TWO32)


def edge_ptr(rng, base, ln):
    c = rng.below(4)
    return base if c == 0 else base + ln - 1 if c == 1 else base + rng.below(ln)


def bad_ptr(rng, base, ln):
    return (base - 1, base + ln, base + ln + 1, base + 2 * ln, 0, M32, base - ln,
            base - 1 - rng.below(64), base + ln + rng.below(64))[rng.below(9)] & M32


def draw_off(rng, ln):
    c = rng.below(8)
    if c == 0:
        return (0, 1, -1, ln - 1, -(ln - 1), ln // 2)[rng.below(6)]
    return rng.between(-(ln - 1), ln - 1)


# ------------------------------------------------------------------ fixed rows

def _circ(ptr, words):
    return {"ptr": ptr, "buf": list(words)}


F = [f32(0, e) for e in range(-3, 13)]            # distinct normals 2^-3 .. 2^12
DV = [f32(k & 1, k - 8, k * 0x10101) for k in range(16)]
FR = [f32(0, k - 3) for k in range(8)]
CB = [f32(k & 1, k - 6, k * 0x2003) for k in range(12)]


def fixed_inputs():
    """(kernel, inputs, tag) single-sample edge rows."""
    rows = []
    # delayv: every p, offsets that wrap both ways
    for j in range(16):
        d, st = ((15, -15, 8, 0)[j % 4], (1, -1, 15, -15)[j % 4])
        rows.append(("delayv", {"x": ONE, "d": d, "step": st, "g": HALF, "buf": _circ(0xC240 + j, DV)},
                     f"edge:p{j}"))
    rows += [
        ("delayv", {"x": TWO, "d": 1, "step": 1, "g": ONE, "buf": _circ(0xC24F, DV)}, "edge:top_wrap"),
        ("delayv", {"x": TWO, "d": -1, "step": -1, "g": ONE, "buf": _circ(0xC240, DV)}, "edge:bottom_wrap"),
        ("delayv", {"x": INVALID[1], "d": 3, "step": 0, "g": ONE, "buf": _circ(0xC245, DV)},
         "edge:x_any_bits_stored"),
    ]
    for p in (0xC23F, 0xC250, 0xC251, 0xC260, 0, M32):
        rows.append(("delayv", {"x": ONE, "d": 0, "step": 1, "g": ONE, "buf": _circ(p, DV)}, f"edge:bad_p_{p:x}"))
    for d in OOD_OFF:
        rows.append(("delayv", {"x": ONE, "d": d, "step": 1, "g": ONE, "buf": _circ(0xC248, DV)}, f"edge:bad_d_{d}"))
    for s in OOD_OFF:
        rows.append(("delayv", {"x": ONE, "d": 1, "step": s, "g": ONE, "buf": _circ(0xC248, DV)},
                     f"edge:bad_step_{s}"))
    rows += [
        ("delayv", {"x": ONE, "d": 0, "step": 1, "g": BIG, "buf": _circ(0xC240, [BIG] * 16)}, "edge:mul_overflow"),
        ("delayv", {"x": ONE, "d": 2, "step": 1, "g": INVALID[1], "buf": _circ(0xC240, DV)}, "edge:g_nan"),
        ("delayv", {"x": ONE, "d": 0, "step": 1, "g": ONE, "buf": _circ(0xC240, [0x80000000] + DV[1:])},
         "edge:read_minus_zero"),
        ("delayv", {"x": ONE, "d": 0, "step": 1, "g": TINY, "buf": _circ(0xC240, [HALF] + DV[1:])},
         "edge:mul_underflow"),
    ]
    # fir8: every p, coefficient order
    c = [f32(0, -k) for k in range(8)]           # 1, 1/2, ..., 1/128
    for j in range(8):
        rows.append(("fir8", {"x": f32(0, 4), "c": c, "hist": _circ(0xC230 + j, FR), "snap": [0] * 8},
                     f"edge:p{j}"))
    for p in (0xC22F, 0xC238, 0xC239, 0xC240, 0, M32):
        rows.append(("fir8", {"x": ONE, "c": c, "hist": _circ(p, FR), "snap": [0] * 8}, f"edge:bad_p_{p:x}"))
    rows += [
        ("fir8", {"x": ONE, "c": [0] + c[1:], "hist": _circ(0xC230, FR), "snap": [0] * 8}, "edge:zero_first_product"),
        ("fir8", {"x": ONE, "c": [ONE] * 8, "hist": _circ(0xC233, [BIG] * 8), "snap": [0] * 8},
         "edge:sum_overflow"),
        ("fir8", {"x": ONE, "c": [INVALID[0]] + c[1:], "hist": _circ(0xC230, FR), "snap": [0] * 8},
         "edge:c_minus_zero"),
        ("fir8", {"x": f32(1, -1), "c": [ONE] * 8, "hist": _circ(0xC237, [f32(0, -1)] + FR[1:]),
                  "snap": [0] * 8}, "edge:x_cancels_oldest"),
    ]
    # comb: every p; p = B wraps backwards to B + L - 1
    for j in range(12):
        rows.append(("comb", {"x": ONE, "g": HALF, "t": TWO, "buf": _circ(0xC250 + j, CB)}, f"edge:p{j}"))
    for p in (0xC24F, 0xC25C, 0xC25D, 0xC268, 0, M32):
        rows.append(("comb", {"x": ONE, "g": HALF, "t": TWO, "buf": _circ(p, CB)}, f"edge:bad_p_{p:x}"))
    rows += [
        ("comb", {"x": f32(1, -1), "g": ONE, "t": ONE, "buf": _circ(0xC250, [HALF] + CB[1:])}, "edge:zero_sum"),
        ("comb", {"x": ONE, "g": BIG, "t": ONE, "buf": _circ(0xC251, [CB[0], BIG] + CB[2:])}, "edge:g_d_overflow"),
        ("comb", {"x": ONE, "g": ONE, "t": INVALID[2], "buf": _circ(0xC252, CB)}, "edge:t_inf"),
        ("comb", {"x": ONE, "g": 0, "t": ONE, "buf": _circ(0xC25A, CB)}, "edge:g_zero"),
        ("comb", {"x": ONE, "g": 0, "t": ONE, "buf": _circ(0xC25B, CB)}, "edge:g_zero_d_negative"),
    ]
    # blockgain
    w = [f32(0, -k // 2) for k in range(16)]
    bg = [f32(k & 1, k // 4) for k in range(16)]
    mat = [(0x01000000 * k + 0x3F) & M32 for k in range(128)]  # every word unused except 3, 35, 67, 99
    for r in range(4):
        mat[32 * r + 3] = f32(r & 1, r)
    rows += [
        ("blockgain", {"x": ONE, "g": TWO, "w": w, "buf": [INVALID[1]] + bg[1:], "mat": mat}, "edge:buf0_overwritten"),
        ("blockgain", {"x": ONE, "g": ONE, "w": [ONE] * 16, "buf": [ONE] * 16, "mat": mat}, "edge:all_ones"),
        ("blockgain", {"x": ONE, "g": BIG, "w": w, "buf": [BIG] + bg[1:], "mat": mat}, "edge:gain_overflow"),
        ("blockgain", {"x": ONE, "g": TWO, "w": [INVALID[3]] + w[1:], "buf": bg, "mat": mat}, "edge:w_inf"),
        ("blockgain", {"x": ONE, "g": TWO, "w": w, "buf": bg, "mat": mat[:99] + [INVALID[0]] + mat[100:]},
         "edge:mat99_minus_zero"),
        ("blockgain", {"x": f32(1, 1), "g": ONE, "w": [0] * 15 + [ONE], "buf": [ONE] * 15 + [f32(1, 1)],
                       "mat": mat[:99] + [f32(0, 1)] + mat[100:]}, "edge:edge_zero_sum"),
    ]
    return rows


FIXED = fixed_inputs()


# ------------------------------------------------------------------ chains

def draw_start(rng, name):
    """A chain start: inputs of the first sample (state included) and a tag."""
    c = rng.below(16)
    c = 0 if c == 15 else c                       # bad pointer 2/16
    if name == "delayv":
        buf = [draw_f(rng) for _ in range(16)]
        p = edge_ptr(rng, 0xC240, 16)
        d, st, tag = draw_off(rng, 16), draw_off(rng, 16), "rand"
        g = draw_gain(rng)
        if c == 0:
            p, tag = bad_ptr(rng, 0xC240, 16), "bad_p"
        elif c == 1:
            d, tag = (OOD_OFF[rng.below(5)] if rng.below(2) else rng.below(TWO32)), "bad_d"
            if -16 < s32w(d) < 16:
                d = 16
        elif c == 2:
            st, tag = OOD_OFF[rng.below(5)], "bad_step"
        elif c == 3:
            g, tag = (INVALID[rng.below(6)] if rng.below(2) else f32(0, rng.between(120, 127))), "g_ood"
        return {"x": draw_f(rng), "d": d & M32, "step": st & M32, "g": g, "buf": _circ(p, buf)}, tag
    if name == "fir8":
        hist = [draw_f(rng) for _ in range(8)]
        cc = [draw_gain(rng) for _ in range(8)]
        p, tag = edge_ptr(rng, 0xC230, 8), "rand"
        if c == 0:
            p, tag = bad_ptr(rng, 0xC230, 8), "bad_p"
        elif c == 1:
            cc[rng.below(8)], tag = INVALID[rng.below(6)], "c_ood"
        elif c == 2:
            hist, cc, tag = [draw_f(rng, 60, 66) for _ in range(8)], [draw_f(rng, 60, 66) for _ in range(8)], "big"
        return {"x": draw_f(rng), "c": cc, "hist": _circ(p, hist), "snap": [draw_any(rng) for _ in range(8)]}, tag
    if name == "comb":
        buf = [draw_f(rng) for _ in range(12)]
        p, tag = edge_ptr(rng, 0xC250, 12), "rand"
        g, t = draw_gain(rng), draw_gain(rng)
        if c == 0:
            p, tag = bad_ptr(rng, 0xC250, 12), "bad_p"
        elif c == 1:
            t, tag = INVALID[rng.below(6)], "t_ood"
        elif c == 2:
            g, tag = f32(0, rng.between(120, 127)), "g_big"
        return {"x": draw_f(rng), "g": g, "t": t, "buf": _circ(p, buf)}, tag
    w = [draw_gain(rng) for _ in range(16)]
    buf = [draw_f(rng) for _ in range(16)]
    mat = [draw_any(rng) for _ in range(128)]
    for r in range(4):
        mat[32 * r + 3] = draw_f(rng)
    g, tag = f32(rng.below(2), rng.between(-1, 0), rng.below(1 << 23)), "rand"
    if c == 0:
        w[rng.below(16)], tag = INVALID[rng.below(6)], "w_ood"
    elif c == 1:
        g, tag = f32(0, rng.between(100, 127)), "g_big"
    return {"x": draw_f(rng), "g": g, "w": w, "buf": buf, "mat": mat}, tag


def s32w(v):
    v &= M32
    return v - TWO32 if v >> 31 else v


def next_inputs(rng, name, prev, state):
    """The next sample of a chain: new sync input and params, the state carried."""
    nxt = dict(prev)
    nxt.update(state)
    nxt["x"] = draw_f(rng)
    if name == "delayv":
        nxt["d"] = draw_off(rng, 16) & M32
        nxt["step"] = draw_off(rng, 16) & M32 if rng.below(4) else prev["step"]
    return nxt


CHAIN_LEN = {"delayv": 35, "fir8": 19, "comb": 27, "blockgain": 4}


def gen(seed, count):
    rows = []
    for idx, (name, inputs, tag) in enumerate(FIXED):
        row, _ = make_row(name, inputs, tag, f"{name}.e{idx}", 0, idx & 1)
        rows.append(row)
    for name in NAMES:
        rng = SplitMix64(seed ^ SEED_XOR ^ (NAMES.index(name) + 1))
        n = chain = 0
        while n < count:
            inputs, tag = draw_start(rng, name)
            ln = 1 if rng.below(2) else 2 + rng.below(CHAIN_LEN[name] - 1)   # half single samples
            i7 = rng.below(2)
            for seq in range(ln):
                if n == count:
                    break
                try:
                    row, state = make_row(name, inputs, tag if seq == 0 else "chain", f"{name}.{chain}", seq,
                                          (i7 + seq) & 1)
                except k9.Ambiguous:
                    break
                rows.append(row)
                n += 1
                if state is None:
                    break
                inputs = next_inputs(rng, name, inputs, state)
            chain += 1
    return rows


def render(rows):
    body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows)
    return '{"schema":"' + SCHEMA + '","rows":[\n' + body + "]}\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--count", type=int, required=True)
    p.add_argument("--check", type=Path)
    a = p.parse_args(argv)
    if not (0 <= a.seed <= M64) or not (0 <= a.count <= MAX_COUNT):
        p.error("seed must be in [0, 2^64), count in [0, %d]" % MAX_COUNT)
    text = render(gen(a.seed, a.count))
    if a.check:
        if a.check.read_text(encoding="utf-8") != text:
            print(f"{a.check}: differs from the generator output", file=sys.stderr)
            return 1
        return 0
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
