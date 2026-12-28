"""Primary model of the A8 kernels under contract v0.11 MODE1 (lab.a8v11.v1).

The kernel set is that of lab.a8kernels.v1 (14 kernels), lab.a8v9.v1 (4)
and lab.a8v10.v1 (4), plus the 5 older kernels of the studio kit (gain_q31,
gain_f32, attenuverter, mixer2, muladd; used for the studio predictions
only). The C text, ABI and domains are as in A8-KERNELS-SCHEMA.md,
A8V9-SCHEMA.md and A8V10-SCHEMA.md; each C operator is one contract op.

What v0.11 adds (DOMAIN_V11 sections 2-3), as a register/memory rule:
- a C scalar (a local, a function argument, a loop-carried value) lives in a
  40-bit register: every intermediate keeps its 40 bits under RND32 = 0;
- every access to a pointer slot (`*p`, `p[i]`, a circ builtin) is a 32-bit
  DM access: a load gives (word, x = 0), a store writes r (truncation);
- float ops follow MODE1.RND32 through v11_exact (RN to 24 or 32 bits,
  operand flush under RND32 = 1); FLOAT is exact in 40 bits; FIX/TRUNC read
  the 40-bit value;
- MODE1 with BR8, BR0, ALUSAT or TRUNC set stops the first instruction:
  unsupported_state at the entry 0x9000. Other MODE1 bits are carried.
Integer kernels (iclamp, phase64, gain_q31, the a8v10 shifter kernels) do
not depend on MODE1; their float outputs (a8v10 float_q31) are FLOAT BY -31
stored to DM, i.e. the binary32 truncation, as before.

Register values are (r, x) pairs; DM words are ints. Status flags are not
part of the schema and are ignored.
"""
import a8_exact as a8
import a8v9_exact as a9
import a8v10_exact as a10
import v3_exact as v3
import v11_exact as v11
import v9_exact as v9

Rejected = v3.Rejected
Excluded = a8.Excluded
Ambiguous = v11.Ambiguous
STATE, NUMBER = v3.UNSUPPORTED_STATE, v3.UNSUPPORTED
M32, SIGN = 0xFFFFFFFF, 0x80000000
ENTRY = 0x9000


def L(w):
    """A DM load: the 32-bit word, x = 0 (UM p. 5-40)."""
    if not 0 <= w <= M32:
        raise ValueError("DM word out of range")
    return (w, 0)


def S(reg):
    """A DM store: bits 39:8, the extension dropped (truncation)."""
    return reg[0]


class F:
    """The float ops of one MODE1 value on (r, x) registers."""

    def __init__(self, mode1):
        v11.check_mode1(mode1)
        self.rnd = v11.rnd32_of(mode1)

    def mul(self, a, b):
        return v11.mul_f32(a, b, self.rnd, 0)[0]

    def add(self, a, b):
        return v11.add_f32(a, b, self.rnd, 0)[0]

    def sub(self, a, b):
        return v11.sub_f32(a, b, self.rnd, 0)[0]

    def gt(self, a, b):
        """C `a > b`: one COMP (DOMAIN_V3: AZ / AN of the exact operand values)."""
        _, st = v11.comp_f32(a, b, self.rnd, 0)
        return not st & (v11.B["az"] | v11.B["an"])

    def lt(self, a, b):
        _, st = v11.comp_f32(a, b, self.rnd, 0)
        return bool(st & v11.B["an"])

    def fabs(self, a):
        return v11.abs_f32(a, self.rnd, 0)[0]

    def neg(self, a):
        return v11.neg_f32(a, self.rnd, 0)[0]

    def fmin(self, a, b):
        return v11.min_f32(a, b, self.rnd, 0)[0]

    def fmax(self, a, b):
        return v11.max_f32(a, b, self.rnd, 0)[0]

    def fix(self, a):
        return v11.fix_f32(a, self.rnd, 0)[0]

    def fix_by(self, a, s):
        return v11.fix_by_f32(a, (s & M32, 0), self.rnd, 0)[0]

    def trunc(self, a):
        return v11.trunc_f32(a, self.rnd, 0)[0]

    def trunc_by(self, a, s):
        return v11.trunc_by_f32(a, (s & M32, 0), self.rnd, 0)[0]

    def float_(self, a):
        return v11.float_i32(a, self.rnd, 0)[0]

    def float_by(self, a, s):
        return v11.float_by_i32(a, (s & M32, 0), self.rnd, 0)[0]


ONE_F, HALF_F, F075, F025 = a8.ONE_F, a8.HALF_F, a8.F075, a8.F025
NEG31, POS31 = a8.NEG31, a8.POS31
QCLAMP = a8.QCLAMP
s32 = a8.s32


# ---------------------------------------------------------------- the 14 a8 kernels
# fn(f, inputs) -> (outputs: column -> word, arms: callables of the unselected arms)

def k_clip_knee(f, i):
    x, t, sh, sl, g = (L(i[k]) for k in ("in", "thr", "hi", "lo", "makeup"))
    d = f.sub(x, t)

    def then_():
        return f.mul(f.add(t, f.mul(d, sh)), g)

    def else_():
        return f.add(f.mul(f.add(t, f.mul(d, sl)), g), f.mul(x, sl))

    if f.gt(x, t):
        return {"out": S(then_())}, [else_]
    return {"out": S(else_())}, [then_]


def k_comp_knee(f, i):
    x, t, s, g = (L(i[k]) for k in ("in", "thr", "slope", "makeup"))

    def then_():
        return f.add(t, f.mul(f.sub(x, t), s))

    if f.gt(x, t):
        y, arms = then_(), []
    else:
        y, arms = x, [then_]
    return {"out": S(f.mul(y, g))}, arms


def k_biquad(f, i):
    x, xa, xb, ya, yb = (L(i[k]) for k in ("in", "x1", "x2", "y1", "y2"))
    b0, b1, b2, a1, a2 = (L(i[k]) for k in ("b0", "b1", "b2", "a1", "a2"))
    y = f.sub(f.add(f.add(f.mul(b0, x), f.mul(b1, xa)), f.sub(f.mul(b2, xb), f.mul(a1, ya))), f.mul(a2, yb))
    return {"x1'": S(x), "x2'": S(xa), "y1'": S(y), "y2'": S(ya), "out": S(y)}, []


def k_ms_width(f, i):
    a, b, gg = L(i["l"]), L(i["r"]), L(i["g"])
    m = f.add(a, b)
    s = f.sub(a, b)
    ws = f.mul(L(i["w"]), gg)
    mg = f.mul(m, gg)
    sg = f.mul(s, ws)
    return {"ol": S(f.add(mg, sg)), "or": S(f.sub(mg, sg))}, []


def k_pow_n(f, i):
    y = L(i["in"])
    k = s32(i["n"])
    if 1 <= k <= 65535:
        for _ in range(k):
            z = f.mul(y, L(i["g"]))                # `* *g`: a DM load per pass
            if z == y:                             # a fixed point: every later pass gives z again
                break
            y = z
    return {"out": S(y)}, []


def k_smooth8(f, i):
    x, c, y = L(i["in"]), L(i["k"]), L(i["state"])
    for _ in range(8):
        y = f.add(y, f.mul(c, f.sub(x, y)))
    return {"state'": S(y), "out": S(y)}, []


def k_decay_nest(f, i):
    y, ca, cb = L(i["in"]), L(i["a"]), L(i["b"])
    for _ in range(4):
        for _ in range(3):
            y = f.mul(y, ca)
        y = f.add(y, cb)
    return {"out": S(y)}, []


def k_shaper2(f, i):
    kk = L(i["k"])

    def shape(x, k):                              # noinline helper: arguments in registers
        return f.add(f.mul(x, k), f.mul(x, f.mul(k, k)))
    return {"oa": S(shape(L(i["a"]), kk)), "ob": S(shape(L(i["b"]), kk))}, []


def k_q31_pan(f, i):
    v = f.float_by(L(i["in"]), NEG31)             # __sharc_float_q31: exact in 40 bits
    p = L(i["pan"])
    q = f.sub(L(ONE_F), p)
    outl = f.fix_by(f.mul(v, q), POS31)           # __sharc_fix_q31
    outr = f.fix_by(f.mul(v, p), POS31)
    s = i["sh"]
    a = f.float_by(L(i["aux"]), s)
    outa = f.fix_by(f.mul(a, p), (0 - s) & M32)
    return {"outl": S(outl), "outr": S(outr), "outa": S(outa)}, []


def k_iclamp(f, i):
    return a8.k_iclamp(i)                          # integer only


def k_phase64(f, i):
    return a8.k_phase64(i)                         # integer only


def k_rect_limit(f, i):
    x = L(i["in"])
    a = f.fabs(x)
    lv = f.fmin(a, L(i["ceil"]))                  # noinline limit(): registers
    if f.lt(x, (0, 0)):
        out, arms = f.neg(lv), []
    else:
        out, arms = lv, [lambda: f.neg(lv)]
    env = f.fmax(a, f.mul(L(i["env"]), L(i["decay"])))
    return {"env'": S(env), "out": S(out), "rect": S(a)}, arms


def k_quant(f, i):
    x = f.mul(L(i["in"]), L(i["steps"]))          # a 40-bit register under RND32 = 0
    n = S(f.trunc(x))
    rcode = S(f.fix(x))
    tcode = S(f.trunc_by(L(i["in"]), i["sh"]))
    sn = s32(n)
    c = max(-QCLAMP, min(QCLAMP, sn))
    r = f.mul(f.float_(L(c & M32)), L(i["step"]))
    h = L(i["step"])

    def soft():
        mm = f.fabs(r)
        return f.add(f.mul(f.add(f.mul(f.sub(mm, h), L(HALF_F)), h), L(F075)), f.mul(r, L(F025)))

    if c > s32(i["knee"]):
        y, arms = soft(), []
    else:
        y, arms = r, [soft]
    return {"code": n, "rcode": rcode, "tcode": tcode, "recon": S(y)}, arms


# the 5 older studio-kit kernels (C text in experimental/llvm-sharc/kernels/<k>.c)

def k_gain_q31(f, i):
    return {"out": v3.mul_ssfr(i["in"], i["vol"], 0)[0]}, []


def k_gain_f32(f, i):
    return {"out": S(f.mul(L(i["in"]), L(i["gain"])))}, []


def k_attenuverter(f, i):
    return {"out": S(f.mul(L(i["in"]), L(i["att"])))}, []


def k_mixer2(f, i):
    return {"out": S(f.mul(f.add(L(i["a"]), L(i["b"])), L(i["level"])))}, []


def k_muladd(f, i):
    return {"out": S(f.add(f.mul(L(i["a"]), L(i["b"])), L(i["c"])))}, []


A8 = {
    "clip_knee": ("clip_knee", k_clip_knee), "clip_knee_abs": ("clip_knee", k_clip_knee),
    "comp_knee": ("comp_knee", k_comp_knee), "biquad": ("biquad", k_biquad), "ms_width": ("ms_width", k_ms_width),
    "pow_n": ("pow_n", k_pow_n), "smooth8": ("smooth8", k_smooth8), "decay_nest": ("decay_nest", k_decay_nest),
    "shaper2": ("shaper2", k_shaper2), "q31_pan": ("q31_pan", k_q31_pan), "iclamp": ("iclamp", k_iclamp),
    "phase64": ("phase64", k_phase64), "rect_limit": ("rect_limit", k_rect_limit), "quant": ("quant", k_quant),
}
KIT = {"gain_q31": ("gain_q31", k_gain_q31), "gain_f32": ("gain_f32", k_gain_f32),
       "attenuverter": ("attenuverter", k_attenuverter), "mixer2": ("mixer2", k_mixer2),
       "muladd": ("muladd", k_muladd)}
if tuple(A8) != tuple(a8.KERNELS):
    raise AssertionError("kernel set differs from lab.a8kernels.v1")


def evaluate(name, inputs, mode1):
    """a8-style kernels -> (outcome, outputs or None, error or None).
    outcome: ok, ok_or_rejected, rejected. Raises Excluded / Ambiguous."""
    fn = (A8.get(name) or KIT[name])[1]
    try:
        f = F(mode1)
    except Rejected as e:
        return "rejected", None, e.error
    try:
        outs, arms = fn(f, dict(inputs))
    except Rejected as e:
        return "rejected", None, e.error
    for arm in arms:
        try:
            arm()
        except Rejected as e:
            return "ok_or_rejected", outs, e.error
    return "ok", outs, None


# ---------------------------------------------------------------- the 4 a8v9 kernels

class Circ(a9.Circ):
    """The a8v9 circ slot: DOMAIN_V9 section 3 checks; the words are DM."""


def _num(fn, *a):
    try:
        return fn(*a)
    except Rejected as e:
        raise Rejected(e.cls, NUMBER) from None


def v9_delayv(f, i):
    buf = Circ(0xC240, 16, i["buf"]["buf"], i["buf"]["ptr"])
    y = L(buf.read(s32(i["d"])))
    buf.write(i["x"])
    try:
        buf.advance(s32(i["step"]))
    except Rejected:
        try:
            f.mul(y, L(i["g"]))
        except Rejected:
            raise a9.Ambiguous("delayv: step and the product are both out of domain") from None
        raise
    out = _num(f.mul, y, L(i["g"]))
    return {"out": S(out)}, {"buf": {"ptr": buf.p, "buf": buf.w}}


def v9_fir8(f, i):
    hist = Circ(0xC230, 8, i["hist"]["buf"], i["hist"]["ptr"])
    hist.write(i["x"])
    hist.advance(1)
    acc = (0, 0)                                   # 0.0f in a register
    snap = list(i["snap"])
    for k in range(8):
        snap[k] = hist.read(0)                     # DM to DM
        hist.advance(1)
        acc = _num(f.add, acc, _num(f.mul, L(i["c"][k]), L(snap[k])))   # snap[k] reloaded (forced)
    return {"y": S(acc)}, {"hist": {"ptr": hist.p, "buf": hist.w}, "snap": snap}


def v9_comb(f, i):
    buf = Circ(0xC250, 12, i["buf"]["buf"], i["buf"]["ptr"])
    d = L(buf.read(0))
    m = L(buf.read(5))
    y = _num(f.add, L(i["x"]), _num(f.mul, L(i["g"]), d))
    buf.write(S(y))
    buf.advance(-1)
    tap = _num(f.mul, m, L(i["t"]))
    return {"out": S(y), "tap": S(tap)}, {"buf": {"ptr": buf.p, "buf": buf.w}}


def v9_blockgain(f, i):
    gg = L(i["g"])
    buf, mat, w = list(i["buf"]), list(i["mat"]), i["w"]
    buf[0] = i["x"]
    for k in range(16):
        buf[k] = S(_num(f.mul, L(buf[k]), gg))     # buf[k] = buf[k] * gg: a DM store
    acc = _num(f.mul, L(buf[0]), L(w[15]))
    for k in range(1, 16):
        acc = _num(f.add, acc, _num(f.mul, L(buf[k]), L(w[15 - k])))   # reloaded from DM
    y = S(acc)
    for r in range(4):
        mat[32 * r + 3] = S(_num(f.mul, L(mat[32 * r + 3]), gg))
    edge = _num(f.add, L(buf[15]), L(mat[99]))
    return {"y": y, "edge": S(edge)}, {"buf": buf, "mat": mat}


A8V9 = {"delayv": v9_delayv, "fir8": v9_fir8, "comb": v9_comb, "blockgain": v9_blockgain}


def _check_entry(mode1):
    try:
        v11.check_mode1(mode1)
    except Rejected as e:
        e.pc = ENTRY
        raise


def run_v9(name, inputs, mode1):
    """-> (out, state) or raise Rejected (.pc = ENTRY for MODE1) / a9.Ambiguous."""
    if tuple(inputs) != a9.KERNELS[name][0]:
        raise ValueError(f"{name}: slots {tuple(inputs)}")
    _check_entry(mode1)
    return A8V9[name](F(mode1), inputs)


# ---------------------------------------------------------------- the 4 a8v10 kernels

def float_q31_store(f, x):
    """__sharc_float_q31 then a DM store: FLOAT BY -31 (40 bits), truncated."""
    return S(f.float_by(L(x), NEG31))


def run_v10(name, inputs, mode1):
    """-> (out, state) or raise Rejected. Integer kernels; the float outputs
    (xorshift noisef, bitcrush qf) are recomputed through FLOAT BY -31 and a
    store and must equal a8v10's RZ32 value."""
    _check_entry(mode1)
    f = F(mode1)
    try:
        out, state = a10.run(name, inputs)
    except a10.Rejected as e:
        raise Rejected(e.why, e.error) from None
    out = dict(out)
    if name == "xorshift":
        out["noisef"] = float_q31_store(f, out["raw"])
    if name == "bitcrush":
        out["qf"] = float_q31_store(f, out["q"])
    return out, state


SHORT_FIRST, SHORT_LAST = v9.SHORT_FIRST, v9.SHORT_LAST
