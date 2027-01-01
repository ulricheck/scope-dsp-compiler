#!/usr/bin/env python3
"""module.*.tables* CTest driver: host-writable param_array tables (module/TABLES.md, WRITER.md s.8.4).

The writer emits one defined C_EXT seg_mod symbol `<instance>.<slot>` per param_array (instance = the
kernel name by default) at the array's first private word _priv + off; N is in the facts JSON
(layout.tables[].n). A host writes element e with ModuleSetValue(mod, name, value, e).

CASE build: the IR-SUBSET-V18 table kernels (experimental/llvm-sharc/expected/v18/module/*.s17 with
tables/*.abi) and kmod/karrays are written: facts tables (symbol, seg_mod_word = priv_base + off, n), the
reader with and without --abi (symbol class, section, address, N), --instance, determinism; kernels
without a param_array carry no such symbol.
CASE negative: writer refusals (bad instance, names the native 8-character match cannot tell apart,
duplicate slot names) and reader refusals (symbol class, address, a pad word, a name that no param_array has).
CASE exec: each table kernel linked at two placements with the table written through module_set_value
(link_image --table; with --sndpulsar, --loader both: the pin's own PlutoDsp load and
Rack.module_set_value, images identical) and run on lab::v17 (MODE1 0x14FC, junk registers, I7 = 0 and 1);
outputs, state and the table are bit-exact with the host C build of the same kernels (module_table_host).
CASE fork: upstream_harness.py tables: the pin's module_set_value for every index 0..N-1 at two placements
writes exactly seg_mod + _priv + off + e; the indices -1, N, N + 1 are not refused (no bounds check);
other names are refused as the reimplementation refuses them; a reload moves the table and does not
replay earlier writes.

usage: test_tables.py CASE --asm LAB_ASM --root REPO --work DIR [--exec EXEC --host HOST]
                      [--sndpulsar DIR --pin P [--fork]] [--seed N] [--vectors N]
Offline only. Exit 0 pass, 1 fail, 77 skip.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
WRITER = os.path.join(MOD, "writer", "write_kernel_module.py")
READER = os.path.join(MOD, "writer", "read_module.py")
LINK = os.path.join(MOD, "loader", "link_image.py")
HARNESS = os.path.join(MOD, "loader", "upstream_harness.py")
KDIR = os.path.join(MOD, "kernels", "kmod")
TABLE_KERNELS = ("ptable", "seq3", "chordstep")
MODE1_PULSAR2 = 0x14FC
FAILS: list[str] = []
M32 = 0xFFFFFFFF


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def lane(a, *p):
    return os.path.join(a.root, "experimental", "llvm-sharc", *p)


def sources(a, k):
    """(assembly, contract, abi) of a kernel."""
    if k in TABLE_KERNELS:
        return lane(a, "expected", "v18", "module", f"{k}.s17"), "17", lane(a, "tables", f"{k}.abi")
    return os.path.join(KDIR, f"{k}.s"), None, os.path.join(KDIR, f"{k}.abi")


def assemble(a, k, tag="") -> str:
    src, contract, _ = sources(a, k)
    r = run([a.asm] + (["--contract", contract] if contract else []) + ["--format", "obj", src])
    if r.returncode != 0:
        raise SystemExit(f"lab-asm {src}: {r.stderr.strip()}")
    obj = os.path.join(a.work, f"{k}{tag}.obj.json")
    with open(obj, "w", encoding="utf-8") as fh:
        fh.write(r.stdout)
    return obj


def write(a, obj, abi, tag, extra=()):
    out, fj = os.path.join(a.work, f"{tag}.dsp"), os.path.join(a.work, f"{tag}.facts.json")
    for p in (out, fj):
        if os.path.exists(p):
            os.remove(p)
    r = run([sys.executable, "-I", "-B", WRITER, obj, abi, out, "--json", fj] + list(extra))
    facts = None
    if r.returncode == 0:
        with open(fj, encoding="utf-8") as fh:
            facts = json.load(fh)
    return r, out, facts


def built(a, k, tag=None, extra=()):
    r, out, facts = write(a, assemble(a, k), sources(a, k)[2], tag or k, extra)
    check(r.returncode == 0, f"{k}: writer exit {r.returncode}: {r.stderr.strip()}")
    return out, facts


def read(path, abi=None):
    r = run([sys.executable, "-I", "-B", READER, path] + (["--abi", abi] if abi else []))
    return r.returncode, (json.loads(r.stdout) if r.stdout else {})


def abi_slots(path: str) -> list[dict]:
    slots = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            t = line.split("#", 1)[0].split()
            if t and t[0] == "slot":
                n = int(t[6], 0) if t[3] in ("param_array", "state_array") else 1
                slots.append({"arg": int(t[1], 0), "name": t[2], "kind": t[3], "type": t[4], "len": n})
    return sorted(slots, key=lambda s: s["arg"])


# ------------------------------------------------------------------ build
def t_build(a):
    for k in TABLE_KERNELS + ("karrays",):
        out, facts = built(a, k)
        if facts is None:
            continue
        lay, abi = facts["layout"], sources(a, k)[2]
        arrays = [p for p in lay["private"] if p["kind"] == "param_array"]
        want = [{"symbol": f"{k}.{p['slot']}", "slot": p["slot"], "type": p["type"], "off": p["off"], "n": p["size"],
                 "seg_mod_word": lay["priv_base"] + p["off"]} for p in arrays]
        check(arrays and lay.get("tables") == want and lay.get("instance") == k, f"{k}: facts tables {lay.get('tables')}")
        for args in (None, abi):
            rc, rep = read(out, args)
            check(rc == 0 and not rep.get("errors"), f"{k}: reader {args}: {rep.get('errors')}")
            got = [{x: t[x] for x in ("symbol", "seg_mod_word", "off")} for t in rep.get("tables", [])]
            check(got == [{x: t[x] for x in ("symbol", "seg_mod_word", "off")} for t in want],
                  f"{k}: reader tables {rep.get('tables')}")
            if args:
                check([t.get("n") for t in rep.get("tables", [])] == [t["n"] for t in want], f"{k}: reader N")
            syms = {s["name"]: s for s in rep.get("symbols", [])}
            for t in want:
                s = syms.get(t["symbol"], {})
                check(s.get("sclass") == 2 and s.get("value") == t["seg_mod_word"], f"{k}: symbol {t['symbol']} {s}")
        _, f2 = built(a, k, k + ".again")
        check(f2 is not None and f2["sha256"] == facts["sha256"], f"{k}: not deterministic")
        r, out3, f3 = write(a, assemble(a, k, ".i"), abi, k + ".inst", ["--instance", "voice2"])
        check(r.returncode == 0 and f3 and [t["symbol"] for t in f3["layout"]["tables"]] ==
              [f"voice2.{t['slot']}" for t in want], f"{k}: --instance {r.stderr.strip()}")
        if f3:
            rc, rep = read(out3, abi)
            check(rc == 0 and not rep.get("errors"), f"{k}: reader --instance {rep.get('errors')}")
        print(f"{k}: {facts['sha256'][:16]} {facts['size']} bytes, tables "
              f"{[(t['symbol'], t['seg_mod_word'], t['n']) for t in want]}")
    for k in ("kscalar", "kroute", "kasync"):
        out, facts = built(a, k)
        if facts is None:
            continue
        check("tables" not in facts["layout"], f"{k}: tables without a param_array")
        rc, rep = read(out)
        check(rc == 0 and not any("." in s["name"] for s in rep.get("symbols", [])), f"{k}: a table symbol")
    return 0


# ------------------------------------------------------------------ negative
def symtab(data: bytes):
    """(entry offset, name) of each symbol entry (plain COFF)."""
    symptr, nsyms = struct.unpack_from("<II", data, 8)
    st = symptr + 18 * nsyms
    strtab = data[st:]
    out, i = [], 0
    while i < nsyms:
        o = symptr + 18 * i
        e = data[o:o + 18]
        if e[:4] == b"\0\0\0\0":
            name = strtab[struct.unpack_from("<I", e, 4)[0]:].split(b"\0")[0].decode()
        else:
            name = e[:8].split(b"\0")[0].decode()
        out.append((o, name))
        i += 1 + e[17]
    return out


def mutate(a, path, tag, name, value=None, sclass=None, rename=None) -> str:
    data = bytearray(open(path, "rb").read())
    o = next(o for o, n in symtab(bytes(data)) if n == name)
    if value is not None:
        struct.pack_into("<I", data, o + 8, value)
    if sclass is not None:
        data[o + 16] = sclass
    if rename is not None:                          # same length, in the string table
        symptr, nsyms = struct.unpack_from("<II", data, 8)
        so = symptr + 18 * nsyms + struct.unpack_from("<I", data, o + 4)[0]
        assert len(rename) == len(name) and data[so:so + len(name)] == name.encode()
        data[so:so + len(name)] = rename.encode()
    p = os.path.join(a.work, f"{tag}.dsp")
    with open(p, "wb") as fh:
        fh.write(data)
    return p


def t_negative(a):
    obj = assemble(a, "seq3")
    abi = sources(a, "seq3")[2]
    text = open(abi, encoding="utf-8").read()

    def refuses(tag, needle, extra=(), abi_text=None):
        p = abi
        if abi_text is not None:
            p = os.path.join(a.work, f"{tag}.abi")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(abi_text)
        r, _, _ = write(a, obj, p, tag, extra)
        check(r.returncode == 1 and needle in r.stderr, f"{tag}: exit {r.returncode}, {r.stderr.strip()!r}")

    refuses("inst_digit", "bad instance name", ["--instance", "2voice"])
    refuses("inst_dot", "bad instance name", ["--instance", "a.b"])
    refuses("inst_empty", "bad instance name", ["--instance", ""])
    refuses("inst_ret_sync", "8-character symbol ret_sync", ["--instance", "ret_sync"])
    # two param_arrays (no table kernel has two): table_symbols() directly
    sys.path.insert(0, os.path.join(MOD, "writer"))
    import write_kernel_module as W
    fixed = ["input0", "ret_sync", "sync", "_out0", "_priv"]

    def sym_refuses(tag, names, inst, needle):
        lay = {"priv_base": 8, "priv": [{"name": n, "kind": "param_array", "type": "f32", "off": 4 * i, "len": 4,
                                          "size": 4} for i, n in enumerate(names)]}
        try:
            W.table_symbols({"kernel": "k"}, lay, inst, fixed)
            check(False, f"{tag}: accepted")
        except W.KmodError as e:
            check(needle in str(e), f"{tag}: {e}")
    sym_refuses("prefix8", ["patter", "pattern2"], "a", "starts with the 8-character symbol a.patter")
    sym_refuses("dup_slot", ["pat", "pat"], None, "duplicate symbol names")
    lay = {"priv_base": 8, "priv": [{"name": "patter", "kind": "param_array", "type": "f32", "off": 0, "len": 4,
                                     "size": 4}, {"name": "patterns", "kind": "param_array", "type": "f32", "off": 4,
                                                  "len": 2, "size": 2}]}
    got = W.table_symbols({"kernel": "k"}, lay, "ab", fixed)     # ab.patter (9 characters): exact match only
    check([(x["symbol"], x["seg_mod_word"], x["n"]) for x in got] == [("ab.patter", 8, 4), ("ab.patterns", 12, 2)],
          f"two tables: {got}")
    out, facts = built(a, "seq3", "seq3.neg")
    if facts is None:
        return 0
    t = facts["layout"]["tables"][0]
    cases = [
        ("stat", dict(sclass=3), False, "must be a C_EXT seg_mod symbol"),
        ("pad_word", dict(value=6 + facts["numSyncOut"]), False, "must be a C_EXT seg_mod symbol on a private word"),
        ("off_by_one", dict(value=t["seg_mod_word"] + 1), True, "seq3.pattern at _priv + 1"),
        ("other_name", dict(rename="seq3.patterx"), True, "table symbols ['seq3.patterx']"),
        ("other_inst", dict(rename="seqX.pattern"), False, None),
    ]
    for tag, kw, with_abi, needle in cases:
        p = mutate(a, out, f"seq3.{tag}", t["symbol"], **kw)
        rc, rep = read(p, abi if with_abi else None)
        if needle is None:                          # another instance name is a valid module on its own
            check(rc == 0, f"{tag}: reader refused {rep.get('errors')}")
            rc2, rep2 = read(p, abi)
            check(rc2 == 0 and [x["symbol"] for x in rep2.get("tables", [])] == ["seqX.pattern"],
                  f"{tag}: reader --abi {rep2.get('errors')}")
            continue
        check(rc == 1 and any(needle in e for e in rep.get("errors", [])), f"{tag}: reader {rc} {rep.get('errors')}")
    print("negative: 6 writer refusals, 4 reader refusals, 1 accepted instance rename, two tables")
    return 0


# ------------------------------------------------------------------ exec
PLACES = {"P0": (3, 0x8400, 0xC700, lambda i: 0xD100 + 4 * i),
          "P1": (4, 0x9013, 0xD601, lambda i: 0xD3F0 - 2 * i)}
F32 = lambda x: struct.unpack("<I", struct.pack("<f", x))[0]   # noqa: E731


def fval(rng, lo=-3, hi=3):
    """A normal f32 of moderate size (products and sums stay normal, no overflow)."""
    m = 1 + rng.getrandbits(20) / (1 << 20)
    return F32(rng.choice((1, -1)) * m * 2.0 ** rng.randint(lo, hi))


def vector(k, slots, rng, i):
    v = {}
    for s in slots:
        if s["kind"] == "sync_out":
            v[s["name"]] = [0]
        elif k == "seq3" and s["name"] in ("clk", "last"):
            v[s["name"]] = [F32(rng.choice((0.0, 0.25, 0.5, 0.75, 1.0)))]
        elif k == "seq3" and s["name"] == "rec":
            v[s["name"]] = [rng.choice((0, 1, rng.getrandbits(32)))]
        elif k == "seq3" and s["name"] == "step":
            v[s["name"]] = [rng.choice((0, 7, 0x7FFFFFFF, rng.getrandbits(31)))]
        elif k == "ptable" and s["name"] == "place":
            v[s["name"]] = [(i * 0x01000001 + 15) & M32 if i < 20 else rng.getrandbits(32)]
        elif s["type"] == "f32":
            v[s["name"]] = [fval(rng) for _ in range(s["len"])]
        elif k == "chordstep" and s["name"] in ("sel", "pos"):
            v[s["name"]] = [rng.choice((i % 14 - 1, -5, 0x80000000, rng.getrandbits(32)))]
        else:                                        # chords, transpose: small, no signed overflow in C
            v[s["name"]] = [rng.randint(-(1 << 20), 1 << 20) & M32 for _ in range(s["len"])]
    return v


def host(a, k, slots, vecs):
    inp = [" ".join(f"{x:08x}" for s in slots for x in v[s["name"]]) for v in vecs]
    r = run([a.host, k], input="\n".join(inp) + "\n")
    check(r.returncode == 0, f"host {k}: {r.stderr.strip()}")
    outs = []
    for ln in r.stdout.splitlines():
        w = [int(x, 16) for x in ln.split()]
        d, p = {}, 0
        for s in slots:
            d[s["name"]] = w[p:p + s["len"]]
            p += s["len"]
        outs.append(d)
    return outs


def link(a, dsp_file, place, n_in, table: list[int], name: str):
    dsp, pmb, dmb, pad = PLACES[place]
    loader = ["--loader", "both", "--sndpulsar", a.sndpulsar, "--pin", a.pin] if a.sndpulsar else []
    cmd = [sys.executable, "-I", "-B", LINK, dsp_file, "--dsp", str(dsp), "--pm-base", hex(pmb), "--dm-base", hex(dmb),
           "--work", a.work, "--table", f"{name}=" + ",".join(f"0x{x:x}" for x in table)] + loader + \
        sum((["--input", f"input{i}=0x{pad(i):x}"] for i in range(n_in)), [])
    r = run(cmd)
    if r.returncode == 77:
        return 77
    check(r.returncode == 0, f"{place}: link_image {r.returncode} {r.stderr[-400:]}")
    return json.loads(r.stdout) if r.returncode == 0 else None


def run_image(a, img, facts, slots, vec, i7):
    lay = facts["layout"]
    smb, mbase = int(img["seg_sync"]["base"], 16), int(img["seg_mod"]["base"], 16)
    priv = int(img["private"]["base"], 16)
    lines = [f"pm {smb + k:x} {w}" for k, w in enumerate(img["seg_sync"]["words"])]
    lines += [f"dm {mbase + k:x} {w}" for k, w in enumerate(img["seg_mod"]["words"])]
    lines.append(f"rw {mbase:x} {mbase + len(img['seg_mod']['words']) - 1:x}")
    for e in lay["scratch"] + ([lay["local"]] if "local" in lay else []):
        lines.append(f"dm {priv + e['off']:x} {0x5C000000 + e['off']:x}")      # scratch, MODE1, local: junk
    poff = {p["slot"]: (p["off"], p["kind"]) for p in lay["private"]}
    loc = {}
    for i, s in enumerate(s for s in slots if s["kind"] in ("sync_in", "param")):
        ad = int(img["inputs"][f"input{i}"], 16)
        lines += [f"dm {ad + i7:x} {vec[s['name']][0]:x}", f"dm {ad + 1 - i7:x} {0x5EED0000 + i:x}",
                  f"ro {ad:x} {ad + 1:x}"]
    for j, s in enumerate(s for s in slots if s["kind"] == "sync_out"):
        ad = int(img["outputs"][f"_out{j}"], 16)
        lines += [f"dm {ad + i7:x} deadbeef", f"dm {ad + 1 - i7:x} {0x0DD00000 + j:x}", f"rw {ad:x} {ad + 1:x}"]
        loc[s["name"]] = [ad + i7]
    for s in slots:
        if s["name"] in poff:
            off, kind = poff[s["name"]]
            loc[s["name"]] = [priv + off + e for e in range(s["len"])]
            if kind != "param_array":                # the table comes from the image (module_set_value)
                lines += [f"dm {priv + off + e:x} {x:x}" for e, x in enumerate(vec[s["name"]])]
    lines += ["junk", f"i7 {i7}", f"mode1 {MODE1_PULSAR2:x}", f"pc {int(img['entry'], 16):x}",
              f"stop {int(img['ret_sync'], 16):x}"]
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
    return {"error": res.get("error"), "steps": int(res.get("steps", -1)), "mode1": res.get("mode1"),
            "words": {n: [dm.get(x) for x in ads] for n, ads in loc.items()}}


def t_exec(a):
    if not a.exec or not a.host:
        print("SKIP: no module_kernel_exec_v17 / module_table_host")
        return 77
    if a.fork and not a.sndpulsar:
        print("SKIP: no fork checkout")
        return 77
    rng = random.Random(a.seed)
    total = 0
    for k in TABLE_KERNELS:
        out, facts = built(a, k)
        if facts is None:
            continue
        slots = abi_slots(sources(a, k)[2])
        t = facts["layout"]["tables"][0]
        n_in = facts["numIn"]
        nvec = a.vectors
        vecs = [vector(k, slots, rng, i) for i in range(nvec)]
        want = host(a, k, slots, vecs)
        if len(want) != nvec:
            continue
        ok = 0
        for v, w in zip(vecs, want):
            imgs = {}
            for p in PLACES:
                img = link(a, out, p, n_in, v[t["slot"]], t["symbol"])
                if img == 77:
                    print("SKIP: fork checkout absent")
                    return 77
                imgs[p] = img
            if any(x is None for x in imgs.values()):
                continue
            for p, img in imgs.items():
                priv = int(img["private"]["base"], 16)
                check([op[1] for op in img["table_ops"]] == [f"0x{priv + t['off'] + e:04x}" for e in range(t["n"])],
                      f"{k} {p}: table ops {img['table_ops']}")
            steps = {}
            for i7 in (0, 1):
                for p, img in imgs.items():
                    g = run_image(a, img, facts, slots, v, i7)
                    if g is None:
                        continue
                    where = f"{k} {p} I7={i7} seed {a.seed} vector {vecs.index(v)}"
                    check(g["error"] == "ok", f"{where}: {g['error']}")
                    check(g["mode1"] in (None, f"{MODE1_PULSAR2:x}", f"0x{MODE1_PULSAR2:x}"), f"{where}: MODE1 {g['mode1']}")
                    for name, got in g["words"].items():
                        check(got == w[name], f"{where}: {name} {[hex(x) for x in got if x is not None]} "
                              f"host {[hex(x) for x in w[name]]}")
                    steps[(p, i7)] = g["steps"]
                    ok += 1
            check(len(set(steps.values())) == 1, f"{k}: step counts differ by placement or I7 {steps}")
        total += ok
        print(f"{k}: {ok} runs ({nvec} vectors x 2 placements x I7 0/1) bit-exact with host C, "
              f"table {t['symbol']} N {t['n']} written by module_set_value ({'pin and reimplementation' if a.sndpulsar else 'reimplementation'})")
    check(total > 0, "no runs")
    return 0


# ------------------------------------------------------------------ fork
def t_fork(a):
    if not a.sndpulsar:
        print("SKIP: no fork checkout")
        return 77
    for k in ("seq3", "ptable"):
        out, facts = built(a, k)
        if facts is None:
            continue
        t = facts["layout"]["tables"][0]
        r = run([sys.executable, "-I", "-B", HARNESS, f"--sndpulsar={a.sndpulsar}", f"--pin={a.pin}", "tables", out,
                 os.path.join(a.work, f"h_{k}"), t["symbol"], str(t["n"]), "0xD601"])
        if r.returncode == 77:
            print(r.stderr.strip())
            return 77
        check(r.returncode == 0, f"{k}: harness tables {r.returncode} {r.stderr[-400:]}")
        if r.returncode:
            continue
        rep = json.loads(r.stdout)
        check(len(rep["placements"]) == 2 and rep["placements"][0]["seg_mod"] != rep["placements"][1]["seg_mod"],
              f"{k}: placements {[p['seg_mod'] for p in rep['placements']]}")
        for p in rep["placements"]:
            b = int(p["seg_mod"], 16) + t["seg_mod_word"]
            check(p["addr"] == {str(e): f"0x{b + e:04x}" for e in list(range(t["n"])) + [-1, t["n"], t["n"] + 1]},
                  f"{k} {p['seg_mod']}: addresses {p['addr']}")
            check(all(v is not None for v in p["lookups"].values()), f"{k}: a lookup was accepted {p['lookups']}")
        rl = rep["reload"]
        check(not rl["replayed"] and rl["upload_same_as_first"] and rl["seg_mod"][0] != rl["seg_mod"][1],
              f"{k}: reload {rl}")
        words = facts["layout"]["priv_base"] + facts["layout"]["priv_size"]
        nxt = t["seg_mod_word"] + t["n"]
        what = next((q["slot"] for q in facts["layout"]["private"] if q["off"] == t["off"] + t["n"]), None) or \
            ("mode1save" if facts["layout"].get("mode1save", {}).get("seg_mod_word") == nxt else "scratch/local")
        print(f"fork ({a.pin}) {k}: {t['symbol']} N {t['n']}: index e -> seg_mod + {t['seg_mod_word']} + e at "
              f"{[p['seg_mod'] for p in rep['placements']]}; index N -> seg_mod word {nxt} of {words} ({what}), "
              f"index -1 -> seg_mod word {t['seg_mod_word'] - 1} (an input pointer word): not refused; reload "
              f"{rl['seg_mod']} no replay")
    return 0


CASES = {"build": t_build, "negative": t_negative, "exec": t_exec, "fork": t_fork}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=sorted(CASES))
    ap.add_argument("--asm", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--exec", default="")
    ap.add_argument("--host", default="")
    ap.add_argument("--sndpulsar", default="")
    ap.add_argument("--pin", default="f13e583")
    ap.add_argument("--seed", type=int, default=21065)
    ap.add_argument("--vectors", type=int, default=24)
    ap.add_argument("--fork", action="store_true", help="exec: require the fork checkout (else skip)")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    rc = CASES[a.case](a)
    if rc == 77:
        return 77
    print(f"{a.case}: {'FAIL' if FAILS else 'ok'} ({len(FAILS)} failures)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
