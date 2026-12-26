#!/usr/bin/env python3
"""Independent reader / validator for plain 0x521c SCOPE-style modules.

Written separately from coff21k.py (no shared code) so that a writer bug is
not mirrored by the reader. It parses the container straight from FORMAT.md,
then checks module-level rules (SCOPE seg_* conventions, DOC-3P) and the
contract v0.2 instruction forms at every relocation site. Read-only; refuses
anything but the plain magic.

Usage: read_module.py FILE.dsp   -> JSON facts on stdout, exit 1 if any error.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys

PLAIN = 0x521C
ALLOWED_IMPORTS = re.compile(r"^(input\d+|ret_sync)$")   # Q9: OS EXT + inputN only, no .ol code


def u16(b, o):
    return b[o] | (b[o + 1] << 8)


def u32(b, o):
    return b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)


def s16(b, o):
    v = u16(b, o)
    return v - 0x10000 if v & 0x8000 else v


def cstr(raw):
    n = raw.find(b"\0")
    return (raw if n < 0 else raw[:n]).decode("ascii", "replace")


class Reader:
    def __init__(self, data: bytes):
        self.d = data
        self.errors: list[str] = []
        self.facts: dict = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}

    def err(self, msg):
        self.errors.append(msg)

    def need(self, off, n, what):
        if off < 0 or off + n > len(self.d):
            raise ValueError(f"{what} at {off}+{n} outside file of {len(self.d)} bytes")

    # ---------------------------------------------------------------- container
    def parse(self):
        d = self.d
        self.need(0, 20, "file header")
        magic = u16(d, 0)
        if magic != PLAIN:
            raise ValueError(f"magic 0x{magic:04x} is not the plain 0x521c form; nothing else is read")
        nscns, timdat, symptr, nsyms, opthdr, flags = u16(d, 2), u32(d, 4), u32(d, 8), u32(d, 12), u16(d, 16), u16(d, 18)
        self.facts["header"] = dict(magic=f"0x{magic:04x}", nscns=nscns, timdat=timdat, symptr=symptr,
                                    nsyms=nsyms, opthdr=opthdr, flags=f"0x{flags:04x}")
        if opthdr != 16:
            self.err(f"opthdr {opthdr} != 16")
        elif any(d[20:36]):
            self.err("optional header not zero in a plain original module")
        if flags != 0:
            self.err(f"file flags 0x{flags:04x}: a relocatable module has 0")
        # string table
        st = symptr + 18 * nsyms
        self.need(st, 4, "string table length")
        stlen = u32(d, st)
        self.need(st, stlen, "string table")
        if st + stlen != len(d):
            self.err("string table does not end at EOF")
        strtab = d[st:st + stlen]

        def name8(raw):
            if raw[:4] == b"\0\0\0\0":
                o = u32(raw, 4)
                if not 4 <= o < len(strtab):
                    raise ValueError("string table offset out of range")
                return cstr(strtab[o:])
            return cstr(raw)

        self.secs = []
        spans = []
        base = 20 + opthdr
        for i in range(nscns):
            o = base + 40 * i
            self.need(o, 40, f"section header {i + 1}")
            s = dict(index=i + 1, name=name8(d[o:o + 8]), paddr=u32(d, o + 8), vaddr=u32(d, o + 12),
                     size=u32(d, o + 16), scnptr=u32(d, o + 20), relptr=u32(d, o + 24), lnnoptr=u32(d, o + 28),
                     nreloc=u16(d, o + 32), nlnno=u16(d, o + 34), flags=u32(d, o + 36))
            if s["flags"] not in (1, 2):
                self.err(f"{s['name']}: flags 0x{s['flags']:x} is neither PM (1) nor DM (2)")
            s["ws"] = 6 if s["flags"] & 1 else 5
            if s["size"] % s["ws"]:
                self.err(f"{s['name']}: size {s['size']} not a multiple of {s['ws']}")
            if s["paddr"] or s["vaddr"]:
                self.err(f"{s['name']}: paddr/vaddr must be 0 in a relocatable object")
            if s["lnnoptr"] or s["nlnno"]:
                self.err(f"{s['name']}: line numbers present")
            self.need(s["scnptr"], s["size"], f"{s['name']} data")
            s["data"] = d[s["scnptr"]:s["scnptr"] + s["size"]]
            if s["size"]:
                spans.append((s["scnptr"], s["scnptr"] + s["size"], s["name"] + " data"))
            s["relocs"] = []
            if s["nreloc"]:
                self.need(s["relptr"], 10 * s["nreloc"], f"{s['name']} relocations")
                spans.append((s["relptr"], s["relptr"] + 10 * s["nreloc"], s["name"] + " relocs"))
                for r in range(s["nreloc"]):
                    ro = s["relptr"] + 10 * r
                    s["relocs"].append((u32(d, ro), u32(d, ro + 4), u16(d, ro + 8)))
            self.secs.append(s)
        hdr_end = base + 40 * nscns
        first = min((a for a, _, _ in spans), default=hdr_end)
        if first != hdr_end:
            self.err("section headers do not end at the first section data")
        spans.append((symptr, st, "symbols"))
        spans.sort()
        for (a0, a1, n0), (b0, b1, n1) in zip(spans, spans[1:]):
            if b0 < a1:
                self.err(f"{n0} overlaps {n1}")
        # symbols
        self.syms = []
        i = 0
        while i < nsyms:
            o = symptr + 18 * i
            self.need(o, 18, "symbol")
            sy = dict(index=i, name=name8(d[o:o + 8]), value=u32(d, o + 8), scnum=s16(d, o + 12),
                      type=u16(d, o + 14), sclass=d[o + 16], numaux=d[o + 17])
            self.syms.append(sy)
            i += 1 + sy["numaux"]
        self.byidx = {s["index"]: s for s in self.syms}
        self.facts["sections"] = [{k: s[k] for k in ("index", "name", "size", "nreloc", "flags")} for s in self.secs]
        self.facts["symbols"] = [{k: s[k] for k in ("name", "value", "scnum", "sclass")} for s in self.syms]

    def sec(self, name):
        return next((s for s in self.secs if s["name"] == name), None)

    @staticmethod
    def pm(s, i):
        return int.from_bytes(s["data"][6 * i:6 * i + 6], "big")

    @staticmethod
    def dm(s, i):
        return int.from_bytes(s["data"][5 * i:5 * i + 4], "big")

    # ---------------------------------------------------------------- module rules
    def check_module(self):
        f = self.facts
        for need in ("seg_mod", "seg_desc", "seg_name", "seg_sync"):
            if self.sec(need) is None:
                self.err(f"missing {need}")
        if self.errors:
            return
        for bad in ("seg_mod2", "seg_mod3", "seg_dmd2", "seg_dmd3", "sram_mod", "sram_com", "seg_id"):
            if self.sec(bad) is not None:
                self.err(f"section {bad} must not be present")
        names = {s["name"] for s in self.secs}
        allowed = {"seg_mod", "seg_desc", "seg_name", "seg_sync"}
        if names - allowed:
            self.err(f"unexpected sections {sorted(names - allowed)}")
        for nm, space in (("seg_sync", 1), ("seg_mod", 2), ("seg_desc", 2), ("seg_name", 2)):
            if self.sec(nm)["flags"] != space:
                self.err(f"{nm} in wrong memory space")
        desc = self.sec("seg_desc")
        dw = [self.dm(desc, i) for i in range(desc["size"] // 5)]
        if any(desc["data"][5 * i + 4] for i in range(len(dw))):
            self.err("seg_desc low byte of a 40-bit word is not zero")
        if len(dw) < 6:
            self.err("seg_desc shorter than 6 words")
            return
        n_in, n_a, n_s, sync_c, async_c, flags = dw[:6]
        npads = n_in + n_a + n_s
        if len(dw) != 6 + 3 * npads + (3 if flags & 0x01000000 else 0):
            self.err(f"seg_desc has {len(dw)} words, expected {6 + 3 * npads}")
        pads = [dict(type=dw[6 + 3 * p], min=dw[7 + 3 * p], max=dw[8 + 3 * p]) for p in range(npads)
                if 8 + 3 * p < len(dw)]
        f.update(numIn=n_in, numAsyncOut=n_a, numSyncOut=n_s, syncCycles=sync_c, asyncCycles=async_c,
                 flags=flags, pads=[{k: f"0x{v:08x}" for k, v in p.items()} for p in pads])
        nm = self.sec("seg_name")
        chars = [self.dm(nm, i) for i in range(nm["size"] // 5)]
        if any(c > 0x7F for c in chars):
            self.err("seg_name word holds more than one ASCII byte")
        strs = "".join(chr(c) if c else "\0" for c in chars).split("\0")
        if strs and strs[-1] == "":
            strs.pop()
        else:
            self.err("seg_name not NUL-terminated")
        f["names"] = strs
        if len(strs) != 2 + 2 * npads:
            self.err(f"seg_name has {len(strs)} strings, expected {2 + 2 * npads}")
        sync = self.sec("seg_sync")
        n = sync["size"] // 6
        words = [self.pm(sync, i) for i in range(n)]
        f["seg_sync"] = [f"{w:012x}" for w in words]
        f["seg_sync_words"] = n
        if sync_c < n:
            self.err(f"syncCycles {sync_c} below the seg_sync length {n}")
        if async_c != 0 or self.sec("seg_asyn") is not None:
            self.err("unexpected async code")
        mod = self.sec("seg_mod")
        f["seg_mod_words"] = mod["size"] // 5
        if mod["size"] // 5 != 6 + 2 * n_a + n_s + n_in:
            self.err("seg_mod size differs from 6 + 2nA + nS + nIn (no preset/state words expected)")
        # exit convention: JUMP (DB) third from last, relocated against ret_sync (type 2)
        exits = [i for i, w in enumerate(words) if (w >> 40) == 0x06]
        if exits != [n - 3]:
            self.err(f"seg_sync exit JUMP (DB) at {exits}, expected [{n - 3}]")
        # relocations and the instruction forms at each site
        imports = set()
        ret_sites = 0
        for s in self.secs:
            for vaddr, symndx, rtype in s["relocs"]:
                sy = self.byidx.get(symndx)
                if sy is None:
                    self.err(f"{s['name']}: relocation symbol index {symndx} invalid")
                    continue
                if vaddr >= s["size"] // s["ws"]:
                    self.err(f"{s['name']}: relocation at word {vaddr} outside section")
                    continue
                if rtype not in (2, 3, 4, 6):
                    self.err(f"{s['name']}: relocation type {rtype} unknown to the loader")
                if s["flags"] == 1 and rtype not in (2, 3, 6) or s["flags"] == 2 and rtype != 4:
                    self.err(f"{s['name']}: relocation type {rtype} does not fit the section space")
                if sy["scnum"] == 0:
                    imports.add(sy["name"])
                elif sy["scnum"] < 0 or sy["scnum"] > len(self.secs):
                    self.err(f"symbol {sy['name']}: scnum {sy['scnum']} unusable")
                if s["name"] == "seg_sync":
                    w = words[vaddr]
                    top = w >> 40
                    if rtype == 3:
                        # Type 15 DM via I7, read (0xAE) or write (0xAF): DOC-3P Q13 / TR p. A-66
                        if top not in (0xAE, 0xAF):
                            self.err(f"seg_sync[{vaddr}]: type-3 site is not DM(data32, I7) (top byte 0x{top:02x})")
                        field = w & 0xFFFFFFFF
                    elif rtype == 2:
                        if top != 0x06 or not (w >> 26) & 1:
                            self.err(f"seg_sync[{vaddr}]: type-2 site is not a direct JUMP (DB)")
                        field = w & 0xFFFFFF
                    else:
                        self.err(f"seg_sync[{vaddr}]: relocation type {rtype} not expected in this kernel")
                        field = 0
                    expect = sy["value"] if sy["scnum"] > 0 else 0
                    if field != expect:
                        self.err(f"seg_sync[{vaddr}]: field 0x{field:x} != sym.value+addend 0x{expect:x}")
                    if sy["name"] == "ret_sync":
                        ret_sites += 1
                        if rtype != 2 or vaddr != n - 3:
                            self.err("ret_sync relocation is not on the exit jump")
        if ret_sites != 1:
            self.err(f"{ret_sites} ret_sync relocations, expected exactly 1 (chain patching, module_loading §0.4)")
        for imp in sorted(imports):
            if not ALLOWED_IMPORTS.match(imp):
                self.err(f"import {imp} is neither inputN nor ret_sync (no vendor library code allowed, Q9)")
            m = re.match(r"input(\d+)$", imp)
            if m and int(m.group(1)) >= n_in:
                self.err(f"{imp} >= numIn")
        f["imports"] = sorted(imports)
        sym_entry = next((s for s in self.syms if s["name"] == "sync"), None)
        if sym_entry is None or sym_entry["scnum"] != self.sec("seg_sync")["index"] or sym_entry["value"] != 0:
            self.err("symbol 'sync' must mark seg_sync word 0")


def read(path: str) -> tuple[dict, list[str]]:
    with open(path, "rb") as fh:
        data = fh.read()
    r = Reader(data)
    try:
        r.parse()
        r.check_module()
    except ValueError as e:
        r.err(str(e))
    return r.facts, r.errors


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: read_module.py FILE", file=sys.stderr)
        return 2
    facts, errors = read(argv[0])
    facts["errors"] = errors
    json.dump(facts, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
