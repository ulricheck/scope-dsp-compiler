# SPDX-License-Identifier: GPL-2.0-or-later
"""Contract v0.12 integration (D-039): every lab.v12ops.v1 oracle row through lab::v12::execute (integration/v12probe).

  ops   The oracle rows (pinned hash) go through the probe. As in g3v11 ops:
        - the status must match;
        - computed ok rows must match the written registers, DAG registers, DM words and the final status, and
          the final unknown-flag set (UNK);
        - rejected and not-computed rows must leave the whole state unchanged, the unknown set included.
        Negative controls (each must be detected):
        - a row whose result marks one more flag unknown;
        - a row whose result clears one of its unknown flags;
        - a lifted row checked under v0.11 semantics (integration_v11probe must reject it).
Usage: g3v12.py ops --root ROOT --probe V12PROBE --probe11 V11PROBE
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from g3v10 import Probe  # noqa: E402
from g3v11 import ins_tokens  # noqa: E402

OPS_SHA256 = "59942e27738edc6dfeea91e0e8d7f21e98aad53a812cc5262c53b50ddb46aa17"
SEED, COUNT = 21065, 1024
NAMES = "az av an ac as ai af mn mv mu mi aus avs aos ais mos mvs mus mis sv sz ss".split()


def fail(msg):
    print("FAIL", msg)
    sys.exit(1)


def mask(names):
    return sum(1 << NAMES.index(n) for n in names or [])


def state_tokens(row):
    t = ["MODE1=" + row["mode1"], "st=" + row["status_in"]]
    t += [f"{k}={v}" for k, v in row["in"].items() if k != "unknown"]
    u = mask(row["in"].get("unknown"))
    if u:
        t.append("UNK=%06x" % u)
    t += [f"{k}={v}" for k, v in (row.get("dag_in") or {}).items()]
    t += [f"dm:{a}={v}" for a, v in (row.get("dm_in") or {}).items()]
    for g in row.get("regions") or []:
        t.append("region:%s:%s:%s%s" % (g["first"], g["last"], "r" if g["readable"] else "", "w" if g["writable"] else ""))
    return t


def check(pr, row):
    st = state_tokens(row)
    _, before = pr.state("exec op=nop " + " ".join(st))
    head, after = pr.state("exec " + " ".join(ins_tokens(row) + st))
    if head["S"] != row["status"]:
        return f"status {head['S']} != {row['status']}"
    want = dict(before)
    if row["status"] == "ok" and row["computed"]:
        for src in ("result", "dag_out"):
            for k, v in (row.get(src) or {}).items():
                if k != "unknown":
                    want[k] = int(v, 16)
        for a, v in (row.get("dm_out") or {}).items():
            want["dm:%x" % int(a, 16)] = int(v, 16)
        want["st"] = int(row["status_out"], 16)
        want["UNK"] = mask((row.get("result") or {}).get("unknown"))
    want = {k: v for k, v in want.items() if not ((k.startswith("X") or k == "UNK") and v == 0)}
    if after != want:
        d = {k: (after.get(k), want.get(k)) for k in set(after) | set(want) if after.get(k) != want.get(k)}
        return f"state differs {d}"
    return None


def cmd_ops(a):
    raw = subprocess.run([sys.executable, "-I", "-B", str(Path(a.root) / "oracle/generate_v12.py"), "--seed", str(SEED),
                          "--count", str(COUNT)], capture_output=True, check=True).stdout
    h = hashlib.sha256(raw).hexdigest()
    if h != OPS_SHA256:
        fail(f"oracle v12 ops hash {h} differs from the pin {OPS_SHA256}")
    rows = json.loads(raw)["rows"]
    pr = Probe(a.probe)
    counts, bad, unk_rows = {}, 0, 0
    for n, row in enumerate(rows):
        e = check(pr, row)
        counts[row["status"]] = counts.get(row["status"], 0) + 1
        unk_rows += bool((row.get("result") or {}).get("unknown"))
        if e:
            bad += 1
            if bad <= 20:
                print(f"FAIL row {n} {row.get('tag')} {row['op']} MODE1={row['mode1']}: {e}\n  {json.dumps(row)[:400]}")
    ok_rows = [r for r in rows if r["status"] == "ok" and r["computed"]]
    urow = next(r for r in ok_rows if (r.get("result") or {}).get("unknown"))
    c = json.loads(json.dumps(urow))
    extra = next(n for n in NAMES if n not in c["result"]["unknown"] and not int(c["status_out"], 16) >> NAMES.index(n) & 1)
    c["result"]["unknown"] = c["result"]["unknown"] + [extra]
    if check(pr, c) is None:
        fail("negative control: an extra unknown flag was not detected")
    c = json.loads(json.dumps(urow))
    c["result"]["unknown"] = c["result"]["unknown"][1:]
    if check(pr, c) is None:
        fail("negative control: a cleared unknown flag was not detected")
    lifted = next((r for r in ok_rows if "lifted" in str(r.get("tag", ""))), None)
    if lifted is None:
        fail("no lifted row found for the v0.11 control")
    p11 = Probe(a.probe11)
    head, _ = p11.state("exec " + " ".join(ins_tokens(lifted) + [t for t in state_tokens(lifted) if not t.startswith("UNK=")]))
    if head["S"] == "ok":
        fail(f"negative control: v0.11 accepts the lifted row {lifted.get('tag')}")
    if bad:
        fail(f"ops: {bad} rows differ")
    print("ops:", len(rows), "rows", json.dumps(counts), f"rows with unknown flags {unk_rows}", "PASS")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("ops",))
    ap.add_argument("--root", required=True)
    ap.add_argument("--probe", required=True)
    ap.add_argument("--probe11", required=True)
    a = ap.parse_args()
    cmd_ops(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
