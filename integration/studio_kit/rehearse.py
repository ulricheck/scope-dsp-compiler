"""Offline rehearsal of the studio kit (CTest integration.studio_kit.rehearsal[.negative]).

Usage: rehearse.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE FORK_TOOLS WORK [--corrupt|--nomove]
       rehearse.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE FORK_TOOLS WORK --t2b V11PROBE [--wrongmode]

--t2b rehearses the T2b kit: the mock runs modules on lab::v11 with MODE1 = 0 (finding R1), and preflight,
t0, mode1, t2, cleanup and collect must pass. --wrongmode runs the mock with MODE1 = 0x00010000 instead:
mode1 must fail on exactly the RND32 bit, and t2 must fail on every kernel that has rows where the modes
differ.

Builds the kit, unpacks it into WORK/run, writes the lab's synthetic OS stub as DSPDIR/puls2os3.21k,
starts mock_pulsard.py on a private socket and runs preflight, t0, t1, t2, cleanup and collect exactly
as the operator would (confirmation phrase supplied by SHARC_KIT_REHEARSAL). FORK_TOOLS is the read-only
clone of the owner's fork (D-032), used host-only by t0 as the "installed" loader. Expected: every step
passes; with --corrupt the mock flips one bit of every peeked output word and t2 must fail every kernel;
with --nomove outputs stay at their local word after connect and t2 must refuse to judge every kernel.
A kit with a cross-DSP plan (t3r7, D-052) also runs xdsp (phrase "sharc-lab-verification01 DSP3 DSP4"): the mock
transfers sync-block slots once per sample, so xdsp must pass and report the mock's lag of 2 samples and round trip
of 4 (DSP 3 -> DSP 4 -> DSP 3). Its preflight, t3 and xdsp check the pulsard behind the socket (SO_PEERCRED: the
mock's PID) through a fake /proc (WORK/proc: the mock's PID as pulsard.py from FORK_TOOLS, started now, and a
second pulsard listed as information). With --corrupt every module with judged rows must fail t3, and xdsp
must fail on the constant peeks without printing its success line. The set-tear
probe must report excess 0, or 2 per set when MOCK_TEAR=1 (the mock then tears every set, and every judged row must
still pass: they are steady-state rows). For t3r7
V11PROBE is the v16 probe, run with sz unknown at entry (MOCK_EXTRA=UNK=100000).
Round 8 (t3r8, D-053): V11PROBE is the v17 probe; the steps are preflight, t0, t3, rnd32, cleanup, collect. rnd32
loads the chain on DSP 3 and the mock runs it in load order, each module from the MODE1 the one before left: every
chain row and the trace must pass. With --corrupt (peeked words only) every module with judged rows must fail t3, and every rnd32 chain row must fail.
With --leak (MOCK_LEAK=1: the mock lets RND32 stay set after a module that sets it) t3 must pass (each module alone),
and rnd32 must fail every row on exactly the modules after a --contract 17 module whose words a missing restore
changes (the --contract 16 modules and the MODE1 read-back), naming the no-restore words, and fail its trace.
With --reorder (MOCK_REORDER=1: each load becomes the chain start, as if pulsard inserted it first) t3 must pass and
rnd32 must fail its _firstsync order check (review N2).
With --sigint (MOCK_SLOW=0.3: load and unload replies come late) t3 and rnd32 each run once uninterrupted (must pass;
its time T), then 10 times with Ctrl-C (once, or twice 0.2 s apart) at 3 % to 90 % of T. Every interrupted trial must
have been signalled before the step ended and must end with "aborted by Ctrl-C", a non-zero rc, RESULT FAIL (never
PASS) and DSP 3 empty (review S1, B1).
Round 9 (t3r9, async_in): the steps are preflight, t0, t3, async, cleanup, collect, with the mock's trace ring
(MOCK_RING=1). C1 (both modules, every batch traced whole, no torn word) and C3 (none lost) must pass. --corrupt: the
C1 before/after peeks and the three C3 count peeks must fail. --tear-async: C1 must report torn words, C3 must pass.
--drop (every 5th async set lost): all three C3 phases must fail, named "lost when paced". --coalesce (back-to-back
sets reach the module two at a time, MOCK_COALESCE=1): the two full-rate C3 phases must fail and be named ambiguous,
the paced phase must pass, C1 must pass. --sigint: as round 8, over t3 and async.
Round 10 (t3r10, output pairs, D-055): the steps are preflight, t0, pairs, cleanup, collect (MOCK_DMALLOC=1: same-DSP
wires read the writer's own words). Run A (default layout) must alternate, run B (pairs) must show only its own
output, and the request guard (t3r10_guards_lib.request_problems) must find nothing. --corrupt: MOCK_PAIRS_BREAK=1,
both runs must fail. --sigint: Ctrl-C at 10 points of the pairs step. --premise-abort (review S1): run A's
wiring premise fails and its writer's unload is refused; the step must stop before run B with "DSP3 not at baseline:
run restore" and RESULT FAIL, and load no run B module.
Round 11 (t3r11, M2, driver pin 53ea7cdb): the steps are preflight, t0, m2, cleanup, collect, with the mock's poke
(MOCK_POKE=1). m2 must pass, every request must pass t3r11_guards_lib.request_problems (the only write is the poke of
DSP 3 DM 0xC40D with 0), and t3r11_fit.py on the results must give the mock's 1 tick per header cycle and no extra
BIT SET cost. --lost-clear (every 2nd poke lost): m2 must still pass, with states that needed a second clear.
--corrupt (every poke lost): the judged states and the "no clear moved" check must fail. --bset-extra (the mock
charges one extra cycle per BIT SET MODE1): m2 must pass and the fit must show about +1 cycle per BIT SET. --nopoke
(a daemon without poke, as f13e583): preflight and m2 must fail, and m2 must send no poke and load nothing.
--sigint: Ctrl-C at 10 points of the m2 step. --stuck: the unload of r11_nop400 is refused, so DSP 3 never gets back to
its baseline: the step must stop right after that state ("DSP3 not back to baseline after state nop400: abort before
nop200, ..."), RESULT FAIL, with no later load and no later poke.
"""
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time

root, labasm, encode, probe, fork, work = sys.argv[1:7]
corrupt = "--corrupt" in sys.argv
nomove = "--nomove" in sys.argv
t2b = sys.argv[sys.argv.index("--t2b") + 1] if "--t2b" in sys.argv else None
t3 = sys.argv[sys.argv.index("--t3") + 1] if "--t3" in sys.argv else None
t3dir = sys.argv[sys.argv.index("--t3") + 2] if t3 and len(sys.argv) > sys.argv.index("--t3") + 2 else "t3"
wrongmode = "--wrongmode" in sys.argv
leak = "--leak" in sys.argv
sigint = "--sigint" in sys.argv
reorder = "--reorder" in sys.argv
tear_async = "--tear-async" in sys.argv
drop = "--drop" in sys.argv
coalesce = "--coalesce" in sys.argv
premise_abort = "--premise-abort" in sys.argv
lost_clear = "--lost-clear" in sys.argv
bset_extra = "--bset-extra" in sys.argv
nopoke = "--nopoke" in sys.argv
stuck = "--stuck" in sys.argv
if not fork or not os.path.exists(os.path.join(fork, "pulsar_modules.py")):
    print("SKIP: LAB_SNDPULSAR_FORK_DIR (read-only clone of the owner's fork, tools/) not set")
    sys.exit(77)
if os.path.exists(os.path.join(fork, "__pycache__")):
    print("FAIL: %s/__pycache__ exists before the rehearsal; remove it (the tools directory must stay read-only)" % fork)
    sys.exit(1)
shutil.rmtree(work, ignore_errors=True)
os.makedirs(os.path.join(work, "dspdir"))
here = os.path.dirname(os.path.abspath(__file__))
kitname = "sharc-lab-studio-kit-t2b" if t2b else ("sharc-lab-studio-kit-" + t3dir) if t3 else "sharc-lab-studio-kit"
subprocess.run([sys.executable, "-B", os.path.join(here, "build_kit.py"), root, labasm, encode, probe, fork,
                os.path.join(work, "build")] + (["--t2b", t2b] if t2b else ["--t3", t3, t3dir] if t3 else []), check=True)
with tarfile.open(os.path.join(work, "build", kitname + ".tar.gz")) as t:
    t.extractall(os.path.join(work, "run"), filter="data")
kit = os.path.join(work, "run", kitname)
sys.path.insert(0, os.path.join(root, "module/loader"))
import upstream_harness  # noqa: E402  (writes the lab's own synthetic OS stub, no upstream code)
dspdir = os.path.join(work, "dspdir")
upstream_harness.build_os_stub(os.path.join(dspdir, "puls2os3.21k"))
upstream_harness.build_os_stub(os.path.join(dspdir, "puls2os4.21k"))  # t0 dry-links t7_rd on DSP 4 (t3r7)
fproc = os.path.join(work, "proc")  # filled in once the mock runs (fake_proc below)


def fake_proc(mock_pid):
    """A fake /proc for the running-driver check (D-052, B1). The kit takes the PID behind its socket (SO_PEERCRED),
    which here is the mock's own PID, so the mock's entry claims `python3 -I FORK/pulsard.py` started now (btime now,
    starttime 0: after the checkout's files). A second pulsard (another card's, as on STUDIOPC) has the lower PID and
    tools that differ from the pin (WORK/scope-tools, pulsar_loader.py without set_both), so a check that took the
    first pulsard instead of the socket's would fail the rehearsal. It is listed as information only.
    studio_kit.py honours SHARC_KIT_PROC only against the mock daemon."""
    os.makedirs(fproc)
    with open(os.path.join(fproc, "stat"), "w") as f:
        f.write("cpu  0 0 0 0\nbtime %d\n" % int(time.time() + 1))
    scope = os.path.join(work, "scope-tools")
    shutil.copytree(fork, scope, ignore=shutil.ignore_patterns("__pycache__"))
    pl = os.path.join(scope, "pulsar_loader.py")
    with open(pl) as f:
        text = f.read()
    with open(pl, "w") as f:
        f.write(text.replace("def set_both(", "def set_two("))
    other = max(1, mock_pid - 1)
    for pid, tools, extra in ((other, scope, [b"--socket", b"/run/pulsard-scope.sock"]),
                              (mock_pid, os.path.abspath(fork), [b"--resource", b"mock"])):
        os.makedirs(os.path.join(fproc, str(pid)))
        with open(os.path.join(fproc, str(pid), "cmdline"), "wb") as f:
            f.write(b"\0".join([b"python3", b"-I", os.path.join(tools, "pulsard.py").encode()] + extra + [b""]))
        with open(os.path.join(fproc, str(pid), "stat"), "w") as f:
            f.write("%d (python3) S 1 %d %d 0 -1 4194560 0 0 0 0 0 0 0 0 20 0 1 0 0 0 0\n" % (pid, pid, pid))


import tempfile  # noqa: E402
sockdir = tempfile.mkdtemp(prefix="labkit")  # AF_UNIX paths are limited to 108 bytes
sock = os.path.join(sockdir, "pulsard.sock")
env = dict(os.environ, PULSARD_SOCKET=sock, SHARC_KIT_REHEARSAL="1", SHARC_KIT_CONFIRM="sharc-lab-verification01 DSP3",
           SHARC_KIT_CONFIRM_X="sharc-lab-verification01 DSP3 DSP4", SHARC_KIT_PROC=fproc,
           MOCK_CORRUPT="1" if corrupt else "0", MOCK_NOMOVE="1" if nomove else "0")
if t2b:
    env["MOCK_MODE1"] = "00010000" if wrongmode else "00000000"
if t3:
    env["MOCK_MODE1"], env["MOCK_TOLERANT"] = "000014fc", "1"
xdsp = t3 and t3dir == "t3r7"
r8 = t3 and t3dir == "t3r8"
r9 = t3 and t3dir == "t3r9"
r10 = t3 and t3dir == "t3r10"
r11 = t3 and t3dir == "t3r11"
# the lab loader's slot model of the kit's driver pin (build_kit.DRIVER; round 11's 53ea7cdb links as f13e583)
env["MOCK_DRIVER"] = "f13e583" if xdsp or r8 or r9 or r10 or r11 else "739a2a6"
if xdsp or r8 or r9 or r10 or r11:
    env["MOCK_EXTRA"] = "UNK=100000"
env["MOCK_LEAK"] = "1" if leak else "0"
env["MOCK_REORDER"] = "1" if reorder else "0"
env["MOCK_VSLOTS"] = "1" if r8 or r9 or r10 else "0"
env["MOCK_RING"] = "1" if r9 or r10 else "0"
env["MOCK_DMALLOC"] = "1" if r10 else "0"
if r10:
    env["MOCK_TOLERANT"] = "0"  # a module that stops must be an error here (no T3 rows outside a contract)
if r10 and premise_abort:  # review S1: run A's premise fails and its writer cannot be unloaded
    env["MOCK_PREMISE_BREAK"], env["MOCK_REFUSE_UNLOAD"] = "1", "r10_kout3.dsp"
if r10 and corrupt:  # round 10 negative control: break the alternation pattern, not the peeked words
    env["MOCK_CORRUPT"], env["MOCK_PAIRS_BREAK"] = "0", "1"
if r11:  # round 11: poke, and its negative controls
    env["MOCK_TOLERANT"], env["MOCK_POKE"] = "0", "1"
    env["MOCK_LOST_CLEAR"] = "1" if corrupt else "2" if lost_clear else "0"
    env["MOCK_CORRUPT"] = "0"
    env["MOCK_BSET_EXTRA"] = "1" if bset_extra else "0"
    env["MOCK_NOPOKE"] = "1" if nopoke else "0"
    if stuck:
        env["MOCK_REFUSE_UNLOAD"] = "r11_nop400.dsp"
    env["MOCK_TC_JITTER"] = "0" if sigint else "8"  # the same retries in every sigint trial: the same duration
env["MOCK_TEAR_ASYNC"] = "1" if tear_async else "0"
if drop:
    env["MOCK_DROP"] = "5"
env["MOCK_COALESCE"] = "1" if coalesce else "0"
if sigint:
    env["MOCK_SLOW"] = "0.3"
mock = subprocess.Popen([sys.executable, "-B", os.path.join(here, "mock_pulsard.py"), root, t2b or t3 or probe, sock, dspdir,
                         os.path.join(work, "mock")], env=env, stdout=subprocess.PIPE, text=True)
try:
    assert mock.stdout.readline().startswith("mock pulsard ready")
    fake_proc(mock.pid)
    rc = {}
    outs = {}
    steps = (("preflight", []), ("t0", []), ("t1", ["--wait", "0.2"]), ("t2", ["--settle", "0"]), ("cleanup", []), ("collect", []))
    if t2b:
        steps = (("preflight", []), ("t0", []), ("mode1", ["--settle", "0"]), ("t2", ["--settle", "0"]), ("cleanup", []), ("collect", []))
    if t3:
        steps = (("preflight", []), ("t0", []), ("t3", ["--settle", "0"]), ("cleanup", []), ("collect", []))
    if xdsp:
        steps = (("preflight", []), ("t0", []), ("t3", ["--settle", "0"]), ("xdsp", ["--settle", "0", "--window", "0"]),
                 ("cleanup", []), ("collect", []))
    if r8:
        steps = (("preflight", []), ("t0", []), ("t3", ["--settle", "0"]), ("rnd32", ["--settle", "0", "--window", "0"]),
                 ("cleanup", []), ("collect", []))
    if r9:
        steps = (("preflight", []), ("t0", []), ("t3", ["--settle", "0"]), ("async", ["--settle", "0"]),
                 ("cleanup", []), ("collect", []))
    if r10:
        steps = (("preflight", []), ("t0", []), ("pairs", ["--settle", "0", "--pairs-samples", "300"]),
                 ("cleanup", []), ("collect", []))
    if r11:
        steps = (("preflight", []), ("t0", []), ("m2", ["--settle", "0.02", "--m2-wait", "0.01"]),
                 ("cleanup", []), ("collect", []))
    if sigint:
        steps = (("preflight", []), ("t0", []))
    for step, extra in steps:
        a = [sys.executable, "-B", os.path.join(kit, "studio_kit.py"), step, "--dsp-dir", dspdir]
        if step in ("preflight", "t0", "t1", "t2", "t3", "mode1", "xdsp", "rnd32", "async", "pairs", "m2"):
            a += ["--tools", fork]
        if step == "collect":
            a = a[:4]
        p = subprocess.run(a + extra, cwd=kit, env=env, capture_output=True, text=True)
        rc[step], outs[step] = p.returncode, p.stdout + p.stderr
        print("== %s rc %d\n%s" % (step, p.returncode, "\n".join(outs[step].splitlines()[-25:])))
    if sigint:  # review S1: Ctrl-C (once, or twice: the second during cleanup) at many points of t3 and rnd32
        import json as _j
        import signal as _s
        import socket as _so

        def dsp3_modules():
            with _so.socket(_so.AF_UNIX, _so.SOCK_STREAM) as c:
                c.connect(sock)
                c.sendall(b'{"cmd": "status"}\n')
                buf = b""
                while not buf.endswith(b"\n"):
                    buf += c.recv(65536)
            return next(d for d in _j.loads(buf)["dsps"] if d["dsp"] == 3)["modules"]
        trials = []
        sig_steps = ("m2",) if r11 else ("pairs",) if r10 else ("t3", "async") if r9 else ("t3", "rnd32")
        for step in sig_steps:
            a = [sys.executable, "-B", os.path.join(kit, "studio_kit.py"), step, "--dsp-dir", dspdir, "--tools",
                 fork, "--settle", "0", "--window", "0", "--pairs-samples", "300"]
            t0_ = time.time()
            p = subprocess.run(a, cwd=kit, env=env, capture_output=True, text=True)
            full = time.time() - t0_
            base_ok = p.returncode == 0 and re.search(r"^RESULT PASS", p.stdout, re.M) and dsp3_modules() == 0
            print("sigint %s uninterrupted: rc %d in %.1f s" % (step, p.returncode, full))
            trials.append((step, "uninterrupted", False, True, bool(base_ok)))
            for frac in (0.03, 0.2, 0.45, 0.7, 0.9):  # Ctrl-C always before the step's normal end
                for twice in (False, True):
                    delay = max(frac * full, 0.6)  # after the kit has started its run (results directory)
                    p = subprocess.Popen(a, cwd=kit, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                    time.sleep(delay)
                    landed = p.poll() is None
                    p.send_signal(_s.SIGINT)
                    if twice:
                        time.sleep(0.2)
                        if p.poll() is None:
                            p.send_signal(_s.SIGINT)
                    out = p.communicate(timeout=300)[0]
                    left = dsp3_modules()
                    res = re.findall(r"^(?:FAIL )?RESULT (PASS|FAIL)", out, re.M)
                    ctrl = "aborted by Ctrl-C" in out
                    ok = landed and p.returncode != 0 and ctrl and res == ["FAIL"] and left == 0
                    trials.append((step, delay, twice, landed, ok))
                    print("sigint %s at %.1f s%s: %s, rc %d, DSP3 modules after %d, RESULT %s, Ctrl-C noted %s: %s" % (
                        step, delay, " twice" if twice else "", "landed" if landed else "AFTER THE END", p.returncode,
                        left, res, ctrl, "ok" if ok else "BAD"))
                    if not ok:
                        print("\n".join(out.splitlines()[-30:]))
        p = subprocess.run([sys.executable, "-B", os.path.join(kit, "studio_kit.py"), "cleanup", "--dsp-dir", dspdir],
                           cwd=kit, env=env, capture_output=True, text=True)
        rc["cleanup"], outs["cleanup"] = p.returncode, p.stdout + p.stderr
finally:
    mock.terminate()
    mock.wait()
    shutil.rmtree(sockdir, ignore_errors=True)
if os.path.exists(os.path.join(fork, "__pycache__")):
    print("FAIL the kit wrote bytecode into the snd-pulsar tools directory", fork)
    sys.exit(1)
left = [f for f in os.listdir(dspdir) if f.endswith(".dsp")]
if left:
    print("FAIL cleanup left", left)
    sys.exit(1)
if t2b and wrongmode:
    flagged = re.findall(r"^FAIL +(\w+) \(bit (\d+)\)", outs["mode1"], re.M)
    bad = set(re.findall(r"^FAIL (lab_\w+\.dsp) ", outs["t2"], re.M))
    import json as _j
    ex = _j.load(open(os.path.join(kit, "expected.json")))
    need = {m for m, rows in ex["t2"].items() if any("modes differ" in r["source"] for r in rows)}
    ok = rc["mode1"] != 0 and flagged == [("RND32", "16")] and rc["t2"] != 0 and need <= bad and rc["t0"] == 0
    print("wrong-mode control: mode1 flagged %s; t2 failed %d kernels, %d have mode-separating rows (all caught: %s)"
          % (flagged, len(bad), len(need), need <= bad))
    sys.exit(0 if ok else 1)
if nomove:
    bad = set(re.findall(r"^FAIL (lab_\w+\.dsp): outputs not moved", outs["t2"], re.M))
    judged = re.findall(r"^lab_\w+\.dsp: \d+/\d+ rows", outs["t2"], re.M)
    ok = rc["t2"] != 0 and len(bad) == 17 and not judged
    print("negative control (outputs not moved): %d/17 kernels refused, %d judged" % (len(bad), len(judged)))
    sys.exit(0 if ok else 1)
if sigint:
    bad = [t for t in trials if not t[4]]
    print("sigint control: %d trials (%d uninterrupted), %d landed before the end, %d bad" % (
        len(trials), len(sig_steps), sum(1 for t in trials if t[3]), len(bad)))
    sys.exit(0 if not bad and len(trials) == 11 * len(sig_steps) and rc["cleanup"] == 0 else 1)
if reorder:
    okf = re.search(r"^FAIL _firstsync .* CHANGED .* NOT shown$", outs["rnd32"], re.M)
    ok = rc["t3"] == 0 and rc["rnd32"] != 0 and bool(okf)
    print("reorder control: t3 rc %d, rnd32 rc %d, order check failed: %s" % (rc["t3"], rc["rnd32"], bool(okf)))
    sys.exit(0 if ok else 1)
if leak:
    import json as _j
    ex = _j.load(open(os.path.join(kit, "expected.json")))
    c = ex["chain"]
    need = {(r["tag"], n) for r in c["rows"] for n in c["order"] if r["leak"][n] != r["out"][n]}
    named = set(re.findall(r"^FAIL rnd32 (\w+) (\S+\.dsp): got .* = the words without a MODE1 restore", outs["rnd32"], re.M))
    other = re.findall(r"^FAIL rnd32 \w+ \S+\.dsp: got (?!.* = the words without)", outs["rnd32"], re.M)
    okt = re.search(r"^FAIL rnd32 trace: channel", outs["rnd32"], re.M)
    ok = rc["t3"] == 0 and rc["rnd32"] != 0 and named == need and not other and bool(okt) and need
    print("leak control: t3 rc %d; rnd32 named the no-restore words on %d/%d (row, module) pairs, %d other failures, "
          "trace flagged %s" % (rc["t3"], len(named & need), len(need), len(other), bool(okt)))
    sys.exit(0 if ok else 1)
if r9 and tear_async:
    # every async set first shows one half-new word: each C1 output channel must report foreign (torn) words; C3's MIDI
    # words differ only in their high half (a half mix is the old word), so C3 must still pass
    torn = re.findall(r"^FAIL (c1f?) (\S+\.dsp): \d+ words per async pad .*?, (\d+) foreign", outs["async"], re.M)
    okc3 = re.search(r"^c3 \S+: \d+ MIDI messages set .*none lost", outs["async"], re.M)
    ok = rc["t3"] == 0 and rc["async"] != 0 and {t[0] for t in torn} == {"c1", "c1f"} and all(int(t[2]) > 0 for t in torn) \
        and bool(okc3)
    print("tear control: C1 checks with torn words %s, C3 still passes %s" % (torn, bool(okc3)))
    sys.exit(0 if ok else 1)
if r9 and drop:
    # every 5th async set is answered but never written: C3's peeked count must show the lost messages
    lost = re.findall(r"^FAIL c3 \S+ div \d+ \([^)]*\): after \d+ clock messages ticks", outs["async"], re.M)
    okp = re.search(r"^FAIL c3 \S+: \d+ MIDI messages set .*; lost when paced: the pad or the kernel", outs["async"], re.M)
    ok = rc["async"] != 0 and len(lost) == 3 and bool(okp)
    print("drop control: C3 phases with a wrong count %d of 3, named lost when paced %s" % (len(lost), bool(okp)))
    sys.exit(0 if ok else 1)
if r9 and coalesce:
    # back-to-back sets reach midiclk two at a time (bit 31 toggled twice in one sample): the full-rate phases must fail
    # and be named ambiguous, the paced phase must pass; C1 still passes (two different pads, or a skipped word)
    full = re.findall(r"^FAIL c3 \S+ div \d+ \(full rate\): after \d+ clock messages", outs["async"], re.M)
    paced = re.findall(r"^c3 \S+ div \d+ \(paced[^)]*\): after \d+ clock messages", outs["async"], re.M)
    amb = re.search(r"^FAIL c3 \S+: \d+ MIDI messages set .*; lost at full rate, none when paced: ambiguous", outs["async"], re.M)
    c1 = re.findall(r"^(c1f?) \S+\.dsp: \d+ words per async pad", outs["async"], re.M)
    ok = rc["t3"] == 0 and rc["async"] != 0 and len(full) == 2 and len(paced) == 1 and bool(amb) and \
        sorted(c1) == ["c1", "c1f"] and not re.search(r"^FAIL c1", outs["async"], re.M)
    print("coalesce control: full-rate phases failed %d of 2, paced passed %d of 1, named ambiguous %s, C1 passed %s" % (
        len(full), len(paced), bool(amb), sorted(c1)))
    sys.exit(0 if ok else 1)
if r11 and stuck:
    import glob
    import json as _j
    log = sorted(glob.glob(os.path.join(kit, "results", "m2-*", "log.jsonl")))[-1]
    ev = list(map(_j.loads, open(log)))
    loads = [e["req"]["file"] for e in ev if e["kind"] == "request" and e["req"]["cmd"] == "load"]
    last_load = max(i for i, e in enumerate(ev) if e["kind"] == "request" and e["req"]["cmd"] == "load")
    state_end = [i for i, e in enumerate(ev) if e["kind"] == "m2_state" and e["state"] == "nop400"]
    late_poke = [i for i, e in enumerate(ev) if e["kind"] == "request" and e["req"]["cmd"] == "poke" and state_end and
                 i > state_end[0]]
    out = outs["m2"]
    ok = rc["m2"] != 0 and loads == ["r11_nop400.dsp"] and last_load < state_end[0] and not late_poke and \
        "DSP3 not back to baseline after state nop400: abort before nop200" in out and \
        re.search(r"^(FAIL )?RESULT FAIL", out, re.M) is not None
    print("stuck control: loads %s, pokes after the stuck state %d, abort line %s" % (
        loads, len(late_poke), "abort before nop200" in out))
    sys.exit(0 if ok else 1)
if r11 and (corrupt or nopoke):
    import glob
    import json as _j
    log = sorted(glob.glob(os.path.join(kit, "results", "m2-*", "log.jsonl")))[-1]
    reqs = [e["req"] for e in map(_j.loads, open(log)) if e["kind"] == "request"]
    out = outs["m2"]
    if nopoke:
        # a daemon without poke (f13e583): preflight names it, m2 refuses before the confirmation, nothing is sent
        ok = rc["preflight"] != 0 and "m2 refuses" in outs["preflight"] and rc["m2"] != 0 and "m2 not run" in out \
            and not any(r["cmd"] in ("poke", "load") for r in reqs)
        print("nopoke control: preflight rc %d, m2 rc %d, pokes sent %d, loads %d" % (
            rc["preflight"], rc["m2"], sum(r["cmd"] == "poke" for r in reqs), sum(r["cmd"] == "load" for r in reqs)))
    else:
        # every poke lost: each judged state must fail, and the step must say no clear moved the word
        sys.path.insert(0, here)
        import t3r11_model as M11
        failed = re.findall(r"^FAIL m2 (\w+): the word did not move towards 0 after (\d+) clears", out, re.M)
        ok = rc["m2"] != 0 and [f[0] for f in failed] == M11.judged_states() and all(f[1] == "4" for f in failed) and \
            "poke has no visible effect" in out
        print("negative control m2 (every clear lost): judged states failed %s, no-effect line %s" % (
            failed, "poke has no visible effect" in out))
    sys.exit(0 if ok else 1)
if r10 and premise_abort:
    # the step must stop before run B: DSP3 not at baseline, RESULT FAIL, and no run B module loaded
    import glob
    import json as _j
    log = sorted(glob.glob(os.path.join(kit, "results", "pairs-*", "log.jsonl")))[-1]
    loads = [e["req"]["file"] for e in map(_j.loads, open(log)) if e["kind"] == "request" and e["req"]["cmd"] == "load"]
    out = outs["pairs"]
    ok = rc["pairs"] != 0 and "DSP3 not at baseline: run restore" in out and "abort before run B" in out and \
        re.search(r"^(FAIL )?RESULT FAIL", out, re.M) is not None and \
        loads == ["r10_kread_before.dsp", "r10_kout3.dsp", "r10_kread_after.dsp"] and "pairs B" not in out
    print("premise_abort control: loads %s, abort before run B %s, RESULT FAIL %s" % (
        loads, "abort before run B" in out, bool(re.search(r"RESULT FAIL", out))))
    sys.exit(0 if ok else 1)
if r10 and corrupt:
    # the mock's same-DSP wires read the writer's I7 = 0 word in both samples: no run may pass its judgement
    judged = re.findall(r"^(FAIL )?pairs ([AB]) \((default|pairs) layout\): (\d+) samples traced", outs["pairs"], re.M)
    ok = rc["pairs"] != 0 and len(judged) == 2 and all(j[0] for j in judged)
    print("negative control pairs: runs judged %s, every one failed %s" % ([j[1] for j in judged], ok))
    sys.exit(0 if ok else 1)
if corrupt and t3:
    # every peeked output word has bit 0 flipped: each module with judged rows must fail t3, the tear and the
    # cross-DSP constant peeks must show it, and xdsp must not print its success line
    import json as _j
    ex = _j.load(open(os.path.join(kit, "expected.json")))
    need = {m for m, rows in ex["t2"].items() if any(r["out"] is not None for r in rows)}
    bad = set(re.findall(r"^FAIL (\w+\.dsp)", outs["t3"], re.M))
    ok = rc["t3"] != 0 and need <= bad and rc["t0"] == 0
    if r9:
        # peeked words are corrupt (traces are not): the C1 before/after peeks and the C3 count peeks must fail
        okr = rc["async"] != 0 and len(re.findall(r"^FAIL c1f? \S+: (?:before|after) the sets", outs["async"], re.M)) == 4 \
            and len(re.findall(r"^FAIL c3 \S+ div \d+ \([^)]*\): after \d+ clock messages", outs["async"], re.M)) == 3
        print("negative control async: every C1 and C3 peek failed: %s" % bool(okr))
        ok = ok and bool(okr)
    if r8:
        # the mock corrupts peeked words only (not traces): every chain row must fail
        okr = rc["rnd32"] != 0 and re.search(r"^rnd32: 0/(\d+) chain rows equal", outs["rnd32"], re.M)
        print("negative control rnd32: every chain row failed: %s" % bool(okr))
        ok = ok and bool(okr)
    if xdsp:
        okx = rc["xdsp"] != 0 and re.search(r"^FAIL constant 0x[0-9a-f]+: .*DIFFERENT", outs["xdsp"], re.M) and \
            not re.search(r"^xdsp: \d+ samples traced", outs["xdsp"], re.M)
        print("negative control xdsp: constant peek flagged and no success line: %s" % bool(okx))
        ok = ok and bool(okx)
    print("negative control: %d/%d modules with judged rows detected" % (len(need & bad), len(need)))
    sys.exit(0 if ok else 1)
if corrupt:
    bad = set(re.findall(r"^FAIL (lab_\w+\.dsp) ", outs["t2"], re.M))
    n = len(re.findall(r"^lab_\w+\.dsp: \d+/\d+ rows", outs["t2"], re.M))
    ok = rc["t2"] != 0 and n == 17 and len(bad) == 17 and all(rc[s] == 0 for s in ("t0", "t1"))
    print("negative control: %d/%d kernels detected" % (len(bad), n))
    sys.exit(0 if ok else 1)
# preflight fails by design offline only on facts a mock cannot supply; everything else must pass
pre_fail = [l for l in outs["preflight"].splitlines() if l.startswith("FAIL")]
if any(rc[s] for s in rc if s != "preflight") or pre_fail:
    print("FAIL rehearsal", rc, pre_fail)
    sys.exit(1)
if r11:
    import glob
    import json as _j
    ex = _j.load(open(os.path.join(kit, "expected.json")))
    out = outs["m2"]
    states = re.findall(r"^M2 \(D-055; values record only, meaning HYP\) (\w+) \(.*; moved towards 0: (yes|no) \((judged|not judged)", out, re.M)
    sm = re.search(r"^m2: (\d+) of (\d+) states measured; judged states moved towards 0 after the clear: (\d+) of (\d+); "
                   r"clears sent (\d+) \((\d+) states needed more than one\)", out, re.M)
    if [x[0] for x in states] != [st["name"] for st in ex["m2"]["states"]] or not sm or sm.group(1) != sm.group(2) or \
            sm.group(3) != sm.group(4) or "RESULT PASS" not in out:
        print("FAIL m2 rehearsal: every state measured, every judged state moved", states, sm and sm.groups())
        sys.exit(1)
    if lost_clear and int(sm.group(6)) == 0:
        print("FAIL m2 lost-clear rehearsal: no state needed a second clear")
        sys.exit(1)
    if "running driver: pulsard pid %d behind " % mock.pid not in outs["preflight"] or "53ea7cd" not in outs["preflight"]:
        print("FAIL rehearsal: preflight did not check the (fake) running pulsard against the 53ea7cdb pin")
        sys.exit(1)
    log = sorted(glob.glob(os.path.join(kit, "results", "m2-*", "log.jsonl")))[-1]
    sys.path.insert(0, here)
    import t3r11_guards_lib as G
    events = [_j.loads(x) for x in open(log)]
    bad = G.request_problems(events, ex)
    pokes = [e["req"] for e in events if e["kind"] == "request" and e["req"]["cmd"] == "poke"]
    if bad or not pokes or any(r != G.POKE for r in pokes):
        print("FAIL m2 request guard: %s; pokes %s" % (bad[:4], pokes[:2]))
        sys.exit(1)
    fit = subprocess.run([sys.executable, "-B", "-I", os.path.join(here, "t3r11_fit.py"),
                          os.path.dirname(log), "--json"], capture_output=True, text=True)
    f = _j.loads(fit.stdout) if fit.returncode == 0 else {}
    want_b = 1.0 if bset_extra else 0.0
    if not f or not 0.95 <= f["slope"] <= 1.05 or abs(f["bset_extra_cycles"] - want_b) > 0.2 or \
            abs(f["rnd_cycles"] - (4 + want_b)) > 12:
        print("FAIL m2 fit on the mock: %s %s" % ({k: f.get(k) for k in ("slope", "bset_extra_cycles", "rnd_cycles")},
                                                   fit.stderr[-300:]))
        sys.exit(1)
    print("m2: %s states, %s pokes (all dsp 3, 0xC40D, 0), %s states needed more than one; fit slope %.3f ticks per "
          "cycle, BIT SET %+.2f cycles, RND32 sequence %.1f cycles (mock)" % (
              sm.group(1), len(pokes), sm.group(6), f["slope"], f["bset_extra_cycles"], f["rnd_cycles"]))
    print("PASS rehearsal: preflight, t0, m2, cleanup, collect")
    sys.exit(0)
if r10:
    import glob
    import json as _j
    ex = _j.load(open(os.path.join(kit, "expected.json")))
    judged = re.findall(r"^pairs ([AB]) \((default|pairs) layout\): (\d+) samples traced; (.*)$", outs["pairs"], re.M)
    if [j[:2] for j in judged] != [("A", "default"), ("B", "pairs")] or any(int(j[2]) < 300 for j in judged) or \
            "RESULT PASS" not in outs["pairs"] or "NOT" in outs["pairs"]:
        print("FAIL pairs rehearsal: run A (alternates) and run B (own output only) must pass", judged)
        sys.exit(1)
    if "running driver: pulsard pid %d behind " % mock.pid not in outs["preflight"]:
        print("FAIL rehearsal: preflight did not check the (fake) running pulsard")
        sys.exit(1)
    # request guard: the pairs step writes nothing but kout3's d (pad 0), wires kout3's plan pad only (never a _w2
    # pad), and uses no other writing command (set_many, set_param, load_project, reset, export, load_device ...)
    log = sorted(glob.glob(os.path.join(kit, "results", "pairs-*", "log.jsonl")))[-1]
    sys.path.insert(0, here)
    import t3r10_guards_lib as G
    bad = G.request_problems([_j.loads(x) for x in open(log)], ex)
    if bad:
        print("FAIL pairs request guard: %s" % bad[:4])
        sys.exit(1)
    print("pairs: %s; request guard: only kout3's d set, only the plan's pads wired (mock)" % [
        "%s %s %s samples" % j[:3] for j in judged])
    print("PASS rehearsal: preflight, t0, pairs (2 runs), cleanup, collect")
    sys.exit(0)
if t3:
    import json as _j
    ex = _j.load(open(os.path.join(kit, "expected.json")))
    nrec = sum(r["out"] is None for rows in ex["t2"].values() for r in rows)
    nj = sum(r["out"] is not None for rows in ex["t2"].values() for r in rows)
    seen = len(re.findall(r": RECORD in ", outs["t3"]))
    eq = sum(int(a) for a, b in re.findall(r"\.dsp: (\d+)/(\d+) (?:judged )?rows equal", outs["t3"]))
    print("t3: %d judged rows equal of %d, %d recorded of %d" % (eq, nj, seen, nrec))
    if seen != nrec or eq != nj:
        sys.exit(1)
    if "tear" in ex:
        m = re.search(r"^tear \S+: RECORD (\d+) sets, (\d+) input changes .*? excess (-?\d+)", outs["t3"], re.M)
        want = 2 * len(ex["tear"]["values"]) if os.environ.get("MOCK_TEAR") == "1" else 0
        if not m or int(m.group(3)) != want:
            print("FAIL tear probe: expected excess %d (MOCK_TEAR=%s), got %s" % (want, os.environ.get("MOCK_TEAR"),
                                                                            m.groups() if m else None))
            sys.exit(1)
        print("tear: %s sets, %s changes, excess %s (mock%s)" % (m.groups() + (" with torn sets" if want else "",)))
    if xdsp:
        m = re.search(r"^xdsp: (\d+) samples traced, .* latency (\d+) samples .* round trip (\d+) samples",
                      outs["xdsp"], re.M)
        if not m or m.group(2) != "2" or m.group(3) != "4" or "RESULT PASS" not in outs["xdsp"]:
            print("FAIL xdsp rehearsal: expected PASS with the mock's lag of 2 samples and round trip of 4")
            sys.exit(1)
        if "running driver: pulsard pid %d behind " % mock.pid not in outs["preflight"] or \
                "note: another pulsard runs" not in outs["preflight"]:
            print("FAIL rehearsal: preflight did not check the (fake) running pulsard")
            sys.exit(1)
        print("xdsp: %s samples, latency %s, round trip %s (mock)" % m.groups())
    if r8:
        m = re.search(r"^rnd32: (\d+)/(\d+) chain rows equal", outs["rnd32"], re.M)
        mt = re.search(r"^rnd32 trace: (\d+) samples, every output equal in every sample", outs["rnd32"], re.M)
        if not m or m.group(1) != m.group(2) or int(m.group(2)) != len(ex["chain"]["rows"]) or not mt or \
                "RESULT PASS" not in outs["rnd32"]:
            print("FAIL rnd32 rehearsal: every chain row and the trace must pass")
            sys.exit(1)
        if "running driver: pulsard pid %d behind " % mock.pid not in outs["preflight"]:
            print("FAIL rehearsal: preflight did not check the (fake) running pulsard")
            sys.exit(1)
        print("rnd32: %s/%s chain rows, %s traced samples (mock)" % (m.group(1), m.group(2), mt.group(1)))
    if r9:
        m1 = re.findall(r"^(c1f?) (\S+\.dsp): (\d+) words per async pad in (\d+) batches .*?; (\d+) output samples traced "
                        r"\((\d+) of (\d+) batches traced whole\), 0 foreign \(torn\) words, 0 times", outs["async"], re.M)
        m3 = re.search(r"^c3 \S+: (\d+) MIDI messages set .*none lost in the peeks and the traces", outs["async"], re.M)
        if {x[0] for x in m1} != {"c1", "c1f"} or any(x[5] != x[6] for x in m1) or not m3 or "RESULT PASS" not in outs["async"]:
            print("FAIL async rehearsal: C1 (both modules, every batch covered, no torn word) and C3 must pass", m1)
            sys.exit(1)
        if "running driver: pulsard pid %d behind " % mock.pid not in outs["preflight"]:
            print("FAIL rehearsal: preflight did not check the (fake) running pulsard")
            sys.exit(1)
        print("async: %s; c3 %s MIDI messages (mock)" % (["%s %s samples" % (x[0], x[4]) for x in m1], m3.group(1)))
        # M1 (D-055): record only, read only. Every request between m1_begin and m1_end must be a peek of DSP 3 DM
        # 0xC40D; t3 and async each record the baseline and one state per module load; no M1 line is a failure
        import glob
        import json as _j
        for step, want in (("t3", 1 + len(ex["t2"])), ("async", 4)):
            logs = sorted(glob.glob(os.path.join(kit, "results", step + "-*", "log.jsonl")))
            states, bad, inside = 0, [], False
            for line in open(logs[-1]):
                e = _j.loads(line)
                if e["kind"] == "m1_begin":
                    inside = True
                elif e["kind"] == "m1_end":
                    inside, states = False, states + 1
                elif inside and e["kind"] == "request":
                    r = e["req"]
                    if r != {"cmd": "peek", "dsp": 3, "addr": 0xC40D, "count": 1}:
                        bad.append(r)
            lines = re.findall(r"^(FAIL )?M1 \(record only, D-055; meaning HYP\) .*header syncCycles sum \d+$", outs[step], re.M)
            if states != want or bad or len(lines) != want or any(lines):
                print("FAIL M1 %s: %d states (want %d), other requests %s, %d summary lines, failures %d" % (
                    step, states, want, bad[:3], len(lines), sum(1 for x in lines if x)))
                sys.exit(1)
            print("M1 %s: %d states recorded, only peeks of DSP 3 DM 0xC40D, never a failure" % (step, states))
    print("PASS rehearsal: preflight, t0, t3 (%d probe modules), cleanup, collect" % len(ex["t2"]))
    sys.exit(0)
print("PASS rehearsal: %s (17 kernels), cleanup, collect" % ("preflight, t0, mode1, t2" if t2b else "preflight, t0, t1, t2"))
