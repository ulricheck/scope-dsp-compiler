"""G3i integration (contract v0.10, D-030): coordinator three-way checks.

Commands (each is one CTest):
  asm      Every asm21k word of the g21k corpora v1, v4…v10 and the V10
           kernels goes to v10probe `asmdec` with its text.
           - If the lab assembler accepts the text, its word must equal
             asm21k's word, lab::v10::decode must accept that word, and the
             decoded Instruction must equal the assembler's.
           - If the assembler rejects the text, the decoder must reject the
             word.
  ops      Every lab.v10ops.v1 oracle row goes through lab::v10::execute.
           The status must match. For ok rows the result register and the
           final status (v10 text, 22 bits) must match; nothing else may
           change.
  kernels  The g21k V10 kernel words run on lab::v10::run against every
           lab.v10kernels.v1 row, for I7 in {0, 1} and start status in
           {000000, 3fffff}. Compared: outputs, steps, status, empty stacks,
           no DM write outside the declared output slots, and for rejected
           rows the error and the PC.
Every command also runs a negative control: one corrupted expectation must
be detected.
"""
import argparse
import re
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from v13form import v13_form  # noqa: E402

SEED, COUNT = 21065, 1024
LABELLED = re.compile(r"\(\s*PC\s*,|ret_sync|\bDO\s+[A-Za-z_]|\b(JUMP|CALL)\s+[A-Za-z_]", re.I)
ORACLE_V10_SHA256 = {"ops": "04b9a7e3a557ff83046d901b87bb46e961bd972eb9378f473887c0d89e482c8b",
                     "kernels": "97d06a951deae7288088077e5643c19449e98a3bcb2973aeae3a0da50935ffc2"}


class Probe:
    def __init__(self, exe: str):
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

    def ask(self, line: str) -> str:
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        return self.p.stdout.readline().strip()

    def state(self, line: str) -> tuple[dict, dict]:
        out = self.ask(line).split()
        head = dict(zip(out[0:10:2], out[1:10:2]))
        kv = {}
        for t in out[10:]:
            k, v = t.split("=", 1)
            if k in ("PSV", "LSV", "SL", "TG"):  # v13probe stack and tag keys (not hex words), always printed
                continue
            kv[k] = int(v, 16)
        return head, kv


def fail(msg: str) -> None:
    print("FAIL", msg)
    sys.exit(1)


def oracle(root: Path, mode: str) -> list:
    import hashlib
    raw = subprocess.run([sys.executable, "-I", "-B", str(root / "oracle/generate_v10.py"), "--seed", str(SEED),
                          "--count", str(COUNT), "--mode", mode], capture_output=True, check=True).stdout
    h = hashlib.sha256(raw).hexdigest()
    if h != ORACLE_V10_SHA256[mode]:
        fail(f"oracle {mode} hash {h} != pinned {ORACLE_V10_SHA256[mode]}")
    return json.loads(raw)["rows"]


# ------------------------------------------------------------------ asm
def corpus_rows(root: Path) -> list[tuple[str, str, str]]:
    fx = root / "research/g21k/fixtures"
    rows = []
    for name in ("asm21k_linked_v10.tsv", "asm21k_linked_v9.tsv", "asm21k_linked_v8.tsv", "asm21k_linked_v7.tsv", "asm21k_linked_v6.tsv",
                 "asm21k_linked_v5.tsv", "asm21k_words_v4.tsv", "asm21k_words.tsv"):
        f = fx / name
        if not f.exists():
            continue
        lines = f.read_text().splitlines()
        hdr = lines[0].split("\t")
        ti, wi = hdr.index("text"), hdr.index("word")
        rows += [(name, r.split("\t")[ti], r.split("\t")[wi]) for r in lines[1:] if r.strip()]
    lines = (fx / "v10_words.tsv").read_text().splitlines()
    hdr = lines[0].split("\t")
    rows += [("v10_words.tsv", r.split("\t")[hdr.index("text")], r.split("\t")[hdr.index("linked_word")])
             for r in lines[1:] if r.strip()]
    return rows


BLANK_T6 = [22, 23, 24, 25, 26, 31, 32, 38, 39]  # DOMAIN_V10 s.1: blank bits and bit 22 must be 0


def t6_dataex_ok(w: int) -> bool:  # DOMAIN_V10 s.1 / O10-1, data8 ops (SHIFTOP[5:4] != 01 is not a field op)
    shiftop = (w >> 16) & 0x3F
    field = (shiftop << 2) in (0x40, 0x44, 0x48, 0x4C, 0x64, 0x6C)
    return field or ((w >> 27) & 0xF) == (0xF if (w >> 15) & 1 else 0)


def type6_checks(pr: "Probe", root: Path, rows: list) -> dict:
    """Decoder-only Type 6 rules the assembler cannot reach (coordinator mutation check, G3i).
    - asm21k wraps out-of-range data8 into DATAEX:DATA (g21k R16). Each such word must decode
      exactly when DATAEX = sext(DATA[7]).
    - Every in-contract Type 6 corpus word with a blank bit (or bit 22) set must be unsupported."""
    errors = []
    n_wrap = n_blank = 0
    rej = root / "research/g21k/fixtures/asm21k_reject_v10.tsv"
    lines = rej.read_text().splitlines()
    hdr = lines[0].split("\t")
    for r in lines[1:]:
        f = dict(zip(hdr, r.split("\t")))
        w = f.get("word", "-")
        if f.get("got") != "accept" or not re.fullmatch(r"02[0-9a-fA-F]{10}", w) or "data8" not in f.get("tr_verdict", ""):
            continue
        d = pr.ask(f"asmdec {w} -").split()[5]
        want = "ok" if t6_dataex_ok(int(w, 16)) else "unsupported"
        if d != want:
            errors.append(f"wrap {f['text']!r} {w}: decode {d}, want {want}")
        n_wrap += 1
    seen = set()
    for _src, _text, word in rows:
        w = int(word, 16)
        if (w >> 40) != 0x02 or word in seen:
            continue
        seen.add(word)
        if pr.ask(f"asmdec {word} -").split()[5] != "ok":
            continue
        for b in BLANK_T6:
            m = f"{w | (1 << b):012x}"
            d = pr.ask(f"asmdec {m} -").split()[5]
            if d != "unsupported":
                errors.append(f"blank bit {b} set in {word}: decode {d}")
            n_blank += 1
    if errors:
        print("\n".join(errors[:25]))
        fail(f"asm type6: {len(errors)} disagreements")
    if n_wrap < 18 or n_blank < 900:
        fail(f"type6 coverage too low: wrap={n_wrap} blank={n_blank}")
    return {"type6_wrap": n_wrap, "type6_blank": n_blank}


def mode1_store_word(word: str) -> bool:
    """DOMAIN_V11 §1: DM(<addr32>) = MODE1 (Type 14) or DM(<data32>, Ia) = MODE1 (Type 15)."""
    w = int(word, 16)
    return (w >> 32) == 0x117B or (((w >> 40) & 0xF1) == 0xA1 and ((w >> 32) & 0xFF) == 0x7B)


def cmd_asm(a) -> None:
    pr = Probe(a.probe)
    pr13 = Probe(a.probe13) if getattr(a, "probe13", None) else None
    n13 = 0
    rows = corpus_rows(Path(a.root))
    stats: dict = {}
    pcrel = 0
    errors: list[str] = []
    for src, text, word in rows:
        if LABELLED.search(text):
            pcrel += 1  # label / PC-relative / relocated rows: covered by integration.v8.asm and assembler.corpus
            continue
        r = pr.ask(f"asmdec {word} {text}").split()
        res = dict(zip(r[0::2], r[1::2]))
        s = stats.setdefault(src, [0, 0])
        if res["A"] == "ok" and mode1_store_word(word):
            # contract v0.11 form (D-033): lab-asm emits the asm21k word, and this older decoder must reject it;
            # the v0.11 decode is checked by integration.v11.asm
            if res["W"] != word.lower() or res["D"] != "unsupported":
                errors.append(f"{src}: {text!r} v0.11 MODE1 store: asm21k={word} lab-asm={res['W']} decode={res['D']} (want unsupported)")
            s[0] += 1
        elif res["A"] == "ok" and v13_form(pr13, word, text, res):
            n13 += 1  # contract v0.13 form: rejected by lab::v10::decode, decoded by lab::v13 (v13form.py)
            s[0] += 1
        elif res["A"] == "ok":
            if res["W"] != word.lower() or res["D"] != "ok" or res["F"] != "eq":
                errors.append(f"{src}: {text!r} asm21k={word} lab-asm={res['W']} decode={res['D']} fields={res['F']}")
            s[0] += 1
        else:
            if res["D"] == "ok":
                errors.append(f"{src}: {text!r} ({word}) rejected by lab-asm but accepted by lab::v10::decode")
            s[1] += 1
    if errors:
        print("\n".join(errors[:25]))
        fail(f"asm: {len(errors)} disagreements")
    # negative control: a wrong word must be caught
    r = dict(zip(*[iter(pr.ask("asmdec 507e00000001 R0 = DM(I0, M1);").split())] * 2))
    if r["W"] == "507e00000001":
        fail("negative control: corrupted word not detected")
    t6 = type6_checks(pr, Path(a.root), rows)
    total = sum(x[0] + x[1] for x in stats.values())
    if (total < 3000 or stats.get("v10_words.tsv", [0])[0] < 40 or stats.get("asm21k_linked_v10.tsv", [0])[0] < 1000
            or stats.get("asm21k_linked_v10.tsv", [0, 0])[1] < 50 or stats.get("asm21k_linked_v9.tsv", [0])[0] < 700):
        fail(f"coverage too low: {stats}")
    print("asm:", json.dumps(stats), f"skipped_labelled={pcrel}", f"v13_forms={n13}", json.dumps(t6), "PASS")


# ------------------------------------------------------------------ ops
FIELDS = ("op", "cond", "rn", "rx", "ry", "imm")


def state_line(row: dict) -> str:
    t = [f"{k}={row[k]}" for k in FIELDS]
    t += [f"{k}={v}" for k, v in row["in"].items()]
    t.append(f"st={row['status_in']}")
    return " ".join(t)


def check_op(pr: Probe, row: dict) -> str | None:
    line = state_line(row)
    _, before = pr.state("exec op=nop " + " ".join(x for x in line.split() if x.split("=")[0] not in FIELDS))
    head, after = pr.state("exec " + line)
    if head["S"] != row["status"]:
        return f"status {head['S']} != {row['status']}"
    want = dict(before)
    if row["status"] == "ok":
        for k, v in row["result"].items():
            want[k] = int(v, 16)
        want["st"] = int(row["status_out"], 16)
    if after != want:
        diff = {k: (after.get(k), want.get(k)) for k in set(after) | set(want) if after.get(k) != want.get(k)}
        return f"state differs {diff}"
    return None


def cmd_ops(a) -> None:
    pr = Probe(a.probe)
    rows = oracle(Path(a.root), "ops")
    counts: dict = {}
    for n, row in enumerate(rows):
        e = check_op(pr, row)
        if e:
            fail(f"ops row {n} {row['op']}: {e}\n  {json.dumps(row)}")
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    bad = dict(next(r for r in rows if r["status"] == "ok" and r["result"]))
    bad["result"] = {k: format(int(v, 16) ^ 1, "08x") for k, v in bad["result"].items()}
    if check_op(pr, bad) is None:
        fail("negative control: corrupted ops expectation not detected")
    bad = dict(next(r for r in rows if r["status"] == "ok" and r["result"]))
    bad["status_out"] = format(int(bad["status_out"], 16) ^ (1 << 20), "06x")  # flip sz
    if check_op(pr, bad) is None:
        fail("negative control: corrupted shifter flag not detected")
    print("ops:", len(rows), "rows", json.dumps(counts), "PASS")


# ------------------------------------------------------------------ kernels
SLOTS = {  # V10-KERNELS.md; (name, kind, address, words)
    "shifts": [("x", "sync_in", 0xC100, 1), ("n", "param", 0xC300, 1)]
    + [(o, "sync_out", 0xC104 + 2 * k, 1) for k, o in enumerate("abcdef")],
    "fields": [("x", "sync_in", 0xC100, 1), ("s", "param", 0xC300, 1)]
    + [(o, "sync_out", 0xC104 + 2 * k, 1) for k, o in enumerate("pqrt")],
    "bits": [("x", "sync_in", 0xC100, 1), ("k", "param", 0xC300, 1), ("s", "param", 0xC302, 1)]
    + [(o, "sync_out", 0xC104 + 2 * k, 1) for k, o in enumerate("ghuv")],
}
STARTS = ("000000", "3fffff")


def kernel_words(root: Path) -> dict:
    lines = (root / "research/g21k/fixtures/v10_words.tsv").read_text().splitlines()
    hdr = lines[0].split("\t")
    w: dict = {}
    for r in lines[1:]:
        f = r.split("\t")
        w.setdefault(f[hdr.index("kernel")], []).append((int(f[hdr.index("pm_addr")], 16), f[hdr.index("linked_word")]))
    return w


def vals(v) -> list[int]:
    return [int(x, 16) for x in (v if isinstance(v, list) else [v])]


def check_kernel(pr: Probe, words, row: dict, i7: int, st: str) -> str | None:
    t = [f"pc=9000 stop=8192 max=128 I7={i7:x} st={st} pm:8192=000000000000 region:c000:c3ff:rw"]
    t += [f"pm:{a:x}={w}" for a, w in words]
    for name, kind, addr, n in SLOTS[row["kernel"]]:
        if kind in ("sync_out", "fixed_out"):
            continue
        base = addr + (i7 if kind == "sync_in" else 0)
        for k, v in enumerate(vals(row["inputs"][name])):
            t.append(f"dm:{base + k:x}={v:x}")
    head, kv = pr.state("run " + " ".join(t))
    inputs = {x.split("=")[0] for x in t if x.startswith("dm:")}
    want_pc = int(row["reject_pc"], 16) if row.get("error") else 0x8192
    if row.get("error"):
        if head["S"] != row["error"] or int(head["P"], 16) != want_pc:
            return f"got {head['S']} at {head['P']}, want {row['error']} at {want_pc:x}"
        if {k for k in kv if k.startswith("dm:")} != inputs:
            return "rejected run changed DM"
        return None
    if head["S"] != "ok" or int(head["P"], 16) != 0x8192 or head["PS"] != "0" or head["LS"] != "0":
        return f"run {head}"
    if int(head["N"]) != row["steps"]:
        return f"steps {head['N']} != {row['steps']}"
    if f"{kv['st']:06x}" != row[f"status_out_{st}"]:
        return f"status {kv['st']:06x} != {row['status_out_' + st]}"
    outs = {f"dm:{a + i7:x}" for _, kind, a, _n in SLOTS[row["kernel"]] if kind == "sync_out"}
    if {k for k in kv if k.startswith("dm:")} != inputs | outs:
        return f"DM keys {sorted(k for k in kv if k.startswith('dm:'))} != inputs+outputs"
    for name, kind, addr, n in SLOTS[row["kernel"]]:
        if kind == "param" or kind == "sync_in":
            continue
        src = row["out"] if kind in ("sync_out", "fixed_out") else row["state"]
        base = addr + (i7 if kind == "sync_out" else 0)
        for k, v in enumerate(vals(src[name])):
            got = kv.get(f"dm:{base + k:x}")
            if got != v:
                return f"{name}[{k}] got {got} want {v:x}"
    return None


def cmd_kernels(a) -> None:
    pr = Probe(a.probe)
    root = Path(a.root)
    words = kernel_words(root)
    if {k: len(v) for k, v in words.items()} != {"shifts": 19, "fields": 17, "bits": 18}:
        fail(f"kernel word counts {[(k, len(v)) for k, v in words.items()]}")
    rows = oracle(root, "kernels")
    stats: dict = {}
    for n, row in enumerate(rows):
        for i7 in (0, 1):
            for st in STARTS:
                e = check_kernel(pr, words[row["kernel"]], row, i7, st)
                if e:
                    fail(f"kernels row {n} {row['kernel']} I7={i7} st={st}: {e}\n  {json.dumps(row)}")
        s = stats.setdefault(row["kernel"], {})
        key = row.get("error") or "ok"
        s[key] = s.get(key, 0) + 1
    bad = json.loads(json.dumps(next(r for r in rows if r["kernel"] == "bits" and not r.get("error"))))
    bad["out"]["v"] = format(int(bad["out"]["v"], 16) ^ 1, "08x")
    if check_kernel(pr, words["bits"], bad, 0, "000000") is None:
        fail("negative control: corrupted kernel expectation not detected")
    print("kernels:", len(rows), "rows x 4 runs", json.dumps(stats), "PASS")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["asm", "ops", "kernels"])
    ap.add_argument("--root", required=True)
    ap.add_argument("--probe", required=True)
    ap.add_argument("--probe13", help="integration_v13probe: v0.13 forms (D-042) must decode there")
    a = ap.parse_args()
    {"asm": cmd_asm, "ops": cmd_ops, "kernels": cmd_kernels}[a.cmd](a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
