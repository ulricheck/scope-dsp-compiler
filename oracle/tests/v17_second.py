"""Second method for contract v0.17 (DOMAIN_V17.md), written without v17_exact.

The v0.16 second method (tests/v16_second.py) for every v0.16 op, with:
- the three forms written from the DOMAIN_V17 table: BIT SET / CLR need imm == 1 << 16 (MODE1 |= / &= ~ that
  bit); MODE1 = DM(a) needs a in a readable region and in DM (bad_address) and a word w with w XOR MODE1 in
  {0, 1 << 16} (unsupported_state); status and unknown flags copied;
- the safe set built by name from the DOMAIN_V17 section 3 wording (not from v17_exact.SAFE): nop, load_imm, the
  "_i32" ops that are not conversions, every shifter op, every "dm_load*" / "dm_store*" op, the "dag_" ops and
  modify;
- programs: the three forms are run as a NOP through the v0.16 program interpreter (pc, slots, loops, the B4 test,
  R15-5), then the MODE1 effect of the form is applied on top;
- the refusals against the outcome without them: settling gives way to unsupported / bad_register / bad_sequence
  (R17-1) and beats every other error but the R15-5 bound (Open); the slot / any-loop-end refusal (R17-3) needs
  the form to succeed or fail as unsupported (otherwise Open); both refusals together: Open.
"""
import copy

import v13_second as s13
import v16_second as s16

US, UNS, BA = s13.US, s13.UNS, s13.BA
FLAGS, BIT = s13.FLAGS, s13.BIT
BIT16 = 1 << 16
FORMS = ("mode1_load_abs", "bit_set_mode1", "bit_clr_mode1")


class Open(Exception):
    """DOMAIN_V17 does not order the two outcomes."""


def safe(op):
    if op in ("nop", "load_imm", "modify"):
        return True
    if op.endswith("_i32"):
        return not op.startswith("float")
    if op in s16.SHIFTERS:
        return True
    return op.startswith(("dm_load", "dm_store", "dag_"))


def form_effect(ins, mode1, dm, regions):
    """-> ("ok", new MODE1) or ("err", error) for one of the three forms."""
    op = ins["op"]
    if op != "mode1_load_abs":
        if ins["imm"] != BIT16:
            return ("err", US)
        return ("ok", mode1 | BIT16 if op == "bit_set_mode1" else mode1 & ~BIT16)
    a = ins["imm"]
    if a not in dm or not any(g["readable"] and g["first"] <= a <= g["last"] for g in regions):
        return ("err", BA)
    if (dm[a] ^ mode1) not in (0, BIT16):
        return ("err", US)
    return ("ok", dm[a])


# ---------------------------------------------------------------- rows

def err_row(e):
    return {"status": e, "computed": None, "result": None, "dag_out": None, "dm_out": None, "status_out": None,
            "mode1_out": None, "settling_out": None}


def plain_row(ins, m, as_row):
    if ins["op"] in FORMS:
        if m["mode1"] & 0x0000A003 or m["status"] & m["unknown"]:
            return err_row(US)
        o = form_effect(ins, m["mode1"], m["dm"], m["regions"])
        if o[0] == "err":
            return err_row(o[1])
        return {"status": "ok", "computed": True, "result": {"unknown": [f for f in FLAGS if m["unknown"] & BIT[f]]},
                "dag_out": {}, "dm_out": {}, "status_out": f"{m['status']:06x}", "mode1_out": f"{o[1]:08x}",
                "settling_out": True}
    out = as_row(s16.run(ins, m, m["unknown"]))
    if out["status"] == "ok":
        out.update(mode1_out=f"{m['mode1']:08x}", settling_out=False)
    else:
        out.update(mode1_out=None, settling_out=None)
    return out


def row(ins, m, settling, as_row, rules=None):
    """The outcome keys of a lab.v17ops.v1 row. rules: mutation switches (tests)."""
    r = rules or {}
    if m["mode1"] & 0x0000A003 or m["status"] & m["unknown"]:
        return err_row(US)
    if settling and not r.get("no_settling") and not r.get("safe", safe)(ins["op"]):
        base = plain_row(ins, m, as_row)["status"]
        if base in (UNS, s13.BR) and not r.get("settling_first"):
            return err_row(base)
        return err_row(US)
    out = plain_row(ins, m, as_row)
    if r.get("flag_kept") and out["status"] == "ok" and settling:
        out["settling_out"] = True
    return out


# ---------------------------------------------------------------- programs

NOP = {"op": "nop", "cond": "always", "rn": 0, "rx": 0, "ry": 0, "ra": 0, "rs": 0, "rxa": 0, "rya": 0, "ireg": 0,
       "mreg": 0, "imm": 0, "dag": "none", "cop": "nop", "else": False, "delayed": False, "count": 0}


def attempt(S, frames, rules):
    """The step without the v0.17 refusals. -> "ok" (S, frames mutated) or the error (unchanged)."""
    p = S["pc"]
    ins = S["pm"].get(p)
    if ins is not None and ins["op"] in FORMS:
        T, F = copy.deepcopy(S), copy.deepcopy(frames)
        T["pm"] = dict(S["pm"])
        T["pm"][p] = NOP
        e = s13.step2(T, F, s16.core16, True, s16.HOOKS)
        if e != "ok":
            return e
        if ins["cop"] != "nop" or ins["else"] or ins["delayed"] or ins["count"]:
            return UNS
        o = form_effect(ins, S["mode1"], S["dm"], S["regions"])
        if rules.get("any_mask") and ins["op"] != "mode1_load_abs":
            o = ("ok", S["mode1"] | ins["imm"] if ins["op"] == "bit_set_mode1" else S["mode1"] & ~ins["imm"])
        if o[0] == "err":
            return o[1]
        T["pm"] = S["pm"]
        T["mode1"] = o[1]
        T["settling"] = True
        S.clear()
        S.update(T)
        frames[:] = F
        return "ok"
    e = s13.step2(S, frames, s16.core16, True, s16.HOOKS)
    if e == "ok" and not rules.get("flag_kept"):
        S["settling"] = False
    return e


def step(S, frames, rules=None):
    r = rules or {}
    if S["mode1"] & 0x0000A003 or S["status"] & S["unknown"]:
        return US
    p = S["pc"]
    if p not in S["pm"]:
        return BA
    ins = S["pm"][p]
    pos = False
    if ins["op"] in FORMS:
        if S["slots"] and not r.get("no_slot"):
            pos = True
        ends = [f["end"] for f in frames] if not r.get("innermost_only") else [f["end"] for f in frames[-1:]]
        if not S["slots"] and p in ends and not r.get("no_loop_end"):
            pos = True
    settle = S["settling"] and not r.get("no_settling") and not r.get("safe", safe)(ins["op"])
    if pos and settle:
        raise Open("two refusals")
    if settle:
        base = attempt(copy.deepcopy(S), copy.deepcopy(frames), r)
        if base in (UNS, s13.BR, s13.BS) and not r.get("settling_first"):
            return base
        if base == BA and p + 1 >= s13.ADDR and s16.next_is_sequential(S, frames, ins):
            raise Open("settling against the R15-5 bound")
        return US
    if pos:
        base = attempt(copy.deepcopy(S), copy.deepcopy(frames), r)
        if base not in ("ok", UNS):
            raise Open(f"position refusal against {base}")
        return UNS
    return attempt(S, frames, r)


def run_program(S, stop, max_steps, rules=None):
    frames = s13.to_frames(S["loop_stack"])
    n = 0
    while True:
        if S["pc"] == stop and S["slots"] == 0:
            res = ("ok", n, S["pc"])
            break
        if n == max_steps:
            res = ("step_limit", n, S["pc"])
            break
        e = step(S, frames, rules)
        if e != "ok":
            res = (e, n, S["pc"])
            break
        n += 1
    S["loop_stack"] = s13.from_frames(frames)
    return res
