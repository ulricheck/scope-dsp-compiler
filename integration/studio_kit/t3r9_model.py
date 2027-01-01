"""SHARC Lab T3 round 9 model (async_in, module/ASYNC-PADS.md phase 1): the expected output words of the round 9
modules, written from their sources, independent of lab::v17, sharc-kc and the module writer.

- kasync (module/kernels/kmod/kasync.s, original): y = x + a (32-bit wrap), mo = m, go = g. Integer moves only:
  exact, no rounding model.
- asyncgain (experimental/llvm-sharc/async/asyncgain.c, --contract 17): oa = a * g + bias, ob = b * g - bias, every
  float op rounded as IEEE single (M24, RND32 = 1 inside the module; t3r8_model, calibrated in round 8).
- midiclk (experimental/llvm-sharc/async/midiclk.c): a MIDI-clock divider. One sample: w = midi, d = div; a new
  message is a changed bit 31 against `last`; a clock (status 0xF8) adds 1 to the count, and when the count reaches d
  (or at once when d <= 1) the count restarts at 0 and pulse is 1.0 for this sample; a start (0xFA) sets the count to
  0. ticks = the count after the sample. Integer code and a constant 1.0f: exact.

The round 9 checks (README_T3R9.md): C1 a host `set` of an async_in word reaches the module whole (no torn word);
C3 no host MIDI message is lost on the way to a same-DSP async_in pad. Helpers here build their value sequences and
prove, for every consecutive pair, that no 16-bit-half or byte mix of the two words gives an expected output word,
so a torn word can never pass as a whole one.
"""
import random

import t3r8_model as R

F32_ONE = 0x3F800000
CLOCK, START = 0x00F80000, 0x00FA0000
BIT31 = 0x80000000
Domain = R.Domain


def s32(w):
    w &= 0xFFFFFFFF
    return w - (1 << 32) if w >> 31 else w


def kasync(i):
    return {"y": (i["x"] + i["a"]) & 0xFFFFFFFF, "mo": i["m"] & 0xFFFFFFFF, "go": i["g"] & 0xFFFFFFFF}


def asyncgain(i):
    m = R.M24
    g = R.dec(i["g"])
    return {"oa": m.store(m.add(m.mul(R.dec(i["a"]), g), R.dec(i["bias"]))),
            "ob": m.store(m.sub(m.mul(R.dec(i["b"]), g), R.dec(i["bias"])))}


KERNELS = {"kasync": kasync, "asyncgain": asyncgain}


def expect(kernel, ins):
    return KERNELS[kernel](ins)


def midiclk_sample(st, midi, div):
    """One sample of midiclk. st = {"last", "count"}; returns (new state, pulse word, ticks word)."""
    w, d, c, p = s32(midi), s32(div), s32(st["count"]), 0
    if (w ^ s32(st["last"])) < 0:
        stt = w & 0x00FF0000
        if stt == CLOCK:
            c += 1
            if c >= d:
                c, p = 0, F32_ONE
        elif stt == START:
            c = 0
    c &= 0xFFFFFFFF
    return {"last": midi & 0xFFFFFFFF, "count": c}, p, c


def mixes(old, new):
    """Every word made of some bytes of `old` and the others of `new`, apart from old and new themselves: what a
    write that lands byte- or half-wise could show for one sample."""
    out = set()
    for mask in range(1, 15):
        w = 0
        for b in range(4):
            src = new if mask >> b & 1 else old
            w |= src & (0xFF << (8 * b))
        out.add(w)
    return out - {old, new}


def half_mixes(old, new):
    return {(new & 0xFFFF) | (old & 0xFFFF0000), (old & 0xFFFF) | (new & 0xFFFF0000)} - {old, new}


def word_seq(rng, n, ok=lambda w: True, at=None):
    """n distinct words, each differing from the one before in every byte (so both halves differ). `at` maps a step
    to a word it must hold (the edge words 0x80000000 and 0x7FFFFFFF, review N1); the random words around it must
    differ from it in every byte too."""
    at = at or {}

    def differ(u, v):
        return all(((u ^ v) >> (8 * b)) & 0xFF for b in range(4))
    out = []
    while len(out) < n:
        k = len(out)
        w = at[k] if k in at else rng.getrandbits(32)
        if k not in at and (w in out or w in at.values() or not ok(w) or k + 1 in at and not differ(w, at[k + 1])):
            continue
        if out and not differ(w, out[-1]):
            raise SystemExit("word_seq: fixed word %08x at step %d shares a byte with the word before" % (w, k))
        out.append(w)
    return out


def float_seq(rng, n, lo=0.25, hi=4.0):
    """n distinct normal single words in [lo, hi) (positive), each differing from the one before in both 16-bit halves
    and in the low 3 bytes."""
    import struct

    def ok(w):
        return lo <= struct.unpack(">f", struct.pack(">I", w))[0] < hi
    out = []
    while len(out) < n:
        w = struct.unpack(">I", struct.pack(">f", rng.uniform(lo, hi)))[0]
        if not ok(w) or w in out:
            continue
        if out and (((w ^ out[-1]) & 0xFFFF) == 0 or ((w ^ out[-1]) >> 16) == 0
                    or any(((w ^ out[-1]) >> (8 * b)) & 0xFF == 0 for b in range(3))):
            continue
        out.append(w)
    return out


def tear_safe(seq_in, outputs):
    """For every consecutive pair of input words and every byte mix of them (in-domain only for a float kernel:
    `outputs(word)` raises Domain outside it), the output words must differ from every expected output word of the
    channel. Returns the list of problems (empty = every torn word would show as a foreign word)."""
    probs = []
    want = [outputs(w) for w in seq_in]
    per_ch = [set(o[j] for o in want) for j in range(len(want[0]))]
    for k in range(1, len(seq_in)):
        for mx in mixes(seq_in[k - 1], seq_in[k]):
            try:
                got = outputs(mx)
            except Domain:
                if mx in half_mixes(seq_in[k - 1], seq_in[k]):
                    probs.append("step %d: half mix %08x outside the model's domain" % (k, mx))
                continue
            for j, v in enumerate(got):
                if v in per_ch[j]:
                    probs.append("step %d: mix %08x gives an expected word %08x on output %d" % (k, mx, v, j))
    return probs


def plan_seed(tag):
    return random.Random("t3r9:" + tag)
