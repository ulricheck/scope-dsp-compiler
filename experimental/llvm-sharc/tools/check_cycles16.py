#!/usr/bin/env python3
"""llvm_sharc.v16.cycles: the cost of the IR-SUBSET-V16.md MODE1 sequence.

Every kernel (abi/<k>.abi with kernels/<k>.ll, the .abi extended by a
`mode1save` line at the highest free word of 0xC000-0xC3FF, as in
tools/check_v16.py) is compiled with `--contract 16` and `--contract 17`
(with --module when it has a relocatable form), assembled with `lab-asm
--contract 17 --format obj` and bounded by the module lane's flow model
(module/cycles/flow_model.py, syncCycles, the worst path). The flow model
does not cover Type 18 (BIT SET MODE1) yet: each Type 18 word (top byte 0x14)
is replaced by the NOP word before bounding, i.e. BIT SET MODE1 is counted as
one cycle like every other single-word non-branch instruction (HYP, the
module lane is asked to model Type 18). The test fails unless
- a kernel without the MODE1 sequence gives the same text at both contracts;
- every kernel with it is bounded at both contracts (or at neither: a
  data-dependent trip count) and costs 2 to 6 cycles more (save, BIT SET and
  restore, plus settling NOPs or lost delay-slot fills, minus a stall of the
  contract 16 text that the new order removes);
- the table (kernels with the sequence) equals expected/v16/cycles.tsv.

Usage: check_cycles16.py <sharc-kc> <lab-asm> <flow_model.py> <llvm-sharc dir> [--update]"""
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_v16 import free_word  # noqa: E402

HEAD = "kernel\tinstructions_c16\tinstructions_c17\tsync_cycles_c16\tsync_cycles_c17\tdelta"


def build(kc, labasm, flow, root, k, abi, td, contract):
    out = os.path.join(td, f"{k}.{contract}.s")
    cmd = [kc, os.path.join(root, "kernels", k + ".ll"), "--abi", abi, "--contract", str(contract), "--module", "-o", out,
           "--stats"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode == 4:  # no relocatable form (MODULE-PACKAGING.md §2): the absolute text
        cmd = [c for c in cmd if c != "--module"]
        p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"{k}: sharc-kc --contract {contract} exit {p.returncode}: {p.stderr.strip()}")
    toks = p.stdout.split()
    st = {toks[i]: toks[i + 1] for i in range(2, len(toks) - 1, 2)}
    o = subprocess.run([labasm, "--contract", "17", "--format", "obj", out], capture_output=True, text=True)
    if o.returncode != 0:
        raise RuntimeError(f"{k}: lab-asm --contract 17 exit {o.returncode}: {o.stderr.strip()}")
    obj = json.loads(o.stdout)
    obj["words"] = ["000000000000" if w.startswith("14") else w for w in obj["words"]]  # Type 18 as one cycle (HYP)
    path = os.path.join(td, f"{k}.{contract}.obj.json")
    open(path, "w").write(json.dumps(obj))
    f = subprocess.run([sys.executable, "-I", "-B", flow, path], capture_output=True, text=True)
    sc = json.loads(f.stdout)["sync_cycles"] if f.returncode == 0 else None
    return int(st["instructions"]), sc, open(out).read()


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
    nseq = 0
    with tempfile.TemporaryDirectory() as td:
        for k in kernels:
            text = open(os.path.join(root, "abi", k + ".abi")).read()
            abi = os.path.join(td, k + ".abi")
            open(abi, "w").write(text + f"mode1save 0x{free_word(text):X}\n")
            try:
                a = build(kc, labasm, flow, root, k, abi, td, 16)
                b = build(kc, labasm, flow, root, k, abi, td, 17)
            except RuntimeError as e:
                errors.append(str(e))
                continue
            if "BIT SET MODE1" not in b[2]:
                if a[2] != b[2]:
                    errors.append(f"{k}: no MODE1 sequence, but the contract 17 text differs")
                continue
            nseq += 1
            if a[1] is None and b[1] is None:  # a data-dependent loop count (pow_n): no bound either way
                rows.append("\t".join([k, str(a[0]), str(b[0]), "-", "-", "-"]))
                print(f"{k:12s} instructions {a[0]:4d} -> {b[0]:4d}   syncCycles unbounded at both contracts")
                continue
            if a[1] is None or b[1] is None:
                errors.append(f"{k}: the flow model bounds only one text: {a[1]} / {b[1]}")
                continue
            d = b[1] - a[1]
            if not 2 <= d <= 6:
                errors.append(f"{k}: the MODE1 sequence costs {d} cycles (expected 2..6)")
            rows.append("\t".join([k, str(a[0]), str(b[0]), str(a[1]), str(b[1]), str(d)]))
            print(f"{k:12s} instructions {a[0]:4d} -> {b[0]:4d}   syncCycles {a[1]:4d} -> {b[1]:4d}   +{d}")
    if nseq < 20:
        errors.append(f"only {nseq} kernels with the MODE1 sequence")
    path = os.path.join(root, "expected", "v16", "cycles.tsv")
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
    print("llvm_sharc.v16.cycles: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
