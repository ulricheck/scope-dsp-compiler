"""Exact model of `Rn = Rx * Ry (SSFR)` for contract v0.2 (include/lab/DOMAIN_V2.md).

Primary method: rational arithmetic with fractions.Fraction. The operands are
read as signed 1.31 fractions x/2^31 and y/2^31; their exact product is scaled
to units of the Rn LSB (2^-31) and split into an integer part T (MR bits 63:32)
and a fractional part (MR bits 31:0 / 2^32). The second, differently written
method (80-bit MR bit emulation with integer shifts) lives in
tests/test_v2_exact.py and must agree on every row.

Manual reading (oracle lane, see ORACLE.md G3 for citations):
  UM p.2-27  both inputs signed fractional -> product shifted left one bit
  UM p.2-28  Fig. 2-2: fractional result in MR bits 63:32; Rn gets bits 63:32,
             extension bits zero-filled
  UM p.2-30/2-31  rounding rounds the 80-bit MR to nearest at bit 32
  TR p.B-54  MN/MV/MU/MI definitions for Rn = Rx*Ry mod2
  UM p.2-34  sticky flags are only set, never cleared, by an operation
"""
import math
from fractions import Fraction

INT_MIN = -(1 << 31)
INT_MAX = (1 << 31) - 1
VOL_MIN, VOL_MAX = 0, INT_MAX          # LINVOL-like Vol range (D-013)
UNSUPPORTED = "unsupported_number"
CLASSES = ("a", "b", "c")

# Status bitmask used in lab.ssfr.v1 / lab.gainkernel.v1 / lab.f32status.v1
# (lab encoding, not ASTAT/STKY bit positions).
MN, MV, MU, MI = 0x01, 0x02, 0x04, 0x08
MOS, MVS, MUS, MIS = 0x10, 0x20, 0x40, 0x80

HALF = Fraction(1, 2)
SCALE = Fraction(1, 1 << 31)


class Unsupported(ValueError):
    def __init__(self, cls, detail=""):
        super().__init__(f"{UNSUPPORTED} ({cls}) {detail}".strip())
        self.error = UNSUPPORTED
        self.cls = cls


def to_signed(bits):
    if not (0 <= bits <= 0xFFFFFFFF):
        raise ValueError("not a 32-bit word")
    return bits - (1 << 32) if bits & 0x80000000 else bits


def to_bits(v):
    if not (INT_MIN <= v <= INT_MAX):
        raise ValueError("not an int32")
    return v & 0xFFFFFFFF


def fmt_hex(v):
    """int32 (signed) -> 8 lowercase hex digits of its two's complement bits."""
    return f"{to_bits(v):08x}"


def parse_hex(s):
    if not (isinstance(s, str) and len(s) == 8 and all(c in "0123456789abcdef" for c in s)):
        raise ValueError(f"bad hex word {s!r}")
    return to_signed(int(s, 16))


def fmt_status(st):
    if not (0 <= st <= 0xFF):
        raise ValueError("status out of range")
    return f"{st:02x}"


def _split(x, y):
    """Exact product in Rn-LSB units: (T, frac) with T integer, 0 <= frac < 1."""
    r = Fraction(x) * SCALE * (Fraction(y) * SCALE) / SCALE   # (x/2^31)(y/2^31) * 2^31
    t = math.floor(r)
    return t, r - t


def classify(x, y):
    """None if (x, y) is in the v0.2 domain, else the exclusion class a/b/c."""
    for v in (x, y):
        if not (INT_MIN <= v <= INT_MAX):
            raise ValueError("operand not int32")
    if x == INT_MIN and y == INT_MIN:
        return "a"                     # (-1)*(-1): +1 not representable
    t, frac = _split(x, y)
    if frac == HALF:
        return "b"                     # exact tie at bit 32
    if t in (0, -1) and frac != 0:
        return "c"                     # MU region (upper 48 bits all 0s/1s, low 32 bits nonzero)
    return None


def ssfr(x, y):
    """Return (R, status) for valid (x, y); raise Unsupported otherwise.

    Status starts all-clear: MN = (R < 0); MV, MU, MI and all sticky bits stay 0.
    """
    cls = classify(x, y)
    if cls is not None:
        raise Unsupported(cls, f"x={fmt_hex(x)} y={fmt_hex(y)}")
    t, frac = _split(x, y)
    r = t + (1 if frac > HALF else 0)
    if not (INT_MIN <= r <= INT_MAX):   # impossible outside (a); keep it loud
        raise AssertionError("SSFR result left int32 inside the domain")
    return r, (MN if r < 0 else 0)


def check_row(row, kernel=False):
    """Recompute a 4-field hex row [x, y, r, status]; raise on any difference."""
    if not (isinstance(row, list) and len(row) == 4):
        raise ValueError("row must have 4 fields")
    x, y, r = (parse_hex(h) for h in row[:3])
    if not (isinstance(row[3], str) and len(row[3]) == 2 and all(c in "0123456789abcdef" for c in row[3])):
        raise ValueError(f"bad status {row[3]!r}")
    if kernel and not (VOL_MIN <= y <= VOL_MAX):
        raise ValueError("kernel vol outside [0, 2^31-1]")
    er, est = ssfr(x, y)
    if (er, est) != (r, int(row[3], 16)):
        raise AssertionError(f"row {row} != expected {fmt_hex(er)} {fmt_status(est)}")
