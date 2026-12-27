"""Primary model for contract v0.5 (include/lab/DOMAIN_V5.md, D-023).

Builds on the v0.4 primary model (v4_exact). It adds:
- the MUL/ALU same-destination rule (UM p. 2-10 precedence: ALU over
  multiplier) as the `overlap` of a multifunction op and the resulting
  `written` map;
- the 3 V5 kernels, written from the *dataflow and step formulas* of
  integration/kernels/V5-KERNELS.md. clip_hi_pc and repeat_gain_pc are stated
  there to have the dataflow and steps of clip_hi and repeat_gain, so the
  v0.4 functions are reused. The second method (tests/v5_second.py) instead
  interprets the listings, including `JUMP (PC, lbl)`, instruction by
  instruction.
"""
import v3_exact as v3
import v4_exact as v4

Rejected = v3.Rejected
ALL = v3.ALL
OPS = v4.OPS
RESULT_KEYS = v4.RESULT_KEYS

# op -> allowed overlaps. "m=a": rn = ra; "m=s": rn = rs (mf_mul_addsub only).
OVERLAPS = {"mf_mul_add": ("none", "m=a"), "mf_mul_sub": ("none", "m=a"),
            "addsub_f32": ("none",), "mf_mul_addsub": ("none", "m=a", "m=s")}


def written(op, overlap, result):
    """Per destination register, the component that reached it after
    precedence (DOMAIN_V5 section 2). The product is always computed and
    checked (it is in `result`); with an overlap the register holds the ALU
    component, so "m" is absent."""
    if overlap not in OVERLAPS[op]:
        raise ValueError(f"{op}: overlap {overlap!r} not allowed")
    if overlap == "none":
        return dict(result)
    return {k: v for k, v in result.items() if k != "m"}


def op5(op, overlap, xm, ym, xa, ya, st):
    """-> (result, written, status) or raise Rejected. The status and the
    domain do not depend on the overlap."""
    r, so = OPS[op](xm, ym, xa, ya, st)
    return r, written(op, overlap, r), so


# ---------------------------------------------------------------- kernels

def k_mf_overlap(i, st):
    # 1. F8 = F0 * F4, F8 = F8 + F12: (p1 = a*b || s1 = x + y), F8 <- s1.
    r1, st = v4._mf("mf1", v4.mf_mul_add, i["a"], i["b"], i["x"], i["y"], st)
    s1 = written("mf_mul_add", "m=a", r1)["a"]
    # 2. F9 = F0 * F4, F10 = F8 + F12, F9 = F8 - F12:
    #    (p2 = a*b || t = s1 + y || d = s1 - y), F10 <- t, F9 <- d.
    r2, st = v4._mf("mf2", v4.mf_mul_addsub, i["a"], i["b"], s1, i["y"], st)
    w2 = written("mf_mul_addsub", "m=s", r2)
    return {"s1": s1, "d": w2["s"]}, {}, 9, st, {"t": w2["a"]}


KERNELS = {
    "clip_hi_pc": (("x", "lim"), ("out",), (), v4.k_clip_hi),
    "repeat_gain_pc": (("x", "g", "n"), ("out",), (), v4.k_repeat_gain),
    "mf_overlap": (("a", "b", "x", "y"), ("s1", "d"), (), k_mf_overlap),
}


def run_kernel(name, inputs):
    """-> dict(out, state, steps, st0, st1, info) or raise Rejected. As
    v4_exact.run_kernel: runs both start statuses and asserts that domain,
    data and steps do not depend on them."""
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
