"""Primary model for contract v0.10 (include/lab/DOMAIN_V10.md, D-030).

The shifter on 32-bit unsigned words with integer masks:
- `operand`: the count / position / field spec of an op (DOMAIN_V10 sections
  1 and 3) or raise Rejected (unsupported_number);
- `shifter`: the value and the sv/sz/ss flags of one in-domain op (section 4);
- `execute`: one shifter instruction in the DOMAIN_V8 section 5 order
  (fields -> bad_register -> condition with its unsupported_state cases ->
  unsupported_number);
- the 3 V10 kernels (shifts, fields, bits), written from the *dataflow* of
  integration/kernels/V10-KERNELS.md, with the rejection PC of each check.
  The second method (tests/v10_second.py) parses and runs the listings.

Status masks are 22 bits: bits 0-18 as v3_exact.FLAGS, then sv (19),
sz (20), ss (21) (DOMAIN_V10 section 5).
"""
import v3_exact as v3
import v6_exact as v6
import v8_exact as v8

Rejected = v3.Rejected
B = dict(v3.B)
B.update(sv=1 << 19, sz=1 << 20, ss=1 << 21)
ALL = (1 << 22) - 1                               # 0x3fffff
SHF = B["sv"] | B["sz"] | B["ss"]
M32, SIGN = 0xFFFFFFFF, 0x80000000
NUMBER = v3.UNSUPPORTED                           # "unsupported_number"
UNSUPPORTED = "unsupported"
BAD_REGISTER = "bad_register"
UNSUPPORTED_STATE = v3.UNSUPPORTED_STATE
CONDS = ("always", "eq", "ne", "lt", "ge", "le", "gt")

SHIFT_OPS = ("lshift", "ashift", "rot", "or_lshift", "or_ashift")
BIT_OPS = ("bclr", "bset", "btgl", "btst")
FIELD_OPS = ("fdep", "fdep_se", "or_fdep", "or_fdep_se", "fext", "fext_se")
BASES = SHIFT_OPS + BIT_OPS + FIELD_OPS
OP_NAMES = tuple(f"{b}_{f}" for f in ("r", "i") for b in BASES)


def fmt_status(st):
    if not 0 <= st <= ALL:
        raise ValueError("status out of range")
    return f"{st:06x}"


def s32(x):
    return x - (1 << 32) if x & SIGN else x


def s8(x):
    return x - 256 if x & 0x80 else x


def base_of(op):
    return op[:-2]


def kind_of(op):
    b = base_of(op)
    return "shift" if b in SHIFT_OPS else "bit" if b in BIT_OPS else "field"


def is_or(op):
    return base_of(op).startswith("or_")


def used_fields(op):
    """Register fields the op reads or writes (DOMAIN_V10 section 1)."""
    f = () if base_of(op) == "btst" else ("rn",)
    return f + (("rx", "ry") if op.endswith("_r") else ("rx",))


# ---------------------------------------------------------------- operands

def data8(imm):
    """n = s8(DATA) of a Type 6 shift/bit op (DATAEX checked by `execute`)."""
    return s8(imm & 0xFF)


def dataex_ok(imm):
    """O10-1: DATAEX = imm[11:8] is the sign extension of imm[7]."""
    return imm >> 8 == (0xF if imm & 0x80 else 0)


def operand(op, y, imm):
    """-> n (shift), p (bit) or (bit6, len6) (field); raise Rejected."""
    k = kind_of(op)
    if k == "field":
        if op.endswith("_r"):
            if y >> 12:
                raise Rejected("spec_high")
            spec = y
        else:
            spec = imm
        bit6, len6 = spec & 0x3F, (spec >> 6) & 0x3F
        if len6 < 1:
            raise Rejected("len0")
        if bit6 + len6 > 32:
            raise Rejected("field_width")
        return bit6, len6
    v = s32(y) if op.endswith("_r") else data8(imm)
    if k == "shift":
        if not -31 <= v <= 31:
            raise Rejected("count")
        return v
    if not 0 <= v <= 127:
        raise Rejected("position")
    return v


# ---------------------------------------------------------------- values

def lshift(x, n):
    return (x << n) & M32 if n >= 0 else x >> -n


def ashift(x, n):
    return (x << n) & M32 if n >= 0 else (s32(x) >> -n) & M32


def rot(x, n):
    k = n % 32
    return ((x << k) | (x >> (32 - k))) & M32 if k else x


def mask(n):
    return (1 << n) - 1


def fdep(x, bit6, len6, se):
    f = x & mask(len6)
    r = f << bit6
    if se and f >> (len6 - 1) & 1:
        r |= M32 & ~mask(bit6 + len6)
    return r


def fext(x, bit6, len6, se):
    r = (x >> bit6) & mask(len6)
    if se and r >> (len6 - 1) & 1:
        r |= M32 & ~mask(len6)
    return r


def shifter(op, x, z, arg):
    """-> (result or None for btst, sv, sz). z is the old R[rn] (OR forms)."""
    b = base_of(op)
    if b in SHIFT_OPS:
        core = b[3:] if b.startswith("or_") else b
        v = {"lshift": lshift, "ashift": ashift, "rot": rot}[core](x, arg)
        r = (z | v) if b.startswith("or_") else v
        sv = core != "rot" and arg > 0              # TR B-65/B-67 (HYP, HV-shsv); rot: 0
        return r, sv, r == 0                        # sz of the OR forms: final R[rn] (HYP, HV-orsz)
    if b in BIT_OPS:
        p = arg
        sv = p > 31
        if b == "btst":
            return None, sv, p > 31 or not x >> p & 1
        if p > 31:
            r = x                                    # "no bits are cleared/set/toggled"
        else:
            r = {"bclr": x & ~(1 << p) & M32, "bset": x | 1 << p, "btgl": x ^ 1 << p}[b]
        return r, sv, r == 0
    bit6, len6 = arg
    core = b[3:] if b.startswith("or_") else b
    se = core.endswith("_se")
    if core.startswith("fdep"):
        v = fdep(x, bit6, len6, se)
    else:
        v = fext(x, bit6, len6, se)
    r = (z | v) if b.startswith("or_") else v
    return r, False, r == 0


def shf_status(st, sv, sz):
    """Only sz, sv and ss change; ss = 0 (DOMAIN_V10 section 4)."""
    return (st & ~SHF) | (B["sv"] if sv else 0) | (B["sz"] if sz else 0)


def apply(op, x, z, y, imm, st):
    """In-domain value path: -> (result or None, status)."""
    r, sv, sz = shifter(op, x, z, operand(op, y, imm))
    return r, shf_status(st, sv, sz)


# ---------------------------------------------------------------- one instruction

def execute(ins, regs, st):
    """ins: {op, cond, rn, rx, ry, imm}; regs: index -> bits of every register
    the op reads; st: 22-bit status. -> {computed, result, status} or raise
    Rejected. Unused fields are ignored."""
    op = ins["op"]
    if op not in OP_NAMES or ins["cond"] not in CONDS:
        raise ValueError(f"not a v0.10 shifter op: {op} {ins['cond']}")
    # 1. field checks (execute level, O9-1 precedent): imm of an _i op < 4096
    if op.endswith("_i") and ins["imm"] >= 4096:
        raise Rejected("imm12", UNSUPPORTED)
    # ... and (O10-1) for the data8 _i ops, DATAEX = sext(imm[7])
    if op.endswith("_i") and kind_of(op) != "field" and not dataex_ok(ins["imm"]):
        raise Rejected("dataex", UNSUPPORTED)
    # 2. bad_register
    if any(ins[f] > 15 for f in used_fields(op)):
        raise Rejected("register", BAD_REGISTER)
    # 3./4. bad_sequence: n/a; the condition and its unsupported_state cases
    if not v6.cond_true(ins["cond"], st & v3.ALL):
        return {"computed": False, "result": {}, "status": st}
    # 5. the numeric domain, then the value
    x = regs[ins["rx"]]
    y = regs[ins["ry"]] if op.endswith("_r") else 0
    z = regs[ins["rn"]] if is_or(op) else 0
    r, so = apply(op, x, z, y, ins["imm"], st)
    return {"computed": True, "result": {} if r is None else {f"R{ins['rn']}": r}, "status": so}


# ---------------------------------------------------------------- kernels

ENTRY = 0x9000


def reject(pc, cls, error=NUMBER):
    e = Rejected(cls, error)
    e.pc = pc
    return e


def _sh(op, x, arg, st, z=0, pc=None):
    """One kernel shifter op on an immediate or register operand."""
    if op.endswith("_i"):
        if kind_of(op) == "field":
            imm, y = arg[0] | arg[1] << 6, 0
        else:
            imm, y = arg & 0xFFF, 0
    else:
        imm, y = 0, arg
    try:
        return apply(op, x, z, y, imm, st)
    except Rejected as e:
        raise reject(pc, e.cls) from None


def k_shifts(i, st):
    x, n = i["x"], i["n"]
    if not -31 <= s32(n) <= 31:
        raise reject(ENTRY + 2, "count")            # R2 = LSHIFT R0 BY R1
    a, st = _sh("lshift_r", x, n, st)
    b, st = _sh("ashift_r", x, n, st)
    c, st = _sh("rot_r", x, n, st)
    d, st = _sh("lshift_i", x, -16, st)
    d, st = _sh("or_lshift_i", x, 16, st, z=d)      # swaps the 16-bit halves
    t, st = _sh("ashift_i", b, -4, st)
    f, st = v8.xor_i32(a, c, st)                    # ALU flags (DOMAIN_V8)
    e, st = _sh("or_ashift_i", f, 1, st, z=t)
    return {"a": a, "b": b, "c": c, "d": d, "e": e, "f": f}, 19, st


def k_fields(i, st):
    x, s = i["x"], i["s"]
    if s >> 12 or (s >> 6) & 0x3F < 1 or (s & 0x3F) + ((s >> 6) & 0x3F) > 32:
        raise reject(ENTRY + 2, "spec")             # R2 = FEXT R0 BY R1
    p, st = _sh("fext_r", x, s, st)
    r3, st = _sh("fext_i", x, (8, 8), st)
    r4, st = _sh("fext_se_i", x, (24, 8), st)
    q, st = _sh("fdep_i", r3, (0, 8), st)
    q, st = _sh("or_fdep_i", r4, (16, 8), st, z=q)
    r, st = _sh("fdep_se_r", r4, s, st)
    t = 0                                           # R8 = 0: load_imm, status unchanged
    t, st = _sh("or_fdep_se_i", p, (4, 12), st, z=t)
    return {"p": p, "q": q, "r": r, "t": t}, 17, st


def k_bits(i, st):
    x, k, s = i["x"], i["k"], i["s"]
    if not 0 <= s32(k) <= 127:
        raise reject(ENTRY + 3, "position")         # R2 = BSET R0 BY R1
    g, st = _sh("bset_r", x, k, st)
    h, st = _sh("bclr_i", g, 3, st)
    u, st = _sh("btgl_r", h, k, st)
    _, st = _sh("btst_i", u, 31, st)
    _, st = v8.pass_i32(x, st)                      # AN = x[31]
    if v6.cond_true("lt", st & v3.ALL):             # jump taken, ELSE compute skipped
        v, st = _sh("lshift_i", x, -1, st)          # bits_neg
    else:
        if not -31 <= s32(s) <= 31:
            raise reject(ENTRY + 8, "count")        # the Type 9 ELSE ashift
        v, st = _sh("ashift_r", x, s, st)
    return {"g": g, "h": h, "u": u, "v": v}, 17, st


# name -> (input slots, outputs, function)
KERNELS = {
    "shifts": (("x", "n"), ("a", "b", "c", "d", "e", "f"), k_shifts),
    "fields": (("x", "s"), ("p", "q", "r", "t"), k_fields),
    "bits": (("x", "k", "s"), ("g", "h", "u", "v"), k_bits),
}
START = (0, ALL)


def run_kernel(name, inputs):
    """-> dict(out, steps, st0, st1) for the start statuses 000000 and 3fffff,
    or raise Rejected (with .pc). The dataflow does not read I7 (the sync
    slots are at +I7 for both input and output)."""
    slots, outs, fn = KERNELS[name]
    if tuple(inputs) != slots:
        raise ValueError(f"{name}: slots {tuple(inputs)} != {slots}")
    res, errs = [], []
    for st0 in START:
        try:
            res.append(fn(inputs, st0))
        except Rejected as e:
            errs.append(e)
    if errs:
        if len(errs) != 2 or (errs[0].error, errs[0].pc) != (errs[1].error, errs[1].pc):
            raise AssertionError(f"{name}: domain depends on the start status")
        raise errs[0]
    (o0, n0, a), (o1, n1, b) = res
    if (o0, n0) != (o1, n1) or tuple(o0) != outs:
        raise AssertionError(f"{name}: data depends on the start status")
    return {"out": o0, "steps": n0, "st0": a, "st1": b}
