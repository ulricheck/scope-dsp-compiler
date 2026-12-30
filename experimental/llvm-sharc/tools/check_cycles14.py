#!/usr/bin/env python3
"""llvm_sharc.v14.cycles: the cost of the IR-SUBSET-V14.md bit-test lowering.

For every committed kernel (abi/<k>.abi with kernels/<k>.ll) the --module text
is compiled twice, with the default lowering (contract 15) and with
`--contract 16` (BTST + IF SZ / IF NOT SZ). Each text is assembled with
`lab-asm --contract 16 --format obj` and bounded by the module lane's flow
model (module/cycles/flow_model.py, syncCycles). The test fails unless, for
every kernel:
- the instruction count and syncCycles with --contract 16 are no larger
  than without (the BTST form is used only where it is no slower);
- a kernel with no bit test compiles byte-identically both ways;
and the table equals expected/v14/cycles.tsv (columns: kernel, BTST count,
instructions before / after, syncCycles before / after). A kernel whose
flow-model bound needs a trip-count bound (a register DO count) is listed
with `-` cycles and compared by instruction count only.

Usage: check_cycles14.py <sharc-kc> <lab-asm> <flow_model.py> <llvm-sharc dir> [--update]"""
import json
import os
import re
import subprocess
import sys
import tempfile

HEAD = "kernel\tbtst\tinstructions_v15\tinstructions_v16\tsync_cycles_v15\tsync_cycles_v16"


def build(kc, labasm, flow, root, k, td, contract16):
    tag = "16" if contract16 else "15"
    out = os.path.join(td, f"{k}.{tag}.s")
    cmd = [kc, os.path.join(root, "kernels", k + ".ll"), "--abi", os.path.join(root, "abi", k + ".abi"), "--module", "-o", out,
           "--stats"]
    if contract16:
        cmd[1:1] = ["--contract", "16"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode == 4:  # no relocatable form (MODULE-PACKAGING.md §2): the absolute text
        cmd = [c for c in cmd if c != "--module"]
        p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"{k}: sharc-kc ({tag}) exit {p.returncode}: {p.stderr.strip()}")
    toks = p.stdout.split()
    st = {toks[i]: toks[i + 1] for i in range(2, len(toks) - 1, 2)}
    text = open(out).read()
    o = subprocess.run([labasm, "--contract", "16", "--format", "obj", out], capture_output=True, text=True)
    if o.returncode != 0:
        raise RuntimeError(f"{k}: lab-asm ({tag}) exit {o.returncode}: {o.stderr.strip()}")
    obj = os.path.join(td, f"{k}.{tag}.obj.json")
    open(obj, "w").write(o.stdout)
    f = subprocess.run([sys.executable, "-I", "-B", flow, obj], capture_output=True, text=True)
    sc = json.loads(f.stdout)["sync_cycles"] if f.returncode == 0 else None
    code = "\n".join(l.split("/*")[0] for l in text.splitlines() if l.startswith("        "))
    return int(st["instructions"]), sc, text, len(re.findall(r"\bBTST\b", code))


def main():
    if len(sys.argv) < 5:
        print(__doc__)
        return 1
    kc, labasm, flow, root = sys.argv[1:5]
    update = "--update" in sys.argv[5:]
    kernels = sorted(f[:-4] for f in os.listdir(os.path.join(root, "abi"))
                     if f.endswith(".abi") and os.path.exists(os.path.join(root, "kernels", f[:-4] + ".ll")))
    rows = [HEAD]
    errors = []
    changed = 0
    with tempfile.TemporaryDirectory() as td:
        for k in kernels:
            try:
                n15, c15, t15, b15 = build(kc, labasm, flow, root, k, td, False)
                n16, c16, t16, b16 = build(kc, labasm, flow, root, k, td, True)
            except RuntimeError as e:
                errors.append(str(e))
                continue
            if b15:
                errors.append(f"{k}: BTST without --contract 16")
            if (c15 is None) != (c16 is None):
                errors.append(f"{k}: the flow model bounds only one of the two texts")
            if n16 > n15 or (c15 is not None and c16 is not None and c16 > c15):
                errors.append(f"{k}: the BTST lowering is slower ({n15} -> {n16} instructions, syncCycles {c15} -> {c16})")
            if b16 == 0 and t16 != t15:
                errors.append(f"{k}: no bit test, but the --contract 16 text differs")
            if b16:
                changed += 1
            rows.append("\t".join([k, str(b16), str(n15), str(n16), "-" if c15 is None else str(c15), "-" if c16 is None else str(c16)]))
            print(f"{k:14s} btst {b16:2d}  instructions {n15:4d} -> {n16:4d}  syncCycles {c15} -> {c16}")
    if changed < 5:
        errors.append(f"only {changed} kernels use BTST with --contract 16")
    path = os.path.join(root, "expected", "v14", "cycles.tsv")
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
    print("llvm_sharc.v14.cycles: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
