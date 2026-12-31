"""CTest integration.studio_kit.t3r7.guards (D-052): the round 7 judging rules and builder guards.

Usage: t3r7_guards.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE FORK_TOOLS V16PROBE WORK

Part 1, the kit's pure judging functions (studio_kit.py, imported from the source tree):
- halves_differ: recorded rows; an ASTAT output may differ between halves in 0x0D00000D only, everything else is strict;
- driver_line: preflight names the installed driver tools commit against the pin;
- xdsp_judge: the cross-DSP trace rules (counter +1 per sample, constant, one lag or two alternating by parity
  (recorded), forward and round trip); slots_in_block: a DSP's output slots lie in its own sync block;
- rehearsal / proc_root: the rehearsal hooks apply only against the mock daemon.
Part 2, the fork text at the pin f13e583 that the kit's slot addresses and the tear fix rely on (read as text only),
and driver_check / running_pulsard (B1) on fake /proc and tools trees built from the pin's files.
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


def lagged(x, L):
    return [(s - L) & 0xFFFFFFFF for s in x]


def xj(dst0, dst1, s, loop=None):
    return K.xdsp_judge(dst0, dst1, s, lagged(s, 4) if loop is None else loop, C, 16)


good = xj(lagged(src, 2), [C] * 400, src)
check("xdsp.good_lag2", not good[0] and good[1]["forward"].get("lag") == 2 and good[1]["round_trip"].get("lag") == 4,
      str(good[0]))
check("xdsp.good_lag0", xj(list(src), [C] * 400, src)[1]["forward"].get("lag") == 0)
alt = [(s - (1 + (t % 2))) & 0xFFFFFFFF for t, s in enumerate(src)]
ra = xj(alt, [C] * 400, src)
check("xdsp.alternating_recorded", not ra[0] and ra[1]["forward"]["verdict"] == "alternating"
      and ra[1]["forward"]["lags_by_parity"] == [1, 2], str(ra[1]["forward"]))
jit = [(s - (1 + (t % 3 == 0))) & 0xFFFFFFFF for t, s in enumerate(src)]
check("xdsp.jitter", any("forward: no single latency" in f for f in xj(jit, [C] * 400, src)[0]))
check("xdsp.round_trip_jitter", any("round trip: no single" in f for f in xj(lagged(src, 2), [C] * 400, src, jit)[0]))
check("xdsp.round_trip_too_big", any("round trip" in f for f in xj(lagged(src, 2), [C] * 400, src, lagged(src, 33))[0]))
skip = src[:200] + [(s + 1) & 0xFFFFFFFF for s in src[200:]]
check("xdsp.counter_skip", any("counter" in f for f in xj(skip, [C] * 400, skip)[0]))
bad1 = [C] * 400
bad1[17] ^= 1
check("xdsp.const", any("constant" in f for f in xj(list(src), bad1, src)[0]))
check("xdsp.lag_too_big", any("forward: no single latency" in f for f in xj(lagged(src, 40), [C] * 400, src)[0]))
check("xdsp.short", bool(K.xdsp_judge(src[:10], [C] * 10, src[:10], src[:10], C, 16)[0]))
check("xdsp.loop_missing", bool(K.xdsp_judge(src, [C] * 400, src, [], C, 16)[0]))
check("slots.fresh", K.slots_in_block([0xC144, 0xC146], 0xC140, 28))
check("slots.reused_after_t3", K.slots_in_block([0xC14C, 0xC14E], 0xC140, 28))
check("slots.dsp4", K.slots_in_block([0xC184, 0xC186], 0xC180, 28) and not K.slots_in_block([0xC184], 0xC140, 28))
check("slots.odd_or_same", not K.slots_in_block([0xC145], 0xC140, 28) and not K.slots_in_block([0xC144, 0xC144], 0xC140, 28))
check("slots.end", K.slots_in_block([0xC17A], 0xC140, 28) and not K.slots_in_block([0xC17C], 0xC140, 28))
check("slots.header", not K.slots_in_block([0xC142], 0xC140, 28))

# the card check (D-052 review of fef4f8b): Pulsar II only; mock only in a rehearsal
check("board.pulsar2", K.board_check("pulsar2") is None)
check("board.scope_fails", "reports board 'scope', not 'pulsar2'" in (K.board_check("scope") or ""))
check("board.none_fails", K.board_check(None) is not None)
os.environ.pop("SHARC_KIT_REHEARSAL", None)
check("board.mock_outside_rehearsal_fails", K.board_check("mock") is not None)
os.environ["SHARC_KIT_REHEARSAL"] = "1"
check("board.mock_in_rehearsal", K.board_check("mock") is None and K.board_check("scope") is not None)
os.environ.pop("SHARC_KIT_REHEARSAL")

# the rehearsal hooks: only against the mock daemon
os.environ["SHARC_KIT_REHEARSAL"] = "1"
check("rehearsal.mock_only", K.rehearsal("mock") and not K.rehearsal("Pulsar II") and not K.rehearsal(None))
os.environ["SHARC_KIT_PROC"] = "/nonexistent"
check("rehearsal.proc_mock_only", K.proc_root("Pulsar II") == "/proc" and K.proc_root("mock") == "/nonexistent")
os.environ.pop("SHARC_KIT_REHEARSAL")
check("rehearsal.off", not K.rehearsal("mock") and K.proc_root("mock") == "/proc")
os.environ.pop("SHARC_KIT_PROC")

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
check("pin.files_r7", 'PIN_FILES += ("pulsar_loader.py", "pulsar_delay.py")' in bk)

# B1: the running pulsard (fake /proc and tools trees; the pin's file hashes come from the fork checkout)
import hashlib  # noqa: E402
import time  # noqa: E402

PINF = ("pulsar_modules.py", "sc_decode.py", "pulsar_boards.py", "pulsard.py", "pulsarctl.py", "sharc_dis.py",
        "pulsar_loader.py", "pulsar_delay.py")
pin = {f: hashlib.sha256(open(os.path.join(fork, f), "rb").read()).hexdigest() for f in PINF}
b1 = os.path.join(work + "-b1")
shutil.rmtree(b1, ignore_errors=True)


def tools_tree(name, edit=None, drop=None):
    d = os.path.join(b1, name, "tools")
    os.makedirs(d)
    for f in PINF:
        if f == drop:
            continue
        t = open(os.path.join(fork, f), "rb").read()
        if edit and f == edit[0]:
            t = t.replace(edit[1], edit[2])
        open(os.path.join(d, f), "wb").write(t)
    return d


def proc_tree(name, procs, btime):
    d = os.path.join(b1, name, "proc")
    os.makedirs(d)
    open(os.path.join(d, "stat"), "w").write("cpu 0\nbtime %d\nprocesses 9\n" % btime)
    os.makedirs(os.path.join(d, "self"))
    for pid, args, cwd, ticks in procs:
        pd = os.path.join(d, str(pid))
        os.makedirs(pd)
        open(os.path.join(pd, "cmdline"), "wb").write(b"\0".join(a.encode() for a in args) + b"\0")
        open(os.path.join(pd, "stat"), "w").write(
            "%d (python3 (x)) S 1 %d %d 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 %d 0 0\n" % (pid, pid, pid, ticks))
        if cwd:
            os.symlink(cwd, os.path.join(pd, "cwd"))
    return d


now = int(time.time())
tt = tools_tree("ok")
other = [(7, ["/usr/bin/python3", "/usr/bin/pulsarctl", "status"], None, 0), (8, ["bash"], None, 0)]


def dc(name, procs, peer, tools_pin=pin, tck=100, btime=now + 10, err=None):
    """driver_check on a fake /proc; `peer` = the PID the kit's socket would give (SO_PEERCRED)."""
    return K.driver_check(K.running_pulsard(proc_tree(name, procs, btime), tck), tools_pin, peer, err, "/run/pulsard.sock")


P = ["python3", "-I", os.path.join(tt, "pulsard.py"), "--resource", "r"]
f, x = dc("ok", other + [(4242, P, None, 50)], 4242)
check("b1.ok", not f and x["features"] == {"both_op": True, "set_both": True} and x["started"] == now + 10.5
      and x["others"] == [], str(f))
f, x = dc("relative", [(4243, ["python3", "-I", "./pulsard.py"], tt, 0)], 4243)
check("b1.relative_cwd", not f and x["tools"] == tt, str(f))
f, x = dc("relative_nocwd", [(4244, ["python3", "./pulsard.py"], None, 0)], 4244)
check("b1.relative_unreadable", any("cannot be read" in m for m in f), str(f))
check("b1.no_proc", K.running_pulsard(os.path.join(b1, "missing")) == [])
# STUDIOPC: two pulsards by design, one per card; the socket peer picks the kit's
ts = tools_tree("scope", edit=("pulsar_loader.py", b"def set_both(", b"def set_two("))
two = [(924, ["/usr/bin/python3", "-I", os.path.join(ts, "pulsard.py"), "--socket", "/run/pulsard-scope.sock"], None, 0),
       (931, ["python3", "-I", os.path.join(tt, "pulsard.py"), "--resource", "r"], None, 0)]
f, x = dc("two_peer_right", two, 931)
check("b1.two_pulsards_peer_right", not f and x["pid"] == 931 and x["others"] == [{"pid": 924, "script": os.path.join(ts, "pulsard.py")}],
      str(f))
f, x = dc("two_peer_scope", two, 924)
check("b1.peer_scope_wrong_hash", any("pid 924" in m and "differ from the kit pin in pulsar_loader.py" in m for m in f)
      and any("lack the set fix (set_both)" in m for m in f) and x["differ"] == ["pulsar_loader.py"], str(f))
f, x = dc("peer_not_pulsard", other + two, 7)
check("b1.peer_not_pulsard", f == ["the process behind the daemon socket /run/pulsard.sock (pid 7) is not a python3 "
                                   "pulsard.py process"] and K.driver_verdict(f, x, "f13e583").startswith(
                                       "driver not verified: "), str(f))
f, x = dc("peer_unknown_pid", two, 5555)
check("b1.peer_no_proc_entry", any("pid 5555) is not a python3 pulsard.py" in m for m in f), str(f))
deco = [(20, ["vim", os.path.join(tt, "pulsard.py")], None, 0), (21, ["less", os.path.join(tt, "pulsard.py")], None, 0),
        (22, ["/usr/bin/python3", "-m", "pydoc", "pulsard.py"], None, 0),
        (23, ["python3", "/home/x/notpulsard.pyc"], None, 0)]
f, x = dc("decoys", deco + [(4242, ["/usr/bin/python3.11", "-I", os.path.join(tt, "pulsard.py"), "--resource", "r"],
                             None, 0)], 4242)
check("b1.editor_decoys_ignored", not f and [p["pid"] for p in x["processes"]] == [4242], str(f))
f, x = dc("peer_is_editor", deco + two, 20)
check("b1.peer_is_editor", any("pid 20) is not a python3 pulsard.py" in m for m in f), str(f))
# the socket probe itself: a real listening socket in this process gives our own PID; no listener: refused
import socket as _so  # noqa: E402
import tempfile as _tf  # noqa: E402
sd = _tf.mkdtemp(prefix="labpeer")
sp = os.path.join(sd, "d.sock")
srv = _so.socket(_so.AF_UNIX, _so.SOCK_STREAM)
srv.bind(sp)
srv.listen(1)
check("b1.socket_peer_listener", K.socket_peer(sp) == (os.getpid(), None), str(K.socket_peer(sp)))
srv.close()
pid_r, err_r = K.socket_peer(sp)  # the file stays, nobody listens: ECONNREFUSED
check("b1.connect_refused_probe", pid_r is None and err_r.startswith("cannot connect to the daemon socket %s" % sp)
      and "refused" in err_r.lower(), str(err_r))
pid_m, err_m = K.socket_peer(os.path.join(sd, "missing.sock"))
check("b1.socket_missing_probe", pid_m is None and "cannot connect" in err_m, str(err_m))
shutil.rmtree(sd, ignore_errors=True)
f, x = dc("refused", two, pid_r, err=err_r)
check("b1.connect_refused", f == [err_r] and K.driver_verdict(f, x, "f13e583") == "driver not verified: " + err_r, str(f))
# wording of the follow-up line: "is not the kit pin" only when files were compared and differ
v_diff = K.driver_verdict(*dc("w_diff", two, 924), "f13e583")
v_refused = K.driver_verdict(f, x, "f13e583")
f_st, x_st = dc("w_stale", two, 931, btime=now - 3600)
v_stale = K.driver_verdict(f_st, x_st, "f13e583")
check("b1.verdict_wording", v_diff == "the running driver is not the kit pin f13e583"
      and "is not the kit pin" not in v_refused and v_refused.startswith("driver not verified: cannot connect")
      and v_stale.startswith("driver not verified: pulsard (pid 931) started before")
      and K.driver_verdict([], x_st, "f13e583") is None, " | ".join(map(str, (v_diff, v_refused, v_stale))))
t2 = tools_tree("old_loader", edit=("pulsar_loader.py", b"def set_both(", b"def set_two("))
f, _ = dc("old_loader", [(9, ["python3", os.path.join(t2, "pulsard.py")], None, 0)], 9)
check("b1.differs_and_no_fix", any("differ from the kit pin in pulsar_loader.py" in m for m in f)
      and any("lack the set fix (set_both)" in m for m in f), str(f))
t3 = tools_tree("old_modules", edit=("pulsar_modules.py", b'"both" if pad.sync', b'"set" if pad.sync'))
f, _ = dc("old_modules", [(9, ["python3", os.path.join(t3, "pulsard.py")], None, 0)], 9)
check("b1.no_both_op", any("both_op" in m for m in f) and any("pulsar_modules.py" in m for m in f), str(f))
t4 = tools_tree("missing_delay", drop="pulsar_delay.py")
f, x = dc("missing_delay", [(9, ["python3", os.path.join(t4, "pulsard.py")], None, 0)], 9)
check("b1.missing_file", any(m.startswith("pinned file missing: pulsar_delay.py") for m in f) and x["differ"] == []
      and K.driver_verdict(f, x, "f13e583").startswith("driver not verified: pinned file missing: pulsar_delay.py"),
      str(f))
f, _ = dc("stale", [(9, ["python3", os.path.join(tt, "pulsard.py")], None, 0)], 9, btime=now - 3600)
check("b1.started_before_install", any("started before its tools were installed" in m for m in f), str(f))
newest = max(os.path.getmtime(os.path.join(tt, n)) for n in PINF)
f, _ = dc("early1", [(9, ["python3", os.path.join(tt, "pulsard.py")], None, int((newest - 1 - int(newest - 1)) * 100))],
          9, btime=int(newest - 1))
check("b1.start_1s_early_passes", not f, str(f))
f, _ = dc("early3", [(9, ["python3", os.path.join(tt, "pulsard.py")], None, 0)], 9, btime=int(newest) - 3)
m3 = [m for m in f if "started before" in m]
check("b1.start_3s_early_fails", bool(m3), str(f))
check("b1.start_message_times", bool(m3) and K.stamp(int(newest) - 3) in m3[0] and K.stamp(newest) in m3[0],
      m3[0] if m3 else "")
f, x = dc("vs_57f785d_hashes", [(9, ["python3", os.path.join(tt, "pulsard.py")], None, 0)], 9,
          tools_pin=dict(pin, **{"pulsar_modules.py": "0" * 64}))
check("b1.pin_mismatch", any("differ from the kit pin in pulsar_modules.py" in m for m in f), str(f))
os.makedirs(os.path.join(b1, "badstat", "proc", "5"))
open(os.path.join(b1, "badstat", "proc", "5", "cmdline"), "wb").write(b"python3\0" + os.path.join(tt, "pulsard.py").encode())
open(os.path.join(b1, "badstat", "proc", "5", "stat"), "w").write("garbage")
f, _ = K.driver_check(K.running_pulsard(os.path.join(b1, "badstat", "proc"), 100), pin, 5)
check("b1.start_unknown", any("start time" in m for m in f), str(f))
shutil.rmtree(b1, ignore_errors=True)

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
