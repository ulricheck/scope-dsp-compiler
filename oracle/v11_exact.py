"""Primary model for contract v0.11 (include/lab/DOMAIN_V11.md, D-033).

MODE1 and the 40-bit register file. A data register is (r, x): r = bits 39:8
(the 32-bit field of v0.10), x = bits 7:0 (the extension). Float values are
F40(r, x) as exact Fractions: sign r[31], exponent r[30:23], fraction
{r[22:0], x[7:0]} (31 bits).

- RND32 = 1 (MODE1 bit 16, the default 0x00010000): float inputs are
  F40(r, 0) (x flushed), results are rounded to a 24-bit significand and
  written with x = 0. This is exactly v0.10 on r.
- RND32 = 0: float inputs are F40(r, x) in N0_40, results of mul/add/sub
  (and their multifunction forms) are rounded to nearest with a 32-bit
  significand, ties to even, and written as 40 bits; pass/abs/neg/min/max
  keep the selected operand's 40 bits; comp/min/max compare exact F40
  values; FIX/TRUNC read F40(r, x).
- FLOAT (both modes) writes the exact 40-bit value: r is the binary32
  truncation, x the remaining 8 significand bits.
- Fixed-point ops (add_i32, mul_ssfr, the v0.8 integer ops, FIX/TRUNC, the
  v0.10 shifter) read r and write x = 0. DM loads and load_imm write x = 0;
  DM stores write r (x dropped: truncation).
- MODE1 bits BR8, BR0, ALUSAT, TRUNC (mask 0x0000A003) must be 0, otherwise
  unsupported_state before anything else. Every other bit is carried.
- mode1_store_abs / mode1_store write the MODE1 word to DM (dm_store_abs /
  Type 15 dm_store addressing and region rules).

The second, differently written method is tests/v11_second.py (integer
significands, no Fraction).
"""
import math
from fractions import Fraction

import v3_exact as v3
import v5_exact as v5
import v6_exact as v6
import v8_exact as v8
import v9_exact as v9
import v10_exact as v10

Rejected = v3.Rejected
B = v10.B
ALL = v10.ALL                                     # 22-bit status (DOMAIN_V10 section 5)
ALU_ASTAT, MUL_ASTAT = v3.ALU_ASTAT, v3.MUL_ASTAT
M32, SIGN = 0xFFFFFFFF, 0x80000000
NUMBER = v3.UNSUPPORTED                           # "unsupported_number"
STATE = v3.UNSUPPORTED_STATE                      # "unsupported_state"
UNSUPPORTED, BAD_REGISTER, BAD_ADDRESS = "unsupported", "bad_register", "bad_address"

MODE1_DEFAULT = 0x00010000                        # RND32 = 1: the v0.10 behaviour
RND32 = 0x00010000                                # bit 16 (TR Table E-6, UM Table 2-2)
REQUIRED_ZERO = 0x0000A003                        # BR8 (0), BR0 (1), ALUSAT (13), TRUNC (15)
REQUIRED_BITS = {"BR8": 0x00000001, "BR0": 0x00000002, "ALUSAT": 0x00002000, "TRUNC": 0x00008000}
# carried, not interpreted (TR Table E-6 / the 21065L def file names)
CARRIED_BITS = {"SRCU": 1 << 2, "SRD1H": 1 << 3, "SRD1L": 1 << 4, "SRD2H": 1 << 5, "SRD2L": 1 << 6,
                "SRRFH": 1 << 7, "SRRFL": 1 << 10, "NESTM": 1 << 11, "IRPTEN": 1 << 12, "SSE": 1 << 14,
                "CSEL0": 1 << 17, "CSEL1": 1 << 18}
MIN_NORMAL = v3.MIN_NORMAL                        # 2^-126
HALF = Fraction(1, 2)
CONDS = v10.CONDS


class Ambiguous(ValueError):
    """An input the binding documents put in domain but the manuals do not
    settle. Never emitted; reported to the coordinator (oracle/HANDOFF.md)."""


def rnd32_of(mode1):
    return bool(mode1 & RND32)


def check_mode1(mode1):
    """DOMAIN_V11 section 2: the first check of step() and execute()."""
    if not 0 <= mode1 <= M32:
        raise ValueError("mode1 is a 32-bit word")
    if mode1 & REQUIRED_ZERO:
        raise Rejected("mode1_required_zero", STATE)


# ---------------------------------------------------------------- F40 values

def value40(r, x):
    """Exact value of F40(r, x) if it is in N0_40 (+0 with x = 0, or exponent
    1..254); Rejected("operand") otherwise."""
    if not (0 <= r <= M32 and 0 <= x <= 0xFF):
        raise ValueError("register out of range")
    if r == 0 and x == 0:
        return Fraction(0)
    e = (r >> 23) & 0xFF
    if e in (0, 0xFF):                            # -0, exponent 0 with a fraction, Inf/NaN
        raise Rejected("operand")
    sig = (1 << 31) | ((r & 0x7FFFFF) << 8) | x  # 1.31
    v = Fraction(sig) * Fraction(2) ** (e - 127 - 31)
    return -v if r & SIGN else v


def operand(reg, rnd):
    """The value a float op reads: x flushed under RND32 = 1 (UM pp. 2-15, 2-33)."""
    r, x = reg
    return value40(r, 0 if rnd else x)


def kept(reg, rnd):
    """The 40 bits a pass/abs/neg/min/max result keeps from its operand."""
    return (reg[0], 0 if rnd else reg[1])


def precision(rnd):
    return 24 if rnd else 32


def max_finite(p):
    """(2 - 2^(1-p)) * 2^127: binary32 for p = 24, F40 for p = 32."""
    return Fraction((1 << p) - 1) * Fraction(2) ** (128 - p)


def encode(neg, E, n, p):
    """sign, unbiased exponent E, significand n in [2^(p-1), 2^p) -> (r, x)."""
    if not (1 << (p - 1)) <= n < (1 << p) or not -126 <= E <= 127:
        raise AssertionError("encode out of range")
    frac = (n - (1 << (p - 1))) << (32 - p)      # 31-bit fraction field
    r = (SIGN if neg else 0) | ((E + 127) << 23) | (frac >> 8)
    return r, frac & 0xFF


def round_p(e, p):
    """RN (ties to even) of exact e to a p-bit significand, unbounded exponent,
    then the DOMAIN_V3 rejections with p's largest finite value. -> (r, x)."""
    if e == 0:
        raise Rejected("zero")
    a = abs(e)
    if a < MIN_NORMAL:
        raise Rejected("tiny")
    E = v8.exponent(a)
    q = a / Fraction(2) ** (E - (p - 1))         # in [2^(p-1), 2^p)
    n = math.floor(q)
    rem = q - n
    if rem > HALF or (rem == HALF and n % 2 == 1):
        n += 1
    if n == 1 << p:
        n, E = 1 << (p - 1), E + 1
    if E > 127:                                   # |RN(e)| > the largest finite value
        raise Rejected("overflow")
    return encode(e < 0, E, n, p)


def exact40(v):
    """v (2^-126 <= |v| < 2^128) with at most 32 significant bits -> (r, x)."""
    rx = round_p(v, 32)
    if value40(*rx) != v:
        raise AssertionError("value is not exact in 40 bits")
    return rx


def is_tie_p(e, p):
    """e is exactly halfway between two adjacent p-bit significands (generator
    and test statistics only)."""
    if e == 0:
        return False
    a = abs(e)
    E = v8.exponent(a)
    q = a / Fraction(2) ** (E - (p - 1))
    return q - math.floor(q) == HALF


# ---------------------------------------------------------------- status

def alu_float(st, zero, neg, as_=False):
    """Float ALU flags: az, an as given, as for ABS, af = 1, av = ac = ai = 0."""
    setm = B["af"] | (B["az"] if zero else 0) | (B["an"] if neg else 0) | (B["as"] if as_ else 0)
    return v3.upd(st, ALU_ASTAT, setm)


def mul_flags(st, neg):
    return v3.upd(st, MUL_ASTAT, B["mn"] if neg else 0)


def sign_of(reg):
    return bool(reg[0] & SIGN)


def is_zero(reg):
    return reg == (0, 0)


# ---------------------------------------------------------------- float ops
# (operands as (r, x), rnd = RND32 bit, status) -> ((r, x) or None, status)

def mul_f32(a, b, rnd, st):
    va, vb = operand(a, rnd), operand(b, rnd)
    if va == 0 or vb == 0:
        if va < 0 or vb < 0:
            raise Rejected("neg_zero")            # IEEE -0 (DOMAIN_V3 v0.3.1)
        return (0, 0), mul_flags(st, False)
    res = round_p(va * vb, precision(rnd))
    return res, mul_flags(st, sign_of(res))


def add_f32(a, b, rnd, st):
    res = round_p(operand(a, rnd) + operand(b, rnd), precision(rnd))
    return res, alu_float(st, False, sign_of(res))


def sub_f32(a, b, rnd, st):
    res = round_p(operand(a, rnd) - operand(b, rnd), precision(rnd))
    return res, alu_float(st, False, sign_of(res))


def pass_f32(a, rnd, st):
    v = operand(a, rnd)
    return kept(a, rnd), alu_float(st, v == 0, v < 0)


def comp_f32(a, b, rnd, st):
    va, vb = operand(a, rnd), operand(b, rnd)
    return None, alu_float(st, va == vb, va < vb)


def abs_f32(a, rnd, st):
    v = operand(a, rnd)
    r, x = kept(a, rnd)
    res = (r & ~SIGN & M32, x)
    return res, alu_float(st, v == 0, False, v < 0)


def neg_f32(a, rnd, st):
    if operand(a, rnd) == 0:
        raise Rejected("neg_zero")                # the result would be -0
    r, x = kept(a, rnd)
    res = (r ^ SIGN, x)
    return res, alu_float(st, False, sign_of(res))


def min_f32(a, b, rnd, st):
    res = kept(a, rnd) if operand(a, rnd) <= operand(b, rnd) else kept(b, rnd)
    return res, alu_float(st, is_zero(res), sign_of(res))


def max_f32(a, b, rnd, st):
    res = kept(a, rnd) if operand(a, rnd) >= operand(b, rnd) else kept(b, rnd)
    return res, alu_float(st, is_zero(res), sign_of(res))


def _to_fixed(a, s, rnd, st, nearest):
    v = operand(a, rnd) * Fraction(2) ** s
    if v != 0 and not MIN_NORMAL <= abs(v) < v8.TWO31:
        raise Rejected("fix_range")
    if not nearest and -1 < v < 0:
        raise Rejected("trunc_neg")               # DOMAIN_V8 section 4 (HV-truncneg)
    n = v8.rne_int(v) if nearest else v8.rz_int(v)
    if abs(n) >= 1 << 31:
        # O11-1 ruling (DOMAIN_V11 section 3.2): a rounded magnitude of 2^31 or
        # more is unsupported_number even though |v| < 2^31 (RND32 = 0 only).
        raise Rejected("fix_rounded_range")
    r = n & M32
    return (r, 0), alu_float(st, r == 0, bool(r & SIGN))


def fix_f32(a, rnd, st):
    return _to_fixed(a, 0, rnd, st, True)


def trunc_f32(a, rnd, st):
    return _to_fixed(a, 0, rnd, st, False)


def fix_by_f32(a, y, rnd, st):
    return _to_fixed(a, v8.scale(y[0]), rnd, st, True)


def trunc_by_f32(a, y, rnd, st):
    return _to_fixed(a, v8.scale(y[0]), rnd, st, False)


def _to_float(a, s, st):
    """FLOAT rounds to 40 bits regardless of RND32 (TR p. B-41, UM p. 2-15):
    every int32 * 2^s is exact in 40 bits (DOMAIN_V11 section 3.3)."""
    if a[0] == 0:
        return (0, 0), alu_float(st, True, False)
    v = Fraction(v8.s32(a[0])) * Fraction(2) ** s
    if not MIN_NORMAL <= abs(v) < v8.TWO128:
        raise Rejected("float_range")
    return exact40(v), alu_float(st, False, v < 0)


def float_i32(a, rnd, st):
    return _to_float(a, 0, st)


def float_by_i32(a, y, rnd, st):
    return _to_float(a, v8.scale(y[0]), st)


# ---------------------------------------------------------------- multifunction

def _component(tag, fn, args, rnd):
    try:
        return fn(*args, rnd, 0)[0]
    except Rejected as e:
        raise Rejected(f"{tag}:{e.cls}", e.error) from None


def multifunction(op, xm, ym, xa, ya, rnd, st):
    """DOMAIN_V4/V5 with the v0.11 components: every component is checked
    before anything is written. -> ({"m"/"a"/"s": (r, x)}, status)."""
    parts = []
    if op != "addsub_f32":
        parts.append(("m", mul_f32, (xm, ym)))
    if op in ("mf_mul_add", "addsub_f32", "mf_mul_addsub"):
        parts.append(("a", add_f32, (xa, ya)))
    if op == "mf_mul_sub":
        parts.append(("a", sub_f32, (xa, ya)))
    if op in ("addsub_f32", "mf_mul_addsub"):
        parts.append(("s", sub_f32, (xa, ya)))
    out, bad = {}, []
    for tag, fn, args in parts:
        try:
            out[tag] = _component(tag, fn, args, rnd)
        except Rejected as e:
            bad.append(e.cls)
    if bad:
        raise Rejected("+".join(bad))
    if "m" in out:
        st = mul_flags(st, sign_of(out["m"]))
    neg = sign_of(out["a"]) or ("s" in out and sign_of(out["s"]))   # UM p. 2-50: ORed
    return out, alu_float(st, False, neg)


# ---------------------------------------------------------------- op table
# op -> (family, register fields used, source fields read)

V3_OPS = {
    "mul_f32": (("rn", "rx", "ry"), ("rx", "ry")), "add_f32": (("rn", "rx", "ry"), ("rx", "ry")),
    "sub_f32": (("rn", "rx", "ry"), ("rx", "ry")), "pass_f32": (("rn", "rx"), ("rx",)),
    "comp_f32": (("rx", "ry"), ("rx", "ry")), "add_i32": (("rn", "rx", "ry"), ("rx", "ry")),
    "mul_ssfr": (("rn", "rx", "ry"), ("rx", "ry")),
}
MF_OPS = {
    "mf_mul_add": (("rn", "rx", "ry", "ra", "rxa", "rya"), ("rx", "ry", "rxa", "rya")),
    "mf_mul_sub": (("rn", "rx", "ry", "ra", "rxa", "rya"), ("rx", "ry", "rxa", "rya")),
    "addsub_f32": (("ra", "rs", "rxa", "rya"), ("rxa", "rya")),
    "mf_mul_addsub": (("rn", "rx", "ry", "ra", "rs", "rxa", "rya"), ("rx", "ry", "rxa", "rya")),
}
V8_OPS = {op: (used, v8.sources(op)) for op, (used, _) in v8.OPS.items()}
SHIFTER_OPS = v10.OP_NAMES
MEM_OPS = ("dm_load_abs", "dm_store_abs", "load_imm") + v9.OP_NAMES
MODE1_OPS = ("mode1_store_abs", "mode1_store")
FLOAT_OPS = ("mul_f32", "add_f32", "sub_f32", "pass_f32", "comp_f32", "mf_mul_add", "mf_mul_sub", "addsub_f32",
             "mf_mul_addsub", "abs_f32", "neg_f32", "min_f32", "max_f32", "fix_f32", "trunc_f32", "fix_by_f32",
             "trunc_by_f32", "float_i32", "float_by_i32")
FLOAT_FN = {
    "mul_f32": mul_f32, "add_f32": add_f32, "sub_f32": sub_f32, "pass_f32": pass_f32, "comp_f32": comp_f32,
    "abs_f32": abs_f32, "neg_f32": neg_f32, "min_f32": min_f32, "max_f32": max_f32,
    "fix_f32": fix_f32, "trunc_f32": trunc_f32, "fix_by_f32": fix_by_f32, "trunc_by_f32": trunc_by_f32,
    "float_i32": float_i32, "float_by_i32": float_by_i32,
}
OP_NAMES = tuple(V3_OPS) + tuple(MF_OPS) + tuple(V8_OPS) + SHIFTER_OPS + MEM_OPS + MODE1_OPS


def family(op):
    if op in V3_OPS:
        return "v3"
    if op in MF_OPS:
        return "mf"
    if op in V8_OPS:
        return "v8"
    if op in SHIFTER_OPS:
        return "shifter"
    if op in MODE1_OPS:
        return "mode1"
    if op in MEM_OPS:
        return "mem"
    raise ValueError(f"not a v0.11 op: {op}")


def reads(ins):
    """Register indices (<= 15) whose R and X values the op reads, in field order."""
    op = ins["op"]
    fam = family(op)
    if fam == "v3":
        fields = V3_OPS[op][1]
    elif fam == "mf":
        fields = MF_OPS[op][1]
    elif fam == "v8":
        fields = V8_OPS[op][1]
    elif fam == "shifter":
        fields = ("rx",) + (("ry",) if op.endswith("_r") else ()) + (("rn",) if v10.is_or(op) else ())
    elif op in ("dm_store_abs",) or (op in v9.OP_NAMES and v9.OPS[op][1] == "store" and op in v9.DM_OPS):
        fields = ("rn",)
    else:
        fields = ()
    out = []
    for f in fields:
        k = ins[f]
        if k <= 15 and k not in out:
            out.append(k)
    return out


def _mf_registers(op, ins):
    """DOMAIN_V4 banks and V5 distinct destinations -> bad_register."""
    used = MF_OPS[op][0]
    if any(ins[f] > 15 for f in used):
        return False
    if op != "addsub_f32":
        if not (ins["rx"] <= 3 and 4 <= ins["ry"] <= 7 and 8 <= ins["rxa"] <= 11 and 12 <= ins["rya"] <= 15):
            return False
    if op in ("addsub_f32", "mf_mul_addsub") and ins["ra"] == ins["rs"]:
        return False
    return True


def _overlap(op, ins):
    if op == "addsub_f32":
        return "none"
    if ins["rn"] == ins["ra"]:
        return "m=a"
    if op == "mf_mul_addsub" and ins["rn"] == ins["rs"]:
        return "m=s"
    return "none"


# ---------------------------------------------------------------- one instruction

def execute(ins, m):
    """One v0.11 instruction on an explicit state.

    ins: {op, cond, rn, rx, ry, ra, rs, rxa, rya, ireg, mreg, imm, dag};
    m: {mode1, r: idx -> bits, x: idx -> ext (every register the op reads),
        status (22 bits), dag: name -> value, dm: addr -> word, regions}.
    -> {computed, result: {idx: (r, x)}, status, dm_out: {addr: word},
        dag_out: {name: value}} or raise Rejected (.error) / v9.Fail mapped
    to Rejected. Unused fields are ignored (DOMAIN_V8 amendment)."""
    op = ins["op"]
    fam = family(op)
    # 0. DOMAIN_V11 section 2: required-0 MODE1 bits, before anything else
    check_mode1(m["mode1"])
    rnd = rnd32_of(m["mode1"])
    st = m["status"]
    if not 0 <= st <= ALL:
        raise ValueError("status out of range")

    def reg(f):
        k = ins[f]
        return (m["r"][k], m["x"][k])

    none = {"computed": False, "result": {}, "status": st, "dm_out": {}, "dag_out": {}}

    if fam == "shifter":
        r10 = v10.execute({k: ins[k] for k in ("op", "cond", "rn", "rx", "ry", "imm")}, m["r"], st)
        res = {ins["rn"]: (v, 0) for v in r10["result"].values()}
        return dict(none, computed=r10["computed"], result=res, status=r10["status"])

    if fam in ("v3", "v8"):
        used = (V3_OPS if fam == "v3" else V8_OPS)[op][0]
        if any(ins[f] > 15 for f in used):
            raise Rejected("register", BAD_REGISTER)
        if not v6.cond_true(ins["cond"], st):
            return none
        if op in FLOAT_FN:
            srcs = [reg(f) for f in (V3_OPS if fam == "v3" else V8_OPS)[op][1]]
            r, so = FLOAT_FN[op](*srcs, rnd, st)
        else:
            vals = [m["r"][ins[f]] for f in (V3_OPS if fam == "v3" else V8_OPS)[op][1]]
            fn = v3.OPS[op] if fam == "v3" else v8.OPS[op][1]
            if fam == "v3":
                v, so = fn(vals[0], vals[1], st)
            else:
                v, so = fn(*vals, st)
            r = None if v is None else (v, 0)    # fixed-point result: x = 0
        return dict(none, computed=True, result={} if r is None else {ins["rn"]: r}, status=so)

    if fam == "mf":
        if not _mf_registers(op, ins):
            raise Rejected("register", BAD_REGISTER)
        if not v6.cond_true(ins["cond"], st):
            return none
        xm = None if op == "addsub_f32" else reg("rx")
        ym = None if op == "addsub_f32" else reg("ry")
        parts, so = multifunction(op, xm, ym, reg("rxa"), reg("rya"), rnd, st)
        w = v5.written(op, _overlap(op, ins), parts)
        dest = {"m": "rn", "a": "ra", "s": "rs"}
        return dict(none, computed=True, result={ins[dest[k]]: v for k, v in w.items()}, status=so)

    if fam == "mode1":
        if op == "mode1_store_abs":
            a = ins["imm"]
            if 0x10000 <= a <= 0x1FFFF:
                raise ValueError("address in the short-word space (outside the domain)")
            if not v9.writable(a, m["regions"]):
                raise Rejected("address", BAD_ADDRESS)
            return dict(none, computed=True, dm_out={a: m["mode1"]})
        k = ins["ireg"]
        if k > 7:
            raise Rejected("register", BAD_REGISTER)
        a = (m["dag"][f"I{k}"] + ins["imm"]) % (1 << 32)  # Type 15: premodify, I not updated
        if 0x10000 <= a <= 0x1FFFF:
            raise ValueError("computed address in the short-word space (outside the domain)")
        if not v9.writable(a, m["regions"]):
            raise Rejected("address", BAD_ADDRESS)
        return dict(none, computed=True, dm_out={a: m["mode1"]}, dag_out=dict(m["dag"]))

    # memory: DM loads zero-fill x, DM stores write r (x dropped)
    if op == "load_imm":
        if ins["rn"] > 15:
            raise Rejected("register", BAD_REGISTER)
        return dict(none, computed=True, result={ins["rn"]: (ins["imm"], 0)})
    if op in ("dm_load_abs", "dm_store_abs"):
        if ins["rn"] > 15:
            raise Rejected("register", BAD_REGISTER)
        a = ins["imm"]
        if 0x10000 <= a <= 0x1FFFF:
            raise ValueError("address in the short-word space (outside the domain)")
        if op == "dm_load_abs":
            if not v9.readable(a, m["dm"], m["regions"]):
                raise Rejected("address", BAD_ADDRESS)
            return dict(none, computed=True, result={ins["rn"]: (m["dm"][a], 0)})
        if not v9.writable(a, m["regions"]):
            raise Rejected("address", BAD_ADDRESS)
        return dict(none, computed=True, dm_out={a: m["r"][ins["rn"]]})
    vins = {k: ins[k] for k in ("op", "rn", "ireg", "mreg", "imm", "dag")}
    store = v9.OPS[op][1] == "store" and op in v9.DM_OPS
    try:
        out = v9.execute(vins, m["dag"], m["r"].get(ins["rn"]) if store else None, m["dm"], m["regions"])
    except v9.Fail as e:
        raise Rejected(e.rule or "v9", e.status) from None
    res = {int(k[1:]): (v, 0) for k, v in out["result"].items()}
    return dict(none, computed=True, result=res, dm_out=out["dm_out"], dag_out=out["dag_out"])
