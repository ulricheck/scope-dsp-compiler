"""Primary model for contract v0.12 (include/lab/DOMAIN_V12.md, D-039).

The v0.11 state model (oracle/v11_exact.py) plus `unknown`: a 22-bit mask in
Status order with the same layout as `status`. unknown bit f = 1 means the
value of flag f is not known; status bit f is then 0 (canonical form).

- Conditions (section 1): every assignment of the unknown az/an/af/av is
  evaluated with the DOMAIN_V3 rules (v6.cond_true, including its
  unsupported_state checks). One common supported outcome is used; anything
  else is unsupported_state, at the condition's place in the error order.
- Flag writes: each op family writes a fixed group (ALU ASTAT, MUL ASTAT, the
  shifter flags). A known write clears unknown; the lifted cases of section 3
  write some flags unknown. Sticky flags OR in their contribution: an unknown
  contribution leaves a known 1 alone and otherwise makes the flag unknown; a
  known 0 changes nothing; a known 1 gives a known 1 (ruling O12-2).
- Carry ops with ac unknown, when they execute: unsupported_state (O12-1).
  Non-canonical input: unsupported_state right after the MODE1 check (A12-1).
- Lifted domains L1-L10 (section 2/3); every other v0.11 rule unchanged, so
  every "not lifted" case is rejected exactly as v0.11 rejects it.

Exact integers and fractions.Fraction only. Nothing in machine/ or
integration/ code was read. Readings and open points: oracle/ORACLE.md,
"Contract v0.12".
"""
import itertools
import math
from fractions import Fraction

import v11_exact as v11

v3, v5, v6, v8, v9, v10 = v11.v3, v11.v5, v11.v6, v11.v8, v11.v9, v11.v10
Rejected = v11.Rejected
B = v11.B
ALL = v11.ALL
ALU_ASTAT, MUL_ASTAT = v11.ALU_ASTAT, v11.MUL_ASTAT
SHF = v10.SHF
M32, SIGN, TWO32 = 0xFFFFFFFF, 0x80000000, 1 << 32
TWO31 = 1 << 31
NUMBER, STATE = v11.NUMBER, v11.STATE
UNSUPPORTED, BAD_REGISTER, BAD_ADDRESS = v11.UNSUPPORTED, v11.BAD_REGISTER, v11.BAD_ADDRESS

# Status field names in Status order (DOMAIN_V12 section 4)
FLAG_NAMES = ("az", "av", "an", "ac", "as", "ai", "af", "mn", "mv", "mu", "mi",
              "aus", "avs", "aos", "ais", "mos", "mvs", "mus", "mis", "sv", "sz", "ss")
assert FLAG_NAMES == v3.FLAGS + ("sv", "sz", "ss") and all(B[f] == 1 << i for i, f in enumerate(FLAG_NAMES))
STICKY = 0
for _f in ("aus", "avs", "aos", "ais", "mos", "mvs", "mus", "mis"):
    STICKY |= B[_f]
COND_FLAGS = ("az", "an", "af", "av")             # the flags a condition reads (DOMAIN_V12 section 1)
CONDS = v11.CONDS
CARRY_OPS = v8.CARRY_OPS                          # add_ci_i32, sub_ci_i32 read AC as the carry in


class Ambiguous(v11.Ambiguous):
    """An input on which DOMAIN_V12 does not settle the outcome (oracle/ORACLE.md,
    "Contract v0.12", open points). Never emitted as a row."""


def names(mask):
    return [f for f in FLAG_NAMES if mask & B[f]]


def mask_of(seq):
    m = 0
    for f in seq:
        if f not in B:
            raise ValueError(f"not a Status field: {f}")
        m |= B[f]
    return m


def check_canonical(st, unk):
    if not (0 <= st <= ALL and 0 <= unk <= ALL):
        raise ValueError("status/unknown out of range")
    if st & unk:
        raise ValueError("non-canonical state: a flag is both set and unknown (DOMAIN_V12 section 1)")


# ---------------------------------------------------------------- conditions

def cond_true(cond, st, unk):
    """DOMAIN_V12 section 1 over DOMAIN_V3 'Conditions'."""
    if cond not in CONDS:
        raise ValueError(f"condition {cond}")
    if cond == "always":
        return True
    free = [f for f in COND_FLAGS if unk & B[f]]
    outcomes = set()
    for bits in itertools.product((0, 1), repeat=len(free)):
        s = st
        for f, b in zip(free, bits):
            s |= B[f] if b else 0
        try:
            outcomes.add(v6.cond_true(cond, s & v3.ALL))
        except Rejected:
            outcomes.add("unsupported_state")
    if len(outcomes) == 1 and "unsupported_state" not in outcomes:
        return outcomes.pop()
    raise Rejected("cond_unknown" if len(outcomes) > 1 else "cond", STATE)


# ---------------------------------------------------------------- status merge

def merge(st, unk, st_new, written, unk_w=0, stk_u=0):
    """Combine the v0.11-style status st_new (computed from the canonical st,
    unknown flags read as 0) with the unknown rules.
    written: the non-sticky flags the op writes (its flag group);
    unk_w: those of them written as unknown; stk_u: sticky flags with an
    unknown contribution. -> (status, unknown), canonical."""
    if written & STICKY or unk_w & ~written or stk_u & ~STICKY:
        raise AssertionError("flag groups")
    keep = ~written & ~STICKY & ALL
    if (st_new ^ st) & keep:
        raise AssertionError("an unwritten flag changed")
    if st & STICKY & ~st_new:
        raise AssertionError("a sticky flag was cleared")
    known = written & ~unk_w
    out_st = (st & ~written) | (st_new & known)
    out_unk = (unk & ~written) | unk_w
    contrib = st_new & STICKY & ~st                   # known 1 contributions
    out_st |= contrib                                 # O12-2: a known 1 is a known 1 whatever the old state
    out_unk &= ~contrib
    for f in names(stk_u):
        if not out_st & B[f]:                         # known 1 stays; otherwise unknown
            out_unk |= B[f]
    out_st &= ~unk_w
    if out_st & out_unk:
        raise AssertionError("non-canonical result")
    return out_st, out_unk


# ---------------------------------------------------------------- float ops
# (operands (r, x), rnd, canonical st) -> ((r, x) or None, st_new, unk_w, stk_u)

def mul_f32(a, b, rnd, st):
    va, vb = v11.operand(a, rnd), v11.operand(b, rnd)
    if va == 0 or vb == 0:
        if va < 0 or vb < 0:
            if rnd:
                raise Rejected("neg_zero")            # L7 is RND32 = 0 only
            # L7: exactly one operand negative, the other +0 -> -0; mn unknown
            return (SIGN, 0), v11.mul_flags(st, False), B["mn"], 0
        return (0, 0), v11.mul_flags(st, False), 0, 0
    res = v11.round_p(va * vb, v11.precision(rnd))
    return res, v11.mul_flags(st, v11.sign_of(res)), 0, 0


def _sum(e, rnd, st):
    if e == 0 and not rnd:
        # L6: an exact zero sum is +0; az = 1, an = 0, af = 1 (HYP, HV-zsum)
        return (0, 0), v11.alu_float(st, True, False), 0, 0
    res = v11.round_p(e, v11.precision(rnd))
    return res, v11.alu_float(st, False, v11.sign_of(res)), 0, 0


def add_f32(a, b, rnd, st):
    return _sum(v11.operand(a, rnd) + v11.operand(b, rnd), rnd, st)


def sub_f32(a, b, rnd, st):
    return _sum(v11.operand(a, rnd) - v11.operand(b, rnd), rnd, st)


def _to_fixed(a, s, rnd, st, nearest):
    v = v11.operand(a, rnd) * Fraction(2) ** s
    if v != 0 and not (v11.MIN_NORMAL <= abs(v) <= TWO31):
        raise Rejected("fix_range")                    # |v| > 2^31 is not lifted (L4)
    if not nearest and -1 < v < 0:
        # L5: TRUNC of -1 < v < 0 is 0 (V8 section 4 flags on r = 0)
        return (0, 0), v11.alu_float(st, True, False), 0, 0
    n = v8.rne_int(v) if nearest else v8.rz_int(v)
    if abs(n) > TWO31:
        raise AssertionError("|v| <= 2^31 bounds the rounded integer")
    if n == TWO31:
        # L4: +2^31 -> 0xFFFFFFFF; az = 0, af = 1, ac = as = 0; an, av, ai unknown (D12-1);
        # avs, ais unknown unless 1
        return (M32, 0), v11.alu_float(st, False, False), B["an"] | B["av"] | B["ai"], B["avs"] | B["ais"]
    if n == -TWO31:
        # L4: -2^31 -> 0x80000000; an = 1; av, ai unknown; avs, ais unknown unless 1
        return (SIGN, 0), v11.alu_float(st, False, True), B["av"] | B["ai"], B["avs"] | B["ais"]
    r = n & M32
    return (r, 0), v11.alu_float(st, r == 0, bool(r & SIGN)), 0, 0


def fix_f32(a, rnd, st):
    return _to_fixed(a, 0, rnd, st, True)


def trunc_f32(a, rnd, st):
    return _to_fixed(a, 0, rnd, st, False)


def fix_by_f32(a, y, rnd, st):
    return _to_fixed(a, v8.scale(y[0]), rnd, st, True)


def trunc_by_f32(a, y, rnd, st):
    return _to_fixed(a, v8.scale(y[0]), rnd, st, False)


def _plain(fn):
    def g(*args):
        res, so = fn(*args)
        return res, so, 0, 0
    return g


FLOAT_FN = {op: _plain(fn) for op, fn in v11.FLOAT_FN.items()}
FLOAT_FN.update(mul_f32=mul_f32, add_f32=add_f32, sub_f32=sub_f32, fix_f32=fix_f32, trunc_f32=trunc_f32,
                fix_by_f32=fix_by_f32, trunc_by_f32=trunc_by_f32)


def written_group(op):
    """The non-sticky flags an op writes (DOMAIN_V3/V4/V8/V10 status tables)."""
    fam = v11.family(op)
    if op in ("mul_f32", "mul_ssfr"):
        return MUL_ASTAT
    if fam in ("v3", "v8"):
        return ALU_ASTAT
    if fam == "mf":
        return ALU_ASTAT if op == "addsub_f32" else ALU_ASTAT | MUL_ASTAT
    if fam == "shifter":
        return SHF
    return 0


# ---------------------------------------------------------------- multifunction

def multifunction(op, xm, ym, xa, ya, rnd, st, overlap):
    """DOMAIN_V4/V5 with the v0.12 components (L6, L7, L8). Every component is
    checked before anything is written.
    -> ({"m"/"a"/"s": (r, x)}, st_new, unk_w, stk_u); "m" is absent when the
    product is discarded under L8."""
    discarded = overlap != "none"
    out, bad = {}, []
    unk_w = stk_u = 0
    mul_state = None                                   # "known" (with sign), "neg_zero", "discarded"
    if op != "addsub_f32":
        try:
            res, _, uw, _ = mul_f32(xm, ym, rnd, 0)
            out["m"] = res
            mul_state = "neg_zero" if uw else "known"
        except Rejected as e:
            if discarded and not rnd and e.cls == "overflow":
                mul_state = "discarded"                # L8: rejected only by rule 4, product discarded
            else:
                bad.append(f"m:{e.cls}")
    alu = []
    if op in ("mf_mul_add", "addsub_f32", "mf_mul_addsub"):
        alu.append(("a", add_f32))
    if op == "mf_mul_sub":
        alu.append(("a", sub_f32))
    if op in ("addsub_f32", "mf_mul_addsub"):
        alu.append(("s", sub_f32))
    for tag, fn in alu:
        try:
            out[tag] = fn(xa, ya, rnd, 0)[0]
        except Rejected as e:
            bad.append(f"{tag}:{e.cls}")
    if bad:
        raise Rejected("+".join(bad))
    if mul_state == "known":
        st = v11.mul_flags(st, v11.sign_of(out["m"]))
    elif mul_state == "neg_zero":
        st = v11.mul_flags(st, False)
        unk_w |= B["mn"]
    elif mul_state == "discarded":
        st = v11.mul_flags(st, False)
        unk_w |= MUL_ASTAT
        stk_u |= B["mvs"] | B["mus"] | B["mis"]
    # ALU flags: the two ALU results' flags are ORed (DOMAIN_V4, UM p. 2-50)
    neg = v11.sign_of(out["a"]) or ("s" in out and v11.sign_of(out["s"]))
    zero = v11.is_zero(out["a"]) or ("s" in out and v11.is_zero(out["s"]))
    return out, v11.alu_float(st, zero, neg), unk_w, stk_u


# ---------------------------------------------------------------- shifter

LIFT_SHIFT = ("lshift_r", "ashift_r", "rot_r", "or_lshift_r", "or_ashift_r")          # L1
LIFT_BIT = ("bclr_r", "bset_r", "btgl_r")                                             # L2
LIFT_FIELD = ("fdep_r", "fdep_se_r", "or_fdep_r", "or_fdep_se_r", "fext_r", "fext_se_r")  # L3
LIFTED_SHIFTER = LIFT_SHIFT + LIFT_BIT + LIFT_FIELD


def in_v10_domain(op, y, imm=0):
    try:
        v10.operand(op, y, imm)
        return True
    except Rejected:
        return False


def sext(v, w):
    """Sign-extend the w-bit value v to 32 bits."""
    return (v | (M32 & ~v10.mask(w))) if w < 32 and v >> (w - 1) & 1 else v


def shift_l1(op, x, z, n):
    """L1 values for |n| >= 32 (n = s32(y))."""
    b = v10.base_of(op)
    core = b[3:] if b.startswith("or_") else b
    if core == "lshift":
        v = 0
    elif core == "ashift":
        v = 0 if n >= 32 else (M32 if x & SIGN else 0)
    else:
        v = v10.rot(x, n)                             # n mod 32, the mathematical modulus
    return (z | v) if b.startswith("or_") else v


def field_l3(op, x, z, y):
    """L3 values for every y."""
    b = v10.base_of(op)
    core = b[3:] if b.startswith("or_") else b
    bit6, len6 = y & 0x3F, (y >> 6) & 0x3F
    w = min(len6, 32)
    if w == 0 or bit6 >= 32:
        v = 0
    else:
        f = x & v10.mask(w)
        if core == "fdep":
            v = (f << bit6) & M32
        elif core == "fdep_se":
            v = (sext(f, w) << bit6) & M32
        else:
            k = min(w, 32 - bit6)
            v = (x >> bit6) & v10.mask(k)
            if core == "fext_se" and k == w and w < 32:
                v = sext(v, w)
    return (z | v) if b.startswith("or_") else v


def shifter_value(op, x, z, y, imm, st):
    """-> (result or None, st_new, unk_w) for one in-domain shifter op."""
    if op in LIFTED_SHIFTER and not in_v10_domain(op, y):
        if op in LIFT_SHIFT:
            n = v10.s32(y)
            r = shift_l1(op, x, z, n)
            sv_unknown = v10.base_of(op) not in ("rot",)
        elif op in LIFT_BIT:
            r = x                                     # p outside 0..31: no bit changes
            p = v10.s32(y)
            if 32 <= p <= 127:
                raise AssertionError("inside the V10 domain")
            sv_unknown = True
        else:
            r = field_l3(op, x, z, y)
            sv_unknown = True
        so = v10.shf_status(st, False, r == 0)
        return r, so, B["sv"] if sv_unknown else 0
    r, so = v10.apply(op, x, z, y, imm, st)
    return r, so, 0


def shifter_execute(ins, m, st, unk):
    op = ins["op"]
    if op not in v10.OP_NAMES or ins["cond"] not in CONDS:
        raise ValueError(f"not a shifter op: {op} {ins['cond']}")
    if op.endswith("_i") and ins["imm"] >= 4096:
        raise Rejected("imm12", UNSUPPORTED)
    if op.endswith("_i") and v10.kind_of(op) != "field" and not v10.dataex_ok(ins["imm"]):
        raise Rejected("dataex", UNSUPPORTED)
    if any(ins[f] > 15 for f in v10.used_fields(op)):
        raise Rejected("register", BAD_REGISTER)
    if not cond_true(ins["cond"], st, unk):
        return None
    x = m["r"][ins["rx"]]
    y = m["r"][ins["ry"]] if op.endswith("_r") else 0
    z = m["r"][ins["rn"]] if v10.is_or(op) else 0
    r, so, uw = shifter_value(op, x, z, y, ins["imm"], st)
    return ({} if r is None else {ins["rn"]: (r, 0)}), so, uw, 0


# ---------------------------------------------------------------- DAG postmodify (L9, L10)

def mem_execute(ins, m):
    """v0.9 DM moves with L9 (Type 3 M = L) and L10 (Type 4 circular)."""
    op = ins["op"]
    kind, access, mode = v9.OPS[op]
    if not (kind in ("t3", "t4") and mode == "post"):
        return v9.execute(ins, m["dag"], m["r"].get(ins["rn"]) if access == "store" else None, m["dm"],
                          m["regions"])
    rn, a, bm, imm = ins["rn"], ins["ireg"], ins["mreg"], ins["imm"]
    if kind == "t4" and imm >= 64:
        raise v9.Fail(UNSUPPORTED)
    if rn > 15 or a > 7 or (kind == "t3" and bm > 7):
        raise v9.Fail(BAD_REGISTER)
    if a == 7:
        raise v9.Fail(STATE, "i7_post")               # not lifted (HV-cb7)
    dag = m["dag"]
    i, ln, base = dag[f"I{a}"], dag[f"L{a}"], dag[f"B{a}"]
    mod = v9.s32(dag[f"M{bm}"]) if kind == "t3" else v9.sext6(imm)
    addr = i
    if ln == 0:
        new_i = (i + mod) % TWO32
    else:
        if ln > v9.L_MAX:
            raise v9.Fail(STATE, "l_max")
        if base + ln > TWO32:
            raise v9.Fail(STATE, "b_plus_l")
        if not base <= i < base + ln:
            raise v9.Fail(STATE, "i_outside")
        if not (abs(mod) < ln or (kind == "t3" and mod == ln)):   # L9: M = L (Type 3); M = -L not lifted
            raise v9.Fail(STATE, "m_range")
        new_i = v9.circular(i, mod, base, ln)
    if v9.SHORT_FIRST <= addr <= v9.SHORT_LAST:
        raise ValueError("computed address in the short-word space (outside the domain)")
    if access == "load":
        if not v9.readable(addr, m["dm"], m["regions"]):
            raise v9.Fail(BAD_ADDRESS)
        result, dm_out = {f"R{rn}": m["dm"][addr]}, {}
    else:
        if not v9.writable(addr, m["regions"]):
            raise v9.Fail(BAD_ADDRESS)
        result, dm_out = {}, {addr: m["r"][rn]}
    out = dict(dag)
    out[f"I{a}"] = new_i
    return {"address": addr, "dag_out": out, "result": result, "dm_out": dm_out}


# ---------------------------------------------------------------- one instruction

def execute(ins, m):
    """One v0.12 instruction on an explicit state.

    ins: as v11_exact.execute; m: as v11_exact.execute plus `unknown` (22-bit
    mask, default 0). -> {computed, result: {idx: (r, x)}, status, unknown,
    dm_out, dag_out} or raise Rejected / Ambiguous."""
    op = ins["op"]
    fam = v11.family(op)
    v11.check_mode1(m["mode1"])
    rnd = v11.rnd32_of(m["mode1"])
    st, unk = m["status"], m.get("unknown", 0)
    if not (0 <= st <= ALL and 0 <= unk <= ALL):
        raise ValueError("status/unknown out of range")
    if st & unk:
        raise Rejected("non_canonical", STATE)        # ruling A12-1, right after the MODE1 check

    def reg(f):
        k = ins[f]
        return (m["r"][k], m["x"][k])

    none = {"computed": False, "result": {}, "status": st, "unknown": unk, "dm_out": {}, "dag_out": {}}

    def done(result, st_new, uw=0, su=0, **kw):
        so, uo = merge(st, unk, st_new, written_group(op), uw, su)
        return dict(none, computed=True, result=result, status=so, unknown=uo, **kw)

    if fam == "shifter":
        r = shifter_execute(ins, m, st, unk)
        return none if r is None else done(*r)

    if fam in ("v3", "v8"):
        table = v11.V3_OPS if fam == "v3" else v11.V8_OPS
        if any(ins[f] > 15 for f in table[op][0]):
            raise Rejected("register", BAD_REGISTER)
        if not cond_true(ins["cond"], st, unk):
            return none
        if op in FLOAT_FN:
            r, so, uw, su = FLOAT_FN[op](*[reg(f) for f in table[op][1]], rnd, st)
        else:
            if op in CARRY_OPS and unk & B["ac"]:
                raise Rejected("carry_unknown", STATE)    # ruling O12-1
            vals = [m["r"][ins[f]] for f in table[op][1]]
            fn = v3.OPS[op] if fam == "v3" else v8.OPS[op][1]
            v, so = fn(vals[0], vals[1], st) if fam == "v3" else fn(*vals, st)
            r, uw, su = (None if v is None else (v, 0)), 0, 0
        return done({} if r is None else {ins["rn"]: r}, so, uw, su)

    if fam == "mf":
        if not v11._mf_registers(op, ins):
            raise Rejected("register", BAD_REGISTER)
        if not cond_true(ins["cond"], st, unk):
            return none
        ov = v11._overlap(op, ins)
        xm = None if op == "addsub_f32" else reg("rx")
        ym = None if op == "addsub_f32" else reg("ry")
        parts, so, uw, su = multifunction(op, xm, ym, reg("rxa"), reg("rya"), rnd, st, ov)
        if ov != "none":
            parts = {k: v for k, v in parts.items() if k != "m"}
        w = v5.written(op, ov, parts)
        dest = {"m": "rn", "a": "ra", "s": "rs"}
        return done({ins[dest[k]]: v for k, v in w.items()}, so, uw, su)

    if fam == "mode1" or op in ("load_imm", "dm_load_abs", "dm_store_abs"):
        out = v11.execute(ins, dict(m, status=st))
        return dict(out, unknown=unk)

    vins = {k: ins[k] for k in ("op", "rn", "ireg", "mreg", "imm", "dag")}
    try:
        out = mem_execute(vins, m)
    except v9.Fail as e:
        raise Rejected(e.rule or "v9", e.status) from None
    res = {int(k[1:]): (v, 0) for k, v in out["result"].items()}
    return dict(none, computed=True, result=res, dm_out=out["dm_out"], dag_out=out["dag_out"])
