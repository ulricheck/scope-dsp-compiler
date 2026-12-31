#!/usr/bin/env python3
"""module.*.mode1* CTest driver: contract v0.17 kernels (IR-SUBSET-V16, per-module RND32) in a module.

sharc-kc --contract 17 saves MODE1 to a private word, sets RND32 (BIT SET MODE1 0x00010000, Type 18)
and restores MODE1 before the exit. The .abi names the word with `mode1save <addr>`; in --module text
it is _priv + k after the slot layout, scratch and spill words and before the local area, and the
header says `mode1save k` (IR-SUBSET-V16.md s.3).

CASE build: the 10 golden kernels (expected/v16/module/<k>.s17, abi/<k>.abi) are assembled with
lab-asm --contract 17 and written to .dsp. Facts: the save word = the header's `mode1save k` = the last
scratch word; syncCycles = max(cycles.tsv sync_cycles_c17, instructions_c17) (the flow model covers
Type 18 and the Type 14 MODE1 load, HYP-C5); the reader (--abi) agrees; the writer is deterministic.
CASE exec: each .dsp is linked (link_image.py) at two placements and run on lab::v17
(module_kernel_exec_v17) from MODE1 = 0x14FC (mode1_pulsar2) with junk registers, I7 = 0 and 1,
seeded vectors. The reference is the kernel's absolute golden text (expected/v16/<k>.s17, the text the
llvm lane checked bit-exact against the IR interpreter and C), run on lab::v17 at the .abi addresses.
Module and reference give the same error, steps, outputs, state, arrays and circular buffers; MODE1 is
0x14FC and nothing settles after every run; the two placements agree; no other DM word changes except
the private words.
CASE negative: bad `mode1save` lines and objects are refused (exit 1, nothing written).

usage: test_mode1.py CASE --asm LAB_ASM --root REPO --work DIR [--exec EXEC] [--seed N]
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
V16 = os.path.join("experimental", "llvm-sharc", "expected", "v16")
KERNELS = ("biquad", "clip_knee", "decay_nest", "drumsw", "fir8", "gain_f32", "modesel", "q31_pan", "shaper2",
           "stress13")
MODE1_PULSAR2 = 0x14FC
FAILS: list[str] = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def msrc(a, k):
    return os.path.join(a.root, V16, "module", f"{k}.s17")


def asrc(a, k):
    return os.path.join(a.root, V16, f"{k}.s17")


def abi_path(a, k):
    return os.path.join(a.root, V16, "abi", f"{k}.abi")


def assemble(a, k: str, text: str | None = None, tag: str = "") -> str:
    path = msrc(a, k)
    if text is not None:
        path = os.path.join(a.work, f"{k}{tag}.edit.s17")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    r = run([a.asm, "--contract", "17", "--format", "obj", path])
    if r.returncode != 0:
        raise SystemExit(f"lab-asm {path}: {r.stderr.strip()}")
    obj = os.path.join(a.work, f"{k}{tag}.obj.json")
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
    with open(os.path.join(a.root, V16, "cycles.tsv"), encoding="utf-8") as fh:
        head = fh.readline().rstrip("\n").split("\t")
        for line in fh:
            f = dict(zip(head, line.rstrip("\n").split("\t")))
            if f["sync_cycles_c17"].isdigit():                # pow_n: '-' (unbounded)
                rows[f["kernel"]] = (int(f["instructions_c17"]), int(f["sync_cycles_c17"]))
    return rows


def header_mode1(text: str) -> int | None:
    m = re.search(r"^ \*\s+mode1save (\d+)\s*$", text, re.M)
    return int(m.group(1)) if m else None


def parse_abi_slots(path: str) -> list[dict]:
    """Independent of the writer: slot lines of the .abi (arg, name, kind, type, addresses)."""
    slots = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            t = line.split("#", 1)[0].split()
            if t and t[0] == "slot":
                s = {"arg": int(t[1], 0), "name": t[2], "kind": t[3], "type": t[4], "addr": int(t[5], 0), "len": 1}
                if t[3] in ("state_array", "param_array", "circ"):
                    s["len"] = int(t[6], 0)
                if t[3] == "circ":
                    s["ptr"] = int(t[7], 0)
                slots.append(s)
    return sorted(slots, key=lambda s: s["arg"])


# ------------------------------------------------------------------ build
def t_build(a):
    cyc = cycles(a)
    for k in KERNELS:
        obj = assemble(a, k)
        r, out, facts = write(a, obj, abi_path(a, k), k)
        check(r.returncode == 0, f"{k}: writer exit {r.returncode}: {r.stderr.strip()}")
        if r.returncode:
            continue
        with open(msrc(a, k), encoding="utf-8") as fh:
            hk = header_mode1(fh.read())
        lay = facts["layout"]
        m1 = lay.get("mode1save")
        check(m1 is not None and hk is not None and m1["off"] == hk and m1["seg_mod_word"] == lay["priv_base"] + hk,
              f"{k}: save word {m1}, header mode1save {hk}")
        check(lay["scratch"] and lay["scratch"][-1]["off"] == hk and "local" not in lay
              and lay["priv_size"] == hk + 1, f"{k}: save word is not the last private word {lay['scratch']}")
        inst, sc = cyc[k]
        check(facts["seg_sync_words"] == inst and facts["syncCycles_model"] == sc
              and facts["syncCycles"] == max(sc, inst),
              f"{k}: words/model/syncCycles {facts['seg_sync_words']}/{facts['syncCycles_model']}/"
              f"{facts['syncCycles']} != cycles.tsv {inst}/{sc}")
        rr = run([sys.executable, "-I", "-B", READER, out, "--abi", abi_path(a, k)])
        rep = json.loads(rr.stdout) if rr.stdout else {}
        check(rr.returncode == 0 and not rep.get("errors") and rep.get("private", {}).get("mode1save") == hk,
              f"{k}: reader {rep.get('errors')} mode1save {rep.get('private', {}).get('mode1save')} {rr.stderr[-300:]}")
        r2, _, facts2 = write(a, obj, abi_path(a, k), k + ".again")
        check(r2.returncode == 0 and facts2["sha256"] == facts["sha256"], f"{k}: not deterministic")
        print(f"{k}: {facts['sha256'][:16]}  private {lay['priv_size']} (mode1save _priv + {hk}), "
              f"syncCycles {facts['syncCycles']}")
    return 0


# ------------------------------------------------------------------ exec
F32 = lambda x: struct.unpack("<I", struct.pack("<f", x))[0]   # noqa: E731
M32 = 0xFFFFFFFF
PLACES = {  # name: (dsp, pm base, dm base, pad address of pad i)
    "P0": (3, 0x8400, 0xC700, lambda i: 0xD100 + 4 * i),
    "P1": (4, 0x9013, 0xD601, lambda i: 0xD3F0 - 2 * i),
}
ABS_BASE, ABS_RET = 0x9000, 0x8192
MAX_VECTORS, WANT_OK = 96, 32


def link(a, dsp_file: str, place: str, n_in: int) -> dict | None:
    dsp, pmb, dmb, pad = PLACES[place]
    cmd = [sys.executable, "-I", "-B", LINK, dsp_file, "--dsp", str(dsp), "--pm-base", hex(pmb), "--dm-base", hex(dmb),
           "--loader", "reimpl", "--work", a.work]
    for i in range(n_in):
        cmd += ["--input", f"input{i}=0x{pad(i):x}"]
    r = run(cmd)
    check(r.returncode == 0, f"{os.path.basename(dsp_file)} {place}: link_image {r.returncode} {r.stderr[-400:]}")
    return json.loads(r.stdout) if r.returncode == 0 else None


def value(rng: random.Random, typ: str) -> int:
    if typ == "f32":
        # mostly dyadic k/64 (sums stay exact, inside the DOMAIN_V17 float domain), some general values
        return F32(rng.choice((rng.randrange(-64, 65) / 64, rng.randrange(-64, 65) / 64, rng.randrange(-64, 65) / 64,
                               rng.uniform(-1, 1), 0.0)))
    return rng.choice((rng.randrange(0, 16), rng.randrange(0, 256), rng.getrandbits(32), rng.getrandbits(31),
                       0, 1, 0x7FFFFFFF, 0x80000000))


def vectors(slots: list[dict], n: int, rng: random.Random) -> list[dict]:
    """Per vector: slot name -> list of words (pair half / array / buffer) and the circ position."""
    out = []
    for _ in range(n):
        v = {}
        for s in slots:
            if s["kind"] == "sync_out":
                continue
            v[s["name"]] = [value(rng, s["type"]) for _ in range(s["len"])]
            if s["kind"] == "circ":
                v[s["name"] + ".p"] = rng.randrange(s["len"])
        out.append(v)
    return out


def exec_spec(a, lines: list[str]) -> dict | None:
    r = run([a.exec, "spec"], input="\n".join(lines) + "\n")
    if r.returncode != 0:
        check(False, f"exec: {r.stderr.strip()}")
        return None
    res, dm = {}, {}
    for ln in r.stdout.splitlines():
        t = ln.split()
        if t[0] == "dm":
            dm[int(t[1], 16)] = int(t[2], 16)
        else:
            res[t[0]] = t[1]
    res["dm"] = dm
    return res


def junk_lines(i7: int) -> list[str]:
    return ["junk", f"i7 {i7}", f"mode1 {MODE1_PULSAR2:x}"]


def run_abs(a, words: list[str], slots: list[dict], vec: dict, i7: int) -> dict | None:
    """The absolute golden text at the .abi addresses (the reference)."""
    lines = [f"pm {ABS_BASE + k:x} {w}" for k, w in enumerate(words)]
    lines.append("rw c000 dfff")
    loc = {}
    for s in slots:
        ad = s["addr"]
        if s["kind"] in ("sync_in", "sync_out"):
            v = vec[s["name"]][0] if s["kind"] == "sync_in" else 0xDEADBEEF
            lines += [f"dm {ad + i7:x} {v:x}", f"dm {ad + 1 - i7:x} {0x5EED0000 + s['arg']:x}"]
            if s["kind"] == "sync_out":
                loc[s["name"]] = [ad + i7]
        elif s["kind"] == "param":
            lines.append(f"dm {ad:x} {vec[s['name']][0]:x}")          # Type 14 in the absolute text
        else:
            loc[s["name"]] = [ad + e for e in range(s["len"])]
            lines += [f"dm {ad + e:x} {x:x}" for e, x in enumerate(vec[s["name"]])]
            if s["kind"] == "circ":
                lines.append(f"dm {s['ptr']:x} {ad + vec[s['name'] + '.p']:x}")
                loc[s["name"] + ".p"] = (s["ptr"], ad)
    lines += junk_lines(i7) + [f"pc {ABS_BASE:x}", f"stop {ABS_RET:x}"]
    return collect(exec_spec(a, lines), loc)


def run_mod(a, img: dict, facts: dict, slots: list[dict], vec: dict, i7: int) -> dict | None:
    lay = facts["layout"]
    smb, mbase = int(img["seg_sync"]["base"], 16), int(img["seg_mod"]["base"], 16)
    priv = int(img["private"]["base"], 16) if img["private"]["base"] else None
    lines = [f"pm {smb + k:x} {w}" for k, w in enumerate(img["seg_sync"]["words"])]
    lines += [f"dm {mbase + k:x} {w}" for k, w in enumerate(img["seg_mod"]["words"])]
    lines.append(f"rw {mbase:x} {mbase + len(img['seg_mod']['words']) - 1:x}")
    for e in lay["scratch"]:                                  # scratch, spill and MODE1 words: junk
        lines.append(f"dm {priv + e['off']:x} {0x5C000000 + e['off']:x}")
    poff = {p["slot"]: p["off"] for p in lay["private"]}
    pads = [s for s in slots if s["kind"] in ("sync_in", "param")]
    outs = [s for s in slots if s["kind"] == "sync_out"]
    loc = {}
    for i, s in enumerate(pads):
        ad = int(img["inputs"][f"input{i}"], 16)
        lines += [f"dm {ad + i7:x} {vec[s['name']][0]:x}", f"dm {ad + 1 - i7:x} {0x5EED0000 + i:x}",
                  f"ro {ad:x} {ad + 1:x}"]
    for j, s in enumerate(outs):
        ad = int(img["outputs"][f"_out{j}"], 16)
        lines += [f"dm {ad + i7:x} deadbeef", f"dm {ad + 1 - i7:x} {0x0DD00000 + j:x}", f"rw {ad:x} {ad + 1:x}"]
        loc[s["name"]] = [ad + i7]
    for s in slots:
        if s["name"] in poff:
            base = priv + poff[s["name"]]
            loc[s["name"]] = [base + e for e in range(s["len"])]
            lines += [f"dm {base + e:x} {x:x}" for e, x in enumerate(vec[s["name"]])]
            if s["kind"] == "circ":
                lines.append(f"dm {base + s['len']:x} {base + vec[s['name'] + '.p']:x}")
                loc[s["name"] + ".p"] = (base + s["len"], base)
    lines += junk_lines(i7) + [f"pc {int(img['entry'], 16):x}", f"stop {int(img['ret_sync'], 16):x}"]
    before = {}
    for ln in lines:
        t = ln.split()
        if t[0] == "dm":
            before[int(t[1], 16)] = int(t[2], 16)
    res = exec_spec(a, lines)
    got = collect(res, loc)
    if got is not None:
        may = {x for v in loc.values() if isinstance(v, list) for x in v}
        may |= {v[0] for v in loc.values() if isinstance(v, tuple)}
        may |= {priv + e["off"] for e in lay["scratch"]}
        dm = res["dm"]
        got["stray"] = sorted(x for x in set(dm) | set(before) if x not in may and dm.get(x) != before.get(x))
        m1 = lay["mode1save"]["off"]
        got["saved"] = dm.get(priv + m1)
    return got


def collect(res: dict | None, loc: dict) -> dict | None:
    if res is None:
        return None
    dm = res["dm"]
    vals = {}
    for name, where in loc.items():
        if isinstance(where, tuple):
            vals[name] = (dm.get(where[0], 0) - where[1]) & M32
        else:
            vals[name] = [dm.get(x) for x in where]
    return {"error": res.get("error"), "steps": int(res.get("steps", -1)), "pc": res.get("pc"),
            "mode1": int(res.get("mode1", "0"), 16), "settling": res.get("settling"), "vals": vals}


def t_exec(a):
    if not a.exec:
        print("SKIP: no module_kernel_exec_v17")
        return 77
    rng = random.Random(a.seed)
    for k in KERNELS:
        r, out, facts = write(a, assemble(a, k), abi_path(a, k), k)
        check(r.returncode == 0, f"{k}: writer {r.stderr.strip()}")
        if r.returncode:
            continue
        ra = run([a.asm, "--contract", "17", "--base", hex(ABS_BASE), "--extern", f"ret_sync=0x{ABS_RET:x}",
                  "--format", "words", asrc(a, k)])
        check(ra.returncode == 0, f"{k}: lab-asm absolute {ra.stderr.strip()}")
        if ra.returncode:
            continue
        words = ra.stdout.split()
        imgs = {p: link(a, out, p, facts["numIn"]) for p in PLACES}
        if any(v is None for v in imgs.values()):
            continue
        check(imgs["P0"]["seg_sync"]["words"] != imgs["P1"]["seg_sync"]["words"], f"{k}: placements not different")
        slots = parse_abi_slots(abi_path(a, k))
        n_ok = n_err = 0
        for vec in vectors(slots, MAX_VECTORS, rng):    # until WANT_OK in-domain runs
            if n_ok >= WANT_OK:
                break
            for i7 in (0, 1):
                want = run_abs(a, words, slots, vec, i7)
                got = {p: run_mod(a, imgs[p], facts, slots, vec, i7) for p in PLACES}
                if want is None or any(g is None for g in got.values()):
                    continue
                for p, g in got.items():
                    where = f"{k} {p} I7={i7} seed {a.seed} vector {json.dumps(vec)[:300]}"
                    check(g["error"] == want["error"] and g["steps"] == want["steps"] and g["vals"] == want["vals"],
                          f"{where}: module {g['error']}/{g['steps']} {g['vals']} != absolute {want['error']}/"
                          f"{want['steps']} {want['vals']}")
                    if g["error"] == "ok":
                        check(g["mode1"] == MODE1_PULSAR2 and g["settling"] == "0" and want["mode1"] == MODE1_PULSAR2,
                              f"{where}: MODE1 after the run 0x{g['mode1']:x} (absolute 0x{want['mode1']:x}), "
                              f"settling {g['settling']}")
                        check(g["saved"] == MODE1_PULSAR2, f"{where}: save word holds {g['saved']}")
                        check(not g["stray"], f"{where}: DM words outside outputs/private changed {g['stray'][:6]}")
                        check(0 < g["steps"] <= facts["syncCycles"], f"{where}: steps {g['steps']} > syncCycles")
                if got["P0"]["error"] == "ok":
                    n_ok += 1
                else:
                    n_err += 1
        check(n_ok >= WANT_OK,
              f"{k}: only {n_ok} of {n_ok + n_err} runs inside the numeric domain")
        print(f"{k}: {n_ok} runs bit-exact with the absolute text at two placements, MODE1 0x14FC restored "
              f"({n_err} out-of-domain runs give the same error)")
    return 0


# ------------------------------------------------------------------ negative
def t_negative(a):
    k = "gain_f32"
    obj = assemble(a, k)
    with open(abi_path(a, k), encoding="utf-8") as fh:
        base = fh.read()
    assert "mode1save 0xC3FF\n" in base

    def abi_with(tag, line, src=base, old="mode1save 0xC3FF\n"):
        p = os.path.join(a.work, f"{tag}.abi")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(src.replace(old, line))
        return p

    def refuses(tag, abi, needle, o=obj):
        r, out, _ = write(a, o, abi, tag)
        check(r.returncode == 1 and needle in r.stderr and not os.path.exists(out),
              f"{tag}: exit {r.returncode}, {r.stderr.strip()!r} (want {needle!r})")

    def accepts(tag, abi, o=obj):
        r, _, facts = write(a, o, abi, tag)
        check(r.returncode == 0, f"{tag}: refused {r.stderr.strip()!r}")
        return facts

    for tag, line, needle in (
            ("syntax_none", "mode1save\n", "expected: mode1save <DM address>"),
            ("syntax_two", "mode1save 0xC3FF 1\n", "expected: mode1save"),
            ("syntax_hexg", "mode1save 0xC3FG\n", "expected: mode1save"),
            ("syntax_big", "mode1save 0x100000000\n", "expected: mode1save"),
            ("dup", "mode1save 0xC3FF\nmode1save 0xC3FE\n", "duplicate mode1save line"),
            ("short_lo", "mode1save 0x10000\n", "short-word space"),
            ("short_hi", "mode1save 0x1FFFF\n", "short-word space"),
            ("slot_first", "mode1save 0xC100\n", "overlaps a slot word (in)"),
            ("slot_second", "mode1save 0xC105\n", "overlaps a slot word (out)"),
            ("spill", "spill 0xC3F0 16\nmode1save 0xC3FF\n", "the mode1save word lies in the spill area"),
            ("local", "local 0xC3F8 8\nmode1save 0xC3FF\n", "the mode1save word lies in the local area"),
            ("missing", "", "the .abi has no mode1save line")):
        refuses(tag, abi_with(tag, line), needle)
    accepts("decimal", abi_with("decimal", "mode1save 50175\n"))
    accepts("next_to_pair", abi_with("next_to_pair", "mode1save 0xC106\n"))
    accepts("short_edges", abi_with("short_edges", "mode1save 0xFFFF\n"))
    accepts("short_edges2", abi_with("short_edges2", "mode1save 0x20000\n"))
    # a kernel without the sequence may carry the line: no save word (sharc-kc emits none either)
    with open(os.path.join(a.root, "experimental", "llvm-sharc", "expected", "v15", "module", "chordtab.s"),
              encoding="utf-8") as fh:
        plain = fh.read()
    pobj = assemble(a, "chordtab", plain, ".plain")
    with open(os.path.join(a.root, "experimental", "llvm-sharc", "abi", "chordtab.abi"), encoding="utf-8") as fh:
        pabi = fh.read()
    pfile = os.path.join(a.work, "no_sequence.abi")
    with open(pfile, "w", encoding="utf-8") as fh:
        fh.write(pabi + "mode1save 0xC3FF\n")
    f = accepts("no_sequence", pfile, pobj)
    check(f is not None and "mode1save" not in f["layout"], "no MODE1 access: no save word")
    # objects
    with open(msrc(a, k), encoding="utf-8") as fh:
        text = fh.read()
    sub = lambda old, new, n=1: text.replace(old, new, n)   # noqa: E731
    cases = (
        ("two_words", sub("DM(_priv) = MODE1;", "DM(_priv) = MODE1;\n        DM(_priv + 1) = MODE1;")
         .replace("MODE1 = DM(_priv);", "MODE1 = DM(_priv + 1);\n        MODE1 = DM(_priv);"), "several private words"),
        ("restore_other", sub("MODE1 = DM(_priv);", "MODE1 = DM(_priv + 1);"), "never read"),
        ("not_restored", sub("MODE1 = DM(_priv);", "NOP;"), "never read"),
        ("saved_twice", sub("DM(_priv) = MODE1;", "DM(_priv) = MODE1;\n        DM(_priv) = MODE1;"),
         "must be written once and read"),
        ("other_access", sub("MODE1 = DM(_priv);", "MODE1 = DM(_priv);\n        R3 = DM(_priv);"),
         "accessed by a form other than"),
        ("bitset_alone", sub("DM(_priv) = MODE1;", "NOP;").replace("MODE1 = DM(_priv);", "NOP;"),
         "BIT SET/CLR MODE1 without a MODE1 save"),
        ("type18_tst", sub("BIT SET MODE1 0x00010000;", "BIT CLR MODE1 0x00010000;"), None),
    )
    for tag, t, needle in cases:
        o = assemble(a, k, t, "." + tag)
        if needle is None:
            accepts(tag, abi_path(a, k), o)          # BIT CLR is modelled like BIT SET (1 cycle)
        else:
            refuses(tag, abi_path(a, k), needle, o)
    # the save word must be the last scratch word: stress13 with its save word moved before a spill word
    with open(msrc(a, "stress13"), encoding="utf-8") as fh:
        st = fh.read()
    moved = st.replace("DM(_priv + 8) = MODE1;", "DM(_priv + 9) = MODE1;").replace("MODE1 = DM(_priv + 8);",
                                                                                   "MODE1 = DM(_priv + 9);")
    check(moved != st, "stress13 edit applied")
    refuses("not_last", abi_path(a, "stress13"), "leave a gap", assemble(a, "stress13", moved, ".moved"))
    # flow model (HYP-C5): Type 18 only as BIT SET/CLR MODE1, 1 cycle; MODE1 Type 14 forms 1 cycle
    sys.path.insert(0, os.path.join(MOD, "cycles"))
    import flow_model as FM
    for w, form in ((0x140B00010000, "T18 BIT SET MODE1"), (0x142B00010000, "T18 BIT CLR MODE1"),
                    (0x107B0000C3FF, "T14 MODE1 load"), (0x117B0000C3FF, "T14 MODE1 store")):
        ins = FM.classify(0, w, None, 4)
        check(ins["form"].startswith(form) and not ins["dag_write"] and ins["kind"] == "op", f"flow model {w:012x}: {ins}")
    for w in (0x144B00010000, 0x140C00010000, 0x141B00010000):     # BIT TST, SREG other than MODE1, blank bit 36
        try:
            FM.classify(0, w, None, 4)
            check(False, f"flow model accepts Type 18 word {w:012x}")
        except FM.FlowError as e:
            check("BIT SET / BIT CLR MODE1" in str(e), f"flow model {w:012x}: {e}")
    nop = [0x140B00010000, 0x063E04008192, 0, 0]
    cy = FM.model_words(nop, [{"word": 1, "symbol": "ret_sync", "type": 2, "addend": 0}])
    check(cy["sync_cycles"] == 4, f"flow model: BIT SET + exit = {cy['sync_cycles']} cycles, want 4")
    # the reader refuses a MODE1 module read against an .abi without the line
    r, out, _ = write(a, obj, abi_path(a, k), "reader_ok")
    rr = run([sys.executable, "-I", "-B", READER, out, "--abi", abi_with("reader_noline", "")])
    rep = json.loads(rr.stdout) if rr.stdout else {}
    check(rr.returncode == 1 and any("mode1save" in e for e in rep.get("errors", [])),
          f"reader without the line: {rep.get('errors')}")
    return 0


CASES = {"build": t_build, "exec": t_exec, "negative": t_negative}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=sorted(CASES))
    ap.add_argument("--asm", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--exec", default="")
    ap.add_argument("--seed", type=int, default=21065)
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    rc = CASES[a.case](a)
    if rc == 77:
        return 77
    print(f"{a.case}: {'FAIL' if FAILS else 'ok'} ({len(FAILS)} failures)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
