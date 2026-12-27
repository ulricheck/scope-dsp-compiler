#!/usr/bin/env python3
"""G3g integration driver for contract v0.8 (D-027). Coordinator-owned.

Three-way check as G3f: asm21k words vs lab::v8::decode, the pinned oracle (oracle/generate_v8.py) vs the
coordinator model below (exact integer/rational arithmetic, built on g3v7..g3v3), all run through lab_machine v8
via lab_runner_v8. The v0.7…v0.3 suites are re-run on the v8 machine (the runner protocol is unchanged).

Commands: selftest tsv asm ops kernels negative protocol
          v7-loops v7-ops v7-kernels v7-negative v6-ops v6-branches v6-kernels v6-negative
          v5-ops v5-jumps v5-kernels v5-negative v4-ops v4-jumps v4-kernels v3-ops v3-cond v3-kernels
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import g3v3 as v3
import g3v4 as v4
import g3v5 as v5
import g3v6 as v6
import g3v7 as v7
from g3v3 import Fail, check, splitmix, parse_dump, diff_state, read_tsv, h5, h8, s32, B, set_alu

SEED = 21065
COUNT = 1024
ORACLE_V8_SHA256 = {"ops": "3d0cba3e1ea1cc66532f09b51ada00708a3f97d9df0a0e768b570b7593385b6e",
                    "kernels": "f8a40694660b9eb36d6403e28c16c2e3d72c34debc25cb4ade08db700117b1f2"}
STOP, ENTRY, RUN_LIMIT = 0x8192, 0x9000, 128
M32 = 0xFFFFFFFF
NEW_FIX = ("sub_i32", "add_ci_i32", "sub_ci_i32", "pass_i32", "comp_i32", "and_i32", "or_i32", "xor_i32", "not_i32",
           "min_i32", "max_i32", "clip_i32")
NEW_FLT = ("abs_f32", "neg_f32", "min_f32", "max_f32")
NEW_CVT = ("fix_f32", "trunc_f32", "fix_by_f32", "trunc_by_f32", "float_i32", "float_by_i32")
NEW = NEW_FIX + NEW_FLT + NEW_CVT
OPS = v7.OPS + NEW
COMPUTE = set(v7.COMPUTE) | set(NEW)
UNARY = {"pass_i32", "not_i32", "abs_f32", "neg_f32", "fix_f32", "trunc_f32", "float_i32"}
CARRY = ("sub_i32", "add_ci_i32", "sub_ci_i32")


def fields(op: str) -> tuple:
    return ("rx", "ry") if op == "comp_i32" else ("rn", "rx") if op in UNARY else ("rn", "rx", "ry")


blank = v7.blank
exec_e = v7.exec_e
decode_fields = v7.decode_fields


# ----------------------------------------------------------------- DOMAIN_V8 model
def _pow2(k: int) -> Fraction:
    return Fraction(2) ** k


def rz32(v: Fraction) -> int:
    """binary32 bits of nonzero v rounded toward zero; caller guarantees 2^-126 <= |v| < 2^128."""
    sign, a = (1, -v) if v < 0 else (0, v)
    E = a.numerator.bit_length() - a.denominator.bit_length()
    if _pow2(E) > a:
        E -= 1
    if _pow2(E + 1) <= a:
        E += 1
    check(-126 <= E <= 127, "internal: rz32 range")
    sc = a / _pow2(E - 23)
    q = sc.numerator // sc.denominator
    check(1 << 23 <= q < 1 << 24, "internal: rz32 significand")
    return (sign << 31) | ((E + 127) << 23) | (q - (1 << 23))


def rne_int(v: Fraction) -> int:
    q = v.numerator // v.denominator                   # floor
    rem = v - q
    if rem > Fraction(1, 2) or (rem == Fraction(1, 2) and q & 1):
        q += 1
    return q


def op8(op: str, x: int, y: int, st: int):
    """(result or None for comp_i32, new status) or None (unsupported_number), for a v0.8 op, unconditional."""
    c = 1 if st & B["ac"] else 0
    if op in CARRY:
        yy, cin = {"sub_i32": ((~y) & M32, 1), "add_ci_i32": (y, c), "sub_ci_i32": ((~y) & M32, c)}[op]
        t = x + yy + cin
        r = t & M32
        exact = {"sub_i32": s32(x) - s32(y), "add_ci_i32": s32(x) + s32(y) + c, "sub_ci_i32": s32(x) - s32(y) + c - 1}[op]
        av = int(not -(1 << 31) <= exact < 1 << 31)
        check(av == int(exact != s32(r)), "internal: av")
        return r, set_alu(st, az=int(r == 0), an=r >> 31, af=0, av=av, ac=int(t >> 32 != 0)) | (B["aos"] if av else 0)
    if op == "comp_i32":
        return None, set_alu(st, az=int(x == y), an=int(s32(x) < s32(y)), af=0)
    if op in NEW_FIX:
        if op == "clip_i32":
            if x == 0x80000000 or y == 0x80000000:
                return None
            sx, ay = s32(x), abs(s32(y))
            r = (sx if abs(sx) < ay else ay if sx > 0 else -ay if sx < 0 else 0) & M32
        else:
            r = {"pass_i32": x, "and_i32": x & y, "or_i32": x | y, "xor_i32": x ^ y, "not_i32": (~x) & M32,
                 "min_i32": x if s32(x) <= s32(y) else y, "max_i32": x if s32(x) >= s32(y) else y}[op]
        return r, set_alu(st, az=int(r == 0), an=r >> 31, af=0)
    if op in NEW_FLT:
        fx = v3.f32_val(x)
        if fx is None:
            return None
        if op == "abs_f32":
            r = x & 0x7FFFFFFF
            return r, set_alu(st, az=int(r == 0), an=0) | (B["as"] if x >> 31 else 0)
        if op == "neg_f32":
            if x == 0:
                return None                              # -0 result
            r = x ^ 0x80000000
            return r, set_alu(st, an=r >> 31)
        fy = v3.f32_val(y)
        if fy is None:
            return None
        r = (x if fx <= fy else y) if op == "min_f32" else (x if fx >= fy else y)
        return r, set_alu(st, az=int(r == 0), an=r >> 31)
    check(op in NEW_CVT, f"internal: op8 {op}")
    s = s32(y) if op.endswith("_by_f32") or op == "float_by_i32" else 0
    if not -128 <= s <= 127:
        return None
    if op.startswith("float"):
        sx = s32(x)
        if sx == 0:
            return 0, set_alu(st, az=1, an=0)
        v = sx * _pow2(s)
        if not _pow2(-126) <= abs(v) < _pow2(128):
            return None
        r = rz32(v)
        return r, set_alu(st, an=r >> 31)
    fx = v3.f32_val(x)
    if fx is None:
        return None
    v = fx * _pow2(s)
    if v != 0 and not _pow2(-126) <= abs(v) < _pow2(31):
        return None
    if op.startswith("trunc") and -1 < v < 0:
        return None                                      # DOMAIN_V8 §4 amendment (HV-truncneg)
    q = rne_int(v) if op.startswith("fix") else int(v)    # int(Fraction) truncates toward zero
    check(-(1 << 31) <= q < 1 << 31, "internal: conversion range")
    return q & M32, set_alu(st, az=int(q == 0), an=int(q < 0))


_v6_compute_model = v6.compute_model


def compute_model(e: dict, regs: list[int], st: int):
    """(regs, status) after one unconditional in-scope compute, or None (unsupported_number)."""
    op = e["op"]
    if op not in NEW:
        return _v6_compute_model(e, regs, st)
    res = op8(op, regs[e["rx"]], regs[e["ry"]] if "ry" in fields(op) else 0, st)
    if res is None:
        return None
    r = list(regs)
    if op != "comp_i32":
        r[e["rn"]] = res[0]
    return r, res[1]


def compute_exec_model(e: dict, regs: list[int], st: int):
    """execute() of a standalone compute: (error, regs, status, computed)."""
    if any(e[k] > 15 for k in fields(e["op"])):
        return "bad_register", regs, st, False
    cv = v3.cond_model(e["cond"], st)
    if cv is None:
        return "unsupported_state", regs, st, False
    if not cv:
        return "ok", regs, st, False
    res = compute_model(e, regs, st)
    if res is None:
        return "unsupported_number", regs, st, False
    return "ok", res[0], res[1], True


class KM(v4.KM):
    def f(self, op: str, x: int, y: int = 0):
        r = op8(op, x, y, self.st) if op in NEW else v3.op_model(op, x, y, self.st)
        if r is None:
            raise v4.Rej(op)
        self.st = r[1]
        return r[0]


SLOTS = {
    "cvt_gain": [("x", "in", 0xC100), ("g", "param", 0xC300), ("out", "out", 0xC104)],
    "clamp_i": [("x", "in", 0xC100), ("lo", "param", 0xC300), ("hi", "param", 0xC302), ("k", "param", 0xC304),
                ("q", "out", 0xC104), ("c", "out", 0xC106)],
    "carry64": [("a", "in", 0xC100), ("b", "param", 0xC300), ("lo", "state", 0xC200), ("hi", "state", 0xC202),
                ("d", "out", 0xC104)],
    "rect_lim": [("x", "in", 0xC100), ("lim", "param", 0xC300), ("s", "param", 0xC302), ("y", "out", 0xC104),
                 ("q", "out", 0xC106), ("f", "out", 0xC108)],
}


def kernel_model(name: str, v: dict, st: int):
    """(out, state, steps, status, branch) or None (unsupported_number). Follows V8-KERNELS listings."""
    k = KM(st)
    br = None
    try:
        if name == "cvt_gain":
            f3 = k.f("float_by_i32", v["x"], 0xFFFFFFE1)
            f3 = k.f("mul_f32", f3, v["g"])
            out, state, steps = {"out": k.f("fix_by_f32", f3, 31)}, {}, 11
        elif name == "clamp_i":
            t = k.f("max_i32", v["x"], v["lo"])
            t = k.f("min_i32", t, v["hi"])
            r4 = k.f("and_i32", t, v["k"])
            r5 = k.f("xor_i32", t, v["k"])
            r5 = k.f("not_i32", r5)
            r4 = k.f("or_i32", r4, r5)
            r6 = k.f("clip_i32", t, v["k"])
            out, state, steps = {"q": r4, "c": r6}, {}, 16
        elif name == "carry64":
            r0 = k.f("add_i32", v["lo"], v["a"])
            r1 = k.f("add_ci_i32", v["hi"], v["b"])
            k.f("sub_i32", r0, v["a"])
            r5 = k.f("sub_ci_i32", r1, v["b"])
            out, state, steps = {"d": r5}, {"lo": r0, "hi": r1}, 14
        elif name == "rect_lim":
            f2 = k.f("abs_f32", v["x"])
            f2 = k.f("min_f32", f2, v["lim"])
            f3 = k.f("neg_f32", f2)
            f3 = k.f("max_f32", f3, v["x"])
            k.f("comp_f32", v["x"], v["lim"])
            br = k.cond("gt")
            if br:
                f3 = k.f("pass_f32", f2)
            r4 = k.f("trunc_by_f32", f3, v["s"])
            f6 = k.f("float_i32", r4)
            out, state, steps = {"y": f3, "q": r4, "f": f6}, {}, 17
        else:
            raise Fail(f"unknown kernel {name}")
    except v4.Rej:
        return None
    return out, state, steps, k.st, br


# ----------------------------------------------------------------- text
N = r"(\d{1,2})"
CND = v4.CND
NEW_TEXT = [(op, re.compile(rf"^{CND}{pat};$")) for op, pat in (
    ("sub_ci_i32", rf"R{N} = R{N} - R{N} \+ CI - 1"),
    ("add_ci_i32", rf"R{N} = R{N} \+ R{N} \+ CI"),
    ("sub_i32", rf"R{N} = R{N} - R{N}"),
    ("comp_i32", rf"COMP ?\(R{N}, ?R{N}\)"),
    ("pass_i32", rf"R{N} = PASS R{N}"),
    ("and_i32", rf"R{N} = R{N} AND R{N}"),
    ("or_i32", rf"R{N} = R{N} OR R{N}"),
    ("xor_i32", rf"R{N} = R{N} XOR R{N}"),
    ("not_i32", rf"R{N} = NOT R{N}"),
    ("min_i32", rf"R{N} = MIN ?\(R{N}, ?R{N}\)"),
    ("max_i32", rf"R{N} = MAX ?\(R{N}, ?R{N}\)"),
    ("clip_i32", rf"R{N} = CLIP R{N} BY R{N}"),
    ("abs_f32", rf"F{N} = ABS F{N}"),
    ("neg_f32", rf"F{N} = [-–]F{N}"),
    ("min_f32", rf"F{N} = MIN ?\(F{N}, ?F{N}\)"),
    ("max_f32", rf"F{N} = MAX ?\(F{N}, ?F{N}\)"),
    ("fix_by_f32", rf"R{N} = FIX F{N} BY R{N}"),
    ("fix_f32", rf"R{N} = FIX F{N}"),
    ("trunc_by_f32", rf"R{N} = TRUNC F{N} BY R{N}"),
    ("trunc_f32", rf"R{N} = TRUNC F{N}"),
    ("float_by_i32", rf"F{N} = FLOAT R{N} BY R{N}"),
    ("float_i32", rf"F{N} = FLOAT R{N}"),
)]


def new_compute_text(t: str):
    for op, rx in NEW_TEXT:
        m = rx.match(t)
        if not m:
            continue
        regs = [int(g) for g in m.groups()[1:]]
        if max(regs) > 15:
            return None
        e = blank(op)
        e["cond"] = v4.cond_of(m.group(1))
        e.update(zip(fields(op), regs))
        return e
    return None


_v6_compute_text = v6._compute


def _compute(text, cond, els):
    """v6._compute extended with the v0.8 computes (branch-with-compute clauses)."""
    if text is not None:
        c = new_compute_text(text.strip() + ";")
        if c is not None:
            if c["cond"] != "always" or (els and cond == "always") or (not els and cond != "always"):
                return None
            f = {k: c[k] for k in ("rn", "rx", "ry", "ra", "rs", "rxa", "rya")}
            f["cop"] = c["op"]
            return f
    return _v6_compute_text(text, cond, els)


def patch() -> None:
    """Route the v6 branch model and text parser through the v0.8 compute set (this process only)."""
    v6.compute_model = compute_model
    v6._compute = _compute


def canon(t: str) -> str:
    """asm21k spelling freedom seen on accepted v0.8 probe rows (g21k dd41df8): case, optional spaces."""
    t = t.upper()
    t = re.sub(r"\s*=\s*", " = ", t)
    t = re.sub(r",\s*", ", ", t)
    t = re.sub(r"\b(MIN|MAX|COMP)\s+\(", r"\1(", t)
    t = re.sub(r"= -\s*([RF]\d)", r"= -\1", t)
    t = re.sub(r"([RF]\d+|CI)\s*([-+])\s*(?=[RF\d]|CI)", r"\1 \2 ", t)
    return t


def text_expect(text: str, wrap: bool = False):
    """Expected v0.8 logical instruction (imm None = label resolved by the assembler), or None if outside v0.8.

    wrap=True (accepted probe rows only) also applies canon() and accepts a negative decimal load_imm."""
    t = text.strip()
    e = new_compute_text(canon(t) if wrap else t)
    if e is not None:
        return e
    if wrap:
        m = re.fullmatch(r"R(\d{1,2}) = -(\d+);", canon(t))
        if m and int(m.group(1)) <= 15 and int(m.group(2)) <= 1 << 31:
            return dict(blank("load_imm"), rn=int(m.group(1)), imm=(-int(m.group(2))) & M32)
    return v7.text_expect(t, wrap=wrap)


def dests(words: list[dict]) -> set:
    out, old = set(), []
    for w in words:
        e = text_expect(w["text"])
        c = dict(e, op=e["cop"]) if e["op"] in v6.WITH_COMPUTE else e
        if c["op"] in NEW:
            if c["op"] != "comp_i32":
                out.add(c["rn"])
        else:
            old.append(w)
    return out | v7.dests(old)


def parse_cases_v8(path: Path) -> list[dict]:
    """cases_v8.tsv: the cases_v7 columns (DOMAIN_V8 §6); self-contained parser."""
    raw = path.read_bytes()
    check(b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf") and raw.endswith(b"\n"), f"{path}: CR/BOM/LF")
    lines = raw.decode("utf-8")[:-1].split("\n")
    base = "word status op cond rn rx ry ireg imm delayed ra rs rxa rya cop else count".split()
    check(lines[0].split("\t") == base + ["comment"], f"{path}: header {lines[0]!r}")
    rows, seen = [], set()
    for n, line in enumerate(lines[1:], 2):
        f = line.split("\t")
        check(len(f) == len(base) + 1, f"{path}:{n}: field count")
        w, st = f[0], f[1]
        check(re.fullmatch(r"[0-9a-f]{12}|[0-9a-f]{16}", w) is not None and w not in seen, f"{path}:{n}: word {w!r}")
        seen.add(w)
        check(st in ("ok", "unsupported", "bad_word"), f"{path}:{n}: status {st!r}")
        check((st == "bad_word") == (int(w, 16) >= 1 << 48), f"{path}:{n}: bad_word iff bit >= 48")
        if st != "ok":
            check(all(x in ("-", "---") for x in f[2:17]), f"{path}:{n}: error row fields")
            rows.append(dict(line=n, word=w, status=st))
            continue
        op, cond = f[2], f[3]
        check(op in OPS and cond in v3.CONDS, f"{path}:{n}: op/cond {op!r} {cond!r}")
        check(cond == "always" or op in COMPUTE or op in v6.BRANCH, f"{path}:{n}: cond on {op}")
        e = blank(op)
        e["cond"] = cond
        for k, val in zip(base[4:], f[4:17]):
            if val == "-":
                continue
            if k in ("imm", "count"):
                check(re.fullmatch(r"[0-9a-f]{8}", val) is not None, f"{path}:{n}: {k} {val!r}")
                e[k] = int(val, 16)
            elif k == "cop":
                check(val == "nop" or val in COMPUTE, f"{path}:{n}: cop {val!r}")
                e[k] = val
            else:
                check(re.fullmatch(r"0|[1-9][0-9]?", val) is not None, f"{path}:{n}: {k}={val!r}")
                e[k] = int(val)
        if op in NEW:
            for k in ("rn", "rx", "ry", "ireg", "imm", "delayed", "ra", "rs", "rxa", "rya", "else", "count"):
                check(k in fields(op) or e[k] == 0, f"{path}:{n}: field {k} set on {op}")
            check(e["cop"] == "nop", f"{path}:{n}: cop on {op}")
        rows.append(dict(line=n, word=w, status=st, exp=e))
    return rows


def v8_kernels(root: Path) -> dict:
    ks: dict = {}
    for r in read_tsv(root / "research/g21k/fixtures/v8_words.tsv", v4.V4W_HDR):
        ks.setdefault(r["kernel"], []).append(dict(addr=int(r["pm_addr"], 16), word=r["linked_word"], text=r["text"]))
    check(set(ks) == set(SLOTS), f"v8 kernels {sorted(ks)} != model {sorted(SLOTS)}")
    for name, ws in ks.items():
        check([w["addr"] for w in ws] == list(range(ENTRY, ENTRY + len(ws))), f"{name}: PM not contiguous")
        for w in ws:
            check(re.fullmatch(r"[0-9a-f]{12}", w["word"]) is not None, f"{name}: word {w['word']!r}")
            check(text_expect(w["text"]) is not None, f"{name}: listing line outside v0.8: {w['text']!r}")
    return ks


# ----------------------------------------------------------------- context / oracle
class Ctx:
    def __init__(self, a):
        self.a = a
        self.root, self.work = Path(a.root), Path(a.work)
        self.work.mkdir(parents=True, exist_ok=True)
        self.runner = v3.Runner(a.runner)
        self.summary: dict = {}

    def oracle(self, mode: str) -> dict:
        p = subprocess.run([sys.executable, "-I", "-B", str(self.root / "oracle/generate_v8.py"), "--seed",
                            str(SEED), "--count", str(COUNT), "--mode", mode], capture_output=True, timeout=1800)
        check(p.returncode == 0, f"oracle v8 {mode} failed: {p.stderr[:300]!r}")
        (self.work / f"oracle-v8-{mode}.json").write_bytes(p.stdout)
        digest = hashlib.sha256(p.stdout).hexdigest()
        pin = ORACLE_V8_SHA256[mode]
        check(pin is not None, f"oracle v8 {mode} hash not pinned yet (got {digest})")
        check(digest == pin, f"oracle v8 {mode} sha256 {digest} != pinned {pin}")
        doc = json.loads(p.stdout)
        check(doc.get("schema") == {"ops": "lab.v8ops.v1", "kernels": "lab.v8kernels.v1"}[mode], "oracle schema")
        return doc


def oracle_ops(ctx: Ctx) -> list:
    """lab.v8ops.v1 rows checked against compute_exec_model."""
    cases, per = [], {}
    g = splitmix(SEED * 47)
    for k, r in enumerate(ctx.oracle("ops")["rows"]):
        op = r["op"]
        check(op in NEW, f"op row {k}: {op!r}")
        e = blank(op)
        e["cond"] = r["cond"]
        for f in ("rn", "rx", "ry"):
            e[f] = int(r[f])                             # unused fields too: execute() ignores them (DOMAIN_V8 §1)
        regs = [next(g) & M32 for _ in range(16)]
        for name, val in r["in"].items():
            regs[int(name[1:])] = h8(val)
        st = h5(r["status_in"])
        err, W, wst, computed = compute_exec_model(e, regs, st)
        where = f"op row {k} {exec_e(e)} in={r['in']} st={st:05x}"
        check(r["status"] == err, f"{where}: oracle {r['status']} != model {err}")
        if err == "ok":
            check(bool(r["computed"]) == computed, f"{where}: computed {r['computed']} != {computed}")
            want = {f"R{e['rn']}": W[e["rn"]]} if computed and op != "comp_i32" else {}
            check({n: h8(val) for n, val in r["result"].items()} == want, f"{where}: result {r['result']} != {want}")
            check(h5(r["status_out"]) == wst, f"{where}: status {r['status_out']} != {wst:05x}")
        key = f"{op}/{err}" + ("/skip" if err == "ok" and not computed else "")
        per[key] = per.get(key, 0) + 1
        cases.append((e, regs, st, err, W, wst))
    for op in NEW:
        check(per.get(f"{op}/ok", 0) >= 8, f"oracle ops: {op}/ok only {per.get(f'{op}/ok', 0)}")
    for op in ("clip_i32", "neg_f32", "abs_f32", "min_f32", "max_f32") + tuple(o for o in NEW_CVT if o != "float_i32"):
        check(per.get(f"{op}/unsupported_number", 0) >= 2, f"oracle ops: no {op} rejections")
    ctx.summary["oracle_ops"] = dict(sorted(per.items()))
    return cases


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
            check(r.get("error") == "unsupported_number" and r["steps"] is None, f"kernel row {k}: format {r}")
            check(res[0] is None and res[0x7FFFF] is None, f"kernel row {k} {r}: model gives {res[0]}")
            c[1] += 1
            rows.append(dict(kernel=name, inputs=inputs, res=None, err="unsupported_number"))
            continue
        out = {s: h8(v) for s, v in r["out"].items()}
        state = {s: h8(v) for s, v in r["state"].items()}
        for si, key in ((0, "status_out_00000"), (0x7FFFF, "status_out_7ffff")):
            check(res[si] is not None and res[si][:4] == (out, state, r["steps"], h5(r[key])),
                  f"kernel row {k} {name} init {si:05x}: model {res[si]} != oracle {r}")
        check(r["max_loops"] == 0 and r["max_depth"] == 0, f"kernel row {k}: v8 kernels use no stacks")
        c[0] += 1
        if res[0][4] is not None:
            branches.setdefault(name, {}).setdefault(str(res[0][4]), 0)
            branches[name][str(res[0][4])] += 1
        rows.append(dict(kernel=name, inputs=inputs, res=res))
    check(set(per) == set(SLOTS), "oracle kernels: missing kernels")
    for name, (ok, rej) in per.items():
        check(ok >= 64, f"oracle kernels: {name} has only {ok} in-domain rows")
        check(name == "carry64" or rej >= 8, f"oracle kernels: {name} has only {rej} rejected rows")
    check(set(branches.get("rect_lim", {})) == {"True", "False"}, "oracle kernels: rect_lim GT both ways")
    ctx.summary["oracle_kernel_rows"] = {n: v for n, v in sorted(per.items())}
    ctx.summary["oracle_kernel_branches"] = branches
    return rows


# ----------------------------------------------------------------- commands
def cmd_tsv(ctx: Ctx) -> None:
    rows = parse_cases_v8(ctx.root / "decoder/cases_v8.tsv")
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    ops, cops = set(), set()
    for r, rep in zip(rows, out):
        st, got = decode_fields(rep)
        check(st == r["status"], f"cases_v8.tsv:{r['line']} {r['word']}: decoder {st}, TSV {r['status']}")
        if st == "ok":
            check(got == r["exp"], f"cases_v8.tsv:{r['line']} {r['word']}: decoder {got} != TSV {r['exp']}")
            ops.add(r["exp"]["op"])
            cops.add(r["exp"]["cop"])
    check(set(NEW) <= ops, f"cases_v8.tsv lacks positive rows for {sorted(set(NEW) - ops)}")
    check(cops & set(NEW), "cases_v8.tsv: no branch-with-compute row with a v0.8 cop")
    ctx.summary.update(cases_v8_rows=len(rows), cases_v8_ok=sum(r["status"] == "ok" for r in rows),
                       cases_v8_ops=len(ops))


def cmd_asm(ctx: Ctx) -> None:
    rows = []
    for tag, ks in (("v8", v8_kernels(ctx.root)), ("v7", v7.v7_kernels(ctx.root)), ("v6", v6.v6_kernels(ctx.root)),
                    ("v5", v5.v5_kernels(ctx.root)), ("v4", v4.v4_kernels(ctx.root)), ("a8", v3.a8_kernels(ctx.root))):
        for name, ws in ks.items():
            rows += [dict(text=w["text"], word=w["word"], where=f"{tag}:{name}@{w['addr']:06x}") for w in ws]
    fx = ctx.root / "research/g21k/fixtures"
    for f in ("asm21k_words.tsv", "asm21k_words_v4.tsv"):
        for r in read_tsv(fx / f, ["source", "line", "text", "word"]):
            rows.append(dict(text=r["text"], word=r["word"], where=f"{r['source']}:{r['line']}"))
    for f in ("asm21k_linked_v5.tsv", "asm21k_linked_v6.tsv", "asm21k_linked_v7.tsv", "asm21k_linked_v8.tsv"):
        for r in read_tsv(fx / f, ["source", "line", "pm_addr", "text", "word"]):
            rows.append(dict(text=r["text"], word=r["word"], where=f"{r['source']}:{r['line']}@{r['pm_addr']}"))
    rej_hdr = ["expect", "got", "match", "word", "tr_word", "tr_verdict", "text", "message", "reason"]
    for f in ("asm21k_reject_v4.tsv", "asm21k_reject_v5.tsv", "asm21k_reject_v6.tsv", "asm21k_reject_v7.tsv",
              "asm21k_reject_v8.tsv"):
        for r in read_tsv(fx / f, rej_hdr):
            if r["got"] == "accept":
                rows.append(dict(text=r["text"], word=r["word"], where=f"{f}:{r['text']}", wrap=True))
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    pos = neg = 0
    newf: dict = {}
    for r, rep in zip(rows, out):
        st, got = decode_fields(rep)
        e = text_expect(r["text"], wrap=r.get("wrap", False))
        where = f"{r['where']} {r['text']!r} {r['word']} -> {rep!r}"
        if e is None:
            check(st != "ok", f"v8 decoder accepts a word outside v0.8: {where}")
            neg += 1
            continue
        check(st == "ok", f"v8 decoder rejects an in-subset asm21k word: {where}")
        for k, val in e.items():
            check(val is None or got[k] == val, f"field {k}={got[k]} expected {val}: {where}")
        pos += 1
        for o in (e["op"], e["cop"]):
            if o in NEW:
                key = o if o is e["op"] else f"cop:{o}"
                newf[key] = newf.get(key, 0) + 1
    for o in NEW:
        check(newf.get(o, 0) >= 2, f"asm: fewer than 2 asm21k words for {o}")
    check(sum(v for k, v in newf.items() if k.startswith("cop:")) >= 4, "asm: too few branch-with-compute v0.8 words")
    ctx.summary.update(asm_rows=len(rows), asm_agree_ok=pos, asm_agree_rejected=neg, asm_new_forms=dict(sorted(newf.items())))


def _check_regs(where: str, dump: str, regs: list[int], st: int) -> None:
    got = parse_dump(dump)
    check(got["r"] == regs, f"{where}: r {[f'{v:08x}' for v in got['r']]} != {[f'{v:08x}' for v in regs]}")
    check(got["st"] == st, f"{where}: status {got['st']:05x} != {st:05x}")
    check(got["pc"] == ENTRY and got["pend"][0] == 0, f"{where}: pc/pending changed")


def cmd_ops(ctx: Ctx) -> None:
    """Oracle rows plus a seeded sweep (fields, conditions, cop) through the machine."""
    cases = oracle_ops(ctx)
    g = splitmix(SEED * 53)
    rnd = lambda n: next(g) % n
    interesting = [0, 1, 2, 0x7FFFFFFF, 0x80000000, 0x80000001, 0xFFFFFFFF, 0x01000003, 0x3F800000, 0x40200000,
                   0xC0200000, 0x4F000000, 0xCF000000, 0x3F000000, 0x00800000, 0x7F7FFFFF, 0xFFFFFFE1, 0x0000001F,
                   0x00000080, 0xFFFFFF80, 0x0000007F, 0xFFFFFF81, 0x80000000 | 0x3F800000]
    for _ in range(3000):
        op = NEW[rnd(len(NEW))]
        e = blank(op)
        e["cond"] = v3.CONDS[rnd(len(v3.CONDS))] if rnd(3) == 0 else "always"
        for f in ("rn", "rx", "ry"):
            e[f] = rnd(16) if f in fields(op) else (rnd(32) if rnd(4) == 0 else 0)   # unused: ignored
        regs = [interesting[rnd(len(interesting))] if rnd(2) else next(g) & M32 for _ in range(16)]
        st = next(g) & 0x7FFFF
        err, W, wst, _ = compute_exec_model(e, regs, st)
        cases.append((e, regs, st, err, W, wst))
    L, meta = [], []
    for e, regs, st, err, W, wst in cases:
        L += ["reset"] + [f"reg r {n} {v:08x}" for n, v in enumerate(regs)] + [f"status {st:05x}", f"pc {ENTRY:06x}",
                                                                               exec_e(e), "dump"]
        meta.append((len(L) - 2, e, regs, st, err, W, wst))
    out = ctx.runner.run(L)
    per = {}
    for idx, e, regs, st, err, W, wst in meta:
        where = f"ops {exec_e(e)} st={st:05x} regs={[f'{v:08x}' for v in regs]}"
        check(out[idx] == f"exec {err}", f"{where}: {out[idx]} != exec {err}")
        _check_regs(where, out[idx + 1], W, wst)
        per[err] = per.get(err, 0) + 1
    ctx.summary.update(ops_execs=len(meta), ops_outcomes=dict(sorted(per.items())))


def cmd_kernels(ctx: Ctx) -> None:
    patch()
    ks = v8_kernels(ctx.root)
    rows = oracle_kernels(ctx)
    L, meta = [], []
    for k, r in enumerate(rows):
        words = ks[r["kernel"]]
        for i7 in (0, 1):
            for si in (0, 0x7FFFF):
                lines, init = v4.kernel_lines(r["kernel"], words, r["inputs"], i7, si, SEED * 3100 + k * 4 + i7 * 2 + (si & 1),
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
            check(e is not None and e["op"] in COMPUTE, f"{where}: failing pc {pc:06x}")
            redo.append((lines + [f"run 008192 {steps}", "dump"], out[idx + 1], where))
            rejc += 1
            continue
        o, state, steps, st, _ = r["res"][si]
        check(out[idx] == f"run ok {steps} 008192", f"{where}: {out[idx]} (want {steps} steps)")
        diff_state(where, got, v4.expected_after(name, init, i7, o, state, st, slots=SLOTS[name]), skip_r=dests(words))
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
    patch()
    ks = v8_kernels(ctx.root)
    L, meta = [], []

    def kern(name, inputs, seed):
        lines, _ = v4.kernel_lines(name, ks[name], inputs, 0, 0, seed, slots=SLOTS[name])
        return lines + [f"run 008192 {RUN_LIMIT}", "dump"]

    def addr(name, prefix):
        return [w for w in ks[name] if w["text"].startswith(prefix)][0]["addr"]

    one, half = 0x3F800000, 0x3F000000
    # 1. cvt_gain |p| >= 1 -> FIX rejects; x = 0 with g < 0 -> the +0 product rule rejects at the multiply
    L += kern("cvt_gain", {"x": 0x40000000, "g": 0x40400000}, SEED + 1)
    meta.append(("kern", len(L) - 2, addr("cvt_gain", "R5 = FIX")))
    L += kern("cvt_gain", {"x": 0, "g": 0xBF800000}, SEED + 2)
    meta.append(("kern", len(L) - 2, addr("cvt_gain", "F3 = F3 *")))
    # 2. clamp_i with k = INT_MIN -> CLIP rejects
    L += kern("clamp_i", {"x": 5, "lo": 0, "hi": 9, "k": 0x80000000}, SEED + 3)
    meta.append(("kern", len(L) - 2, addr("clamp_i", "R6 = CLIP")))
    # 3. rect_lim x = +0 -> neg_f32 of +0 rejects; s = 128 -> TRUNC rejects
    L += kern("rect_lim", {"x": 0, "lim": one, "s": 4}, SEED + 4)
    meta.append(("kern", len(L) - 2, addr("rect_lim", "F3 = -F2")))
    L += kern("rect_lim", {"x": half, "lim": one, "s": 128}, SEED + 5)
    meta.append(("kern", len(L) - 2, addr("rect_lim", "R4 = TRUNC")))

    def ex(e, regs, st, want, check_vals=None):
        L.extend(["reset"] + [f"reg r {n} {v:08x}" for n, v in enumerate(regs)] +
                 [f"status {st:05x}", f"pc {ENTRY:06x}", exec_e(e), "dump"])
        meta.append(("exec", len(L) - 2, want, e, check_vals))

    r = [0] * 16
    # 4. execute(): bad_register, the FLOAT RZ example, ties, -2^31, false condition skips the domain check
    ex(dict(blank("and_i32"), rn=16, rx=1, ry=2), r, 0, "bad_register")
    ex(dict(blank("float_i32"), rn=1, rx=2), [0, 0, 0x01000003] + [0] * 13, 0, "ok", {1: 0x4B800001})
    ex(dict(blank("fix_f32"), rn=1, rx=2), [0, 0, 0x40200000] + [0] * 13, 0, "ok", {1: 2})          # 2.5 -> 2
    ex(dict(blank("fix_f32"), rn=1, rx=2), [0, 0, 0x40600000] + [0] * 13, 0, "ok", {1: 4})          # 3.5 -> 4
    ex(dict(blank("trunc_f32"), rn=1, rx=2), [0, 0, 0xC0300000] + [0] * 13, 0, "ok", {1: 0xFFFFFFFE})  # -2.75 -> -2
    ex(dict(blank("fix_by_f32"), rn=1, rx=2, ry=3), [0, 0, 0xBF800000, 31] + [0] * 12, 0, "unsupported_number")
    ex(dict(blank("fix_by_f32"), rn=1, rx=2, ry=3), [0, 0, 0x3F000000, 31] + [0] * 12, 0, "ok", {1: 0x40000000})
    ex(dict(blank("float_by_i32"), rn=1, rx=2, ry=3), [0, 0, 1, 0x80] + [0] * 12, 0, "unsupported_number")
    ex(dict(blank("neg_f32"), cond="eq", rn=1, rx=2), r, 0, "ok", {1: 0})                           # az = 0: skipped
    ex(dict(blank("sub_i32"), rn=1, rx=2, ry=3), [0, 0, 1, 2] + [0] * 12, 0, "ok", {1: 0xFFFFFFFF})
    # 5. branch-with-compute: RTS with a v0.8 cop
    L.extend(["reset", "reg r 1 3f800000", f"pc {ENTRY:06x}", v7.stack_arg([0x9100]),
              exec_e(dict(blank("rts"), cop="neg_f32", rn=2, rx=1)), "dump"])
    meta.append(("rts", len(L) - 2))
    out = ctx.runner.run(L)
    for m in meta:
        kind, idx = m[0], m[1]
        t, dump = out[idx].split(), out[idx + 1]
        if kind == "kern":
            check(t[1] == "unsupported_number" and int(t[3], 16) == m[2], f"negative kernel: {out[idx]} (want pc {m[2]:06x})")
        elif kind == "exec":
            check(out[idx] == f"exec {m[2]}", f"negative {exec_e(m[3])}: {out[idx]} != exec {m[2]}")
            for reg, val in (m[4] or {}).items():
                check(parse_dump(dump)["r"][reg] == val, f"negative {exec_e(m[3])}: R{reg} != {val:08x}")
        else:
            check(out[idx] == "exec ok" and parse_dump(dump)["r"][2] == 0xBF800000 and v6.parse_stack(dump) == [],
                  f"negative rts cop: {out[idx]} {dump}")
    ctx.summary["negative_scenarios"] = len(meta)


def cmd_protocol(ctx: Ctx) -> None:
    good = "exec sub_i32 always 1 2 3 0 00000000 0 0 0 0 0 nop 0 00000000"
    bad = ["exec neg_i32 always 1 2 0 0 00000000 0 0 0 0 0 nop 0 00000000",
           "exec abs_i32 always 1 2 0 0 00000000 0 0 0 0 0 nop 0 00000000",
           good.replace("nop", "frob"), good + " 1", "decode XYZ"]
    for b in bad:
        out = ctx.runner.run([b], expect_rc=3)
        check(out[0].startswith("error "), f"runner accepted {b!r}: {out[0]!r}")
    out = ctx.runner.run(["reset", good])
    check(out[1] == "exec ok", f"protocol: {out}")
    ctx.summary["protocol_rejects"] = len(bad)


def cmd_regress(ctx: Ctx, ver: str, which: str) -> None:
    a = argparse.Namespace(runner=ctx.a.runner, root=ctx.a.root, work=str(ctx.work / ver))
    c7 = v7.Ctx(a)
    if ver == "v7":
        getattr(v7, f"cmd_{which}")(c7)
    else:
        v7.cmd_regress(c7, ver, which)
    ctx.summary.update({f"{ver}_{k}": v for k, v in c7.summary.items()})


def cmd_selftest(_a) -> None:
    eq = lambda a, b, m: check(a == b, f"selftest {m}: {a!r} != {b!r}")
    one, two, half = 0x3F800000, 0x40000000, 0x3F000000
    ac = B["ac"]
    # fixed point
    eq(op8("sub_i32", 1, 2, 0), (0xFFFFFFFF, B["an"]), "1 - 2: borrow, ac = 0")
    eq(op8("sub_i32", 2, 1, 0), (1, ac), "2 - 1: ac = 1")
    eq(op8("sub_i32", 0x80000000, 1, 0)[1], B["av"] | ac | B["aos"], "INT_MIN - 1 overflows")
    eq(op8("add_ci_i32", 0xFFFFFFFF, 0, ac), (0, B["az"] | ac), "add with carry wraps")
    eq(op8("sub_ci_i32", 5, 3, 0)[0], 1, "5 - 3 + 0 - 1")
    eq(op8("sub_ci_i32", 5, 3, ac)[0], 2, "5 - 3 + 1 - 1")
    eq(op8("comp_i32", 0xFFFFFFFF, 1, 0), (None, B["an"]), "COMP signed")
    eq(op8("clip_i32", 0xFFFFFFF6, 5, 0)[0], 0xFFFFFFFB, "CLIP -10 BY 5 = -5")
    eq(op8("clip_i32", 3, 0xFFFFFFFB, 0)[0], 3, "CLIP 3 BY -5 = 3")
    eq(op8("clip_i32", 0, 0, 0)[0], 0, "CLIP 0 BY 0")
    eq(op8("clip_i32", 0x80000000, 5, 0), None, "CLIP INT_MIN")
    eq(op8("min_i32", 0xFFFFFFFF, 1, 0)[0], 0xFFFFFFFF, "MIN signed")
    eq(op8("not_i32", 0, 0, 0), (0xFFFFFFFF, B["an"]), "NOT 0")
    eq(op8("pass_i32", 0, 0, B["af"] | B["av"])[1], B["az"], "PASS clears af/av")
    # float ALU
    eq(op8("abs_f32", 0xBF800000, 0, 0), (one, B["af"] | B["as"]), "ABS -1")
    eq(op8("neg_f32", 0, 0, 0), None, "NEG +0")
    eq(op8("neg_f32", one, 0, 0), (0xBF800000, B["af"] | B["an"]), "NEG 1")
    eq(op8("max_f32", 0xBF800000, 0, 0), (0, B["af"] | B["az"]), "MAX(-1, +0)")
    eq(op8("min_f32", 0x00400000, one, 0), None, "MIN subnormal")
    # conversions
    eq(op8("float_i32", 0x01000003, 0, 0), (0x4B800001, B["af"]), "FLOAT rounds toward zero")
    eq(op8("float_i32", 0xFEFFFFFD, 0, 0)[0], 0xCB800001, "FLOAT negative toward zero")
    eq(op8("float_i32", 0, 0, 0), (0, B["af"] | B["az"]), "FLOAT 0")
    eq(op8("float_by_i32", 0x40000000, 0xFFFFFFE1, 0)[0], half, "FLOAT 2^30 BY -31 = 0.5")
    eq(op8("float_by_i32", 0x80000000, 0xFFFFFFE1, 0)[0], 0xBF800000, "FLOAT INT_MIN BY -31 = -1")
    eq(op8("float_by_i32", 1, 0x80, 0), None, "scale 128")
    eq(op8("float_by_i32", 1, 0xFFFFFF80, 0), None, "1 * 2^-128 tiny")
    eq(op8("fix_f32", 0x40200000, 0, 0)[0], 2, "FIX 2.5 ties to even")
    eq(op8("fix_f32", 0x40600000, 0, 0)[0], 4, "FIX 3.5")
    eq(op8("fix_f32", 0xC0200000, 0, 0)[0], 0xFFFFFFFE, "FIX -2.5")
    eq(op8("fix_f32", 0x3E800000, 0, 0), (0, B["af"] | B["az"]), "FIX 0.25")
    eq(op8("trunc_f32", 0xC0300000, 0, 0)[0], 0xFFFFFFFE, "TRUNC -2.75")
    eq(op8("trunc_f32", 0xBF000000, 0, 0), None, "TRUNC -0.5 excluded")
    eq(op8("fix_f32", 0xBF000000, 0, 0)[0], 0, "FIX -0.5 ties to even 0")
    eq(op8("fix_by_f32", 0, 0x80, 0), None, "scale checked on a zero operand")
    eq(op8("fix_by_f32", 0xBF800000, 31, 0), None, "FIX -1 BY 31 = -2^31 rejected")
    eq(op8("fix_by_f32", 0x3F000000, 31, 0)[0], 0x40000000, "FIX 0.5 BY 31")
    eq(op8("fix_f32", 0x4EFFFFFF, 0, 0)[0], 0x7FFFFF80, "FIX largest < 2^31")
    eq(op8("fix_f32", 0x4F000000, 0, 0), None, "FIX 2^31")
    eq(op8("fix_by_f32", one, 0xFFFFFF81, 0), None, "FIX 2^-127 pre-rounded denormal")
    # text
    eq(text_expect("R1 = R1 - R3 + CI - 1;"), dict(blank("sub_ci_i32"), rn=1, rx=1, ry=3), "text sub_ci")
    eq(text_expect("IF LT F3 = -F2;"), dict(blank("neg_f32"), cond="lt", rn=3, rx=2), "text neg cond")
    eq(text_expect("COMP(R5, R1);"), dict(blank("comp_i32"), rx=5, ry=1), "text comp_i32")
    eq(text_expect("COMP(F5, F1);")["op"], "comp_f32", "text comp_f32 unchanged")
    eq(text_expect("R5 = FIX F3 BY R4;"), dict(blank("fix_by_f32"), rn=5, rx=3, ry=4), "text fix by")
    eq(text_expect("R3 = -R2;"), None, "fixed negation excluded")
    eq(text_expect("R3 = ABS R2;"), None, "fixed ABS excluded")
    eq(text_expect("R1 = R1 + 1;"), None, "increment excluded")
    eq(text_expect("F1 = CLIP F2 BY F3;"), None, "float CLIP excluded")
    eq(text_expect("R2 = 0xFFFFFFE1;")["op"], "load_imm", "load_imm")
    for odd, op in (("r3 = min(r1, r2);", "min_i32"), ("R3=MIN(R1,R2);", "min_i32"), ("F3 = - F2;", "neg_f32"),
                    ("R3 = R1 - R2 + CI -1;", "sub_ci_i32"), ("R3 = R1 -R2;", "sub_i32"), ("f3 = abs f1;", "abs_f32"),
                    ("F3=FLOAT R1 BY R2;", "float_by_i32"), ("COMP (R1, R2);", "comp_i32")):
        eq(text_expect(odd, wrap=True)["op"], op, f"canon {odd}")
        eq(text_expect(odd) is None or odd in ("COMP (R1, R2);",), True, f"strict {odd}")
    eq(text_expect("R2 = -31;", wrap=True)["imm"], 0xFFFFFFE1, "negative load_imm")
    eq(text_expect("R3 = -R2;", wrap=True), None, "canon keeps fixed negation excluded")
    patch()
    e = text_expect("JUMP (PC, 3), R1 = R1 AND R2;")
    eq((e["op"], e["cop"], e["rn"], e["rx"], e["ry"]), ("jump_pc6", "and_i32", 1, 1, 2), "Type 9 with and_i32")
    eq(text_expect("IF EQ RTS, ELSE F1 = ABS F2;")["cop"], "abs_f32", "RTS ELSE abs")
    # kernels
    eq(kernel_model("cvt_gain", {"x": 0x40000000, "g": half}, 0)[:3], ({"out": 0x20000000}, {}, 11), "cvt_gain")
    eq(kernel_model("cvt_gain", {"x": 0x40000000, "g": 0x40400000}, 0), None, "cvt_gain |p| >= 1")
    eq(kernel_model("clamp_i", {"x": 20, "lo": 0, "hi": 9, "k": 3}, 0)[0], {"q": 0xFFFFFFF5, "c": 3}, "clamp_i")
    r = kernel_model("carry64", {"a": 1, "b": 2, "lo": 0xFFFFFFFF, "hi": 1}, 0)
    eq((r[0], r[1]), ({"d": 1}, {"lo": 0, "hi": 4}), "carry64 carry chain")
    r = kernel_model("rect_lim", {"x": two, "lim": one, "s": 4}, 0)
    eq((r[0], r[4]), ({"y": one, "q": 16, "f": 0x41800000}, True), "rect_lim clamps high")
    r = kernel_model("rect_lim", {"x": 0xC0000000, "lim": one, "s": 0}, 0)
    eq((r[0], r[4]), ({"y": 0xBF800000, "q": 0xFFFFFFFF, "f": 0xBF800000}, False), "rect_lim clamps low")
    eq(kernel_model("rect_lim", {"x": 0, "lim": one, "s": 0}, 0), None, "rect_lim x = +0")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["selftest", "tsv", "asm", "ops", "kernels", "negative", "protocol",
                                        "v7-loops", "v7-ops", "v7-kernels", "v7-negative",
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
            print("PASS integration.v8.selftest")
            return 0
        check(bool(a.runner and a.root and a.work), "--runner --root --work required")
        ctx = Ctx(a)
        if a.command[:3] in ("v7-", "v6-", "v5-", "v4-", "v3-"):
            cmd_regress(ctx, a.command[:2], a.command[3:])
        else:
            if a.command in ("asm", "tsv", "ops"):
                patch()
            globals()[f"cmd_{a.command}"](ctx)
        (ctx.work / f"summary-v8-{a.command}.json").write_text(json.dumps(ctx.summary, indent=1) + "\n")
        print(f"PASS integration.v8.{a.command}: {json.dumps(ctx.summary)}")
        return 0
    except Fail as e:
        print(f"FAIL integration.v8.{a.command}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
