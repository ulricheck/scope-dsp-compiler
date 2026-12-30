#!/usr/bin/env python3
"""llvm_sharc.v13.nospill: register spilling (IR-SUBSET-V13.md) is used only
when the values do not fit. For every committed kernel of the earlier subsets
(abi/<k>.abi with kernels/<k>.ll, the IR-SUBSET-V13.md proof kernels
excluded) and every variant of check_asm.VARIANTS:

- `sharc-kc --stats` reports `spills 0 reloads 0 remats 0 spill_words 0`;
- the .abi with a `spill <addr> 64` line appended (an area that overlaps no
  slot word) gives byte-identical assembly, v0.10-format listing (or the same
  refusal) and --module output (or the same refusal) as the committed .abi;
- the committed expected/<k>.s is not touched (it is compared by the asm tests).

Usage: check_nospill.py <sharc-kc> <llvm-sharc dir>"""
import os
import subprocess
import sys
import tempfile
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("check_asm", os.path.join(HERE, "check_asm.py"))
check_asm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_asm)

V13 = ("shift16", "arp8", "chord4", "stress13")


def slot_words(path):
    words = set()
    for line in open(path):
        f = line.split("#")[0].split()
        if not f or f[0] != "slot":
            continue
        kind, addr = f[3], int(f[5], 0)
        n = 2 if kind in ("sync_in", "sync_out") else 1
        if kind in ("state_array", "param_array", "circ"):
            n = int(f[6], 0)
        words.update(range(addr, addr + n))
        if kind == "circ":
            words.add(int(f[7], 0))
    return words


def free_area(words, n=64):
    for base in range(0xC3C0, 0xC000 - 1, -0x40):
        if not any(a in words for a in range(base, base + n)):
            return base
    raise SystemExit("no free spill area")


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def outputs(kc, ll, abi, extra, td, tag):
    """(exit, text or diagnostic) for the assembly, the listing and the module."""
    res = []
    for what, flags in (("asm", []), ("listing10", ["--listing10", os.path.join(td, tag + ".tsv")]), ("module", ["--module"])):
        s = os.path.join(td, f"{tag}.{what}.s")
        for f in (s, os.path.join(td, tag + ".tsv")):
            if os.path.exists(f):
                os.remove(f)
        rc, _, err = run([kc, ll, "--abi", abi, "-o", s] + flags + extra)
        texts = []
        for f in (s, os.path.join(td, tag + ".tsv")) if what == "listing10" else (s,):
            texts.append(open(f).read() if os.path.exists(f) else None)
        res.append((what, rc, texts, err.replace(td, "<tmp>").replace(tag, "<k>")))
    return res


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    kc, root = sys.argv[1:3]
    names = sorted(f[:-4] for f in os.listdir(os.path.join(root, "abi")) if f.endswith(".abi"))
    cases = [(k, k, []) for k in names if k not in V13] + [(v, s, e) for v, (s, e) in check_asm.VARIANTS.items()]
    errors = []
    with tempfile.TemporaryDirectory() as td:
        for name, src, extra in cases:
            ll = os.path.join(root, "kernels", src + ".ll")
            abi = os.path.join(root, "abi", src + ".abi")
            rc, out, err = run([kc, ll, "--abi", abi, "-o", os.path.join(td, "stats.s"), "--stats"] + extra)
            if rc != 0 or " spills 0 reloads 0 remats 0 spill_words 0" not in out:
                errors.append(f"{name}: --stats does not report zero spill code (exit {rc}): {out.strip()} {err.strip()}")
                continue
            base = free_area(slot_words(abi))
            abi2 = os.path.join(td, src + ".spill.abi")
            with open(abi2, "w") as fh:
                fh.write(open(abi).read() + f"spill 0x{base:X} 64\n")
            a = outputs(kc, ll, abi, extra, td, "a")
            b = outputs(kc, ll, abi2, extra, td, "b")
            for (what, rc1, t1, e1), (_, rc2, t2, e2) in zip(a, b):
                if rc1 != rc2 or t1 != t2 or e1.replace(abi, "<abi>") != e2.replace(abi2, "<abi>"):
                    errors.append(f"{name}: {what} differs with a spill area (exit {rc1} vs {rc2})")
            print(f"OK {name}: no spill code; .s, listing and --module identical with `spill 0x{base:X} 64` "
                  f"(module exit {a[2][1]}, listing exit {a[1][1]})")
    if errors:
        print("FAIL:\n  " + "\n  ".join(errors))
        return 1
    print(f"llvm_sharc.v13.nospill: OK ({len(cases)} kernels and variants)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
