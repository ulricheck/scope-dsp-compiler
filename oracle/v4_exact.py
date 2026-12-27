"""Primary model for contract v0.4 (include/lab/DOMAIN_V4.md, D-022).

The component operations are the v0.3.1 primary model (v3_exact: Fraction
values, RN to binary32, status bit masks). This module adds the four float
multifunction forms and the 8 V4 kernels, written from the *dataflow and step
formulas* of integration/kernels/V4-KERNELS.md. The second method
(tests/v4_second.py) instead interprets the listings instruction by
instruction with an independent float/status implementation.
"""
import v3_exact as v3

UNSUPPORTED = v3.UNSUPPORTED
Rejected = v3.Rejected
B, ALL, ALU_ASTAT, MUL_ASTAT = v3.B, v3.ALL, v3.ALU_ASTAT, v3.MUL_ASTAT
ONE = v3.ONE


# ---------------------------------------------------------------- multifunction

def _component(tag, fn, *args):
    """Run one component on a dummy status; rejections carry '<tag>:<class>'."""
    try:
        r, _ = fn(*args, 0)
    except Rejected as e:
        raise Rejected(f"{tag}:{e.cls}", e.error) from None
    return r


def _check_all(parts):
    """All operands are read first, every component is checked, then results
    are written (DOMAIN_V4: no partial result). Rejected lists every failing
    component, '+'-joined, in m, a, s order."""
    out, bad = {}, []
    for tag, fn, args in parts:
        try:
            out[tag] = _component(tag, fn, *args)
        except Rejected as e:
            bad.append(e.cls)
    if bad:
        raise Rejected("+".join(bad))
    return out


def _sign(bits):
    return bits >> 31


def _mul_flags(st, m):
    return v3.upd(st, MUL_ASTAT, B["mn"] if _sign(m) else 0)


def _alu_flags(st, neg):
    return v3.upd(st, ALU_ASTAT, B["af"] | (B["an"] if neg else 0))


def mf_mul_add(xm, ym, xa, ya, st):
    r = _check_all((("m", v3.mul_f32, (xm, ym)), ("a", v3.add_f32, (xa, ya))))
    return r, _alu_flags(_mul_flags(st, r["m"]), _sign(r["a"]))


def mf_mul_sub(xm, ym, xa, ya, st):
    r = _check_all((("m", v3.mul_f32, (xm, ym)), ("a", v3.sub_f32, (xa, ya))))
    return r, _alu_flags(_mul_flags(st, r["m"]), _sign(r["a"]))


def addsub_f32(xm, ym, xa, ya, st):
    if xm is not None or ym is not None:
        raise ValueError("addsub_f32 has no multiplier operands")
    r = _check_all((("a", v3.add_f32, (xa, ya)), ("s", v3.sub_f32, (xa, ya))))
    return r, _alu_flags(st, _sign(r["a"]) | _sign(r["s"]))        # UM p.2-50: ORed


def mf_mul_addsub(xm, ym, xa, ya, st):
    r = _check_all((("m", v3.mul_f32, (xm, ym)), ("a", v3.add_f32, (xa, ya)),
                    ("s", v3.sub_f32, (xa, ya))))
    return r, _alu_flags(_mul_flags(st, r["m"]), _sign(r["a"]) | _sign(r["s"]))


OPS = {"mf_mul_add": mf_mul_add, "mf_mul_sub": mf_mul_sub,
       "addsub_f32": addsub_f32, "mf_mul_addsub": mf_mul_addsub}
RESULT_KEYS = {"mf_mul_add": ("m", "a"), "mf_mul_sub": ("m", "a"),
               "addsub_f32": ("a", "s"), "mf_mul_addsub": ("m", "a", "s")}


# ---------------------------------------------------------------- kernels
# Each kernel function: (inputs dict slot->bits, st) -> (out dict, state dict,
# steps, st, info). info records the branch outcome / loop count for coverage
# and is not emitted. Rejected classes are prefixed with the dataflow name of
# the failing value.

def _op(name, fn, *args):
    try:
        return fn(*args)
    except Rejected as e:
        raise Rejected(f"{name}:{e.cls}", e.error) from None


def _mf(name, fn, *args):
    try:
        return fn(*args)
    except Rejected as e:
        raise Rejected(f"{name}[{e.cls}]", e.error) from None


def _mac3(i, st, alu):
    p1, st = _op("p1", v3.mul_f32, i["a"], i["b"], st)
    r, st = _mf("mf", alu, i["c"], i["d"], p1, i["e"], st)       # (p2 = c*d || t = p1 op e)
    o, st = _op("o", v3.add_f32, r["a"], r["m"], st)              # o = t + p2
    return {"out": o}, {}, 11, st, {}


def k_mf_mac3(i, st):
    return _mac3(i, st, mf_mul_add)


def k_mf_mac3_sub(i, st):
    return _mac3(i, st, mf_mul_sub)


def k_midside(i, st):
    r, st = _mf("mf", addsub_f32, None, None, i["l"], i["r"], st)
    return {"mid": r["a"], "side": r["s"]}, {}, 6, st, {}


def k_ms_gain(i, st):
    r, st = _mf("mf", mf_mul_addsub, i["x"], i["g"], i["l"], i["r"], st)
    return {"mid": r["a"], "side": r["s"], "y": r["m"]}, {}, 9, st, {}


def _cond(st, which):
    """v0.3 conditions with the unsupported_state cases (DOMAIN_V3)."""
    az, an = bool(st & B["az"]), bool(st & B["an"])
    if which in ("EQ", "NE"):
        return az if which == "EQ" else not az
    if (az and an) or (not st & B["af"] and st & B["av"]):
        raise Rejected("cond", v3.UNSUPPORTED_STATE)
    return {"LT": an, "GE": not an, "LE": an or az, "GT": not (an or az)}[which]


def k_clip_hi(i, st):
    _, st = _op("comp", v3.comp_f32, i["x"], i["lim"], st)
    if _cond(st, "LE"):                       # taken, nondelayed: PASS suppressed
        return {"out": i["x"]}, {}, 8, st, {"taken": True}
    o, st = _op("pass", v3.pass_f32, i["lim"], st)
    return {"out": o}, {}, 9, st, {"taken": False}


def k_clip_lo_gain(i, st):
    _, st = _op("comp", v3.comp_f32, i["x"], i["floor"], st)
    if _cond(st, "GE"):                       # taken, delayed: slots run, PASS skipped
        v, steps, taken = i["x"], 10, True
    else:
        v, st = _op("pass", v3.pass_f32, i["floor"], st)
        steps, taken = 11, False
    o, st = _op("o", v3.mul_f32, v, i["h"], st)
    return {"out": o}, {}, steps, st, {"taken": taken}


def k_repeat_gain(i, st):
    n = v3.sx.to_signed(i["n"])
    if not 1 <= n <= 8:
        raise ValueError("repeat_gain: the kernel input domain is 1 <= int(n) <= 8")
    y, cnt = i["x"], i["n"]
    for k in range(1, n + 1):
        cnt, st = v3.add_i32(cnt, 0xFFFFFFFF, st)
        y, st = _op(f"y{k}", v3.mul_f32, y, i["g"], st)
    return {"out": y}, {}, 4 + 4 * n + 3, st, {"n": n}


def k_phase_wrap(i, st):
    s, st = _op("s", v3.add_f32, i["phase"], i["dp"], st)
    _, st = _op("comp", v3.comp_f32, s, ONE, st)            # R3 = 1.0 (load_imm)
    if _cond(st, "LT"):                       # taken, nondelayed: subtraction suppressed
        o, steps, taken = s, 9, True
    else:
        o, st = _op("t", v3.sub_f32, s, ONE, st)
        steps, taken = 10, False
    return {"out": o}, {"phase": o}, steps, st, {"taken": taken}


# name -> (input slots in V4-KERNELS.md order, out slots, state slots, function)
KERNELS = {
    "mf_mac3": (("a", "b", "c", "d", "e"), ("out",), (), k_mf_mac3),
    "mf_mac3_sub": (("a", "b", "c", "d", "e"), ("out",), (), k_mf_mac3_sub),
    "midside": (("l", "r"), ("mid", "side"), (), k_midside),
    "ms_gain": (("l", "r", "x", "g"), ("mid", "side", "y"), (), k_ms_gain),
    "clip_hi": (("x", "lim"), ("out",), (), k_clip_hi),
    "clip_lo_gain": (("x", "floor", "h"), ("out",), (), k_clip_lo_gain),
    "repeat_gain": (("x", "g", "n"), ("out",), (), k_repeat_gain),
    "phase_wrap": (("phase", "dp"), ("out",), ("phase",), k_phase_wrap),
}


def run_kernel(name, inputs):
    """-> dict(out, state, steps, st0, st1, info) or raise Rejected.

    The domain, data, steps and branch outcome must not depend on the start
    status (every condition reads flags written earlier in the kernel); this
    is asserted.
    """
    slots, outs, states, fn = KERNELS[name]
    if tuple(inputs) != slots:
        raise ValueError(f"{name}: slots {tuple(inputs)} != {slots}")
    res, errs = [], []
    for st0 in (0, ALL):
        try:
            res.append(fn(inputs, st0))
        except Rejected as e:
            errs.append(e)
    if errs:
        if len(errs) != 2 or (errs[0].error, errs[0].cls) != (errs[1].error, errs[1].cls):
            raise AssertionError(f"{name}: domain depends on the initial status")
        raise errs[0]
    (o0, s0, n0, st_a, i0), (o1, s1, n1, st_b, i1) = res
    if (o0, s0, n0, i0) != (o1, s1, n1, i1):
        raise AssertionError(f"{name}: data depends on the initial status")
    if tuple(o0) != outs or tuple(s0) != states:
        raise AssertionError(f"{name}: slot layout")
    return {"out": o0, "state": s0, "steps": n0, "st0": st_a, "st1": st_b, "info": i0}
