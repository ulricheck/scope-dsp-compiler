"""Second method for lab.a8v10.v1 (tests only; independent of a8v10_exact.py).

- The slot layout is parsed from experimental/llvm-sharc/abi/<k>.abi, and a
  DM map is built from a row: sync_in at addr + I7, params and the state
  word at their addresses. Outputs are read back from sync_out addr + I7,
  for I7 = 0 and 1, which must agree.
- Every word is a 32-character string of '0'/'1', most significant bit
  first, made from the hex digits by a nibble table. Shifts and rotates are
  string slices, AND / OR / XOR are per-character tables, sign extension
  repeats the field's top character, negation is invert-and-ripple-carry.
  No word is ever converted to a Python int.
- The bitcrush domain is decided on the string: s is in 0..31 exactly when
  its top 27 characters are '0'.
- __sharc_float_q31 (RZ32(x * 2^-31)): the magnitude string, the first '1'
  at position i gives exponent -i, the next 23 characters (zero padded) are
  the fraction: dropping the rest is the truncation toward zero.
"""
import re

from common_v2 import ROOT

ABI = ROOT / "experimental" / "llvm-sharc" / "abi"
NIB = {c: "".join("1" if (n >> (3 - j)) & 1 else "0" for j in range(4)) for n, c in enumerate("0123456789abcdef")}
HEX = {v: k for k, v in NIB.items()}
Z = "0" * 32


class NumberFail(Exception):
    pass


def load_abi(name):
    slots = []
    for line in (ABI / f"{name}.abi").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^slot (\d+) (\w+)\s+(\w+)\s+(f32|i32) (0x[0-9A-Fa-f]+)$", line.strip())
        if m:
            _, nm, kind, ty, addr = m.groups()
            slots.append({"name": nm, "kind": kind, "type": ty, "addr": int(addr, 16)})
    return slots


def bits(h):
    if len(h) != 8:
        raise ValueError(h)
    return "".join(NIB[c] for c in h)


def hexs(b):
    if len(b) != 32:
        raise ValueError(b)
    return "".join(HEX[b[j:j + 4]] for j in range(0, 32, 4))


def shl(b, n):
    return b[n:] + "0" * n


def lshr(b, n):
    return "0" * n + b[:32 - n]


def ashr(b, n):
    return b[0] * n + b[:32 - n]


def rotl(b, n):
    return b[n:] + b[:n]


def bor(a, b):
    return "".join("1" if "1" in (x, y) else "0" for x, y in zip(a, b))


def band(a, b):
    return "".join("1" if x == y == "1" else "0" for x, y in zip(a, b))


def bxor(a, b):
    return "".join("0" if x == y else "1" for x, y in zip(a, b))


def bnot(a):
    return "".join("1" if x == "0" else "0" for x in a)


def neg(a):
    """Two's complement negation: invert, then add 1 with a ripple carry from the right."""
    out, carry = [], True
    for x in reversed(bnot(a)):
        if carry:
            out.append("0" if x == "1" else "1")
            carry = x == "1"
        else:
            out.append(x)
    return "".join(reversed(out))


def bit(k):
    """1u << k as a string (bit k counted from the right)."""
    return "0" * (31 - k) + "1" + "0" * k


def setbit(b, k, v):
    j = 31 - k
    return b[:j] + v + b[j + 1:]


def field(b, lo, ln):
    """Bits lo .. lo + ln - 1 as an ln-character string."""
    return b[32 - lo - ln:32 - lo]


def zext(f):
    return "0" * (32 - len(f)) + f


def sext(f):
    return f[0] * (32 - len(f)) + f


def small(b):
    """A count string known to be < 32 (top characters '0') as a slice length."""
    n = 0
    for x in b[27:]:
        n = 2 * n + (x == "1")
    return n


def float_q31(b):
    mag = neg(b) if b[0] == "1" else b          # INT32_MIN gives '1' + 31 '0' (2^31, unsigned)
    if "1" not in mag:
        return Z
    i = mag.index("1")                           # value 2^(31 - i) * 2^-31 = 2^-i
    frac = (mag[i + 1:] + "0" * 23)[:23]         # the rest dropped: toward zero
    e, ex = 127 - i, ""
    for _ in range(8):
        ex = ("1" if e % 2 else "0") + ex
        e //= 2
    return b[0] + ex + frac


# ------------------------------------------------------------------ kernels on the DM map

class Mem:
    def __init__(self, name, row, i7):
        self.slots = {s["name"]: s for s in load_abi(name)}
        self.i7, self.dm = i7, {}
        for nm, v in row["inputs"].items():
            s = self.slots[nm]
            if s["kind"] not in ("sync_in", "param", "state"):
                raise ValueError(s["kind"])
            self.dm[s["addr"] + (i7 if s["kind"] == "sync_in" else 0)] = bits(v)

    def ld(self, nm):
        s = self.slots[nm]
        return self.dm[s["addr"] + (self.i7 if s["kind"] == "sync_in" else 0)]

    def st(self, nm, v):
        s = self.slots[nm]
        self.dm[s["addr"] + (self.i7 if s["kind"] == "sync_out" else 0)] = v


def xorshift(m):
    x = m.ld("state")
    x = bxor(x, shl(x, 13))
    x = bxor(x, lshr(x, 17))
    x = bxor(x, shl(x, 5))
    m.st("state", x)
    m.st("raw", x)
    m.st("noise24", ashr(x, 8))
    m.st("noisef", float_q31(x))


def bitcrush(m):
    x, s = m.ld("in"), m.ld("drop")
    if s[:27] != "0" * 27:                       # s outside 0..31 (negative or >= 32): undefined in C
        raise NumberFail()
    n = small(s)
    c = shl(ashr(x, n), n)
    m.st("q", c)
    m.st("a", ashr(x, n))
    m.st("u", lshr(x, n))
    m.st("h", shl(x, n))
    m.st("g", ashr(x, 3))
    m.st("qf", float_q31(c))


def field12(m):
    w = m.ld("word")
    m.st("ua", zext(field(w, 4, 12)))
    m.st("sb", sext(field(w, 12, 12)))
    m.st("s16", sext(field(w, 4, 16)))
    m.st("s8", sext(field(w, 0, 8)))
    p = field(m.ld("a"), 0, 12) + "0" * 20
    p = bor(p, "0" * 12 + field(m.ld("b"), 0, 12) + "0" * 8)
    p = setbit(p, 2, "1")
    m.st("packed", p)
    m.st("pk2", field(m.ld("c"), 0, 16) + field(w, 0, 16))


def flagrot(m):
    x, k = m.ld("in"), m.ld("k")
    m.st("set", setbit(x, 3, "1"))
    m.st("clr", setbit(x, 17, "0"))
    t = bxor(x, bit(31))
    m.st("tgl", t)
    m.st("r7", rotl(x, 7))
    n = small(k)                                 # k mod 32: the low 5 characters
    nn = small(neg(k))                           # (0 - k) mod 32
    m.st("rl", bor(shl(x, n), lshr(x, nn)))
    m.st("rr", bor(lshr(x, n), shl(x, nn)))
    if rotl(x, n) != bor(shl(x, n), lshr(x, nn)):
        raise AssertionError("rl is not a rotate")
    m.st("mix", bor(t, lshr(x, 9)))


FN = {"xorshift": xorshift, "bitcrush": bitcrush, "field12": field12, "flagrot": flagrot}


def _one(row, i7):
    m = Mem(row["kernel"], row, i7)
    try:
        FN[row["kernel"]](m)
    except NumberFail:
        return ("rejected", "unsupported_number")
    out, state = {}, {}
    for nm, s in m.slots.items():
        if s["kind"] == "sync_out":
            out[nm] = hexs(m.dm[s["addr"] + i7])
        elif s["kind"] == "state":
            state[nm] = hexs(m.dm[s["addr"]])
    return ("ok", out, state)


def outcome(row):
    """-> ("ok", out, state) or ("rejected", error); runs I7 = 0 and 1."""
    a, b = _one(row, 0), _one(row, 1)
    if a != b:
        raise AssertionError(f"{row['kernel']}: I7 changes the result")
    return a


def abi_slots(name):
    return load_abi(name)
