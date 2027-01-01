#!/usr/bin/env python3
"""Flow-model numbers for the first fusion target of graph/FUSION-V0.md: repeated instances.

1. N mixer channels plus a sum. Unfused: N gain_f32 modules (the packaged sharc-kc kernel) and one N-input sum
   module; fused: one unrolled module (N pad pairs, N multiplies, N - 1 adds, one store). The sum and the fused
   texts are generated here in lab-asm syntax, assembled with `lab-asm --format obj` and costed with
   module/cycles/flow_model.py, at contract 16 (no MODE1 words) and contract 17 (one MODE1 sequence, the form
   sharc-kc emits: save, BIT SET RND32, ..., restore, settling-safe store, exit with two NOP slots).
2. A loop over instances instead of unrolling. Reading N pads in a loop needs the pad addresses in a register:
   load the input word (seg_mod + 6 + nS + i, the daemon keeps it equal to the patched address) into an M
   register and read DM(Mk, I7). Contract v0.17 refuses both forms lab-asm would need (a Type 3 load into a
   DAG register, or a move from R to M: "outside contract v0.9"). The loop numbers are therefore the flow-model
   rules applied by hand to that hypothetical body (HYP), not assembled words.
3. N voices of one kernel without wires between them, from graph/tools/overhead.py's chain estimate.

Usage: fusion_sketch.py --root ROOT --lab-asm LAB_ASM --work DIR [--write FILE | --check FILE]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import overhead  # noqa: E402

REGION = "sketch"
NS = (2, 4, 8, 16)


def mix_text(n: int, c17: bool, sum_only: bool = False) -> str:
    """Unrolled N-channel mixer (or, with sum_only, an N-input sum). Registers: R0/R1 loads, F2 product, F8 sum."""
    k = n if sum_only else 2 * n
    ext = ", ".join(f"input{i}" for i in range(k))
    L = [".SEGMENT /PM seg_sync;", f".EXTERN ret_sync, {ext}, _out0{', _priv' if c17 else ''};",
         ".GLOBAL mix_sync;", "mix_sync:"]
    if c17:
        L += ["        DM(_priv) = MODE1;", "        BIT SET MODE1 0x00010000;"]
    if sum_only:
        L += ["        R8 = DM(input0, I7);"]
        for i in range(1, n):
            L += [f"        R0 = DM(input{i}, I7);", "        F8 = F8 + F0;"]
    else:
        L += ["        R0 = DM(input0, I7);", "        R1 = DM(input1, I7);", "        F8 = F0 * F1;"]
        for i in range(1, n):
            L += [f"        R0 = DM(input{2 * i}, I7);", f"        R1 = DM(input{2 * i + 1}, I7);",
                  "        F2 = F0 * F1;", "        F8 = F8 + F2;"]
    if c17:
        L += ["        MODE1 = DM(_priv);", "        DM(_out0, I7) = R8;", "        JUMP ret_sync (DB);",
              "        NOP;", "        NOP;"]
    else:
        L += ["        JUMP ret_sync (DB);", "        DM(_out0, I7) = R8;", "        NOP;"]
    return "\n".join(L + [".ENDSEG;"]) + "\n"


def cost(text: str, tag: str, contract: int, labasm: str, work: str) -> tuple[int, int]:
    import flow_model  # noqa: E402
    p = os.path.join(work, tag + ".s")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    r = subprocess.run([labasm, "--contract", str(contract), "--format", "obj", p], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True, check=False)
    if r.returncode:
        raise overhead.ToolError(f"{tag}: lab-asm: {r.stderr.strip()}")
    obj = json.loads(r.stdout)
    words = [int(w, 16) for w in obj["words"]]
    return max(flow_model.model_words(words, obj["relocs"])["sync_cycles"], len(words)), len(words)


def loop_hyp(n: int, c17: bool) -> tuple[int, int]:
    """Hand application of the flow rules to the hypothetical pointer loop (HYP): B0 = table of input words,
    M0 = 1, R8 = 0, LCNTR = N DO; body: R4 = DM(I0, M0); M1 = R4 (*); R5 = DM(I0, M0); M2 = R5 (*);
    R0 = DM(M1, I7) (+1 stall: follows an M write); R1 = DM(M2, I7); F2 = F0 * F1; F8 = F8 + F2 (loop end);
    exit as the unrolled form. (*) not in contract v0.17."""
    body = 8 + 1
    fixed = 4 + (3 + 3 if c17 else 3)        # B0, M0, R8, DO; MODE1 words; exit (jump + 2 slots, 1 holds the store)
    return fixed + n * body, 4 + 8 + (3 + 3 if c17 else 3)


def compute(a) -> dict:
    sys.path.insert(0, os.path.join(a.root, "module", "cycles"))
    sys.path.insert(0, os.path.join(a.root, "module", "writer"))
    os.makedirs(a.work, exist_ok=True)
    ks = {k["key"]: k for k in overhead.read_kernels(os.path.join(HERE, "..", "kernels.tsv"))}
    gain = {16: overhead.analyse(ks["module/gain_f32"], a.root, a.lab_asm, a.work),
            17: overhead.analyse(ks["v16/gain_f32"], a.root, a.lab_asm, a.work)}
    rows = []
    for c in (16, 17):
        for n in NS:
            s_c, s_w = cost(mix_text(n, c == 17, sum_only=True), f"sum{n}_c{c}", c, a.lab_asm, a.work)
            f_c, f_w = cost(mix_text(n, c == 17), f"mix{n}_c{c}", c, a.lab_asm, a.work)
            l_c, l_w = loop_hyp(n, c == 17)
            g = gain[c]
            rows.append({"c": c, "n": n, "unfused_cycles": n * g["syncCycles"] + s_c,
                         "unfused_pm": n * g["words"] + s_w,
                         "fused_cycles": f_c, "fused_pm": f_w, "loop_cycles": l_c, "loop_pm": l_w})
    voices = []
    for key in ("module/onepole", "module/biquad", "v16/biquad", "v13/arp8"):
        for n in (4, 8):
            ch = {"name": f"{key}x{n}", "inst": [{"name": f"v{i}", "key": key, "mode": ""} for i in range(n)],
                  "edges": [], "external": set(), "note": ""}
            res = {key: overhead.analyse(ks[key], a.root, a.lab_asm, a.work)}
            e = overhead.chain_estimate(ch, res)
            voices.append({"key": key, "n": n, "unfused": e["unfused"], "flow": e["flow"], "high": e["high"],
                           "fused_flow": e["fused_flow"], "m1": e["m1"]})
    return {"mix": rows, "voices": voices}


def render(r: dict) -> str:
    L = ["| contract | N | unfused cycles (N gain_f32 + sumN) | fused, unrolled | saved | unfused PM | "
         "fused PM | loop cycles (HYP) | loop PM (HYP) |", "|---|---|---|---|---|---|---|---|---|"]
    for x in r["mix"]:
        sv = x["unfused_cycles"] - x["fused_cycles"]
        L.append(f"| {x['c']} | {x['n']} | {x['unfused_cycles']} | {x['fused_cycles']} | {sv} "
                 f"({100 * sv / x['unfused_cycles']:.0f} %) | {x['unfused_pm']} | {x['fused_pm']} | "
                 f"{x['loop_cycles']} | {x['loop_pm']} |")
    L += ["", "| kernel × N voices (no wires) | Σ syncCycles | Σ flow bound | saved, high | fused flow bound | "
          "MODE1 words |", "|---|---|---|---|---|---|"]
    for v in r["voices"]:
        L.append(f"| {v['key']} × {v['n']} | {v['unfused']} | {v['flow']} | {v['high']} | "
                 f"{v['fused_flow'][0]}–{v['fused_flow'][1]} | {v['m1'][0]} → {v['m1'][1]} |")
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True)
    ap.add_argument("--lab-asm", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--write")
    ap.add_argument("--check")
    a = ap.parse_args(argv)
    try:
        text = render(compute(a))
    except (overhead.ToolError, OSError, ValueError, KeyError) as e:
        print(f"fusion_sketch: {e}", file=sys.stderr)
        return 2
    target = a.write or a.check
    if not target:
        print(text)
        return 0
    with open(target, encoding="utf-8") as fh:
        old = fh.read()
    b, e = overhead.BEGIN % REGION, overhead.END % REGION
    i, j = old.find(b), old.find(e)
    if i < 0 or j < i:
        print(f"fusion_sketch: region {REGION} missing in {target}", file=sys.stderr)
        return 2
    new = old[:i + len(b)] + "\n" + text + "\n" + old[j:]
    if a.write:
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(new)
        return 0
    if new != old:
        print(f"fusion_sketch: {target} differs from the regenerated numbers (run with --write)", file=sys.stderr)
        return 1
    print(f"{target}: sketch region identical")
    return 0


if __name__ == "__main__":
    sys.exit(main())
