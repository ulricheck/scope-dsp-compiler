"""Primary model for contract v0.9 (include/lab/DOMAIN_V9.md, D-029).

Sources: DOMAIN_V9.md and integration/kernels/V9-KERNELS.md only (and,
through DOMAIN_V9, the v0.2/v0.3 memory and float rules). Nothing in
machine/, decoder/, research/g21k/ or the lab assembler was read.

- `execute(row)`: one v0.9 DAG1 move (Types 3, 4, 14, 15, 17) on an explicit
  state (the used I/M/L/B registers, the R value of a store, dm, regions)
  in the DOMAIN_V9 section 4 order: field checks (unsupported),
  bad_register, unsupported_state (section 3 rules in the order listed
  there), bad_address. The circular update is the UM 4-10 two-branch rule
  with exact integers.
- The 3 V9 kernels, written from the *dataflow* prose of V9-KERNELS.md,
  with the rejection PC of each domain check taken from the listing. The
  second method (tests/v9_second.py) parses and executes the listings.
"""
import v3_exact as v3
import v4_exact as v4

Rejected = v3.Rejected
ALL = v3.ALL
UNSUPPORTED = "unsupported"
BAD_REGISTER = "bad_register"
BAD_ADDRESS = "bad_address"
UNSUPPORTED_STATE = "unsupported_state"
M32 = 0xFFFFFFFF
TWO32 = 1 << 32
L_MAX = (1 << 31) - 1                             # UM 4-2
SHORT_FIRST, SHORT_LAST = 0x10000, 0x1FFFF        # excluded from the domain (section 3)


def s32(x):
    return x - TWO32 if x & 0x80000000 else x


def sext6(f):
    return f - 64 if f & 0x20 else f


class Fail(Exception):
    """A v0.9 op error: status, and the section 3 rule for unsupported_state."""

    def __init__(self, status, rule=None):
        super().__init__(status if rule is None else f"{status} ({rule})")
        self.status, self.rule = status, rule


# ---------------------------------------------------------------- op table
# op -> (kind, access, mode)
#   kind: "t3" (rn, ireg, mreg), "t4" (rn, ireg, imm6), "t15" (rn, ireg, imm32),
#         "dimm" / "dabs" (dag, ireg, imm)
#   access: "load", "store", or None (dag_load_imm)
#   mode: "post", "pre", or None
OPS = {
    "dm_load_post": ("t3", "load", "post"), "dm_store_post": ("t3", "store", "post"),
    "dm_load_pre": ("t3", "load", "pre"), "dm_store_pre": ("t3", "store", "pre"),
    "dm_load_post6": ("t4", "load", "post"), "dm_store_post6": ("t4", "store", "post"),
    "dm_load_pre6": ("t4", "load", "pre"), "dm_store_pre6": ("t4", "store", "pre"),
    "dm_load": ("t15", "load", "pre"), "dm_store": ("t15", "store", "pre"),
    "dag_load_imm": ("dimm", None, None),
    "dag_load_abs": ("dabs", "load", None), "dag_store_abs": ("dabs", "store", None),
}
OP_NAMES = tuple(OPS)
DM_OPS = tuple(o for o, (k, _, _) in OPS.items() if k in ("t3", "t4", "t15"))
DAG_OPS = ("dag_load_imm", "dag_load_abs", "dag_store_abs")
DAGS = ("i", "m", "l", "b")


def dag_keys(op, ireg, mreg, dag):
    """The DAG register names a row lists (in this order), for valid indices."""
    kind = OPS[op][0]
    if ireg > 7:
        return []
    if kind == "t3":
        return [f"I{ireg}"] + ([f"M{mreg}"] if mreg <= 7 else []) + [f"L{ireg}", f"B{ireg}"]
    if kind in ("t4", "t15"):
        return [f"I{ireg}", f"L{ireg}", f"B{ireg}"]
    return [f"I{ireg}", f"M{ireg}", f"L{ireg}", f"B{ireg}"]


def readable(a, dm, regions):
    return any(r["first"] <= a <= r["last"] and r["readable"] for r in regions) and a in dm


def writable(a, regions):
    return any(r["first"] <= a <= r["last"] and r["writable"] for r in regions)


def circular(i, m, b, ln):
    """UM 4-10, exact integers, inside the section 3 domain."""
    if m >= 0:
        return i + m if i + m < b + ln else i + m - ln
    return i + m if i + m >= b else i + m + ln


def execute(ins, dag, rval, dm, regions):
    """ins: {op, rn, ireg, mreg, imm, dag}; dag: name -> value (the keys of
    dag_keys); rval: R[rn] for a store; dm: addr -> value; regions: list of
    {first, last, readable, writable}.
    -> {address, dag_out, result, dm_out}, or raise Fail."""
    op = ins["op"]
    kind, access, mode = OPS[op]
    rn, a, b, imm = ins["rn"], ins["ireg"], ins["mreg"], ins["imm"]
    # 1. field checks
    if kind == "t4" and imm >= 64:
        raise Fail(UNSUPPORTED)
    if kind in ("dimm", "dabs") and ins["dag"] not in DAGS:
        raise Fail(UNSUPPORTED)
    # 2. bad_register
    if kind in ("t3", "t4", "t15") and rn > 15:
        raise Fail(BAD_REGISTER)
    if a > 7 or (kind == "t3" and b > 7):
        raise Fail(BAD_REGISTER)
    out = dict(dag)
    if kind == "dabs" and SHORT_FIRST <= imm <= SHORT_LAST:
        raise ValueError("address in the short-word space (outside the domain)")
    if kind in ("dimm", "dabs"):
        reg = f"{ins['dag'].upper()}{a}"
        if kind == "dimm" or access == "load":
            if kind == "dabs":
                if not readable(imm, dm, regions):
                    raise Fail(BAD_ADDRESS)
                v = dm[imm]
            else:
                v = imm
            out[reg] = v
            if ins["dag"] == "b":
                out[f"I{a}"] = v                  # loading B also loads I (UM 4-11/4-12)
            return {"address": None if kind == "dimm" else imm, "dag_out": out, "result": {}, "dm_out": {}}
        if not writable(imm, regions):
            raise Fail(BAD_ADDRESS)
        return {"address": imm, "dag_out": out, "result": {}, "dm_out": {imm: dag[reg]}}
    i, ln, base = dag[f"I{a}"], dag[f"L{a}"], dag[f"B{a}"]
    mod = s32(dag[f"M{b}"]) if kind == "t3" else (sext6(imm) if kind == "t4" else imm)
    # 4. unsupported_state (section 3, in the listed order)
    if mode == "pre":
        addr = (i + mod) % TWO32
        new_i = i
    else:
        if a == 7:
            raise Fail(UNSUPPORTED_STATE, "i7_post")
        if kind == "t4" and ln != 0:
            raise Fail(UNSUPPORTED_STATE, "imm6_circular")
        addr = i
        if ln == 0:
            new_i = (i + mod) % TWO32
        else:
            if ln > L_MAX:
                raise Fail(UNSUPPORTED_STATE, "l_max")
            if base + ln > TWO32:
                raise Fail(UNSUPPORTED_STATE, "b_plus_l")
            if not base <= i < base + ln:
                raise Fail(UNSUPPORTED_STATE, "i_outside")
            if not abs(mod) < ln:
                raise Fail(UNSUPPORTED_STATE, "m_range")
            new_i = circular(i, mod, base, ln)
    if SHORT_FIRST <= addr <= SHORT_LAST:
        raise ValueError("computed address in the short-word space (outside the domain)")
    # 5. bad_address; the I update and the access happen together
    if access == "load":
        if not readable(addr, dm, regions):
            raise Fail(BAD_ADDRESS)
        result, dm_out = {f"R{rn}": dm[addr]}, {}
    else:
        if not writable(addr, regions):
            raise Fail(BAD_ADDRESS)
        result, dm_out = {}, {addr: rval}
    out[f"I{a}"] = new_i
    return {"address": addr, "dag_out": out, "result": result, "dm_out": dm_out}


# ---------------------------------------------------------------- kernels
# fn(inputs, st, i7) -> (out, state, steps, st, info, max_depth, max_loops);
# raises Rejected with .pc set (the address of the rejecting instruction).

ENTRY = 0x9000
REGION = (0xC000, 0xC3FF)
X_IN, Y_OUT = 0xC100, 0xC104


def reject(pc, cls, error):
    e = Rejected(cls, error)
    e.pc = pc
    return e


def _num(pc, name, fn, *args):
    try:
        return v4._op(name, fn, *args)
    except Rejected as e:
        e.pc = pc
        raise


def init_words(i7, slots):
    """Addresses that hold a value before the run: the sync input at
    C100 + I7 and every param and state word."""
    return {X_IN + i7} | set(slots)


def in_buffer(p, base):
    return base <= p < base + 4


def k_delay4(i, st, i7):
    p, buf = i["p"], list(i["buf"])
    init = init_words(i7, [0xC210] + [0xC220 + k for k in range(4)])
    if not (REGION[0] <= p <= REGION[1] and p in init):   # R1 = DM(M1, I0) at 0x9006
        raise reject(ENTRY + 6, "delay4:load", BAD_ADDRESS)
    if not in_buffer(p, 0xC220):                          # DM(I0, M0) = R0 at 0x9007
        raise reject(ENTRY + 7, "delay4:circular", UNSUPPORTED_STATE)
    k = p - 0xC220
    out = buf[k]
    buf[k] = i["x"]
    p_new = circular(p, 1, 0xC220, 4)
    return {"out": out}, {"p": p_new, "buf": buf}, 13, st, {}, 0, 0


def k_fir4(i, st, i7):
    h, hist = i["h"], list(i["hist"])
    if not in_buffer(h, 0xC230):                          # DM(I2, M0) = R0 at 0x9008
        raise reject(ENTRY + 8, "fir4:circular", UNSUPPORTED_STATE)
    hist[h - 0xC230] = i["x"]
    ptr = circular(h, 1, 0xC230, 4)                       # now the oldest sample
    acc = 0                                               # R8 = 0
    for j in range(4):
        s = hist[ptr - 0xC230]
        ptr = circular(ptr, 1, 0xC230, 4)
        prod, st = _num(ENTRY + 12, f"p{j}", v3.mul_f32, s, i["c"][j], st)    # F3 = F1 * F2
        acc, st = _num(ENTRY + 13, f"y{j}", v3.add_f32, acc, prod, st)       # F8 = F8 + F3
    return {"y": acc}, {"h": ptr, "hist": hist}, 31, st, {}, 1, 1


def k_echo4(i, st, i7):
    p, buf = i["p"], list(i["buf"])
    if not in_buffer(p, 0xC240):                          # DM(I3, M3) = R0 at 0x9008
        raise reject(ENTRY + 8, "echo4:circular", UNSUPPORTED_STATE)
    buf[p - 0xC240] = i["x"]
    p1 = circular(p, -1, 0xC240, 4)
    a = buf[p1 - 0xC240]
    i4 = circular(p1, 3, 0xC240, 4)
    b = buf[i4 - 0xC240]
    i4 = circular(i4, 3, 0xC240, 4)
    t1, st = _num(ENTRY + 16, "ag", v3.mul_f32, a, i["g"], st)
    t2, st = _num(ENTRY + 17, "bk", v3.mul_f32, b, i["k"], st)
    out, st = _num(ENTRY + 18, "out", v3.add_f32, t1, t2, st)
    return {"out": out, "q": i4, "l": 4, "m": M32}, {"p": p1, "buf": buf}, 26, st, {}, 0, 0


# name -> (input slots, output slots, state slots, list slots, fn)
KERNELS = {
    "delay4": (("x", "p", "buf"), ("out",), ("p", "buf"), ("buf",), k_delay4),
    "fir4": (("x", "h", "hist", "c"), ("y",), ("h", "hist"), ("hist", "c"), k_fir4),
    "echo4": (("x", "p", "buf", "g", "k"), ("out", "q", "l", "m"), ("p", "buf"), ("buf",), k_echo4),
}
STEPS = {"delay4": 13, "fir4": 31, "echo4": 26}


def run_kernel(name, inputs):
    """-> dict(out, state, steps, st0, st1, info, max_depth, max_loops) or
    raise Rejected (with .pc). I7 in {0, 1} x start status {00000, 7ffff};
    the domain, the data, the PC and the depths must not depend on them."""
    slots, outs, states, _, fn = KERNELS[name]
    if tuple(inputs) != slots:
        raise ValueError(f"{name}: slots {tuple(inputs)} != {slots}")
    res, errs = [], []
    for i7 in (0, 1):
        for st0 in (0, ALL):
            try:
                res.append(fn(inputs, st0, i7))
            except Rejected as e:
                errs.append(e)
    if errs:
        keys = {(e.error, e.cls, e.pc) for e in errs}
        if len(errs) != 4 or len(keys) != 1:
            raise AssertionError(f"{name}: domain depends on I7 or the initial status")
        raise errs[0]
    sts = [r[3] for r in res]
    if any(r[:3] + r[4:] != res[0][:3] + res[0][4:] for r in res):
        raise AssertionError(f"{name}: data depends on I7 or the initial status")
    if (sts[0], sts[1]) != (sts[2], sts[3]):
        raise AssertionError(f"{name}: status depends on I7")
    o, s, n, _, info, d, lp = res[0]
    if tuple(o) != outs or tuple(s) != states:
        raise AssertionError(f"{name}: slot layout")
    return {"out": o, "state": s, "steps": n, "st0": sts[0], "st1": sts[1], "info": info,
            "max_depth": d, "max_loops": lp}
