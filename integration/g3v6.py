#!/usr/bin/env python3
"""G3e integration driver for contract v0.6 (D-024). Coordinator-owned.

Three-way check as G3d: asm21k words vs lab::v6::decode, the pinned oracle (oracle/generate_v6.py) vs the
coordinator model below (built on g3v5/g3v4/g3v3), all run through lab_machine v6 via lab_runner_v6. The v0.5,
v0.4 and v0.3 suites are re-run on the v6 machine (commands v5-*, v4-*, v3-*); their 13-field exec lines get
" nop 0" appended.

Commands: selftest tsv asm branches ops kernels negative protocol
          v5-ops v5-jumps v5-kernels v5-negative v4-ops v4-jumps v4-kernels v3-ops v3-cond v3-kernels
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
from g3v3 import B, Fail, check, splitmix, parse_dump, diff_state, read_tsv, h5, h8

SEED = 21065
COUNT = 1024
ORACLE_V6_SHA256 = {"ops": "a05b382a07110e0739284b8cd9b0901da0bee2a178b4c575e07d2dcb86c6bfad",
                    "kernels": "f561a0a00ebf2379f26b3cd4d709c39bcb3178bde6498614ffe9f42290ba4fcc"}
STOP, ENTRY, RUN_LIMIT = 0x8192, 0x9000, 128
MF = v4.MF
BRANCH = ("jump", "jump_pc", "call", "call_pc", "rts", "jump_pc6", "call_pc6")
NEW = ("call", "call_pc", "rts", "jump_pc6", "call_pc6")
WITH_COMPUTE = ("rts", "jump_pc6", "call_pc6")
CALLS = ("call", "call_pc", "call_pc6")
OPS = v5.OPS + NEW
CONDS = v3.CONDS
COMPUTE = v4.COMPUTE                                   # v0.3 compute ops + the four multifunction ops
STACK_MAX = 28


def s6(u: int) -> int:
    return u - 64 if u & 0x20 else u


def blank(op: str) -> dict:
    e = v4.blank(op)
    e.update(cop="nop", **{"else": 0})
    return e


def exec_line(op, cond="always", rn=0, rx=0, ry=0, ireg=0, imm=0, delayed=0, ra=0, rs=0, rxa=0, rya=0, cop="nop",
              els=0) -> str:
    return f"{v4.exec_line(op, cond, rn, rx, ry, ireg, imm, delayed, ra, rs, rxa, rya)} {cop} {els}"


def exec_e(e: dict) -> str:
    return exec_line(e["op"], e["cond"], e["rn"], e["rx"], e["ry"], e["ireg"], e["imm"], e["delayed"], e["ra"],
                     e["rs"], e["rxa"], e["rya"], e["cop"], e["else"])


def decode_fields(reply: str) -> tuple[str, dict]:
    t = reply.split()
    check(t[0] == "decode" and len(t) in (16, 17), f"bad decode reply {reply!r}")
    check("CONTRACT_VIOLATION" not in t, f"decoder contract violation: {reply!r}")
    if t[1] != "ok":
        return t[1], {}
    op, cond, rn, rx, ry, ir, imm, dl, ra, rs, rxa, rya, cop, el = t[2:16]
    return "ok", dict(op=op, cond=cond, rn=int(rn), rx=int(rx), ry=int(ry), ireg=int(ir), imm=int(imm, 16),
                      delayed=int(dl), ra=int(ra), rs=int(rs), rxa=int(rxa), rya=int(rya), cop=cop, **{"else": int(el)})


def parse_stack(dump: str) -> list[int]:
    m = re.search(r" stk=(\S+)", dump)
    check(m is not None, f"dump without stk= field: {dump[:80]!r}")
    return [] if m.group(1) == "-" else [int(x, 16) for x in m.group(1).split(",")]


# ----------------------------------------------------------------- DOMAIN_V6 model
def compute_model(e: dict, regs: list[int], st: int):
    """(regs, status) after one unconditional in-scope compute, or None (unsupported_number)."""
    op, r = e["op"], list(regs)
    if op in v3.COMPUTE:
        res = v3.op_model(op, regs[e["rx"]], regs[e["ry"]] if op != "pass_f32" else 0, st)
        if res is None:
            return None
        if op != "comp_f32":
            r[e["rn"]] = res[0]
        return r, res[1]
    check(op in MF, f"internal: compute op {op}")
    xm = None if op == "addsub_f32" else regs[e["rx"]]
    ym = None if op == "addsub_f32" else regs[e["ry"]]
    res = v4.mf_model(op, xm, ym, regs[e["rxa"]], regs[e["rya"]], st)
    if res is None:
        return None
    vals, st2 = res
    for key, reg in (("m", "rn"), ("a", "ra"), ("s", "rs")):   # write order = rising precedence (ALU wins)
        if key in vals:
            r[e[reg]] = vals[key]
    return r, st2


def branch_model(e: dict, S: dict):
    """(error, state) for execute() of a v0.6 branch op on S = {r, st, pc, pend, stk}; state unchanged on error."""
    op = e["op"]
    if S["pend"][0]:
        return "bad_sequence", S
    cv = v3.cond_model(e["cond"], S["st"])
    if cv is None:
        return "unsupported_state", S
    r, st = S["r"], S["st"]
    if e["cop"] != "nop" and cv != bool(e["else"]):
        res = compute_model(dict(e, op=e["cop"]), r, st)
        if res is None:
            return "unsupported_number", S
        r, st = res
    stk, pc, pend = list(S["stk"]), S["pc"], S["pend"]
    if cv:
        P = S["pc"]
        if op == "rts":
            if not stk:
                return "unsupported_state", S
            target = stk.pop()
        else:
            target = {"jump": e["imm"], "call": e["imm"], "jump_pc": P + v5.s24(e["imm"]),
                      "call_pc": P + v5.s24(e["imm"]), "jump_pc6": P + s6(e["imm"]), "call_pc6": P + s6(e["imm"])}[op]
            if not 0 <= target < 1 << 24:
                return "unsupported_state", S
            if op in CALLS:
                ret = P + (3 if e["delayed"] else 1)
                if ret >= 1 << 24 or len(stk) >= STACK_MAX:
                    return "unsupported_state", S
                stk.append(ret)
        if e["delayed"]:
            pend = (2, target)
        else:
            pc = target
    return "ok", dict(r=r, st=st, pc=pc, pend=pend, stk=stk)


SLOTS = {
    "call_gain": [("x", "in", 0xC100), ("g", "param", 0xC300), ("out", "out", 0xC104)],
    "nest_db": [("x", "in", 0xC100), ("g", "param", 0xC300), ("c", "param", 0xC302), ("out", "out", 0xC104)],
    "loop6": [("x", "in", 0xC100), ("g", "param", 0xC300), ("n", "param", 0xC302), ("out", "out", 0xC104)],
    "cond_call": [("x", "in", 0xC100), ("lim", "param", 0xC300), ("out", "out", 0xC104)],
}


def kernel_model(name: str, v: dict, st: int):
    """(out, state, steps, status, branch, max_depth) or None. Follows V6-KERNELS listings."""
    k = v4.KM(st)
    br = None
    try:
        if name == "call_gain":
            out, steps, depth = {"out": k.f("mul_f32", v["x"], v["g"])}, 9, 1
        elif name == "nest_db":
            t = k.f("mul_f32", v["x"], v["g"])                  # delayed-call slot 1
            c3 = k.f("pass_f32", v["c"])                        # slot 2
            u = k.f("add_f32", t, c3)                           # Type 9 call, TRUE, parallel compute
            k.f("comp_f32", u, c3)
            br = k.cond("gt")                                   # IF GT RTS, ELSE F0 = PASS F3
            w = u if br else k.f("pass_f32", c3)
            out = {"out": k.f("mul_f32", w, v["g"])}             # RTS (DB), F0 = F0 * F1
            steps, depth = (16 if br else 17), 2
        elif name == "loop6":
            n = v3.s32(v["n"])
            check(1 <= n <= 8, f"internal: loop6 n={n} outside the kernel input domain")
            y, cnt, steps = v["x"], v["n"], 4
            while True:
                y = k.f("mul_f32", y, v["g"])
                cnt = k.f("add_i32", cnt, 0xFFFFFFFF)
                steps += 3
                if not k.cond("ne"):
                    y = k.f("add_f32", y, v["g"])               # ELSE compute: condition false
                    break
            out, steps, depth, br = {"out": y}, steps + 4, 0, n
        elif name == "cond_call":
            k.f("comp_f32", v["x"], v["lim"])
            br = k.cond("gt")
            o = k.f("pass_f32", v["lim"]) if br else v["x"]
            out, steps, depth = {"out": o}, (14 if br else 10), (1 if br else 0)
        else:
            raise Fail(f"unknown kernel {name}")
    except v4.Rej:
        return None
    return out, {}, steps, k.st, br, depth


# ----------------------------------------------------------------- text
CND = v4.CND
OFF = r"(-?0x[0-9A-Fa-f]+|-?\d+|[A-Za-z_]\w*)"
CALL_RX = re.compile(rf"^{CND}CALL (0x[0-9A-Fa-f]+|\d+|[A-Za-z_]\w*)( \(DB\))?;$")
CALLPC_RX = re.compile(rf"^{CND}CALL \(PC, ?{OFF}\)( \(DB\))?;$")
T9_RX = re.compile(rf"^{CND}(JUMP|CALL) \(PC, ?{OFF}\)( \(DB\))?, ?(ELSE )?(.+);$")
RTS_RX = re.compile(rf"^{CND}RTS( \(DB\))?(?:, ?(ELSE )?(.+))?;$")


def _num(g: str):
    return int(g, 0) if re.match(r"^-?(0x|\d)", g) else None


def _compute(text: str, cond: str, els: bool):
    """Compute clause → field dict (cop + operands), or None if outside v0.6."""
    if text is None:
        return {} if not els else None
    c = v5.text_expect(text.strip() + ";")
    if c is None or c["op"] not in COMPUTE or c["cond"] != "always":
        return None
    if els and cond == "always" or not els and cond != "always":
        return None                                     # DOMAIN_V6 §2
    f = {k: c[k] for k in ("rn", "rx", "ry", "ra", "rs", "rxa", "rya")}
    f["cop"] = c["op"]
    return f


def text_expect(text: str, wrap: bool = False):
    """Expected v0.6 logical instruction (imm None = label resolved by the linker), or None if outside v0.6."""
    t = text.strip()
    m = T9_RX.match(t)
    if m:
        e = blank("call_pc6" if m.group(2) == "CALL" else "jump_pc6")
        e["cond"], e["delayed"] = v4.cond_of(m.group(1)), int(m.group(4) is not None)
        f = _compute(m.group(6), e["cond"], m.group(5) is not None)
        if f is None or not f:
            return None
        e.update(f, **{"else": int(m.group(5) is not None)})
        n = _num(m.group(3))
        if n is not None:
            if not -32 <= n < 32 and not wrap:
                return None
            n &= 0x3F
        e["imm"] = n
        return e
    m = RTS_RX.match(t)
    if m:
        e = blank("rts")
        e["cond"], e["delayed"] = v4.cond_of(m.group(1)), int(m.group(2) is not None)
        f = _compute(m.group(4), e["cond"], m.group(3) is not None)
        if f is None:
            return None
        e.update(f, **{"else": int(m.group(3) is not None)})
        return e
    m = CALLPC_RX.match(t)
    if m:
        e = blank("call_pc")
        e["cond"], e["delayed"] = v4.cond_of(m.group(1)), int(m.group(3) is not None)
        n = _num(m.group(2))
        if n is not None:
            if not -(1 << 23) <= n < 1 << 23 and not wrap:
                return None
            n &= 0xFFFFFF
        e["imm"] = n
        return e
    m = CALL_RX.match(t)
    if m:
        e = blank("call")
        e["cond"], e["delayed"] = v4.cond_of(m.group(1)), int(m.group(3) is not None)
        e["imm"] = _num(m.group(2))
        return e if e["imm"] is None or e["imm"] < 1 << 24 else None
    if re.match(rf"^{CND}(CALL|RTS|RTI)\b", t):
        return None                                     # (LR), (LA), (CI), RTI, indirect: outside v0.6
    e5 = v5.text_expect(t, wrap=wrap)
    if e5 is None:
        return None
    e = blank(e5["op"])
    e.update(e5)
    return e


def dests(words: list[dict]) -> set:
    out = set()
    for w in words:
        e = text_expect(w["text"])
        c = dict(e, op=e["cop"]) if e["op"] in WITH_COMPUTE else e
        if c["op"] in ("dm_load", "dm_load_abs", "load_imm", "mul_f32", "mul_ssfr", "add_f32", "sub_f32",
                       "pass_f32", "add_i32", "mf_mul_add", "mf_mul_sub", "mf_mul_addsub"):
            out.add(c["rn"])
        if c["op"] in MF:
            out |= {c["ra"]} | ({c["rs"]} if c["op"] in ("addsub_f32", "mf_mul_addsub") else set())
    return out


def parse_cases_v6(path: Path) -> list[dict]:
    raw = path.read_bytes()
    check(b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf"), f"{path}: CR/BOM")
    text = raw.decode("utf-8")
    check(text.endswith("\n"), f"{path}: final LF")
    lines = text[:-1].split("\n")
    base = "word status op cond rn rx ry ireg imm delayed ra rs rxa rya cop else".split()
    hdr = lines[0].split("\t")
    check(hdr == base + ["comment"], f"{path}: header {lines[0]!r}")
    rows, seen = [], set()
    for n, line in enumerate(lines[1:], 2):
        f = line.split("\t")
        check(len(f) == len(hdr), f"{path}:{n}: {len(hdr)} fields expected")
        w, st = f[0], f[1]
        check(re.fullmatch(r"[0-9a-f]{12}|[0-9a-f]{16}", w) is not None, f"{path}:{n}: word {w!r}")
        check(w not in seen, f"{path}:{n}: duplicate")
        seen.add(w)
        check(st in ("ok", "unsupported", "bad_word"), f"{path}:{n}: status {st!r}")
        check((st == "bad_word") == (int(w, 16) >= 1 << 48), f"{path}:{n}: bad_word iff bit >= 48")
        if st != "ok":
            check(all(x in ("-", "---") for x in f[2:16]), f"{path}:{n}: error row fields")
            rows.append(dict(line=n, word=w, status=st))
            continue
        op, cond = f[2], f[3]
        check(op in OPS, f"{path}:{n}: op {op!r}")
        check(cond in CONDS and (cond == "always" or op in COMPUTE or op in BRANCH), f"{path}:{n}: cond {cond!r}")
        exp = blank(op)
        exp["cond"] = cond
        for k, v in zip(base[4:], f[4:16]):
            if v == "-":
                continue
            if k == "imm":
                check(re.fullmatch(r"[0-9a-f]{8}", v) is not None, f"{path}:{n}: imm {v!r}")
                exp[k] = int(v, 16)
            elif k == "cop":
                check(v == "nop" or v in COMPUTE, f"{path}:{n}: cop {v!r}")
                exp[k] = v
            else:
                check(re.fullmatch(r"0|[1-9][0-9]?", v) is not None, f"{path}:{n}: {k}={v!r}")
                exp[k] = int(v)
        check(op in BRANCH or exp["delayed"] == 0, f"{path}:{n}: delayed only for branches")
        check(op in WITH_COMPUTE or (exp["cop"] == "nop" and exp["else"] == 0), f"{path}:{n}: cop on {op}")
        check(op not in ("jump_pc6", "call_pc6") or exp["imm"] < 64, f"{path}:{n}: 6-bit imm")
        if op in WITH_COMPUTE:
            check(not exp["else"] or (cond != "always" and exp["cop"] != "nop"), f"{path}:{n}: ELSE rule")
            check(exp["else"] or exp["cop"] == "nop" or cond == "always", f"{path}:{n}: parallel compute rule")
        rows.append(dict(line=n, word=w, status=st, exp=exp))
    return rows


def v6_kernels(root: Path) -> dict:
    ks: dict = {}
    for r in read_tsv(root / "research/g21k/fixtures/v6_words.tsv", v4.V4W_HDR):
        ks.setdefault(r["kernel"], []).append(dict(addr=int(r["pm_addr"], 16), word=r["linked_word"], text=r["text"]))
    check(set(ks) == set(SLOTS), f"v6 kernels {sorted(ks)} != model {sorted(SLOTS)}")
    for name, ws in ks.items():
        check([w["addr"] for w in ws] == list(range(ENTRY, ENTRY + len(ws))), f"{name}: PM not contiguous")
        for w in ws:
            check(re.fullmatch(r"[0-9a-f]{12}", w["word"]) is not None, f"{name}: word {w['word']!r}")
            check(text_expect(w["text"]) is not None, f"{name}: listing line outside v0.6: {w['text']!r}")
    return ks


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
        p = subprocess.run([sys.executable, "-I", "-B", str(self.root / "oracle/generate_v6.py"), "--seed",
                            str(SEED), "--count", str(COUNT), "--mode", mode], capture_output=True, timeout=1800)
        check(p.returncode == 0, f"oracle v6 {mode} failed: {p.stderr[:300]!r}")
        (self.work / f"oracle-v6-{mode}.json").write_bytes(p.stdout)
        digest = hashlib.sha256(p.stdout).hexdigest()
        pin = ORACLE_V6_SHA256[mode]
        check(pin is not None, f"oracle v6 {mode} hash not pinned yet (got {digest})")
        check(digest == pin, f"oracle v6 {mode} sha256 {digest} != pinned {pin}")
        doc = json.loads(p.stdout)
        check(doc.get("schema") == {"ops": "lab.v6ops.v1", "kernels": "lab.v6kernels.v1"}[mode], "oracle schema")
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
            check(r.get("error") == "unsupported_number" and r["steps"] is None, f"kernel row {k}: rejected format")
            check(res[0] is None and res[0x7FFFF] is None, f"kernel row {k} {r}: model gives {res[0]}")
            c[1] += 1
            rows.append(dict(kernel=name, inputs=inputs, res=None))
            continue
        out = {s: h8(v) for s, v in r["out"].items()}
        state = {s: h8(v) for s, v in r["state"].items()}
        for si, key in ((0, "status_out_00000"), (0x7FFFF, "status_out_7ffff")):
            check(res[si] is not None and res[si][:4] == (out, state, r["steps"], h5(r[key])),
                  f"kernel row {k} {name} init {si:05x}: model {res[si]} != oracle {r}")
        check(r["max_depth"] == res[0][5], f"kernel row {k} {name}: max_depth {r['max_depth']} != model {res[0][5]}")
        c[0] += 1
        b = res[0][4]
        if b is not None:
            branches.setdefault(name, {}).setdefault(str(b), 0)
            branches[name][str(b)] += 1
        rows.append(dict(kernel=name, inputs=inputs, res=res))
    check(set(per) == set(SLOTS), "oracle kernels: missing kernels")
    for name, (ok, rej) in per.items():
        check(ok >= 64, f"oracle kernels: {name} has only {ok} in-domain rows")
    for name in ("nest_db", "cond_call"):
        b = branches.get(name, {})
        check(b.get("True", 0) >= 16 and b.get("False", 0) >= 16, f"oracle kernels: {name} branches {b}")
    check(set(branches.get("loop6", {})) == {str(n) for n in range(1, 9)}, "oracle kernels: loop6 n coverage")
    ctx.summary["oracle_kernel_rows"] = {n: v for n, v in sorted(per.items())}
    ctx.summary["oracle_kernel_branches"] = branches
    return rows


# ----------------------------------------------------------------- commands
def cmd_tsv(ctx: Ctx) -> None:
    rows = parse_cases_v6(ctx.root / "decoder/cases_v6.tsv")
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    ops, forms = set(), set()
    for r, rep in zip(rows, out):
        st, got = decode_fields(rep)
        check(st == r["status"], f"cases_v6.tsv:{r['line']} {r['word']}: decoder {st}, TSV {r['status']}")
        if st == "ok":
            check(got == r["exp"], f"cases_v6.tsv:{r['line']} {r['word']}: decoder {got} != TSV {r['exp']}")
            ops.add(r["exp"]["op"])
            if r["exp"]["op"] in WITH_COMPUTE:
                forms.add((r["exp"]["op"], r["exp"]["cop"] != "nop", r["exp"]["else"]))
    check(ops == set(OPS), f"cases_v6.tsv lacks positive rows for {sorted(set(OPS) - ops)}")
    for op in WITH_COMPUTE:
        for f in ((True, 0), (True, 1)):
            check((op,) + f in forms, f"cases_v6.tsv: no {op} row with compute={f[0]} else={f[1]}")
    ctx.summary.update(cases_v6_rows=len(rows), cases_v6_ok=sum(r["status"] == "ok" for r in rows))


def cmd_asm(ctx: Ctx) -> None:
    rows = []
    for tag, ks in (("v6", v6_kernels(ctx.root)), ("v5", v5.v5_kernels(ctx.root)), ("v4", v4.v4_kernels(ctx.root)),
                    ("a8", v3.a8_kernels(ctx.root))):
        for name, ws in ks.items():
            rows += [dict(text=w["text"], word=w["word"], where=f"{tag}:{name}@{w['addr']:06x}") for w in ws]
    fx = ctx.root / "research/g21k/fixtures"
    for f in ("asm21k_words.tsv", "asm21k_words_v4.tsv"):
        for r in read_tsv(fx / f, ["source", "line", "text", "word"]):
            rows.append(dict(text=r["text"], word=r["word"], where=f"{r['source']}:{r['line']}"))
    for f in ("asm21k_linked_v5.tsv", "asm21k_linked_v6.tsv"):
        for r in read_tsv(fx / f, ["source", "line", "pm_addr", "text", "word"]):
            rows.append(dict(text=r["text"], word=r["word"], where=f"{r['source']}:{r['line']}@{r['pm_addr']}"))
    rej_hdr = ["expect", "got", "match", "word", "tr_word", "tr_verdict", "text", "message", "reason"]
    for f in ("asm21k_reject_v4.tsv", "asm21k_reject_v5.tsv", "asm21k_reject_v6.tsv"):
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
        if r.get("wrap") and e is not None and text_expect(r["text"]) is None:
            bump("asm21k_wrapped_offsets")
        where = f"{r['where']} {r['text']!r} {r['word']} -> {rep!r}"
        if e is None:
            check(st != "ok", f"v6 decoder accepts a word outside v0.6: {where}")
            neg += 1
            continue
        check(st == "ok", f"v6 decoder rejects an in-subset asm21k word: {where}")
        for k, v in e.items():
            check(v is None or got[k] == v, f"field {k}={got[k]} expected {v}: {where}")
        pos += 1
        if e["op"] in NEW:
            bump(f"{e['op']}_{e['cond']}_{'db' if e['delayed'] else 'nd'}")
            if e["op"] in WITH_COMPUTE:
                bump(f"{e['op']}_{'else' if e['else'] else ('par' if e['cop'] != 'nop' else 'plain')}")
            if e["op"] in ("jump_pc6", "call_pc6") and e["imm"] is not None and e["imm"] & 0x20:
                bump("pc6_negative")
    for op in ("call", "call_pc"):
        for c in CONDS:
            check(any(newf.get(f"{op}_{c}_{d}", 0) for d in ("db", "nd")), f"asm: no asm21k word for {op} {c}")
    for op in WITH_COMPUTE:
        for kind in ("else", "par"):
            check(newf.get(f"{op}_{kind}", 0) >= 1, f"asm: no asm21k word for {op} {kind}")
    check(newf.get("pc6_negative", 0) >= 2, "asm: no negative 6-bit offsets")
    ctx.summary.update(asm_rows=len(rows), asm_agree_ok=pos, asm_agree_rejected=neg, asm_new_forms=dict(sorted(newf.items())))


# compute clauses used by the branch exec sweep (fields as text_expect produces them)
SWEEP_COMPUTE = [
    "F0 = F0 + F3", "F1 = F2 * F5", "R4 = R4 + R5", "F6 = PASS F7", "COMP(F2, F3)", "F2 = F0 - F1",
    "F1 = F0 * F4, F9 = F8 + F12", "F8 = F1 * F5, F8 = F9 - F13", "F3 = F4 + F5, F6 = F4 - F5",
    "F9 = F0 * F4, F10 = F8 + F12, F9 = F8 - F12",
]
FLOATS = [0x3F800000, 0x40000000, 0xBF800000, 0x3F000000, 0x00000000, 0x7F000000, 0x00800000, 0x40490FDB, 0xC1200000]


def cmd_branches(ctx: Ctx) -> None:
    """execute() of every new op against branch_model on random states (no oracle involved)."""
    g = splitmix(SEED * 31)
    rnd = lambda n: next(g) % n
    comps = [_compute(c, "always", False) for c in SWEEP_COMPUTE]
    check(all(comps), "internal: sweep compute clause outside v0.6")
    L, meta, seen = [], [], set()
    for op in NEW:
        for cond in CONDS:
            for trial in range(40):
                e = blank(op)
                e["cond"], e["delayed"] = cond, rnd(2)
                if op in WITH_COMPUTE and rnd(4):
                    e.update(comps[rnd(len(comps))])
                    e["else"] = int(cond != "always")
                if op == "call":
                    e["imm"] = [0x8192, 0, 0xFFFFFF, rnd(1 << 24)][rnd(4)]
                elif op == "call_pc":
                    e["imm"] = [0, 1, 0xFFFFFF, 0x7FFFFF, 0x800000, rnd(1 << 24)][rnd(6)]
                elif op in ("jump_pc6", "call_pc6"):
                    e["imm"] = [0, 1, 0x1F, 0x20, 0x3F, rnd(64)][rnd(6)]
                pc = [0x9000, 0, 1, 0xFFFFFC, 0xFFFFFE, 0xFFFFFF, rnd(1 << 24)][rnd(7)]
                depth = [0, 1, 2, 27, 28, rnd(29)][rnd(6)]
                stk = [rnd(1 << 24) for _ in range(depth)]
                regs = [FLOATS[rnd(len(FLOATS))] if rnd(5) else next(g) & 0xFFFFFFFF for _ in range(16)]
                st = next(g) & 0x7FFFF
                if rnd(3):
                    st &= ~(B["an"] | B["av"] | B["af"]) if rnd(2) else ~0
                pend = (2, 0x8192) if rnd(10) == 0 else (0, 0x8192)
                S = dict(r=regs, st=st, pc=pc, pend=pend, stk=stk)
                L += ["reset"] + [f"reg r {n} {v:08x}" for n, v in enumerate(regs)]
                L += [f"status {st:05x}", f"pc {pc:06x}", f"pending {pend[0]} {pend[1]:06x}",
                      "stack " + (",".join(f"{x:06x}" for x in stk) or "-"), exec_e(e), "dump"]
                meta.append((len(L) - 2, e, S))
    out = ctx.runner.run(L)
    for idx, e, S in meta:
        err, W = branch_model(e, S)
        where = f"branch {exec_e(e)} pc={S['pc']:06x} st={S['st']:05x} depth={len(S['stk'])} pend={S['pend']}"
        check(out[idx] == f"exec {err}", f"{where}: {out[idx]} != exec {err}")
        got = parse_dump(out[idx + 1])
        gs = parse_stack(out[idx + 1])
        for key in ("r", "st", "pc", "pend"):
            check(got[key] == W[key], f"{where}: {key} {got[key]} != {W[key]}")
        check(gs == W["stk"], f"{where}: stack {gs[-3:]} != {W['stk'][-3:]} (depths {len(gs)}/{len(W['stk'])})")
        taken = err == "ok" and (W["pc"] != S["pc"] or W["pend"] != S["pend"])
        seen.add((e["op"], err, taken))
    for op in NEW:
        check((op, "ok", True) in seen and (op, "ok", False) in seen, f"branches: {op} taken/not-taken coverage")
        check((op, "unsupported_state", False) in seen and (op, "bad_sequence", False) in seen, f"branches: {op} errors")
    for op in WITH_COMPUTE:
        check((op, "unsupported_number", False) in seen, f"branches: {op} compute rejection coverage")
    ctx.summary.update(branch_execs=len(meta), branch_outcomes=len(seen))


WKEY = {"r": "rn", "m": "rn", "a": "ra", "s": "rs"}


def oracle_ops(ctx: Ctx) -> list[dict]:
    """lab.v6ops.v1 rows (oracle b8fb179, ORACLE.md) checked against branch_model; returns (e, S, err, W) cases."""
    cases, per = [], {}
    g = splitmix(SEED * 37)
    for k, r in enumerate(ctx.oracle("ops")["rows"]):
        op = r["op"]
        check(op in NEW and r["cond"] in CONDS and r["cop"] in ("nop",) + tuple(sorted(COMPUTE)), f"op row {k}: {op}")
        e = blank(op)
        e.update(cond=r["cond"], delayed=int(r["delayed"]), cop=r["cop"], imm=h8(r["imm"]), **{"else": int(r["else"])})
        for f, v in r["regs"].items():
            check(f in ("rn", "rx", "ry", "ra", "rs", "rxa", "rya"), f"op row {k}: field {f}")
            e[f] = int(v)
        regs = [next(g) & 0xFFFFFFFF for _ in range(16)]
        for name, v in r["in"].items():
            regs[int(name[1:])] = h8(v)
        P = h8(r["pc"])
        S = dict(r=regs, st=h5(r["status_in"]), pc=P, pend=(int(r["slots_in"]), h8(r["target_in"])),
                 stk=[int(x, 16) for x in r["stack_in"]])
        err, W = branch_model(e, S)
        where = f"op row {k} {exec_e(e)} pc={P:06x}"
        check(r["status"] == err, f"{where}: oracle {r['status']} != model {err}")
        c = per.setdefault(f"{op}/{err}", 0)
        per[f"{op}/{err}"] = c + 1
        if err != "ok":
            check(all(r[x] is None for x in ("taken", "computed", "result", "written", "status_out", "stack_out",
                                             "next")), f"{where}: error row format")
        else:
            want_r = list(regs)
            for key, v in (r["written"] or {}).items():
                want_r[e[WKEY[key]]] = h8(v)
            check(want_r == W["r"], f"{where}: oracle written {r['written']} != model registers")
            cv = v3.cond_model(e["cond"], S["st"])
            check(r["taken"] is cv, f"{where}: taken {r['taken']} != condition {cv}")
            check(r["computed"] is (e["cop"] != "nop" and cv != bool(e["else"])), f"{where}: computed {r['computed']}")
            check(h5(r["status_out"]) == W["st"], f"{where}: status {r['status_out']} != {W['st']:05x}")
            check([int(x, 16) for x in r["stack_out"]] == W["stk"], f"{where}: stack_out")
            n = r["next"]
            if n["slots"] == 2:
                check(W["pend"] == (2, h8(n["target"])) and W["pc"] == P and h8(n["pc"]) == P + 1, f"{where}: delayed next")
            elif r["taken"]:
                check(W["pc"] == h8(n["pc"]) and W["pend"] == S["pend"], f"{where}: taken next {n} vs pc {W['pc']:06x}")
            else:
                check(W["pc"] == P and W["pend"] == S["pend"] and h8(n["pc"]) == P + 1, f"{where}: not-taken next")
        cases.append((e, S, err, W))
    for op in NEW:
        for err in ("ok", "bad_sequence", "unsupported_state"):
            check(per.get(f"{op}/{err}", 0) >= 4, f"oracle ops: {op}/{err} only {per.get(f'{op}/{err}', 0)}")
    for op in WITH_COMPUTE:
        check(per.get(f"{op}/unsupported_number", 0) >= 4, f"oracle ops: {op} compute rejections")
    ctx.summary["oracle_ops"] = dict(sorted(per.items()))
    return cases


def cmd_ops(ctx: Ctx) -> None:
    cases = oracle_ops(ctx)
    L, meta = [], []
    for e, S, err, W in cases:
        L += ["reset"] + [f"reg r {n} {v:08x}" for n, v in enumerate(S["r"])]
        L += [f"status {S['st']:05x}", f"pc {S['pc']:06x}", f"pending {S['pend'][0]} {S['pend'][1]:06x}",
              "stack " + (",".join(f"{x:06x}" for x in S["stk"]) or "-"), exec_e(e), "dump"]
        meta.append((len(L) - 2, e, S, err, W))
    out = ctx.runner.run(L)
    for idx, e, S, err, W in meta:
        where = f"ops {exec_e(e)} pc={S['pc']:06x}"
        check(out[idx] == f"exec {err}", f"{where}: {out[idx]} != exec {err}")
        got = parse_dump(out[idx + 1])
        for key in ("r", "st", "pc", "pend"):
            check(got[key] == W[key], f"{where}: {key} {got[key]} != {W[key]}")
        check(parse_stack(out[idx + 1]) == W["stk"], f"{where}: stack")
    ctx.summary["ops_execs"] = len(meta)


def cmd_kernels(ctx: Ctx) -> None:
    ks = v6_kernels(ctx.root)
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
            check(t[:2] == ["run", "unsupported_number"], f"{where}: {out[idx]}")
            steps, pc = int(t[2]), int(t[3], 16)
            fw = [w for w in words if w["addr"] == pc]
            e = text_expect(fw[0]["text"]) if len(fw) == 1 else None
            check(e is not None and (e["op"] in COMPUTE or e["cop"] in COMPUTE), f"{where}: failing pc {pc:06x}")
            redo.append((lines + [f"run 008192 {steps}", "dump"], out[idx + 1], where))
            rejc += 1
            continue
        o, state, steps, st, _, _ = r["res"][si]
        check(out[idx] == f"run ok {steps} 008192", f"{where}: {out[idx]} (want {steps} steps)")
        diff_state(where, got, v4.expected_after(name, init, i7, o, state, st, slots=SLOTS[name]), skip_r=dests(words))
        check(parse_stack(out[idx + 1]) == [], f"{where}: PC stack not empty at the end")
        okc += 1
    if redo:
        out2 = ctx.runner.run([x for lines, _, _ in redo for x in lines])
        pos = 0
        for lines, dump, where in redo:
            pos += len(lines)
            check(out2[pos - 2].startswith("run step_limit "), f"{where}: replay {out2[pos - 2]}")
            check(out2[pos - 1] == dump, f"{where}: state after rejection != state before failing step")
    ctx.summary.update(kernel_runs_ok=okc, kernel_runs_rejected=rejc)


def _addr(words, prefix: str, nth: int = 0) -> dict:
    hits = [w for w in words if w["text"].startswith(prefix)]
    check(len(hits) > nth, f"negative: no listing line starting {prefix!r}")
    return hits[nth]


def cmd_negative(ctx: Ctx) -> None:
    ks = v6_kernels(ctx.root)
    L, meta = [], []
    one, half, two = v4.ONE, 0x3F000000, 0x40000000
    cg, nd = ks["call_gain"], ks["nest_db"]

    def run(name, inputs, seed, *, replace=None, extra=(), limit=RUN_LIMIT):
        lines, _ = v4.kernel_lines(name, ks[name], inputs, 0, 0, seed, replace=replace, slots=SLOTS[name])
        return lines + list(extra) + [f"run 008192 {limit}", "dump"]

    # 1. RTS on an empty stack: start at call_gain_mul
    mul = _addr(cg, "F0 = F0 * F1")
    L += run("call_gain", {"x": half, "g": two}, SEED + 1, extra=[f"pc {mul['addr']:06x}", f"reg r 0 {half:08x}", f"reg r 1 {two:08x}"])
    meta.append(("empty_rts", len(L) - 2, mul["addr"] + 1))
    # 2. CALL with 28 entries already on the stack
    stk = ",".join(f"{0x100 + k:06x}" for k in range(STACK_MAX))
    call = _addr(cg, "CALL ")
    L += run("call_gain", {"x": half, "g": two}, SEED + 2, extra=[f"stack {stk}"])
    meta.append(("full_call", len(L) - 2, call["addr"]))
    # 3. 27 entries: the call fits, and the old entries survive the call/return
    stk27 = [0x200 + k for k in range(STACK_MAX - 1)]
    L += run("call_gain", {"x": half, "g": two}, SEED + 3, extra=["stack " + ",".join(f"{x:06x}" for x in stk27)])
    meta.append(("deep_ok", len(L) - 2, stk27))
    # 4. a branch in a delay slot: CALL (PC, outer) (DB) placed in nest_db's first slot
    dcall = _addr(nd, "CALL (PC, nest_db_outer) (DB)")
    L += run("nest_db", {"x": half, "g": two, "c": one}, SEED + 4, replace={dcall["addr"] + 1: dcall["word"]})
    meta.append(("slot_branch", len(L) - 2, dcall["addr"] + 1))
    # 5. words after a taken nondelayed conditional RTS are never executed
    crts = _addr(nd, "IF GT RTS")
    for bad in ("ffffffffffff", "000000000001"):
        L += run("nest_db", {"x": two, "g": two, "c": one}, SEED + 5, replace={crts["addr"] + 1: bad})
        meta.append(("suppressed", len(L) - 2, 16))
    # 6. same input, not taken: the ELSE compute runs and the next word executes
    L += run("nest_db", {"x": 0xBF800000, "g": two, "c": one}, SEED + 6, replace={crts["addr"] + 1: "ffffffffffff"})
    meta.append(("else_path", len(L) - 2, crts["addr"] + 1))
    # 7. execute() field checks (DOMAIN_V6 §3 step 0)
    fields = [
        (dict(blank("rts"), imm=1), "unsupported"),
        (dict(blank("jump_pc6"), imm=64), "unsupported"),
        (dict(blank("call"), imm=1 << 24), "unsupported"),
        (dict(blank("rts"), cop="add_f32", rn=1, rx=2, ry=3, **{"else": 1}), "unsupported"),     # ELSE with TRUE
        (dict(blank("rts"), cond="eq", **{"else": 1}), "unsupported"),                            # ELSE, no compute
        (dict(blank("jump_pc6"), cond="eq", cop="add_f32", rn=1, rx=2, ry=3), "unsupported"),     # cond + parallel
        (dict(blank("jump"), imm=0x8192, cop="add_f32", rn=1, rx=2, ry=3), "unsupported"),        # cop on jump
        (dict(blank("rts"), cop="jump"), "unsupported"),                                          # cop not compute
        (dict(blank("rts"), cop="mf_mul_add", rn=1, rx=5, ry=4, ra=2, rxa=8, rya=12), "bad_register"),
        (dict(blank("call_pc6"), cop="add_f32", rn=16, rx=2, ry=3), "bad_register"),
    ]
    for e, want in fields:
        L += ["reset", "status 00000", "pc 009000", "stack 000123", exec_e(e), "dump"]
        meta.append(("field", len(L) - 2, want, e))
    out = ctx.runner.run(L)
    for m in meta:
        kind, idx = m[0], m[1]
        t, dump = out[idx].split(), out[idx + 1]
        if kind == "empty_rts":
            check(t[:4] == ["run", "unsupported_state", "1", f"{m[2]:06x}"], f"negative RTS on empty stack: {out[idx]}")
        elif kind == "full_call":
            check(t[:4] == ["run", "unsupported_state", "2", f"{m[2]:06x}"], f"negative CALL at depth 28: {out[idx]}")
            check(len(parse_stack(dump)) == STACK_MAX, "negative CALL at depth 28: stack changed")
        elif kind == "deep_ok":
            check(out[idx] == "run ok 9 008192", f"negative depth 27: {out[idx]}")
            check(parse_stack(dump) == m[2], "negative depth 27: older entries changed")
        elif kind == "slot_branch":
            check(t[1] == "bad_sequence" and int(t[3], 16) == m[2], f"negative branch in delay slot: {out[idx]}")
        elif kind == "suppressed":
            check(out[idx] == f"run ok {m[2]} 008192", f"negative suppressed after taken RTS: {out[idx]}")
        elif kind == "else_path":
            check(t[1] in ("unsupported", "bad_word") and int(t[3], 16) == m[2], f"negative ELSE path must reach the next word: {out[idx]}")
        else:
            check(out[idx] == f"exec {m[2]}", f"negative field check {exec_e(m[3])}: {out[idx]} != exec {m[2]}")
            check(parse_stack(dump) == [0x123] and parse_dump(dump)["pc"] == 0x9000, "negative field check: state")
    ctx.summary["negative_scenarios"] = len(meta)


def cmd_protocol(ctx: Ctx) -> None:
    bad = ["exec rts always 0 0 0 0 00000000 0 0 0 0 0 nop", "exec rts always 0 0 0 0 00000000 0 0 0 0 0 nopx 0",
           "exec rts always 0 0 0 0 00000000 0 0 0 0 0 nop 2", "exec rts always 0 0 0 0 00000000 0 0 0 0 0",
           "stack 1234567", "stack 12,,34", "stack", "decode XYZ", "frob"]
    for b in bad:
        out = ctx.runner.run([b], expect_rc=3)
        check(out[0].startswith("error "), f"runner accepted {b!r}: {out[0]!r}")
    out = ctx.runner.run(["reset", "stack 000001,abcdef", "dump", "stack -", "dump"])
    check(parse_stack(out[2]) == [1, 0xABCDEF] and parse_stack(out[4]) == [], f"stack round trip: {out}")
    ctx.summary["protocol_rejects"] = len(bad)


_base_run = v3.Runner.run


def _compat_run(self, lines, expect_rc=0):
    return _base_run(self, [l + " nop 0" if l.startswith("exec ") and len(l.split()) == 13 else l for l in lines],
                     expect_rc)


def cmd_regress(ctx: Ctx, ver: str, which: str) -> None:
    v3.Runner.run = _compat_run                       # this process only: older harnesses on the v6 runner
    a = argparse.Namespace(runner=ctx.a.runner, root=ctx.a.root, work=str(ctx.work / ver))
    if ver == "v5":
        c5 = v5.Ctx(a)
        getattr(v5, f"cmd_{which}")(c5)
        summ = c5.summary
    else:
        c5 = v5.Ctx(a)
        v5.cmd_regress(c5, ver, which)
        summ = c5.summary
    ctx.summary.update({f"{ver}_{k}": v for k, v in summ.items()})


def cmd_selftest(_a) -> None:
    eq = lambda a, b, m: check(a == b, f"selftest {m}: {a!r} != {b!r}")
    one, two, half = 0x3F800000, 0x40000000, 0x3F000000
    S = lambda **k: dict(dict(r=[0] * 16, st=0, pc=0x9000, pend=(0, 0x8192), stk=[]), **k)
    err, W = branch_model(dict(blank("call"), imm=0x9100), S())
    eq((err, W["pc"], W["stk"]), ("ok", 0x9100, [0x9001]), "call nondelayed returns to P+1")
    err, W = branch_model(dict(blank("call_pc"), imm=0xFFFFFE, delayed=1), S())
    eq((err, W["pend"], W["stk"]), ("ok", (2, 0x8FFE), [0x9003]), "call_pc delayed returns to P+3")
    eq(branch_model(dict(blank("rts")), S())[0], "unsupported_state", "rts empty")
    err, W = branch_model(dict(blank("rts"), delayed=1), S(stk=[5, 0x9004]))
    eq((err, W["pend"], W["stk"]), ("ok", (2, 0x9004), [5]), "rts delayed pops the top")
    eq(branch_model(dict(blank("call_pc6"), imm=1), S(stk=[0] * 28))[0], "unsupported_state", "depth 28")
    eq(branch_model(dict(blank("call_pc6"), imm=1), S(stk=[0] * 27))[1]["stk"][-1], 0x9001, "depth 27 ok")
    eq(branch_model(dict(blank("jump_pc6"), imm=0x20), S())[1]["pc"], 0x9000 - 32, "s6 -32")
    eq(branch_model(dict(blank("jump_pc6"), imm=0x1F), S())[1]["pc"], 0x9000 + 31, "s6 +31")
    eq(branch_model(dict(blank("call"), imm=5), S(pc=0xFFFFFF))[0], "unsupported_state", "return address 2^24")
    eq(branch_model(dict(blank("call"), cond="eq", imm=5), S(pc=0xFFFFFF, stk=[0] * 28))[0], "ok", "false: no checks")
    eq(branch_model(dict(blank("rts")), S(pend=(1, 0x8192), stk=[1]))[0], "bad_sequence", "rts in slot")
    r = [0] * 16
    r[0], r[3] = one, half
    add = dict(cop="add_f32", rn=0, rx=0, ry=3)
    err, W = branch_model(dict(blank("jump_pc6"), cond="eq", imm=2, **add, **{"else": 1}), S(r=r))
    eq((err, W["pc"], W["r"][0]), ("ok", 0x9000, 0x3FC00000), "ELSE compute runs when false, no branch")
    err, W = branch_model(dict(blank("jump_pc6"), cond="eq", imm=2, **add, **{"else": 1}), S(r=r, st=B["az"]))
    eq((err, W["pc"], W["r"][0], W["st"]), ("ok", 0x9002, one, B["az"]), "ELSE compute skipped when true")
    err, W = branch_model(dict(blank("call_pc6"), imm=2, **add), S(r=r))
    eq((err, W["pc"], W["r"][0], W["stk"]), ("ok", 0x9002, 0x3FC00000, [0x9001]), "parallel compute with call")
    r2 = list(r)
    r2[3] = 0x7F000000
    r2[0] = 0x7F000000
    eq(branch_model(dict(blank("call_pc6"), imm=2, **add), S(r=r2))[0], "unsupported_number", "compute rejects call")
    # condition reads the old status: COMP in the compute does not affect the branch
    cmp_ = dict(cop="comp_f32", rx=0, ry=3)
    err, W = branch_model(dict(blank("rts"), cond="eq", **cmp_, **{"else": 1}), S(r=r, stk=[7]))
    eq((err, W["pc"], W["stk"], W["st"] & B["az"]), ("ok", 0x9000, [7], 0), "cond on old status")
    # text
    eq(text_expect("CALL (PC, nest_db_inner), F0 = F0 + F3;"),
       dict(blank("call_pc6"), imm=None, cop="add_f32", rn=0, rx=0, ry=3), "text call_pc6 parallel")
    eq(text_expect("IF GT RTS, ELSE F0 = PASS F3;"),
       dict(blank("rts"), cond="gt", cop="pass_f32", rn=0, rx=3, **{"else": 1}), "text rts else")
    eq(text_expect("RTS (DB), F0 = F0 * F1;"), dict(blank("rts"), delayed=1, cop="mul_f32", rn=0, rx=0, ry=1), "rts db")
    eq(text_expect("IF NE JUMP (PC, -2), ELSE F0 = F0 + F1;")["imm"], 0x3E, "text pc6 -2")
    eq(text_expect("JUMP (PC, 32), F0 = F0 + F1;"), None, "6-bit range")
    eq(text_expect("IF EQ JUMP (PC, 2), R1 = R1 + R2;"), None, "cond + parallel compute excluded")
    eq(text_expect("JUMP (PC, 2), ELSE R1 = R1 + R2;"), None, "ELSE without condition")
    eq(text_expect("RTS (LR);"), None, "LR excluded")
    eq(text_expect("RTI;"), None, "RTI excluded")
    eq(text_expect("IF LT CALL 0x9100 (DB);"), dict(blank("call"), cond="lt", imm=0x9100, delayed=1), "text call")
    eq(text_expect("CALL (PC, -3);")["imm"], 0xFFFFFD, "text call_pc")
    eq(text_expect("JUMP (PC, 2);")["op"], "jump_pc", "no compute stays Type 8")
    eq(text_expect("F8 = F0 * F4, F8 = F8 + F12;")["cop"], "nop", "v5 forms carry cop nop")
    eq(_compute("F1 = F0 * F4, F9 = F8 + F12", "always", False)["cop"], "mf_mul_add", "mf compute clause")
    # kernels
    eq(kernel_model("call_gain", {"x": half, "g": two}, 0)[:3], ({"out": one}, {}, 9), "call_gain")
    r = kernel_model("nest_db", {"x": two, "g": two, "c": one}, 0)    # t=4, u=5 > 1 → v = 10
    eq((r[0], r[2], r[4], r[5]), ({"out": 0x41200000}, 16, True, 2), "nest_db taken")
    r = kernel_model("nest_db", {"x": half, "g": half, "c": one}, 0)  # t=.25, u=1.25 > 1 → taken
    eq(r[4], True, "nest_db 1.25 > 1")
    r = kernel_model("nest_db", {"x": half, "g": half, "c": 0xBF800000}, 0)  # u=-0.75 > -1 → taken
    eq(r[4], True, "nest_db -0.75 > -1")
    r = kernel_model("nest_db", {"x": 0xBF800000, "g": two, "c": one}, 0)  # t=-2, u=-1 < 1 → w = 1, v = 2
    eq((r[0], r[2], r[4]), ({"out": two}, 17, False), "nest_db not taken")
    eq(kernel_model("loop6", {"x": one, "g": two, "n": 3}, 0)[:3], ({"out": 0x41200000}, {}, 17), "loop6 n=3")
    eq(kernel_model("cond_call", {"x": two, "lim": one}, 0)[:3] + kernel_model("cond_call", {"x": two, "lim": one}, 0)[5:],
       ({"out": one}, {}, 14, 1), "cond_call taken")
    eq(kernel_model("cond_call", {"x": half, "lim": one}, 0)[2], 10, "cond_call not taken")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["selftest", "tsv", "asm", "branches", "ops", "kernels", "negative", "protocol",
                                        "v5-ops", "v5-jumps", "v5-kernels", "v5-negative", "v4-ops", "v4-jumps",
                                        "v4-kernels", "v3-ops", "v3-cond", "v3-kernels"])
    ap.add_argument("--runner")
    ap.add_argument("--root")
    ap.add_argument("--work")
    a = ap.parse_args()
    try:
        if a.command == "selftest":
            cmd_selftest(a)
            print("PASS integration.v6.selftest")
            return 0
        check(bool(a.runner and a.root and a.work), "--runner --root --work required")
        ctx = Ctx(a)
        if a.command[:3] in ("v5-", "v4-", "v3-"):
            cmd_regress(ctx, a.command[:2], a.command[3:])
        else:
            globals()[f"cmd_{a.command}"](ctx)
        (ctx.work / f"summary-v6-{a.command}.json").write_text(json.dumps(ctx.summary, indent=1) + "\n")
        print(f"PASS integration.v6.{a.command}: {json.dumps(ctx.summary)}")
        return 0
    except Fail as e:
        print(f"FAIL integration.v6.{a.command}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
