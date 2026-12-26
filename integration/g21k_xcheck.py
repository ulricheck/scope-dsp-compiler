#!/usr/bin/env python3
"""integration.g21k.* — cross-check lab decoders against ADI's historical assembler.

Input: research/g21k/fixtures/asm21k_words.tsv. Each row holds an assembler
source line and the 48-bit word asm21k emitted for it (g21k lane f7aa68e,
route 2). This script parses the *source text* itself, with its own regexes and
no decoder logic, into the expected logical instruction for the v0.1/v0.2
subsets. It then requires:

  * every row whose text is in a subset decodes ok with exactly those fields;
  * every other row is not accepted by that decoder (unsupported / bad_word).

Evidence class: TEST against an external historical encoder. Agreement means
"consistent with ADI's tool", not hardware truth (D-018).
"""
from __future__ import annotations
import argparse, json, re, subprocess, sys
from pathlib import Path

N = r"(\d{1,2})"
IMM = r"(0x[0-9A-Fa-f]+|\d+)"
V2 = [
    ("mul_f32",  re.compile(rf"^F{N} = F{N} \* F{N};$")),
    ("mul_ssfr", re.compile(rf"^R{N} = R{N} \* R{N} \(SSFR\);$")),
    ("dm_load",  re.compile(rf"^[RF]{N} = DM\({IMM}, I{N}\);$")),
    ("dm_store", re.compile(rf"^DM\({IMM}, I{N}\) = [RF]{N};$")),
    ("jump",     re.compile(rf"^JUMP ({IMM}|[A-Za-z_]\w*) \(DB\);$")),
]

def fail(msg: str) -> None:
    print("FAIL", msg); sys.exit(1)

def expect_v2(text: str):
    for op, rx in V2:
        m = rx.match(text)
        if not m:
            continue
        g = m.groups()
        if op in ("mul_f32", "mul_ssfr"):
            rn, a, b = map(int, g)
            if max(rn, a, b) > 15: return None
            return dict(op=op, rn=rn, rx=a, ry=b, ireg=0, imm=0, delayed=0)
        if op == "dm_load":
            rn, imm, i = int(g[0]), int(g[1], 0), int(g[2])
            if rn > 15 or i > 7: return None
            return dict(op=op, rn=rn, rx=0, ry=0, ireg=i, imm=imm, delayed=0)
        if op == "dm_store":
            imm, i, rn = int(g[0], 0), int(g[1]), int(g[2])
            if rn > 15 or i > 7: return None
            return dict(op=op, rn=rn, rx=0, ry=0, ireg=i, imm=imm, delayed=0)
        target = g[0]
        imm = int(target, 0) if re.match(r"^(0x|\d)", target) else None  # labels: resolved by linker
        return dict(op=op, rn=0, rx=0, ry=0, ireg=0, imm=imm, delayed=1)
    return None

def expect_v1(text: str):
    m = V2[0][1].match(text)
    return None if not m else tuple(map(int, m.groups()))

def run(runner: str, words: list[str]) -> list[str]:
    p = subprocess.run([runner], input="".join(f"decode {w}\n" for w in words),
                       capture_output=True, text=True, timeout=120)
    out = p.stdout.splitlines()
    if p.returncode != 0 or len(out) != len(words):
        fail(f"{runner} rc={p.returncode} replies={len(out)}/{len(words)}")
    return out

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("check", choices=["v2", "v1"])
    ap.add_argument("--runner", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    tsv = Path(a.root) / "research/g21k/fixtures/asm21k_words.tsv"
    lines = tsv.read_text(encoding="utf-8").split("\n")
    if lines[0] != "source\tline\ttext\tword": fail("bad header")
    rows = [l.split("\t") for l in lines[1:] if l]
    for r in rows:
        if len(r) != 4 or not re.fullmatch(r"[0-9a-f]{12}", r[3]): fail(f"bad row {r}")
    words = [r[3] for r in rows]
    out = run(a.runner, words)
    pos = neg = 0
    for (src, ln, text, w), rep in zip(rows, out):
        t = rep.split()
        where = f"{src}:{ln} {text!r} {w} -> {rep!r}"
        if a.check == "v2":
            e = expect_v2(text)
            if e is None:
                if t[1] == "ok": fail(f"v2 accepts a word outside the subset: {where}")
                neg += 1; continue
            if t[1] != "ok" or t[2] != e["op"]: fail(f"v2 mismatch: {where}")
            got = dict(rn=int(t[3]), rx=int(t[4]), ry=int(t[5]), ireg=int(t[6]),
                       imm=int(t[7], 16), delayed=int(t[8]))
            for k, v in got.items():
                if e[k] is not None and e[k] != v: fail(f"v2 field {k}={v} expected {e[k]}: {where}")
            pos += 1
        else:
            e = expect_v1(text)
            if e is None:
                if t[1] == "ok": fail(f"v1 accepts a word outside the subset: {where}")
                neg += 1; continue
            if t[1:] != ["ok", *map(str, e), "mul_f32"]: fail(f"v1 mismatch: {where}")
            pos += 1
    if pos == 0: fail("no positive rows: fixture or parser broken")
    summ = {"g21k_rows": len(rows), "agree_ok": pos, "agree_rejected": neg}
    Path(a.work).mkdir(parents=True, exist_ok=True)
    (Path(a.work) / f"summary-g21k-{a.check}.json").write_text(json.dumps(summ) + "\n")
    print("PASS", f"integration.g21k.{a.check}:", json.dumps(summ))

if __name__ == "__main__":
    main()
