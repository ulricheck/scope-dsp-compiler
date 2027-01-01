#!/usr/bin/env python3
"""graph.overhead.sum: fixed + body = syncCycles for every packaged kernel, plus independent anchors.

- For every kernel of graph/kernels.tsv: the worst-path total equals flow_model.model_words (checked
  inside overhead.py), the .dsp header syncCycles read back by module/writer/read_module.py equals
  max(flow bound, seg_sync length), and the categories add up to the header.
- Hand-derived rows (from the committed module texts, not from the tool):
  * module/gain_f32 (expected/module/gain_f32.s, 5 words): word 0 is a Type 15 I7 load, so the entry
    stall (HYP-C1) is charged; 2 loads, the exit jump, the multiply and the store in its delay slots:
    entry 1, in 2, exit 1, out 1, body 1 = 6.
  * v16/gain_f32 (expected/v16/module/gain_f32.s17, 10 words): MODE1 save, BIT SET, restore (3);
    2 loads; multiply; store; exit jump and 2 NOP delay slots (3); word 0 is a Type 14 store, no stall.
  * own/labmode1 (module/kernels/labmode1.s): DM(_out0, I7) = MODE1 (a Type 15 DAG use, stall),
    JUMP ret_sync (DB), NOP, NOP: entry 1, out 1, exit 3 = 5.
  * v15/modesel: the llvm lane's cycles.tsv gives 62 words and a 29-cycle flow bound; floor 33.
- The round 8 rnd32 chain: DSP 3's cycle count rose by 149 (HARDWARE-VALIDATION.md round 8, OBS of
  the driver's header sum); the five modules' header syncCycles must add up to 149.
- A mutation: the kregloop .dsp (trip bound 7=255) analysed with 7=254 must disagree with its header.
"""
from __future__ import annotations

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))

import overhead  # noqa: E402

FAILS = []


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--lab-asm", required=True)
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    try:
        results, chains = overhead.compute(a)
    except overhead.ToolError as e:
        print(f"FAIL build: {e}")
        return 1
    res = {r["key"]: r for r in results}
    check(len(results) >= 70, f"{len(results)} kernels packaged and analysed")
    for r in results:
        s = sum(r["cats"].values())
        check(r["fixed"] + r["body"] == r["syncCycles"] == s,
              f"{r['key']}: fixed {r['fixed']} + body {r['body']} = syncCycles {r['syncCycles']}")
        check(r["syncCycles"] == max(r["flow"], r["words"]), f"{r['key']}: header = max(flow, words)")
        check(r["cats"]["exit"] >= 1, f"{r['key']}: the exit jump is on the path")
        check(all(v >= 0 for v in r["cats"].values()), f"{r['key']}: no negative category")
        check(r["rnd1"] == (r["cats"]["mode1"] == 3), f"{r['key']}: a MODE1 sequence is 3 words on the path")

    def row(key, **want):
        got = {c: res[key]["cats"][c] for c in overhead.CATS}
        exp = {c: want.get(c, 0) for c in overhead.CATS}
        check(got == exp, f"{key}: hand-derived categories {exp}, tool {got}")
    row("module/gain_f32", entry=1, **{"in": 2}, exit=1, out=1, body=1)
    row("v16/gain_f32", mode1=3, **{"in": 2}, body=1, out=1, exit=3)
    row("own/labmode1", entry=1, out=1, exit=3)
    check(res["v15/modesel"]["words"] == 62 and res["v15/modesel"]["flow"] == 29
          and res["v15/modesel"]["cats"]["floor"] == 33, "v15/modesel: 62 words, flow 29, floor 33 (cycles.tsv)")
    ch = {c["name"]: c for c in chains}
    check(ch["rnd32"]["unfused"] == 149, f"rnd32 chain header sum {ch['rnd32']['unfused']} = 149 (round 8 OBS)")
    check(0 <= ch["rnd32"]["low"] <= ch["rnd32"]["high"], "rnd32: low <= high")
    # mutation: the kregloop module was written with the trip bound 7=255; analysing the same .dsp with
    # 7=254 gives a flow bound one pass (1 cycle) lower, which the header check must refuse
    k = next(k for k in overhead.read_kernels(os.path.join(HERE, "..", "kernels.tsv")) if k["key"] == "own/kregloop")
    try:
        mk = dict(k, trips=["7=254"])
        os.makedirs(os.path.join(a.work, "mutation"), exist_ok=True)
        p = overhead.package(k, a.root, a.lab_asm, os.path.join(a.work, "mutation"))
        words = [int(w, 16) for w in p["obj"]["words"]]
        wp = overhead.worst_path(words, p["obj"]["relocs"], {7: 254}, p["facts"])
        check(wp["total"] < p["dsp"]["syncCycles"] == max(wp["total"] + 1, len(words)),
              f"mutation {mk['trips']}: flow {wp['total']} differs from the header {p['dsp']['syncCycles']}")
    except overhead.ToolError as e:
        check(False, f"mutation: {e}")
    print(f"{'FAIL' if FAILS else 'PASS'}: {len(FAILS)} failures")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
