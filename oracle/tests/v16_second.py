"""Second method for contract v0.16 (DOMAIN_V16.md), written without v16_exact.

The v0.15 second method (tests/v15_second.py: concrete status, brute force over the unknown flags, its own program
interpreter in tests/v13_second.py) with a v0.16 core:
- SSFR: where the v0.15 method rejects mul_ssfr with unsupported_number and (x, y) is not (-2^31, -2^31), the
  result is Python's round() of the exact Fraction x * y / 2^31 (round half to even), written as a 32-bit word;
  mn = R < 0, mv = mu = mi = 0, every other flag copied from the input;
- IF SZ / IF NOT SZ on one instruction: the field and register checks written out per op family (Type 3 move
  registers, the _i immediate rules, multifunction register banks, the register fields of the compute), then the
  condition on the concrete sz bit, then the v0.15 core on the unconditional op. An unknown sz is handled by the
  brute force (both values give different outcomes: unsupported_state);
- sz after a shifter op other than BTST: "U" (written unknown). BTST with p outside 0..127 (Q16-1): Open.
Programs: branch words for jump / jump_pc / call / call_pc / rts / jump_pc6 / call_pc6 with every condition, an
explicit PC stack and the DOMAIN_V4-V7 / B1 rules, and R15-5 with "known taken" for every branch op.
"""
from fractions import Fraction

import v11_exact as v11
import v12_second as s12
import v13_second as s13
import v15_second as s15

FLAGS, BIT, M32, SIGN = s13.FLAGS, s13.BIT, s13.M32, s13.SIGN
NUM, US, BR, UNS, BS = s13.NUM, s13.US, s13.BR, s13.UNS, s13.BS
Fail = s13.Fail
ADDR = 1 << 24
SZC = ("sz", "not_sz")
ALL_CONDS = ("always", "eq", "ne", "lt", "ge", "le", "gt") + SZC
SHIFT_BASES = ("lshift", "ashift", "rot", "or_lshift", "or_ashift", "bclr", "bset", "btgl", "btst", "fdep", "fdep_se",
               "or_fdep", "or_fdep_se", "fext", "fext_se")
SHIFTERS = tuple(b + s for b in SHIFT_BASES for s in ("_r", "_i"))
FIELD_BASES = ("fdep", "fdep_se", "or_fdep", "or_fdep_se", "fext", "fext_se")


# ---------------------------------------------------------------- single instructions

def ssfr_value(x, y):
    """round(x * y / 2^31) with x, y read as int32, ties to even (Fraction.__round__)."""
    return round(Fraction(s12.s32(x) * s12.s32(y), 1 << 31))


def precheck(ins):
    """The errors v0.16 reports before the condition: -> error or None."""
    op = ins["op"]
    if op == "modify":
        return UNS                                        # A13-6: a condition on MODIFY
    if op in ("dm_load_post", "dm_store_post"):
        return BR if ins["rn"] > 15 or ins["ireg"] > 7 or ins["mreg"] > 7 else None
    if op in SHIFTERS:
        base = op[:-2]
        if op.endswith("_i"):
            imm = ins["imm"]
            if imm > 0xFFF:
                return UNS
            if base not in FIELD_BASES and (imm >> 8) != (0xF if imm & 0x80 else 0):
                return UNS
            regs = ("rx",) if base == "btst" else ("rn", "rx")
        else:
            regs = ("rx", "ry") if base == "btst" else ("rn", "rx", "ry")
        return BR if any(ins[f] > 15 for f in regs) else None
    if op in v11.MF_OPS:
        return None if v11._mf_registers(op, ins) else BR
    table = v11.V3_OPS if op in v11.V3_OPS else v11.V8_OPS
    if op not in table:
        raise ValueError(f"{op} takes no condition")
    return BR if any(ins[f] > 15 for f in table[op][0]) else None


def core16(ins, m):
    """Concrete status. -> ("err", e) or ("ok", computed, result, flags, dag_out, dm_out)."""
    op = ins["op"]
    if ins["cond"] in SZC:
        if m["mode1"] & 0x0000A003:
            return ("err", US)
        e = precheck(ins)
        if e:
            return ("err", e)
        sz = bool(m["status"] & BIT["sz"])
        if sz != (ins["cond"] == "sz"):
            return ("ok", False, {}, s12.flags_of(m["status"]), {}, {})
        ins = dict(ins, cond="always")
    out = s15.core15(ins, m)
    if op == "mul_ssfr" and out == ("err", NUM) and not (m["r"][ins["rx"]] == SIGN and m["r"][ins["ry"]] == SIGN):
        r = ssfr_value(m["r"][ins["rx"]], m["r"][ins["ry"]])
        fl = dict(s12.flags_of(m["status"]), mn=int(r < 0), mv=0, mu=0, mi=0)
        return ("ok", True, {ins["rn"]: (r & M32, 0)}, fl, {}, {})
    if out[0] == "ok" and out[1] and op in SHIFTERS:
        if op == "btst_r" and not 0 <= s12.s32(m["r"][ins["ry"]]) <= 127:
            raise s12.Open("Q16-1")
        if not op.startswith("btst"):
            out = out[:3] + (dict(out[3], sz="U"),) + out[4:]
    return out


def run(ins, m, unknown):
    return s13.run(ins, m, unknown, core16)


# ---------------------------------------------------------------- programs

def cond_u16(c, st, unknown):
    if c in SZC:
        if unknown & BIT["sz"]:
            raise Fail(US)
        return bool(st & BIT["sz"]) == (c == "sz")
    return s13.cond_u(c, st, unknown)


def fields_ok(ins):
    op, c, cop, els, dl = ins["op"], ins["cond"], ins["cop"], ins["else"], ins["delayed"]
    if c not in ALL_CONDS or ins["count"]:
        return False
    if op in ("jump", "jump_pc", "call", "call_pc") and (ins["imm"] >> 24 or cop != "nop" or els):
        return False
    if op == "rts" and ins["imm"]:
        return False
    if op in ("jump_pc6", "call_pc6") and ins["imm"] > 63:
        return False
    if els and (c == "always" or cop == "nop"):
        return False
    if cop != "nop" and not els and c != "always" and not (op == "jump_pc6" and not dl):
        return False
    return True


def branch_word(ins, S, frames, core=None):
    """Every branch op. -> next pc or None (pc + 1)."""
    op, p = ins["op"], S["pc"]
    if not fields_ok(ins):
        raise Fail(UNS)
    comp = None
    if ins["cop"] != "nop":
        comp = dict(ins, op=ins["cop"], cond="always", imm=0, dag="none", ireg=0, mreg=0)
        if not s13.cop_registers_ok(comp):
            raise Fail(BR)
    if S["slots"]:
        raise Fail(BS)
    if frames:
        raise Fail(US)
    taken = cond_u16(ins["cond"], S["status"], S["unknown"])
    if comp is not None and taken != ins["else"]:
        s13.single(comp, S, core or core16)
    if not taken:
        return None
    imm = ins["imm"]
    if op == "rts":
        if not S["pc_stack"]:
            raise Fail(US)
        t = S["pc_stack"][-1]
    elif op in ("jump", "call"):
        t = imm
    elif op in ("jump_pc", "call_pc"):
        t = p + (imm - ADDR if imm >= 1 << 23 else imm)
    else:
        t = p + (imm - 64 if imm >= 32 else imm)
    if not 0 <= t < ADDR:
        raise Fail(US)
    if op in ("call", "call_pc", "call_pc6"):
        ret = p + 3 if ins["delayed"] else p + 1
        if ret >= ADDR or len(S["pc_stack"]) >= 28:
            raise Fail(US)
        S["pc_stack"].append(ret)
    elif op == "rts":
        S["pc_stack"].pop()
    if ins["delayed"]:
        S["slots"], S["target"] = 2, t
        return p + 1
    return t


def next_is_sequential(S, frames, ins):
    """R15-5 for every branch op (judged on the state before the word)."""
    if S["slots"] == 1 or (not S["slots"] and frames and S["pc"] == frames[-1]["end"]):
        return False
    if ins["op"] in BRANCHES and not S["slots"] and not ins["delayed"]:
        if not fields_ok(ins):
            return False
        try:
            return not cond_u16(ins["cond"], S["status"], S["unknown"])
        except Fail:
            return True
    return True


BRANCHES = ("jump", "jump_pc", "call", "call_pc", "rts", "jump_pc6", "call_pc6")


class _Hooks:
    pass


HOOKS = _Hooks()
HOOKS.branch_ops = BRANCHES
HOOKS.branch_word = branch_word
HOOKS.next_is_sequential = next_is_sequential


def run_program(S, stop, max_steps, core=None, bound=True):
    return s13.run_program(S, stop, max_steps, core or core16, bound, HOOKS)
