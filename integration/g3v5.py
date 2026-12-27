#!/usr/bin/env python3
"""G3d integration driver for contract v0.5 (D-023). Coordinator-owned.

Three-way check as G3c: asm21k words vs lab::v5::decode, the pinned oracle (oracle/generate_v5.py) vs the
coordinator model below (built on g3v4/g3v3), all run through lab_machine v5 via lab_runner_v5. The v0.4 and
v0.3 oracles and kernels are re-run on the v5 machine (commands v4-*, v3-*).

Commands: selftest tsv asm ops jumps kernels negative protocol v4-ops v4-jumps v4-kernels v3-ops v3-cond v3-kernels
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
from g3v3 import B, Fail, check, splitmix, parse_dump, diff_state, read_tsv, h5, h8

SEED = 21065
COUNT = 1024
ORACLE_V5_SHA256 = {"ops": "723ce5949d55254883831bcffee75f4282871bb7fe56919c70b35f1193183474",
                    "kernels": "8018e41f783d739b3633307b4bb57f983b0f17145319dfd9c05bf90aed5a5b1d"}
STOP, ENTRY, RUN_LIMIT = 0x8192, 0x9000, 128
MF = v4.MF
OPS = v4.OPS + ("jump_pc",)
CONDS = v3.CONDS
COMPUTE = v4.COMPUTE
mf_model = v4.mf_model


def s24(u: int) -> int:
    return u - (1 << 24) if u & 0x800000 else u


# ----------------------------------------------------------------- DOMAIN_V5 model
def written(op: str, res: dict, overlap: str) -> dict:
    """Register-visible results after UM p. 2-10 precedence (ALU over multiplier)."""
    if overlap == "none":
        return dict(res)
    check(overlap in ("m=a", "m=s") and "m" in res and overlap[2] in res, f"internal: overlap {overlap} for {op}")
    return {k: v for k, v in res.items() if k != "m"}


def jump_pc_model(pc: int, rel_field: int, delayed: int, cond: str, st: int, pend: int):
    """(error, new pc, new pending tuple) for execute(); pc/pending unchanged unless stated."""
    if pend:
        return "bad_sequence", None
    cv = v3.cond_model(cond, st)
    if cv is None:
        return "unsupported_state", None
    if not cv:
        return "ok", None
    t = pc + s24(rel_field)
    if t < 0 or t >= 1 << 24:
        return "unsupported_state", None
    return "ok", ("pend", t) if delayed else ("pc", t)


SLOTS = {
    "clip_hi_pc": v4.SLOTS["clip_hi"],
    "repeat_gain_pc": v4.SLOTS["repeat_gain"],
    "mf_overlap": [("a", "in", 0xC100), ("b", "in", 0xC102), ("x", "in", 0xC104), ("y", "in", 0xC106),
                   ("s1", "out", 0xC108), ("d", "out", 0xC10A)],
}


def kernel_model(name: str, v: dict, st: int):
    """(out, state, steps, status, branch) or None. Follows V5-KERNELS listings."""
    if name == "clip_hi_pc":
        return v4.kernel_model("clip_hi", v, st)
    if name == "repeat_gain_pc":
        return v4.kernel_model("repeat_gain", v, st)
    check(name == "mf_overlap", f"unknown kernel {name}")
    k = v4.KM(st)
    try:
        s1 = k.mf("mf_mul_add", v["a"], v["b"], v["x"], v["y"])["a"]          # F8 = F0*F4, F8 = F8+F12: ALU wins
        r = k.mf("mf_mul_addsub", v["a"], v["b"], s1, v["y"])               # F9 = p2, F10 = t, F9 = d: ALU wins
    except v4.Rej:
        return None
    return {"s1": s1, "d": r["s"]}, {}, 9, k.st, None


# ----------------------------------------------------------------- text
N = r"(\d{1,2})"
CND = v4.CND
JPC_RX = re.compile(rf"^{CND}JUMP \(PC, ?(-?0x[0-9A-Fa-f]+|-?\d+|[A-Za-z_]\w*)\)( \(DB\))?;$")


def text_expect(text: str, wrap: bool = False):
    """Expected v0.5 logical instruction (imm None = label resolved by the linker), or None if outside v0.5.

    wrap=True models the asm21k quirk (g21k lane, aae4464): numeric (PC, n) outside 24-bit two's complement is
    silently truncated to the low 24 bits; the word is then an ordinary jump_pc."""
    t = text.strip()
    m = JPC_RX.match(t)
    if m:
        e = v4.blank("jump_pc")
        e["cond"], e["delayed"] = v4.cond_of(m.group(1)), int(m.group(3) is not None)
        g = m.group(2)
        if re.match(r"^-?(0x|\d)", g):
            n = int(g, 0)
            if not -(1 << 23) <= n < 1 << 23 and not wrap:
                return None
            e["imm"] = n & 0xFFFFFF
        else:
            e["imm"] = None
        return e
    for op, rx in v4.MF_RX:
        m = rx.match(t)
        if not m:
            continue
        g = [int(x) for x in m.groups()[1:]]
        if max(g) > 15:
            return None
        e = v4.blank(op)
        e["cond"] = v4.cond_of(m.group(1))
        if op in ("mf_mul_add", "mf_mul_sub"):
            e["rn"], e["rx"], e["ry"], e["ra"], e["rxa"], e["rya"] = g
        elif op == "addsub_f32":
            e["ra"], e["rxa"], e["rya"], e["rs"], x2, y2 = g
            if (x2, y2) != (e["rxa"], e["rya"]) or e["ra"] == e["rs"]:
                return None
        else:
            e["rn"], e["rx"], e["ry"], e["ra"], e["rxa"], e["rya"], e["rs"], x2, y2 = g
            if (x2, y2) != (e["rxa"], e["rya"]) or e["ra"] == e["rs"]:
                return None
        if op != "addsub_f32" and not (e["rx"] <= 3 and 4 <= e["ry"] <= 7 and 8 <= e["rxa"] <= 11 and
                                       12 <= e["rya"] <= 15):
            return None
        return e                                       # v0.5: rn may equal ra (or rs) — ALU wins
    return v4.text_expect(t)


def overlap_of(e: dict) -> str:
    if e["op"] in ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub") and e["rn"] == e["ra"]:
        return "m=a"
    if e["op"] == "mf_mul_addsub" and e["rn"] == e["rs"]:
        return "m=s"
    return "none"


def v5_kernels(root: Path) -> dict:
    ks: dict = {}
    for r in read_tsv(root / "research/g21k/fixtures/v5_words.tsv", v4.V4W_HDR):
        ks.setdefault(r["kernel"], []).append(dict(addr=int(r["pm_addr"], 16), word=r["linked_word"], text=r["text"]))
    check(set(ks) == set(SLOTS), f"v5 kernels {sorted(ks)} != model {sorted(SLOTS)}")
    for name, ws in ks.items():
        check([w["addr"] for w in ws] == list(range(ENTRY, ENTRY + len(ws))), f"{name}: PM not contiguous")
        for w in ws:
            check(re.fullmatch(r"[0-9a-f]{12}", w["word"]) is not None, f"{name}: word {w['word']!r}")
            check(text_expect(w["text"]) is not None, f"{name}: listing line outside v0.5: {w['text']!r}")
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
        self.a = a
        self.root, self.work = Path(a.root), Path(a.work)
        self.work.mkdir(parents=True, exist_ok=True)
        self.runner = v4.Runner(a.runner)
        self.summary: dict = {}

    def oracle(self, mode: str) -> dict:
        p = subprocess.run([sys.executable, "-I", "-B", str(self.root / "oracle/generate_v5.py"), "--seed",
                            str(SEED), "--count", str(COUNT), "--mode", mode], capture_output=True, timeout=1800)
        check(p.returncode == 0, f"oracle v5 {mode} failed: {p.stderr[:300]!r}")
        (self.work / f"oracle-v5-{mode}.json").write_bytes(p.stdout)
        digest = hashlib.sha256(p.stdout).hexdigest()
        pin = ORACLE_V5_SHA256[mode]
        check(pin is not None, f"oracle v5 {mode} hash not pinned yet (got {digest})")
        check(digest == pin, f"oracle v5 {mode} sha256 {digest} != pinned {pin}")
        doc = json.loads(p.stdout)
        check(doc.get("schema") == {"ops": "lab.v5ops.v1", "kernels": "lab.v5kernels.v1"}[mode], "oracle schema")
        return doc


def oracle_ops(ctx: Ctx) -> list[dict]:
    rows, per = [], {}
    for k, r in enumerate(ctx.oracle("ops")["rows"]):
        op, ov = r["op"], r["overlap"]
        check(op in MF and ov in ("none", "m=a", "m=s"), f"op row {k}: {op!r} {ov!r}")
        check(ov == "none" or op != "addsub_f32", f"op row {k}: addsub overlap")
        check(ov != "m=s" or op == "mf_mul_addsub", f"op row {k}: m=s only for mf_mul_addsub")
        xm = None if op == "addsub_f32" else h8(r["xm"])
        ym = None if op == "addsub_f32" else h8(r["ym"])
        xa, ya, si = h8(r["xa"]), h8(r["ya"]), h5(r["status_in"])
        mine = mf_model(op, xm, ym, xa, ya, si)
        c = per.setdefault(f"{op}/{ov}", [0, 0])
        if r["result"] is None:
            check(r["status_out"] is None and r["written"] is None and r.get("error") == "unsupported_number",
                  f"op row {k}: rejected format")
            check(mine is None, f"op row {k} {r}: oracle rejects, coordinator model gives {mine}")
            c[1] += 1
            rows.append(dict(op=op, ov=ov, xm=xm, ym=ym, xa=xa, ya=ya, si=si, res=None))
            continue
        res = {kk: h8(vv) for kk, vv in r["result"].items()}
        wr = {kk: h8(vv) for kk, vv in r["written"].items()}
        so = h5(r["status_out"])
        check(mine == (res, so), f"op row {k} {r}: coordinator model gives {mine}")
        check(wr == written(op, res, ov), f"op row {k}: oracle written {wr} != precedence model {written(op, res, ov)}")
        c[0] += 1
        rows.append(dict(op=op, ov=ov, xm=xm, ym=ym, xa=xa, ya=ya, si=si, res=(wr, so)))
    for op in ("mf_mul_add", "mf_mul_sub", "mf_mul_addsub"):
        check(per.get(f"{op}/m=a", [0])[0] >= 48, f"oracle ops: {op} m=a in-domain {per.get(f'{op}/m=a')}")
        check(per.get(f"{op}/m=a", [0, 0])[1] >= 8, f"oracle ops: {op} m=a rejected {per.get(f'{op}/m=a')}")
    # brief: >= 48 overlap rows per op; m=s is a share of mf_mul_addsub's (m=a + m=s), so require >= 32 on its own
    check(per.get("mf_mul_addsub/m=s", [0])[0] >= 32, f"oracle ops: m=s {per.get('mf_mul_addsub/m=s')}")
    check(per.get("mf_mul_addsub/m=a", [0])[0] + per.get("mf_mul_addsub/m=s", [0])[0] >= 48, "oracle ops: addsub overlaps")
    ctx.summary["oracle_ops"] = {o: v for o, v in sorted(per.items())}
    return rows


def oracle_kernels(ctx: Ctx) -> list[dict]:
    rows, per, branches = [], {}, {}
    for k, r in enumerate(ctx.oracle("kernels")["rows"]):
        name = r["kernel"]
        check(name in SLOTS, f"kernel row {k}: {name!r}")
        slots = SLOTS[name]
        check(set(r["inputs"]) == {s for s, kind, _ in slots if kind != "out"}, f"kernel row {k}: inputs")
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
        c[0] += 1
        b = res[0][4]
        if b is not None:
            branches.setdefault(name, {}).setdefault(str(b), 0)
            branches[name][str(b)] += 1
        rows.append(dict(kernel=name, inputs=inputs, res=res))
    check(set(per) == set(SLOTS), "oracle kernels: missing kernels")
    for name, (ok, rej) in per.items():
        check(ok >= 64, f"oracle kernels: {name} has only {ok} in-domain rows")
    b = branches.get("clip_hi_pc", {})
    check(b.get("True", 0) >= 16 and b.get("False", 0) >= 16, f"oracle kernels: clip_hi_pc branches {b}")
    check(set(branches.get("repeat_gain_pc", {})) == {str(n) for n in range(1, 9)}, "oracle kernels: repeat n coverage")
    check(per["mf_overlap"][1] >= 8, "oracle kernels: mf_overlap rejections")
    ctx.summary["oracle_kernel_rows"] = {n: v for n, v in sorted(per.items())}
    ctx.summary["oracle_kernel_branches"] = branches
    return rows


# ----------------------------------------------------------------- commands
def cmd_tsv(ctx: Ctx) -> None:
    rows = v4.parse_cases_v4(ctx.root / "decoder/cases_v5.tsv", OPS, COMPUTE)
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    ops, ovl = set(), 0
    for r, rep in zip(rows, out):
        st, got = v4.decode_fields(rep)
        check(st == r["status"], f"cases_v5.tsv:{r['line']} {r['word']}: decoder {st}, TSV {r['status']}")
        if st == "ok":
            check(got == r["exp"], f"cases_v5.tsv:{r['line']} {r['word']}: decoder {got} != TSV {r['exp']}")
            ops.add(r["exp"]["op"])
            ovl += overlap_of(r["exp"]) != "none"
    check(ops == set(OPS), f"cases_v5.tsv lacks positive rows for {sorted(set(OPS) - ops)}")
    check(ovl >= 4, f"cases_v5.tsv: only {ovl} overlap rows")
    ctx.summary.update(cases_v5_rows=len(rows), cases_v5_ok=sum(r["status"] == "ok" for r in rows), cases_v5_overlap=ovl)


def cmd_asm(ctx: Ctx) -> None:
    rows = []
    for tag, ks in (("v5", v5_kernels(ctx.root)), ("v4", v4.v4_kernels(ctx.root)), ("a8", v3.a8_kernels(ctx.root))):
        for name, ws in ks.items():
            rows += [dict(text=w["text"], word=w["word"], where=f"{tag}:{name}@{w['addr']:06x}") for w in ws]
    fx = ctx.root / "research/g21k/fixtures"
    for f in ("asm21k_words.tsv", "asm21k_words_v4.tsv"):
        for r in read_tsv(fx / f, ["source", "line", "text", "word"]):
            rows.append(dict(text=r["text"], word=r["word"], where=f"{r['source']}:{r['line']}"))
    # v5 corpus: linked words (label rows carry the final displacement, not the object-file target)
    for r in read_tsv(fx / "asm21k_linked_v5.tsv", ["source", "line", "pm_addr", "text", "word"]):
        rows.append(dict(text=r["text"], word=r["word"], where=f"{r['source']}:{r['line']}@{r['pm_addr']}",
                         pm=int(r["pm_addr"], 16)))
    rej_hdr = ["expect", "got", "match", "word", "tr_word", "tr_verdict", "text", "message", "reason"]
    for f in ("asm21k_reject_v4.tsv", "asm21k_reject_v5.tsv"):
        for r in read_tsv(fx / f, rej_hdr):
            if r["got"] == "accept":
                rows.append(dict(text=r["text"], word=r["word"], where=f"{f}:{r['text']}", wrap=True))
    out = ctx.runner.run([f"decode {r['word']}" for r in rows])
    pos = neg = 0
    newf: dict = {}
    for r, rep in zip(rows, out):
        st, got = v4.decode_fields(rep)
        e = text_expect(r["text"], wrap=r.get("wrap", False))
        if r.get("wrap") and e is not None and text_expect(r["text"]) is None:
            newf["asm21k_wrapped_offsets"] = newf.get("asm21k_wrapped_offsets", 0) + 1
        where = f"{r['where']} {r['text']!r} {r['word']} -> {rep!r}"
        if e is None:
            check(st != "ok", f"v5 decoder accepts a word outside v0.5: {where}")
            neg += 1
            continue
        check(st == "ok", f"v5 decoder rejects an in-subset asm21k word: {where}")
        for k, v in e.items():
            check(v is None or got[k] == v, f"field {k}={got[k]} expected {v}: {where}")
        pos += 1
        if e["op"] == "jump_pc":
            key = f"jump_pc_{e['cond']}_{'db' if e['delayed'] else 'nd'}"
            newf[key] = newf.get(key, 0) + 1
            if e["imm"] is not None and e["imm"] & 0x800000:
                newf["jump_pc_negative"] = newf.get("jump_pc_negative", 0) + 1
        ov = overlap_of(e) if e["op"] in MF else "none"
        if ov != "none":
            newf[f"{e['op']}_{ov}"] = newf.get(f"{e['op']}_{ov}", 0) + 1
    for c in CONDS:
        for d in ("db", "nd"):
            check(newf.get(f"jump_pc_{c}_{d}", 0) >= 1, f"asm: no asm21k word for jump_pc {c} {d}")
    check(newf.get("jump_pc_negative", 0) >= 2, "asm: no negative PC-relative offsets")
    for k in ("mf_mul_add_m=a", "mf_mul_sub_m=a", "mf_mul_addsub_m=a", "mf_mul_addsub_m=s"):
        check(newf.get(k, 0) >= 1, f"asm: no asm21k word for {k}")
    ctx.summary.update(asm_rows=len(rows), asm_agree_ok=pos, asm_agree_rejected=neg, asm_new_forms=dict(sorted(newf.items())))


def cmd_ops(ctx: Ctx) -> None:
    rows = oracle_ops(ctx)
    g = splitmix(SEED * 23)
    L, meta = [], []
    for r in rows:
        regs = [next(g) & 0xFFFFFFFF for _ in range(16)]
        f = v4.pick_regs(r["op"], g)
        if r["ov"] == "m=a":
            f["rn"] = f["ra"]
        elif r["ov"] == "m=s":
            f["rn"] = f["rs"]
        if r["op"] != "addsub_f32":
            regs[f["rx"]], regs[f["ry"]] = r["xm"], r["ym"]
        regs[f["rxa"]], regs[f["rya"]] = r["xa"], r["ya"]
        L += ["reset"] + [f"reg r {n} {v:08x}" for n, v in enumerate(regs)] + [f"status {r['si']:05x}"]
        L += [v4.exec_line(r["op"], **f), "dump"]
        meta.append((len(L) - 2, r, regs, f))
    out = ctx.runner.run(L)
    for idx, r, regs, f in meta:
        got = parse_dump(out[idx + 1])
        want_r, want_st = list(regs), r["si"]
        where = f"ops {r['op']} ov={r['ov']} xa={r['xa']:08x} ya={r['ya']:08x} regs={f}"
        if r["res"] is None:
            check(out[idx] == "exec unsupported_number", f"{where}: {out[idx]}")
        else:
            check(out[idx] == "exec ok", f"{where}: {out[idx]}")
            wr, want_st = r["res"]
            for key, reg in (("m", "rn"), ("a", "ra"), ("s", "rs")):
                if key in wr:
                    want_r[f[reg]] = wr[key]
        check(got["r"] == want_r, f"{where}: regs {got['r']} != {want_r}")
        check(got["st"] == want_st, f"{where}: status {got['st']:05x} != {want_st:05x}")
    ctx.summary["ops_execs"] = len(meta)


def cmd_jumps(ctx: Ctx) -> None:
    g = splitmix(SEED * 29)
    rels = [0, 1, 2, 0xFFFFFF, 0xFFFFFE, 0x7FFFFF, 0x800000, 0x123456, 0xEDCBA9]
    L, meta = [], []
    for c in CONDS:
        for flags in range(16):
            st = (next(g) & 0x7FFFF) & ~(B["az"] | B["an"] | B["av"] | B["af"])
            st |= sum(B[n] for k, n in enumerate(("az", "an", "av", "af")) if flags >> k & 1)
            for dl in (0, 1):
                for pend in (0, 1):
                    for pc in (0x9000, 0x000001, 0xFFFFFE):
                        rel = rels[next(g) % len(rels)]
                        L += ["reset", f"status {st:05x}", f"pc {pc:06x}", f"pending {pend} {0x8192:06x}"]
                        L += [v4.exec_line("jump_pc", c, imm=rel, delayed=dl), "dump"]
                        meta.append((len(L) - 2, c, st, dl, pend, pc, rel))
    # edge targets explicitly (TRUE, both kinds)
    for pc, rel in ((0x9000, (-0x9000) & 0xFFFFFF), (0x9000, (-0x9001) & 0xFFFFFF), (0xFFFFFE, 1), (0xFFFFFE, 2),
                    (0, 0x7FFFFF), (0x800000, 0x800000), (0x7FFFFF, 0x800000)):
        for dl in (0, 1):
            L += ["reset", "status 00000", f"pc {pc:06x}", f"pending 0 {0x8192:06x}",
                  v4.exec_line("jump_pc", imm=rel, delayed=dl), "dump"]
            meta.append((len(L) - 2, "always", 0, dl, 0, pc, rel))
    out = ctx.runner.run(L)
    seen = set()
    for idx, c, st, dl, pend, pc, rel in meta:
        got = parse_dump(out[idx + 1])
        res, eff = jump_pc_model(pc, rel, dl, c, st, pend)
        want = dict(st=st, pc=pc, pend=(pend, 0x8192))
        if eff and eff[0] == "pend":
            want["pend"] = (2, eff[1])
        elif eff:
            want["pc"] = eff[1]
        where = f"jump_pc {c} st={st:05x} db={dl} pend={pend} pc={pc:06x} rel={rel:06x}"
        check(out[idx] == f"exec {res}", f"{where}: {out[idx]} != exec {res}")
        check({k: got[k] for k in want} == want, f"{where}: state {({k: got[k] for k in want})} != {want}")
        seen.add((res, bool(eff), dl))
    check(("unsupported_state", False, 0) in seen and ("ok", True, 0) in seen and ("ok", True, 1) in seen,
          f"jumps coverage {sorted(seen)}")
    ctx.summary["jump_pc_execs"] = len(meta)


def cmd_kernels(ctx: Ctx) -> None:
    ks = v5_kernels(ctx.root)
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
            check(len(fw) == 1 and text_expect(fw[0]["text"])["op"] in COMPUTE, f"{where}: failing pc {pc:06x}")
            redo.append((lines + [f"run 008192 {steps}", "dump"], got, where))
            rejc += 1
            continue
        o, state, steps, st, _ = r["res"][si]
        check(out[idx] == f"run ok {steps} 008192", f"{where}: {out[idx]} (want {steps} steps)")
        diff_state(where, got, v4.expected_after(name, init, i7, o, state, st, slots=SLOTS[name]), skip_r=dests(words))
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
    ks = v5_kernels(ctx.root)
    L, meta = [], []
    rw = ks["repeat_gain_pc"]
    for i7 in (0, 1):                                  # n = 0: PC-relative backward loop until step_limit
        lines, _ = v4.kernel_lines("repeat_gain_pc", rw, {"x": 0x3F000000, "g": v4.ONE, "n": 0}, i7, 0, SEED + i7,
                                   slots=SLOTS["repeat_gain_pc"])
        L += lines + [f"run 008192 {RUN_LIMIT}", "dump"]
        meta.append(("loop", len(L) - 2))
    w = ks["clip_hi_pc"]
    jmp = [x for x in w if x["text"].startswith("IF LE JUMP")][0]["addr"]
    for bad in ("ffffffffffff", "000000000001"):       # suppressed word after a taken nondelayed jump_pc
        lines, _ = v4.kernel_lines("clip_hi_pc", w, {"x": 0x3F000000, "lim": v4.ONE}, 0, 0, SEED + 7,
                                   replace={jmp + 1: bad}, slots=SLOTS["clip_hi_pc"])
        L += lines + [f"run 008192 {RUN_LIMIT}", "dump"]
        meta.append(("suppressed", len(L) - 2))
    loopj = [x for x in rw if x["text"].startswith("IF NE JUMP")][0]
    ret = [x for x in rw if x["text"].startswith("JUMP (PC, ret_sync)")][0]
    lines, _ = v4.kernel_lines("repeat_gain_pc", rw, {"x": 0x3F000000, "g": v4.ONE, "n": 1}, 0, 0, SEED + 9,
                               replace={ret["addr"] + 1: loopj["word"]}, slots=SLOTS["repeat_gain_pc"])
    L += lines + [f"run 008192 {RUN_LIMIT}", "dump"]
    meta.append(("slotjump", len(L) - 2, ret["addr"] + 1))
    badf = [("addsub_f32", dict(ra=3, rs=3, rxa=1, rya=2)),
            ("mf_mul_addsub", dict(rn=1, rx=0, ry=4, ra=2, rs=2, rxa=8, rya=12)),
            ("mf_mul_add", dict(rn=5, rx=4, ry=4, ra=5, rxa=8, rya=12)),
            ("mf_mul_add", dict(rn=16, rx=0, ry=4, ra=2, rxa=8, rya=12))]
    for op, f in badf:
        L += ["reset", "status 7ffff", v4.exec_line(op, **f), "dump"]
        meta.append(("badreg", len(L) - 2, op, f))
    # overlap with the product out of domain: rejected, nothing written
    regs = [0] * 16
    regs[0], regs[4], regs[8], regs[12] = 0x7F000000, 0x40000000, v4.ONE, v4.ONE
    L += ["reset"] + [f"reg r {n} {v:08x}" for n, v in enumerate(regs)] + ["status 00000",
          v4.exec_line("mf_mul_add", rn=8, rx=0, ry=4, ra=8, rxa=8, rya=12), "dump"]
    meta.append(("ovl_reject", len(L) - 2, regs))
    out = ctx.runner.run(L)
    for m in meta:
        idx = m[1]
        t = out[idx].split()
        if m[0] == "loop":
            check(t[:3] == ["run", "step_limit", str(RUN_LIMIT)], f"negative n=0 loop: {out[idx]}")
        elif m[0] == "suppressed":
            check(out[idx] == "run ok 8 008192", f"negative suppressed: {out[idx]}")
        elif m[0] == "slotjump":
            check(t[1] == "bad_sequence" and int(t[3], 16) == m[2], f"negative jump_pc in delay slot: {out[idx]}")
        elif m[0] == "badreg":
            check(out[idx] == "exec bad_register", f"negative {m[2]} {m[3]}: {out[idx]}")
        else:
            check(out[idx] == "exec unsupported_number", f"negative overlap reject: {out[idx]}")
            check(parse_dump(out[idx + 1])["r"] == m[2], "negative overlap reject: registers changed")
    ctx.summary["negative_scenarios"] = len(meta)


def cmd_protocol(ctx: Ctx) -> None:
    bad = ["exec jump_pc always 0 0 0 0 00000000 2 0 0 0 0", "exec jump_pcx always 0 0 0 0 00000000 0 0 0 0 0",
           "exec jump_pc always 0 0 0 0 00000000 0 0 0 0", "decode XYZ", "frob"]
    for b in bad:
        out = ctx.runner.run([b], expect_rc=3)
        check(out[0].startswith("error "), f"runner accepted {b!r}: {out[0]!r}")
    ctx.summary["protocol_rejects"] = len(bad)


def cmd_regress(ctx: Ctx, ver: str, which: str) -> None:
    a = argparse.Namespace(runner=ctx.a.runner, root=ctx.a.root, work=str(ctx.work / f"{ver}"))
    c4 = v4.Ctx(a)
    if ver == "v4":
        getattr(v4, f"cmd_{which}")(c4)
    else:
        v4.cmd_v3(c4, which)
    ctx.summary.update({f"{ver}_{k}": v for k, v in c4.summary.items()})


def cmd_selftest(_a) -> None:
    eq = lambda a, b, m: check(a == b, f"selftest {m}: {a!r} != {b!r}")
    one, two, half = 0x3F800000, 0x40000000, 0x3F000000
    eq(jump_pc_model(0x9000, 2, 0, "always", 0, 0), ("ok", ("pc", 0x9002)), "pc-rel own address")
    eq(jump_pc_model(0x9005, (-3699) & 0xFFFFFF, 1, "always", 0, 0), ("ok", ("pend", 0x8192)), "g21k probe -3699")
    eq(jump_pc_model(0x9000, 0xFFFFFF, 1, "always", 0, 0), ("ok", ("pend", 0x8FFF)), "back one")
    eq(jump_pc_model(0, 0xFFFFFF, 0, "always", 0, 0), ("unsupported_state", None), "target -1")
    eq(jump_pc_model(0xFFFFFF, 1, 0, "always", 0, 0), ("unsupported_state", None), "target 2^24")
    eq(jump_pc_model(0, 0xFFFFFF, 0, "eq", 0, 0), ("ok", None), "false: no range check")
    eq(jump_pc_model(0x9000, 1, 0, "always", 0, 1), ("bad_sequence", None), "in slot")
    eq(jump_pc_model(0x9000, 1, 0, "lt", B["az"] | B["an"], 0), ("unsupported_state", None), "ambiguous cond")
    eq(text_expect("IF LE JUMP (PC, clip_hi_pc_keep);"), dict(v4.blank("jump_pc"), cond="le", imm=None), "text pc label")
    eq(text_expect("JUMP (PC, -2) (DB);"), dict(v4.blank("jump_pc"), imm=0xFFFFFE, delayed=1), "text pc -2")
    eq(text_expect("JUMP (PC, 0x7FFFFF);")["imm"], 0x7FFFFF, "text pc max")
    eq(text_expect("JUMP (PC, 0x800000);"), None, "text pc out of 24-bit signed range")
    eq(text_expect("F8 = F0 * F4, F8 = F8 + F12;"), dict(v4.blank("mf_mul_add"), rn=8, ra=8, ry=4, rxa=8, rya=12), "overlap m=a")
    eq(overlap_of(text_expect("F9 = F0 * F4, F10 = F8 + F12, F9 = F8 - F12;")), "m=s", "overlap m=s")
    eq(text_expect("F2 = F0 + F1, F2 = F0 - F1;"), None, "ra = rs still outside")
    eq(text_expect("F1 = F0 * F4, F2 = F8 + F12, F2 = F8 - F12;"), None, "mf ra = rs outside")
    eq(text_expect("JUMP (PC, 4), ELSE R0 = R1 + R2;"), None, "type 9/10 outside")
    eq(written("mf_mul_add", {"m": 1, "a": 2}, "m=a"), {"a": 2}, "ALU wins")
    r = kernel_model("mf_overlap", {"a": two, "b": half, "x": one, "y": half}, 0)
    # s1 = 1.5; t = 2.0; d = 1.0; p = 1.0
    eq(r[:3], ({"s1": 0x3FC00000, "d": one}, {}, 9), "mf_overlap values")
    eq(r[3], B["af"], "mf_overlap status")
    eq(kernel_model("mf_overlap", {"a": 0x7F000000, "b": two, "x": one, "y": half}, 0), None, "discarded product checked")
    eq(kernel_model("mf_overlap", {"a": 0xBF800000, "b": half, "x": half, "y": two}, 0)[3],
       B["af"] | B["mn"], "mn from discarded product; an = sign(t)|sign(d) = 0")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["selftest", "tsv", "asm", "ops", "jumps", "kernels", "negative", "protocol",
                                        "v4-ops", "v4-jumps", "v4-kernels", "v3-ops", "v3-cond", "v3-kernels"])
    ap.add_argument("--runner")
    ap.add_argument("--root")
    ap.add_argument("--work")
    a = ap.parse_args()
    try:
        if a.command == "selftest":
            cmd_selftest(a)
            print("PASS integration.v5.selftest")
            return 0
        check(bool(a.runner and a.root and a.work), "--runner --root --work required")
        ctx = Ctx(a)
        if a.command[:3] in ("v4-", "v3-"):
            cmd_regress(ctx, a.command[:2], a.command[3:])
        else:
            globals()[f"cmd_{a.command}"](ctx)
        (ctx.work / f"summary-v5-{a.command}.json").write_text(json.dumps(ctx.summary, indent=1) + "\n")
        print(f"PASS integration.v5.{a.command}: {json.dumps(ctx.summary)}")
        return 0
    except Fail as e:
        print(f"FAIL integration.v5.{a.command}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
