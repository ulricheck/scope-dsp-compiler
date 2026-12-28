"""integration.g4.exec (coordinator): relocated kernel modules run on lab::v10 (MODULE-PACKAGING §5).

For every sharc-kc kernel in module/kernels/modules.tsv:
  lab-asm --format obj -> module/writer/write_kernel_module.py -> module/loader/link_image.py
  (re-implemented loader, and the upstream host-only loader too when --sndpulsar is given;
  `both` fails unless they agree), at two placements, with the input pads linked to
  coordinator-chosen source slots.
The linked image (PM words at the placed base, the initial seg_mod words) runs on
integration/v10probe. Sync-in and param pads are written at source slot + I7, private words
(state, arrays, circ buffers and pointer, translated to the module frame) into the private
region, outputs are read at the allocated sync slot + I7. Expected values:
- the independent oracle rows: oracle/a8/<k>.tsv (lab.a8kernels.v1), oracle/a8v9/rows.json
  (lab.a8v9.v1) and oracle/a8v10/rows.json (lab.a8v10.v1), each pinned by sha256;
- for the 8 oldest kernels (no oracle rows): DIFFERENTIAL only, the absolute image
  (expected/<k>.s, lab-asm words) run on the same inputs (weaker; labelled).
Every ok run must stop at ret_sync with empty stacks, change no DM word except outputs,
private state and G4-A4 scratch words, leave I7/M7/B7 unchanged and L7 = 0, and end every L0-L6 at 0 or its entry value; steps <= syncCycles (the module's descriptor).
Rejected rows must give the oracle's error class. Entry registers R0-R15/DAG are seeded junk and
the entry status is 000000, 3fffff or junk. A negative control corrupts one expected output.
Usage: g4_exec.py ROOT LAB_ASM V10PROBE WORKDIR [SNDPULSAR_DIR]
"""
import hashlib
import json
import random
import struct
import subprocess
import sys
from pathlib import Path

root, labasm, probe, work = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4])
snd = sys.argv[5] if len(sys.argv) > 5 and sys.argv[5] else ""
sys.path.insert(0, str(root / "integration"))
from g3v10 import Probe  # noqa: E402

PINS = {
    "oracle/a8v9/rows.json": "e7b77a8a9244785ba0b3bed41d95bc9c813b163acf7aaef64e268128791b50b9",
    "oracle/a8v10/rows.json": "5589cdfcfb2e9d77ad4a4af560d04889ef64fd979f2b30b6ea2aaefcbe1c7fef",
}
OLD8 = ("gain_f32", "attenuverter", "mixer2", "muladd", "onepole", "phase_acc", "phase_u32", "gain_q31")
PLACEMENTS = (("0", None, None), ("5", "0x9000", "0xd000"))
SRC = 0xC700  # source slots for input pads: SRC + 2i (pairs), below 0x10000
DAG = [f"{c}{n}" for c in "IMLB" for n in range(8)]
py = sys.executable
llvm = root / "experimental/llvm-sharc"


def sh(*a: str) -> str:
    p = subprocess.run(list(a), capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"{' '.join(a[:3])}…: rc {p.returncode}: {p.stderr[:300]}")
    return p.stdout


def abi(path: Path) -> list:
    out = []
    for line in path.read_text().splitlines():
        f = line.split()
        if f and f[0] == "slot":
            kind = f[3]
            n = int(f[6]) if kind in ("param_array", "state_array", "circ") else 1
            out.append({"name": f[2], "kind": kind, "addr": int(f[5], 16), "n": n,
                        "ptr": int(f[7], 16) if kind == "circ" else None})
    return out


def build(k: str, src: str, abip: str, trips: str) -> tuple:
    d = work / k
    d.mkdir(parents=True, exist_ok=True)
    (d / "obj.json").write_text(sh(labasm, "--format", "obj", str(root / src)))
    targs = [] if trips == "-" else sum((["--trip", t] for t in trips.split(",")), [])
    sh(py, "-B", str(root / "module/writer/write_kernel_module.py"), str(d / "obj.json"), str(root / abip),
       str(d / "m.dsp"), "--json", str(d / "facts.json"), *targs)
    facts = json.loads((d / "facts.json").read_text())
    images = []
    for dsp, pm, dm in PLACEMENTS:
        (d / f"w{dsp}").mkdir(exist_ok=True)
        a = [py, "-B", str(root / "module/loader/link_image.py"), str(d / "m.dsp"), "--dsp", dsp,
             "--loader", "both" if snd else "reimpl", "--work", str(d / f"w{dsp}")]
        if snd:
            a += ["--sndpulsar", snd]
        if pm:
            a += ["--pm-base", pm, "--dm-base", dm]
        for name, info in facts["layout"]["inputs"].items():
            a += ["--input", f"{name}={SRC + 2 * info['pad']:#x}"]
        images.append(json.loads(sh(*a)))
    return facts, images


def priv_offsets(slots: list) -> dict:
    off, out = 0, {}
    for s in slots:
        if s["kind"] in ("state", "state_array", "param_array"):
            out[s["name"]] = off
            off += s["n"]
        elif s["kind"] == "circ":
            out[s["name"]] = off
            off += s["n"] + 1
    return out


def run(pr: Probe, k: str, slots: list, facts: dict, img: dict, case: dict, i7: int, rng: random.Random,
        st: int) -> tuple:
    """case: inputs {name: word | [words] | {"ptr","buf"}}; returns (error, outputs, state, steps, msg)."""
    pm = int(img["seg_sync"]["base"], 16)
    modb = int(img["seg_mod"]["base"], 16)
    pb = int(img["private"]["base"], 16) if img["private"]["base"] else 0
    po = priv_offsets(slots)
    regs = {f"R{n}": rng.getrandbits(32) for n in range(16)}
    for r in DAG:
        regs[r] = rng.getrandbits(32)
    regs["I7"], regs["L7"] = i7, 0
    for n in range(7):
        regs[f"L{n}"] = rng.choice([0, rng.randrange(1, 1 << 20)])
    ret = int(img["ret_sync"], 16)
    t = [f"pc={pm:x} stop={ret:x} max=200000 st={st:06x} pm:{ret:x}=000000000000 region:c000:dfff:rw"]
    t += [f"{r}={v:x}" for r, v in regs.items()]
    t += [f"pm:{pm + a:x}={w}" for a, w in enumerate(img["seg_sync"]["words"])]
    dm = {modb + j: int(w, 16) for j, w in enumerate(img["seg_mod"]["words"])}
    pads = {v["slot"]: v["pad"] for v in facts["layout"]["inputs"].values()}
    for s in slots:
        v = case.get(s["name"])
        if s["kind"] in ("sync_in", "param"):
            a = SRC + 2 * pads[s["name"]]
            dm[a + i7] = int(v, 16)
            dm[a + 1 - i7] = rng.getrandbits(32)
        elif s["kind"] == "state":
            dm[pb + po[s["name"]]] = int(v, 16)
        elif s["kind"] in ("state_array", "param_array"):
            for j, x in enumerate(v):
                dm[pb + po[s["name"]] + j] = int(x, 16)
        elif s["kind"] == "circ":
            b = pb + po[s["name"]]
            for j, x in enumerate(v["buf"]):
                dm[b + j] = int(x, 16)
            dm[b + s["n"]] = b + (int(v["ptr"], 16) - s["addr"])
    t += [f"dm:{a:x}={v:x}" for a, v in dm.items()]
    head, kv = pr.state("run " + " ".join(t))
    if head["S"] != "ok":
        return head["S"], None, None, int(head["N"]), ""
    if head["P"] != f"{ret:x}" or head["PS"] != "0" or head["LS"] != "0":
        return "bad_stop", None, None, int(head["N"]), f"{head}"
    got = {int(key[3:], 16): v for key, v in kv.items() if key.startswith("dm:")}
    outs, state, allowed = {}, {}, set()
    for j, (name, a) in enumerate(sorted(img["outputs"].items(), key=lambda x: int(x[0][4:]))):
        slot = facts["layout"]["outputs"][name]["slot"]
        allowed.add(int(a, 16) + i7)
        outs[slot] = f"{got.get(int(a, 16) + i7, 0):08x}"
    for s in slots:
        if s["name"] in po:
            b = pb + po[s["name"]]
            n = s["n"] + (1 if s["kind"] == "circ" else 0)
            if s["kind"] != "param_array":  # read-only: any change is a stray write
                allowed.update(range(b, b + n))
            w = [f"{got.get(b + j, 0):08x}" for j in range(n)]
            if s["kind"] == "state":
                state[s["name"]] = w[0]
            elif s["kind"] == "circ":
                state[s["name"]] = {"ptr": f"{s['addr'] + int(w[-1], 16) - b:08x}", "buf": w[:-1]}
            else:
                state[s["name"]] = w
    if pb:  # G4-A4 scratch words (after the slot layout) may change; they are not compared
        lay = sum(s["n"] + (1 if s["kind"] == "circ" else 0) for s in slots if s["name"] in po)
        allowed.update(range(pb + lay, pb + int(img["private"]["words"])))
    msg = ""
    for a in sorted(set(got) | set(dm)):
        if a not in allowed and got.get(a) != dm.get(a):
            msg += f" stray DM {a:x}"
    for r in ("I7", "M7", "B7", "L7"):  # IR-SUBSET-V9 s.4: I0-I6/M0-M6/B0-B6 are scratch
        if kv[r] != regs[r]:
            msg += f" {r} changed"
    for n in range(7):
        if kv[f"L{n}"] not in (0, regs[f"L{n}"]):
            msg += f" L{n} neither 0 nor its entry value"
    return "ok", outs, state, int(head["N"]), msg


def rows_for(k: str, slots: list, rng: random.Random) -> list:
    """(tag, inputs, outcome, error, outputs or None, state or None, i7s, mode)."""
    out = []
    a8 = root / "oracle/a8" / f"{k}.tsv"
    if a8.exists():
        lines = [l for l in a8.read_text().splitlines() if not l.startswith("#")]
        hdr = lines[0].split("\t")
        for l in lines[1:]:
            r = dict(zip(hdr, l.split("\t")))
            ins = {s["name"]: r[s["name"]] for s in slots if s["kind"] in ("sync_in", "param", "state")}
            o = {s["name"]: r[s["name"]] for s in slots if s["kind"] == "sync_out"}
            stt = {s["name"]: r[s["name"] + "'"] for s in slots if s["kind"] == "state"}
            out.append((r["tag"], ins, r["outcome"], r["error"], o, stt, (0, 1), "oracle"))
        return out
    for f in ("oracle/a8v9/rows.json", "oracle/a8v10/rows.json"):
        for r in ROWS[f]:
            if r["kernel"] == k:
                out.append((r["tag"], r["inputs"], r["outcome"], r["error"] or "-", r.get("out"), r.get("state"),
                            (r["i7"],), "oracle"))
    if out or k not in OLD8:
        return out
    for n in range(200):  # differential inputs: small floats or random words
        ins = {}
        for s in slots:
            if s["kind"] in ("sync_in", "param", "state"):
                if s.get("type", "f32") == "f32" and rng.random() < 0.8:
                    ins[s["name"]] = f"{struct.unpack('<I', struct.pack('<f', rng.uniform(-1, 1)))[0]:08x}"
                else:
                    ins[s["name"]] = f"{rng.getrandbits(32):08x}"
        out.append((f"diff{n}", ins, "diff", "-", None, None, (0, 1), "differential"))
    return out


def absolute(pr: Probe, k: str, slots: list, words: list, ins: dict, i7: int, rng: random.Random) -> tuple:
    t = [f"pc=9000 stop=8192 max=200000 I7={i7:x} L7=0 pm:8192=000000000000 region:c000:c3ff:rw"]
    t += [f"R{n}={rng.getrandbits(32):x}" for n in range(16)]
    t += [f"pm:{0x9000 + a:x}={w}" for a, w in enumerate(words)]
    for s in slots:
        if s["kind"] in ("sync_in", "param", "state"):
            t.append(f"dm:{s['addr'] + (i7 if s['kind'] == 'sync_in' else 0):x}={int(ins[s['name']], 16):x}")
    head, kv = pr.state("run " + " ".join(t))
    if head["S"] != "ok":
        return head["S"], None, None
    o = {s["name"]: "%08x" % kv.get("dm:%x" % (s["addr"] + i7), 0) for s in slots if s["kind"] == "sync_out"}
    stt = {s["name"]: "%08x" % kv.get("dm:%x" % s["addr"], 0) for s in slots if s["kind"] == "state"}
    return "ok", o, stt


ROWS: dict = {}


def main(corrupt: bool = False) -> int:
    for f, h in PINS.items():
        raw = (root / f).read_bytes()
        if hashlib.sha256(raw).hexdigest() != h:
            print(f"FAIL {f} hash")
            return 1
        ROWS[f] = json.loads(raw)["rows"]
    man = {l.split()[1]: l.split()[0] for l in (root / "oracle/a8/MANIFEST.sha256").read_text().splitlines()}
    pr = Probe(probe)
    rng = random.Random(21065)
    bad = 0
    total = 0
    uncaught = 0
    for line in (root / "module/kernels/modules.tsv").read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        k, src, abip, trips = line.split("\t")[:4]
        if not src.startswith("experimental/"):
            continue  # the module lane's own test sources have no oracle
        a8 = root / "oracle/a8" / f"{k}.tsv"
        if a8.exists() and hashlib.sha256(a8.read_bytes()).hexdigest() != man.get(f"{k}.tsv"):
            print(f"FAIL {k}: oracle/a8 hash differs from MANIFEST")
            bad += 1
            continue
        slots = abi(root / abip)
        types = {}
        for l2 in (root / abip).read_text().splitlines():
            f2 = l2.split()
            if f2 and f2[0] == "slot":
                types[f2[2]] = f2[4]
        for s in slots:
            s["type"] = types[s["name"]]
        facts, images = build(k, src, abip, trips)
        cyc = facts["syncCycles"]
        rows = rows_for(k, slots, rng)
        if not rows:
            print(f"FAIL {k}: no rows")
            bad += 1
            continue
        words_abs = None
        if rows[0][7] == "differential":
            words_abs = sh(labasm, "--extern", "ret_sync=0x8192", "--format", "words", str(llvm / "expected" / f"{k}.s")).split()
        stats: dict = {}
        maxn = 0
        kfail = 0
        corrupted = False
        ci = -1
        ins_abs = None
        for ri, (tag, ins, outcome, err, o, stt, i7s, mode) in enumerate(rows):
            if corrupt and not corrupted and outcome == "ok" and o:
                corrupted = True
                o = dict(o)
                key = next(iter(o))
                o[key] = f"{int(o[key], 16) ^ 1:08x}"
            if corrupt and mode == "differential" and not corrupted:
                corrupted = True
                ci = ri
                ins = dict(ins)
                key = next(iter(ins))
                words_abs_save, ins_abs = ins, dict(ins)
                ins_abs[key] = f"{int(ins[key], 16) ^ 0x00400000:08x}"
            for img in images:
                for i7 in i7s:
                    st = rng.choice([0, 0x3FFFFF, rng.getrandbits(22)])
                    e, go, gs, n, msg = run(pr, k, slots, facts, img, ins, i7, rng, st)
                    total += 1
                    if mode == "differential":
                        ea, ao, ast = absolute(pr, k, slots, words_abs, ins_abs if corrupt and ri == ci else ins, i7, rng)
                        ok = e == ea and go == ao and (gs or {}) == (ast or {}) and not msg
                    elif outcome == "rejected":
                        ok = e == err
                    elif outcome == "ok_or_rejected" and e != "ok":
                        ok = e == err
                    else:
                        ok = e == "ok" and not msg and go == o and all(gs.get(x) == y for x, y in (stt or {}).items())
                    if e == "ok":
                        maxn = max(maxn, n)
                    if not ok:
                        bad += 1
                        kfail += 1
                        if kfail <= 2:
                            print(f"FAIL {k} {tag} base {img['seg_sync']['base']} i7={i7}: got {e} msg[{msg[:200]}] out {go}; want {outcome} {err} {o}")
                    stats[e] = stats.get(e, 0) + 1
        if corrupt:
            uncaught += 0 if kfail else 1
            if not kfail:
                print(f"FAIL negative control not detected for {k}")
        if maxn > cyc:
            print(f"FAIL {k}: {maxn} steps > syncCycles {cyc}")
            bad += 1
        label = "DIFFERENTIAL vs absolute" if rows[0][7] == "differential" else "oracle"
        print(f"{'FAIL ' if kfail else ''}{k}: {kfail} failing runs; {len(rows)} rows ({label}) x {len(images)} placements; runs {json.dumps(stats)}; max steps {maxn} <= syncCycles {cyc}")
    print(f"{total} runs")
    if corrupt:
        print("negative control: every kernel detected" if not uncaught else f"negative control: {uncaught} kernels missed")
        return 0 if not uncaught else 1
    print("PASS" if not bad else f"FAIL ({bad})")
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) > 6 and sys.argv[6] == "--corrupt":
        sys.exit(main(corrupt=True))
    sys.exit(main())
