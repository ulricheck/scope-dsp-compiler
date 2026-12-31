#!/usr/bin/env python3
"""llvm_sharc.v15.cycles: the cost of the IR-SUBSET-V15.md switch lowerings.

Every kernel (abi/<k>.abi with kernels/<k>.ll) is compiled with
`--switch auto`, `--switch chain` and `--switch tree` (with --module when it
has a relocatable form), assembled with `lab-asm --format obj` and bounded
by the module lane's flow model (module/cycles/flow_model.py, syncCycles,
the worst path). The test fails unless
- a kernel without a `switch` (and without a lookup table or constant array
  rewritten into one) gives the same text in all three modes, so the V15
  lowering leaves every earlier kernel byte-identical;
- the V15 kernels (the .abi names IR-SUBSET-V15.md) are bounded in every
  mode, and the automatic choice is never slower in syncCycles than the
  slower of chain and tree, and equals the faster one on these kernels;
- the table (V15 kernels only) equals expected/v15/cycles.tsv.

Usage: check_cycles15.py <sharc-kc> <lab-asm> <flow_model.py> <llvm-sharc dir> [--update]"""
import json
import os
import subprocess
import sys
import tempfile

HEAD = "kernel\tswitch\tinstructions\tsync_cycles"
MODES = ("auto", "chain", "tree")


def build(kc, labasm, flow, root, k, td, mode):
    out = os.path.join(td, f"{k}.{mode}.s")
    cmd = [kc, os.path.join(root, "kernels", k + ".ll"), "--abi", os.path.join(root, "abi", k + ".abi"), "--switch", mode,
           "--module", "-o", out, "--stats"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode == 4:  # no relocatable form (MODULE-PACKAGING.md §2): the absolute text
        cmd = [c for c in cmd if c != "--module"]
        p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"{k}: sharc-kc --switch {mode} exit {p.returncode}: {p.stderr.strip()}")
    toks = p.stdout.split()
    st = {toks[i]: toks[i + 1] for i in range(2, len(toks) - 1, 2)}
    o = subprocess.run([labasm, "--format", "obj", out], capture_output=True, text=True)
    if o.returncode != 0:
        raise RuntimeError(f"{k}: lab-asm (--switch {mode}) exit {o.returncode}: {o.stderr.strip()}")
    obj = os.path.join(td, f"{k}.{mode}.obj.json")
    open(obj, "w").write(o.stdout)
    f = subprocess.run([sys.executable, "-I", "-B", flow, obj], capture_output=True, text=True)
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
    nv15 = 0
    with tempfile.TemporaryDirectory() as td:
        for k in kernels:
            v15 = "IR-SUBSET-V15.md" in open(os.path.join(root, "abi", k + ".abi")).read()
            try:
                res = {m: build(kc, labasm, flow, root, k, td, m) for m in MODES}
            except RuntimeError as e:
                errors.append(str(e))
                continue
            same = res["auto"][2] == res["chain"][2] == res["tree"][2]
            if not v15:
                if not same:
                    errors.append(f"{k}: not a V15 kernel, but the --switch mode changes its text")
                continue
            nv15 += 1
            cyc = {m: res[m][1] for m in MODES}
            if any(c is None for c in cyc.values()):
                errors.append(f"{k}: the flow model does not bound every mode: {cyc}")
            else:
                if cyc["auto"] > max(cyc["chain"], cyc["tree"]):
                    errors.append(f"{k}: auto ({cyc['auto']}) is slower than both chain and tree")
                if cyc["auto"] != min(cyc["chain"], cyc["tree"]):
                    errors.append(f"{k}: auto ({cyc['auto']}) is not the faster of chain {cyc['chain']} and tree {cyc['tree']}")
            for m in MODES:
                rows.append("\t".join([k, m, str(res[m][0]), "-" if res[m][1] is None else str(res[m][1])]))
            print(f"{k:10s} " + "  ".join(f"{m} {res[m][0]:4d} instr / {res[m][1]} cycles" for m in MODES))
    if nv15 < 5:
        errors.append(f"only {nv15} V15 kernels")
    path = os.path.join(root, "expected", "v15", "cycles.tsv")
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
    print("llvm_sharc.v15.cycles: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
