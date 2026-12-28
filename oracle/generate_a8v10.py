#!/usr/bin/env python3
"""Rows lab.a8v10.v1 for the four A8 contract v0.10 kernels (xorshift, bitcrush, field12, flagrot).

Usage:
  python3 -I -B oracle/generate_a8v10.py --seed 21065 --count 160            > rows.json
  python3 -I -B oracle/generate_a8v10.py --seed 21065 --count 160 --check oracle/a8v10/rows.json

--count is the number of drawn rows per kernel (after the fixed rows).
Schema, fixed rows and the drawing: oracle/A8V10-SCHEMA.md.
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import a8v10_exact as k10  # noqa: E402
from generate import M64, MAX_COUNT, SplitMix64  # noqa: E402  (G1 PRNG, unchanged)

SCHEMA = "lab.a8v10.v1"
SEED_XOR = 0x4138_3130_0000_0000                  # "A810"
NAMES = tuple(k10.KERNELS)
M32, TWO32 = 0xFFFFFFFF, 1 << 32
INT_MIN, INT_MAX = 0x80000000, 0x7FFFFFFF
DEFAULT_COUNT = 160

# 24 word edges used for x / in / word (sign bit, all ones, alternating, float truncation, field borders)
X_EDGES = (0x80000000, 0xFFFFFFFF, 0x7FFFFFFF, 0x00000000, 0x00000001, 0x80000001, 0x55555555, 0xAAAAAAAA,
           0x12345678, 0xFEDCBA98, 0x00FFFFFF, 0x01000001, 0xFF000000, 0x0000FFFF, 0xFFFF0000, 0x00000100,
           0x00800000, 0xC0000000, 0x40000000, 0x3FFFFFFF, 0x0F0F0F0F, 0xF0F0F0F0, 0x00000008, 0x00020000)
# bitcrush counts outside 0..31 (HANDOFF.md v0.10 table), as 32-bit words
S_OOD = tuple(v & M32 for v in (32, 33, 63, 64, 100, 127, 128, 255, 256, 0x1000, -1, -2, -16, -31, -32, -33,
                                 -127, -128, -129, INT_MIN, INT_MAX, 0x80000005, 0xFFFFFF00, 0x120))
# field12: sign and length borders of every field (ua bits 4..15, sb 12..23, s16 4..19, s8 0..7)
W_EDGES = (0x00000000, 0xFFFFFFFF, 0x80000000, 0x7FFFFFFF, 0x00000001, 0x55555555, 0xAAAAAAAA,
           0x0000FFF0, 0x00000010, 0x0000000F, 0x0000FFFF, 0x00010000,
           0x00800000, 0x007FF000, 0x00FFF000, 0x00001000, 0xFF000FFF,
           0x00080000, 0x0007FFF0, 0x000FFFF0, 0xFFF0000F,
           0x00000080, 0x0000007F, 0x000000FF, 0xFFFFFF00, 0x00000800, 0x00000FFF, 0x00008000)
P_EDGES = (0x00000000, 0xFFFFFFFF, 0x00000FFF, 0x00001000, 0x00000800, 0x000007FF, 0x80000000, 0x0000FFFF,
           0x00010000, 0x00000001, 0xAAAAAAAA, 0x55555555)
XS_EDGES = (0x00000000, 0x00000001, 0x80000000, 0xFFFFFFFF, 0x7FFFFFFF, 0x55555555, 0xAAAAAAAA, 0x00002000,
            0x00020000, 0x00000020, 0x12345678)
# xorshift states chosen so that the *new* state is this word (sign, all ones, the 24-bit float limit, ...)
XS_TARGETS = (0x80000000, 0x7FFFFFFF, 0xFFFFFFFF, 0x00000001, 0x00FFFFFF, 0x01000001, 0x000000FF,
              0xFFFFFF80, 0x00000080, 0x80000001, 0xFFFFFFFE)


def h8(v):
    return f"{v & M32:08x}"


def make_row(name, inputs, tag, chain, seq, i7):
    slots, outs, states, _, _ = k10.KERNELS[name]
    row = {"kernel": name, "tag": tag, "chain": chain, "seq": seq, "i7": i7,
           "inputs": {s: h8(inputs[s]) for s in slots}}
    try:
        out, state = k10.run(name, {s: int(row["inputs"][s], 16) for s in slots})   # the words as written
    except k10.Rejected as e:
        row.update(outcome="rejected", error=e.error, reject_pc="any", out=None, state=None)
        return row, None
    row.update(outcome="ok", error=None, reject_pc=None, out={s: h8(out[s]) for s in outs},
               state={s: h8(state[s]) for s in states})
    return row, state


def xs_preimage(y):
    """The state x0 with xorshift(x0) = y (the map is a bijection; inverted step by step)."""
    a = y
    for _ in range(7):                           # undo x ^= x << 5
        a = y ^ ((a << 5) & M32)
    b = a ^ (a >> 17)                            # undo x ^= x >> 17 (17 >= 16: one step)
    c = b
    for _ in range(3):                           # undo x ^= x << 13
        c = b ^ ((c << 13) & M32)
    return c


# ------------------------------------------------------------------ fixed rows (kernel, inputs, tag, chain length)

def fixed_inputs():
    rows = []
    # xorshift: edge states, preimages of edge outputs, a long chain from 1 and the fixed point 0
    for x in XS_EDGES:
        rows.append(("xorshift", {"state": x}, f"edge:state_{x:08x}", 1))
    for y in XS_TARGETS:
        x0 = xs_preimage(y)
        if k10.xorshift({"state": x0})[1]["state"] != y:
            raise AssertionError("xs_preimage")
        rows.append(("xorshift", {"state": x0}, f"edge:to_{y:08x}", 1))
    rows.append(("xorshift", {"state": 1}, "edge:chain_from_1", 40))
    rows.append(("xorshift", {"state": 0}, "edge:chain_fixed_point_0", 3))
    rows.append(("xorshift", {"state": INT_MIN}, "edge:chain_from_sign", 12))
    # bitcrush: every s in 0..31 with 8 x (sign bit, all ones, INT_MAX, 5 rotating edges); every OOD s
    for s in range(32):
        for j in range(8):
            x = X_EDGES[j] if j < 3 else X_EDGES[3 + (s * 5 + j) % 21]
            rows.append(("bitcrush", {"in": x, "drop": s}, f"edge:s{s}_x{x:08x}", 1))
    for n, s in enumerate(S_OOD):
        rows.append(("bitcrush", {"in": X_EDGES[n], "drop": s}, f"edge:s_ood_{s:08x}", 1))
    rows.append(("bitcrush", {"in": 0, "drop": 32}, "edge:s_ood_32_x0", 1))
    rows.append(("bitcrush", {"in": 0, "drop": M32}, "edge:s_ood_-1_x0", 1))
    rows.append(("bitcrush", {"in": M32, "drop": 31}, "edge:s31_all_ones", 1))
    # field12: every word edge, with a / b / c from the param edges; all zero, all ones
    for n, w in enumerate(W_EDGES):
        a, b, c = P_EDGES[n % 12], P_EDGES[(n * 5 + 1) % 12], P_EDGES[(n * 7 + 2) % 12]
        rows.append(("field12", {"word": w, "a": a, "b": b, "c": c}, f"edge:w{w:08x}", 1))
    rows.append(("field12", {"word": 0, "a": 0, "b": 0, "c": 0}, "edge:all_zero", 1))
    rows.append(("field12", {"word": M32, "a": M32, "b": M32, "c": M32}, "edge:all_ones", 1))
    rows.append(("field12", {"word": 0x00FFF000, "a": 0xFFF, "b": 0x1FFF, "c": 0xFFFF}, "edge:field_max", 1))
    # flagrot: every class k mod 32 as k, k + 32, k - 32 (negative), 0x80000000 | k, 0x7FFFFFE0 | k
    for r in range(32):
        for v, (kk, what) in enumerate(((r, "k"), (r + 32, "k_plus32"), ((r - 32) & M32, "k_neg"),
                                        (INT_MIN | r, "k_sign"), (0x7FFFFFE0 | r, "k_huge"))):
            x = X_EDGES[(r + 7 * v) % 24]
            if x in (0, M32):
                x = 0x80000001 if v & 1 else 0x12345678
            rows.append(("flagrot", {"in": x, "k": kk}, f"edge:{what}_{kk:08x}", 1))
    for x in (0, M32, 0x00000008, 0x00020000, 0x80000000, 0xFFFDFFF7):
        rows.append(("flagrot", {"in": x, "k": 7}, f"edge:flags_{x:08x}", 1))
    return rows


FIXED = fixed_inputs()


# ------------------------------------------------------------------ drawn rows

def draw_word(rng, edges):
    return edges[rng.below(len(edges))] if rng.below(4) == 0 else rng.below(TWO32)


def draw_start(rng, name):
    """The inputs of one drawn row (or a chain's first sample) and its tag."""
    if name == "xorshift":
        c = rng.below(8)
        if c == 0:
            return {"state": rng.below(256)}, "small"
        if c == 1:
            return {"state": 1 << rng.below(32)}, "bit"
        if c == 2:
            return {"state": M32 ^ (1 << rng.below(32))}, "holes"
        return {"state": rng.below(TWO32)}, "rand"
    if name == "bitcrush":
        x = draw_word(rng, X_EDGES)
        c = rng.below(16)
        if c <= 12:
            return {"in": x, "drop": rng.below(32)}, "rand"
        if c == 13:
            return {"in": x, "drop": (0, 1, 30, 31)[rng.below(4)]}, "s_edge"
        if c == 14:
            return {"in": x, "drop": S_OOD[rng.below(len(S_OOD))]}, "s_ood"
        s = rng.below(TWO32)
        return {"in": x, "drop": s if s > 31 else s | 32}, "s_word"
    if name == "field12":
        return {"word": draw_word(rng, W_EDGES), "a": draw_word(rng, P_EDGES), "b": draw_word(rng, P_EDGES),
                "c": draw_word(rng, P_EDGES)}, "rand"
    x = draw_word(rng, X_EDGES)
    c = rng.below(4)
    if c == 0:
        return {"in": x, "k": rng.below(32)}, "k_small"
    if c == 1:
        return {"in": x, "k": rng.below(TWO32)}, "k_word"
    if c == 2:
        return {"in": x, "k": (-(1 + rng.below(64))) & M32}, "k_neg"
    return {"in": x, "k": 32 + rng.below(992)}, "k_big"


CHAIN_LEN = {"xorshift": 40, "bitcrush": 1, "field12": 1, "flagrot": 1}


def gen(seed, count):
    rows = []
    for idx, (name, inputs, tag, ln) in enumerate(FIXED):
        for seq in range(ln):
            row, state = make_row(name, inputs, tag if seq == 0 else "chain", f"{name}.e{idx}", seq, (idx + seq) & 1)
            rows.append(row)
            if state is None:
                break
            inputs = dict(inputs, **state)
    for name in NAMES:
        rng = SplitMix64(seed ^ SEED_XOR ^ (NAMES.index(name) + 1))
        n = chain = 0
        while n < count:
            inputs, tag = draw_start(rng, name)
            ln = 1
            if CHAIN_LEN[name] > 1 and rng.below(2):
                ln = 2 + rng.below(CHAIN_LEN[name] - 1)
            i7 = rng.below(2)
            for seq in range(ln):
                if n == count:
                    break
                row, state = make_row(name, inputs, tag if seq == 0 else "chain", f"{name}.{chain}", seq,
                                      (i7 + seq) & 1)
                rows.append(row)
                n += 1
                if state is None:
                    break
                inputs = dict(inputs, **state)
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
