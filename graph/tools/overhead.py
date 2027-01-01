#!/usr/bin/env python3
"""Per-module overhead of the packaged lab kernels: syncCycles = fixed + body (graph lane, v0).

For every kernel of graph/kernels.tsv the tool builds the module as the kit does (lab-asm --contract C
--format obj, then module/writer/write_kernel_module.py), reads the .dsp back with the independent reader
(module/writer/read_module.py), and splits its header syncCycles along the flow model's worst path
(module/cycles/flow_model.py) into categories:

  fixed (per-module cost):
    entry  the DAG stall the model charges at the module entry (HYP-C1: the word before the entry,
           the previous module's last delay slot, is assumed to write a DAG register)
    exit   the exit JUMP ret_sync (DB) and the NOPs in its two delay slots (a filled slot counts as
           what it holds)
    in     the loads of input pads: Type 15 DM(input<i>, I7) (sync_in, param) and Type 14
           Rn = DM(input<i>) (async_in)
    out    the stores of sync outputs, Type 15 DM(_out<j>, I7)
    mode1  contract 17: DM(save) = MODE1, BIT SET/CLR MODE1, MODE1 = DM(save), and a NOP that is the
           settling slot after a MODE1 write (outside the exit delay slots)
    lzero  Type 17 L<k> = 0: sharc-kc restores the sync ABI preset L = 0 after a circular buffer
    dag    DAG setup: Type 17 loads of I/M/L/B, Type 14 loads and stores of I/M/L/B (circ pointers,
           routed params), Type 14 stores of R into a routed-param scratch word (G4-A4), and the DAG
           stalls whose writer is one of these words
  body     everything else on the path (compute, state and spill traffic, branches, loop overhead,
           other stalls)
  floor    syncCycles - flow bound: the writer's length floor, syncCycles >= seg_sync length

Only instruction words from the packaged .dsp (seg_sync as read back) and the lab.obj.v1 relocations
are used; nothing is guessed from the source text. Cycle numbers are the flow model's (HYP-C1..C5,
UM ch. 13 one cycle per instruction plus the listed extras), not card measurements.

Usage:
  overhead.py --root ROOT --lab-asm LAB_ASM --work DIR table [--write FILE | --check FILE]
  overhead.py --root ROOT --lab-asm LAB_ASM --work DIR sum
  overhead.py --root ROOT --lab-asm LAB_ASM --work DIR json
Exit 0 ok, 1 check failed, 2 usage or build error.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import subprocess
import sys

FIXED = ("entry", "exit", "in", "out", "mode1", "lzero", "dag")
CATS = FIXED + ("body", "floor")
UREG_MODE1 = 0x7B
BEGIN = "<!-- BEGIN overhead.py %s -->"
END = "<!-- END overhead.py %s -->"
REGIONS = ("kernels", "summary", "chains")


class ToolError(Exception):
    pass


# ---------------------------------------------------------------------------------------------- inputs

def read_tsv(path: str) -> list[list[str]]:
    rows = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            rows.append([n] + line.split("\t"))
    return rows


def read_kernels(path: str) -> list[dict]:
    out, seen = [], set()
    for row in read_tsv(path):
        n, f = row[0], row[1:]
        if len(f) != 5:
            raise ToolError(f"{path}:{n}: 5 tab-separated fields expected, got {len(f)}")
        key, contract, src, abi, trips = f
        if key in seen:
            raise ToolError(f"{path}:{n}: duplicate key {key}")
        if contract not in ("16", "17"):
            raise ToolError(f"{path}:{n}: contract must be 16 or 17")
        seen.add(key)
        out.append({"key": key, "contract": int(contract), "src": src, "abi": abi,
                    "trips": [] if trips == "-" else trips.split(",")})
    return out


def read_chains(path: str, kernels: dict) -> list[dict]:
    """name, instances (inst=key[:any|rnd0|rnd1], run order), edges (a.out>b.in), external outputs
    (inst.out, or '-'), note."""
    out = []
    for row in read_tsv(path):
        n, f = row[0], row[1:]
        if len(f) != 5:
            raise ToolError(f"{path}:{n}: 5 tab-separated fields expected, got {len(f)}")
        name, insts, edges, ext, note = f
        inst = []
        for spec in insts.split(","):
            iname, _, rest = spec.partition("=")
            key, _, mode = rest.partition(":")
            if key not in kernels:
                raise ToolError(f"{path}:{n}: unknown kernel {key}")
            if mode not in ("", "any", "rnd0", "rnd1"):
                raise ToolError(f"{path}:{n}: mode {mode!r}")
            inst.append({"name": iname, "key": key, "mode": mode})
        names = [i["name"] for i in inst]
        if len(set(names)) != len(names):
            raise ToolError(f"{path}:{n}: duplicate instance")
        el = []
        for e in ([] if edges == "-" else edges.split(",")):
            a, _, b = e.partition(">")
            (sa, _, oa), (sb, _, ib) = a.partition("."), b.partition(".")
            if sa not in names or sb not in names or names.index(sa) >= names.index(sb):
                raise ToolError(f"{path}:{n}: edge {e} must go from an earlier instance to a later one "
                                "(a forward wire in run order, same-DSP latency 0)")
            el.append((sa, oa, sb, ib))
        ex = set() if ext == "-" else set(ext.split(","))
        out.append({"name": name, "inst": inst, "edges": el, "external": ex, "note": note})
    return out


# ---------------------------------------------------------------------------------------------- build

def run(cmd: list[str]) -> str:
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
    if r.returncode != 0:
        raise ToolError(f"{' '.join(cmd)}: exit {r.returncode}: {r.stderr.strip()}")
    return r.stdout


def package(k: dict, root: str, labasm: str, work: str) -> dict:
    tag = k["key"].replace("/", "__")
    objp, dspp, factp = (os.path.join(work, tag + s) for s in (".obj.json", ".dsp", ".facts.json"))
    obj_text = run([labasm, "--contract", str(k["contract"]), "--format", "obj", os.path.join(root, k["src"])])
    with open(objp, "w", encoding="utf-8") as fh:
        fh.write(obj_text)
    targs = sum((["--trip", t] for t in k["trips"]), [])
    run([sys.executable, "-I", "-B", os.path.join(root, "module/writer/write_kernel_module.py"), objp,
         os.path.join(root, k["abi"]), dspp, "--json", factp] + targs)
    import read_module  # noqa: E402  (module/writer, independent of the writer)
    rd, errs = read_module.read(dspp, os.path.join(root, k["abi"]))
    if errs:
        raise ToolError(f"{k['key']}: reader errors {errs}")
    with open(factp, encoding="utf-8") as fh:
        facts = json.load(fh)
    return {"obj": json.loads(obj_text), "facts": facts, "dsp": rd}


# ---------------------------------------------------------------------------------------------- roles

def _bits(w: int, hi: int, lo: int) -> int:
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


def _dag_ureg(u: int) -> bool:
    return 1 <= (u >> 4) <= 4


def roles(words: list[int], relocs: list[dict], ins: list[dict], facts: dict) -> list[str]:
    """Role of each seg_sync word, from its instruction bits and its relocation (see the module doc)."""
    rel = {r["word"]: r for r in relocs}
    lay = facts["layout"]
    m1 = (lay.get("mode1save") or {}).get("off")
    scratch = {s["off"] for s in lay.get("scratch", [])} - ({m1} if m1 is not None else set())
    exit_slots = {x["idx"] + d for x in ins if x["kind"] == "exit" for d in (1, 2)}
    out = []
    for i, w in enumerate(words):
        top, r = w >> 40, rel.get(i)
        sym = r["symbol"] if r else None
        ureg = _bits(w, 39, 32)
        if ins[i]["kind"] == "exit":
            role = "exit"
        elif w == 0 and i in exit_slots:
            role = "exit"
        elif w == 0 and i > 0 and out[i - 1] == "mode1" and words[i - 1] >> 40 in (0x10, 0x14):
            role = "mode1"                       # settling NOP after a MODE1 write (DOMAIN_V17 s.3)
        elif sym and sym.startswith("input") and top in (0xAE, 0x10):
            role = "in:" + sym
        elif sym and sym.startswith("_out") and top == 0xAF:
            role = "out:" + sym
        elif top in (0x10, 0x11) and ureg == UREG_MODE1:
            role = "mode1"
        elif top == 0x14:
            role = "mode1"
        elif top == 0x0F and ureg >> 4 == 3 and _bits(w, 31, 0) == 0:
            role = "lzero"                       # restore L = 0 (the sync ABI preset, K-4)
        elif top == 0x0F and _dag_ureg(ureg):
            role = "dag"
        elif top in (0x10, 0x11) and _dag_ureg(ureg):
            role = "dag"
        elif top == 0x11 and sym == "_priv" and r["addend"] in scratch:
            role = "dag"                         # G4-A4 routed param: R -> scratch, then scratch -> M
        else:
            role = "body"
        out.append(role)
    return out


def cat(role: str) -> str:
    return role.split(":", 1)[0]


# ---------------------------------------------------------------------------------------------- path

def preds_of(ins: list[dict], loops: dict) -> dict:
    """Static predecessors, the same construction as flow_model.model_words (DAG stall rule)."""
    n = len(ins)
    preds = {k: ({k - 1} if k > 0 else {"entry"}) for k in range(n)}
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
    return preds


def worst_path(words: list[int], relocs: list[dict], trips: dict, facts: dict) -> dict:
    import flow_model  # noqa: E402
    model = flow_model.model_words(words, relocs, dict(trips))
    n = len(words)
    rel = {r["word"]: r for r in relocs}
    ins = [flow_model.classify(i, w, rel.get(i), n) for i, w in enumerate(words)]
    loops = {lp["do"]: lp for lp in model["loops"]}
    cost = [p["cycles"] for p in model["per_instruction"]]
    stalls = set(model["stalls"])
    role = roles(words, relocs, ins, facts)
    preds = preds_of(ins, loops)
    unit = []
    for k in range(n):
        c = collections.Counter({role[k]: 1})
        if k in stalls:
            if "entry" in preds[k]:
                c["entry"] += 1
            elif any(p != "entry" and ins[p]["dag_write"] and role[p] == "dag" for p in preds[k]):
                c["dag"] += 1
            else:
                c["body"] += 1
        if sum(c.values()) != cost[k]:
            raise ToolError(f"word {k}: cost {cost[k]} but {dict(c)}")
        unit.append((cost[k], c))

    def add(*xs):
        t, c = 0, collections.Counter()
        for a, b in xs:
            t += a
            c.update(b)
        return t, c

    def pick(taken, fall):                 # flow_model: max(taken, fall) keeps taken on a tie
        return taken if taken[0] >= fall[0] else fall

    pen = (2, collections.Counter({"body": 2}))
    memo: dict = {}

    def best(k, ctx):
        if ctx[0] == "body" and k == ctx[2] + 1:
            return 0, collections.Counter()
        key = (k, ctx)
        if key in memo:
            return memo[key]
        x = ins[k]
        kind = x["kind"]
        c = unit[k]
        if kind == "op":
            r = add(c, best(k + 1, ctx))
        elif kind == "exit":
            r = add(c, unit[k + 1], unit[k + 2])
        elif kind == "rts":
            taken = add(c, unit[k + 1], unit[k + 2]) if x["delayed"] else add(c, pen)
            r = taken if x["cond"] == flow_model.COND_TRUE else pick(taken, add(c, best(k + 1, ctx)))
        elif kind == "jump":
            slots = add(unit[k + 1], unit[k + 2]) if x["delayed"] else pen
            taken = add(c, slots, best(x["target"], ctx))
            r = taken if x["cond"] == flow_model.COND_TRUE else pick(taken, add(c, best(k + 1, ctx)))
        elif kind == "call":
            ret = k + (3 if x["delayed"] else 1)
            slots = add(unit[k + 1], unit[k + 2]) if x["delayed"] else pen
            taken = add(c, slots, best(x["target"], ("sub",)), best(ret, ctx))
            r = taken if x["cond"] == flow_model.COND_TRUE else pick(taken, add(c, best(k + 1, ctx)))
        else:
            lp = loops[k]
            bt, bc = best(k + 1, ("body", k, lp["end"]))
            body = (bt * lp["max"], collections.Counter({a: b * lp["max"] for a, b in bc.items()}))
            short = lp["short_overhead"]
            r = add(c, body, (short, collections.Counter({"body": short})), best(lp["end"] + 1, ctx))
        memo[key] = r
        return r

    total, counts = best(0, ("main",))
    if total != model["sync_cycles"]:
        raise ToolError(f"path total {total} != flow model {model['sync_cycles']}")
    return {"total": total, "roles": dict(counts), "model": model["sync_cycles"], "n": n}


# ---------------------------------------------------------------------------------------------- kernels

def analyse(k: dict, root: str, labasm: str, work: str) -> dict:
    p = package(k, root, labasm, work)
    obj, facts, rd = p["obj"], p["facts"], p["dsp"]
    words = [int(w, 16) for w in obj["words"]]
    dwords = [int(w, 16) for w in rd["seg_sync"]]
    if len(words) != len(dwords):
        raise ToolError(f"{k['key']}: obj {len(words)} words, .dsp {len(dwords)}")
    rel = {r["word"]: r for r in obj["relocs"]}
    for i, (a, b) in enumerate(zip(words, dwords)):
        keep = 0 if i not in rel else (32 if rel[i]["type"] == 3 else 24)
        if a >> keep != b >> keep:
            raise ToolError(f"{k['key']}: word {i} differs between obj and .dsp outside its relocated field")
    trips = {int(a, 0): int(b, 0) for a, b in (t.split("=", 1) for t in k["trips"])}
    # the .dsp words carry the same opcode bits; the flow model is fed what the writer fed it
    wp = worst_path(words, obj["relocs"], trips, facts)
    header = rd["syncCycles"]
    if header != max(wp["total"], len(words)):
        raise ToolError(f"{k['key']}: header syncCycles {header} != max(flow {wp['total']}, words {len(words)})")
    cats = collections.Counter()
    ins_, outs_ = collections.Counter(), collections.Counter()
    for role, v in wp["roles"].items():
        cats[cat(role)] += v
        if role.startswith("in:"):
            ins_[role[3:]] += v
        elif role.startswith("out:"):
            outs_[role[4:]] += v
    cats["floor"] = header - wp["total"]
    fixed = sum(cats[c] for c in FIXED)
    body = cats["body"] + cats["floor"]
    if fixed + body != header:
        raise ToolError(f"{k['key']}: fixed {fixed} + body {body} != syncCycles {header}")
    lay = facts["layout"]
    slot_in = {v["slot"]: s for s, v in lay["inputs"].items()}
    slot_out = {v["slot"]: s for s, v in lay["outputs"].items()}
    return {"key": k["key"], "contract": k["contract"], "syncCycles": header, "flow": wp["total"],
            "words": len(words), "pm": rd["seg_sync_words"], "dm": rd["seg_mod_words"],
            "nIn": rd["numIn"], "nS": rd["numSyncOut"], "cats": {c: cats[c] for c in CATS},
            "fixed": fixed, "body": body, "in_by_sym": dict(ins_), "out_by_sym": dict(outs_),
            "slot_in": slot_in, "slot_out": slot_out,
            "rnd1": cats["mode1"] > 0 and k["contract"] == 17}


# ---------------------------------------------------------------------------------------------- chains

def chain_estimate(ch: dict, res: dict) -> dict:
    """Upper and lower estimate of what fusing the instances into one module saves (flow-model cycles)."""
    inst = ch["inst"]
    rs = [res[i["key"]] for i in inst]
    n = len(inst)
    unfused = sum(r["syncCycles"] for r in rs)
    hi = collections.Counter()
    lo_minus = collections.Counter()
    # boundaries: every exit but the last one, every entry stall but the first one
    hi["exit"] = sum(r["cats"]["exit"] for r in rs[:-1])
    hi["entry"] = sum(r["cats"]["entry"] for r in rs[1:])
    lo_minus["entry"] = hi["entry"]            # the stall may stay if the code before writes a DAG register
    hi["lzero"] = sum(r["cats"]["lzero"] for r in rs[:-1])
    lo_minus["lzero"] = hi["lzero"]            # kept if a later kernel relies on L = 0 for that register
    # MODE1: 1 save + (set, restore) per run of rnd1 instances; 'any' instances may join a run
    modes = []
    for i, r in zip(inst, rs):
        m = i["mode"] or ("rnd1" if r["rnd1"] else "rnd0")
        if m == "rnd1" and not r["rnd1"]:
            raise ToolError(f"{ch['name']}: {i['name']} marked rnd1 without a MODE1 sequence")
        if m != "rnd1" and r["rnd1"]:
            raise ToolError(f"{ch['name']}: {i['name']} has a MODE1 sequence but is marked {m}")
        modes.append(m)
    runs, inrun = 0, False
    for m in modes:
        if m == "rnd1" and not inrun:
            runs, inrun = runs + 1, True
        elif m == "rnd0":
            inrun = False
    m1_unfused = sum(r["cats"]["mode1"] for r in rs)
    m1_fused = (1 + 2 * runs) if runs else 0
    hi["mode1"] = m1_unfused - m1_fused
    lo_minus["mode1"] = 2 * runs if runs else 0   # a settling NOP after each MODE1 write of the fused code
    # wires: the reader's load goes; the writer's store goes unless the output is read outside
    names = [i["name"] for i in inst]
    for sa, oa, sb, ib in ch["edges"]:
        ra, rb = rs[names.index(sa)], rs[names.index(sb)]
        if oa not in ra["slot_out"] or ib not in rb["slot_in"]:
            raise ToolError(f"{ch['name']}: no slot {sa}.{oa} or {sb}.{ib}")
        hi["in"] += rb["in_by_sym"].get(rb["slot_in"][ib], 0)
        if f"{sa}.{oa}" not in ch["external"]:
            hi["out"] += ra["out_by_sym"].get(ra["slot_out"][oa], 0)
        lo_minus["move"] += 1                  # a register move may replace the wire
    # an output that feeds several readers is stored once at most: count each internal store once
    seen, dup = set(), 0
    for sa, oa, sb, ib in ch["edges"]:
        if f"{sa}.{oa}" in ch["external"]:
            continue
        if (sa, oa) in seen:
            dup += res[inst[names.index(sa)]["key"]]["out_by_sym"].get(
                res[inst[names.index(sa)]["key"]]["slot_out"][oa], 0)
        seen.add((sa, oa))
    hi["out"] -= dup
    high = sum(hi.values())
    low = max(0, high - sum(lo_minus.values()))
    dm_hi = 6 * (n - 1) + len(ch["edges"]) + len(seen)
    flow = sum(r["flow"] for r in rs)
    words = sum(r["words"] for r in rs)
    # words removed: every saved cycle is one removed 1-cycle word except the entry stalls
    wsaved_hi, wsaved_lo = high - hi["entry"], low
    header = (max(flow - high, words - wsaved_hi), max(flow - low, words - wsaved_lo))
    return {"name": ch["name"], "n": n, "unfused": unfused, "flow": flow, "words": words, "high": high,
            "low": low, "hi": dict(hi), "lo_minus": dict(lo_minus), "fused_flow": (flow - high, flow - low),
            "fused_header": header, "runs": runs,
            "m1": (m1_unfused, m1_fused), "dm_hi": dm_hi, "modes": modes, "note": ch["note"],
            "members": " → ".join(f"{i['name']}={i['key']}" for i in inst)}


# ---------------------------------------------------------------------------------------------- render

def render(results: list[dict], chains: list[dict]) -> dict:
    hdr = ("| kernel | c | words | syncCycles | entry | exit | in | out | mode1 | lzero | dag | **fixed** | body |"
           " floor | fixed % | pads in/out | DM |")
    sep = "|" + "---|" * 17
    lines = [hdr, sep]
    for r in results:
        c = r["cats"]
        pct = f"{100 * r['fixed'] / r['syncCycles']:.0f}"
        lines.append(f"| {r['key']} | {r['contract']} | {r['words']} | {r['syncCycles']} | {c['entry']} | "
                     f"{c['exit']} | {c['in']} | {c['out']} | {c['mode1']} | {c['lzero']} | {c['dag']} | **{r['fixed']}** | "
                     f"{c['body']} | {c['floor']} | {pct} | {r['nIn']}/{r['nS']} | {r['dm']} |")
    tot = collections.Counter()
    for r in results:
        tot.update(r["cats"])
        tot["fixed"] += r["fixed"]
        tot["sc"] += r["syncCycles"]
        tot["words"] += r["words"]
    lines.append(f"| **all {len(results)}** | | {tot['words']} | {tot['sc']} | {tot['entry']} | {tot['exit']} | "
                 f"{tot['in']} | {tot['out']} | {tot['mode1']} | {tot['lzero']} | {tot['dag']} | **{tot['fixed']}** | {tot['body']} |"
                 f" {tot['floor']} | | | |")
    kern = "\n".join(lines)

    def stats(rs, label):
        if not rs:
            return None
        b = [r["cats"]["entry"] + r["cats"]["exit"] + r["cats"]["mode1"] + r["cats"]["lzero"] for r in rs]
        io = [r["cats"]["in"] + r["cats"]["out"] for r in rs]
        fx = [r["fixed"] for r in rs]
        pc = [100 * r["fixed"] / r["syncCycles"] for r in rs]
        med = lambda v: sorted(v)[len(v) // 2]       # noqa: E731  (upper median, deterministic)
        return (f"| {label} | {len(rs)} | {min(b)}–{max(b)} (median {med(b)}) | {min(io)}–{max(io)} (median "
                f"{med(io)}) | {min(fx)}–{max(fx)} (median {med(fx)}) | {med(pc):.0f} % |")
    c16 = [r for r in results if not r["rnd1"]]
    c17 = [r for r in results if r["rnd1"]]
    s = ["| group | kernels | boundary (entry + exit + mode1 + lzero) | I/O (in + out) | fixed | fixed / syncCycles, median |",
         "|---|---|---|---|---|---|"]
    for row in (stats(c16, "no MODE1 sequence"), stats(c17, "contract 17 with the MODE1 sequence"),
                stats(results, "all")):
        if row:
            s.append(row)
    summ = "\n".join(s)

    cl = ["| chain | modules (run order) | Σ syncCycles (header) | Σ flow bound | saved, high | saved, low | "
          "high = exit + entry + mode1 + lzero + in + out | fused flow bound | fused header (length floor) | "
          "MODE1 words | DM words saved (≤) |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for e in chains:
        h = e["hi"]
        cl.append(f"| {e['name']} | {e['members']} | {e['unfused']} | {e['flow']} | {e['high']} | {e['low']} | "
                  f"{h.get('exit', 0)} + {h.get('entry', 0)} + {h.get('mode1', 0)} + {h.get('lzero', 0)} + {h.get('in', 0)} + "
                  f"{h.get('out', 0)} | {e['fused_flow'][0]}–{e['fused_flow'][1]} | "
                  f"{e['fused_header'][0]}–{e['fused_header'][1]} | {e['m1'][0]} → {e['m1'][1]} | {e['dm_hi']} |")
    return {"kernels": kern, "summary": summ, "chains": "\n".join(cl)}


def splice(text: str, regions: dict) -> str:
    for name in REGIONS:
        b, e = BEGIN % name, END % name
        i, j = text.find(b), text.find(e)
        if i < 0 or j < i:
            raise ToolError(f"region {name} markers missing")
        text = text[:i + len(b)] + "\n" + regions[name] + "\n" + text[j:]
    return text


# ---------------------------------------------------------------------------------------------- main

def compute(a) -> tuple[list[dict], list[dict]]:
    here = os.path.dirname(os.path.abspath(__file__))
    gdir = os.path.dirname(here)
    sys.path.insert(0, os.path.join(a.root, "module", "cycles"))
    sys.path.insert(0, os.path.join(a.root, "module", "writer"))
    os.makedirs(a.work, exist_ok=True)
    ks = read_kernels(os.path.join(gdir, "kernels.tsv"))
    results = []
    for k in ks:
        try:
            results.append(analyse(k, a.root, a.lab_asm, a.work))
        except ToolError as e:
            raise ToolError(f"{k['key']}: {e}") from None
    res = {r["key"]: r for r in results}
    chains = [chain_estimate(c, res) for c in read_chains(os.path.join(gdir, "chains.tsv"), res)]
    return results, chains


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True)
    ap.add_argument("--lab-asm", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("mode", choices=("table", "sum", "json"))
    ap.add_argument("--write")
    ap.add_argument("--check")
    a = ap.parse_args(argv)
    try:
        results, chains = compute(a)
    except (ToolError, OSError, ValueError, KeyError) as e:
        print(f"overhead: {e}", file=sys.stderr)
        return 2
    if a.mode == "json":
        json.dump({"kernels": results, "chains": chains}, sys.stdout, indent=1, sort_keys=True, default=list)
        sys.stdout.write("\n")
        return 0
    if a.mode == "sum":
        bad = [r["key"] for r in results if r["fixed"] + r["body"] != r["syncCycles"]]
        for r in results:
            print(f"{r['key']}: fixed {r['fixed']} + body {r['body']} = {r['fixed'] + r['body']} "
                  f"(syncCycles {r['syncCycles']}, flow {r['flow']})")
        print(f"{len(results) - len(bad)}/{len(results)} kernels: fixed + body = syncCycles")
        return 1 if bad else 0
    regions = render(results, chains)
    target = a.write or a.check
    if not target:
        for name in REGIONS:
            print(regions[name] + "\n")
        return 0
    with open(target, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, regions)
    if a.write:
        with open(a.write, "w", encoding="utf-8") as fh:
            fh.write(new)
        return 0
    if new != text:
        print(f"overhead: {a.check} differs from the regenerated table (run with --write)", file=sys.stderr)
        return 1
    print(f"{a.check}: regenerated regions identical ({len(results)} kernels, {len(chains)} chains)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
