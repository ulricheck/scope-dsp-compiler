"""Build the SHARC Lab studio kit (D-032: T0, T1, T2 on DSP 3).

Usage: build_kit.py ROOT LAB_ASM LAB_MODULE_ENCODE V10PROBE FORK_TOOLS OUT_DIR [--t2b V11PROBE]

--t2b builds the T2b kit (D-033) instead: sharc-lab-studio-kit-t2b with the MODE1 read-back module
(module/kernels modules.tsv row "labmode1") and FRESH rows for the same 17 kernels (none of the T2
inputs). Their expected words are lab::v11 predictions under MODE1 = 0 (finding R1), computed through the
packaged module (v11run.ModuleRunner). They must equal the oracle's lab.a8v11.v1 rows where the oracle has
the kernel, and the independent exact model of rnd32_check.py for the four pure-float kernels. Rows are
chosen where RND32 = 0 and RND32 = 1 give different words wherever such rows exist.

OUT_DIR/sharc-lab-studio-kit/ gets:
  modules/labnoop.dsp           (pinned 62fa5159…, the TRIAL-NOOP file)
  modules/lab_<k>.dsp           the T2 kernel modules (lab-asm obj -> module writer)
  expected.json                 per module: sha256, pads, syncCycles, heap words, exit sites;
                                per T2 kernel: rows of input pad values -> expected output words
  studio_kit.py, README.md, SHA256SUMS
and OUT_DIR/sharc-lab-studio-kit.tar.gz (deterministic member order and mtimes).

T2 rows: independent oracle rows where they exist (oracle/a8/<k>.tsv lab.a8kernels.v1, oracle/a8v10
lab.a8v10.v1; outcome ok only), otherwise lab::v10 predictions of the absolute image (labelled
"lab-predicted"). The fork pin records the sha256 of the loader files of the owner's fork
(integration branch) that the offline checks used, so preflight can say whether the studio copy is
the same.
"""
import hashlib
import io
import json
import os
import random
import shutil
import struct
import subprocess
import sys
import tarfile
from pathlib import Path

root, labasm, encode, probe, fork_tools, out = (Path(p) for p in sys.argv[1:7])
T2B = len(sys.argv) > 8 and sys.argv[7] == "--t2b"
T3 = len(sys.argv) > 8 and sys.argv[7] == "--t3"
PROBE_EXT = set()  # T3 modules assembled with lab-asm --probe-ext (D-040)
STATEFUL = set()  # T3 modules whose rows form one stateful sequence (D-049, seq_rows)
CONTRACT16 = set()  # T3 modules assembled with lab-asm --contract 16 (D-052: BTST + IF SZ / IF NOT SZ)
CONTRACT17 = set()  # T3 modules assembled with lab-asm --contract 17 (D-053: sharc-kc's per-module RND32 sequence)
MODEL = {}  # round 8 (D-053): module -> (t3r8_model kernel, rnd32 of its expected words, control?)
CHAINONLY = set()  # round 8: modules loaded only by the rnd32 chain step (no T3 rows)
ASYNCONLY = set()  # round 9: modules loaded only by the async step (no T3 rows)
R9MODEL = {}  # round 9: module -> t3r9_model kernel
PAIRSONLY = set()  # round 10: modules loaded only by the pairs step (no T3 rows)
OUTPAIRS = set()  # round 10: modules written with write_kernel_module.py --output-pairs (module/OUTPUT-PAIRS.md)
M2ONLY = set()  # round 11: modules loaded only by the m2 step (no T3 rows)
STEADY = set()  # T3 modules judged on steady-state outputs, the same from every start state (D-052, steady_rows)
XDSP = {}  # T3 cross-DSP modules (D-052): name -> DSP; run by the kit's xdsp step, not by t3
TEAR = set()  # T3 set-tear probe (D-052): recorded by the t3 step after the rows, never judged
ASTAT = {}  # T3 modules: indices of outputs that store ASTAT (studio_kit.halves_differ masks the inherited bits)
# Test hooks for integration.studio_kit.t3r6.guards and t3r7.guards only: another rows table, another directory for
# t3r6_model.py / t3r7_model.py, another modules.txt (its src= paths may be absolute). With any of them set, the
# builder checks the rows and stops with status 3 before writing any kit.
OVERRIDE_ROWS, OVERRIDE_MODEL = os.environ.get("LAB_KIT_TEST_ROWS"), os.environ.get("LAB_KIT_TEST_MODEL_DIR")
OVERRIDE_MODULES = os.environ.get("LAB_KIT_TEST_MODULES")
OVERRIDE_ASYNC = os.environ.get("LAB_KIT_TEST_ASYNC")  # round 9: another t3r9/async.tsv (t3r9_guards.py)
if OVERRIDE_MODEL:  # load them now under their module names, so every later `import t3r6_model` gets this copy
    import importlib.util
    for _m in ("t3r6_model", "t3r7_model", "t3r8_model", "t3r9_model", "t3r10_model", "t3r11_model"):
        if os.path.exists(os.path.join(OVERRIDE_MODEL, _m + ".py")):
            _spec = importlib.util.spec_from_file_location(_m, os.path.join(OVERRIDE_MODEL, _m + ".py"))
            sys.modules[_m] = importlib.util.module_from_spec(_spec)
            _spec.loader.exec_module(sys.modules[_m])


def T3ROWS():
    return Path(OVERRIDE_ROWS) if OVERRIDE_ROWS else root / "integration/studio_kit" / T3DIR / "rows.tsv"
T3DIR = (sys.argv[9] if len(sys.argv) > 9 else "t3") if T3 else None  # integration/studio_kit/<T3DIR>: t3 (round 1), t3r2
V11PROBE = Path(sys.argv[8]) if (T2B or T3) else None
# Round 7 (D-052) judges on lab::v16: argv[8] is then integration_v16probe, run with sz unknown at entry (UNK bit 20),
# so a module that reads SZ before its own BTST stops (unsupported_state) instead of reading a guessed flag.
LATE = ("t3r7", "t3r8", "t3r9", "t3r10", "t3r11")  # rounds with the running-driver check (D-052, D-053, rounds 9-11)
V16 = T3 and T3DIR in LATE
# Round 8 (D-053) judges on lab::v17 (argv[8] = integration_v17probe, sz unknown at entry as in round 7): MODE1 forms,
# the settling rule, and MODE1 and SET reported after every sample.
R8 = T3 and T3DIR == "t3r8"
# Round 9 (async_in, module/ASYNC-PADS.md phase 1, D-054): lab::v17 as in round 8; static rows against
# t3r9_model, and the async step plan (C1 whole words, C3 no lost MIDI message) on DSP 3 only.
R9 = T3 and T3DIR == "t3r9"
# Round 10 (D-055, module/OUTPUT-PAIRS.md s.6): the pairs step, a reader before and after kout3 on DSP 3, with the
# default layout and --output-pairs; expected sequences from t3r10_model and from the pin's Rack on lab::v17.
R10 = T3 and T3DIR == "t3r10"
# Round 11 (D-055 M2, driver pin 53ea7cdb): the m2 step on DSP 3, calibration modules of known header cycles
# (t3r11_gen.py, t3r11_model.HEADER), each checked on lab::v17 (runs to ret_sync, MODE1 back at the card's value).
R11 = T3 and T3DIR == "t3r11"
JUDGE = "lab::v17" if (R8 or R9 or R10 or R11) else "lab::v16" if V16 else "lab::v11"
MODE1_CARD = 0x000014FC  # lab::v11::mode1_pulsar2 (D-034, OBS T2b)
sys.path.insert(0, str(root / "integration"))
from g3v10 import Probe  # noqa: E402

KIT = out / ("sharc-lab-studio-kit-t2b" if T2B else ("sharc-lab-studio-kit-" + T3DIR) if T3 else "sharc-lab-studio-kit")
NOOP_SHA = "62fa515901b1f130625b2f0fdfd29d13a79d46840c388eb360fe9dc47bd85b38"
# stateless kernels (sync_in/param/sync_out only); pow_n excluded (over budget, G4-A3)
T2 = ["gain_q31", "gain_f32", "attenuverter", "mixer2", "muladd", "clip_knee", "clip_knee_abs", "comp_knee",
      "decay_nest", "shaper2", "ms_width", "q31_pan", "iclamp", "quant", "bitcrush", "field12", "flagrot"]
ROWS_PER = 8
# Driver pin per kit. Round 7 (D-052, owner decision 2026-12-31): f13e583, set writes both halves at once, sync blocks
# 0x40 apart. Rounds <= 6 and the T2/T2b kits rebuild as recorded: 739a2a6 (T2b preflight, 2026-12-28; 6a1f116 under
# D-032), with FORK_TOOLS from that checkout and the lab loader's 739a2a6 slot model (link_image.py --driver).
FORK_COMMIT = "f13e583" if T3DIR in LATE else "739a2a6"
if R11:  # round 11 (D-055 M2): f13e583 plus `poke` (D-055 addendum "Round 11 pin")
    FORK_COMMIT = "53ea7cdb"
# The lab loader's slot model (link_image.py --driver): 53ea7cdb changes only pulsard.py against f13e583 (D-055
# addendum; the other 7 pinned files are identical), so round 11 links with the f13e583 model.
DRIVER = "f13e583" if R11 else FORK_COMMIT
PIN_FILES = ("pulsar_modules.py", "sc_decode.py", "pulsar_boards.py", "pulsard.py", "pulsarctl.py", "sharc_dis.py")
# Round 7 also pins the files pulsard imports for `set` (pulsar_loader.py: set_both, the fix) and pulsar_delay.py, and
# its preflight checks the running pulsard's own tools directory against the pin (expected.json "driver_check").
if T3DIR in LATE:  # rounds 8 and 9 keep the round 7 pin and checks (D-053)
    PIN_FILES += ("pulsar_loader.py", "pulsar_delay.py")
py = sys.executable


def sh(*a, **kw):
    p = subprocess.run([str(x) for x in a], capture_output=True, text=True, **kw)
    if p.returncode:
        raise SystemExit(f"{a[:3]}: rc {p.returncode} {p.stderr[:400]}")
    return p.stdout


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def modules_tsv():
    rows = {}
    for line in (root / "module/kernels/modules.tsv").read_text().splitlines():
        if line and not line.startswith("#"):
            f = line.split("\t")
            rows[f[0]] = f
    return rows


def abi(path):
    s = []
    for line in Path(path).read_text().splitlines():
        f = line.split()
        if f and f[0] == "slot":
            s.append({"name": f[2], "kind": f[3], "type": f[4], "addr": int(f[5], 16)})
    return s


def oracle_rows(k, slots):
    rows = []
    a8 = root / "oracle/a8" / f"{k}.tsv"
    if a8.exists():
        lines = [l for l in a8.read_text().splitlines() if not l.startswith("#")]
        hdr = lines[0].split("\t")
        for l in lines[1:]:
            r = dict(zip(hdr, l.split("\t")))
            if r["outcome"] == "ok":
                rows.append((r["tag"], {s["name"]: r[s["name"]] for s in slots if s["kind"] != "sync_out"},
                             {s["name"]: r[s["name"]] for s in slots if s["kind"] == "sync_out"}, "oracle lab.a8kernels.v1"))
    else:
        for r in json.loads((root / "oracle/a8v10/rows.json").read_text())["rows"]:
            if r["kernel"] == k and r["outcome"] == "ok":
                rows.append((r["tag"], r["inputs"], r["out"], "oracle lab.a8v10.v1"))
    return rows


def predicted_rows(k, slots, pr, rng):
    words = sh(labasm, "--extern", "ret_sync=0x8192", "--format", "words", root / "experimental/llvm-sharc/expected" / f"{k}.s").split()
    rows = []
    edge = {"f32": [0x3F800000, 0x3F000000, 0xBF000000, 0x00000000], "i32": [0x7FFFFFFF, 0x40000000, 0xC0000000, 0]}
    n = 0
    while len(rows) < ROWS_PER and n < 200:
        ins = {}
        for s in slots:
            if s["kind"] == "sync_out":
                continue
            if n < 4:
                ins[s["name"]] = edge[s["type"]][(n + len(ins)) % 4]
            elif s["type"] == "f32":
                ins[s["name"]] = struct.unpack("<I", struct.pack("<f", rng.uniform(-1, 1)))[0]
            else:
                ins[s["name"]] = rng.getrandbits(32)
        n += 1
        t = ["pc=9000 stop=8192 max=10000 I7=0 L7=0 pm:8192=000000000000 region:c000:c3ff:rw"]
        t += [f"pm:{0x9000 + a:x}={w}" for a, w in enumerate(words)]
        t += [f"dm:{s['addr']:x}={ins[s['name']]:x}" for s in slots if s["kind"] != "sync_out"]
        head, kv = pr.state("run " + " ".join(t))
        if head["S"] != "ok":
            continue
        o = {s["name"]: "%08x" % kv.get("dm:%x" % s["addr"], 0) for s in slots if s["kind"] == "sync_out"}
        rows.append((f"pred{n}", {a: "%08x" % b for a, b in ins.items()}, o, "lab-predicted (lab::v10, absolute image)"))
    return rows


def t2b_rows(k, dsp, slots, pads, outs, mr, used):
    """Fresh rows for kernel k (see the module docstring). Returns [(tag, {slot: hex}, {slot: hex}, source)]."""
    import random as _r
    sys.path.insert(0, str(root / "integration/studio_kit"))
    import rnd32_check as M
    pad_names = [p["slot"] for p in pads]
    out_names = [v["slot"] for _, v in outs]
    o11 = [r for r in json.loads((root / "oracle/a8v11/rows.json").read_text())["rows"] if r["kernel"] == k]
    cands = []
    if o11:
        twin = {(r["chain"], r["seq"], r["i7"]): r for r in o11 if r["mode1"] == "00010000"}
        for r in o11:
            if r["mode1"] != "00000000" or r["outcome"] != "ok":
                continue
            ins = [int(r["inputs"][n], 16) for n in pad_names]
            if tuple(ins) in used:
                continue
            t1 = twin.get((r["chain"], r["seq"], r["i7"]))
            cands.append((r["tag"], ins, [int(r["out"][n], 16) for n in out_names],
                          t1 is not None and t1["out"] != r["out"], "oracle lab.a8v11.v1 + lab::v11"))
    else:
        rng = _r.Random("t2b:" + k)
        for n in range(400):
            ins = []
            for s_ in slots:
                if s_["kind"] == "sync_out":
                    continue
                if s_["type"] == "f32":
                    ins.append(struct.unpack("<I", struct.pack("<f", rng.uniform(-1, 1)))[0])
                else:
                    ins.append(rng.getrandbits(32))
            if tuple(ins) in used:
                continue
            cands.append(("fresh%d" % n, ins, None, None, "lab::v11 (module image)"))
    rows = []
    for tag, ins, want, differ, src in cands:
        st0, o0 = mr.run(str(dsp), ins, 0x00000000)
        st1, o1 = mr.run(str(dsp), ins, 0x00010000)
        if st0 != "ok" or any(h[0] != h[1] for h in o0):
            continue
        w0 = [h[0] for h in o0]
        if want is not None and w0 != want:
            raise SystemExit("t2b %s %s: lab::v11 %s != oracle %s" % (k, tag, w0, want))
        if k in ("gain_f32", "attenuverter", "muladd", "mixer2"):
            x = [M.dec(v) for v in ins]
            if [M.model("lab_%s.dsp" % k, x, 32, "tz")] != w0:
                raise SystemExit("t2b %s %s: lab::v11 differs from the exact model" % (k, tag))
            src = "lab::v11 + exact model (rnd32_check)"
        d = st1 == "ok" and [h[0] for h in o1] != w0
        rows.append((d, tag, ins, w0, src))
    rows.sort(key=lambda r: not r[0])
    pick = [r for r in rows if r[0]][:6] + [r for r in rows if not r[0]][:2]
    pick = pick if len(pick) >= 8 else rows[:8]
    return [(t, dict(zip(pad_names, ["%08x" % v for v in ins])), dict(zip(out_names, ["%08x" % v for v in w])),
             src + ("; modes differ" if d else "")) for d, t, ins, w, src in pick[:8]]


def check_fork_commit():
    """The fork checkout must be at FORK_COMMIT (read-only git query; the pinned file hashes come from it).
    FORK_TOOLS "-" builds an unpinned kit for offline replay only (replay_v11.py); it must never go to the studio."""
    if str(fork_tools) == "-":
        return
    head = subprocess.run(["git", "-C", str(fork_tools.parent), "rev-parse", "HEAD"], capture_output=True, text=True)
    if head.returncode != 0 or not head.stdout.startswith(FORK_COMMIT):
        raise SystemExit("fork checkout %s is not at the kit pin %s (HEAD %s)" % (fork_tools.parent, FORK_COMMIT,
                         head.stdout.strip() or head.stderr.strip()))


def t3_rows(k, dsp, pads, outs, mr):
    """T3 probe rows (integration/studio_kit/t3/rows.tsv). Rows lab::v11 runs at the card's MODE1 are judged;
    the others (outside contract v0.11) are recorded only. Every control row must be judged."""
    rows = []
    for line in T3ROWS().read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        m, tag, ins, hv = line.split("\t")
        if m != k:
            continue
        ins = [int(x, 16) for x in ins.split(",")]
        if len(ins) != len(pads):
            raise SystemExit("t3 %s %s: %d inputs, module has %d pads" % (k, tag, len(ins), len(pads)))
        st, o = mr.run(str(dsp), ins, MODE1_CARD)
        judged = st == "ok" and all(h[0] == h[1] for h in o) and not hv.startswith("record")
        if V16 and k in CONTRACT16:
            import t3r7_model
            if st != "ok":
                raise SystemExit("t3 %s %s: a contract-16 module must run on %s, got %s" % (k, tag, JUDGE, st))
            if judged != t3r7_model.judged_count_ok(k, ins):
                raise SystemExit("t3 %s %s: judged %s, but the round 7 scope says %s" % (k, tag, judged, not judged))
            if st == "ok" and tuple(h[0] for h in o) != t3r7_model.steady(k, ins):
                raise SystemExit("t3 %s %s: %s %s, formula (t3r7_model) %s" % (k, tag, JUDGE, ["%08x" % h[0] for h in o],
                                 ["%08x" % w for w in t3r7_model.steady(k, ins)]))
        if judged and k in PROBE_EXT:
            raise SystemExit("t3 %s %s: a --probe-ext module must never be judged (D-040)" % (k, tag))
        if hv == "control" and k in PROBE_EXT:
            raise SystemExit("t3 %s %s: control rows belong in modules without probe-ext forms (D-040)" % (k, tag))
        if hv == "control" and not judged:
            raise SystemExit("t3 %s %s: control row not predicted by %s (%s)" % (k, tag, JUDGE, st))
        src = ("%s at MODE1 %08x" % (JUDGE, MODE1_CARD)) if judged else ("record only: %s %s%s" % (
            JUDGE, st, (" " + ",".join("%08x" % h[0] for h in o)) if st == "ok" else ""))
        rows.append((tag, dict(zip([p["slot"] for p in pads], ["%08x" % v for v in ins])),
                     dict(zip([v["slot"] for _, v in outs], ["%08x" % h[0] for h in o])) if judged else None,
                     "%s; %s" % (hv, src)))
    return rows


def steady_rows(k, dsp, pads, outs, mr):
    """Steady-state rows (D-052). The kit reads an output after the settle time, thousands of samples after the last
    pad change, so the outputs of a module with private words are judged only where they are the same from every
    start state once the pads are constant. For each row: from the image's own private words and from 64 seeded
    random private states, run three 2-sample steps with the row's pads on lab::v16 (sz unknown at entry) at the
    card's MODE1. The last step's outputs must be identical from every start, equal in both halves, and equal to the
    formula t3r7_model.steady (written from the C source). Any difference stops the build."""
    import t3r7_model
    n = len(pads)
    priv = mr.priv(str(dsp), n)
    nwords = int(mr.image(str(dsp), n).get("private", {}).get("words", 0)) if priv is not None else 0
    rows = []
    for line in T3ROWS().read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        m, tag, ins, hv = line.split("\t")
        if m != k:
            continue
        ins = [int(x, 16) for x in ins.split(",")]
        if len(ins) != n:
            raise SystemExit("steady %s %s: %d inputs, module has %d pads" % (k, tag, len(ins), n))
        rng = random.Random("t3r7:%s:%s" % (k, tag))
        starts = [None] + [{priv + j: rng.getrandbits(32) for j in range(nwords)} for _ in range(64 if nwords else 0)]
        seen = set()
        for mem in starts:
            for _ in range(3):
                st, o, mem = mr.step(str(dsp), ins, MODE1_CARD, mem)
                if st != "ok":
                    raise SystemExit("steady %s %s: %s %s" % (k, tag, JUDGE, st))
            if any(h[0] != h[1] for h in o):
                raise SystemExit("steady %s %s: the two halves differ %s" % (k, tag, o))
            seen.add(tuple(h[0] for h in o))
        if len(seen) != 1:
            raise SystemExit("steady %s %s: the outputs depend on the start state (%d outcomes)" % (k, tag, len(seen)))
        got = seen.pop()
        want = t3r7_model.steady(k, ins)
        if got != want:
            raise SystemExit("steady %s %s: %s %s, formula (t3r7_model) %s" % (k, tag, JUDGE, ["%08x" % w for w in got],
                             ["%08x" % w for w in want]))
        rows.append((tag, dict(zip([p["slot"] for p in pads], ["%08x" % v for v in ins])),
                     dict(zip([v["slot"] for _, v in outs], ["%08x" % w for w in got])),
                     "%s; steady state: %s at MODE1 %08x (65 start states) = formula" % (hv, JUDGE, MODE1_CARD)))
    return rows


SYNC_SPAN_PIN = 0x40  # fork f13e583 tools/pulsar_boards.py:30 (PULSAR2 sync_span); t3r7_guards checks the text
SLOTS_PER_BLOCK_PIN = 28  # (0x40 - 4) / 2 on DSPs 0-4 at f13e583 (D-048 note, module 66c69b2)
XDSP_CONST = 0x5A0F3C96  # the word the kit sets on t7_cnt's pad; it must arrive unchanged on DSP 4


def xdsp_plan(ex, mr, work):
    """The cross-DSP step (D-052, module/SYNC-SLOTS.md): t7_cnt on DSP 3 (a sample counter and a constant), t7_rd on
    DSP 4 (copies both). Checked here on lab::v16 at the card's MODE1: the counter adds 1 per sample in its own half
    (I7) and wraps; the constant passes in both halves; the reader copies any two words in both halves."""
    src = next(n for n, m in ex["modules"].items() if m.get("dsp") == 3 and m["kernel"] in XDSP)
    dst = next(n for n, m in ex["modules"].items() if m.get("dsp") == 4 and m["kernel"] in XDSP)
    ps, pd = KIT / "modules" / src, KIT / "modules" / dst
    if (ex["modules"][src]["numIn"], ex["modules"][src]["numSyncOut"]) != (2, 3) or \
            (ex["modules"][dst]["numIn"], ex["modules"][dst]["numSyncOut"]) != (2, 2):
        raise SystemExit("xdsp: t7_cnt must have 2 inputs and 3 outputs, t7_rd 2 inputs and 2 outputs")
    priv = mr.priv(str(ps), 2)  # the image cache is keyed by path: link it with both inputs
    rng = random.Random("t3r7:xdsp")
    for c0 in (0, 0x7FFFFFFE, 0xFFFFFFFE):
        back = rng.getrandbits(32)
        st, o, mem = mr.step(str(ps), [XDSP_CONST, back], MODE1_CARD, {priv: c0})
        want = [[(c0 + 1) & 0xFFFFFFFF, (c0 + 2) & 0xFFFFFFFF], [XDSP_CONST, XDSP_CONST], [back, back]]
        if st != "ok" or o != want or mem[priv] != (c0 + 2) & 0xFFFFFFFF:
            raise SystemExit("xdsp: t7_cnt from %08x on %s: %s %s, want %s" % (c0, JUDGE, st, o, want))
    for _ in range(16):
        ins = [rng.getrandbits(32), rng.getrandbits(32)]
        st, o = mr.run(str(pd), ins, MODE1_CARD)
        if st != "ok" or o != [[ins[0]] * 2, [ins[1]] * 2]:
            raise SystemExit("xdsp: t7_rd %s on %s: %s %s" % (ins, JUDGE, st, o))
    # Where the driver at the pin puts the slots (DOC-3P, fork f13e583): block of DSP d at COMM_BASE + sync_span * d
    # (pulsar_modules.py:47, :405), sync_span 0x40 on a Pulsar II (pulsar_boards.py:30), slot = base - 4 + 2 * count
    # (pulsar_modules.py:743) where count starts at tcb_count 3 for a block that has not grown (:406). A block only
    # grows, and pulsard hands the slots of unloaded modules out again in FIFO order (pulsard.py:325-351, :393-399),
    # so after t3 the slots are other ones (e.g. 0xC14C, 0xC14E): judged is "distinct even slots in the DSP's block,
    # [base + 4, base + 4 + 2 * 28)"; the exact values of a fresh block (0xC144, 0xC146 on DSP 3) are recorded only.
    # Round 6 saw 0xC144 on 57f785d.
    span = SYNC_SPAN_PIN
    blocks = {n: 0xC080 + span * n for n in (3, 4)}
    return {"src": src, "dst": dst, "src_dsp": 3, "dst_dsp": 4, "const_pad": 0, "const": XDSP_CONST,
            "sync_span_pin": span, "block_base_pin": blocks[3], "block_base_pin_dst": blocks[4],
            "slots_per_block_pin": SLOTS_PER_BLOCK_PIN,
            "expect_slots_pin": [blocks[3] + 4, blocks[3] + 6], "expect_slots_pin_dst": [blocks[4] + 4, blocks[4] + 6],
            "wires": [[0, 0], [1, 1]], "back": [0, 1],
            "trace": {"dst_out0": 0, "dst_out1": 1, "src_out0": 2, "src_loop": 3}, "max_lag": 16,
            "checked": "%s at MODE1 %08x: counter +1 per sample with wrap, constant and loop input both halves, reader "
                       "copies" % (JUDGE, MODE1_CARD)}


def tear_plan(ex, mr):
    """The set-tear probe (D-052; third-party report: up to driver 57f785d `set` writes the two halves of a sync
    input in two messages, as the code at 739a2a6 does too, pulsar_modules.py set_in_pad). At the pin f13e583 a sync
    pad gets one "both" op (pulsar_modules.py:900, :902) that set_both sends in one transfer (pulsar_loader.py:507),
    so excess 0 is expected there; the row stays recorded. t7_tear counts the samples whose input differs from the sample before. Checked on lab::v16: no
    change keeps the count, a whole change adds exactly 1 (both halves), the count wraps. The kit sets 32 new values
    and records changes - 32: 0 if every set arrived whole, 2 for each set seen as new, old, new."""
    name = next(n for n, m in ex["modules"].items() if m.get("kernel") in TEAR)
    path = KIT / "modules" / name
    priv = mr.priv(str(path), 1)
    for prev, cnt, new, want in ((5, 7, 5, 7), (5, 7, 9, 8), (5, 0xFFFFFFFF, 6, 0)):
        st, o, mem = mr.step(str(path), [new], MODE1_CARD, {priv: prev, priv + 1: cnt})
        if st != "ok" or o != [[want, want], [new, new]] or mem[priv + 1] != want:
            raise SystemExit("tear: t7_tear prev %08x count %08x input %08x on %s: %s %s, want count %08x"
                             % (prev, cnt, new, JUDGE, st, o, want))
    first = 0x11111111
    values = [(0xA5A5A5A5 ^ (i * 0x01010101)) & 0xFFFFFFFF for i in range(1, 33)]
    if any(a == b for a, b in zip([first] + values, values)):
        raise SystemExit("tear: two consecutive set values are equal")
    return {"module": name, "first": first, "values": values, "settle": 0.05,
            "checked": "%s at MODE1 %08x: +0 without a change, +1 per whole change, wrap" % (JUDGE, MODE1_CARD)}


def seq_rows(k, dsp, pads, outs, mr, mr10):
    """Stateful sequence rows (D-049): the module stays loaded and its rows run in rows.tsv order, so each row
    starts from the private words the previous rows left. The kit sets the pads one by one and the DSP reads
    each pad through I7, so between two rows any mix of old and new pad values can run for any number of
    samples. Each mix is run on the module image on lab::v11 at the card's MODE1 and on lab::v10, from every
    possible state, and both must agree with the kernel's formula (t3r6_model.py). A row is kept only if every
    possible run order ends in one state; its output words are then judged (both halves). Before the first set
    the pads read _null (0); the first row's start state is taken as unknown.

    Model limits (review N2, S4):
    - Each pad mix is one step of two samples (I7 = 0, then 1) from a state word. That is exact for gate_hyst: its
      transition is idempotent (running a mix twice equals once) and its only state is one word not indexed by
      I7. A counter-like kernel (state that changes every sample) would need single-sample steps and is refused
      here (t3r6_model.IDEMPOTENT).
    - A pad word could also be seen half-written (any byte old or new). The formula alone is run over those byte
      mixes, and they must give the same outcome as the word mixes."""
    from itertools import product
    sys.path.insert(0, str(root / "integration/studio_kit"))
    import t3r6_model
    n = len(pads)
    if k not in t3r6_model.IDEMPOTENT:
        raise SystemExit("seq %s: not marked idempotent in t3r6_model (one 2-sample step per mix is not exact)" % k)
    priv = mr.priv(str(dsp), n)
    if priv is None or priv != mr10.priv(str(dsp), n):
        raise SystemExit("seq %s: no private word" % k)
    maps = {}

    def step(ins):
        if ins not in maps:
            m = {}
            for g in t3r6_model.STATES[k]:
                res = []
                for r, m1 in ((mr, MODE1_CARD), (mr10, None)):
                    st, o, mem = r.step(str(dsp), list(ins), m1, {priv: g})
                    if st != "ok" or any(h[0] != h[1] for h in o):
                        raise SystemExit("seq %s %s from state %d: %s %s" % (k, ins, g, st, o))
                    res.append((mem[priv], tuple(h[0] for h in o)))
                want = t3r6_model.formula(k, ins, g)
                if res[0] != res[1] or res[0] != want:
                    raise SystemExit("seq %s %s from state %d: lab::v11 %s, lab::v10 %s, formula %s"
                                     % (k, ins, g, res[0], res[1], want))
                m[g] = res[0]
            maps[ins] = m
        return maps[ins]

    rows, old, possible = [], (0,) * n, set(t3r6_model.STATES[k])
    for line in T3ROWS().read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        m, tag, ins, hv = line.split("\t")
        if m != k:
            continue
        new = tuple(int(x, 16) for x in ins.split(","))
        if len(new) != n:
            raise SystemExit("seq %s %s: %d inputs, module has %d pads" % (k, tag, len(new), n))
        mixes = {tuple(new[i] if b else old[i] for i, b in enumerate(bits)) for bits in product((0, 1), repeat=n)}
        reach = set(possible)
        while True:  # every state any sequence of mixes can leave
            more = {step(x)[g][0] for x in mixes for g in reach} - reach
            if not more <= set(t3r6_model.STATES[k]):
                raise SystemExit("seq %s %s: state words %s outside the model" % (k, tag, sorted(more)))
            if not more:
                break
            reach |= more
        final = {step(new)[g] for g in reach}
        if len(final) != 1:
            raise SystemExit("seq %s %s: the outcome depends on the order the pads change (%s)" % (k, tag, sorted(final)))
        bmix = set(product(*[{sum((nw if b else ow) & (0xFF << 8 * i) for i, b in enumerate(bits))
                              for bits in product((0, 1), repeat=4)} for ow, nw in zip(old, new)]))
        breach = set(possible)
        while True:
            more = {t3r6_model.formula(k, x, g)[0] for x in bmix for g in breach} - breach
            if not more:
                break
            breach |= more
        if {t3r6_model.formula(k, new, g) for g in breach} != final:
            raise SystemExit("seq %s %s: a half-written pad word (byte mix) can change the outcome" % (k, tag))
        (g, o), = final
        rows.append((tag, dict(zip([p["slot"] for p in pads], ["%08x" % v for v in new])),
                     dict(zip([v["slot"] for _, v in outs], ["%08x" % w for w in o])),
                     "%s; stateful sequence: lab::v11 at MODE1 %08x = lab::v10 = formula, state %d" % (hv, MODE1_CARD, g)))
        old, possible = new, {g}
    return rows


MODE1_WORDS = {"bit_set": "140b00010000", "save": "117b", "restore": "107b"}  # DOMAIN_V17 s.1 (Type 18 / Type 14 UREG 0x7B)


def r8_table():
    """t3r8/rows.tsv: [(module, tag, {pad: word}, label)]."""
    rows = []
    for line in T3ROWS().read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        m, tag, ins, hv = line.split("\t")
        rows.append((m, tag, ins, hv))
    return rows


def r8_rows(k, dsp, pads, outs, mr, obj):
    """Round 8 rows (D-053). Every row is judged, and its expected words come from two independent sources that must
    agree: t3r8_model (written from the C source, exact rational arithmetic: M24 for a --contract 17 module, M32 for a
    --contract 16 one) and the packaged module run on lab::v17 at the card's MODE1 0x000014FC (sz unknown at entry).
    The module runs from its own private words and from 16 seeded random private states, three 2-sample steps each:
    the outputs must be the same from every start (state words never reach an output), equal in both halves, and
    after every sample MODE1 must be 0x000014FC again with nothing settling. Labels: `differ` rows must have
    M24 != M32 (so the card's word shows which rounding ran), `same` rows M24 == M32. A --contract 17 module must hold
    sharc-kc's MODE1 save, BIT SET MODE1 RND32 and restore words; a --contract 16 module none of them."""
    import t3r8_model
    kern, rnd, control = MODEL[k]
    words = obj["words"]
    has = {n: any(w.startswith(v) for w in words) for n, v in MODE1_WORDS.items()}
    if (k in CONTRACT17) != rnd or (k in CONTRACT16) == rnd:
        raise SystemExit("r8 %s: rnd32=%d does not match its contract" % (k, rnd))
    if rnd and not all(has.values()):
        raise SystemExit("r8 %s: a --contract 17 float module without the MODE1 sequence %s" % (k, has))
    if not rnd and any(has.values()):
        raise SystemExit("r8 %s: a --contract 16 module with MODE1 words %s" % (k, has))
    names = [p["slot"] for p in pads]
    onames = [v["slot"] for _, v in outs]
    priv = mr.priv(str(dsp), len(pads))
    nwords = int(mr.image(str(dsp), len(pads)).get("private", {}).get("words", 0)) if priv is not None else 0
    rows, ndiff = [], 0
    for m, tag, txt, hv in r8_table():
        if m != k:
            continue
        ins = {a: int(b, 16) for a, b in (x.split("=") for x in txt.split(","))}
        if sorted(ins) != sorted(names):
            raise SystemExit("r8 %s %s: pads %s, module has %s" % (k, tag, sorted(ins), names))
        try:
            want = t3r8_model.expect(kern, ins, bool(rnd))
            other = t3r8_model.expect(kern, ins, not rnd)
        except t3r8_model.Domain as e:
            raise SystemExit("r8 %s %s: outside the model's domain: %s" % (k, tag, e))
        if sorted(want) != sorted(onames):
            raise SystemExit("r8 %s %s: model outputs %s, module %s" % (k, tag, sorted(want), onames))
        lab = hv.split()[-1]
        if lab in ("differ", "same") and (lab == "differ") != (want != other):
            raise SystemExit("r8 %s %s: labelled %s, but M24 %s M32" % (k, tag, lab, "!=" if want != other else "=="))
        ndiff += want != other
        rng = random.Random("t3r8:%s:%s" % (k, tag))
        starts = [None] + [{priv + j: rng.getrandbits(32) for j in range(nwords)} for _ in range(16 if nwords else 0)]
        seen = set()
        for mem in starts:
            for _ in range(3):
                st, o, mem = mr.step(str(dsp), [ins[n] for n in names], MODE1_CARD, mem)
                if st != "ok":
                    raise SystemExit("r8 %s %s: %s %s" % (k, tag, JUDGE, st))
                if mr.seen != [(MODE1_CARD, 0)] * 2:
                    raise SystemExit("r8 %s %s: MODE1/SET after the samples %s, want 0x%08x and 0" % (k, tag, mr.seen,
                                                                                                  MODE1_CARD))
            if any(h[0] != h[1] for h in o):
                raise SystemExit("r8 %s %s: the two halves differ %s" % (k, tag, o))
            seen.add(tuple(h[0] for h in o))
        if len(seen) != 1:
            raise SystemExit("r8 %s %s: the outputs depend on the start state (%d outcomes)" % (k, tag, len(seen)))
        got = seen.pop()
        if list(got) != [want[n] for n in onames]:
            raise SystemExit("r8 %s %s: %s %s, model (%s) %s" % (k, tag, JUDGE, ["%08x" % w for w in got],
                             "M24" if rnd else "M32", ["%08x" % want[n] for n in onames]))
        rows.append((tag, {n: "%08x" % ins[n] for n in names}, {n: "%08x" % want[n] for n in onames},
                     "%s; %s at MODE1 %08x = t3r8_model %s (RND32=%d)%s" % (
                         hv, JUDGE, MODE1_CARD, "M24" if rnd else "M32", rnd,
                         "; with RND32=%d the model gives %s" % (1 - rnd, ",".join("%08x" % other[n] for n in onames))
                         if want != other else "")))
    if not rows:
        raise SystemExit("r8 %s: no rows" % k)
    if control and ndiff < 4:
        raise SystemExit("r8 %s: a control needs at least 4 rows where M24 != M32, has %d" % (k, ndiff))
    return rows


def chain_plan(ex, mr):
    """The rnd32 step (D-053, DOMAIN_V17 HV-rnd32-restore; HV-rnd32-nest recorded only): the chain modules are loaded on DSP 3
    in the listed order, which is the order the DSP runs them every sample (pulsard inserts a loaded module at the end
    of the host list, which is the sync chain order: fork f13e583 tools/pulsard.py:539-540, tools/pulsar_modules.py:402,
    :636-637, :641, :669-680; DOC-3P; the kit checks it through _firstsync). A
    --contract 17 module that left RND32 set would change what the --contract 16 float module after it computes, and
    the MODE1 read-back module (labmode1, DM(_out0, I7) = MODE1, T2b) reads MODE1 as the chain leaves it.
    Checked here on lab::v17: each sample runs the modules one after the other, each starting from the MODE1 the one
    before left; every module must leave MODE1 = 0x000014FC with nothing settling, and the outputs must equal the T3
    rows' expected words (labmode1: 0x000014FC). The leak prediction (what the card would show if a module did not
    restore MODE1: the --contract 16 modules round with RND32 = 1, the read-back shows RND32) must differ from the
    expected words in every --contract 16 module and in the read-back, so each row tells the two apart."""
    import t3r8_model
    chain = [(tag, txt, hv) for m, tag, txt, hv in r8_table() if m == "chain"]
    if not chain:
        raise SystemExit("chain: no rows")
    order = None
    plan_rows = []
    mems = {}
    for tag, txt, hv in chain:
        pairs = [x.split("=") for x in txt.split(",")]
        o = [a for a, _ in pairs]
        if order is None:
            order = o
        if o != order:
            raise SystemExit("chain %s: order %s differs from %s" % (tag, o, order))
        ins, want, leak = {}, {}, {}
        rnd_before = False  # would a missing restore leave RND32 set for this module?
        for a, b in pairs:
            name = a + ".dsp"
            m = ex["modules"][name]
            if b == "-":
                if m["numIn"] or m["kernel"] not in CHAINONLY or m["outputs"] != ["mode1"]:
                    raise SystemExit("chain %s: %s needs a row tag" % (tag, a))
                ins[name], want[name] = [], [MODE1_CARD]
                leak[name] = [MODE1_CARD | (t3r8_model.RND32 if rnd_before else 0)]
                continue
            r = next((x for x in ex["t2"].get(name, []) if x["tag"] == b), None)
            if r is None or r["out"] is None:
                raise SystemExit("chain %s: %s has no judged row %s" % (tag, a, b))
            kern, rnd, _ = MODEL[m["kernel"]]
            ins[name], want[name] = r["in"], r["out"]
            if not rnd and rnd_before:
                lk = t3r8_model.expect(kern, dict(zip(m["pads"], r["in"])), True)
                leak[name] = [lk[n] for n in m["outputs"]]
            else:
                leak[name] = r["out"]
            rnd_before = rnd_before or bool(rnd)
        for name in want:
            k = ex["modules"][name]["kernel"]
            if (k in CHAINONLY or not MODEL[k][1]) and order.index(name[:-4]) > 0 and leak[name] == want[name]:
                raise SystemExit("chain %s: %s: a missing restore would not change its words (%s)" % (tag, name, want[name]))
        for _ in range(3):  # three 2-sample rounds, modules sample by sample in chain order
            for i7 in (0, 1):
                m1 = MODE1_CARD
                for a in order:
                    name = a + ".dsp"
                    st, o, mems[name] = mr.step(str(KIT / "modules" / name), ins[name], m1, mems.get(name), i7s=(i7,))
                    if st != "ok" or mr.seen != [(MODE1_CARD, 0)]:
                        raise SystemExit("chain %s: %s on %s from MODE1 %08x: %s, MODE1/SET after %s" % (
                            tag, name, JUDGE, m1, st, mr.seen))
                    m1 = mr.seen[-1][0]
        for a in order:
            name = a + ".dsp"
            img = mr.image(str(KIT / "modules" / name), len(ins[name]))
            got = [[mems[name].get(int(img["outputs"]["_out%d" % j], 16) + h, 0) for h in (0, 1)]
                   for j in range(len(img["outputs"]))]
            if got != [[w, w] for w in want[name]]:
                raise SystemExit("chain %s: %s on %s %s, want %s" % (tag, name, JUDGE, got, want[name]))
        plan_rows.append({"tag": tag, "label": hv, "in": ins, "out": want, "leak": leak})
    return {"order": [a + ".dsp" for a in order], "rows": plan_rows, "mode1": MODE1_CARD, "rnd32": t3r8_model.RND32,
            "window": 0.2,
            "checked": "%s, modules sample by sample in load order, each from the MODE1 the one before left: MODE1 "
                       "%08x and nothing settling after every module; outputs = T3 rows = t3r8_model" % (JUDGE, MODE1_CARD)}


def r9_table(name):
    """t3r9/<name>.tsv lines, split at tabs (comments and blank lines dropped)."""
    p = root / "integration/studio_kit" / T3DIR / name
    if name == "rows.tsv" and OVERRIDE_ROWS:
        p = Path(OVERRIDE_ROWS)
    if name == "async.tsv" and OVERRIDE_ASYNC:
        p = Path(OVERRIDE_ASYNC)
    return [l.split("\t") for l in p.read_text().splitlines() if l.strip() and not l.startswith("#")]


def r9_words(txt):
    return {a: int(b, 16) for a, b in (x.split("=") for x in txt.split(","))}


def r9_v17(mr, dsp, names, ins, apads, starts=1, tag=""):
    """The packaged module on lab::v17 at the card's MODE1, from its own private words and from `starts` - 1 seeded
    random private states, three 2-sample steps each; async_in pads get a 1-word value (v11run async_pads). The
    outputs must be the same from every start, equal in both halves, and MODE1 0x000014FC with nothing settling after
    every sample. Returns the output words."""
    priv = mr.priv(str(dsp), len(names))
    nwords = int(mr.image(str(dsp), len(names)).get("private", {}).get("words", 0)) if priv is not None else 0
    rng = random.Random("t3r9:%s:%s" % (dsp.name, tag))
    seen = set()
    for mem in [None] + [{priv + j: rng.getrandbits(32) for j in range(nwords)} for _ in range(starts - 1 if nwords else 0)]:
        for _ in range(3):
            st, o, mem = mr.step(str(dsp), [ins[n] for n in names], MODE1_CARD, mem, async_pads=apads)
            if st != "ok":
                raise SystemExit("r9 %s %s: %s %s" % (dsp.name, tag, JUDGE, st))
            if mr.seen != [(MODE1_CARD, 0)] * 2:
                raise SystemExit("r9 %s %s: MODE1/SET after the samples %s, want 0x%08x and 0" % (dsp.name, tag, mr.seen,
                                                                                               MODE1_CARD))
        if any(h[0] != h[1] for h in o):
            raise SystemExit("r9 %s %s: the two halves differ %s" % (dsp.name, tag, o))
        seen.add(tuple(h[0] for h in o))
    if len(seen) != 1:
        raise SystemExit("r9 %s %s: the outputs depend on the start state (%d outcomes)" % (dsp.name, tag, len(seen)))
    return list(seen.pop())


def r9_mode1_words(k, obj):
    """A --contract 17 float module (asyncgain) must hold sharc-kc's MODE1 sequence; kasync and midiclk none."""
    has = {n: any(w.startswith(v) for w in obj["words"]) for n, v in MODE1_WORDS.items()}
    flt = R9MODEL.get(k) == "asyncgain"
    if flt and not all(has.values()):
        raise SystemExit("r9 %s: a --contract 17 float module without the MODE1 sequence %s" % (k, has))
    if not flt and any(has.values()):
        raise SystemExit("r9 %s: MODE1 words in a module without float arithmetic %s" % (k, has))


def r9_rows(k, dsp, pads, outs, mr, obj):
    """Round 9 t3 rows (async_in). Every row is judged; its expected words come from two independent sources that
    must agree: t3r9_model (from the source) and the packaged module on lab::v17 with 1-word async cells."""
    import t3r9_model
    r9_mode1_words(k, obj)
    kern = R9MODEL[k]
    names = [p["slot"] for p in pads]
    onames = [v["slot"] for _, v in outs]
    apads = tuple(i for i, p in enumerate(pads) if p["kind"] == "async_in")
    if not apads:
        raise SystemExit("r9 %s: no async_in pad" % k)
    rows = []
    for m, tag, txt, lab in r9_table("rows.tsv"):
        if m != k:
            continue
        ins = r9_words(txt)
        if sorted(ins) != sorted(names):
            raise SystemExit("r9 %s %s: pads %s, module has %s" % (k, tag, sorted(ins), names))
        try:
            want = t3r9_model.expect(kern, ins)
        except t3r9_model.Domain as e:
            raise SystemExit("r9 %s %s: outside the model's domain: %s" % (k, tag, e))
        if sorted(want) != sorted(onames):
            raise SystemExit("r9 %s %s: model outputs %s, module %s" % (k, tag, sorted(want), onames))
        got = r9_v17(mr, dsp, names, ins, apads, starts=17, tag=tag)
        if got != [want[n] for n in onames]:
            raise SystemExit("r9 %s %s: %s %s, model %s" % (k, tag, JUDGE, ["%08x" % w for w in got],
                             ["%08x" % want[n] for n in onames]))
        rows.append((tag, {n: "%08x" % ins[n] for n in names}, {n: "%08x" % want[n] for n in onames},
                     "%s; %s at MODE1 %08x (1-word async cells) = t3r9_model" % (lab, JUDGE, MODE1_CARD)))
    if not rows:
        raise SystemExit("r9 %s: no rows" % k)
    return rows


def pin_value_ops(dsp, pads, work):
    """The pin's own set_in_pad for every pad (module/loader/link_image.py --loader both, the fork at FORK_COMMIT run
    by the module lane's harness under -I; the lab's re-implementation must give the same image): a sync pad gets a
    2-word cell written by one `both`, an async_in pad a 1-word cell written by one `set` (fork f13e583
    pulsar_modules.py:888-902). Returns [[op, cell], ...] in pad order."""
    if str(fork_tools) == "-":
        return None
    work.mkdir(parents=True, exist_ok=True)
    a = [py, "-I", "-B", root / "module/loader/link_image.py", dsp, "--dsp", "3", "--loader", "both",
         "--sndpulsar", fork_tools.parent, "--pin", FORK_COMMIT, "--work", work]
    for i in range(len(pads)):
        a += ["--value", "input%d=0x%x" % (i, 0x1000 + i)]
    img = json.loads(sh(*a))
    ops = img["value_ops"]
    kinds = ["set" if p["kind"] == "async_in" else "both" for p in pads]
    if [o[0] for o in ops] != kinds or [int(o[2], 16) for o in ops] != [0x1000 + i for i in range(len(pads))]:
        raise SystemExit("%s: the pin's set_in_pad gives %s, want one %s per pad" % (dsp.name, ops, kinds))
    return [[o[0], o[1]] for o in ops]


def r9_async_plan(ex, mr, work):
    """The async step (README_T3R9.md): C1 and C1f trace a module's outputs while the host sets its async_in pads
    many times (kasync: every output is an async word or x + it; asyncgain: oa, ob from the async g), C3 counts MIDI
    messages through midiclk. Every expected word is checked on lab::v17 (the packaged module, 1-word async cells) and
    equals t3r9_model; every consecutive pair of set words is proven tear-safe (t3r9_model.tear_safe)."""
    import t3r9_model as M
    tab = r9_table("async.tsv")
    plan = {"batch": 16, "checked": "%s at MODE1 %08x, 1-word async cells = t3r9_model" % (JUDGE, MODE1_CARD)}

    def mod(name):
        m = ex["modules"][name + ".dsp"]
        return m, KIT / "modules" / (name + ".dsp")
    # C1: kasync
    (c1,) = [r for r in tab if r[0] == "c1"]
    m, dsp = mod(c1[1])
    fixed = r9_words(c1[2])
    seq = [r9_words(r[3]) for r in tab if r[0] == "c1seq"]
    if [int(r[2]) for r in tab if r[0] == "c1seq"] != list(range(len(seq))):
        raise SystemExit("c1: steps out of order")
    apads = tuple(i for i, k in enumerate(m["pad_kinds"]) if k == "async_in")
    aslots = [m["pads"][i] for i in apads]
    want = []
    for k, s in enumerate(seq):
        ins = dict(fixed, **s)
        w = M.expect("kasync", ins)
        got = r9_v17(mr, dsp, m["pads"], ins, apads, tag="c1:%d" % k)
        if got != [w[n] for n in m["outputs"]]:
            raise SystemExit("c1 %d: %s %s, model %s" % (k, JUDGE, got, w))
        want.append(got)
    for j, n in enumerate(m["outputs"]):
        col = [w[j] for w in want]
        if len(set(col)) != len(col):
            raise SystemExit("c1: output %s repeats a word" % n)
    for p in aslots:
        col = [s[p] for s in seq]
        same = [k for k in range(1, len(col)) if any(((col[k] ^ col[k - 1]) >> (8 * b)) & 0xFF == 0 for b in range(4))]
        if same:
            raise SystemExit("c1 pad %s: steps %s do not differ from the word before in every byte" % (p, same[:4]))
        probs = M.tear_safe(col, lambda v, p=p: [M.expect("kasync", dict(fixed, **dict(seq[0], **{p: v})))[n]
                                                 for n in m["outputs"] if (n == "y" and p == "a") or
                                                 (n == "mo" and p == "m") or (n == "go" and p == "g")])
        if probs:
            raise SystemExit("c1 pad %s: not tear-safe: %s" % (p, probs[:3]))
    plan["c1"] = {"module": c1[1] + ".dsp", "fixed": [[m["pads"].index(p), v] for p, v in fixed.items()],
                  "async": [m["pads"].index(p) for p in aslots],
                  "seq": [[s[p] for p in aslots] for s in seq], "want": want}
    # C1f: asyncgain
    (c1f,) = [r for r in tab if r[0] == "c1f"]
    m, dsp = mod(c1f[1])
    fixed = r9_words(c1f[2])
    gs = [r9_words(r[3])["g"] for r in tab if r[0] == "c1fseq"]
    apads = tuple(i for i, k in enumerate(m["pad_kinds"]) if k == "async_in")
    if [m["pads"][i] for i in apads] != ["g"]:
        raise SystemExit("c1f: the async pad must be g, got %s" % [m["pads"][i] for i in apads])

    def outs(v):
        o = M.expect("asyncgain", dict(fixed, g=v))
        return [o[n] for n in m["outputs"]]
    want = []
    for k, g in enumerate(gs):
        ins = dict(fixed, g=g)
        got = r9_v17(mr, dsp, m["pads"], ins, apads, tag="c1f:%d" % k)
        if got != outs(g):
            raise SystemExit("c1f %d: %s %s, model %s" % (k, JUDGE, got, outs(g)))
        want.append(got)
    for j in range(len(m["outputs"])):
        if len(set(w[j] for w in want)) != len(want):
            raise SystemExit("c1f: output %d repeats a word" % j)
    same = [k for k in range(1, len(gs)) if not (gs[k] ^ gs[k - 1]) & 0xFFFF or not (gs[k] ^ gs[k - 1]) >> 16]
    if same:
        raise SystemExit("c1f: steps %s do not differ from the word before in both halves" % same[:4])
    probs = M.tear_safe(gs, outs)
    if probs:
        raise SystemExit("c1f: not tear-safe: %s" % probs[:3])
    plan["c1f"] = {"module": c1f[1] + ".dsp", "fixed": [[m["pads"].index(p), v] for p, v in fixed.items()],
                   "async": [m["pads"].index("g")], "seq": [[g] for g in gs], "want": want}
    # C3: midiclk. The host's words: a start message, then n clock messages; every message toggles bit 31.
    (c3,) = [r for r in tab if r[0] == "c3"]
    m, dsp = mod(c3[1])
    if m["pads"] != ["midi", "div"] or m["outputs"] != ["pulse", "ticks"] or m["pad_kinds"] != ["async_in", "async_in"]:
        raise SystemExit("c3: midiclk pads/outputs %s %s %s" % (m["pads"], m["outputs"], m["pad_kinds"]))
    cfg = {a: int(b, 0) for a, b in (x.split("=") for x in c3[2].split(","))}  # decimal counts, 0x for hex
    phases = [{"div": cfg["div_a"], "n": cfg["na"]}, {"div": cfg["div_b"], "n": cfg["nb"]},
              {"div": cfg["div_p"], "n": cfg["np"], "paced": True}]  # p: the paced control (review S1)
    # lab::v17 and the model over the whole host sequence, each word held for two samples (I7 0, 1), state carried
    st, mem, cur, midi = {"last": 0, "count": 0}, None, 0, 0
    img = mr.image(str(dsp), 2)
    oaddr = [int(img["outputs"]["_out%d" % j], 16) for j in range(2)]
    for ph in phases:
        msgs = [M.START] + [M.CLOCK] * ph["n"]
        pulses = 0
        for t, status in enumerate(msgs):
            cur = (cur ^ M.BIT31) & M.BIT31
            midi = cur | status
            for i7 in (0, 1):
                s2, mem_ = mr.step(str(dsp), [midi, ph["div"]], MODE1_CARD, mem, i7s=(i7,), async_pads=(0, 1))[0::2]
                if s2 != "ok" or mr.seen != [(MODE1_CARD, 0)]:
                    raise SystemExit("c3: %s %s, MODE1/SET %s" % (JUDGE, s2, mr.seen))
                mem = mem_
                st, p, tk = M.midiclk_sample(st, midi, ph["div"])
                got = [mem.get(oaddr[0] + i7, 0), mem.get(oaddr[1] + i7, 0)]
                if got != [p, tk]:
                    raise SystemExit("c3 div %x message %d sample %d: %s %s, model %s" % (
                        ph["div"], t, i7, JUDGE, ["%08x" % x for x in got], ["%08x" % p, "%08x" % tk]))
                pulses += p != 0
        ph["ticks_end"] = st["count"]
        ph["pulses"] = pulses
        ph["ticks_after_start"] = 0
    if phases[0]["ticks_end"] != phases[0]["n"] or phases[0]["pulses"] or \
            phases[1]["pulses"] != phases[1]["n"] // phases[1]["div"] or phases[1]["ticks_end"] != phases[1]["n"] % phases[1]["div"] or \
            phases[2]["ticks_end"] != phases[2]["n"] or phases[2]["pulses"] or phases[1]["div"] < 2:
        raise SystemExit("c3: unexpected phase results %s" % phases)
    plan["c3"] = {"module": c3[1] + ".dsp", "midi_pad": 0, "div_pad": 1, "pulse_word": M.F32_ONE, "phases": phases,
                  "clock": M.CLOCK, "start": M.START}
    return plan


def r10_module_facts(path, nin, pairs):
    """Round 10: the declared sync output pads of a packaged module as the lab reader sees them (names, in pad order),
    and whether it has the pair layout. read_module.py names: module, description, then (name, description) per pad,
    inputs first."""
    f = json.loads(sh(py, "-B", root / "module/writer/read_module.py", path))
    if bool(f.get("output_pairs")) != pairs:
        raise SystemExit("%s: output_pairs %s, expected %s" % (path.name, f.get("output_pairs"), pairs))
    names = f["names"][2::2]
    outs = names[nin:nin + f["numSyncOut"]]
    if pairs and (len(outs) % 2 or any(not outs[2 * j + 1].endswith("_w2") or outs[2 * j + 1] != outs[2 * j] + "_w2"
                                       for j in range(len(outs) // 2))):
        raise SystemExit("%s: pair layout pads %s are not name, name_w2, ..." % (path.name, outs))
    if not pairs and any(o.endswith("_w2") for o in outs):
        raise SystemExit("%s: a _w2 pad without the pair layout: %s" % (path.name, outs))
    return {"declared_sync_out": f["numSyncOut"], "out_pad_names": outs, "output_pairs": pairs}


def r10_pairs_plan(ex, mr, work):
    """Round 10 (D-055, module/OUTPUT-PAIRS.md s.6): for each layout, the graph the pairs step builds on DSP 3
    (reader-before, kout3, reader-after, loaded in that order; both readers wired to kout3's output 1, pad 1 in the
    default layout, pad 2 with pairs) is linked with the pin's own Rack.load / set_in_pad / connect
    (module/loader/upstream_harness.py chain, fork f13e583) and run on lab::v17 sample by sample, the whole DSP 3 image
    in one run per sample (I7 = n & 1, MODE1 0x14FC). The readers' words must equal t3r10_model in every sample,
    and studio_kit.pairs_judge must pass them for that layout and refuse them for the other one."""
    import t3r10_model as M
    sys.path.insert(0, str(root / "integration/studio_kit"))
    import studio_kit as K
    if str(fork_tools) == "-":
        raise SystemExit("t3r10: the pairs plan needs the fork checkout (the pin's Rack)")
    d, n_sim = 1, 40
    rb, ra = "r10_kread_before.dsp", "r10_kread_after.dsp"
    plan = {"reader_before": rb, "reader_after": ra, "d": d, "d_pad": 0, "samples": 100000, "runs": [],
            "checked": "%s on the pin's Rack (upstream_harness chain, f13e583), %d samples, = t3r10_model" % (JUDGE, n_sim)}
    seqs = {}
    for key, wname, layout in (("A", "r10_kout3.dsp", "default"), ("B", "r10_kout3p.dsp", "pairs")):
        wm = ex["modules"][wname]
        pad = 2 if layout == "pairs" else 1
        if wm["out_pad_names"][pad] != "y1" or layout == "pairs" and pad % 2:
            raise SystemExit("t3r10 %s: pad %d is %s, not y1" % (key, pad, wm["out_pad_names"][pad]))
        spec = work / ("r10_%s.spec.json" % key)
        spec.write_text(json.dumps({"modules": [{"path": str(KIT / "modules" / rb), "dsp": 3},
                                                {"path": str(KIT / "modules" / wname), "dsp": 3, "values": {"0": d}},
                                                {"path": str(KIT / "modules" / ra), "dsp": 3}],
                                    "wires": [[1, pad, 0, 0, False], [1, pad, 2, 0, False]]}))
        g = json.loads(sh(py, "-I", "-B", root / "module/loader/upstream_harness.py", "--sndpulsar=%s" % fork_tools.parent,
                          "--pin=%s" % FORK_COMMIT, "chain", spec, work / ("r10_%s.h" % key)))
        mb, mw, ma = g["modules"]
        if not (mb["inputs"]["0"] == ma["inputs"]["0"] == mw["outputs"][pad]) or any(mw["sync_slots"]) or \
                g["dsps"]["3"]["chain"] != [m["name"] for m in g["modules"]]:
            raise SystemExit("t3r10 %s: the pin's graph is not as planned: %s" % (key, json.dumps(g["modules"])[:400]))
        v = g["dsps"]["3"]
        dm = {int(a, 16): int(w, 16) for a, w in v["dm"].items()}
        for x in (int(v["null"], 16), int(v["null"], 16) + 1):
            dm.setdefault(x, 0)
        got_b, got_a = [], []
        for n in range(n_sim):
            t = ["pc=%s stop=%s max=200000 MODE1=%08x I7=%x L7=0 UNK=100000 pm:%s=000000000000 region:%x:%x:rw" % (
                v["entry"], v["ret_sync"], MODE1_CARD, n & 1, v["ret_sync"], 0xC000, 0xDFFF)]
            t += ["pm:%s=%s" % (a, w) for a, w in v["pm"].items()]
            t += ["dm:%x=%x" % (a, w) for a, w in sorted(dm.items())]
            head, kv = mr.pr.state("run " + " ".join(t))
            if head["S"] != "ok":
                raise SystemExit("t3r10 %s sample %d: %s %s" % (key, n, JUDGE, head))
            dm.update({int(k_[3:], 16): w for k_, w in kv.items() if k_.startswith("dm:")})
            got_b.append(dm[int(mb["outputs"][0], 16) + (n & 1)])
            got_a.append(dm[int(ma["outputs"][0], 16) + (n & 1)])
        want_b, want_a = M.sequences(n_sim, layout, d)
        if got_b != want_b or got_a != want_a:
            bad = next(n for n in range(n_sim) if (got_b[n], got_a[n]) != (want_b[n], want_a[n]))
            raise SystemExit("t3r10 %s sample %d: %s before %08x after %08x, model %08x %08x" % (
                key, bad, JUDGE, got_b[bad], got_a[bad], want_b[bad], want_a[bad]))
        seqs[layout] = (got_b[4:], got_a[4:])
        plan["runs"].append({"key": key, "writer": wname, "layout": layout, "out_pad": pad,
                             "first": {"before": ["%08x" % x for x in got_b[:12]], "after": ["%08x" % x for x in got_a[:12]]},
                             "pin_graph": {"reader_input": mb["inputs"]["0"], "writer_output": mw["outputs"][pad]}})
    for layout, (b, a_) in seqs.items():
        other = "pairs" if layout == "default" else "default"
        if K.pairs_judge(b, a_, layout, d)[0] or not K.pairs_judge(b, a_, other, d)[0]:
            raise SystemExit("t3r10: studio_kit.pairs_judge does not tell the %s layout from the %s one" % (layout, other))
    return plan


def r11_m2_plan(ex, mr):
    """Round 11 (D-055 M2): the m2 step's states (t3r11_model.STATES, in that order) with each module's header
    syncCycles, which must equal t3r11_model.HEADER (by construction, t3r11_gen.py), and whether the state is judged.
    Each module must run on lab::v17 at the card's MODE1 to ret_sync in both halves, leave MODE1 at the card's value
    with nothing settling, and (no inputs, no outputs) write no DM word but its own MODE1 save word."""
    import t3r11_model as M
    states = []
    judged = set(M.judged_states())
    prev = None
    for name, module in M.STATES:
        hdr = 0 if module is None else ex["modules"][module]["syncCycles"]
        if module is not None:
            if hdr != M.HEADER[module]:
                raise SystemExit("t3r11 %s: header syncCycles %d, t3r11_model %d" % (module, hdr, M.HEADER[module]))
            m = ex["modules"][module]
            if m["numIn"] or m["numSyncOut"]:
                raise SystemExit("t3r11 %s: a calibration module has no pads and no outputs" % module)
            path = KIT / "modules" / module
            img = mr.image(str(path), 0)
            st, outs, mem = mr.step(str(path), [], MODE1_CARD, None)
            if st != "ok" or len(mr.seen) != 2 or any(x != (MODE1_CARD, 0) for x in mr.seen):
                raise SystemExit("t3r11 %s on %s: %s, MODE1/settling after each sample %s (want %08x, 0)" % (
                    module, JUDGE, st, mr.seen, MODE1_CARD))
            own = {int(img["seg_mod"]["base"], 16) + j: int(w, 16) for j, w in enumerate(img["seg_mod"]["words"])}
            changed = sorted(a for a, v in mem.items() if own.get(a, 0) != v)
            save = [int(img["seg_mod"]["base"], 16) + x["seg_mod_word"] for x in [m.get("mode1save")] if x]
            if any(a not in save for a in changed):
                raise SystemExit("t3r11 %s: writes DM %s, not only its MODE1 save word" % (module, ["%04x" % a for a in changed]))
        states.append({"name": name, "module": module, "header": hdr, "judged": name in judged,
                       "margin": (prev - hdr) if prev is not None else None})
        prev = hdr
    if [s["name"] for s in states if s["judged"]] != sorted(judged, key=[n for n, _ in M.STATES].index) or not judged:
        raise SystemExit("t3r11: the judged states %s do not follow the plan" % [s["name"] for s in states if s["judged"]])
    return {"states": states, "addr": 0xC40D, "symbol": "_tcount", "value": 0, "dsp": 3, "reads": 6, "spacing_s": 0.025,
            "wait_s": 0.05, "retries": 3, "move_margin": M.MOVE_MARGIN, "decision": "D-055 M2 (values record only; meaning HYP)",
            "checked": "%s at MODE1 %08x: each module runs to ret_sync and leaves MODE1 with nothing settling; header "
                       "syncCycles = t3r11_model.HEADER" % (JUDGE, MODE1_CARD),
            "source": "fork 53ea7cdb tools/pulsard.py Graph.poke (DM 0xC40D, value 0 only); docs/dsp_boot_analysis.md:553-560"}


def main():
    check_fork_commit()
    if KIT.exists():
        shutil.rmtree(KIT)
    (KIT / "modules").mkdir(parents=True)
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    mt = modules_tsv()
    ex = {"schema": "lab.studio_kit.v1", "decision": "D-033" if T2B else ({"t3r2": "D-038", "t3r3": "D-040", "t3r4": "D-043", "t3r5": "D-045", "t3r6": "D-049", "t3r7": "D-052", "t3r8": "D-053", "t3r9": "D-054", "t3r10": "D-055", "t3r11": "D-055"}.get(T3DIR, "D-036")) if T3 else "D-032", "operator": "sharc-lab-verification01", "dsp": 3,
          "lab_commit": sh("git", "-C", root, "rev-parse", "HEAD").strip(), "noop": "labnoop.dsp", "modules": {}, "t2": {},
          "fork_pin": ({"commit": "unpinned (offline replay only)", "files": {}} if str(fork_tools) == "-" else
                       {"commit": FORK_COMMIT, "files": {f: sha(fork_tools / f) for f in PIN_FILES if (fork_tools / f).exists()}})}
    # T1: the pinned no-op module
    tsv = sh(encode, root / "module/kernels/noop.kernel.tsv")
    (work / "n.tsv").write_text(tsv)
    sh(py, "-B", root / "module/writer/write_module.py", work / "n.tsv", KIT / "modules/labnoop.dsp", "--kind", "noop")
    if sha(KIT / "modules/labnoop.dsp") != NOOP_SHA:
        raise SystemExit("labnoop.dsp hash differs from the TRIAL-NOOP pin")
    ex["modules"]["labnoop.dsp"] = {"sha256": NOOP_SHA, "numIn": 0, "numSyncOut": 0, "syncCycles": 3, "pm_words": 3,
                                    "dm_words": 6, "exit_sites": [0], "title": "LabNoop"}
    pr = Probe(str(probe))
    rng = random.Random(21065)
    if T2B:
        sys.path.insert(0, str(root / "integration/studio_kit"))
        from v11run import ModuleRunner
        mr = ModuleRunner(str(root), str(V11PROBE), str(work / "v11"), driver=DRIVER)
        used = set()
        for line in (root / "integration/studio_kit/observed/t2-20261228-182048.tsv").read_text().splitlines():
            if not line.startswith("#"):
                used.add(tuple(int(x, 16) for x in line.split("\t")[3].split(",")))
        f = mt["labmode1"]
        (work / "labmode1.json").write_text(sh(labasm, "--format", "obj", root / f[1]))
        sh(py, "-B", root / "module/writer/write_kernel_module.py", work / "labmode1.json", root / f[2],
           KIT / "modules/lab_mode1.dsp", "--json", work / "labmode1.facts.json")
        facts = json.loads((work / "labmode1.facts.json").read_text())
        obj = json.loads((work / "labmode1.json").read_text())
        for m1 in (0x00000000, 0x00010000, 0x00001800, 0x00011C84):
            st_, o_ = mr.run(str(KIT / "modules/lab_mode1.dsp"), [], m1)
            if st_ != "ok" or o_ != [[m1, m1]]:
                raise SystemExit("lab_mode1.dsp does not read back MODE1 %08x on lab::v11: %s %s" % (m1, st_, o_))
        if mr.run(str(KIT / "modules/lab_mode1.dsp"), [], 0x00018000)[0] != "unsupported_state":
            raise SystemExit("lab_mode1.dsp: TRUNC=1 not rejected")
        ex["modules"]["lab_mode1.dsp"] = {"sha256": sha(KIT / "modules/lab_mode1.dsp"), "kernel": "labmode1", "numIn": 0,
                                          "numSyncOut": 1, "syncCycles": facts["syncCycles"], "pm_words": len(obj["words"]),
                                          "dm_words": facts["sections"]["seg_mod"]["words"],
                                          "exit_sites": [r["word"] for r in obj["relocs"] if r["symbol"] == "ret_sync"],
                                          "title": "Lab MODE1", "pads": [], "outputs": ["mode1"]}
        ex["mode1"] = {"module": "lab_mode1.dsp", "repeat": 3,
                       "expect": {"0": 0, "1": 0, "13": 0, "15": 0, "16": 0}}
    if T3:
        sys.path.insert(0, str(root / "integration/studio_kit"))
        from v11run import ModuleRunner
        mr = ModuleRunner(str(root), str(V11PROBE), str(work / "v11"), extra="UNK=100000" if V16 else "", driver=DRIVER)
        lst = Path(OVERRIDE_MODULES) if OVERRIDE_MODULES else root / "integration/studio_kit" / T3DIR / "modules.txt"
        # modules.txt: one module per line, optionally followed by "probe-ext" (assembled with lab-asm --probe-ext,
        # include/lab/PROBE-EXT.md, D-040; lab::v11 cannot run such a module, so its rows are record-only)
        lines = [l.split() for l in lst.read_text().splitlines() if l.strip()] if lst.exists() else \
            [[k] for k in ("t3_shift", "t3_bit", "t3_fd", "t3_fix")]
        PROBE_EXT.update(l[0] for l in lines if "probe-ext" in l[1:])
        STATEFUL.update(l[0] for l in lines if "stateful" in l[1:])
        CONTRACT16.update(l[0] for l in lines if "contract16" in l[1:])
        STEADY.update(l[0] for l in lines if "steady" in l[1:])
        XDSP.update({l[0]: int(t[5:]) for l in lines for t in l[1:] if t.startswith("xdsp=")})
        TEAR.update(l[0] for l in lines if "tear" in l[1:])
        CONTRACT17.update(l[0] for l in lines if "contract17" in l[1:])
        CHAINONLY.update(l[0] for l in lines if "chainonly" in l[1:])
        if R9:
            R9MODEL.update({l[0]: t[6:] for l in lines for t in l[1:] if t.startswith("model=")})
            ASYNCONLY.update(l[0] for l in lines if "asynconly" in l[1:])
        elif R10:
            PAIRSONLY.update(l[0] for l in lines if "pairsonly" in l[1:])
            OUTPAIRS.update(l[0] for l in lines if "outpairs" in l[1:])
        elif R11:
            M2ONLY.update(l[0] for l in lines if "m2only" in l[1:])
        else:
            MODEL.update({l[0]: (t[6:], next(int(u[6:]) for u in l[1:] if u.startswith("rnd32=")), "control" in l[1:])
                          for l in lines for t in l[1:] if t.startswith("model=")})
        if any("pairsonly" in l[1:] or "outpairs" in l[1:] for l in lines) and not R10:
            raise SystemExit("pairsonly / outpairs modules belong in round 10 (t3r10)")
        if any("m2only" in l[1:] for l in lines) and not R11:
            raise SystemExit("m2only modules belong in round 11 (t3r11)")
        if (MODEL or CHAINONLY) and not R8 or CONTRACT17 and not (R8 or R9 or R11) or (R9MODEL or ASYNCONLY) and not R9:
            raise SystemExit("contract17 / model / chainonly modules belong in a lab::v17 round (t3r8, t3r9 for contract17 and asynconly)")
        ASTAT.update({l[0]: [int(j) for j in t[6:].split(",")] for l in lines for t in l[1:] if t.startswith("astat=")})
        if (CONTRACT16 or XDSP) and not V16:
            raise SystemExit("contract16 / xdsp modules belong in a lab::v16 round (t3r7)")
        if T3DIR == "t3r6":  # SSFR rows: region labels and the MUS attribution order (t3r6_model.check_ssfr_rows)
            import t3r6_model
            tab = [l.split("\t") for l in T3ROWS().read_text().splitlines()
                   if l.strip() and not l.startswith("#")]
            for mod in ("t6_ssfr", "t6_ssfrv"):
                t3r6_model.check_ssfr_rows([(t, *(int(v, 16) for v in i.split(",")), lab) for m, t, i, lab in tab if m == mod])
        mr10 = ModuleRunner(str(root), str(probe), str(work / "v10"), driver=DRIVER)

        def tok(l, key, default):
            return next((t[len(key) + 1:] for t in l[1:] if t.startswith(key + "=")), default)
        # optional "trip=WORD=N" tokens: loop trip-count upper bounds for the cycle model (module/CYCLES.md, HYP-C2);
        # optional "src=PATH" / "abi=PATH" (repository paths): a module kept elsewhere, e.g. a sharc-kc --module text
        kernels = [(l[0], tok(l, "src", "integration/studio_kit/%s/%s.s" % (T3DIR, l[0])),
                    tok(l, "abi", "integration/studio_kit/%s/%s.abi" % (T3DIR, l[0])),
                    ",".join(t[5:] for t in l[1:] if t.startswith("trip=")) or "-")
                   for l in lines]
    else:
        kernels = [(k, mt[k][1], mt[k][2], mt[k][3]) for k in T2]
    for k, src, abip, trips in kernels:
        (work / f"{k}.json").write_text(sh(labasm, *(["--probe-ext"] if k in PROBE_EXT else []),
                                           *(["--contract", "16"] if k in CONTRACT16 else []),
                                           *(["--contract", "17"] if k in CONTRACT17 else []), "--format", "obj", root / src))
        targs = [] if trips == "-" else sum((["--trip", t] for t in trips.split(",")), [])
        name = f"{k}.dsp" if T3 else f"lab_{k}.dsp"
        sh(py, "-B", root / "module/writer/write_kernel_module.py", work / f"{k}.json", root / abip, KIT / "modules" / name,
           "--json", work / f"{k}.facts.json", *targs, *(["--output-pairs"] if k in OUTPAIRS else []))
        facts = json.loads((work / f"{k}.facts.json").read_text())
        obj = json.loads((work / f"{k}.json").read_text())
        slots = abi(root / abip)
        pads = sorted(facts["layout"]["inputs"].values(), key=lambda v: v["pad"])
        outs = sorted(facts["layout"]["outputs"].items(), key=lambda x: int(x[0][4:]))
        if T3 and (k in XDSP or k in TEAR or k in CHAINONLY or k in ASYNCONLY or k in PAIRSONLY or k in M2ONLY):
            rows = None
        elif R9:
            rows = r9_rows(k, KIT / "modules" / name, pads, outs, mr, obj)
        elif R8:
            rows = r8_rows(k, KIT / "modules" / name, pads, outs, mr, obj)
        elif T3 and k in STEADY:
            rows = steady_rows(k, KIT / "modules" / name, pads, outs, mr)
        elif T3 and k in STATEFUL:
            rows = seq_rows(k, KIT / "modules" / name, pads, outs, mr, mr10)
        elif T3:
            rows = t3_rows(k, KIT / "modules" / name, pads, outs, mr)
            if T3DIR == "t3r6" and k == "t6_ssfrv":  # judged SSFR words also equal DOMAIN_V2 step 4 (t3r6_model)
                for t, ins, o, _ in rows:
                    x, y = (int(ins[p["slot"]], 16) for p in pads)
                    if o is not None and int(o["r"], 16) != t3r6_model.ssfr_value(x, y):
                        raise SystemExit("t6_ssfrv %s: lab::v11 %s, DOMAIN_V2 model %08x" % (t, o["r"], t3r6_model.ssfr_value(x, y)))
        elif T2B:
            rows = t2b_rows(k, KIT / "modules" / name, slots, pads, outs, mr, used)
        else:
            rows = oracle_rows(k, slots) or predicted_rows(k, slots, pr, rng)
            rows = rows[:4] + rows[4:][:: max(1, (len(rows) - 4) // (ROWS_PER - 4))][: ROWS_PER - 4]
        if rows is not None:
            ex["t2"][name] = [{"tag": t, "in": [int(ins[p["slot"]], 16) for p in pads],
                               "out": None if o is None else [int(o[v["slot"]], 16) for _, v in outs], "source": srcn}
                              for t, ins, o, srcn in rows]
        if R9:
            ex.setdefault("value_ops", {})[name] = pin_value_ops(KIT / "modules" / name, pads, work / f"{k}.pin")
        ex["modules"][name] = {"sha256": sha(KIT / "modules" / name), "kernel": k, "numIn": len(pads), "numSyncOut": len(outs),
                               "syncCycles": facts["syncCycles"], "pm_words": len(obj["words"]),
                               "dm_words": facts["sections"]["seg_mod"]["words"],
                               "exit_sites": [r["word"] for r in obj["relocs"] if r["symbol"] == "ret_sync"],
                               "title": f"Lab {k}", "pads": [p["slot"] for p in pads], "outputs": [v["slot"] for _, v in outs]}
        if R9:
            ex["modules"][name]["pad_kinds"] = [p["kind"] for p in pads]
        if R10:
            ex["modules"][name].update(r10_module_facts(KIT / "modules" / name, len(pads), k in OUTPAIRS))
        if R11:
            ex["modules"][name]["mode1save"] = facts["layout"].get("mode1save")
        if T3 and k in ASTAT:
            ex["modules"][name]["astat_outputs"] = ASTAT[k]
        if T3 and k in XDSP:
            ex["modules"][name]["dsp"] = XDSP[k]
    if T3 and XDSP:
        ex["xdsp"] = xdsp_plan(ex, mr, work)
    if T3 and TEAR:
        ex["tear"] = tear_plan(ex, mr)
    if R8:
        ex["chain"] = chain_plan(ex, mr)
    if R9:
        ex["async"] = r9_async_plan(ex, mr, work)
        ex["m1"] = {"addr": 0xC40D, "symbol": "_tcount", "reads": 8, "spacing_s": 0.025,
                    "decision": "D-055 (record only; meaning HYP)",
                    "source": "fork f13e583 docs/dsp_boot_analysis.md:553-560 (ret_sync), :697 (_tcount), :310 (timer 0), "
                              ":120 (IRQ1 zeroes TCOUNT0), :416-417 (GetValue reads DM(a))"}
    if R10:
        ex["pairs"] = r10_pairs_plan(ex, mr, work)
    if R11:
        ex["m2"] = r11_m2_plan(ex, mr)
    if T3DIR in LATE and str(fork_tools) != "-":
        ex["driver_check"] = "running"  # studio_kit.py: the running pulsard's tools must equal the pin (D-052, B1)
    if OVERRIDE_ROWS or OVERRIDE_MODEL or OVERRIDE_MODULES or OVERRIDE_ASYNC:
        print("test override (LAB_KIT_TEST_*): rows checked, %d rows; no kit written" % sum(len(r) for r in ex["t2"].values()))
        sys.exit(3)
    (KIT / "expected.json").write_text(json.dumps(ex, indent=1, sort_keys=True) + "\n")
    shutil.copyfile(root / "integration/studio_kit/studio_kit.py", KIT / "studio_kit.py")
    shutil.copyfile(root / ("integration/studio_kit/README_T2B.md" if T2B else ("integration/studio_kit/README_%s.md" % T3DIR.upper()) if T3 else "integration/studio_kit/README.md"), KIT / "README.md")
    names = sorted(str(p.relative_to(KIT)) for p in KIT.rglob("*") if p.is_file())
    (KIT / "SHA256SUMS").write_text("".join(f"{sha(KIT / n)}  {n}\n" for n in names))
    tgz = out / (KIT.name + ".tar.gz")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as t:
        for n in sorted(names + ["SHA256SUMS"]):
            ti = t.gettarinfo(str(KIT / n), arcname=f"{KIT.name}/{n}")
            ti.mtime, ti.uid, ti.gid, ti.uname, ti.gname = 0, 0, 0, "", ""
            ti.mode = 0o755 if n.endswith(".py") else 0o644
            with open(KIT / n, "rb") as fh:
                t.addfile(ti, fh)
    import gzip
    with open(tgz, "wb") as fo, gzip.GzipFile(filename="", mode="wb", fileobj=fo, mtime=0) as g:
        g.write(buf.getvalue())
    print(f"kit: {tgz} sha256 {sha(tgz)}; {len(ex['t2'])} T2 modules, "
          f"{sum(len(r) for r in ex['t2'].values())} rows")


if __name__ == "__main__":
    main()
