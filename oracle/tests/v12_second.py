"""Second method for contract v0.12 (DOMAIN_V12.md), written without v12_exact.

- The lifted cases L1-L10 as integer formulas on a *concrete* status: shifts
  with Python big integers (so |n| >= 32 needs no special case), rotations and
  field ops bit by bit, FIX/TRUNC and zero sums on (sign, 32-bit significand,
  exponent) integers, the circular update as B + (I - B + M) mod L. A flag the
  contract writes unknown is "U" in the concrete outcome.
- Everything v0.11 accepts comes from v11_exact (the frozen v0.11 reference).
- `run` brute-forces the unknown input flags: every assignment of the unknown
  flags a step can read (az an af av, and ac for the carry ops) jointly, times
  "every other unknown flag 0" and "every other unknown flag 1" (no op reads
  them, and each output bit depends only on its own input bit). A flag is
  known iff it is not "U" and has one value in every run; the outcome must be
  the same in every run, otherwise the condition decided it: unsupported_state.
"""
import itertools

import v11_exact as v11

FLAGS = ("az", "av", "an", "ac", "as", "ai", "af", "mn", "mv", "mu", "mi",
         "aus", "avs", "aos", "ais", "mos", "mvs", "mus", "mis", "sv", "sz", "ss")
BIT = {f: 1 << i for i, f in enumerate(FLAGS)}
READ = ("az", "an", "af", "av", "ac")
M32, SIGN, TWO31 = 0xFFFFFFFF, 0x80000000, 1 << 31
NUM, US = "unsupported_number", "unsupported_state"
ALU = ("az", "av", "an", "ac", "as", "ai", "af")
MUL = ("mn", "mv", "mu", "mi")


class Open(Exception):
    """The outcome depends on an unknown flag outside a condition."""


def s32(v):
    return v - (1 << 32) if v & SIGN else v


def flags_of(st):
    return {f: (1 if st & BIT[f] else 0) for f in FLAGS}


def with_flags(st, **vals):
    d = flags_of(st)
    d.update(vals)
    return d


# ---------------------------------------------------------------- operands

def dec(reg, rnd):
    """-> (sign, sig, t) with value (-1)^sign sig 2^t (sig = 0 for +0), or None outside N0_40."""
    r, x = reg
    if rnd:
        x = 0
    if r == 0 and x == 0:
        return (0, 0, 0)
    e = (r >> 23) & 0xFF
    if e in (0, 255):
        return None
    return (r >> 31, (1 << 31) | ((r & 0x7FFFFF) << 8) | x, e - 158)


def zero_sum(a, b, sub):
    """a + b (or a - b) is exactly 0 for decoded operands."""
    if a[1] == 0 and b[1] == 0:
        return True
    same_sign = a[0] == b[0]
    return a[1] == b[1] and a[2] == b[2] and (same_sign if sub else not same_sign)


def overflows(a, b):
    """|RN_32(a * b)| > the largest finite F40, for nonzero decoded operands."""
    p = a[1] * b[1]
    shift = p.bit_length() - 32
    q, rem = divmod(p, 1 << shift)
    half = 1 << (shift - 1)
    if rem > half or (rem == half and q & 1):
        q += 1
    if q == 1 << 32:
        q, shift = q >> 1, shift + 1
    return 31 + shift + a[2] + b[2] > 127


# ---------------------------------------------------------------- shifter

def shift_value(base, x, n):
    if base == "lshift":
        return (x << n) & M32 if n >= 0 else x >> -n
    if base == "ashift":
        return (s32(x) << n) & M32 if n >= 0 else (s32(x) >> -n) & M32
    v = x
    for _ in range(n % 32):
        v = ((v << 1) | (v >> 31)) & M32
    return v


def bits(x):
    return [(x >> i) & 1 for i in range(32)]


def word(bs):
    return sum(b << i for i, b in enumerate(bs))


def field_value(core, x, y):
    bit6, len6 = y & 0x3F, (y >> 6) & 0x3F
    w = min(len6, 32)
    xb = bits(x)
    out = [0] * 32
    if w == 0 or bit6 >= 32:
        return 0
    if core.startswith("fdep"):
        for j in range(32 - bit6):
            if j < w:
                out[bit6 + j] = xb[j]
            elif core == "fdep_se":
                out[bit6 + j] = xb[w - 1]
        return word(out)
    for j in range(32):
        if j < w and bit6 + j < 32:
            out[j] = xb[bit6 + j]
        elif core == "fext_se" and bit6 + w <= 32 and w < 32 and j >= w:
            out[j] = xb[bit6 + w - 1]
    return word(out)


def v10_field_domain(y):
    return y >> 12 == 0 and (y >> 6) & 0x3F >= 1 and (y & 0x3F) + ((y >> 6) & 0x3F) <= 32


# ---------------------------------------------------------------- lifted cases (concrete status)

def ok(result, flags, dag_out=None, dm_out=None):
    return ("ok", True, result, flags, dag_out or {}, dm_out or {})


def lifted(ins, m):
    """The v0.12 outcome of a lifted case that v0.11 rejects, or None."""
    op = ins["op"]
    st = m["status"]
    rnd = m["mode1"] >> 16 & 1

    def reg(f):
        return (m["r"][ins[f]], m["x"][ins[f]])

    base = op[:-2]
    if op.endswith("_r") and base in ("lshift", "ashift", "rot", "or_lshift", "or_ashift"):
        x, n = m["r"][ins["rx"]], s32(m["r"][ins["ry"]])
        core = base[3:] if base.startswith("or_") else base
        v = shift_value(core, x, n)
        r = (m["r"][ins["rn"]] | v) if base.startswith("or_") else v
        sv = 0 if core == "rot" else ("U" if abs(n) >= 32 else int(n > 0))
        return ok({ins["rn"]: (r, 0)}, with_flags(st, sv=sv, sz=int(r == 0), ss=0))
    if op in ("bclr_r", "bset_r", "btgl_r"):
        x, p = m["r"][ins["rx"]], s32(m["r"][ins["ry"]])
        if 0 <= p <= 31:
            r = {"bclr": x & ~(1 << p) & M32, "bset": x | (1 << p), "btgl": x ^ (1 << p)}[base]
        else:
            r = x
        sv = int(p > 31) if 0 <= p <= 127 else "U"
        return ok({ins["rn"]: (r, 0)}, with_flags(st, sv=sv, sz=int(r == 0), ss=0))
    if op.endswith("_r") and base in ("fdep", "fdep_se", "or_fdep", "or_fdep_se", "fext", "fext_se"):
        x, y = m["r"][ins["rx"]], m["r"][ins["ry"]]
        core = base[3:] if base.startswith("or_") else base
        v = field_value(core, x, y)
        r = (m["r"][ins["rn"]] | v) if base.startswith("or_") else v
        sv = 0 if v10_field_domain(y) else "U"
        return ok({ins["rn"]: (r, 0)}, with_flags(st, sv=sv, sz=int(r == 0), ss=0))
    if op in ("fix_f32", "trunc_f32", "fix_by_f32", "trunc_by_f32"):
        a = dec(reg("rx"), rnd)
        sc = s32(m["r"][ins["ry"]]) if op.endswith("_by_f32") else 0
        if a is None or not -128 <= sc <= 127 or a[1] == 0:
            return None
        sign, sig, t = a[0], a[1], a[2] + sc
        if t < -157:
            return None                                   # tiny
        if (sig << max(t, 0)) > (TWO31 << max(-t, 0)):
            return None                                   # |v| > 2^31
        nearest = op.startswith("fix")
        if t >= 0:
            q = sig << t
        else:
            q, rem = divmod(sig, 1 << -t)
            half = 1 << (-t - 1)
            if nearest and (rem > half or (rem == half and q & 1)):
                q += 1
        if not nearest and sign and t <= -32:             # L5: -1 < v < 0
            return ok({ins["rn"]: (0, 0)}, with_flags(st, az=1, av=0, an=0, ac=0, ai=0, af=1, **{"as": 0}))
        if q != TWO31:
            raise AssertionError(f"v0.11 should accept {ins} {m}")
        avs = 1 if st & BIT["avs"] else "U"
        ais = 1 if st & BIT["ais"] else "U"
        if sign:
            return ok({ins["rn"]: (SIGN, 0)}, with_flags(st, az=0, an=1, av="U", ac=0, ai="U", af=1, avs=avs,
                                                         ais=ais, **{"as": 0}))
        return ok({ins["rn"]: (M32, 0)}, with_flags(st, az=0, an="U", av="U", ac=0, ai="U", af=1, avs=avs,
                                                    ais=ais, **{"as": 0}))
    if rnd:
        if op in ("dm_load_post", "dm_store_post", "dm_load_post6", "dm_store_post6"):
            pass                                          # the DAG cases do not depend on RND32
        else:
            return None                                   # L6, L7, L8 are RND32 = 0 only
    if op in ("add_f32", "sub_f32"):
        a, b = dec(reg("rx"), 0), dec(reg("ry"), 0)
        if a is None or b is None or not zero_sum(a, b, op == "sub_f32"):
            return None
        return ok({ins["rn"]: (0, 0)}, with_flags(st, az=1, av=0, an=0, ac=0, ai=0, af=1, **{"as": 0}))
    if op == "mul_f32":
        a, b = dec(reg("rx"), 0), dec(reg("ry"), 0)
        if a is None or b is None or not ((a[1] == 0 and b[0] == 1 and b[1]) or (b[1] == 0 and a[0] == 1 and a[1])):
            return None
        return ok({ins["rn"]: (SIGN, 0)}, with_flags(st, mn="U", mv=0, mu=0, mi=0))
    if op in ("mf_mul_add", "mf_mul_sub", "addsub_f32", "mf_mul_addsub"):
        return lifted_mf(ins, m, reg)
    if op in ("dm_load_post", "dm_store_post", "dm_load_post6", "dm_store_post6"):
        return lifted_dag(ins, m)
    return None


def lifted_mf(ins, m, reg):
    op, st = ins["op"], m["status"]
    discarded = op != "addsub_f32" and (ins["rn"] == ins["ra"] or (op == "mf_mul_addsub" and ins["rn"] == ins["rs"]))
    fl = flags_of(st)
    prod = None
    if op != "addsub_f32":
        a, b = dec(reg("rx"), 0), dec(reg("ry"), 0)
        if a is None or b is None:
            return None
        if a[1] == 0 or b[1] == 0:
            if (a[1] and a[0]) or (b[1] and b[0]):
                prod = (SIGN, 0)
                fl.update(mn="U", mv=0, mu=0, mi=0)
            else:
                prod = (0, 0)
                fl.update(mn=0, mv=0, mu=0, mi=0)
        elif overflows(a, b):
            if not discarded:
                return None
            fl.update(mn="U", mv="U", mu="U", mi="U")
            for s in ("mvs", "mus", "mis"):
                fl[s] = 1 if st & BIT[s] else "U"
        else:
            try:
                prod = v11.mul_f32(reg("rx"), reg("ry"), 0, 0)[0]
            except v11.Rejected:
                return None
            fl.update(mn=prod[0] >> 31, mv=0, mu=0, mi=0)
    parts = {}
    alu = [("a", op == "mf_mul_sub")] + ([("s", True)] if op in ("addsub_f32", "mf_mul_addsub") else [])
    xa, ya = dec(reg("rxa"), 0), dec(reg("rya"), 0)
    if xa is None or ya is None:
        return None
    for tag, sub in alu:
        if zero_sum(xa, ya, sub):
            parts[tag] = (0, 0)
        else:
            try:
                parts[tag] = (v11.sub_f32 if sub else v11.add_f32)(reg("rxa"), reg("rya"), 0, 0)[0]
            except v11.Rejected:
                return None
    fl.update(az=int(any(p == (0, 0) for p in parts.values())), an=int(any(p[0] >> 31 for p in parts.values())),
              av=0, ac=0, ai=0, af=1, **{"as": 0})
    res = {}
    if prod is not None and not discarded:
        res[ins["rn"]] = prod
    res[ins["ra"]] = parts["a"]
    if "s" in parts:
        res[ins["rs"]] = parts["s"]
    return ok(res, fl)


def lifted_dag(ins, m):
    op = ins["op"]
    a = ins["ireg"]
    if ins["rn"] > 15 or a > 6 or (op.endswith("_post") and ins["mreg"] > 7) or (op.endswith("6") and ins["imm"] >= 64):
        return None
    dag = m["dag"]
    i, ln, b = dag[f"I{a}"], dag[f"L{a}"], dag[f"B{a}"]
    if op.endswith("6"):
        mod = ins["imm"] - 64 if ins["imm"] & 0x20 else ins["imm"]
        ok_m = abs(mod) < ln
    else:
        mod = s32(dag[f"M{ins['mreg']}"])
        ok_m = -ln < mod <= ln
    if not (ln and ln <= TWO31 - 1 and b + ln <= 1 << 32 and b <= i < b + ln and ok_m):
        return None
    new_i = b + (i - b + mod) % ln
    out = dict(dag, **{f"I{a}": new_i})
    region = [g for g in m["regions"] if g["first"] <= i <= g["last"]]
    if op.startswith("dm_load"):
        if not (any(g["readable"] for g in region) and i in m["dm"]):
            return ("err", "bad_address")
        return ok({ins["rn"]: (m["dm"][i], 0)}, flags_of(m["status"]), out)
    if not any(g["writable"] for g in region):
        return ("err", "bad_address")
    return ok({}, flags_of(m["status"]), out, {i: m["r"][ins["rn"]]})


def core(ins, m):
    """Concrete status (no unknown flags). -> ("err", error) or ("ok", computed, result, flags, dag_out, dm_out)."""
    try:
        o = v11.execute(ins, m)
        res = {k: v for k, v in o["result"].items()}
        return ("ok", o["computed"], res, flags_of(o["status"]), o["dag_out"], o["dm_out"])
    except v11.Rejected as e:
        if e.error not in (NUM, US) or e.cls in ("cond", "mode1_required_zero"):
            return ("err", e.error)
        got = lifted(ins, m)
        return ("err", e.error) if got is None else got


def run(ins, m, unknown):
    """-> ("err", error) or ("ok", computed, result, status, unknown_names, dag_out, dm_out)."""
    if (m["mode1"] & 0x0000A003) or m["status"] & unknown:
        return ("err", US)                                # MODE1 required-0 bits, then A12-1
    u = [f for f in FLAGS if unknown & BIT[f]]
    joint = [f for f in u if f in READ]
    rest = [f for f in u if f not in READ]
    outs = []
    for vals in itertools.product((0, 1), repeat=len(joint)):
        for r in ((0, 1) if rest else (0,)):
            st = m["status"]
            for f, v in zip(joint, vals):
                st |= BIT[f] if v else 0
            for f in rest:
                st |= BIT[f] if r else 0
            outs.append(core(ins, dict(m, status=st)))
    first = outs[0]
    if all(o == first for o in outs) and first[0] == "err":
        return first
    if all(o[0] == "ok" for o in outs) and all(o[1] == first[1] for o in outs):
        if first[1] and ins["op"] in ("add_ci_i32", "sub_ci_i32") and "ac" in u:
            return ("err", US)                            # ruling O12-1
        if any((o[2], o[4], o[5]) != (first[2], first[4], first[5]) for o in outs):
            raise Open(f"result depends on an unknown flag: {ins}")
        st, unk = 0, []
        for f in FLAGS:
            vs = {o[3][f] for o in outs}
            if "U" in vs or len(vs) > 1:
                unk.append(f)
            elif vs.pop():
                st |= BIT[f]
        return ("ok", first[1], first[2], st, unk, first[4], first[5])
    return ("err", US)
