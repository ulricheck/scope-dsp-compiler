#!/usr/bin/env python3
"""module.writer.spill* CTest driver: the sharc-kc `.abi` line `spill <addr> <N>` (D-050).

experimental/llvm-sharc/IR-SUBSET-V13.md s.2 (the line), s.4 (--module: spill words are _priv
offsets after the slot layout and the scratch words). The writer checks the line and ignores it;
the spill words reach the module as G4-A4 scratch words from the object's _priv relocations.

CASE spill: package the four V13 kernels (expected/module_v13/<k>.s, abi/<k>.abi) and check the
private-word count and _priv layout against each --module header, the spill words against the
header's `spill <off> <n>` line and the spill store/reload comments, syncCycles against
expected/module_v13/cycles.tsv, the reader, determinism, and that the spill line does not change
the image.
CASE negative: malformed spill lines are refused (exit 1, IR-SUBSET-V13.md s.2 text, no output).

usage: test_spill.py CASE --asm LAB_ASM --root REPO --work DIR
Offline only. Exit 0 pass, 1 fail.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(MOD, "writer"))

import read_module  # noqa: E402

WRITER = os.path.join(MOD, "writer", "write_kernel_module.py")
V13 = "experimental/llvm-sharc"
KERNELS = ("shift16", "arp8", "chord4", "stress13")
FAILS: list[str] = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def write(a, obj: str, abi: str, tag: str):
    out, fj = os.path.join(a.work, f"{tag}.dsp"), os.path.join(a.work, f"{tag}.facts.json")
    for p in (out, fj):
        if os.path.exists(p):
            os.remove(p)
    r = run([sys.executable, "-I", "-B", WRITER, obj, abi, out, "--json", fj])
    return r, out, fj


def assemble(a, k: str) -> str:
    src = os.path.join(a.root, V13, "expected", "module_v13", f"{k}.s")
    r = run([a.asm, "--format", "obj", src])
    if r.returncode != 0:
        raise SystemExit(f"lab-asm {src}: {r.stderr.strip()}")
    obj = os.path.join(a.work, f"{k}.obj.json")
    with open(obj, "w", encoding="utf-8") as fh:
        fh.write(r.stdout)
    return obj


def read_bytes(p):
    with open(p, "rb") as fh:
        return fh.read()


def cycles_tsv(a) -> dict[str, int]:
    rows = {}
    with open(os.path.join(a.root, V13, "expected", "module_v13", "cycles.tsv"), encoding="utf-8") as fh:
        head = fh.readline().rstrip("\n").split("\t")
        for line in fh:
            if line.strip():
                f = dict(zip(head, line.rstrip("\n").split("\t")))
                rows[f["kernel"]] = int(f["sync_cycles"])
    return rows


def header(text: str) -> dict:
    """The --module header of a sharc-kc .s (independent of the writer)."""
    m = re.search(r"Module: pads (\d+), outputs (\d+), private words (\d+)", text)
    sp = re.findall(r"^ \*\s+spill (\d+) (\d+)\s*$", text, re.M)
    priv = [(int(o or 0), n) for o, n in
            re.findall(r"^ \*\s+_priv(?: \+ (\d+))?\s+arg \d+\s+(\w+)\s+", text, re.M)]
    sites = [(int(o), w) for o, w in
             re.findall(r"DM\(_priv \+ (\d+)\)[^/]*/\* T14 spill (?:store|reload) \(spill word (\d+)\)", text)]
    return {"pads": int(m.group(1)), "outs": int(m.group(2)), "words": int(m.group(3)),
            "spill": [(int(o), int(n)) for o, n in sp], "priv": priv,
            "sites": sorted(set((o, int(w)) for o, w in sites)),
            "counts": tuple(map(int, re.search(r"Spill code [^:]*: (\d+) spill stores, (\d+) reloads", text).groups())),
            "nsites": len(re.findall(r"/\* T14 spill (?:store|reload) \(spill word \d+\)", text))}


def t_spill(a):
    want_cycles = cycles_tsv(a)
    check(set(want_cycles) == set(KERNELS), f"cycles.tsv kernels {sorted(want_cycles)}")
    for k in KERNELS:
        obj = assemble(a, k)
        abi = os.path.join(a.root, V13, "abi", f"{k}.abi")
        with open(abi, encoding="utf-8") as fh:
            abi_text = fh.read()
        check(len(re.findall(r"^spill ", abi_text, re.M)) == 1, f"{k}: .abi has no single spill line")
        r, out, fj = write(a, obj, abi, k)
        check(r.returncode == 0, f"{k}: writer exit {r.returncode}: {r.stderr.strip()}")
        if r.returncode != 0:
            continue
        with open(fj, encoding="utf-8") as fh:
            facts = json.load(fh)
        lay = facts["layout"]
        with open(os.path.join(a.root, V13, "expected", "module_v13", f"{k}.s"), encoding="utf-8") as fh:
            h = header(fh.read())
        # private words and _priv layout = the --module header
        check((facts["numIn"], facts["numSyncOut"], lay["priv_size"]) == (h["pads"], h["outs"], h["words"]),
              f"{k}: pads/outputs/private words {(facts['numIn'], facts['numSyncOut'], lay['priv_size'])} != header "
              f"{(h['pads'], h['outs'], h['words'])}")
        check([(p["off"], p["slot"]) for p in lay["private"]] == h["priv"],
              f"{k}: _priv slot layout {[(p['off'], p['slot']) for p in lay['private']]} != header {h['priv']}")
        check(len(h["spill"]) == 1, f"{k}: header spill lines {h['spill']}")
        if len(h["spill"]) == 1:
            off, n = h["spill"][0]
            scratch = [x["off"] for x in lay["scratch"]]
            check(off == lay["slot_words"] and scratch == list(range(off, off + n)),
                  f"{k}: spill words _priv + {off}..{off + n - 1} != writer scratch {scratch} "
                  f"after {lay['slot_words']} slot words")
            check(lay["priv_size"] == lay["slot_words"] + n, f"{k}: private size != slot words + spill words")
            check([x["seg_mod_word"] for x in lay["scratch"]] == [lay["priv_base"] + o for o in scratch],
                  f"{k}: scratch seg_mod words")
            # every commented spill store/reload addresses _priv + off + w, and every word is used
            check(h["nsites"] == sum(h["counts"]), f"{k}: {h['nsites']} spill sites != header counts {h['counts']}")
            check(h["nsites"] > 0 and all(o == off + w for o, w in h["sites"]),
                  f"{k}: spill sites {h['sites'][:4]}.. not at _priv + {off} + w")
            check(sorted({w for _, w in h["sites"]}) == list(range(n)), f"{k}: spill words used {h['sites']}")
        # syncCycles = cycles.tsv (and the writer's rule)
        check(facts["syncCycles"] == want_cycles.get(k), f"{k}: syncCycles {facts['syncCycles']} != cycles.tsv "
              f"{want_cycles.get(k)}")
        check(facts["syncCycles"] == max(facts["syncCycles_model"], facts["seg_sync_words"]), f"{k}: syncCycles rule")
        # independent reader, with the .abi
        f, errs = read_module.read(out, abi)
        check(errs == [], f"{k}: reader errors {errs}")
        check(f.get("syncCycles") == facts["syncCycles"] and f.get("private", {}).get("words") == lay["priv_size"]
              and f["private"].get("scratch") == [x["off"] for x in lay["scratch"]],
              f"{k}: reader private {f.get('private')} / syncCycles {f.get('syncCycles')}")
        # deterministic, and the spill line does not change the image (it is ignored in a module)
        r2, out2, _ = write(a, obj, abi, f"{k}.again")
        check(r2.returncode == 0 and read_bytes(out2) == read_bytes(out), f"{k}: output not deterministic")
        bare = os.path.join(a.work, f"{k}.nospill.abi")
        with open(bare, "w", encoding="utf-8") as fh:
            fh.write(re.sub(r"^spill .*\n", "", abi_text, flags=re.M))
        r3, out3, _ = write(a, obj, bare, f"{k}.nospill")
        check(r3.returncode == 0 and read_bytes(out3) == read_bytes(out),
              f"{k}: image differs without the spill line ({r3.stderr.strip()})")
        print(f"{k}\t{facts['size']} bytes\tprivate words {lay['priv_size']} = {lay['slot_words']} slot + "
              f"{len(lay['scratch'])} spill\tsyncCycles {facts['syncCycles']}\t{facts['sha256']}")


# (spill line, accepted?, expected text) on arp8: slots 0xC100-0xC11D, 0xC200-0xC20D, 0xC300-0xC301
NEG = [
    ("spill 0xC380 32", True, ""),
    ("spill 50048 1", True, ""),                     # decimal 0xC380, N = 1
    ("spill 0xC380 256", True, ""),
    ("spill 0xC380 0x10", True, ""),
    ("spill 0xC380", False, "expected: spill <DM address> <N>"),
    ("spill", False, "expected: spill <DM address> <N>"),
    ("spill 0xC380 32 1", False, "expected: spill <DM address> <N>"),
    ("spill 0xC38G 32", False, "expected: spill <DM address> <N>"),
    ("spill -1 32", False, "expected: spill <DM address> <N>"),
    ("spill 0xC380 1.5", False, "expected: spill <DM address> <N>"),
    ("spill 0xC380 0b11", False, "expected: spill <DM address> <N>"),
    ("spill 0x100000000 1", False, "expected: spill <DM address> <N>"),
    ("spill 0xC380 0", False, "the spill area must be 1..256 words"),
    ("spill 0xC380 257", False, "the spill area must be 1..256 words"),
    ("spill 0xC380 32\nspill 0xC400 4", False, "duplicate spill line"),
    ("spill 0xC380 32\nspill 0xC380 32", False, "duplicate spill line"),
    ("spill 0xFFFFFFF0 17", False, "the spill area exceeds the 32-bit DM space"),
    ("spill 0xFFFFFFF0 16", True, ""),
    ("spill 0x1FFF0 32", False, "the spill area intersects the short-word space 0x10000-0x1FFFF"),
    ("spill 0xFFE0 33", False, "the spill area intersects the short-word space 0x10000-0x1FFFF"),
    ("spill 0xFFE0 32", True, ""),
    ("spill 0xC20D 4", False, "the spill area overlaps a slot word (n7)"),
    ("spill 0xC0FF 2", False, "the spill area overlaps a slot word (clk)"),
    ("spill 0xC11D 1", False, "the spill area overlaps a slot word (highest)"),  # second word of a sync_out
    ("spill 0xC301 1", False, "the spill area overlaps a slot word (range)"),
    ("spill 0xC11E 1", True, ""),
]


def t_negative(a):
    obj = assemble(a, "arp8")
    with open(os.path.join(a.root, V13, "abi", "arp8.abi"), encoding="utf-8") as fh:
        base = re.sub(r"^spill .*\n", "", fh.read(), flags=re.M)
    ref = None
    for i, (line, ok, text) in enumerate(NEG):
        abi = os.path.join(a.work, f"neg{i}.abi")
        with open(abi, "w", encoding="utf-8") as fh:
            fh.write(base + line + "\n")
        r, out, fj = write(a, obj, abi, f"neg{i}")
        if ok:
            check(r.returncode == 0, f"{line!r}: refused: {r.stderr.strip()}")
            if r.returncode == 0:
                ref = ref or read_bytes(out)
                check(read_bytes(out) == ref, f"{line!r}: image depends on the spill line")
        else:
            check(r.returncode == 1 and text in r.stderr and "arp8" not in r.stdout,
                  f"{line!r}: exit {r.returncode}, stderr {r.stderr.strip()!r}, want {text!r}")
            check(re.search(rf"neg{i}\.abi:\d+: ", r.stderr) is not None, f"{line!r}: no file:line in {r.stderr!r}")
            check(not os.path.exists(out) and not os.path.exists(fj), f"{line!r}: output written on refusal")
        print(f"{'ok  ' if ok else 'rej '} {line.replace(chr(10), ' / ')!r}: {r.stderr.strip() or 'accepted'}")
    # a circ slot's pointer word and buffer words are slot words too (synthetic .abi, no object needed)
    sys.path.insert(0, os.path.join(MOD, "writer"))
    import write_kernel_module as W  # noqa: E402
    circ = "kernel c\nslot 0 x sync_in f32 0xC100\nslot 1 d circ f32 0xC200 8 0xC300\n"
    for line, text in (("spill 0xC300 1", "overlaps a slot word (d)"), ("spill 0xC207 1", "overlaps a slot word (d)"),
                       ("spill 0xC208 1", None), ("spill 0xC2FF 1", None)):
        p = os.path.join(a.work, "circ.abi")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(circ + line + "\n")
        try:
            W.parse_abi(p)
            check(text is None, f"circ {line!r}: accepted")
        except W.KmodError as e:
            check(text is not None and text in str(e), f"circ {line!r}: {e}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=("spill", "negative"))
    ap.add_argument("--asm", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    {"spill": t_spill, "negative": t_negative}[a.case](a)
    print(f"{a.case}: {'FAIL ' + str(len(FAILS)) if FAILS else 'pass'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
