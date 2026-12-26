#!/usr/bin/env python3
"""SHARC Lab G3 integration driver (coordinator-owned): original gain kernel.

Drives integration/runner_v2 (lab_decoder + lab_machine, contract v0.2) and
checks it against independent inputs only:
  * integration/kernels/gain.tsv   coordinator hand-assembled kernel (GAIN.md)
  * decoder/cases_v2.tsv           decoder lane hand-derived words
  * oracle/generate_v2.py          oracle lane exact SSFR / kernel vectors
  * oracle/rejected_v2.json        oracle lane exclusions
plus a third exact SSFR model below (DOMAIN_V2), used to cross-check oracle
rows and to derive aliasing expectations. Imports nothing from worker lanes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SEED = 21065
COUNT = 1024
# Pinned after review of the oracle lane commit (see STATUS.md / DECISIONS.md).
ORACLE_V2_SHA256 = {"ssfr": "1622258eae3adf55e2aeaad914daf5b356633ee45d5cefcafbe32c30301caa14",
                    "kernel": "5494fe935806ed4d6af4fe4a388b5704c704a9bb587ca12b0a7c40a53e2e449a"}
OPS = ("mul_f32", "mul_ssfr", "dm_load", "dm_store", "jump")
STOP = 0x8192
ENTRY = 0x9000
IN, VOL, OUT = 0xC100, 0xC102, 0xC104
I32 = 1 << 32


class Fail(Exception):
    pass


def check(c: bool, msg: str) -> None:
    if not c:
        raise Fail(msg)


def s32(u: int) -> int:
    return u - I32 if u & 0x80000000 else u


# ----------------------------------------------------------------- DOMAIN_V2
def ssfr(xu: int, yu: int):
    """(result_u32, status_bits) or None (unsupported_number). DOMAIN_V2."""
    x, y = s32(xu), s32(yu)
    if x == y == -(1 << 31):
        return None                                   # (a)
    m = 2 * x * y
    t, f = m >> 32, m & 0xFFFFFFFF                    # floor division, low bits
    if f == 1 << 31:
        return None                                   # (b) tie
    if t in (0, -1) and f != 0:
        return None                                   # (c) MU region
    r = t + (1 if f > (1 << 31) else 0)
    check(-(1 << 31) <= r < (1 << 31), "internal: ssfr overflow outside (a)")
    return r & 0xFFFFFFFF, (0x01 if r < 0 else 0)


# ----------------------------------------------------------------- TSV
def parse_cases_v2(path: Path) -> list[dict]:
    raw = path.read_bytes()
    check(b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf"), f"{path}: CR/BOM")
    text = raw.decode("utf-8")
    check(text.endswith("\n"), f"{path}: final LF")
    lines = text[:-1].split("\n")
    hdr = "word\tstatus\top\trn\trx\try\tireg\timm\tdelayed"
    check(lines[0] == hdr, f"{path}: header {lines[0]!r}")
    need = {"mul_f32": ("rn", "rx", "ry"), "mul_ssfr": ("rn", "rx", "ry"),
            "dm_load": ("rn", "ireg", "imm"), "dm_store": ("rn", "ireg", "imm"), "jump": ("imm",)}
    rows, seen = [], set()
    for n, line in enumerate(lines[1:], 2):
        f = line.split("\t")
        check(len(f) == 9, f"{path}:{n}: 9 fields expected")
        w, st, op, rn, rx, ry, ir, imm, dl = f
        check(re.fullmatch(r"[0-9a-f]{12}|[0-9a-f]{16}", w) is not None, f"{path}:{n}: word {w!r}")
        check(w not in seen, f"{path}:{n}: duplicate")
        seen.add(w)
        wi = int(w, 16)
        if len(w) == 16:
            check(st == "bad_word" and wi >= 1 << 48, f"{path}:{n}: 16-digit words only for overflow rows")
        check(st in ("ok", "unsupported", "bad_word"), f"{path}:{n}: status {st!r}")
        if st == "bad_word":
            check(wi >= 1 << 48, f"{path}:{n}: bad_word needs bit >= 48")
        if st != "ok":
            check(f[2:] == ["---"] * 7, f"{path}:{n}: error rows need '---'")
            rows.append(dict(line=n, word=w, status=st))
            continue
        check(op in OPS, f"{path}:{n}: op {op!r}")
        vals = dict(rn=rn, rx=rx, ry=ry, ireg=ir, imm=imm)
        for k, v in vals.items():
            if k in need[op]:
                pat = r"[0-9a-f]{8}" if k == "imm" else r"0|[1-9][0-9]?"
                check(re.fullmatch(pat, v) is not None, f"{path}:{n}: {k}={v!r}")
                if k in ("rn", "rx", "ry"):
                    check(int(v) <= 15, f"{path}:{n}: {k} > 15")
                if k == "ireg":
                    check(int(v) <= 7, f"{path}:{n}: ireg > 7")
            else:
                check(v == "-", f"{path}:{n}: {k} must be '-' for {op}")
        check(dl == ("1" if op == "jump" else "0"), f"{path}:{n}: delayed {dl!r}")
        if op == "jump":
            check(int(imm, 16) < 1 << 24, f"{path}:{n}: jump target >= 2^24")
        rows.append(dict(line=n, word=w, status=st, op=op, **{k: vals[k] for k in need[op]}, delayed=dl))
    return rows


def parse_gain_tsv(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").rstrip("\n").split("\n")
    check(lines[0].split("\t")[:9] == ["pm_addr", "word", "op", "rn", "rx", "ry", "ireg", "imm", "delayed"],
          "gain.tsv header")
    out = []
    for line in lines[1:]:
        a, w, op, rn, rx, ry, ir, imm, dl, _src = line.split("\t")
        out.append(dict(addr=int(a, 16), word=w, op=op, rn=rn, rx=rx, ry=ry, ireg=ir, imm=imm, delayed=dl))
    return out


def expected_decode(r: dict) -> dict:
    """Fields the decoder must reproduce; '-' fields are not compared."""
    return {k: r[k] for k in ("op", "rn", "rx", "ry", "ireg", "imm", "delayed") if k in r and r[k] != "-"}


# ----------------------------------------------------------------- runner
class Runner:
    def __init__(self, exe: str):
        self.exe = exe

    def run(self, lines: list[str], expect_rc: int = 0) -> list[str]:
        p = subprocess.run([self.exe], input="\n".join(lines) + "\n", text=True, capture_output=True, timeout=900)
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
    check(t[0] == "decode" and len(t) in (9, 10), f"bad decode reply {reply!r}")
    check("CONTRACT_VIOLATION" not in t, f"decoder contract violation: {reply!r}")
    if t[1] != "ok":
        return t[1], {}
    op, rn, rx, ry, ir, imm, dl = t[2:9]
    return "ok", dict(op=op, rn=rn, rx=rx, ry=ry, ireg=ir, imm=imm, delayed=dl)


def splitmix(seed: int):
    s = seed & (2**64 - 1)
    while True:
        s = (s + 0x9E3779B97F4A7C15) & (2**64 - 1)
        z = s
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & (2**64 - 1)
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & (2**64 - 1)
        yield z ^ (z >> 31)


# ----------------------------------------------------------------- context
class Ctx:
    def __init__(self, a):
        self.root, self.work = Path(a.root), Path(a.work)
        self.work.mkdir(parents=True, exist_ok=True)
        self.runner = Runner(a.runner)
        self.summary: dict = {}
        self.kernel = parse_gain_tsv(self.root / "integration/kernels/gain.tsv")

    def oracle(self, mode: str) -> list[tuple[int, int, int, int]]:
        p = subprocess.run([sys.executable, "-I", "-B", str(self.root / "oracle/generate_v2.py"), "--seed",
                            str(SEED), "--count", str(COUNT), "--mode", mode], capture_output=True, timeout=900)
        check(p.returncode == 0, f"oracle v2 {mode} failed: {p.stderr[:300]!r}")
        (self.work / f"oracle-v2-{mode}.json").write_bytes(p.stdout)
        digest = hashlib.sha256(p.stdout).hexdigest()
        pin = ORACLE_V2_SHA256[mode]
        check(pin is not None, f"oracle v2 {mode} hash not pinned yet (got {digest})")
        check(digest == pin, f"oracle v2 {mode} sha256 {digest} != pinned {pin}")
        doc = json.loads(p.stdout)
        want = {"ssfr": ("lab.ssfr.v1", "ssfr-1.31"), "kernel": ("lab.gainkernel.v1", "sync-gain-1.31")}[mode]
        check((doc.get("schema"), doc.get("mode")) == want, f"oracle v2 {mode} schema/mode")
        rows = []
        for k, row in enumerate(doc["rows"]):
            check(len(row) == 4 and all(re.fullmatch(r"[0-9a-f]{8}", v) for v in row[:3])
                  and re.fullmatch(r"[0-9a-f]{2}", row[3]), f"oracle v2 {mode} row {k} format {row}")
            x, y, r, st = (int(v, 16) for v in row)
            if mode == "kernel":
                check(y < 1 << 31, f"kernel row {k}: vol outside [0, 2^31-1]")
            check(ssfr(x, y) == (r, st), f"oracle v2 {mode} row {k}: coordinator model gives {ssfr(x, y)}")
            rows.append((x, y, r, st))
        check(len(rows) >= COUNT + 5, f"oracle v2 {mode}: only {len(rows)} rows")
        self.summary[f"oracle_{mode}_rows"] = len(rows)
        return rows

    def rejected(self) -> list[tuple[int, int, str]]:
        doc = json.loads((self.root / "oracle/rejected_v2.json").read_text())
        check(doc.get("schema") == "lab.reject.v2", "rejected_v2 schema")
        res, classes = [], set()
        for k, row in enumerate(doc["rows"]):
            x, y, err, cls = row
            check(err == "unsupported_number", f"rejected_v2 row {k}: {err}")
            check(ssfr(int(x, 16), int(y, 16)) is None, f"rejected_v2 row {k} is in-domain by coordinator model")
            res.append((int(x, 16), int(y, 16), cls))
            classes.add(cls)
        check(len(classes) >= 3, f"rejected_v2 covers only {sorted(classes)}")
        return res


# ----------------------------------------------------------------- kernel setup
def kernel_setup(ctx: Ctx, i7: int, x: int, v: int, seed: int, *, status: int = 0, l7: int = 0,
                 drop: int | None = None, replace: dict | None = None, out_writable: bool = True,
                 init_inputs: bool = True) -> tuple[list[str], dict]:
    """Commands that build the kernel machine; returns (lines, expected-initial-dump)."""
    g = splitmix(seed)
    rnd = lambda: next(g) & 0xFFFFFFFF
    L = ["reset"]
    for k in ctx.kernel:
        if k["addr"] == drop:
            continue
        w = (replace or {}).get(k["addr"], k["word"])
        L.append(f"pm {k['addr']:06x} {w}")
    # Inputs readable, output writable; guard words on both sides in a writable+readable
    # region (any stray write or read-modify shows up as a changed word).
    L += ["region 0000c0f0 0000c0ff 1 1", f"region 0000c100 0000c103 1 0",
          f"region 0000c104 0000c105 1 {1 if out_writable else 0}", "region 0000c106 0000c10f 1 1"]
    dm = {}
    for a in list(range(0xC0F0, 0xC100)) + list(range(0xC106, 0xC110)) + [OUT, OUT + 1]:
        dm[a] = rnd()
    if init_inputs:
        for a in (IN, IN + 1, VOL, VOL + 1):
            dm[a] = rnd()
        dm[IN + i7], dm[VOL + i7] = x, v
    for a, val in dm.items():
        L.append(f"dm {a:08x} {val:08x}")
    regs = [rnd() for _ in range(16)]
    iregs = [rnd() for _ in range(7)] + [i7]
    lregs = [0] * 7 + [l7]
    for n, val in enumerate(regs):
        L.append(f"reg r {n} {val:08x}")
    for n, val in enumerate(iregs):
        L.append(f"reg i {n} {val:08x}")
    for n, val in enumerate(lregs):
        L.append(f"reg l {n} {val:08x}")
    L += [f"status {status:02x}", f"pc {ENTRY:06x}"]
    init = dict(r=regs, i=iregs, l=lregs, st=status, pc=ENTRY, pend=(0, 0), dm=dm)
    return L, init


def diff_state(where: str, got: dict, want: dict) -> None:
    for key in ("r", "i", "l", "st", "pc", "pend", "dm"):
        if got[key] != want[key]:
            if key in ("r", "i", "l"):
                bad = [f"{key}{n}:{a:08x}!={b:08x}" for n, (a, b) in enumerate(zip(got[key], want[key])) if a != b]
                raise Fail(f"{where}: {', '.join(bad)}")
            if key == "dm":
                ks = sorted(set(got["dm"]) | set(want["dm"]))
                bad = [f"{a:08x}:{got['dm'].get(a)}!={want['dm'].get(a)}" for a in ks if got["dm"].get(a) != want["dm"].get(a)]
                raise Fail(f"{where}: dm {', '.join(bad[:6])}")
            raise Fail(f"{where}: {key} {got[key]} != {want[key]}")


# ----------------------------------------------------------------- commands
def cmd_tsv(ctx: Ctx) -> None:
    rows = parse_cases_v2(ctx.root / "decoder/cases_v2.tsv")
    ok = [r for r in rows if r["status"] == "ok"]
    for op in OPS:
        check(sum(r.get("op") == op for r in ok) >= 2, f"cases_v2: fewer than 2 positives for {op}")
    check(sum(r["status"] == "bad_word" for r in rows) >= 1, "cases_v2: no overflow row")
    check(sum(r["status"] == "unsupported" for r in rows) >= 10, "cases_v2: fewer than 10 unsupported rows")
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    for r, reply in zip(rows, out):
        st, fields = decode_fields(reply)
        check(st == r["status"], f"first failing word {r['word']} (cases_v2.tsv:{r['line']}): {st} != {r['status']}")
        if st == "ok":
            exp = expected_decode(r)
            got = {k: fields[k] for k in exp}
            if "imm" in exp:
                got["imm"] = fields["imm"]
            check(got == exp, f"first failing word {r['word']} (cases_v2.tsv:{r['line']}): {got} != {exp}")
    ctx.summary.update(cases_v2_rows=len(rows), cases_v2_ok=len(ok))


def cmd_review(ctx: Ctx) -> None:
    out = ctx.runner.run([f"decode {k['word']}" for k in ctx.kernel])
    for k, reply in zip(ctx.kernel, out):
        st, fields = decode_fields(reply)
        exp = expected_decode(k)
        check(st == "ok" and {x: fields[x] for x in exp} == exp,
              f"coordinator kernel word {k['word']} @ {k['addr']:06x}: decoder {st} {fields}, listing {exp}")
    # Cross-consistency with the decoder lane's own rows.
    dec = {r["word"]: r for r in parse_cases_v2(ctx.root / "decoder/cases_v2.tsv")}
    shared = [k for k in ctx.kernel if k["word"] in dec]
    for k in shared:
        check(dec[k["word"]]["status"] == "ok" and expected_decode(dec[k["word"]]) == expected_decode(k),
              f"decoder TSV disagrees with kernel listing on {k['word']}")
    ctx.summary.update(review_words=len(ctx.kernel), shared_with_decoder=len(shared))


def run_kernel_batch(ctx: Ctx, cases: list, tag: str) -> int:
    """cases: (i7, x, v, expected_out_or_None, expected_status, initial_status)."""
    lines, meta = [], []
    for k, (i7, x, v, out, st, st0) in enumerate(cases):
        L, init = kernel_setup(ctx, i7, x, v, SEED * 7 + k, status=st0)
        lines += L + [f"run {STOP:06x} 64", "dump"]
        meta.append((len(lines) - 2, i7, x, v, out, st, st0, init))
    replies = ctx.runner.run(lines)
    for k, (idx, i7, x, v, out, st, st0, init) in enumerate(meta):
        where = f"{tag} vector {k} (I7={i7} in={x:08x} vol={v:08x})"
        r, d = replies[idx].split(), parse_dump(replies[idx + 1])
        want = json.loads(json.dumps(init))  # deep copy
        want["dm"] = dict(init["dm"])
        want["r"][0], want["r"][1] = x, v
        if out is None:
            check(r[1:] == ["unsupported_number", "3", "009003"], f"{where}: run {r[1:]} (want unsupported_number 3 009003)")
            want.update(pc=0x9003, pend=(2, STOP))
        else:
            check(r[1:] == ["ok", "5", f"{STOP:06x}"], f"{where}: run {r[1:]}")
            want["r"][2] = out
            want["dm"][OUT + i7] = out
            want.update(pc=STOP, pend=(0, d["pend"][1]), st=(st0 & 0xF0) | st)
        diff_state(where, d, want)
    return len(meta)


def cmd_kernel(ctx: Ctx) -> None:
    rows = ctx.oracle("kernel")
    cases = [(i7, x, v, out, st, 0) for i7 in (0, 1) for (x, v, out, st) in rows]
    # Sticky preservation: all sticky set, stale ASTAT flags set before the run.
    cases += [(k & 1, x, v, out, st, 0xFF) for k, (x, v, out, st) in enumerate(rows[:64])]
    n = run_kernel_batch(ctx, cases, "kernel")
    ctx.summary.update(kernel_runs=n)


def cmd_ssfr(ctx: Ctx) -> None:
    """Every oracle SSFR row via a logical exec (machine path), plus aliasing."""
    rows = ctx.oracle("ssfr")
    lines, meta = [], []
    g = splitmix(SEED + 99)
    for k, (x, y, r, st) in enumerate(rows):
        rn, rx, ry = 3 + (k % 5), 9 + (k % 3), 12 + (k % 4)
        regs = [next(g) & 0xFFFFFFFF for _ in range(16)]
        regs[rx], regs[ry] = x, y
        lines += ["reset"] + [f"reg r {n} {val:08x}" for n, val in enumerate(regs)]
        lines += [f"exec mul_ssfr {rn} {rx} {ry} 0 00000000 0", "dump"]
        meta.append((len(lines) - 2, k, x, y, r, st, rn, regs))
    # aliasing via the coordinator model: rn==rx, rn==ry, rx==ry, all equal
    for k, (x, y, _r, _st) in enumerate(rows[:256]):
        for (rn, rx, ry) in ((4, 4, 7), (7, 4, 7), (2, 5, 5), (6, 6, 6)):
            xv = x
            yv = x if rx == ry else y
            exp = ssfr(xv, yv)
            regs = [next(g) & 0xFFFFFFFF for _ in range(16)]
            regs[rx], regs[ry] = xv, yv
            lines += ["reset"] + [f"reg r {n} {val:08x}" for n, val in enumerate(regs)]
            lines += [f"exec mul_ssfr {rn} {rx} {ry} 0 00000000 0", "dump"]
            meta.append((len(lines) - 2, f"alias{k}:{rn},{rx},{ry}", xv, yv,
                         None if exp is None else exp[0], None if exp is None else exp[1], rn, regs))
    replies = ctx.runner.run(lines)
    for idx, k, x, y, r, st, rn, regs in meta:
        where = f"ssfr row {k} (x={x:08x} y={y:08x})"
        e, d = replies[idx].split()[1], parse_dump(replies[idx + 1])
        want_r = list(regs)
        if r is None:
            check(e == "unsupported_number", f"{where}: {e}")
            check(d["r"] == regs and d["st"] == 0, f"{where}: state changed on rejection")
            continue
        check(e == "ok", f"{where}: exec {e}")
        want_r[rn] = r
        check(d["r"] == want_r, f"{where}: registers {[(n, hex(a)) for n, (a, b) in enumerate(zip(d['r'], want_r)) if a != b]}")
        check(d["st"] == st, f"{where}: status {d['st']:02x} != {st:02x}")
    ctx.summary.update(ssfr_execs=len(meta))


def cmd_negative(ctx: Ctx) -> None:
    rej = ctx.rejected()
    cases = [(k & 1, x, y, None, 0, 0) for k, (x, y, _c) in enumerate(rej)]
    n_num = run_kernel_batch(ctx, cases, "rejected")
    x, v = 0x40000000, 0x40000000           # 0.5 * 0.5 = 0.25 (exact)
    out, st = ssfr(x, v)
    jump_word = next(k["word"] for k in ctx.kernel if k["op"] == "jump")
    scen = [
        # name, setup kwargs, run max, expected run reply, expected pc, pend, regs written, dm written
        ("out_not_writable", dict(out_writable=False), 64, ["bad_address", "4", "009004"], 0x9004, (1, STOP), {0: x, 1: v, 2: out}, {}),
        ("uninitialised_input", dict(init_inputs=False), 64, ["bad_address", "0", "009000"], 0x9000, (0, 0), {}, {}),
        ("l7_nonzero", dict(l7=8), 64, ["unsupported_state", "0", "009000"], 0x9000, (0, 0), {}, {}),
        ("missing_pm", dict(drop=0x9004), 64, ["bad_address", "4", "009004"], 0x9004, (1, STOP), {0: x, 1: v, 2: out}, {}),
        ("step_limit", dict(), 4, ["step_limit", "4", "009004"], 0x9004, (1, STOP), {0: x, 1: v, 2: out}, {}),
        ("jump_in_slot", dict(replace={0x9003: jump_word}), 64, ["bad_sequence", "3", "009003"], 0x9003, (2, STOP), {0: x, 1: v}, {}),
        ("unsupported_word", dict(replace={0x9003: "013e00170201"}), 64, ["unsupported", "3", "009003"], 0x9003, (2, STOP), {0: x, 1: v}, {}),
        ("bad_word_in_pm", dict(replace={0x9001: "0001ae010000c102"}), 64, ["bad_word", "1", "009001"], 0x9001, (0, 0), {0: x}, {}),
    ]
    lines, meta = [], []
    for k, (name, kw, mx, rr, pc, pend, wr, _dm) in enumerate(scen):
        for i7 in (0, 1):
            L, init = kernel_setup(ctx, i7, x, v, SEED * 31 + 2 * k + i7, **kw)
            lines += L + [f"run {STOP:06x} {mx}", "dump"]
            meta.append((len(lines) - 2, name, i7, rr, pc, pend, wr, init))
    # stop_pc inside the delay slots must NOT stop the run (DOMAIN_V2 `run`): execution
    # continues through both slots to 0x8192, where no PM word exists -> bad_address.
    for i7 in (0, 1):
        L, init = kernel_setup(ctx, i7, x, v, SEED * 37 + i7)
        lines += L + ["run 009003 64", "dump"]
        dm_after = dict(init["dm"])
        dm_after[OUT + i7] = out
        meta.append((len(lines) - 2, "stop_in_delay_slot", i7, ["bad_address", "5", f"{STOP:06x}"], STOP,
                     (0, STOP), {0: x, 1: v, 2: out}, dict(init, dm=dm_after)))
    replies = ctx.runner.run(lines)
    for idx, name, i7, rr, pc, pend, wr, init in meta:
        where = f"negative {name} I7={i7}"
        r, d = replies[idx].split(), parse_dump(replies[idx + 1])
        check(r[1:] == rr, f"{where}: run {r[1:]} != {rr}")
        want = dict(init, r=list(init["r"]), dm=dict(init["dm"]), pc=pc, pend=pend)
        for n, val in wr.items():
            want["r"][n] = val
        if 2 in wr:
            want["st"] = (init["st"] & 0xF0) | st
        diff_state(where, d, want)
    ctx.summary.update(negative_numeric=n_num, negative_scenarios=len(meta))


def cmd_protocol(ctx: Ctx) -> None:
    bad = ["pm 9000", "pm 1000000 0", "reg r 16 0", "reg i 8 0", "status 100", "run 8192", "exec mul 0 0 0 0 0 0",
           "decode XYZ", "region 0 1 2 0", "frob"]
    for b in bad:
        out = ctx.runner.run([b], expect_rc=3)
        check(out[0].startswith("error "), f"runner accepted {b!r}: {out[0]!r}")
    ctx.summary["protocol_rejects"] = len(bad)


def cmd_selftest(_a) -> None:
    eq = lambda a, b, m: check(a == b, f"selftest {m}: {a!r} != {b!r}")
    eq(ssfr(0x40000000, 0x40000000), (0x20000000, 0), "0.5*0.5")
    eq(ssfr(0xC0000000, 0x40000000), (0xE0000000, 1), "-0.5*0.5")
    eq(ssfr(0x80000000, 0x7FFFFFFF), (0x80000001, 1), "-1*(1-2^-31)")
    eq(ssfr(0x80000000, 0x80000000), None, "(a)")
    eq(ssfr(0x00000001, 0x00000001), None, "(c) tiny positive")
    eq(ssfr(0xFFFFFFFF, 0x00000001), None, "(c) tiny negative")
    eq(ssfr(0, 0x12345678), (0, 0), "zero")
    # tie: m = 2xy with low 32 bits == 2^31 -> xy = 2^30 * odd ; x=2^15, y=2^15 -> m=2^31
    eq(ssfr(1 << 15, 1 << 15), None, "(b)/(c) tie in MU region")
    # tie outside the MU region: x*y = 3*2^30 -> m = 2^32 + 2^31 -> t = 1, f = 2^31
    eq(ssfr(3 << 15, 1 << 15), None, "(b) tie, t = 1")
    eq(ssfr(3 << 15, (1 << 15) + 1), (0x00000002, 0), "just above tie rounds up: t=1, f=2^31+3*2^16 -> 2")

    # round up / down
    x, y = 0x40000001, 0x40000001          # m = 2*(2^30+1)^2 = 2^61 + 2^32 + 2 -> t = 2^29+1, f = 2
    eq(ssfr(x, y), (0x20000001, 0), "round down tiny remainder")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["selftest", "tsv", "review", "kernel", "ssfr", "negative", "protocol"])
    ap.add_argument("--runner")
    ap.add_argument("--root")
    ap.add_argument("--work")
    a = ap.parse_args()
    try:
        if a.command == "selftest":
            cmd_selftest(a)
            print("PASS integration.v2.selftest")
            return 0
        check(bool(a.runner and a.root and a.work), "--runner --root --work required")
        ctx = Ctx(a)
        globals()[f"cmd_{a.command}"](ctx)
        (ctx.work / f"summary-v2-{a.command}.json").write_text(json.dumps(ctx.summary, indent=1) + "\n")
        print(f"PASS integration.v2.{a.command}: {json.dumps(ctx.summary)}")
        return 0
    except Fail as e:
        print(f"FAIL integration.v2.{a.command}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
