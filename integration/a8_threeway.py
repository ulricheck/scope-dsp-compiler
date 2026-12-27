"""integration.a8.threeway (coordinator).

Checks for each of the 14 A8 kernels from v0.4 to v0.8:
(1) lab-asm assembles experimental/llvm-sharc/expected/<k>.s to exactly the
    asm21k words in expected/asm21k_words*.tsv;
(2) those words, run on lab::v8::run with I7 = 0 and 1, reproduce every
    oracle/a8/<k>.tsv row.
"""
import subprocess, sys, tempfile, pathlib
root, labasm, runner = map(pathlib.Path, sys.argv[1:4])
K = "clip_knee clip_knee_abs comp_knee biquad ms_width pow_n smooth8 decay_nest shaper2 q31_pan iclamp phase64 rect_limit quant".split()
exp = root / "experimental/llvm-sharc/expected"
g21k = {}
for t in ("asm21k_words.tsv", "asm21k_words_v8.tsv"):
    for line in (exp / t).read_text().splitlines()[1:]:
        f = line.split("\t")
        g21k.setdefault(f[0], []).append(f[2])
bad = 0
with tempfile.TemporaryDirectory() as td:
    for k in K:
        p = subprocess.run([str(labasm), "--extern", "ret_sync=0x8192", "--format", "words", str(exp / f"{k}.s")],
                           capture_output=True, text=True)
        words = p.stdout.split()
        if p.returncode or words != g21k.get(k):
            print(f"FAIL {k}: lab-asm words differ from asm21k ({p.returncode}) {p.stderr[:200]}"); bad += 1; continue
        wf = pathlib.Path(td) / f"{k}.words"; wf.write_text("\n".join(words) + "\n")
        r = subprocess.run([str(runner), str(wf), str(root / "oracle/a8" / f"{k}.tsv"), "8192"], capture_output=True, text=True)
        print(f"{k}: {len(words)} words = asm21k; {r.stdout.strip().splitlines()[-1]}")
        if r.returncode: print(r.stdout); bad += 1
print("PASS" if not bad else f"FAIL ({bad} kernels)")
sys.exit(1 if bad else 0)
