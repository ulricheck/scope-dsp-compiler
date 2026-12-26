#!/usr/bin/env python3
"""Run the upstream snd-pulsar loader's host-only link logic against our module.

The upstream code (faghy snd-pulsar @ ff06f21, GPL-2.0-or-later; sharc_dis.py
BSD-3-Clause) is NOT copied into SHARC Lab. This harness imports it at run
time from a separate, read-only checkout outside every lab checkout (D-010),
pinned by the sha256 of each file used. This file itself contains no upstream
code; if it is ever distributed together with the upstream files, the GPL-2.0
obligations of those files apply to the combination (record this first).

Safety: upstream `pulsar_modules` never touches hardware by design (its module
docstring, pulsar_modules.py:7-12): every operation returns a list of ops.
This harness additionally
  * replaces `sc_decode.load` by a plain-only loader that refuses any magic
    other than 0x521c and calls only the upstream COFF parser (CoffObject);
    the descrambler is replaced by a function that raises, so it cannot run;
  * installs a Python audit hook (before importing upstream) that aborts on any
    socket, subprocess, ctypes/dlopen, mmap, or open() of /dev, /sys, /proc
    or /run paths;
  * never calls `execute()`, `pulsar_loader` or a Board/SimBar.
The OS image is a synthetic stub built by our own writer (loader/os_stub.py).

Modes:
  link MODULE.dsp       load + connect + unload; compares with reimpl_check.py
  disasm WORDS...       sharc_dis text for 48-bit words (one per line)
  sweep                 encoder words vs sharc_dis text (external disassembler)
Exit: 0 ok, 1 mismatch, 77 upstream checkout absent or not the pinned files.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess  # noqa: F401  (imported before the audit hook so the hook can veto its use)
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PINNED = {
    "tools/pulsar_modules.py": "475481b7b91b1df9f63d4e2b9c58e5a53928e36c26de3d4ce41c5f9c41c45ec1",
    "tools/sc_decode.py": "de105941b2ee5105d59c0b99fa7ba250ad62691e06d500e8c4d99cee70f76102",
    "tools/sharc_dis.py": "777bffa4854e70799eb4b1c4dc1d27499ec9341d78bba7df5e2768d60df27d33",
}
SKIP = 77
FORBIDDEN_PREFIXES = ("/dev", "/sys", "/proc", "/run")


def verify_checkout(root: str) -> str | None:
    if not root or not os.path.isdir(root):
        return "LAB_SNDPULSAR_DIR not set or not a directory"
    for rel, want in PINNED.items():
        p = os.path.join(root, rel)
        try:
            with open(p, "rb") as fh:
                got = hashlib.sha256(fh.read()).hexdigest()
        except OSError:
            return f"missing {rel}"
        if got != want:
            return f"{rel} sha256 {got[:12]} is not the pinned ff06f21 file"
    return None


def install_guard():
    def hook(event, args):
        if event.startswith(("socket.", "subprocess.", "os.system", "os.exec", "os.spawn", "os.posix_spawn",
                             "ctypes.", "mmap.")):
            raise RuntimeError(f"offline harness: blocked {event}")
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            p = os.fsdecode(args[0])
            if os.path.isabs(p) and p.startswith(FORBIDDEN_PREFIXES):
                raise RuntimeError(f"offline harness: blocked open of {p}")
    sys.addaudithook(hook)


def import_upstream(root: str):
    tools = os.path.join(root, "tools")
    sys.path.insert(0, tools)
    import sc_decode  # type: ignore

    def refuse(*_a, **_k):
        raise RuntimeError("descrambling is out of scope and disabled in this harness")

    def plain_load(path):
        with open(path, "rb") as fh:
            data = fh.read()
        if len(data) < 2 or int.from_bytes(data[:2], "little") != 0x521C:
            raise RuntimeError("harness accepts the plain 0x521c form only")
        return sc_decode.CoffObject(data, 0, None), data

    sc_decode.descramble = refuse
    sc_decode.keystream_byte = refuse
    sc_decode.load = plain_load
    import pulsar_modules  # type: ignore
    import sharc_dis  # type: ignore
    return sc_decode, pulsar_modules, sharc_dis


def build_os_stub(path: str):
    sys.path.insert(0, os.path.join(HERE, "..", "writer"))
    import coff21k as C
    import os_stub as S
    pm_base, pm_n = S.OS_PM_RESERVED
    dm_base, dm_n = S.OS_DM_RESERVED
    secs = [C.Section("os_pm", "PM", [0] * pm_n, vaddr=pm_base), C.Section("os_dm", "DM", [0] * dm_n, vaddr=dm_base)]
    syms = [C.Symbol(n, a, "os_pm" if sp == "PM" else "os_dm", C.C_EXT) for n, (sp, a) in S.OS_SYMBOLS.items()]
    with open(path, "wb") as fh:
        fh.write(C.build(secs, syms, flags=0x0003))


def apply_patches(code_addr: int, words: list[int], ops) -> list[int]:
    out = list(words)
    for op in ops:
        if op[0] == "patch":
            for a in op[2]:
                k = a - code_addr
                if 0 <= k < len(out):
                    out[k] = (out[k] & ~0xFFFF) | (op[3] & 0xFFFF)   # sysmsg 6: low 16 bits (module_loading §2)
    return out


def mode_link(root: str, module: str, work: str) -> int:
    sys.path.insert(0, HERE)
    import reimpl_check
    import os_stub as S
    _, pm, dis = import_upstream(root)
    os.makedirs(work, exist_ok=True)
    stub = os.path.join(work, "os_stub.21k")
    build_os_stub(stub)
    empty = tempfile.mkdtemp(prefix="nolib_", dir=work)       # no .ol libraries on this DSP
    d = pm.PlutoDsp(stub, S.DSP_INDEX, dsp_dir=empty)
    pm_before, dm_before = d.pm.blocks(), d.dm.blocks()
    mod, ops = d.load(module)
    wired = mod.cls.numIn >= 2 and mod.cls.numSyncOut >= 1      # gain module; the no-op module has no pads
    ref = reimpl_check.check(module, connect=wired)
    fails = []

    def expect(cond, msg):
        if not cond:
            fails.append(msg)

    code = [o for o in ops if o[0] == "code"]
    data = [o for o in ops if o[0] == "data"]
    expect(len(code) == 1 and len(data) == 1, f"expected one code and one data upload, got {[o[0] for o in ops]}")
    sync_addr, sync_bytes = code[0][2], code[0][3]
    words = [int.from_bytes(sync_bytes[i:i + 6], "big") for i in range(0, len(sync_bytes), 6)]
    expect(sync_addr == ref["placement"]["seg_sync"], "seg_sync placement differs from reimplementation")
    expect(data[0][2] == ref["placement"]["seg_mod"], "seg_mod placement differs from reimplementation")
    expect([f"{w:012x}" for w in words] == ref["seg_sync_relocated"], "relocated seg_sync differs")
    expect([f"{v:08x}" for v in data[0][3]] == ref["seg_mod_relocated"], "relocated seg_mod differs")
    patches = [o for o in ops if o[0] == "patch"]
    sets = [o for o in ops if o[0] == "set"]
    expect(not [o for o in ops if o[0] == "sysmsg"], "unexpected sysmsg (no init/async code expected)")
    expect(len(patches) == 1 and [f"0x{a:04x}" for a in patches[0][2]] == ref["activation_ops"][0][1]
           and f"0x{patches[0][3]:x}" == ref["activation_ops"][0][2], "exit patch differs")
    expect(len(sets) == 1 and f"0x{sets[0][2]:x}" == ref["activation_ops"][1][1]
           and f"0x{sets[0][3]:x}" == ref["activation_ops"][1][2], "_firstsync SetValue differs")
    nbr, bad = pm.check_code(d, ops)
    expect(nbr == 1 and not bad, f"check_code: {nbr} branch targets, bad {bad}")
    text_loaded = [dis.decode(sync_addr + i, w).text for i, w in enumerate(words)]
    cops, text_connected, s0, s1 = [], [], None, None
    if wired:
        # connect: two host value slots (sync pads -> 2 words, pulsar_modules.py:796) and a sync-out slot
        s0, s1 = d.dm.alloc(2), d.dm.alloc(2)
        cops = d.link_input(mod, 0, s0) + d.link_input(mod, 1, s1)
        slot, sops = d.alloc_sync_output(mod, 0)
        cops += sops
        connected = apply_patches(sync_addr, words, ops + cops)
        expect({"input0": f"0x{s0:x}", "input1": f"0x{s1:x}", "out_slot": f"0x{slot:x}"} == ref["connect"],
               "connection addresses differ")
        expect([f"{w:012x}" for w in connected] == ref["seg_sync_connected"], "connected seg_sync differs")
        text_connected = [dis.decode(sync_addr + i, w).text for i, w in enumerate(connected)]
    # unload: chain restored, heaps back to baseline once our value slots are freed
    uops = d.unload(mod)
    for v in (s0, s1):
        if v is not None:
            d.dm.free(v)
    expect(any(o[0] == "set" and o[2] == S.OS_SYMBOLS["_firstsync"][1] and o[3] == S.OS_SYMBOLS["ret_sync"][1]
               for o in uops), "unload does not restore _firstsync -> ret_sync")
    expect(d.pm.blocks() == pm_before and d.dm.blocks() == dm_before, "heaps not back to baseline after unload")
    rep = {
        "schema": "lab.module.upstream_link.v1",
        "upstream": "faghy snd-pulsar ff06f21 (pinned by file sha256)",
        "module": os.path.basename(module),
        "ops": pm.format_ops(ops).splitlines(),
        "pm_heap_after_unload": d.pm.blocks(),
        "dm_heap_after_unload": d.dm.blocks(),
        "connect_ops": pm.format_ops(cops).splitlines(),
        "unload_ops": pm.format_ops(uops).splitlines(),
        "sharc_dis_loaded": text_loaded,
        "sharc_dis_connected": text_connected,
        "branch_targets_checked": nbr,
        "agrees_with_reimplementation": not fails,
        "failures": fails,
    }
    json.dump(rep, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 1 if fails else 0


def mode_sweep(root: str, encode_cli: str, work: str) -> int:
    """External disassembler check of encoder output (sharc_dis = Python port of MAME's tables)."""
    # Generate the kernel listings first: the audit hook (installed later) forbids subprocesses.
    os.makedirs(work, exist_ok=True)
    rows = []
    for op in ("mul_f32", "mul_ssfr"):
        for n in range(16):
            for x in range(16):
                for y in range(16):
                    rows.append((op, n, x, y, "-", "-", 0))
    imms = [0, 1, 0x80, 0xFF, 0x100, 0xC100, 0xC104, 0xFFFF, 0x10000, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF]
    for op in ("dm_load", "dm_store"):
        for n in range(16):
            for i in range(8):
                for imm in imms:
                    rows.append((op, n, "-", "-", i, f"{imm:08x}", 0))
    for a in (0, 1, 0x8000, 0x8192, 0x97FF, 0xFFFF, 0x10000, 0xFFFFFF):
        rows.append(("jump", "-", "-", "-", "-", f"{a:08x}", 1))
    src = os.path.join(work, "sweep.kernel.tsv")
    with open(src, "w", encoding="utf-8") as fh:
        fh.write("idx\top\trn\trx\try\tireg\timm\tdelayed\treloc\tsymbol\tsource\n")
        for k, (op, n, x, y, i, imm, dl) in enumerate(rows):
            fh.write(f"{k}\t{op}\t{n}\t{x}\t{y}\t{i}\t{imm}\t{dl}\t-\t-\t-\n")
    import subprocess as sp
    out = sp.run([encode_cli, src], check=True, capture_output=True, text=True).stdout.splitlines()[1:]
    install_guard()
    _, _, dis = import_upstream(root)
    fails, agree = [], 0
    for (op, n, x, y, i, imm, _), line in zip(rows, out, strict=True):
        w = int(line.split("\t")[1], 16)
        t = dis.decode(0, w).text.strip()
        if op == "mul_f32":
            ok = t == f"F{n} = F{x} * F{y}"
        elif op == "mul_ssfr":
            ok = t == f"R{n} = R{x} * R{y} (SSF)"         # sharc_dis does not print the R bit (ENCODER.md §4)
        elif op in ("dm_load", "dm_store"):
            m = re.fullmatch(r"(?:R(\d+) = )?DM\((0x[0-9A-F]+|\d+|[A-Z_0-9]+),I(\d)\)(?: = R(\d+))?", t)
            ok = bool(m)
            if ok:
                reg = m.group(1) if op == "dm_load" else m.group(4)
                try:
                    val = int(m.group(2), 0)
                except ValueError:
                    val = None                                 # IOP register name printed for small addresses
                ok = reg == str(n) and int(m.group(3)) == i and (val is None and int(imm, 16) < 0x100
                                                                   or val == int(imm, 16))
        else:
            ok = t == f"JUMP 0x{int(imm, 16):05X} (DB)"
        if ok:
            agree += 1
        elif len(fails) < 10:
            fails.append(f"{op} {n} {x} {y} {i} {imm}: {line.split()[1]} -> {t!r}")
    print(json.dumps({"sharc_dis_agreements": agree, "total": len(rows), "failures": fails}, indent=1))
    return 0 if agree == len(rows) else 1


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    root = os.environ.get("LAB_SNDPULSAR_DIR", "")
    if argv and argv[0].startswith("--sndpulsar="):
        root = argv[0].split("=", 1)[1]
        argv = argv[1:]
    why = verify_checkout(root)
    if why:
        print(f"SKIP: {why}", file=sys.stderr)
        return SKIP
    if argv[:1] == ["link"] and len(argv) == 3:
        install_guard()
        return mode_link(root, argv[1], argv[2])
    if argv[:1] == ["sweep"] and len(argv) == 3:
        return mode_sweep(root, argv[1], argv[2])
    if argv[:1] == ["disasm"]:
        install_guard()
        _, _, dis = import_upstream(root)
        for w in argv[1:]:
            print(f"{w}  {dis.decode(0, int(w, 16)).text.strip()}")
        return 0
    print("usage: upstream_harness.py [--sndpulsar=DIR] link MODULE WORK | sweep ENCODE_CLI WORK | disasm W...",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
