"""Primary C-semantics model of the 14 A8 (LLVM sharc-kc) kernels (lab.a8kernels.v1).

Sources: experimental/llvm-sharc/kernels/<k>.c (the C text), abi/<k>.abi (slot
roles), HANDOFF.md (input domains), IR-SUBSET-V8.md sections 3/4 (builtin and
fptosi/sitofp mapping), and the numeric rules of include/lab/DOMAIN_V3.md ..
DOMAIN_V8.md. Nothing from sharc-kc (interpreter, native harness, expected
listings), the decoder or the machine is used.

Each C float operation is one contract op, evaluated exactly with the
Fraction-based ops of v3_exact (mul/add/sub/comp, binary32 RN ties-to-even,
N0 operands, zero-sum / -0 product / tiny / overflow rejections) and v8_exact
(ABS, NEG, MIN, MAX, FIX, TRUNC, FLOAT, CLIP). Status flags are not part of
this schema; the model ignores them.

C semantics as written: no reassociation, no contraction, each operator
rounds. A kernel function returns (outputs, arms): outputs maps output column
-> bits; arms is a list of callables, one per *unselected* arm of an
if/else or ?: whose operands are all available (the code C does not execute
on this input). An arm raising Rejected makes the row `ok_or_rejected`
(a listing that speculates it would reject). C undefined behaviour raises
Excluded: such inputs are not drawn.
"""
import math
from fractions import Fraction

import v3_exact as v3
import v8_exact as v8

Rejected = v3.Rejected
M32 = 0xFFFFFFFF
SIGN = 0x80000000
INT_MIN = -(1 << 31)
ONE_F = 0x3F800000          # 1.0f
HALF_F = 0x3F000000         # 0.5f
F075 = 0x3F400000           # 0.75f
F025 = 0x3E800000           # 0.25f
NEG31 = (-31) & M32
POS31 = 31
QCLAMP = 1 << 24            # quant: +-2^24

# Optional tie trace (generator statistics only): list of op names whose
# exact result was a binary32 halfway case.
TRACE = None


class Excluded(Exception):
    """The C program has undefined behaviour on this input (not drawn)."""


def s32(x):
    return x - (1 << 32) if x & SIGN else x


def _note(name, e):
    if TRACE is not None and e != 0 and v3.is_tie(e):
        TRACE.append(name)


def fmul(x, y):
    r = v3.mul_f32(x, y, 0)[0]
    if TRACE is not None:
        _note("mul", v3.value_n0(x) * v3.value_n0(y))
    return r


def fadd(x, y):
    r = v3.add_f32(x, y, 0)[0]
    if TRACE is not None:
        _note("add", v3.value_n0(x) + v3.value_n0(y))
    return r


def fsub(x, y):
    r = v3.sub_f32(x, y, 0)[0]
    if TRACE is not None:
        _note("sub", v3.value_n0(x) - v3.value_n0(y))
    return r


def fgt(x, y):
    """C `x > y` on floats: one comp_f32 (operands in N0)."""
    v3.comp_f32(x, y, 0)
    return v3.value_n0(x) > v3.value_n0(y)


def flt(x, y):
    v3.comp_f32(x, y, 0)
    return v3.value_n0(x) < v3.value_n0(y)


def fabs_(x):
    return v8.abs_f32(x, 0)[0]


def fneg(x):
    return v8.neg_f32(x, 0)[0]


def fmin(x, y):
    return v8.min_f32(x, y, 0)[0]


def fmax(x, y):
    return v8.max_f32(x, y, 0)[0]


def fix(f):
    if TRACE is not None:
        v = v3.value_n0(f)
        if v - math.floor(v) == Fraction(1, 2):
            TRACE.append("fix")
    return v8.fix_f32(f, 0)[0]


def fix_by(f, s):
    if TRACE is not None:
        sc = s32(s)
        if -128 <= sc <= 127:
            v = v3.value_n0(f) * Fraction(2) ** sc
            if v - math.floor(v) == Fraction(1, 2):
                TRACE.append("fix")
    return v8.fix_by_f32(f, s, 0)[0]


def trunc(f):
    return v8.trunc_f32(f, 0)[0]


def trunc_by(f, s):
    return v8.trunc_by_f32(f, s, 0)[0]


def float_(x):
    return v8.float_i32(x, 0)[0]


def float_by(x, s):
    return v8.float_by_i32(x, s, 0)[0]


def clip(x, y):
    return v8.clip_i32(x, y, 0)[0]


# ---------------------------------------------------------------- kernels

def k_clip_knee(i):
    x, t, sh, sl, g = i["in"], i["thr"], i["hi"], i["lo"], i["makeup"]
    d = fsub(x, t)                                     # unconditional (before the if)

    def then_():
        return fmul(fadd(t, fmul(d, sh)), g)

    def else_():
        return fadd(fmul(fadd(t, fmul(d, sl)), g), fmul(x, sl))

    if fgt(x, t):
        return {"out": then_()}, [else_]
    return {"out": else_()}, [then_]


def k_comp_knee(i):
    x, t, s, g = i["in"], i["thr"], i["slope"], i["makeup"]

    def then_():
        return fadd(t, fmul(fsub(x, t), s))

    if fgt(x, t):
        y, arms = then_(), []
    else:
        y, arms = x, [then_]
    return {"out": fmul(y, g)}, arms


def k_biquad(i):
    x, xa, xb, ya, yb = i["in"], i["x1"], i["x2"], i["y1"], i["y2"]
    y = fsub(fadd(fadd(fmul(i["b0"], x), fmul(i["b1"], xa)), fsub(fmul(i["b2"], xb), fmul(i["a1"], ya))),
             fmul(i["a2"], yb))
    return {"x1'": x, "x2'": xa, "y1'": y, "y2'": ya, "out": y}, []


def k_ms_width(i):
    a, b, gg = i["l"], i["r"], i["g"]
    m = fadd(a, b)
    s = fsub(a, b)
    ws = fmul(i["w"], gg)
    mg = fmul(m, gg)
    sg = fmul(s, ws)
    return {"ol": fadd(mg, sg), "or": fsub(mg, sg)}, []


def k_pow_n(i):
    y = i["in"]
    k = s32(i["n"])
    if 1 <= k <= 65535:
        for _ in range(k):
            y = fmul(y, i["g"])
    return {"out": y}, []


def k_smooth8(i):
    x, c, y = i["in"], i["k"], i["state"]
    for _ in range(8):
        y = fadd(y, fmul(c, fsub(x, y)))
    return {"state'": y, "out": y}, []


def k_decay_nest(i):
    y, ca, cb = i["in"], i["a"], i["b"]
    for _ in range(4):
        for _ in range(3):
            y = fmul(y, ca)
        y = fadd(y, cb)
    return {"out": y}, []


def _shape(x, k):
    return fadd(fmul(x, k), fmul(x, fmul(k, k)))


def k_shaper2(i):
    kk = i["k"]
    oa = _shape(i["a"], kk)
    ob = _shape(i["b"], kk)
    return {"oa": oa, "ob": ob}, []


def k_q31_pan(i):
    v = float_by(i["in"], NEG31)                       # __sharc_float_q31
    p = i["pan"]
    q = fsub(ONE_F, p)
    outl = fix_by(fmul(v, q), POS31)                   # __sharc_fix_q31
    outr = fix_by(fmul(v, p), POS31)
    s = i["sh"]
    a = float_by(i["aux"], s)
    outa = fix_by(fmul(a, p), (0 - s) & M32)
    return {"outl": outl, "outr": outr, "outa": outa}, []


def k_iclamp(i):
    x, lo, hi, m, lim = (s32(i[k]) for k in ("in", "lo", "hi", "mask", "lim"))
    c = lo if x < lo else x
    c = hi if c > hi else c
    q = ((c & m) | (x & ~m)) & M32
    d = s32((x - c) & M32)
    if d == INT_MIN:
        raise Excluded("abs(INT_MIN)")
    mag = abs(d) & M32
    par = (x ^ c ^ m) & M32
    cl = clip(x & M32, lim & M32)
    sel = (m if x > lim else d) & M32
    return {"q": q, "over": d & M32, "mag": mag, "par": par, "cl": cl, "sel": sel}, []


def k_phase64(i):
    p = (i["ph_hi"] << 32) | i["ph_lo"]
    inc = (i["inc_hi"] << 32) | i["inc_lo"]
    det = (i["det_hi"] << 32) | i["det_lo"]
    p = (p + inc) % (1 << 64)
    p2 = (p - det) % (1 << 64)
    return {"ph_lo'": p & M32, "ph_hi'": p >> 32, "out": p >> 32, "out2": p2 >> 32}, []


def k_rect_limit(i):
    x = i["in"]
    a = fabs_(x)
    lv = fmin(a, i["ceil"])                            # noinline limit()
    if flt(x, 0):
        out, arms = fneg(lv), []
    else:
        out, arms = lv, [lambda: fneg(lv)]
    env = fmax(a, fmul(i["env"], i["decay"]))
    return {"env'": env, "out": out, "rect": a}, arms


def k_quant(i):
    x = fmul(i["in"], i["steps"])
    n = trunc(x)                                       # fptosi -> TRUNC (IR-SUBSET-V8 section 3)
    rcode = fix(x)                                     # __sharc_fix
    tcode = trunc_by(i["in"], i["sh"])                 # __sharc_trunc_by
    sn = s32(n)
    c = max(-QCLAMP, min(QCLAMP, sn))
    r = fmul(float_(c & M32), i["step"])               # (float)c, exact for |c| <= 2^24
    h = i["step"]

    def soft():
        mm = fabs_(r)
        return fadd(fmul(fadd(fmul(fsub(mm, h), HALF_F), h), F075), fmul(r, F025))

    if c > s32(i["knee"]):
        y, arms = soft(), []
    else:
        y, arms = r, [soft]
    return {"code": n, "rcode": rcode, "tcode": tcode, "recon": y}, arms


# kernel -> (ABI manifest stem, function)
KERNELS = {
    "clip_knee": ("clip_knee", k_clip_knee),
    "clip_knee_abs": ("clip_knee", k_clip_knee),       # same C/IR, --abs-branches listing
    "comp_knee": ("comp_knee", k_comp_knee),
    "biquad": ("biquad", k_biquad),
    "ms_width": ("ms_width", k_ms_width),
    "pow_n": ("pow_n", k_pow_n),
    "smooth8": ("smooth8", k_smooth8),
    "decay_nest": ("decay_nest", k_decay_nest),
    "shaper2": ("shaper2", k_shaper2),
    "q31_pan": ("q31_pan", k_q31_pan),
    "iclamp": ("iclamp", k_iclamp),
    "phase64": ("phase64", k_phase64),
    "rect_limit": ("rect_limit", k_rect_limit),
    "quant": ("quant", k_quant),
}


def evaluate(name, inputs):
    """-> (outcome, outputs or None, error or None), outcome one of "ok",
    "ok_or_rejected" (error = the class a speculated arm raises), "rejected".
    Raises Excluded for C undefined behaviour."""
    fn = KERNELS[name][1]
    try:
        outs, arms = fn(dict(inputs))
    except Rejected as e:
        return "rejected", None, e.error
    for arm in arms:
        try:
            arm()
        except Rejected as e:
            return "ok_or_rejected", outs, e.error
    return "ok", outs, None
