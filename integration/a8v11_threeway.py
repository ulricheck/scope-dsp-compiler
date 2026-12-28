"""integration.a8v11.threeway (coordinator; contract v0.11, D-033).

Every lab.a8v11.v1 row (oracle/a8v11/rows.json, pinned; independent of the machine lane) runs on
lab::v11::run through integration/v11probe with the row's MODE1:
- the image is lab-asm's assembly of experimental/llvm-sharc/expected/<k>.s, and must equal the asm21k
  words of the expected/asm21k_words*.tsv tables;
- entry state: R0-R15 with seeded junk and seeded junk extension bytes X0-X15. The kernels load every
  input from DM, so the junk must not matter. DAG registers other than I7/L7 also get junk, as in
  integration.a8v9.threeway, and the status is 000000;
- ok rows: PC = ret_sync, empty stacks, every sync_out at addr + I7 and every state word; no DM word
  outside the declared slots; I7/L7 unchanged and each L0-L6 ending at 0 or its entry value;
- rejected rows: the error class, and the PC when reject_pc is not "any";
- ok_or_rejected rows: either that rejection or the ok outcome.
Negative controls: one corrupted RND32 = 0 output, and one row run with the other RND32 value, must both
be detected.
Usage: a8v11_threeway.py ROOT LAB_ASM V11PROBE
"""
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

root, labasm, probe = map(Path, sys.argv[1:4])
sys.path.insert(0, str(root / "integration"))
from g3v10 import Probe  # noqa: E402

ROWS_SHA256 = "7139cf80bdb9f20b74e9744bb28c29f345f3f83fd9cec31aa2e795d434a20a30"
llvm = root / "experimental/llvm-sharc"
ABI = {f[0]: f[2] for f in (l.split("\t") for l in (root / "module/kernels/modules.tsv").read_text().splitlines())
       if f and not f[0].startswith("#") and len(f) > 2}


def abi(k):
    slots = []
    for line in (root / ABI.get(k, f"experimental/llvm-sharc/abi/{k}.abi")).read_text().splitlines():
        f = line.split()
        if f and f[0] == "slot":
            kind = f[3]
            n = int(f[6]) if kind in ("param_array", "state_array", "circ") else 1
            slots.append((f[2], kind, int(f[5], 16), n, int(f[7], 16) if kind == "circ" else None))
    return slots


def asm21k_words():
    w = {}
    for t in sorted((llvm / "expected").glob("asm21k_words*.tsv")):
        for l in t.read_text().splitlines()[1:]:
            f = l.split("\t")
            w.setdefault(t.name, {}).setdefault(f[0], []).append(f[2])
    return w


def run_row(pr, k, words, row, rng, mode1=None):
    slots, i7 = abi(k), row["i7"]
    junk = {f"{c}{n}": rng.getrandbits(32) for c in "IMLB" for n in range(8) if not (n == 7 and c in "IL")}
    for n in range(7):
        junk[f"L{n}"] = rng.choice([0, rng.randrange(1, 1 << 20)])
    t = ["pc=9000 stop=8192 max=200000 MODE1=%s I7=%x L7=0 pm:8192=000000000000 region:c000:c3ff:rw st=000000"
         % (mode1 or row["mode1"], i7)]
    t += [f"{r}={v:x}" for r, v in junk.items()]
    t += [f"R{n}={rng.getrandbits(32):x} X{n}={rng.getrandbits(8):02x}" for n in range(16)]
    t += [f"pm:{0x9000 + a:x}={w}" for a, w in enumerate(words)]
    dm_in = {}
    for name, kind, addr, n, ptr in slots:
        if kind == "sync_out":
            continue
        v = row["inputs"][name]
        if kind == "sync_in":
            dm_in[addr + i7] = int(v, 16)
        elif kind in ("param", "state"):
            dm_in[addr] = int(v, 16)
        elif kind in ("param_array", "state_array"):
            for j, x in enumerate(v):
                dm_in[addr + j] = int(x, 16)
        else:
            dm_in[ptr] = int(v["ptr"], 16)
            for j, x in enumerate(v["buf"]):
                dm_in[addr + j] = int(x, 16)
    t += [f"dm:{a:x}={v:x}" for a, v in dm_in.items()]
    head, kv = pr.state("run " + " ".join(t))
    rej = row["outcome"] in ("rejected", "ok_or_rejected")
    if rej and head["S"] == row["error"]:
        if row["reject_pc"] not in (None, "any") and int(head["P"], 16) != int(row["reject_pc"], 16):
            return f"rejected at {head['P']}, want {row['reject_pc']}"
        return None
    if row["outcome"] == "rejected":
        return f"got {head['S']} at {head['P']}, want {row['error']}"
    if head["S"] != "ok" or head["P"] != "8192" or head["PS"] != "0" or head["LS"] != "0":
        return f"run {head}"
    want = dict(dm_in)
    for name, kind, addr, n, ptr in slots:
        if kind == "sync_out":
            want[addr + i7] = int(row["out"][name], 16)
        elif kind == "state":
            want[addr] = int(row["state"][name], 16)
        elif kind == "state_array":
            for j, x in enumerate(row["state"][name]):
                want[addr + j] = int(x, 16)
        elif kind == "circ":
            s = row["state"][name]
            want[ptr] = int(s["ptr"], 16)
            for j, x in enumerate(s["buf"]):
                want[addr + j] = int(x, 16)
    got = {int(key[3:], 16): v for key, v in kv.items() if key.startswith("dm:")}
    if got != want:
        diff = {f"{a:x}": (f"{got[a]:08x}" if a in got else None, f"{want[a]:08x}" if a in want else None)
                for a in sorted(set(got) | set(want)) if got.get(a) != want.get(a)}
        return f"DM differs (got, want) {diff}"
    if kv["I7"] != i7 or kv["L7"] != 0:
        return "I7/L7 changed"
    for n in range(7):
        if kv[f"L{n}"] not in (0, junk[f"L{n}"]):
            return f"L{n} = {kv[f'L{n}']:x} at exit"
    return None


def main():
    raw = (root / "oracle/a8v11/rows.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != ROWS_SHA256:
        print("FAIL oracle rows hash differs from the pin")
        return 1
    rows = json.loads(raw)["rows"]
    tables = asm21k_words()
    pr = Probe(str(probe))
    rng = random.Random(21065)
    bad, img, stats = 0, {}, {}
    for k in sorted({r["kernel"] for r in rows}):
        p = subprocess.run([str(labasm), "--extern", "ret_sync=0x8192", "--format", "words", str(llvm / "expected" / f"{k}.s")],
                           capture_output=True, text=True)
        words = p.stdout.split()
        ref = [t for t in tables.values() if k in t]
        if p.returncode or not words or not ref or any(t[k] != words for t in ref):
            print(f"FAIL {k}: lab-asm words differ from asm21k ({p.returncode}) {p.stderr[:200]}")
            bad += 1
            continue
        img[k] = words
    for r in rows:
        if r["kernel"] not in img:
            continue
        e = run_row(pr, r["kernel"], img[r["kernel"]], r, rng)
        key = (r["mode1"], r["error"] if r["outcome"] == "rejected" else r["outcome"])
        stats[key] = stats.get(key, 0) + 1
        if e:
            bad += 1
            if bad < 25:
                print(f"FAIL {r['kernel']} {r['chain']}#{r['seq']} {r['tag']} MODE1={r['mode1']}: {e}")
    # negative controls
    diff = next(r for r in rows if r["mode1"] == "00000000" and r["outcome"] == "ok" and r["kernel"] == "q31_pan"
                and any(x["chain"] == r["chain"] and x["seq"] == r["seq"] and x["mode1"] == "00010000" and x["out"] != r["out"]
                        for x in rows))
    corrupt = json.loads(json.dumps(diff))
    o = next(iter(corrupt["out"]))
    corrupt["out"][o] = f"{int(corrupt['out'][o], 16) ^ 1:08x}"
    if run_row(pr, "q31_pan", img["q31_pan"], corrupt, rng) is None:
        print("FAIL negative control: corrupted output not detected")
        bad += 1
    if run_row(pr, "q31_pan", img["q31_pan"], diff, rng, mode1="00010000") is None:
        print("FAIL negative control: RND32 = 1 run matched an RND32 = 0 row that differs between modes")
        bad += 1
    print("rows %d, kernels %d; %s" % (len(rows), len(img), json.dumps({"%s %s" % k: v for k, v in sorted(stats.items())})))
    print("PASS" if not bad else f"FAIL ({bad})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
