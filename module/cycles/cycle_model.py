#!/usr/bin/env python3
"""Static cycle model for contract v0.2 sync kernels (SHARC Lab module lane).

Input: an encoder output TSV (idx word reloc symbol op) or a kernel listing.
Output: JSON with per-instruction cost, the rule and evidence used, the total
including documented entry/exit effects, the budget fraction at a given clock
(ASSUMPTIONS A-2) and the syncCycles value the module writer emits.

Evidence classes follow SPEC.md. UM = ADSP-21065L SHARC DSP User's Manual
(sha256 f13a9673...), TR = Technical Reference Rev 2.0 (sha256 2395faeb...),
DOC-3P = upstream snd-pulsar docs @ ff06f21 (D-010). See module/CYCLES.md.

The model is deliberately conservative and refuses anything it does not
cover: unknown ops, non-straight-line code, a jump that is not exactly the
third-from-last instruction, or a delay slot holding a branch.
"""
from __future__ import annotations

import argparse
import json
import math
import sys

# Memory blocks of the ADSP-21065L in normal word addressing (UM p. 5-17/5-18,
# memory map table: Block 0 0x8000-0x9FFF, Block 1 0xC000-0xDFFF).
BLOCK0 = (0x8000, 0x9FFF)
BLOCK1 = (0xC000, 0xDFFF)
# Placement ranges used by the loader (DOC-3P module_loading.md §0/§1.4,
# pulsar_modules.py PM_START/DM_START): PM heap 0x8000-0x97FF, DM heap
# 0xC400-0xDFFF; comm/sync block 0xC080..0xC2FF; OS _null 0xC514/0xC513.
PM_HEAP = (0x8000, 0x97FF)
DM_DATA_RANGES = ((0xC080, 0xC2FF), (0xC400, 0xDFFF))

DEFAULT_CLOCK_HZ = 60_000_000      # ASSUMPTIONS A-2 (HYP)
DEFAULT_RATE_HZ = 48_000
DEFAULT_RESERVE = 0.25             # pulsard heuristic (DOC-3P pulsard.py#L55-L56), not a vendor figure

BASE_RULE = ("UM p. 13-1: all instructions can execute in a single cycle; the extra-cycle "
             "conditions are listed on pp. 13-1..13-5 and in Table 12-22 (p. 12-66/12-67)")

COSTS = {
    # op: (cycles, rule, evidence, conditions)
    "mul_f32": (1, BASE_RULE + "; compute ops have no listed extra-cycle condition", "DOC", []),
    "mul_ssfr": (1, BASE_RULE + "; compute ops have no listed extra-cycle condition", "DOC", []),
    "dm_load": (1, BASE_RULE, "DOC", ["internal", "no_block_conflict", "no_dag_write_before"]),
    "dm_store": (1, BASE_RULE, "DOC", ["internal", "no_block_conflict", "no_dag_write_before"]),
    "jump": (1, "UM p. 13-1: a delayed branch executes the next two instructions instead of two "
                "aborted NOPs (non-delayed costs 2 extra cycles, Table 12-22)", "DOC", []),
    # NOP (Type 21, TR p. A-77): not a contract v0.2 form; used only as the literal
    # 000000000000 in the delay slots of the no-op module (WRITER.md §6).
    "nop": (1, BASE_RULE + "; NOP 'only increments the fetch address' (TR p. A-77)", "DOC", []),
}

CONDITIONS = {
    "internal": ("DM address in internal memory: external accesses add wait states "
                 "(UM p. 13-5, Table 12-22 'Memory n')", "HYP until relocated addresses are checked"),
    "no_block_conflict": ("DM-bus data access and PM-bus instruction fetch hit different blocks: "
                          "same-block access costs 1 extra cycle (UM p. 5-15, Table 12-22 'Memory 1')",
                          "TEST via loader layout check (code in Block 0, data in Block 1)"),
    "no_dag_write_before": ("the previous instruction does not write a DAG1 register used here "
                            "(UM p. 13-4 'Writing to a DAG Register', Table 12-22 'DAGs 1')",
                            "DOC inside the kernel (no DAG writes); HYP at entry (predecessor code unknown)"),
}

KNOWN_OPS = set(COSTS)


class ModelError(Exception):
    pass


def load_listing(path: str) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n").split("\t")
        if "op" not in header:
            raise ModelError("listing needs an 'op' column")
        for line in fh:
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            f = dict(zip(header, line.split("\t")))
            rows.append(f)
    return rows


def model(rows: list[dict], clock_hz: float = DEFAULT_CLOCK_HZ, rate_hz: float = DEFAULT_RATE_HZ,
          reserve: float = DEFAULT_RESERVE, entry_margin: int = 1) -> dict:
    if not rows:
        raise ModelError("empty kernel")
    if clock_hz <= 0 or rate_hz <= 0 or not (0 <= reserve < 1) or entry_margin < 0:
        raise ModelError("bad parameters")
    ops = [r["op"] for r in rows]
    for i, op in enumerate(ops):
        if op not in KNOWN_OPS:
            raise ModelError(f"instruction {i}: op '{op}' not covered by the model")
    jumps = [i for i, op in enumerate(ops) if op == "jump"]
    # Sync-code contract (DOC-3P module_loading.md §2): straight-line code with a
    # single exit JUMP ret_sync (DB) followed by exactly two delay slots.
    if jumps != [len(ops) - 3]:
        raise ModelError("sync kernel must have exactly one JUMP (DB) as third-from-last instruction")
    per = []
    total = 0
    for i, op in enumerate(ops):
        cyc, rule, ev, conds = COSTS[op]
        per.append({"idx": i, "op": op, "cycles": cyc, "rule": rule, "evidence": ev,
                    "conditions": conds, "delay_slot": i > jumps[0]})
        total += cyc
    raw_per_sample = clock_hz / rate_hz
    budget = math.floor(raw_per_sample * (1 - reserve))
    # The writer declares the documented straight-line cost plus a margin for the
    # one HYP effect at the chain boundary (a DAG1 write by the predecessor's last
    # instruction would insert one NOP before our first DAG1 access).
    first_dag = next((i for i, op in enumerate(ops) if op in ("dm_load", "dm_store")), None)
    margin = entry_margin if first_dag is not None else 0
    sync_cycles = total + margin
    return {
        "schema": "lab.module.cycles.v1",
        "instructions": len(ops),
        "per_instruction": per,
        "kernel_cycles_doc": total,
        "entry_exit": {
            "entry": "reached by the predecessor's patched JUMP (DB) or os_sync's jump via _firstsync; "
                     "that jump is counted in the predecessor / OS (DOC-3P module_loading.md §2, §0.4)",
            "exit": "own JUMP ret_sync (DB) counted above; its two delay slots are useful work",
            "entry_stall_margin": margin,
            "entry_stall_evidence": "HYP (UM p. 13-4 rule applies only if the predecessor's last "
                                    "instruction writes a DAG1 register we use, e.g. I7)",
        },
        "conditions": {k: {"text": v[0], "status": v[1]} for k, v in CONDITIONS.items()},
        "sync_cycles": sync_cycles,
        "sync_cycles_note": "= documented straight-line cost + entry margin; upstream convention "
                            "syncCycles = seg_sync length would give %d" % len(ops),
        "clock_hz": clock_hz,
        "rate_hz": rate_hz,
        "reserve": reserve,
        "raw_cycles_per_sample": raw_per_sample,
        "budget_cycles": budget,
        "budget_fraction": sync_cycles / budget,
        "budget_fraction_doc_only": total / budget,
        "assumptions": ["A-1 (ADSP-21065L)", "A-2 (60 MHz unless overridden)"],
    }


def in_ranges(addr: int, ranges) -> bool:
    return any(lo <= addr <= hi for lo, hi in ranges)


def check_placement(pm_addrs: list[int], dm_addrs: list[int]) -> list[str]:
    """Return violations of the model's memory preconditions for relocated code."""
    errs = []
    for a in pm_addrs:
        if not (BLOCK0[0] <= a <= BLOCK0[1]):
            errs.append(f"code word at 0x{a:x} is not in internal Block 0")
    for a in dm_addrs:
        if not (BLOCK1[0] <= a <= BLOCK1[1]):
            errs.append(f"DM access at 0x{a:x} is not in internal Block 1 (wait states / block conflict possible)")
    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("listing")
    ap.add_argument("--clock-hz", type=float, default=DEFAULT_CLOCK_HZ)
    ap.add_argument("--rate-hz", type=float, default=DEFAULT_RATE_HZ)
    ap.add_argument("--reserve", type=float, default=DEFAULT_RESERVE)
    ap.add_argument("--entry-margin", type=int, default=1)
    a = ap.parse_args(argv)
    try:
        res = model(load_listing(a.listing), a.clock_hz, a.rate_hz, a.reserve, a.entry_margin)
    except (ModelError, OSError, KeyError) as e:
        print(f"cycle_model: {e}", file=sys.stderr)
        return 1
    json.dump(res, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
