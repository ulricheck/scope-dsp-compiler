"""integration.a8v10.threeway (coordinator).

For each of the four A8 contract v0.10 shifter kernels (xorshift, bitcrush,
field12, flagrot):
(1) lab-asm assembles experimental/llvm-sharc/expected/<k>.s to exactly the
    asm21k words in expected/asm21k_words_v10.tsv;
(2) those words, run on lab::v10::run (through integration/v10probe), reproduce
    every oracle/a8v10/rows.json row (lab.a8v10.v1, independent of the lane):
    - ok rows: PC = ret_sync, empty stacks, every sync_out at addr + I7 and
      every state word; no DM word outside the declared slots exists or
      changes; I0-I7, M0-M7, L0-L7 and B0-B7 are unchanged.
    - rejected rows: the error class.
    Every row runs from three entry states: R0-R15 and the DAG registers as
    seeded junk, and the status (DOMAIN_V10 s.5) 000000, 3fffff and seeded
    junk. The outputs must not depend on the entry status (no SV/SZ reader).
A negative control corrupts one expected output and must be detected.
Usage: a8v10_threeway.py ROOT LAB_ASM V10PROBE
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

ROWS_SHA256 = "5589cdfcfb2e9d77ad4a4af560d04889ef64fd979f2b30b6ea2aaefcbe1c7fef"
K = ("xorshift", "bitcrush", "field12", "flagrot")
llvm = root / "experimental/llvm-sharc"
DAG = [f"{c}{n}" for c in "IMLB" for n in range(8)]


def abi(k: str) -> list:
    slots = []
    for line in (llvm / "abi" / f"{k}.abi").read_text().splitlines():
        f = line.split()
        if f and f[0] == "slot":
            if f[3] not in ("sync_in", "sync_out", "param", "state"):
                raise SystemExit(f"FAIL {k}: unexpected slot kind {f[3]}")
            slots.append((f[2], f[3], int(f[5], 16)))
    return slots


def words_of(k: str) -> list:
    g = [l.split("\t") for l in (llvm / "expected/asm21k_words_v10.tsv").read_text().splitlines()[1:]]
    return [f[2] for f in g if f[0] == k]


def run_row(pr: Probe, k: str, words: list, row: dict, rng: random.Random, st: int) -> str | None:
    slots = abi(k)
    i7 = row["i7"]
    regs = {f"R{n}": rng.getrandbits(32) for n in range(16)}
    for r in DAG:
        regs[r] = rng.getrandbits(32)
    regs["I7"], regs["L7"] = i7, 0
    for n in range(7):  # no kernel uses I0-I6; keep the junk L small anyway
        regs[f"L{n}"] = rng.choice([0, rng.randrange(1, 1 << 20)])
    t = [f"pc=9000 stop=8192 max=10000 st={st:06x} pm:8192=000000000000 region:c000:c3ff:rw"]
    t += [f"{r}={v:x}" for r, v in regs.items()]
    t += [f"pm:{0x9000 + a:x}={w}" for a, w in enumerate(words)]
    dm_in: dict = {}
    for name, kind, addr in slots:
        if kind == "sync_out":
            continue
        dm_in[addr + i7 if kind == "sync_in" else addr] = int(row["inputs"][name], 16)
    t += [f"dm:{a:x}={v:x}" for a, v in dm_in.items()]
    head, kv = pr.state("run " + " ".join(t))
    if row["outcome"] == "rejected":
        if head["S"] != row["error"]:
            return f"got {head['S']} at {head['P']}, want {row['error']}"
        return None
    if head["S"] != "ok" or head["P"] != "8192" or head["PS"] != "0" or head["LS"] != "0":
        return f"run {head}"
    want = dict(dm_in)
    for name, kind, addr in slots:
        if kind == "sync_out":
            want[addr + i7] = int(row["out"][name], 16)
        elif kind == "state":
            want[addr] = int(row["state"][name], 16)
    got = {int(key[3:], 16): v for key, v in kv.items() if key.startswith("dm:")}
    if got != want:
        diff = {f"{a:x}": (f"{got[a]:08x}" if a in got else None, f"{want[a]:08x}" if a in want else None)
                for a in sorted(set(got) | set(want)) if got.get(a) != want.get(a)}
        return f"DM differs (got, want) {diff}"
    for r in DAG:
        if kv[r] != regs[r]:
            return f"{r} changed: {kv[r]:x} != {regs[r]:x}"
    return None


def main() -> int:
    raw = (root / "oracle/a8v10/rows.json").read_bytes()
    h = hashlib.sha256(raw).hexdigest()
    if h != ROWS_SHA256:
        print(f"FAIL oracle rows hash {h} != pinned {ROWS_SHA256}")
        return 1
    rows = json.loads(raw)["rows"]
    pr = Probe(str(probe))
    rng = random.Random(21065)
    bad = 0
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
            for st in (0x000000, 0x3FFFFF, rng.getrandbits(22)):
                e = run_row(pr, k, words, row, rng, st)
                if e:
                    print(f"FAIL {k} {row['chain']}#{row['seq']} ({row['tag']}) st={st:06x}: {e}")
                    bad += 1
            key = row["error"] or "ok"
            stats[key] = stats.get(key, 0) + 1
        if not stats:
            print(f"FAIL {k}: no oracle rows")
            bad += 1
        print(f"{k}: {len(words)} words = asm21k; rows {json.dumps(stats)} x 3 entry states")
    if not any(r["kernel"] == "bitcrush" and r["outcome"] == "rejected" for r in rows):
        print("FAIL no rejected bitcrush rows")
        bad += 1
    ok_row = next(r for r in rows if r["kernel"] == "field12" and r["outcome"] == "ok")
    badrow = json.loads(json.dumps(ok_row))
    badrow["out"]["packed"] = f"{int(badrow['out']['packed'], 16) ^ 1:08x}"
    if run_row(pr, "field12", words_of("field12"), badrow, rng, 0) is None:
        print("FAIL negative control: corrupted expectation not detected")
        bad += 1
    print("PASS" if not bad else f"FAIL ({bad})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
