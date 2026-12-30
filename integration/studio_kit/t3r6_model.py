"""Formulas of the stateful T3 round 6 modules (D-049), independent of the machine: build_kit.seq_rows
requires lab::v11 and lab::v10 to agree with them on every pad mix it runs.

formula(kernel, ins, state) -> (new state word, (output words...)); ins are the pad words in pad order.
"""


def s32(w):
    return w - (1 << 32) if w & 0x80000000 else w


def gate_hyst(ins, g):
    """experimental/llvm-sharc/kernels/gate_hyst.c: 1 if in >= on, 0 if in < off, else the state (state != 0)."""
    x, on, off = (s32(w) for w in ins)
    n = 1 if x >= on else 0 if x < off else (1 if g != 0 else 0)
    return n, (n,)


FORMULAS = {"gate_hyst": gate_hyst}
STATES = {"gate_hyst": (0, 1)}  # the state words the kernel can hold (it only ever stores 0 or 1)
# Kernels whose transition is idempotent (f(x, f(x, g)) = f(x, g)) and whose state is one word not indexed by I7:
# for them one 2-sample step per pad mix is exact (build_kit.seq_rows, review N2).
IDEMPOTENT = {"gate_hyst"}


def formula(kernel, ins, g):
    return FORMULAS[kernel](ins, g)


def ssfr_region(x, y):
    """DOMAIN_V2 step 3 for R = x * y (SSFR): 'a', 'b', 'c', 'bc' (tie with T in {0, -1}) or 'in' (in domain).
    M = 2 x y (the 1.63 value), T = floor(M / 2^32), F = M mod 2^32."""
    x, y = s32(x), s32(y)
    if x == y == -(1 << 31):
        return "a"
    m = 2 * x * y
    t, f = m >> 32, m & 0xFFFFFFFF
    c = t in (0, -1) and f != 0
    b = f == 1 << 31
    return "bc" if b and c else "b" if b else "c" if c else "in"


def ssfr_value(x, y):
    """DOMAIN_V2 step 4 for an in-domain product: R = T + (F > 2^31), as a 32-bit word."""
    m = 2 * s32(x) * s32(y)
    return ((m >> 32) + ((m & 0xFFFFFFFF) > 1 << 31)) & 0xFFFFFFFF


def check_ssfr_rows(rows):
    """rows: [(tag, x, y, label)] of one SSFR module in run order. The label's first word must be the region.
    STKY attribution (README_T3R6): no pad mix of a row before the first (c) row may lie in (a), (b) or (c),
    and the first (c) row may change only one pad, so MUS can only come from that row's own product."""
    first_c, old = None, (0, 0)
    for n, (tag, x, y, label) in enumerate(rows):
        reg = ssfr_region(x, y)
        if label.split()[0] != reg:
            raise SystemExit("ssfr %s: labelled %s, region %s" % (tag, label.split()[0], reg))
        mixes = {(a, b) for a in (old[0], x) for b in (old[1], y)}
        if first_c is None:
            if reg in ("c", "bc"):
                first_c = tag
                if (old[0] != x) and (old[1] != y):
                    raise SystemExit("ssfr %s: the first (c) row changes both pads" % tag)
                if any(ssfr_region(*m) != "in" for m in mixes - {(x, y)}):
                    raise SystemExit("ssfr %s: a pad mix of the first (c) row is outside the domain" % tag)
            elif any(ssfr_region(*m) != "in" for m in mixes):
                raise SystemExit("ssfr %s: a pad mix before the first (c) row is outside the domain" % tag)
        old = (x, y)
    return first_c
