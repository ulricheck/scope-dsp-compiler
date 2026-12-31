#!/usr/bin/env python3
"""Worst-case cycle bound for relocatable sync kernels with branches, calls and loops.

Extension of cycle_model.py (straight-line contract v0.2 kernels) for the
G4 kernel modules (include/lab/MODULE-PACKAGING.md s.4). Input: the words and
relocations of a lab.obj.v1 object (s.3). Output: a static upper bound on the
cycles of one sync call, which the module writer emits as syncCycles.

The model classifies each 48-bit word by its TR instruction type (bit fields as
in assembler/ENCODING.md, TR pp. A-32..A-77) and walks the control-flow graph:

- every instruction costs 1 cycle (UM p. 13-1), plus
- 2 cycles for a non-delayed taken branch, CALL or RTS (UM p. 13-1, Table 12-22);
- 1 cycle when an instruction that addresses data through a DAG (Types 3, 4,
  15) may directly follow an instruction that writes any DAG register (UM p.
  13-4). The predecessor set is conservative: the previous word, the last delay
  slot of every delayed transfer to the word, the loop end for a loop start and
  every RTS delay slot for a return point. The entry word is assumed to follow a
  DAG write (HYP-C1, the entry margin of cycle_model.py);
- a counted loop costs 1 (the DO) + N x the worst single pass of its body, plus
  2 cycles if it is a 1-instruction loop with N <= 2 or a 2-instruction loop
  with N = 1 (UM pp. 3-28/3-29 and 13-4);
- N is the immediate LCNTR value (Type 12, DATA 39-24) or, for LCNTR = ureg,
  an upper bound given by the caller (`trips`, keyed by the word index of the
  DO). A register count without a bound is refused (HYP-C2: the bound is taken
  from the kernel's guard, documented per kernel in kernels/modules.tsv);
- a condition loop DO <label> UNTIL cond (Type 13, probe-only form P5 of
  include/lab/PROBE-EXT.md; TERM EQ NE LT GE LE GT) has no static trip count:
  it needs a caller bound N on its passes (`trips`, HYP-C2) and costs 1 + N x
  the worst single pass, the worst case over 1..N passes (UM pp. 3-25/3-26:
  the exit of a loop of >= 3 words has no overhead). 1- and 2-word condition
  loops add 2 cycles for every N (HYP-C4, conservative). An outer condition
  loop must end at least two words after an inner loop (UM p. 3-30);
- MODIFY (Ia, Mb) (Type 7, probe-only form P3) costs 1, is a DAG use (a modify
  instruction, UM pp. 4-16, 13-4) and is counted as a DAG write (HYP-C3,
  conservative: the UM names only DAG register loads);
- stores of ASTAT, STKY, CURLCNTR, LCNTR (Types 14/15, probe-only P1) cost 1
  (read latency 0, UM Tables 3-2/3-3); a conditional Type 3 access (P4) costs
  1 on both outcomes, and a conditional jump takes the worse of both outcomes;
- contract v0.17 (IR-SUBSET-V16.md): BIT SET / BIT CLR MODE1 data32 (Type 18, TR p. A-72) and
  the Type 14 MODE1 load and store cost 1 cycle each with no stall (HYP-C5: the UM gives MODE1
  an effect latency of one cycle, Table 3-3 p. 3-9, which the kernel covers with a settling-safe
  next instruction; no extra cycle is counted). They are not DAG writes.

The model refuses what it cannot bound: backward branches (loops only through
DO UNTIL), branches into or out of a loop body, branches in the last three
words of a loop or in a delay slot, recursion, conditional exits, PM data
accesses, Type 1/5/10/16/19/20 words, Type 18 other than BIT SET/CLR MODE1, Type 7 other than MODIFY (Ia, Mb), Type 13
with another termination code, a zero loop count and any path that
falls off the end of the code. All costs assume internal memory with no block
conflict (cycle_model.CONDITIONS, checked at link time by check_placement).
"""
from __future__ import annotations

import argparse
import json
import sys

COND_TRUE = 31
# DO UNTIL termination codes accepted for Type 13 (UM Table 3-4, pp. 3-13..3-15; PROBE-EXT.md P5)
TERM_ALLOWED = {0: "EQ", 1: "LT", 2: "LE", 16: "NE", 17: "GE", 18: "GT"}
UREG_MODE1 = 0x7B          # TR Table A-9 (assembler/ENCODING.md)
SREG_MODE1 = 0xB           # Type 18 SREG code of MODE1 (assembler/ENCODING.md, TEST against asm21k)


class FlowError(Exception):
    pass


def _bits(w: int, hi: int, lo: int) -> int:
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


def _sext(v: int, n: int) -> int:
    return v - (1 << n) if v & (1 << (n - 1)) else v


def _is_dag_ureg(u: int) -> bool:
    return 1 <= (u >> 4) <= 4          # I, M, L, B columns (TR Table A-9)


def classify(i: int, w: int, reloc: dict | None, n: int) -> dict:
    """Decode the control-flow-relevant fields of word i (TR Appendix A)."""
    top = w >> 40
    ins = {"idx": i, "word": f"{w:012x}", "kind": "op", "dag_use": False, "dag_write": False}
    if w == 0:
        ins["form"] = "T21 nop"
        return ins
    if top == 0x01:
        ins["form"] = "T2 compute"
    elif top == 0x02:
        ins["form"] = "T6 shift immediate"
    elif top == 0x0F:
        ins["form"] = "T17 ureg = data32"
        ins["dag_write"] = _is_dag_ureg(_bits(w, 39, 32))
    elif top in (0x10, 0x11):
        ins["form"] = "T14 DM(addr32) access"
        if _bits(w, 39, 32) == UREG_MODE1:
            # contract v0.17 MODE1 = DM(addr32) (107b...) and v0.11 DM(addr32) = MODE1 (117b...): HYP-C5,
            # 1 cycle, no stall (the MODE1 effect latency is the kernel's settling rule, DOMAIN_V17 s.3)
            ins["form"] = "T14 MODE1 load" if top == 0x10 else "T14 MODE1 store"
        ins["dag_write"] = top == 0x10 and _is_dag_ureg(_bits(w, 39, 32))
    elif top in (0x12, 0x13):
        raise FlowError(f"word {i}: Type 14 PM data access (cache effects, UM p. 13-2) not modelled")
    elif 0xA0 <= top <= 0xAF:
        ins["form"] = "T15 DM(data32, Ik) access"
        ins["dag_use"] = True
        ins["dag_write"] = not (top & 1) and _is_dag_ureg(_bits(w, 39, 32))
    elif 0xB0 <= top <= 0xBF:
        raise FlowError(f"word {i}: Type 15 PM data access not modelled")
    elif 0x40 <= top <= 0x5F:
        if _bits(w, 32, 32):
            raise FlowError(f"word {i}: Type 3 PM data access not modelled")
        cond = _bits(w, 37, 33)
        # A conditional access (P4) costs the same whether or not it executes (UM p. 13-1); a load
        # into an I/M/L/B register is a DAG write (UM p. 4-16), counted even when COND may be false.
        ins["form"] = "T3 DM(Ik, Mk) access" + ("" if cond == COND_TRUE else " (conditional)")
        ins["dag_use"] = True
        ins["dag_write"] = not _bits(w, 31, 31) and _is_dag_ureg(_bits(w, 30, 23))
    elif top == 0x04:
        # Type 7, TR pp. A-42/A-43: only the probe form MODIFY (Ia, Mb) (PROBE-EXT.md P3)
        if _bits(w, 38, 38) or _bits(w, 37, 33) != COND_TRUE or _bits(w, 22, 0) or _bits(w, 39, 39) \
                or _bits(w, 26, 23):
            raise FlowError(f"word {i}: Type 7 is modelled only as MODIFY (Ia, Mb) (DAG1, no condition, "
                            "no compute)")
        ins["form"] = f"T7 MODIFY (I{_bits(w, 32, 30)}, M{_bits(w, 29, 27)})"
        ins["dag_use"] = True       # a modify instruction uses the DAG (UM pp. 4-16, 13-4)
        ins["dag_write"] = True     # HYP-C3: its update of Ia is counted as a DAG register write
    elif 0x60 <= top <= 0x7F:
        if top & 1 or _bits(w, 44, 44):
            raise FlowError(f"word {i}: Type 4 PM data access not modelled")
        ins["form"] = "T4 DM(Ik, data6) access"
        ins["dag_use"] = True
    elif top in (0x06, 0x07, 0x09):
        call = bool(_bits(w, 39, 39))
        cond = _bits(w, 37, 33)
        delayed = bool(_bits(w, 26, 26))
        ins.update(kind="call" if call else "jump", cond=cond, delayed=delayed)
        if top == 0x06:
            ins["form"] = "T8 direct"
            if reloc is None or reloc["type"] != 2:
                raise FlowError(f"word {i}: absolute branch without a type-2 relocation")
            if reloc["symbol"] == "ret_sync":
                ins["kind"] = "exit"
                if call or cond != COND_TRUE or not delayed or reloc["addend"] != 0:
                    raise FlowError(f"word {i}: the exit must be an unconditional JUMP ret_sync (DB)")
            elif reloc["symbol"] == "sync":
                ins["target"] = reloc["addend"]
            else:
                raise FlowError(f"word {i}: branch to external symbol {reloc['symbol']}")
        elif top == 0x07:
            ins["form"] = "T8 PC-relative"
            ins["target"] = i + _sext(_bits(w, 23, 0), 24)
        else:
            ins["form"] = "T9 PC-relative + compute"
            ins["target"] = i + _sext(_bits(w, 32, 27), 6)
        if "target" in ins and not 0 <= ins["target"] < n:
            raise FlowError(f"word {i}: branch target {ins['target']} outside the code")
    elif top == 0x0A:
        ins.update(kind="rts", form="T11 RTS", cond=_bits(w, 37, 33), delayed=bool(_bits(w, 26, 26)))
        if _bits(w, 24, 24):
            raise FlowError(f"word {i}: RTS (LR) not modelled")
    elif top in (0x0C, 0x0D):
        ins.update(kind="do", form="T12 LCNTR, DO UNTIL LCE", end=i + _sext(_bits(w, 23, 0), 24))
        if top == 0x0C:
            ins["count"] = _bits(w, 39, 24)
        else:
            ins["count_reg"] = _bits(w, 39, 32)
        if not i < ins["end"] < n:
            raise FlowError(f"word {i}: loop end {ins['end']} not after the DO inside the code")
    elif top == 0x0E:
        # Type 13, TR pp. A-60/A-61: DO <label> UNTIL cond (PROBE-EXT.md P5), relative addressing
        term = _bits(w, 37, 33)
        if _bits(w, 39, 38) or _bits(w, 32, 24):
            raise FlowError(f"word {i}: Type 13 with non-zero blank bits")
        if term not in TERM_ALLOWED:
            raise FlowError(f"word {i}: DO UNTIL termination code {term} not modelled (EQ NE LT GE LE GT only)")
        ins.update(kind="do", form=f"T13 DO UNTIL {TERM_ALLOWED[term]}", term=term,
                   end=i + _sext(_bits(w, 23, 0), 24))
        if not i < ins["end"] < n:
            raise FlowError(f"word {i}: loop end {ins['end']} not after the DO inside the code")
    elif top == 0x14:
        # Type 18, TR p. A-72: BIT SET / BIT CLR MODE1 data32 only (contract v0.17, 140b... / 142b...)
        bop, sreg = _bits(w, 39, 37), _bits(w, 35, 32)
        if bop not in (0, 1) or _bits(w, 36, 36) or sreg != SREG_MODE1:
            raise FlowError(f"word {i}: Type 18 is modelled only as BIT SET / BIT CLR MODE1 (BOP {bop}, SREG {sreg})")
        ins["form"] = f"T18 BIT {'SET' if bop == 0 else 'CLR'} MODE1 0x{_bits(w, 31, 0):08x}"   # HYP-C5: 1 cycle
    else:
        raise FlowError(f"word {i}: instruction type (top byte 0x{top:02x}) not covered by the model")
    return ins


def model_words(words: list[int], relocs: list[dict], trips: dict[int, int] | None = None,
                entry_margin: bool = True) -> dict:
    trips = dict(trips or {})
    n = len(words)
    if n == 0:
        raise FlowError("empty kernel")
    rel = {}
    for r in relocs:
        if r["word"] in rel:
            raise FlowError(f"two relocations at word {r['word']}")
        rel[r["word"]] = r
    ins = [classify(i, w, rel.get(i), n) for i, w in enumerate(words)]
    control = {"jump", "call", "rts", "exit", "do"}

    # loops: count, nesting, restrictions (UM p. 3-27)
    loops = {}
    for x in ins:
        if x["kind"] != "do":
            continue
        i, e = x["idx"], x["end"]
        if "term" in x:
            # condition loop: no static trip count; the caller bounds the passes (HYP-C2)
            if i not in trips:
                raise FlowError(f"word {i}: DO UNTIL {TERM_ALLOWED[x['term']]} needs a pass-count bound "
                                f"(trips {i}=N)")
            nmax, nmin, src = trips.pop(i), 1, "pass bound (HYP-C2)"
            if nmax < 1:
                raise FlowError(f"word {i}: trip bound must be >= 1")
        elif "count" in x:
            if x["count"] == 0:
                raise FlowError(f"word {i}: LCNTR = 0 is not modelled")
            nmax, nmin, src = x["count"], x["count"], "immediate"
        else:
            if i not in trips:
                raise FlowError(f"word {i}: LCNTR = R{x['count_reg']} needs a trip-count bound (trips {i}=N)")
            nmax, nmin, src = trips.pop(i), 1, "bound (HYP-C2)"
            if nmax < 1:
                raise FlowError(f"word {i}: trip bound must be >= 1")
        for k in range(max(i + 1, e - 2), e + 1):
            if ins[k]["kind"] in control - {"do"}:
                raise FlowError(f"word {k}: branch in the last three words of the loop at {i} (UM p. 3-27)")
        loops[i] = {"do": i, "end": e, "length": e - i, "max": nmax, "min": nmin, "source": src,
                    "type": "condition" if "term" in x else "counter"}
    if trips:
        raise FlowError(f"trip bounds for words without LCNTR = ureg or DO UNTIL cond: {sorted(trips)}")
    spans = sorted((lp["do"], lp["end"]) for lp in loops.values())
    for a0, a1 in spans:
        for b0, b1 in spans:
            if a0 < b0 <= a1 and b1 > a1:
                raise FlowError(f"loops at {a0} and {b0} overlap without nesting")
            if (a0, a1) != (b0, b1) and a1 == b1:
                raise FlowError(f"nested loops at {a0} and {b0} end on the same word (UM p. 3-27)")
            if a0 < b0 and b1 <= a1 and loops[a0]["type"] == "condition" and b1 > a1 - 2:
                raise FlowError(f"condition loop at {a0} must end at least two words after the inner loop at "
                                f"{b0} (UM p. 3-30)")

    def body_of(k):            # innermost loop whose body contains k
        best = None
        for d, e in spans:
            if d < k <= e and (best is None or d > best[0]):
                best = (d, e)
        return best

    for x in ins:
        if x["kind"] in ("jump", "call", "exit", "rts") and x.get("delayed"):
            for k in (x["idx"] + 1, x["idx"] + 2):
                if k >= n or ins[k]["kind"] in control:
                    raise FlowError(f"word {x['idx']}: delay slot {k} missing or a control instruction")
                if body_of(k) != body_of(x["idx"]):
                    raise FlowError(f"word {x['idx']}: delay slots cross a loop boundary")
        if x["kind"] == "jump" and x["target"] <= x["idx"]:
            raise FlowError(f"word {x['idx']}: backward jump (loops only through DO UNTIL)")
        if x["kind"] == "jump" and body_of(x["target"]) != body_of(x["idx"]):
            raise FlowError(f"word {x['idx']}: jump into or out of a loop body")
        if x["kind"] == "exit" and body_of(x["idx"]) is not None:
            raise FlowError(f"word {x['idx']}: exit inside a loop")
        if x["kind"] == "call" and body_of(x["target"]) is not None:
            raise FlowError(f"word {x['idx']}: call into a loop body")

    # static predecessors (for the DAG write stall)
    preds: dict[int, set] = {k: ({k - 1} if k > 0 else {"entry"}) for k in range(n)}
    rts_slots = [x["idx"] + 2 for x in ins if x["kind"] == "rts" and x["delayed"]]
    for x in ins:
        if x["kind"] in ("jump", "call") and x.get("delayed"):
            preds[x["target"]].add(x["idx"] + 2)
        if x["kind"] == "call":
            ret = x["idx"] + (3 if x["delayed"] else 1)
            if ret < n:
                preds[ret].update(rts_slots)
    for lp in loops.values():
        preds[lp["do"] + 1].add(lp["end"])

    def writes(p):
        if p == "entry":
            return entry_margin
        return ins[p]["dag_write"]

    stall = [1 if x["dag_use"] and any(writes(p) for p in preds[x["idx"]]) else 0 for x in ins]
    cost = [1 + s for s in stall]

    memo: dict = {}
    active: set = set()

    def best(k, ctx):
        """Worst-case cycles from word k to the end of context ctx:
        ('main',) ends with the exit jump, ('sub',) with an RTS, ('body', d, e) after word e."""
        if ctx[0] == "body" and k == ctx[2] + 1:
            return 0
        if not 0 <= k < n:
            raise FlowError(f"a path falls off the end of the code at word {k}")
        if ctx[0] == "body" and not ctx[1] < k <= ctx[2]:
            raise FlowError(f"a path leaves the loop body {ctx[1]}..{ctx[2]} at word {k}")
        key = (k, ctx)
        if key in memo:
            return memo[key]
        if key in active:
            raise FlowError(f"cycle in the control flow at word {k} (recursion or a missing loop)")
        active.add(key)
        x = ins[k]
        kind = x["kind"]
        c = cost[k]
        if kind == "op":
            r = c + best(k + 1, ctx)
        elif kind == "exit":
            if ctx[0] != "main":
                raise FlowError(f"word {k}: exit reached inside a subroutine or loop")
            r = c + cost[k + 1] + cost[k + 2]
        elif kind == "rts":
            if ctx[0] != "sub":
                raise FlowError(f"word {k}: RTS reached outside a subroutine")
            taken = c + (cost[k + 1] + cost[k + 2] if x["delayed"] else 2)
            r = taken if x["cond"] == COND_TRUE else max(taken, c + best(k + 1, ctx))
        elif kind == "jump":
            taken = c + (cost[k + 1] + cost[k + 2] if x["delayed"] else 2) + best(x["target"], ctx)
            r = taken if x["cond"] == COND_TRUE else max(taken, c + best(k + 1, ctx))
        elif kind == "call":
            ret = k + (3 if x["delayed"] else 1)
            sub = best(x["target"], ("sub",))
            taken = c + (cost[k + 1] + cost[k + 2] if x["delayed"] else 2) + sub + best(ret, ctx)
            r = taken if x["cond"] == COND_TRUE else max(taken, c + best(k + 1, ctx))
        else:  # do
            lp = loops[k]
            body = best(k + 1, ("body", k, lp["end"]))
            if lp["type"] == "condition":
                # HYP-C4: a 1- or 2-word condition loop may abort two fetches at exit (UM pp. 3-30..3-32
                # describe the extra passes, not the exit cycles), so +2 is added for every pass count;
                # loops of >= 3 words exit without overhead (UM p. 3-26, Table 3-10). Worst case over
                # n = 1..N passes: n x pass + overhead is largest at n = N.
                short = 2 if lp["length"] <= 2 else 0
            else:
                short = 2 if (lp["length"] == 1 and lp["min"] <= 2) or (lp["length"] == 2 and lp["min"] == 1) \
                    else 0
            lp["pass_max"], lp["short_overhead"] = body, short
            r = c + lp["max"] * body + short + best(lp["end"] + 1, ctx)
        active.discard(key)
        memo[key] = r
        return r

    total = best(0, ("main",))
    reach = sorted({k for (k, _) in memo})
    return {
        "schema": "lab.module.flowcycles.v1",
        "instructions": n,
        "sync_cycles": total,
        "entry_margin": bool(entry_margin),
        "stalls": [k for k in range(n) if stall[k]],
        "loops": [loops[d] for d in sorted(loops)],
        "reached_words": len(reach),
        "per_instruction": [{"idx": x["idx"], "form": x.get("form", ""), "kind": x["kind"], "cycles": cost[x["idx"]]}
                            for x in ins],
        "rules": {
            "base": "UM p. 13-1: one cycle per instruction",
            "nondelayed": "UM p. 13-1, Table 12-22: +2 for a non-delayed JUMP/CALL/RTS (taken path)",
            "dag_stall": "UM p. 13-4: +1 when a DAG-addressing word may follow a DAG register write",
            "loops": "UM pp. 3-28/3-29, 13-4: zero overhead, +2 for 1-word loops with N <= 2 and 2-word loops "
                     "with N = 1",
            "entry": "HYP-C1: the predecessor of word 0 is assumed to write a DAG register",
            "trip_bounds": "HYP-C2: LCNTR = ureg and DO UNTIL cond bounds come from the caller (kernel list "
                           "kernels/modules.tsv, or --trip for probes)",
            "condition_loops": "UM pp. 3-25/3-26, 3-30: DO UNTIL cond costs 1 + N x worst pass (N = caller "
                               "bound on passes); HYP-C4: +2 for 1- and 2-word condition loops",
            "modify": "UM pp. 4-16, 13-4: MODIFY (Ia, Mb) is a DAG use; HYP-C3: also counted as a DAG write",
            "system_register_reads": "UM Tables 3-2/3-3 (pp. 3-8/3-9): ASTAT, STKY, CURLCNTR, LCNTR read "
                                     "latency 0; a store of them is an ordinary 1-cycle Type 14/15 store",
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("obj", help="lab.obj.v1 JSON")
    ap.add_argument("--trip", action="append", default=[], metavar="WORD=N")
    a = ap.parse_args(argv)
    try:
        with open(a.obj, encoding="utf-8") as fh:
            obj = json.load(fh)
        trips = {int(k, 0): int(v, 0) for k, v in (t.split("=", 1) for t in a.trip)}
        res = model_words([int(w, 16) for w in obj["words"]], obj["relocs"], trips)
    except (FlowError, OSError, ValueError, KeyError) as e:
        print(f"flow_model: {e}", file=sys.stderr)
        return 1
    json.dump(res, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
