"""Second method for contract v0.15 (DOMAIN_V15.md), written without v15_exact.

The v0.14 second method (tests/v14_second.py: concrete status, brute force over
the unknown flags, its own program interpreter) with a v0.15 core for H1:
- an instruction the v0.14 method rejects with unsupported_number is H1 when
  RND32 = 0, the op is mul_f32 or an mf_mul_* whose product destination rn is
  neither ra nor (mf_mul_addsub) rs, both multiplier operands decode into N0_40
  as nonzero values (integer significand and exponent, tests/v12_second.dec),
  the integer rounding formula of the v0.12 method says |RN_32| overflows, and
  (multifunction) every ALU part is in the domain (decoded operands, exact zero
  sum or the v11 add/sub);
- then: R[rn] = (sign(x) XOR sign(y)) << 31 | 0x7F800000, X[rn] = 0; mn = that
  sign, mv = 1, mu = mi = 0, mvs = 1; mos, mus, mis copied from the input; the
  ALU flags of mul_f32 copied, those of a multifunction from its ALU results.
"""
import v11_exact as v11
import v12_second as s12
import v13_second as s13
import v14_second as s14

FLAGS, BIT, M32, SIGN = s13.FLAGS, s13.BIT, s13.M32, s13.SIGN
NUM = s13.NUM
MFS = s13.MFS
RND32 = 0x00010000
INF_BITS = 0x7F800000


def written_product(ins):
    op = ins["op"]
    if op == "mul_f32":
        return True
    if op not in MFS:
        return False
    return ins["rn"] != ins["ra"] and not (op == "mf_mul_addsub" and ins["rn"] == ins["rs"])


def h1_overflow(ins, m):
    """True iff the multiplier operands are nonzero N0_40 values whose product overflows RN_32 (RND32 = 0)."""
    if m["mode1"] & RND32 or not written_product(ins):
        return False
    a = s12.dec((m["r"][ins["rx"]], m["x"][ins["rx"]]), 0)
    b = s12.dec((m["r"][ins["ry"]], m["x"][ins["ry"]]), 0)
    if a is None or b is None or a[1] == 0 or b[1] == 0:
        return False
    return s12.overflows(a, b)


def alu_parts(ins, m):
    """The ALU results of a multifunction (DOMAIN_V4/V5, RND32 = 0), or None if one is outside the domain."""
    op = ins["op"]
    xr, yr = (m["r"][ins["rxa"]], m["x"][ins["rxa"]]), (m["r"][ins["rya"]], m["x"][ins["rya"]])
    xa, ya = s12.dec(xr, 0), s12.dec(yr, 0)
    if xa is None or ya is None:
        return None
    parts = {}
    for tag, sub in [("a", op == "mf_mul_sub")] + ([("s", True)] if op == "mf_mul_addsub" else []):
        if s12.zero_sum(xa, ya, sub):
            parts[tag] = (0, 0)
            continue
        try:
            parts[tag] = (v11.sub_f32 if sub else v11.add_f32)(xr, yr, 0, 0)[0]
        except v11.Rejected:
            return None
    return parts


def h1(ins, m):
    """-> the ("ok", ...) outcome of an H1 instruction, or None."""
    if not h1_overflow(ins, m):
        return None
    st, op = m["status"], ins["op"]
    sx, sy = m["r"][ins["rx"]] >> 31, m["r"][ins["ry"]] >> 31
    fl = s12.flags_of(st)
    fl.update(mn=sx ^ sy, mv=1, mu=0, mi=0, mvs=1)          # mos, mus, mis: the input values (flags_of)
    res = {ins["rn"]: (((sx ^ sy) << 31) | INF_BITS, 0)}
    if op in MFS:
        parts = alu_parts(ins, m)
        if parts is None:
            return None
        fl.update(az=int(any(p == (0, 0) for p in parts.values())),
                  an=int(any(p[0] >> 31 for p in parts.values())), av=0, ac=0, ai=0, af=1, **{"as": 0})
        res[ins["ra"]] = parts["a"]
        if "s" in parts:
            res[ins["rs"]] = parts["s"]
    return ("ok", True, res, fl, {}, {})


def core15(ins, m):
    out = s14.core14(ins, m)
    if out == ("err", NUM):
        got = h1(ins, m)
        if got is not None:
            return got
    return out


def run(ins, m, unknown):
    return s13.run(ins, m, unknown, core15)


def run_program(S, stop, max_steps):
    """Programs with ruling R15-5: bad_address before the word when the next pc would be pc + 1 >= 2^24
    (tests/v13_second.next_is_sequential)."""
    return s13.run_program(S, stop, max_steps, core15)
