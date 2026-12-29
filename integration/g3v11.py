"""G3j integration (contract v0.11, D-033): coordinator op-level three-way check.

  ops   Every lab.v11ops.v1 oracle row (pinned hash) goes through lab::v11::execute (integration/v11probe).
        The status must match. For computed ok rows the written registers (R and X), DAG registers, DM words
        and the final status must match; nothing else may change. Rejected and not-computed rows must leave
        the state unchanged.
        Negative controls: a flipped X bit, a flipped R bit, and a row run with the other RND32 value must
        each be detected.
  asm   Every asm21k corpus row goes through `asmdec` with lab::v11::decode. Rows lab-asm accepts must
        encode to the asm21k word and decode to an equal Instruction. Rows it rejects must not decode.
        The MODE1 store fixtures of research/g21k/fixtures/v11_mode1_words.tsv are included; its x* rows (asm21k
        accepts out-of-range operands by saturating) must be rejected by lab-asm.
Usage: g3v11.py {ops|asm} --root ROOT --probe V11PROBE
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from v13form import v13_form  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from g3v10 import LABELLED, Probe, corpus_rows  # noqa: E402

OPS_SHA256 = "fa6283809712c025f9c0747f2e348c01ce50e90649cfbdf34ae625c175467b35"
FIELDS = ("op", "cond", "rn", "rx", "ry", "ra", "rs", "rxa", "rya", "ireg", "mreg", "imm", "dag")


def fail(msg):
    print("FAIL", msg)
    sys.exit(1)


def state_tokens(row, mode1=None):
    t = ["MODE1=" + (mode1 or row["mode1"]), "st=" + row["status_in"]]
    t += [f"{k}={v}" for k, v in row["in"].items()]
    t += [f"{k}={v}" for k, v in (row.get("dag_in") or {}).items()]
    t += [f"dm:{a}={v}" for a, v in (row.get("dm_in") or {}).items()]
    for g in row.get("regions") or []:
        t.append("region:%s:%s:%s%s" % (g["first"], g["last"], "r" if g["readable"] else "", "w" if g["writable"] else ""))
    return t


def ins_tokens(row):
    t = []
    for k in FIELDS:
        v = row.get(k)
        if v is None or (k == "dag" and v == "none"):
            continue
        t.append(f"{k}={v}")
    return t


def check(pr, row, mode1=None):
    st = state_tokens(row, mode1)
    _, before = pr.state("exec op=nop MODE1=00010000 " + " ".join(x for x in st if not x.startswith("MODE1=")))
    before["MODE1"] = int(mode1 or row["mode1"], 16)
    head, after = pr.state("exec " + " ".join(ins_tokens(row) + st))
    if head["S"] != row["status"]:
        return f"status {head['S']} != {row['status']}"
    want = dict(before)
    if row["status"] == "ok" and row["computed"]:
        for src in ("result", "dag_out"):
            for k, v in (row.get(src) or {}).items():
                want[k] = int(v, 16)
        for a, v in (row.get("dm_out") or {}).items():
            want["dm:%x" % int(a, 16)] = int(v, 16)
        want["st"] = int(row["status_out"], 16)
    want = {k: v for k, v in want.items() if not (k.startswith("X") and v == 0)}
    if after != want:
        d = {k: (after.get(k), want.get(k)) for k in set(after) | set(want) if after.get(k) != want.get(k)}
        return f"state differs {d}"
    return None


def cmd_ops(a):
    raw = subprocess.run([sys.executable, "-I", "-B", str(Path(a.root) / "oracle/generate_v11.py"), "--seed", "21065",
                          "--count", "1024"], capture_output=True, check=True).stdout
    if hashlib.sha256(raw).hexdigest() != OPS_SHA256:
        fail("oracle v11 ops hash differs from the pin")
    rows = json.loads(raw)["rows"]
    pr = Probe(a.probe)
    counts, bad = {}, 0
    for n, row in enumerate(rows):
        e = check(pr, row)
        counts[row["status"]] = counts.get(row["status"], 0) + 1
        if e:
            bad += 1
            if bad <= 20:
                print(f"FAIL row {n} {row['tag']} {row['op']} MODE1={row['mode1']}: {e}\n  {json.dumps(row)[:400]}")
    xrow = next(r for r in rows if r["status"] == "ok" and r["computed"] and any(k.startswith("X") and v != "00" for k, v in r["result"].items()))
    c = json.loads(json.dumps(xrow))
    k = next(k for k, v in c["result"].items() if k.startswith("X") and v != "00")
    c["result"][k] = "%02x" % (int(c["result"][k], 16) ^ 1)
    if check(pr, c) is None:
        fail("negative control: flipped X bit not detected")
    c = json.loads(json.dumps(xrow))
    k = next(k for k in c["result"] if k.startswith("R"))
    c["result"][k] = "%08x" % (int(c["result"][k], 16) ^ 1)
    if check(pr, c) is None:
        fail("negative control: flipped R bit not detected")
    if check(pr, xrow, mode1="00010000" if xrow["mode1"] == "00000000" else "00000000") is None:
        fail("negative control: the other RND32 value gave the same result")
    if bad:
        fail(f"ops: {bad} rows differ")
    print("ops:", len(rows), "rows", json.dumps(counts), "PASS")


def cmd_asm(a):
    root = Path(a.root)
    rows = corpus_rows(root)
    fx = root / "research/g21k/fixtures/v11_mode1_words.tsv"
    lines = [l.split("\t") for l in fx.read_text().splitlines() if l and not l.startswith("#")]
    hdr = lines[0]
    for f in lines[1:]:
        r = dict(zip(hdr, f))
        text, word = r.get("text") or r.get("source"), r.get("word") or r.get("linked")
        if text and word and len(word) == 12:
            # x*: texts asm21k accepts outside the TR ranges (g21k REPORT, v0.11 section); lab-asm must reject them
            rows.append(("v11_mode1_words.tsv" if not r["source"].startswith("x") else "v11_mode1_departures", text, word))
    pr = Probe(a.probe)
    pr13 = Probe(a.probe13) if getattr(a, "probe13", None) else None
    n13 = 0
    stats, errors, skipped = {}, [], 0
    for src, text, word in rows:
        if LABELLED.search(text) or "_out0" in text:
            skipped += 1
            continue
        r = pr.ask(f"asmdec {word} {text}").split()
        res = dict(zip(r[0::2], r[1::2]))
        s = stats.setdefault(src, [0, 0])
        if src == "v11_mode1_departures":
            s[0 if res["A"] == "ok" else 1] += 1
            if res["A"] == "ok" and text.strip().startswith("DM(-1,"):
                continue  # a Type 15 modifier of -1 is the mod-2^32 data32 0xFFFFFFFF (DOMAIN_V9), in range
            if res["A"] == "ok":
                errors.append(f"{src}: {text!r} out of range but accepted by lab-asm")
            continue
        if res["A"] == "ok" and v13_form(pr13, word, text, res):
            n13 += 1  # contract v0.13 form: rejected by lab::v11::decode, decoded by lab::v13 (v13form.py)
            s[0] += 1
            continue
        if res["A"] == "ok":
            if res["W"] != word.lower() or res["D"] != "ok" or res["F"] != "eq":
                errors.append(f"{src}: {text!r} asm21k={word} lab-asm={res['W']} decode={res['D']} fields={res['F']}")
            s[0] += 1
        else:
            if res["D"] == "ok":
                errors.append(f"{src}: {text!r} ({word}) rejected by lab-asm but accepted by lab::v11::decode")
            s[1] += 1
    if errors:
        print("\n".join(errors[:25]))
        fail(f"asm: {len(errors)} disagreements")
    m1 = stats.get("v11_mode1_words.tsv", [0, 0])
    if m1[0] < 4:
        fail(f"too few MODE1 store fixtures accepted: {m1}")
    print("asm:", json.dumps(stats), f"skipped_labelled={skipped}", f"v13_forms={n13}", "PASS")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("ops", "asm"))
    ap.add_argument("--root", required=True)
    ap.add_argument("--probe", required=True)
    ap.add_argument("--probe13", help="integration_v13probe: v0.13 forms (D-042) must decode there")
    a = ap.parse_args()
    {"ops": cmd_ops, "asm": cmd_asm}[a.cmd](a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
