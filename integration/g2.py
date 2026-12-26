#!/usr/bin/env python3
"""SHARC Lab G2 integration driver (coordinator-owned).

Drives integration/runner (linked to lab_decoder + lab_machine) through its
text protocol and checks it against independent inputs:
  * decoder/cases.tsv         (decoder lane, hand-derived words)
  * integration/review_cases.tsv (coordinator's independent manual derivation)
  * oracle/generate.py output (oracle lane, exact rational vectors)
  * oracle/rejected.json      (oracle lane, out-of-domain inputs)
Imports nothing from any worker lane. Exits non-zero on the first category of
failure and always reports the first failing word and row.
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
# Pinned canonical oracle output (oracle lane a195e6a, ORACLE.md). A change in
# the generator must be a deliberate, re-reviewed contract change.
ORACLE_SHA256 = "e2eb62f186d50e16f32363f8dfebf289e6cc9b647225b7b75ec972cdb7978141"
STATUSES = ("ok", "unsupported", "bad_word")
HEADER = "word\tstatus\tdst\tlhs\trhs"
OPS = ("move", "add_f32", "sub_f32", "mul_f32")


class Fail(Exception):
    pass


def check(cond: bool, msg: str) -> None:
    if not cond:
        raise Fail(msg)


# --------------------------------------------------------------------------
# Coordinator's own exact binary32 model (third implementation, Fraction-based)
# used only to cross-check oracle rows and to derive aliasing squares.
def f32_value(bits: int) -> Fraction | None:
    """Exact value of a +0 or normal binary32; None for anything else."""
    s, e, m = bits >> 31, (bits >> 23) & 0xFF, bits & 0x7FFFFF
    if bits == 0:
        return Fraction(0)
    if e == 0 or e == 0xFF:
        return None
    v = Fraction(m | 0x800000, 1 << 23) * (Fraction(2) ** (e - 127))
    return -v if s else v


def f32_encode_exact(v: Fraction) -> int | None:
    """Bits of v if it is +0 or exactly a normal binary32, else None."""
    if v == 0:
        return 0
    s = 1 if v < 0 else 0
    a = -v if s else v
    e = 0
    while a >= 2:
        a /= 2
        e += 1
    while a < 1:
        a *= 2
        e -= 1
    if not (-126 <= e <= 127):
        return None
    frac = (a - 1) * (1 << 23)
    if frac.denominator != 1:
        return None
    return (s << 31) | ((e + 127) << 23) | int(frac)


def lab_product(x: int, y: int) -> int | None:
    """Restricted-domain product per SPEC.md, or None (unsupported_number)."""
    if x == 0x80000000 or y == 0x80000000:
        return None
    vx, vy = f32_value(x), f32_value(y)
    if vx is None or vy is None:
        return None
    if vx == 0 or vy == 0:
        other = vy if vx == 0 else vx
        return 0 if other >= 0 else None
    return f32_encode_exact(vx * vy)


# --------------------------------------------------------------------------
# TSV parsing and strict validation (SPEC.md decoder/cases.tsv contract)
def parse_tsv(path: Path) -> list[dict]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise Fail(f"{path}: not UTF-8: {e}")
    check(raw.startswith(b"\xef\xbb\xbf") is False, f"{path}: BOM not allowed")
    check(b"\r" not in raw, f"{path}: CR found, LF line endings required")
    check(text.endswith("\n"), f"{path}: final LF missing")
    lines = text[:-1].split("\n")
    check(lines[0] == HEADER, f"{path}: header must be {HEADER!r}, got {lines[0]!r}")
    rows, seen = [], set()
    for n, line in enumerate(lines[1:], start=2):
        f = line.split("\t")
        check(len(f) == 5, f"{path}:{n}: expected 5 tab-separated fields, got {len(f)}")
        word, status, *regs = f
        check(status in STATUSES, f"{path}:{n}: bad status {status!r}")
        check(re.fullmatch(r"[0-9a-f]{12}|[0-9a-f]{16}", word) is not None,
              f"{path}:{n}: word must be 12 or 16 lowercase hex digits: {word!r}")
        w = int(word, 16)
        if len(word) == 16:
            check(status == "bad_word" and w >= 1 << 48,
                  f"{path}:{n}: 16-digit words are only for overflow (bad_word) rows")
        if status == "bad_word":
            check(w >= 1 << 48, f"{path}:{n}: bad_word row must have bits >= 48 set")
        check(word not in seen, f"{path}:{n}: duplicate word {word}")
        seen.add(word)
        if status == "ok":
            for r in regs:
                check(re.fullmatch(r"0|[1-9][0-9]?", r) is not None and int(r) <= 15,
                      f"{path}:{n}: register index must be decimal 0-15: {r!r}")
            d, l, r_ = map(int, regs)
        else:
            check(regs == ["---"] * 3, f"{path}:{n}: error rows need '---' in dst/lhs/rhs")
            d = l = r_ = None
        rows.append(dict(line=n, word=word, w=w, status=status, dst=d, lhs=l, rhs=r_))
    return rows


def validate_decoder_tsv(rows: list[dict]) -> dict:
    ok = [r for r in rows if r["status"] == "ok"]
    distinct = [r for r in ok if len({r["dst"], r["lhs"], r["rhs"]}) == 3]
    neg = [r for r in rows if r["status"] != "ok"]
    check(len(distinct) >= 2, "cases.tsv: need >= 2 positive words with distinct registers")
    # two positives that differ in all three fields (distinct inputs and destination)
    pair = any(a["dst"] != b["dst"] and a["lhs"] != b["lhs"] and a["rhs"] != b["rhs"]
               for i, a in enumerate(distinct) for b in distinct[i + 1:])
    check(pair, "cases.tsv: need two positive words with distinct inputs and destination")
    check(len(neg) >= 3, "cases.tsv: need >= 3 negative cases")
    check(any(r["status"] == "bad_word" for r in neg), "cases.tsv: need an overflow row")
    check(any(r["status"] == "unsupported" for r in neg), "cases.tsv: need unsupported rows")
    return dict(rows=len(rows), ok=len(ok), ok_distinct=len(distinct), negative=len(neg))


# --------------------------------------------------------------------------
class Runner:
    def __init__(self, exe: str):
        self.exe = exe

    def run(self, lines: list[str], expect_rc: int = 0) -> list[str]:
        p = subprocess.run([self.exe], input="\n".join(lines) + "\n", text=True,
                           capture_output=True, timeout=600)
        out = p.stdout.splitlines()
        check(p.returncode == expect_rc,
              f"runner exit {p.returncode} (expected {expect_rc}); stderr={p.stderr[:400]!r}")
        check(len(out) == len(lines), f"runner replied {len(out)} lines for {len(lines)} requests")
        return out

    def decode(self, words: list[str]) -> list[tuple]:
        res = []
        for w, line in zip(words, self.run([f"decode {w}" for w in words])):
            t = line.split()
            check(t[0] == "decode" and len(t) == 6, f"bad decode reply for {w}: {line!r}")
            res.append(tuple(t[1:]))
        return res


def regs_str(r: list[int]) -> str:
    return " ".join(f"{v:08x}" for v in r)


def splitmix64(state: int):
    while True:
        state = (state + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
        z = state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
        yield z ^ (z >> 31)


def sentinels(seed: int) -> list[int]:
    """Deterministic per-case register background; distinct, non-zero values."""
    g = splitmix64(seed)
    out: list[int] = []
    while len(out) < 16:
        v = next(g) & 0xFFFFFFFF
        if v and v not in out:
            out.append(v)
    return out


# --------------------------------------------------------------------------
class Ctx:
    def __init__(self, a):
        self.root = Path(a.root)
        self.work = Path(a.work)
        self.work.mkdir(parents=True, exist_ok=True)
        self.runner = Runner(a.runner)
        self.summary: dict = {}

    def tsv(self) -> list[dict]:
        return parse_tsv(self.root / "decoder/cases.tsv")

    def oracle(self) -> list[tuple[int, int, int]]:
        out = self.work / "gain-21065-1024.json"
        p = subprocess.run([sys.executable, "-I", "-B", str(self.root / "oracle/generate.py"),
                            "--seed", str(SEED), "--count", str(COUNT)],
                           capture_output=True, timeout=600)
        check(p.returncode == 0, f"oracle generate failed: {p.stderr[:400]!r}")
        out.write_bytes(p.stdout)
        digest = hashlib.sha256(p.stdout).hexdigest()
        check(digest == ORACLE_SHA256, f"oracle output sha256 {digest} != pinned {ORACLE_SHA256}")
        doc = json.loads(p.stdout)
        check(doc.get("schema") == "lab.gain.v1" and doc.get("mode") == "synthetic-f32",
              "oracle schema/mode")
        fixed = json.loads((self.root / "fixtures/gain.json").read_text())["rows"]
        rows = doc["rows"]
        check(len(rows) == 5 + COUNT, f"oracle rows {len(rows)} != {5 + COUNT}")
        check(rows[:5] == fixed, "oracle: first five rows must equal fixtures/gain.json")
        res = []
        for i, row in enumerate(rows):
            check(len(row) == 3 and all(re.fullmatch(r"[0-9a-f]{8}", v) for v in row),
                  f"oracle row {i}: bad format {row!r}")
            x, g, y = (int(v, 16) for v in row)
            # independent coordinator cross-check of the oracle's exact product
            check(lab_product(x, g) == y, f"oracle row {i}: coordinator exact model disagrees {row}")
            res.append((x, g, y))
        self.summary["oracle_rows"] = len(res)
        return res

    def rejected(self) -> list[tuple[int, int, str]]:
        doc = json.loads((self.root / "oracle/rejected.json").read_text())
        check(doc.get("schema") == "lab.reject.v1", "rejected.json schema")
        res = []
        for i, (x, g, err) in enumerate(doc["rows"]):
            check(err == "unsupported_number", f"rejected row {i}: unexpected error {err!r}")
            xi, gi = int(x, 16), int(g, 16)
            check(lab_product(xi, gi) is None,
                  f"rejected row {i}: coordinator model says in-domain: {x} {g}")
            res.append((xi, gi, err))
        check(len(res) > 0, "rejected.json empty")
        return res

    def verified_ok_words(self) -> list[dict]:
        """Decode every ok TSV word and verify indices BEFORE any execution."""
        ok = [r for r in self.tsv() if r["status"] == "ok"]
        got = self.runner.decode([r["word"] for r in ok])
        for r, g in zip(ok, got):
            exp = ("ok", str(r["dst"]), str(r["lhs"]), str(r["rhs"]), "mul_f32")
            check(g == exp, f"first failing word {r['word']} (cases.tsv:{r['line']}): "
                            f"decoded {g}, independent TSV says {exp}")
        return ok


def run_products(ctx: Ctx, word: str, dst: int, lhs: int, rhs: int,
                 cases: list[tuple[int, int, int | None]], tag: str) -> int:
    """Step `word` over cases (x, gain, expected or None=unsupported_number)."""
    lines, pre = [], []
    for i, (x, g, _) in enumerate(cases):
        r = sentinels(SEED * 1_000_003 + i)
        r[lhs] = x
        r[rhs] = g
        pre.append(r)
        lines.append(f"step {word} {regs_str(r)}")
    for i, ((x, g, y), r, line) in enumerate(zip(cases, pre, ctx.runner.run(lines))):
        t = line.split()
        where = f"first failing word {word} {tag} row {i} (x={x:08x} gain={g:08x})"
        check(t[0] == "step" and len(t) == 19, f"{where}: malformed reply {line!r}")
        check(t[1] == "ok", f"{where}: decode status {t[1]}")
        after = [int(v, 16) for v in t[3:]]
        if y is None:
            check(t[2] == "unsupported_number", f"{where}: expected unsupported_number, got {t[2]}")
            check(after == r, f"{where}: state modified on failure")
        else:
            check(t[2] == "ok", f"{where}: exec status {t[2]}, expected ok ({y:08x})")
            check(after[dst] == y, f"{where}: r{dst}={after[dst]:08x}, expected {y:08x}")
            for k in range(16):
                if k != dst:
                    check(after[k] == r[k], f"{where}: untouched r{k} changed "
                                            f"{r[k]:08x}->{after[k]:08x}")
    return len(cases)


# --------------------------------------------------------------------------
def cmd_tsv(ctx: Ctx) -> None:
    rows = ctx.tsv()
    ctx.summary["cases_tsv"] = validate_decoder_tsv(rows)
    got = ctx.runner.decode([r["word"] for r in rows])
    for r, g in zip(rows, got):
        if r["status"] == "ok":
            exp = ("ok", str(r["dst"]), str(r["lhs"]), str(r["rhs"]), "mul_f32")
        else:
            exp = (r["status"], "-", "-", "-", "-")
        check(g == exp, f"first failing word {r['word']} (cases.tsv:{r['line']}): got {g}, want {exp}")
    ctx.summary["tsv_decoded"] = len(rows)


def cmd_review(ctx: Ctx) -> None:
    rows = parse_tsv(Path(__file__).with_name("review_cases.tsv"))
    got = ctx.runner.decode([r["word"] for r in rows])
    for r, g in zip(rows, got):
        exp = (("ok", str(r["dst"]), str(r["lhs"]), str(r["rhs"]), "mul_f32") if r["status"] == "ok"
               else (r["status"], "-", "-", "-", "-"))
        check(g == exp, f"coordinator review word {r['word']} (review_cases.tsv:{r['line']}): "
                        f"decoder gives {g}, independent derivation says {exp}")
    # Consistency: any word present in both files must agree.
    dec = {r["word"]: r for r in ctx.tsv()}
    for r in rows:
        if r["word"] in dec:
            d = dec[r["word"]]
            check((d["status"], d["dst"], d["lhs"], d["rhs"]) ==
                  (r["status"], r["dst"], r["lhs"], r["rhs"]),
                  f"review and decoder TSV disagree on {r['word']}")
    ctx.summary["review_words"] = len(rows)


def cmd_g2(ctx: Ctx) -> None:
    vectors = ctx.oracle()
    words = [r for r in ctx.verified_ok_words() if len({r["dst"], r["lhs"], r["rhs"]}) == 3]
    check(len(words) >= 2, "fewer than two distinct-register success words")
    total = 0
    for r in words:
        total += run_products(ctx, r["word"], r["dst"], r["lhs"], r["rhs"],
                              [(x, g, y) for x, g, y in vectors], "oracle")
    ctx.summary.update(g2_words=[r["word"] for r in words], g2_cases=total)


def cmd_negative(ctx: Ctx) -> None:
    rej = ctx.rejected()
    words = [r for r in ctx.verified_ok_words() if len({r["dst"], r["lhs"], r["rhs"]}) == 3]
    n = 0
    for r in words:
        n += run_products(ctx, r["word"], r["dst"], r["lhs"], r["rhs"],
                          [(x, g, None) for x, g, _ in rej], "rejected")
    # Decoder-level errors: TSV error rows plus bit-48..63 overflow of every ok word.
    errs = [(r["word"], r["status"]) for r in ctx.tsv() if r["status"] != "ok"]
    for r in ctx.verified_ok_words():
        for b in range(48, 64):
            errs.append((f"{r['w'] | (1 << b):016x}", "bad_word"))
    base = sentinels(SEED)
    lines = [f"step {w} {regs_str(base)}" for w, _ in errs]
    for (w, st), line in zip(errs, ctx.runner.run(lines)):
        t = line.split()
        check(t[1] == st and t[2] == "-", f"first failing word {w}: got {t[1:3]}, want [{st}, -]")
        check([int(v, 16) for v in t[3:]] == base, f"word {w}: state modified without execution")
    # Machine-level errors through the same runner (logical instructions).
    ex = []
    for bad in ("16", "255", "4294967295"):
        for pos in range(3):
            idx = ["1", "2", "3"]
            idx[pos] = bad
            ex.append((f"mul_f32 {' '.join(idx)}", "bad_register"))
    for op in OPS[:3]:
        ex.append((f"{op} 1 2 3", "unsupported"))
        ex.append((f"{op} 16 2 3", "unsupported"))  # SPEC: other ops unsupported first
    lines = [f"exec {e} {regs_str(base)}" for e, _ in ex]
    for (e, st), line in zip(ex, ctx.runner.run(lines)):
        t = line.split()
        check(t[1] == st, f"exec {e}: got {t[1]}, want {st}")
        check([int(v, 16) for v in t[2:]] == base, f"exec {e}: state modified on failure")
    ctx.summary.update(negative_products=n, negative_decode=len(errs), negative_exec=len(ex))


def cmd_alias(ctx: Ctx) -> None:
    vectors = ctx.oracle()
    squares = sorted({(x, x, lab_product(x, x)) for x, _, _ in vectors
                      if lab_product(x, x) is not None} |
                     {(x, g, y) for x, g, y in vectors if x == g})
    check(len(squares) >= 16, f"too few square vectors ({len(squares)})")
    n = 0
    # Aliasing words supplied by the decoder lane, if any.
    for r in ctx.verified_ok_words():
        d, l, rr = r["dst"], r["lhs"], r["rhs"]
        if len({d, l, rr}) == 3:
            continue
        cases = squares if l == rr else vectors
        n += run_products(ctx, r["word"], d, l, rr, cases, "alias-word")
    # Logical aliasing over all registers via exec.
    lines, meta = [], []
    for a in range(16):
        b = (a + 5) % 16
        c = (a + 11) % 16
        pats = [("dst=lhs", a, a, b, vectors), ("dst=rhs", a, b, a, vectors),
                ("lhs=rhs", a, b, b, squares), ("all", a, a, a, squares)]
        for name, d, l, rr, cases in pats:
            for i, (x, g, y) in enumerate(cases[:64]):
                r = sentinels(SEED + 7919 * len(lines))
                r[l] = x
                r[rr] = g
                lines.append(f"exec mul_f32 {d} {l} {rr} {regs_str(r)}")
                meta.append((name, d, l, rr, i, x, g, y, r))
        del c
    for (name, d, l, rr, i, x, g, y, r), line in zip(meta, ctx.runner.run(lines)):
        t = line.split()
        where = f"alias {name} d={d} l={l} r={rr} row {i} (x={x:08x} gain={g:08x})"
        check(t[1] == "ok", f"{where}: status {t[1]}")
        after = [int(v, 16) for v in t[2:]]
        check(after[d] == y, f"{where}: r{d}={after[d]:08x} want {y:08x}")
        for k in range(16):
            if k != d:
                check(after[k] == r[k], f"{where}: r{k} changed")
    ctx.summary.update(alias_word_cases=n, alias_exec_cases=len(lines), alias_square_vectors=len(squares))


def cmd_protocol(ctx: Ctx) -> None:
    zeros = " ".join(["00000000"] * 16)
    bad = ["decode", "decode 0X1", "decode 013E00130234", "decode 1ffffffffffffffff",
           f"step zz {zeros}", "step 013e00130234 00", f"exec mul 1 2 3 {zeros}",
           f"exec mul_f32 -1 2 3 {zeros}", f"exec mul_f32 1 2 99999999999 {zeros}", "frobnicate"]
    for b in bad:
        out = ctx.runner.run([b], expect_rc=3)
        check(out[0].startswith("error "), f"runner accepted malformed line {b!r}: {out[0]!r}")
    ctx.summary["protocol_rejects"] = len(bad)


def cmd_selftest(_a) -> None:
    """Checks of the driver's own logic; needs no worker lane."""
    import tempfile
    assert_eq = lambda a, b, m: check(a == b, f"selftest {m}: {a!r} != {b!r}")
    assert_eq(lab_product(0x3F800000, 0x3F000000), 0x3F000000, "1*0.5")
    assert_eq(lab_product(0xBF000000, 0x3F000000), 0xBE800000, "-0.5*0.5")
    assert_eq(lab_product(0x00000000, 0x3F800000), 0x00000000, "+0*1")
    assert_eq(lab_product(0x00000000, 0x00000000), 0x00000000, "+0*+0")
    assert_eq(lab_product(0x00000000, 0xBF800000), None, "+0*-1")
    assert_eq(lab_product(0x80000000, 0x3F800000), None, "-0")
    assert_eq(lab_product(0x3F800001, 0x3F800001), None, "inexact")
    assert_eq(lab_product(0x7F7FFFFF, 0x40000000), None, "overflow")
    assert_eq(lab_product(0x00800000, 0x3F000000), None, "subnormal result")
    assert_eq(lab_product(0x00800000, 0x3F800000), 0x00800000, "min normal")
    assert_eq(lab_product(0x7F7FFFFF, 0x3F800000), 0x7F7FFFFF, "max normal")
    assert_eq(lab_product(0x7F800000, 0x3F800000), None, "inf")
    assert_eq(lab_product(0x7FC00000, 0x3F800000), None, "nan")
    assert_eq(lab_product(0x00000001, 0x3F800000), None, "subnormal operand")
    good = HEADER + "\n013e00130234\tok\t2\t3\t4\n0001013e00130234\tbad_word\t---\t---\t---\n"
    bads = [good.replace("\n", "\r\n"), good.replace("ok\t2", "ok\t02"),
            good.replace("013e00130234\tok", "013E00130234\tok"), good[:-1],
            good.replace("\t---\t---\t---", "\t---\t---"), good.replace("bad_word", "unsupported"),
            good.replace("ok\t2\t3\t4", "ok\t2\t3\t16"), good + good.split("\n", 1)[1]]
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "c.tsv"
        p.write_text(good, newline="")
        assert_eq(len(parse_tsv(p)), 2, "good tsv")
        for i, b in enumerate(bads):
            p.write_text(b, newline="")
            try:
                parse_tsv(p)
            except Fail:
                continue
            raise Fail(f"selftest: malformed TSV variant {i} accepted")
    assert_eq(sentinels(1), sentinels(1), "sentinel determinism")
    check(len(set(sentinels(2))) == 16, "sentinels distinct")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["selftest", "tsv", "review", "protocol", "g2", "alias", "negative"])
    ap.add_argument("--runner")
    ap.add_argument("--root")
    ap.add_argument("--work")
    a = ap.parse_args()
    try:
        if a.command == "selftest":
            cmd_selftest(a)
            print("PASS integration.selftest")
            return 0
        check(bool(a.runner and a.root and a.work), "--runner, --root and --work are required")
        ctx = Ctx(a)
        globals()[f"cmd_{a.command}"](ctx)
        (ctx.work / f"summary-{a.command}.json").write_text(json.dumps(ctx.summary, indent=1) + "\n")
        print(f"PASS integration.{a.command}: {json.dumps(ctx.summary)}")
        return 0
    except Fail as e:
        print(f"FAIL integration.{a.command}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
