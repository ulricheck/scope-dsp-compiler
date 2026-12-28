"""Primary model for the four A8 contract v0.10 kernels (lab.a8v10.v1).

Sources only: experimental/llvm-sharc/kernels/{xorshift,bitcrush,field12,flagrot}.c,
their abi/<k>.abi slot lists, the input domains in
experimental/llvm-sharc/HANDOFF.md (v0.10 kernel table) and IR-SUBSET-V10.md
(section 1: a register shift count outside 0..31 is poison and out of
domain; section 2: rotates use k mod 32, no restriction), the builtin
__sharc_float_q31 of IR-SUBSET-V8.md section 4 (RZ32(x * 2^-31), +0 for 0,
every x), and C / LLVM i32 semantics (shl / lshr / ashr, modular
conversions, i16 / i8 truncation then sign extension).
include/lab/DOMAIN_V10.md is used only for the class of the rejection: a
bitcrush count s outside 0..31 stops the machine with unsupported_number.

Integer operations on Python ints masked to 32 bits. Each kernel is a
function (inputs) -> (out, state) or raises Rejected.
"""

M32 = 0xFFFFFFFF
NUMBER = "unsupported_number"


class Rejected(Exception):
    def __init__(self, why, error):
        super().__init__(f"{why}: {error}")
        self.why, self.error = why, error


class Poison(ArithmeticError):
    """An i32 shift by a count outside 0..31 (LLVM poison, C undefined)."""


def s32(x):
    x &= M32
    return x - (1 << 32) if x & 0x80000000 else x


def _count(n):
    if not 0 <= n <= 31:
        raise Poison(f"shift count {n}")
    return n


def shl(x, n):
    return (x << _count(n)) & M32


def lshr(x, n):
    return (x & M32) >> _count(n)


def ashr(x, n):
    return (s32(x) >> _count(n)) & M32


def sext(x, bits):
    """(intN_t) x for an N-bit truncation, back to an i32 word."""
    x &= (1 << bits) - 1
    return (x - (1 << bits) if x >> (bits - 1) else x) & M32


def float_q31(x):
    """__sharc_float_q31: binary32 bits of RZ32(s32(x) * 2^-31); +0 for 0."""
    v = s32(x)
    if v == 0:
        return 0
    sign, m = (1, -v) if v < 0 else (0, v)
    bl = m.bit_length()                          # 1 .. 32 (m = 2^31 for INT32_MIN)
    if bl > 24:
        m >>= bl - 24                            # truncate the magnitude: round toward zero
    else:
        m <<= 24 - bl                            # exact: normalise to 24 significant bits
    e = (bl - 1) - 31                            # value exponent: -31 .. 0, always normal
    return (sign << 31) | ((e + 127) << 23) | (m & 0x7FFFFF)


def xorshift(i):
    x = i["state"]
    x ^= shl(x, 13)
    x ^= lshr(x, 17)
    x ^= shl(x, 5)
    out = {"raw": x, "noise24": ashr(x, 8), "noisef": float_q31(x)}
    return out, {"state": x}


def bitcrush(i):
    x, s = i["in"], s32(i["drop"])
    try:
        a = ashr(x, s)                           # x >> s (signed): the first use of s
        c = shl(a, s)
        u = lshr(x, s)
        h = shl(x, s)
    except Poison:
        raise Rejected("shift_count", NUMBER) from None
    out = {"q": c, "a": a, "u": u, "h": h, "g": ashr(x, 3), "qf": float_q31(c)}
    return out, {}


def field12(i):
    w = i["word"]
    out = {
        "ua": lshr(w, 4) & 0xFFF,
        "sb": ashr(shl(w, 8), 20),
        "s16": sext(lshr(w, 4), 16),
        "s8": sext(w, 8),
    }
    p = shl(i["a"], 20)
    p |= shl(i["b"] & 0xFFF, 8)
    p |= shl(1, 2)
    out["packed"] = p
    out["pk2"] = shl(i["c"], 16) | (w & 0xFFFF)
    return out, {}


def flagrot(i):
    x, k = i["in"], i["k"]
    t = x ^ shl(1, 31)
    out = {
        "set": x | shl(1, 3),
        "clr": x & ~shl(1, 17) & M32,
        "tgl": t,
        "r7": shl(x, 7) | lshr(x, 25),
        "rl": shl(x, k & 31) | lshr(x, (0 - k) & 31),
        "rr": lshr(x, k & 31) | shl(x, (0 - k) & 31),
        "mix": t | lshr(x, 9),
    }
    return out, {}


# name -> (input slots in ABI order, sync_out slots, state slots, kind per input slot, function)
KERNELS = {
    "xorshift": (("state",), ("raw", "noise24", "noisef"), ("state",), {"state": "state"}, xorshift),
    "bitcrush": (("in", "drop"), ("q", "a", "u", "h", "g", "qf"), (), {"in": "sync_in", "drop": "param"},
                 bitcrush),
    "field12": (("word", "a", "b", "c"), ("ua", "sb", "s16", "s8", "packed", "pk2"), (),
                {"word": "sync_in", "a": "param", "b": "param", "c": "param"}, field12),
    "flagrot": (("in", "k"), ("set", "clr", "tgl", "r7", "rl", "rr", "mix"), (), {"in": "sync_in", "k": "param"},
                flagrot),
}


def run(name, inputs):
    """-> (out, state) or raise Rejected."""
    slots = KERNELS[name][0]
    if tuple(inputs) != slots:
        raise ValueError(f"{name}: slots {tuple(inputs)}")
    if any(not 0 <= inputs[s] <= M32 for s in slots):
        raise ValueError(f"{name}: input word out of range")
    return KERNELS[name][4](inputs)
