#!/usr/bin/env python3
"""llvm_sharc.v13.cycles: the cost of the spill code of the IR-SUBSET-V13.md
kernels. For each kernel, `sharc-kc --stats` (instructions, registers, spill
stores, reloads, rematerialised constants, spill words) and the syncCycles
bound of the module lanes' flow model (module/cycles/flow_model.py on the
lab.obj.v1 object of `lab-asm --format obj expected/module_v13/<k>.s`) must
equal expected/module_v13/cycles.tsv. Spill stores and reloads are ordinary
Type 14 instructions and rematerialised constants Type 17 instructions, so
every one on a path is in the bound (1 cycle each, no DAG stall: Type 14 uses
no DAG register). The test also checks that the module text holds exactly
the spill lines --stats counts and that the flow model sees every instruction.
The emulator steps of each run are checked against this bound by
llvm_sharc.v13.module (steps <= sync_cycles).

Usage: check_cycles13.py <sharc-kc> <lab-asm> <flow_model.py> <llvm-sharc dir> [--update]"""
import json
import os
import re
import subprocess
import sys
import tempfile

KERNELS = ("shift16", "arp8", "chord4", "stress13")
HEAD = "kernel\tinstructions\tregs\tspills\treloads\tremats\tspill_words\tsync_cycles"


def main():
    if len(sys.argv) < 5:
        print(__doc__)
        return 1
    kc, labasm, flow, root = sys.argv[1:5]
    update = "--update" in sys.argv[5:]
    rows = [HEAD]
    errors = []
    with tempfile.TemporaryDirectory() as td:
        for k in KERNELS:
            p = subprocess.run([kc, os.path.join(root, "kernels", k + ".ll"), "--abi", os.path.join(root, "abi", k + ".abi"),
                                "--module", "-o", os.path.join(td, k + ".s"), "--stats"], capture_output=True, text=True)
            if p.returncode != 0:
                errors.append(f"{k}: sharc-kc exit {p.returncode}: {p.stderr.strip()}")
                continue
            toks = p.stdout.split()
            st = {toks[i]: toks[i + 1] for i in range(2, len(toks) - 1, 2)}
            mod = os.path.join(root, "expected", "module_v13", k + ".s")
            o = subprocess.run([labasm, "--format", "obj", mod], capture_output=True, text=True)
            if o.returncode != 0:
                errors.append(f"{k}: lab-asm exit {o.returncode}: {o.stderr.strip()}")
                continue
            obj = os.path.join(td, k + ".obj.json")
            open(obj, "w").write(o.stdout)
            f = subprocess.run([sys.executable, "-I", "-B", flow, obj], capture_output=True, text=True)
            if f.returncode != 0:
                errors.append(f"{k}: flow_model exit {f.returncode}: {f.stderr.strip()}")
                continue
            res = json.loads(f.stdout)
            sc = res["sync_cycles"]
            words = [l for l in open(mod).read().splitlines()]
            spill_lines = sum(1 for l in words if re.search(r"/\* T1[47] (spill (store|reload)|rematerialised constant)", l))
            if spill_lines != int(st["spills"]) + int(st["reloads"]) + int(st["remats"]):
                errors.append(f"{k}: {spill_lines} spill lines in the module text, --stats says otherwise")
            if not sc >= 1 or res["instructions"] != int(st["instructions"]):
                errors.append(f"{k}: flow model instructions {res['instructions']} vs --stats {st['instructions']}")
            rows.append("\t".join([k, st["instructions"], st["regs"], st["spills"], st["reloads"], st["remats"],
                                   st["spill_words"], str(sc)]))
            print(f"{k}: {st['instructions']} instructions, regs {st['regs']}, spills {st['spills']}, reloads {st['reloads']}, "
                  f"remats {st['remats']}, spill words {st['spill_words']}, syncCycles {sc}")
    path = os.path.join(root, "expected", "module_v13", "cycles.tsv")
    text = "\n".join(rows) + "\n"
    if errors:
        print("FAIL:\n  " + "\n  ".join(errors))
        return 1
    if update:
        open(path, "w").write(text)
        print(f"updated {path}")
        return 0
    if not os.path.exists(path) or open(path).read() != text:
        print(f"FAIL: {path} differs\n--- expected\n{open(path).read() if os.path.exists(path) else ''}--- got\n{text}")
        return 1
    print("llvm_sharc.v13.cycles: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
