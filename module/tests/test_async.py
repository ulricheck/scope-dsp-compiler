#!/usr/bin/env python3
"""module.*.async* CTest driver: async_in pads, phase 1 (module/ASYNC-PADS.md s.6).

An `async_in` slot (`slot <n> <name> async_in <f32|i32|midi> <addr>`) is a pad of one plain DM word, type
0x0001 / 0x0002 / 0x000E in seg_desc (type & 0xC000 == 0), read by the sync code only as Type 14
`Rn = DM(input<i>)` (top byte 0x10, UREG R0-R15; decoder lane OPEN-1 answer, decoder.v17.type14_reloc).

CASE build: kernels/kmod/kasync.{s,abi} (sync_in i32, async_in i32 / midi / f32, three sync outputs) is
written; pad types and bounds, facts, the reader (with and without --abi), determinism; the earlier
kernels keep their bytes (module.kmod.build pins them).
CASE exec: kasync linked at two placements (link_image) and run on lab::v16 for I7 = 0 and 1 with junk
registers. Each async cell is a single readable word (the word after it is not readable, so a read with
I7 = 1 faults); y = x + a (wrap), mo = m, go = g; seeded vectors; the placements agree.
CASE negative: writer refusals (an async_in read with I7, a DAG1 load, a MODE1 load, a store; a sync_in
read with Type 14; bad .abi lines) and a reader refusal.
CASE fork_value: link_image --loader both with --value on every pad: the pin's own set_in_pad gives a
1-word cell and one `set` for each async pad (f13e583: `both` on the sync pad; 6a1f116: two `set`).
CASE fork_wire: upstream_harness.py asyncwire with a test-only source module (one async output, built here
in the work dir): cross-DSP export list and word equal reimpl_check.async_wire_ops, same-DSP wires point
at SRC.seg_mod + 5, the linked seg_sync equals link_image, heaps come back.

usage: test_async.py CASE --asm LAB_ASM --work DIR [--exec EXEC] [--sndpulsar DIR --pin P] [--seed N]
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
K = "kasync"
FAILS: list[str] = []
M32 = 0xFFFFFFFF


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def src_text() -> str:
    with open(os.path.join(KDIR, f"{K}.s"), encoding="utf-8") as fh:
        return fh.read()


def abi_text() -> str:
    with open(os.path.join(KDIR, f"{K}.abi"), encoding="utf-8") as fh:
        return fh.read()


def assemble(a, text: str | None = None, tag: str = "", contract: str | None = None) -> str:
    path = os.path.join(KDIR, f"{K}.s")
    if text is not None:
        path = os.path.join(a.work, f"{K}{tag}.s")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    cmd = [a.asm] + (["--contract", contract] if contract else []) + ["--format", "obj", path]
    r = run(cmd)
    if r.returncode != 0:
        raise SystemExit(f"lab-asm {path}: {r.stderr.strip()}")
    obj = os.path.join(a.work, f"{K}{tag}.obj.json")
    with open(obj, "w", encoding="utf-8") as fh:
        fh.write(r.stdout)
    return obj


def write_abi(a, text: str, tag: str) -> str:
    p = os.path.join(a.work, f"{tag}.abi")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    return p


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


def built(a, tag=K):
    r, out, facts = write(a, assemble(a), os.path.join(KDIR, f"{K}.abi"), tag)
    check(r.returncode == 0, f"{K}: writer exit {r.returncode}: {r.stderr.strip()}")
    return out, facts


# ------------------------------------------------------------------ build
WANT_PADS = [("0x00008001", "0x80000000", "0x7fffffff"), ("0x00000001", "0x80000000", "0x7fffffff"),
             ("0x0000000e", "0x00000000", "0xffffffff"), ("0x00000002", "0xbf800000", "0x3f800000"),
             ("0x00008001", "0x80000000", "0x7fffffff"), ("0x00008001", "0x80000000", "0x7fffffff"),
             ("0x00008002", "0xbf800000", "0x3f800000")]


def t_build(a):
    out, facts = built(a)
    if facts is None:
        return 0
    ins = facts["layout"]["inputs"]
    check([ins[f"input{i}"]["kind"] for i in range(4)] == ["sync_in", "async_in", "async_in", "async_in"]
          and [ins[f"input{i}"]["pad_type"] for i in range(4)] == [p[0] for p in WANT_PADS[:4]],
          f"facts inputs {ins}")
    check(facts["numIn"] == 4 and facts["numAsyncOut"] == 0 and facts["numSyncOut"] == 3, "pad counts")
    for args in ([], ["--abi", os.path.join(KDIR, f"{K}.abi")]):
        rr = run([sys.executable, "-I", "-B", READER, out] + args)
        rep = json.loads(rr.stdout) if rr.stdout else {}
        check(rr.returncode == 0 and not rep.get("errors"), f"reader {args}: {rep.get('errors')} {rr.stderr[-300:]}")
        got = [(p["type"], p["min"], p["max"]) for p in rep.get("pads", [])]
        check(got == WANT_PADS, f"reader pads {got}")
    _, facts2 = built(a, K + ".again")
    check(facts2 is not None and facts2["sha256"] == facts["sha256"], "not deterministic")
    print(f"{K}: {facts['sha256'][:16]}  {facts['size']} bytes, syncCycles {facts['syncCycles']}, "
          f"pads {[p[0] for p in WANT_PADS]}")
    return 0


# ------------------------------------------------------------------ exec
PLACES = {"P0": (3, 0x8400, 0xC700, lambda i: 0xD100 + 4 * i),
          "P1": (4, 0x9013, 0xD601, lambda i: 0xD3F0 - 2 * i)}
F32 = lambda x: struct.unpack("<I", struct.pack("<f", x))[0]   # noqa: E731


def link(a, dsp_file, place, n_in):
    dsp, pmb, dmb, pad = PLACES[place]
    cmd = [sys.executable, "-I", "-B", LINK, dsp_file, "--dsp", str(dsp), "--pm-base", hex(pmb), "--dm-base", hex(dmb),
           "--work", a.work] + sum((["--input", f"input{i}=0x{pad(i):x}"] for i in range(n_in)), [])
    r = run(cmd)
    check(r.returncode == 0, f"{place}: link_image {r.returncode} {r.stderr[-300:]}")
    return json.loads(r.stdout) if r.returncode == 0 else None


def run_image(a, img, vals: list[int], i7: int):
    smb, mbase = int(img["seg_sync"]["base"], 16), int(img["seg_mod"]["base"], 16)
    lines = [f"pm {smb + k:x} {w}" for k, w in enumerate(img["seg_sync"]["words"])]
    lines += [f"dm {mbase + k:x} {w}" for k, w in enumerate(img["seg_mod"]["words"])]
    lines.append(f"rw {mbase:x} {mbase + len(img['seg_mod']['words']) - 1:x}")
    for i, v in enumerate(vals):
        ad = int(img["inputs"][f"input{i}"], 16)
        if img["input_kinds"][f"input{i}"] == "sync":
            lines += [f"dm {ad + i7:x} {v:x}", f"dm {ad + 1 - i7:x} {0x5EED0000 + i:x}", f"ro {ad:x} {ad + 1:x}"]
        else:                                     # one word; ad + 1 holds junk and is not readable
            lines += [f"dm {ad:x} {v:x}", f"dm {ad + 1:x} {0xBAD00000 + i:x}", f"ro {ad:x} {ad:x}"]
    outs = [int(img["outputs"][f"_out{j}"], 16) for j in range(3)]
    for j, ad in enumerate(outs):
        lines += [f"dm {ad + i7:x} deadbeef", f"dm {ad + 1 - i7:x} {0x0DD00000 + j:x}", f"rw {ad:x} {ad + 1:x}"]
    lines += ["junk", f"i7 {i7}", f"pc {int(img['entry'], 16):x}", f"stop {int(img['ret_sync'], 16):x}"]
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
    return {"error": res.get("error"), "steps": int(res.get("steps", -1)), "out": [dm.get(ad + i7) for ad in outs],
            "other_half": [dm.get(ad + 1 - i7) for ad in outs]}


def t_exec(a):
    if not a.exec:
        print("SKIP: no module_kernel_exec_v16")
        return 77
    out, facts = built(a)
    if facts is None:
        return 0
    imgs = {p: link(a, out, p, 4) for p in PLACES}
    if any(v is None for v in imgs.values()):
        return 0
    for p, img in imgs.items():
        check(img["input_kinds"] == {"input0": "sync", "input1": "async", "input2": "async", "input3": "async"},
              f"{p}: input kinds {img['input_kinds']}")
    rng = random.Random(a.seed)
    vecs = [[1, 2, 0x80903C64, F32(0.5)], [0x7FFFFFFF, 1, 0x00903C64, F32(-1.0)], [0xFFFFFFFF, 0xFFFFFFFF, 0, 0]]
    vecs += [[rng.getrandbits(32) for _ in range(3)] + [F32(rng.uniform(-1, 1))] for _ in range(30)]
    n = 0
    for v in vecs:
        want = [(v[0] + v[1]) & M32, v[2], v[3]]
        for i7 in (0, 1):
            got = {p: run_image(a, img, v, i7) for p, img in imgs.items()}
            for p, g in got.items():
                if g is None:
                    continue
                where = f"{p} I7={i7} seed {a.seed} x/a/m/g {[hex(x) for x in v]}"
                check(g["error"] == "ok" and g["out"] == want, f"{where}: {g['error']} out "
                      f"{[hex(x) for x in g['out'] if x is not None]} want {[hex(x) for x in want]}")
                check(g["other_half"] == [0x0DD00000 + j for j in range(3)], f"{where}: other output half written")
                check(0 < g["steps"] <= facts["syncCycles"], f"{where}: steps {g['steps']}")
            if all(got.values()):
                check(got["P0"]["steps"] == got["P1"]["steps"], f"I7={i7}: placements differ in steps")
                n += 1
    print(f"{K}: {n} runs per placement (lab::v16): async cells read as one word, y = x + a, MIDI and f32 copied")
    return 0


# ------------------------------------------------------------------ negative
def t_negative(a):
    text, abi = src_text(), abi_text()
    abipath = os.path.join(KDIR, f"{K}.abi")

    def refuses(tag, obj, abi_file, needle):
        r, out, _ = write(a, obj, abi_file, tag)
        check(r.returncode == 1 and needle in r.stderr and not os.path.exists(out),
              f"{tag}: exit {r.returncode}, {r.stderr.strip()!r} (want {needle!r})")

    obj = assemble(a)
    edits = (
        ("i7_read", "R1 = DM(input1);", "R1 = DM(input1, I7);", None, "top byte 0xae"),
        ("dag1_load", "R1 = DM(input1);", "I1 = DM(input1);", None, "UREG 0x11"),
        ("mode1_load", "R1 = DM(input1);", "MODE1 = DM(input1);", "17", "UREG 0x7b"),
        ("store", "R1 = DM(input1);", "DM(input1) = R1;", None, "top byte 0x11"),
        ("float_reg_ok", "R4 = DM(input3);", "F4 = DM(input3);", None, None),
        ("r15_ok", "R3 = DM(input2);", "R15 = DM(input2);\n        R3 = PASS R15;", None, None),
        ("sync_t14", "R0 = DM(input0, I7);", "R0 = DM(input0);", None, "a sync_in or param pad is read only as"),
    )
    for tag, old, new, contract, needle in edits:
        t = text.replace(old, new, 1)
        check(t != text, f"{tag}: edit applied")
        o = assemble(a, t, "." + tag, contract)
        if needle is None:
            r, _, f = write(a, o, abipath, tag)
            check(r.returncode == 0, f"{tag}: refused {r.stderr.strip()!r}")
        else:
            refuses(tag, o, abipath, "async_in pad is read only as" if needle.startswith(("top", "UREG")) else needle)
            r, _, _ = write(a, o, abipath, tag + ".msg")
            check(needle in r.stderr, f"{tag}: message {r.stderr.strip()!r} lacks {needle!r}")
    for tag, old, new, needle in (
            ("midi_sync", "slot 1 a  async_in i32  0xC300", "slot 1 a  sync_in  midi 0xC300", "midi is an async_in type only"),
            ("bad_type", "slot 2 m  async_in midi 0xC301", "slot 2 m  async_in u8   0xC301", "unknown slot type 'u8'"),
            ("fields", "slot 3 g  async_in f32  0xC302", "slot 3 g  async_in f32  0xC302 1", "async_in slot needs 6 fields"),
            ("overlap", "slot 3 g  async_in f32  0xC302", "slot 3 g  async_in f32  0xC302\nlocal 0xC302 1",
             "overlaps a slot word (g)")):
        t = abi.replace(old, new, 1)
        check(t != abi, f"{tag}: abi edit applied")
        refuses(tag, obj, write_abi(a, t, tag), needle)
    # the reader: a module with async pads read against an .abi that declares them sync_in / param
    out, _ = built(a, "reader_ok")
    t = abi.replace("async_in i32 ", "param    i32 ")
    rr = run([sys.executable, "-I", "-B", READER, out, "--abi", write_abi(a, t, "reader_param")])
    rep = json.loads(rr.stdout) if rr.stdout else {}
    check(rr.returncode == 1 and "abi: pad types differ" in rep.get("errors", []), f"reader: {rep.get('errors')}")
    return 0


# ------------------------------------------------------------------ fork
def t_fork_value(a):
    if not a.sndpulsar:
        print("SKIP: no fork checkout")
        return 77
    out, facts = built(a)
    if facts is None:
        return 0
    cmd = [sys.executable, "-I", "-B", LINK, out, "--dsp", "3", "--loader", "both", "--sndpulsar", a.sndpulsar,
           "--pin", a.pin, "--work", a.work] + sum((["--value", f"input{i}=0x{0x1000 + i:x}"] for i in range(4)), [])
    r = run(cmd)
    if r.returncode == 77:
        print(r.stderr.strip())
        return 77
    check(r.returncode == 0, f"link_image both --value: {r.returncode} {r.stderr[-400:]}")
    if r.returncode:
        return 0
    img = json.loads(r.stdout)
    cells = [int(img["inputs"][f"input{i}"], 16) for i in range(4)]
    kinds = [o[0] for o in img["value_ops"]]
    sync_ops = ["both"] if a.pin == "f13e583" else ["set", "set"]
    check(kinds == sync_ops + ["set", "set", "set"], f"value ops {img['value_ops']}")
    check(cells[2] - cells[1] == 1 and cells[3] - cells[2] == 1 and cells[1] - cells[0] == 2,
          f"cells {[hex(c) for c in cells]}: 2 words for the sync pad, 1 for each async pad")
    print(f"fork_value ({a.pin}): cells {[hex(c) for c in cells]}, ops {kinds} (reimplementation = pin)")
    return 0


def source_module(path: str) -> None:
    """Test-only source: one async output (type 0x0001), no inputs, seg_sync = JUMP ret_sync (DB); NOP; NOP.
    seg_mod = next, fnInit, fnSync, fnAsync, changed, asyncOut[0] value, export word, 1 sync-out spare."""
    sys.path.insert(0, os.path.join(MOD, "writer"))
    import coff21k as C
    from write_kernel_module import name_words
    sections = [
        C.Section("seg_sync", "PM", [0x063E04000000, 0, 0], [C.Reloc(0, "ret_sync", 2)]),
        C.Section("seg_mod", "DM", [0] * 8, [C.Reloc(2, "sync", 4)]),
        C.Section("seg_desc", "DM", [0, 1, 0, 3, 0, 0, 0x00000001, 0x80000000, 0x7FFFFFFF]),
        C.Section("seg_name", "DM", name_words(["lab_asrc", "SHARC Lab async source (test only)", "v", "value"])),
    ]
    data = C.build(sections, [C.Symbol("ret_sync"), C.Symbol("sync", 0, "seg_sync", C.C_STAT)], flags=0, timdat=0)
    with open(path, "wb") as fh:
        fh.write(data)


def t_fork_wire(a):
    if not a.sndpulsar:
        print("SKIP: no fork checkout")
        return 77
    out, facts = built(a)
    if facts is None:
        return 0
    srcm = os.path.join(a.work, "asrc.dsp")
    source_module(srcm)
    cmd = [sys.executable, "-I", "-B", HARNESS, f"--sndpulsar={a.sndpulsar}", f"--pin={a.pin}", "asyncwire", srcm, out,
           os.path.join(a.work, "wire")]
    r = run(cmd)
    if r.returncode == 77:
        print(r.stderr.strip())
        return 77
    check(r.returncode == 0, f"harness asyncwire rc {r.returncode}: {r.stdout[-1500:]} {r.stderr[-600:]}")
    if r.returncode == 0:
        rep = json.loads(r.stdout)
        cross = [x for x in rep["rows"] if x["dsp"] == "3->4"]
        check(len(cross) == 3 and all(x["header"].startswith("0x208") for x in cross), f"rows {rep['rows']}")
        print(f"fork_wire ({a.pin}): {len(rep['rows'])} wires agree; cross-DSP headers "
              f"{[x['header'] for x in cross]}, lab value copy {[x['lab_value_copy'] for x in cross][:1]}")
    return 0


CASES = {"build": t_build, "exec": t_exec, "negative": t_negative, "fork_value": t_fork_value, "fork_wire": t_fork_wire}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=sorted(CASES))
    ap.add_argument("--asm", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--exec", default="")
    ap.add_argument("--sndpulsar", default="")
    ap.add_argument("--pin", default="f13e583")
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
