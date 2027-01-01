"""CTest integration.studio_kit.t3r8.guards (D-053): the round 8 model, rows, judging rules and builder guards.

Usage: t3r8_guards.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE FORK_TOOLS V17PROBE WORK

Part 1, t3r8_model against card data and the host:
- M32 (RND32 = 0) reproduces every in-domain gain_f32 and attenuverter word of the T2 card run (OBS, 2026-12-28), and
  M24 (RND32 = 1) misses some: the control is calibrated on the card itself;
- M24 equals the host's IEEE single product (struct round trip of an exact double product) on seeded pairs;
- M24 and M32 agree on exact ops (x0.5, negation, compares) and differ where the rounding direction differs.
Part 2, rows.tsv is exactly what t3r8_rows.py prints (seed 21808).
Part 3, the kit's pure judging functions of the rnd32 step: chain_row_verdict and chain_trace_judge.
Part 4, build_kit.py --t3 ... t3r8 with mutated copies (test hooks LAB_KIT_TEST_ROWS / _MODEL_DIR / _MODULES; with
them the builder never writes a kit). The unmutated copy must pass the row checks (status 3); each mutation must stop
with its own message.
"""
import os
import random
import struct
import subprocess
import sys

root, labasm, encode, v10, fork, v17, work = sys.argv[1:8]
if not fork or not os.path.exists(os.path.join(fork, "pulsar_modules.py")):
    print("SKIP: LAB_SNDPULSAR_FORK_DIR (read-only clone of the owner's fork, tools/) not set")
    sys.exit(77)
here = os.path.join(root, "integration/studio_kit")
fails = 0
sys.path.insert(0, here)
sys.dont_write_bytecode = True
import t3r8_model as M  # noqa: E402
import studio_kit as K  # noqa: E402


def check(name, ok, detail=""):
    global fails
    fails += not ok
    print("%s %-34s %s" % ("PASS" if ok else "FAIL", name, detail))


# ---------------------------------------------------------------- part 1: the model
hit = {"M24": 0, "M32": 0}
n = 0
for line in open(os.path.join(here, "observed/t2-20261228-182048.tsv")):
    if line.startswith("#"):
        continue
    m, tag, src, ins, want, got, ok = line.rstrip("\n").split("\t")
    if m not in ("lab_gain_f32.dsp", "lab_attenuverter.dsp"):
        continue
    a, b = (int(x, 16) for x in ins.split(","))
    card = int(got.split("/")[0], 16)
    try:
        w24 = M.expect("gain_f32", {"in": a, "gain": b}, True)["out"]
        w32 = M.expect("gain_f32", {"in": a, "gain": b}, False)["out"]
    except M.Domain:
        continue
    n += 1
    hit["M24"] += w24 == card
    hit["M32"] += w32 == card
check("model.m32_card_t2", n >= 10 and hit["M32"] == n, "%d in-domain card rows: M32 %d, M24 %d" % (n, hit["M32"], hit["M24"]))
check("model.m24_not_card", hit["M24"] < n, "M24 misses %d" % (n - hit["M24"]))
rng = random.Random(53)
bad = 0
for _ in range(3000):
    a, b = (struct.unpack(">I", struct.pack(">f", rng.uniform(0.01, 100) * rng.choice((-1, 1))))[0] for _ in range(2))
    fa, fb = (struct.unpack(">f", struct.pack(">I", w))[0] for w in (a, b))
    host = struct.unpack(">I", struct.pack(">f", fa * fb))[0]  # exact double product, one rounding to single
    bad += M.expect("gain_f32", {"in": a, "gain": b}, True)["out"] != host
check("model.m24_host_mul", bad == 0, "%d of 3000 differ from the host" % bad)
x = 0x3FC00001
check("model.exact_ops", all(M.expect("modesel", {"mode": md, "x": x, "y": 0x3F800003}, True) ==
                             M.expect("modesel", {"mode": md, "x": x, "y": 0x3F800003}, False) for md in (0, 2, 3, 4, 5, 7, 9)))
T2P = {"in": 0x3E29667C, "gain": 0xBE277555}  # T2 card row lab_gain_f32 pred7: the card wrote bcdd9efd
check("model.differ_found", M.expect("gain_f32", T2P, True)["out"] == 0xBCDD9EFE and
      M.expect("gain_f32", T2P, False)["out"] == 0xBCDD9EFD)
try:
    M.expect("gain_f32", {"in": 0x00000001, "gain": 0x3F800000}, True)
    check("model.domain_denormal", False)
except M.Domain:
    check("model.domain_denormal", True)
# ---------------------------------------------------------------- part 2: the committed rows
gen = subprocess.run([sys.executable, "-B", "-I", os.path.join(here, "t3r8_rows.py")], capture_output=True, text=True)
check("rows.generated", gen.returncode == 0 and gen.stdout == open(os.path.join(here, "t3r8/rows.tsv")).read(),
      "t3r8/rows.tsv must equal t3r8_rows.py output")
# ---------------------------------------------------------------- part 3: judging functions
W, L = [0x3F7FDCCF, 2], [0x3F7FDCD0, 2]
check("verdict.ok", K.chain_row_verdict([[W[0]] * 2, [2, 2]], W, L) == "ok")
check("verdict.leak", K.chain_row_verdict([[L[0]] * 2, [2, 2]], W, L) == "leak")
check("verdict.half_leak", K.chain_row_verdict([[W[0], L[0]], [2, 2]], W, L) == "differ")
check("verdict.other", K.chain_row_verdict([[0x3F7FDCCE] * 2, [2, 2]], W, L) == "differ")
check("verdict.same_leak_not_named", K.chain_row_verdict([[1, 1]], [2], [2]) == "differ")
check("verdict.short", K.chain_row_verdict([[W[0]] * 2], W, L) == "differ")
f, fa = K.chain_trace_judge([[5] * 100, [0x14FC] * 100], [5, 0x14FC], [6, 0x114FC])
check("trace.ok", not f and fa["bad"] == [0, 0], str(f))
f, fa = K.chain_trace_judge([[5] * 100, [0x14FC] * 99 + [0x114FC]], [5, 0x14FC], [6, 0x114FC])
check("trace.one_leak_sample", len(f) == 1 and fa["leak_like"] == [0, 1], str(f))
f, _ = K.chain_trace_judge([[5] * 10, [0x14FC] * 10], [5, 0x14FC], [6, 0x114FC])
check("trace.too_short", len(f) == 1 and "too short" in f[0])
f, _ = K.chain_trace_judge([[5] * 100], [5, 0x14FC], [6, 0x114FC])
check("trace.missing_channel", len(f) == 1)
# ---------------------------------------------------------------- part 4: builder guards
rows = open(os.path.join(here, "t3r8/rows.tsv")).read()
model = open(os.path.join(here, "t3r8_model.py")).read()
mods = open(os.path.join(here, "t3r8/modules.txt")).read()


def sub(text, old, new):
    if old not in text:
        raise SystemExit("guard setup: %r not found" % old)
    return text.replace(old, new, 1)


def drop(text, prefix, keep):
    """Keep the first `keep` lines that start with `prefix`, drop the others."""
    out, k = [], 0
    for ln in text.splitlines(True):
        if ln.startswith(prefix):
            k += 1
            if k > keep:
                continue
        out.append(ln)
    return "".join(out)


g0 = next(ln for ln in rows.splitlines() if ln.startswith("r8_gain17\tg0\t"))
c1 = next(ln for ln in rows.splitlines() if ln.startswith("chain\tc1\t"))
V = "experimental/llvm-sharc"
CASES = [
    ("control", rows, model, mods, "no kit written"),
    ("model_m24_is_m32", rows, sub(model, "M24, M32 = Model(True), Model(False)", "M24, M32 = Model(False), Model(False)"),
     mods, "labelled differ, but M24 == M32"),
    ("model_chordtab", rows, sub(model, "2: (3, 6)", "2: (3, 7)"), mods, "model (M32)"),
    ("model_store_rounds", rows, sub(model, 'return enc(x if self.rnd32 else quant(x, 24, "tz"))',
                                     'return enc(x if self.rnd32 else quant(x, 24, "rn"))'), mods, "labelled differ, but M24 == M32"),
    ("model_drum_voice", rows, sub(model, "v, k = 0, F(0)", "v, k = 1, F(0)"), mods, "model (M24)"),
    ("label_flipped", sub(rows, g0, g0.replace("differ", "same")), model, mods, "labelled same"),
    ("control_too_few", drop(rows, "r8_gain16\t", 3), model, mods, "control needs at least 4"),
    ("c17_without_mode1", rows, model,
     sub(mods, "src=%s/expected/v16/module/gain_f32.s17 abi=%s/expected/v16/abi/gain_f32.abi" % (V, V),
         "src=%s/expected/module/gain_f32.s abi=%s/abi/gain_f32.abi" % (V, V)), "without the MODE1 sequence"),
    ("chain_order", sub(rows, c1, c1.replace("r8_gain17=g1,r8_gain16=g1", "r8_gain16=g1,r8_gain17=g1")), model, mods,
     "order"),
    ("chain_no_leak_signal", sub(rows, c1, c1.replace("r8_gain16=g1", "r8_gain16=g6")), model, mods,
     "a missing restore would not change"),
]
for name, r, m, ml, want in CASES:
    d = os.path.join(work, name)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "rows.tsv"), "w").write(r)
    open(os.path.join(d, "t3r8_model.py"), "w").write(m)
    open(os.path.join(d, "modules.txt"), "w").write(ml)
    env = dict(os.environ, LAB_KIT_TEST_ROWS=os.path.join(d, "rows.tsv"), LAB_KIT_TEST_MODEL_DIR=d,
               LAB_KIT_TEST_MODULES=os.path.join(d, "modules.txt"))
    p = subprocess.run([sys.executable, "-B", os.path.join(here, "build_kit.py"), root, labasm, encode, v10, fork,
                        os.path.join(d, "out"), "--t3", v17, "t3r8"], env=env, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip().splitlines()
    last = out[-1] if out else ""
    ok = (p.returncode == 3) if name == "control" else (p.returncode not in (0, 3))
    ok = ok and any(w in last for w in want.split("|")) and not os.path.exists(os.path.join(d, "out", "sharc-lab-studio-kit-t3r8.tar.gz"))
    check("build." + name, ok, "rc %d: %s" % (p.returncode, last[:220]))
sys.exit(1 if fails else 0)
