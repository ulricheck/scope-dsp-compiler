#!/usr/bin/env python3
"""module.cycles.probeext.* CTest driver: the flow cycle model on the probe-only forms P1-P5 (D-040,
include/lab/PROBE-EXT.md). Programs are assembled by `lab-asm --probe-ext --format obj`; every expected
value is hand-counted with the rules of module/CYCLES.md s.5/s.6. Offline only. Exit 0 pass, 1 fail.

usage: test_probeext_cycles.py CASE --asm LAB_ASM --work DIR
CASE: modify forms dot reject mutation
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
FLOW = os.path.join(MOD, "cycles", "flow_model.py")
sys.path.insert(0, os.path.join(MOD, "cycles"))

import flow_model  # noqa: E402

FAILS: list[str] = []
EXIT = "JUMP ret_sync (DB);\nNOP;\nNOP;"          # 3 cycles


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


# (name, body, trips, expected cycles or None for a refusal); X is replaced by the exit
MODIFY_CASES = [
    # MODIFY is a DAG use (entry margin +1) and a DAG write (HYP-C3: the next DAG use +1)
    ("modify then DAG use", "MODIFY (I0, M0);\nR1 = DM(I0, M0);\nX", {}, 2 + 2 + 3),
    ("modify then compute", "MODIFY (I0, M0);\nF1 = F1 + F1;\nX", {}, 2 + 1 + 3),
    ("DAG write then modify", "R0 = 0x0;\nM0 = 1;\nMODIFY (I0, M0);\nX", {}, 1 + 1 + 2 + 3),
    ("modify then a Type 15 store of STKY", "F1 = F1 + F1;\nMODIFY (I1, M1);\nDM(_out0, I7) = STKY;\nX", {},
     1 + 1 + 2 + 3),
    ("modify after a compute (no stall)", "F1 = F1 + F1;\nMODIFY (I1, M1);\nF2 = F2 + F2;\nX", {}, 1 + 1 + 1 + 3),
]
FORM_CASES = [
    # P1: system register stores, 1 cycle each (read latency 0, UM Tables 3-2/3-3); no DAG write
    ("P1 Type 14 stores", "F1 = F1 + F1;\nDM(_priv + 0) = ASTAT;\nDM(_priv + 1) = STKY;\n"
     "DM(_priv + 2) = CURLCNTR;\nDM(_priv + 3) = LCNTR;\nX", {}, 5 + 3),
    ("P1 Type 15 stores", "F1 = F1 + F1;\nDM(_out0, I7) = ASTAT;\nDM(_out0, I7) = STKY;\n"
     "DM(_out0, I7) = CURLCNTR;\nDM(_out0, I7) = LCNTR;\nX", {}, 5 + 3),
    ("P1 Type 15 store at entry (margin)", "DM(_out0, I7) = ASTAT;\nX", {}, 2 + 3),
    # P2: conditional non-delayed jump with compute: the worse of taken (+2) and not taken
    ("P2 taken path longer", "R1 = 0x0;\nCOMP(F1, F1);\nIF EQ JUMP (PC, b), F2 = F2 + F2;\nF1 = F1 + F1;\nb: X",
     {}, 1 + 1 + 1 + 2 + 3),
    ("P2 fall-through longer", "IF EQ JUMP (PC, b), F2 = F2 + F2;\nF1 = F1 + F1;\nF1 = F1 + F1;\n"
     "F1 = F1 + F1;\nF1 = F1 + F1;\nb: X", {}, 1 + 4 + 3),
    # P4: conditional Type 3, 1 cycle on both outcomes, DAG use after a DAG write +1
    ("P4 conditional load and store", "M0 = 1;\nIF EQ R1 = DM(I0, M0);\nIF NE DM(I0, M0) = R1;\nX", {},
     1 + 2 + 1 + 3),
]
DOT_CASES = [
    # P5: 1 (DO) + N x worst pass; 3-word loops exit without overhead (UM Table 3-10)
    ("3-word condition loop N=1", "F0 = F0 + F0;\nDO e UNTIL EQ;\nF1 = F1 + F1;\nF2 = F2 + F2;\ne: F3 = F3 + F3;\nX",
     {1: 1}, 1 + 1 + 1 * 3 + 3),
    ("3-word condition loop N=4", "F0 = F0 + F0;\nDO e UNTIL EQ;\nF1 = F1 + F1;\nF2 = F2 + F2;\ne: F3 = F3 + F3;\nX",
     {1: 4}, 1 + 1 + 4 * 3 + 3),
    ("3-word condition loop N=7, GT", "F0 = F0 + F0;\nDO e UNTIL GT;\nF1 = F1 + F1;\nF2 = F2 + F2;\n"
     "e: F3 = F3 + F3;\nX", {1: 7}, 1 + 1 + 7 * 3 + 3),
    # HYP-C4: 1- and 2-word condition loops +2 for every N
    ("2-word condition loop N=2 (+2)", "F0 = F0 + F0;\nDO e UNTIL NE;\nF1 = F1 + F1;\ne: F2 = F2 + F2;\nX",
     {1: 2}, 1 + 1 + 2 * 2 + 2 + 3),
    ("1-word condition loop N=5 (+2)", "F0 = F0 + F0;\nDO e UNTIL LT;\ne: F1 = F1 + F1;\nX",
     {1: 5}, 1 + 1 + 5 + 2 + 3),
    # MODIFY at the loop end, DAG use at the loop start: every pass pays the stall
    ("condition loop, MODIFY at e, DAG use at b", "DO e UNTIL LE;\nR1 = DM(I0, M0);\nF1 = F1 + F1;\n"
     "e: MODIFY (I0, M0);\nX", {0: 3}, 1 + 3 * (2 + 1 + 1) + 3),
    # an outer condition loop ending two words after its inner counter loop (UM p. 3-30)
    ("outer condition loop, inner counted loop", "DO eo UNTIL GE;\nLCNTR = 2, DO ei UNTIL LCE;\nF1 = F1 + F1;\n"
     "F2 = F2 + F2;\nei: F3 = F3 + F3;\nF4 = F4 + F4;\neo: F5 = F5 + F5;\nX", {0: 2}, 1 + 2 * (1 + 2 * 3 + 2) + 3),
    ("counted loop holding a condition loop", "LCNTR = 2, DO eo UNTIL LCE;\nDO ei UNTIL EQ;\nF1 = F1 + F1;\n"
     "F2 = F2 + F2;\nei: F3 = F3 + F3;\neo: F4 = F4 + F4;\nX", {1: 3}, 1 + 2 * (1 + 3 * 3 + 1) + 3),
]
REJECT_CASES = [
    ("condition loop without a bound", "DO e UNTIL EQ;\nF1 = F1 + F1;\nF2 = F2 + F2;\ne: F3 = F3 + F3;\nX", {},
     None),
    ("condition loop with bound 0", "DO e UNTIL EQ;\nF1 = F1 + F1;\nF2 = F2 + F2;\ne: F3 = F3 + F3;\nX", {0: 0},
     None),
    ("bound on a word that is no loop", "F0 = F0 + F0;\nDO e UNTIL EQ;\nF1 = F1 + F1;\nF2 = F2 + F2;\n"
     "e: F3 = F3 + F3;\nX", {0: 3, 1: 3}, None),
    ("branch in the last three words of a condition loop", "DO e UNTIL EQ;\nF1 = F1 + F1;\n"
     "IF EQ JUMP (PC, x), F2 = F2 + F2;\nF2 = F2 + F2;\ne: F3 = F3 + F3;\nx: X", {0: 3}, None),
    ("outer condition loop ending one word after the inner loop", "DO eo UNTIL GE;\n"
     "LCNTR = 2, DO ei UNTIL LCE;\nF1 = F1 + F1;\nF2 = F2 + F2;\nei: F3 = F3 + F3;\neo: F4 = F4 + F4;\nX",
     {0: 2}, None),
]


def source(body: str) -> str:
    return (".SEGMENT /PM seg_sync;\n.EXTERN ret_sync, input0, _out0, _priv;\n.GLOBAL t_sync;\nt_sync:\n"
            + body.replace("X", EXIT) + "\n.ENDSEG;\n")


def assemble(a, body: str) -> dict:
    p = os.path.join(a.work, "probe.s")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(source(body))
    r = subprocess.run([a.asm, "--probe-ext", "--format", "obj", p], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"lab-asm --probe-ext refused the probe: {r.stderr.strip()}")
    return json.loads(r.stdout)


def cycles(fm, obj: dict, trips: dict, verbose: bool = True) -> int | None:
    try:
        return fm.model_words([int(w, 16) for w in obj["words"]], obj["relocs"], dict(trips))["sync_cycles"]
    except fm.FlowError as e:
        if verbose:
            print(f"  refused: {e}")
        return None


def run_cases(a, cases, fm=flow_model, report=True) -> int:
    bad = 0
    for name, body, trips, want in cases:
        try:
            obj = assemble(a, body)
        except RuntimeError as e:
            check(False, f"{name}: {e}")
            bad += 1
            continue
        got = cycles(fm, obj, trips, report)
        if got != want:
            bad += 1
            if report:
                check(False, f"{name}: {got} != {want}")
        elif report:
            print(f"ok {name}: {got}")
    return bad


def raw_refusals(a):
    """Words lab-asm never emits for P3/P5, built from a valid probe word: the model must refuse them."""
    obj = assemble(a, "MODIFY (I0, M0);\nF1 = F1 + F1;\nX")
    mod = int(obj["words"][0], 16)
    check(mod >> 40 == 0x04, f"MODIFY word {mod:012x} is not Type 7")
    words = [int(w, 16) for w in obj["words"]]
    for what, w in (("conditional MODIFY (COND EQ)", mod & ~(0x1F << 33)),
                    ("MODIFY with a compute", mod | 0x0F8000),
                    ("DAG2 MODIFY (G = 1)", mod | (1 << 38)),
                    ("MODIFY with blank bit 39 set", mod | (1 << 39))):
        try:
            flow_model.model_words([w] + words[1:], obj["relocs"])
            check(False, f"flow model accepted {what}")
        except flow_model.FlowError as e:
            print(f"ok refused {what}: {e}")
    obj = assemble(a, "DO e UNTIL EQ;\nF1 = F1 + F1;\nF2 = F2 + F2;\ne: F3 = F3 + F3;\nX")
    do = int(obj["words"][0], 16)
    check(do >> 40 == 0x0E and (do >> 33) & 0x1F == 0, f"DO UNTIL EQ word {do:012x} is not Type 13 TERM EQ")
    words = [int(w, 16) for w in obj["words"]]
    for what, w in (("DO UNTIL LCE (TERM 15)", do | (15 << 33)), ("DO UNTIL FOREVER (TERM 31)", do | (31 << 33)),
                    ("Type 13 with blank bit 24 set", do | (1 << 24))):
        try:
            flow_model.model_words([w] + words[1:], obj["relocs"], {0: 3})
            check(False, f"flow model accepted {what}")
        except flow_model.FlowError as e:
            print(f"ok refused {what}: {e}")


def t_modify(a):
    run_cases(a, MODIFY_CASES)
    raw_refusals(a)
    m = flow_model.model_words([int(w, 16) for w in assemble(a, MODIFY_CASES[0][1])["words"]],
                               assemble(a, MODIFY_CASES[0][1])["relocs"])
    check(m["stalls"] == [0, 1], f"MODIFY stalls {m['stalls']} != [0, 1]")
    check(m["per_instruction"][0]["form"] == "T7 MODIFY (I0, M0)", "MODIFY form name")


def t_forms(a):
    run_cases(a, FORM_CASES)
    # a conditional Type 3 load into a DAG register (raw: UREG of a P4 load set to I2) is a DAG write
    obj = assemble(a, "IF EQ R1 = DM(I0, M0);\nR2 = DM(I0, M0);\nX")
    words = [int(w, 16) for w in obj["words"]]
    base = flow_model.model_words(words, obj["relocs"])["sync_cycles"]
    check(base == 2 + 1 + 3, f"P4 load then DAG use: {base} != 6")
    w0 = (words[0] & ~(0xFF << 23)) | (0x12 << 23)
    got = flow_model.model_words([w0] + words[1:], obj["relocs"])["sync_cycles"]
    check(got == 2 + 2 + 3, f"Type 3 load into I2 then DAG use: {got} != 7")


def t_dot(a):
    run_cases(a, DOT_CASES)
    # worst case over 1..N: the bound grows by exactly one pass per extra allowed pass
    body = DOT_CASES[0][1]
    obj = assemble(a, body)
    prev = None
    for n in range(1, 9):
        m = flow_model.model_words([int(w, 16) for w in obj["words"]], obj["relocs"], {1: n})
        lp = m["loops"][0]
        check(lp["type"] == "condition" and lp["max"] == n and lp["pass_max"] == 3, f"loop report for N={n}: {lp}")
        if prev is not None:
            check(m["sync_cycles"] - prev == 3, f"N={n}: bound does not grow by one pass")
        prev = m["sync_cycles"]


def t_reject(a):
    run_cases(a, REJECT_CASES)
    raw_refusals(a)


MUTATIONS = [  # (what, exact text in flow_model.py, replacement); each must break at least one hand count
    ("MODIFY not a DAG write", 'ins["dag_write"] = True     # HYP-C3', 'ins["dag_write"] = False    # HYP-C3'),
    ("MODIFY not a DAG use", 'ins["dag_use"] = True       # a modify', 'ins["dag_use"] = False      # a modify'),
    ("condition loop counted once", 'r = c + lp["max"] * body + short',
     'r = c + (1 if lp["type"] == "condition" else lp["max"]) * body + short'),
    ("no short-loop overhead for condition loops", 'short = 2 if lp["length"] <= 2 else 0', 'short = 0'),
    ("conditional jump: taken path only",
     'taken = c + (cost[k + 1] + cost[k + 2] if x["delayed"] else 2) + best(x["target"], ctx)\n'
     '            r = taken if x["cond"] == COND_TRUE else max(taken, c + best(k + 1, ctx))',
     'taken = c + (cost[k + 1] + cost[k + 2] if x["delayed"] else 2) + best(x["target"], ctx)\n'
     '            r = taken'),
    ("non-delayed jump without the +2", 'taken = c + (cost[k + 1] + cost[k + 2] if x["delayed"] else 2) + best(',
     'taken = c + (cost[k + 1] + cost[k + 2] if x["delayed"] else 0) + best('),
    ("Type 3 load into a DAG register not a write",
     'ins["dag_write"] = not _bits(w, 31, 31) and _is_dag_ureg(_bits(w, 30, 23))', 'ins["dag_write"] = False'),
    ("MODIFY costs 2", 'cost = [1 + s for s in stall]',
     'cost = [1 + s + (1 if x.get("form", "").startswith("T7") else 0) for x, s in zip(ins, stall)]'),
]


def mutant(src: str, old: str, new: str) -> types.ModuleType:
    if src.count(old) != 1:
        raise RuntimeError(f"mutation anchor not unique in flow_model.py: {old!r}")
    spec = importlib.util.spec_from_loader("flow_model_mutant", loader=None)
    m = importlib.util.module_from_spec(spec)
    exec(compile(src.replace(old, new), FLOW + " (mutant)", "exec"), m.__dict__)  # noqa: S102
    return m


def t_mutation(a):
    with open(FLOW, encoding="utf-8") as fh:
        src = fh.read()
    cases = MODIFY_CASES + FORM_CASES + DOT_CASES + REJECT_CASES
    check(run_cases(a, cases, report=False) == 0, "unmutated model does not match every hand count")
    raw = assemble(a, "IF EQ R1 = DM(I0, M0);\nR2 = DM(I0, M0);\nX")
    rw = [int(w, 16) for w in raw["words"]]
    rw[0] = (rw[0] & ~(0xFF << 23)) | (0x12 << 23)
    for what, old, new in MUTATIONS:
        try:
            fm = mutant(src, old, new)
        except RuntimeError as e:
            check(False, str(e))
            continue
        broken = run_cases(a, cases, fm, report=False)
        try:
            broken += fm.model_words(rw, raw["relocs"])["sync_cycles"] != 7
        except fm.FlowError:
            broken += 1
        check(broken > 0, f"mutation '{what}' is not caught by any hand count")
        print(f"ok mutation '{what}': {broken} case(s) fail")


CASES = {"modify": t_modify, "forms": t_forms, "dot": t_dot, "reject": t_reject, "mutation": t_mutation}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=sorted(CASES))
    ap.add_argument("--asm", required=True)
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    CASES[a.case](a)
    print(f"{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
