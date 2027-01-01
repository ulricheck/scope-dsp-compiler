"""CTest integration.studio_kit.t3r10.guards (round 10, output pairs, D-055): model, judge, pad and request guards, and
the builder's stops.

Usage: t3r10_guards.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE FORK_TOOLS V17PROBE WORK

Part 1, t3r10_model against module/OUTPUT-PAIRS.md s.6 written out by hand: run A alternates c - 1 and 3 (c - 1), run B
is 2 (c - 2), run C is 2c.
Part 2, studio_kit.pairs_judge: the model's sequences pass for their layout and fail for the other one; one wrong
sample, a delay of 1 or 3, the I7 = 0 word in both samples (the rehearsal's negative control), a lost sample in the
after-reader, and a short trace all fail.
Part 3, studio_kit.pair_pad: only the plan's pad; a _w2 pad, an odd pad of a pair-layout module and any other pad
are refused.
Part 4, t3r10_guards_lib.request_problems on a clean log and on logs with a forbidden request each.
Part 5, build_kit.py --t3 ... t3r10 with mutated copies (LAB_KIT_TEST_MODEL_DIR / _MODULES; the builder never writes
a kit with them): the control stops with status 3, each mutation with its own message.
"""
import os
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
import t3r10_guards_lib as G  # noqa: E402
import t3r10_model as M  # noqa: E402
import studio_kit as K  # noqa: E402


def check(name, ok, detail=""):
    global fails
    fails += not ok
    print("%s %-34s %s" % ("PASS" if ok else "FAIL", name, detail))


# ---------------------------------------------------------------- part 1: the model against s.6
N = 2000
for d in (1, 3):
    c = [d * (n + 1) for n in range(N)]  # kout3's counter after sample n
    want_c = [2 * c[n] for n in range(N)]
    want_a = [0] + [(c[n - 1] if n % 2 == 0 else 3 * c[n - 1]) for n in range(1, N)]
    want_b = [0, 0] + [2 * c[n - 2] for n in range(2, N)]
    b_def, a_def = M.sequences(N, "default", d)
    b_pr, a_pr = M.sequences(N, "pairs", d)
    check("model.d%d" % d, (b_def, a_def, b_pr, a_pr) == (want_a, want_c, want_b, want_c),
          "run A %s, run B %s, run C %s" % (b_def[:5], b_pr[:5], a_def[:5]))

# ---------------------------------------------------------------- part 2: pairs_judge
b_def, a_def = M.sequences(N, "default")
b_pr, a_pr = M.sequences(N, "pairs")


def judged(b, a, layout, skip=7):
    return K.pairs_judge(b[skip:], a[skip:], layout)[0]


check("judge.A_default", not judged(b_def, a_def, "default"))
check("judge.B_pairs", not judged(b_pr, a_pr, "pairs"))
check("judge.A_odd_start", not judged(b_def, a_def, "default", 8), "the other parity fits too")
check("judge.A_as_pairs", bool(judged(b_def, a_def, "pairs")))
check("judge.B_as_default", bool(judged(b_pr, a_pr, "default")))
one = list(b_def)
one[1500] ^= 1
check("judge.A_one_sample", bool(judged(one, a_def, "default")))
one = list(b_pr)
one[1500] = b_def[1500]
check("judge.B_one_neighbour", bool(judged(one, a_pr, "pairs")))
for delay in (1, 3):
    bd = [0] * delay + [2 * M.c_after(n - delay) for n in range(delay, N)]
    check("judge.B_delay%d" % delay, bool(judged(bd, a_pr, "pairs")))
brk = [M.c_after(n - 1) if n else 0 for n in range(N)]  # the I7 = 0 word (y0) in both samples
check("judge.A_no_alternation", bool(judged(brk, a_def, "default")))
lost = a_pr[:1000] + a_pr[1001:]
check("judge.C_lost_sample", bool(K.pairs_judge(b_pr[7:1006], lost[7:1006], "pairs")[0]))
check("judge.short", bool(K.pairs_judge([0, 0], [2, 4], "pairs")[0]))

# ---------------------------------------------------------------- part 3: pair_pad
EX = {"modules": {"w": {"out_pad_names": ["y0", "y0_w2", "y1", "y1_w2", "y2", "y2_w2"], "output_pairs": True},
                  "v": {"out_pad_names": ["y0", "y1", "y2"], "output_pairs": False}}}


def refused(w, pad, plan):
    try:
        K.pair_pad(EX, w, pad, plan)
        return False
    except ValueError:
        return True


check("pad.plan_pairs", not refused("w", 2, 2))
check("pad.plan_default", not refused("v", 1, 1))
check("pad.w2", refused("w", 3, 3), "y1_w2 refused even when named by the plan")
check("pad.w2_all", all(refused("w", p, p) for p in (1, 3, 5)))
check("pad.other", refused("w", 4, 2) and refused("v", 2, 1) and refused("v", 7, 7))
check("pad.not_y1", refused("w", -1, 2) and refused("v", 0, 1), "the facts' y1 pad must equal the plan's")

# ---------------------------------------------------------------- part 4: request guard
PX = {"pairs": {"reader_before": "rb.dsp", "reader_after": "ra.dsp", "d": 1, "d_pad": 0,
                "runs": [{"key": "B", "writer": "w.dsp", "out_pad": 2}]},
      "modules": {"w.dsp": EX["modules"]["w"]}}


def rq(**r):
    return {"kind": "request", "req": r}


def loaded(f, nid):
    return [rq(cmd="load", file=f, dsp=3), {"kind": "reply", "req": "load", "rep": {"id": nid}}]


CLEAN = [rq(cmd="status"), rq(cmd="save_project"), rq(cmd="peek", dsp=3, sym="_firstsync")] + loaded("rb.dsp", "n1") + \
    loaded("w.dsp", "n2") + loaded("ra.dsp", "n3") + \
    [rq(cmd="set", id="n2", value=1, **{"in": 0}), rq(cmd="peek", id="n2", pad="so", index=2),
     rq(cmd="connect", src="n2", out=2, dst="n1", **{"in": 0}), rq(cmd="connect", src="n2", out=2, dst="n3", **{"in": 0}),
     rq(cmd="connect", src="n1", out=0, dst="trace", **{"in": 0}), rq(cmd="connect", src="n3", out=0, dst="trace", **{"in": 1}),
     rq(cmd="trace", since=0, **{"in": [0, 1]}), rq(cmd="disconnect", dst="trace", **{"in": 0}),
     rq(cmd="disconnect", dst="n1", **{"in": 0}), rq(cmd="unload", id="n3")]
check("guard.clean", G.request_problems(CLEAN, PX) == [], str(G.request_problems(CLEAN, PX))[:200])
BAD = {"w2_pad": rq(cmd="connect", src="n2", out=3, dst="n1", **{"in": 0}),
       "other_pad": rq(cmd="connect", src="n2", out=4, dst="n3", **{"in": 0}),
       "reader_to_reader": rq(cmd="connect", src="n1", out=0, dst="n3", **{"in": 0}),
       "set_value": rq(cmd="set", id="n2", value=2, **{"in": 0}),
       "set_reader": rq(cmd="set", id="n1", value=1, **{"in": 0}),
       "set_many": rq(cmd="set_many", values=[]), "set_param": rq(cmd="set_param", device="x", value=1),
       "load_project": rq(cmd="load_project", project={}), "reset": rq(cmd="reset"),
       "load_dsp4": rq(cmd="load", file="w.dsp", dsp=4), "load_other": rq(cmd="load", file="x.dsp", dsp=3),
       "disconnect_foreign": rq(cmd="disconnect", dst="n9", **{"in": 0}),
       "peek_dsp4": rq(cmd="peek", dsp=4, addr=0xC40D, count=1), "export": rq(cmd="export", id="n2")}
for k, r in BAD.items():
    got = G.request_problems(CLEAN + [r], PX)
    check("guard." + k, len(got) == 1, str(got)[:160])

# ---------------------------------------------------------------- part 5: builder stops on mutated inputs
model = open(os.path.join(here, "t3r10_model.py")).read()
mods = open(os.path.join(here, "t3r10", "modules.txt")).read()


def sub(text, old, new):
    if old not in text:
        raise SystemExit("guard setup: %r not found" % old)
    return text.replace(old, new, 1)


CASES = [
    ("control", model, mods, "no kit written"),
    ("model_parity", sub(model, "n & 1 == 0 else", "n & 1 == 1 else"), mods, "model"),
    ("model_delay1", sub(model, "c_after(n - 2, d)", "c_after(n - 1, d)"), mods, "model"),
    ("no_outpairs", model, sub(mods, "r10_kout3p pairsonly outpairs", "r10_kout3p pairsonly"), "not y1"),
    ("outpairs_both", model, sub(mods, "r10_kout3 pairsonly src", "r10_kout3 pairsonly outpairs src"), "not y1"),
]
os.makedirs(work, exist_ok=True)
for name, m, ml, want in CASES:
    d = os.path.join(work, name)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "t3r10_model.py"), "w").write(m)
    open(os.path.join(d, "modules.txt"), "w").write(ml)
    env = dict(os.environ, LAB_KIT_TEST_MODEL_DIR=d, LAB_KIT_TEST_MODULES=os.path.join(d, "modules.txt"))
    p = subprocess.run([sys.executable, "-B", os.path.join(here, "build_kit.py"), root, labasm, encode, v10, fork,
                        os.path.join(d, "out"), "--t3", v17, "t3r10"], env=env, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip().splitlines()
    last = out[-1] if out else ""
    ok = (p.returncode == 3) if name == "control" else (p.returncode not in (0, 3))
    ok = ok and want in last and not os.path.exists(os.path.join(d, "out", "sharc-lab-studio-kit-t3r10.tar.gz"))
    check("build." + name, ok, "rc %d: %s" % (p.returncode, last[:220]))
sys.exit(1 if fails else 0)
