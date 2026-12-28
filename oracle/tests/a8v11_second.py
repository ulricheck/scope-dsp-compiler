"""Second method for lab.a8v11.v1 and the studio predictions (tests only).

Independent of a8v11_exact.py and v11_exact.py:
- floats are the integer 40-bit ops of tests/v11_second.py (significand
  shifts, half/sticky rounding, monotone compare keys), never Fractions;
- the a8 kernels evaluate every arm of every if/else and ?: first (each arm
  keeps its value or its failure), then select (the primary evaluates the
  selected arm and probes the others afterwards);
- the a8v9 kernels run on a DM word map built from the .abi slots for I7 =
  0 and 1 (sync_in at addr + I7), with wrap(q) = B + ((q - B) mod L) and the
  circular domain decided before any value; DM reads give (word, x = 0),
  DM writes keep bits 39:8 only;
- integer parts come from tests/a8_second.py (iclamp, phase64),
  tests/a8v10_second.py (the shifter kernels, bit strings) and the 80-bit
  MR emulation (gain_q31); the float_q31 outputs are re-derived here as
  FLOAT BY -31 into 40 bits, then a store.
"""
import re

import a8_second as i8
import a8v10_second as b10
import v11_second as f
from common_v2 import ROOT, mr_emulate

ABI = ROOT / "experimental" / "llvm-sharc" / "abi"
M32 = 0xFFFFFFFF
REQUIRED = 0x0000A003


class StateFail(Exception):
    pass


def abi(name):
    out = []
    for line in (ABI / f"{name}.abi").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^slot (\d+) (\w+)\s+(\w+)\s+(f32|i32) (0x[0-9A-Fa-f]+)(?: (\d+))?(?: (0x[0-9A-Fa-f]+))?$",
                     line.strip())
        if m:
            _, nm, kind, _, addr, n, ptr = m.groups()
            out.append({"name": nm, "kind": kind, "addr": int(addr, 16), "n": int(n) if n else 1,
                        "ptr": int(ptr, 16) if ptr else None})
    return out


class Ops:
    """C float operators on 40-bit registers (r, x) for one RND32 value."""

    def __init__(self, rnd32):
        self.t = rnd32

    def mul(self, a, b):
        return f.fmul(a, b, self.t)

    def add(self, a, b):
        return f.fadd(a, b, self.t)

    def sub(self, a, b):
        return f.fadd(a, b, self.t, True)

    def gt(self, a, b):
        return f.key(*a, self.t) > f.key(*b, self.t)

    def lt(self, a, b):
        return f.key(*a, self.t) < f.key(*b, self.t)

    def fabs(self, a):
        return f.float_op("abs_f32", a, None, self.t, set())[0]

    def neg(self, a):
        return f.float_op("neg_f32", a, None, self.t, set())[0]

    def fmin(self, a, b):
        return f.float_op("min_f32", a, b, self.t, set())[0]

    def fmax(self, a, b):
        return f.float_op("max_f32", a, b, self.t, set())[0]

    def to_int(self, a, s, nearest):
        return f.to_int(a, f.scale_of(s & M32), self.t, nearest)

    def to_float(self, w, s):
        return f.to_float(w & M32, f.scale_of(s & M32))


def R(w):
    return (w, 0)


class Arm:
    def __init__(self, fn):
        try:
            self.value, self.bad = fn(), None
        except f.Bad as e:
            self.value, self.bad = None, e

    def get(self):
        if self.bad is not None:
            raise self.bad
        return self.value


def choose(cond, yes, no, unselected):
    pick, other = (yes, no) if cond else (no, yes)
    unselected.append(other)
    return pick.get()


# ---------------------------------------------------------------- a8 kernels: (ops, v words, unselected) -> words

def clip_knee(o, v, u):
    x, t, hi, lo, g = R(v["in"]), R(v["thr"]), R(v["hi"]), R(v["lo"]), R(v["makeup"])
    d = o.sub(x, t)
    up = Arm(lambda: o.mul(o.add(t, o.mul(d, hi)), g))
    down = Arm(lambda: o.add(o.mul(o.add(t, o.mul(d, lo)), g), o.mul(x, lo)))
    return {"out": choose(o.gt(x, t), up, down, u)[0]}


def comp_knee(o, v, u):
    x, t, s, g = R(v["in"]), R(v["thr"]), R(v["slope"]), R(v["makeup"])
    above = Arm(lambda: o.add(t, o.mul(o.sub(x, t), s)))
    y = choose(o.gt(x, t), above, Arm(lambda: x), u)
    return {"out": o.mul(y, g)[0]}


def biquad(o, v, u):
    x = R(v["in"])
    p1 = o.add(o.mul(R(v["b0"]), x), o.mul(R(v["b1"]), R(v["x1"])))
    p2 = o.sub(o.mul(R(v["b2"]), R(v["x2"])), o.mul(R(v["a1"]), R(v["y1"])))
    y = o.sub(o.add(p1, p2), o.mul(R(v["a2"]), R(v["y2"])))[0]
    return {"x1'": v["in"], "x2'": v["x1"], "y1'": y, "y2'": v["y1"], "out": y}


def ms_width(o, v, u):
    a, b, g = R(v["l"]), R(v["r"]), R(v["g"])
    mg = o.mul(o.add(a, b), g)
    sg = o.mul(o.sub(a, b), o.mul(R(v["w"]), g))
    return {"ol": o.add(mg, sg)[0], "or": o.sub(mg, sg)[0]}


def pow_n(o, v, u):
    y, n = R(v["in"]), v["n"]
    if 1 <= n <= 65535:                            # the word as unsigned: also excludes negative n
        for _ in range(n):
            y = o.mul(y, R(v["g"]))
    return {"out": y[0]}


def smooth8(o, v, u):
    y, x, c = R(v["state"]), R(v["in"]), R(v["k"])
    for _ in range(8):
        y = o.add(y, o.mul(c, o.sub(x, y)))
    return {"state'": y[0], "out": y[0]}


def decay_nest(o, v, u):
    y = R(v["in"])
    for _ in range(4):
        for _ in range(3):
            y = o.mul(y, R(v["a"]))
        y = o.add(y, R(v["b"]))
    return {"out": y[0]}


def shaper2(o, v, u):
    k = R(v["k"])
    kk = lambda: o.mul(k, k)                       # noqa: E731  (computed in each call)
    return {"oa": o.add(o.mul(R(v["a"]), k), o.mul(R(v["a"]), kk()))[0],
            "ob": o.add(o.mul(R(v["b"]), k), o.mul(R(v["b"]), kk()))[0]}


def q31_pan(o, v, u):
    x = o.to_float(v["in"], -31)
    p = R(v["pan"])
    left = o.to_int(o.mul(x, o.sub(R(0x3F800000), p)), 31, True)
    right = o.to_int(o.mul(x, p), 31, True)
    a = o.to_float(v["aux"], v["sh"])
    aux = o.to_int(o.mul(a, p), -v["sh"], True)
    return {"outl": left, "outr": right, "outa": aux}


def rect_limit(o, v, u):
    x = R(v["in"])
    a = o.fabs(x)
    lv = o.fmin(a, R(v["ceil"]))
    out = choose(o.lt(x, (0, 0)), Arm(lambda: o.neg(lv)), Arm(lambda: lv), u)
    env = o.fmax(a, o.mul(R(v["env"]), R(v["decay"])))
    return {"out": out[0], "rect": a[0], "env'": env[0]}


def quant(o, v, u):
    x = o.mul(R(v["in"]), R(v["steps"]))
    n = o.to_int(x, 0, False)
    rcode = o.to_int(x, 0, True)
    tcode = o.to_int(R(v["in"]), v["sh"], False)
    c = i8.sw(n)
    c = min(max(c, -(1 << 24)), 1 << 24)
    step = R(v["step"])
    r = o.mul(o.to_float(c & M32, 0), step)
    soft = Arm(lambda: o.add(o.mul(o.add(o.mul(o.sub(o.fabs(r), step), R(0x3F000000)), step), R(0x3F400000)),
                             o.mul(r, R(0x3E800000))))
    y = choose(c > i8.sw(v["knee"]), soft, Arm(lambda: r), u)
    return {"code": n, "rcode": rcode, "tcode": tcode, "recon": y[0]}


def gain_q31(o, v, u):
    res = mr_emulate(i8.sw(v["in"]), i8.sw(v["vol"]))
    if res[0] == "reject":
        raise f.Bad()
    return {"out": res[1]}


def gain_f32(o, v, u):
    return {"out": o.mul(R(v["in"]), R(v["gain"]))[0]}


def attenuverter(o, v, u):
    return {"out": o.mul(R(v["in"]), R(v["att"]))[0]}


def mixer2(o, v, u):
    return {"out": o.mul(o.add(R(v["a"]), R(v["b"])), R(v["level"]))[0]}


def muladd(o, v, u):
    return {"out": o.add(o.mul(R(v["a"]), R(v["b"])), R(v["c"]))[0]}


A8 = {"clip_knee": clip_knee, "clip_knee_abs": clip_knee, "comp_knee": comp_knee, "biquad": biquad,
      "ms_width": ms_width, "pow_n": pow_n, "smooth8": smooth8, "decay_nest": decay_nest, "shaper2": shaper2,
      "q31_pan": q31_pan, "iclamp": lambda o, v, u: i8.iclamp(v, u), "phase64": lambda o, v, u: i8.phase64(v, u),
      "rect_limit": rect_limit, "quant": quant, "gain_q31": gain_q31, "gain_f32": gain_f32,
      "attenuverter": attenuverter, "mixer2": mixer2, "muladd": muladd}


def a8_outcome(name, words, mode1):
    """-> (outcome, outputs or None, error or None)."""
    if mode1 & REQUIRED:
        return "rejected", None, "unsupported_state"
    u = []
    try:
        outs = A8[name](Ops(mode1 >> 16 & 1 == 1), dict(words), u)
    except f.Bad as e:
        return "rejected", None, e.error
    except i8.Bad:
        return "rejected", None, "unsupported_number"
    bad = [a.bad for a in u if a.bad is not None]
    if bad:
        return "ok_or_rejected", outs, bad[0].error
    return "ok", outs, None


# ---------------------------------------------------------------- a8v9 kernels on a DM map

class Mem:
    def __init__(self, name, inputs, i7):
        self.slots = {s["name"]: s for s in abi(name)}
        self.i7, self.dm = i7, {}
        for nm, val in inputs.items():
            s = self.slots[nm]
            if s["kind"] == "sync_in":
                self.dm[s["addr"] + i7] = int(val, 16)
            elif s["kind"] == "param":
                self.dm[s["addr"]] = int(val, 16)
            elif s["kind"] in ("param_array", "state_array"):
                for j, w in enumerate(val):
                    self.dm[s["addr"] + j] = int(w, 16)
            else:
                for j, w in enumerate(val["buf"]):
                    self.dm[s["addr"] + j] = int(w, 16)
                self.dm[s["ptr"]] = int(val["ptr"], 16)

    def ld(self, nm, j=0):
        s = self.slots[nm]
        return (self.dm[s["addr"] + (self.i7 if s["kind"] == "sync_in" else 0) + j], 0)

    def st(self, nm, reg, j=0):
        s = self.slots[nm]
        self.dm[s["addr"] + (self.i7 if s["kind"] == "sync_out" else 0) + j] = reg[0]

    def geom(self, nm):
        s = self.slots[nm]
        return s["addr"], s["n"], s["ptr"]

    def legal(self, nm, p, k):
        b, ln, _ = self.geom(nm)
        return b <= p < b + ln and abs(k) < ln

    def wrap(self, nm, q):
        b, ln, _ = self.geom(nm)
        return b + (q - b) % ln


def need(ok):
    if not ok:
        raise StateFail()


def delayv(o, m):
    p = m.dm[m.geom("buf")[2]]
    d, step = i8.sw(m.ld("d")[0]), i8.sw(m.ld("step")[0])
    need(m.legal("buf", p, d) and m.legal("buf", p, step))
    y = (m.dm[m.wrap("buf", p + d)], 0)
    m.dm[p] = m.ld("x")[0]
    m.dm[m.geom("buf")[2]] = m.wrap("buf", p + step)
    m.st("out", o.mul(y, m.ld("g")))


def fir8(o, m):
    ptr = m.geom("hist")[2]
    p = m.dm[ptr]
    need(m.legal("hist", p, 0))
    m.dm[p] = m.ld("x")[0]
    acc = (0, 0)
    for k in range(8):
        m.st("snap", (m.dm[m.wrap("hist", p + 1 + k)], 0), k)
        acc = o.add(acc, o.mul(m.ld("c", k), m.ld("snap", k)))
    m.dm[ptr] = m.wrap("hist", p + 9)
    m.st("y", acc)


def comb(o, m):
    ptr = m.geom("buf")[2]
    p = m.dm[ptr]
    need(m.legal("buf", p, 5))
    d, tapw = (m.dm[p], 0), (m.dm[m.wrap("buf", p + 5)], 0)
    y = o.add(m.ld("x"), o.mul(m.ld("g"), d))
    m.dm[p] = y[0]
    m.dm[ptr] = m.wrap("buf", p - 1)
    m.st("out", y)
    m.st("tap", o.mul(tapw, m.ld("t")))


def blockgain(o, m):
    g = m.ld("g")
    m.st("buf", m.ld("x"), 0)
    for k in range(16):
        m.st("buf", o.mul(m.ld("buf", k), g), k)
    acc = o.mul(m.ld("buf", 0), m.ld("w", 15))
    for k in range(1, 16):
        acc = o.add(acc, o.mul(m.ld("buf", k), m.ld("w", 15 - k)))
    m.st("y", acc)
    for r in range(4):
        m.st("mat", o.mul(m.ld("mat", 32 * r + 3), g), 32 * r + 3)
    m.st("edge", o.add(m.ld("buf", 15), m.ld("mat", 99)))


V9 = {"delayv": delayv, "fir8": fir8, "comb": comb, "blockgain": blockgain}


def _v9_one(name, inputs, mode1, i7):
    if mode1 & REQUIRED:
        return ("rejected", "unsupported_state", "00009000")
    m = Mem(name, inputs, i7)
    try:
        V9[name](Ops(mode1 >> 16 & 1 == 1), m)
    except StateFail:
        return ("rejected", "unsupported_state", "any")
    except f.Bad:
        return ("rejected", "unsupported_number", "any")
    out, state = {}, {}
    for nm, s in m.slots.items():
        if s["kind"] == "sync_out":
            out[nm] = "%08x" % m.dm[s["addr"] + i7]
        elif s["kind"] == "state_array":
            state[nm] = ["%08x" % m.dm[s["addr"] + j] for j in range(s["n"])]
        elif s["kind"] == "circ":
            state[nm] = {"ptr": "%08x" % m.dm[s["ptr"]], "buf": ["%08x" % m.dm[s["addr"] + j] for j in range(s["n"])]}
    return ("ok", out, state)


def v9_outcome(name, inputs, mode1):
    a, b = _v9_one(name, inputs, mode1, 0), _v9_one(name, inputs, mode1, 1)
    if a != b:
        raise AssertionError(f"{name}: I7 changes the result")
    return a


def v10_outcome(name, inputs, mode1):
    """a8v10 kernels: integer bit strings; the float_q31 output re-derived as
    FLOAT BY -31 (40 bits) then a 32-bit store."""
    if mode1 & REQUIRED:
        return ("rejected", "unsupported_state", "00009000")
    res = b10.outcome({"kernel": name, "inputs": inputs})
    if res[0] != "ok":
        return (res[0], res[1], "any")
    out = dict(res[1])
    src = {"xorshift": ("noisef", "raw"), "bitcrush": ("qf", "q")}.get(name)
    if src:
        mine = "%08x" % f.to_float(int(out[src[1]], 16), -31)[0]
        if mine != out[src[0]]:
            raise AssertionError(f"{name}: float_q31 {out[src[0]]} != FLOAT BY -31 truncated {mine}")
        out[src[0]] = mine
    return ("ok", out, res[2])
