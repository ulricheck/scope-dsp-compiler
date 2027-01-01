#!/usr/bin/env python3
"""Run the upstream snd-pulsar loader's host-only link logic against our module.

The upstream code (faghy snd-pulsar @ ff06f21, or the owner's fork, branch
integration @ 6a1f116 = ff06f21 + 63 commits (D-032; its loader files are those of 739a2a6),
or integration @ f13e583, the module lane pin from round 7 (module/SYNC-SLOTS.md);
GPL-2.0-or-later; sharc_dis.py BSD-3-Clause) is NOT copied into SHARC Lab. This
harness imports it at run time from a separate, read-only checkout outside every
lab checkout (D-010), pinned by the sha256 of each file used. The pin is detected
from the file hashes (PINS); --pin=NAME or LAB_SNDPULSAR_PIN requires one. Only the
pinned files may be imported or opened from the checkout's tools/ directory, and no
bytecode is read from or written into the checkout. This file itself contains no upstream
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
  kmod MODULE.dsp WORK [--pm-base A] [--dm-base A] [--dsp N] [--input inputN=ADDR ...] [--shared-outputs S]
                        G4 kernel module: load vs reimpl, linked image vs reimpl link_image,
                        check_code, unload (used by module.kmod.upstream and link_image.py)
  disasm WORDS...       sharc_dis text for 48-bit words (one per line)
  sweep                 encoder words vs sharc_dis text (external disassembler)
  rack MODULE.dsp WORK  fork pin only: the studio path Rack(board=PULSAR2).load(MODULE, dsp=3),
                        set_in_pad, share_sync_output, unload, against PlutoDsp + reimpl
Exit: 0 ok, 1 mismatch, 77 upstream checkout absent or not the pinned files
(rack: also 77 on a pin without pulsar_boards).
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
# One entry per accepted upstream: every file the harness imports (also lazily), by sha256.
PINS = {
    "ff06f21": {   # faghy snd-pulsar
        "tools/pulsar_modules.py": "475481b7b91b1df9f63d4e2b9c58e5a53928e36c26de3d4ce41c5f9c41c45ec1",
        "tools/sc_decode.py": "de105941b2ee5105d59c0b99fa7ba250ad62691e06d500e8c4d99cee70f76102",
        "tools/sharc_dis.py": "777bffa4854e70799eb4b1c4dc1d27499ec9341d78bba7df5e2768d60df27d33",
    },
    "6a1f116": {   # owner's fork, branch integration (ff06f21 + 63 commits); sc_decode/sharc_dis unchanged
        "tools/pulsar_modules.py": "b9cbbd0545490adeef5ca965435652516a21f85d101bc9f2ef874b53626bfc3a",
        "tools/pulsar_boards.py": "ef8dd1e7da9aa2d87d9beb41e5e9c29f97a116e4ba7b648eeccddad0379522c6",
        "tools/sc_decode.py": "de105941b2ee5105d59c0b99fa7ba250ad62691e06d500e8c4d99cee70f76102",
        "tools/sharc_dis.py": "777bffa4854e70799eb4b1c4dc1d27499ec9341d78bba7df5e2768d60df27d33",
    },
    "f13e583": {   # owner's fork, branch integration (739a2a6 + 31 commits): sync_span, "both" op; sc_decode/sharc_dis unchanged
        "tools/pulsar_modules.py": "cc1a725e5e1f6d8b1f86a0c138c7f1e86a23ebb1964bdf93d6dc76407f036459",
        "tools/pulsar_boards.py": "7e6381eff8801a56dc1276ca011e4a09bcca9fd02845b19513d28028d97aece7",
        "tools/sc_decode.py": "de105941b2ee5105d59c0b99fa7ba250ad62691e06d500e8c4d99cee70f76102",
        "tools/sharc_dis.py": "777bffa4854e70799eb4b1c4dc1d27499ec9341d78bba7df5e2768d60df27d33",
    },
}
PIN_LABEL = {"ff06f21": "faghy snd-pulsar ff06f21",
             "6a1f116": "fork ulricheck/SONIC_CORE_SCOPE_PCI_x64-Linux-driver integration 6a1f116",
             "f13e583": "fork ulricheck/SONIC_CORE_SCOPE_PCI_x64-Linux-driver integration f13e583"}
ACTIVE = {"pin": None}          # set by verify_checkout
SKIP = 77
FORBIDDEN_PREFIXES = ("/dev", "/sys", "/proc", "/run")


def _sha(p: str) -> str | None:
    try:
        with open(p, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None


def verify_checkout(root: str, pin: str | None = None) -> str | None:
    """None if `root` holds exactly the files of pin `pin` (any pin if None; LAB_SNDPULSAR_PIN
    if set); the matched pin is ACTIVE["pin"]. Otherwise the reason (exit 77)."""
    pin = pin or os.environ.get("LAB_SNDPULSAR_PIN") or None
    if not root or not os.path.isdir(root):
        return "snd-pulsar checkout not set or not a directory"
    if pin is not None and pin not in PINS:
        return f"unknown pin {pin} (known: {', '.join(PINS)})"
    why = []
    for name in ([pin] if pin else list(PINS)):
        bad = [f"{rel} sha256 {(_sha(os.path.join(root, rel)) or 'missing')[:12]}"
               for rel, want in PINS[name].items() if _sha(os.path.join(root, rel)) != want]
        if not bad:
            ACTIVE["pin"] = name
            return None
        why.append(f"not {name}: {', '.join(bad)}")
    return "; ".join(why)


def upstream_label() -> str:
    return f"{PIN_LABEL[ACTIVE['pin']]} (pinned by file sha256)"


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


def _restrict_tools(tools: str, allowed: set[str]):
    """Audit hook: no file of the checkout's tools/ other than the pinned ones may be opened
    (this covers lazy imports such as pulsar_modules -> pulsar_loader)."""
    tools = os.path.realpath(tools)

    def hook(event, args):
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            p = os.path.realpath(os.fsdecode(args[0]))
            if os.path.dirname(p) == tools and os.path.basename(p) not in allowed:
                raise RuntimeError(f"offline harness: {os.path.basename(p)} is not a pinned upstream file")
            if p.startswith(tools + os.sep) and os.path.dirname(p) != tools:
                raise RuntimeError(f"offline harness: blocked open of {p} (bytecode or subdirectory)")
    sys.addaudithook(hook)


def import_upstream(root: str):
    if ACTIVE["pin"] is None and verify_checkout(root):
        raise RuntimeError("import_upstream: checkout is not a pinned upstream")
    tools = os.path.join(root, "tools")
    # never read or write bytecode in the read-only checkout (the source sha256 is what is pinned)
    sys.dont_write_bytecode = True
    sys.pycache_prefix = os.path.join(tempfile.gettempdir(), f"lab_upstream_nopyc_{os.getpid()}")
    allowed = {os.path.basename(rel) for rel in PINS[ACTIVE["pin"]]}
    _restrict_tools(tools, allowed)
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
    rt = os.path.realpath(tools)
    loaded = {os.path.basename(f) for m in list(sys.modules.values())
              if (f := getattr(m, "__file__", None)) and os.path.dirname(os.path.realpath(f)) == rt}
    if loaded - allowed:
        raise RuntimeError(f"offline harness: unpinned upstream modules imported: {sorted(loaded - allowed)}")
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
        "upstream": upstream_label(), "pin": ACTIVE["pin"],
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


def _reserve_below(heap, want):
    """Reserve every free word below `want` (Heap.alloc_fixed) so first fit lands at `want`."""
    fillers = []
    if want is not None:
        for a, n in heap.free_ranges():
            if a < want:
                got = heap.alloc_fixed(a, min(n, want - a))
                if got != a:
                    raise RuntimeError(f"cannot reserve 0x{a:x}")
                fillers.append(a)
    return fillers


def pin_driver() -> str:
    """The sync-block model of the active pin (reimpl_check.PIN_DRIVER)."""
    sys.path.insert(0, HERE)
    import reimpl_check
    return reimpl_check.PIN_DRIVER[ACTIVE["pin"]]


def studio_span(pm) -> dict:
    """PlutoDsp keyword for the studio path's sync blocks. f13e583: Rack(board=PULSAR2) passes
    board.sync_span (pulsar_modules.py:786), a bare PlutoDsp keeps 0x20 (:388); the span is read from the
    pin's pulsar_boards (:30) and must equal the reimplementation's. Older pins: no keyword (0x20)."""
    if pin_driver() != "f13e583":
        return {}
    import reimpl_check
    span = pm.boards.PULSAR2.sync_span
    if span != reimpl_check.SYNC_SPAN["f13e583"]:
        raise RuntimeError(f"PULSAR2.sync_span 0x{span:x} differs from the reimplementation's model")
    return {"sync_span": span}


def upstream_image(pm, module: str, stub: str, work: str, pm_base=None, dm_base=None, inputs=None,
                   dsp: int = 1, shared=None, values=None, tables=None) -> tuple[dict, dict]:
    """Upstream host-only load at a placement + link_input + alloc_sync_output; the same image
    fields as reimpl_check.link_image. Returns (image, extra) where extra holds ops and heap facts.
    shared: outputs that get a slot (None = all, ascending); the others keep their own word."""
    inputs = dict(inputs or {})
    empty = tempfile.mkdtemp(prefix="nolib_", dir=work)       # no .ol libraries on this DSP
    d = pm.PlutoDsp(stub, dsp, dsp_dir=empty, **studio_span(pm))
    pm_before, dm_before = d.pm.blocks(), d.dm.blocks()
    fill = [(d.dm, a) for a in _reserve_below(d.dm, dm_base)] + [(d.pm, a) for a in _reserve_below(d.pm, pm_base)]
    mod, ops = d.load(module)
    for h, a in fill:
        h.free(a)
    heap_loaded = {"pm": d.pm.blocks(), "dm": d.dm.blocks()}
    code = [o for o in ops if o[0] == "code"]
    data = [o for o in ops if o[0] == "data"]
    if len(code) != 1 or len(data) != 1:
        raise RuntimeError(f"expected one code and one data upload, got {[o[0] for o in ops]}")
    if pm_base is not None and code[0][2] != pm_base or dm_base is not None and data[0][2] != dm_base:
        raise RuntimeError("upstream placement differs from the requested one")
    cops = []
    vops = []
    if values:
        # the pin's own Rack.set_in_pad on this one DSP (cell from d.dm, then link_input; nothing else of Rack)
        import types
        shim = types.SimpleNamespace(dsp={dsp: d}, link_input=lambda m, i, a: d.link_input(m, i, a))
        for i in sorted(values):
            o = pm.Rack.set_in_pad(shim, mod, i, values[i] & 0xFFFFFFFF)
            vops += [[x[0], f"0x{x[2]:04x}", f"0x{x[3]:08x}"] for x in o
                     if x[0] in ("set", "both") and re.search(r" value( \(2nd half\))?$", x[4])]
            cops += o
    for i in sorted(inputs):
        cops += d.link_input(mod, i, inputs[i])
    for j in (range(mod.cls.numSyncOut) if shared is None else sorted(shared)):
        _, sops = d.alloc_sync_output(mod, j)
        cops += sops
    slots = [mod.sync_slots[j] if mod.sync_slots[j] >= 0 else mod.seg_mod + mod.cls.off_sync_out(j)
             for j in range(mod.cls.numSyncOut)]
    tops = []
    for name, e, v in tables or []:                 # the pin's own PlutoDsp.module_set_value (module/TABLES.md)
        tops += pm.Rack.module_set_value(None, mod, name, v & 0xFFFFFFFF, e)
    cops += tops
    sync_addr, sync_bytes = code[0][2], code[0][3]
    words = [int.from_bytes(sync_bytes[i:i + 6], "big") for i in range(0, len(sync_bytes), 6)]
    words = apply_patches(sync_addr, words, ops + cops)
    mod_addr, mod_words = data[0][2], list(data[0][3])
    for o in ops + cops:
        if o[0] == "set" and mod_addr <= o[2] < mod_addr + len(mod_words):
            mod_words[o[2] - mod_addr] = o[3]
    priv = next((s for s in mod.cls.obj.symbols if s.name == "_priv" and s.scnum > 0), None)
    exits = mod.sites.get(("seg_sync", "ret_sync"), [])
    img = {
        "schema": "lab.module.image.v1",
        "module": os.path.basename(module),
        "dsp": dsp,
        "entry": f"0x{mod.entry:04x}",
        "ret_sync": f"0x{d.sym('ret_sync'):04x}",
        "seg_sync": {"base": f"0x{sync_addr:04x}", "words": [f"{w:012x}" for w in words]},
        "seg_mod": {"base": f"0x{mod_addr:04x}", "words": [f"{v:08x}" for v in mod_words]},
        "inputs": {f"input{i}": f"0x{mod.inputs.get(i, d.sym('_null')):04x}" for i in range(mod.cls.numIn)},
        "input_kinds": {f"input{i}": "sync" if mod.cls.pads[i].sync else "async" for i in range(mod.cls.numIn)},
        "value_ops": vops,
        "table_ops": [[o[0], f"0x{o[2]:04x}", f"0x{o[3]:08x}"] for o in tops],
        "outputs": {f"_out{j}": f"0x{slots[j]:04x}" for j in range(len(slots))},
        "private": {"base": f"0x{mod_addr + priv.value:04x}" if priv else None,
                    "words": len(mod_words) - priv.value if priv else 0},
        "exit_sites": [f"0x{a:04x}" for a in exits],
    }
    nbr, bad = pm.check_code(d, ops)
    uops = d.unload(mod)
    extra = {"ops": ops, "connect_ops": cops, "unload_ops": uops, "branch_targets": nbr, "bad_targets": bad,
             "heaps_restored": d.pm.blocks() == pm_before and d.dm.blocks() == dm_before,
             "firstsync_restored": any(o[0] == "set" and o[2] == d.sym("_firstsync") and o[3] == d.sym("ret_sync")
                                       for o in uops),
             "sysmsg": [o for o in ops if o[0] == "sysmsg"], "heap_loaded": heap_loaded,
             "heap_unloaded": {"pm": d.pm.blocks(), "dm": d.dm.blocks()}}
    return img, extra


def _image_args(argv):
    """[--pm-base A] [--dm-base A] [--dsp N] [--input inputN=ADDR ...] [--shared-outputs all|none|J,K..]"""
    kw = {"pm_base": None, "dm_base": None, "inputs": {}, "dsp": 1, "shared": None}
    it = iter(argv)
    for a in it:
        if a in ("--pm-base", "--dm-base"):
            kw[a[2:].replace("-", "_")] = int(next(it), 0)
        elif a == "--dsp":
            kw["dsp"] = int(next(it), 0)
        elif a == "--shared-outputs":
            sys.path.insert(0, HERE)
            import reimpl_check
            kw["shared"] = reimpl_check.parse_shared(next(it))
        elif a == "--input":
            k, _, v = next(it).partition("=")
            m = re.fullmatch(r"input(\d+)", k)
            if not m:
                raise ValueError(f"bad --input {k}")
            kw["inputs"][int(m.group(1))] = int(v, 0)
        else:
            raise ValueError(f"unknown option {a}")
    return kw


def mode_kmod(root: str, module: str, work: str, rest: list[str]) -> int:
    """G4 kernel module: default load vs reimpl_check.check, then the linked image vs
    reimpl_check.link_image, check_code, unload restores the chain and both heaps."""
    sys.path.insert(0, HERE)
    import reimpl_check
    kw = _image_args(rest)
    _, pm, _ = import_upstream(root)
    os.makedirs(work, exist_ok=True)
    stub = os.path.join(work, "os_stub.21k")
    build_os_stub(stub)
    fails = []
    ref = reimpl_check.check(module)
    img0, ex0 = upstream_image(pm, module, stub, work, dsp=1)
    if img0["seg_sync"]["base"] != f"0x{ref['placement']['seg_sync']:04x}" \
            or img0["seg_mod"]["base"] != f"0x{ref['placement']['seg_mod']:04x}":
        fails.append("default placement differs from reimplementation")
    code = [o for o in ex0["ops"] if o[0] == "code"][0][3]
    data = [o for o in ex0["ops"] if o[0] == "data"][0][3]
    if [code[i:i + 6].hex() for i in range(0, len(code), 6)] != ref["seg_sync_relocated"]:
        fails.append("relocated seg_sync (as loaded) differs")
    if [f"{v:08x}" for v in data] != ref["seg_mod_relocated"]:
        fails.append("relocated seg_mod (as loaded) differs")
    patches = [o for o in ex0["ops"] if o[0] == "patch"]
    sets = [o for o in ex0["ops"] if o[0] == "set"]
    if len(patches) != 1 or [f"0x{a:04x}" for a in patches[0][2]] != ref["activation_ops"][0][1] \
            or len(sets) != 1 or f"0x{sets[0][3]:x}" != ref["activation_ops"][1][2]:
        fails.append("activation ops differ")
    if ex0["sysmsg"]:
        fails.append("unexpected sysmsg (no init/async code expected)")
    img, ex = upstream_image(pm, module, stub, work, **kw)
    want = reimpl_check.link_image(module, **kw, driver=pin_driver())
    if img != want:
        diff = sorted(k for k in set(img) | set(want) if img.get(k) != want.get(k))
        fails.append(f"linked image differs from reimplementation in {diff}")
    for e in (ex0, ex):
        for o in e["ops"] + e["connect_ops"] + e["unload_ops"]:
            if op_shape(o) not in op_shapes():
                fails.append(f"op of an unrecorded shape {op_shape(o)}: {o[0]} {o[-1]!r}")
        if e["bad_targets"]:
            fails.append(f"check_code: branch targets outside uploaded code {e['bad_targets']}")
        if not e["heaps_restored"] or not e["firstsync_restored"]:
            fails.append("unload does not restore the heaps and _firstsync")
    rep = {"schema": "lab.module.upstream_kmod.v1", "upstream": upstream_label(), "pin": ACTIVE["pin"],
           "module": os.path.basename(module), "branch_targets_checked": ex0["branch_targets"],
           "ops": pm.format_ops(ex0["ops"]).splitlines(), "image": img,
           "connect_ops": pm.format_ops(ex["connect_ops"]).splitlines(),
           "unload_ops": pm.format_ops(ex0["unload_ops"]).splitlines(),
           "placed": {"dsp": kw["dsp"], "ops": pm.format_ops(ex["ops"]).splitlines(),
                      "unload_ops": pm.format_ops(ex["unload_ops"]).splitlines()},
           "op_shapes": sorted({op_shape(o) for e in (ex0, ex) for o in e["ops"] + e["connect_ops"] + e["unload_ops"]}),
           "heap": {"default": {"loaded": ex0["heap_loaded"], "unloaded": ex0["heap_unloaded"]},
                    "placed": {"loaded": ex["heap_loaded"], "unloaded": ex["heap_unloaded"]}},
           "agrees_with_reimplementation": not fails, "failures": fails}
    json.dump(rep, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 1 if fails else 0


# Op tuples as documented in pulsar_modules.py:14-19 (ff06f21, 6a1f116) and as produced here; f13e583 adds
# "both" (pulsar_modules.py:18: SetValue for addr and addr + 1 in one message).
OP_SHAPES = {
    "code(dsp:int,addr:int,data:bytes,label:str)",      # 6 bytes per 48-bit word, big endian
    "data(dsp:int,addr:int,words:list[int],label:str)",  # top 32 bits of each 40-bit DM word
    "set(dsp:int,addr:int,value:int,label:str)",
    "patch(dsp:int,addrs:list[int],value:int,label:str)",  # sysmsg 6: low 16 bits of each PM word := value
    "sysmsg(dsp:int,type:int,a:int,b:int,label:str)",
}
OP_SHAPES_F13E583 = OP_SHAPES | {"both(dsp:int,addr:int,value:int,label:str)"}


def op_shapes() -> set[str]:
    return OP_SHAPES_F13E583 if ACTIVE["pin"] == "f13e583" else OP_SHAPES


def op_shape(o) -> str:
    def t(v):
        if isinstance(v, list):
            return "list[int]" if all(isinstance(x, int) for x in v) else "list[?]"
        return type(v).__name__
    names = {"code": ("dsp", "addr", "data", "label"), "data": ("dsp", "addr", "words", "label"),
             "set": ("dsp", "addr", "value", "label"), "both": ("dsp", "addr", "value", "label"),
             "patch": ("dsp", "addrs", "value", "label"),
             "sysmsg": ("dsp", "type", "a", "b", "label")}.get(o[0])
    if names is None or len(names) != len(o) - 1:
        return f"{o[0]}({','.join(t(v) for v in o[1:])})"
    return f"{o[0]}({','.join(f'{n}:{t(v)}' for n, v in zip(names, o[1:]))})"


def mode_rack(root: str, module: str, work: str) -> int:
    """Fork only (pulsar_boards): the studio path. Rack(dsp_dir, board=PULSAR2) with the synthetic OS stub as
    every puls2os<d>.21k, Rack.load(MODULE, 3); its ops must equal a bare PlutoDsp(stub, 3, last=5) load and the
    reimplementation's relocation at that placement. Then each input is set to a constant with Rack.set_in_pad
    (as pulsard `set`), each sync output gets a slot with Rack.share_sync_output, and Rack.unload must restore
    _firstsync and both heaps (unload frees the host value slots itself)."""
    import shutil
    sys.path.insert(0, HERE)
    import reimpl_check
    _, pm, _ = import_upstream(root)
    if not hasattr(pm, "boards"):
        print("SKIP: this pin has no pulsar_boards / Rack(board=)", file=sys.stderr)
        return SKIP
    os.makedirs(work, exist_ok=True)
    stub = os.path.join(work, "os_stub.21k")
    build_os_stub(stub)
    rackdir = tempfile.mkdtemp(prefix="rack_", dir=work)          # OS images only, no .ol libraries
    for d in range(pm.boards.PULSAR2.num_dsp):
        shutil.copyfile(stub, pm.boards.PULSAR2.os_image(rackdir, d))
    rack = pm.Rack(rackdir, board=pm.boards.PULSAR2)
    dsp = 3
    d = rack.dsp[dsp]
    fails = []
    driver = pin_driver()
    if d.last != 5 or rack.dsp[5].last != 5 or d.tcb_base_limit() != reimpl_check.tcb_limit(dsp, driver) \
            or [x.tcb_base for x in rack.dsp] != [reimpl_check.tcb_base(k, driver) for k in range(6)]:
        fails.append("PULSAR2 rack: last DSP or sync block bases / DSP3 limit unexpected")
    if hasattr(d, "tcb_room") and [x.tcb_room() for x in rack.dsp] != \
            [reimpl_check.sync_slot_capacity(k, driver) for k in range(6)]:
        fails.append("PULSAR2 rack: tcb_room after boot differs from sync_slot_capacity")
    before = {"pm": d.pm.blocks(), "dm": d.dm.blocks()}
    mod, ops = rack.load(module, dsp)
    loaded = {"pm": d.pm.blocks(), "dm": d.dm.blocks()}
    empty = tempfile.mkdtemp(prefix="nolib_", dir=work)
    bare = pm.PlutoDsp(stub, dsp, dsp_dir=empty, last=5)
    _, bops = bare.load(module)
    if ops != bops:
        fails.append("Rack.load ops differ from PlutoDsp.load ops")
    ref = reimpl_check.link_image(module, dsp=dsp)
    chk = reimpl_check.check(module)
    code = [o for o in ops if o[0] == "code"]
    data = [o for o in ops if o[0] == "data"]
    if len(code) != 1 or len(data) != 1:
        fails.append(f"expected one code and one data upload, got {[o[0] for o in ops]}")
    else:
        if (f"0x{code[0][2]:04x}", f"0x{data[0][2]:04x}") != (ref["seg_sync"]["base"], ref["seg_mod"]["base"]):
            fails.append("Rack placement differs from reimplementation")
        if any(o[1] != dsp for o in ops):
            fails.append("an op is not addressed to DSP 3")
        cb = code[0][3]
        if [cb[i:i + 6].hex() for i in range(0, len(cb), 6)] != chk["seg_sync_relocated"] \
                or [f"{v:08x}" for v in data[0][3]] != chk["seg_mod_relocated"]:
            fails.append("Rack.load relocated words differ from the reimplementation")
    cops = []
    for i in range(mod.cls.numIn):
        cops += rack.set_in_pad(mod, i, 0x1000 + i)
    for j in range(mod.cls.numSyncOut):
        _, o = rack.share_sync_output(mod, j)
        cops += o
    if len(code) == 1 and len(data) == 1:
        # the image after set + share, against the reimplementation linked to the same value slots
        want = reimpl_check.link_image(module, dsp=dsp, inputs=dict(mod.inputs), driver=driver)
        sa = code[0][2]
        cb = code[0][3]
        words = apply_patches(sa, [int.from_bytes(cb[i:i + 6], "big") for i in range(0, len(cb), 6)], ops + cops)
        if [f"{w:012x}" for w in words] != want["seg_sync"]["words"]:
            fails.append("seg_sync after set_in_pad + share_sync_output differs from the reimplementation")
        slots = [mod.sync_slots[j] for j in range(mod.cls.numSyncOut)]
        if {f"_out{j}": f"0x{v:04x}" for j, v in enumerate(slots)} != want["outputs"]:
            fails.append("sync output slots differ from the reimplementation")
    # set on a sync pad: f13e583 sends both halves as one "both" op (pulsar_modules.py:888-903), 739a2a6 as
    # two "set" ops, the second labelled "(2nd half)" (the set tear, HARDWARE-VALIDATION.md round 7)
    sync_pads = [i for i in range(mod.cls.numIn) if mod.cls.pads[i].sync]
    values = [o for o in cops if o[0] in ("set", "both") and re.search(r" value( \(2nd half\))?$", o[4])]
    if driver == "f13e583":
        if [o[0] for o in values] != ["both" if i in sync_pads else "set" for i in range(mod.cls.numIn)]:
            fails.append(f"set_in_pad ops {[o[0] for o in values]}: not one 'both' per sync pad")
    elif sum(o[0] == "set" and "(2nd half)" in o[4] for o in values) != len(sync_pads):
        fails.append("set_in_pad: not one '(2nd half)' set per sync pad")
    for o in ops + cops:
        if op_shape(o) not in op_shapes():
            fails.append(f"op of an unrecorded shape {op_shape(o)}")
    uops = rack.unload(mod)                                       # frees the value slots (mod.value_slots)
    if not any(o[0] == "set" and o[2] == d.sym("_firstsync") and o[3] == d.sym("ret_sync") for o in uops):
        fails.append("Rack.unload does not restore _firstsync -> ret_sync")
    after = {"pm": d.pm.blocks(), "dm": d.dm.blocks()}
    if after != before:
        fails.append("heaps not back to baseline after Rack.unload")
    if d.placed_syms:
        fails.append(f"placed_syms not empty after unload: {d.placed_syms[:4]}")
    rep = {"schema": "lab.module.upstream_rack.v1", "upstream": upstream_label(), "pin": ACTIVE["pin"],
           "module": os.path.basename(module), "dsp": dsp, "board": pm.boards.PULSAR2.name,
           "ops": pm.format_ops(ops).splitlines(), "set_and_share_ops": pm.format_ops(cops).splitlines(),
           "unload_ops": pm.format_ops(uops).splitlines(), "driver": driver,
           "op_shapes": sorted({op_shape(o) for o in ops + cops + uops}),
           "heap": {"before": before, "loaded": loaded, "after_unload": after},
           "agrees_with_reimplementation": not fails, "failures": fails}
    json.dump(rep, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 1 if fails else 0


# Daemon sources read (not imported) by `bus`: pinned by sha256 like PINS. Only the four Graph methods and three
# constants named below are taken from them (ast), and run against the pin's own pulsar_modules.
SOURCE_PINS = {
    "f13e583": {
        "tools/pulsard.py": "d7c234228ada26cf8e56e82cd85ce83668632b46c2ffd9795f8ee148ae9293b2",
        "tools/pulsar_loader.py": "19130ec6d583d45bb91e3b8cafdc4f2b4da81ab352db75df4b01ff128fbcd9e9",
        "tools/pulsar_delay.py": "a7cf715eb3a79eefe1c5179c1de0e5f9492ff43487510a687e505b5185f219f8",
    },
}
DAEMON_METHODS = ("_reuse_sync_slot", "_fresh_slots", "bus_words", "pc_window")


def _daemon_code(root: str):
    """The bus check of the pin's pulsard (pulsard.py:333-366) as functions, and PLAY_SLOTS, BRIDGE_PLAY_SLOTS
    (pulsar_loader.py:904, :918), GLIDE_SLOTS (pulsar_delay.py:30). Nothing else of these files is run."""
    import ast
    import types
    texts = {}
    for rel, want in SOURCE_PINS[ACTIVE["pin"]].items():
        if _sha(os.path.join(root, rel)) != want:
            raise RuntimeError(f"{rel} is not the pinned file of {ACTIVE['pin']}")
        with open(os.path.join(root, rel), encoding="utf-8") as fh:
            texts[os.path.basename(rel)] = fh.read()
    safe = {"__builtins__": {}, "tuple": tuple, "list": list, "range": range}

    def const(text, name):
        for node in ast.parse(text).body:
            if isinstance(node, ast.Assign) and [getattr(t, "id", None) for t in node.targets] == [name]:
                return eval(compile(ast.Expression(node.value), name, "eval"), dict(safe))   # literal/range only
        raise RuntimeError(f"constant {name} not found")
    pl = types.SimpleNamespace(PLAY_SLOTS=const(texts["pulsar_loader.py"], "PLAY_SLOTS"),
                               BRIDGE_PLAY_SLOTS=const(texts["pulsar_loader.py"], "BRIDGE_PLAY_SLOTS"))
    pdl = types.SimpleNamespace(GLIDE_SLOTS=const(texts["pulsar_delay.py"], "GLIDE_SLOTS"))
    graph = next(n for n in ast.parse(texts["pulsard.py"]).body if isinstance(n, ast.ClassDef) and n.name == "Graph")
    defs = [n for n in graph.body if isinstance(n, ast.FunctionDef) and n.name in DAEMON_METHODS]
    if sorted(d.name for d in defs) != sorted(DAEMON_METHODS):
        raise RuntimeError("pulsard Graph methods not found")

    class GraphError(Exception):
        pass
    ns = {"__builtins__": {"max": max, "min": min, "int": int, "sum": sum, "len": len}, "GraphError": GraphError,
          "pl": pl, "pdl": pdl}
    exec(compile(ast.Module(body=defs, type_ignores=[]), "pulsard.py(Graph bus methods)", "exec"), ns)
    return {k: ns[k] for k in DAEMON_METHODS}, GraphError, pl, pdl


def mode_bus(root: str, module: str, work: str) -> int:
    """f13e583 only: the daemon's own bus check (pulsard.py _reuse_sync_slot/_fresh_slots/bus_words/pc_window)
    wrapped around the pin's Rack(board=PULSAR2) alloc_sync_output, as Graph.__init__ does (pulsard.py:326-328).
    MODULE (many sync outputs) is loaded on DSP d, other DSPs hold `used` slots; its outputs get slots until the
    first refusal. The count and the refusal must equal reimpl_check.slot_limit / link_image."""
    import shutil
    import types
    sys.path.insert(0, HERE)
    import reimpl_check
    if ACTIVE["pin"] not in SOURCE_PINS:
        print(f"SKIP: pin {ACTIVE['pin']} has no daemon bus check", file=sys.stderr)
        return SKIP
    funcs, GraphError, pl, pdl = _daemon_code(root)
    _, pm, _ = import_upstream(root)
    os.makedirs(work, exist_ok=True)
    stub = os.path.join(work, "os_stub.21k")
    build_os_stub(stub)
    rackdir = tempfile.mkdtemp(prefix="rack_", dir=work)
    for k in range(pm.boards.PULSAR2.num_dsp):
        shutil.copyfile(stub, pm.boards.PULSAR2.os_image(rackdir, k))
    cases, fails = [], []
    windows = [(0, ()), (16, ()), (64, ()), (64, (7,))]
    for rate in (32000, 44100, 48000, 96000):
        for nbr, glide in windows:
            for dsp in (3, 5):
                for used in (0, 100, 140):
                    rack = pm.Rack(rackdir, board=pm.boards.PULSAR2)
                    g = types.SimpleNamespace(rack=rack, rate=rate, bridge_cap=[0] * nbr, delay_lines={k: None for k in glide},
                                              nodes={}, _slot_pool={x.dspno: [] for x in rack.dsp}, taken=0)
                    g._take_slot_back = lambda d, g=g: setattr(g, "taken", g.taken + 1) or []   # no idle output here
                    for name in ("_fresh_slots", "bus_words", "pc_window"):
                        setattr(g, name, types.MethodType(funcs[name], g))
                    left = used                                       # slots already in use on the other DSPs
                    for x in rack.dsp:
                        if x.dspno != dsp and left:
                            n = min(left, x.tcb_room())
                            x.tcb_count += n
                            left -= n
                    if left:
                        fails.append(f"cannot place {used} used slots beside DSP{dsp}")
                        continue
                    d = rack.dsp[dsp]
                    alloc = funcs["_reuse_sync_slot"](g, d, d.alloc_sync_output)
                    mod, _ = rack.load(module, dsp)
                    got, why = 0, None
                    for j in range(mod.cls.numSyncOut):
                        try:
                            alloc(mod, j)
                            got += 1
                        except GraphError as e:
                            why = "bus" if "bus between the DSPs is full" in str(e) else str(e)
                            break
                        except pm.LinkError as e:
                            why = "block" if "sync block full" in str(e) else str(e)
                            break
                    pcw = g.pc_window()
                    want = reimpl_check.slot_limit(dsp, "f13e583", rate, pcw, used)
                    want_why = None if want >= mod.cls.numSyncOut else (
                        "bus" if want < reimpl_check.sync_slot_capacity(dsp, "f13e583") else "block")
                    # the same through link_image: `want` outputs fit, one more is refused for the same reason
                    ok_img = reimpl_check.link_image(module, dsp=dsp, shared=list(range(want)), driver="f13e583",
                                                     rate=rate, pc_window=pcw, used=used)["outputs"]
                    try:
                        reimpl_check.link_image(module, dsp=dsp, shared=list(range(want + 1)), driver="f13e583",
                                                rate=rate, pc_window=pcw, used=used)
                        li_why = None
                    except reimpl_check.LoaderReject as e:
                        li_why = "bus" if "bus between the DSPs is full" in str(e) else \
                            "block" if "sync block full" in str(e) else str(e)
                    row = {"rate": rate, "bridge": nbr, "glide": list(glide), "pc_window": pcw, "dsp": dsp, "used": used,
                           "bus_words": g.bus_words(), "fork": [got, why], "reimpl": [want, want_why], "link_image": li_why,
                           "take_back_tried": g.taken}
                    cases.append(row)
                    if g.bus_words() != reimpl_check.bus_words(rate) or (got, why) != (want, want_why) \
                            or li_why != (want_why or "block") or len(ok_img) != mod.cls.numSyncOut \
                            or [mod.sync_slots[k] for k in range(got)] != [int(ok_img[f"_out{k}"], 16) for k in range(got)]:
                        fails.append(row)
    rep = {"schema": "lab.module.upstream_bus.v1", "upstream": upstream_label(), "pin": ACTIVE["pin"],
           "module": os.path.basename(module), "cases": cases, "agrees_with_reimplementation": not fails, "failures": fails}
    json.dump(rep, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 1 if fails else 0


def mode_asyncwire(root: str, src_module: str, dst_module: str, work: str) -> int:
    """async_in phase 1 (module/ASYNC-PADS.md s.6.4). Rack(board=PULSAR2): SRC (a module with async output 0) on
    DSP 3, DST (async_in pads) on DSP 4 and a second DST on DSP 3. set_out_pad(SRC, 0, V); every async input of
    both DSTs is wired with Rack.connect. Cross-DSP: the pin's export list and export word must equal
    reimpl_check.async_wire_ops (header, list, (n << 20) | list), the input points at the receiver cell, and
    DST's seg_sync equals link_image(inputs={i: cell}); the lab's value copy into the cell is the one op the
    pin does not send (OPEN-4). Same DSP: the input is SRC.seg_mod + 5 and no export op. Disconnecting all
    gives export word 0 and both heaps back."""
    import shutil
    sys.path.insert(0, HERE)
    import reimpl_check
    _, pm, _ = import_upstream(root)
    if not hasattr(pm, "boards"):
        print("SKIP: this pin has no pulsar_boards / Rack(board=)", file=sys.stderr)
        return SKIP
    os.makedirs(work, exist_ok=True)
    stub = os.path.join(work, "os_stub.21k")
    build_os_stub(stub)
    rackdir = tempfile.mkdtemp(prefix="rack_", dir=work)
    for d in range(pm.boards.PULSAR2.num_dsp):
        shutil.copyfile(stub, pm.boards.PULSAR2.os_image(rackdir, d))
    rack = pm.Rack(rackdir, board=pm.boards.PULSAR2)
    fails, rows = [], []
    V = 0x5A5A0123
    src, sops = rack.load(src_module, 3)
    if src.cls.numAsyncOut < 1:
        print("FAIL: SRC has no async output", file=sys.stderr)
        return 1
    heaps0 = {k: (rack.dsp[k].pm.blocks(), rack.dsp[k].dm.blocks()) for k in (3, 4)}
    far, fops = rack.load(dst_module, 4)
    near, nops = rack.load(dst_module, 3)
    ov = rack.set_out_pad(src, 0, V)
    if [(o[0], o[1], o[2], o[3]) for o in ov] != [("set", 3, src.seg_mod + 5, V)]:
        fails.append(f"set_out_pad ops {ov}")
    async_in = [i for i in range(far.cls.numIn) if not far.cls.pads[i].sync]
    if not async_in:
        fails.append("DST has no async input")
    headers = []
    wired = {id(far): [], id(near): []}
    for i in async_in:
        ops = rack.connect(src, 0, far, i)
        wired[id(far)] += ops
        cell = far.inputs[i]
        exp = [o for o in ops if o[1] == 3]
        la = next((o[2] for o in exp if o[0] == "data"), -1)
        model = reimpl_check.async_wire_ops(3, src.seg_mod, 0, 4, cell, la, V, headers)
        got = [(o[0], o[1], o[2], o[3]) for o in exp]
        if got != model[:2]:
            fails.append(f"input{i}: export ops {got} != model {model[:2]}")
        headers = list(model[0][3])
        if any(o[0] == "set" and o[1] == 4 and o[2] == cell for o in ops):
            fails.append(f"input{i}: the pin now copies the value (update OPEN-4 and the model)")
        if not any(o[0] == "set" and o[1] == 4 and o[2] == far.input_word(i) and o[3] == cell for o in ops):
            fails.append(f"input{i}: input word not set to the receiver cell 0x{cell:x}")
        rows.append({"input": i, "dsp": "3->4", "cell": f"0x{cell:04x}", "header": f"0x{model[0][3][-1]:08x}",
                     "list": f"0x{la:04x}", "lab_value_copy": list(model[2][:4])})
        ops2 = rack.connect(src, 0, near, i)
        wired[id(near)] += ops2
        if near.inputs[i] != src.seg_mod + src.cls.off_async_out(0) or any(o[0] == "data" for o in ops2) \
                or reimpl_check.async_wire_ops(3, src.seg_mod, 0, 3, 0, 0, V) != []:
            fails.append(f"input{i}: same-DSP wire not to SRC.seg_mod + 5 (0x{near.inputs[i]:x})")
        rows.append({"input": i, "dsp": "3->3", "address": f"0x{near.inputs[i]:04x}"})
    # DST's seg_sync after the wires = the reimplementation linked to the same addresses
    for mod, lops, dsp in ((far, fops, 4), (near, nops, 3)):
        code = [o for o in lops if o[0] == "code"][0]
        data = [o for o in lops if o[0] == "data"][0]
        want = reimpl_check.link_image(dst_module, pm_base=code[2], dm_base=data[2], dsp=dsp, inputs=dict(mod.inputs),
                                       driver=pin_driver(), shared=[])      # no output shared: own words
        words = apply_patches(code[2], [int.from_bytes(code[3][k:k + 6], "big") for k in range(0, len(code[3]), 6)],
                              lops + wired[id(mod)])
        if [f"{w:012x}" for w in words] != want["seg_sync"]["words"]:
            fails.append(f"DSP{dsp}: DST seg_sync after the wires differs from link_image")
        if want["input_kinds"] != {f"input{i}": "sync" if mod.cls.pads[i].sync else "async" for i in range(mod.cls.numIn)}:
            fails.append("input kinds differ")
    for i in async_in:
        ops = rack.disconnect(far, i) + rack.disconnect(near, i)
        for o in ops:
            if op_shape(o) not in op_shapes():
                fails.append(f"op of an unrecorded shape {op_shape(o)}")
    if not any(o[0] == "set" and o[2] == src.seg_mod + 6 and o[3] == 0 for o in ops):
        fails.append("the last disconnect does not clear the export word")
    rack.unload(near)
    rack.unload(far)
    if {k: (rack.dsp[k].pm.blocks(), rack.dsp[k].dm.blocks()) for k in (3, 4)} != heaps0:
        fails.append("heaps not back after disconnect and unload")
    rep = {"schema": "lab.module.upstream_asyncwire.v1", "upstream": upstream_label(), "pin": ACTIVE["pin"],
           "rows": rows, "agrees_with_reimplementation": not fails, "failures": fails}
    json.dump(rep, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 1 if fails else 0


def mode_tables(root: str, module: str, work: str, name: str, n: int, dm_bases: list[int]) -> int:
    """param_array host writes through the pin's PlutoDsp.module_set_value (module/TABLES.md):
    at each placement (first fit, then each DM base) every index 0..n-1 of NAME, and the indices
    -1, n and n + 1 (no bounds check expected), compared with reimpl_check.module_set_value; name
    lookups that must fail; a reload at another placement (no replay of earlier writes in the pin)."""
    sys.path.insert(0, HERE)
    import reimpl_check
    _, pm, _ = import_upstream(root)
    os.makedirs(work, exist_ok=True)
    stub = os.path.join(work, "os_stub.21k")
    build_os_stub(stub)
    with open(module, "rb") as fh:
        robj = reimpl_check.Obj(fh.read())
    fails, places = [], []
    empty = tempfile.mkdtemp(prefix="nolib_", dir=work)
    for want in [None] + dm_bases:
        d = pm.PlutoDsp(stub, 1, dsp_dir=empty, **studio_span(pm))
        fill = [(d.dm, a) for a in _reserve_below(d.dm, want)]
        mod, ops = d.load(module)
        for h, a in fill:
            h.free(a)
        base = mod.base["seg_mod"]
        rbase = {"seg_mod": base, "seg_sync": mod.base.get("seg_sync", -1)}
        got = {}
        for e in list(range(n)) + [-1, n, n + 1]:
            o = pm.Rack.module_set_value(None, mod, name, 0x3F800000 + e, e)
            if len(o) != 1 or o[0][0] != "set" or o[0][1] != 1 or o[0][3] != 0x3F800000 + e:
                fails.append(f"index {e}: pin ops {o}")
                continue
            ref = reimpl_check.module_set_value(robj, rbase, name, e, 0x3F800000 + e)
            if ref[1] != f"0x{o[0][2]:04x}":
                fails.append(f"dm_base {base:#x} index {e}: pin {o[0][2]:#x}, reimplementation {ref[1]}")
            got[e] = o[0][2]
        refused = {}
        for bad in ("_priv", "input0", "sync", name.upper(), name[:8], name + "x", "nosuch.sym"):
            try:
                pm.Rack.module_set_value(None, mod, bad, 1, 0)
                refused[bad] = None
            except pm.LinkError as ex:
                refused[bad] = str(ex)
            try:
                reimpl_check.module_set_value(robj, rbase, bad, 0, 1)
                ours = None
            except reimpl_check.LoaderReject as ex:
                ours = str(ex)
            if (refused[bad] is None) != (ours is None):
                fails.append(f"lookup {bad!r}: pin {refused[bad]!r}, reimplementation {ours!r}")
        places.append({"dm_base_requested": None if want is None else f"0x{want:04x}", "seg_mod": f"0x{base:04x}",
                       "seg_mod_words": len([o for o in ops if o[0] == "data"][0][3]),
                       "addr": {str(e): f"0x{a:04x}" for e, a in got.items()}, "lookups": refused,
                       "label": pm.Rack.module_set_value(None, mod, name, 0, 0)[0][4]})
        d.unload(mod)
    # reload: load, write, unload, load again; the pin's load ops must carry the file values only
    d = pm.PlutoDsp(stub, 1, dsp_dir=empty, **studio_span(pm))
    mod, ops1 = d.load(module)
    wops = pm.Rack.module_set_value(None, mod, name, 0x12345678, 0)
    d.unload(mod)
    keep = d.dm.alloc(7)                                   # move the next first fit
    mod2, ops2 = d.load(module)
    replay = [o for o in ops2 if o[0] == "set" and o[3] == 0x12345678]
    data1 = [o for o in ops1 if o[0] == "data"][0][3]
    data2 = [o for o in ops2 if o[0] == "data"][0][3]
    moved = mod2.base["seg_mod"] != mod.base["seg_mod"]
    w2 = pm.Rack.module_set_value(None, mod2, name, 0x12345678, 0)[0][2]
    if not moved or w2 - mod2.base["seg_mod"] != wops[0][2] - mod.base["seg_mod"]:
        fails.append("reload: the table did not move with seg_mod")
    d.dm.free(keep)
    rep = {"schema": "lab.module.upstream_tables.v1", "upstream": upstream_label(), "pin": ACTIVE["pin"],
           "module": os.path.basename(module), "symbol": name, "n": n, "placements": places,
           "reload": {"seg_mod": [f"0x{mod.base['seg_mod']:04x}", f"0x{mod2.base['seg_mod']:04x}"],
                      "addr0": [f"0x{wops[0][2]:04x}", f"0x{w2:04x}"], "replayed": bool(replay),
                      "upload_same_as_first": data1 == data2},
           "agrees_with_reimplementation": not fails, "failures": fails}
    json.dump(rep, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 1 if fails else 0


def mode_chain(root: str, spec_path: str, work: str) -> int:
    """A small graph on the studio path (module/OUTPUT-PAIRS.md), built only with the pin's own code:
    Rack(board=PULSAR2) over the synthetic OS stub, Rack.load in the spec's order (= chain order on each
    DSP, PlutoDsp._activate pulsar_modules.py:659-680), Rack.set_in_pad for host values, Rack.connect for
    wires (slot=True forces the sync-block slot path on one DSP, :819-823). Prints per DSP the memory the
    ops leave behind (code, data, set, both, patch applied in order), the chain entry (_firstsync), the
    exit (ret_sync) and per module its placement, input words and declared output addresses.
    spec: {"modules": [{"path", "dsp", "values": {"<in>": V}}], "wires": [[src, out_pad, dst, in_pad, slot]]}"""
    import shutil
    sys.path.insert(0, HERE)
    _, pm, _ = import_upstream(root)
    if not hasattr(pm, "boards"):
        print("SKIP: this pin has no pulsar_boards / Rack(board=)", file=sys.stderr)
        return SKIP
    with open(spec_path, encoding="utf-8") as fh:
        spec = json.load(fh)
    os.makedirs(work, exist_ok=True)
    stub = os.path.join(work, "os_stub.21k")
    build_os_stub(stub)
    rackdir = tempfile.mkdtemp(prefix="rack_", dir=work)
    for d in range(pm.boards.PULSAR2.num_dsp):
        shutil.copyfile(stub, pm.boards.PULSAR2.os_image(rackdir, d))
    rack = pm.Rack(rackdir, board=pm.boards.PULSAR2)
    ops, mods = [], []
    for m in spec["modules"]:
        mod, o = rack.load(m["path"], int(m["dsp"]))
        mods.append(mod)
        ops += o
    for k, m in enumerate(spec["modules"]):
        for i, v in sorted(m.get("values", {}).items(), key=lambda kv: int(kv[0])):
            ops += rack.set_in_pad(mods[k], int(i), int(v) & 0xFFFFFFFF)
    for src, out_pad, dst, in_pad, slot in spec.get("wires", []):
        ops += rack.connect(mods[src], out_pad, mods[dst], in_pad, slot=bool(slot))
    mem = {}
    for o in ops:
        if op_shape(o) not in op_shapes():
            raise RuntimeError(f"op of an unrecorded shape {op_shape(o)}")
        pmw, dmw = mem.setdefault(o[1], ({}, {}))
        if o[0] == "code":
            for k in range(0, len(o[3]), 6):
                pmw[o[2] + k // 6] = int.from_bytes(o[3][k:k + 6], "big")
        elif o[0] == "data":
            for k, v in enumerate(o[3]):
                dmw[o[2] + k] = v
        elif o[0] == "set":
            dmw[o[2]] = o[3]
        elif o[0] == "both":
            dmw[o[2]] = dmw[o[2] + 1] = o[3]
        elif o[0] == "patch":
            for a in o[2]:
                pmw[a] = (pmw[a] & ~0xFFFF) | (o[3] & 0xFFFF)
    out = {}
    for dsp, (pmw, dmw) in sorted(mem.items()):
        d = rack.dsp[dsp]
        out[str(dsp)] = {
            "pm": {f"{a:x}": f"{w:012x}" for a, w in sorted(pmw.items())},
            "dm": {f"{a:x}": f"{v:08x}" for a, v in sorted(dmw.items())},
            "entry": f"{dmw[d.sym('_firstsync')]:x}", "ret_sync": f"{d.sym('ret_sync'):x}",
            "null": f"{d.sym('_null'):x}", "chain": [m.name for m in d.modules]}
    rep = {"schema": "lab.module.upstream_chain.v1", "upstream": upstream_label(), "pin": ACTIVE["pin"],
           "dsps": out,
           "modules": [{"name": m.name, "dsp": m.dsp, "seg_mod": f"{m.seg_mod:x}", "entry": f"{m.entry:x}",
                        "inputs": {str(i): f"{m.inputs.get(i, rack.dsp[m.dsp].sym('_null')):x}" for i in range(m.cls.numIn)},
                        "outputs": [f"{rack.dsp[m.dsp]._map_syncout(m, m.seg_mod + m.cls.off_sync_out(j))[0]:x}"
                                    for j in range(m.cls.numSyncOut)],
                        "sync_slots": [f"{x:x}" if x >= 0 else None for x in m.sync_slots]} for m in mods],
           "sysmsg": [[o[1], o[2], o[3], o[4]] for o in ops if o[0] == "sysmsg"]}
    json.dump(rep, sys.stdout, indent=1)
    sys.stdout.write("\n")
    return 0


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
    pin = None
    while argv and argv[0].startswith(("--sndpulsar=", "--pin=")):
        k, _, v = argv[0].partition("=")
        if k == "--pin":
            pin = v or None
        else:
            root = v
        argv = argv[1:]
    why = verify_checkout(root, pin)
    if why:
        print(f"SKIP: {why}", file=sys.stderr)
        return SKIP
    if argv[:1] == ["link"] and len(argv) == 3:
        install_guard()
        return mode_link(root, argv[1], argv[2])
    if argv[:1] == ["kmod"] and len(argv) >= 3:
        install_guard()
        return mode_kmod(root, argv[1], argv[2], argv[3:])
    if argv[:1] == ["asyncwire"] and len(argv) == 4:
        install_guard()
        return mode_asyncwire(root, argv[1], argv[2], argv[3])
    if argv[:1] == ["bus"] and len(argv) == 3:
        install_guard()
        return mode_bus(root, argv[1], argv[2])
    if argv[:1] == ["rack"] and len(argv) == 3:
        install_guard()
        return mode_rack(root, argv[1], argv[2])
    if argv[:1] == ["chain"] and len(argv) == 3:
        install_guard()
        return mode_chain(root, argv[1], argv[2])
    if argv[:1] == ["tables"] and len(argv) >= 5:
        install_guard()
        return mode_tables(root, argv[1], argv[2], argv[3], int(argv[4], 0), [int(x, 0) for x in argv[5:]])
    if argv[:1] == ["sweep"] and len(argv) == 3:
        return mode_sweep(root, argv[1], argv[2])
    if argv[:1] == ["disasm"]:
        install_guard()
        _, _, dis = import_upstream(root)
        for w in argv[1:]:
            print(f"{w}  {dis.decode(0, int(w, 16)).text.strip()}")
        return 0
    print("usage: upstream_harness.py [--sndpulsar=DIR] [--pin=ff06f21|6a1f116|f13e583] link MODULE WORK | kmod MODULE WORK [opts] | "
          "tables MODULE WORK NAME N [DM_BASE...] | chain SPEC.json WORK | sweep ENCODE_CLI WORK | disasm W...",
          file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
