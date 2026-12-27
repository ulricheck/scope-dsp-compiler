"""Second, independent method for the A8 kernel rows (lab.a8kernels.v1, tests only).

Shares no code with a8_exact.py, v3_exact.py or v8_exact.py (and imports no
other oracle module). Differences from the primary:
- Every value is an integer. A binary32 operand is unpacked to (negative,
  significand, exponent) with value (-1)^neg * sig * 2^exp; sums align
  significands to the smaller exponent; rounding inspects the shifted-out
  bits (half and sticky); FIX/TRUNC shift the significand by exp + s; FLOAT
  keeps the 24 leading bits of |x|.
- Order tests use a monotone integer key of the bit pattern, not values.
- CLIP is a clamp to [-|y|, |y|]; abs(d) is computed on the 32-bit word.
- Kernels evaluate *every* arm of every if/else and ?: (each arm records its
  own failure), then select; the primary evaluates the selected arm and
  probes the others afterwards.
Rules: DOMAIN_V3 (v0.3.1) for mul/add/sub/compare, DOMAIN_V8 sections 2-4 for
ABS/NEG/MIN/MAX/FIX/TRUNC/FLOAT/CLIP, IR-SUBSET-V8 sections 3-4 for the
builtin and fptosi/sitofp mapping.
"""
M32 = 0xFFFFFFFF
TOP = 1 << 31


class Bad(Exception):
    """A contract-domain violation (unsupported_number)."""


class UB(Exception):
    """C undefined behaviour."""


def sw(w):
    return w - (1 << 32) if w >= TOP else w


# ---------------------------------------------------------------- binary32 on integers

def unpack(b):
    """N0 operand -> (neg, sig, exp); +0 -> (0, 0, 0). Anything else is Bad."""
    if b == 0:
        return 0, 0, 0
    neg, be, frac = b >> 31, (b >> 23) & 255, b & 0x7FFFFF
    if be in (0, 255):
        raise Bad("operand")
    return neg, frac | 0x800000, be - 150


def pack(neg, sig, exp):
    """Round sig * 2^exp (sig > 0) to binary32, ties to even. Bad if the exact
    value is below 2^-126 or the rounded value exceeds the largest finite."""
    nb = sig.bit_length()
    top = nb - 1 + exp                      # floor(log2(value))
    if top < -126:
        raise Bad("tiny")
    drop = nb - 24
    if drop > 0:
        kept = sig >> drop
        rest = sig - (kept << drop)
        halfway = 1 << (drop - 1)
        if rest > halfway or (rest == halfway and kept & 1):
            kept += 1
            if kept >> 24:
                kept >>= 1
                top += 1
    else:
        kept = sig << -drop
    if top > 127:
        raise Bad("overflow")
    return (neg << 31) | ((top + 127) << 23) | (kept & 0x7FFFFF)


def mul(a, b):
    na, sa, ea = unpack(a)
    nb, sb, eb = unpack(b)
    if sa == 0 or sb == 0:
        if (sa and na) or (sb and nb):
            raise Bad("minus zero product")
        return 0
    return pack(na ^ nb, sa * sb, ea + eb)


def _signed(u):
    n, s, e = u
    return (-s if n else s), e


def add(a, b, negate_b=False):
    va, ea = _signed(unpack(a))
    vb, eb = _signed(unpack(b))
    if negate_b:
        vb = -vb
    lo = min(ea, eb)
    total = (va << (ea - lo)) + (vb << (eb - lo))
    if total == 0:
        raise Bad("zero sum")
    return pack(1 if total < 0 else 0, abs(total), lo)


def sub(a, b):
    return add(a, b, True)


def key(b):
    unpack(b)                               # operands of a compare must be N0
    return -(b & 0x7FFFFFFF) if b >> 31 else b


def gt(a, b):
    return key(a) > key(b)


def lt(a, b):
    return key(a) < key(b)


def fabs(a):
    unpack(a)
    return a & 0x7FFFFFFF


def neg(a):
    unpack(a)
    if a == 0:
        raise Bad("-0 result")
    return a ^ TOP


def fmin(a, b):
    return a if key(a) <= key(b) else b


def fmax(a, b):
    return a if key(a) >= key(b) else b


def _scale(sword):
    s = sw(sword & M32)
    if s < -128 or s > 127:
        raise Bad("scale")
    return s


def to_int(f, sword, nearest):
    """FIX (nearest) / TRUNC (toward zero) of f * 2^s."""
    s = _scale(sword)
    n, sig, e = unpack(f)
    if sig == 0:
        return 0
    k = e + s
    top = sig.bit_length() - 1 + k
    if top < -126 or top > 30:              # |v| < 2^-126 or |v| >= 2^31
        raise Bad("fix range")
    if not nearest and n and top < 0:       # -1 < v < 0 (HV-truncneg)
        raise Bad("trunc negative fraction")
    if k >= 0:
        mag = sig << k
    else:
        mag = sig >> -k
        if nearest:
            rest = sig & ((1 << -k) - 1)
            half = 1 << (-k - 1)
            if rest > half or (rest == half and mag & 1):
                mag += 1
    return (-mag if n else mag) & M32


def to_float(xword, sword):
    """FLOAT of sx * 2^s, toward zero."""
    s = _scale(sword)
    x = sw(xword & M32)
    if x == 0:
        return 0
    mag = abs(x)
    nb = mag.bit_length()
    top = nb - 1 + s
    if top < -126 or top > 127:
        raise Bad("float range")
    kept = mag >> (nb - 24) if nb > 24 else mag << (24 - nb)
    return ((1 if x < 0 else 0) << 31) | ((top + 127) << 23) | (kept & 0x7FFFFF)


def clip(x, y):
    if x & M32 == TOP or y & M32 == TOP:
        raise Bad("clip INT_MIN")
    lim = abs(sw(y & M32))
    return min(max(sw(x & M32), -lim), lim) & M32


# ---------------------------------------------------------------- arms

class Arm:
    """Evaluates fn() at once; keeps the value or the failure."""

    def __init__(self, fn):
        try:
            self.value, self.bad = fn(), None
        except Bad as e:
            self.value, self.bad = None, e

    def get(self):
        if self.bad is not None:
            raise self.bad
        return self.value


def choose(cond, if_true, if_false, unselected):
    """C selection between two pre-evaluated arms; records the unselected one."""
    chosen, other = (if_true, if_false) if cond else (if_false, if_true)
    unselected.append(other)
    return chosen.get()


# ---------------------------------------------------------------- kernels
# Each: (inputs, unselected list) -> outputs dict.

def clip_knee(v, u):
    x, t = v["in"], v["thr"]
    d = sub(x, t)
    hi = Arm(lambda: mul(add(t, mul(d, v["hi"])), v["makeup"]))
    lo = Arm(lambda: add(mul(add(t, mul(d, v["lo"])), v["makeup"]), mul(x, v["lo"])))
    return {"out": choose(gt(x, t), hi, lo, u)}


def comp_knee(v, u):
    x, t = v["in"], v["thr"]
    knee = Arm(lambda: add(t, mul(sub(x, t), v["slope"])))
    keep = Arm(lambda: x)
    y = choose(gt(x, t), knee, keep, u)
    return {"out": mul(y, v["makeup"])}


def biquad(v, u):
    p0 = mul(v["b0"], v["in"])
    p1 = mul(v["b1"], v["x1"])
    p2 = mul(v["b2"], v["x2"])
    p3 = mul(v["a1"], v["y1"])
    p4 = mul(v["a2"], v["y2"])
    y = sub(add(add(p0, p1), sub(p2, p3)), p4)
    return {"out": y, "x1'": v["in"], "x2'": v["x1"], "y1'": y, "y2'": v["y1"]}


def ms_width(v, u):
    mid, side = add(v["l"], v["r"]), sub(v["l"], v["r"])
    ws = mul(v["w"], v["g"])
    mg, sg = mul(mid, v["g"]), mul(side, ws)
    return {"ol": add(mg, sg), "or": sub(mg, sg)}


def pow_n(v, u):
    y, cnt = v["in"], sw(v["n"])
    if 0 < cnt < 65536:
        while cnt:
            y = mul(y, v["g"])
            cnt -= 1
    return {"out": y}


def smooth8(v, u):
    y = v["state"]
    for _ in range(8):
        y = add(y, mul(v["k"], sub(v["in"], y)))
    return {"out": y, "state'": y}


def decay_nest(v, u):
    y = v["in"]
    for _ in range(12):
        y = mul(y, v["a"])
        if _ % 3 == 2:
            y = add(y, v["b"])
    return {"out": y}


def shaper2(v, u):
    k = v["k"]

    def shape(x):
        k2 = mul(k, k)
        return add(mul(x, k), mul(x, k2))
    return {"oa": shape(v["a"]), "ob": shape(v["b"])}


def q31_pan(v, u):
    p = v["pan"]
    x = to_float(v["in"], -31)
    q = sub(0x3F800000, p)
    left = to_int(mul(x, q), 31, True)
    right = to_int(mul(x, p), 31, True)
    s = v["sh"]
    a = to_float(v["aux"], s)
    aux = to_int(mul(a, p), (-s) & M32, True)
    return {"outl": left, "outr": right, "outa": aux}


def iclamp(v, u):
    x, m, lim = v["in"], v["mask"], v["lim"]
    c = x if sw(x) >= sw(v["lo"]) else v["lo"]
    c = v["hi"] if sw(c) > sw(v["hi"]) else c
    q = (c & m) | (x & (m ^ M32))
    d = (x - c) & M32
    if d == TOP:
        raise UB("abs(INT_MIN)")
    mag = d if d < TOP else (-sw(d)) & M32
    par = x ^ c ^ m
    cl = clip(x, lim)
    sel = m if sw(x) > sw(lim) else d
    return {"q": q, "over": d, "mag": mag, "par": par, "cl": cl, "sel": sel}


def phase64(v, u):
    lo = v["ph_lo"] + v["inc_lo"]
    carry = lo >> 32
    lo &= M32
    hi = (v["ph_hi"] + v["inc_hi"] + carry) & M32
    lo2 = lo - v["det_lo"]
    borrow = 1 if lo2 < 0 else 0
    hi2 = (hi - v["det_hi"] - borrow) & M32
    return {"ph_lo'": lo, "ph_hi'": hi, "out": hi, "out2": hi2}


def rect_limit(v, u):
    x = v["in"]
    a = fabs(x)
    lv = fmin(a, v["ceil"])
    negd = Arm(lambda: neg(lv))
    same = Arm(lambda: lv)
    out = choose(lt(x, 0), negd, same, u)
    env = fmax(a, mul(v["env"], v["decay"]))
    return {"out": out, "rect": a, "env'": env}


def quant(v, u):
    xin, step = v["in"], v["step"]
    x = mul(xin, v["steps"])
    n = to_int(x, 0, False)
    rcode = to_int(x, 0, True)
    tcode = to_int(xin, v["sh"], False)
    c = sw(n)
    c = -(1 << 24) if c < -(1 << 24) else c
    c = (1 << 24) if c > (1 << 24) else c
    r = mul(to_float(c & M32, 0), step)
    soft = Arm(lambda: add(mul(add(mul(sub(fabs(r), step), 0x3F000000), step), 0x3F400000), mul(r, 0x3E800000)))
    hard = Arm(lambda: r)
    y = choose(c > sw(v["knee"]), soft, hard, u)
    return {"code": n, "rcode": rcode, "tcode": tcode, "recon": y}


KERNELS = {
    "clip_knee": clip_knee, "clip_knee_abs": clip_knee, "comp_knee": comp_knee, "biquad": biquad,
    "ms_width": ms_width, "pow_n": pow_n, "smooth8": smooth8, "decay_nest": decay_nest, "shaper2": shaper2,
    "q31_pan": q31_pan, "iclamp": iclamp, "phase64": phase64, "rect_limit": rect_limit, "quant": quant,
}


def evaluate(name, inputs):
    """-> (outcome, outputs or None). Raises UB for C undefined behaviour."""
    u = []
    try:
        outs = KERNELS[name](dict(inputs), u)
    except Bad:
        return "rejected", None
    if any(a.bad is not None for a in u):
        return "ok_or_rejected", outs
    return "ok", outs
