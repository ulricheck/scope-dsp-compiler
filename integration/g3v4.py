#!/usr/bin/env python3
"""G3c integration driver for contract v0.4 (D-022). Coordinator-owned.

Three-way check:
  (1) external encoder: asm21k words (V4 kernels, corpus) vs lab::v4::decode,
  (2) independent oracle (oracle/generate_v4.py, pinned) vs
  (3) the coordinator model below (built on the g3v3 v0.3.1 model),
all run through lab_machine v4 via lab_runner_v4. The v0.3 oracle and A8 kernels
are re-run on the v4 machine as a regression (commands v3-*).

Commands: selftest tsv asm ops jumps kernels negative protocol v3-ops v3-cond v3-kernels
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
from g3v3 import B, MUL_MASK, Fail, check, f32_val, splitmix, parse_dump, diff_state, read_tsv, h5, h8, s32

SEED = 21065
COUNT = 1024
ORACLE_V4_SHA256 = {"ops": "16f8a2689c64af6b8776721dba2888c71765d5064ee05c21a84b0e2cde6eb9dc",
                    "kernels": "91ab443609c5682740e445f7e78176454e72931e0414619e8944b85d2639a3a1"}
STOP, ENTRY, RUN_LIMIT = 0x8192, 0x9000, 128
ONE = 0x3F800000
V3_OPS = v3.OPS
MF = ("mf_mul_add", "mf_mul_sub", "addsub_f32", "mf_mul_addsub")
OPS = V3_OPS + MF
CONDS = v3.CONDS
COMPUTE = v3.COMPUTE | set(MF)


# ----------------------------------------------------------------- DOMAIN_V4 model
def mf_model(op: str, xm, ym, xa: int, ya: int, st: int):
    """({'m','a','s'} subset, status) or None (unsupported_number). Unconditional. Banks not checked here."""
    res, an = {}, 0
    if op != "addsub_f32":
        m = v3.op_model("mul_f32", xm, ym, 0)
        if m is None:
            return None
        res["m"] = m[0]
    alu = {"mf_mul_add": ("add_f32",), "mf_mul_sub": ("sub_f32",)}.get(op, ("add_f32", "sub_f32"))
    for k, sub in zip(("a", "s"), alu):
        r = v3.op_model(sub, xa, ya, 0)
        if r is None:
            return None
        res[k] = r[0]
        an |= r[0] >> 31
    st2 = st
    if "m" in res:
        st2 = v3.set_mul(st2, res["m"] >> 31)
    return res, v3.set_alu(st2, an=an)


class Rej(Exception):
    pass


class KM:
    """Sequential kernel evaluator with status threading."""

    def __init__(self, st: int):
        self.st = st

    def f(self, op: str, x: int, y: int = 0):
        r = v3.op_model(op, x, y, self.st)
        if r is None:
            raise Rej(op)
        self.st = r[1]
        return r[0]

    def mf(self, op: str, xm, ym, xa, ya) -> dict:
        r = mf_model(op, xm, ym, xa, ya, self.st)
        if r is None:
            raise Rej(op)
        self.st = r[1]
        return r[0]

    def cond(self, c: str) -> bool:
        v = v3.cond_model(c, self.st)
        check(v is not None, f"internal: kernel condition {c} unsupported_state at {self.st:05x}")
        return v


# name: (slots [(name, kind, base)])
SLOTS = {
    "mf_mac3": [("a", "in", 0xC100), ("b", "in", 0xC102), ("c", "in", 0xC104), ("d", "in", 0xC106),
                ("e", "in", 0xC108), ("out", "out", 0xC10A)],
    "mf_mac3_sub": [("a", "in", 0xC100), ("b", "in", 0xC102), ("c", "in", 0xC104), ("d", "in", 0xC106),
                    ("e", "in", 0xC108), ("out", "out", 0xC10A)],
    "midside": [("l", "in", 0xC100), ("r", "in", 0xC102), ("mid", "out", 0xC104), ("side", "out", 0xC106)],
    "ms_gain": [("l", "in", 0xC100), ("r", "in", 0xC102), ("x", "in", 0xC104), ("g", "param", 0xC300),
                ("mid", "out", 0xC106), ("side", "out", 0xC108), ("y", "out", 0xC10A)],
    "clip_hi": [("x", "in", 0xC100), ("lim", "param", 0xC300), ("out", "out", 0xC104)],
    "clip_lo_gain": [("x", "in", 0xC100), ("floor", "param", 0xC300), ("h", "param", 0xC302),
                     ("out", "out", 0xC104)],
    "repeat_gain": [("x", "in", 0xC100), ("g", "param", 0xC300), ("n", "param", 0xC302), ("out", "out", 0xC104)],
    "phase_wrap": [("phase", "state", 0xC200), ("dp", "param", 0xC300), ("out", "out", 0xC104)],
}


def kernel_model(name: str, v: dict, st: int, trace: list | None = None):
    """(out dict, state dict, steps, status, branch) or None (unsupported_number). Follows V4-KERNELS listings."""
    k = KM(st)
    br = None
    try:
        if name in ("mf_mac3", "mf_mac3_sub"):
            p1 = k.f("mul_f32", v["a"], v["b"])
            r = k.mf("mf_mul_add" if name == "mf_mac3" else "mf_mul_sub", v["c"], v["d"], p1, v["e"])
            out, state, steps = {"out": k.f("add_f32", r["a"], r["m"])}, {}, 11
        elif name == "midside":
            r = k.mf("addsub_f32", None, None, v["l"], v["r"])
            out, state, steps = {"mid": r["a"], "side": r["s"]}, {}, 6
        elif name == "ms_gain":
            r = k.mf("mf_mul_addsub", v["x"], v["g"], v["l"], v["r"])
            out, state, steps = {"mid": r["a"], "side": r["s"], "y": r["m"]}, {}, 9
        elif name == "clip_hi":
            k.f("comp_f32", v["x"], v["lim"])
            br = k.cond("le")
            o = v["x"] if br else k.f("pass_f32", v["lim"])
            out, state, steps = {"out": o}, {}, 8 if br else 9
        elif name == "clip_lo_gain":
            k.f("comp_f32", v["x"], v["floor"])
            br = k.cond("ge")
            x = v["x"] if br else k.f("pass_f32", v["floor"])
            out, state, steps = {"out": k.f("mul_f32", x, v["h"])}, {}, 10 if br else 11
        elif name == "repeat_gain":
            n = s32(v["n"])
            check(1 <= n <= 8, f"internal: repeat_gain n={n} outside the kernel input domain")
            y, cnt, steps = v["x"], v["n"], 4
            while True:
                cnt = k.f("add_i32", cnt, 0xFFFFFFFF)
                again = k.cond("ne")
                y = k.f("mul_f32", y, v["g"])
                steps += 4
                if not again:
                    break
            out, state, steps = {"out": y}, {}, steps + 3
            br = n
        elif name == "phase_wrap":
            s = k.f("add_f32", v["phase"], v["dp"])
            k.f("comp_f32", s, ONE)
            br = k.cond("lt")
            o = s if br else k.f("sub_f32", s, ONE)
            out, state, steps = {"out": o}, {"phase": o}, 9 if br else 10
        else:
            raise Fail(f"unknown kernel {name}")
    except Rej:
        return None
    return out, state, steps, k.st, br


# ----------------------------------------------------------------- runner and text
class Runner(v3.Runner):
    pass


class V3Compat(v3.Runner):
    """v0.3 harness commands on the v4 runner: exec lines get the four v0.4 fields appended."""

    def run(self, lines, expect_rc=0):
        return super().run([l + " 0 0 0 0" if l.startswith("exec ") else l for l in lines], expect_rc)


def decode_fields(reply: str) -> tuple[str, dict]:
    t = reply.split()
    check(t[0] == "decode" and len(t) in (14, 15), f"bad decode reply {reply!r}")
    check("CONTRACT_VIOLATION" not in t, f"decoder contract violation: {reply!r}")
    if t[1] != "ok":
        return t[1], {}
    op, cond, rn, rx, ry, ir, imm, dl, ra, rs, rxa, rya = t[2:14]
    return "ok", dict(op=op, cond=cond, rn=int(rn), rx=int(rx), ry=int(ry), ireg=int(ir), imm=int(imm, 16),
                      delayed=int(dl), ra=int(ra), rs=int(rs), rxa=int(rxa), rya=int(rya))


def blank(op: str) -> dict:
    return dict(op=op, cond="always", rn=0, rx=0, ry=0, ireg=0, imm=0, delayed=0, ra=0, rs=0, rxa=0, rya=0)


N = r"(\d{1,2})"
# FOREVER is condition code 31 (TR condition table, the DO UNTIL name); under IF it is TRUE (same word).
CND = r"(?:IF (EQ|NE|LT|GE|LE|GT|TRUE|FOREVER) )?"
JUMP_RX = re.compile(rf"^{CND}JUMP (0x[0-9A-Fa-f]+|\d+|[A-Za-z_]\w*)( \(DB\))?;$")
MF_RX = [
    ("mf_mul_add", re.compile(rf"^{CND}F{N} = F{N} \* F{N}, F{N} = F{N} \+ F{N};$")),
    ("mf_mul_sub", re.compile(rf"^{CND}F{N} = F{N} \* F{N}, F{N} = F{N} - F{N};$")),
    ("addsub_f32", re.compile(rf"^{CND}F{N} = F{N} \+ F{N}, F{N} = F{N} - F{N};$")),
    ("mf_mul_addsub", re.compile(rf"^{CND}F{N} = F{N} \* F{N}, F{N} = F{N} \+ F{N}, F{N} = F{N} - F{N};$")),
]


def cond_of(c) -> str:
    c = (c or "always").lower()
    return "always" if c in ("true", "forever") else c


def text_expect(text: str):
    """Expected v0.4 logical instruction (imm None = unresolved label), or None if outside v0.4."""
    t = text.strip()
    m = JUMP_RX.match(t)
    if m:
        e = blank("jump")
        e["cond"], e["delayed"] = cond_of(m.group(1)), int(m.group(3) is not None)
        e["imm"] = int(m.group(2), 0) if re.match(r"^(0x|\d)", m.group(2)) else None
        return e if e["imm"] is None or e["imm"] < 1 << 24 else None
    for op, rx in MF_RX:
        m = rx.match(t)
        if not m:
            continue
        g = [int(x) for x in m.groups()[1:]]
        if max(g) > 15:
            return None
        e = blank(op)
        e["cond"] = cond_of(m.group(1))
        if op in ("mf_mul_add", "mf_mul_sub"):
            e["rn"], e["rx"], e["ry"], e["ra"], e["rxa"], e["rya"] = g
            dst = [e["rn"], e["ra"]]
        elif op == "addsub_f32":
            e["ra"], e["rxa"], e["rya"], e["rs"], x2, y2 = g
            if (x2, y2) != (e["rxa"], e["rya"]):
                return None
            dst = [e["ra"], e["rs"]]
        else:
            e["rn"], e["rx"], e["ry"], e["ra"], e["rxa"], e["rya"], e["rs"], x2, y2 = g
            if (x2, y2) != (e["rxa"], e["rya"]):
                return None
            dst = [e["rn"], e["ra"], e["rs"]]
        if op != "addsub_f32" and not (e["rx"] <= 3 and 4 <= e["ry"] <= 7 and 8 <= e["rxa"] <= 11 and
                                       12 <= e["rya"] <= 15):
            return None
        if len(set(dst)) != len(dst):
            return None
        return e
    if "," in re.sub(r"\([^()]*\)", "", t):
        return None                                   # other multifunction / compound forms (commas outside parens)
    e3 = v3.text_expect(t)
    if e3 is None or e3["op"] == "jump":              # v3 jump regex is the TRUE/(DB) subset of JUMP_RX
        return None
    e = blank(e3["op"])
    e.update(e3)
    return e


def parse_cases_v4(path: Path, ops: tuple = OPS, compute: set = COMPUTE) -> list[dict]:
    raw = path.read_bytes()
    check(b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf"), f"{path}: CR/BOM")
    text = raw.decode("utf-8")
    check(text.endswith("\n"), f"{path}: final LF")
    lines = text[:-1].split("\n")
    hdr = lines[0].split("\t")
    base = "word status op cond rn rx ry ireg imm delayed ra rs rxa rya".split()
    check(hdr[:14] == base, f"{path}: header {lines[0]!r}")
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
            check(f[2:14] == ["---"] * 12 or all(x in ("-", "---") for x in f[2:14]), f"{path}:{n}: error row fields")
            rows.append(dict(line=n, word=w, status=st))
            continue
        op, cond = f[2], f[3]
        check(op in ops, f"{path}:{n}: op {op!r}")
        check(cond in CONDS and (cond == "always" or op in compute or op in ("jump", "jump_pc")), f"{path}:{n}: cond {cond!r}")
        exp = blank(op)
        exp["cond"] = cond
        for k, v in zip(base[4:], f[4:14]):
            if v == "-":
                continue
            if k == "imm":
                check(re.fullmatch(r"[0-9a-f]{8}", v) is not None, f"{path}:{n}: imm {v!r}")
                exp[k] = int(v, 16)
            else:
                check(re.fullmatch(r"0|[1-9][0-9]?", v) is not None, f"{path}:{n}: {k}={v!r}")
                exp[k] = int(v)
        check(op not in ("jump", "jump_pc") or exp["imm"] < 1 << 24, f"{path}:{n}: jump target")
        check(op in ("jump", "jump_pc") or exp["delayed"] == 0, f"{path}:{n}: delayed only for jump")
        rows.append(dict(line=n, word=w, status=st, exp=exp))
    return rows


V4W_HDR = ["kernel", "line", "pm_addr", "text", "linked_word"]


def v4_kernels(root: Path) -> dict:
    ks: dict = {}
    for r in read_tsv(root / "research/g21k/fixtures/v4_words.tsv", V4W_HDR):
        ks.setdefault(r["kernel"], []).append(dict(addr=int(r["pm_addr"], 16), word=r["linked_word"], text=r["text"]))
    check(set(ks) == set(SLOTS), f"v4 kernels {sorted(ks)} != model {sorted(SLOTS)}")
    for name, ws in ks.items():
        check([w["addr"] for w in ws] == list(range(ENTRY, ENTRY + len(ws))), f"{name}: PM not contiguous")
        for w in ws:
            check(re.fullmatch(r"[0-9a-f]{12}", w["word"]) is not None, f"{name}: word {w['word']!r}")
            check(text_expect(w["text"]) is not None, f"{name}: listing line outside v0.4: {w['text']!r}")
    return ks


def dests(words: list[dict]) -> set:
    out = set()
    for w in words:
        e = text_expect(w["text"])
        if e["op"] in ("dm_load", "dm_load_abs", "load_imm", "mul_f32", "mul_ssfr", "add_f32", "sub_f32",
                       "pass_f32", "add_i32", "mf_mul_add", "mf_mul_sub", "mf_mul_addsub"):
            out.add(e["rn"])
        if e["op"] in MF:
            out |= {e["ra"]} | ({e["rs"]} if e["op"] in ("addsub_f32", "mf_mul_addsub") else set())
    return out


# ----------------------------------------------------------------- context / oracle
class Ctx:
    def __init__(self, a):
        self.root, self.work = Path(a.root), Path(a.work)
        self.work.mkdir(parents=True, exist_ok=True)
        self.runner = Runner(a.runner)
        self.summary: dict = {}

    def oracle(self, mode: str) -> dict:
        p = subprocess.run([sys.executable, "-I", "-B", str(self.root / "oracle/generate_v4.py"), "--seed",
                            str(SEED), "--count", str(COUNT), "--mode", mode], capture_output=True, timeout=1800)
        check(p.returncode == 0, f"oracle v4 {mode} failed: {p.stderr[:300]!r}")
        (self.work / f"oracle-v4-{mode}.json").write_bytes(p.stdout)
        digest = hashlib.sha256(p.stdout).hexdigest()
        pin = ORACLE_V4_SHA256[mode]
        check(pin is not None, f"oracle v4 {mode} hash not pinned yet (got {digest})")
        check(digest == pin, f"oracle v4 {mode} sha256 {digest} != pinned {pin}")
        doc = json.loads(p.stdout)
        check(doc.get("schema") == {"ops": "lab.v4ops.v1", "kernels": "lab.v4kernels.v1"}[mode], "oracle schema")
        return doc


def oracle_ops(ctx: Ctx) -> list[dict]:
    rows, per = [], {}
    for k, r in enumerate(ctx.oracle("ops")["rows"]):
        op = r["op"]
        check(op in MF, f"op row {k}: {op!r}")
        xm = None if op == "addsub_f32" else h8(r["xm"])
        ym = None if op == "addsub_f32" else h8(r["ym"])
        check(op != "addsub_f32" or (r["xm"], r["ym"]) == ("-", "-"), f"op row {k}: addsub xm/ym")
        xa, ya, si = h8(r["xa"]), h8(r["ya"]), h5(r["status_in"])
        mine = mf_model(op, xm, ym, xa, ya, si)
        c = per.setdefault(op, [0, 0])
        if r["result"] is None:
            check(r["status_out"] is None and r.get("error") == "unsupported_number", f"op row {k}: rejected format")
            check(mine is None, f"op row {k} {r}: oracle rejects, coordinator model gives {mine}")
            c[1] += 1
            rows.append(dict(op=op, xm=xm, ym=ym, xa=xa, ya=ya, si=si, res=None))
            continue
        res = {kk: h8(vv) for kk, vv in r["result"].items()}
        so = h5(r["status_out"])
        check(mine == (res, so), f"op row {k} {r}: coordinator model gives {mine}")
        c[0] += 1
        rows.append(dict(op=op, xm=xm, ym=ym, xa=xa, ya=ya, si=si, res=(res, so)))
    for op in MF:
        ok, rej = per.get(op, [0, 0])
        check(ok >= 64 and rej >= 32, f"oracle ops: {op} ok {ok} rejected {rej}")
    ctx.summary["oracle_ops"] = {o: v for o, v in sorted(per.items())}
    return rows


def oracle_kernels(ctx: Ctx) -> list[dict]:
    rows, per, branches = [], {}, {}
    for k, r in enumerate(ctx.oracle("kernels")["rows"]):
        name = r["kernel"]
        check(name in SLOTS, f"kernel row {k}: {name!r}")
        slots = SLOTS[name]
        want_in = {s for s, kind, _ in slots if kind != "out"}
        check(set(r["inputs"]) == want_in, f"kernel row {k}: inputs {sorted(r['inputs'])} != {sorted(want_in)}")
        inputs = {s: h8(v) for s, v in r["inputs"].items()}
        res = {si: kernel_model(name, inputs, si) for si in (0, 0x7FFFF)}
        c = per.setdefault(name, [0, 0])
        if r["out"] is None:
            check(r.get("error") == "unsupported_number" and r["steps"] is None and r["state"] is None,
                  f"kernel row {k}: rejected format")
            check(res[0] is None and res[0x7FFFF] is None, f"kernel row {k} {r}: model gives {res[0]}")
            c[1] += 1
            rows.append(dict(kernel=name, inputs=inputs, res=None))
            continue
        out = {s: h8(v) for s, v in r["out"].items()}
        state = {s: h8(v) for s, v in r["state"].items()}
        check(set(out) == {s for s, kind, _ in slots if kind == "out"}, f"kernel row {k}: out slots")
        check(set(state) == {s for s, kind, _ in slots if kind == "state"}, f"kernel row {k}: state slots")
        check(isinstance(r["steps"], int), f"kernel row {k}: steps")
        for si, key in ((0, "status_out_00000"), (0x7FFFF, "status_out_7ffff")):
            check(res[si] is not None and res[si][:4] == (out, state, r["steps"], h5(r[key])),
                  f"kernel row {k} {name} init {si:05x}: model {res[si]} != oracle {r}")
        c[0] += 1
        b = res[0][4]
        if b is not None:
            branches.setdefault(name, {}).setdefault(str(b), 0)
            branches[name][str(b)] += 1
        rows.append(dict(kernel=name, inputs=inputs, res=res))
    check(set(per) == set(SLOTS), "oracle kernels: missing kernels")
    for name, (ok, rej) in per.items():
        check(ok >= 64, f"oracle kernels: {name} has only {ok} in-domain rows")
    for name in ("clip_hi", "clip_lo_gain", "phase_wrap"):
        b = branches.get(name, {})
        check(b.get("True", 0) >= 16 and b.get("False", 0) >= 16, f"oracle kernels: {name} branch coverage {b}")
    check(set(branches.get("repeat_gain", {})) == {str(n) for n in range(1, 9)},
          f"oracle kernels: repeat_gain n coverage {branches.get('repeat_gain')}")
    ctx.summary["oracle_kernel_rows"] = {n: v for n, v in sorted(per.items())}
    ctx.summary["oracle_kernel_branches"] = branches
    return rows


# ----------------------------------------------------------------- machine setup
def kernel_lines(name: str, words: list[dict], inputs: dict, i7: int, st: int, seed: int, *,
                 replace: dict | None = None, slots: list | None = None):
    g = splitmix(seed)
    rnd = lambda: next(g) & 0xFFFFFFFF
    L = ["reset"] + [f"pm {w['addr']:06x} {(replace or {}).get(w['addr'], w['word'])}" for w in words]
    dm, regions = {}, {}
    for base in (0xC0F0, 0xC1F0, 0xC2F0, 0xC2F8):      # guard windows, r/w, random
        for a in range(base, base + 0x20):
            regions[a] = (1, 1)
            dm[a] = rnd()
    for s, kind, b in (slots or SLOTS[name]):
        if kind in ("in", "out"):
            for a in (b, b + 1):
                regions[a] = (1, 0) if kind == "in" else (1, 1)
                dm[a] = rnd()
            if kind == "in":
                dm[b + i7] = inputs[s]
        elif kind == "param":
            regions[b] = (1, 0)
            dm[b] = inputs[s]
        else:
            regions[b] = (1, 1)
            dm[b] = inputs[s]
    for a in sorted(regions):
        r, w = regions[a]
        L.append(f"region {a:08x} {a:08x} {r} {w}")
    L += [f"dm {a:08x} {dm[a]:08x}" for a in sorted(dm)]
    regs = [rnd() for _ in range(16)]
    iregs = [rnd() for _ in range(7)] + [i7]
    L += [f"reg r {n} {v:08x}" for n, v in enumerate(regs)]
    L += [f"reg i {n} {v:08x}" for n, v in enumerate(iregs)]
    L += [f"reg l {n} 00000000" for n in range(8)]
    L += [f"status {st:05x}", f"pc {ENTRY:06x}"]
    return L, dict(r=regs, i=iregs, l=[0] * 8, st=st, pc=ENTRY, pend=(0, 0), dm=dm)


def expected_after(name: str, init: dict, i7: int, out: dict, state: dict, st: int, slots: list | None = None) -> dict:
    want = dict(init, dm=dict(init["dm"]), st=st, pc=STOP, pend=(0, STOP))
    for s, kind, b in (slots or SLOTS[name]):
        if kind == "out":
            want["dm"][b + i7] = out[s]
        if kind == "state":
            want["dm"][b] = state[s]
    return want


def exec_line(op, cond="always", rn=0, rx=0, ry=0, ireg=0, imm=0, delayed=0, ra=0, rs=0, rxa=0, rya=0) -> str:
    return f"exec {op} {cond} {rn} {rx} {ry} {ireg} {imm:08x} {delayed} {ra} {rs} {rxa} {rya}"


# ----------------------------------------------------------------- commands
def cmd_tsv(ctx: Ctx) -> None:
    rows = parse_cases_v4(ctx.root / "decoder/cases_v4.tsv")
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    ops = set()
    for r, rep in zip(rows, out):
        st, got = decode_fields(rep)
        check(st == r["status"], f"cases_v4.tsv:{r['line']} {r['word']}: decoder {st}, TSV {r['status']}")
        if st == "ok":
            check(got == r["exp"], f"cases_v4.tsv:{r['line']} {r['word']}: decoder {got} != TSV {r['exp']}")
            ops.add(r["exp"]["op"])
    check(ops == set(OPS), f"cases_v4.tsv lacks positive rows for {sorted(set(OPS) - ops)}")
    ctx.summary.update(cases_v4_rows=len(rows), cases_v4_ok=sum(r["status"] == "ok" for r in rows))


def cmd_asm(ctx: Ctx) -> None:
    """External encoder: every asm21k word we hold (v3 corpus, A8, V4 kernels, v4 corpus) vs lab::v4::decode."""
    rows = []
    for name, ws in v4_kernels(ctx.root).items():
        rows += [dict(text=w["text"], word=w["word"], where=f"v4:{name}@{w['addr']:06x}") for w in ws]
    n_v4 = len(rows)
    for name, ws in v3.a8_kernels(ctx.root).items():
        rows += [dict(text=w["text"], word=w["word"], where=f"a8:{name}@{w['addr']:06x}") for w in ws]
    for f in ("asm21k_words.tsv", "asm21k_words_v4.tsv"):
        for r in read_tsv(ctx.root / "research/g21k/fixtures" / f, ["source", "line", "text", "word"]):
            rows.append(dict(text=r["text"], word=r["word"], where=f"{r['source']}:{r['line']}"))
    rej_hdr = ["expect", "got", "match", "word", "tr_word", "tr_verdict", "text", "message", "reason"]
    n_rej = 0
    for r in read_tsv(ctx.root / "research/g21k/fixtures/asm21k_reject_v4.tsv", rej_hdr):
        if r["got"] == "accept":                      # words asm21k emits for forms outside (or inside) v0.4
            check(re.fullmatch(r"[0-9a-f]{12}", r["word"]) is not None, f"reject_v4 word {r['word']!r}")
            rows.append(dict(text=r["text"], word=r["word"], where=f"reject_v4:{r['text']}"))
            n_rej += 1
    check(n_rej >= 40, f"asm: only {n_rej} accepted words in asm21k_reject_v4.tsv")
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    pos, neg, newpos = 0, 0, {}
    for r, rep in zip(rows, out):
        st, got = decode_fields(rep)
        e = text_expect(r["text"])
        where = f"{r['where']} {r['text']!r} {r['word']} -> {rep!r}"
        if e is None:
            check(st != "ok", f"v4 decoder accepts a word outside v0.4: {where}")
            neg += 1
            continue
        check(st == "ok", f"v4 decoder rejects an in-subset asm21k word: {where}")
        for k, v in e.items():
            check(v is None or got[k] == v, f"field {k}={got[k]} expected {v}: {where}")
        pos += 1
        if e["op"] in MF or (e["op"] == "jump" and (e["cond"] != "always" or not e["delayed"])):
            key = e["op"] if e["op"] in MF else f"jump_{e['cond']}_{'db' if e['delayed'] else 'nd'}"
            newpos[key] = newpos.get(key, 0) + 1
    for op in MF:
        check(newpos.get(op, 0) >= 3, f"asm: only {newpos.get(op, 0)} asm21k words for {op}")
    for c in CONDS:
        for d in ("db", "nd"):
            check(c == "always" and d == "db" or newpos.get(f"jump_{c}_{d}", 0) >= 1, f"asm: no asm21k word for jump {c} {d}")
    ctx.summary.update(asm_rows=len(rows), v4_kernel_words=n_v4, reject_v4_accepted_words=n_rej, asm_agree_ok=pos, asm_agree_rejected=neg,
                       asm_new_forms=dict(sorted(newpos.items())))


def pick_regs(op: str, g) -> dict:
    """Random register assignment respecting the banks; destinations distinct, may alias sources."""
    nxt = lambda n: next(g) % n
    f = dict(rx=nxt(4), ry=4 + nxt(4), rxa=8 + nxt(4), rya=12 + nxt(4))
    if op == "addsub_f32":
        f["rxa"] = nxt(16)
        f["rya"] = (f["rxa"] + 1 + nxt(15)) % 16
        f["rx"] = f["ry"] = 0
    pool = list(range(16))
    srcs = [f["rx"], f["ry"], f["rxa"], f["rya"]] if op != "addsub_f32" else [f["rxa"], f["rya"]]
    dst = []
    for _ in range(3 if op == "mf_mul_addsub" else 2):
        c = srcs[nxt(len(srcs))] if nxt(3) == 0 else pool[nxt(16)]   # 1/3: alias a source register
        while c in dst:
            c = (c + 1) % 16
        dst.append(c)
    if op in ("mf_mul_add", "mf_mul_sub"):
        f.update(rn=dst[0], ra=dst[1], rs=0)
    elif op == "addsub_f32":
        f.update(rn=0, ra=dst[0], rs=dst[1])
    else:
        f.update(rn=dst[0], ra=dst[1], rs=dst[2])
    return f


def cmd_ops(ctx: Ctx) -> None:
    rows = oracle_ops(ctx)
    g = splitmix(SEED * 17)
    L, meta, alias = [], [], 0
    for k, r in enumerate(rows):
        regs = [next(g) & 0xFFFFFFFF for _ in range(16)]
        f = pick_regs(r["op"], g)
        if r["op"] != "addsub_f32":
            regs[f["rx"]], regs[f["ry"]] = r["xm"], r["ym"]
        regs[f["rxa"]], regs[f["rya"]] = r["xa"], r["ya"]
        srcs = {f["rx"], f["ry"], f["rxa"], f["rya"]} if r["op"] != "addsub_f32" else {f["rxa"], f["rya"]}
        alias += bool({f["rn"], f["ra"], f["rs"]} & srcs) and r["op"] != "addsub_f32" or \
            bool({f["ra"], f["rs"]} & srcs) and r["op"] == "addsub_f32"
        L += ["reset"] + [f"reg r {n} {v:08x}" for n, v in enumerate(regs)] + [f"status {r['si']:05x}"]
        L.append(exec_line(r["op"], **f))
        L.append("dump")
        meta.append((len(L) - 2, r, regs, f))
    out = ctx.runner.run(L)
    for idx, r, regs, f in meta:
        got = parse_dump(out[idx + 1])
        want_r, want_st = list(regs), r["si"]
        where = f"ops {r['op']} xm={r['xm']} ym={r['ym']} xa={r['xa']:08x} ya={r['ya']:08x} regs={f}"
        if r["res"] is None:
            check(out[idx] == "exec unsupported_number", f"{where}: {out[idx]}")
        else:
            check(out[idx] == "exec ok", f"{where}: {out[idx]}")
            res, want_st = r["res"]
            for key, reg in (("m", "rn"), ("a", "ra"), ("s", "rs")):
                if key in res:
                    want_r[f[reg]] = res[key]
        check(got["r"] == want_r, f"{where}: regs {got['r']} != {want_r}")
        check(got["st"] == want_st, f"{where}: status {got['st']:05x} != {want_st:05x}")
    check(alias >= len(meta) // 5, f"ops: too few destination/source aliases ({alias})")
    ctx.summary.update(ops_execs=len(meta), ops_aliased=alias)


def cmd_jumps(ctx: Ctx) -> None:
    """Jump semantics per DOMAIN_V4 (execute/step split, conditions, bad_sequence) and false-condition mf."""
    g = splitmix(SEED * 19)
    L, meta = [], []
    BAD = 0x7F800000
    for c in CONDS:
        for flags in range(16):                       # az, an, av, af combinations
            st = (next(g) & 0x7FFFF) & ~(B["az"] | B["an"] | B["av"] | B["af"])
            st |= sum(B[n] for k, n in enumerate(("az", "an", "av", "af")) if flags >> k & 1)
            for dl in (0, 1):
                for pend in (0, 1, 2):
                    tgt = next(g) & 0xFFFFFF
                    pc = 0x9000 + (next(g) & 0xFF)
                    L += ["reset", f"status {st:05x}", f"pc {pc:06x}", f"pending {pend} {0x8192:06x}"]
                    L += [exec_line("jump", c, imm=tgt, delayed=dl), "dump"]
                    meta.append(("jump", len(L) - 2, c, st, dl, pend, tgt, pc))
            regs = [next(g) & 0xFFFFFFFF for _ in range(16)]
            regs[0], regs[4], regs[8], regs[12] = BAD, ONE, BAD, ONE
            L += ["reset"] + [f"reg r {n} {v:08x}" for n, v in enumerate(regs)] + [f"status {st:05x}"]
            L += [exec_line("mf_mul_addsub", c, rn=1, rx=0, ry=4, ra=2, rs=3, rxa=8, rya=12), "dump"]
            meta.append(("mf", len(L) - 2, c, st, regs))
    out = ctx.runner.run(L)
    seen = set()
    for m in meta:
        kind, idx, c, st = m[:4]
        got = parse_dump(out[idx + 1])
        cv = v3.cond_model(c, st)
        if kind == "jump":
            _, _, _, _, dl, pend, tgt, pc = m
            want = dict(st=st, pc=pc, pend=(pend, 0x8192))
            if pend:
                res = "bad_sequence"
            elif cv is None:
                res = "unsupported_state"
            else:
                res = "ok"
                if cv and dl:
                    want["pend"] = (2, tgt)
                elif cv:
                    want["pc"] = tgt
            where = f"jump {c} st={st:05x} db={dl} pend={pend}"
            check(out[idx] == f"exec {res}", f"{where}: {out[idx]} != exec {res}")
            check({k: got[k] for k in want} == want, f"{where}: state {({k: got[k] for k in want})} != {want}")
            seen.add((c, res, dl, bool(cv)))
        else:
            regs = m[4]
            res = "unsupported_state" if cv is None else ("ok" if not cv else "unsupported_number")
            where = f"mf cond {c} st={st:05x}"
            check(out[idx] == f"exec {res}", f"{where}: {out[idx]} != exec {res}")
            check(got["r"] == regs and got["st"] == st, f"{where}: state changed")
    for c in ("eq", "lt", "gt"):
        for dl in (0, 1):
            check((c, "ok", dl, True) in seen and (c, "ok", dl, False) in seen, f"jumps coverage {c} {dl}")
    check(any(s[1] == "unsupported_state" for s in seen), "jumps coverage unsupported_state")
    ctx.summary["jump_execs"] = len(meta)


def cmd_kernels(ctx: Ctx) -> None:
    ks = v4_kernels(ctx.root)
    rows = oracle_kernels(ctx)
    L, meta = [], []
    for k, r in enumerate(rows):
        words = ks[r["kernel"]]
        for i7 in (0, 1):
            for si in (0, 0x7FFFF):
                lines, init = kernel_lines(r["kernel"], words, r["inputs"], i7, si, SEED * 1000 + k * 4 + i7 * 2 + (si & 1))
                L += lines + [f"run 008192 {RUN_LIMIT}", "dump"]
                meta.append((len(L) - 2, k, r, i7, si, init, lines))
    out = ctx.runner.run(L)
    redo, okc, rejc = [], 0, 0
    for idx, k, r, i7, si, init, lines in meta:
        name, words = r["kernel"], ks[r["kernel"]]
        where = f"kernel {name} row {k} i7={i7} init={si:05x} inputs={ {s: f'{v:08x}' for s, v in r['inputs'].items()} }"
        got = parse_dump(out[idx + 1])
        if r["res"] is None:
            t = out[idx].split()
            check(t[:2] == ["run", "unsupported_number"], f"{where}: {out[idx]}")
            steps, pc = int(t[2]), int(t[3], 16)
            fw = [w for w in words if w["addr"] == pc]
            check(len(fw) == 1 and text_expect(fw[0]["text"])["op"] in COMPUTE, f"{where}: failing pc {pc:06x}")
            redo.append((lines + [f"run 008192 {steps}", "dump"], got, where))
            rejc += 1
            continue
        o, state, steps, st, _ = r["res"][si]
        check(out[idx] == f"run ok {steps} 008192", f"{where}: {out[idx]} (want {steps} steps)")
        diff_state(where, got, expected_after(name, init, i7, o, state, st), skip_r=dests(words))
        okc += 1
    if redo:
        out2 = ctx.runner.run([x for lines, _, _ in redo for x in lines])
        pos = 0
        for lines, got, where in redo:
            pos += len(lines)
            check(out2[pos - 2].startswith("run step_limit "), f"{where}: replay {out2[pos - 2]}")
            check(parse_dump(out2[pos - 1]) == got, f"{where}: state after rejection != state before failing step")
    ctx.summary.update(kernel_runs_ok=okc, kernel_runs_rejected=rejc)


def cmd_negative(ctx: Ctx) -> None:
    ks = v4_kernels(ctx.root)
    L, meta = [], []
    # repeat_gain n = 0 loops until step_limit (g = 1.0 keeps y in domain)
    for i7 in (0, 1):
        lines, _ = kernel_lines("repeat_gain", ks["repeat_gain"], {"x": 0x3F000000, "g": ONE, "n": 0}, i7, 0, SEED + i7)
        L += lines + [f"run 008192 {RUN_LIMIT}", "dump"]
        meta.append(("loop", len(L) - 2))
    # clip_hi taken nondelayed jump: the suppressed PASS word replaced by invalid words must not matter
    w = ks["clip_hi"]
    jmp = [x for x in w if x["text"].startswith("IF LE JUMP")][0]["addr"]
    for bad in ("ffffffffffff", "000000000001"):
        lines, init = kernel_lines("clip_hi", w, {"x": 0x3F000000, "lim": ONE}, 0, 0, SEED + 7, replace={jmp + 1: bad})
        L += lines + [f"run 008192 {RUN_LIMIT}", "dump"]
        meta.append(("suppressed", len(L) - 2, init, bad))
        lines, _ = kernel_lines("clip_hi", w, {"x": 0x40000000, "lim": ONE}, 0, 0, SEED + 8, replace={jmp + 1: bad})
        L += lines + [f"run 008192 {RUN_LIMIT}", "dump"]
        meta.append(("executed", len(L) - 2, bad))
    # a jump in a delay slot: put the loop jump of repeat_gain into the slot of the final JUMP ret_sync
    rw = ks["repeat_gain"]
    loopj = [x for x in rw if x["text"].startswith("IF NE JUMP")][0]
    ret = [x for x in rw if x["text"].startswith("JUMP ret_sync")][0]
    lines, _ = kernel_lines("repeat_gain", rw, {"x": 0x3F000000, "g": ONE, "n": 1}, 0, 0, SEED + 9,
                            replace={ret["addr"] + 1: loopj["word"]})
    L += lines + [f"run 008192 {RUN_LIMIT}", "dump"]
    meta.append(("slotjump", len(L) - 2, ret["addr"] + 1))
    # execute(): bank violations and coincident destinations are bad_register
    badf = [("mf_mul_add", dict(rn=1, rx=4, ry=4, ra=2, rxa=8, rya=12)), ("mf_mul_add", dict(rn=1, rx=0, ry=3, ra=2, rxa=8, rya=12)),
            ("mf_mul_sub", dict(rn=1, rx=0, ry=4, ra=2, rxa=7, rya=12)), ("mf_mul_sub", dict(rn=1, rx=0, ry=4, ra=2, rxa=8, rya=11)),
            ("mf_mul_add", dict(rn=5, rx=0, ry=4, ra=5, rxa=8, rya=12)), ("addsub_f32", dict(ra=3, rs=3, rxa=1, rya=2)),
            ("addsub_f32", dict(ra=3, rs=4, rxa=16, rya=2)), ("mf_mul_addsub", dict(rn=1, rx=0, ry=4, ra=2, rs=1, rxa=8, rya=12)),
            ("mf_mul_addsub", dict(rn=1, rx=0, ry=4, ra=2, rs=2, rxa=8, rya=12)), ("mf_mul_add", dict(rn=16, rx=0, ry=4, ra=2, rxa=8, rya=12))]
    for op, f in badf:
        L += ["reset", "status 7ffff", exec_line(op, **f), "dump"]
        meta.append(("badreg", len(L) - 2, op, f))
    out = ctx.runner.run(L)
    for m in meta:
        idx = m[1]
        t = out[idx].split()
        if m[0] == "loop":
            check(t[:3] == ["run", "step_limit", str(RUN_LIMIT)], f"negative n=0 loop: {out[idx]}")
        elif m[0] == "suppressed":
            check(out[idx] == "run ok 8 008192", f"negative suppressed {m[3]}: {out[idx]}")
            check(parse_dump(out[idx + 1])["dm"][0xC104] == 0x3F000000, "negative suppressed: output")
        elif m[0] == "executed":
            check(t[0] == "run" and t[1] in ("bad_word", "unsupported") and int(t[3], 16) == jmp + 1,
                  f"negative not-taken path executes the replaced word {m[2]}: {out[idx]}")
        elif m[0] == "slotjump":
            check(t[1] == "bad_sequence" and int(t[3], 16) == m[2], f"negative jump in delay slot: {out[idx]}")
        else:
            check(out[idx] == "exec bad_register", f"negative {m[2]} {m[3]}: {out[idx]}")
            check(parse_dump(out[idx + 1])["st"] == 0x7FFFF, f"negative {m[2]}: status changed")
    ctx.summary["negative_scenarios"] = len(meta)


def cmd_protocol(ctx: Ctx) -> None:
    bad = ["exec nop always 0 0 0 0 00000000 0", "exec nop always 0 0 0 0 00000000 0 0 0 0",
           "exec mf_frob always 0 0 0 0 00000000 0 0 0 0 0", "exec jump always 0 0 0 0 00000000 2 0 0 0 0",
           "decode XYZ", "status 80000", "run 8192", "frob"]
    for b in bad:
        out = ctx.runner.run([b], expect_rc=3)
        check(out[0].startswith("error "), f"runner accepted {b!r}: {out[0]!r}")
    ctx.summary["protocol_rejects"] = len(bad)


def v3ctx(ctx: Ctx):
    c = v3.Ctx.__new__(v3.Ctx)
    c.root, c.work, c.summary = ctx.root, ctx.work / "v3", {}
    c.work.mkdir(parents=True, exist_ok=True)
    c.runner = V3Compat(ctx.runner.exe)
    return c


def cmd_v3(ctx: Ctx, which: str) -> None:
    c = v3ctx(ctx)
    getattr(v3, f"cmd_{which}")(c)
    ctx.summary.update({f"v3_{k}": v for k, v in c.summary.items()})


def cmd_selftest(_a) -> None:
    eq = lambda a, b, m: check(a == b, f"selftest {m}: {a!r} != {b!r}")
    one, two, half, m1 = 0x3F800000, 0x40000000, 0x3F000000, 0xBF800000
    af, an = B["af"], B["an"]
    eq(mf_model("mf_mul_add", two, half, one, one, 0), ({"m": one, "a": two}, af), "mul ∥ add")
    eq(mf_model("mf_mul_sub", m1, half, one, two, 0), ({"m": 0xBF000000, "a": m1}, af | an | B["mn"]), "mul ∥ sub")
    eq(mf_model("addsub_f32", None, None, one, two, 0x7FFFF), ({"a": 0x40400000, "s": m1}, 0x7FFFF & ~(
        B["az"] | B["av"] | B["ac"] | B["as"] | B["ai"])), "dual: an ORed, mul untouched")
    eq(mf_model("addsub_f32", None, None, one, one, 0), None, "dual: x - x rejected")
    eq(mf_model("mf_mul_addsub", 0x7F000000, two, one, half, 0), None, "mul overflow rejects all")
    eq(mf_model("mf_mul_add", 0, one, one, one, 0x7FFFF)[0], {"m": 0, "a": two}, "+0 product in mf")
    eq(mf_model("mf_mul_add", one, one, one, 0x33800000, 0)[0]["a"], one, "tie in mf alu")
    eq(text_expect("F0 = F1 * F4, F8 = F8 + F12, F9 = F8 - F12;"),
       dict(blank("mf_mul_addsub"), rn=0, rx=1, ry=4, ra=8, rxa=8, rya=12, rs=9), "text mf_mul_addsub")
    eq(text_expect("F2 = F0 + F1, F3 = F0 - F1;"), dict(blank("addsub_f32"), ra=2, rs=3, rxa=0, rya=1), "text dual")
    eq(text_expect("F2 = F0 + F1, F3 = F1 - F0;"), None, "dual with swapped operands is not the form")
    eq(text_expect("F2 = F4 * F0, F9 = F8 + F12;"), None, "bank violation")
    eq(text_expect("F2 = F0 * F4, F2 = F8 + F12;"), None, "coincident destinations")
    eq(text_expect("IF LE JUMP clip_hi_keep;"), dict(blank("jump"), cond="le", imm=None), "text cond jump")
    eq(text_expect("JUMP 0x8192 (DB);"), dict(blank("jump"), imm=0x8192, delayed=1), "text jump db")
    eq(text_expect("JUMP (PC, 4);"), None, "pc-relative outside")
    eq(text_expect("JUMP target (LA);"), None, "LA outside")
    eq(text_expect("IF AV JUMP target;"), None, "other condition outside")
    eq(text_expect("R0 = R1 * R2 (SSFR), R8 = R8 + R12;"), None, "fixed mf outside")
    eq(text_expect("F1 = PASS F2;")["op"], "pass_f32", "v3 form via v3 parser")
    eq(text_expect("R1 = DM(0xC100, I7);")["op"], "dm_load", "comma inside parens is not compound")
    eq(text_expect("F0 = F1 * F2, DM(I0, M0) = F3;"), None, "compute with move outside")
    r = kernel_model("clip_hi", {"x": half, "lim": one}, 0)
    eq(r, ({"out": half}, {}, 8, af | an, True), "clip_hi taken")
    r = kernel_model("clip_hi", {"x": two, "lim": one}, 0)
    eq(r, ({"out": one}, {}, 9, af, False), "clip_hi not taken: PASS lim")
    r = kernel_model("repeat_gain", {"x": one, "g": two, "n": 3}, 0)
    eq(r[:3], ({"out": 0x41000000}, {}, 4 + 12 + 3), "repeat_gain n=3")
    eq(r[3], B["az"] | B["ac"], "repeat_gain final status: az ac (af=0), mul mn=0")
    eq(kernel_model("phase_wrap", {"phase": 0x3F400000, "dp": 0x3E800000}, 0), None, "phase_wrap s=1 rejected")
    eq(kernel_model("phase_wrap", {"phase": 0x3F600000, "dp": 0x3E800000}, 0)[:3],
       ({"out": 0x3E000000}, {"phase": 0x3E000000}, 10), "phase_wrap wrap")
    eq(kernel_model("clip_lo_gain", {"x": half, "floor": one, "h": two}, 0)[:3], ({"out": two}, {}, 11), "clip_lo floor")
    eq(kernel_model("ms_gain", {"l": one, "r": two, "x": half, "g": two}, 0)[0],
       {"mid": 0x40400000, "side": m1, "y": one}, "ms_gain")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["selftest", "tsv", "asm", "ops", "jumps", "kernels", "negative", "protocol",
                                        "v3-ops", "v3-cond", "v3-kernels"])
    ap.add_argument("--runner")
    ap.add_argument("--root")
    ap.add_argument("--work")
    a = ap.parse_args()
    try:
        if a.command == "selftest":
            cmd_selftest(a)
            print("PASS integration.v4.selftest")
            return 0
        check(bool(a.runner and a.root and a.work), "--runner --root --work required")
        ctx = Ctx(a)
        if a.command.startswith("v3-"):
            cmd_v3(ctx, a.command[3:])
        else:
            globals()[f"cmd_{a.command}"](ctx)
        (ctx.work / f"summary-v4-{a.command}.json").write_text(json.dumps(ctx.summary, indent=1) + "\n")
        print(f"PASS integration.v4.{a.command}: {json.dumps(ctx.summary)}")
        return 0
    except Fail as e:
        print(f"FAIL integration.v4.{a.command}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
