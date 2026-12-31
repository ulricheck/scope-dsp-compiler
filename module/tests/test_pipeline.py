#!/usr/bin/env python3
"""module.* CTest driver: encoder CLI -> writer -> inspector / reader / cycles / loader checks.

Every case builds what it needs from scratch in its own --work directory, so
cases can run in parallel. Offline only. Exit 0 pass, 1 fail, 77 skip.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.dirname(HERE)
for sub in ("writer", "cycles", "loader"):
    sys.path.insert(0, os.path.join(MOD, sub))

import coff21k as C  # noqa: E402
import cycle_model  # noqa: E402
import read_module  # noqa: E402
import reimpl_check  # noqa: E402
import write_module  # noqa: E402

KERNEL = os.path.join(MOD, "kernels", "gain.kernel.tsv")
NOOP_KERNEL = os.path.join(MOD, "kernels", "noop.kernel.tsv")
NOOP_SHA256 = "62fa515901b1f130625b2f0fdfd29d13a79d46840c388eb360fe9dc47bd85b38"
NOOP_SYNC = ["063e04000000", "000000000000", "000000000000"]
# Deliberately pinned: any change to encoder, writer or cycle model output must
# update this value together with WRITER.md and HANDOFF.md.
EXPECTED_SHA256 = "60ea5a232edbe37dfcbd55ff3a2de66a8ef0a6f646656455ec04259763773af0"
EXPECTED_SYNC = ["ae0000000000", "ae0100000000", "063e04000000", "013e00179201", "af0200000005"]
FAILS: list[str] = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL:", msg)


def encode(a, kernel=KERNEL) -> str:
    out = os.path.join(a.work, "enc.tsv")
    with open(out, "w", encoding="utf-8") as fh:
        subprocess.run([a.encode, kernel], check=True, stdout=fh)
    return out


def build(a, kind="gain") -> tuple[str, dict]:
    enc = encode(a, NOOP_KERNEL if kind == "noop" else KERNEL)
    dsp = os.path.join(a.work, f"lab{kind}.dsp")
    fj = os.path.join(a.work, "facts.json")
    subprocess.run([sys.executable, "-I", os.path.join(MOD, "writer", "write_module.py"), enc, dsp, "--json", fj,
                    "--kind", kind], check=True, stdout=subprocess.DEVNULL)
    with open(fj, encoding="utf-8") as fh:
        return dsp, json.load(fh)


def parts(a):
    rows = write_module.read_encoded(encode(a))
    return write_module.gain_parts(rows, cycle_model.model(rows)["sync_cycles"])


def write_variant(a, name, sections, symbols, **kw) -> str:
    p = os.path.join(a.work, name)
    with open(p, "wb") as fh:
        fh.write(C.build(sections, symbols, **kw))
    return p


def read_bytes(p):
    with open(p, "rb") as fh:
        return fh.read()


def write_bytes(p, data):
    with open(p, "wb") as fh:
        fh.write(data)


# ------------------------------------------------------------------ encoder CLI
def t_cli(a):
    enc = encode(a)
    with open(enc, encoding="utf-8") as fh:
        rows = [ln.rstrip("\n").split("\t") for ln in fh][1:]
    check([r[1] for r in rows] == EXPECTED_SYNC, f"kernel words {[r[1] for r in rows]}")
    # with relocation fields resolved to the GAIN.md synthetic addresses the words
    # equal the coordinator's hand-assembled gain.tsv
    with open(os.path.join(a.root, "integration/kernels/gain.tsv"), encoding="utf-8") as fh:
        coord = [ln.split("\t")[1] for ln in fh][1:]
    resolved = {"input0": 0xC100, "input1": 0xC102, "ret_sync": 0x8192, "_out": 0xC104}
    for r, want in zip(rows, coord, strict=True):
        w = int(r[1], 16)
        if r[3] in resolved:
            w = (w & ~0xFFFFFFFF if r[2] == "3" else w & ~0xFFFFFF) | resolved[r[3]]
        check(f"{w:012x}" == want, f"resolved {r} != coordinator {want}")
    bad = os.path.join(a.work, "bad.kernel.tsv")
    for line in ("0\tjump\t-\t-\t-\t-\t00000000\t0\t-\t-\tnon-delayed",
                 "0\tdm_load\t16\t-\t-\t7\t0\t0\t-\t-\tR16",
                 "0\tcall\t-\t-\t-\t-\t0\t1\t-\t-\tcall",
                 "0\tjump\t-\t-\t-\t-\t01000000\t1\t-\t-\taddr 2^24"):
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("idx\top\trn\trx\try\tireg\timm\tdelayed\treloc\tsymbol\tsource\n" + line + "\n")
        r = subprocess.run([a.encode, bad], capture_output=True)
        check(r.returncode == 1, f"encoder CLI accepted {line!r}")


# ------------------------------------------------------------------ writer
def t_writer_build(a):
    dsp, facts = build(a)
    check(facts["sha256"] == EXPECTED_SHA256, f"module sha256 {facts['sha256']}")
    check(facts["seg_sync"] == EXPECTED_SYNC, "seg_sync words")
    check(facts["syncCycles"] == 6 and facts["numIn"] == 2 and facts["numSyncOut"] == 1, "descriptor")
    check(facts["imports"] == ["input0", "input1", "ret_sync"], f"imports {facts['imports']}")
    check(read_bytes(dsp)[:2] == b"\x1c\x52", "magic is not plain 0x521c")


def t_writer_deterministic(a):
    h1 = hashlib.sha256(read_bytes(build(a)[0])).hexdigest()
    os.environ["TZ"] = "Pacific/Kiritimati"
    os.environ["SOURCE_DATE_EPOCH"] = "1234567890"
    h2 = hashlib.sha256(read_bytes(build(a)[0])).hexdigest()
    check(h1 == h2 == EXPECTED_SHA256, f"non-deterministic or changed output {h1} {h2}")


def t_writer_inspector(a):
    dsp, _ = build(a)
    r = subprocess.run([sys.executable, "-I", os.path.join(a.root, "tools/module-inspector/modinspect.py"), dsp],
                       capture_output=True, text=True, check=True)
    rep = json.loads(r.stdout)
    coff = rep["coff"]
    check(rep["errors"] == [] and coff is not None and coff["errors"] == [], "inspector errors")
    check([m["label"] for m in rep["magic"]] == ["adi21k-coff-plain"], "inspector magic label")
    check("protection" not in rep, "inspector flagged protection")
    check(coff["checks"] == {"headers_end_at_first_section": True, "strtab_ends_at_eof": True}, "layout checks")
    h = coff["header"]
    check((h["magic"], h["nscns"], h["opthdr"], h["flags"], h["timdat"], h["nsyms"]) ==
          ("0x521c", 4, 16, "0x0000", 0, 5), f"header {h}")
    secs = {s["name"]: s for s in coff["sections"]}
    check(list(secs) == ["seg_sync", "seg_mod", "seg_desc", "seg_name"], "section order")
    check(secs["seg_sync"]["space"] == "PM" and secs["seg_sync"]["words"] == 5 and
          secs["seg_sync"]["reloc_types"] == {"2": 1, "3": 3}, "seg_sync section")
    check(secs["seg_mod"]["space"] == "DM" and secs["seg_mod"]["words"] == 9 and
          secs["seg_mod"]["reloc_types"] == {"4": 3}, "seg_mod section")
    check(secs["seg_desc"]["words"] == 15 and secs["seg_name"]["words"] == 75, "desc/name sizes")
    check(all(s["size_multiple_of_word"] and s["paddr"] == 0 and s["vaddr"] == 0 for s in secs.values()), "sizes")
    check(coff["symbols"]["undefined"] == 3, "undefined symbol count")
    texts = {s["text"] for s in rep["strided_strings"]["items"]}
    check("SHARC Lab gain 1.31 (original)" in texts, "long name not visible as strided string")


def t_writer_reader(a):
    dsp, facts = build(a)
    f, errs = read_module.read(dsp)
    check(errs == [], f"reader errors {errs}")
    check(f.get("sha256") == facts["sha256"], "reader sha")
    check(f.get("names") == ["LabGain", "SHARC Lab gain 1.31 (original)", "In", "Input", "Vol", "Volume 1.31",
                             "Out", "Output"], f"names {f.get('names')}")
    check(f.get("pads") == [{"type": "0x00008001", "min": "0x80000000", "max": "0x7fffffff"},
                            {"type": "0x00008001", "min": "0x00000000", "max": "0x7fffffff"},
                            {"type": "0x00008001", "min": "0x80000000", "max": "0x7fffffff"}], "pads")
    check((f.get("numIn"), f.get("numAsyncOut"), f.get("numSyncOut"), f.get("syncCycles"), f.get("asyncCycles"),
           f.get("flags")) == (2, 0, 1, 6, 0, 0), "descriptor words")
    check(f.get("seg_sync") == EXPECTED_SYNC and f.get("seg_mod_words") == 9, "code/struct")


def t_writer_negative(a):
    secs, syms = parts(a)
    cases = {
        "reloc type 5": lambda s, y: s[0].relocs.append(C.Reloc(0, "input0", 5)),
        "type 4 in PM": lambda s, y: s[0].relocs.append(C.Reloc(0, "input0", 4)),
        "type 3 in DM": lambda s, y: s[1].relocs.append(C.Reloc(0, "input0", 3)),
        "unknown symbol": lambda s, y: s[0].relocs.append(C.Reloc(0, "nosuch", 3)),
        "reloc outside": lambda s, y: s[0].relocs.append(C.Reloc(5, "input0", 3)),
        "PM word > 48 bits": lambda s, y: s[0].words.append(1 << 48),
        "DM value > 32 bits": lambda s, y: s[2].words.append(1 << 32),
        "duplicate symbol": lambda s, y: y.append(C.Symbol("input0")),
        "duplicate section": lambda s, y: s.append(C.Section("seg_mod", "DM", [0])),
        "long section name": lambda s, y: s.append(C.Section("seg_toolong", "DM", [0])),
    }
    for what, mut in cases.items():
        s2, y2 = copy.deepcopy(secs), copy.deepcopy(syms)
        mut(s2, y2)
        try:
            C.build(s2, y2)
            check(False, f"writer accepted: {what}")
        except C.WriterError:
            pass
    good = read_bytes(build(a)[0])

    def reader_rejects(name, data, what):
        p = os.path.join(a.work, name)
        write_bytes(p, data)
        _, errs = read_module.read(p)
        check(errs != [], f"reader accepted: {what}")

    reader_rejects("trunc.dsp", good[:300], "truncated file")
    reader_rejects("sc.dsp", b"SC" + good[2:], "scrambled magic")
    reader_rejects("tail.dsp", good + b"\0", "bytes after string table")
    s2 = copy.deepcopy(secs)
    s2[2].words[3] = 4
    reader_rejects("cyc.dsp", C.build(s2, syms), "syncCycles below seg_sync length")
    s2 = copy.deepcopy(secs)
    s2[0].relocs = [r for r in s2[0].relocs if r.symbol != "ret_sync"]
    reader_rejects("noexit.dsp", C.build(s2, syms), "missing ret_sync relocation")
    s2 = copy.deepcopy(secs)
    s2[0].words[0] = 0xA00000000000       # DM(0, I0): not the I7 sync form
    reader_rejects("noi7.dsp", C.build(s2, syms), "type-3 site not via I7")
    s2, y2 = copy.deepcopy(secs), copy.deepcopy(syms)
    y2.append(C.Symbol("os_sendmsgPX2"))
    s2[0].relocs.append(C.Reloc(3, "os_sendmsgPX2", 3))
    reader_rejects("imp.dsp", C.build(s2, y2), "import beyond inputN/ret_sync")


def t_writer_no_scrambled(a):
    src = ""
    for f in ("coff21k.py", "write_module.py"):
        with open(os.path.join(MOD, "writer", f), encoding="utf-8") as fh:
            src += fh.read()
    for bad in ("0x4353", "0x4758", "keystream", "descrambl(", "b\"SC\"", "b\"XG\"", "key_off"):
        check(bad not in src, f"writer source contains {bad!r}")
    check(C.MAGIC_PLAIN == 0x521C and "magic" not in C.build.__code__.co_varnames, "magic must not be a parameter")
    check(read_bytes(build(a)[0])[:2] == b"\x1c\x52", "magic")


# ------------------------------------------------------------------ cycles
def t_cycles_model(a):
    rows = write_module.read_encoded(encode(a))
    m = cycle_model.model(rows)
    check(m["instructions"] == 5 and m["kernel_cycles_doc"] == 5, "5 single-cycle instructions")
    check(m["sync_cycles"] == 6, "syncCycles = 5 + 1 entry margin")
    check(m["budget_cycles"] == 937 and m["raw_cycles_per_sample"] == 1250, "A-2 budget at 48 kHz")
    check(abs(m["budget_fraction"] - 6 / 937) < 1e-12, "fraction")
    check([p["delay_slot"] for p in m["per_instruction"]] == [False, False, False, True, True], "delay slots")
    check(cycle_model.model(rows, entry_margin=0)["sync_cycles"] == 5, "convention value without margin")


def t_cycles_clock(a):
    rows = write_module.read_encoded(encode(a))
    for hz, budget in ((40e6, 625), (60e6, 937), (66e6, 1031)):   # ASSUMPTIONS A-2 table
        m = cycle_model.model(rows, clock_hz=hz)
        check(m["budget_cycles"] == budget, f"{hz} Hz -> {m['budget_cycles']}")
        check(m["sync_cycles"] == 6, "syncCycles independent of clock")
    m = cycle_model.model(rows, rate_hz=44100)
    check(m["budget_cycles"] == 1020, f"44.1 kHz budget {m['budget_cycles']}")


def t_cycles_reject(a):
    rows = write_module.read_encoded(encode(a))
    bad = [
        [dict(r) for r in rows] + [{"op": "mul_f32"}],                     # jump no longer third from last
        [dict(r) for r in rows if r["op"] != "jump"],                      # no exit
        [dict(r, op="call") if r["op"] == "jump" else dict(r) for r in rows],
        [],
    ]
    for b in bad:
        try:
            cycle_model.model(b)
            check(False, f"model accepted {[r.get('op') for r in b]}")
        except cycle_model.ModelError:
            pass
    for kw in ({"clock_hz": 0}, {"reserve": 1.0}, {"entry_margin": -1}):
        try:
            cycle_model.model(rows, **kw)
            check(False, f"model accepted {kw}")
        except cycle_model.ModelError:
            pass
    check(cycle_model.check_placement([0x8200], [0xC514, 0xC0A4]) == [], "placement in blocks")
    check(len(cycle_model.check_placement([0xC000], [0x20000, 0x9000])) == 3, "placement violations")


# ------------------------------------------------------------------ loader
def t_loader_reimpl(a):
    dsp, _ = build(a)
    rep = reimpl_check.check(dsp, connect=True)
    check(rep["placement"] == {"seg_mod": 0xC520, "seg_sync": 0x8200}, f"placement {rep['placement']}")
    check(rep["seg_sync_relocated"] == ["ae000000c514", "ae010000c514", "063e04008192", "013e00179201",
                                        "af020000c525"], "relocated code (unconnected -> _null, Out -> own word)")
    check(rep["seg_mod_relocated"][2] == "00008200" and rep["seg_mod_relocated"][7:] == ["0000c514"] * 2,
          "seg_mod fnSync / input words")
    check(rep["activation_ops"] == [["patch", ["0x8202"], "0x8192"], ["set", "0xc406", "0x8200"]], "activation")
    check(rep["seg_sync_connected"] == ["ae000000c529", "ae010000c52b", "063e04008192", "013e00179201",
                                        "af020000c0a4"], "connected code")
    pm = [int(x, 16) for x in rep["pm_addrs"]]
    for key in ("dm_addrs", "dm_addrs_connected"):
        dm = [int(x, 16) for x in rep[key]]
        check(cycle_model.check_placement(pm, dm) == [], f"cycle-model placement precondition ({key})")


def t_loader_reimpl_negative(a):
    secs, syms = parts(a)

    def rejects(name, s, y, what, **kw):
        p = write_variant(a, name, s, y, **kw)
        try:
            reimpl_check.check(p)
            check(False, f"loader reimplementation accepted: {what}")
        except reimpl_check.LoaderReject:
            pass

    rejects("nodesc.dsp", [s for s in secs if s.name != "seg_desc"], syms, "no seg_desc")
    rejects("mod2.dsp", secs + [C.Section("seg_mod2", "DM", [0])], syms, "seg_mod2 present")
    s2, y2 = copy.deepcopy(secs), copy.deepcopy(syms) + [C.Symbol("libfunc")]
    s2[0].relocs.append(C.Reloc(3, "libfunc", 3))
    rejects("lib.dsp", s2, y2, "import needing a .ol library")
    s2, y2 = copy.deepcopy(secs), copy.deepcopy(syms) + [C.Symbol("input5")]
    s2[0].relocs.append(C.Reloc(3, "input5", 3))
    rejects("in5.dsp", s2, y2, "input5 with numIn 2")
    s2 = copy.deepcopy(secs)
    s2[0].relocs = [r for r in s2[0].relocs if r.symbol != "ret_sync"]
    rejects("noexit.dsp", s2, syms, "no ret_sync site")
    s2, y2 = copy.deepcopy(secs), copy.deepcopy(syms)
    y2[0] = C.Symbol("input0", 0, None, C.C_EXT, absolute=True)
    rejects("abs.dsp", s2, y2, "absolute symbol relocation")
    good = read_bytes(build(a)[0])
    variants = {"sc.dsp": b"SC" + good[2:]}
    data = bytearray(good)                       # relocation type 7 written raw (the writer refuses it)
    relptr = int.from_bytes(data[20 + 16 + 24:20 + 16 + 28], "little")      # seg_sync relptr
    data[relptr + 8:relptr + 10] = (7).to_bytes(2, "little")
    variants["t7.dsp"] = bytes(data)
    for name, blob in variants.items():
        p = os.path.join(a.work, name)
        write_bytes(p, blob)
        try:
            reimpl_check.check(p)
            check(False, f"{name} accepted")
        except reimpl_check.LoaderReject:
            pass


def _harness(a, args):
    cmd = [sys.executable, "-I", os.path.join(MOD, "loader", "upstream_harness.py"), f"--sndpulsar={a.sndpulsar}",
           f"--pin={a.pin}"]
    return subprocess.run(cmd + args, capture_output=True, text=True)


def t_loader_upstream(a):
    dsp, _ = build(a)
    r = _harness(a, ["link", dsp, os.path.join(a.work, "up")])
    if r.returncode == 77:
        print(r.stderr.strip())
        return 77
    with open(os.path.join(a.work, "report.json"), "w", encoding="utf-8") as fh:
        fh.write(r.stdout)
    print(r.stdout[-2500:])
    check(r.returncode == 0, f"upstream harness rc {r.returncode}: {r.stderr[-800:]}")
    if r.returncode == 0:
        rep = json.loads(r.stdout)
        check(rep["agrees_with_reimplementation"] and rep["branch_targets_checked"] == 1, "upstream agreement")
    return 0


def t_encoder_sharc_dis(a):
    r = _harness(a, ["sweep", a.encode, os.path.join(a.work, "sw")])
    if r.returncode == 77:
        print(r.stderr.strip())
        return 77
    print(r.stdout)
    check(r.returncode == 0, f"sharc_dis sweep rc {r.returncode}: {r.stderr[-800:]}")
    return 0


def t_loader_exec(a):
    """Relocated + connected seg_sync executed in the lab machine for I7 = 0, 1."""
    dsp, _ = build(a)
    rep = reimpl_check.check(dsp, connect=True)
    words = rep["seg_sync_connected"]
    base = rep["placement"]["seg_sync"]
    c = rep["connect"]
    in0, in1, out = int(c["input0"], 16), int(c["input1"], 16), int(c["out_slot"], 16)
    vectors = [(0x40000000, 0x40000000, 0x20000000), (0x7FFFFFFF, 0x00000000, 0x00000000),
               (0xC0000000, 0x40000000, 0xE0000000)]
    for i7 in (0, 1):
        for x, g, want in vectors:
            spec = [f"pm {base + k:x} {w}" for k, w in enumerate(words)]
            spec += [f"dm {in0 + i7:x} {x:x}", f"dm {in1 + i7:x} {g:x}", f"wr {out + i7:x}", f"i7 {i7}", "stop 8192"]
            r = subprocess.run([a.exec, "spec"], input="\n".join(spec) + "\n", capture_output=True, text=True,
                               check=True)
            lines = r.stdout.splitlines()
            res = dict(ln.split(" ", 1) for ln in lines if not ln.startswith("dm "))
            dm = {int(p.split()[1], 16): int(p.split()[2], 16) for p in lines if p.startswith("dm ")}
            check(res.get("error") == "ok" and res.get("steps") == "5", f"I7={i7} run {res}")
            check(dm.get(out + i7) == want, f"I7={i7} x={x:#x} g={g:#x}: out {dm.get(out + i7)} want {want:#x}")
            check(dm.get(out + (1 - i7)) is None, "other half of the output pair touched")


# ------------------------------------------------------------------ no-op module (TRIAL-NOOP.md)
def t_noop_build(a):
    dsp, f = build(a, "noop")
    h2 = hashlib.sha256(read_bytes(build(a, "noop")[0])).hexdigest()
    check(f["sha256"] == h2 == NOOP_SHA256, f"no-op sha256 {f['sha256']} / {h2}")
    check(f["size"] == 509 and f["seg_sync"] == NOOP_SYNC, "size / code")
    check((f["numIn"], f["numAsyncOut"], f["numSyncOut"], f["syncCycles"], f["asyncCycles"], f["flags"]) ==
          (0, 0, 0, 3, 0, 0), "descriptor")
    check(f["imports"] == ["ret_sync"], f"imports {f['imports']}")
    check(f["sections"]["seg_mod"] == {"space": "DM", "words": 6, "nreloc": 1}, "seg_mod")
    # writer refuses a listing that is not exactly the exit jump
    rows = write_module.read_encoded(encode(a, KERNEL))
    try:
        write_module.noop_rows(rows)
        check(False, "noop_rows accepted the gain listing")
    except C.WriterError:
        pass


def t_noop_nop_literal(a):
    """NOP literal vs asm21k (D-018) and vs the TR Type 21 layout."""
    check(write_module.NOP_WORD == 0, "NOP literal")
    tr = (0b000 << 45) | (0b00000 << 40) | (0 << 39)                 # TR p. A-77, blank bits 0
    check(tr == write_module.NOP_WORD, "TR Type 21 layout")
    path = os.path.join(a.root, "research/g21k/fixtures/asm21k_words.tsv")
    if not os.path.exists(path):
        print("SKIP: asm21k fixture absent")
        return 77
    with open(path, encoding="utf-8") as fh:
        nops = [ln.rstrip("\n").split("\t") for ln in fh if ln.split("\t")[2:3] == ["NOP;"]]
    check(len(nops) >= 1 and all(int(r[3], 16) == write_module.NOP_WORD for r in nops),
          f"asm21k NOP rows {[r[3] for r in nops]}")
    print(f"asm21k NOP rows agreeing: {len(nops)}")
    return 0


def t_noop_inspector(a):
    dsp, _ = build(a, "noop")
    r = subprocess.run([sys.executable, "-I", os.path.join(a.root, "tools/module-inspector/modinspect.py"), dsp],
                       capture_output=True, text=True, check=True)
    rep = json.loads(r.stdout)
    coff = rep["coff"]
    check(rep["errors"] == [] and coff["errors"] == [], "inspector errors")
    check(coff["checks"] == {"headers_end_at_first_section": True, "strtab_ends_at_eof": True}, "layout checks")
    check((coff["header"]["magic"], coff["header"]["nscns"], coff["header"]["nsyms"], coff["header"]["flags"]) ==
          ("0x521c", 4, 2, "0x0000"), f"header {coff['header']}")
    secs = {s["name"]: s for s in coff["sections"]}
    check(secs["seg_sync"]["words"] == 3 and secs["seg_sync"]["reloc_types"] == {"2": 1}, "seg_sync")
    check(secs["seg_mod"]["words"] == 6 and secs["seg_desc"]["words"] == 6, "seg_mod/seg_desc")
    check(coff["symbols"]["undefined"] == 1, "one import")


def t_noop_reader(a):
    dsp, _ = build(a, "noop")
    f, errs = read_module.read(dsp)
    check(errs == [], f"reader errors {errs}")
    check(f.get("names") == ["LabNoop", "SHARC Lab no-op (original)"] and f.get("seg_sync") == NOOP_SYNC, "facts")
    check(f.get("syncCycles") == 3 and f.get("pads") == [], "descriptor")


def t_noop_cycles(a):
    rows = write_module.noop_rows(write_module.read_encoded(encode(a, NOOP_KERNEL)))
    m = cycle_model.model(rows)
    check(m["kernel_cycles_doc"] == 3 and m["sync_cycles"] == 3, "3 cycles, no DAG access so no entry margin")
    check(abs(m["budget_fraction"] - 3 / 937) < 1e-12, "fraction")


def t_noop_reimpl(a):
    dsp, _ = build(a, "noop")
    rep = reimpl_check.check(dsp)
    check(rep["placement"] == {"seg_mod": 0xC520, "seg_sync": 0x8200}, "placement")
    check(rep["seg_sync_relocated"] == ["063e04008192", "000000000000", "000000000000"], "relocated code")
    check(rep["seg_mod_relocated"] == ["00000000", "00000000", "00008200", "00000000", "00000000", "00000000"],
          "seg_mod")
    check(rep["activation_ops"] == [["patch", ["0x8200"], "0x8192"], ["set", "0xc406", "0x8200"]], "activation")
    check(rep["dm_addrs"] == [], "no data access")


def t_noop_upstream(a):
    dsp, _ = build(a, "noop")
    r = _harness(a, ["link", dsp, os.path.join(a.work, "up")])
    if r.returncode == 77:
        print(r.stderr.strip())
        return 77
    with open(os.path.join(a.work, "report.json"), "w", encoding="utf-8") as fh:
        fh.write(r.stdout)
    print(r.stdout[-2500:])
    check(r.returncode == 0, f"upstream harness rc {r.returncode}: {r.stderr[-800:]}")
    if r.returncode == 0:
        rep = json.loads(r.stdout)
        check(rep["agrees_with_reimplementation"] and rep["branch_targets_checked"] == 1, "agreement")
        check(rep["sharc_dis_loaded"] == ["JUMP 0x08192 (DB)", "NOP", "NOP"], f"sharc_dis {rep['sharc_dis_loaded']}")
        check(rep["unload_ops"] == ["DSP1 SetValue   0xC406 = 0x00008192  _firstsync -> ret_sync"], "unload ops")
    return 0


def _rack(a, kind):
    """Fork pin only: labgain/labnoop through Rack(board=PULSAR2) on DSP 3 (upstream_harness.py rack)."""
    dsp, _ = build(a, kind)
    r = _harness(a, ["rack", dsp, os.path.join(a.work, "rack")])
    if r.returncode == 77:
        print(r.stderr.strip())
        return 77
    with open(os.path.join(a.work, "report.json"), "w", encoding="utf-8") as fh:
        fh.write(r.stdout)
    print(r.stdout[-2500:])
    check(r.returncode == 0, f"rack harness rc {r.returncode}: {r.stderr[-800:]}")
    if r.returncode == 0:
        rep = json.loads(r.stdout)
        check(rep["agrees_with_reimplementation"] and rep["heap"]["after_unload"] == rep["heap"]["before"], "rack")
        check(rep["unload_ops"] == ["DSP3 SetValue   0xC406 = 0x00008192  _firstsync -> ret_sync"], "unload ops")
    return 0


def t_loader_rack(a):
    return _rack(a, "gain")


def t_noop_rack(a):
    return _rack(a, "noop")


def t_noop_exec(a):
    dsp, _ = build(a, "noop")
    rep = reimpl_check.check(dsp)
    base = rep["placement"]["seg_sync"]
    spec = [f"pm {base + k:x} {w}" for k, w in enumerate(rep["seg_sync_relocated"])] + ["stop 8192", "nop_literal"]
    r = subprocess.run([a.exec, "spec"], input="\n".join(spec) + "\n", capture_output=True, text=True, check=True)
    res = dict(ln.split(" ", 1) for ln in r.stdout.splitlines())
    # pure lab_machine: the jump runs, the first NOP is outside contract v0.2
    check(res.get("pure_error") == "unsupported" and res.get("pure_steps") == "1" and res.get("pure_pc") == "8201",
          f"pure lab_machine {res}")
    check(res.get("error") == "ok" and res.get("steps") == "3" and res.get("pc") == "8192",
          f"with NOP literal {res}")
    check(not any(k == "dm" for k in res), "no DM touched")


CASES = {
    "cli": t_cli, "writer.build": t_writer_build, "writer.deterministic": t_writer_deterministic,
    "writer.inspector": t_writer_inspector, "writer.reader": t_writer_reader, "writer.negative": t_writer_negative,
    "writer.no_scrambled": t_writer_no_scrambled, "cycles.model": t_cycles_model, "cycles.clock": t_cycles_clock,
    "cycles.reject": t_cycles_reject, "loader.reimpl": t_loader_reimpl,
    "loader.reimpl_negative": t_loader_reimpl_negative, "loader.upstream": t_loader_upstream,
    "encoder.sharc_dis": t_encoder_sharc_dis, "loader.exec": t_loader_exec,
    "noop.build": t_noop_build, "noop.nop_literal": t_noop_nop_literal, "noop.inspector": t_noop_inspector,
    "noop.reader": t_noop_reader, "noop.cycles": t_noop_cycles, "noop.reimpl": t_noop_reimpl,
    "noop.upstream": t_noop_upstream, "noop.exec": t_noop_exec,
    "loader.rack": t_loader_rack, "noop.rack": t_noop_rack,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=sorted(CASES))
    ap.add_argument("--encode", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--root", default=os.path.dirname(MOD))
    ap.add_argument("--sndpulsar", default="")
    ap.add_argument("--pin", default="", help="upstream pin to require (ff06f21, 6a1f116, f13e583); empty: detect")
    ap.add_argument("--exec", default="")
    a = ap.parse_args()
    shutil.rmtree(a.work, ignore_errors=True)
    os.makedirs(a.work)
    rc = CASES[a.case](a) or 0
    if rc == 77:
        return 77
    print(f"{a.case}: {'FAIL' if FAILS else 'ok'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
