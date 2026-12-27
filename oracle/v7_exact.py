"""Primary model for contract v0.7 (include/lab/DOMAIN_V7.md, D-025).

Builds on v6_exact (and through it v5/v4/v3_exact). It adds:
- `execute_do`: one DO UNTIL LCE (do_lce, do_lce_r) on an explicit state, in
  the DOMAIN_V7 section 2 order (field checks, bad_sequence, domain checks),
  then the push and the step() bookkeeping;
- `step_end`: the loop test of DOMAIN_V7 section 3 after an instruction at
  the innermost loop end;
- the 4 V7 kernels, written from the *dataflow and step formulas* of
  integration/kernels/V7-KERNELS.md. The second method (tests/v7_second.py)
  instead parses and interprets the listings with explicit PC and loop
  stacks.
"""
import v3_exact as v3
import v4_exact as v4
import v6_exact as v6

Rejected = v3.Rejected
ALL = v3.ALL
UNSUPPORTED = "unsupported"
UNSUPPORTED_STATE = v3.UNSUPPORTED_STATE
BAD_SEQUENCE = v6.BAD_SEQUENCE
BAD_REGISTER = "bad_register"
ADDR = v6.ADDR
STACK_MAX = v6.STACK_MAX                          # 28 PC stack entries (DOMAIN_V6)
LOOP_MAX = 6                                      # UM pp. 3-32, 3-34
COUNT_MAX = 0xFFFF                                # DOMAIN_V7 section 2: 1 <= n <= 0xFFFF
DATA_FIELD = 1 << 16                              # DATA is 16 bits (TR p. A-58)
DO_OPS = ("do_lce", "do_lce_r")
s24 = v6.s24


def check_count(n):
    """The loop count domain: raise unless 1 <= n <= 0xFFFF."""
    if not 1 <= n <= COUNT_MAX:
        raise Rejected("count", UNSUPPORTED_STATE)
    return n


# ---------------------------------------------------------------- DO

def execute_do(ins, m):
    """ins: {op, imm, count, rx}; m: {pc, stack (list, top last), loops
    (list of [end, remaining], innermost last), slots, r (index -> bits)}.
    The top len(loops) stack entries are the loops' top-of-loop addresses.
    -> {stack, loops, next} or raise Rejected."""
    op = ins["op"]
    if op not in DO_OPS:
        raise ValueError(op)
    # 0. field checks
    if ins["imm"] >= ADDR or ins["count"] >= DATA_FIELD:
        raise Rejected("field", UNSUPPORTED)
    if op == "do_lce_r" and ins["rx"] > 15:
        raise Rejected("rx", BAD_REGISTER)
    # 1. a DO in a delay slot
    if m["slots"]:
        raise Rejected("slot", BAD_SEQUENCE)
    # 2. domain checks
    p = m["pc"]
    n = check_count(ins["count"] if op == "do_lce" else m["r"][ins["rx"]])
    e = p + s24(ins["imm"])
    if e <= p or e >= ADDR:
        raise Rejected("end", UNSUPPORTED_STATE)
    loops, stack = [list(x) for x in m["loops"]], list(m["stack"])
    if len(loops) >= LOOP_MAX:
        raise Rejected("loop_stack_full", UNSUPPORTED_STATE)
    if len(stack) >= STACK_MAX:
        raise Rejected("pc_stack_full", UNSUPPORTED_STATE)
    if loops:
        e_out, b_out = loops[-1][0], stack[-1]
        if e > e_out - 3 or p < b_out or p > e_out - 3:
            raise Rejected("nesting", UNSUPPORTED_STATE)
    # 3. commit
    loops.append([e, n])
    stack.append(p + 1)
    return {"stack": stack, "loops": loops, "next": {"pc": p + 1, "slots": 0, "target": None}}


def step_end(m):
    """A NOP at pc = the innermost loop end has executed (no slot pending).
    -> {stack, loops, next}."""
    loops, stack = [list(x) for x in m["loops"]], list(m["stack"])
    if not loops or m["pc"] != loops[-1][0] or m["slots"]:
        raise ValueError("step_end needs pc = innermost end and no pending slot")
    if loops[-1][1] > 1:
        loops[-1][1] -= 1
        pc = stack[-1]
    else:
        loops.pop()
        stack.pop()
        pc = m["pc"] + 1
    return {"stack": stack, "loops": loops, "next": {"pc": pc, "slots": 0, "target": None}}


# ---------------------------------------------------------------- kernels
# (inputs slot -> bits, st) -> (out, state, steps, st, info, max_depth, max_loops)

_op, _mf = v4._op, v4._mf


def passes(n):
    """The body of a counter loop runs exactly n times (DOMAIN_V7 section 3)."""
    return range(n)


def k_pow_loop(i, st):
    n = check_count(i["n"])
    if n > 8:
        raise ValueError("pow_loop: the kernel input domain is 1 <= int(n) <= 8")
    y = i["x"]
    for k in passes(n):
        y, st = _op(f"y{k + 1}", v3.mul_f32, y, i["g"], st)
    return {"out": y}, {}, 8 + n, st, {"n": n}, 1, 1


def k_two_step(i, st):
    y = i["x"]
    for k in passes(check_count(3)):
        p, st = _op(f"p{k + 1}", v3.mul_f32, y, i["a"], st)
        y, st = _op(f"y{k + 1}", v3.add_f32, p, i["b"], st)
    return {"out": y}, {}, 14, st, {}, 1, 1


def k_nest_acc(i, st):
    acc, st = _op("acc0", v3.pass_f32, i["x"], st)
    y = i["x"]
    m = None
    for j in passes(check_count(2)):
        m = check_count(i["m"])                      # the inner DO, once per outer pass
        if m > 6:
            raise ValueError("nest_acc: the kernel input domain is 1 <= int(m) <= 6")
        for k in passes(m):
            y, st = _op(f"y{j + 1}.{k + 1}", v3.mul_f32, y, i["g"], st)
        y, st = _op(f"c{j + 1}", v3.add_f32, y, i["c"], st)
        s, st = _op(f"s{j + 1}", v3.pass_f32, y, st)
        acc, st = _op(f"acc{j + 1}", v3.add_f32, acc, s, st)
    return {"out": acc}, {}, 2 * m + 18, st, {"m": m}, 2, 2


def k_mf_loop(i, st):
    a, s, d = i["a"], i["s"], i["d"]
    for k in passes(check_count(4)):
        r, st = _mf(f"mf{k + 1}", v4.mf_mul_add, a, i["k"], s, d, st)   # p = a * k || s = s + d
        s = r["a"]
        a, st = _op(f"a{k + 1}", v3.pass_f32, r["m"], st)
        d, st = _op(f"d{k + 1}", v3.sub_f32, d, i["k"], st)
    return {"a_out": a, "s_out": s}, {}, 22, st, {}, 1, 1


KERNELS = {
    "pow_loop": (("x", "g", "n"), ("out",), (), k_pow_loop),
    "two_step": (("x", "a", "b"), ("out",), (), k_two_step),
    "nest_acc": (("x", "g", "c", "m"), ("out",), (), k_nest_acc),
    "mf_loop": (("a", "s", "k", "d"), ("a_out", "s_out"), (), k_mf_loop),
}


def run_kernel(name, inputs):
    """-> dict(out, state, steps, st0, st1, info, max_depth, max_loops) or
    raise Rejected. Both start statuses; the domain, data, steps and depths
    must not depend on them."""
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
    (o0, s0, n0, st_a, i0, d0, l0), (o1, s1, n1, st_b, i1, d1, l1) = res
    if (o0, s0, n0, i0, d0, l0) != (o1, s1, n1, i1, d1, l1):
        raise AssertionError(f"{name}: data depends on the initial status")
    if tuple(o0) != outs or tuple(s0) != states:
        raise AssertionError(f"{name}: slot layout")
    return {"out": o0, "state": s0, "steps": n0, "st0": st_a, "st1": st_b, "info": i0,
            "max_depth": d0, "max_loops": l0}
