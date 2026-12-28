"""Second method for lab.a8v9.v1 (tests only; independent of a8v9_exact.py).

- The slot layout is parsed from experimental/llvm-sharc/abi/<k>.abi, and a
  DM word map is built from a row: sync_in at addr + I7, params and arrays at
  their addresses, a circ slot as L words at base plus its pointer word.
- Each kernel's C body is run against that map, with circular addressing as
  IR-SUBSET-V9 section 3 states it: wrap(q) = B + ((q - B) mod L).
- The DOMAIN_V9 section 3 conditions of every circular access of the call
  (p in [B, B + L), |offset| < L) are decided before any value is computed:
  the offsets of these kernels never depend on a float result.
- Floats use the integer binary32 of tests/a8_second.py (not v3_exact).
- Outputs are read back from the map (sync_out at addr + I7), for I7 = 0
  and 1, which must agree.
"""
import re

import a8_second as fp
from common_v2 import ROOT

ABI = ROOT / "experimental" / "llvm-sharc" / "abi"


class StateFail(Exception):
    pass


def load_abi(name):
    slots = []
    for line in (ABI / f"{name}.abi").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^slot (\d+) (\w+)\s+(\w+)\s+(f32|i32) (0x[0-9A-Fa-f]+)(?: (\d+))?(?: (0x[0-9A-Fa-f]+))?$",
                     line.strip())
        if m:
            idx, nm, kind, ty, addr, n, ptr = m.groups()
            slots.append({"name": nm, "kind": kind, "type": ty, "addr": int(addr, 16),
                          "n": int(n) if n else 1, "ptr": int(ptr, 16) if ptr else None})
    return slots


def word(v):
    return int(v, 16)


def sgn(w):
    return w - (1 << 32) if w >> 31 else w


class Mem:
    def __init__(self, name, row, i7):
        self.slots = {s["name"]: s for s in load_abi(name)}
        self.i7 = i7
        self.dm = {}
        for nm, v in row["inputs"].items():
            s = self.slots[nm]
            if s["kind"] == "sync_in":
                self.dm[s["addr"] + i7] = word(v)
            elif s["kind"] == "param":
                self.dm[s["addr"]] = word(v)
            elif s["kind"] in ("param_array", "state_array"):
                assert len(v) == s["n"]
                for j, x in enumerate(v):
                    self.dm[s["addr"] + j] = word(x)
            elif s["kind"] == "circ":
                assert len(v["buf"]) == s["n"]
                for j, x in enumerate(v["buf"]):
                    self.dm[s["addr"] + j] = word(x)
                self.dm[s["ptr"]] = word(v["ptr"])
            else:
                raise ValueError(s["kind"])

    def ld(self, nm, j=0):
        s = self.slots[nm]
        return self.dm[s["addr"] + (self.i7 if s["kind"] == "sync_in" else 0) + j]

    def st(self, nm, v, j=0):
        s = self.slots[nm]
        self.dm[s["addr"] + (self.i7 if s["kind"] == "sync_out" else 0) + j] = v

    # circular builtins on slot nm, with the pointer held in `cur`
    def geom(self, nm):
        s = self.slots[nm]
        return s["addr"], s["n"], s["ptr"]

    def legal(self, nm, p, k):
        b, ln, _ = self.geom(nm)
        return b <= p <= b + ln - 1 and -ln < k < ln

    def wrap(self, nm, q):
        b, ln, _ = self.geom(nm)
        return b + (q - b) % ln


def need(ok):
    if not ok:
        raise StateFail()


def delayv(m):
    p = m.dm[m.geom("buf")[2]]
    d, step = sgn(m.ld("d")), sgn(m.ld("step"))
    need(m.legal("buf", p, d) and m.legal("buf", p, 0) and m.legal("buf", p, step))
    y = m.dm[m.wrap("buf", p + d)]
    m.dm[p] = m.ld("x")
    m.dm[m.geom("buf")[2]] = m.wrap("buf", p + step)
    m.st("out", fp.mul(y, m.ld("g")))


def fir8(m):
    ptr = m.geom("hist")[2]
    p = m.dm[ptr]
    need(m.legal("hist", p, 0))                   # then every later pointer is wrap(p + j), in range
    m.dm[p] = m.ld("x")
    acc = 0
    for k in range(8):
        v = m.dm[m.wrap("hist", p + 1 + k)]
        m.st("snap", v, k)
        acc = fp.add(acc, fp.mul(m.ld("c", k), m.ld("snap", k)))
    m.dm[ptr] = m.wrap("hist", p + 9)
    m.st("y", acc)


def comb(m):
    ptr = m.geom("buf")[2]
    p = m.dm[ptr]
    need(m.legal("buf", p, 0) and m.legal("buf", p, 5) and m.legal("buf", p, -1))
    dval = m.dm[p]
    mval = m.dm[m.wrap("buf", p + 5)]
    y = fp.add(m.ld("x"), fp.mul(m.ld("g"), dval))
    m.dm[p] = y
    m.dm[ptr] = m.wrap("buf", p - 1)
    m.st("out", y)
    m.st("tap", fp.mul(mval, m.ld("t")))


def blockgain(m):
    gg = m.ld("g")
    m.st("buf", m.ld("x"), 0)
    for k in range(16):
        m.st("buf", fp.mul(m.ld("buf", k), gg), k)
    acc = fp.mul(m.ld("buf", 0), m.ld("w", 15))
    for k in range(1, 16):
        acc = fp.add(acc, fp.mul(m.ld("buf", k), m.ld("w", 15 - k)))
    m.st("y", acc)
    for r in range(4):
        m.st("mat", fp.mul(m.ld("mat", 32 * r + 3), gg), 32 * r + 3)
    m.st("edge", fp.add(m.ld("buf", 15), m.ld("mat", 99)))


FN = {"delayv": delayv, "fir8": fir8, "comb": comb, "blockgain": blockgain}


def _one(row, i7):
    m = Mem(row["kernel"], row, i7)
    try:
        FN[row["kernel"]](m)
    except StateFail:
        return ("rejected", "unsupported_state")
    except fp.Bad:
        return ("rejected", "unsupported_number")
    out, state = {}, {}
    for nm, s in m.slots.items():
        if s["kind"] == "sync_out":
            out[nm] = "%08x" % m.dm[s["addr"] + i7]
        elif s["kind"] == "state_array":
            state[nm] = ["%08x" % m.dm[s["addr"] + j] for j in range(s["n"])]
        elif s["kind"] == "circ":
            state[nm] = {"ptr": "%08x" % m.dm[s["ptr"]], "buf": ["%08x" % m.dm[s["addr"] + j] for j in range(s["n"])]}
    return ("ok", out, state)


def outcome(row):
    """-> ("ok", out, state) or ("rejected", error); runs I7 = 0 and 1."""
    a, b = _one(row, 0), _one(row, 1)
    if a != b:
        raise AssertionError(f"{row['kernel']}: I7 changes the result")
    return a


def abi_slots(name):
    return load_abi(name)
