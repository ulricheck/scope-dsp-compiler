"""CTest integration.studio_kit.t3r11.guards (round 11, M2, D-055): sources, plan, the pre-send poke guard, the request
guard, the clear loop, the offline fit, and the builder's stops.

Usage: t3r11_guards.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE FORK_TOOLS V17PROBE WORK
       FORK_TOOLS: the 53ea7cdb checkout's tools/ (the round 11 pin); skips (77) without it.

Part 1, sources and plan: t3r11_gen.py regenerates the committed t3r11/*.s, *.s17 and *.abi byte for byte; modules.txt lists
exactly them; t3r11_model.HEADER is the generator's cycle count; the states run in descending header cycles after the
first module; the judged states are nop200, nset64, nop20 (none depends on the cost of BIT SET).
Part 2, studio_kit.request_guard: the one poke passes; another DSP, address or value, a bool, float or string, an extra
or missing key, and any poke from a kit without an m2 plan are refused; other commands are not its business.
Part 3, studio_kit.Daemon.req: a refused poke raises RequestRefused before any connection (the socket path does not
exist, so a sent request would raise OSError instead), and is logged as "refused", never as "request".
Part 4, t3r11_guards_lib.request_problems on a clean m2 log and on logs with one forbidden request each.
Part 5, studio_kit.m2_clear with a scripted daemon: a clear that moves stops at 1; a lost first clear gives 2; a word
that never moves gives 1 + retries clears and moved False.
Part 6, t3r11_model.fit on exact synthetic values: the slope, intercept, BIT SET extra and RND32 cycles come back.
Part 7, build_kit.py --t3 ... t3r11 with mutated copies (LAB_KIT_TEST_MODEL_DIR / _MODULES; the builder never writes a
kit with them): the control stops with status 3, each mutation with its own message.
"""
import filecmp
import json
import os
import subprocess
import sys
import tempfile

root, labasm, encode, v10, fork, v17, work = sys.argv[1:8]
if not fork or not os.path.exists(os.path.join(fork, "pulsar_modules.py")):
    print("SKIP: LAB_SNDPULSAR_FORK_DIR_R11 (the 53ea7cdb checkout of the owner's fork, tools/) not set")
    sys.exit(77)
here = os.path.join(root, "integration/studio_kit")
fails = 0
sys.path.insert(0, here)
sys.dont_write_bytecode = True
import studio_kit as K  # noqa: E402
import t3r11_gen as GEN  # noqa: E402
import t3r11_guards_lib as G  # noqa: E402
import t3r11_model as M  # noqa: E402


def check(name, ok, detail=""):
    global fails
    fails += not ok
    print("%s %-34s %s" % ("PASS" if ok else "FAIL", name, detail))


# ---------------------------------------------------------------- part 1: sources and plan
os.makedirs(work, exist_ok=True)
gen = tempfile.mkdtemp(dir=work)
GEN.write(gen)
src = os.path.join(here, "t3r11")
names = sorted(f for f in os.listdir(gen))
same = filecmp.cmpfiles(src, gen, names, shallow=False)
check("gen.committed", same[0] == names, "mismatch %s, missing %s" % (same[1], same[2]))
listed = [l.split()[0] for l in open(os.path.join(src, "modules.txt")) if l.strip()]
check("gen.modules_txt", sorted(listed) == sorted(GEN.modules()), str(listed))
c17 = {l.split()[0] for l in open(os.path.join(src, "modules.txt")) if "contract17" in l.split()}
check("gen.contract17", c17 == {n for n, m in GEN.modules().items() if m[3]}, str(sorted(c17)))
check("gen.header", all(M.HEADER[n + ".dsp"] == m[1] for n, m in GEN.modules().items()) and M.HEADER["labnoop.dsp"] == 3)
cnt = {n: sum(1 for l in open(os.path.join(src, n + GEN.source_suffix(n))) if l.split("/*")[0].strip().endswith(";") and
           not l.strip().startswith(".")) for n in GEN.modules()}
check("gen.instructions", all(cnt[n] == m[1] for n, m in GEN.modules().items()), str(cnt))
hdr = [M.header(s) for s, _ in M.STATES]
check("plan.order", hdr[0] == hdr[-1] == 0 and all(a >= b for a, b in zip(hdr[1:-1], hdr[2:-1])), str(hdr))
check("plan.judged", M.judged_states() == ["nop200", "nset64", "nop20"], str(M.judged_states()))
check("plan.all_modules", {m for _, m in M.STATES if m} == set(M.HEADER), "")

# ---------------------------------------------------------------- part 2: request_guard
EX = {"m2": {"states": []}}


def refused(r, ex=EX):
    try:
        K.request_guard(r, ex)
        return False
    except K.RequestRefused:
        return True


P = dict(K.POKE_ONLY)
check("poke.ok", not refused(dict(P)), json.dumps(P))
BAD = {"dsp4": dict(P, dsp=4), "dsp0": dict(P, dsp=0), "dsp_true": dict(P, dsp=True), "dsp_float": dict(P, dsp=3.0),
       "dsp_str": dict(P, dsp="3"), "addr_next": dict(P, addr=0xC40E), "addr_prev": dict(P, addr=0xC40C),
       "addr_wclk": dict(P, addr=0xC400), "addr_str": dict(P, addr="0xC40D"), "value1": dict(P, value=1),
       "value_neg": dict(P, value=-1), "value_false": dict(P, value=False), "value_float": dict(P, value=0.0),
       "extra_key": dict(P, count=1), "missing_value": {"cmd": "poke", "dsp": 3, "addr": 0xC40D}}
for k, r in BAD.items():
    check("poke.refuse." + k, refused(r), json.dumps(r))
check("poke.refuse.no_plan", refused(dict(P), {"modules": {}}))
check("poke.other_cmds", not refused({"cmd": "peek", "dsp": 4, "addr": 0xC40D}) and not refused({"cmd": "set", "value": 1}))


# ---------------------------------------------------------------- part 3: Daemon.req refuses before sending
class FakeRun:
    def __init__(self):
        self.events = []

    def event(self, kind, **kv):
        self.events.append(dict(kv, kind=kind))


K.SOCK = os.path.join(work, "no-such-dir", "pulsard.sock")
K.expected = lambda: EX
fr = FakeRun()
d = K.Daemon(fr)
try:
    d.req(cmd="poke", dsp=4, addr=0xC40D, value=0)
    got = "sent"
except K.RequestRefused:
    got = "refused"
except OSError:
    got = "oserror"
check("daemon.refuse_before_send", got == "refused" and [e["kind"] for e in fr.events] == ["refused"], got)
fr2 = FakeRun()
try:
    K.Daemon(fr2).req(**dict(P))
    got = "sent"
except K.RequestRefused:
    got = "refused"
except OSError:
    got = "oserror (the guard let it through to the socket)"
check("daemon.one_poke_goes_out", got.startswith("oserror") and [e["kind"] for e in fr2.events] == ["request"], got)
K.expected = lambda: {"modules": {}}
fr3 = FakeRun()
try:
    K.Daemon(fr3).req(**dict(P))
    got = "sent"
except K.RequestRefused:
    got = "refused"
except OSError:
    got = "oserror"
check("daemon.no_plan", got == "refused", got)

# ---------------------------------------------------------------- part 4: request guard on logs
PX = {"m2": {"states": [{"module": "r11_nop20.dsp"}, {"module": None}]}}


def rq(**r):
    return {"kind": "request", "req": r}


CLEAN = [rq(cmd="status"), rq(cmd="save_project"), rq(cmd="load", file="r11_nop20.dsp", dsp=3, name="Lab r11_nop20"),
         {"kind": "reply", "req": "load", "rep": {"id": "n7", "ok": True}},
         rq(cmd="peek", dsp=3, addr=0xC40D, count=1), rq(**dict(P)), rq(cmd="peek", dsp=3, addr=0xC40D, count=1),
         rq(cmd="peek", dsp=0, sym="wclk"), rq(cmd="unload", id="n7"),
         {"kind": "refused", "req": dict(P, dsp=4), "error": "x"}]
check("guard.clean", G.request_problems(CLEAN, PX) == [], str(G.request_problems(CLEAN, PX))[:200])
LBAD = {"poke_dsp4": rq(**dict(P, dsp=4)), "poke_value": rq(**dict(P, value=1)), "poke_bool": rq(**dict(P, value=False)),
        "poke_addr": rq(**dict(P, addr=0xC40C)), "load_dsp4": rq(cmd="load", file="r11_nop20.dsp", dsp=4),
        "load_other": rq(cmd="load", file="x.dsp", dsp=3), "unload_foreign": rq(cmd="unload", id="n99"),
        "peek_dsp4": rq(cmd="peek", dsp=4, addr=0xC40D, count=1), "peek_word": rq(cmd="peek", dsp=3, addr=0xC40C, count=1),
        "set": rq(cmd="set", id="n7", value=1, **{"in": 0}), "connect": rq(cmd="connect", src="n7", out=0, dst="trace", **{"in": 0}),
        "set_many": rq(cmd="set_many", values=[]), "load_project": rq(cmd="load_project", project={}),
        "reset": rq(cmd="reset"), "export": rq(cmd="export", id="n7", out=0), "trace": rq(cmd="trace", **{"in": [0]})}
for k, r in LBAD.items():
    got = G.request_problems(CLEAN + [r], PX)
    check("guard." + k, len(got) == 1, str(got)[:160])


# ---------------------------------------------------------------- part 5: the clear loop
class Scripted:
    """peek returns the next word of `after` once a poke has been applied; pokes in `lost` (1-based) do nothing."""

    def __init__(self, before, after, lost=()):
        self.word, self.after, self.lost, self.pokes = before, after, set(lost), 0

    def req(self, **r):
        if r["cmd"] == "poke":
            K.request_guard(r, EX)
            self.pokes += 1
            if self.pokes not in self.lost:
                self.word = self.after
            return {"ok": True}
        return {"ok": True, "words": [{"value": self.word & 0xFFFFFFFF}]}


PL = {"reads": 3, "spacing_s": 0, "retries": 3}
s1 = Scripted(-400, -200)
check("clear.moves", K.m2_clear(s1, PL, 0, -400)[::2] == (1, True) and s1.pokes == 1)
s2 = Scripted(-400, -200, lost=(1,))
r2 = K.m2_clear(s2, PL, 0, -400)
check("clear.lost_once", (r2[0], r2[2]) == (2, True), str(r2))
s3 = Scripted(-400, -400)
r3 = K.m2_clear(s3, PL, 0, -400)
check("clear.never_moves", (r3[0], r3[2]) == (4, False) and s3.pokes == 4, str(r3))

# ---------------------------------------------------------------- part 6: the fit
for slope, icpt, extra in ((1.0, 5.0, 0.0), (0.5, 12.0, 1.0), (2.0, 0.0, 0.5)):
    base = -80
    vals = {}
    for s, m in M.STATES:
        h = M.header(s)
        if m == "r11_bset64.dsp":
            h += M.BSET_PAIRS * extra
        if m == "r11_rnd1.dsp":
            h += extra
        vals[s] = base - ((icpt + slope * h) if m else 0)
    vals["base1"] = vals["base0"]
    f = M.fit(vals)
    mods = f["residuals"]
    okf = abs(f["slope"] - slope) < 1e-9 and abs(f["intercept"] - icpt) < 1e-9 and \
        abs(f["bset_extra_cycles"] - extra) < 1e-9 and abs(f["rnd_cycles"] - (M.RND_EXTRA + extra)) < 1e-9 and \
        f["base_spread"] == 0 and all(abs(r[1]) < 1e-9 for r in mods)
    check("fit.s%.1f_i%.0f_b%.1f" % (slope, icpt, extra), okf, "slope %.4f, BIT SET %+.3f, RND32 %.2f, residuals %s" % (
        f["slope"], f["bset_extra_cycles"], f["rnd_cycles"], ["%+.1f" % r[1] for r in mods][:3]))
try:
    M.fit({"nop20": -100})
    check("fit.no_base", False)
except ValueError:
    check("fit.no_base", True)

# ---------------------------------------------------------------- part 7: builder stops on mutated inputs
model = open(os.path.join(here, "t3r11_model.py")).read()
mods = open(os.path.join(src, "modules.txt")).read()


def sub(text, old, new):
    if old not in text:
        raise SystemExit("guard setup: %r not found" % old)
    return text.replace(old, new, 1)


norestore = os.path.join(work, "norestore")
os.makedirs(norestore, exist_ok=True)
rs = open(os.path.join(src, "r11_rnd1.s17")).read()
# the restore stays (the module writer refuses a save word that is never read), then RND32 is set again: MODE1 leaks
open(os.path.join(norestore, "r11_rnd1.s17"), "w").write(sub(rs, GEN.RESTORE + GEN.EXIT,
                                                           GEN.RESTORE + GEN.BSET + GEN.NOP + GEN.EXIT))
write_priv = os.path.join(work, "writepriv")
os.makedirs(write_priv, exist_ok=True)
ns = open(os.path.join(src, "r11_nop20.s")).read()
open(os.path.join(write_priv, "r11_nop20.s"), "w").write(sub(sub(ns, ".EXTERN ret_sync;", ".EXTERN ret_sync, _priv;"),
                                                              GEN.NOP + GEN.NOP, "        R0 = 0x12345678;\n        DM(_priv) = R0;\n"))
open(os.path.join(write_priv, "r11_nop20.abi"), "w").write(open(os.path.join(src, "r11_rnd1.abi")).read().replace(
    "r11_rnd1", "r11_nop20").replace("mode1save 0xC3FF\n", "slot 0 s state i32 0xC3FE\n"))
CASES = [
    ("control", model, mods, "no kit written"),
    ("header", sub(model, '"r11_nop20.dsp": 20', '"r11_nop20.dsp": 21'), mods, "header syncCycles 20, t3r11_model 21"),
    ("no_restore", sub(model, '"r11_rnd1.dsp": 103', '"r11_rnd1.dsp": 105'), sub(mods, "src=integration/studio_kit/t3r11/r11_rnd1.s17",
                              "src=" + os.path.join(norestore, "r11_rnd1.s17")), "MODE1/settling"),
    ("writes_dm", sub(model, '"r11_nop20.dsp": 20', '"r11_nop20.dsp": 20'),
     sub(sub(mods, "src=integration/studio_kit/t3r11/r11_nop20.s", "src=" + os.path.join(write_priv, "r11_nop20.s")),
         "abi=integration/studio_kit/t3r11/r11_nop20.abi", "abi=" + os.path.join(write_priv, "r11_nop20.abi")), "writes DM"),
    ("no_judged", sub(model, "MOVE_MARGIN = 50", "MOVE_MARGIN = 500"), mods, "do not follow the plan"),
]
for name, m, ml, want in CASES:
    dd = os.path.join(work, name)
    os.makedirs(dd, exist_ok=True)
    open(os.path.join(dd, "t3r11_model.py"), "w").write(m)
    open(os.path.join(dd, "modules.txt"), "w").write(ml)
    env = dict(os.environ, LAB_KIT_TEST_MODEL_DIR=dd, LAB_KIT_TEST_MODULES=os.path.join(dd, "modules.txt"))
    p = subprocess.run([sys.executable, "-B", os.path.join(here, "build_kit.py"), root, labasm, encode, v10, fork,
                        os.path.join(dd, "out"), "--t3", v17, "t3r11"], env=env, capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip().splitlines()
    last = out[-1] if out else ""
    ok = (p.returncode == 3) if name == "control" else (p.returncode not in (0, 3))
    ok = ok and want in last and not os.path.exists(os.path.join(dd, "out", "sharc-lab-studio-kit-t3r11.tar.gz"))
    check("build." + name, ok, "rc %d: %s" % (p.returncode, last[:220]))
sys.exit(1 if fails else 0)
