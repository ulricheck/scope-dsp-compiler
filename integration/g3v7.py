#!/usr/bin/env python3
"""G3f integration driver for contract v0.7 (D-025). Coordinator-owned.

Three-way check as G3e: asm21k words vs lab::v7::decode, the pinned oracle (oracle/generate_v7.py) vs the
coordinator model below (built on g3v6..g3v3), all run through lab_machine v7 via lab_runner_v7. The v0.6, v0.5,
v0.4 and v0.3 suites are re-run on the v7 machine; older exec lines are widened to 16 fields.

Commands: selftest tsv asm loops ops kernels negative protocol
          v6-ops v6-branches v6-kernels v6-negative v5-ops v5-jumps v5-kernels v5-negative
          v4-ops v4-jumps v4-kernels v3-ops v3-cond v3-kernels
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import g3v3 as v3
import g3v4 as v4
import g3v5 as v5
import g3v6 as v6
from g3v3 import Fail, check, splitmix, parse_dump, diff_state, read_tsv, h5, h8

SEED = 21065
COUNT = 1024
ORACLE_V7_SHA256 = {"ops": "e56aa39358d49a83a3e68469fbffcedd07975179e060c1d5d05386d94ace4bd3",
                    "kernels": "d6e0ebe0072e39bf956a9828a7fb67154165ca2e8b3217bbbe228eba1d931486"}
STOP, ENTRY, RUN_LIMIT = 0x8192, 0x9000, 128
DO_OPS = ("do_lce", "do_lce_r")
OPS = v6.OPS + DO_OPS
BRANCH = v6.BRANCH
COMPUTE = v6.COMPUTE
LOOP_MAX, STACK_MAX = 6, v6.STACK_MAX


def blank(op: str) -> dict:
    e = v6.blank(op)
    e["count"] = 0
    return e


def exec_e(e: dict) -> str:
    return f"{v6.exec_e(e)} {e['count']:08x}"


def decode_fields(reply: str) -> tuple[str, dict]:
    t = reply.split()
    check(t[0] == "decode" and len(t) in (17, 18), f"bad decode reply {reply!r}")
    check("CONTRACT_VIOLATION" not in t, f"decoder contract violation: {reply!r}")
    if t[1] != "ok":
        return t[1], {}
    st, d = v6.decode_fields(" ".join(t[:16]))
    d["count"] = int(t[16], 16)
    return st, d


def parse_loops(dump: str) -> list[tuple[int, int]]:
    m = re.search(r" lstk=(\S+)", dump)
    check(m is not None, f"dump without lstk= field: {dump[:80]!r}")
    if m.group(1) == "-":
        return []
    return [(int(a, 16), int(b, 16)) for a, b in (x.split(":") for x in m.group(1).split(","))]


def loops_arg(ls) -> str:
    return "loops " + (",".join(f"{e:06x}:{n:08x}" for e, n in ls) or "-")


def stack_arg(stk) -> str:
    return "stack " + (",".join(f"{x:06x}" for x in stk) or "-")


# ----------------------------------------------------------------- DOMAIN_V7 model
def do_model(e: dict, S: dict):
    """(error, state) for execute() of do_lce/do_lce_r on S = {r, st, pc, pend, stk, loops}."""
    if e["count"] >= 1 << 16 or e["imm"] >= 1 << 24:
        return "unsupported", S
    if e["op"] == "do_lce_r" and e["rx"] > 15:
        return "bad_register", S
    if S["pend"][0]:
        return "bad_sequence", S
    n = e["count"] if e["op"] == "do_lce" else S["r"][e["rx"]]
    P = S["pc"]
    end = P + v5.s24(e["imm"])
    if not 1 <= n <= 0xFFFF or end <= P or end >= 1 << 24:
        return "unsupported_state", S
    if len(S["loops"]) >= LOOP_MAX or len(S["stk"]) >= STACK_MAX:
        return "unsupported_state", S
    if S["loops"]:
        e_out, b_out = S["loops"][-1][0], S["stk"][-1]
        if not (end <= e_out - 3 and b_out <= P <= e_out - 3):
            return "unsupported_state", S
    return "ok", dict(S, stk=S["stk"] + [P + 1], loops=S["loops"] + [(end, n)])


def exec_model(e: dict, S: dict):
    if e["op"] in DO_OPS:
        return do_model(e, S)
    check(e["op"] in BRANCH, f"internal: exec_model {e['op']}")
    if S["pend"][0]:
        return "bad_sequence", S
    if S["loops"]:
        return "unsupported_state", S
    err, W = v6.branch_model(e, {k: S[k] for k in ("r", "st", "pc", "pend", "stk")})
    return err, dict(W, loops=S["loops"])


def end_model(S: dict) -> dict:
    """pc/stacks after a non-branch instruction at S['pc'] executes (no pending slots)."""
    if S["loops"] and S["pc"] == S["loops"][-1][0]:
        end, rem = S["loops"][-1]
        if rem > 1:
            return dict(S, pc=S["stk"][-1], loops=S["loops"][:-1] + [(end, rem - 1)])
        return dict(S, pc=S["pc"] + 1, stk=S["stk"][:-1], loops=S["loops"][:-1])
    return dict(S, pc=S["pc"] + 1)


SLOTS = {
    "pow_loop": [("x", "in", 0xC100), ("g", "param", 0xC300), ("n", "param", 0xC302), ("out", "out", 0xC104)],
    "two_step": [("x", "in", 0xC100), ("a", "param", 0xC300), ("b", "param", 0xC302), ("out", "out", 0xC104)],
    "nest_acc": [("x", "in", 0xC100), ("g", "param", 0xC300), ("c", "param", 0xC302), ("m", "param", 0xC304),
                 ("out", "out", 0xC104)],
    "mf_loop": [("a", "in", 0xC100), ("s", "in", 0xC102), ("k", "param", 0xC300), ("d", "param", 0xC302),
                ("a_out", "out", 0xC104), ("s_out", "out", 0xC106)],
}


def kernel_model(name: str, v: dict, st: int):
    """(out, state, steps, status, branch, max_loops), None (unsupported_number) or "unsupported_state"."""
    k = v4.KM(st)
    br = None
    try:
        if name == "pow_loop":
            n = v["n"]
            if not 1 <= n <= 0xFFFF:
                return "unsupported_state"                     # the DO rejects the count (DOMAIN_V7 §2)
            check(n <= 8, f"internal: pow_loop n={n} outside the kernel input set")
            y = v["x"]
            for _ in range(n):
                y = k.f("mul_f32", y, v["g"])
            out, steps, depth, br = {"out": y}, 8 + n, 1, n
        elif name == "two_step":
            y = v["x"]
            for _ in range(3):
                y = k.f("add_f32", k.f("mul_f32", y, v["a"]), v["b"])
            out, steps, depth = {"out": y}, 14, 1
        elif name == "nest_acc":
            m = v["m"]
            acc, y = k.f("pass_f32", v["x"]), v["x"]
            if not 1 <= m <= 0xFFFF:
                return "unsupported_state"                     # inner DO, after F4 = PASS F0
            check(m <= 6, f"internal: nest_acc m={m} outside the kernel input set")
            for _ in range(2):
                for _ in range(m):
                    y = k.f("mul_f32", y, v["g"])
                y = k.f("add_f32", y, v["c"])
                acc = k.f("add_f32", acc, k.f("pass_f32", y))
            out, steps, depth, br = {"out": acc}, 2 * m + 18, 2, m
        elif name == "mf_loop":
            a, s, d = v["a"], v["s"], v["d"]
            for _ in range(4):
                r = k.mf("mf_mul_add", a, v["k"], s, d)
                s = r["a"]
                a = k.f("pass_f32", r["m"])
                d = k.f("sub_f32", d, v["k"])
            out, steps, depth = {"a_out": a, "s_out": s}, 22, 1
        else:
            raise Fail(f"unknown kernel {name}")
    except v4.Rej:
        return None
    return out, {}, steps, k.st, br, depth


# ----------------------------------------------------------------- text
OFF = r"(-?0x[0-9A-Fa-f]+|-?\d+)"
DO_RX = re.compile(rf"^LCNTR = (-?0x[0-9A-Fa-f]+|-?\d+|[A-Z]+\d*), DO (\(PC, ?(?:{OFF}|[A-Za-z_]\w*)\)|"
                   rf"0x[0-9A-Fa-f]+|[A-Za-z_]\w*) UNTIL (NOT )?LCE;$")


def text_expect(text: str, wrap: bool = False):
    """Expected v0.7 logical instruction (imm None = label resolved by the assembler), or None if outside v0.7.

    wrap=True models asm21k quirks seen by the g21k lane (ec41ab9) on accepted probe rows: UNTIL NOT LCE encodes
    as LCE; counts are truncated to 16 bits; LCNTR = R16 is a symbol, i.e. an immediate 0; Fk is the Rk ureg code;
    an absolute numeric end address is stored raw in RELADDR; 24-bit offsets wrap."""
    t = text.strip()
    m = DO_RX.match(t)
    if m:
        src, end = m.group(1), m.group(2)
        if m.group(4) and not wrap:
            return None                                 # UNTIL NOT LCE: not a v0.7 text form
        reg = re.fullmatch(r"([RF])(\d+)", src)
        if reg and int(reg.group(2)) <= 15 and (reg.group(1) == "R" or wrap):
            e = blank("do_lce_r")
            e["rx"] = int(reg.group(2))
        elif reg and wrap:
            e = blank("do_lce")                         # asm21k: R16 is an undefined symbol -> 0
        elif re.fullmatch(r"-?0x[0-9A-Fa-f]+|-?\d+", src):
            n = int(src, 0)
            if not 0 <= n < 1 << 16 and not wrap:
                return None
            e = blank("do_lce")
            e["count"] = n & 0xFFFF
        else:
            return None                                 # other universal registers: outside v0.7
        if m.group(3) is not None:
            n = int(m.group(3), 0)
            if not -(1 << 23) <= n < 1 << 23 and not wrap:
                return None
            e["imm"] = n & 0xFFFFFF
        elif end.startswith("0x"):
            if not wrap:
                return None                             # absolute numeric end: TR says relative, asm21k stores raw
            e["imm"] = int(end, 16) & 0xFFFFFF
        else:
            e["imm"] = None
        return e
    if re.match(r"^(LCNTR\b|DO\b)", t):
        return None                                     # Type 13, NOT LCE, LCNTR alone: outside v0.7
    e6 = v6.text_expect(t, wrap=wrap)
    if e6 is None:
        return None
    e = blank(e6["op"])
    e.update(e6)
    return e


def parse_cases_v7(path: Path) -> list[dict]:
    """cases_v7.tsv = cases_v6 columns + count (hex8)."""
    raw = path.read_text()
    lines = raw[:-1].split("\n")
    hdr = lines[0].split("\t")
    base6 = "word status op cond rn rx ry ireg imm delayed ra rs rxa rya cop else".split()
    check(hdr == base6 + ["count", "comment"], f"{path}: header {lines[0]!r}")
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="g3v7-")) / "cases_v6view.tsv"
    rows6_text = "\t".join(base6 + ["comment"]) + "\n"
    counts = {}
    for n, line in enumerate(lines[1:], 2):
        f = line.split("\t")
        check(len(f) == len(hdr), f"{path}:{n}: {len(hdr)} fields expected")
        counts[f[0]] = f[16]
        op = f[2]
        if op in DO_OPS:                                # parse DO rows here; hand the rest to the v6 parser
            continue
        rows6_text += "\t".join(f[:16] + [f[17]]) + "\n"
    try:
        tmp.write_text(rows6_text)
        rows = v6.parse_cases_v6(tmp)
    finally:
        tmp.unlink(missing_ok=True)
        tmp.parent.rmdir()
    for r in rows:
        c = counts[r["word"]]
        if r["status"] == "ok":
            check(c in ("-", "00000000"), f"{path}: count on non-DO row {r['word']}")
            r["exp"]["count"] = 0
            r["exp"] = dict(blank(r["exp"]["op"]), **r["exp"])
    for n, line in enumerate(lines[1:], 2):
        f = line.split("\t")
        if f[2] not in DO_OPS:
            continue
        check(f[1] == "ok", f"{path}:{n}: DO row must be ok")
        e = blank(f[2])
        check(f[3] == "always", f"{path}:{n}: DO has no condition")
        e["imm"] = int(f[8], 16)
        e["count"] = 0 if f[16] == "-" else int(f[16], 16)
        check(e["imm"] < 1 << 24 and e["count"] < 1 << 16, f"{path}:{n}: DO fields")
        if f[2] == "do_lce_r":
            e["rx"] = int(f[5])
            check(e["rx"] <= 15 and e["count"] == 0, f"{path}:{n}: do_lce_r fields")
        for k, val in zip(base6[4:], f[4:16]):
            if k not in ("imm", "rx") and val not in ("-", "0", "nop", "00000000"):
                raise Fail(f"{path}:{n}: unexpected field {k}={val} on a DO row")
        rows.append(dict(line=n, word=f[0], status="ok", exp=e))
    return rows


def v7_kernels(root: Path) -> dict:
    ks: dict = {}
    for r in read_tsv(root / "research/g21k/fixtures/v7_words.tsv", v4.V4W_HDR):
        ks.setdefault(r["kernel"], []).append(dict(addr=int(r["pm_addr"], 16), word=r["linked_word"], text=r["text"]))
    check(set(ks) == set(SLOTS), f"v7 kernels {sorted(ks)} != model {sorted(SLOTS)}")
    for name, ws in ks.items():
        check([w["addr"] for w in ws] == list(range(ENTRY, ENTRY + len(ws))), f"{name}: PM not contiguous")
        for w in ws:
            check(re.fullmatch(r"[0-9a-f]{12}", w["word"]) is not None, f"{name}: word {w['word']!r}")
            check(text_expect(w["text"]) is not None, f"{name}: listing line outside v0.7: {w['text']!r}")
    return ks


def dests(words: list[dict]) -> set:
    return v6.dests([w for w in words if text_expect(w["text"])["op"] not in DO_OPS])


# ----------------------------------------------------------------- context / oracle
class Runner(v3.Runner):
    pass


class Ctx:
    def __init__(self, a):
        self.a = a
        self.root, self.work = Path(a.root), Path(a.work)
        self.work.mkdir(parents=True, exist_ok=True)
        self.runner = Runner(a.runner)
        self.summary: dict = {}

    def oracle(self, mode: str) -> dict:
        p = subprocess.run([sys.executable, "-I", "-B", str(self.root / "oracle/generate_v7.py"), "--seed",
                            str(SEED), "--count", str(COUNT), "--mode", mode], capture_output=True, timeout=1800)
        check(p.returncode == 0, f"oracle v7 {mode} failed: {p.stderr[:300]!r}")
        (self.work / f"oracle-v7-{mode}.json").write_bytes(p.stdout)
        digest = hashlib.sha256(p.stdout).hexdigest()
        pin = ORACLE_V7_SHA256[mode]
        check(pin is not None, f"oracle v7 {mode} hash not pinned yet (got {digest})")
        check(digest == pin, f"oracle v7 {mode} sha256 {digest} != pinned {pin}")
        doc = json.loads(p.stdout)
        check(doc.get("schema") == {"ops": "lab.v7ops.v1", "kernels": "lab.v7kernels.v1"}[mode], "oracle schema")
        return doc


def oracle_kernels(ctx: Ctx) -> list[dict]:
    rows, per, branches = [], {}, {}
    for k, r in enumerate(ctx.oracle("kernels")["rows"]):
        name = r["kernel"]
        check(name in SLOTS, f"kernel row {k}: {name!r}")
        check(set(r["inputs"]) == {s for s, kind, _ in SLOTS[name] if kind != "out"}, f"kernel row {k}: inputs")
        inputs = {s: h8(v) for s, v in r["inputs"].items()}
        res = {si: kernel_model(name, inputs, si) for si in (0, 0x7FFFF)}
        c = per.setdefault(name, [0, 0])
        if r["out"] is None:
            err = r.get("error")
            check(err in ("unsupported_number", "unsupported_state") and r["steps"] is None, f"kernel row {k}: format")
            mine = "unsupported_number" if res[0] is None else res[0]
            check(mine == err and res[0x7FFFF] == res[0], f"kernel row {k} {r}: model gives {res[0]}")
            c[1] += 1
            rows.append(dict(kernel=name, inputs=inputs, res=None, err=err))
            continue
        out = {s: h8(v) for s, v in r["out"].items()}
        state = {s: h8(v) for s, v in r["state"].items()}
        for si, key in ((0, "status_out_00000"), (0x7FFFF, "status_out_7ffff")):
            check(res[si] is not None and res[si][:4] == (out, state, r["steps"], h5(r[key])),
                  f"kernel row {k} {name} init {si:05x}: model {res[si]} != oracle {r}")
        check(r["max_loops"] == res[0][5], f"kernel row {k} {name}: max_loops {r['max_loops']} != {res[0][5]}")
        check(r["max_depth"] == res[0][5], f"kernel row {k} {name}: max_depth {r['max_depth']} (DO pushes only)")
        c[0] += 1
        b = res[0][4]
        if b is not None:
            branches.setdefault(name, {}).setdefault(str(b), 0)
            branches[name][str(b)] += 1
        rows.append(dict(kernel=name, inputs=inputs, res=res))
    check(set(per) == set(SLOTS), "oracle kernels: missing kernels")
    for name, (ok, rej) in per.items():
        check(ok >= 64, f"oracle kernels: {name} has only {ok} in-domain rows")
    check(set(branches.get("pow_loop", {})) == {str(n) for n in range(1, 9)}, "oracle kernels: pow_loop n coverage")
    check(set(branches.get("nest_acc", {})) == {str(n) for n in range(1, 7)}, "oracle kernels: nest_acc m coverage")
    ctx.summary["oracle_kernel_rows"] = {n: v for n, v in sorted(per.items())}
    ctx.summary["oracle_kernel_branches"] = branches
    return rows


# ----------------------------------------------------------------- commands
def cmd_tsv(ctx: Ctx) -> None:
    rows = parse_cases_v7(ctx.root / "decoder/cases_v7.tsv")
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    ops = set()
    for r, rep in zip(rows, out):
        st, got = decode_fields(rep)
        check(st == r["status"], f"cases_v7.tsv:{r['line']} {r['word']}: decoder {st}, TSV {r['status']}")
        if st == "ok":
            check(got == r["exp"], f"cases_v7.tsv:{r['line']} {r['word']}: decoder {got} != TSV {r['exp']}")
            ops.add(r["exp"]["op"])
    check(ops == set(OPS), f"cases_v7.tsv lacks positive rows for {sorted(set(OPS) - ops)}")
    ctx.summary.update(cases_v7_rows=len(rows), cases_v7_ok=sum(r["status"] == "ok" for r in rows))


def cmd_asm(ctx: Ctx) -> None:
    rows = []
    for tag, ks in (("v7", v7_kernels(ctx.root)), ("v6", v6.v6_kernels(ctx.root)), ("v5", v5.v5_kernels(ctx.root)),
                    ("v4", v4.v4_kernels(ctx.root)), ("a8", v3.a8_kernels(ctx.root))):
        for name, ws in ks.items():
            rows += [dict(text=w["text"], word=w["word"], where=f"{tag}:{name}@{w['addr']:06x}") for w in ws]
    fx = ctx.root / "research/g21k/fixtures"
    for f in ("asm21k_words.tsv", "asm21k_words_v4.tsv"):
        for r in read_tsv(fx / f, ["source", "line", "text", "word"]):
            rows.append(dict(text=r["text"], word=r["word"], where=f"{r['source']}:{r['line']}"))
    for f in ("asm21k_linked_v5.tsv", "asm21k_linked_v6.tsv", "asm21k_linked_v7.tsv"):
        for r in read_tsv(fx / f, ["source", "line", "pm_addr", "text", "word"]):
            rows.append(dict(text=r["text"], word=r["word"], where=f"{r['source']}:{r['line']}@{r['pm_addr']}"))
    rej_hdr = ["expect", "got", "match", "word", "tr_word", "tr_verdict", "text", "message", "reason"]
    for f in ("asm21k_reject_v4.tsv", "asm21k_reject_v5.tsv", "asm21k_reject_v6.tsv", "asm21k_reject_v7.tsv"):
        for r in read_tsv(fx / f, rej_hdr):
            if r["got"] == "accept":
                rows.append(dict(text=r["text"], word=r["word"], where=f"{f}:{r['text']}", wrap=True))
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    pos = neg = 0
    newf: dict = {}
    bump = lambda k: newf.__setitem__(k, newf.get(k, 0) + 1)
    for r, rep in zip(rows, out):
        st, got = decode_fields(rep)
        e = text_expect(r["text"], wrap=r.get("wrap", False))
        where = f"{r['where']} {r['text']!r} {r['word']} -> {rep!r}"
        if e is None:
            check(st != "ok", f"v7 decoder accepts a word outside v0.7: {where}")
            neg += 1
            continue
        check(st == "ok", f"v7 decoder rejects an in-subset asm21k word: {where}")
        for k, val in e.items():
            check(val is None or got[k] == val, f"field {k}={got[k]} expected {val}: {where}")
        pos += 1
        if e["op"] == "do_lce_r":
            bump(f"do_lce_r_R{e['rx']}")
        elif e["op"] == "do_lce":
            bump("do_lce")
            if e["imm"] is not None and e["imm"] & 0x800000:
                bump("do_negative_end")
    for k in range(16):
        check(newf.get(f"do_lce_r_R{k}", 0) >= 1, f"asm: no asm21k word for LCNTR = R{k}")
    check(newf.get("do_lce", 0) >= 8, "asm: too few immediate DO words")
    ctx.summary.update(asm_rows=len(rows), asm_agree_ok=pos, asm_agree_rejected=neg, asm_new_forms=dict(sorted(newf.items())))


def _state_lines(S: dict) -> list[str]:
    return (["reset"] + [f"reg r {n} {v:08x}" for n, v in enumerate(S["r"])] +
            [f"status {S['st']:05x}", f"pc {S['pc']:06x}", f"pending {S['pend'][0]} {S['pend'][1]:06x}",
             stack_arg(S["stk"]), loops_arg(S["loops"])])


def _check_state(where: str, dump: str, W: dict) -> None:
    got = parse_dump(dump)
    for key in ("r", "st", "pc", "pend"):
        check(got[key] == W[key], f"{where}: {key} {got[key]} != {W[key]}")
    check(v6.parse_stack(dump) == W["stk"], f"{where}: stack {v6.parse_stack(dump)} != {W['stk']}")
    check(parse_loops(dump) == W["loops"], f"{where}: loops {parse_loops(dump)} != {W['loops']}")


def _rand_loop_state(g, rnd):
    """A consistent active-loop state: depth d, PC stack top entries = loop tops."""
    d = [0, 0, 1, 2, 5, 6][rnd(6)]
    tops, loops = [], []
    lo, hi = 0x9000, 0x9400
    for _ in range(d):
        b = lo + 1 + rnd(4)
        e = hi - rnd(4)
        if e - 3 < b + 1:
            break
        tops.append(b)
        loops.append((e, 1 + rnd(5) if rnd(4) else 1))
        lo, hi = b, e - 3
    extra = [rnd(1 << 24) for _ in range(rnd(3))] if not loops else []
    return extra + tops, loops, (lo, hi)


def cmd_loops(ctx: Ctx) -> None:
    """execute() of DO (and branches inside loops) against do_model, and loop-end stepping against end_model."""
    g = splitmix(SEED * 41)
    rnd = lambda n: next(g) % n
    L, meta, seen = [], [], set()
    for trial in range(1500):
        stk, loops, (lo, hi) = _rand_loop_state(g, rnd)
        if rnd(8) == 0:
            stk = stk + [rnd(1 << 24) for _ in range(STACK_MAX - len(stk) - rnd(2))] if not loops else stk
        regs = [[0, 1, 2, 3, 0xFFFF, 0x10000, 0xFFFFFFFF][rnd(7)] if rnd(2) else next(g) & 0xFFFFFFFF
                for _ in range(16)]
        P = [lo, lo + 1, hi - 4, hi - 3, hi - 2, rnd(1 << 24), 0xFFFFFE, 0][rnd(8)]
        e = blank(DO_OPS[rnd(2)])
        if e["op"] == "do_lce":
            e["count"] = [0, 1, 2, 3, 0xFFFF, rnd(1 << 16)][rnd(6)]
        else:
            e["rx"] = rnd(16)
        if loops and rnd(2):
            want_end = loops[-1][0] - [2, 3, 4, 10][rnd(4)]
            e["imm"] = (want_end - P) & 0xFFFFFF
        else:
            e["imm"] = [0, 1, 2, 3, 0xFFFFFF, 0x7FFFFF, 0x800000, rnd(1 << 24)][rnd(8)]
        pend = (2, 0x8192) if rnd(12) == 0 else (0, 0x8192)
        S = dict(r=regs, st=0, pc=P, pend=pend, stk=stk, loops=loops)
        if rnd(6) == 0:                                  # a branch while loops may be active
            e = v6.blank(["jump", "jump_pc6", "call", "rts"][rnd(4)])
            e.update(imm={"jump": 0x10, "call": 0x10, "jump_pc6": 1, "rts": 0}[e["op"]], count=0)
        L += _state_lines(S) + [exec_e(e), "dump"]
        meta.append(("exec", len(L) - 2, e, S))
    # loop-end stepping: a NOP at pc, with pc at / not at the innermost end
    for trial in range(400):
        stk, loops, _ = _rand_loop_state(g, rnd)
        if not loops:
            continue
        pc = loops[-1][0] if rnd(4) else loops[-1][0] - 1 - rnd(2)
        S = dict(r=[0] * 16, st=0, pc=pc, pend=(0, 0x8192), stk=stk, loops=loops)
        L += _state_lines(S) + [f"pm {pc:06x} 000000000000", "step", "dump"]
        meta.append(("step", len(L) - 2, None, S))
    out = ctx.runner.run(L)
    for kind, idx, e, S in meta:
        if kind == "exec":
            err, W = exec_model(e, S)
            where = f"loops {exec_e(e)} pc={S['pc']:06x} loops={S['loops']} stk={S['stk'][-3:]}"
            check(out[idx] == f"exec {err}", f"{where}: {out[idx]} != exec {err}")
            _check_state(where, out[idx + 1], W)
            seen.add((e["op"], err, len(S["loops"])))
        else:
            W = end_model(S)
            where = f"loop step pc={S['pc']:06x} loops={S['loops']}"
            check(out[idx] == "step ok", f"{where}: {out[idx]}")
            _check_state(where, out[idx + 1], W)
            seen.add(("step", "back" if W["pc"] == S["stk"][-1] and S["pc"] == S["loops"][-1][0] else
                      ("exit" if len(W["loops"]) < len(S["loops"]) else "next"), 0))
    for op in DO_OPS:
        for err in ("ok", "unsupported_state", "bad_sequence"):
            check(any(s[0] == op and s[1] == err for s in seen), f"loops: {op} {err} coverage")
        check(any(s[0] == op and s[1] == "ok" and s[2] >= 1 for s in seen), f"loops: {op} nested ok coverage")
    for k in ("back", "exit", "next"):
        check(("step", k, 0) in seen, f"loops: loop-end step {k} coverage")
    check(any(s[0] in BRANCH and s[1] == "unsupported_state" and s[2] >= 1 for s in seen), "loops: branch in loop")
    ctx.summary.update(loop_execs=sum(m[0] == "exec" for m in meta), loop_steps=sum(m[0] == "step" for m in meta),
                       loop_outcomes=len(seen))


def oracle_ops(ctx: Ctx) -> list:
    """lab.v7ops.v1 rows (oracle bb95d5d, ORACLE.md) checked against do_model / end_model."""
    cases, per = [], {}
    g = splitmix(SEED * 43)
    for k, r in enumerate(ctx.oracle("ops")["rows"]):
        op = r["op"]
        check(op in DO_OPS + ("step_end",), f"op row {k}: {op!r}")
        regs = [next(g) & 0xFFFFFFFF for _ in range(16)]
        for name, val in r["in"].items():
            regs[int(name[1:])] = h8(val)
        S = dict(r=regs, st=0, pc=h8(r["pc"]), pend=(int(r["slots_in"]), 0x8192),
                 stk=[int(x, 16) for x in r["stack_in"]],
                 loops=[(int(x["end"], 16), h8(x["remaining"])) for x in r["loops_in"]])
        if op == "step_end":
            check(S["loops"] and S["pc"] == S["loops"][-1][0] and not S["pend"][0], f"op row {k}: step_end state")
            W = end_model(S)
            err = "ok" if W["pc"] < 1 << 24 else "bad_address"     # DOMAIN_V7 §3 address bound
            check(r["status"] == "ok", f"op row {k}: step_end status {r['status']}")
            e = None
        else:
            e = blank(op)
            e.update(imm=h8(r["imm"]), count=h8(r["count"]), rx=int(r["rx"]))
            err, W = do_model(e, S)
            check(r["status"] == err, f"op row {k} {exec_e(e)} pc={S['pc']:06x}: oracle {r['status']} != model {err}")
        where = f"op row {k} {op} pc={S['pc']:06x}"
        if r["status"] == "ok":
            check([int(x, 16) for x in r["stack_out"]] == W["stk"], f"{where}: stack_out")
            check([(int(x["end"], 16), h8(x["remaining"])) for x in r["loops_out"]] == W["loops"], f"{where}: loops_out")
            want_next = W["pc"] if op == "step_end" else S["pc"] + 1
            check(h8(r["next"]["pc"]) == want_next and r["next"]["slots"] == 0, f"{where}: next {r['next']}")
        else:
            check(all(r[x] is None for x in ("stack_out", "loops_out", "next")), f"{where}: error row format")
        per[f"{op}/{r['status']}"] = per.get(f"{op}/{r['status']}", 0) + 1
        cases.append((op, e, S, err, W))
    for op in DO_OPS:
        for st in ("ok", "unsupported", "bad_sequence", "unsupported_state"):
            check(per.get(f"{op}/{st}", 0) >= 4, f"oracle ops: {op}/{st} only {per.get(f'{op}/{st}', 0)}")
    check(per.get("step_end/ok", 0) >= 16, "oracle ops: step_end rows")
    ctx.summary["oracle_ops"] = dict(sorted(per.items()))
    return cases


def cmd_ops(ctx: Ctx) -> None:
    cases = oracle_ops(ctx)
    L, meta = [], []
    for op, e, S, err, W in cases:
        L += _state_lines(S)
        if op == "step_end":
            L += [f"pm {S['pc']:06x} 000000000000", "step", "dump"]
        else:
            L += [exec_e(e), "dump"]
        meta.append((len(L) - 2, op, e, S, err, W))
    out = ctx.runner.run(L)
    bounds = 0
    for idx, op, e, S, err, W in meta:
        where = f"ops {op if e is None else exec_e(e)} pc={S['pc']:06x} loops={S['loops']}"
        if op == "step_end":
            check(out[idx] == f"step {err}", f"{where}: {out[idx]} != step {err}")
            if err != "ok":
                W, bounds = S, bounds + 1
        else:
            check(out[idx] == f"exec {err}", f"{where}: {out[idx]} != exec {err}")
        _check_state(where, out[idx + 1], W)
    ctx.summary.update(ops_execs=len(meta), ops_step_address_bound=bounds)


def cmd_kernels(ctx: Ctx) -> None:
    ks = v7_kernels(ctx.root)
    rows = oracle_kernels(ctx)
    L, meta = [], []
    for k, r in enumerate(rows):
        words = ks[r["kernel"]]
        for i7 in (0, 1):
            for si in (0, 0x7FFFF):
                lines, init = v4.kernel_lines(r["kernel"], words, r["inputs"], i7, si, SEED * 3000 + k * 4 + i7 * 2 + (si & 1),
                                              slots=SLOTS[r["kernel"]])
                L += lines + [f"run 008192 {RUN_LIMIT}", "dump"]
                meta.append((len(L) - 2, k, r, i7, si, init, lines))
    out = ctx.runner.run(L)
    redo, okc, rejc = [], 0, 0
    for idx, k, r, i7, si, init, lines in meta:
        name, words = r["kernel"], ks[r["kernel"]]
        where = f"kernel {name} row {k} i7={i7} init={si:05x}"
        got = parse_dump(out[idx + 1])
        if r["res"] is None:
            t = out[idx].split()
            check(t[:2] == ["run", r["err"]], f"{where}: {out[idx]} (want {r['err']})")
            steps, pc = int(t[2]), int(t[3], 16)
            fw = [w for w in words if w["addr"] == pc]
            e = text_expect(fw[0]["text"]) if len(fw) == 1 else None
            want_ops = COMPUTE if r["err"] == "unsupported_number" else set(DO_OPS)
            check(e is not None and e["op"] in want_ops, f"{where}: failing pc {pc:06x}")
            redo.append((lines + [f"run 008192 {steps}", "dump"], out[idx + 1], where))
            rejc += 1
            continue
        o, state, steps, st, _, _ = r["res"][si]
        check(out[idx] == f"run ok {steps} 008192", f"{where}: {out[idx]} (want {steps} steps)")
        diff_state(where, got, v4.expected_after(name, init, i7, o, state, st, slots=SLOTS[name]), skip_r=dests(words))
        check(v6.parse_stack(out[idx + 1]) == [] and parse_loops(out[idx + 1]) == [], f"{where}: stacks not empty")
        okc += 1
    if redo:
        out2 = ctx.runner.run([x for lines, _, _ in redo for x in lines])
        pos = 0
        for lines, dump, where in redo:
            pos += len(lines)
            check(out2[pos - 2].startswith("run step_limit "), f"{where}: replay {out2[pos - 2]}")
            check(out2[pos - 1] == dump, f"{where}: state after rejection != state before failing step")
    ctx.summary.update(kernel_runs_ok=okc, kernel_runs_rejected=rejc)


def cmd_negative(ctx: Ctx) -> None:
    ks = v7_kernels(ctx.root)
    L, meta = [], []
    one, half, two = v4.ONE, 0x3F000000, 0x40000000
    mf = ks["mf_loop"]
    inp = {"a": half, "s": one, "k": half, "d": 0x3F400000}   # d = 0.75 never hits 0

    def run(name, inputs, seed, *, replace=None, extra=()):
        lines, _ = v4.kernel_lines(name, ks[name], inputs, 0, 0, seed, replace=replace, slots=SLOTS[name])
        return lines + list(extra) + [f"run 008192 {RUN_LIMIT}", "dump"]

    do = [w for w in mf if w["text"].startswith("LCNTR")][0]
    ret = [w for w in mf if w["text"].startswith("JUMP (PC, ret_sync)")][0]
    # 1. a branch inside an active loop body
    L += run("mf_loop", inp, SEED + 1, replace={do["addr"] + 2: ret["word"]})
    meta.append(("branch_in_loop", len(L) - 2, do["addr"] + 2, 6))
    # 2. a DO in a delay slot
    L += run("mf_loop", inp, SEED + 2, replace={ret["addr"] + 1: do["word"]})
    meta.append(("do_in_slot", len(L) - 2, ret["addr"] + 1))
    # 3. pow_loop with n = 0 and n = 0x10000: the DO is rejected
    pw = ks["pow_loop"]
    pdo = [w for w in pw if w["text"].startswith("LCNTR")][0]
    for n in (0, 0x10000, 0xFFFFFFFF):
        L += run("pow_loop", {"x": half, "g": two, "n": n}, SEED + 3)
        meta.append(("bad_count", len(L) - 2, pdo["addr"]))
    # 4. a seventh loop
    six = [(0x9400 - 4 * k, 2) for k in range(6)]
    L += ["reset", stack_arg([0x9001 + k for k in range(6)]), loops_arg(six), "pc 009010",
          exec_e(dict(blank("do_lce"), count=1, imm=1)), "dump"]
    meta.append(("seventh", len(L) - 2))
    # 5. execute() field checks
    for e, want in ((dict(blank("do_lce"), count=1 << 16, imm=1), "unsupported"),
                    (dict(blank("do_lce"), count=1, imm=1 << 24), "unsupported"),
                    (dict(blank("do_lce_r"), rx=16, imm=1), "bad_register"),
                    (dict(blank("do_lce"), cond="eq", count=1, imm=1), "unsupported"),
                    (dict(blank("do_lce"), count=1, imm=1, delayed=1), "unsupported"),
                    (dict(blank("add_f32"), rn=1, rx=2, ry=3, count=5), "unsupported")):
        L += ["reset", "pc 009000", stack_arg([0x123]), exec_e(e), "dump"]
        meta.append(("field", len(L) - 2, want, e))
    out = ctx.runner.run(L)
    for m in meta:
        kind, idx = m[0], m[1]
        t, dump = out[idx].split(), out[idx + 1]
        if kind == "branch_in_loop":
            check(t[:4] == ["run", "unsupported_state", str(m[3]), f"{m[2]:06x}"], f"negative branch in loop: {out[idx]}")
            check(len(parse_loops(dump)) == 1, "negative branch in loop: loop stack changed")
        elif kind == "do_in_slot":
            check(t[1] == "bad_sequence" and int(t[3], 16) == m[2], f"negative DO in delay slot: {out[idx]}")
        elif kind == "bad_count":
            check(t[:4] == ["run", "unsupported_state", "3", f"{m[2]:06x}"], f"negative DO count: {out[idx]}")
            check(parse_loops(dump) == [] and v6.parse_stack(dump) == [], "negative DO count: stacks changed")
        elif kind == "seventh":
            check(out[idx] == "exec unsupported_state", f"negative seventh loop: {out[idx]}")
        else:
            check(out[idx] == f"exec {m[2]}", f"negative field check {exec_e(m[3])}: {out[idx]} != exec {m[2]}")
            check(v6.parse_stack(dump) == [0x123] and parse_loops(dump) == [], "negative field check: state")
    ctx.summary["negative_scenarios"] = len(meta)


def cmd_protocol(ctx: Ctx) -> None:
    ex = "exec do_lce always 0 0 0 0 00000001 0 0 0 0 0 nop 0"
    bad = [ex, ex + " 1234567890", ex + " zz", "loops 12", "loops 12:", "loops 1234567:1", "loops", "decode XYZ", "frob"]
    for b in bad:
        out = ctx.runner.run([b], expect_rc=3)
        check(out[0].startswith("error "), f"runner accepted {b!r}: {out[0]!r}")
    out = ctx.runner.run(["reset", "loops 009010:00000003,abcdef:ffffffff", "dump", "loops -", "dump"])
    check(parse_loops(out[2]) == [(0x9010, 3), (0xABCDEF, 0xFFFFFFFF)] and parse_loops(out[4]) == [], f"loops: {out}")
    ctx.summary["protocol_rejects"] = len(bad)


_orig_run = v3.Runner.run


def _run7(self, lines, expect_rc=0):
    conv = []
    for l in lines:
        if l.startswith("exec "):
            n = len(l.split())
            if n == 13:
                l, n = l + " nop 0", 15
            if n == 15:
                l += " 00000000"
        conv.append(l)
    return _orig_run(self, conv, expect_rc)


def cmd_regress(ctx: Ctx, ver: str, which: str) -> None:
    v3.Runner.run = _run7                             # this process only: older harnesses on the v7 runner
    v6._base_run = _run7                              # g3v6's own 13->15 widening chains into this one
    a = argparse.Namespace(runner=ctx.a.runner, root=ctx.a.root, work=str(ctx.work / ver))
    c6 = v6.Ctx(a)
    if ver == "v6":
        getattr(v6, f"cmd_{which}")(c6)
    else:
        v6.cmd_regress(c6, ver, which)
    ctx.summary.update({f"{ver}_{k}": v for k, v in c6.summary.items()})


def cmd_selftest(_a) -> None:
    eq = lambda a, b, m: check(a == b, f"selftest {m}: {a!r} != {b!r}")
    one, two, half = 0x3F800000, 0x40000000, 0x3F000000
    S = lambda **k: dict(dict(r=[0] * 16, st=0, pc=0x9000, pend=(0, 0x8192), stk=[], loops=[]), **k)
    err, W = do_model(dict(blank("do_lce"), count=3, imm=4), S())
    eq((err, W["stk"], W["loops"], W["pc"]), ("ok", [0x9001], [(0x9004, 3)], 0x9000), "DO pushes b and (e, n)")
    eq(do_model(dict(blank("do_lce"), count=0, imm=4), S())[0], "unsupported_state", "count 0")
    eq(do_model(dict(blank("do_lce"), count=1, imm=0), S())[0], "unsupported_state", "e = P")
    eq(do_model(dict(blank("do_lce"), count=1, imm=0xFFFFFF), S())[0], "unsupported_state", "e < P")
    eq(do_model(dict(blank("do_lce"), count=1, imm=1), S(pend=(1, 5)))[0], "bad_sequence", "DO in slot")
    r = [0] * 16
    r[3] = 0x10000
    eq(do_model(dict(blank("do_lce_r"), rx=3, imm=1), S(r=r))[0], "unsupported_state", "R count > 16 bits")
    r[3] = 7
    eq(do_model(dict(blank("do_lce_r"), rx=3, imm=1), S(r=r))[1]["loops"], [(0x9001, 7)], "R count")
    outer = dict(stk=[0x9000], loops=[(0x9010, 2)])
    eq(do_model(dict(blank("do_lce"), count=1, imm=0xD), S(**outer))[0], "ok", "inner e = e_out - 3")
    eq(do_model(dict(blank("do_lce"), count=1, imm=0xE), S(**outer))[0], "unsupported_state", "inner e = e_out - 2")
    eq(do_model(dict(blank("do_lce"), count=1, imm=1), S(pc=0x8FFF, **outer))[0], "unsupported_state", "P < b_out")
    eq(do_model(dict(blank("do_lce"), count=1, imm=1), S(pc=0x900E, **outer))[0], "unsupported_state", "P = e_out - 2")
    six = dict(stk=[0x9000 + k for k in range(6)], loops=[(0x9400 - 4 * k, 2) for k in range(6)])
    eq(do_model(dict(blank("do_lce"), count=1, imm=1), S(pc=0x9010, **six))[0], "unsupported_state", "seventh loop")
    eq(do_model(dict(blank("do_lce"), count=1, imm=1), S(stk=[0] * 28))[0], "unsupported_state", "pc stack 28")
    eq(exec_model(dict(v6.blank("jump"), imm=5, count=0), S(**outer))[0], "unsupported_state", "branch in loop")
    eq(exec_model(dict(v6.blank("jump"), imm=5, count=0), S(pend=(1, 3), **outer))[0], "bad_sequence", "slot first")
    W = end_model(S(pc=0x9010, **outer))
    eq((W["pc"], W["loops"], W["stk"]), (0x9000, [(0x9010, 1)], [0x9000]), "loop back")
    W = end_model(S(pc=0x9010, stk=[0x9000], loops=[(0x9010, 1)]))
    eq((W["pc"], W["loops"], W["stk"]), (0x9011, [], []), "loop exit")
    eq(end_model(S(pc=0x900F, **outer))["pc"], 0x9010, "not at end")
    # text
    eq(text_expect("LCNTR = R2, DO pow_loop_end UNTIL LCE;"), dict(blank("do_lce_r"), rx=2, imm=None), "text R")
    eq(text_expect("LCNTR = 4, DO (PC, 3) UNTIL LCE;"), dict(blank("do_lce"), count=4, imm=3), "text imm pc")
    eq(text_expect("LCNTR = 0x10000, DO (PC, 3) UNTIL LCE;"), None, "count 17 bits")
    eq(text_expect("LCNTR = I0, DO (PC, 3) UNTIL LCE;"), None, "other ureg")
    eq(text_expect("DO end UNTIL EQ;"), None, "type 13")
    eq(text_expect("LCNTR = 5;"), None, "LCNTR alone")
    eq(text_expect("LCNTR = 3, DO (PC, lf_pc) UNTIL LCE;"), dict(blank("do_lce"), count=3, imm=None), "(PC, lbl)")
    eq(text_expect("LCNTR = -1, DO (PC, 2) UNTIL LCE;"), None, "negative count")
    eq(text_expect("LCNTR = -1, DO (PC, 2) UNTIL LCE;", wrap=True)["count"], 0xFFFF, "asm21k count truncation")
    eq(text_expect("LCNTR = R16, DO (PC, 2) UNTIL LCE;", wrap=True), dict(blank("do_lce"), imm=2), "asm21k R16")
    eq(text_expect("LCNTR = 5, DO 0x9005 UNTIL LCE;", wrap=True)["imm"], 0x9005, "asm21k absolute end raw")
    eq(text_expect("LCNTR = 5, DO (PC, 2) UNTIL NOT LCE;"), None, "NOT LCE")
    eq(text_expect("F0 = F0 * F1;")["count"], 0, "v6 forms carry count 0")
    # kernels
    eq(kernel_model("pow_loop", {"x": one, "g": two, "n": 3}, 0)[:3], ({"out": 0x41000000}, {}, 11), "pow_loop")
    eq(kernel_model("two_step", {"x": one, "a": two, "b": one}, 0)[:3], ({"out": 0x41700000}, {}, 14), "two_step 15")
    r = kernel_model("nest_acc", {"x": one, "g": two, "c": one, "m": 1}, 0)  # y1 = 3, acc = 4; y2 = 7, acc = 11
    eq((r[0], r[2], r[5]), ({"out": 0x41300000}, 20, 2), "nest_acc")
    eq(kernel_model("mf_loop", {"a": one, "s": 0, "k": two, "d": one}, 0), None, "mf_loop zero sum rejected")
    r = kernel_model("mf_loop", {"a": one, "s": half, "k": two, "d": one}, 0)
    # a: 1→2→4→8→16; s: .5+1=1.5, +(-1)=.5, +(-3)=-2.5, +(-5)=-7.5; d: 1,-1,-3,-5,-7
    eq(r[0], {"a_out": 0x41800000, "s_out": 0xC0F00000}, "mf_loop")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["selftest", "tsv", "asm", "loops", "ops", "kernels", "negative", "protocol",
                                        "v6-ops", "v6-branches", "v6-kernels", "v6-negative",
                                        "v5-ops", "v5-jumps", "v5-kernels", "v5-negative", "v4-ops", "v4-jumps",
                                        "v4-kernels", "v3-ops", "v3-cond", "v3-kernels"])
    ap.add_argument("--runner")
    ap.add_argument("--root")
    ap.add_argument("--work")
    a = ap.parse_args()
    try:
        if a.command == "selftest":
            cmd_selftest(a)
            print("PASS integration.v7.selftest")
            return 0
        check(bool(a.runner and a.root and a.work), "--runner --root --work required")
        ctx = Ctx(a)
        if a.command[:3] in ("v6-", "v5-", "v4-", "v3-"):
            cmd_regress(ctx, a.command[:2], a.command[3:])
        else:
            globals()[f"cmd_{a.command}"](ctx)
        (ctx.work / f"summary-v7-{a.command}.json").write_text(json.dumps(ctx.summary, indent=1) + "\n")
        print(f"PASS integration.v7.{a.command}: {json.dumps(ctx.summary)}")
        return 0
    except Fail as e:
        print(f"FAIL integration.v7.{a.command}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
