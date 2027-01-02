#!/usr/bin/env python3
"""SHARC Lab studio kit: trials T0, T1 and T2 on DSP 3 (D-032). Operator: sharc-lab-verification01.

Python 3 standard library only. This file contains no snd-pulsar code: T1/T2 talk to the
installed pulsard over its JSON socket; T0 runs the installed pulsar_modules.py as a separate
process and, for the word comparison, imports it from the tools directory the operator names.

  python3 studio_kit.py preflight --tools DIR [--dsp-dir DIR]     read only
  python3 studio_kit.py t0        --tools DIR [--dsp-dir DIR]     dry link, no DSP access
  python3 studio_kit.py t1        --tools DIR [--dsp-dir DIR]     labnoop load/unload x3 on DSP 3
  python3 studio_kit.py t2        --tools DIR [--dsp-dir DIR]     kernel modules on DSP 3, outputs to trace only
  python3 studio_kit.py mode1     --tools DIR [--dsp-dir DIR]     T2b kits only: MODE1 read-back module on DSP 3
  python3 studio_kit.py xdsp      --tools DIR [--dsp-dir DIR]     kits with a cross-DSP plan only (D-052): DSP 3 -> DSP 4
  python3 studio_kit.py rnd32     --tools DIR [--dsp-dir DIR]     kits with a MODE1 chain only (D-053): modules in order on DSP 3
  python3 studio_kit.py async     --tools DIR [--dsp-dir DIR]     kits with an async plan only (round 9): async_in pads on DSP 3
  python3 studio_kit.py pairs     --tools DIR [--dsp-dir DIR]     kits with a pairs plan only (round 10): output pairs on DSP 3
  python3 studio_kit.py m2        --tools DIR [--dsp-dir DIR]     kits with an m2 plan only (round 11): clear and read _tcount
  python3 studio_kit.py cleanup   [--dsp-dir DIR]                 remove the kit's .dsp copies from the DSP dir
  python3 studio_kit.py restore                                   load_project of the saved baseline
  python3 studio_kit.py collect                                   results/ -> one tarball to bring back

Every step writes into results/<step>-<time>/ (log.jsonl of every request and reply, summary.txt).
t1, t2, mode1, rnd32, async, pairs, m2, cleanup and restore ask for the confirmation phrase "sharc-lab-verification01 DSP3"; xdsp asks for
"sharc-lab-verification01 DSP3 DSP4".
See README.md for the procedure, the abort criteria and the restore procedure.
"""
import argparse
import hashlib
import json
import os
import platform
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DSP = 3
PHRASE = "sharc-lab-verification01 DSP3"
PHRASE_X = "sharc-lab-verification01 DSP3 DSP4"  # the cross-DSP step (D-052): DSP 3 and DSP 4
ASTAT_INHERITED = 0x0D00000D  # AZ, AN, AC and CACC bits (round 6): left by code before the module, may differ by half
SOCK = os.environ.get("PULSARD_SOCKET", "/run/pulsard.sock")
PM_HEAP = (0x8000, 0x9800)
DM_HEAP = (0xC000, 0x10000)


# ---------------------------------------------------------------- logging
class Run:
    def __init__(self, step):
        base = os.path.join(HERE, "results", "%s-%s" % (step, time.strftime("%Y%m%d-%H%M%S")))
        self.dir, k = base, 1
        while True:  # a step run again within the same second gets its own directory
            try:
                os.makedirs(self.dir)
                break
            except FileExistsError:
                self.dir, k = "%s-%d" % (base, k), k + 1
        self.log = open(os.path.join(self.dir, "log.jsonl"), "a")
        self.summary = open(os.path.join(self.dir, "summary.txt"), "a")
        self.fails = 0
        self.event("start", step=step, argv=sys.argv, kit=kit_manifest_hash())
        try:  # round 11 gate: the first Ctrl-C raises, every later one is ignored (see first_press)
            signal.signal(signal.SIGINT, first_press)
        except ValueError:  # not the main thread
            pass
        prev = sys.excepthook

        def hook(t, v, tb):  # an unexpected error (e.g. no write access to the DSP dir) ends up in the results
            # a further Ctrl-C (the second of two presses) must not cut this short: the RESULT line must be written
            try:
                signal.signal(signal.SIGINT, signal.SIG_IGN)
            except ValueError:  # not the main thread
                pass
            self.say("aborted by %s" % ("Ctrl-C" if t is KeyboardInterrupt else "an error: %r" % v), fail=True)
            self.say("after Ctrl-C or any traceback: run `restore`, then reset the card")
            import traceback
            self.event("exception", error="".join(traceback.format_exception(t, v, tb)))
            prev(t, v, tb)
            self.close()
        sys.excepthook = hook

    def event(self, kind, **kv):
        kv.update(t=time.time(), kind=kind)
        self.log.write(json.dumps(kv, sort_keys=True) + "\n")
        self.log.flush()

    def say(self, msg, fail=False):
        line = ("FAIL " if fail else "") + msg
        self.fails += 1 if fail else 0
        print(line, flush=True)
        self.summary.write(line + "\n")
        self.summary.flush()

    def save(self, name, data):
        with open(os.path.join(self.dir, name), "w") as f:
            f.write(data if isinstance(data, str) else json.dumps(data, indent=1, sort_keys=True))

    def close(self):
        self.say("RESULT %s (%d failures)" % ("PASS" if not self.fails else "FAIL", self.fails))
        self.event("end", fails=self.fails)
        return 1 if self.fails else 0


def kit_manifest_hash():
    p = os.path.join(HERE, "SHA256SUMS")
    return hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def daemon_board():
    """The `board` pulsard reports, without logging (None if no daemon answers). Used only to decide whether the
    rehearsal hooks may apply: they do only when the daemon is the offline mock (board "mock")."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(5)
            s.connect(SOCK)
            s.sendall(b'{"cmd": "status"}\n')
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        return json.loads(buf).get("board")
    except (OSError, ValueError):
        return None


def rehearsal(board):
    """The rehearsal hooks (SHARC_KIT_REHEARSAL=1: the confirmation phrase from the environment, SHARC_KIT_PROC as
    /proc) are honoured only against the offline mock daemon. On the card they are ignored."""
    return os.environ.get("SHARC_KIT_REHEARSAL") == "1" and board == "mock"


def confirm(run, what, phrase=PHRASE):
    print("\nAbout to: %s\nType the confirmation phrase to continue (anything else aborts):" % what)
    env = "SHARC_KIT_CONFIRM" if phrase == PHRASE else "SHARC_KIT_CONFIRM_X"
    got = os.environ.get(env) if rehearsal(daemon_board()) else input("> ")
    run.event("confirm", what=what, ok=got == phrase)
    if got != phrase:
        run.say("aborted at confirmation: " + what)
        sys.exit(run.close() or 2)


# ---------------------------------------------------------------- pulsard
class Daemon:
    def __init__(self, run):
        self.run = run

    def req(self, **r):
        try:
            request_guard(r)  # round 11: checked before anything is sent (and before the request is logged as sent)
        except RequestRefused as e:
            self.run.event("refused", req=r, error=str(e))
            raise
        self.run.event("request", req=r)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(20)
            s.connect(SOCK)
            s.sendall((json.dumps(r) + "\n").encode())
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        rep = json.loads(buf)
        self.run.event("reply", req=r.get("cmd"), rep=rep)
        if not rep.get("ok"):
            raise DaemonError("%s: %s" % (r.get("cmd"), rep.get("error")))
        return rep

    def dsp(self, st=None, n=DSP):
        st = st or self.req(cmd="status")
        return next(d for d in st["dsps"] if d["dsp"] == n)

    def word(self, dsp, sym=None, addr=None):
        r = self.req(cmd="peek", dsp=dsp, **({"sym": sym} if sym else {"addr": addr}))
        return r["words"][0]["value"]


class DaemonError(Exception):
    pass


class RequestRefused(Exception):
    """A request the kit must never send (round 11 guard). Not a DaemonError: nothing catches it as a daemon reply;
    it aborts the step (cleanup still runs in the step's finally blocks)."""


POKE_ADDR = 0xC40D  # _tcount (D-055 M2; fork 53ea7cdb Graph.poke refuses any other address and any other value)
POKE_ONLY = {"cmd": "poke", "dsp": 3, "addr": POKE_ADDR, "value": 0}


def request_guard(r, ex=None):
    """Round 11 (D-055, addendum "Round 11 pin"): the only poke the kit may send is exactly POKE_ONLY: DSP 3, DM 0xC40D,
    value 0, those four keys, plain ints (not bool, float or str), and only from a kit with an m2 plan. The pinned
    daemon accepts a poke of 0xC40D on every DSP of the card; this guard is the kit's DSP 3 limit. Raises
    RequestRefused before anything is sent."""
    if r.get("cmd") != "poke":
        return
    if set(r) != set(POKE_ONLY) or any(type(r[k]) is not type(v) or r[k] != v for k, v in POKE_ONLY.items()):
        raise RequestRefused("refusing to send %s: the only poke this kit sends is %s" % (
            json.dumps(r, sort_keys=True), json.dumps(POKE_ONLY, sort_keys=True)))
    if "m2" not in (ex if ex is not None else expected()):
        raise RequestRefused("refusing to send poke: this kit has no m2 plan")


def first_press(signum, frame):
    """SIGINT outside a HoldSigint block: the first press aborts the step (KeyboardInterrupt); from then on SIGINT is
    ignored, so that a second press can cut short neither the step's cleanup nor the exception hook's RESULT line. The
    hook's own SIG_IGN (review B1) came too late for a press that lands while the interrupt unwinds to it (round 11
    gate: a press 0.2 s after the first, at the hook's entry, lost the RESULT line)."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    raise KeyboardInterrupt


class HoldSigint:
    """Review S1/B1 (round 8): hold Ctrl-C while a load, an unload or a cleanup is in flight, so that pulsard's reply
    (the new node id) is never lost and a cleanup always runs to its end. A Ctrl-C that arrives inside the block is
    remembered and raised as KeyboardInterrupt when the block ends, also when the block ends with an error (a load
    that fails after the press). It is dropped only for a final=True block (a cleanup) that runs while an exception
    already propagates: that is a second Ctrl-C, pressed during the cleanup of the first."""

    def __init__(self, final=False):
        self.final, self.hit, self.old = final, False, None

    def _h(self, signum, frame):
        self.hit = True

    def __enter__(self):
        try:
            self.old = signal.signal(signal.SIGINT, self._h)
        except ValueError:  # not the main thread
            self.old = None
        return self

    def __exit__(self, t, v, tb):
        if self.old is not None:
            # a press inside the block, or an interrupt already leaving it: as first_press, ignore every later press
            ignore = self.hit or t is KeyboardInterrupt
            signal.signal(signal.SIGINT, signal.SIG_IGN if ignore else self.old)
        if not self.hit or t is KeyboardInterrupt:
            return False
        if self.final and (t is not None or sys.exc_info()[0] is not None):
            return False  # an exception already propagates (in a finally): keep it, drop this press
        raise KeyboardInterrupt


def back_to_baseline(run, d, base_ids, base3):
    """Review S1: after a step's own unloads (also after Ctrl-C or an error), unload every module node on DSP 3 that
    was not there at the baseline (a load whose reply never reached the kit), then compare DSP 3 with its baseline.
    Runs with Ctrl-C held. Returns True if DSP 3 is back at its baseline; otherwise says so."""
    with HoldSigint(final=True):
        try:
            st = d.req(cmd="status")
            for n in st["nodes"]:
                if n.get("kind") == "module" and n.get("dsp") == DSP and n["id"] not in base_ids:
                    run.say("unloading %s (%s), left on DSP3" % (n["id"], n.get("title")))
                    d.req(cmd="unload", id=n["id"])
            s2 = d.dsp()
        except (OSError, DaemonError, ValueError) as e:
            run.say("DSP3 not at baseline: run restore (status/unload failed: %s)" % e, fail=True)
            return False
    if any(s2[k] != base3[k] for k in ("modules", "cycles")):
        run.say("DSP3 not at baseline: run restore", fail=True)
        return False
    return True


# ---------------------------------------------------------------- our modules (own COFF reader, FORMAT.md)
FH, SH, REL, SYM = (struct.Struct(f) for f in ("<HHIIIHH", "<8sIIIIIIHHI", "<IIH", "<8sIhHBB"))


def read_coff(path):
    b = open(path, "rb").read()
    magic, nscns, _, symptr, nsyms, opthdr, _ = FH.unpack_from(b, 0)
    if magic != 0x521C:
        raise ValueError("%s: not a plain 0x521c module" % path)
    strtab = b[symptr + 18 * nsyms:]
    secs = []
    for i in range(nscns):
        name, _, vaddr, size, scnptr, relptr, _, nreloc, _, flags = SH.unpack_from(b, 20 + opthdr + 40 * i)
        wsz = 6 if flags & 1 else 5
        raw = b[scnptr:scnptr + size]
        if flags & 1:
            words = [int.from_bytes(raw[k:k + 6], "big") for k in range(0, size, 6)]
        else:
            words = [int.from_bytes(raw[k:k + 4], "big") for k in range(0, size, 5)]
        rel = [REL.unpack_from(b, relptr + 10 * k) for k in range(nreloc)]
        secs.append({"name": name.rstrip(b"\0").decode(), "pm": bool(flags & 1), "vaddr": vaddr,
                     "words": words, "relocs": rel, "wsz": wsz})
    syms = []
    for k in range(nsyms):
        n8, value, scnum, _, sclass, _ = SYM.unpack_from(b, symptr + 18 * k)
        if n8[:4] == b"\0\0\0\0":
            off = struct.unpack("<I", n8[4:])[0]
            name = strtab[off:strtab.index(b"\0", off)].decode()
        else:
            name = n8.rstrip(b"\0").decode()
        syms.append({"name": name, "value": value, "scnum": scnum})
    return {"sections": secs, "symbols": syms}


def relocate(coff, bases, ext):
    """Our own reading of the loader rule (MODULE-PACKAGING.md §1): returns {section: words}."""
    out = {}
    for s in coff["sections"]:
        if s["name"] not in bases:
            continue
        w = list(s["words"])
        for vaddr, si, t in s["relocs"]:
            sy = coff["symbols"][si]
            off = vaddr - s["vaddr"]
            m, sh = {2: (0xFFFFFF, 0), 3: (0xFFFFFFFF, 0), 4: (0xFFFFFFFF, 0)}[t]
            field = w[off] & m
            if sy["scnum"] == 0:
                val = ext[sy["name"]] + field
            else:
                ssec = coff["sections"][sy["scnum"] - 1]
                val = bases[ssec["name"]] - ssec["vaddr"] + field
            w[off] = (w[off] & ~m) | (val & m)
        out[s["name"]] = w
    return out


# ---------------------------------------------------------------- judging rules (pure, tested by t3r7_guards.py)
def halves_differ(got, astat=()):
    """Recorded rows: the two I7 halves of every output must agree. For an output that stores ASTAT (indices in
    `astat`) the bits ASTAT_INHERITED are excluded: BTST and SSFR do not write them, so they keep what code before the
    module left, which differs between the even and the odd sample (round 6). Every other bit stays strict."""
    return any((g[0] ^ g[1]) & (~ASTAT_INHERITED if j in astat else 0xFFFFFFFF) for j, g in enumerate(got))


# Drivers with a known issue for these tests (D-052). `set` on a sync input: two separate writes for the two halves,
# so a module can read new, old, new for a sample each (third-party report, VCV developer, 2026-12-31, on 57f785d;
# the pin's own code issues the same two writes, pulsar_modules.py set_in_pad, DOC-3P). Reported fixed at f13e583
# (fork `integration`, one message for both halves; third-party card run 2026-12-31: 64 changes, none doubled).
# Steady-state rows are not affected; t3 records the effect either way (t7_tear), so the row shows a fix working.
KNOWN_DRIVER_ISSUES = {
    "57f785d": "set on a sync input writes the two halves in two messages (reported: new, old, new)",
    "739a2a6": "set on a sync input writes the two halves in two messages (same set_in_pad code as 57f785d)",
}
KNOWN_DRIVER_FIXES = {  # fork f13e583: set_in_pad emits one "both" op for a sync pad (pulsar_modules.py:900, :902),
    # sent by Board.set_both in one transfer (pulsar_loader.py:507)
    "f13e583": "set writes both halves at once (the kit pin); the t7_tear row should show excess 0",
    "53ea7cdb": "poke clears _tcount (DM 0xC40D) only, on top of f13e583 (the round 11 pin, D-055)",
}


def driver_line(git_head, pin):
    """Preflight: the installed snd-pulsar tools commit against the kit's fork pin (round 6 ran on 57f785d while the
    kit was pinned to 739a2a6; the results must say which driver produced them), and any known issue of it."""
    head = (git_head or "").split()[0] if git_head else ""
    if not head or not all(c in "0123456789abcdef" for c in head):
        return "installed driver tools commit: unknown (%s); kit pin %s" % ((git_head or "no git")[:80], pin[:7])
    line = "installed driver tools commit: %s; kit pin %s: %s" % (head[:12], pin[:7],
                                                                  "same" if head.startswith(pin[:7]) else "DIFFERENT")
    issue = next((v for k, v in KNOWN_DRIVER_ISSUES.items() if head.startswith(k)), None)
    fix = next((v for k, v in KNOWN_DRIVER_FIXES.items() if head.startswith(k)), None)
    return line + ("; known issue: " + issue if issue else "") + ("; " + fix if fix else "")


def proc_root(board):
    """/proc, or in a rehearsal against the mock daemon SHARC_KIT_PROC (a fake tree, rehearse.py)."""
    return os.environ.get("SHARC_KIT_PROC", "/proc") if rehearsal(board) else "/proc"


PYTHON_RE = __import__("re").compile(r"^python3(\.\d+)?$")
START_TOLERANCE = 2.0  # seconds: btime in /proc/stat is whole seconds


def stamp(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(t)) + ".%02d UTC" % int((t % 1) * 100)


def running_pulsard(proc="/proc", clk_tck=None):
    """Read only: every process whose argv[0] is a python interpreter (basename python3 or python3.N) and a later
    argument a path ending in /pulsard.py (pulsar-start runs `python3 -I /usr/lib/snd-pulsar/tools/pulsard.py`), so
    an editor or pager open on pulsard.py does not count. A relative path is resolved against /proc/PID/cwd. The
    start time is /proc/PID/stat field 22 (clock ticks after boot) plus btime from /proc/stat (whole seconds)."""
    found = []
    try:
        pids = sorted(int(x) for x in os.listdir(proc) if x.isdigit())
    except OSError:
        return found
    btime = None
    try:
        with open(os.path.join(proc, "stat")) as f:
            btime = next((int(l.split()[1]) for l in f if l.startswith("btime ")), None)
    except (OSError, ValueError, IndexError):
        pass
    tck = clk_tck or os.sysconf("SC_CLK_TCK")
    for pid in pids:
        try:
            with open(os.path.join(proc, str(pid), "cmdline"), "rb") as f:
                args = [x.decode("utf-8", "replace") for x in f.read().split(b"\0") if x]
        except OSError:
            continue
        if not args or not PYTHON_RE.match(os.path.basename(args[0])):
            continue
        script = next((x for x in args[1:] if x.endswith("/pulsard.py")), None)
        if script is None:
            continue
        if not os.path.isabs(script):
            try:
                script = os.path.normpath(os.path.join(os.readlink(os.path.join(proc, str(pid), "cwd")), script))
            except OSError:
                script = None
        started = None
        try:
            with open(os.path.join(proc, str(pid), "stat")) as f:
                st = f.read()
            ticks = int(st[st.rindex(")") + 2:].split()[19])  # field 22: fields 3.. follow the ")" of comm
            started = None if btime is None else btime + ticks / tck
        except (OSError, ValueError, IndexError):
            pass
        found.append({"pid": pid, "args": args[:8], "script": script, "started": started})
    return found


def file_sha(path):
    try:
        return sha(path)
    except OSError:
        return None


def socket_peer(sock):
    """The PID of the process that listens on the daemon socket `sock`: connect, read SO_PEERCRED (Linux: for a
    unix stream socket, the credentials of the peer that called listen(); no root needed), close without sending
    anything. pulsard (fork f13e583) serves each connection in its own thread (pulsard.py:2064-2065, ThreadingMixIn,
    daemon_threads) and reads requests with `for line in self.rfile` (:1982); it writes only after a request line
    (:2060-2061), so a connection closed without a request ends that loop at EOF and does nothing.
    Returns (pid, None) or (None, reason)."""
    so = getattr(socket, "SO_PEERCRED", None)
    if so is None:
        return None, "SO_PEERCRED is not available on this system"
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
            c.settimeout(5)
            c.connect(sock)
            pid = struct.unpack("3i", c.getsockopt(socket.SOL_SOCKET, so, struct.calcsize("3i")))[0]
    except OSError as e:
        return None, "cannot connect to the daemon socket %s (%s)" % (sock, e)
    if pid <= 0:
        return None, "the daemon socket %s gives no peer process (pid %d)" % (sock, pid)
    return pid, None


def driver_check(procs, pin_files, peer, peer_err=None, sock=None):
    """B1 (D-052): the driver that serves the kit is the pulsard behind the kit's own socket, not the --tools
    directory and not any other pulsard (STUDIOPC runs one per card: /run/pulsard.sock for the Pulsar II,
    /run/pulsard-<type>.sock for others, pulsard.py:189-193). `procs` = running_pulsard(), `peer` = socket_peer()'s
    PID. Returns (failures, facts); facts["differ"] lists pinned files compared and found different.
    Fails if the peer is unknown or is not a python3 pulsard.py process, or unless its tools directory has every
    pinned file with the pin's hash, the set fix is there by feature ('"both" if pad.sync' in pulsar_modules.py,
    'def set_both' in pulsar_loader.py), and the process started after the newest of those files was installed
    (else it runs the code from before the install: restart it, normally by the reboot install.sh asks for).
    The other pulsard processes are listed in facts["others"] (information)."""
    fails, facts = [], {"processes": procs, "peer": peer, "socket": sock}
    facts["others"] = [{"pid": q["pid"], "script": q["script"]} for q in procs if q["pid"] != peer]
    if peer_err or peer is None:
        return [peer_err or "no peer process on the daemon socket"], facts
    p = next((q for q in procs if q["pid"] == peer), None)
    if p is None:
        return ["the process behind the daemon socket%s (pid %d) is not a python3 pulsard.py process" % (
            " " + sock if sock else "", peer)], facts
    if not p["script"]:
        return ["pulsard (pid %d) runs a relative pulsard.py whose directory cannot be read" % p["pid"]], facts
    tools = os.path.dirname(p["script"])
    facts["tools"], facts["pid"] = tools, p["pid"]
    got = {f: file_sha(os.path.join(tools, f)) for f in pin_files}
    facts["files"] = got
    missing = sorted(f for f in pin_files if got[f] is None)
    facts["missing"] = missing
    if missing:
        fails.append("pinned file missing: %s (in %s, pulsard pid %d)" % (", ".join(missing), tools, p["pid"]))
    diff = sorted(f for f, h in pin_files.items() if got[f] is not None and got[f] != h)
    facts["differ"] = diff
    if diff:
        fails.append("the tools of pulsard pid %d (%s) differ from the kit pin in %s" % (p["pid"], tools, ", ".join(diff)))

    def text(f):
        try:
            with open(os.path.join(tools, f), errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""
    feat = {"both_op": '"both" if pad.sync' in text("pulsar_modules.py"),
            "set_both": "def set_both" in text("pulsar_loader.py")}
    facts["features"] = feat
    if not all(feat.values()):
        fails.append("the tools of pulsard pid %d lack the set fix (%s)" % (
            p["pid"], ", ".join(k for k, v in feat.items() if not v)))
    mt = [os.path.getmtime(os.path.join(tools, f)) for f in pin_files if got[f] is not None]
    facts["newest_mtime"] = max(mt) if mt else None
    facts["started"] = p["started"]
    if p["started"] is None:
        fails.append("the start time of pulsard (pid %d) cannot be read" % p["pid"])
    elif mt and p["started"] + START_TOLERANCE < max(mt):
        fails.append("pulsard (pid %d) started before its tools were installed: it runs the old code; restart it "
                     "(reboot, as install.sh asks). Process start %s, newest pinned file %s (%.1f s later; "
                     "tolerance %.0f s; a large gap with no install since points at clock skew)" % (
                         p["pid"], stamp(p["started"]), stamp(max(mt)), max(mt) - p["started"], START_TOLERANCE))
    return fails, facts


CARD_BOARD = "pulsar2"  # pulsard status "board" = BoardType.name (fork f13e583 pulsard.py:441, pulsar_boards.py:30)


def board_check(board):
    """The kit targets the Pulsar II only: a second card's pulsard (e.g. the SCOPE SP's, board "scope", reached by a
    PULSARD_SOCKET pointing at /run/pulsard-scope.sock) has its own DSP 3 and DSP 4. Returns None if the board is
    "pulsar2", or "mock" in a rehearsal against the mock; otherwise the reason to refuse."""
    if board == CARD_BOARD or (board == "mock" and rehearsal(board)):
        return None
    return "the daemon on %s reports board %r, not %r: this kit runs on the Pulsar II only" % (SOCK, board, CARD_BOARD)


def driver_verdict(fails, facts, pin):
    """The follow-up line of preflight, t3 and xdsp. "is not the kit pin" only when pinned files were compared and
    differ; otherwise why the driver could not be verified."""
    if not fails:
        return None
    if facts.get("differ"):
        return "the running driver is not the kit pin %s" % pin[:7]
    return "driver not verified: %s" % fails[0]


def running_driver(run, a, board):
    """Preflight, t3 and xdsp of a kit with "driver_check": "running": record and judge the pulsard behind SOCK.
    Returns the verdict line (None if verified)."""
    ex = expected()
    procs = running_pulsard(proc_root(board))
    peer, err = socket_peer(SOCK)
    fails, facts = driver_check(procs, ex["fork_pin"]["files"], peer, err, SOCK)
    run.event("running_driver", facts=facts, fails=fails)
    for q in facts["others"]:
        run.say("note: another pulsard runs, pid %d, %s (not behind %s; not checked)" % (q["pid"], q["script"], SOCK))
    if facts.get("tools") and a.tools and os.path.realpath(facts["tools"]) != os.path.realpath(a.tools):
        run.say("note: the running pulsard's tools are %s, --tools is %s" % (facts["tools"], a.tools))
    for f in fails:
        run.say("running driver: " + f, fail=True)
    if not fails:
        run.say("running driver: pulsard pid %d behind %s, tools %s equal the kit pin %s (%d files), set fix present, "
                "started after the install" % (facts["pid"], SOCK, facts["tools"], ex["fork_pin"]["commit"][:7],
                                               len(facts["files"])))
    return driver_verdict(fails, facts, ex["fork_pin"]["commit"])


def tear_count(c0, c1, sets):
    """Set-tear probe: the module's change counter before (c0) and after (c1) `sets` new values. Returns
    (changes, excess): excess 0 = every set reached the module whole; otherwise even, at least 2 per torn set
    (a set seen as new, old, new adds 2; one seen torn more than once adds more)."""
    changes = (c1 - c0) & 0xFFFFFFFF
    return changes, changes - sets


def lag_verdict(src, dst, max_lag):
    """Lags (src[t] - dst[t]) mod 2^32 of two traced counters. Returns (verdict, facts): "one" (a single lag L in
    0..max_lag), "alternating" (two lags in 0..max_lag, one per sample parity: a timing finding, recorded, e.g. a
    transfer that lands between the two halves of an I7 pair) or "none" (anything else: a failure)."""
    lags = [(s - d) & 0xFFFFFFFF for s, d in zip(src, dst)]
    hist = {}
    for v in lags:
        hist[v] = hist.get(v, 0) + 1
    facts = {"histogram": {str(k): v for k, v in sorted(hist.items())[:8]}}
    if len(hist) == 1 and lags[0] <= max_lag:
        facts["lag"] = lags[0]
        return "one", facts
    by_parity = [sorted(set(lags[p::2])) for p in (0, 1)]
    if len(hist) == 2 and all(len(x) == 1 for x in by_parity) and max(hist) <= max_lag:
        facts["lags_by_parity"] = [x[0] for x in by_parity]
        return "alternating", facts
    return "none", facts


def xdsp_judge(dst0, dst1, src0, loop, const, max_lag):
    """Cross-DSP traces (D-052), lists of 32-bit words of the same traced samples: dst0/dst1 = t7_rd's outputs on
    DSP 4, src0 = t7_cnt's counter on DSP 3, loop = t7_cnt's out2 (t7_rd's out0 wired back to DSP 3). Returns
    (failures, facts):
    - the counter must add 1 per traced sample (mod 2^32): the trace sees every sample once;
    - dst1 must equal `const` in every sample (the value crosses unchanged);
    - forward: src0 - dst0 must be one lag in 0..max_lag, or two lags alternating by sample parity (recorded as a
      timing finding). It is trace-relative: the two DSPs' outputs reach the trace by different paths, so it is the
      latency only if both are captured in the same phase (HYP);
    - round trip: src0 - loop, both outputs of DSP 3 (one timebase), same rule, with 2 * max_lag."""
    fails, facts = [], {"samples": len(src0)}
    if len(src0) < 64 or any(len(x) != len(src0) for x in (dst0, dst1, loop)):
        return ["trace too short or channels of different length (%d, %d, %d, %d)" % (
            len(dst0), len(dst1), len(src0), len(loop))], facts
    steps = sorted({(b - a) & 0xFFFFFFFF for a, b in zip(src0, src0[1:])})
    facts["counter_steps"] = steps[:8]
    if steps != [1]:
        fails.append("the DSP 3 counter does not add 1 per traced sample (steps %s)" % steps[:8])
    bad = sum(w != const for w in dst1)
    facts["const_bad"] = bad
    if bad:
        fails.append("DSP 4 copy of the constant differs in %d of %d samples" % (bad, len(dst1)))
    for key, other, lim in (("forward", dst0, max_lag), ("round_trip", loop, 2 * max_lag)):
        v, f = lag_verdict(src0, other, lim)
        facts[key] = dict(f, verdict=v)
        if v == "none":
            fails.append("%s: no single latency in 0..%d samples and no two alternating (seen %s)" % (
                key.replace("_", " "), lim, f["histogram"]))
    return fails, facts


def chain_row_verdict(got, want, leak):
    """rnd32 step (D-053): one chain module's peeked outputs `got` ([[half0, half1], ...]) against the expected words
    `want` and the words a missing MODE1 restore before it would give (`leak`). Returns "ok", "leak" (both halves of
    every output equal the leak words, which differ from the expected ones) or "differ"."""
    if all(g == [w, w] for g, w in zip(got, want)) and len(got) == len(want):
        return "ok"
    if leak != want and len(got) == len(leak) and all(g == [w, w] for g, w in zip(got, leak)):
        return "leak"
    return "differ"


def chain_trace_judge(data, want, leak):
    """rnd32 step (D-053): traced words of the chain's outputs over many samples, one list per channel, against the
    expected word of each channel (`want`) and the word a missing MODE1 restore would give (`leak`). Every sample of
    every channel must equal its expected word (HV-rnd32-restore over many samples; a nested interrupt that left RND32
    set would show as the leak word; HV-rnd32-nest is recorded only, see cmd_rnd32). Returns (failures, facts)."""
    fails, facts = [], {"samples": len(data[0]) if data else 0, "bad": [], "leak_like": []}
    if not data or len(data[0]) < 64 or any(len(x) != len(data[0]) for x in data) or len(data) != len(want):
        return ["trace too short or channels of different length (%s)" % [len(x) for x in data]], facts
    for ch, (xs, w, lk) in enumerate(zip(data, want, leak)):
        bad = sum(x != w for x in xs)
        like = sum(x == lk for x in xs) if lk != w else 0
        facts["bad"].append(bad)
        facts["leak_like"].append(like)
        if bad:
            fails.append("channel %d: %d of %d samples differ from %08x (%d equal the no-restore word %08x)" % (
                ch, bad, len(xs), w, like, lk))
    return fails, facts


def slots_in_block(slots, base, nslots):
    """Distinct even slot addresses inside one DSP's sync block [base + 4, base + 4 + 2 * nslots)."""
    return len(set(slots)) == len(slots) and all(v % 2 == 0 and base + 4 <= v < base + 4 + 2 * nslots for v in slots)


# ---------------------------------------------------------------- steps
def expected():
    return json.load(open(os.path.join(HERE, "expected.json")))


def check_kit(run):
    bad = 0
    for line in open(os.path.join(HERE, "SHA256SUMS")):
        h, name = line.split()
        p = os.path.join(HERE, name)
        if not os.path.exists(p) or sha(p) != h:
            run.say("kit file %s missing or changed" % name, fail=True)
            bad += 1
    if not bad:
        run.say("kit files: all hashes match SHA256SUMS")
    return not bad


def cmd_preflight(a):
    run = Run("preflight")
    check_kit(run)
    info = {"uname": platform.uname()._asdict(), "python": sys.version, "user": os.environ.get("USER"),
            "groups": subprocess.run(["id"], capture_output=True, text=True).stdout.strip()}
    try:
        info["os_release"] = open("/etc/os-release").read()
    except OSError:
        pass
    info["tools"] = {}
    for f in sorted(os.listdir(a.tools)):
        if f.endswith(".py"):
            info["tools"][f] = sha(os.path.join(a.tools, f))
    g = subprocess.run(["git", "--no-optional-locks", "-C", a.tools, "log", "-1", "--format=%H %s"], capture_output=True,
                       text=True)
    info["git_head"] = g.stdout.strip() or g.stderr.strip()
    gs = subprocess.run(["git", "--no-optional-locks", "-C", a.tools, "status", "--short"], capture_output=True, text=True)
    info["git_status"] = gs.stdout
    info["dsp_dir"] = a.dsp_dir
    info["os_images"] = {}
    for d in range(6):
        p = os.path.join(a.dsp_dir, "puls2os%d.21k" % d)
        info["os_images"]["puls2os%d.21k" % d] = sha(p) if os.path.exists(p) else None
    for name in sorted(expected()["modules"]):
        p = os.path.join(a.dsp_dir, name)
        if os.path.exists(p):
            same = sha(p) == expected()["modules"][name]["sha256"]
            run.say("DSP dir already has %s (%s)" % (name, "identical to the kit" if same else "DIFFERENT: t1/t2 refuse"),
                    fail=not same)
    run.save("preflight.json", info)
    run.say("snd-pulsar tools: %s" % info["git_head"])
    pin = expected()["fork_pin"]
    run.say(driver_line(info["git_head"], pin["commit"]))
    if not pin["files"]:
        run.say("this kit has no fork pin (built for offline replay only): do not run it on the card", fail=True)
    for f, h in pin["files"].items():
        got = info["tools"].get(f)
        run.say("%s %s the fork pin %s" % (f, "matches" if got == h else "DIFFERS from", pin["commit"][:7]))
    board = None
    try:
        d = Daemon(run)
        st = d.req(cmd="status")
        board = st.get("board")
        run.save("status.json", st)
        run.say("pulsard: board %s, rate %s, socket %s" % (st.get("board"), st.get("rate"), SOCK))
        if expected().get("driver_check") == "running" and board_check(board):
            run.say(board_check(board) + ": t3, xdsp and rnd32 refuse", fail=True)
        d3 = d.dsp(st)
        run.say("DSP3: %d modules, cycles %d of %d, PM free %d, DM free %d" % (
            d3["modules"], d3["cycles"], d3["budget"], d3["pm_free"], d3["dm_free"]))
        if d3["modules"]:
            run.say("DSP3 is not empty: t1/t2 refuse", fail=True)
        if "m2" in expected() and poke_problem(st):
            run.say(poke_problem(st) + ": m2 refuses", fail=True)
        if "xdsp" in expected():
            d4 = d.dsp(st, 4)
            run.say("DSP4: %d modules, cycles %d of %d, PM free %d, DM free %d" % (
                d4["modules"], d4["cycles"], d4["budget"], d4["pm_free"], d4["dm_free"]))
            if d4["modules"]:
                run.say("DSP4 is not empty: xdsp refuses", fail=True)
        w1 = d.word(0, sym="wclk")
        time.sleep(0.3)
        w2 = d.word(0, sym="wclk")
        run.say("wclk advancing: %s (%d -> %d)" % (w1 != w2, w1, w2), fail=w1 == w2)
        run.say("trace node present: %s" % any(n["id"] == "trace" for n in st["nodes"]))
    except (OSError, DaemonError) as e:
        run.say("pulsard not reachable (%s): t1/t2 need it" % e, fail=True)
    why = running_driver(run, a, board) if expected().get("driver_check") == "running" else None
    if why:
        run.say("%s: t3, xdsp and rnd32 refuse" % why, fail=True)
    return run.close()


def tools_sync_span(tools):
    """Words between two DSPs' sync blocks in the installed tools: pulsar_boards.PULSAR2.sync_span (0x40 from fork
    f13e583, pulsar_boards.py:30), or the older fixed 0x20 (TCB_SPAN) when the tools predate it."""
    sys.dont_write_bytecode = True
    if tools not in sys.path:
        sys.path.insert(0, tools)
    try:
        import pulsar_boards
        return int(getattr(pulsar_boards.PULSAR2, "sync_span", 0x20))
    except Exception:  # noqa: BLE001 (older tools: no board table)
        return 0x20


def span_kw(pm):
    """PlutoDsp takes sync_span from f13e583 on (pulsar_modules.py:388); older tools do not."""
    import inspect
    if "sync_span" not in inspect.signature(pm.PlutoDsp.__init__).parameters:
        return {}
    import pulsar_boards
    return {"last": pulsar_boards.PULSAR2.num_dsp - 1, "sync_span": pulsar_boards.PULSAR2.sync_span}


def import_loader(tools):
    sys.dont_write_bytecode = True  # never write into the operator's snd-pulsar checkout
    sys.path.insert(0, tools)
    import pulsar_modules as pm  # the operator's installed copy, never shipped with the kit
    return pm


def cmd_t0(a):
    run = Run("t0")
    if not check_kit(run):
        return run.close()
    pm = import_loader(a.tools)
    ex = expected()
    for name, m in sorted(ex["modules"].items()):
        path = os.path.join(HERE, "modules", name)
        n = m.get("dsp", DSP)  # t7_rd is loaded on DSP 4 (D-052): dry-link it against that DSP's OS image
        p = subprocess.run([sys.executable, "-B", os.path.join(a.tools, "pulsar_modules.py"), "link", path, "--dsp", str(n),
                            "--ops", "--disasm", "--dsp-dir", a.dsp_dir], capture_output=True, text=True)
        run.save("link-%s.txt" % name, p.stdout + "\n--- stderr\n" + p.stderr)
        if p.returncode:
            run.say("%s: dry link exit %d: %s" % (name, p.returncode, p.stderr.strip()[-200:]), fail=True)
            continue
        if "outside allocated PM: 0" not in p.stdout:
            run.say("%s: branch-target check reports targets outside allocated PM" % name, fail=True)
        try:
            d = pm.PlutoDsp(os.path.join(a.dsp_dir, "puls2os%d.21k" % n), n, a.dsp_dir, **span_kw(pm))
            mod, ops = d.load(path, allow_unresolved=True)
        except Exception as e:  # noqa: BLE001 (record whatever the installed loader says)
            run.say("%s: installed loader refused: %r" % (name, e), fail=True)
            continue
        unresolved = sorted(getattr(mod, "unresolved", []) or [])
        if unresolved:
            run.say("%s: unresolved %s" % (name, unresolved), fail=True)
        base = {"seg_sync": mod.base["seg_sync"], "seg_mod": mod.base["seg_mod"]}
        ext = {"ret_sync": d.sym("ret_sync")}
        for i in range(m["numIn"]):
            ext["input%d" % i] = d.sym("_null")
        coff = read_coff(path)
        want = relocate(coff, base, ext)
        code = [o for o in ops if o[0] == "code"]
        data = [o for o in ops if o[0] == "data" and o[2] == base["seg_mod"]]
        patches = [o for o in ops if o[0] == "patch"]
        sets = [o for o in ops if o[0] == "set"]
        rec = {"base": base, "ret_sync": ext["ret_sync"], "_null": d.sym("_null"),
               "ops": [[o[0], o[1]] + [x if not isinstance(x, (bytes, bytearray)) else x.hex() for x in o[2:]] for o in ops]}
        run.save("ops-%s.json" % name, rec)
        ok = True
        if len(code) != 1 or code[0][2] != base["seg_sync"]:
            run.say("%s: expected one UploadCode at the seg_sync base, got %d" % (name, len(code)), fail=True)
            continue
        got = [int.from_bytes(code[0][3][k:k + 6], "big") for k in range(0, len(code[0][3]), 6)]
        for pa in patches:
            for site in pa[2]:
                k = site - base["seg_sync"]
                if not 0 <= k < len(want["seg_sync"]):
                    run.say("%s: patch site 0x%x outside the module" % (name, site), fail=True)
                    ok = False
                    continue
                want["seg_sync"][k] = (want["seg_sync"][k] & ~0xFFFFFF) | (pa[3] & 0xFFFFFF)
                if k not in m["exit_sites"] or pa[3] != ext["ret_sync"]:
                    run.say("%s: unexpected patch 0x%x := 0x%x" % (name, site, pa[3]), fail=True)
                    ok = False
        if got != want["seg_sync"]:
            diff = [(k, "%012x" % g, "%012x" % w) for k, (g, w) in enumerate(zip(got, want["seg_sync"])) if g != w]
            run.say("%s: relocated code differs from the kit's own relocation %s" % (name, diff[:4]), fail=True)
            ok = False
        if len(data) != 1 or [x & 0xFFFFFFFF for x in data[0][3]] != want["seg_mod"]:
            run.say("%s: seg_mod upload differs from the kit's own relocation" % name, fail=True)
            ok = False
        fs = [o for o in sets if "_firstsync" in str(o[4]) or o[2] == d.sym("_firstsync")]
        if not fs or fs[-1][3] != base["seg_sync"]:
            run.say("%s: _firstsync is not set to the module entry" % name, fail=True)
            ok = False
        if not (PM_HEAP[0] <= base["seg_sync"] < PM_HEAP[1] and DM_HEAP[0] <= base["seg_mod"] < DM_HEAP[1]):
            run.say("%s: placement outside the heaps" % name, fail=True)
            ok = False
        if ok:
            run.say("%s: dry link ok on DSP %d at PM 0x%04x / DM 0x%04x, %d words equal the kit's own relocation" % (
                name, n, base["seg_sync"], base["seg_mod"], len(got)))
    return run.close()


def install(run, a, names):
    for name in names:
        src, dst = os.path.join(HERE, "modules", name), os.path.join(a.dsp_dir, name)
        if os.path.exists(dst):
            if sha(dst) != sha(src):
                raise SystemExit("refusing: %s exists in the DSP dir with other content" % dst)
            continue
        shutil.copyfile(src, dst)
        run.event("installed", file=dst, sha256=sha(dst))


def baseline(run, d):
    st = d.req(cmd="status")
    run.save("baseline-status.json", st)
    proj = d.req(cmd="save_project")
    run.save("baseline-project.json", proj)
    shutil.copyfile(os.path.join(run.dir, "baseline-project.json"), os.path.join(HERE, "results", "baseline-project.json"))
    d3 = d.dsp(st)
    if d3["modules"]:
        run.say("DSP3 is not empty", fail=True)
        sys.exit(run.close())
    return st, d3


M1_ADDR = 0xC40D  # the OS word _tcount (fork f13e583 docs/dsp_boot_analysis.md:553-560, :697; D-055)
M1_LABEL = "M1 (record only, D-055; meaning HYP)"


def signed32(w):
    w &= 0xFFFFFFFF
    return w - (1 << 32) if w & 0x80000000 else w


def m1_record(run, d, ex, state, cycles, base=None, n=8, spacing=0.025):
    """Round 9 M1 (D-055): read DSP 3's OS word _tcount (DM 0xC40D) n times, `spacing` seconds apart, with the same
    `peek` the kit uses for every other word (a GetValue: the OS reads DM(a) and acks). Nothing is written. ret_sync
    keeps _tcount = MIN(-TCOUNT0, _tcount), TCOUNT0 being timer 0, zeroed at each sample interrupt (pin notes
    above); that it holds minus the longest chain time is HYP. Record only: never a failure, never changes RESULT.
    Prints the raw words, their signed values, min/max, the change from `base` (the baseline's signed values) and
    the modules' header syncCycles sum (pulsard's DSP 3 cycles) next to it. Returns the signed values (or None)."""
    if not ex.get("m1"):
        return None
    run.event("m1_begin", state=state)
    words = []
    try:
        for k in range(n):
            if k:
                time.sleep(spacing)
            words.append(d.req(cmd="peek", dsp=DSP, addr=M1_ADDR, count=1)["words"][0]["value"] & 0xFFFFFFFF)
    except DaemonError as e:
        run.event("m1_end", state=state, error=str(e))
        run.say("%s %s: peek of DM 0x%04x failed (%s); recorded, not judged" % (M1_LABEL, state, M1_ADDR, e))
        return None
    run.event("m1_end", state=state, words=words, cycles=cycles)
    sv = [signed32(w) for w in words]
    ch = "" if not base else "; change from baseline %+d to %+d" % (min(sv) - max(base), max(sv) - min(base))
    run.say("%s %s: DM 0x%04x words %s, signed %s, min %d, max %d%s; header syncCycles sum %d" % (
        M1_LABEL, state, M1_ADDR, ["%08x" % w for w in words], sv, min(sv), max(sv), ch, cycles))
    return sv


def alive(d):
    w1 = d.word(0, sym="wclk")
    time.sleep(0.2)
    return d.word(0, sym="wclk") != w1


def cmd_t1(a):
    run = Run("t1")
    if not check_kit(run):
        return run.close()
    ex = expected()
    noop = ex["noop"]
    m = ex["modules"][noop]
    d = Daemon(run)
    st, base3 = baseline(run, d)
    base_ids = {n["id"] for n in st["nodes"]}
    first0 = d.word(DSP, sym="_firstsync")
    run.say("baseline DSP3: cycles %d, PM free %d, DM free %d, _firstsync 0x%x" % (
        base3["cycles"], base3["pm_free"], base3["dm_free"], first0))
    confirm(run, "copy %s into %s, then load and unload it 3 times on DSP 3" % (noop, a.dsp_dir))
    install(run, a, [noop])
    for cyc in range(3):
        nid = None
        try:
            with HoldSigint():
                nid = d.req(cmd="load", file=noop, dsp=DSP, name="LabNoop")["id"]
            time.sleep(a.wait)
            s1 = d.dsp()
            f1 = d.word(DSP, sym="_firstsync")
            run.save("loaded-%d.json" % cyc, d.req(cmd="status"))
            dl = (s1["modules"] - base3["modules"], s1["cycles"] - base3["cycles"],
                  base3["pm_free"] - s1["pm_free"], base3["dm_free"] - s1["dm_free"])
            want = (1, m["syncCycles"], m["pm_words"], m["dm_words"])
            run.say("cycle %d loaded %s: modules +%d, cycles +%d, PM -%d, DM -%d (expected +%d +%d -%d -%d); _firstsync 0x%x" % (
                cyc, nid, *dl, *want, f1), fail=dl != want or f1 == first0)
            if not alive(d):
                run.say("wclk stopped: abort", fail=True)
                break
        finally:
            with HoldSigint(final=True):
                if nid:
                    try:
                        d.req(cmd="unload", id=nid)
                    except DaemonError as e:
                        run.say("unload %s: %s" % (noop, e), fail=True)
                back_to_baseline(run, d, base_ids, base3)
        time.sleep(a.wait)
        s2 = d.dsp()
        f2 = d.word(DSP, sym="_firstsync")
        same = all(s2[k] == base3[k] for k in ("modules", "cycles", "pm_free", "dm_free")) and f2 == first0
        run.say("cycle %d unloaded: back to baseline: %s (_firstsync 0x%x)" % (cyc, same, f2), fail=not same)
        if not same or not alive(d):
            run.say("not back to baseline or wclk stopped: abort; run `restore`", fail=True)
            break
    run.save("final-status.json", d.req(cmd="status"))
    return run.close()


def cmd_t2(a):
    run = Run(a.step)
    if not check_kit(run):
        return run.close()
    ex = expected()
    d = Daemon(run)
    st, base3 = baseline(run, d)
    base_ids = {n["id"] for n in st["nodes"]}
    trace = any(n["id"] == "trace" for n in st["nodes"])
    run.say("trace node present: %s" % trace)
    if not trace:
        run.say("no trace node (driver without signal traces): outputs cannot be moved to sync slots; T2 not run",
                fail=True)
        return run.close()
    why = board_check(st.get("board")) if ex.get("driver_check") == "running" else None
    why = why or (running_driver(run, a, st.get("board")) if ex.get("driver_check") == "running" else None)
    if why:
        run.say("%s; t3 not run (see README, install)" % why, fail=True)
        return run.close()
    kernels = list(ex["t2"])
    tear = ex.get("tear")
    confirm(run, "copy %d kernel modules into %s and run them one at a time on DSP 3 (outputs to trace only)" % (
        len(kernels) + (1 if tear else 0), a.dsp_dir))
    install(run, a, kernels + ([tear["module"]] if tear else []))
    m1base = m1_record(run, d, ex, "baseline, DSP 3 empty", base3["cycles"])
    for name in kernels:
        m, rows = ex["modules"][name], ex["t2"][name]
        nid, wired = None, []
        try:
            with HoldSigint():
                nid = d.req(cmd="load", file=name, dsp=DSP, name=m["title"])["id"]
            s1 = d.dsp()
            if s1["cycles"] - base3["cycles"] != m["syncCycles"]:
                run.say("%s: DSP3 cycles +%d, expected +%d" % (name, s1["cycles"] - base3["cycles"], m["syncCycles"]), fail=True)
            m1_record(run, d, ex, "t3 after loading %s" % name, s1["cycles"], m1base)
            local = [d.req(cmd="peek", id=nid, pad="so", index=j)["words"][0]["addr"] for j in range(m["numSyncOut"])]
            if trace:
                for j in range(m["numSyncOut"]):
                    d.req(cmd="connect", src=nid, out=j, dst="trace", **{"in": j})
                    wired.append(j)
            slots = [d.req(cmd="peek", id=nid, pad="so", index=j)["words"][0]["addr"] for j in range(m["numSyncOut"])]
            # an output read in place (not moved to a slot) aliases its neighbour through I7: refuse to judge it
            moved = trace and all(sl != lo and sl % 2 == 0 for sl, lo in zip(slots, local)) and len(set(slots)) == len(slots)
            run.event("slots", module=name, local=local, slots=slots, moved=moved)
            if not moved:
                run.say("%s: outputs not moved to sync slots (local %s, after connect %s): rows not judged" % (
                    name, ["0x%04x" % x for x in local], ["0x%04x" % x for x in slots]), fail=True)
                continue
            good = rec = 0
            for r in rows:
                for i, v in enumerate(r["in"]):
                    d.req(cmd="set", id=nid, value=v, **{"in": i})
                time.sleep(a.settle)
                got = []
                for j, slot in enumerate(slots):
                    w = d.req(cmd="peek", dsp=DSP, addr=slot, count=2)["words"]
                    got.append([x["value"] & 0xFFFFFFFF for x in w])
                if r["out"] is None:  # T3: outside the contract, recorded only (both halves must still agree)
                    rec += 1
                    run.event("row", module=name, tag=r["tag"], inputs=r["in"], want=None, got=got, ok=None, source=r["source"])
                    run.say("%s %s: RECORD in %s got %s (%s)" % (name, r["tag"], ["%08x" % x for x in r["in"]],
                            [["%08x" % y for y in g] for g in got], r["source"]),
                            fail=halves_differ(got, m.get("astat_outputs", ())))
                    continue
                ok = all(g == [e, e] for g, e in zip(got, r["out"]))
                good += ok
                run.event("row", module=name, tag=r["tag"], inputs=r["in"], want=r["out"], got=got, ok=ok, source=r["source"])
                if not ok:
                    run.say("%s %s: in %s got %s want %s (%s)" % (name, r["tag"], ["%08x" % x for x in r["in"]],
                            [["%08x" % y for y in g] for g in got], ["%08x" % x for x in r["out"]], r["source"]), fail=True)
            if rec:
                run.say("%s: %d/%d judged rows equal, %d recorded, outputs at slots %s" % (
                    name, good, len(rows) - rec, rec, ["0x%04x" % s for s in slots]))
            else:
                kinds = {}
                for r in rows:  # the row labels (e.g. "HV-rnd32-switch differ" / "... same"), counted
                    lab = r["source"].split(";")[0]
                    kinds[lab] = kinds.get(lab, 0) + 1
                run.say("%s: %d/%d rows equal (%s), outputs at slots %s" % (
                    name, good, len(rows), ", ".join("%d %s" % (v, k) for k, v in sorted(kinds.items())),
                    ["0x%04x" % s for s in slots]))
            if not alive(d):
                run.say("wclk stopped: abort", fail=True)
                break
        except DaemonError as e:
            run.say("%s: %s" % (name, e), fail=True)
            break
        finally:
            with HoldSigint(final=True):
                for j in wired:
                    try:
                        d.req(cmd="disconnect", dst="trace", **{"in": j})
                    except DaemonError as e:
                        run.say("disconnect trace %d: %s" % (j, e), fail=True)
                if nid:
                    try:
                        d.req(cmd="unload", id=nid)
                    except DaemonError as e:
                        run.say("unload %s: %s" % (name, e), fail=True)
                back = back_to_baseline(run, d, base_ids, base3)
        if not back:
            run.say("%s: DSP3 not back to baseline after unload: abort; run `restore`" % name, fail=True)
            break
    if tear:  # only on a running DSP 3 that is back at its baseline
        if alive(d) and all(d.dsp()[k] == base3[k] for k in ("modules", "cycles")):
            run_tear(run, d, a, ex, base3, base_ids)
        else:
            run.say("%s: not run (wclk stopped or DSP3 not at its baseline)" % tear["module"], fail=True)
    run.save("final-status.json", d.req(cmd="status"))
    return run.close()


def run_tear(run, d, a, ex, base3, base_ids):
    """D-052: the set-tear probe on DSP 3, recorded only (see tear_count)."""
    t = ex["tear"]
    name, m = t["module"], ex["modules"][t["module"]]
    nid, wired = None, []
    try:
        with HoldSigint():
            nid = d.req(cmd="load", file=name, dsp=DSP, name=m["title"])["id"]
        s1 = d.dsp()
        if s1["cycles"] - base3["cycles"] != m["syncCycles"]:
            run.say("%s: DSP3 cycles +%d, expected +%d" % (name, s1["cycles"] - base3["cycles"], m["syncCycles"]), fail=True)
        local = [d.req(cmd="peek", id=nid, pad="so", index=j)["words"][0]["addr"] for j in range(m["numSyncOut"])]
        for j in range(m["numSyncOut"]):
            d.req(cmd="connect", src=nid, out=j, dst="trace", **{"in": j})
            wired.append(j)
        slots = [d.req(cmd="peek", id=nid, pad="so", index=j)["words"][0]["addr"] for j in range(m["numSyncOut"])]
        if any(sl == lo or sl % 2 for sl, lo in zip(slots, local)):
            run.say("%s: outputs not moved to sync slots: not recorded" % name, fail=True)
            return
        d.req(cmd="set", id=nid, value=t["first"], **{"in": 0})
        time.sleep(max(a.settle, t["settle"]))
        c0 = [w["value"] & 0xFFFFFFFF for w in d.req(cmd="peek", dsp=DSP, addr=slots[0], count=2)["words"]]
        for v in t["values"]:
            d.req(cmd="set", id=nid, value=v, **{"in": 0})
            time.sleep(t["settle"])
        time.sleep(max(a.settle, t["settle"]))
        c1 = [w["value"] & 0xFFFFFFFF for w in d.req(cmd="peek", dsp=DSP, addr=slots[0], count=2)["words"]]
        seen = [w["value"] & 0xFFFFFFFF for w in d.req(cmd="peek", dsp=DSP, addr=slots[1], count=2)["words"]]
        changes, excess = tear_count(c0[0], c1[0], len(t["values"]))
        run.event("tear", module=name, c0=c0, c1=c1, seen=seen, sets=len(t["values"]), changes=changes, excess=excess)
        run.say("tear %s: RECORD %d sets, %d input changes seen by the module, excess %d (0: every set whole; otherwise "
                "even, at least 2 per torn set); counter %s -> %s, last input %s" % (name, len(t["values"]), changes, excess,
                ["%08x" % x for x in c0], ["%08x" % x for x in c1], ["%08x" % x for x in seen]))
    except DaemonError as e:
        run.say("%s: %s" % (name, e), fail=True)
    finally:
        with HoldSigint(final=True):
            for j in wired:
                try:
                    d.req(cmd="disconnect", dst="trace", **{"in": j})
                except DaemonError as e:
                    run.say("disconnect trace %d: %s" % (j, e), fail=True)
            if nid:
                try:
                    d.req(cmd="unload", id=nid)
                except DaemonError as e:
                    run.say("unload %s: %s" % (name, e), fail=True)
            back_to_baseline(run, d, base_ids, base3)


MODE1_BITS = {0: "BR8", 1: "BR0", 2: "SRCU", 3: "SRD1H", 4: "SRD1L", 5: "SRD2H", 6: "SRD2L", 7: "SRRFH", 10: "SRRFL",
              11: "NESTM", 12: "IRPTEN", 13: "ALUSAT", 14: "SSE", 15: "TRUNC", 16: "RND32"}  # TR Table E-6


def cmd_mode1(a):
    """T2b (DOMAIN_V11 HV-mode1bits): a module whose only output is DM(_out0, I7) = MODE1, read in both halves."""
    run = Run("mode1")
    if not check_kit(run):
        return run.close()
    ex = expected()
    if "mode1" not in ex:
        run.say("this kit has no MODE1 read-back module (T2b kits only)", fail=True)
        return run.close()
    spec = ex["mode1"]
    name, m = spec["module"], ex["modules"][spec["module"]]
    d = Daemon(run)
    st, base3 = baseline(run, d)
    if not any(n["id"] == "trace" for n in st["nodes"]):
        run.say("no trace node: the output cannot be moved to a sync slot; not run", fail=True)
        return run.close()
    confirm(run, "copy %s into %s, load it on DSP 3 %d times and read MODE1" % (name, a.dsp_dir, spec["repeat"]))
    install(run, a, [name])
    words = []
    for k in range(spec["repeat"]):
        nid, wired = None, False
        try:
            nid = d.req(cmd="load", file=name, dsp=DSP, name=m["title"])["id"]
            s1 = d.dsp()
            if s1["cycles"] - base3["cycles"] != m["syncCycles"]:
                run.say("DSP3 cycles +%d, expected +%d" % (s1["cycles"] - base3["cycles"], m["syncCycles"]), fail=True)
            local = d.req(cmd="peek", id=nid, pad="so", index=0)["words"][0]["addr"]
            d.req(cmd="connect", src=nid, out=0, dst="trace", **{"in": 0})
            wired = True
            slot = d.req(cmd="peek", id=nid, pad="so", index=0)["words"][0]["addr"]
            if slot == local or slot % 2:
                run.say("output not moved to a sync slot (local 0x%04x, after connect 0x%04x)" % (local, slot), fail=True)
                break
            time.sleep(a.settle)
            w = [x["value"] & 0xFFFFFFFF for x in d.req(cmd="peek", dsp=DSP, addr=slot, count=2)["words"]]
            run.event("mode1", cycle=k, slot=slot, words=w)
            words.append(w)
            if w[0] != w[1]:
                run.say("cycle %d: the two halves differ: %08x %08x" % (k, w[0], w[1]), fail=True)
            if not alive(d):
                run.say("wclk stopped: abort", fail=True)
                break
        finally:
            if wired:
                d.req(cmd="disconnect", dst="trace", **{"in": 0})
            if nid:
                d.req(cmd="unload", id=nid)
        s2 = d.dsp()
        if any(s2[x] != base3[x] for x in ("modules", "cycles")):
            run.say("DSP3 not back to baseline after unload: abort; run `restore`", fail=True)
            break
    if words:
        v = words[0][0]
        named = ", ".join("%s=%d" % (nm, (v >> b) & 1) for b, nm in sorted(MODE1_BITS.items()))
        run.say("MODE1 = 0x%08x (%s)" % (v, named))
        if any(w != words[0] for w in words):
            run.say("MODE1 differs between loads: %s" % [["%08x" % x for x in w] for w in words], fail=True)
        for b, want in sorted(spec["expect"].items(), key=lambda t: int(t[0])):
            got = (v >> int(b)) & 1
            if got == want:
                run.say("  %s (bit %s) = %d, as R1/D-033 expects" % (MODE1_BITS[int(b)], b, got))
            else:
                run.say(" %s (bit %s) = %d, R1/D-033 expects %d" % (MODE1_BITS[int(b)], b, got, want), fail=True)
        run.save("mode1.json", {"words": words, "mode1": v})
    run.save("final-status.json", d.req(cmd="status"))
    return run.close()


def cmd_xdsp(a):
    """D-052: a DSP 3 output read by a module on DSP 4 through DSP 3's sync block (module/SYNC-SLOTS.md)."""
    run = Run("xdsp")
    if not check_kit(run):
        return run.close()
    ex = expected()
    if "xdsp" not in ex:
        run.say("this kit has no cross-DSP plan", fail=True)
        return run.close()
    x = ex["xdsp"]
    s3, s4 = x["src_dsp"], x["dst_dsp"]
    ms, md = ex["modules"][x["src"]], ex["modules"][x["dst"]]
    d = Daemon(run)
    st = d.req(cmd="status")
    run.save("baseline-status.json", st)
    proj = d.req(cmd="save_project")
    run.save("baseline-project.json", proj)
    shutil.copyfile(os.path.join(run.dir, "baseline-project.json"), os.path.join(HERE, "results", "baseline-project.json"))
    base = {n: d.dsp(st, n) for n in (s3, s4)}
    if any(b["modules"] for b in base.values()):
        run.say("DSP%d or DSP%d is not empty: xdsp refuses" % (s3, s4), fail=True)
        return run.close()
    if not any(n["id"] == "trace" for n in st["nodes"]):
        run.say("no trace node (driver without signal traces): the latency cannot be measured; not run", fail=True)
        return run.close()
    why = board_check(st.get("board")) if ex.get("driver_check") == "running" else None
    why = why or (running_driver(run, a, st.get("board")) if ex.get("driver_check") == "running" else None)
    if why:
        run.say("%s; xdsp not run (see README, install)" % why, fail=True)
        return run.close()
    confirm(run, "copy %s and %s into %s, load %s on DSP %d and %s on DSP %d, wire DSP %d -> DSP %d and to trace" % (
        x["src"], x["dst"], a.dsp_dir, x["src"], s3, x["dst"], s4, s3, s4), PHRASE_X)
    install(run, a, [x["src"], x["dst"]])
    ns = nd = None
    traced, wired, back = [], [], []
    try:
        ns = d.req(cmd="load", file=x["src"], dsp=s3, name=ms["title"])["id"]
        nd = d.req(cmd="load", file=x["dst"], dsp=s4, name=md["title"])["id"]
        for n, m in ((s3, ms), (s4, md)):
            got = d.dsp(None, n)["cycles"] - base[n]["cycles"]
            run.say("DSP%d cycles +%d, expected +%d" % (n, got, m["syncCycles"]), fail=got != m["syncCycles"])
        d.req(cmd="set", id=ns, value=x["const"], **{"in": x["const_pad"]})
        local = [d.req(cmd="peek", id=ns, pad="so", index=o)["words"][0]["addr"] for o, _ in x["wires"]]
        for o, i in x["wires"]:
            d.req(cmd="connect", src=ns, out=o, dst=nd, **{"in": i})
            wired.append(i)
        bo, bi = x["back"]  # t7_rd out0 (DSP 4) -> t7_cnt input1 (DSP 3): the round trip
        d.req(cmd="connect", src=nd, out=bo, dst=ns, **{"in": bi})
        back.append(bi)
        slots = [d.req(cmd="peek", id=ns, pad="so", index=o)["words"][0]["addr"] for o, _ in x["wires"]]
        run.event("xslots", local=local, slots=slots)
        run.say("DSP%d outputs %s: local words %s, sync-block slots after connect %s" % (
            s3, [o for o, _ in x["wires"]], ["0x%04x" % v for v in local], ["0x%04x" % v for v in slots]))
        span, nsl = x["sync_span_pin"], x["slots_per_block_pin"]
        b3, b4 = 0xC080 + span * s3, 0xC080 + span * s4
        if any(sl == lo for sl, lo in zip(slots, local)) or not slots_in_block(slots, b3, nsl):
            run.say("DSP%d outputs not moved to distinct even slots of its sync block [0x%04x, 0x%04x): not judged" % (
                s3, b3 + 4, b3 + 4 + 2 * nsl), fail=True)
            raise DaemonError("no slots")
        tspan = tools_sync_span(a.tools)
        fresh = x.get("expect_slots_pin", [])
        run.say("DSP%d slots %s in its block [0x%04x, 0x%04x) (pin sync_span 0x%x, %d slots; --tools sync_span 0x%x); "
                "a fresh block gives %s: %s (recorded: pulsard reuses the slots t3 freed, FIFO)" % (
                    s3, ["0x%04x" % v for v in slots], b3 + 4, b3 + 4 + 2 * nsl, span, nsl, tspan,
                    ["0x%04x" % v for v in fresh], "same" if slots == fresh else "other slots"))
        blk = [w["value"] & 0xFFFFFFFF for w in d.req(cmd="peek", dsp=s3, addr=b3, count=min(span, 64))["words"]]
        run.event("xblock", dsp=s3, base=b3, span=span, words=blk)
        run.say("DSP%d sync block 0x%04x, %d words: %s ... (recorded)" % (s3, b3, len(blk),
                                                                       " ".join("%08x" % w for w in blk[:8])))
        tr = x["trace"]
        for src, out, ch in ((nd, 0, tr["dst_out0"]), (nd, 1, tr["dst_out1"]), (ns, 0, tr["src_out0"]),
                             (ns, 2, tr["src_loop"])):
            d.req(cmd="connect", src=src, out=out, dst="trace", **{"in": ch})
            traced.append(ch)
        dslots = [d.req(cmd="peek", id=nd, pad="so", index=o)["words"][0]["addr"] for o in (0, 1)]
        okd = slots_in_block(dslots, b4, nsl)
        run.event("xslots_dst", slots=dslots)
        run.say("DSP%d outputs 0, 1 (read by DSP%d and the trace) at %s: %s DSP%d's block [0x%04x, 0x%04x)" % (
            s4, s3, ["0x%04x" % v for v in dslots], "distinct even slots of" if okd else "NOT distinct even slots of",
            s4, b4 + 4, b4 + 4 + 2 * nsl), fail=not okd)
        time.sleep(a.settle)
        chans = [tr["dst_out0"], tr["dst_out1"], tr["src_out0"], tr["src_loop"]]
        pos = d.req(cmd="trace", **{"in": chans})["to"]
        time.sleep(max(a.window, 0.0))
        rep = d.req(cmd="trace", since=pos, **{"in": chans})
        import base64
        data = []
        for raw in rep["data"]:
            b = base64.b64decode(raw) if raw else b""
            data.append(list(struct.unpack("<%dI" % (len(b) // 4), b)))
        run.save("xdsp-trace.json", {"from": rep["from"], "to": rep["to"], "channels": chans, "data": data})
        fails, facts = xdsp_judge(data[0], data[1], data[2], data[3], x["const"], x["max_lag"])
        for f in fails:
            run.say("xdsp: " + f, fail=True)
        pk = [[w["value"] & 0xFFFFFFFF for w in d.req(cmd="peek", dsp=s3, addr=slots[1], count=2)["words"]]]
        pk.append([w["value"] & 0xFFFFFFFF for w in d.req(cmd="peek", dsp=s4, addr=dslots[1], count=2)["words"]])
        run.event("xpeek", words=pk, dst_out1=dslots[1])
        okc = all(p == [x["const"]] * 2 for p in pk)
        run.say("constant 0x%08x: DSP%d slot %s, DSP%d output %s: %s" % (x["const"], s3, ["%08x" % v for v in pk[0]], s4,
                ["%08x" % v for v in pk[1]], "equal" if okc else "DIFFERENT"), fail=not okc)
        run.save("xdsp.json", {"slots": slots, "dst_slots": dslots, "local": local, "facts": facts, "fails": fails,
                               "peek": pk})
        for key in ("forward", "round_trip"):
            f = facts.get(key, {})
            if f.get("verdict") == "alternating":
                run.say("xdsp: %s lag RECORDED as a timing finding: two lags by sample parity %s (histogram %s)" % (
                    key.replace("_", " "), f["lags_by_parity"], f["histogram"]))
        if not fails and okc and okd:
            fw, rt = facts["forward"], facts["round_trip"]
            run.say("xdsp: %d samples traced, counter +1 per sample, constant equal in every sample, latency %s samples "
                    "(trace-relative: DSP%d output -> DSP%d reader -> its output, HYP same capture phase), round trip "
                    "%s samples (DSP%d -> DSP%d -> DSP%d, both on DSP%d)" % (
                        facts["samples"], fw.get("lag", fw.get("lags_by_parity")), s3, s4,
                        rt.get("lag", rt.get("lags_by_parity")), s3, s4, s3, s3))
        if not alive(d):
            run.say("wclk stopped: abort", fail=True)
    except DaemonError as e:
        run.say("xdsp: %s" % e, fail=True)
    finally:
        for ch in traced:
            try:
                d.req(cmd="disconnect", dst="trace", **{"in": ch})
            except DaemonError as e:
                run.say("disconnect trace %d: %s" % (ch, e), fail=True)
        for i in wired:
            try:
                d.req(cmd="disconnect", dst=nd, **{"in": i})
            except DaemonError as e:
                run.say("disconnect DSP%d input %d: %s" % (s4, i, e), fail=True)
        for i in back:
            try:
                d.req(cmd="disconnect", dst=ns, **{"in": i})
            except DaemonError as e:
                run.say("disconnect DSP%d input %d: %s" % (s3, i, e), fail=True)
        for nid in (nd, ns):
            if nid:
                d.req(cmd="unload", id=nid)
    for n in (s3, s4):
        s2 = d.dsp(None, n)
        if any(s2[k] != base[n][k] for k in ("modules", "cycles")):
            run.say("DSP%d not back to baseline after unload: run `restore`" % n, fail=True)
    run.save("final-status.json", d.req(cmd="status"))
    return run.close()


def cmd_rnd32(a):
    """D-053 (DOMAIN_V17 HV-rnd32-restore; HV-rnd32-nest recorded only): the chain modules loaded together on DSP 3 in the kit's
    order, which pulsard runs in that order every sample (checked through _firstsync). --contract 17 modules (RND32 set inside, MODE1 restored
    before the exit) alternate with --contract 16 float modules (no MODE1 change, so they round with the card's
    RND32 = 0), and the MODE1 read-back module (labmode1) runs last. Each row sets the pads of every module, then
    judges every output (both halves); a word equal to what a missing restore would give is named. Then the outputs
    of the last row are traced for --window seconds: every sample must equal the expected word (HV-rnd32-restore over
    many samples; HV-rnd32-nest is recorded only: RTI restores MODE1 for IRQ2-0, timer and VIRPT, UM p. 3-48)."""
    run = Run("rnd32")
    if not check_kit(run):
        return run.close()
    ex = expected()
    if "chain" not in ex:
        run.say("this kit has no MODE1 chain", fail=True)
        return run.close()
    c = ex["chain"]
    d = Daemon(run)
    st, base3 = baseline(run, d)
    base_ids = {n["id"] for n in st["nodes"]}
    if not any(n["id"] == "trace" for n in st["nodes"]):
        run.say("no trace node (driver without signal traces): outputs cannot be moved to sync slots; not run", fail=True)
        return run.close()
    why = board_check(st.get("board")) if ex.get("driver_check") == "running" else None
    why = why or (running_driver(run, a, st.get("board")) if ex.get("driver_check") == "running" else None)
    if why:
        run.say("%s; rnd32 not run (see README, install)" % why, fail=True)
        return run.close()
    order = c["order"]
    confirm(run, "copy %d modules into %s and load them together on DSP 3 in the order %s (outputs to trace only)" % (
        len(order), a.dsp_dir, ", ".join(order)))
    install(run, a, order)
    nids, traced, chans = [], [], {}
    first0 = d.word(DSP, sym="_firstsync")
    try:
        first = []
        for name in order:
            with HoldSigint():  # the node id must reach nids even if Ctrl-C comes during the load (review S1)
                nids.append((name, d.req(cmd="load", file=name, dsp=DSP, name=ex["modules"][name]["title"])["id"]))
            first.append(d.word(DSP, sym="_firstsync"))
        # pulsard loads without `after` (fork f13e583 tools/pulsard.py:539-540), so the module goes to the end of the
        # host list (pulsar_modules.py:636-637, :641), and _activate (:669-680) sets _firstsync to its entry only when
        # no sync module runs before it (:675-677), else patches the exit of the module before it (:678-680). So
        # _firstsync must change at the first load and keep that entry: the chain starts with the first module and
        # runs in load order.
        okf = first[0] != first0 and all(f == first[0] for f in first)
        run.event("chain_firstsync", baseline=first0, after_each_load=first)
        run.say("_firstsync 0x%04x before, 0x%04x after loading %s, %s after every later load: the chain starts with %s%s" % (
            first0, first[0], order[0], "unchanged" if okf else "CHANGED %s" % ["0x%04x" % f for f in first],
            order[0], "" if okf else " NOT shown"), fail=not okf)
        got = d.dsp()["cycles"] - base3["cycles"]
        want = sum(ex["modules"][n]["syncCycles"] for n in order)
        run.say("DSP3 cycles +%d for the chain, expected +%d (the modules' syncCycles)" % (got, want), fail=got != want)
        slots, ch = {}, 0
        for name, nid in nids:
            m = ex["modules"][name]
            local = [d.req(cmd="peek", id=nid, pad="so", index=j)["words"][0]["addr"] for j in range(m["numSyncOut"])]
            chans[name] = []
            for j in range(m["numSyncOut"]):
                d.req(cmd="connect", src=nid, out=j, dst="trace", **{"in": ch})
                traced.append(ch)
                chans[name].append(ch)
                ch += 1
            slots[name] = [d.req(cmd="peek", id=nid, pad="so", index=j)["words"][0]["addr"] for j in range(m["numSyncOut"])]
            if any(sl == lo or sl % 2 for sl, lo in zip(slots[name], local)):
                run.say("%s: outputs not moved to sync slots (local %s, after connect %s): not judged" % (
                    name, local, slots[name]), fail=True)
                raise DaemonError("no slots")
        allslots = [v for n in order for v in slots[n]]
        if len(set(allslots)) != len(allslots):
            run.say("chain outputs share slots %s: not judged" % allslots, fail=True)
            raise DaemonError("shared slots")
        run.event("chain_slots", slots=slots)
        good = 0
        for r in c["rows"]:
            for name, nid in nids:
                for i, v in enumerate(r["in"][name]):
                    d.req(cmd="set", id=nid, value=v, **{"in": i})
            time.sleep(a.settle)
            row_ok = True
            for name in order:
                gw = [[w["value"] & 0xFFFFFFFF for w in d.req(cmd="peek", dsp=DSP, addr=sl, count=2)["words"]]
                      for sl in slots[name]]
                v = chain_row_verdict(gw, r["out"][name], r["leak"][name])
                run.event("chain_row", tag=r["tag"], module=name, got=gw, want=r["out"][name], leak=r["leak"][name],
                          verdict=v)
                if v != "ok":
                    row_ok = False
                    run.say("rnd32 %s %s: got %s want %s%s" % (
                        r["tag"], name, [["%08x" % y for y in g] for g in gw], ["%08x" % x for x in r["out"][name]],
                        " = the words without a MODE1 restore before it (%s)" % ["%08x" % x for x in r["leak"][name]]
                        if v == "leak" else ""), fail=True)
            good += row_ok
        run.say("rnd32: %d/%d chain rows equal (order %s; %s)" % (good, len(c["rows"]), ", ".join(order), c["checked"]))
        last = c["rows"][-1]
        cl = [x for n in order for x in chans[n]]
        want = [w for n in order for w in last["out"][n]]
        leak = [w for n in order for w in last["leak"][n]]
        pos = d.req(cmd="trace", **{"in": cl})["to"]
        time.sleep(max(a.window, 0.0))
        rep = d.req(cmd="trace", since=pos, **{"in": cl})
        import base64
        data = []
        for raw in rep["data"]:
            b = base64.b64decode(raw) if raw else b""
            data.append(list(struct.unpack("<%dI" % (len(b) // 4), b)))
        run.save("rnd32-trace.json", {"from": rep["from"], "to": rep["to"], "channels": cl, "data": data})
        fails, facts = chain_trace_judge(data, want, leak)
        for f in fails:
            run.say("rnd32 trace: " + f, fail=True)
        run.save("rnd32.json", {"slots": slots, "facts": facts, "fails": fails})
        if not fails:
            run.say("rnd32 trace: %d samples, every output equal in every sample (traced MODE1 read back: %08x)" % (
                facts["samples"], data[-1][0]))
        if not alive(d):
            run.say("wclk stopped: abort", fail=True)
    except DaemonError as e:
        run.say("rnd32: %s" % e, fail=True)
    finally:
        with HoldSigint(final=True):
            for chn in traced:
                try:
                    d.req(cmd="disconnect", dst="trace", **{"in": chn})
                except DaemonError as e:
                    run.say("disconnect trace %d: %s" % (chn, e), fail=True)
            for name, nid in reversed(nids):
                try:
                    d.req(cmd="unload", id=nid)
                except DaemonError as e:
                    run.say("unload %s: %s" % (name, e), fail=True)
            back_to_baseline(run, d, base_ids, base3)
    run.save("final-status.json", d.req(cmd="status"))
    return run.close()


def async_walk_judge(data, seq, start, end, covered):
    """Round 9 C1: one traced output channel while the host set an async_in pad, against `seq`, the expected output
    word for each set word in the order they were set (all distinct; a byte or half mix of two consecutive set words
    never gives one of them, t3r9_model.tear_safe). The batch set seq[start + 1 .. end]; before it the module showed
    seq[start]. Every sample must be a word of seq (otherwise a torn or foreign word), the index must never go back
    (new, old, new), the first sample must not be older than seq[start] (and must be it when the trace covers the
    whole batch), and the last sample must be seq[end] (the last set word, whole). Skipped words (a set word no sample
    showed) are recorded, not judged. Returns (failures, facts)."""
    idx = {w: k for k, w in enumerate(seq)}
    fails, facts = [], {"samples": len(data), "foreign": 0, "back": 0, "skipped": 0, "first": None, "last": None,
                        "foreign_words": [], "min_gap": None, "changes": []}
    if len(data) < 2:
        return ["trace too short (%d samples)" % len(data)], facts
    prev, tch = None, None
    for t, w in enumerate(data):
        k = idx.get(w)
        if k is None:
            facts["foreign"] += 1
            if len(facts["foreign_words"]) < 4:
                facts["foreign_words"].append([t, "%08x" % w])
            continue
        if facts["first"] is None:
            facts["first"] = k
        if prev is not None and k != prev:
            if k < prev:
                facts["back"] += 1
            elif k > prev + 1:
                facts["skipped"] += k - prev - 1
            if tch is not None and (facts["min_gap"] is None or t - tch < facts["min_gap"]):
                facts["min_gap"] = t - tch  # samples between two changes the module showed
            tch = t
            facts["changes"].append([t, k])  # the sample position of each change (ASYNC-PADS.md §7 C1)
        prev = k
    facts["last"] = prev
    if facts["foreign"]:
        fails.append("%d samples are no word the host set (torn or foreign), first %s" % (
            facts["foreign"], facts["foreign_words"]))
    if facts["back"]:
        fails.append("%d times an older word came back (new, old, new)" % facts["back"])
    if facts["first"] is not None and (facts["first"] < start or covered and facts["first"] != start):
        fails.append("first sample shows set word %d, expected %d" % (facts["first"], start))
    if prev != end:
        fails.append("last sample shows set word %s, expected the last one set (%d)" % (prev, end))
    return fails, facts


def midi_ticks(t, div):
    """midiclk's count after one more clock message (t3r9_model.midiclk_sample)."""
    t += 1
    return 0 if t >= div or div <= 1 else t


def midi_trace_judge(ticks, pulse, div, t0, n, t1, pulse_word, covered):
    """Round 9 C3: midiclk's traced ticks and pulse while the host sent n clock messages (the count t0 before, t1 after
    them). Every change of ticks must be one clock step (midi_ticks), a pulse (pulse_word) must come exactly in the
    sample where the count wraps to 0 and nowhere else (so it lasts one sample), pulse is 0 otherwise. When the trace
    covers the whole batch, it must start at t0, show n steps and end at t1; otherwise at most n steps, ending at t1.
    Returns (failures, facts)."""
    fails, facts = [], {"samples": len(ticks), "steps": 0, "pulses": 0, "bad_steps": 0, "bad_pulses": 0, "min_gap": None,
                        "step_at": []}
    if len(ticks) < 2 or len(pulse) != len(ticks):
        return ["trace too short or channels of different length (%d, %d)" % (len(ticks), len(pulse))], facts
    for t in range(len(ticks)):
        p = pulse[t]
        step = t > 0 and ticks[t] != ticks[t - 1]
        if step:
            facts["steps"] += 1
            if facts["step_at"] and (facts["min_gap"] is None or t - facts["step_at"][-1] < facts["min_gap"]):
                facts["min_gap"] = t - facts["step_at"][-1]
            facts["step_at"].append(t)
            if ticks[t] != midi_ticks(ticks[t - 1], div):
                facts["bad_steps"] += 1
        wrap = step and ticks[t] == 0 and ticks[t] == midi_ticks(ticks[t - 1], div)
        if p not in (0, pulse_word) or (p == pulse_word) != wrap:
            facts["bad_pulses"] += 1
        facts["pulses"] += p == pulse_word
    if facts["bad_steps"]:
        fails.append("%d changes of ticks are not one clock message" % facts["bad_steps"])
    if facts["bad_pulses"]:
        fails.append("%d samples with a pulse where the count does not wrap, or no pulse where it does" % facts["bad_pulses"])
    if covered and (ticks[0] != t0 or facts["steps"] != n):
        fails.append("the trace covers the batch but starts at %d (want %d) with %d steps (want %d)" % (
            ticks[0], t0, facts["steps"], n))
    if facts["steps"] > n:
        fails.append("%d steps for %d messages" % (facts["steps"], n))
    if ticks[-1] != t1:
        fails.append("ticks end at %d, want %d" % (ticks[-1], t1))
    return fails, facts


def trace_words(rep):
    import base64
    data = []
    for raw in rep["data"]:
        b = base64.b64decode(raw) if raw else b""
        data.append(list(struct.unpack("<%dI" % (len(b) // 4), b)))
    return data


def async_module(run, d, a, ex, name, base3, base_ids, body, m1base=None):
    """Round 9: load one module on DSP 3, wire every output to the trace (outputs move to sync slots), run body(nid,
    slots, chans), then disconnect, unload and check DSP 3 is back at its baseline (Ctrl-C held as in t3). Returns
    whether DSP 3 is back at its baseline."""
    m = ex["modules"][name]
    nid, wired = None, []
    try:
        with HoldSigint():
            nid = d.req(cmd="load", file=name, dsp=DSP, name=m["title"])["id"]
        s1 = d.dsp()
        if s1["cycles"] - base3["cycles"] != m["syncCycles"]:
            run.say("%s: DSP3 cycles +%d, expected +%d" % (name, s1["cycles"] - base3["cycles"], m["syncCycles"]), fail=True)
        m1_record(run, d, ex, "async after loading %s" % name, s1["cycles"], m1base)
        local = [d.req(cmd="peek", id=nid, pad="so", index=j)["words"][0]["addr"] for j in range(m["numSyncOut"])]
        for j in range(m["numSyncOut"]):
            d.req(cmd="connect", src=nid, out=j, dst="trace", **{"in": j})
            wired.append(j)
        slots = [d.req(cmd="peek", id=nid, pad="so", index=j)["words"][0]["addr"] for j in range(m["numSyncOut"])]
        if any(sl == lo or sl % 2 for sl, lo in zip(slots, local)) or len(set(slots)) != len(slots):
            run.say("%s: outputs not moved to sync slots (local %s, after connect %s): not judged" % (
                name, local, slots), fail=True)
        else:
            run.event("slots", module=name, local=local, slots=slots)
            body(nid, slots, list(range(m["numSyncOut"])))
        if not alive(d):
            run.say("wclk stopped: abort", fail=True)
    except DaemonError as e:
        run.say("%s: %s" % (name, e), fail=True)
    finally:
        with HoldSigint(final=True):
            for j in wired:
                try:
                    d.req(cmd="disconnect", dst="trace", **{"in": j})
                except DaemonError as e:
                    run.say("disconnect trace %d: %s" % (j, e), fail=True)
            if nid:
                try:
                    d.req(cmd="unload", id=nid)
                except DaemonError as e:
                    run.say("unload %s: %s" % (name, e), fail=True)
            back = back_to_baseline(run, d, base_ids, base3)
    return back


def peek_outs(d, slots):
    return [[w["value"] & 0xFFFFFFFF for w in d.req(cmd="peek", dsp=DSP, addr=sl, count=2)["words"]] for sl in slots]


def timed_set(d, times, nid, pad, value):
    t = time.monotonic()
    d.req(cmd="set", id=nid, value=value, **{"in": pad})
    times.append(time.monotonic() - t)


def set_stats(times, gap=None):
    """The time per `set` reply (min, median, max), and `gap`: the fewest samples between two words the module showed
    one after the other in a trace (a `set` reply only means pulsard posted the word, README C3)."""
    if not times:
        return "no sets"
    s = sorted(times)
    return "%d sets, %.2f ms min, %.2f ms median, %.2f ms max per set; %s" % (
        len(s), 1000 * s[0], 1000 * s[len(s) // 2], 1000 * s[-1],
        "no two changes traced" if gap is None else "two traced changes at least %d samples apart" % gap)


BATCH_SECONDS = 0.4  # a traced batch must fit pulsard's ring: 0x7000 samples, about 0.65 s at 44.1 kHz


def batch_steps(times, per_step, settle, cap, budget=BATCH_SECONDS):
    """Round 9 (review S2): how many steps of `per_step` sets the next batch may have so that the sets and the settle
    time stay within `budget` seconds, from the slowest of the last 16 set replies (at least 1, at most cap)."""
    if not times:
        return 1
    t = max(times[-16:])
    if t <= 0:
        return cap
    return max(1, min(cap, int((budget - settle) / (per_step * t))))


def min_gap(*gaps):
    g = [x for x in gaps if x is not None]
    return min(g) if g else None


def cmd_async(a):
    """Round 9 (async_in, module/ASYNC-PADS.md phase 1, C1 and C3; DSP 3 only, no cross-DSP wire). C1: kasync and
    asyncgain, one at a time; the host sets each async_in pad to a sequence of words (each differing from the one
    before in every byte, or in both halves for asyncgain's floats) as fast as pulsard answers, in batches, while the
    outputs are traced; every traced sample must be a whole word of the sequence, in order (async_walk_judge); the
    outputs are also peeked before and after. C3: midiclk; the host sets its MIDI pad to a start message and then clock
    messages, bit 31 toggled by every message, as fast as pulsard answers; ticks is peeked (the exact count) and
    traced with pulse (midi_trace_judge), for a large div (every message counted) and for div 4 (one pulse per 4).
    Review S1: a `set` reply means pulsard posted the word (fifo_send), not that the DSP applied it, so a third, paced
    phase sets one clock at a time, at least --pace apart, reading the trace position before and after each; the summary
    tells "lost at full rate, none when paced" (the driver's queue: ambiguous for the pad) from "lost when paced" (the
    pad or the kernel). S2: each batch is sized from the measured set times to stay within BATCH_SECONDS (pulsard's ring
    holds 0x7000 samples); a batch the trace did not cover whole leaves the step partly judged, and it fails. N2: the
    count is peeked after every batch, and a batch is shorter than div, so every message and every wrap (pulse) is
    judged from the peeks whatever the trace covers. N3: the traces are saved also when a step is aborted."""
    run = Run("async")
    if not check_kit(run):
        return run.close()
    ex = expected()
    if "async" not in ex:
        run.say("this kit has no async plan", fail=True)
        return run.close()
    p = ex["async"]
    d = Daemon(run)
    st, base3 = baseline(run, d)
    base_ids = {n["id"] for n in st["nodes"]}
    if not any(n["id"] == "trace" for n in st["nodes"]):
        run.say("no trace node (driver without signal traces): not run", fail=True)
        return run.close()
    why = board_check(st.get("board")) if ex.get("driver_check") == "running" else None
    why = why or (running_driver(run, a, st.get("board")) if ex.get("driver_check") == "running" else None)
    if why:
        run.say("%s; async not run (see README, install)" % why, fail=True)
        return run.close()
    names = [p[k]["module"] for k in ("c1", "c1f", "c3")]
    confirm(run, "copy %d modules into %s and run them one at a time on DSP 3; the kit sets their async pads many "
                 "times while their outputs go to the trace only" % (len(names), a.dsp_dir))
    install(run, a, names)
    m1base = m1_record(run, d, ex, "baseline, DSP 3 empty", base3["cycles"])
    B = p["batch"]
    traces = {}

    def c1(key):
        c = p[key]
        name = c["module"]
        seq, want = c["seq"], c["want"]
        npads = len(c["async"])

        def body(nid, slots, chans):
            times, res = [], {"batches": 0, "samples": 0, "foreign": 0, "back": 0, "skipped": 0, "uncovered": 0,
                              "min_gap": None}
            for pad, v in c["fixed"]:
                d.req(cmd="set", id=nid, value=v, **{"in": pad})
            for i, pad in enumerate(c["async"]):
                timed_set(d, times, nid, pad, seq[0][i])
            time.sleep(a.settle)
            got = peek_outs(d, slots)
            ok0 = got == [[w, w] for w in want[0]]
            run.say("%s %s: before the sets, outputs %s, expected %s" % (key, name, [["%08x" % x for x in g] for g in got],
                    ["%08x" % w for w in want[0]]), fail=not ok0)
            prev, fails = 0, []
            traces[key] = []
            b0 = 1
            while b0 < len(seq):
                ks = list(range(b0, min(b0 + batch_steps(times, npads, a.settle, B), len(seq))))
                pos = d.req(cmd="trace", **{"in": chans})["to"]
                for k in ks:
                    for i, pad in enumerate(c["async"]):
                        timed_set(d, times, nid, pad, seq[k][i])
                time.sleep(a.settle)
                rep = d.req(cmd="trace", since=pos, **{"in": chans})
                data = trace_words(rep)
                covered = rep["from"] <= pos
                res["batches"] += 1
                res["uncovered"] += not covered
                traces[key].append({"from": rep["from"], "to": rep["to"], "pos": pos, "steps": [prev, ks[-1]], "data": data})
                for j in chans:
                    f, facts = async_walk_judge(data[j], [w[j] for w in want], prev, ks[-1], covered)
                    run.event("async_batch", check=key, module=name, output=j, steps=[prev, ks[-1]], covered=covered,
                              facts=facts, fails=f)
                    for x in ("foreign", "back", "skipped"):
                        res[x] += facts[x]
                    res["samples"] += facts["samples"]
                    res["min_gap"] = min_gap(res["min_gap"], facts["min_gap"])
                    fails += ["batch %d-%d output %s: %s" % (prev, ks[-1], ex["modules"][name]["outputs"][j], y) for y in f]
                prev = ks[-1]
                b0 = ks[-1] + 1
            got = peek_outs(d, slots)
            ok1 = got == [[w, w] for w in want[-1]]
            run.say("%s %s: after the sets, outputs %s, expected %s" % (key, name, [["%08x" % x for x in g] for g in got],
                    ["%08x" % w for w in want[-1]]), fail=not ok1)
            for f in fails[:12]:
                run.say("%s %s: %s" % (key, name, f), fail=True)
            if len(fails) > 12:
                run.say("%s %s: %d more failures in log.jsonl" % (key, name, len(fails) - 12), fail=True)
            if res["uncovered"]:
                run.say("%s %s: partly judged: %d of %d batches not traced whole (pulsard's ring overran)" % (
                    key, name, res["uncovered"], res["batches"]), fail=True)
            run.say("%s %s: %d words per async pad in %d batches (%s); %d output samples traced (%d of %d batches traced "
                    "whole), %d foreign (torn) words, %d times an older word back, %d set words no sample showed "
                    "(recorded)" % (key, name, len(seq) - 1, res["batches"], set_stats(times, res["min_gap"]),
                                    res["samples"], res["batches"] - res["uncovered"], res["batches"], res["foreign"],
                                    res["back"], res["skipped"]),
                    fail=bool(fails) or not ok0 or not ok1 or bool(res["uncovered"]))
            run.event("async_check", check=key, module=name, result=res, set_seconds=times)
        return async_module(run, d, a, ex, name, base3, base_ids, body, m1base)

    def c3():
        c = p["c3"]
        name = c["module"]

        def body(nid, slots, chans):
            times, cur, msgs, lost = [], 0, 0, {"full": [], "paced": []}
            traces["c3"] = []
            gap_all = None
            for ph in c["phases"]:
                div, paced = ph["div"], bool(ph.get("paced"))
                kind = "paced" if paced else "full"
                label = "div %d (%s)" % (div, "paced, at least %g ms between sets" % (1000 * a.pace) if paced else "full rate")
                pf = []
                d.req(cmd="set", id=nid, value=div, **{"in": c["div_pad"]})
                cur = (cur ^ 0x80000000) & 0x80000000
                timed_set(d, times, nid, c["midi_pad"], cur | c["start"])
                time.sleep(a.settle)
                g = peek_outs(d, slots)
                ok = g == [[0, 0], [ph["ticks_after_start"]] * 2]
                run.say("c3 %s %s: after the start message pulse %s ticks %s, expected 0 and %d" % (
                    name, label, g[0], g[1], ph["ticks_after_start"]), fail=not ok)
                if not ok:
                    pf.append("start message not seen")
                t, k, steps_seen, pulses, peek_pulses, unc, nbat = ph["ticks_after_start"], 0, 0, 0, 0, 0, 0
                gaps, lags, pos1_prev, gap = [], [], None, None
                while k < ph["n"]:
                    # N2: a batch shorter than div, with the count peeked after it, gives every message (and so every
                    # wrap, every pulse) from the peeks alone, whatever the trace covers
                    nb = 1 if paced else batch_steps(times, 1, a.settle, B)
                    nb = min(nb, ph["n"] - k, max(1, div - 1))
                    t1, wraps = t, 0
                    for _ in range(nb):
                        t1 = midi_ticks(t1, div)
                        wraps += t1 == 0
                    pos = d.req(cmd="trace", **{"in": chans})["to"]
                    if paced:
                        if pos1_prev is not None:
                            gaps.append(pos - pos1_prev)
                        cur = (cur ^ 0x80000000) & 0x80000000
                        timed_set(d, times, nid, c["midi_pad"], cur | c["clock"])
                        msgs += 1
                        pos1_prev = d.req(cmd="trace", **{"in": chans})["to"]
                        time.sleep(a.pace)
                        # round 9 review NIT-1: the reply is not the DSP applying the word (round 9 on the card saw it
                        # 81 to 130 samples after the reply's position), so poll the ticks output until it shows the
                        # message or PACED_LIMIT seconds pass, then read the trace, which then holds the step
                        t_lim, polls = time.monotonic() + PACED_LIMIT, 1
                        while peek_outs(d, [slots[1]])[0] != [t1, t1] and time.monotonic() < t_lim:
                            time.sleep(0.005)
                            polls += 1
                    else:
                        for _ in range(nb):
                            cur = (cur ^ 0x80000000) & 0x80000000
                            timed_set(d, times, nid, c["midi_pad"], cur | c["clock"])
                            msgs += 1
                        time.sleep(a.settle)
                    rep = d.req(cmd="trace", since=pos, **{"in": chans})
                    data = trace_words(rep)
                    covered = rep["from"] <= pos
                    unc += not covered
                    nbat += 1
                    traces["c3"].append({"from": rep["from"], "to": rep["to"], "pos": pos, "div": div, "paced": paced,
                                         "data": data})
                    f, facts = midi_trace_judge(data[1], data[0], div, t, nb, t1, c["pulse_word"], covered)
                    pk = peek_outs(d, [slots[1]])[0]
                    if pk != [t1, t1]:
                        f.append("ticks peeked %s after the batch, want %d" % (pk, t1))
                    else:
                        peek_pulses += wraps
                    if paced and covered and facts["step_at"]:
                        lags.append(rep["from"] + facts["step_at"][0] - pos1_prev)
                    gap = min_gap(gap, facts["min_gap"])
                    run.event("midi_batch", div=div, paced=paced, t0=t, t1=t1, n=nb, covered=covered, peek=pk,
                              facts=facts, fails=f, **({"polls": polls} if paced else {}))
                    steps_seen += facts["steps"]
                    pulses += facts["pulses"]
                    pf += ["%s messages %d-%d: %s" % (label, k, k + nb - 1, y) for y in f]
                    t, k = t1, k + nb
                g = peek_outs(d, slots)
                ok = g == [[0, 0], [ph["ticks_end"]] * 2]
                okp = peek_pulses == ph["pulses"]
                okt = not unc and steps_seen == ph["n"] and pulses == ph["pulses"]
                if unc:
                    pf.append("partly judged: %d of %d batches not traced whole (pulsard's ring overran)" % (unc, nbat))
                if not ok or not okp or not okt:
                    pf.append("counts wrong")
                gap_all = min_gap(gap_all, gap)
                extra = ""
                if paced:
                    extra = "; sets %s samples apart (trace positions, min %s), word first seen %s samples from the trace position read after each reply (negative: before it)" % (
                        "at least %d" % min(gaps) if gaps else "-", min(gaps) if gaps else "-",
                        "%d to %d" % (min(lags), max(lags)) if lags else "-")
                run.say("c3 %s %s: after %d clock messages ticks %s pulse %s, expected %d and 0; %d pulses from the "
                        "batch peeks (expected %d); traced %d steps, %d pulses (expected %d and %d), %d of %d batches "
                        "traced whole%s" % (name, label, ph["n"], g[1], g[0], ph["ticks_end"], peek_pulses, ph["pulses"],
                                            steps_seen, pulses, ph["n"], ph["pulses"], nbat - unc, nbat, extra),
                        fail=bool(pf))
                for f in pf[:8]:
                    run.say("c3 %s: %s" % (name, f), fail=True)
                lost[kind] += pf
            n_all = msgs + len(c["phases"])
            if not lost["full"] and not lost["paced"]:
                run.say("c3 %s: %d MIDI messages set (%s), none lost in the peeks and the traces" % (
                    name, n_all, set_stats(times, gap_all)))
            elif not lost["paced"]:
                run.say("c3 %s: %d MIDI messages set (%s); lost at full rate, none when paced: ambiguous, the driver's "
                        "message queue may apply several sets in one sample (a set reply does not mean the DSP applied "
                        "the word, README C3)" % (name, n_all, set_stats(times, gap_all)), fail=True)
            else:
                run.say("c3 %s: %d MIDI messages set (%s); lost when paced: the pad or the kernel" % (
                    name, n_all, set_stats(times, gap_all)), fail=True)
            run.event("midi_check", set_seconds=times, lost=lost)
        return async_module(run, d, a, ex, name, base3, base_ids, body, m1base)
    try:
        for step in (lambda: c1("c1"), lambda: c1("c1f"), c3):
            if not step():
                run.say("DSP3 not back to baseline after unload: abort; run `restore`", fail=True)
                break
    finally:
        run.save("async-trace.json", traces)  # also when a step is aborted (review N3)
    run.save("final-status.json", d.req(cmd="status"))
    return run.close()


PACED_LIMIT = 0.5  # async C3 paced phase: seconds to poll for a set's word before judging (round 9 NIT-1)


def pairs_judge(before, after, layout, d=1):
    """Round 10 (module/OUTPUT-PAIRS.md s.6): judge every traced sample of the two readers of kout3's output 1.
    `after` is the reader loaded after kout3 (run C, the control): 2c with c advancing by d each sample. `before` is
    the reader loaded before kout3, judged against the after-reader's word of the same sample (c = after / 2):
    - default layout (run A): every sample a neighbour's word from the sample before, c - d and 3 (c - d) in
      alternate samples (one parity for the whole trace; which parity is I7 = 0 is recorded, not judged);
    - pairs (run B): every sample the reader's own output from two samples before, 2 (c - 2d) = after - 4d.
    Returns (failures, facts)."""
    M = 0xFFFFFFFF
    n = min(len(before), len(after))
    fails, facts = [], {"samples": n, "after_bad": 0, "own": 0, "neighbour": 0, "parity": None, "first_bad": None}
    if n < 4 or len(before) != len(after):
        return ["trace too short or channels of different length (%d, %d)" % (len(before), len(after))], facts
    for t in range(1, n):
        if (after[t] - after[t - 1]) & M != 2 * d & M:
            facts["after_bad"] += 1
    if facts["after_bad"]:
        fails.append("%d samples where the reader after kout3 (run C) does not advance by 2d: not 2c with delay 0" %
                     facts["after_bad"])
    own = [before[t] == (after[t] - 4 * d) & M for t in range(n)]
    nb = [(before[t] == ((after[t] >> 1) - d) & M, before[t] == 3 * ((after[t] >> 1) - d) & M) for t in range(n)]
    facts["own"] = sum(own)
    if layout == "pairs":
        bad = [t for t in range(n) if not own[t]]
        facts["neighbour"] = sum(1 for t in range(n) if nb[t][0] or nb[t][1])
        if bad:
            facts["first_bad"] = [bad[0], "%08x" % before[bad[0]], "%08x" % after[bad[0]]]
            fails.append("%d of %d samples of the reader before kout3 are not its own output 2 samples old (after - 4d), "
                         "first at %d: %08x (after %08x); %d look like a neighbour's word" % (
                             len(bad), n, bad[0], before[bad[0]], after[bad[0]], facts["neighbour"]))
    elif layout == "default":
        fit = [p for p in (0, 1) if all(nb[t][(t + p) & 1] for t in range(n))]
        facts["neighbour"] = sum(1 for t in range(n) if nb[t][0] or nb[t][1])
        if fit:
            facts["parity"] = fit[0]
        else:
            best = max((0, 1), key=lambda p: sum(nb[t][(t + p) & 1] for t in range(n)))
            bad = [t for t in range(n) if not nb[t][(t + best) & 1]]
            facts["first_bad"] = [bad[0], "%08x" % before[bad[0]], "%08x" % after[bad[0]]]
            fails.append("the reader before kout3 does not alternate between the neighbours' words c - d and 3 (c - d) in "
                         "%d of %d samples, first at %d: %08x (after %08x); %d are its own output" % (
                             len(bad), n, bad[0], before[bad[0]], after[bad[0]], facts["own"]))
    else:
        raise ValueError(layout)
    return fails, facts


def pair_pad(ex, writer, pad, plan_pad):
    """Round 10: the writer output pad the kit may wire. Only the plan's pad, never a `_w2` pad (the second word of a
    pair; module/OUTPUT-PAIRS.md s.2: wiring it gives a word no output writes). Raises ValueError otherwise."""
    names = ex["modules"][writer].get("out_pad_names") or []
    if pad != plan_pad or not 0 <= pad < len(names) or names[pad].endswith("_w2") or \
            ex["modules"][writer].get("output_pairs") and pad % 2:
        raise ValueError("%s: refusing to wire output pad %d (%s); the plan wires pad %d" % (
            writer, pad, names[pad] if 0 <= pad < len(names) else "?", plan_pad))
    return pad


def cmd_pairs(a):
    """Round 10 (D-055, module/OUTPUT-PAIRS.md s.6; DSP 3 only, same-DSP wires only). For run A (kout3, default
    layout) and run B (kout3 --output-pairs), one after the other: load kread-before, kout3 and kread-after on DSP 3
    in that order (pulsard runs them in load order: _firstsync must keep the first reader's entry), set kout3's d = 1,
    wire kout3's output 1 (the plan's pad; never a _w2 pad) to both readers, and only the readers' outputs to the
    trace. The premise is checked: both readers' inputs point at kout3's own local output word (no slot). Then every
    sample of both readers is traced over --pairs-samples samples and judged (pairs_judge): run A must alternate
    between the neighbours' words, run B must show only its own output, 2 samples old; the after-reader is run C, 2c
    with delay 0, in both."""
    run = Run("pairs")
    if not check_kit(run):
        return run.close()
    ex = expected()
    if "pairs" not in ex:
        run.say("this kit has no pairs plan", fail=True)
        return run.close()
    p = ex["pairs"]
    d = Daemon(run)
    st, base3 = baseline(run, d)
    base_ids = {n["id"] for n in st["nodes"]}
    if not any(n["id"] == "trace" for n in st["nodes"]):
        run.say("no trace node (driver without signal traces): not run", fail=True)
        return run.close()
    why = board_check(st.get("board")) if ex.get("driver_check") == "running" else None
    why = why or (running_driver(run, a, st.get("board")) if ex.get("driver_check") == "running" else None)
    if why:
        run.say("%s; pairs not run (see README, install)" % why, fail=True)
        return run.close()
    names = [p["reader_before"], p["reader_after"]] + [r["writer"] for r in p["runs"]]
    confirm(run, "copy %d modules into %s and run two graphs of three modules one after the other on DSP 3 (a reader "
                 "before and after kout3, wired on DSP 3 only; the readers' outputs to the trace only)" % (
                     len(names), a.dsp_dir))
    install(run, a, names)
    want = a.pairs_samples or p["samples"]
    traces = {}
    try:
        for r in p["runs"]:
            # review S1: the next run starts only on a DSP 3 back at its baseline
            if not pairs_graph(run, d, a, ex, p, r, base3, base_ids, want, traces):
                left = [x["key"] for x in p["runs"][p["runs"].index(r) + 1:]]
                run.say("DSP3 not back to baseline after run %s: abort%s; run `restore`" % (
                    r["key"], " before run %s" % ", ".join(left) if left else ""), fail=True)
                break
    finally:
        run.save("pairs-trace.json", traces)
    run.save("final-status.json", d.req(cmd="status"))
    return run.close()


def pairs_graph(run, d, a, ex, p, r, base3, base_ids, want, traces):
    """One run of the pairs step (see cmd_pairs). Returns whether DSP 3 is back at its baseline."""
    key, w, layout = r["key"], r["writer"], r["layout"]
    order = [p["reader_before"], w, p["reader_after"]]
    nids, wires, traced = [], [], []
    first0 = d.word(DSP, sym="_firstsync")
    okw = False
    try:
        try:
            first = []
            for name in order:
                with HoldSigint():
                    nids.append(d.req(cmd="load", file=name, dsp=DSP, name=ex["modules"][name]["title"])["id"])
                first.append(d.word(DSP, sym="_firstsync"))
            nb, nw, na = nids
            okf = first[0] != first0 and all(f == first[0] for f in first)
            run.event("pairs_firstsync", run=key, baseline=first0, after_each_load=first)
            run.say("pairs %s: _firstsync 0x%04x before, 0x%04x after loading %s, %s: the reader before kout3 runs first%s" % (
                key, first0, first[0], order[0], "unchanged after the later loads" if okf else "CHANGED %s" % [
                    "0x%04x" % f for f in first], "" if okf else " NOT shown"), fail=not okf)
            got = d.dsp()["cycles"] - base3["cycles"]
            cyc = sum(ex["modules"][n]["syncCycles"] for n in order)
            run.say("pairs %s: DSP3 cycles +%d, expected +%d" % (key, got, cyc), fail=got != cyc)
            d.req(cmd="set", id=nw, value=p["d"], **{"in": p["d_pad"]})
            # review N1: the plan's pad against the pad the module's own facts name y1 (out_pad_names, from read_module)
            names = ex["modules"][w].get("out_pad_names") or []
            pad = pair_pad(ex, w, names.index("y1") if "y1" in names else -1, r["out_pad"])
            local = d.req(cmd="peek", id=nw, pad="so", index=pad)["words"][0]["addr"]
            for dst in (nb, na):
                d.req(cmd="connect", src=nw, out=pad, dst=dst, **{"in": 0})
                wires.append(dst)
            for ch, src in enumerate((nb, na)):
                d.req(cmd="connect", src=src, out=0, dst="trace", **{"in": ch})
                traced.append(ch)
            still = d.req(cmd="peek", id=nw, pad="so", index=pad)["words"][0]["addr"]
            ins = [d.req(cmd="peek", id=x, pad="in", index=0)["words"][0]["value"] & 0xFFFF for x in (nb, na)]
            okw = still == local and ins == [local, local]
            run.event("pairs_wiring", run=key, local=local, after=still, reader_inputs=ins)
            run.say("pairs %s: kout3 output pad %d (%s) at 0x%04x, %s; reader inputs %s%s" % (
                key, pad, ex["modules"][w]["out_pad_names"][pad], local, "still local" if still == local else
                "MOVED to 0x%04x" % still, ["0x%04x" % x for x in ins], "" if okw else
                ": not the graph of OUTPUT-PAIRS.md s.6, not judged"), fail=not okw)
            # review S1: no early return here, the cleanup's result below must reach cmd_pairs
        except (DaemonError, ValueError) as e:
            run.say("pairs %s: %s" % (key, e), fail=True)
            okw = False
        if okw:
            pairs_trace(run, d, a, p, r, want, traces)
    except (DaemonError, ValueError) as e:
        run.say("pairs %s: %s" % (key, e), fail=True)
    finally:
        with HoldSigint(final=True):
            for ch in traced:
                try:
                    d.req(cmd="disconnect", dst="trace", **{"in": ch})
                except DaemonError as e:
                    run.say("disconnect trace %d: %s" % (ch, e), fail=True)
            for dst in wires:
                try:
                    d.req(cmd="disconnect", dst=dst, **{"in": 0})
                except DaemonError as e:
                    run.say("disconnect %s: %s" % (dst, e), fail=True)
            for nid in reversed(nids):
                try:
                    d.req(cmd="unload", id=nid)
                except DaemonError as e:
                    run.say("unload %s: %s" % (nid, e), fail=True)
            back = back_to_baseline(run, d, base_ids, base3)
    return back


def pairs_trace(run, d, a, p, r, want, traces):
    """One run's trace and judgement (see cmd_pairs)."""
    key, layout = r["key"], r["layout"]
    time.sleep(a.settle)
    pos = d.req(cmd="trace", **{"in": [0, 1]})["to"]
    data, uncovered, t_end = [[], []], 0, time.monotonic() + max(30.0, want / 2000.0)
    while len(data[0]) < want and time.monotonic() < t_end:
        time.sleep(0.3)
        rep = d.req(cmd="trace", since=pos, **{"in": [0, 1]})
        got_w = trace_words(rep)
        if rep["from"] > pos:
            uncovered += 1
            data = [[], []]  # not contiguous: judge only what follows
        data = [data[0] + got_w[0], data[1] + got_w[1]]
        pos = rep["to"]
    traces[key] = {"layout": layout, "samples": len(data[0]), "before": data[0][:4096], "after": data[1][:4096]}
    f, facts = pairs_judge(data[0], data[1], layout, p["d"])
    if len(data[0]) < want:
        f.append("partly judged: %d of %d samples traced contiguously" % (len(data[0]), want))
    run.event("pairs_judge", run=key, layout=layout, facts=facts, fails=f, uncovered=uncovered)
    for x in f[:6]:
        run.say("pairs %s: %s" % (key, x), fail=True)
    what = {"default": "the reader before kout3 alternates between the neighbours' words in every sample (run A)",
            "pairs": "the reader before kout3 sees only its own output, 2 samples old (run B)"}[layout]
    run.say("pairs %s (%s layout): %d samples traced; %s%s; the reader after kout3 is 2c with delay 0 (run C)%s" % (
        key, layout, facts["samples"], what, "" if not f else " NOT shown",
        "" if facts["parity"] is None else ", neighbour y0 on samples of parity %d" % facts["parity"]), fail=bool(f))
    if not alive(d):
        run.say("wclk stopped: abort", fail=True)


def poke_problem(st):
    """Round 11: None if pulsard offers poke of exactly DM 0xC40D (status "poke": [0xC40D], fork 53ea7cdb pulsard.py
    status()), else the reason the m2 step refuses."""
    if st.get("poke") != [POKE_ADDR]:
        return "the daemon does not offer poke of DM 0x%04X only (status poke = %r)" % (POKE_ADDR, st.get("poke"))
    return None


M2_LABEL = "M2 (D-055; values record only, meaning HYP)"


def m2_read(d, n, spacing):
    """n peeks of DSP 3 DM 0xC40D, `spacing` seconds apart: the raw 32-bit words."""
    words = []
    for k in range(n):
        if k:
            time.sleep(spacing)
        words.append(d.req(cmd="peek", dsp=DSP, addr=POKE_ADDR, count=1)["words"][0]["value"] & 0xFFFFFFFF)
    return words


def m2_clear(d, p, wait, pre):
    """Clear _tcount (the one poke, POKE_ONLY), wait, read it p["reads"] times. While the first read after a clear has
    not moved towards 0 from `pre` (the signed word before the first clear), clear again, at most p["retries"] more
    times: the DSP's ret_sync store can overwrite a clear that lands between its read and its write (VCV developer's
    note, D-055). Returns (clears, words of the last clear, moved)."""
    clears = 0
    while True:
        d.req(**dict(POKE_ONLY))
        clears += 1
        time.sleep(wait)
        words = m2_read(d, p["reads"], p["spacing_s"])
        moved = signed32(words[0]) > pre
        if moved or clears > p["retries"]:
            return clears, words, moved


def m2_state(run, d, a, ex, p, state, base3, base_ids, first):
    """One state of the m2 step (see cmd_m2). Returns (whether DSP 3 is back at its baseline, the state's record)."""
    name, module, hdr, judged = state["name"], state["module"], state["header"], state["judged"]
    rec = {"state": name, "module": module, "header": hdr, "judged": judged}
    nid = None
    try:
        try:
            if module:
                with HoldSigint():
                    nid = d.req(cmd="load", file=module, dsp=DSP, name=ex["modules"][module]["title"])["id"]
            got = d.dsp()["cycles"] - base3["cycles"]
            rec["cycles"] = got
            if got != hdr:
                run.say("m2 %s: DSP3 cycles +%d, expected +%d (header syncCycles)" % (name, got, hdr), fail=True)
            time.sleep(a.settle)
            pre = signed32(m2_read(d, 1, 0)[0])
            clears, words, moved = m2_clear(d, p, p["wait_s"] if a.m2_wait is None else a.m2_wait, pre)
            sv = [signed32(w) for w in words]
            rec.update(pre=pre, clears=clears, words=words, moved=moved, value=min(sv))
            ch = "" if first is None else "; change from base0 %+d" % (min(sv) - first)
            run.say("%s %s (%s, header syncCycles %d): before the clear %d; %d clear%s; after it words %s, signed %s; "
                    "value %d%s; moved towards 0: %s%s" % (
                        M2_LABEL, name, module or "DSP 3 empty", hdr, pre, clears, "" if clears == 1 else "s",
                        ["%08x" % w for w in words], sv, min(sv), ch, "yes" if moved else "no",
                        " (judged: the state before has %d more header cycles)" % state["margin"] if judged else
                        " (not judged)"), fail=judged and not moved)
            if judged and not moved:
                run.say("m2 %s: the word did not move towards 0 after %d clears: the clear was lost or has no effect" % (
                    name, clears), fail=True)
        except DaemonError as e:
            run.say("m2 %s: %s" % (name, e), fail=True)
            rec["error"] = str(e)
    finally:
        with HoldSigint(final=True):
            if nid is not None:
                try:
                    d.req(cmd="unload", id=nid)
                except DaemonError as e:
                    run.say("unload %s: %s" % (nid, e), fail=True)
            back = back_to_baseline(run, d, base_ids, base3)
            run.event("m2_state", back=back, **rec)
    return back, rec


def cmd_m2(a):
    """Round 11 (D-055 M2, driver pin 53ea7cdb; DSP 3 only). For each state of the plan, in its order (descending
    header cycles, an empty DSP 3 first and last): load the state's module alone on DSP 3 (none for an empty state),
    check DSP 3's cycles, wait --settle, read _tcount (DM 0xC40D) once, clear it with the one poke this kit sends
    (dsp 3, addr 0xC40D, value 0; request_guard refuses every other poke before sending), wait, read it p["reads"]
    times; clear again while it has not moved towards 0 (at most p["retries"] more clears); unload, and go on only if
    DSP 3 is back at its baseline. Judged (mechanics only): every clear accepted, the word moves towards 0 after the
    clear in the judged states (the state before has at least the plan's margin more header cycles), DSP 3's cycles
    and baseline. The values are recorded only (HYP); t3r11_fit.py (repository) fits them offline."""
    run = Run("m2")
    if not check_kit(run):
        return run.close()
    ex = expected()
    if "m2" not in ex:
        run.say("this kit has no m2 plan", fail=True)
        return run.close()
    p = ex["m2"]
    d = Daemon(run)
    st, base3 = baseline(run, d)
    base_ids = {n["id"] for n in st["nodes"]}
    why = board_check(st.get("board")) if ex.get("driver_check") == "running" else None
    why = why or (running_driver(run, a, st.get("board")) if ex.get("driver_check") == "running" else None)
    why = why or poke_problem(st)
    if why:
        run.say("%s; m2 not run (see README, install)" % why, fail=True)
        return run.close()
    names = sorted({s["module"] for s in p["states"] if s["module"]})
    confirm(run, "copy %d modules into %s and, on DSP 3 only, load them one at a time; in each of %d states clear DSP "
                 "3's OS word _tcount (DM 0x%04X, value 0: the one write this step makes) and read it back" % (
                     len(names), a.dsp_dir, len(p["states"]), POKE_ADDR))
    install(run, a, names)
    recs, first = [], None
    try:
        for s in p["states"]:
            back, rec = m2_state(run, d, a, ex, p, s, base3, base_ids, first)
            recs.append(rec)
            if s["name"] == "base0" and "value" in rec:
                first = rec["value"]
            if not back:
                left = [x["name"] for x in p["states"][p["states"].index(s) + 1:]]
                run.say("DSP3 not back to baseline after state %s: abort%s; run `restore`" % (
                    s["name"], " before %s" % ", ".join(left) if left else ""), fail=True)
                break
            if not alive(d):
                run.say("wclk stopped: abort", fail=True)
                break
    finally:
        run.save("m2.json", {"states": recs, "plan": p})
    done = [r for r in recs if "value" in r]
    jud = [r for r in done if r["judged"]]
    run.say("m2: %d of %d states measured; judged states moved towards 0 after the clear: %d of %d; clears sent %d "
            "(%d states needed more than one)" % (len(done), len(p["states"]), sum(r["moved"] for r in jud), len(jud),
                                                  sum(r["clears"] for r in done), sum(r["clears"] > 1 for r in done)))
    if done and not any(r["moved"] for r in done):
        run.say("m2: no clear moved the word in any state: poke has no visible effect", fail=True)
    run.save("final-status.json", d.req(cmd="status"))
    return run.close()


def cmd_cleanup(a):
    run = Run("cleanup")
    confirm(run, "remove the kit's .dsp copies from %s" % a.dsp_dir)
    for name, m in expected()["modules"].items():
        p = os.path.join(a.dsp_dir, name)
        if os.path.exists(p) and sha(p) == m["sha256"]:
            os.remove(p)
            run.say("removed %s" % p)
    return run.close()


def cmd_restore(a):
    run = Run("restore")
    p = os.path.join(HERE, "results", "baseline-project.json")
    proj = json.load(open(p))
    confirm(run, "load_project of the baseline saved by t1/t2 (%s)" % p)
    d = Daemon(run)
    d.req(cmd="load_project", project=proj.get("project", proj))
    run.save("status.json", d.req(cmd="status"))
    run.say("baseline project reloaded")
    return run.close()


def cmd_collect(a):
    out = os.path.join(HERE, "sharc-lab-studio-results-%s.tar.gz" % time.strftime("%Y%m%d-%H%M%S"))
    with tarfile.open(out, "w:gz") as t:
        t.add(os.path.join(HERE, "results"), arcname="results")
        t.add(os.path.join(HERE, "SHA256SUMS"), arcname="SHA256SUMS")
    print("bring back: %s (sha256 %s)" % (out, sha(out)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("preflight", "t0", "t1", "t2", "t3", "mode1", "xdsp", "rnd32", "async", "pairs",
                                     "m2", "cleanup", "restore", "collect"))
    ap.add_argument("--tools", help="snd-pulsar tools directory (pulsar_modules.py, pulsard.py)")
    ap.add_argument("--dsp-dir", default=os.environ.get("PULSAR_DSP_DIR"), help="pulsard's DSP directory (puls2os*.21k)")
    ap.add_argument("--wait", type=float, default=10.0, help="t1: seconds after load/unload")
    ap.add_argument("--settle", type=float, default=0.1, help="t2: seconds after setting inputs")
    ap.add_argument("--pace", type=float, default=0.01, help="async: seconds between two sets of C3's paced phase")
    ap.add_argument("--pairs-samples", type=int, default=0, help="pairs: samples to trace per run (default: the kit's plan)")
    ap.add_argument("--m2-wait", type=float, default=None, help="m2: seconds after a clear before reading (default: the "
                    "kit's plan)")
    ap.add_argument("--window", type=float, default=0.2, help="xdsp, rnd32: seconds of trace to judge")
    a = ap.parse_args()
    if a.step in ("preflight", "t0", "t1", "t2", "t3", "mode1", "xdsp", "rnd32", "async", "pairs", "m2") and not a.tools:
        ap.error("--tools is required")
    if a.step in ("preflight", "t0", "t1", "t2", "t3", "mode1", "xdsp", "rnd32", "async", "pairs", "m2", "cleanup") and not a.dsp_dir:
        ap.error("--dsp-dir (or PULSAR_DSP_DIR) is required")
    return {"preflight": cmd_preflight, "t0": cmd_t0, "t1": cmd_t1, "t2": cmd_t2, "t3": cmd_t2, "cleanup": cmd_cleanup,
            "restore": cmd_restore, "collect": cmd_collect, "mode1": cmd_mode1, "xdsp": cmd_xdsp, "rnd32": cmd_rnd32,
            "async": cmd_async, "pairs": cmd_pairs, "m2": cmd_m2}[a.step](a)


if __name__ == "__main__":
    sys.exit(main())
