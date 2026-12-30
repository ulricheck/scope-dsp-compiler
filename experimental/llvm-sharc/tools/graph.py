#!/usr/bin/env python3
"""Graph-compilation experiment (research/llvm/GRAPH-COMPILATION.md).

Links library kernels with a graph function (llvm-link-18), internalises and
inlines (opt-18: internalize, inline, sroa, instcombine, early-cse, dce,
globaldce; no fast-math flags exist in the inputs, so no reassociation or
contraction can be introduced), then compiles the single resulting kernel
with sharc-kc. With --check it asserts the findings:
  * att_mix: internal wires vanish (no slots for t1/t2), fewer instructions
    than the three separate modules, runtime level stays a DM load;
  * att_mix_const: the constant level is folded into an immediate;
  * fb_comb: the one-sample feedback delay survives (impulse response
    1, g, g^2, ... with y[0] = x[0]).
The assembly comparison ignores only the LLVM version token of the header
(check_asm.version_neutral).
Usage: graph.py [--check] [--update] <sharc-kc> <llvm-sharc dir> <llvm-link> <opt> <work dir>"""
import importlib.util
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("check_asm", os.path.join(HERE, "check_asm.py"))
check_asm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_asm)

PASSES = "internalize,cgscc(inline),function(sroa,instcombine,early-cse,dce),globaldce"
GRAPHS = {
    "att_mix": ["kernels/attenuverter.ll", "kernels/mixer2.ll"],
    "att_mix_const": ["kernels/attenuverter.ll", "kernels/mixer2.ll"],
    "fb_comb": ["kernels/attenuverter.ll", "kernels/mixer2.ll", "graph/lib.ll"],
}


def sh(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"FAIL: {' '.join(cmd)}\n{p.stderr}")
    return p.stdout


def stats(kc, ll, abi):
    out = sh([kc, ll, "--abi", abi, "--stats"])
    return {k: int(v) for k, v in re.findall(r"(\w+) (\d+)", out)}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check, update = "--check" in sys.argv, "--update" in sys.argv
    kc, root, link, opt, work = args
    os.makedirs(work, exist_ok=True)
    fails = 0

    def expect(cond, msg):
        nonlocal fails
        print(("ok   " if cond else "FAIL ") + msg)
        fails += not cond

    results = {}
    for g, libs in GRAPHS.items():
        linked, optd = os.path.join(work, g + ".linked.ll"), os.path.join(work, g + ".opt.ll")
        sh([link, *[os.path.join(root, x) for x in libs], os.path.join(root, "graph", g + ".ll"), "-S", "-o", linked])
        sh([opt, "-S", f"-passes={PASSES}", f"-internalize-public-api-list={g}", linked, "-o", optd])
        abi = os.path.join(root, "graph", g + ".abi")
        asm_path = os.path.join(work, g + ".s")
        sh([kc, optd, "--abi", abi, "-o", asm_path])
        asm = open(asm_path).read()
        st = stats(kc, optd, abi)
        results[g] = (asm, st)
        print(f"{g}: {st}")
        exp = os.path.join(root, "expected", "graph_" + g + ".s")
        if update:
            open(exp, "w").write(asm)
        elif check:
            expect(os.path.exists(exp) and check_asm.golden_equal(open(exp).read(), asm), f"{g}: assembly equals expected/graph_{g}.s")
    if not check:
        return 0
    sep = {k: stats(kc, os.path.join(root, "kernels", k + ".ll"), os.path.join(root, "abi", k + ".abi"))
           for k in ("attenuverter", "mixer2")}
    separate = 2 * sep["attenuverter"]["instructions"] + sep["mixer2"]["instructions"]
    asm, st = results["att_mix"]
    expect(st["instructions"] < separate,
           f"att_mix: {st['instructions']} instructions fused vs {separate} for three separate modules")
    expect("DM(0xC300)" in asm, "att_mix: runtime parameter `level` is still loaded from its slot (not folded)")
    expect(st["regs"] <= 6, f"att_mix: {st['regs']} registers (wires live in registers, reused)")
    asm_c, st_c = results["att_mix_const"]
    expect("0x3F000000" in asm_c and "DM(0xC3" not in asm_c, "att_mix_const: constant level folded to an immediate 0.5")
    asm_f, st_f = results["fb_comb"]
    expect(st_f["instructions"] == 8 and st_f["nops"] == 0, "fb_comb: 8 straight-line instructions, delay slots filled")
    expect(asm_f.index("= DM(0xC200)") < asm_f.index("DM(0xC200) ="), "fb_comb: state read precedes state write")
    expect(" + F" in asm_f and "0x3F800000" not in asm_f, "fb_comb: unity mixer level folded away (x*1.0 == x)")
    # Impulse response through the IR interpreter on the optimised kernel.
    optd = os.path.join(work, "fb_comb.opt.ll")
    out = sh([kc, optd, "--abi", os.path.join(root, "graph", "fb_comb.abi"), "--interpret", "--set", "x=1,0",
              "--set", "g=0.5", "--set", "z=0", "--samples", "12"])
    ys = [re.search(r"out=([0-9a-f]{8})", l).group(1) for l in out.splitlines()]
    import struct
    want = [struct.pack(">f", 0.5 ** n).hex() for n in range(12)]
    expect(ys[:12] == want, f"fb_comb: impulse response 1, 0.5, 0.25, ... preserved (one-sample delay): {ys[:4]}...")
    # NOTE: the first sample of x=1 with z=0 gives 0*0.5 = +0 and 1 + 0 = 1 (in domain).
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
