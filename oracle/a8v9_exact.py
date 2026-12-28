"""Primary model for the four A8 contract v0.9 kernels (lab.a8v9.v1).

Sources only: experimental/llvm-sharc/kernels/{delayv,fir8,comb,blockgain}.c,
their abi/<k>.abi slot lists, the input domains in
experimental/llvm-sharc/HANDOFF.md and IR-SUBSET-V9.md (sections 1 and 3:
the __sharc_circ_* builtins, p in [B, B + L), |k| < L, |s| < L) and
include/lab/DOMAIN_V9.md section 3 (the UM 4-10 circular update). Floats go
through v3_exact.mul_f32 / add_f32 (DOMAIN_V3 v0.3.1), one rounding per C
operator in source order.

Each kernel is a function (inputs) -> (out, state) or raises Rejected with
error unsupported_state (a circular access outside the DOMAIN_V9 section 3
domain) or unsupported_number (a float op outside DOMAIN_V3). Ambiguous is
raised when two different error classes could come first depending on the
listing; such inputs are never drawn.
"""
import v3_exact as v3
import v9_exact as v9

Rejected = v3.Rejected
STATE, NUMBER = v3.UNSUPPORTED_STATE, v3.UNSUPPORTED


class Ambiguous(ValueError):
    """Two error classes, in an order the C source does not fix."""


def s32(x):
    return x - (1 << 32) if x & 0x80000000 else x


def fmul(a, b):
    return v3.mul_f32(a, b, 0)[0]


def fadd(a, b):
    return v3.add_f32(a, b, 0)[0]


class Circ:
    """A circ slot: base B, length L, words, and the saved index pointer p."""

    def __init__(self, base, length, words, p):
        if len(words) != length:
            raise ValueError("circ length")
        self.b, self.ln, self.w, self.p = base, length, list(words), p

    def _check(self, m):
        # DOMAIN_V9 section 3, Type 3 circular: B <= I < B + L, then |M| < L
        # (L <= 2^31 - 1 and B + L <= 2^32 hold for every manifest).
        if not self.b <= self.p < self.b + self.ln:
            raise Rejected("i_outside", STATE)
        if not abs(m) < self.ln:
            raise Rejected("m_range", STATE)

    def read(self, k):
        self._check(k)
        return self.w[v9.circular(self.p, k, self.b, self.ln) - self.b]

    def write(self, v):
        self._check(0)
        self.w[self.p - self.b] = v

    def advance(self, s):
        self._check(s)
        self.p = v9.circular(self.p, s, self.b, self.ln)


def _num(fn, *a):
    try:
        return fn(*a)
    except Rejected as e:
        raise Rejected(e.cls, NUMBER) from None


def delayv(i):
    buf = Circ(0xC240, 16, i["buf"]["buf"], i["buf"]["ptr"])
    y = buf.read(s32(i["d"]))
    buf.write(i["x"])
    try:
        buf.advance(s32(i["step"]))
    except Rejected:
        try:
            fmul(y, i["g"])
        except Rejected:
            raise Ambiguous("delayv: step and the product are both out of domain") from None
        raise
    out = _num(fmul, y, i["g"])
    return {"out": out}, {"buf": {"ptr": buf.p, "buf": buf.w}}


def fir8(i):
    hist = Circ(0xC230, 8, i["hist"]["buf"], i["hist"]["ptr"])
    hist.write(i["x"])
    hist.advance(1)
    acc = 0                                       # 0.0f
    snap = list(i["snap"])
    for k in range(8):
        snap[k] = hist.read(0)
        hist.advance(1)
        acc = _num(fadd, acc, _num(fmul, i["c"][k], snap[k]))
    return {"y": acc}, {"hist": {"ptr": hist.p, "buf": hist.w}, "snap": snap}


def comb(i):
    buf = Circ(0xC250, 12, i["buf"]["buf"], i["buf"]["ptr"])
    d = buf.read(0)
    m = buf.read(5)
    y = _num(fadd, i["x"], _num(fmul, i["g"], d))
    buf.write(y)
    buf.advance(-1)
    tap = _num(fmul, m, i["t"])
    return {"out": y, "tap": tap}, {"buf": {"ptr": buf.p, "buf": buf.w}}


def blockgain(i):
    gg = i["g"]
    buf, mat, w = list(i["buf"]), list(i["mat"]), i["w"]
    buf[0] = i["x"]
    for k in range(16):
        buf[k] = _num(fmul, buf[k], gg)
    acc = _num(fmul, buf[0], w[15])
    for k in range(1, 16):
        acc = _num(fadd, acc, _num(fmul, buf[k], w[15 - k]))
    y = acc
    for r in range(4):
        mat[32 * r + 3] = _num(fmul, mat[32 * r + 3], gg)
    edge = _num(fadd, buf[15], mat[99])
    return {"y": y, "edge": edge}, {"buf": buf, "mat": mat}


# name -> (input slots in ABI order, sync_out slots, state slots, kind per slot, function)
KERNELS = {
    "delayv": (("x", "d", "step", "g", "buf"), ("out",), ("buf",),
               {"x": "sync_in", "d": "param", "step": "param", "g": "param", "buf": "circ"}, delayv),
    "fir8": (("x", "c", "hist", "snap"), ("y",), ("hist", "snap"),
             {"x": "sync_in", "c": "param_array", "hist": "circ", "snap": "state_array"}, fir8),
    "comb": (("x", "g", "t", "buf"), ("out", "tap"), ("buf",),
             {"x": "sync_in", "g": "param", "t": "param", "buf": "circ"}, comb),
    "blockgain": (("x", "g", "w", "buf", "mat"), ("y", "edge"), ("buf", "mat"),
                  {"x": "sync_in", "g": "param", "w": "param_array", "buf": "state_array",
                   "mat": "state_array"}, blockgain),
}
CIRC = {"delayv": {"buf": (0xC240, 16)}, "fir8": {"hist": (0xC230, 8)}, "comb": {"buf": (0xC250, 12)},
        "blockgain": {}}


def run(name, inputs):
    """-> (out, state) or raise Rejected / Ambiguous."""
    slots = KERNELS[name][0]
    if tuple(inputs) != slots:
        raise ValueError(f"{name}: slots {tuple(inputs)}")
    return KERNELS[name][4](inputs)
