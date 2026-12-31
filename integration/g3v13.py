# SPDX-License-Identifier: GPL-2.0-or-later
"""Contract v0.13 integration (D-042): lab.v13ops.v1 through lab::v13 (integration/v13probe), and lab-asm against
lab::v13::decode.

  ops   Every oracle row (pinned hash) through lab::v13::execute, as g3v12 ops: status; for computed ok rows the
        written registers, DAG registers, DM words, final status and unknown set; otherwise the whole state unchanged.
        Every oracle program through lab::v13::run: its PM instructions are encoded with the assembler lane's
        encode(lab::v13::Instruction) (v13probe pmi:) and decoded by lab::v13::decode in step(); the error, step
        count, pc and the whole final Machine (registers, X, MODE1, DAG, DM, status, unknown set, PC stack, loop
        stack incl. term/ending, pending slots and target) must equal the oracle's state_out.
        Negative controls (each must be detected): an extra unknown flag; a do_until program with the e-2 test moved
        one instruction later (the oracle's pass count of a t3r3 dot program off by one); a flipped loop `ending`.
  asm   Every asm21k corpus row (g3v10 corpus_rows) and every probe_ext fixture word through `asmdec`: rows lab-asm
        accepts must give the asm21k word and decode under lab::v13 to an equal Instruction; rows it rejects must not
        decode, except words that are another valid encoding (the decoder reads bits; listed and counted).
Usage: g3v13.py {ops|asm} --root ROOT --probe V13PROBE [--contract 14|15|16|17] [--lab-asm LAB_ASM]

--contract 14 (D-044, ops only): lab.v14ops.v1 (oracle/generate_v14.py, pinned hash) through lab::v14
(integration/v14probe). Types and decode are v0.13's, so the row and program checks are unchanged.
--contract 15 (D-046, ops only): lab.v15ops.v1 (oracle/generate_v15.py, pinned hash) through lab::v15
(integration/v15probe), the same way.
--contract 16 (D-051, ops only): lab.v16ops.v1 (oracle/generate_v16.py, pinned hash) through lab::v16
(integration/v16probe; decode is lab::v16::decode). Cond adds sz and not_sz, so a loop term outside Cond ("invalid")
is sent as 9. The corpus `words` array is checked too (DOMAIN_V16 section 2): lab::v16::decode(word) must give the
oracle's result and Instruction, and encode(that Instruction) must give the word back.
--contract 17 (D-053, ops only): lab.v17ops.v1 (oracle/generate_v17.py, pinned hash) through lab::v17
(integration/v17probe; decode is lab::v17::decode). Rows add `settling` in and `mode1_out` / `settling_out` out
(null when the instruction fails: then the whole state must be unchanged); states add `mode1_settling` (probe token
SET). The words array is checked as for v16. DOMAIN_V17 R17-5 (Q17-1 / Q17-2) cases are not in the corpus. With
--lab-asm, the RND32 sequence guard also runs: a save / set / settle / body / restore / settle source assembled by
`lab-asm --contract 17` must give the oracle's float probe (3fc00001 -> 3fc00002 -> 3fc00001) and save the entry
MODE1; the same source without BIT SET, and with a float op in the settling slot, must be detected.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from g3v10 import LABELLED, corpus_rows  # noqa: E402

OPS = {"13": ("generate_v13.py", 21065, 1024, "f4d9add1486376b5e89a9499ce9547e5a767063afd5ff522964b3cc5a0c3e302"),
       "14": ("generate_v14.py", 21414, 512, "d15957f8719e33dfbfa9b45f599aa165b7db8f1e0d0a4ed2ea68cc0c6736c2ff"),
       "15": ("generate_v15.py", 21515, 512, "be2d27d13209f6da4537cc846c96d8446664d0a13767a1b557f13789bc9a6d4c"),
       "16": ("generate_v16.py", 21616, 512, "9269029f3e0c5ee92c1b0fce69dd1da03687153d3abf88bcf2bc0f88b43ad37d"),
       "17": ("generate_v17.py", 21717, 512, "38e6dc3123f195b1c46d0cc8f97134187d8c1295a01bf1f563a525fe6babdeab")}
V17 = False  # set by cmd_ops for --contract 17: the SET (mode1_settling) token in and out
NAMES = "az av an ac as ai af mn mv mu mi aus avs aos ais mos mvs mus mis sv sz ss".split()
CONDS = ["always", "eq", "ne", "lt", "ge", "le", "gt", "invalid"]  # "invalid": a term outside Cond (A13-5), sent as 7
CONDS16 = ["always", "eq", "ne", "lt", "ge", "le", "gt", "sz", "not_sz", "invalid"]  # v0.16: "invalid" sent as 9
FIELDS = ("op", "cond", "rn", "rx", "ry", "ra", "rs", "rxa", "rya", "ireg", "mreg", "imm", "dag")


def fail(msg):
    print("FAIL", msg)
    sys.exit(1)


def mask(names):
    return sum(1 << NAMES.index(n) for n in names or [])


class Probe:
    def __init__(self, exe):
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

    def ask(self, line):
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()
        return self.p.stdout.readline().strip()

    def state(self, line):
        out = self.ask(line).split()
        if out[:2] == ["E", "unencodable"]:
            return None, None
        head = dict(zip(out[0:10:2], out[1:10:2]))
        kv = {}
        for t in out[10:]:
            k, v = t.split("=", 1)
            kv[k] = v if k in ("PSV", "LSV") else int(v, 16)
        return head, kv


def ins_tokens(row):
    t = [f"{k}={row[k]}" for k in FIELDS if row.get(k) is not None and not (k == "dag" and row[k] == "none")]
    for k in ("cop", "else", "delayed", "count"):
        if k in row:
            v = row[k]
            if k == "cop" and v == "nop":
                continue
            t.append(f"{k}={int(v) if isinstance(v, bool) else v}")
    return t


def row_state_tokens(row):
    t = ["MODE1=" + row["mode1"], "st=" + row["status_in"]]
    if V17:
        t.append("SET=%d" % int(bool(row["settling"])))
    t += [f"{k}={v}" for k, v in row["in"].items() if k != "unknown"]
    u = mask(row["in"].get("unknown"))
    if u:
        t.append("UNK=%06x" % u)
    t += [f"{k}={v}" for k, v in (row.get("dag_in") or {}).items()]
    t += [f"dm:{a}={v}" for a, v in (row.get("dm_in") or {}).items()]
    for g in row.get("regions") or []:
        t.append("region:%s:%s:%s%s" % (g["first"], g["last"], "r" if g["readable"] else "", "w" if g["writable"] else ""))
    return t


def check_row(pr, row):
    st = row_state_tokens(row)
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
    if V17:
        want["SET"] = int(bool(row["settling"]))  # the "before" dump ran a nop, which clears the flag
    if V17 and row["status"] == "ok":
        if row.get("mode1_out") is not None:
            want["MODE1"] = int(row["mode1_out"], 16)
        if row.get("settling_out") is not None:
            want["SET"] = int(bool(row["settling_out"]))
    norm = lambda d: {k: v for k, v in d.items() if not ((k.startswith("X") or k == "UNK") and v == 0)}  # noqa: E731
    want, after = norm(want), norm(after)
    if after != want:
        return "state differs " + str({k: (after.get(k), want.get(k)) for k in set(after) | set(want) if after.get(k) != want.get(k)})
    return None


def machine_tokens(s):
    t = ["MODE1=" + s["mode1"], "st=" + s["status"], "pc=" + s["pc"], "SL=%x" % s["slots"], "TG=" + s["target"]]
    if V17:
        t.append("SET=%d" % int(bool(s["mode1_settling"])))
    t += [f"R{k}={v}" for k, v in enumerate(s["r"])] + [f"X{k}={v}" for k, v in enumerate(s["x"])]
    u = mask(s.get("unknown"))
    if u:
        t.append("UNK=%06x" % u)
    t += [f"{k}={v}" for k, v in s["dag"].items()]
    t += [f"dm:{a}={v}" for a, v in s["dm"].items()]
    for g in s["regions"]:
        t.append("region:%s:%s:%s%s" % (g["first"], g["last"], "r" if g["readable"] else "", "w" if g["writable"] else ""))
    if s["pc_stack"]:
        t.append("PS=" + ",".join(s["pc_stack"]))
    if s["loop_stack"]:
        t.append("LS=" + ";".join(f"{l['end']}:{l['remaining']}:{CONDS.index(l['term'])}:{int(l['ending'])}" for l in s["loop_stack"]))
    return t


def expect_machine(s):
    """The oracle state_out in the probe's dump form."""
    w = {"st": int(s["status"], 16), "MODE1": int(s["mode1"], 16), "UNK": mask(s.get("unknown")),
         "SL": s["slots"], "TG": int(s["target"], 16)}
    if V17:
        w["SET"] = int(bool(s["mode1_settling"]))
    for k, v in s["dag"].items():
        w[k] = int(v, 16)
    for k, v in enumerate(s["r"]):
        w[f"R{k}"] = int(v, 16)
    for k, v in enumerate(s["x"]):
        if int(v, 16):
            w[f"X{k}"] = int(v, 16)
    for a, v in s["dm"].items():
        w["dm:%x" % int(a, 16)] = int(v, 16)
    w["PSV"] = ",".join("%x" % int(a, 16) for a in s["pc_stack"])
    w["LSV"] = ";".join("%x:%x:%d:%d" % (int(l["end"], 16), int(l["remaining"], 16), CONDS.index(l["term"]), int(l["ending"]))
                        for l in s["loop_stack"])
    if not w["UNK"]:
        del w["UNK"]
    return w


def pmi(ins):
    f = [ins["op"], ins["cond"], ins["rn"], ins["rx"], ins["ry"], ins["ra"], ins["rs"], ins["rxa"], ins["rya"],
         ins["ireg"], ins["mreg"], ins["imm"], ins["dag"], ins.get("cop", "nop"), int(bool(ins.get("else"))),
         int(bool(ins.get("delayed"))), ins.get("count", "0")]
    return ",".join(str(x) for x in f)


def run_program(pr, p, override_out=None):
    toks = machine_tokens(p["state_in"])
    for addr, ins in p["pm"]:
        toks.append(f"pm:{addr}={ins['word']}" if "word" in ins else f"pmi:{addr}={pmi(ins)}")
    head, after = pr.state(f"run stop={p['stop_pc']} max={p['max_steps']} " + " ".join(toks))
    if head is None:
        return "unencodable"
    if head["S"] != p["status"] or int(head["N"]) != p["steps"] or int(head["P"], 16) != int(p["pc"], 16):
        return f"run {head['S']} N {head['N']} P {head['P']} != {p['status']} N {p['steps']} P {p['pc']}"
    want = expect_machine(override_out or p["state_out"])
    if after != want:
        return "state differs " + str({k: (after.get(k), want.get(k)) for k in set(after) | set(want) if after.get(k) != want.get(k)})
    return None


def check_words(pr, words):
    """DOMAIN_V16 section 2: oracle word -> lab::v16::decode (result and Instruction) -> encode -> the same word."""
    bad = 0
    for w in words:
        out = pr.ask("wordchk " + w["word"]).split()
        res = dict(zip(out[0::2], out[1::2]))
        e = None
        if res["D"] != w["decode"]:
            e = f"decode {res['D']} != {w['decode']}"
        elif w["decode"] == "ok":
            i = w["ins"]
            want = ",".join(str(x) for x in (i["op"], i["cond"], i["rn"], i["rx"], i["ry"], i["ra"], i["rs"], i["rxa"],
                                             i["rya"], i["ireg"], i["mreg"], "%x" % int(i["imm"], 16), i["dag"], i["cop"],
                                             int(i["else"]), int(i["delayed"]), "%x" % int(i["count"], 16)))
            if res["I"] != want:
                e = f"instruction {res['I']} != {want}"
            elif res["W"] != w["word"].lower():
                e = f"re-encoded {res['W']} != {w['word']}"
        if e:
            bad += 1
            print(f"FAIL word {w['word']} ({w['text']}): {e}")
    return bad


RND32_SEQ = """F8 = F2 * F3;
DM(0xC100) = MODE1;
BIT SET MODE1 0x00010000;
NOP;
F9 = F2 * F3;
MODE1 = DM(0xC100);
NOP;
F10 = F2 * F3;
"""


def rnd32_guard(pr, lab_asm):
    """DOMAIN_V17 section 4 through lab-asm --contract 17, the real decoder and lab::v17::run (D-053)."""
    def words(src):
        p = subprocess.run([lab_asm, "--contract", "17", "--format", "words", "-"], input=src, capture_output=True,
                           text=True, timeout=60)
        if p.returncode:
            fail(f"rnd32 guard: lab-asm --contract 17 refused the source: {p.stderr.strip()}")
        return p.stdout.split()

    def run(src):
        w = words(src)
        toks = ["MODE1=000014fc", "SET=0", "st=0", "pc=9000", "SL=0", "TG=0", "R2=3f800001", "R3=3fc00000",
                "region:c000:cfff:rw"] + [f"pm:{0x9000 + k:x}={x}" for k, x in enumerate(w)]
        head, after = pr.state(f"run stop={0x9000 + len(w):x} max=64 " + " ".join(toks))
        return head, after
    head, m = run(RND32_SEQ)
    got = (head["S"], m["R8"], m["R9"], m["R10"], m.get("dm:c100"), m["MODE1"], m["SET"])
    want = ("ok", 0x3fc00001, 0x3fc00002, 0x3fc00001, 0x14fc, 0x14fc, 0)
    if got != want:
        fail(f"rnd32 guard: {got} != {want}")
    head, m = run(RND32_SEQ.replace("BIT SET MODE1 0x00010000;\n", "NOP;\n"))
    if head["S"] != "ok" or m["R9"] != 0x3fc00001:
        fail("rnd32 guard: the body without BIT SET was not distinguished (R9 %x)" % m["R9"])
    head, m = run(RND32_SEQ.replace("BIT SET MODE1 0x00010000;\nNOP;\n", "BIT SET MODE1 0x00010000;\n"))
    if head["S"] != "unsupported_state":
        fail(f"rnd32 guard: a float op in the settling slot gave {head['S']}, not unsupported_state")
    print("rnd32 guard: 3fc00001 -> 3fc00002 -> 3fc00001, save word 000014fc, MODE1 000014fc after; "
          "no-switch and settling-slot controls detected PASS")


def cmd_ops(a):
    global CONDS, V17
    if a.contract in ("16", "17"):
        CONDS = CONDS16
    V17 = a.contract == "17"
    gen, seed, count, pin = OPS[a.contract]
    raw = subprocess.run([sys.executable, "-I", "-B", str(Path(a.root) / "oracle" / gen), "--seed", str(seed),
                          "--count", str(count)], capture_output=True, check=True).stdout
    h = hashlib.sha256(raw).hexdigest()
    if h != pin:
        fail(f"oracle v{a.contract} ops hash {h} differs from the pin {pin}")
    d = json.loads(raw)
    pr = Probe(a.probe)
    bad, counts = 0, {}
    for n, row in enumerate(d["rows"]):
        counts[row["status"]] = counts.get(row["status"], 0) + 1
        e = check_row(pr, row)
        if e:
            bad += 1
            if bad <= 15:
                print(f"FAIL row {n} {row.get('tag')} {row['op']}: {e}\n  {json.dumps(row)[:300]}")
    pbad, unenc, pcounts = 0, [], {}
    for n, p in enumerate(d["programs"]):
        pcounts[p["tag"].split(":")[0]] = pcounts.get(p["tag"].split(":")[0], 0) + 1
        e = run_program(pr, p)
        if e == "unencodable":
            unenc.append(p["tag"])
            continue
        if e:
            pbad += 1
            if pbad <= 15:
                print(f"FAIL program {n} {p['tag']}: {e}")
    # Negative controls.
    urow = next(r for r in d["rows"] if r["status"] == "ok" and r["computed"] and (r.get("result") or {}).get("unknown"))
    c = json.loads(json.dumps(urow))
    c["result"]["unknown"] = c["result"]["unknown"] + [next(x for x in NAMES if x not in c["result"]["unknown"]
                                                            and not int(c["status_out"], 16) >> NAMES.index(x) & 1)]
    if check_row(pr, c) is None:
        fail("negative control: an extra unknown flag was not detected")
    lp = next(p for p in d["programs"] if p["status"] == "ok" and re.sub(r"^(v1[3-9]:)+", "", p["tag"]).startswith("obs") and "dot" in json.dumps(p["source"]))
    c = json.loads(json.dumps(lp))
    c["steps"] += 1
    if run_program(pr, c) is None:
        fail("negative control: a changed do_until step count was not detected")
    lp = next((p for p in d["programs"] if any(l["term"] != "always" for l in p["state_out"]["loop_stack"])), None)
    if lp is not None:
        c = json.loads(json.dumps(lp["state_out"]))
        l = next(l for l in c["loop_stack"] if l["term"] != "always")
        l["ending"] = not l["ending"]
        if run_program(pr, lp, override_out=c) is None:
            fail("negative control: a flipped loop `ending` was not detected")
    wbad = check_words(pr, d["words"]) if "words" in d else 0
    if V17 and a.lab_asm:
        rnd32_guard(pr, a.lab_asm)
    elif V17:
        fail("--contract 17 needs --lab-asm for the RND32 sequence guard")
    if "words" in d:
        print(f"words: {len(d['words'])} checked ({sum(w['decode'] == 'ok' for w in d['words'])} ok), {wbad} differ")
    if unenc:
        print(f"note: {len(unenc)} programs hold an instruction the encoder rejects (never reachable through step): "
              + ", ".join(sorted(set(unenc))[:12]))
    if bad or pbad or wbad:
        fail(f"ops: {bad} rows, {pbad} programs and {wbad} words differ")
    # v0.16: 24 carried from v15 plus 2 Z:do_until. v0.17 adds the K programs whose instruction has a field or
    # register error by design (K:order:*, K:safe_err: R17-1 error order), which no encoder can write.
    bound = 40 if V17 else 30
    if len(unenc) > bound:
        fail(f"too many unencodable programs ({len(unenc)} > {bound})")
    if V17:
        odd = sorted({t for t in unenc if t.startswith("K:") and not t.startswith(("K:order:", "K:safe_err"))})
        if odd:
            fail("unencodable v0.17 programs outside K:order / K:safe_err: " + ", ".join(odd))
    print("ops:", len(d["rows"]), "rows", json.dumps(counts), "|", len(d["programs"]) - len(unenc), "programs run",
          json.dumps(pcounts), f"unencodable {len(unenc)}", "PASS")


def cmd_asm(a):
    root = Path(a.root)
    rows = corpus_rows(root)
    fx = root / "research/g21k/fixtures/probe_ext_words.tsv"
    lines = [l.split("\t") for l in fx.read_text().splitlines() if l and not l.startswith("#")]
    hdr = lines[0]
    probe_rows = 0
    for f in lines[1:]:
        r = dict(zip(hdr, f))
        text, word = r.get("text"), r.get("word") or r.get("linked")
        if text and word and len(word) == 12:
            rows.append(("probe_ext_words.tsv", text, word))
            probe_rows += 1
    pr = Probe(a.probe)
    stats, errors, other, skipped = {}, [], [], 0
    for src, text, word in rows:
        if LABELLED.search(text) or "_out0" in text:
            skipped += 1
            continue
        r = pr.ask(f"asmdec {word} {text}").split()
        res = dict(zip(r[0::2], r[1::2]))
        s = stats.setdefault(src, [0, 0])
        if res["A"] == "ok":
            if res["W"] != word.lower() or res["D"] != "ok" or res["F"] != "eq":
                errors.append(f"{src}: {text!r} asm21k={word} lab-asm={res['W']} decode={res['D']} fields={res['F']}")
            s[0] += 1
        else:
            s[1] += 1
            if res["D"] == "ok":
                other.append(f"{src}: {text!r} ({word})")
    if probe_rows == 0:
        fail("no probe_ext fixture rows read")
    if errors:
        print("\n".join(errors[:25]))
        fail(f"asm: {len(errors)} disagreements")
    # Rejected texts whose asm21k word lab::v13 decodes: asm21k accepted the text outside the TR (or as a probe-only
    # P1 / short-loop form); the word is a valid encoding of some instruction. Printed for review, bounded.
    for o in other[:40]:
        print("note: rejected by lab-asm, word decodes:", o)
    print("asm:", json.dumps(stats), f"skipped_labelled={skipped}", f"rejected_but_decodable={len(other)}", "PASS")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("ops", "asm"))
    ap.add_argument("--root", required=True)
    ap.add_argument("--probe", required=True)
    ap.add_argument("--contract", choices=("13", "14", "15", "16", "17"), default="13")
    ap.add_argument("--lab-asm", help="lab-asm executable (--contract 17: the RND32 sequence guard)")
    a = ap.parse_args()
    (cmd_ops if a.cmd == "ops" else cmd_asm)(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
