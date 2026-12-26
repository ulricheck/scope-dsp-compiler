#!/usr/bin/env python3
"""Resource-aware partitioning sketch for compiled sync kernels across DSPs
(research/llvm/GRAPH-COMPILATION.md section 6). Original, illustrative.

Model (all inputs are parameters; defaults cite their source):
  budget(f, rate) = floor(f / rate * 0.75) cycles per sample per DSP
      (A6 research/runtime/REPORT.md 2.2; f = 60 MHz is assumption A-2 HYP,
       ADSP-21065L is assumption A-1; 937 cycles at 60 MHz / 48 kHz)
  dsps = 6 (Pulsar II) or 14 (Scope SP)   (D-015, OBS-owner)
  cross-DSP sync slots per source DSP <= 13 (A6 2.6, DOC-UP) and each
      cross-DSP edge adds >= 1 sample latency (HYP-6)
Nodes: (name, sync cycles, fixed DSP or None); edges: (src, dst, feedback?).
Greedy: nodes in topological order (feedback edges ignored for ordering),
fixed nodes first; each other node goes to the DSP of its most-connected placed
neighbour if it fits, else the fullest DSP that still fits (best fit). Reports per-DSP load, cross edges and
the extra latency per path. Not an optimal partitioner.
Usage: partition.py --self-test | partition.py <graph.json> [--mhz F] [--rate R] [--dsps N]"""
import json
import math
import sys


def budget(mhz, rate, reserve=0.25):
    return math.floor(mhz * 1e6 / rate * (1.0 - reserve))


def partition(nodes, edges, dsps, cap, slot_limit=13):
    order, placed = topo(nodes, edges), {}
    order = [n for n in order if n[2] is not None] + [n for n in order if n[2] is None]  # fixed first
    load = [0] * dsps
    for n in order:
        name, cyc, fixed = n
        if cyc > cap:
            raise ValueError(f"node {name} needs {cyc} cycles > budget {cap}: split it or lower the rate")
        cands = [fixed] if fixed is not None else []
        if not cands:
            nb = {}
            for s, d, _ in edges:
                other = s if d == name else d if s == name else None
                if other in placed:
                    nb[placed[other]] = nb.get(placed[other], 0) + 1
            cands = sorted(nb, key=lambda k: -nb[k]) + sorted(range(dsps), key=lambda k: -load[k])  # best fit
        for c in cands:
            if load[c] + cyc <= cap:
                placed[name] = c
                load[c] += cyc
                break
        else:
            raise ValueError(f"node {name} does not fit (fixed={fixed}, loads={load}, budget={cap})")
    cross = [(s, d, fb) for s, d, fb in edges if placed[s] != placed[d]]
    slots = [0] * dsps
    for s, _, _ in cross:
        slots[placed[s]] += 1
    if any(x > slot_limit for x in slots):
        raise ValueError(f"cross-DSP sync slots per DSP {slots} exceed {slot_limit}")
    return placed, load, cross


def topo(nodes, edges):
    names = [n[0] for n in nodes]
    indeg = {n: 0 for n in names}
    for s, d, fb in edges:
        if not fb:
            indeg[d] += 1
    out, ready = [], [n for n in names if indeg[n] == 0]
    while ready:
        n = ready.pop(0)
        out.append(n)
        for s, d, fb in edges:
            if s == n and not fb:
                indeg[d] -= 1
                if indeg[d] == 0:
                    ready.append(d)
    if len(out) != len(names):
        raise ValueError("cycle without a feedback (delay) edge: not schedulable sample by sample")
    by = {n[0]: n for n in nodes}
    return [by[n] for n in out]


def self_test():
    fails = 0

    def expect(c, m):
        nonlocal fails
        print(("ok   " if c else "FAIL ") + m)
        fails += not c

    expect(budget(60, 48000) == 937, "budget 60 MHz / 48 kHz = 937 (A6 OBS-S)")
    expect(budget(60, 44100) == 1020 and budget(60, 96000) == 468, "budget scales with rate (1020 @44.1k, 468 @96k)")
    expect(budget(40, 48000) == 625, "budget scales with clock if A-2 is wrong (40 MHz -> 625)")
    # Cycle counts of the compiled kernels (sharc-kc --stats, instructions).
    k = {"att": 5, "mix": 7, "onepole": 9, "phase": 10, "att_mix_fused": 11}
    nodes = [("osc", k["phase"], None), ("lp", k["onepole"], None), ("vca", k["att"], None), ("out", k["mix"], 1)]
    edges = [("osc", "lp", False), ("lp", "vca", False), ("vca", "out", False)]
    placed, load, cross = partition(nodes, edges, 6, budget(60, 48000))
    expect(len(set(placed.values())) == 1 and not cross, f"small chain packs onto one DSP (fixed out on DSP1): {placed}")
    # 200 one-poles (9 cycles) exceed one DSP (937) -> spread with cross edges.
    nodes = [(f"lp{i}", 9, None) for i in range(200)]
    edges = [(f"lp{i}", f"lp{i+1}", False) for i in range(199)]
    placed, load, cross = partition(nodes, edges, 6, budget(60, 48000))
    expect(max(load) <= 937 and len(set(placed.values())) == 2 and len(cross) == 1,
           f"1800-cycle chain splits over 2 DSPs with 1 cross edge (+1 sample latency, HYP-6): loads {load[:3]}")
    try:
        partition([("big", 1000, None)], [], 6, budget(60, 48000))
        expect(False, "over-budget node rejected")
    except ValueError:
        expect(True, "over-budget node (1000 > 937) rejected, never silently placed")
    try:
        topo([("a", 1, None), ("b", 1, None)], [("a", "b", False), ("b", "a", False)])
        expect(False, "delay-free cycle rejected")
    except ValueError:
        expect(True, "feedback cycle without a delay edge rejected")
    _, _, cross = partition([("a", 5, None), ("b", 5, None)], [("a", "b", False), ("b", "a", True)], 6, 937)
    expect(not cross, "feedback edge through a delay keeps the loop on one DSP")
    return 1 if fails else 0


def main():
    if "--self-test" in sys.argv:
        return self_test()
    g = json.load(open(sys.argv[1]))
    opt = {a: float(sys.argv[i + 1]) for i, a in enumerate(sys.argv) if a in ("--mhz", "--rate", "--dsps")}
    cap = budget(opt.get("--mhz", 60.0), opt.get("--rate", 48000.0))
    placed, load, cross = partition([tuple(n) for n in g["nodes"]], [tuple(e) for e in g["edges"]],
                                    int(opt.get("--dsps", 6)), cap)
    print(json.dumps({"budget": cap, "placement": placed, "load": load, "cross_edges": cross}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
