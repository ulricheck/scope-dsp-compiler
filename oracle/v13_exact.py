"""Primary model for contract v0.13 (include/lab/DOMAIN_V13.md, D-042).

The v0.12 state model (oracle/v12_exact.py) with:
- Part A (section 1): the flag rules F1-F11. Shifter sv per F1-F7 (MM-002 for
  ashift_r, or_ashift_r sv unknown for n > 0, lshift sv = (n > 0) for every n,
  bit ops sv = (p < 0 or p > 31), btst_r for every p, the field-op sv rule);
  FIX/TRUNC to +-2^31 (F8); the -0 product mn = 1 (F9); the discarded
  overflowing product (F10). Every flag v0.13 does not list keeps its v0.12
  status, so an unknown stays unknown.
- Part B (section 2): `modify` (B2), conditional dm_load_post/dm_store_post
  (B3) in `execute`; jump_pc6 IF cond with a compute (B1) and `do_until` (B4)
  in the program model `step`/`run` (an explicit Machine with pm, pc, the PC
  stack and the loop stack, DOMAIN_V2/V4/V6/V7 step rules plus B4).

Exact integers and fractions.Fraction only. Nothing under machine/ was read.
Readings and open points: oracle/ORACLE.md, "Contract v0.13", and
oracle/HANDOFF.md (ambiguities: inputs raise Ambiguous and are never emitted).
"""
import copy

import v12_exact as v12

v11, v10, v9, v8, v6, v3 = v12.v11, v12.v10, v12.v9, v12.v8, v12.v6, v12.v3
Rejected = v12.Rejected
B, ALL = v12.B, v12.ALL
ALU_ASTAT, MUL_ASTAT, SHF, STICKY = v12.ALU_ASTAT, v12.MUL_ASTAT, v12.SHF, v12.STICKY
M32, SIGN, TWO32, TWO31 = 0xFFFFFFFF, 0x80000000, 1 << 32, 1 << 31
NUMBER, STATE = v12.NUMBER, v12.STATE
UNSUPPORTED, BAD_REGISTER, BAD_ADDRESS = v12.UNSUPPORTED, v12.BAD_REGISTER, v12.BAD_ADDRESS
BAD_SEQUENCE = v6.BAD_SEQUENCE
CONDS = v12.CONDS
TERMS = CONDS[1:]                                 # eq ne lt ge le gt (B1, B3, B4)
FLAG_NAMES = v12.FLAG_NAMES
names, mask_of, cond_true, merge = v12.names, v12.mask_of, v12.cond_true, v12.merge
ADDR = 1 << 24
STACK_MAX, LOOP_MAX = 28, 6                       # DOMAIN_V6 section 3, DOMAIN_V7 section 2
s6, s24, s32 = v6.s6, v6.s24, v10.s32


class Ambiguous(v12.Ambiguous):
    """DOMAIN_V13 does not settle the outcome (oracle/HANDOFF.md, "Contract v0.13",
    questions; none open after ruling Q13-2). Never emitted as a row."""


# ---------------------------------------------------------------- Part A: shifter (F1-F7)

def field_spec(y):
    return y & 0x3F, (y >> 6) & 0x3F


def sv_v13(op, x, y):
    """sv of a register-form (_r) shifter op: 0, 1 or None (unknown)."""
    b = v10.base_of(op)
    if b in ("lshift", "or_lshift"):                       # F3
        return int(s32(y) > 0)
    if b == "ashift":                                      # F1 (MM-002)
        n = s32(y)
        if n <= 0:
            return 0
        if n >= 32:
            return int(x != 0)
        return int((v10.ashift(v10.ashift(x, n), -n)) != x)
    if b == "or_ashift":                                   # F2
        n = s32(y)
        if n > 0:
            return None
        return 0 if n >= -31 else None                     # A13-1: unknown for n <= -32
    if b == "rot":
        return 0
    if b in ("bclr", "bset", "btgl", "btst"):              # F4, F5
        p = s32(y)
        return int(p < 0 or p > 31)
    if b == "or_fdep_se":                                  # F7: unchanged
        return 0 if v12.in_v10_domain(op, y) else None
    bit6, len6 = field_spec(y)                             # F6
    if len6 >= 1:
        return int(bit6 + len6 > 32)
    return 0 if bit6 <= 32 else None


def shifter_execute(ins, m, st, unk):
    """-> None (false condition) or (result, st_new, unk_w, stk_u)."""
    op = ins["op"]
    if op not in v10.OP_NAMES or ins["cond"] not in CONDS:
        raise ValueError(f"not a shifter op: {op} {ins['cond']}")
    if op.endswith("_i"):
        r = v12.shifter_execute(ins, m, st, unk)           # every other _i form unchanged (section 1)
        if r is not None and op in ("ashift_i", "or_ashift_i") and v10.data8(ins["imm"]) > 0:
            res, so, uw, su = r                            # F2i (A13-2): sv unknown for n > 0
            return res, so & ~B["sv"], uw | B["sv"], su
        return r
    if any(ins[f] > 15 for f in v10.used_fields(op)):
        raise Rejected("register", BAD_REGISTER)
    if not cond_true(ins["cond"], st, unk):
        return None
    x = m["r"][ins["rx"]]
    y = m["r"][ins["ry"]]
    z = m["r"][ins["rn"]] if v10.is_or(op) else 0
    if op == "btst_r":
        p = s32(y)
        r = None
        sz = p < 0 or p > 31 or not x >> p & 1             # F5: every p
    else:
        r, _, _ = v12.shifter_value(op, x, z, y, 0, st)    # values: V10 / L1-L3, unchanged
        sz = r == 0
    sv = sv_v13(op, x, y)
    so = v10.shf_status(st, bool(sv), sz)
    return ({} if r is None else {ins["rn"]: (r, 0)}), so, (B["sv"] if sv is None else 0), 0


# ---------------------------------------------------------------- Part A: FIX/TRUNC (F8), products (F9, F10)

def _to_fixed(a, s, rnd, st, nearest):
    res, so, uw, su = v12._to_fixed(a, s, rnd, st, nearest)
    if uw == 0:
        return res, so, uw, su
    if res == (M32, 0):
        # F8, R = +2^31: an = 0, av = 1, ai = 1 known; avs, ais unknown unless already 1
        return res, v3.upd(so, ALU_ASTAT, B["af"] | B["av"] | B["ai"]), 0, B["avs"] | B["ais"]
    if res == (SIGN, 0):
        # F8, R = -2^31: an = 1, av = 0, ai = 0; avs, ais unchanged (known 0 contribution)
        return res, v3.upd(so, ALU_ASTAT, B["af"] | B["an"]), 0, 0
    raise AssertionError("an L4 unknown write other than +-2^31")


def fix_f32(a, rnd, st):
    return _to_fixed(a, 0, rnd, st, True)


def trunc_f32(a, rnd, st):
    return _to_fixed(a, 0, rnd, st, False)


def fix_by_f32(a, y, rnd, st):
    return _to_fixed(a, v8.scale(y[0]), rnd, st, True)


def trunc_by_f32(a, y, rnd, st):
    return _to_fixed(a, v8.scale(y[0]), rnd, st, False)


def mul_f32(a, b, rnd, st):
    res, so, uw, su = v12.mul_f32(a, b, rnd, st)
    if uw:                                                 # L7 -0 product: F9 mn = 1
        if (res, uw) != ((SIGN, 0), B["mn"]):
            raise AssertionError("L7")
        return res, v11.mul_flags(st, True), 0, 0
    return res, so, uw, su


FLOAT_FN = dict(v12.FLOAT_FN)
FLOAT_FN.update(mul_f32=mul_f32, fix_f32=fix_f32, trunc_f32=trunc_f32, fix_by_f32=fix_by_f32,
                trunc_by_f32=trunc_by_f32)


def multifunction(op, xm, ym, xa, ya, rnd, st, unk, overlap):
    """v12_exact.multifunction with F9 and F10. -> (parts, st_new, unk_w, stk_u)."""
    parts, so, uw, su = v12.multifunction(op, xm, ym, xa, ya, rnd, st, overlap)
    if op == "addsub_f32" or not uw:
        return parts, so, uw, su
    if uw == B["mn"] and not su:                           # -0 product (written or discarded): F9
        return parts, v3.upd(so, B["mn"], B["mn"]), 0, 0
    if uw != MUL_ASTAT or su != B["mvs"] | B["mus"] | B["mis"] or "m" in parts:
        raise AssertionError("L8 groups")
    neg = bool((xm[0] ^ ym[0]) & SIGN)
    if not neg:
        # F10, positive product: mn = 0, mv = 1, mu = mi = 0; mvs unknown unless 1; mus, mis unchanged
        return parts, v3.upd(so, MUL_ASTAT, B["mv"]), 0, B["mvs"]
    return parts, so, uw, su                               # negative: v0.12 L8 unchanged (ruling Q13-2)


# ---------------------------------------------------------------- Part B: modify (B2), conditional moves (B3)

def modify_execute(ins, m):
    """MODIFY (Ia, Mb): the Type 3 postmodify of I[a] by M[b], no access, no flags."""
    if ins["cond"] != "always" or ins.get("dag", "none") != "none":
        raise Rejected("field", UNSUPPORTED)               # A13-6; rx ry rn ra rs rxa rya imm are ignored
    a, b = ins["ireg"], ins["mreg"]
    if a > 7 or b > 7:
        raise Rejected("register", BAD_REGISTER)
    if a == 7:
        raise Rejected("i7_modify", STATE)                 # HV-cb7
    dag = m["dag"]
    i, ln, base = dag[f"I{a}"], dag[f"L{a}"], dag[f"B{a}"]
    mod = s32(dag[f"M{b}"])
    if ln == 0:
        new_i = (i + mod) % TWO32
    else:
        if ln > v9.L_MAX:
            raise Rejected("l_max", STATE)
        if base + ln > TWO32:
            raise Rejected("b_plus_l", STATE)
        if not base <= i < base + ln:
            raise Rejected("i_outside", STATE)
        if not (abs(mod) < ln or mod == ln):               # L9; M = -L not lifted
            raise Rejected("m_range", STATE)
        new_i = v9.circular(i, mod, base, ln)
    out = dict(dag)
    out[f"I{a}"] = new_i
    return out


# ---------------------------------------------------------------- one instruction

def written_group(op):
    return v12.written_group(op)


def execute(ins, m, rules=None):
    """One v0.13 instruction (no pc, no stacks) on an explicit state; as
    v12_exact.execute plus `modify` and dm_load_post / dm_store_post with a
    condition. -> {computed, result, status, unknown, dm_out, dag_out} or raise
    Rejected / Ambiguous. `rules` (v14_exact, v15_exact): an object with shifter_execute and
    multifunction replacing this module's, and optionally float_fn (v15) (None: v0.13)."""
    sh_ex = shifter_execute if rules is None else rules.shifter_execute
    mf_ex = multifunction if rules is None else rules.multifunction
    float_fn = FLOAT_FN if rules is None else getattr(rules, "float_fn", FLOAT_FN)
    int_fn = {} if rules is None else getattr(rules, "int_fn", {})       # v16: mul_ssfr
    op = ins["op"]
    v11.check_mode1(m["mode1"])
    rnd = v11.rnd32_of(m["mode1"])
    st, unk = m["status"], m.get("unknown", 0)
    if not (0 <= st <= ALL and 0 <= unk <= ALL):
        raise ValueError("status/unknown out of range")
    if st & unk:
        raise Rejected("non_canonical", STATE)            # A12-1

    none = {"computed": False, "result": {}, "status": st, "unknown": unk, "dm_out": {}, "dag_out": {}}

    if op == "modify":
        return dict(none, computed=True, dag_out=modify_execute(ins, m))

    fam = v11.family(op)

    def reg(f):
        k = ins[f]
        return (m["r"][k], m["x"][k])

    def done(result, st_new, uw=0, su=0, **kw):
        so, uo = merge(st, unk, st_new, written_group(op), uw, su)
        return dict(none, computed=True, result=result, status=so, unknown=uo, **kw)

    if fam == "shifter":
        r = sh_ex(ins, m, st, unk)
        return none if r is None else done(*r)

    if fam in ("v3", "v8"):
        table = v11.V3_OPS if fam == "v3" else v11.V8_OPS
        if any(ins[f] > 15 for f in table[op][0]):
            raise Rejected("register", BAD_REGISTER)
        if not cond_true(ins["cond"], st, unk):
            return none
        if op in float_fn:
            r, so, uw, su = float_fn[op](*[reg(f) for f in table[op][1]], rnd, st)
        else:
            if op in v12.CARRY_OPS and unk & B["ac"]:
                raise Rejected("carry_unknown", STATE)    # O12-1
            vals = [m["r"][ins[f]] for f in table[op][1]]
            fn = int_fn.get(op) or (v3.OPS[op] if fam == "v3" else v8.OPS[op][1])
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
        parts, so, uw, su = mf_ex(op, xm, ym, reg("rxa"), reg("rya"), rnd, st, unk, ov)
        if ov != "none":
            parts = {k: v for k, v in parts.items() if k != "m"}
        w = v11.v5.written(op, ov, parts)
        dest = {"m": "rn", "a": "ra", "s": "rs"}
        return done({ins[dest[k]]: v for k, v in w.items()}, so, uw, su)

    if ins["cond"] != "always":
        if op not in ("dm_load_post", "dm_store_post"):
            raise ValueError(f"{op} has cond = always (only B3 lifts dm_load_post / dm_store_post)")
        # B3: fields (bad_register) first, then the condition; DAG checks only when it is true
        if ins["rn"] > 15 or ins["ireg"] > 7 or ins["mreg"] > 7:
            raise Rejected("register", BAD_REGISTER)
        if not cond_true(ins["cond"], st, unk):
            return none
    return v12.execute(dict(ins, cond="always"), m)


# ---------------------------------------------------------------- Part B: programs (B1, B4)
# Machine: {r: [16], x: [16], mode1, dag: {I0..I7, M0..M7, L0..L7, B0..B7}, status, unknown,
#           pc, slots, target, pm: {addr: ins}, dm: {addr: word}, regions, pc_stack: [..],
#           loop_stack: [{end, remaining, term, ending}]}
# ins (program word, logical): op cond rn rx ry ra rs rxa rya ireg mreg imm dag cop else delayed count

DO_OPS = ("do_lce", "do_lce_r", "do_until")
BRANCH_OPS = ("jump_pc6",)
INS_FIELDS = ("op", "cond", "rn", "rx", "ry", "ra", "rs", "rxa", "rya", "ireg", "mreg", "imm", "dag", "cop",
              "else", "delayed", "count")
INS_DEFAULT = {"op": "nop", "cond": "always", "rn": 0, "rx": 0, "ry": 0, "ra": 0, "rs": 0, "rxa": 0, "rya": 0,
               "ireg": 0, "mreg": 0, "imm": 0, "dag": "none", "cop": "nop", "else": False, "delayed": False,
               "count": 0}
COMPUTE_FAMILIES = ("v3", "v8", "mf", "shifter")


def word(**kw):
    """A logical program word with defaults."""
    w = dict(INS_DEFAULT)
    for k, v in kw.items():
        if k not in w:
            raise ValueError(f"field {k}")
        w[k] = v
    return w


def view(M):
    return {"mode1": M["mode1"], "r": dict(enumerate(M["r"])), "x": dict(enumerate(M["x"])),
            "status": M["status"], "unknown": M["unknown"], "dag": M["dag"], "dm": M["dm"],
            "regions": M["regions"]}


def apply(N, out):
    for k, (r, x) in out["result"].items():
        N["r"][k], N["x"][k] = r, x
    N["status"], N["unknown"] = out["status"], out["unknown"]
    N["dm"].update(out["dm_out"])
    N["dag"].update(out["dag_out"])


def cop_fields(ins):
    """The compute part of a Type 9 word as a standalone instruction."""
    c = {k: ins[k] for k in ("rn", "rx", "ry", "ra", "rs", "rxa", "rya")}
    c.update(op=ins["cop"], cond="always", imm=0, dag="none", ireg=0, mreg=0)
    return c


def check_cop_registers(c):
    op = c["op"]
    fam = v11.family(op)
    if fam not in COMPUTE_FAMILIES or (fam == "shifter" and not op.endswith("_r")):
        raise ValueError(f"cop {op}: not a compute-field op")
    if fam == "mf":
        ok = v11._mf_registers(op, c)
    elif fam == "shifter":
        ok = all(c[f] <= 15 for f in v10.used_fields(op))
    else:
        ok = all(c[f] <= 15 for f in (v11.V3_OPS if fam == "v3" else v11.V8_OPS)[op][0])
    if not ok:
        raise Rejected("register", BAD_REGISTER)


def branch_execute(ins, N, st, unk, exe=None):
    """jump_pc6 (DOMAIN_V6 section 3 order, V7 loop rule, B1). Commits into N. -> True if
    the branch set pc / slots itself."""
    p = N["pc"]
    cond, cop, els, delayed = ins["cond"], ins["cop"], ins["else"], ins["delayed"]
    # 0. fields
    if ins["imm"] >= 64 or cond not in CONDS:
        raise Rejected("field", UNSUPPORTED)
    if els and (cond == "always" or cop == "nop"):
        raise Rejected("else_form", UNSUPPORTED)
    if not els and cop != "nop" and cond != "always" and delayed:
        raise Rejected("b1_delayed", UNSUPPORTED)          # B1: not lifted with delayed
    c = None
    if cop != "nop":
        c = cop_fields(ins)
        check_cop_registers(c)
    # 1. a branch in a delay slot
    if N["slots"]:
        raise Rejected("slot", BAD_SEQUENCE)
    # V7: branches inside an active loop
    if N["loop_stack"]:
        raise Rejected("branch_in_loop", STATE)
    # 2. the condition on the status before the instruction
    taken = cond_true(cond, st, unk)
    # 3. the compute: no ELSE -> with the branch (B1: only when taken); ELSE -> when not taken
    if c is not None and taken != els:
        apply(N, (exe or execute)(c, view(N)))
    # 4. the taken branch: range
    if taken:
        target = p + s6(ins["imm"])
        if not 0 <= target < ADDR:
            raise Rejected("target_range", STATE)
        if delayed:
            N["slots"], N["target"], N["pc"] = 2, target, p + 1
        else:
            N["pc"] = target
        return True
    return False


def do_execute(ins, N):
    """DO UNTIL LCE (DOMAIN_V7 section 2) and DO UNTIL cond (B4). Commits into N."""
    op, p = ins["op"], N["pc"]
    # 0. fields
    if ins["imm"] >= ADDR or ins["count"] >= 1 << 16 or ins["cop"] != "nop" or ins["else"] or ins["delayed"]:
        raise Rejected("field", UNSUPPORTED)
    if op == "do_until":
        if ins["cond"] not in TERMS or ins["count"] != 0 or ins["rx"] != 0:
            raise Rejected("field", UNSUPPORTED)
    else:
        if ins["cond"] != "always" or (op == "do_lce" and ins["rx"] != 0) or (op == "do_lce_r" and ins["count"]):
            raise Rejected("field", UNSUPPORTED)
        if op == "do_lce_r" and ins["rx"] > 15:
            raise Rejected("rx", BAD_REGISTER)
    # 1. a DO in a delay slot
    if N["slots"]:
        raise Rejected("slot", BAD_SEQUENCE)
    e = p + s24(ins["imm"])
    loops, stack = N["loop_stack"], N["pc_stack"]

    if op == "do_until":
        if e < p + 3:
            raise Rejected("short_body", BAD_SEQUENCE)     # A13-3: at the V7 e <= P position, e <= P included
        n = 0
    else:
        n = ins["count"] if op == "do_lce" else N["r"][ins["rx"]]
        if not 1 <= n <= 0xFFFF:
            raise Rejected("count", STATE)
        if e <= p:
            raise Rejected("end", STATE)
    if e >= ADDR:
        raise Rejected("end", STATE)
    if len(loops) >= LOOP_MAX:
        raise Rejected("loop_stack_full", STATE)
    if len(stack) >= STACK_MAX:
        raise Rejected("pc_stack_full", STATE)
    if loops:
        e_out, b_out = loops[-1]["end"], stack[-1]
        if e > e_out - 3 or p < b_out or p > e_out - 3:
            raise Rejected("nesting", STATE)
    loops.append({"end": e, "remaining": n, "term": "always" if op != "do_until" else ins["cond"],
                  "ending": False})
    stack.append(p + 1)


def sequential_bound(M, ins, st, unk):
    """DOMAIN_V15 ruling R15-5 (the v0.4 address bound, clarified): True if step() must return bad_address
    before execute() because the next pc would be the sequential pc + 1 >= 2^24. Waived in the last delay slot
    (next pc = the pending target), at the innermost loop end outside a delay slot (the loop rule decides, the
    DOMAIN_V7 check after the step) and for a nondelayed branch outside a delay slot that is known to be taken
    (condition on the status before the instruction). Ruling O15-2: a condition that cannot be decided (an unknown
    flag) is not known to be taken, so the bound applies. Invalid branch fields never come from decode; here they
    leave the step to the branch's own checks."""
    p = M["pc"]
    if p + 1 < ADDR or M["slots"] == 1:
        return False
    if not M["slots"] and M["loop_stack"] and p == M["loop_stack"][-1]["end"]:
        return False
    if ins["op"] in BRANCH_OPS and not M["slots"] and not ins["delayed"]:
        if ins["imm"] >= 64 or ins["cond"] not in CONDS or (ins["else"] and (ins["cond"] == "always"
                                                                            or ins["cop"] == "nop")):
            return False
        try:
            return not cond_true(ins["cond"], st, unk)
        except Rejected:
            return True                                    # ruling O15-2: not known to be taken
    return True


def step(M, exe=None, bound=True, hooks=None):
    """One step on the program Machine M (dict). On success M is replaced in place and
    "ok" returned; on error M is unchanged and the error class returned (Ambiguous
    propagates). bound: ruling R15-5 (DOMAIN_V15, valid since v0.4: sequential_bound before
    the instruction); the v0.13 and v0.14 outputs are the same with and without it.
    hooks (v16_exact): an object with branch_ops, branch_execute and sequential_bound replacing
    this module's (None: v0.13-v0.15); optionally extra_ops / extra_execute(ins, N) (v17_exact)."""
    b_ops = BRANCH_OPS if hooks is None else hooks.branch_ops
    b_exe = branch_execute if hooks is None else hooks.branch_execute
    s_bound = sequential_bound if hooks is None else hooks.sequential_bound
    try:
        v11.check_mode1(M["mode1"])
        st, unk = M["status"], M["unknown"]
        if st & unk:
            raise Rejected("non_canonical", STATE)        # A12-1
        p = M["pc"]
        if p not in M["pm"]:
            return BAD_ADDRESS
        ins = M["pm"][p]
        loops = M["loop_stack"]
        test = None
        if loops and loops[-1]["term"] != "always" and p == loops[-1]["end"] - 2 and not M["slots"]:
            # B4 / A13-4: after the machine-level checks, before the e - 2 instruction's own checks;
            # A13-5: not while a delay slot is pending; a term outside the seven Cond values: unsupported_state
            if loops[-1]["term"] not in CONDS:
                raise Rejected("term", STATE)
            test = cond_true(loops[-1]["term"], st, unk)
        if bound and s_bound(M, ins, st, unk):
            return BAD_ADDRESS
        N = copy.deepcopy(M)
        slots0 = M["slots"]
        op = ins["op"]
        set_pc = False
        if op == "nop":
            if ins["cond"] != "always" or ins["cop"] != "nop":
                raise ValueError("nop fields")
        elif op in DO_OPS:
            do_execute(ins, N)
        elif op in b_ops:
            set_pc = b_exe(ins, N, st, unk, exe)
        elif hooks is not None and op in getattr(hooks, "extra_ops", ()):
            hooks.extra_execute(ins, N)                    # v17_exact: the MODE1 writes
        elif op in v11.OP_NAMES or op == "modify":
            if ins["cop"] != "nop" or ins["else"] or ins["delayed"] or ins["count"]:
                raise Rejected("field", UNSUPPORTED)
            apply(N, (exe or execute)({k: ins[k] for k in INS_FIELDS[:13]}, view(N)))
        else:
            raise ValueError(f"op {op} is not modelled in programs")
        if test is not None:
            N["loop_stack"][len(loops) - 1]["ending"] = test
        if not set_pc:
            if slots0:
                N["slots"] = slots0 - 1
                N["pc"] = M["target"] if N["slots"] == 0 else p + 1
            else:
                N["pc"] = p + 1
        if not slots0 and not (set_pc and N["slots"]) and N["loop_stack"] and p == N["loop_stack"][-1]["end"]:
            L = N["loop_stack"][-1]
            if L["term"] == "always" and L["remaining"] > 1:
                L["remaining"] -= 1
                nxt = N["pc_stack"][-1]
            elif L["term"] != "always" and not L["ending"]:
                L["ending"] = False
                nxt = N["pc_stack"][-1]
            else:
                N["loop_stack"].pop()
                N["pc_stack"].pop()
                nxt = p + 1
            if nxt >= ADDR:
                return BAD_ADDRESS
            N["pc"] = nxt
    except Rejected as e:
        return e.error
    M.clear()
    M.update(N)
    return "ok"


def run(M, stop_pc, max_steps, exe=None, bound=True, hooks=None):
    """DOMAIN_V2 run(): -> (error, steps, pc). M holds the final state."""
    steps = 0
    while True:
        if M["pc"] == stop_pc and M["slots"] == 0:
            return "ok", steps, M["pc"]
        if steps == max_steps:
            return "step_limit", steps, M["pc"]
        e = step(M, exe, bound, hooks)
        if e != "ok":
            return e, steps, M["pc"]
        steps += 1


def machine(**kw):
    """A program Machine with defaults (MODE1 0x000014FC, everything else 0/empty)."""
    M = {"r": [0] * 16, "x": [0] * 16, "mode1": 0x000014FC,
         "dag": {f"{g}{k}": 0 for g in "IMLB" for k in range(8)}, "status": 0, "unknown": 0, "pc": 0,
         "slots": 0, "target": 0, "pm": {}, "dm": {}, "regions": [], "pc_stack": [], "loop_stack": []}
    for k, v in kw.items():
        if k not in M:
            raise ValueError(f"machine field {k}")
        M[k] = v
    return M
