#!/usr/bin/env python3
"""module.*.local* CTest driver: sharc-kc local arrays in a module (IR-SUBSET-V15.md s.3).

The .abi line `local <addr> <N>` declares a local area; in --module text the local words are
_priv + off after the slot layout and the scratch/spill words, referenced by Type 14 and by Type 17
`B a = _priv + k` (array bases), and reached through DAG registers (Type 3 premodify, Type 4/15
streams). The writer sizes the area from N (module/WRITER.md s.9).

CASE build: median5 and wavelut (expected/v15/module/<k>.s, abi/<k>.abi) are written to .dsp; the
facts (private words, local area), the independent reader with --abi, the --module header's
"Local words" offsets, syncCycles (= max(cycles.tsv, words)), determinism. The V15 kernels without
locals (modesel, drumsw, chordtab) write with no local area.
CASE exec: each .dsp is linked (link_image.py) at two placements (other DSP, PM/DM base, pad
addresses) and run on lab::v16 (module_kernel_exec_v16) for I7 = 0 and 1 with junk registers and
junk local words. Outputs and state equal the C reference (kernels/<k>.c), the two placements give
the same results and steps (<= syncCycles), and no DM word outside the outputs' I7 half, the state
and the local area changes. With --sndpulsar, both loaders link P0.
CASE negative: bad `local` lines and objects are refused (exit 1, nothing written).

usage: test_local.py CASE --asm LAB_ASM --root REPO --work DIR [--exec EXEC] [--sndpulsar DIR --pin P]
Offline only. Exit 0 pass, 1 fail, 77 skip.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
WRITER = os.path.join(MOD, "writer", "write_kernel_module.py")
READER = os.path.join(MOD, "writer", "read_module.py")
LINK = os.path.join(MOD, "loader", "link_image.py")
V15 = "experimental/llvm-sharc"
LOCAL_KERNELS = ("median5", "wavelut")
PLAIN_KERNELS = ("modesel", "drumsw", "chordtab")
FAILS: list[str] = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def src(a, k):
    return os.path.join(a.root, V15, "expected", "v15", "module", f"{k}.s")


def abi_path(a, k):
    return os.path.join(a.root, V15, "abi", f"{k}.abi")


def assemble(a, k: str, text: str | None = None) -> str:
    path = src(a, k)
    if text is not None:
        path = os.path.join(a.work, f"{k}.edit.s")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    r = run([a.asm, "--format", "obj", path])
    if r.returncode != 0:
        raise SystemExit(f"lab-asm {path}: {r.stderr.strip()}")
    obj = os.path.join(a.work, f"{k}{'.edit' if text is not None else ''}.obj.json")
    with open(obj, "w", encoding="utf-8") as fh:
        fh.write(r.stdout)
    return obj


def write(a, obj: str, abi: str, tag: str):
    out, fj = os.path.join(a.work, f"{tag}.dsp"), os.path.join(a.work, f"{tag}.facts.json")
    for p in (out, fj):
        if os.path.exists(p):
            os.remove(p)
    r = run([sys.executable, "-I", "-B", WRITER, obj, abi, out, "--json", fj])
    facts = None
    if r.returncode == 0:
        with open(fj, encoding="utf-8") as fh:
            facts = json.load(fh)
    return r, out, facts


def cycles(a) -> dict[str, tuple[int, int]]:
    rows = {}
    with open(os.path.join(a.root, V15, "expected", "v15", "cycles.tsv"), encoding="utf-8") as fh:
        head = fh.readline().rstrip("\n").split("\t")
        for line in fh:
            f = dict(zip(head, line.rstrip("\n").split("\t")))
            if f.get("switch") == "auto":
                rows[f["kernel"]] = (int(f["instructions"]), int(f["sync_cycles"]))
    return rows


def local_header(text: str) -> dict:
    """The --module header's "Local words" block (independent of the writer)."""
    arrays = [(n, int(o), int(c)) for n, o, c in re.findall(r"^ \*\s+local (\w+) (\d+) (\d+) \w+\s*$", text, re.M)]
    x = re.search(r"^ \*\s+index transfer word (\d+)\s*$", text, re.M)
    m = re.search(r"Module: pads (\d+), outputs (\d+), private words (\d+)", text)
    return {"arrays": arrays, "xfer": int(x.group(1)) if x else None, "words": int(m.group(3))}


def abi_local(path: str) -> int:
    with open(path, encoding="utf-8") as fh:
        return int(re.search(r"^local \S+ (\S+)", fh.read(), re.M).group(1), 0)


# ------------------------------------------------------------------ build
def t_build(a):
    cyc = cycles(a)
    for k in LOCAL_KERNELS:
        obj = assemble(a, k)
        r, out, facts = write(a, obj, abi_path(a, k), k)
        check(r.returncode == 0, f"{k}: writer exit {r.returncode}: {r.stderr.strip()}")
        if r.returncode:
            continue
        with open(src(a, k), encoding="utf-8") as fh:
            h = local_header(fh.read())
        lay, n = facts["layout"], abi_local(abi_path(a, k))
        loc = lay.get("local")
        check(loc is not None and loc["words"] == n, f"{k}: local area {loc}, .abi N {n}")
        if loc is None:
            continue
        check(lay["scratch"] == [] and loc["off"] == lay["slot_words"], f"{k}: local area starts after the layout")
        check(lay["priv_size"] == loc["off"] + n and loc["seg_mod_word"] == lay["priv_base"] + loc["off"],
              f"{k}: private size {lay['priv_size']} != local off + N")
        used = [o + c for _, o, c in h["arrays"]] + ([h["xfer"] + 1] if h["xfer"] is not None else [])
        check(h["arrays"] and min(o for _, o, _ in h["arrays"]) == loc["off"] and max(used) <= loc["off"] + n
              and max(used) == h["words"], f"{k}: header local words {h} outside the area {loc}")
        inst, sc = cyc[k]
        check(facts["seg_sync_words"] == inst and facts["syncCycles"] == max(sc, inst),
              f"{k}: words/syncCycles {facts['seg_sync_words']}/{facts['syncCycles']} != cycles.tsv {inst}/{sc}")
        rr = run([sys.executable, "-I", "-B", READER, out, "--abi", abi_path(a, k)])
        rep = json.loads(rr.stdout) if rr.stdout else {}
        check(rr.returncode == 0 and not rep.get("errors"), f"{k}: reader {rep.get('errors')} {rr.stderr[-300:]}")
        check(rep.get("private", {}).get("local") == {"off": loc["off"], "words": n} and rep.get("sha256") in
              (None, facts["sha256"]), f"{k}: reader private {rep.get('private')}")
        r2, out2, facts2 = write(a, obj, abi_path(a, k), k + ".again")
        check(r2.returncode == 0 and facts2["sha256"] == facts["sha256"], f"{k}: not deterministic")
        print(f"{k}: {facts['sha256'][:16]}  private {lay['priv_size']} (local _priv + {loc['off']}, {n} words), "
              f"syncCycles {facts['syncCycles']}")
    for k in PLAIN_KERNELS:
        r, out, facts = write(a, assemble(a, k), abi_path(a, k), k)
        check(r.returncode == 0 and "local" not in facts["layout"], f"{k}: {r.stderr.strip()}")


# ------------------------------------------------------------------ exec
F32 = lambda x: struct.unpack("<I", struct.pack("<f", x))[0]   # noqa: E731
TOF = lambda w: struct.unpack("<f", struct.pack("<I", w))[0]   # noqa: E731
M32 = 0xFFFFFFFF


def ref_median5(v: list[int]) -> dict:
    """kernels/median5.c: compare-exchange sweeps over the five inputs (floats only compared)."""
    x = list(v[:5])
    for _ in range(4):
        for j in range(4):
            p, q = x[j], x[j + 1]
            lt = TOF(p) < TOF(q)
            x[j], x[j + 1] = (p, q) if lt else (q, p)
    return {"out": [x[2], x[v[5] & 3]], "state": []}


SCALE = (0, 2, 4, 5, 7, 9, 11, 12)


def ref_wavelut(v: list[int], st: list[int]) -> dict:
    """kernels/wavelut.c (uint32 wrap)."""
    base, step, x0, x1 = v
    p = st[0]
    t = [(base + i * step) & M32 for i in range(8)]
    return {"out": [t[p & 7], t[(p + 3) & 7], SCALE[p & 7], (x0, x1)[p & 1]], "state": [(p + 1) & M32]}


def vectors(k: str, n: int, rng: random.Random) -> list[tuple[list[int], list[int]]]:
    out = []
    if k == "median5":
        fixed = [[1.0, 2.0, 3.0, 4.0, 5.0], [5.0, 4.0, 3.0, 2.0, 1.0], [0.5, 0.5, 0.5, 0.5, 0.5],
                 [-1.0, 7.5, -3.25, 7.5, 0.0], [1e30, -1e30, 1e-30, -1e-30, 3.0]]
        for vals in fixed:
            for rank in (0, 1, 2, 3, -1, 0x7FFFFFFF):
                out.append(([F32(x) for x in vals] + [rank & M32], []))
        while len(out) < n:
            vals = [F32(rng.choice((1, -1)) * rng.uniform(0, 100)) for _ in range(5)]
            out.append((vals + [rng.getrandbits(32)], []))
    else:
        for p in (0, 1, 2, 3, 4, 5, 6, 7, 0xFFFFFFFF, 0xFFFFFFFC, 0x80000000):
            out.append(([rng.getrandbits(32), rng.getrandbits(32), F32(0.25), F32(-0.75)], [p]))
        while len(out) < n:
            out.append(([rng.getrandbits(32) for _ in range(2)] + [F32(rng.uniform(-1, 1)) for _ in range(2)],
                        [rng.getrandbits(32)]))
    return out


PLACES = {  # name: (dsp, pm base, dm base, pad address of pad i, output own-word placement is the loader's)
    "P0": (3, 0x8400, 0xC700, lambda i: 0xD100 + 4 * i),
    "P1": (4, 0x9013, 0xD601, lambda i: 0xD3F0 - 2 * i),
}


def link(a, dsp_file: str, place: str, n_in: int, loader="reimpl") -> dict | None:
    dsp, pmb, dmb, pad = PLACES[place]
    cmd = [sys.executable, "-I", "-B", LINK, dsp_file, "--dsp", str(dsp), "--pm-base", hex(pmb), "--dm-base", hex(dmb),
           "--loader", loader, "--work", a.work]
    for i in range(n_in):
        cmd += ["--input", f"input{i}=0x{pad(i):x}"]
    if loader != "reimpl":
        cmd += ["--sndpulsar", a.sndpulsar, "--pin", a.pin]
    r = run(cmd)
    if r.returncode == 77:
        return None
    check(r.returncode == 0, f"{os.path.basename(dsp_file)} {place} {loader}: link_image {r.returncode} {r.stderr[-400:]}")
    return json.loads(r.stdout) if r.returncode == 0 else None


def run_image(a, img: dict, facts: dict, pads: list[int], st: list[int], i7: int):
    lay = facts["layout"]
    smb, mbase = int(img["seg_sync"]["base"], 16), int(img["seg_mod"]["base"], 16)
    priv = int(img["private"]["base"], 16) if img["private"]["base"] else None
    lines = [f"pm {smb + k:x} {w}" for k, w in enumerate(img["seg_sync"]["words"])]
    lines += [f"dm {mbase + k:x} {w}" for k, w in enumerate(img["seg_mod"]["words"])]
    lines.append(f"rw {mbase:x} {mbase + len(img['seg_mod']['words']) - 1:x}")
    loc = lay.get("local")
    local_words = []
    if loc:
        local_words = [priv + loc["off"] + e for e in range(loc["words"])]
        lines += [f"dm {w:x} {0x10CA1000 + e:x}" for e, w in enumerate(local_words)]   # junk: written before read
    for p in lay["private"]:
        if p["kind"] == "state":
            lines.append(f"dm {priv + p['off']:x} {st[0]:x}")
    for i, v in enumerate(pads):
        ad = int(img["inputs"][f"input{i}"], 16)
        lines += [f"dm {ad + i7:x} {v:x}", f"dm {ad + 1 - i7:x} {0x5EED0000 + i:x}", f"ro {ad:x} {ad + 1:x}"]
    outs = [int(img["outputs"][f"_out{j}"], 16) for j in range(facts["numSyncOut"])]
    for j, ad in enumerate(outs):
        lines += [f"dm {ad + i7:x} deadbeef", f"dm {ad + 1 - i7:x} {0x0DD00000 + j:x}", f"rw {ad:x} {ad + 1:x}"]
    lines += ["junk", f"i7 {i7}", f"pc {int(img['entry'], 16):x}", f"stop {int(img['ret_sync'], 16):x}"]
    before = {}
    for ln in lines:
        t = ln.split()
        if t[0] == "dm":
            before[int(t[1], 16)] = int(t[2], 16)
    r = run([a.exec, "spec"], input="\n".join(lines) + "\n")
    if r.returncode != 0:
        check(False, f"exec: {r.stderr.strip()}")
        return None
    res = {}
    dm = {}
    for ln in r.stdout.splitlines():
        t = ln.split()
        if t[0] == "dm":
            dm[int(t[1], 16)] = int(t[2], 16)
        else:
            res[t[0]] = t[1]
    state_addr = [priv + p["off"] for p in lay["private"] if p["kind"] == "state"]
    may = set(local_words) | set(state_addr) | {ad + i7 for ad in outs}
    stray = sorted(x for x in set(dm) | set(before) if x not in may and dm.get(x) != before.get(x))
    return {"error": res.get("error"), "steps": int(res.get("steps", -1)), "pc": res.get("pc"),
            "out": [dm.get(ad + i7) for ad in outs], "state": [dm.get(x) for x in state_addr], "stray": stray}


def t_exec(a):
    if not a.exec:
        print("SKIP: no module_kernel_exec_v16")
        return 77
    rng = random.Random(21065)
    for k in LOCAL_KERNELS:
        r, out, facts = write(a, assemble(a, k), abi_path(a, k), k)
        check(r.returncode == 0, f"{k}: writer {r.stderr.strip()}")
        if r.returncode:
            continue
        imgs = {p: link(a, out, p, facts["numIn"]) for p in PLACES}
        if a.sndpulsar:
            both = link(a, out, "P0", facts["numIn"], "both")
            check(both is None or both["seg_sync"] == imgs["P0"]["seg_sync"], f"{k}: loaders disagree")
        if any(v is None for v in imgs.values()):
            continue
        check(imgs["P0"]["seg_sync"]["words"] != imgs["P1"]["seg_sync"]["words"], f"{k}: placements not different")
        n_ok = 0
        for pads, st in vectors(k, 40, rng):
            want = ref_median5(pads) if k == "median5" else ref_wavelut(pads, st)
            for i7 in (0, 1):
                got = {p: run_image(a, imgs[p], facts, pads, st, i7) for p in PLACES}
                for p, g in got.items():
                    if g is None:
                        continue
                    where = f"{k} {p} I7={i7} pads {[hex(x) for x in pads]} state {st}"
                    check(g["error"] == "ok", f"{where}: error {g['error']} at pc {g['pc']}")
                    check(g["out"] == want["out"] and g["state"] == want["state"],
                          f"{where}: out {[hex(x) for x in g['out'] if x is not None]} state {g['state']} "
                          f"!= {[hex(x) for x in want['out']]} {want['state']}")
                    check(not g["stray"], f"{where}: DM words outside outputs/state/locals changed {g['stray'][:6]}")
                    check(0 < g["steps"] <= facts["syncCycles"], f"{where}: steps {g['steps']} > syncCycles")
                if all(got.values()):
                    check(got["P0"]["steps"] == got["P1"]["steps"] and got["P0"]["out"] == got["P1"]["out"],
                          f"{k} I7={i7}: placements differ {got['P0']['steps']} / {got['P1']['steps']}")
                    n_ok += 1
        print(f"{k}: {n_ok} runs per placement agree with the C reference (lab::v16, junk registers and locals)")
    return 0


# ------------------------------------------------------------------ negative
def t_negative(a):
    k = "wavelut"
    obj = assemble(a, k)
    with open(abi_path(a, k), encoding="utf-8") as fh:
        base = fh.read()
    assert "local 0xC380 16\n" in base

    def abi_with(tag, line):
        p = os.path.join(a.work, f"{tag}.abi")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(base.replace("local 0xC380 16\n", line))
        return p

    def refuses(tag, abi, needle, o=obj):
        r, out, _ = write(a, o, abi, tag)
        check(r.returncode == 1 and needle in r.stderr and not os.path.exists(out),
              f"{tag}: exit {r.returncode}, {r.stderr.strip()!r} (want {needle!r})")

    def accepts(tag, abi, o=obj):
        r, _, facts = write(a, o, abi, tag)
        check(r.returncode == 0, f"{tag}: refused {r.stderr.strip()!r}")
        return facts

    S = "IR-SUBSET-V15.md s.3"
    for tag, line, needle in (
            ("syntax_one", "local 0xC380\n", "expected: local <DM address> <N>"),
            ("syntax_neg", "local 0xC380 -1\n", "expected: local"),
            ("syntax_hexg", "local 0xC38G 16\n", "expected: local"),
            ("syntax_big", "local 0x100000000 16\n", "expected: local"),
            ("dup", "local 0xC380 16\nlocal 0xC3A0 16\n", "duplicate local line"),
            ("zero", "local 0xC380 0\n", "1..1024 words"),
            ("too_many", "local 0xC380 1025\n", "1..1024 words"),
            ("wrap", "local 0xFFFFFFF8 16\n", "exceeds the 32-bit DM space"),
            ("short_words", "local 0xFFF8 16\n", "short-word space"),
            ("short_inside", "local 0x18000 16\n", "short-word space"),
            ("slot_state", "local 0xC1F8 16\n", "overlaps a slot word (phase)"),
            ("slot_pair_second", "local 0xC101 1\n", "overlaps a slot word (x0)"),
            ("slot_param", "local 0xC301 1\n", "overlaps a slot word (step)"),
            ("spill_overlap", "spill 0xC38C 8\nlocal 0xC380 16\n", f"the local area overlaps the spill area ({S})"),
            ("spill_overlap_rev", "local 0xC380 16\nspill 0xC38F 1\n", "overlaps the spill area")):
        refuses(tag, abi_with(tag, line), needle)
    # accepted edges: N = 1024, decimal, the word just after a sync pair, a spill area right next to it
    f = accepts("n1024", abi_with("n1024", "local 0xC400 1024\n"))
    check(f is not None and f["layout"]["priv_size"] == 1 + 1024, "N = 1024 sizes the area")
    accepts("decimal", abi_with("decimal", "local 50048 16\n"))
    accepts("after_pair", abi_with("after_pair", "local 0xC10C 16\n"))
    accepts("next_to_spill", abi_with("next_to_spill", "spill 0xC370 16\nlocal 0xC380 16\n"))
    # object: Type 17 past the layout without a local line (the G4-A4 refusal stays)
    refuses("no_local_line", abi_with("no_local_line", ""), "is referenced by Type 17; scratch words are only Type 14")
    # object: wavelut uses _priv + 1..11, an 8-word area from _priv + 1 ends at _priv + 8
    refuses("area_too_small", abi_with("area_too_small", "local 0xC380 8\n"), "_priv + 9 is past the local area")
    refuses("area_one_short", abi_with("area_one_short", "local 0xC380 10\n"), "_priv + 11 is past the local area")
    f = accepts("area_exact", abi_with("area_exact", "local 0xC380 11\n"))
    check(f is not None and f["layout"]["priv_size"] == 12 and f["layout"]["local"]["off"] == 1, "11-word area")
    # object: a Type 17 into _priv + k past the area (B1 = _priv + 40) and a scratch gap before the area
    with open(src(a, k), encoding="utf-8") as fh:
        text = fh.read()
    far = assemble(a, k, text.replace("B1 = _priv + 9;", "B1 = _priv + 40;", 1))
    abipath = abi_path(a, k)
    refuses("t17_far", abipath, "_priv + 40 is past the local area", far)
    # wavelut's local0 bases moved to _priv + 2: _priv + 1 (past the layout, before the area) is unreferenced
    gap = assemble(a, k, text.replace("B0 = _priv + 1;", "B0 = _priv + 2;").replace("B2 = _priv + 1;", "B2 = _priv + 2;"))
    refuses("scratch_gap_before_area", abipath, "leave a gap before the local area", gap)
    # median5: B0 = _priv + 2 keeps the area at _priv + 0 (B2 = _priv is the lowest Type 17), accepted
    with open(src(a, "median5"), encoding="utf-8") as fh:
        mt = fh.read()
    f = accepts("lowest_t17", abi_path(a, "median5"), assemble(a, "median5", mt.replace("B0 = _priv;", "B0 = _priv + 2;", 1)))
    check(f is not None and f["layout"]["local"]["off"] == 0, "median5: area at the lowest Type 17 offset")
    # Type 17 into a register other than I or B stays refused
    lreg = assemble(a, k, text.replace("B1 = _priv + 9;", "L1 = _priv + 9;", 1))
    refuses("t17_l_register", abipath, "instruction form", lreg)
    # the reader refuses a module whose local area is not where the .abi and the object put it
    r, out, _ = write(a, obj, abi_path(a, k), "reader_ok")
    rr = run([sys.executable, "-I", "-B", READER, out, "--abi", abi_with("reader_n8", "local 0xC380 8\n")])
    rep = json.loads(rr.stdout) if rr.stdout else {}
    check(rr.returncode == 1 and any("local area" in e for e in rep.get("errors", [])), f"reader N mismatch: {rep.get('errors')}")
    return 0


CASES = {"build": t_build, "exec": t_exec, "negative": t_negative}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=sorted(CASES))
    ap.add_argument("--asm", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--exec", default="")
    ap.add_argument("--sndpulsar", default="")
    ap.add_argument("--pin", default="f13e583")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    rc = CASES[a.case](a)
    if rc == 77:
        return 77
    print(f"{a.case}: {'FAIL' if FAILS else 'ok'} ({len(FAILS)} failures)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
