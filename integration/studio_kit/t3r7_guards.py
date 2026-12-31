"""CTest integration.studio_kit.t3r7.guards (D-052): the round 7 judging rules and builder guards.

Usage: t3r7_guards.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE FORK_TOOLS V16PROBE WORK

Part 1, the kit's pure judging functions (studio_kit.py, imported from the source tree):
- halves_differ: recorded rows; an ASTAT output may differ between halves in 0x0D00000D only, everything else is strict;
- driver_line: preflight names the installed driver tools commit against the pin;
- xdsp_judge: the cross-DSP trace rules (counter +1 per sample, constant, one constant lag).
Part 2, the fork text at the pin f13e583 that the kit's slot addresses and the tear fix rely on (read as text only).
Part 3, build_kit.py --t3 ... t3r7 with mutated copies (test hooks LAB_KIT_TEST_ROWS / _MODEL_DIR / _MODULES; with
them the builder never writes a kit). The unmutated copy must pass the row checks (status 3, "no kit written"); each
mutation must stop with its own message.
Part 4, a whole rehearsal with a mock that tears every set (MOCK_TEAR=1, as drivers 57f785d and 739a2a6 do).
"""
import os
import shutil
import subprocess
import sys

root, labasm, encode, v10, fork, v16, work = sys.argv[1:8]
here = os.path.join(root, "integration/studio_kit")
fails = 0


def check(name, ok, detail=""):
    global fails
    fails += not ok
    print("%s %-30s %s" % ("PASS" if ok else "FAIL", name, detail))


# ---------------------------------------------------------------- part 1: judging functions
sys.path.insert(0, here)
sys.dont_write_bytecode = True
import studio_kit as K  # noqa: E402

check("halves.astat_inherited", not K.halves_differ([[0x00000009, 0x00000004]], astat=(0,)))
check("halves.astat_cacc", not K.halves_differ([[0x0D00000D, 0x00000000]], astat=(0,)))
check("halves.astat_sz_strict", K.halves_differ([[0x00100009, 0x00000004]], astat=(0,)))
check("halves.astat_mv_strict", K.halves_differ([[0x00000100, 0x00000000]], astat=(0,)))
check("halves.plain_strict", K.halves_differ([[0x00000001, 0x00000000]], astat=()))
check("halves.other_output_strict", K.halves_differ([[5, 5], [0x00000004, 0x00000009]], astat=(0,)))
check("halves.equal", not K.halves_differ([[7, 7], [0, 0]]))
check("driver.same", "kit pin 739a2a6: same" in K.driver_line("739a2a6f6a0c msg", "739a2a6"))
check("driver.different", "kit pin 739a2a6: DIFFERENT" in K.driver_line("57f785d1234 msg", "739a2a6"))
check("driver.known_57f785d", "known issue: set on a sync input" in K.driver_line("57f785d1234 msg", "739a2a6"))
check("driver.known_pin", "known issue" in K.driver_line("739a2a6f6a0c msg", "739a2a6"))
check("driver.fixed", "known issue" not in K.driver_line("f13e5831234 msg", "739a2a6")
      and "both halves at once" in K.driver_line("f13e5831234 msg", "739a2a6"))
check("driver.other_no_warning", "known issue" not in K.driver_line("0123456789ab msg", "739a2a6"))
check("driver.pin_f13e583", K.driver_line("f13e5831234 msg", "f13e583").startswith(
    "installed driver tools commit: f13e5831234; kit pin f13e583: same; set writes both halves at once"))
check("driver.57f785d_vs_new_pin", "DIFFERENT; known issue" in K.driver_line("57f785d1234 msg", "f13e583"))
check("tear.whole", K.tear_count(0xFFFFFFF0, 0x10, 32) == (32, 0))
check("tear.torn", K.tear_count(100, 100 + 96, 32) == (96, 64))
check("driver.unknown", "unknown" in K.driver_line("fatal: not a git repository", "739a2a6"))
C = 0x5A0F3C96
src = [(0xFFFFFF00 + t) & 0xFFFFFFFF for t in range(400)]  # wraps through 0
good = K.xdsp_judge([(s - 2) & 0xFFFFFFFF for s in src], [C] * 400, src, C, 16)
check("xdsp.good_lag2", not good[0] and good[1].get("latency") == 2, str(good))
check("xdsp.good_lag0", K.xdsp_judge(list(src), [C] * 400, src, C, 16)[1].get("latency") == 0)
jit = [(s - (1 + (t % 2))) & 0xFFFFFFFF for t, s in enumerate(src)]
check("xdsp.jitter", any("single latency" in f for f in K.xdsp_judge(jit, [C] * 400, src, C, 16)[0]))
skip = src[:200] + [(s + 1) & 0xFFFFFFFF for s in src[200:]]
check("xdsp.counter_skip", any("counter" in f for f in K.xdsp_judge(skip, [C] * 400, skip, C, 16)[0]))
bad1 = [C] * 400
bad1[17] ^= 1
check("xdsp.const", any("constant" in f for f in K.xdsp_judge(list(src), bad1, src, C, 16)[0]))
check("xdsp.lag_too_big", any("single latency" in f for f in K.xdsp_judge([(s - 40) & 0xFFFFFFFF for s in src],
                                                                           [C] * 400, src, C, 16)[0]))
check("xdsp.short", bool(K.xdsp_judge(src[:10], [C] * 10, src[:10], C, 16)[0]))

# ---------------------------------------------------------------- part 2: what the kit takes from the pin (fork text)
if not os.path.exists(os.path.join(fork, "pulsar_modules.py")):
    print("SKIP: LAB_SNDPULSAR_FORK_DIR (read-only clone of the owner's fork, tools/) not set (part 1: %d failures)" % fails)
    sys.exit(1 if fails else 77)
import re  # noqa: E402

PIN_TEXT = [  # (file, pattern, count): read as text only; the line numbers are cited in build_kit.py and studio_kit.py
    ("pulsar_boards.py", r"^PULSAR2 = BoardType\(.*sync_span=0x40\)$", 1),
    ("pulsar_modules.py", r"^COMM_BASE = 0xC080 ", 1),
    ("pulsar_modules.py", r"self\.tcb_base = COMM_BASE \+ sync_span \* dspno$", 1),
    ("pulsar_modules.py", r"self\.tcb_count = 3$", 1),
    ("pulsar_modules.py", r"slot = self\.tcb_base - 4 \+ 2 \* self\.tcb_count$", 1),
    ("pulsar_modules.py", r"def __init__\(self, os_path, dspno, dsp_dir=None, last=5, sync_span=0x20\):", 1),
    ("pulsar_modules.py", r'ops\.append\(\("both" if pad\.sync else "set"', 2),
    ("pulsar_loader.py", r"def set_both\(self, dsp, addr, val\):", 1),
]
for f, pat, n in PIN_TEXT:
    got = len(re.findall(pat, open(os.path.join(fork, f), encoding="utf-8").read(), re.M))
    check("pin.%s:%s" % (f, pat[:28]), got == n, "%d of %d" % (got, n))
bk = open(os.path.join(here, "build_kit.py")).read()
check("pin.build_kit_constants", 'FORK_COMMIT = "f13e583"' in bk and "SYNC_SPAN_PIN = 0x40" in bk)

# ---------------------------------------------------------------- part 3: builder guards
shutil.rmtree(work, ignore_errors=True)
os.makedirs(work)
rows = open(os.path.join(here, "t3r7/rows.tsv")).read()
model = open(os.path.join(here, "t3r7_model.py")).read()
mods = open(os.path.join(here, "t3r7/modules.txt")).read()
sz_src = open(os.path.join(here, "t3r7/t7_sz.s")).read()
bg_src = open(os.path.join(root, "experimental/llvm-sharc/expected/v14/module/bitgate.s")).read()


def sub(text, old, new):
    if text.count(old) != 1:
        raise SystemExit("guard setup: %r is not unique" % old)
    return text.replace(old, new)


def with_src(d, name, text, line_old, line_new):
    p = os.path.join(d, name + ".s")
    open(p, "w").write(text)
    return sub(mods, line_old, line_new.replace("@", p))


SZ_LINE, BG_LINE = "t7_sz contract16\n", "bitgate contract16 steady src=experimental/llvm-sharc/expected/v14/module/bitgate.s "
CASES = [
    ("control", rows, model, None, "no kit written"),
    ("model_lamp", rows, sub(model, "lamp = 10 if", "lamp = 11 if"), None, "formula"),
    ("model_sz_ge31", rows, sub(model, "return p > 31 or", "return p >= 31 or"), None, "formula"),
    ("model_trig_armed", rows, sub(model, "armed = c if (mask >> c) & 1 else", "armed = c if (mask >> c) & 3 else"), None,
     "formula"),
    ("count32_judged", sub(rows, "\tf_p32\tffffffff,00000020,5a5a0001,a5a50002\trecord (HV-sz-count)",
                           "\tf_p32\tffffffff,00000020,5a5a0001,a5a50002\tHV-sz"), model, None, "round 7 scope"),
    ("sz_before_btst", rows, model, ("t7_sz", sub(sz_src, "        BTST R0 BY R1;\n", "        R8 = PASS R8;\n"),
                                     SZ_LINE, "t7_sz contract16 src=@\n"), "must run"),
    ("bitgate_sz_swapped", rows, model, ("bitgate", sub(bg_src, "IF SZ F1 = PASS F5;", "IF NOT SZ F1 = PASS F5;"),
                                         BG_LINE, "bitgate contract16 steady src=@ "), "formula"),
]
for name, r, m, src_mut, want in CASES:
    d = os.path.join(work, name)
    os.makedirs(d)
    open(os.path.join(d, "rows.tsv"), "w").write(r)
    open(os.path.join(d, "t3r7_model.py"), "w").write(m)
    ml = with_src(d, *src_mut) if src_mut else mods
    open(os.path.join(d, "modules.txt"), "w").write(ml)
    env = dict(os.environ, LAB_KIT_TEST_ROWS=os.path.join(d, "rows.tsv"), LAB_KIT_TEST_MODEL_DIR=d,
               LAB_KIT_TEST_MODULES=os.path.join(d, "modules.txt"))
    p = subprocess.run([sys.executable, "-B", os.path.join(here, "build_kit.py"), root, labasm, encode, v10, fork,
                        os.path.join(d, "out"), "--t3", v16, "t3r7"], env=env, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip().splitlines()
    last = out[-1] if out else ""
    ok = (p.returncode == 3) if name == "control" else (p.returncode not in (0, 3))
    ok = ok and want in last and not os.path.exists(os.path.join(d, "out", "sharc-lab-studio-kit-t3r7.tar.gz"))
    check("build." + name, ok, "rc %d: %s" % (p.returncode, last[:200]))
# ---------------------------------------------------------------- part 4: a rehearsal where every set is torn (MOCK_TEAR=1)
p = subprocess.run([sys.executable, "-B", os.path.join(here, "rehearse.py"), root, labasm, encode, v10, fork,
                    os.path.join(work, "torn"), "--t3", v16, "t3r7"], env=dict(os.environ, MOCK_TEAR="1"),
                   capture_output=True, text=True)
lines = (p.stdout + p.stderr).splitlines()
tl = [l for l in lines if l.startswith("tear: ")]
check("rehearsal.torn_sets", p.returncode == 0 and bool(tl) and "excess 64" in tl[0], (tl or lines[-1:] or [""])[0])
sys.exit(1 if fails else 0)
