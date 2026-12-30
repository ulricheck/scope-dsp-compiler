"""Second method for contract v0.13 (DOMAIN_V13.md), written without v13_exact.

Single instructions:
- every v0.12 case from the v0.12 second method (tests/v12_second.py: v11_exact
  plus integer formulas for L1-L10, "U" for a flag written unknown) on a
  *concrete* status, then the F rules as concrete formulas:
  - ashift_r sv from the count of redundant sign bits (x != 0 and n > rsb(x));
    lshift sv = n > 0; bit ops sv = p outside 0..31; field-op sv from the set
    of field bit positions; btst_r computed bit by bit for every p;
  - FIX/TRUNC +-2^31 recognised by the "U" the v0.12 method writes, the sign
    taken from the result word; -0 products and discarded overflowing
    products from the operand signs;
  - MODIFY as B + (I - B + M) mod L; conditional moves behind a concrete
    condition written from the DOMAIN_V3 text.
- `run` brute-forces the unknown input flags as tests/v12_second.py does.
Programs (`run_program`): an interpreter with loop frames that keep the
status seen at e - 2 as a snapshot and decide the DO UNTIL exit at e from it.
"""
import itertools

import v11_exact as v11
import v12_second as s12

FLAGS, BIT = s12.FLAGS, s12.BIT
M32, SIGN, TWO31, TWO32 = 0xFFFFFFFF, 0x80000000, 1 << 31, 1 << 32
NUM, US, BR, BA, UNS, BS = "unsupported_number", "unsupported_state", "bad_register", "bad_address", \
    "unsupported", "bad_sequence"
READ = ("az", "an", "af", "av", "ac")
COND_READ = ("az", "an", "af", "av")
TERMS = ("eq", "ne", "lt", "ge", "le", "gt")
ADDR = 1 << 24
TEST_AT = 2                                        # the DO UNTIL test position e - TEST_AT (B4: 2)
s32, flags_of = s12.s32, s12.flags_of


class Fail(Exception):
    def __init__(self, error):
        super().__init__(error)
        self.error = error


# ---------------------------------------------------------------- conditions (DOMAIN_V3 text)

def cond_c(c, st):
    """Concrete condition; raises Fail(US) for the D-020 cases."""
    if c == "always":
        return True
    az, an, af, av = (bool(st & BIT[f]) for f in ("az", "an", "af", "av"))
    if c == "eq":
        return az
    if c == "ne":
        return not az
    if (az and an) or (av and not af):
        raise Fail(US)
    return {"lt": an, "ge": not an, "le": an or az, "gt": not an and not az}[c]


def cond_u(c, st, unknown):
    """Every assignment of the unknown condition flags; one supported outcome or Fail(US)."""
    if c not in ("always",) + TERMS:
        raise Fail(US)
    free = [f for f in COND_READ if unknown & BIT[f]]
    outs = set()
    for vals in itertools.product((0, 1), repeat=len(free)):
        s = st
        for f, v in zip(free, vals):
            s |= BIT[f] if v else 0
        try:
            outs.add(cond_c(c, s))
        except Fail:
            outs.add("us")
    if len(outs) == 1 and "us" not in outs:
        return outs.pop()
    raise Fail(US)


# ---------------------------------------------------------------- F rules (concrete)

def rsb(x):
    """Redundant sign bits of the 32-bit word x (0..31)."""
    v = s32(x)
    return 31 - (v if v >= 0 else ~v).bit_length()


def sv_formula(op, x, y):
    base = op[:-2]
    if base in ("lshift", "or_lshift"):
        return int(s32(y) > 0)
    if base == "ashift":
        n = s32(y)
        return int(n > 0 and x != 0 and n > rsb(x))
    if base == "or_ashift":
        return 0 if -31 <= s32(y) <= 0 else "U"            # F2, A13-1
    if base == "rot":
        return 0
    if base in ("bclr", "bset", "btgl", "btst"):
        return int(not 0 <= s32(y) <= 31)
    bit6, len6 = y & 0x3F, (y >> 6) & 0x3F
    if base == "or_fdep_se":
        return 0 if y >> 12 == 0 and len6 >= 1 and bit6 + len6 <= 32 else "U"
    if len6 == 0:
        return "U" if bit6 > 32 else 0
    return int(any(p >= 32 for p in range(bit6, bit6 + len6)))


SHIFTER_R = tuple(f"{b}_r" for b in ("lshift", "ashift", "rot", "or_lshift", "or_ashift", "bclr", "bset", "btgl",
                                    "btst", "fdep", "fdep_se", "or_fdep", "or_fdep_se", "fext", "fext_se"))
FIXES = ("fix_f32", "trunc_f32", "fix_by_f32", "trunc_by_f32")
MFS = ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub")


def done(result, fl, dag_out=None, dm_out=None):
    return ("ok", True, result, fl, dag_out or {}, dm_out or {})


def modify(ins, m):
    if ins["cond"] != "always" or ins["dag"] != "none":
        return ("err", UNS)
    a, b = ins["ireg"], ins["mreg"]
    if a > 7 or b > 7:
        return ("err", BR)
    if a == 7:
        return ("err", US)
    d = m["dag"]
    i, ln, base, mod = d[f"I{a}"], d[f"L{a}"], d[f"B{a}"], s32(d[f"M{b}"])
    if ln == 0:
        new = (i + mod) % TWO32
    else:
        if not (ln <= TWO31 - 1 and base + ln <= TWO32 and base <= i < base + ln and -ln < mod <= ln):
            return ("err", US)
        new = base + (i - base + mod) % ln
    return done({}, flags_of(m["status"]), dict(d, **{f"I{a}": new}))


def core13(ins, m):
    """Concrete status. -> ("err", e) or ("ok", computed, result, flags, dag_out, dm_out)."""
    op, st = ins["op"], m["status"]
    if m["mode1"] & 0x0000A003:
        return ("err", US)
    if op == "modify":
        return modify(ins, m)
    try:
        if op in ("dm_load_post", "dm_store_post") and ins["cond"] != "always":
            if ins["rn"] > 15 or ins["ireg"] > 7 or ins["mreg"] > 7:
                return ("err", BR)
            if not cond_c(ins["cond"], st):
                return ("ok", False, {}, flags_of(st), {}, {})
            return core13(dict(ins, cond="always"), m)
        if op == "btst_r":
            if ins["rx"] > 15 or ins["ry"] > 15:
                return ("err", BR)
            if not cond_c(ins["cond"], st):
                return ("ok", False, {}, flags_of(st), {}, {})
            x, p = m["r"][ins["rx"]], s32(m["r"][ins["ry"]])
            bit = 0 <= p <= 31 and (x >> p) & 1
            fl = dict(flags_of(st), sv=int(not 0 <= p <= 31), sz=int(not bit), ss=0)
            return done({}, fl)
    except Fail as e:
        return ("err", e.error)
    out = s12.core(ins, m)
    if out[0] != "ok" or not out[1]:
        return out
    fl = dict(out[3])
    if op in ("ashift_i", "or_ashift_i"):
        d = ins["imm"] & 0xFF
        fl["sv"] = "U" if 0 < d < 0x80 else 0              # F2i: DATA as s8, n > 0
    if op in SHIFTER_R:
        fl["sv"] = sv_formula(op, m["r"][ins["rx"]], m["r"][ins["ry"]])
    elif op in FIXES and fl["av"] == "U":
        r = out[2][ins["rn"]][0]
        if r == M32:                                       # +2^31
            fl.update(an=0, av=1, ai=1, avs=1 if st & BIT["avs"] else "U", ais=1 if st & BIT["ais"] else "U")
        elif r == SIGN:                                    # -2^31
            fl.update(av=0, ai=0, avs=int(bool(st & BIT["avs"])), ais=int(bool(st & BIT["ais"])))
        else:
            raise AssertionError("L4")
    elif op == "mul_f32" and fl["mn"] == "U":
        fl["mn"] = 1                                       # -0 product
    elif op in MFS and fl["mn"] == "U":
        if fl["mv"] != "U":
            fl["mn"] = 1                                   # -0 product, written or discarded
        elif not (m["r"][ins["rx"]] ^ m["r"][ins["ry"]]) & SIGN:
            fl.update(mn=0, mv=1, mu=0, mi=0, mvs=1 if st & BIT["mvs"] else "U",
                      mus=int(bool(st & BIT["mus"])), mis=int(bool(st & BIT["mis"])))
    return ("ok", out[1], out[2], fl, out[4], out[5])


def run(ins, m, unknown, core=None):
    """-> ("err", error) or ("ok", computed, result, status, unknown_names, dag_out, dm_out)."""
    if (m["mode1"] & 0x0000A003) or m["status"] & unknown:
        return ("err", US)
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
            outs.append((core or core13)(ins, dict(m, status=st)))
    first = outs[0]
    if all(o == first for o in outs) and first[0] == "err":
        return first
    if all(o[0] == "ok" for o in outs) and all(o[1] == first[1] for o in outs):
        if first[1] and ins["op"] in ("add_ci_i32", "sub_ci_i32") and "ac" in u:
            return ("err", US)
        if any((o[2], o[4], o[5]) != (first[2], first[4], first[5]) for o in outs):
            raise s12.Open(f"result depends on an unknown flag: {ins}")
        st, unk = 0, []
        for f in FLAGS:
            vs = {o[3][f] for o in outs}
            if "U" in vs or len(vs) > 1:
                unk.append(f)
            elif vs.pop():
                st |= BIT[f]
        return ("ok", first[1], first[2], st, unk, first[4], first[5])
    return ("err", US)


# ---------------------------------------------------------------- programs

def mask(names):
    return sum(BIT[f] for f in names)


def single(ins, S, core=None):
    """One non-branch, non-DO instruction on the program state S (mutated on success)."""
    m = {"mode1": S["mode1"], "r": dict(enumerate(S["r"])), "x": dict(enumerate(S["x"])), "status": S["status"],
         "dag": dict(S["dag"]), "dm": dict(S["dm"]), "regions": S["regions"]}
    o = run({k: ins[k] for k in ("op", "cond", "rn", "rx", "ry", "ra", "rs", "rxa", "rya", "ireg", "mreg", "imm",
                                 "dag")}, m, S["unknown"], core)
    if o[0] == "err":
        raise Fail(o[1])
    _, _, result, st, unk, dag_out, dm_out = o
    for k, (r, x) in result.items():
        S["r"][k], S["x"][k] = r, x
    S["status"], S["unknown"] = st, mask(unk)
    S["dag"].update(dag_out)
    S["dm"].update(dm_out)


def cop_registers_ok(c):
    op = c["op"]
    if op in v11.MF_OPS:
        return v11._mf_registers(op, c)
    if op in SHIFTER_R:
        return all(c[f] <= 15 for f in (("rx", "ry") if op == "btst_r" else ("rn", "rx", "ry")))
    table = v11.V3_OPS if op in v11.V3_OPS else v11.V8_OPS
    return all(c[f] <= 15 for f in table[op][0])


def do_word(ins, S, frames):
    op, p = ins["op"], S["pc"]
    if ins["imm"] >= ADDR or ins["count"] >= 1 << 16 or ins["cop"] != "nop" or ins["else"] or ins["delayed"]:
        raise Fail(UNS)
    if op == "do_until" and (ins["cond"] not in TERMS or ins["count"] or ins["rx"]):
        raise Fail(UNS)
    if op != "do_until" and (ins["cond"] != "always" or (op == "do_lce" and ins["rx"]) or
                             (op == "do_lce_r" and ins["count"])):
        raise Fail(UNS)
    if op == "do_lce_r" and ins["rx"] > 15:
        raise Fail(BR)
    if S["slots"]:
        raise Fail(BS)
    rel = ins["imm"] - ADDR if ins["imm"] >> 23 else ins["imm"]
    e = p + rel
    if op == "do_until":
        if e - p < 3:
            raise Fail(BS)
        n = None
    else:
        n = ins["count"] if op == "do_lce" else S["r"][ins["rx"]]
        if not 0 < n < 1 << 16:
            raise Fail(US)
        if e <= p:
            raise Fail(US)
    if e >= ADDR or len(frames) >= 6 or len(S["pc_stack"]) >= 28:
        raise Fail(US)
    if frames:
        outer_end, outer_top = frames[-1]["end"], S["pc_stack"][-1]
        if not (e + 3 <= outer_end and outer_top <= p <= outer_end - 3):
            raise Fail(US)
    frames.append({"end": e, "count": n, "term": None if n is not None else ins["cond"], "snap": None,
                   "raw": False if n is not None else 0})
    S["pc_stack"].append(p + 1)


def branch_word(ins, S, frames, core=None):
    """-> next pc or None (pc + 1)."""
    p, c, cop, els, dl = S["pc"], ins["cond"], ins["cop"], ins["else"], ins["delayed"]
    if ins["imm"] >= 64 or (els and (c == "always" or cop == "nop")) or (not els and cop != "nop" and
                                                                         c != "always" and dl):
        raise Fail(UNS)
    comp = None
    if cop != "nop":
        comp = dict(ins, op=cop, cond="always", imm=0, dag="none", ireg=0, mreg=0)
        if not cop_registers_ok(comp):
            raise Fail(BR)
    if S["slots"]:
        raise Fail(BS)
    if frames:
        raise Fail(US)
    taken = cond_u(c, S["status"], S["unknown"])
    if comp is not None and (not taken if els else taken):
        single(comp, S, core)
    if not taken:
        return None
    rel = ins["imm"] - 64 if ins["imm"] >= 32 else ins["imm"]
    t = p + rel
    if t < 0 or t >= ADDR:
        raise Fail(US)
    if dl:
        S["slots"], S["target"] = 2, t
        return p + 1
    return t


def to_frames(loop_stack):
    """A13-5: `ending` of a counter loop and `remaining` of a condition loop are ignored (kept as given)."""
    return [{"end": L["end"], "count": L["remaining"] if L["term"] == "always" else None,
             "term": None if L["term"] == "always" else L["term"],
             "snap": (L["ending"] or None) if L["term"] != "always" else None,
             "raw": L["ending"] if L["term"] == "always" else L["remaining"]} for L in loop_stack]


def from_frames(frames):
    out = []
    for f in frames:
        if f["term"] is None:
            out.append({"end": f["end"], "remaining": f["count"], "term": "always", "ending": f["raw"]})
        else:
            out.append({"end": f["end"], "remaining": f["raw"], "term": f["term"], "ending": bool(f["snap"])})
    return out


def next_is_sequential(S, frames, ins):
    """R15-5 (v0.15 second method): the next pc is pc + 1, judged on the state before the word: not the last delay
    slot, not the innermost loop end, not a nondelayed jump_pc6 outside a slot with valid fields that is known to be
    taken (O15-2: an undecidable condition is not)."""
    if S["slots"] == 1 or (not S["slots"] and frames and S["pc"] == frames[-1]["end"]):
        return False
    if ins["op"] == "jump_pc6" and S["slots"] == 0 and not ins["delayed"]:
        if ins["imm"] > 63 or (ins["else"] and (ins["cond"] == "always" or ins["cop"] == "nop")):
            return False
        try:
            return not cond_u(ins["cond"], S["status"], S["unknown"])
        except Fail:
            return True                                    # O15-2: undecided -> not known to be taken
    return True


def step2(S, frames, core=None, bound=True, hooks=None):
    """-> "ok" (S, frames mutated) or the error (S, frames unchanged). bound: ruling R15-5 (DOMAIN_V15, since v0.4).
    hooks (tests/v16_second.py): an object with branch_ops, branch_word and next_is_sequential (None: v0.13-v0.15)."""
    import copy
    b_ops = ("jump_pc6",) if hooks is None else hooks.branch_ops
    b_word = branch_word if hooks is None else hooks.branch_word
    n_seq = next_is_sequential if hooks is None else hooks.next_is_sequential
    if S["mode1"] & 0x0000A003 or S["status"] & S["unknown"]:
        return US
    p = S["pc"]
    if p not in S["pm"]:
        return BA
    ins = S["pm"][p]
    T, F = copy.deepcopy(S), copy.deepcopy(frames)
    try:
        snap = None
        if F and F[-1]["term"] and p == F[-1]["end"] - TEST_AT and not S["slots"]:
            snap = cond_u(F[-1]["term"], S["status"], S["unknown"])
        if bound and p + 1 >= ADDR and n_seq(S, frames, ins):
            return BA
        had_slots = S["slots"]
        nxt = "seq"
        if ins["op"] == "nop":
            pass
        elif ins["op"] in ("do_lce", "do_lce_r", "do_until"):
            do_word(ins, T, F)
        elif ins["op"] in b_ops:
            t = b_word(ins, T, F, core)
            if t is not None:
                nxt = t
        else:
            if ins["cop"] != "nop" or ins["else"] or ins["delayed"] or ins["count"]:
                raise Fail(UNS)
            single(ins, T, core)
        if snap is not None:
            F[len(frames) - 1]["snap"] = snap
        if nxt == "seq":
            if had_slots:
                T["slots"] = had_slots - 1
                nxt = S["target"] if T["slots"] == 0 else p + 1
            else:
                nxt = p + 1
        armed = ins["op"] in b_ops and T["slots"] == 2
        if not had_slots and not armed and F and p == F[-1]["end"]:
            f = F[-1]
            again = f["count"] > 1 if f["term"] is None else not f["snap"]
            if again:
                if f["term"] is None:
                    f["count"] -= 1
                else:
                    f["snap"] = None
                nxt = T["pc_stack"][-1]
            else:
                F.pop()
                T["pc_stack"].pop()
                nxt = p + 1
            if nxt >= ADDR:
                return BA
        T["pc"] = nxt
    except Fail as e:
        return e.error
    S.clear()
    S.update(T)
    frames[:] = F
    return "ok"


def run_program(S, stop, max_steps, core=None, bound=True, hooks=None):
    """S: program state (as generate_v13.dec_state), mutated. -> (error, steps, pc)."""
    frames = to_frames(S["loop_stack"])
    n = 0
    while True:
        if S["pc"] == stop and S["slots"] == 0:
            res = ("ok", n, S["pc"])
            break
        if n == max_steps:
            res = ("step_limit", n, S["pc"])
            break
        e = step2(S, frames, core, bound, hooks)
        if e != "ok":
            res = (e, n, S["pc"])
            break
        n += 1
    S["loop_stack"] = from_frames(frames)
    return res
