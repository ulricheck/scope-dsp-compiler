"""integration.a8v9.threeway (coordinator).

For each of the four A8 contract v0.9 kernels (delayv, fir8, comb, blockgain):
(1) lab-asm assembles experimental/llvm-sharc/expected/<k>.s to exactly the
    asm21k words in expected/asm21k_words_v9.tsv;
(2) those words, run on lab::v9::run (through integration/v9probe), reproduce
    every oracle/a8v9/rows.json row (lab.a8v9.v1, independent of the lane):
    - ok rows: PC = ret_sync, empty stacks, every sync_out at addr + I7,
      every state_array word and circ buffer word, and the circ pointer word;
      no DM word outside the declared slots exists or changes; every L register
      is 0 or unchanged at exit; I7 is unchanged.
    - rejected rows: the error class (the oracle gives reject_pc = any).
    The DAG1 registers other than I7/L7 start as seeded junk (IR-SUBSET-V9 s.4).
A negative control corrupts one expected output and must be detected.
Usage: a8v9_threeway.py ROOT LAB_ASM V9PROBE
"""
import hashlib
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

root, labasm, probe = map(Path, sys.argv[1:4])
sys.path.insert(0, str(root / "integration"))
from g3v9 import Probe  # noqa: E402

ROWS_SHA256 = "e7b77a8a9244785ba0b3bed41d95bc9c813b163acf7aaef64e268128791b50b9"
K = ("delayv", "fir8", "comb", "blockgain")
llvm = root / "experimental/llvm-sharc"


def abi(k: str) -> list:
    slots = []
    for line in (llvm / "abi" / f"{k}.abi").read_text().splitlines():
        f = line.split()
        if f and f[0] == "slot":
            name, kind = f[2], f[3]
            addr = int(f[5], 16)
            n = int(f[6]) if kind in ("param_array", "state_array", "circ") else 1
            ptr = int(f[7], 16) if kind == "circ" else None
            slots.append((name, kind, addr, n, ptr))
    return slots


def words_of(k: str) -> list:
    g = [l.split("\t") for l in (llvm / "expected/asm21k_words_v9.tsv").read_text().splitlines()[1:]]
    return [f[2] for f in g if f[0] == k]


def run_row(pr: Probe, k: str, words: list, row: dict, rng: random.Random) -> str | None:
    slots = abi(k)
    i7 = row["i7"]
    junk = {f"{c}{n}": rng.getrandbits(32) for c in "IMLB" for n in range(8) if not (n == 7 and c in "IL")}
    for n in range(7):  # keep the junk L small enough that no junk I/L/B combination matters
        junk[f"L{n}"] = rng.choice([0, rng.randrange(1, 1 << 20)])
    t = [f"pc=9000 stop=8192 max=100000 I7={i7:x} L7=0 pm:8192=000000000000 region:c000:c3ff:rw"]
    t += [f"{r}={v:x}" for r, v in junk.items()]
    t += [f"pm:{0x9000 + a:x}={w}" for a, w in enumerate(words)]
    dm_in: dict = {}
    for name, kind, addr, n, ptr in slots:
        if kind == "sync_out":
            continue
        v = row["inputs"][name]
        if kind == "sync_in":
            dm_in[addr + i7] = int(v, 16)
        elif kind == "param":
            dm_in[addr] = int(v, 16)
        elif kind in ("param_array", "state_array"):
            for j, x in enumerate(v):
                dm_in[addr + j] = int(x, 16)
        else:  # circ
            dm_in[ptr] = int(v["ptr"], 16)
            for j, x in enumerate(v["buf"]):
                dm_in[addr + j] = int(x, 16)
    t += [f"dm:{a:x}={v:x}" for a, v in dm_in.items()]
    head, kv = pr.state("run " + " ".join(t))
    if row["outcome"] == "rejected":
        if head["S"] != row["error"]:
            return f"got {head['S']} at {head['P']}, want {row['error']}"
        return None
    if head["S"] != "ok" or head["P"] != "8192" or head["PS"] != "0" or head["LS"] != "0":
        return f"run {head}"
    want = dict(dm_in)
    for name, kind, addr, n, ptr in slots:
        if kind == "sync_out":
            want[addr + i7] = int(row["out"][name], 16)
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
            return f"L{n} = {kv[f'L{n}']:x} at exit (neither 0 nor its entry value)"
    return None


def main() -> int:
    raw = (root / "oracle/a8v9/rows.json").read_bytes()
    h = hashlib.sha256(raw).hexdigest()
    if h != ROWS_SHA256:
        print(f"FAIL oracle rows hash {h} != pinned {ROWS_SHA256}")
        return 1
    rows = json.loads(raw)["rows"]
    pr = Probe(str(probe))
    rng = random.Random(21065)
    bad = 0
    with tempfile.TemporaryDirectory():
        for k in K:
            p = subprocess.run([str(labasm), "--extern", "ret_sync=0x8192", "--format", "words",
                                str(llvm / "expected" / f"{k}.s")], capture_output=True, text=True)
            words = p.stdout.split()
            if p.returncode or words != words_of(k) or not words:
                print(f"FAIL {k}: lab-asm words differ from asm21k ({p.returncode}) {p.stderr[:200]}")
                bad += 1
                continue
            stats: dict = {}
            for row in (r for r in rows if r["kernel"] == k):
                e = run_row(pr, k, words, row, rng)
                if e:
                    print(f"FAIL {k} {row['chain']}#{row['seq']} ({row['tag']}): {e}")
                    bad += 1
                key = row["error"] or "ok"
                stats[key] = stats.get(key, 0) + 1
            print(f"{k}: {len(words)} words = asm21k; rows {json.dumps(stats)}")
        ok_row = next(r for r in rows if r["kernel"] == "comb" and r["outcome"] == "ok")
        badrow = json.loads(json.dumps(ok_row))
        badrow["out"]["out"] = f"{int(badrow['out']['out'], 16) ^ 1:08x}"
        if run_row(pr, "comb", words_of("comb"), badrow, rng) is None:
            print("FAIL negative control: corrupted expectation not detected")
            bad += 1
    if len(rows) < 700:
        print(f"FAIL only {len(rows)} rows")
        bad += 1
    print("PASS" if not bad else f"FAIL ({bad})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
