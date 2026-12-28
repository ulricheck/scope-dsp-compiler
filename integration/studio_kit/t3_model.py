"""Studio T3 round 1 (D-036) observation model: one hypothesis per HV item, checked on every row.

Reads observed/t3-*.tsv (lab.studio.t3.v1) and recomputes every output word from the inputs with the
rules below, independently of lab::v11. Usage: t3_model.py TABLE.  Exit 1 on any row the model misses.
  shift (T3-S1) the register count is the whole 32-bit Ry, signed (not the 8-bit shf8 field).
        LSHIFT: |n| >= 32 gives 0. ASHIFT: n >= 32 gives 0, n <= -32 gives the sign fill.
        ROT: rotate left by n mod 32. OR forms: Rn OR result (also when the result is 0).
  bit   (T3-B1) BSET/BCLR/BTGL at a position p outside 0..31 (s32 Ry) leave Rx unchanged.
  fd    (T3-F1) bit6 = y[5:0], len6 = y[11:6], y[31:12] ignored. The field is clipped to bits 0..31:
        len6 > 32 acts as 32, bits at or above 32 are dropped, bit6 >= 32 gives an empty field. SE
        extends from bit len6-1 of the (clipped, 32-bit) field.
  fix   (T3-X1) FIX rounds to nearest even, TRUNC toward zero; a result >= 2^31 gives 0xFFFFFFFF.
        FLOAT and the add/multiply round to a 32-bit significand (RND32 = 0), and a DM store keeps
        the top 24 significand bits (truncation, HV-store40).
"""
import struct
import sys
from fractions import Fraction as Fr

M = 0xFFFFFFFF


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


def shift(x, y, z):
    n = s32(y)
    lsh = 0 if abs(n) >= 32 else ((x << n) & M if n >= 0 else x >> -n)
    if n >= 32:
        ash = 0
    elif n <= -32:
        ash = M if x & 0x80000000 else 0
    else:
        ash = (x << n) & M if n >= 0 else (s32(x) >> -n) & M
    r = n % 32
    rot = ((x << r) | (x >> (32 - r))) & M if r else x
    return [lsh, ash, rot, z | lsh, z | ash]


def bit(x, y):
    p = s32(y)
    if not 0 <= p <= 31:
        return [x, x, x]
    b = 1 << p
    return [x | b, x & ~b & M, x ^ b]


def fd(x, y, z):
    pos, ln = y & 63, (y >> 6) & 63
    ln = min(ln, 32)
    if ln == 0 or pos >= 32:
        dep = dse = ext = exse = 0
    else:
        field = x & ((1 << ln) - 1)
        dep = (field << pos) & M
        sfield = field - (1 << ln) if ln < 32 and field >> (ln - 1) & 1 else field
        dse = (sfield << pos) & M
        w = min(ln, 32 - pos)                       # bits of the extracted field that exist
        ext = (x >> pos) & ((1 << w) - 1)
        exse = ext - (1 << ln) & M if ln == w and ln < 32 and ext >> (ln - 1) & 1 else ext
    return [dep, dse, ext, exse, z | dep, z | dse]


def rnd(v, bits):
    """Round a Fraction to `bits` significand bits, nearest even."""
    if v == 0:
        return v
    s, a = (-1 if v < 0 else 1), abs(v)
    e = a.numerator.bit_length() - a.denominator.bit_length()
    while Fr(2) ** e > a:
        e -= 1
    while Fr(2) ** (e + 1) <= a:
        e += 1
    q = a / Fr(2) ** (e - bits + 1)
    n, f = divmod(q.numerator, q.denominator)
    rem = Fr(f, q.denominator)
    if rem > Fr(1, 2) or (rem == Fr(1, 2) and n & 1):
        n += 1
    return s * n * Fr(2) ** (e - bits + 1)


def store(v):
    """binary32 word of a 40-bit value stored to DM: keep the top 24 significand bits (truncate)."""
    if v == 0:
        return 0
    s, a = (0x80000000 if v < 0 else 0), abs(v)
    e = 0
    while Fr(2) ** e > a:
        e -= 1
    while Fr(2) ** (e + 1) <= a:
        e += 1
    mant = int(a / Fr(2) ** (e - 23))               # floor: truncation
    return s | ((e + 127) << 23) | (mant & 0x7FFFFF)


def f32(w):
    return Fr(struct.unpack("<f", struct.pack("<I", w))[0])


def to_int(v, mode):
    if mode == "fix":
        n = int(v // 1)
        rem = v - n
        if rem > Fr(1, 2) or (rem == Fr(1, 2) and n & 1):
            n += 1
    else:
        n = int(v)                                   # toward zero
    if n >= 2 ** 31:
        return M
    return n & M


def fix(a, b):
    f2 = rnd(Fr(s32(a)), 32)
    f3 = rnd(f2 + f32(b), 32)
    prod = rnd(f2 * f32(b), 32)
    neg0 = prod == 0 and (f2 < 0) != bool(b & 0x80000000)   # IEEE: the sign of a zero product is the xor
    return [to_int(f3, "fix"), to_int(f3, "trunc"), store(f3), 0x80000000 if neg0 else store(prod), to_int(f2, "fix"),
            store(f2)]


MODEL = {"t3_shift.dsp": shift, "t3_bit.dsp": bit, "t3_fd.dsp": fd, "t3_fix.dsp": fix}


def s8(v):
    v &= 0xFF
    return v - 256 if v & 0x80 else v


ALTERNATIVES = {  # readings the rows must rule out (each must miss at least one row)
    "count = 8-bit shf8 field": ("t3_shift.dsp", lambda x, y, z: shift(x, s8(y) & M, z)),
    "ROT by n mod 64": ("t3_shift.dsp", lambda x, y, z: shift(x, y, z)[:2] + [shift(x, (s32(y) % 64) & M, z)[2] if s32(y) % 64 < 32 else 0] + shift(x, y, z)[3:]),
    "bit position mod 32": ("t3_bit.dsp", lambda x, y: bit(x, y & 31)),
    "FDEP len6 mod 32": ("t3_fd.dsp", lambda x, y, z: fd(x, (y & ~0xFC0) | ((((y >> 6) & 63) % 32) << 6), z)),
    "FIX saturates to 0x7FFFFFFF": ("t3_fix.dsp", lambda a, b: [0x7FFFFFFF if w == M else w for w in fix(a, b)[:2]] + fix(a, b)[2:]),
}


def main():
    alt = {k: 0 for k in ALTERNATIVES}
    n = bad = 0
    for line in open(sys.argv[1]):
        if line.startswith("#"):
            continue
        mod, tag, hv, ins, got, judged = line.rstrip("\n").split("\t")
        ins = [int(v, 16) for v in ins.split(",")]
        got = [int(g.split("/")[0], 16) for g in got.split(";")]
        want = MODEL[mod](*ins)
        for k, (am, af) in ALTERNATIVES.items():
            alt[k] += am == mod and af(*ins) != got
        n += 1
        if want != got:
            bad += 1
            print("MISS %s %s (%s): model %s, card %s" % (mod, tag, hv, ["%08x" % w for w in want], ["%08x" % g for g in got]))
    print("t3 model: %d rows, %d reproduced" % (n, n - bad))
    for k, v in alt.items():
        print("  alternative %-30s misses %d rows%s" % (k, v, "" if v else "  <-- not ruled out"))
    return 1 if bad or not all(alt.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
