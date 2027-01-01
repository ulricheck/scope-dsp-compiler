#!/usr/bin/env python3
"""Offline re-implementation of the upstream loader's parse/validate/link checks.

This is NOT upstream code. It re-implements, from reading the pinned source
(faghy snd-pulsar @ ff06f21, GPL-2.0-or-later; tools/pulsar_modules.py and
tools/sc_decode.py), the checks the open loader applies to a module before
anything reaches a DSP, and the deterministic link result (placement,
relocation, chain-patch sites). Each rule cites file:line of that commit.
It never opens a device, socket, /dev node or network connection.

Usage: reimpl_check.py MODULE.dsp [--connect]   -> JSON on stdout, exit 1 on error
"""
from __future__ import annotations

import argparse
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import os_stub  # noqa: E402

PM_HEAP = (0x8000, 0x1800)          # pulsar_modules.py:43
DM_HEAP = (0xC400, 0x1C00)          # pulsar_modules.py:44
CODEBUF_LEN = 0x60                  # pulsar_modules.py:48, checked at :643-644
INPUT_RE = re.compile(r"input(\d+)$")   # pulsar_modules.py:205
PM_SEGS = ("seg_pmco", "seg_sync", "seg_asyn", "seg_init", "seg_exit")          # :50
DM_SEGS = ("seg_mod", "seg_dmda", "seg_inda", "seg_exda", "seg_mod2", "seg_mod3",
           "seg_dmd2", "seg_dmd3", "sram_mod", "sram_com")                       # :51-52
NO_HEAP = ("seg_mod2", "seg_mod3", "seg_dmd2", "seg_dmd3", "sram_mod", "sram_com")  # :253-255


class LoaderReject(Exception):
    pass


class Obj:
    """Parse with the same semantics as sc_decode.CoffObject (sc_decode.py:104-154)."""

    def __init__(self, data: bytes):
        if len(data) < 20:
            raise LoaderReject("short file")
        magic, self.nscns, _, self.symptr, self.nsyms, opthdr, self.flags = struct.unpack_from("<HHIIIHH", data, 0)
        # sc_decode.py:74-80: only 0x521c passes through unchanged; anything else
        # would go to the descrambler, which is out of scope here -> reject.
        if magic != 0x521C:
            raise LoaderReject(f"magic 0x{magic:04x}: only the plain form is handled offline")
        if self.nscns >= 0x100:                                  # sc_decode.py:111-112
            raise LoaderReject("implausible section count")
        off = 20 + opthdr
        self.sections = []
        for i in range(self.nscns):
            h = data[off + 40 * i: off + 40 * i + 40]
            if len(h) < 40:                                      # sc_decode.py:117-118
                raise LoaderReject("truncated section header")
            name = h[:8].split(b"\0")[0].decode("latin-1")
            paddr, vaddr, size, scnptr, relptr, _, nreloc, _, flags = struct.unpack_from("<IIIIIIHHI", h, 8)
            ws = 6 if flags & 1 else 5                           # sc_decode.py:124
            sdata = data[scnptr:scnptr + size] if scnptr else b""
            if len(sdata) != size:
                raise LoaderReject(f"{name}: data truncated")   # (upstream would silently slice)
            relocs = []
            for r in range(nreloc):
                ro = relptr + 10 * r
                if ro + 10 > len(data):
                    raise LoaderReject(f"{name}: relocation table truncated")   # struct.error upstream
                relocs.append(struct.unpack_from("<IIH", data, ro))
            self.sections.append(dict(name=name, vaddr=vaddr, size=size, flags=flags, ws=ws,
                                      space="PM" if flags & 1 else ("DM" if flags & 2 else "?"),
                                      data=sdata, relocs=relocs))
        st = self.symptr + 18 * self.nsyms
        strtab = b""
        if self.nsyms and st + 4 <= len(data):                   # sc_decode.py:137-140
            n = struct.unpack_from("<I", data, st)[0]
            strtab = data[st:st + n]
        self.symbols, self.byidx = [], {}
        i = 0
        while i < self.nsyms:                                    # sc_decode.py:142-153
            e = data[self.symptr + 18 * i: self.symptr + 18 * i + 18]
            if len(e) < 18:
                raise LoaderReject("symbol table truncated")
            if e[:4] == b"\0\0\0\0":
                so = struct.unpack_from("<I", e, 4)[0]
                name = strtab[so:].split(b"\0")[0].decode("latin-1")
            else:
                name = e[:8].split(b"\0")[0].decode("latin-1")
            value, scnum, _, sclass, numaux = struct.unpack_from("<IhHBB", e, 8)
            sym = dict(index=i, name=name, value=value, scnum=scnum, sclass=sclass)
            self.symbols.append(sym)
            self.byidx[i] = sym
            i += 1 + numaux

    def seg(self, name):                                         # pulsar_modules.py:166-170 (name[:8])
        return next((s for s in self.sections if s["name"][:8] == name[:8]), None)

    def nwords(self, name):                                      # :173-175
        s = self.seg(name)
        return 0 if s is None else s["size"] // s["ws"]


def dm32(sec, i):                                                # :178-179
    return int.from_bytes(sec["data"][5 * i:5 * i + 4], "big")


class FirstFit:
    """Address-ordered first fit from the low end (pulsar_modules.py:66-96, Heap.alloc)."""

    def __init__(self, base, size, reserved=()):
        self.free = [(base, size)]
        for a, n in reserved:
            self.take(a, n)

    def take(self, a, n):
        for k, (b, m) in enumerate(self.free):
            if b <= a and a + n <= b + m:
                rest = [(b, a - b)] if a > b else []
                rest += [(a + n, b + m - a - n)] if a + n < b + m else []
                self.free[k:k + 1] = rest
                return a
        raise LoaderReject(f"reservation 0x{a:x}+{n} does not fit")

    def alloc(self, n):
        if n < 1:
            return -1                                            # :81-82
        for b, m in self.free:
            if n <= m:
                return self.take(b, n)
        return -1



def relocate_section(obj, sec, base, lookup, map_syncout, sites):
    """Relocate one section (pulsar_modules.py:437-485, re-implemented)."""
    out = bytearray(sec["data"])
    segbase = base[sec["name"][:8]]
    for vaddr, symndx, rtype in sec["relocs"]:
        sym = obj.byidx.get(symndx)
        if sym is None:
            raise LoaderReject(f"relocation symbol index {symndx} invalid")   # KeyError upstream
        off = vaddr - sec["vaddr"]
        if rtype in (2, 6):
            p, nb = 6 * off + 3, 3
        elif rtype == 3:
            p, nb = 6 * off + 2, 4
        elif rtype == 4:
            p, nb = 5 * off, 4
        else:
            raise LoaderReject(f"unknown relocation type {rtype}")          # :449-450
        if sym["scnum"] == 0:
            val = lookup(sym["name"])
            if val < 0:
                raise LoaderReject(f"unresolved {sym['name']}")
        elif sym["scnum"] < 0:
            raise LoaderReject(f"unresolved {sym['name']}(abs)")             # :455-457
        else:
            ssec = obj.sections[sym["scnum"] - 1]
            nbase = base.get(ssec["name"][:8], -1)
            if nbase < 0:
                raise LoaderReject(f"{sym['name']}: {ssec['name']} not placed")  # :461-463
            val = nbase - ssec["vaddr"] + sym["value"]
        if val < 1:
            raise LoaderReject(f"unresolved {sym['name']}(=0)")            # :466-468
        if rtype == 6:
            val -= segbase + off
        field = int.from_bytes(out[p:p + nb], "big")
        if sym["scnum"] != 0:
            field -= sym["value"]                                           # :472-473
        val += field
        val, j = map_syncout(val)
        if j is not None and rtype == 3:
            sites.setdefault(("syncout", j), []).append(segbase + off)
        sites.setdefault((sec["name"][:8], sym["name"]), []).append(segbase + off)
        val &= (1 << (8 * nb)) - 1
        out[p:p + nb] = val.to_bytes(nb, "big")
    return bytes(out)


def check(path: str, connect: bool = False) -> dict:
    with open(path, "rb") as fh:
        data = fh.read()
    obj = Obj(data)
    rep: dict = {"schema": "lab.module.loadercheck.v1", "method": "reimplementation (no upstream code)"}
    # ModuleClass.__init__ (pulsar_modules.py:241-275)
    d = obj.seg("seg_desc")
    if obj.seg("seg_mod") is None or d is None:                  # :247-249
        raise LoaderReject("not a module (no seg_mod/seg_desc)")
    nd = d["size"] // 5
    num_in, num_a, num_s = dm32(d, 0), dm32(d, 1), dm32(d, 2)
    sync_c, async_c, flags = dm32(d, 3), dm32(d, 4), dm32(d, 5)
    size = {k: obj.nwords(k) for k in PM_SEGS + DM_SEGS}
    for k in NO_HEAP:                                            # :253-255
        if size[k]:
            raise LoaderReject(f"{k} needs a heap pluto does not have")
    pads = []
    for p in range(num_in + num_a + num_s):                      # :262-273 (missing words read as 0)
        w = 6 + 3 * p
        pads.append(tuple(dm32(d, w + k) if w + k < nd else 0 for k in range(3)))
    rep["desc"] = dict(numIn=num_in, numAsyncOut=num_a, numSyncOut=num_s, syncCycles=sync_c,
                       asyncCycles=async_c, flags=flags, pads=[[f"0x{v:08x}" for v in p] for p in pads])
    # resolve_libs (:285-311): every import must be an OS EXT symbol or inputN,
    # otherwise a vendor .ol library would be pulled in (we require none: Q9).
    os_syms = {k: v[1] for k, v in os_stub.OS_SYMBOLS.items()}
    missing = sorted({s["name"] for s in obj.symbols if s["scnum"] == 0
                      and s["name"] not in os_syms and not INPUT_RE.match(s["name"])})
    if missing:                                                  # :499-500
        raise LoaderReject(f"undefined external symbols {missing} (would need .ol libraries)")
    # _allocate (:496-533) with no libraries and no twin instance
    pm = FirstFit(*PM_HEAP, [os_stub.OS_PM_RESERVED])            # :374-380 (OS sections reserved)
    dm = FirstFit(*DM_HEAP, [os_stub.OS_DM_RESERVED])
    base = {}
    for k, h in (("seg_pmco", pm), ("seg_exit", pm), ("seg_asyn", pm), ("seg_dmda", dm)):
        base[k] = h.alloc(size[k])
    base["seg_mod"] = dm.alloc(size["seg_mod"])
    base["seg_sync"] = pm.alloc(size["seg_sync"])
    init_block, inda_block = pm.alloc(size["seg_init"]), dm.alloc(size["seg_inda"])
    base["seg_init"] = init_block if size["seg_init"] > 0 else -1
    base["seg_inda"] = inda_block if size["seg_inda"] > 0 else -1
    for k, v in base.items():                                    # :531-533
        if size.get(k, 0) > 0 and v < 0:
            raise LoaderReject(f"cannot allocate {k}")
    rep["placement"] = {k: v for k, v in base.items() if v >= 0}
    off_sync_out = 5 + 2 * num_a                                 # :279-280
    sync_slots = [-1] * num_s
    inputs: dict[int, int] = {}
    sites: dict[tuple, list] = {}
    dsp = os_stub.DSP_INDEX

    def lookup(name):                                            # :414-433
        m = INPUT_RE.match(name)
        if m:
            n = int(m.group(1))
            if n >= num_in:
                raise LoaderReject(f"{name} is an invalid input")      # :419-420
            return inputs.get(n, os_syms["_null"])               # :421-422
        return os_syms.get(name, -1)

    def map_syncout(addr):                                       # :487-493
        lo = base["seg_mod"] + off_sync_out
        if lo <= addr < lo + num_s:
            j = addr - lo
            return (sync_slots[j] if sync_slots[j] >= 0 else addr), j
        return addr, None

    def relocate(sec):                                           # :437-485
        return relocate_section(obj, sec, base, lookup, map_syncout, sites)

    def link():
        sites.clear()
        res = {}
        for k in ("seg_mod", "seg_pmco", "seg_exit", "seg_asyn", "seg_dmda", "seg_init", "seg_inda", "seg_sync"):
            s = obj.seg(k)                                       # order: :577-581
            if s is None or base.get(k, -1) < 0:
                continue
            res[k] = relocate(s)
        return res

    linked = link()
    sync = linked.get("seg_sync", b"")
    rep["seg_sync_relocated"] = [sync[i:i + 6].hex() for i in range(0, len(sync), 6)]
    modb = linked["seg_mod"]
    rep["seg_mod_relocated"] = [f"{int.from_bytes(modb[i:i + 4], 'big'):08x}" for i in range(0, len(modb), 5)]
    rep["sites"] = {f"{a}:{b}": [f"0x{x:04x}" for x in v] for (a, b), v in sorted(sites.items(), key=str)}
    # activation (:616-640): first module on this DSP -> SetValue _firstsync, patch own exit -> ret_sync
    ops = []
    if size["seg_sync"] > 0:
        exits = sites.get(("seg_sync", "ret_sync"), [])
        if not exits:
            raise LoaderReject("seg_sync has no ret_sync relocation: the chain could not be patched")
        if len(exits) > CODEBUF_LEN:
            raise LoaderReject("too many patch sites")
        entry_sym = next((s for s in obj.symbols if s["name"] == "sync"), None)   # :344-347
        entry = base["seg_sync"] + (entry_sym["value"] if entry_sym and entry_sym["scnum"] > 0 else 0)
        ops.append(["patch", [f"0x{x:04x}" for x in exits], f"0x{os_syms['ret_sync']:x}"])
        ops.append(["set", f"0x{os_syms['_firstsync']:x}", f"0x{entry:x}"])
        rep["entry"] = f"0x{entry:x}"
    if size["seg_asyn"] > 0 or size["seg_init"] > 0:
        ops.append(["sysmsg", 2])                                # :618-624
    rep["activation_ops"] = ops
    # data addresses touched by the relocated sync code (for the cycle model)
    pm_addrs = [base["seg_sync"] + i for i in range(len(sync) // 6)]
    dm_addrs = []
    for i in range(len(sync) // 6):
        w = int.from_bytes(sync[6 * i:6 * i + 6], "big")
        if (w >> 40) in (0xAE, 0xAF):
            a = w & 0xFFFFFFFF
            dm_addrs += [a, a + 1]                               # I7 in {0, 1} (double buffer)
    rep["pm_addrs"] = [f"0x{a:x}" for a in pm_addrs]
    rep["dm_addrs"] = sorted({f"0x{a:x}" for a in dm_addrs})
    if connect:
        # Same-DSP style wiring after load (link_input :716-731, alloc_sync_output :690-708):
        # input0 -> a 2-word host value slot, input1 -> another, Out -> sync slot.
        slot_in0, slot_in1 = dm.alloc(2), dm.alloc(2)            # set_in_pad :793-806 (2 words for sync pads)
        inputs[0], inputs[1] = slot_in0, slot_in1
        # bare PlutoDsp(stub, 1) of ff06f21 (0x20 apart); in the fork a bare PlutoDsp keeps sync_span 0x20 too
        # (f13e583 pulsar_modules.py:388), only Rack(board=) passes the board's span.
        tcb0 = os_stub.COMM_BASE + os_stub.TCB_SPAN * dsp
        sync_slots[0] = tcb0 - 4 + 2 * (3 + 1)                   # :384, :697-698
        rep["connect"] = {"input0": f"0x{slot_in0:x}", "input1": f"0x{slot_in1:x}",
                          "out_slot": f"0x{sync_slots[0]:x}"}
        patched = link()["seg_sync"]
        rep["seg_sync_connected"] = [patched[i:i + 6].hex() for i in range(0, len(patched), 6)]
        dm2 = []
        for i in range(len(patched) // 6):
            w = int.from_bytes(patched[6 * i:6 * i + 6], "big")
            if (w >> 40) in (0xAE, 0xAF):
                dm2 += [w & 0xFFFFFFFF, (w & 0xFFFFFFFF) + 1]
        rep["dm_addrs_connected"] = sorted({f"0x{a:x}" for a in dm2})
    return rep


SYNCPC_LIMIT = 0xC300                                            # pulsar_modules.py:47 (last DSP's block)
TCB_COUNT_BOOT = 3                                               # :384 (tcb_count after boot)

# Sync-block model of the studio path Rack(board=PULSAR2), by driver pin (module/SYNC-SLOTS.md, DOC-3P).
# 739a2a6 (= 6a1f116 = ff06f21 for this code): blocks 0x20 apart, pulsar_modules.py:46-47, :403-405,
#   refusal at base + 2*(count+1) + 1 >= limit (:739-740), slot base - 4 + 2*count (:741-742), limit =
#   next base or 0xC300 on DSP 5 (:752-757).
# f13e583: BoardType.sync_span, 0x40 on PULSAR2 (pulsar_boards.py:30), base = 0xC080 + span*d
#   (pulsar_modules.py:403-406, Rack :786), refusal at tcb_room() <= 0 (:740), slot as before (:742-743),
#   room = (limit - base - 2)//2 - count (:753-755), limit = base + span or 0xC300 on the last DSP
#   (:757-762). Boot sets the bases with sysmsg 0xB from the last DSP down (pulsar_loader.py:264-268).
SYNC_SPAN = {"739a2a6": 0x20, "f13e583": 0x40}
DRIVERS = tuple(SYNC_SPAN)
DEFAULT_DRIVER = "f13e583"                                       # module lane pin since round 7
PIN_DRIVER = {"ff06f21": "739a2a6", "6a1f116": "739a2a6", "f13e583": "f13e583"}   # upstream_harness.PINS


def _driver(driver: str | None) -> str:
    d = DEFAULT_DRIVER if driver is None else driver
    if d not in SYNC_SPAN:
        raise LoaderReject(f"unknown driver model {d!r} (known: {', '.join(DRIVERS)})")
    return d


def tcb_base(dsp: int, driver: str | None = None) -> int:
    """Base of DSP `dsp`'s sync block after boot (header at base+0..3, slot k at base + 4 + 2k)."""
    return os_stub.COMM_BASE + SYNC_SPAN[_driver(driver)] * dsp


def tcb_limit(dsp: int, driver: str | None = None) -> int:
    """Pulsar II only: DSP 5 is the last DSP (tcb_base_limit; 739a2a6 pulsar_modules.py:752-757,
    f13e583 :757-762)."""
    return SYNCPC_LIMIT if dsp == 5 else tcb_base(dsp, driver) + SYNC_SPAN[_driver(driver)]


def _block_full(dsp: int, count: int, driver: str | None) -> bool:
    """alloc_sync_output's refusal test with `count` = tcb_count before the new slot."""
    base, lim = tcb_base(dsp, driver), tcb_limit(dsp, driver)
    if _driver(driver) == "739a2a6":
        return base + 2 * (count + 1) + 1 >= lim                 # 739a2a6 :739-740
    return (lim - base - 2) // 2 - count <= 0                    # f13e583 tcb_room :740, :753-755


def sync_slot_capacity(dsp: int, driver: str | None = None) -> int:
    """Cross-DSP sync-out slots a DSP's block can hold after boot (module/SYNC-SLOTS.md):
    739a2a6: 12 on DSPs 0-4, 236 on DSP 5; f13e583: 28 on DSPs 0-4, 156 on DSP 5."""
    count = TCB_COUNT_BOOT
    while not _block_full(dsp, count, driver):
        count += 1
    return count - TCB_COUNT_BOOT


# Bus between the DSPs (f13e583 pulsard.py, not pulsar_modules; module/SYNC-SLOTS.md "Bus full"). A fresh slot
# needs room in the block (tcb_room) and on the bus: _fresh_slots = max(0, min(tcb_room, bus_words - 1 -
# pc_window - used)) (pulsard.py:353-356), used = slots on all DSPs past the 3 of boot; bus_words =
# int(30e6 / rate - 8 * nDSP - 29 - 67) (:358-360); pc_window = last PC playback slot anything may use - 0x180 + 1
# (:362-366). The refusal (:338-341) only comes while the block still has room; a full block gives "sync block
# full" (pulsar_modules). 739a2a6 has no bus check.
RATES = (32000, 44100, 48000, 88200, 96000)     # pulsard --rate takes 32000, 44100, 48000 (pulsard.py:2086)
DEFAULT_RATE = 44100
PC_WINDOW = {"stereo": 2, "bridge16": 18, "bridge64": 66, "glide": 74}   # 0x180-0x181, +16/+64 bridge, glide 0x1C9
DEFAULT_PC_WINDOW = 66                          # start_bridge with 64 channels (pulsard.py:649-670)
NUM_DSP_PULSAR2 = 6


def bus_words(rate: int, num_dsp: int = NUM_DSP_PULSAR2) -> int:
    """Words the bus carries in one sample (pulsard.py:358-360): Pulsar II 536 / 481 / 168 at 44.1 / 48 / 96 kHz."""
    return int(30e6 / rate - 8 * num_dsp - 29 - 67)


def bus_room(rate: int, pc_window: int, used: int) -> int:
    """How many more slots the bus allows (the second term of _fresh_slots, pulsard.py:356), may be <= 0."""
    return bus_words(rate) - 1 - pc_window - used


def slot_limit(dsp: int, driver: str | None = None, rate: int = DEFAULT_RATE, pc_window: int = DEFAULT_PC_WINDOW,
               used: int = 0) -> int:
    """Fresh slots DSP `dsp` can take for one module: the block capacity, and under f13e583 also the bus."""
    cap = sync_slot_capacity(dsp, driver)
    if _driver(driver) != "f13e583":
        return cap
    return min(cap, max(0, bus_room(rate, pc_window, used)))


# Async inputs (module/ASYNC-PADS.md phase 1; DOC-3P f13e583 pulsar_modules.py). A pad is async when
# type & 0xC000 == 0 (SYNC_PAD, :57). A host value is 1 word written by one "set" (a sync pad: 2 words, one
# "both" at f13e583, two "set" at 739a2a6) (set_in_pad :888-905). A wire from an async output k on another DSP
# gets a 1-word cell on the receiver and an export header on the source (_export_async :870-886); the lab
# also writes the source's current value into the cell at connect, as Sim2k does (docs/module_loading.md
# s.4.5 step 3; the fork does not, ASYNC-PADS.md OPEN-4).
SYNC_PAD = 0xC000


def pad_is_sync(pad_type: int) -> bool:
    return bool(pad_type & SYNC_PAD)


def host_value(pad_type: int, driver: str | None = None) -> tuple[int, list[str]]:
    """(cell words, op kinds) of one host value on an input pad, as set_in_pad (pulsar_modules.py:888-905)."""
    if not pad_is_sync(pad_type):
        return 1, ["set"]
    return 2, (["both"] if _driver(driver) == "f13e583" else ["set", "set"])


def async_header(dst_dsp: int, cell: int) -> int:
    """Export header of a cross-DSP async wire (_export_async pulsar_modules.py:874; module_loading.md s.4.5)."""
    return 0x20000000 | ((dst_dsp & 0xF) << 21) | ((dst_dsp & 0x10) << 14) | (cell & 0x1FFFF)


def async_wire_ops(src_dsp: int, src_seg_mod: int, k: int, dst_dsp: int, cell: int, list_addr: int, value: int,
                   headers_before: list[int] | None = None) -> list[tuple]:
    """Ops of a wire from async output k of a module at src_seg_mod on src_dsp to an input on dst_dsp whose
    receiver cell is `cell`: the new header list at list_addr, the export word (n << 20) | list_addr
    (:880-885), then the lab's value copy into the cell (Sim2k step 3). The input link itself is
    link_image(inputs={i: cell}) (link_input :765-776). Same DSP: no ops, the input is src_seg_mod + 5 + 2k."""
    if src_dsp == dst_dsp:
        return []
    lst = list(headers_before or []) + [async_header(dst_dsp, cell)]
    return [("data", src_dsp, list_addr, lst), ("set", src_dsp, src_seg_mod + 6 + 2 * k, (len(lst) << 20) | list_addr),
            ("set", dst_dsp, cell, value & 0xFFFFFFFF)]


def parse_shared(spec: str | None, num_s: int | None = None) -> list[int] | None:
    """--shared-outputs: `all` (None), `none` ([]) or a comma list of output indices."""
    if spec is None or spec == "all":
        return None
    if spec == "none":
        return []
    out = []
    for t in spec.split(","):
        if not re.fullmatch(r"0|[1-9]\d*", t):
            raise ValueError(f"--shared-outputs: {t!r} is not an output index")
        out.append(int(t))
    if len(set(out)) != len(out):
        raise ValueError("--shared-outputs: duplicate output index")
    return out


def place(heap: FirstFit, n: int, want: int | None, what: str) -> int:
    """First fit (Heap.alloc) after reserving every free word below `want`, so the block lands at `want`."""
    if want is not None:
        for b, m in list(heap.free):
            if b < want:
                heap.take(b, min(m, want - b))
    a = heap.alloc(n)
    if a < 0 or want is not None and a != want:
        raise LoaderReject(f"{what}: {n} words do not fit at 0x{want if want is not None else 0:x}")
    return a


def module_set_value(obj: "Obj", base: dict, name: str, index: int, value: int) -> list:
    """ModuleSetValue as the pin models it (f13e583 pulsar_modules.py:911-920, _find_sym :199-204):
    the first symbol named exactly `name` with storage class C_EXT (2); it must be defined (scnum > 0)
    in a DM section that is placed; the address is section base + (value - vaddr) + index, in DM words.
    There is no bounds check: any index gives an address (module/TABLES.md). One plain SetValue."""
    sym = next((s for s in obj.symbols if s["name"] == name and s["sclass"] == 2), None)
    if sym is None or sym["scnum"] <= 0:
        raise LoaderReject(f"no EXT symbol {name}")
    sec = obj.sections[sym["scnum"] - 1]
    if sec["space"] != "DM" or base.get(sec["name"][:8], -1) < 0:
        raise LoaderReject(f"{name} is not in a loaded DM section")
    return ["set", f"0x{base[sec['name'][:8]] + sym['value'] - sec['vaddr'] + index:04x}", f"0x{value & 0xFFFFFFFF:08x}"]


def link_image(path: str, pm_base: int | None = None, dm_base: int | None = None,
               inputs: dict[int, int] | None = None, dsp: int = os_stub.DSP_INDEX,
               shared: list[int] | None = None, driver: str | None = None, rate: int = DEFAULT_RATE,
               pc_window: int = DEFAULT_PC_WINDOW, used: int = 0, values: dict[int, int] | None = None,
               tables: list[tuple[str, int, int]] | None = None) -> dict:
    """Load host-only at a placement, link inputs, allocate sync-out slots; return the image.

    Same semantics as check() (pulsar_modules.py _allocate :496-533, relocate :437-485, link_input
    :716-731, alloc_sync_output :690-708, activation :616-640), for modules with seg_sync and seg_mod
    only. The input words in seg_mod and every input/sync-out site carry the linked addresses.

    `shared`: the sync outputs that get a slot in the DSP's sync block, in ascending order. The driver
    allocates one only for an output read on another DSP or by the PC (Rack.connect / share_sync_output,
    fork 739a2a6 pulsar_modules.py:799-835, f13e583 :802-840); any other output keeps its own seg_mod word
    (_map_syncout, 739a2a6 :515-521, f13e583 :516-522). None (default) = every output, the worst case.

    `driver`: the sync-block model, DRIVERS (default DEFAULT_DRIVER = f13e583). It changes the slot
    addresses and the capacity only (module/SYNC-SLOTS.md).

    `tables`: (symbol, index, value) host writes through module_set_value after the load, in order
    (module/TABLES.md); each is listed in `table_ops` and, if it lands in seg_mod, written there."""
    with open(path, "rb") as fh:
        data = fh.read()
    obj = Obj(data)
    d = obj.seg("seg_desc")
    if obj.seg("seg_mod") is None or d is None:
        raise LoaderReject("not a module (no seg_mod/seg_desc)")
    num_in, num_a, num_s = dm32(d, 0), dm32(d, 1), dm32(d, 2)
    size = {k: obj.nwords(k) for k in PM_SEGS + DM_SEGS}
    others = sorted(k for k, v in size.items() if v and k not in ("seg_sync", "seg_mod"))
    if others or num_a:
        raise LoaderReject(f"link_image handles seg_sync + seg_mod sync modules only (has {others}, nA {num_a})")
    if size["seg_sync"] < 1:
        raise LoaderReject("no seg_sync")
    if not 0 <= dsp <= 5:
        raise LoaderReject("dsp must be 0..5")
    os_syms = {k: v[1] for k, v in os_stub.OS_SYMBOLS.items()}
    missing = sorted({s["name"] for s in obj.symbols if s["scnum"] == 0
                      and s["name"] not in os_syms and not INPUT_RE.match(s["name"])})
    if missing:
        raise LoaderReject(f"undefined external symbols {missing} (would need .ol libraries)")
    nd = d["size"] // 5
    pad_types = [dm32(d, 6 + 3 * p) if 6 + 3 * p < nd else 0 for p in range(num_in)]
    inputs = dict(inputs or {})
    values = dict(values or {})
    if set(values) & set(inputs):
        raise LoaderReject(f"inputs {sorted(set(values) & set(inputs))} have both a wire and a host value")
    for i in values:
        if not 0 <= i < num_in:
            raise LoaderReject(f"input{i} is an invalid input (numIn {num_in})")
    for i, a in inputs.items():
        if not 0 <= i < num_in:
            raise LoaderReject(f"input{i} is an invalid input (numIn {num_in})")
        if not 0 < a < 0x10000:                                  # sysmsg 6 patches the low 16 bits
            raise LoaderReject(f"input{i} address 0x{a:x} outside 1..0xFFFF")
    pm = FirstFit(*PM_HEAP, [os_stub.OS_PM_RESERVED])
    dm = FirstFit(*DM_HEAP, [os_stub.OS_DM_RESERVED])
    base = {"seg_mod": place(dm, size["seg_mod"], dm_base, "seg_mod"),
            "seg_sync": place(pm, size["seg_sync"], pm_base, "seg_sync")}
    off_sync_out = 5 + 2 * num_a
    value_ops = []
    for i in sorted(values):                                     # set_in_pad after the load: cells first fit
        n, kinds = host_value(pad_types[i], driver)
        cell = dm.alloc(n)
        if cell < 0:
            raise LoaderReject(f"no DM for the value of input{i}")
        inputs[i] = cell
        v = values[i] & 0xFFFFFFFF
        value_ops += [[kinds[0], f"0x{cell:04x}", f"0x{v:08x}"]] + \
            ([["set", f"0x{cell + 1:04x}", f"0x{v:08x}"]] if len(kinds) == 2 else [])
    want = list(range(num_s)) if shared is None else sorted(shared)
    if len(set(want)) != len(want) or any(not 0 <= j < num_s for j in want):
        raise LoaderReject(f"shared outputs {want} are not distinct indices below numSyncOut {num_s}")
    driver = _driver(driver)
    if rate not in RATES or not 2 <= pc_window <= 0x80 or used < 0:
        raise LoaderReject(f"rate {rate} (one of {RATES}), pc_window {pc_window} (2..128) or used {used} out of range")
    cap = sync_slot_capacity(dsp, driver)
    bus = max(0, bus_room(rate, pc_window, used))
    if driver == "f13e583" and len(want) > bus and bus < cap:     # the slot after `bus` fails first on the bus
        raise LoaderReject(f"DSP{dsp}: the bus between the DSPs is full at {rate} Hz: {len(want)} sync outputs need a "
                           f"slot, the bus has room for {bus} (bus_words "
                           f"{bus_words(rate)} - 1 - pc_window {pc_window} - used {used}; module/SYNC-SLOTS.md)")
    if len(want) > cap:
        raise LoaderReject(f"DSP{dsp}: sync block full: {len(want)} of {num_s} sync outputs need a slot, "
                           f"the block holds {cap} (driver {driver}); only outputs read on another DSP "
                           "need one (--shared-outputs, module/SYNC-SLOTS.md)")
    tbase, count = tcb_base(dsp, driver), TCB_COUNT_BOOT
    slots = [base["seg_mod"] + off_sync_out + j for j in range(num_s)]   # own word (_map_syncout, slot -1)
    for j in want:
        if _block_full(dsp, count, driver):
            raise LoaderReject(f"DSP{dsp}: sync block full")       # unreachable after the capacity test
        count += 1
        slots[j] = tbase - 4 + 2 * count                         # 739a2a6 :742, f13e583 :743
    sites: dict = {}

    def lookup(name):
        m = INPUT_RE.match(name)
        if m:
            n = int(m.group(1))
            if n >= num_in:
                raise LoaderReject(f"{name} is an invalid input")
            return inputs.get(n, os_syms["_null"])
        return os_syms.get(name, -1)

    def map_syncout(addr):
        lo = base["seg_mod"] + off_sync_out
        if lo <= addr < lo + num_s:
            return slots[addr - lo], addr - lo
        return addr, None

    modb = bytearray(relocate_section(obj, obj.seg("seg_mod"), base, lookup, map_syncout, sites))
    sync = relocate_section(obj, obj.seg("seg_sync"), base, lookup, map_syncout, sites)
    if not sites.get(("seg_sync", "ret_sync")):
        raise LoaderReject("seg_sync has no ret_sync relocation: the chain could not be patched")
    entry_sym = next((s for s in obj.symbols if s["name"] == "sync"), None)
    entry = base["seg_sync"] + (entry_sym["value"] if entry_sym and entry_sym["scnum"] > 0 else 0)
    priv = next((s for s in obj.symbols if s["name"] == "_priv" and s["scnum"] > 0), None)
    nmod = size["seg_mod"]
    table_ops = [module_set_value(obj, base, n, e, v) for n, e, v in (tables or [])]
    for _, ad, v in table_ops:
        k = int(ad, 16) - base["seg_mod"]
        if 0 <= k < nmod:
            modb[5 * k:5 * k + 4] = int(v, 16).to_bytes(4, "big")
    return {
        "schema": "lab.module.image.v1",
        "module": os.path.basename(path),
        "dsp": dsp,
        "entry": f"0x{entry:04x}",
        "ret_sync": f"0x{os_syms['ret_sync']:04x}",
        "seg_sync": {"base": f"0x{base['seg_sync']:04x}",
                     "words": [sync[i:i + 6].hex() for i in range(0, len(sync), 6)]},
        "seg_mod": {"base": f"0x{base['seg_mod']:04x}",
                    "words": [f"{int.from_bytes(modb[i:i + 4], 'big'):08x}" for i in range(0, len(modb), 5)]},
        "inputs": {f"input{i}": f"0x{inputs.get(i, os_syms['_null']):04x}" for i in range(num_in)},
        "input_kinds": {f"input{i}": "sync" if pad_is_sync(pad_types[i]) else "async" for i in range(num_in)},
        "value_ops": value_ops,
        "table_ops": table_ops,
        "outputs": {f"_out{j}": f"0x{slots[j]:04x}" for j in range(num_s)},
        "private": {"base": f"0x{base['seg_mod'] + priv['value']:04x}" if priv else None,
                    "words": nmod - priv["value"] if priv else 0},
        "exit_sites": [f"0x{a:04x}" for a in sites[("seg_sync", "ret_sync")]],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("module")
    ap.add_argument("--connect", action="store_true")
    a = ap.parse_args(argv)
    try:
        rep = check(a.module, a.connect)
        rep["ok"] = True
        rc = 0
    except (LoaderReject, OSError) as e:
        rep = {"ok": False, "reject": str(e)}
        rc = 1
    json.dump(rep, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return rc


if __name__ == "__main__":
    sys.exit(main())
