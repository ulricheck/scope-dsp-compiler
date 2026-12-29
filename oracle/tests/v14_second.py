"""Second method for contract v0.14 (DOMAIN_V14.md), written without v14_exact.

The v0.13 second method (tests/v13_second.py, concrete status, brute force over
the unknown flags, its own program interpreter) with a v0.14 core:
- G1, G2: sv by exact arithmetic on the signed range: for n > 0, sv = 1 iff
  s32(x) * 2^n lies outside [-2^31, 2^31) (n is capped at 40, which does not
  change the outcome: any x != 0 times 2^33 is outside); sv = 0 for n <= 0. n is
  s32(R[ry]) for or_ashift_r and s8(imm[7:0]) for ashift_i / or_ashift_i.
- G3 (amended): the discarded overflowing product, either sign; its flags from
  explicit sign logic: mn = sign(x) XOR sign(y) of the multiplier operands,
  mv = 1, mu = mi = 0, mvs = 1, mus and mis copied from the input status.
"""
import v13_second as s13

FLAGS, BIT, M32, SIGN = s13.FLAGS, s13.BIT, s13.M32, s13.SIGN
MFS = s13.MFS


def s32(v):
    return v - (1 << 32) if v & SIGN else v


def s8(v):
    return v - 256 if v & 0x80 else v


def sv_range(x, n):
    if n <= 0:
        return 0
    v = s32(x) * (1 << min(n, 40))
    return int(not -(1 << 31) <= v < (1 << 31))


def discarded_overflow(ins, m):
    """The L8 case: the v0.12 second method (integer formulas) writes mn and mv unknown exactly for a discarded
    overflowing product (a -0 product leaves mv known)."""
    out = s13.s12.core(ins, m)
    return out[0] == "ok" and out[1] and out[3]["mn"] == "U" and out[3]["mv"] == "U"


def core14(ins, m):
    out = s13.core13(ins, m)
    if out[0] != "ok" or not out[1]:
        return out
    op, st = ins["op"], m["status"]
    fl = dict(out[3])
    if op == "or_ashift_r":
        fl["sv"] = sv_range(m["r"][ins["rx"]], s32(m["r"][ins["ry"]]))
    elif op in ("ashift_i", "or_ashift_i"):
        fl["sv"] = sv_range(m["r"][ins["rx"]], s8(ins["imm"] & 0xFF))
    elif op in MFS and discarded_overflow(ins, m):
        sx, sy = m["r"][ins["rx"]] >> 31, m["r"][ins["ry"]] >> 31
        fl.update(mn=sx ^ sy, mv=1, mu=0, mi=0, mvs=1,
                  mus=int(bool(st & BIT["mus"])), mis=int(bool(st & BIT["mis"])))
    return ("ok", out[1], out[2], fl, out[4], out[5])


def run(ins, m, unknown):
    return s13.run(ins, m, unknown, core14)


def run_program(S, stop, max_steps):
    return s13.run_program(S, stop, max_steps, core14)
