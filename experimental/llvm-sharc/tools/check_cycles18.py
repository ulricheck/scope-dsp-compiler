#!/usr/bin/env python3
"""llvm_sharc.v18.cycles: the cost of a proven run-time table index
(IR-SUBSET-V18.md §5) against a switch lookup.

For N in (4, 8, 16) two kernels with the same .abi (a param_array of N f32,
an i32 param x, an f32 gain, one sync_out) compute out = tab[x & (N-1)] *
gain:
- `table`: the index form (and, zext, GEP, load: the V18 premodify access);
- `switch`: `switch i32 (x & (N-1))` with one block per case that loads the
  constant element tab[k], and a phi (the lookup a kernel had to spell out
  before V18; the IR is generated here, since clang -O1 folds such a C
  switch into a select of pointers, which the subset refuses).
The tables/ kernels (ptable, seq3, chordstep) are measured too. Each text is
compiled with --contract 17 --module, assembled with lab-asm --contract 17
--format obj and bounded by the module lane's flow model
(module/cycles/flow_model.py, syncCycles, the worst path; Type 18 counted as
one cycle as in check_cycles16.py, HYP). The test fails unless every text is
bounded, the table form is not slower than the switch form for every N, and
the table equals expected/v18/cycles.tsv.

Usage: check_cycles18.py <sharc-kc> <lab-asm> <flow_model.py> <llvm-sharc dir> [--update]"""
import json
import os
import subprocess
import sys
import tempfile

HEAD = "kernel\tinstructions\tsync_cycles"


def abi_text(name, n):
    return (f"kernel {name}\ncode_base 0x9000\nret_sync 0x8192\nslot 0 tab param_array f32 0xC000 {n}\n"
            "slot 1 x param i32 0xC300\nslot 2 gain param f32 0xC301\nslot 3 out sync_out f32 0xC104\n"
            "local 0xC3E0 1\nmode1save 0xC3FF\n")


def ir_text(name, n, form):
    head = (f"define void @{name}(ptr %tab, ptr %xp, ptr %gp, ptr %o) {{\nentry:\n  %x = load i32, ptr %xp, align 4\n"
            f"  %i = and i32 %x, {n - 1}\n")
    tail = ("  %g = load float, ptr %gp, align 4\n  %r = fmul float %v, %g\n  store float %r, ptr %o, align 4\n"
            "  ret void\n}\n")
    if form == "table":
        return (head + "  %z = zext i32 %i to i64\n  %p = getelementptr inbounds float, ptr %tab, i64 %z\n"
                "  %v = load float, ptr %p, align 4\n" + tail)
    cases = "".join(f"    i32 {k}, label %c{k}\n" for k in range(n - 1))
    s = head + f"  switch i32 %i, label %c{n - 1} [\n{cases}  ]\n"
    for k in range(n):
        s += (f"c{k}:\n  %p{k} = getelementptr inbounds float, ptr %tab, i64 {k}\n"
              f"  %v{k} = load float, ptr %p{k}, align 4\n  br label %join\n")
    s += "join:\n  %v = phi float " + ", ".join(f"[ %v{k}, %c{k} ]" for k in range(n)) + "\n" + tail
    return s


def bound(kc, labasm, flow, ll, abi, td, name):
    out = os.path.join(td, name + ".s")
    p = subprocess.run([kc, ll, "--abi", abi, "--contract", "17", "--module", "--stats", "-o", out],
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"{name}: sharc-kc exit {p.returncode}: {p.stderr.strip()}")
    toks = p.stdout.split()
    st = {toks[i]: toks[i + 1] for i in range(2, len(toks) - 1, 2)}
    o = subprocess.run([labasm, "--contract", "17", "--format", "obj", out], capture_output=True, text=True)
    if o.returncode != 0:
        raise RuntimeError(f"{name}: lab-asm --contract 17 exit {o.returncode}: {o.stderr.strip()}")
    obj = json.loads(o.stdout)
    obj["words"] = ["000000000000" if w.startswith("14") else w for w in obj["words"]]  # Type 18 as one cycle (HYP)
    path = os.path.join(td, name + ".obj.json")
    open(path, "w").write(json.dumps(obj))
    f = subprocess.run([sys.executable, "-I", "-B", flow, path], capture_output=True, text=True)
    if f.returncode != 0:
        raise RuntimeError(f"{name}: flow model exit {f.returncode}: {f.stderr.strip()}")
    return int(st["instructions"]), json.loads(f.stdout)["sync_cycles"]


def main():
    if len(sys.argv) < 5:
        print(__doc__)
        return 1
    kc, labasm, flow, root = sys.argv[1:5]
    update = "--update" in sys.argv[5:]
    rows = [HEAD]
    errors = []
    with tempfile.TemporaryDirectory() as td:
        res = {}
        for n in (4, 8, 16):
            for form in ("table", "switch"):
                name = f"lut{n}_{form}"
                ll, abi = os.path.join(td, name + ".ll"), os.path.join(td, name + ".abi")
                open(ll, "w").write(ir_text(name, n, form))
                open(abi, "w").write(abi_text(name, n))
                try:
                    res[name] = bound(kc, labasm, flow, ll, abi, td, name)
                except RuntimeError as e:
                    errors.append(str(e))
            t, s = res.get(f"lut{n}_table"), res.get(f"lut{n}_switch")
            if t and s:
                if t[1] is None or s[1] is None:
                    errors.append(f"N = {n}: unbounded ({t[1]} / {s[1]})")
                elif t[1] > s[1]:
                    errors.append(f"N = {n}: the table form ({t[1]} cycles) is slower than the switch ({s[1]})")
                print(f"N = {n:2d}: table {t[0]:3d} instructions, syncCycles {t[1]};  switch {s[0]:3d} instructions, "
                      f"syncCycles {s[1]}")
        for k in ("ptable", "seq3", "chordstep"):
            try:
                res[k] = bound(kc, labasm, flow, os.path.join(root, "tables", k + ".ll"),
                               os.path.join(root, "tables", k + ".abi"), td, k)
                print(f"{k:10s} {res[k][0]:3d} instructions, syncCycles {res[k][1]}")
            except RuntimeError as e:
                errors.append(str(e))
        for name in sorted(res):
            rows.append("\t".join([name, str(res[name][0]), str(res[name][1])]))
    path = os.path.join(root, "expected", "v18", "cycles.tsv")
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
    print("llvm_sharc.v18.cycles: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
