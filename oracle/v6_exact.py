"""Primary model for contract v0.6 (include/lab/DOMAIN_V6.md, D-024).

Builds on v5_exact (and through it v4_exact / v3_exact). It adds:
- `compute`: the COMPUTE field of Types 9 and 11 as the standalone op
  (DOMAIN_V6 section 2), with the v0.5 written map for multifunction;
- `execute`: one branch op (call, call_pc, rts, jump_pc6, call_pc6) on an
  explicit state, in the DOMAIN_V6 section 3 order of checks, followed by the
  step() bookkeeping (pc, pending slots);
- the 4 V6 kernels, written from the *dataflow and step formulas* of
  integration/kernels/V6-KERNELS.md. The second method (tests/v6_second.py)
  instead parses and interprets the listings with an explicit PC stack.
"""
import v3_exact as v3
import v5_exact as v5

Rejected = v3.Rejected
ALL, B = v3.ALL, v3.B
UNSUPPORTED_STATE = v3.UNSUPPORTED_STATE
BAD_SEQUENCE = "bad_sequence"
ADDR = 1 << 24
STACK_MAX = 28                                    # DOMAIN_V6 section 3 (UM p. 3-24)

CONDS = ("always", "eq", "ne", "lt", "ge", "le", "gt")
BRANCH_OPS = ("rts", "jump_pc6", "call_pc6", "call", "call_pc")
COMPUTE_BRANCHES = ("rts", "jump_pc6", "call_pc6")
# cop -> the Instruction fields it uses (contract_v6.hpp / contract_v3.hpp)
COP_FIELDS = {
    "mul_f32": ("rn", "rx", "ry"), "mul_ssfr": ("rn", "rx", "ry"), "add_f32": ("rn", "rx", "ry"),
    "sub_f32": ("rn", "rx", "ry"), "pass_f32": ("rn", "rx"), "comp_f32": ("rx", "ry"),
    "add_i32": ("rn", "rx", "ry"),
    "mf_mul_add": ("rn", "rx", "ry", "ra", "rxa", "rya"), "mf_mul_sub": ("rn", "rx", "ry", "ra", "rxa", "rya"),
    "addsub_f32": ("ra", "rs", "rxa", "rya"),
    "mf_mul_addsub": ("rn", "rx", "ry", "ra", "rs", "rxa", "rya"),
}
COPS = tuple(COP_FIELDS)
SOURCES = ("rx", "ry", "rxa", "rya")


def s6(imm):
    return imm - 64 if imm & 0x20 else imm


def s24(imm):
    return imm - ADDR if imm & 0x800000 else imm


def cond_true(cond, st):
    """v0.3 conditions with the D-020 unsupported_state cases (DOMAIN_V3)."""
    if cond == "always":
        return True
    az, an = bool(st & B["az"]), bool(st & B["an"])
    if cond in ("eq", "ne"):
        return az if cond == "eq" else not az
    if (az and an) or (not st & B["af"] and st & B["av"]):
        raise Rejected("cond", UNSUPPORTED_STATE)
    return {"lt": an, "ge": not an, "le": an or az, "gt": not (an or az)}[cond]


# ---------------------------------------------------------------- compute

def compute(cop, regs, rv, st):
    """cop with its register fields `regs` on register values `rv`
    (index -> bits). -> (result, written, status) or raise Rejected.
    result/written are keyed by component: "r" for the single-result ops
    ({} for comp_f32), "m"/"a"/"s" for multifunction (v0.5 written map)."""
    if tuple(regs) != COP_FIELDS[cop]:
        raise ValueError(f"{cop}: fields {tuple(regs)}")
    if cop in v5.OPS:
        ov = "m=a" if regs.get("rn") == regs["ra"] else "m=s" if regs.get("rn") == regs.get("rs") else "none"
        xm = None if cop == "addsub_f32" else rv[regs["rx"]]
        ym = None if cop == "addsub_f32" else rv[regs["ry"]]
        r, w, so = v5.op5(cop, ov, xm, ym, rv[regs["rxa"]], rv[regs["rya"]], st)
        return dict(r), dict(w), so
    x = rv[regs["rx"]]
    y = rv[regs["ry"]] if "ry" in regs else None
    r, so = v3.OPS[cop](x, y, st)
    res = {} if cop == "comp_f32" else {"r": r}
    return res, dict(res), so


def check_form(ins):
    """The in-scope combinations of DOMAIN_V6 section 2 (rows never carry
    the unsupported ones)."""
    op, c, e, cop = ins["op"], ins["cond"], ins["else"], ins["cop"]
    if op not in BRANCH_OPS or c not in CONDS:
        raise ValueError(ins)
    if op not in COMPUTE_BRANCHES and (cop != "nop" or e):
        raise ValueError(f"{op} has no compute")
    if e and (c == "always" or cop == "nop"):
        raise ValueError("ELSE needs a condition and a compute")
    if not e and cop != "nop" and c != "always":
        raise ValueError("conditional branch + parallel compute is unsupported (HV-par)")


# ---------------------------------------------------------------- one branch

def execute(ins, m):
    """ins: {op, cond, delayed, else, cop, imm, regs}; m: {pc, status,
    stack (list, top last), slots, target, r (index -> bits)}.
    -> outcome {taken, computed, result, written, status, stack, next} or
    raise Rejected. step() bookkeeping is included in `next`."""
    check_form(ins)
    p = m["pc"]
    # 1. any branch op in a delay slot
    if m["slots"]:
        raise Rejected("slot", BAD_SEQUENCE)
    # 2. condition on the status before the instruction
    taken = cond_true(ins["cond"], m["status"])
    # 3. the compute: parallel (no ELSE, TRUE) or ELSE with a false condition
    if ins["cop"] == "nop":
        computed = False
    elif ins["else"]:
        computed = not taken
    else:
        computed = True
    st = m["status"]
    result, written = None, {}
    if computed:
        result, written, st = compute(ins["cop"], ins["regs"], m["r"], st)
    stack = list(m["stack"])
    nxt = {"pc": p + 1, "slots": 0, "target": None}
    # 4. a taken branch: range, then stack
    if taken:
        op, delayed = ins["op"], ins["delayed"]
        if op == "rts":
            if not stack:
                raise Rejected("stack_empty", UNSUPPORTED_STATE)
            target = stack[-1]
        elif op == "call":
            target = ins["imm"]
        elif op == "call_pc":
            target = p + s24(ins["imm"])
        else:
            target = p + s6(ins["imm"])
        ret = p + (3 if delayed else 1)
        if not 0 <= target < ADDR:
            raise Rejected("target_range", UNSUPPORTED_STATE)
        if op.startswith("call"):
            if not 0 <= ret < ADDR:
                raise Rejected("return_range", UNSUPPORTED_STATE)
            if len(stack) >= STACK_MAX:
                raise Rejected("stack_full", UNSUPPORTED_STATE)
        # 5. commit: compute (above), then push/pop and pc or pending state
        if op == "rts":
            stack.pop()
        elif op.startswith("call"):
            stack.append(ret)
        if delayed:
            nxt = {"pc": p + 1, "slots": 2, "target": target}
        else:
            nxt = {"pc": target, "slots": 0, "target": None}
    return {"taken": taken, "computed": computed, "result": result, "written": written,
            "status": st, "stack": stack, "next": nxt}


# ---------------------------------------------------------------- kernels
# (inputs slot -> bits, st) -> (out, state, steps, st, info, max_depth)

_op, _mf = v5.v4._op, v5.v4._mf


def _gt(st):
    return cond_true("gt", st)


def k_call_gain(i, st):
    y, st = _op("y", v3.mul_f32, i["x"], i["g"], st)
    return {"out": y}, {}, 9, st, {}, 1


def k_nest_db(i, st):
    t, st = _op("t", v3.mul_f32, i["x"], i["g"], st)          # delay slot 1
    f3, st = _op("pass", v3.pass_f32, i["c"], st)              # delay slot 2: F3 = c
    u, st = _op("u", v3.add_f32, t, f3, st)                    # Type 9 call, parallel compute
    _, st = _op("comp", v3.comp_f32, u, f3, st)
    if _gt(st):                                                # conditional RTS taken
        w, steps, taken = u, 16, True
    else:                                                      # ELSE F0 = PASS F3, then RTS
        w, st = _op("pass2", v3.pass_f32, f3, st)
        steps, taken = 17, False
    v, st = _op("v", v3.mul_f32, w, i["g"], st)                # RTS (DB), parallel compute
    return {"out": v}, {}, steps, st, {"taken": taken}, 2


def k_loop6(i, st):
    n = v3.sx.to_signed(i["n"])
    if not 1 <= n <= 8:
        raise ValueError("loop6: the kernel input domain is 1 <= int(n) <= 8")
    y, cnt = i["x"], i["n"]
    for k in range(1, n + 1):
        y, st = _op(f"y{k}", v3.mul_f32, y, i["g"], st)
        cnt, st = v3.add_i32(cnt, 0xFFFFFFFF, st)
    y, st = _op("else", v3.add_f32, y, i["g"], st)            # last pass: NE false, ELSE compute
    return {"out": y}, {}, 4 + 3 * n + 4, st, {"n": n}, 0


def k_cond_call(i, st):
    _, st = _op("comp", v3.comp_f32, i["x"], i["lim"], st)
    if _gt(st):
        o, st = _op("pass", v3.pass_f32, i["lim"], st)        # Type 9 jump, parallel compute
        return {"out": o}, {}, 14, st, {"taken": True}, 1
    return {"out": i["x"]}, {}, 10, st, {"taken": False}, 0


KERNELS = {
    "call_gain": (("x", "g"), ("out",), (), k_call_gain),
    "nest_db": (("x", "g", "c"), ("out",), (), k_nest_db),
    "loop6": (("x", "g", "n"), ("out",), (), k_loop6),
    "cond_call": (("x", "lim"), ("out",), (), k_cond_call),
}


def run_kernel(name, inputs):
    """-> dict(out, state, steps, st0, st1, info, max_depth) or raise
    Rejected. As v5_exact.run_kernel: both start statuses, and the domain,
    data, steps and depth must not depend on them."""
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
    (o0, s0, n0, st_a, i0, d0), (o1, s1, n1, st_b, i1, d1) = res
    if (o0, s0, n0, i0, d0) != (o1, s1, n1, i1, d1):
        raise AssertionError(f"{name}: data depends on the initial status")
    if tuple(o0) != outs or tuple(s0) != states:
        raise AssertionError(f"{name}: slot layout")
    return {"out": o0, "state": s0, "steps": n0, "st0": st_a, "st1": st_b, "info": i0, "max_depth": d0}
