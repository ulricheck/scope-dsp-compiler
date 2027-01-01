#!/usr/bin/env python3
"""module.*.outpairs* CTest driver: sync output pairs (module/OUTPUT-PAIRS.md, WRITER.md s.8.5).

With its default layout, a module's sync output j sits at seg_mod word 5 + j, written with DM(_out<j>, I7),
so output j writes words 5 + j and 5 + j + 1 on alternate samples: neighbouring outputs share a word.
write_kernel_module.py --output-pairs declares 2 nS outputs and puts output j at 5 + 2j (declared output 2j),
so each output owns a pair.

CASE build: kmod/kout2, kout3 and kread written with and without --output-pairs; without the flag the bytes
do not depend on it existing (kread, 1 output, is byte-identical either way); pair layout facts (numSyncOut
2 nS, _out<j> at 5 + 2j, out_pad 2j, the `<name>_w2` second-word pads), the reader with and without --abi.
CASE negative: reader refusals on edited pair modules (second-word name, its pad type, a mixed stride).
CASE graph: graphs built only with the pin's own Rack.load / set_in_pad / connect (upstream_harness.py chain)
and run sample by sample on lab::v17 (I7 = sample & 1): the reader kread before and after kout2 / kout3, wired
to every output, with the default layout and with pairs; the sync-block slot path on one DSP (connect
slot=True); a cross-DSP read (writer DSP 3, reader DSP 4, the sync block copied after each sample: a model of
the bus, not its timing). Each reader value is checked against the exact expected sequence.

usage: test_outpairs.py CASE --asm LAB_ASM --work DIR [--exec EXEC --sndpulsar DIR --pin P] [--samples N]
Offline only. Exit 0 pass, 1 fail, 77 skip.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
WRITER = os.path.join(MOD, "writer", "write_kernel_module.py")
READER = os.path.join(MOD, "writer", "read_module.py")
HARNESS = os.path.join(MOD, "loader", "upstream_harness.py")
KDIR = os.path.join(MOD, "kernels", "kmod")
FAILS: list[str] = []
M32 = 0xFFFFFFFF


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def built(a, k, pairs: bool):
    tag = f"{k}{'.pairs' if pairs else ''}"
    obj = os.path.join(a.work, f"{k}.obj.json")
    r = run([a.asm, "--format", "obj", os.path.join(KDIR, f"{k}.s")])
    if r.returncode != 0:
        raise SystemExit(f"lab-asm {k}: {r.stderr.strip()}")
    with open(obj, "w", encoding="utf-8") as fh:
        fh.write(r.stdout)
    out, fj = os.path.join(a.work, f"{tag}.dsp"), os.path.join(a.work, f"{tag}.facts.json")
    r = run([sys.executable, "-I", "-B", WRITER, obj, os.path.join(KDIR, f"{k}.abi"), out, "--json", fj]
            + (["--output-pairs"] if pairs else []))
    check(r.returncode == 0, f"{tag}: writer {r.returncode} {r.stderr.strip()}")
    if r.returncode:
        return out, None
    with open(fj, encoding="utf-8") as fh:
        return out, json.load(fh)


def read(path, abi=None):
    r = run([sys.executable, "-I", "-B", READER, path] + (["--abi", abi] if abi else []))
    return r.returncode, (json.loads(r.stdout) if r.stdout else {})


# ------------------------------------------------------------------ build
def t_build(a):
    for k, ns in (("kout2", 2), ("kout3", 3), ("kread", 1)):
        out0, f0 = built(a, k, False)
        out1, f1 = built(a, k, True)
        if f0 is None or f1 is None:
            continue
        check(f0["numSyncOut"] == ns and "output_pairs" not in f0, f"{k}: default layout facts")
        check([f0["layout"]["outputs"][f"_out{j}"]["seg_mod_word"] for j in range(ns)] == [5 + j for j in range(ns)],
              f"{k}: default output words")
        if ns < 2:
            check(open(out0, "rb").read() == open(out1, "rb").read(), f"{k}: one output, --output-pairs changed the bytes")
        else:
            lay = f1["layout"]
            check(f1["numSyncOut"] == 2 * ns and f1.get("output_pairs") is True, f"{k}: pair facts {f1['numSyncOut']}")
            check([lay["outputs"][f"_out{j}"]["seg_mod_word"] for j in range(ns)] == [5 + 2 * j for j in range(ns)]
                  and [lay["outputs"][f"_out{j}"]["out_pad"] for j in range(ns)] == [2 * j for j in range(ns)],
                  f"{k}: pair output words {lay['outputs']}")
            check(lay["priv_base"] == 6 + 2 * ns + f1["numIn"]
                  and lay["inputs"]["input0"]["seg_mod_word"] == 6 + 2 * ns, f"{k}: pair input/private words")
            n = f1["names"]
            outs = n[2 + 2 * f1["numIn"]::2]
            check(outs == [x for j in range(ns) for x in (f"y{j}", f"y{j}_w2")], f"{k}: pad names {outs}")
        for p in (out0, out1):
            for abi in (None, os.path.join(KDIR, f"{k}.abi")):
                rc, rep = read(p, abi)
                check(rc == 0 and not rep.get("errors"), f"{k} {os.path.basename(p)} --abi {bool(abi)}: {rep.get('errors')}")
                check(bool(rep.get("output_pairs")) == (p == out1 and ns >= 2), f"{k}: reader output_pairs")
        print(f"{k}: default {f0['size']} bytes ({f0['sha256'][:12]}), pairs {f1['size']} bytes ({f1['sha256'][:12]}), "
              f"numSyncOut {f0['numSyncOut']} -> {f1['numSyncOut']}")
    return 0


# ------------------------------------------------------------------ negative
def seg_desc_edit(data: bytearray, word: int, value: int) -> None:
    """Overwrite the top 32 bits of DM word `word` of seg_desc."""
    nscns = struct.unpack_from("<H", data, 2)[0]
    opthdr = struct.unpack_from("<H", data, 16)[0]
    for i in range(nscns):
        h = 20 + opthdr + 40 * i
        if data[h:h + 8].split(b"\0")[0] == b"seg_desc":
            ptr = struct.unpack_from("<I", data, h + 20)[0]
            struct.pack_into(">I", data, ptr + 5 * word, value)
            return
    raise SystemExit("no seg_desc")


def name_edit(data: bytearray, old: str, new: str) -> None:
    """Rename one pad short name in seg_name (same length; one character per DM word)."""
    assert len(old) == len(new)
    want = b"".join(bytes([0, 0, 0, ord(c), 0]) for c in old + "\0")
    i = bytes(data).find(b"\0\0\0\0\0" + want)
    assert i >= 0, old
    for k, c in enumerate(new):
        data[i + 5 + 5 * k + 3] = ord(c)


def sym_value_edit(data: bytearray, name: str, value: int) -> None:
    symptr, nsyms = struct.unpack_from("<II", data, 8)
    for i in range(nsyms):
        o = symptr + 18 * i
        if data[o:o + 8].split(b"\0")[0] == name.encode():
            struct.pack_into("<I", data, o + 8, value)
            return
    raise SystemExit(f"no symbol {name}")


def t_negative(a):
    out, f = built(a, "kout3", True)
    if f is None:
        return 0
    base = open(out, "rb").read()
    n_in = f["numIn"]

    def refused(tag, edit, needle, abi=None):
        d = bytearray(base)
        edit(d)
        p = os.path.join(a.work, f"kout3.{tag}.dsp")
        with open(p, "wb") as fh:
            fh.write(d)
        rc, rep = read(p, abi)
        check(rc == 1 and any(needle in e for e in rep.get("errors", [])), f"{tag}: {rc} {rep.get('errors')}")
    refused("w2_name", lambda d: name_edit(d, "y1_w2", "y1_x2"), "is not named y1_w2")
    # second word of y0 (declared output 1): pad type i32 -> f32
    refused("w2_type", lambda d: (seg_desc_edit(d, 6 + 3 * (n_in + 1), 0x8002),
                                  seg_desc_edit(d, 7 + 3 * (n_in + 1), 0xBF800000),
                                  seg_desc_edit(d, 8 + 3 * (n_in + 1), 0x3F800000)), "second word's pad type differs")
    refused("mixed", lambda d: sym_value_edit(d, "_out2", 5 + 3), "_out2 must mark seg_mod sync-out word")
    two = os.path.join(a.work, "kout3_two.abi")             # the .abi of a 2-output kernel against the module
    with open(os.path.join(KDIR, "kout3.abi"), encoding="utf-8") as fh, open(two, "w", encoding="utf-8") as fo:
        fo.write("".join(ln for ln in fh if " y2 " not in ln))
    refused("abi_count", lambda d: None, "abi: 1 pads / 4 outputs, module 1 / 6", abi=two)
    print("negative: 4 reader refusals on edited pair modules")
    return 0


# ------------------------------------------------------------------ graph
def chain(a, tag, modules, wires):
    spec = os.path.join(a.work, f"{tag}.spec.json")
    with open(spec, "w", encoding="utf-8") as fh:
        json.dump({"modules": modules, "wires": wires}, fh)
    r = run([sys.executable, "-I", "-B", HARNESS, f"--sndpulsar={a.sndpulsar}", f"--pin={a.pin}", "chain", spec,
             os.path.join(a.work, f"h_{tag}")])
    if r.returncode == 77:
        return 77
    check(r.returncode == 0, f"{tag}: harness chain {r.returncode} {r.stderr[-400:]}")
    return json.loads(r.stdout) if r.returncode == 0 else None


def ranges(addrs):
    out, lo = [], None
    for x in sorted(addrs):
        if lo is None or x != hi + 1:
            if lo is not None:
                out.append((lo, hi))
            lo = x
        hi = x
    if lo is not None:
        out.append((lo, hi))
    return out


def simulate(a, g, samples, extra_dm=None, bus=None):
    """Run every DSP of graph g for `samples` word clocks on lab::v17; return per sample the DM after it.
    bus: (src DSP, dst DSP, addresses) copied from src to dst after each sample (a model of the sync bus)."""
    mem = {}
    for d, v in g["dsps"].items():
        dm = {int(k, 16): int(x, 16) for k, x in v["dm"].items()}
        nul = int(v["null"], 16)
        dm.setdefault(nul, 0)
        dm.setdefault(nul + 1, 0)
        for x in (extra_dm or {}).get(d, []):
            dm.setdefault(x, 0)
        mem[d] = dm
    for d in (bus[1],) if bus else ():
        for x in bus[2]:
            mem[d].setdefault(x, 0)
    hist = []
    for n in range(samples):
        snap = {}
        for d, v in sorted(g["dsps"].items()):
            lines = [f"pm {k} {w}" for k, w in v["pm"].items()]
            lines += [f"dm {x:x} {y:x}" for x, y in sorted(mem[d].items())]
            lines += [f"rw {lo:x} {hi:x}" for lo, hi in ranges(mem[d])]
            lines += [f"i7 {n & 1}", "mode1 14fc", f"pc {v['entry']}", f"stop {v['ret_sync']}"]
            r = run([a.exec, "spec"], input="\n".join(lines) + "\n")
            if r.returncode != 0:
                check(False, f"exec DSP{d} sample {n}: {r.stderr.strip()}")
                return hist
            res = {}
            for ln in r.stdout.splitlines():
                t = ln.split()
                if t[0] == "dm":
                    mem[d][int(t[1], 16)] = int(t[2], 16)
                else:
                    res[t[0]] = t[1]
            check(res.get("error") == "ok", f"DSP{d} sample {n}: {res.get('error')}")
            snap[d] = dict(mem[d])
        if bus:
            for x in bus[2]:
                mem[bus[1]][x] = mem[bus[0]][x]
        hist.append(snap)
    return hist


def want_reader(k, ns, n, order, pairs):
    """Expected reader value at sample n for a writer with ns outputs y_j = (j + 1) c, c = n + 1 after sample n,
    wired to output k; 'after': the same sample; 'before': with the default layout the word 5 + k + I7 was last
    written in sample n - 1 by output k - 1 (I7 = 0) or k + 1 (I7 = 1) when that output exists, else by output
    k itself in sample n - 2; with pairs (or a slot) always by output k in sample n - 2."""
    if order == "after":
        return (k + 1) * (n + 1) & M32
    i7 = n & 1
    nb = k - 1 if i7 == 0 else k + 1
    if not pairs and 0 <= nb < ns:
        return (nb + 1) * n & M32                     # neighbour, sample n - 1 (c = n)
    return (k + 1) * (n - 1) & M32 if n >= 2 else 0   # own, sample n - 2 (c = n - 1)


def t_graph(a):
    if not a.exec:
        print("SKIP: no module_kernel_exec_v17")
        return 77
    if not a.sndpulsar:
        print("SKIP: no fork checkout")
        return 77
    rd, _ = built(a, "kread", False)
    runs = 0
    for k_w, ns in (("kout2", 2), ("kout3", 3)):
        for pairs in (False, True):
            wr, fw = built(a, k_w, pairs)
            if fw is None:
                continue
            for order in ("before", "after"):
                for k in range(ns):
                    out_pad = 2 * k if pairs else k
                    mods = [{"path": rd, "dsp": 3}, {"path": wr, "dsp": 3, "values": {"0": 1}}]
                    if order == "after":
                        mods.reverse()
                    w_i, r_i = (1, 0) if order == "before" else (0, 1)
                    tag = f"{k_w}{'_p' if pairs else ''}_{order}_{k}"
                    g = chain(a, tag, mods, [[w_i, out_pad, r_i, 0, False]])
                    if g == 77:
                        return 77
                    if g is None:
                        continue
                    wm, rm = g["modules"][w_i], g["modules"][r_i]
                    check(rm["inputs"]["0"] == wm["outputs"][out_pad], f"{tag}: reader input {rm['inputs']} "
                          f"not output {out_pad} {wm['outputs']}")
                    check(g["dsps"]["3"]["chain"] == [m["name"] for m in g["modules"]], f"{tag}: chain order")
                    hist = simulate(a, g, a.samples)
                    rbase = int(rm["seg_mod"], 16)
                    got = [h["3"][rbase + 5 + (n & 1)] for n, h in enumerate(hist)]
                    want = [want_reader(k, ns, n, order, pairs) for n in range(len(hist))]
                    check(got == want, f"{tag}: reader {got} want {want}")
                    nbr = sum(1 for n in range(len(hist)) if got[n] % (k + 1) or got[n] // (k + 1) not in (n + 1, n - 1, 0))
                    if not pairs and order == "before":
                        check(nbr > 0, f"{tag}: no neighbour value seen with the default layout")
                    else:
                        check(nbr == 0, f"{tag}: a neighbour value with {'pairs' if pairs else 'reader after'}")
                    runs += 1
                    print(f"{tag}: reader {[hex(x) for x in got[:8]]}... {'alternates' if nbr else 'own output only'}")
        # the slot path on one DSP (connect slot=True), default layout: slots are 2-word pairs
        wr, fw = built(a, k_w, False)
        for k in range(ns):
            tag = f"{k_w}_slot_before_{k}"
            g = chain(a, tag, [{"path": rd, "dsp": 3}, {"path": wr, "dsp": 3, "values": {"0": 1}}],
                      [[1, k, 0, 0, True]])
            if not g or g == 77:
                continue
            slot = g["modules"][1]["sync_slots"][k]
            check(slot is not None and g["modules"][0]["inputs"]["0"] == slot, f"{tag}: slot {slot}")
            slots = [int(s, 16) for s in g["modules"][1]["sync_slots"] if s]
            hist = simulate(a, g, a.samples, {"3": [x + e for x in slots for e in (0, 1)]})
            rbase = int(g["modules"][0]["seg_mod"], 16)
            got = [h["3"][rbase + 5 + (n & 1)] for n, h in enumerate(hist)]
            check(got == [want_reader(k, ns, n, "before", True) for n in range(len(hist))], f"{tag}: reader {got}")
            runs += 1
        # cross-DSP: writer DSP 3 (pairs), reader DSP 4 via the writer's sync-block slot
        wr, fw = built(a, k_w, True)
        for k in range(ns):
            tag = f"{k_w}_p_cross_{k}"
            g = chain(a, tag, [{"path": wr, "dsp": 3, "values": {"0": 1}}, {"path": rd, "dsp": 4}],
                      [[0, 2 * k, 1, 0, False]])
            if not g or g == 77:
                continue
            ss = g["modules"][0]["sync_slots"]
            check([s is not None for s in ss] == [j == 2 * k for j in range(2 * ns)],
                  f"{tag}: only the wired output gets a slot {ss}")
            slot = int(ss[2 * k], 16)
            check(int(g["modules"][1]["inputs"]["0"], 16) == slot, f"{tag}: reader input")
            hist = simulate(a, g, a.samples, {"3": [slot, slot + 1]}, bus=("3", "4", [slot, slot + 1]))
            rbase = int(g["modules"][1]["seg_mod"], 16)
            got = [h["4"][rbase + 5 + (n & 1)] for n, h in enumerate(hist)]
            check(got == [want_reader(k, ns, n, "before", True) for n in range(len(hist))], f"{tag}: reader {got}")
            runs += 1
    check(runs > 0, "no graph ran")
    print(f"graph ({a.pin}): {runs} graphs x {a.samples} samples on lab::v17")
    return 0


CASES = {"build": t_build, "negative": t_negative, "graph": t_graph}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=sorted(CASES))
    ap.add_argument("--asm", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--exec", default="")
    ap.add_argument("--sndpulsar", default="")
    ap.add_argument("--pin", default="f13e583")
    ap.add_argument("--samples", type=int, default=12)
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    rc = CASES[a.case](a)
    if rc == 77:
        return 77
    print(f"{a.case}: {'FAIL' if FAILS else 'ok'} ({len(FAILS)} failures)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
