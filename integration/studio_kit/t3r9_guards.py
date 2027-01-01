"""CTest integration.studio_kit.t3r9.guards (round 9, async_in): the round 9 model, plan, judging rules and builder
guards.

Usage: t3r9_guards.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE FORK_TOOLS V17PROBE WORK

Part 1, t3r9_model: asyncgain's M24 words equal the host's IEEE single arithmetic on seeded inputs; midiclk's sample
rule (a changed bit 31 is a message, the same word twice is one message, start resets, a wrap pulses once); the byte
and half mixes; tear_safe names a planted collision.
Part 2, t3r9/rows.tsv and t3r9/async.tsv are exactly what t3r9_rows.py writes (seed 21909).
Part 3, the kit's pure judging functions of the async step: async_walk_judge and midi_trace_judge.
Part 4, build_kit.py --t3 ... t3r9 with mutated copies (test hooks LAB_KIT_TEST_ROWS / _ASYNC / _MODEL_DIR /
_MODULES; with them the builder never writes a kit). The unmutated copy must pass the checks (status 3); each
mutation must stop with its own message.
"""
import os
import random
import struct
import subprocess
import sys
import tempfile

root, labasm, encode, v10, fork, v17, work = sys.argv[1:8]
if not fork or not os.path.exists(os.path.join(fork, "pulsar_modules.py")):
    print("SKIP: LAB_SNDPULSAR_FORK_DIR (read-only clone of the owner's fork, tools/) not set")
    sys.exit(77)
here = os.path.join(root, "integration/studio_kit")
fails = 0
sys.path.insert(0, here)
sys.dont_write_bytecode = True
import t3r9_model as M  # noqa: E402
import studio_kit as K  # noqa: E402


def check(name, ok, detail=""):
    global fails
    fails += not ok
    print("%s %-34s %s" % ("PASS" if ok else "FAIL", name, detail))


def f2w(x):
    return struct.unpack(">I", struct.pack(">f", x))[0]


def w2f(w):
    return struct.unpack(">f", struct.pack(">I", w))[0]


# ---------------------------------------------------------------- part 1: the model
rng = random.Random(54)
bad = n = 0
for _ in range(2000):
    a, b, g = (f2w(rng.uniform(0.1, 2) * rng.choice((-1, 1))) for _ in range(3))
    bias = f2w(rng.uniform(0.01, 1) * rng.choice((-1, 1)))
    fa, fb, fg, fbias = (w2f(w) for w in (a, b, g, bias))
    # a product of two singles is exact in a double, and so is the sum of two singles this close in size: one rounding
    pa, pb = w2f(f2w(fa * fg)), w2f(f2w(fb * fg))
    host = [f2w(pa + fbias), f2w(pb - fbias)]
    try:
        o = M.asyncgain({"a": a, "b": b, "g": g, "bias": bias})
    except M.Domain:
        continue
    n += 1
    bad += [o["oa"], o["ob"]] != host
check("model.asyncgain_host", n > 1900 and bad == 0, "%d of %d differ from the host" % (bad, n))
st = {"last": 0, "count": 0}
seq = []
for w, dv in ((0x80FA0000, 4), (0x80FA0000, 4), (0x00F80000, 4), (0x00F80000, 4), (0x80F80000, 4), (0x00F80000, 4),
              (0x80F80000, 4), (0x80F80000, 4), (0x00FA0000, 4), (0x80F80000, 1)):
    st, p, t = M.midiclk_sample(st, w, dv)
    seq.append((p, t))
check("model.midiclk", seq == [(0, 0), (0, 0), (0, 1), (0, 1), (0, 2), (0, 3), (M.F32_ONE, 0), (0, 0), (0, 0),
                               (M.F32_ONE, 0)], str(seq))
mx = M.mixes(0x11223344, 0xAABBCCDD)
check("model.mixes", len(mx) == 14 and 0x1122CCDD in mx and 0xAABB3344 in mx and 0x11223344 not in mx and
      M.half_mixes(0x11223344, 0xAABBCCDD) <= mx)
check("model.mixes_shared_byte", len(M.mixes(0x11223344, 0x112233DD)) == 0)
probs = M.tear_safe([0x00000000, 0xFFFFFFFF, 0x0000FFFF], lambda w: [w])
check("model.tear_safe_collision", any("0000ffff" in p for p in probs), str(probs[:2]))
check("model.tear_safe_ok", not M.tear_safe([0x11223344, 0xAABBCCDD, 0x55667788], lambda w: [w]))
# ---------------------------------------------------------------- part 2: the committed rows and plan
with tempfile.TemporaryDirectory() as td:
    gen = subprocess.run([sys.executable, "-B", "-I", os.path.join(here, "t3r9_rows.py"), td], capture_output=True, text=True)
    for f in ("rows.tsv", "async.tsv"):
        check("rows.generated." + f, gen.returncode == 0 and open(os.path.join(td, f)).read() ==
              open(os.path.join(here, "t3r9", f)).read(), "t3r9/%s must equal t3r9_rows.py output" % f)
# ---------------------------------------------------------------- part 3: judging functions
S = [0x10, 0x20, 0x30, 0x40]
f, fa = K.async_walk_judge([0x10] * 5 + [0x20] * 5 + [0x30] * 5 + [0x40] * 5, S, 0, 3, True)
check("walk.ok", not f and fa["foreign"] == 0 and fa["back"] == 0, str(f))
f, fa = K.async_walk_judge([0x10] * 5 + [0x24] + [0x20] * 4 + [0x30] * 5 + [0x40] * 5, S, 0, 3, True)
check("walk.torn", len(f) == 1 and fa["foreign"] == 1 and "torn" in f[0], str(f))
f, fa = K.async_walk_judge([0x10] * 5 + [0x20] * 2 + [0x10] + [0x20] * 2 + [0x30] * 5 + [0x40] * 5, S, 0, 3, True)
check("walk.new_old_new", fa["back"] == 1 and any("older word" in x for x in f), str(f))
f, fa = K.async_walk_judge([0x10] * 5 + [0x30] * 5 + [0x40] * 5, S, 0, 3, True)
check("walk.skip_recorded", not f and fa["skipped"] == 1, str(f))
f, fa = K.async_walk_judge([0x20] * 5 + [0x30] * 5 + [0x40] * 5, S, 0, 3, False)
check("walk.uncovered_start", not f, str(f))
f, fa = K.async_walk_judge([0x20] * 5 + [0x30] * 5 + [0x40] * 5, S, 0, 3, True)
check("walk.covered_start", len(f) == 1 and "first sample" in f[0], str(f))
f, fa = K.async_walk_judge([0x10] * 5 + [0x20] * 5 + [0x30] * 5, S, 0, 3, True)
check("walk.last_missing", len(f) == 1 and "last sample" in f[0], str(f))
f, fa = K.async_walk_judge([0x20] * 5 + [0x30] * 5, S, 2, 3, False)
check("walk.older_than_start", any("first sample" in x for x in f), str(f))
f, _ = K.async_walk_judge([0x10], S, 0, 3, True)
check("walk.too_short", len(f) == 1 and "too short" in f[0])
P = M.F32_ONE
tk = [0] * 3 + [1] * 3 + [2] * 3 + [3] * 3 + [0] * 3 + [1] * 3
pl = [0] * 12 + [P] + [0] * 5
f, fa = K.midi_trace_judge(tk, pl, 4, 0, 5, 1, P, True)
check("midi.ok_div4", not f and fa["steps"] == 5 and fa["pulses"] == 1, str(f))
f, fa = K.midi_trace_judge(tk, [0] * 18, 4, 0, 5, 1, P, True)
check("midi.pulse_missing", fa["bad_pulses"] == 1 and f, str(f))
f, fa = K.midi_trace_judge(tk, pl[:13] + [P] + pl[14:], 4, 0, 5, 1, P, True)
check("midi.pulse_two_samples", fa["bad_pulses"] == 1 and f, str(f))
f, fa = K.midi_trace_judge([0] * 3 + [2] * 3 + [3] * 3, [0] * 9, 0x7FFFFFFF, 0, 3, 3, P, True)
check("midi.lost_message", fa["bad_steps"] == 1 and any("not one clock" in x for x in f), str(f))
f, fa = K.midi_trace_judge([0] * 3 + [1] * 3 + [2] * 3, [0] * 9, 0x7FFFFFFF, 0, 3, 3, P, True)
check("midi.short_count", any("ticks end at 2" in x for x in f) and any("covers the batch" in x for x in f), str(f))
f, fa = K.midi_trace_judge([1] * 3 + [2] * 3 + [3] * 3, [0] * 9, 0x7FFFFFFF, 0, 3, 3, P, False)
check("midi.uncovered_ok", not f, str(f))
f, fa = K.midi_trace_judge([0] * 3 + [1] * 3 + [2] * 3 + [3] * 3, [0] * 11 + [7], 0x7FFFFFFF, 0, 3, 3, P, True)
check("midi.foreign_pulse", fa["bad_pulses"] == 1 and f, str(f))
check("walk.min_gap", K.async_walk_judge([0x10] * 5 + [0x20] * 3 + [0x30] * 7 + [0x40] * 5, S, 0, 3, True)[1]["min_gap"] == 3)
check("midi.min_gap", K.midi_trace_judge(tk, pl, 4, 0, 5, 1, P, True)[1]["min_gap"] == 3)
check("batch.from_set_time", K.batch_steps([0.010] * 20, 3, 0.1, 16) == 10 and K.batch_steps([0.001], 1, 0.1, 16) == 16 and
      K.batch_steps([0.2], 3, 0.1, 16) == 1 and K.batch_steps([], 1, 0.1, 16) == 1 and
      K.batch_steps([0.001] * 30 + [0.05], 1, 0.1, 16) == 6, "a batch stays within %.1f s" % K.BATCH_SECONDS)
check("batch.ring", K.BATCH_SECONDS < 0x7000 / 48000.0, "the ring holds 0x7000 samples")
check("midi.ticks_rule", [K.midi_ticks(t, 4) for t in (0, 1, 2, 3)] == [1, 2, 3, 0] and K.midi_ticks(5, 1) == 0)
# a second Ctrl-C while the exception hook of the first runs (gate failure of t3r8.rehearsal.sigint, 2027-01-01): the
# hook must still write "aborted by Ctrl-C" and RESULT FAIL. The child is a copy of studio_kit.py in its own directory;
# a second SIGINT is sent from inside the hook's traceback formatting.
with tempfile.TemporaryDirectory() as td:
    import shutil
    shutil.copy(os.path.join(here, "studio_kit.py"), td)
    child = os.path.join(td, "child.py")
    open(child, "w").write(
        "import os, signal, sys, traceback\n"
        "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n"
        "import studio_kit as K\n"
        "run = K.Run('hook')\n"
        "real = traceback.format_exception\n"
        "def fmt(*a, **k):\n"
        "    os.kill(os.getpid(), signal.SIGINT)\n"
        "    return real(*a, **k)\n"
        "traceback.format_exception = fmt\n"
        "print(run.dir, flush=True)\n"
        "raise KeyboardInterrupt\n")
    cp = subprocess.run([sys.executable, "-B", "-I", child], capture_output=True, text=True, timeout=60)
    rdir = cp.stdout.splitlines()[0] if cp.stdout else ""
    summ = open(os.path.join(rdir, "summary.txt")).read() if rdir and os.path.exists(os.path.join(rdir, "summary.txt")) else ""
    check("sigint.second_press_in_hook", "aborted by Ctrl-C" in summ and "RESULT FAIL" in summ and cp.returncode != 0,
          "rc %d, summary %r" % (cp.returncode, summ[-120:]))
# M1 (D-055): record only and read only. With a fake daemon: exactly 8 peeks of DSP 3 DM 0xC40D, nothing else, no
# failure line, signed values returned; a failing peek is recorded, not judged; a kit without "m1" sends nothing.


class FakeRun:
    def __init__(self):
        self.lines, self.events = [], []

    def say(self, msg, fail=False):
        self.lines.append((fail, msg))

    def event(self, kind, **kv):
        self.events.append(kind)


class FakeD:
    def __init__(self, fail=False):
        self.reqs, self.fail = [], fail

    def req(self, **r):
        self.reqs.append(r)
        if self.fail:
            raise K.DaemonError("peek: timeout")
        return {"words": [{"dsp": 3, "addr": 0xC40D, "value": 0xFFFFFE00}]}


fr, fd = FakeRun(), FakeD()
sv = K.m1_record(fr, fd, {"m1": {"addr": 0xC40D}}, "baseline", 0, n=8, spacing=0)
check("m1.read_only", fd.reqs == [{"cmd": "peek", "dsp": 3, "addr": 0xC40D, "count": 1}] * 8, str(fd.reqs[:2]))
check("m1.record_only", sv == [-512] * 8 and fr.lines and not any(f for f, _ in fr.lines) and
      fr.lines[0][1].startswith("M1 (record only, D-055; meaning HYP) baseline: DM 0xc40d words ['fffffe00'"), fr.lines[0][1][:100])
fr2 = FakeRun()
K.m1_record(fr2, fd, {"m1": {"addr": 0xC40D}}, "after", 17, base=[-500], n=2, spacing=0)
check("m1.change", "change from baseline -12 to -12; header syncCycles sum 17" in fr2.lines[0][1], fr2.lines[0][1][-70:])
fr3, fd3 = FakeRun(), FakeD(fail=True)
check("m1.peek_error_not_judged", K.m1_record(fr3, fd3, {"m1": {"addr": 0xC40D}}, "x", 0, n=8, spacing=0) is None and
      len(fd3.reqs) == 1 and not any(f for f, _ in fr3.lines))
fd4 = FakeD()
check("m1.off_without_plan", K.m1_record(FakeRun(), fd4, {}, "x", 0) is None and not fd4.reqs)
check("m1.signed", K.signed32(0xFFFFFFFF) == -1 and K.signed32(0x7FFFFFFF) == 0x7FFFFFFF and K.signed32(0x80000000) == -(1 << 31))
# ---------------------------------------------------------------- part 4: builder guards
d9 = os.path.join(here, "t3r9")
rows, plan = (open(os.path.join(d9, f)).read() for f in ("rows.tsv", "async.tsv"))
model = open(os.path.join(here, "t3r9_model.py")).read()
mods = open(os.path.join(d9, "modules.txt")).read()


def sub(text, old, new):
    if old not in text:
        raise SystemExit("guard setup: %r not found" % old)
    return text.replace(old, new, 1)


def line(text, prefix):
    return next(ln for ln in text.splitlines() if ln.startswith(prefix))


s1 = line(plan, "c1seq\tr9_kasync\t1\t")
a0 = line(plan, "c1seq\tr9_kasync\t0\t").split("a=")[1][:8]
s1_same = s1.replace("a=" + s1.split("a=")[1][:8], "a=" + a0[:6] + ("00" if a0[6:] != "00" else "11"))
g1 = line(plan, "c1fseq\tr9_asyncgain\t1\t")
g0w = line(plan, "c1fseq\tr9_asyncgain\t0\t").split("g=")[1]
k1 = line(rows, "r9_kasync\tk1\t")
CASES = [
    ("control", rows, plan, model, mods, "no kit written"),
    ("model_kasync_sub", rows, plan, sub(model, 'return {"y": (i["x"] + i["a"])', 'return {"y": (i["x"] - i["a"])'), mods,
     "model"),
    ("model_asyncgain_m32", rows, plan, sub(model, "    m = R.M24\n", "    m = R.M32\n"), mods, "model"),
    ("model_midiclk_start", rows, plan, sub(model, "        elif stt == START:\n            c = 0",
                                            "        elif stt == START:\n            c = 1"), mods, "model"),
    ("plan_byte_shared", rows, sub(plan, s1, s1_same), model, mods, "every byte"),
    ("plan_float_repeat", rows, sub(plan, g1, g1.split("g=")[0] + "g=" + g0w), model, mods, "both halves|repeats"),
    ("row_pads", sub(rows, k1, k1.replace("x=", "z=")), plan, model, mods, "pads"),
    ("abi_param_not_async", rows, plan, model,
     sub(mods, "abi=module/kernels/kmod/kasync.abi", "abi=" + os.path.join(work, "kasync_param.abi")), "param pad is read only as"),
]
kabi = open(os.path.join(root, "module/kernels/kmod/kasync.abi")).read()
os.makedirs(work, exist_ok=True)
open(os.path.join(work, "kasync_param.abi"), "w").write(sub(kabi, "slot 1 a  async_in i32", "slot 1 a  param    i32"))
for name, r, pl_, m, ml, want in CASES:
    d = os.path.join(work, name)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "rows.tsv"), "w").write(r)
    open(os.path.join(d, "async.tsv"), "w").write(pl_)
    open(os.path.join(d, "t3r9_model.py"), "w").write(m)
    open(os.path.join(d, "modules.txt"), "w").write(ml)
    env = dict(os.environ, LAB_KIT_TEST_ROWS=os.path.join(d, "rows.tsv"), LAB_KIT_TEST_ASYNC=os.path.join(d, "async.tsv"),
               LAB_KIT_TEST_MODEL_DIR=d, LAB_KIT_TEST_MODULES=os.path.join(d, "modules.txt"))
    p = subprocess.run([sys.executable, "-B", os.path.join(here, "build_kit.py"), root, labasm, encode, v10, fork,
                        os.path.join(d, "out"), "--t3", v17, "t3r9"], env=env, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip().splitlines()
    last = out[-1] if out else ""
    ok = (p.returncode == 3) if name == "control" else (p.returncode not in (0, 3))
    ok = ok and any(w in last for w in want.split("|")) and not os.path.exists(os.path.join(d, "out", "sharc-lab-studio-kit-t3r9.tar.gz"))
    check("build." + name, ok, "rc %d: %s" % (p.returncode, last[:220]))
sys.exit(1 if fails else 0)
