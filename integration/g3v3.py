#!/usr/bin/env python3
"""SHARC Lab G3b integration driver (coordinator-owned): contract v0.3, A8 kernel set.

Drives integration/runner_v3 (lab_decoder + lab_machine, contract v0.3) and checks it
against independent inputs only:
  * decoder/cases_v3.tsv                       decoder lane hand-derived words
  * research/g21k/fixtures/a8_check.tsv        asm21k-linked words of the 11 A8 kernels
  * research/g21k/fixtures/asm21k_words.tsv    asm21k words of original synthetic sources
  * oracle/generate_v3.py                      oracle lane exact op / kernel vectors
plus a third exact model below (DOMAIN_V3 + V3-KERNELS.md), used to cross-check every
oracle row and to derive condition and negative-scenario expectations. The assembly
text of the asm21k rows is parsed by this script's own regexes (no decoder logic).
Imports nothing from worker lanes.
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

SEED = 21065
COUNT = 1024
# Pinned after review of the oracle lane commit (see STATUS.md / DECISIONS.md).
# v0.3.1 (D-021) re-pins; v0.3 pins were ops 01892e8f..., kernels c0d7da26...
ORACLE_V3_SHA256 = {"ops": "5cecf5a3549b4781e2fca718c85b97dd31aa56961e1dd3e9ae3b2149fd5c1927",
                    "kernels": "2be4cd8f8c46e5feaf27b75a7586b1f700a6d36a9e7441778e66deb0ba6fcc37"}
STOP = 0x8192
ENTRY = 0x9000
I32 = 1 << 32
OPS = ("mul_f32", "mul_ssfr", "add_f32", "sub_f32", "pass_f32", "comp_f32", "add_i32", "dm_load", "dm_store",
       "dm_load_abs", "dm_store_abs", "load_imm", "jump", "nop")
CONDS = ("always", "eq", "ne", "lt", "ge", "le", "gt")
FIELDS = {"mul_f32": ("rn", "rx", "ry"), "mul_ssfr": ("rn", "rx", "ry"), "add_f32": ("rn", "rx", "ry"),
          "sub_f32": ("rn", "rx", "ry"), "add_i32": ("rn", "rx", "ry"), "pass_f32": ("rn", "rx"),
          "comp_f32": ("rx", "ry"), "dm_load": ("rn", "ireg", "imm"), "dm_store": ("rn", "ireg", "imm"),
          "dm_load_abs": ("rn", "imm"), "dm_store_abs": ("rn", "imm"), "load_imm": ("rn", "imm"),
          "jump": ("imm",), "nop": ()}
COMPUTE = {"mul_f32", "mul_ssfr", "add_f32", "sub_f32", "pass_f32", "comp_f32", "add_i32"}

# DOMAIN_V3 status bit order (bit 0 first)
SBITS = ("az av an ac as ai af mn mv mu mi aus avs aos ais mos mvs mus mis").split()
B = {n: 1 << k for k, n in enumerate(SBITS)}
ALU_MASK = sum(B[n] for n in "az av an ac as ai af".split())
MUL_MASK = sum(B[n] for n in "mn mv mu mi".split())


class Fail(Exception):
    pass


def check(c: bool, msg: str) -> None:
    if not c:
        raise Fail(msg)


def s32(u: int) -> int:
    return u - I32 if u & 0x80000000 else u


# ----------------------------------------------------------------- DOMAIN_V3 model
def f32_val(b: int):
    """Fraction for b in N0, else None."""
    if b == 0:
        return Fraction(0)
    e, m = (b >> 23) & 0xFF, b & 0x7FFFFF
    if e == 0 or e == 0xFF:
        return None
    v = Fraction((1 << 23) | m, 1 << 23) * (Fraction(2) ** (e - 127))
    return -v if b >> 31 else v


def f32_tie(e: Fraction) -> bool:
    """True iff nonzero e (not tiny) lies exactly halfway between adjacent binary32 values."""
    a = abs(e)
    if a < Fraction(1, 1 << 126):
        return False
    E = a.numerator.bit_length() - a.denominator.bit_length()
    E += 1 if Fraction(2) ** (E + 1) <= a else 0
    E -= 1 if Fraction(2) ** E > a else 0
    sc = a / (Fraction(2) ** (E - 23))
    return sc - sc.numerator // sc.denominator == Fraction(1, 2)


def rn32(e: Fraction):
    """Round-to-nearest-even (UM p. 2-8) binary32 bits of exact e, or None for zero/tiny/overflow."""
    if e == 0:
        return None
    sign, a = (1, -e) if e < 0 else (0, e)
    if a < Fraction(1, 1 << 126):
        return None
    E = a.numerator.bit_length() - a.denominator.bit_length()
    if Fraction(2) ** E > a:
        E -= 1
    if Fraction(2) ** (E + 1) <= a:
        E += 1
    sc = a / (Fraction(2) ** (E - 23))               # in [2^23, 2^24)
    q = sc.numerator // sc.denominator
    rem = sc - q
    if rem > Fraction(1, 2) or (rem == Fraction(1, 2) and q & 1):   # v0.3.1: ties to even
        q += 1
        if q == 1 << 24:
            q, E = 1 << 23, E + 1
    if E > 127:
        return None
    check(E >= -126, "internal: tiny after scaling")
    return (sign << 31) | ((E + 127) << 23) | (q - (1 << 23))


def ssfr(xu: int, yu: int):
    x, y = s32(xu), s32(yu)
    if x == y == -(1 << 31):
        return None
    m = 2 * x * y
    t, f = m >> 32, m & 0xFFFFFFFF
    if f == 1 << 31 or (t in (0, -1) and f != 0):
        return None
    return (t + (1 if f > (1 << 31) else 0)) & 0xFFFFFFFF


def set_alu(st: int, az=0, an=0, af=1, av=0, ac=0) -> int:
    return (st & ~ALU_MASK) | (B["az"] if az else 0) | (B["an"] if an else 0) | (B["af"] if af else 0) | \
        (B["av"] if av else 0) | (B["ac"] if ac else 0)


def set_mul(st: int, mn: int) -> int:
    return (st & ~MUL_MASK) | (B["mn"] if mn else 0)


def op_model(op: str, x: int, y: int, st: int):
    """(result or None for comp, new status) or None (unsupported_number). Unconditional."""
    if op == "add_i32":
        r = (x + y) & 0xFFFFFFFF
        av = int((s32(x) + s32(y)) != s32(r))
        ac = int(x + y >= I32)
        st2 = set_alu(st, az=int(r == 0), an=r >> 31, af=0, av=av, ac=ac)
        return r, st2 | (B["aos"] if av else 0)
    if op == "mul_ssfr":
        r = ssfr(x, y)
        return None if r is None else (r, set_mul(st, r >> 31))
    fx = f32_val(x)
    if fx is None:
        return None
    if op == "pass_f32":
        return x, set_alu(st, az=int(x == 0), an=x >> 31)
    fy = f32_val(y)
    if fy is None:
        return None
    if op == "comp_f32":
        return None, set_alu(st, az=int(fx == fy), an=int(fx < fy))
    e = {"mul_f32": fx * fy, "add_f32": fx + fy, "sub_f32": fx - fy}[op]
    if op == "mul_f32" and e == 0:                    # v0.3.1: +0 product unless the other operand is negative
        if (x | y) >> 31:
            return None
        return 0, set_mul(st, 0)
    r = rn32(e)
    if r is None:
        return None
    if op == "mul_f32":
        return r, set_mul(st, r >> 31)
    return r, set_alu(st, an=r >> 31)


def cond_model(c: str, st: int):
    """True/False, or None (unsupported_state)."""
    az, an = bool(st & B["az"]), bool(st & B["an"])
    if c == "always":
        return True
    if c == "eq":
        return az
    if c == "ne":
        return not az
    if (az and an) or (not st & B["af"] and st & B["av"]):
        return None                                   # DOMAIN_V3 / D-020
    return {"lt": an, "ge": not an, "le": an or az, "gt": not (an or az)}[c]


F1 = 0x3F800000
# name: (slots [(name, kind, base)], dataflow) ; kinds: in, out, param, state
KERNELS = {
    "gain_f32": ([("a", "in", 0xC100), ("b", "in", 0xC102), ("out", "out", 0xC104)], [("o", "mul_f32", "a", "b")]),
    "attenuverter": ([("in", "in", 0xC100), ("att", "in", 0xC102), ("out", "out", 0xC104)],
                     [("o", "mul_f32", "in", "att")]),
    "gain_q31": ([("in", "in", 0xC100), ("vol", "in", 0xC102), ("out", "out", 0xC104)],
                 [("o", "mul_ssfr", "in", "vol")]),
    "mixer2": ([("a", "in", 0xC100), ("b", "in", 0xC102), ("level", "param", 0xC300), ("out", "out", 0xC104)],
               [("s", "add_f32", "a", "b"), ("o", "mul_f32", "s", "level")]),
    "muladd": ([("a", "in", 0xC100), ("b", "in", 0xC102), ("c", "in", 0xC104), ("out", "out", 0xC106)],
               [("p", "mul_f32", "a", "b"), ("o", "add_f32", "p", "c")]),
    "onepole": ([("x", "in", 0xC100), ("k", "param", 0xC300), ("y1", "state", 0xC200), ("out", "out", 0xC104)],
                [("d", "sub_f32", "x", "y1"), ("t", "mul_f32", "k", "d"), ("o", "add_f32", "y1", "t")]),
    "phase_acc": ([("dp", "param", 0xC300), ("phase", "state", 0xC200), ("out", "out", 0xC104)],
                  [("s", "add_f32", "phase", "dp"), ("t", "sub_f32", "s", "ONE"), ("-", "comp_f32", "s", "ONE"),
                   ("o", "pass_if_lt", "s", "t")]),
    "phase_u32": ([("dp", "param", 0xC300), ("phase", "state", 0xC200), ("out", "out", 0xC104)],
                  [("o", "add_i32", "dp", "phase")]),
    "graph_att_mix": ([("in1", "in", 0xC100), ("att1", "in", 0xC102), ("in2", "in", 0xC104), ("att2", "in", 0xC106),
                       ("level", "param", 0xC300), ("out", "out", 0xC108)],
                      [("p1", "mul_f32", "in1", "att1"), ("p2", "mul_f32", "in2", "att2"), ("s", "add_f32", "p1", "p2"),
                       ("o", "mul_f32", "s", "level")]),
    "graph_att_mix_const": ([("in1", "in", 0xC100), ("att1", "in", 0xC102), ("in2", "in", 0xC104),
                             ("att2", "in", 0xC106), ("out", "out", 0xC108)],
                            [("p1", "mul_f32", "in1", "att1"), ("p2", "mul_f32", "in2", "att2"),
                             ("s", "add_f32", "p1", "p2"), ("o", "mul_f32", "s", "HALF")]),
    "graph_fb_comb": ([("x", "in", 0xC100), ("g", "param", 0xC300), ("z", "state", 0xC200), ("out", "out", 0xC104)],
                      [("p", "mul_f32", "z", "g"), ("o", "add_f32", "x", "p")]),
}


def kernel_model(name: str, inputs: dict, st: int, trace: list | None = None):
    """(out, new_state or None, status) or None (unsupported_number)."""
    slots, flow = KERNELS[name]
    env = dict(inputs, ONE=F1, HALF=0x3F000000)
    for dst, op, a, b in flow:
        if op == "pass_if_lt":
            c = cond_model("lt", st)
            if c is None:
                return None
            if c:
                r = op_model("pass_f32", env[a], 0, st)
                if r is None:
                    return None
                env[dst], st = env[a], r[1]
            else:
                env[dst] = env[b]
            continue
        r = op_model(op, env[a], env[b], st)
        if r is None:
            return None
        if trace is not None and op == "mul_f32" and r[0] == 0:
            trace.append("zero_product")
        if dst != "-":
            env[dst] = r[0]
        st = r[1]
    state = [s for s, k, _ in slots if k == "state"]
    return env["o"], (env["o"] if state else None), st


# ----------------------------------------------------------------- runner
class Runner:
    def __init__(self, exe: str):
        self.exe = exe

    def run(self, lines: list[str], expect_rc: int = 0) -> list[str]:
        p = subprocess.run([self.exe], input="\n".join(lines) + "\n", text=True, capture_output=True, timeout=1800)
        out = p.stdout.splitlines()
        check(p.returncode == expect_rc, f"runner exit {p.returncode} (want {expect_rc}) {p.stderr[:300]!r}")
        check(len(out) == len(lines), f"runner replied {len(out)} lines to {len(lines)}")
        return out


def parse_dump(line: str) -> dict:
    t = dict(kv.split("=", 1) for kv in line.split()[1:])
    d = dict(r=[int(v, 16) for v in t["r"].split(",")], i=[int(v, 16) for v in t["i"].split(",")],
             l=[int(v, 16) for v in t["l"].split(",")], st=int(t["st"], 16), pc=int(t["pc"], 16))
    s, tg = t["pend"].split(",")
    d["pend"] = (int(s), int(tg, 16))
    d["dm"] = {} if t["dm"] == "" else {int(a, 16): int(v, 16) for a, v in (p.split(":") for p in t["dm"].split(","))}
    return d


def decode_fields(reply: str) -> tuple[str, dict]:
    t = reply.split()
    check(t[0] == "decode" and len(t) in (10, 11), f"bad decode reply {reply!r}")
    check("CONTRACT_VIOLATION" not in t, f"decoder contract violation: {reply!r}")
    if t[1] != "ok":
        return t[1], {}
    op, cond, rn, rx, ry, ir, imm, dl = t[2:10]
    return "ok", dict(op=op, cond=cond, rn=int(rn), rx=int(rx), ry=int(ry), ireg=int(ir), imm=int(imm, 16),
                      delayed=int(dl))


def splitmix(seed: int):
    s = seed & (2**64 - 1)
    while True:
        s = (s + 0x9E3779B97F4A7C15) & (2**64 - 1)
        z = s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & (2**64 - 1)
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & (2**64 - 1)
        yield z ^ (z >> 31)


def diff_state(where: str, got: dict, want: dict, skip_r: set = frozenset()) -> None:
    for key in ("r", "i", "l", "st", "pc", "pend", "dm"):
        g, w = got[key], want[key]
        if key == "r":
            g = [v for n, v in enumerate(g) if n not in skip_r]
            w = [v for n, v in enumerate(w) if n not in skip_r]
        if g != w:
            if key == "dm":
                ks = sorted(set(g) | set(w))
                bad = [f"{a:08x}:{g.get(a)}!={w.get(a)}" for a in ks if g.get(a) != w.get(a)]
                raise Fail(f"{where}: dm {', '.join(bad[:6])}")
            if key == "st":
                raise Fail(f"{where}: status {g:05x} != {w:05x}")
            raise Fail(f"{where}: {key} {g} != {w}")


# ----------------------------------------------------------------- inputs
def parse_cases_v3(path: Path) -> list[dict]:
    raw = path.read_bytes()
    check(b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf"), f"{path}: CR/BOM")
    text = raw.decode("utf-8")
    check(text.endswith("\n"), f"{path}: final LF")
    lines = text[:-1].split("\n")
    check(lines[0] == "word\tstatus\top\tcond\trn\trx\try\tireg\timm\tdelayed", f"{path}: header {lines[0]!r}")
    rows, seen = [], set()
    for n, line in enumerate(lines[1:], 2):
        f = line.split("\t")
        check(len(f) == 10, f"{path}:{n}: 10 fields expected")
        w, st = f[0], f[1]
        check(re.fullmatch(r"[0-9a-f]{12}|[0-9a-f]{16}", w) is not None, f"{path}:{n}: word {w!r}")
        check(w not in seen, f"{path}:{n}: duplicate")
        seen.add(w)
        check(st in ("ok", "unsupported", "bad_word"), f"{path}:{n}: status {st!r}")
        check((st == "bad_word") == (int(w, 16) >= 1 << 48), f"{path}:{n}: bad_word iff bit >= 48")
        if st != "ok":
            check(f[2:] == ["---"] * 8, f"{path}:{n}: error rows need '---'")
            rows.append(dict(line=n, word=w, status=st))
            continue
        op, cond, rn, rx, ry, ir, imm, dl = f[2:]
        check(op in OPS, f"{path}:{n}: op {op!r}")
        check(cond in CONDS and (cond == "always" or op in COMPUTE), f"{path}:{n}: cond {cond!r}")
        exp = dict(op=op, cond=cond, rn=0, rx=0, ry=0, ireg=0, imm=0, delayed=int(op == "jump"))
        for k, v in dict(rn=rn, rx=rx, ry=ry, ireg=ir, imm=imm).items():
            if k in FIELDS[op]:
                pat = r"[0-9a-f]{8}" if k == "imm" else r"0|[1-9][0-9]?"
                check(re.fullmatch(pat, v) is not None, f"{path}:{n}: {k}={v!r}")
                exp[k] = int(v, 16) if k == "imm" else int(v)
                check(k == "imm" or exp[k] <= (7 if k == "ireg" else 15), f"{path}:{n}: {k} range")
            else:
                check(v == "-", f"{path}:{n}: {k} must be '-' for {op}")
        check(dl == ("1" if op == "jump" else "0"), f"{path}:{n}: delayed {dl!r}")
        check(op != "jump" or exp["imm"] < 1 << 24, f"{path}:{n}: jump target")
        rows.append(dict(line=n, word=w, status=st, exp=exp))
    return rows


N = r"(\d{1,2})"
IMM = r"(0x[0-9A-Fa-f]+|\d+)"
CND = r"(?:IF (EQ|NE|LT|GE|LE|GT|TRUE) )?"
TEXT = [
    ("mul_f32", re.compile(rf"^{CND}F{N} = F{N} \* F{N};$")),
    ("mul_ssfr", re.compile(rf"^{CND}R{N} = R{N} \* R{N} \(SSFR\);$")),
    ("add_f32", re.compile(rf"^{CND}F{N} = F{N} \+ F{N};$")),
    ("sub_f32", re.compile(rf"^{CND}F{N} = F{N} - F{N};$")),
    ("pass_f32", re.compile(rf"^{CND}F{N} = PASS F{N};$")),
    ("comp_f32", re.compile(rf"^{CND}COMP ?\(F{N}, ?F{N}\);$")),
    ("add_i32", re.compile(rf"^{CND}R{N} = R{N} \+ R{N};$")),
    ("dm_load", re.compile(rf"^[RF]{N} = DM\({IMM}, I{N}\);$")),
    ("dm_store", re.compile(rf"^DM\({IMM}, I{N}\) = [RF]{N};$")),
    ("dm_load_abs", re.compile(rf"^[RF]{N} = DM\({IMM}\);$")),
    ("dm_store_abs", re.compile(rf"^DM\({IMM}\) = [RF]{N};$")),
    ("load_imm", re.compile(rf"^R{N} = {IMM};$")),
    ("load_imm_f", re.compile(r"^F(\d{1,2}) = (-?\d+\.\d+(?:[eE][-+]?\d+)?);$")),   # same Type 17 word
    ("jump", re.compile(r"^JUMP (0x[0-9A-Fa-f]+|\d+|[A-Za-z_]\w*) \(DB\);$")),
    ("nop", re.compile(r"^NOP;$")),
]


def text_expect(text: str):
    """Expected logical instruction (imm None = unresolved label) or None if outside v0.3."""
    for op, rx in TEXT:
        m = rx.match(text.strip())
        if not m:
            continue
        g = list(m.groups())
        if op == "load_imm_f":
            import struct
            bits = struct.unpack("<I", struct.pack("<f", float(g[1])))[0]
            check(struct.unpack("<f", struct.pack("<I", bits))[0] == float(g[1]), f"float literal {g[1]} inexact")
            op, g = "load_imm", [g[0], hex(bits)]
        e = dict(op=op, cond="always", rn=0, rx=0, ry=0, ireg=0, imm=0, delayed=int(op == "jump"))
        if op in COMPUTE:
            c = (g.pop(0) or "always").lower()
            e["cond"] = "always" if c == "true" else c
            regs = [int(v) for v in g]
            if max(regs) > 15:
                return None
            for k, v in zip({"pass_f32": ("rn", "rx"), "comp_f32": ("rx", "ry")}.get(op, ("rn", "rx", "ry")), regs):
                e[k] = v
        elif op in ("dm_load", "dm_load_abs", "load_imm"):
            e["rn"], e["imm"] = int(g[0]), int(g[1], 0)
            if op == "dm_load":
                e["ireg"] = int(g[2])
        elif op in ("dm_store", "dm_store_abs"):
            e["imm"] = int(g[0], 0)
            if op == "dm_store":
                e["ireg"], e["rn"] = int(g[1]), int(g[2])
            else:
                e["rn"] = int(g[1])
        elif op == "jump":
            e["imm"] = int(g[0], 0) if re.match(r"^(0x|\d)", g[0]) else None
        if e["rn"] > 15 or e["ireg"] > 7 or e["imm"] is not None and e["imm"] >= I32:
            return None
        return e
    return None


def read_tsv(path: Path, header: list[str]) -> list[dict]:
    lines = path.read_text(encoding="utf-8").rstrip("\n").split("\n")
    check(lines[0].split("\t") == header, f"{path}: header {lines[0]!r}")
    return [dict(zip(header, l.split("\t"))) for l in lines[1:] if l]


A8_HDR = ["source", "line", "pm_addr", "text", "linked_word", "tr_type", "tr_meaning", "a8_meaning", "verdict", "a8_tsv"]


def a8_kernels(root: Path) -> dict:
    rows = read_tsv(root / "research/g21k/fixtures/a8_check.tsv", A8_HDR)
    ks: dict = {}
    for r in rows:
        check(r["verdict"] == "agree", f"a8_check row not agreed: {r}")
        name = {"graph_att_mix": "graph_att_mix", "graph_att_mix_const": "graph_att_mix_const",
                "graph_fb_comb": "graph_fb_comb"}.get(r["source"][:-2], r["source"][:-2])
        ks.setdefault(name, []).append(dict(addr=int(r["pm_addr"], 16), word=r["linked_word"], text=r["text"]))
    check(set(ks) == set(KERNELS), f"a8 kernels {sorted(ks)} != model {sorted(KERNELS)}")
    for name, ws in ks.items():
        check([w["addr"] for w in ws] == list(range(ENTRY, ENTRY + len(ws))), f"{name}: PM not contiguous from 0x9000")
    return ks


def dests(words: list[dict]) -> set:
    out = set()
    for w in words:
        m = re.match(r"^(?:IF \w+ )?[RF](\d+) =", w["text"])
        if m:
            out.add(int(m.group(1)))
    return out


# ----------------------------------------------------------------- context
class Ctx:
    def __init__(self, a):
        self.root, self.work = Path(a.root), Path(a.work)
        self.work.mkdir(parents=True, exist_ok=True)
        self.runner = Runner(a.runner)
        self.summary: dict = {}

    def oracle(self, mode: str) -> dict:
        p = subprocess.run([sys.executable, "-I", "-B", str(self.root / "oracle/generate_v3.py"), "--seed",
                            str(SEED), "--count", str(COUNT), "--mode", mode], capture_output=True, timeout=1800)
        check(p.returncode == 0, f"oracle v3 {mode} failed: {p.stderr[:300]!r}")
        (self.work / f"oracle-v3-{mode}.json").write_bytes(p.stdout)
        digest = hashlib.sha256(p.stdout).hexdigest()
        pin = ORACLE_V3_SHA256[mode]
        check(pin is not None, f"oracle v3 {mode} hash not pinned yet (got {digest})")
        check(digest == pin, f"oracle v3 {mode} sha256 {digest} != pinned {pin}")
        doc = json.loads(p.stdout)
        check(doc.get("schema") == {"ops": "lab.v3ops.v1", "kernels": "lab.v3kernels.v1"}[mode], "oracle schema")
        return doc


def h8(v) -> int:
    check(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{8}", v) is not None, f"bad hex8 {v!r}")
    return int(v, 16)


def h5(v) -> int:
    check(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{5}", v) is not None and int(v, 16) < 1 << 19,
          f"bad status {v!r}")
    return int(v, 16)


def oracle_ops(ctx: Ctx) -> list[dict]:
    rows, ok, rej = [], 0, 0
    cov = {"mul_zero_ok": 0, "mul_negzero_rej": 0}
    for k, r in enumerate(ctx.oracle("ops")["rows"]):
        op = r["op"]
        check(op in ("mul_f32", "add_f32", "sub_f32", "pass_f32", "comp_f32", "add_i32", "mul_ssfr"), f"op row {k}")
        x = h8(r["x"])
        y = 0 if op == "pass_f32" else h8(r["y"])
        check(op != "pass_f32" or r["y"] == "-", f"op row {k}: pass y")
        si = h5(r["status_in"])
        mine = op_model(op, x, y, si)
        if r["result"] is None:
            check(r["status_out"] is None and r.get("error") == "unsupported_number", f"op row {k}: rejected format")
            check(mine is None, f"op row {k} {r}: oracle rejects, coordinator model gives {mine}")
            rej += 1
            fx, fy = f32_val(x), f32_val(y)
            if op == "mul_f32" and fx is not None and fy is not None and fx * fy == 0:
                cov["mul_negzero_rej"] += 1
            rows.append(dict(op=op, x=x, y=y, si=si, res=None))
            continue
        if op in ("mul_f32", "add_f32", "sub_f32"):
            e = {"mul_f32": f32_val(x) * f32_val(y), "add_f32": f32_val(x) + f32_val(y),
                 "sub_f32": f32_val(x) - f32_val(y)}[op]
            if f32_tie(e):
                cov[f"{op}_tie_ok"] = cov.get(f"{op}_tie_ok", 0) + 1
            if op == "mul_f32" and e == 0:
                cov["mul_zero_ok"] += 1
        res = None if op == "comp_f32" else h8(r["result"])
        check(op != "comp_f32" or r["result"] == "-", f"op row {k}: comp result")
        so = h5(r["status_out"])
        check(mine == (res, so), f"op row {k} {r}: coordinator model gives {mine}")
        ok += 1
        rows.append(dict(op=op, x=x, y=y, si=si, res=(res, so)))
    check(ok >= COUNT // 2 and rej >= 16, f"oracle ops: ok {ok}, rejected {rej}")
    for op in ("mul_f32", "add_f32", "sub_f32"):                       # v0.3.1 coverage (D-021)
        check(cov.get(f"{op}_tie_ok", 0) >= 16, f"oracle ops: {op} has {cov.get(f'{op}_tie_ok', 0)} in-domain ties")
    check(cov["mul_zero_ok"] >= 16 and cov["mul_negzero_rej"] >= 8, f"oracle ops: zero-product coverage {cov}")
    ctx.summary.update(oracle_ops_ok=ok, oracle_ops_rejected=rej, oracle_ops_cov=dict(sorted(cov.items())))
    return rows


def oracle_kernels(ctx: Ctx) -> list[dict]:
    rows, per, zero_in = [], {}, {}
    for k, r in enumerate(ctx.oracle("kernels")["rows"]):
        name = r["kernel"]
        check(name in KERNELS, f"kernel row {k}: {name!r}")
        slots = KERNELS[name][0]
        want_in = {s for s, kind, _ in slots if kind != "out"}
        check(set(r["inputs"]) == want_in, f"kernel row {k}: inputs {sorted(r['inputs'])} != {sorted(want_in)}")
        inputs = {s: h8(v) for s, v in r["inputs"].items()}
        res = {}
        tr: list = []
        for si in (0, 0x7FFFF):
            res[si] = kernel_model(name, inputs, si, tr if si == 0 else None)
        if r["out"] is None:
            check(r.get("error") == "unsupported_number", f"kernel row {k}: rejected format")
            check(res[0] is None and res[0x7FFFF] is None, f"kernel row {k} {r}: model gives {res[0]}")
            rows.append(dict(kernel=name, inputs=inputs, res=None))
        else:
            o = h8(r["out"])
            st = None if r["state"] is None else h8(r["state"])
            for si, key in ((0, "status_out_00000"), (0x7FFFF, "status_out_7ffff")):
                check(res[si] == (o, st, h5(r[key])), f"kernel row {k} {name} init {si:05x}: model {res[si]} != "
                      f"oracle {(r['out'], r['state'], r[key])}")
            rows.append(dict(kernel=name, inputs=inputs, res=res))
            if "zero_product" in tr:
                zero_in[name] = zero_in.get(name, 0) + 1
        c = per.setdefault(name, [0, 0])
        c[0 if r["out"] is not None else 1] += 1
    for name, (ok, rej) in per.items():
        check(ok >= 16, f"oracle kernels: {name} has only {ok} in-domain rows")
    check(set(per) == set(KERNELS), "oracle kernels: missing kernels")
    for name in ("gain_f32", "attenuverter", "mixer2", "onepole", "graph_fb_comb", "graph_att_mix"):
        check(zero_in.get(name, 0) >= 4, f"oracle kernels: {name} has {zero_in.get(name, 0)} in-domain zero-product rows")
    ctx.summary["oracle_kernel_rows"] = {n: v for n, v in sorted(per.items())}
    ctx.summary["oracle_kernel_zero_product_ok"] = dict(sorted(zero_in.items()))
    return rows


# ----------------------------------------------------------------- kernel machine
def kernel_lines(name: str, words: list[dict], inputs: dict, i7: int, st: int, seed: int, *, l7: int = 0,
                 ro_state: bool = False, drop_param: bool = False, replace: dict | None = None):
    g = splitmix(seed)
    rnd = lambda: next(g) & 0xFFFFFFFF
    slots = KERNELS[name][0]
    L = ["reset"] + [f"pm {w['addr']:06x} {(replace or {}).get(w['addr'], w['word'])}" for w in words]
    dm, regions = {}, {}
    for base in (0xC0F0, 0xC1F0, 0xC2F0):              # guard windows: 32 words each, r/w, random
        for a in range(base, base + 0x20):
            regions[a] = (1, 1)
            dm[a] = rnd()
    for s, kind, b in slots:
        if kind in ("in", "out"):
            for a in (b, b + 1):
                regions[a] = (1, 0) if kind == "in" else (1, 1)
                dm[a] = rnd()
            if kind == "in":
                dm[b + i7] = inputs[s]
        elif kind == "param":
            regions[b] = (1, 0)
            if drop_param:
                dm.pop(b, None)
            else:
                dm[b] = inputs[s]
        else:
            regions[b] = (1, 0 if ro_state else 1)
            dm[b] = inputs[s]
    for a in sorted(regions):
        r, w = regions[a]
        L.append(f"region {a:08x} {a:08x} {r} {w}")
    for a in sorted(dm):
        L.append(f"dm {a:08x} {dm[a]:08x}")
    regs = [rnd() for _ in range(16)]
    iregs = [rnd() for _ in range(7)] + [i7]
    lregs = [0] * 7 + [l7]
    L += [f"reg r {n} {v:08x}" for n, v in enumerate(regs)]
    L += [f"reg i {n} {v:08x}" for n, v in enumerate(iregs)]
    L += [f"reg l {n} {v:08x}" for n, v in enumerate(lregs)]
    L += [f"status {st:05x}", f"pc {ENTRY:06x}"]
    return L, dict(r=regs, i=iregs, l=lregs, st=st, pc=ENTRY, pend=(0, 0), dm=dm)


def expected_after(name: str, init: dict, i7: int, out: int, state, st: int) -> dict:
    want = dict(init, dm=dict(init["dm"]), st=st, pc=STOP, pend=(0, STOP))
    for s, kind, b in KERNELS[name][0]:
        if kind == "out":
            want["dm"][b + i7] = out
        if kind == "state":
            want["dm"][b] = state
    return want


# ----------------------------------------------------------------- commands
def cmd_tsv(ctx: Ctx) -> None:
    rows = parse_cases_v3(ctx.root / "decoder/cases_v3.tsv")
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    ops = set()
    for r, rep in zip(rows, out):
        st, got = decode_fields(rep)
        check(st == r["status"], f"cases_v3.tsv:{r['line']} {r['word']}: decoder {st}, TSV {r['status']}")
        if st == "ok":
            check(got == r["exp"], f"cases_v3.tsv:{r['line']} {r['word']}: decoder {got} != TSV {r['exp']}")
            ops.add(r["exp"]["op"])
    check(ops == set(OPS), f"cases_v3.tsv lacks positive rows for {sorted(set(OPS) - ops)}")
    ctx.summary.update(cases_v3_rows=len(rows), cases_v3_ok=sum(r["status"] == "ok" for r in rows))


def cmd_asm(ctx: Ctx) -> None:
    """External encoder: asm21k words (A8 kernels + original synthetic sources) vs lab::v3::decode."""
    rows = [dict(text=w["text"], word=w["word"], where=f"{k}@{w['addr']:06x}")
            for k, ws in a8_kernels(ctx.root).items() for w in ws]
    n_a8 = len(rows)
    for r in read_tsv(ctx.root / "research/g21k/fixtures/asm21k_words.tsv", ["source", "line", "text", "word"]):
        rows.append(dict(text=r["text"], word=r["word"], where=f"{r['source']}:{r['line']}"))
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    pos = neg = 0
    for r, rep in zip(rows, out):
        st, got = decode_fields(rep)
        e = text_expect(r["text"])
        where = f"{r['where']} {r['text']!r} {r['word']} -> {rep!r}"
        if e is None:
            check(st != "ok", f"v3 decoder accepts a word outside v0.3: {where}")
            neg += 1
            continue
        check(st == "ok", f"v3 decoder rejects an in-subset asm21k word: {where}")
        for k, v in e.items():
            check(v is None or got[k] == v, f"field {k}={got[k]} expected {v}: {where}")
        pos += 1
    check(pos >= n_a8, "asm check: too few positive rows")
    ctx.summary.update(asm_rows=len(rows), a8_rows=n_a8, asm_agree_ok=pos, asm_agree_rejected=neg)


def cmd_ops(ctx: Ctx) -> None:
    rows = oracle_ops(ctx)
    g = splitmix(SEED * 11)
    L, meta = [], []
    for k, r in enumerate(rows):
        regs = [next(g) & 0xFFFFFFFF for _ in range(16)]
        alias = k % 8 == 7 and r["op"] not in ("comp_f32",)
        rx, ry = 1, 2
        rn = rx if alias else 3
        regs[rx] = r["x"]
        if r["op"] != "pass_f32":
            regs[ry] = r["y"]
        L += ["reset"] + [f"reg r {n} {v:08x}" for n, v in enumerate(regs)] + [f"status {r['si']:05x}"]
        f = dict(rn=rn if r["op"] != "comp_f32" else 0, rx=rx, ry=ry if r["op"] != "pass_f32" else 0)
        L.append(f"exec {r['op']} always {f['rn']} {f['rx']} {f['ry']} 0 00000000 0")
        L.append("dump")
        meta.append((len(L) - 2, r, regs, rn))
    out = ctx.runner.run(L)
    for idx, r, regs, rn in meta:
        got = parse_dump(out[idx + 1])
        want_r = list(regs)
        if r["res"] is None:
            check(out[idx] == "exec unsupported_number", f"ops {r}: {out[idx]}")
            want_st = r["si"]
        else:
            check(out[idx] == "exec ok", f"ops {r}: {out[idx]}")
            res, want_st = r["res"]
            if res is not None:
                want_r[rn] = res
        check(got["r"] == want_r, f"ops {r['op']} x={r['x']:08x} y={r['y']:08x}: regs {got['r']} != {want_r}")
        check(got["st"] == want_st, f"ops {r['op']} x={r['x']:08x} y={r['y']:08x}: status {got['st']:05x} != {want_st:05x}")
    ctx.summary["ops_execs"] = len(meta)


def cmd_cond(ctx: Ctx) -> None:
    """Conditions per DOMAIN_V3, coordinator-derived expectations only."""
    g = splitmix(SEED * 13)
    L, meta = [], []
    X = 0x40490FDB                                    # pi, in N
    BAD = 0x7F800000                                  # +inf, outside N0
    for c in CONDS:
        for azan in range(4):
            for rep in range(4):
                st = (next(g) & 0x7FFFF) & ~(B["az"] | B["an"])
                st |= (B["az"] if azan & 1 else 0) | (B["an"] if azan & 2 else 0)
                for op, x in (("pass_f32", X), ("pass_f32", BAD), ("add_f32", BAD), ("mul_f32", X)):
                    regs = [next(g) & 0xFFFFFFFF for _ in range(16)]
                    regs[1], regs[2] = x, X
                    L += ["reset"] + [f"reg r {n} {v:08x}" for n, v in enumerate(regs)] + [f"status {st:05x}"]
                    L.append(f"exec {op} {c} 3 1 {0 if op == 'pass_f32' else 2} 0 00000000 0")
                    L.append("dump")
                    meta.append((len(L) - 2, c, st, op, x, regs))
    out = ctx.runner.run(L)
    seen = set()
    for idx, c, st, op, x, regs in meta:
        got = parse_dump(out[idx + 1])
        cv = cond_model(c, st)
        want_r, want_st = list(regs), st
        if cv is None:
            want = "unsupported_state"
        elif not cv:
            want = "ok"
        else:
            m = op_model(op, x, regs[2], st)
            if m is None:
                want = "unsupported_number"
            else:
                want, want_st = "ok", m[1]
                want_r[3] = m[0]
        seen.add((c, want))
        where = f"cond {c} st={st:05x} {op} x={x:08x}"
        check(out[idx] == f"exec {want}", f"{where}: {out[idx]} != exec {want}")
        check(got["r"] == want_r and got["st"] == want_st, f"{where}: state differs")
    check(("lt", "unsupported_state") in seen and ("eq", "ok") in seen, "cond coverage")
    ctx.summary["cond_execs"] = len(meta)


def cmd_kernels(ctx: Ctx) -> None:
    ks = a8_kernels(ctx.root)
    rows = oracle_kernels(ctx)
    L, meta = [], []
    for k, r in enumerate(rows):
        name, words = r["kernel"], ks[r["kernel"]]
        for i7 in (0, 1):
            for si in (0, 0x7FFFF):
                lines, init = kernel_lines(name, words, r["inputs"], i7, si, SEED * 1000 + k * 4 + i7 * 2 + (si & 1))
                L += lines + ["run 008192 64", "dump"]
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
            fail_word = [w for w in words if w["addr"] == pc]
            check(len(fail_word) == 1 and text_expect(fail_word[0]["text"])["op"] in COMPUTE,
                  f"{where}: failing pc {pc:06x} is not a compute op")
            redo.append((lines + [f"run 008192 {steps}", "dump"], got, where))
            rejc += 1
            continue
        out_v, state, st = r["res"][si]
        check(out[idx] == f"run ok {len(words)} 008192", f"{where}: {out[idx]}")
        diff_state(where, got, expected_after(name, init, i7, out_v, state, st), skip_r=dests(words))
        okc += 1
    if redo:
        L2 = [x for lines, _, _ in redo for x in lines]
        out2 = ctx.runner.run(L2)
        pos = 0
        for lines, got, where in redo:
            pos += len(lines)
            check(out2[pos - 2].startswith("run step_limit "), f"{where}: replay {out2[pos - 2]}")
            check(parse_dump(out2[pos - 1]) == got, f"{where}: state after rejection != state before failing step")
    ctx.summary.update(kernel_runs_ok=okc, kernel_runs_rejected=rejc)


def cmd_negative(ctx: Ctx) -> None:
    ks = a8_kernels(ctx.root)
    good = {"x": 0x3F000000, "k": 0x3E800000, "y1": 0x3DCCCCCD, "dp": 0x3C23D70A, "phase": 0x3F400000,
            "g": 0x3F000000, "z": 0x3E000000, "a": 0x40000000, "b": 0x3FC00000, "level": 0x3F400000}
    scen = []
    for name in ("onepole", "phase_acc", "graph_fb_comb"):
        ins = {s: good[s] for s, kind, _ in KERNELS[name][0] if kind != "out"}
        scen.append((name, ins, dict(ro_state=True), "bad_address"))
        scen.append((name, ins, dict(drop_param=True), "bad_address"))
    for name in ("mixer2", "onepole"):
        ins = {s: good[s] for s, kind, _ in KERNELS[name][0] if kind != "out"}
        scen.append((name, ins, dict(l7=1), "unsupported_state"))
        bad_word = {ENTRY + 3: "062004000014"}    # conditional jump: outside v0.3
        scen.append((name, ins, dict(replace=bad_word), "unsupported"))
    ins = {"dp": 0x3C23D70A, "phase": 0x3F800000}  # s = 1 + dp ; fine; phase=1 -> s>1 wraps: in domain
    scen.append(("phase_acc", ins, {}, "ok"))
    ins = {"dp": 0x3F000000, "phase": 0x3F000000}  # s = 1.0 -> t = 0 -> unsupported_number
    scen.append(("phase_acc", ins, {}, "unsupported_number"))
    scen.append(("gain_f32", {"a": 0x3FC00000, "b": 0}, {}, "ok"))                 # v0.3.1 +0 product
    scen.append(("onepole", {"x": 0x3F800000, "k": 0, "y1": 0x3F000000}, {}, "ok"))
    scen.append(("attenuverter", {"in": 0xBF800000, "att": 0}, {}, "unsupported_number"))   # -0 product
    scen.append(("mixer2", {"a": 0x3F800000, "b": 0x33800000, "level": 0x3F800000}, {}, "ok"))   # tie
    L, meta = [], []
    for k, (name, ins, kw, want) in enumerate(scen):
        for i7 in (0, 1):
            lines, init = kernel_lines(name, ks[name], ins, i7, 0, SEED * 77 + k * 2 + i7, **kw)
            L += lines + ["run 008192 64", "dump"]
            meta.append((len(L) - 2, name, kw, want, i7, init, ins))
    out = ctx.runner.run(L)
    for idx, name, kw, want, i7, init, ins in meta:
        where = f"negative {name} {sorted(kw)} i7={i7}"
        t = out[idx].split()
        check(t[1] == want, f"{where}: {out[idx]} (want {want})")
        if want == "ok":
            o, s, st = kernel_model(name, ins, 0)
            diff_state(where, parse_dump(out[idx + 1]), expected_after(name, init, i7, o, s, st),
                       skip_r=dests(ks[name]))
    ctx.summary["negative_scenarios"] = len(meta)


def cmd_protocol(ctx: Ctx) -> None:
    bad = ["pm 9000", "reg r 16 0", "status 80000", "status 7ffff0", "exec nop 0 0 0 0 00000000 0",
           "exec nop sometimes 0 0 0 0 00000000 0", "exec frob always 0 0 0 0 00000000 0", "decode XYZ", "run 8192",
           "frob"]
    for b in bad:
        out = ctx.runner.run([b], expect_rc=3)
        check(out[0].startswith("error "), f"runner accepted {b!r}: {out[0]!r}")
    ctx.summary["protocol_rejects"] = len(bad)


def cmd_selftest(_a) -> None:
    eq = lambda a, b, m: check(a == b, f"selftest {m}: {a!r} != {b!r}")
    one, two, half = 0x3F800000, 0x40000000, 0x3F000000
    eq(op_model("add_f32", one, one, 0), (two, B["af"]), "1+1")
    eq(op_model("sub_f32", one, two, 0), (0xBF800000, B["af"] | B["an"]), "1-2")
    eq(op_model("sub_f32", one, one, 0), None, "1-1 = 0 rejected")
    eq(op_model("add_f32", one, 0x33800000, 0), (one, B["af"]), "1 + 2^-24 tie, to even (down)")
    eq(op_model("add_f32", 0x3F800001, 0x33800000, 0), (0x3F800002, B["af"]), "tie, to even (up)")
    eq(op_model("sub_f32", one, 0x33000000, 0), (one, B["af"]), "1 - 2^-25 tie, to even")
    eq(op_model("mul_f32", 0x3FC00000, 0x3F800001, 0), (0x3FC00002, 0), "1.5 * (1+u) tie, to even (up)")
    eq(op_model("add_f32", 0x7F7FFFFF, 0x73000000, 0), None, "MAX tie overflows")
    eq(op_model("add_f32", one, 0x33800001, 0), (0x3F800001, B["af"]), "1 + just above half ulp rounds up")
    eq(op_model("add_f32", one, 0x337FFFFF, 0), (one, B["af"]), "1 + just below half ulp rounds down")
    eq(op_model("mul_f32", 0x7F000000, two, 0), None, "overflow")
    eq(op_model("mul_f32", 0x00800000, half, 0), None, "tiny")
    eq(op_model("mul_f32", 0, one, 0x7FFFF), (0, 0x7FFFF & ~MUL_MASK), "+0 product, mul flags cleared")
    eq(op_model("mul_f32", one, 0, 0), (0, 0), "1 * +0")
    eq(op_model("mul_f32", 0, 0, 0), (0, 0), "+0 * +0")
    eq(op_model("mul_f32", 0, 0xBF800000, 0), None, "+0 * -1 = -0 rejected")
    eq(op_model("mul_f32", 0xBF800000, 0, 0), None, "-1 * +0 = -0 rejected")
    eq(f32_tie(Fraction(1) + Fraction(1, 1 << 24)), True, "tie detect")
    eq(f32_tie(Fraction(3, 10)), False, "no tie")
    eq(op_model("mul_f32", 0x80000000, one, 0), None, "-0 operand")
    eq(op_model("mul_f32", half, half, 0x7FFFF), (0x3E800000, 0x7FFFF & ~(B["mv"] | B["mu"] | B["mi"] | B["mn"])),
       "mul flags only touch mn..mi")
    eq(op_model("comp_f32", one, two, 0), (None, B["an"] | B["af"]), "comp lt")
    eq(op_model("comp_f32", one, one, 0), (None, B["az"] | B["af"]), "comp eq")
    eq(op_model("pass_f32", 0, 0, 0), (0, B["az"] | B["af"]), "pass +0")
    eq(op_model("add_i32", 0x7FFFFFFF, 1, 0), (0x80000000, B["an"] | B["av"] | B["aos"]), "i32 signed overflow")
    eq(op_model("add_i32", 0xFFFFFFFF, 1, 0), (0, B["az"] | B["ac"]), "i32 carry")
    eq(cond_model("lt", B["az"] | B["an"]), None, "lt ambiguous")
    eq(cond_model("lt", B["an"] | B["av"]), None, "lt after fixed overflow (D-020)")
    eq(cond_model("lt", B["an"] | B["av"] | B["af"]), True, "lt float with av set")
    eq(cond_model("le", B["az"]), True, "le with az")
    eq(cond_model("gt", 0), True, "gt")
    eq(rn32(Fraction(3, 10)), 0x3E99999A, "0.3")
    eq(kernel_model("phase_acc", {"phase": 0x3F400000, "dp": 0x3E800000}, 0), None, "phase 0.75+0.25 -> t = 0")
    r = kernel_model("phase_acc", {"phase": 0x3F400000, "dp": 0x3E000000}, 0)   # 0.875 < 1
    eq(r, (0x3F600000, 0x3F600000, B["af"]), "phase no wrap")
    r = kernel_model("phase_acc", {"phase": 0x3F600000, "dp": 0x3E800000}, 0)   # 1.125 -> 0.125
    eq(r, (0x3E000000, 0x3E000000, B["af"]), "phase wrap")
    eq(kernel_model("gain_f32", {"a": 0x3FC00000, "b": 0}, 0x7FFFF), (0, None, 0x7FFFF & ~MUL_MASK), "gain 0")
    eq(kernel_model("attenuverter", {"in": 0xBF800000, "att": 0}, 0), None, "negative in, att 0 -> -0")
    eq(kernel_model("onepole", {"x": one, "k": 0, "y1": half}, 0), (half, half, B["af"]), "onepole k = 0 holds y1")
    eq(kernel_model("phase_u32", {"phase": 0xFFFFFFFF, "dp": 2}, 0)[:2], (1, 1), "u32 wrap")
    eq(text_expect("IF LT F1 = PASS F2;")["cond"], "lt", "text cond")
    eq(text_expect("COMP(F2, F0);")["rx"], 2, "text comp")
    eq(text_expect("R0 = 0x3F800000;")["imm"], 0x3F800000, "text imm")
    eq(text_expect("F1 = 1.5;"), dict(op="load_imm", cond="always", rn=1, rx=0, ry=0, ireg=0, imm=0x3FC00000,
                                      delayed=0), "float literal imm")
    eq(text_expect("IF NE JUMP target (DB);"), None, "conditional jump outside")
    eq(text_expect("F0 = F1 * F4, F8 = F8 + F12, F9 = F8 - F12;"), None, "multifunction outside")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["selftest", "tsv", "asm", "ops", "cond", "kernels", "negative", "protocol"])
    ap.add_argument("--runner")
    ap.add_argument("--root")
    ap.add_argument("--work")
    a = ap.parse_args()
    try:
        if a.command == "selftest":
            cmd_selftest(a)
            print("PASS integration.v3.selftest")
            return 0
        check(bool(a.runner and a.root and a.work), "--runner --root --work required")
        ctx = Ctx(a)
        globals()[f"cmd_{a.command}"](ctx)
        (ctx.work / f"summary-v3-{a.command}.json").write_text(json.dumps(ctx.summary, indent=1) + "\n")
        print(f"PASS integration.v3.{a.command}: {json.dumps(ctx.summary)}")
        return 0
    except Fail as e:
        print(f"FAIL integration.v3.{a.command}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
