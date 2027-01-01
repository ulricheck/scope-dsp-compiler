#!/usr/bin/env python3
"""Independent reader / validator for plain 0x521c SCOPE-style modules.

Written separately from coff21k.py (no shared code) so that a writer bug is
not mirrored by the reader. It parses the container straight from FORMAT.md,
then checks module-level rules (SCOPE seg_* conventions, DOC-3P) and the
contract v0.2 instruction forms at every relocation site. Read-only; refuses
anything but the plain magic.

Usage: read_module.py FILE.dsp [--abi KERNEL.abi]  -> JSON facts on stdout, exit 1 if any error.

G4 kernel modules (MODULE-PACKAGING.md s.4): every relocation site, the pads,
the private region (_priv) and its circ pointers are checked; --abi re-reads the
kernel .abi independently and compares pads, names and the private layout.
G4-A4 (s.9): with --abi, private words past the s.2 slot layout are scratch words:
each must be 0, referenced only by Type 14 DM(_priv + k), written and read, and the
scratch words must follow the layout without a gap (facts private.scratch).
IR-SUBSET-V15 s.3: an .abi `local <addr> <N>` line makes the last N private words a local
area (0, referenced only by Type 14 or Type 17 I/B = _priv + k, gaps allowed; it starts at the
lowest Type 17 offset past the layout, else after the MODE1 save word, else after the last
referenced word; facts private.local).
IR-SUBSET-V16 s.3: a Type 14 MODE1 access to _priv + k needs an .abi `mode1save` line; k is the
last scratch word, written once by DM(_priv + k) = MODE1 and read by MODE1 = DM(_priv + k)
(facts private.mode1save).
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
        nmod = mod["size"] // 5
        mw = [self.dm(mod, i) for i in range(nmod)]
        f["seg_mod_words"] = nmod
        base = 6 + 2 * n_a + n_s + n_in
        priv = next((s for s in self.syms if s["name"] == "_priv"), None)
        priv_lo = priv_n = 0
        if priv is not None:
            if priv["scnum"] != mod["index"] or priv["sclass"] != 3 or priv["value"] != base:
                self.err(f"_priv must be a STAT seg_mod symbol at word {base} (6 + 2nA + nS + nIn)")
            priv_lo, priv_n = base, nmod - base
            if priv_n < 1:
                self.err("_priv defined but seg_mod has no private words")
        elif nmod != base:
            self.err("seg_mod size differs from 6 + 2nA + nS + nIn and there is no _priv region")
        f["private"] = {"base": priv_lo, "words": max(priv_n, 0)}
        out_lo = 5 + 2 * n_a
        # WRITER.md s.8.5: output pairs. 2 or more _out<j> at out_lo + 2j and 2 x as many declared sync
        # outputs; each odd declared output is the pair's second word (name <name>_w2, same pad type).
        outsyms = sorted((s for s in self.syms if re.fullmatch(r"_out\d+", s["name"]) and s["scnum"] > 0),
                         key=lambda s: int(s["name"][4:]))
        stride = 1
        if len(outsyms) >= 2 and n_s == 2 * len(outsyms) and \
                all(s["name"] == f"_out{j}" and s["value"] == out_lo + 2 * j for j, s in enumerate(outsyms)):
            stride = 2
            f["output_pairs"] = True
            pnames, pdesc = f.get("names", []), f.get("pads", [])
            for j in range(len(outsyms)):
                p0, p1 = n_in + n_a + 2 * j, n_in + n_a + 2 * j + 1
                if 3 + 2 * p1 < len(pnames) and pnames[2 + 2 * p1] != pnames[2 + 2 * p0] + "_w2":
                    self.err(f"output pair {j}: declared output {2 * j + 1} is not named {pnames[2 + 2 * p0]}_w2")
                if p1 < len(pdesc) and pdesc[p1] != pdesc[p0]:
                    self.err(f"output pair {j}: the second word's pad type differs")
        self.out_stride = stride
        self.tables = []
        for sy in self.syms:
            if sy["scnum"] <= 0 or sy["name"] in ("sync", "_priv"):
                continue
            if re.fullmatch(r"[A-Za-z_]\w*\.[A-Za-z_]\w*", sy["name"], re.ASCII):
                # WRITER.md s.8.4: a param_array table symbol <instance>.<slot>, C_EXT in seg_mod, private
                if sy["scnum"] != mod["index"] or sy["sclass"] != 2 or not priv_lo <= sy["value"] < priv_lo + priv_n:
                    self.err(f"table symbol {sy['name']} must be a C_EXT seg_mod symbol on a private word")
                self.tables.append((sy["name"], sy["value"]))
                continue
            m = re.fullmatch(r"_out(\d*)", sy["name"])
            if m is None:
                self.err(f"defined symbol {sy['name']} is not sync, _out<j>, _priv or <instance>.<slot>")
                continue
            j = int(m.group(1)) if m.group(1) else 0
            if sy["scnum"] != mod["index"] or sy["value"] != out_lo + stride * j or stride * j >= n_s:
                self.err(f"{sy['name']} must mark seg_mod sync-out word {out_lo + stride * j} (j < numSyncOut)")
        names = [sy["name"] for sy in self.syms]
        for a in names:
            if len(a) == 8 and any(b != a and b.startswith(a) for b in names):
                self.err(f"symbol {a} is a prefix of another symbol: the native 8-character match is ambiguous")
        if len(set(names)) != len(names):
            self.err("duplicate symbol names")
        if self.tables:
            f["tables"] = [{"symbol": n, "seg_mod_word": v, "off": v - priv_lo} for n, v in self.tables]
        # pads (FORMAT.md 8.2; HYP-P3 ranges for f32)
        # async inputs (module/ASYNC-PADS.md phase 1): 0x0001 int, 0x0002 float, 0x000E MIDI (inputs only)
        async_in = set()
        for p, pd in enumerate(pads):
            if p < n_in and pd["type"] in (0x0001, 0x0002, 0x000E):
                async_in.add(p)
                if pd["type"] == 0x0002 and (pd["min"], pd["max"]) != (0xBF800000, 0x3F800000):
                    self.err(f"pad {p}: f32 range is not -1.0f..1.0f")
                elif pd["type"] == 0x000E and (pd["min"], pd["max"]) != (0, 0xFFFFFFFF):
                    self.err(f"pad {p}: MIDI range is not 0..0xFFFFFFFF")
                elif pd["type"] == 0x0001 and s32(pd["min"]) > s32(pd["max"]):
                    self.err(f"pad {p}: min > max")
            elif pd["type"] not in (0x8001, 0x8002):
                self.err(f"pad {p}: type 0x{pd['type']:x} is not a sync i32 (0x8001) or f32 (0x8002) pad"
                         " (or an async input 0x0001 / 0x0002 / 0x000E)")
            elif pd["type"] == 0x8002 and (pd["min"], pd["max"]) != (0xBF800000, 0x3F800000):
                self.err(f"pad {p}: f32 range is not -1.0f..1.0f")
            elif pd["type"] == 0x8001 and s32(pd["min"]) > s32(pd["max"]):
                self.err(f"pad {p}: min > max")
        sync_sym = next((s for s in self.syms if s["name"] == "sync"), None)
        # relocations and the instruction forms at each site
        imports = set()
        ret_sites = []
        self.priv_sites = []                     # (seg_sync word, top byte, private offset) for check_abi
        self.mode1_sites = []                    # the Type 14 MODE1 accesses among them (IR-SUBSET-V16 s.3)
        mod_rel = {}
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
                name = sy["name"]
                if s["name"] == "seg_mod":
                    if vaddr in mod_rel:
                        self.err(f"seg_mod[{vaddr}]: two relocations")
                    mod_rel[vaddr] = (name, mw[vaddr] if vaddr < nmod else 0)
                    continue
                if s["name"] != "seg_sync":
                    self.err(f"{s['name']}: relocations are not expected in this section")
                    continue
                w = words[vaddr]
                top = w >> 40
                at = f"seg_sync[{vaddr}] {name}"
                if rtype == 2:
                    field = w & 0xFFFFFF
                    if top != 0x06:
                        self.err(f"{at}: type-2 site is not a Type 8 direct JUMP/CALL")
                    if name == "ret_sync":
                        ret_sites.append(vaddr)
                        if (w >> 39) & 1 or (w >> 33) & 0x1F != 31 or not (w >> 26) & 1 or field != 0:
                            self.err(f"{at}: the exit is not an unconditional JUMP ret_sync (DB) with field 0")
                        if vaddr + 2 >= n:
                            self.err(f"{at}: the exit jump has no two delay slots")
                    elif name == "sync":
                        if sy is not sync_sym or field >= n:
                            self.err(f"{at}: internal target 0x{field:x} outside seg_sync")
                    else:
                        self.err(f"{at}: type-2 relocation against neither ret_sync nor sync")
                elif rtype == 3:
                    field = w & 0xFFFFFFFF
                    if re.fullmatch(r"input\d+", name):
                        if int(name[5:]) in async_in:
                            # async input: Type 14 Rn = DM(input) only (top 0x10, UREG column 0; TR p. A-63)
                            if top != 0x10 or ((w >> 32) & 0xFF) >> 4 != 0 or field != 0:
                                self.err(f"{at}: async input site is not Rn = DM(input) (Type 14) with field 0 "
                                         f"(top 0x{top:02x})")
                        # Type 15 DM read via I7 (0xAE): DOC-3P Q13 / TR p. A-66; import -> field = addend = 0
                        elif top != 0xAE or field != 0:
                            self.err(f"{at}: input site is not DM(input, I7) read with field 0 (top 0x{top:02x})")
                    elif re.fullmatch(r"_out\d*", name):
                        if top not in (0xAE, 0xAF) or field != sy["value"]:
                            self.err(f"{at}: sync-out site is not DM(_out, I7) with field = sym.value")
                    elif name == "_priv":
                        ureg_col = (w >> 36) & 0xF
                        form = top in (0x10, 0x11) or top == 0x0F and ureg_col in (1, 4)
                        if not form or not priv_lo <= field < priv_lo + priv_n:
                            self.err(f"{at}: private site is not Type 14 DM(_priv + k) or Type 17 I/B = _priv + k "
                                     f"inside the private region (field 0x{field:x})")
                        else:
                            self.priv_sites.append((vaddr, top, field - priv_lo))
                            if top in (0x10, 0x11) and (w >> 32) & 0xFF == 0x7B:     # MODE1 (TR Table A-9)
                                self.mode1_sites.append((vaddr, top, field - priv_lo))
                    else:
                        self.err(f"{at}: type-3 relocation against an unexpected symbol")
                else:
                    self.err(f"{at}: relocation type {rtype} not expected in a kernel module")
        if len(ret_sites) != 1:
            self.err(f"{len(ret_sites)} ret_sync relocations, expected exactly 1 (chain patching, module_loading §0.4)")
        # seg_mod: header, sync-out words, input pointers, private region (no preset words, HYP-P2)
        expect_rel = {2: ("sync", 0)}
        expect_rel.update({6 + 2 * n_a + n_s + i: (f"input{i}", 0) for i in range(n_in)})
        for k, want in expect_rel.items():
            if mod_rel.get(k) != want:
                self.err(f"seg_mod[{k}]: expected a type-4 relocation {want[0]} with field 0, got {mod_rel.get(k)}")
        ptrs = []
        for k, (name, field) in sorted(mod_rel.items()):
            if k in expect_rel:
                continue
            if name != "_priv" or not priv_lo <= k < priv_lo + priv_n or not priv_lo <= field < priv_lo + priv_n:
                self.err(f"seg_mod[{k}]: relocation {name} (field 0x{field:x}) is not a private pointer into the "
                         "private region")
            ptrs.append(k)
        for k in range(nmod):
            if k not in mod_rel and mw[k] != 0:
                self.err(f"seg_mod[{k}] = 0x{mw[k]:x}: initial values are 0 except relocated words")
        if any(mod["data"][5 * i + 4] for i in range(nmod)):
            self.err("seg_mod low byte of a 40-bit word is not zero")
        f["private"]["pointers"] = {str(k - priv_lo): mw[k] - priv_lo for k in ptrs}
        for imp in sorted(imports):
            if not ALLOWED_IMPORTS.match(imp):
                self.err(f"import {imp} is neither inputN nor ret_sync (no vendor library code allowed, Q9)")
            m = re.match(r"input(\d+)$", imp)
            if m and int(m.group(1)) >= n_in:
                self.err(f"{imp} >= numIn")
        f["imports"] = sorted(imports)
        if sync_sym is None or sync_sym["scnum"] != self.sec("seg_sync")["index"] or sync_sym["value"] != 0:
            self.err("symbol 'sync' must mark seg_sync word 0")

    # ---------------------------------------------------------------- optional .abi cross-check
    def check_abi(self, path):
        """Independent re-reading of a sharc-kc kernel .abi (no writer code) against the module."""
        f = self.facts
        slots, local_n, mode1_line = [], None, False
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                t = line.split("#", 1)[0].split()
                if t and t[0] == "slot":
                    slots.append((int(t[1], 0), t[2], t[3], t[4], [int(x, 0) for x in t[6:]]))
                elif t and t[0] == "local" and len(t) == 3:
                    local_n = int(t[2], 0)
                elif t and t[0] == "mode1save":
                    mode1_line = True
        slots.sort()
        pads = [s for s in slots if s[2] in ("sync_in", "param", "async_in")]
        outs = [s for s in slots if s[2] == "sync_out"]
        size, ptrs, off, arrays = 0, {}, 0, []
        for s in slots:
            if s[2] == "state":
                off += 1
            elif s[2] in ("state_array", "param_array"):
                arrays.append((s, off))
                off += s[4][0]
            elif s[2] == "circ":
                ptrs[str(off + s[4][0])] = off
                off += s[4][0] + 1
            elif s[2] not in ("sync_in", "param", "async_in", "sync_out"):
                self.err(f"abi: unknown slot kind {s[2]}")
        size = off
        if f.get("output_pairs"):                 # s.8.5: each output is followed by its second word
            outs = [x for s in outs for x in (s, (s[0], s[1] + "_w2", s[2], s[3], s[4]))]
        if (f.get("numIn"), f.get("numSyncOut")) != (len(pads), len(outs)):
            self.err(f"abi: {len(pads)} pads / {len(outs)} outputs, module {f.get('numIn')} / {f.get('numSyncOut')}")
        words = f.get("private", {}).get("words", 0)
        if words < size:
            self.err(f"abi: {size} private words, module {words}")
        sites = getattr(self, "priv_sites", [])
        end = words
        if local_n is not None:
            # V15 s.3: the local area = the last local_n private words, after the scratch words
            lo = words - local_n
            past = [(o, t) for _, t, o in sites if o >= size]
            t17 = [o for o, t in past if t == 0x0F]
            m1s = [o for _, _, o in getattr(self, "mode1_sites", []) if o >= size]
            want_lo = min(t17) if t17 else (max(m1s) + 1 if m1s else max([o + 1 for o, _ in past], default=size))
            if lo < size or lo != want_lo:
                self.err(f"abi: local area of {local_n} words at private word {lo}, expected at {want_lo} "
                         f"(slot layout {size} words)")
            for _, t, o in sites:
                if o >= lo and t not in (0x0F, 0x10, 0x11):
                    self.err(f"abi: local word {o} is referenced by a form other than Type 14 or Type 17")
            f["private"]["local"] = {"off": lo, "words": local_n}
            end = max(lo, size)
        # G4-A4: scratch words size..end-1 (one per routed param, after the slot layout)
        scratch = list(range(size, end))
        for k in scratch:
            tops = [t for _, t, o in sites if o == k]
            if not tops:
                self.err(f"abi: private word {k} past the {size}-word slot layout is not referenced "
                         "(scratch words follow the layout without a gap, G4-A4)")
            elif any(t not in (0x10, 0x11) for t in tops):
                self.err(f"abi: scratch word {k} is referenced by a form other than Type 14 DM(_priv + k)")
            elif 0x11 not in tops or 0x10 not in tops:
                self.err(f"abi: scratch word {k} is {'never written' if 0x11 not in tops else 'never read'} by Type 14")
        # IR-SUBSET-V16 s.3: the MODE1 save word is the last scratch word, saved once and restored
        m1 = sorted({o for _, _, o in getattr(self, "mode1_sites", [])})
        if m1:
            tops = [t for _, t, o in self.mode1_sites]
            if not mode1_line:
                self.err("abi: the module saves MODE1 to a private word but the .abi has no mode1save line")
            elif len(m1) != 1 or not scratch or m1[0] != scratch[-1]:
                self.err(f"abi: MODE1 save word(s) {m1} are not the last scratch word (scratch {scratch})")
            elif tops.count(0x11) != 1 or 0x10 not in tops or \
                    len([1 for _, _, o in sites if o == m1[0]]) != len(self.mode1_sites):
                self.err(f"abi: the MODE1 save word {m1[0]} is not written once and read by MODE1 forms only")
            f["private"]["mode1save"] = m1[0]
        # WRITER.md s.8.4: one <instance>.<slot> symbol per param_array, at _priv + off, N = its length
        want_t = {s[1]: (po, s[4][0]) for s, po in arrays if s[2] == "param_array"}
        got_t = getattr(self, "tables", [])
        insts = {n.split(".")[0] for n, _ in got_t}
        if len(insts) > 1:
            self.err(f"abi: table symbols of several instances {sorted(insts)}")
        if sorted(n.split(".", 1)[1] for n, _ in got_t) != sorted(want_t):
            self.err(f"abi: table symbols {sorted(n for n, _ in got_t)}, param_arrays {sorted(want_t)}")
        for t in f.get("tables", []):
            slot = t["symbol"].split(".", 1)[1]
            if slot in want_t:
                if t["off"] != want_t[slot][0]:
                    self.err(f"abi: {t['symbol']} at _priv + {t['off']}, param_array {slot} at _priv + {want_t[slot][0]}")
                t["n"] = want_t[slot][1]
        f["private"]["slot_words"] = size
        f["private"]["scratch"] = scratch
        if f.get("private", {}).get("pointers", {}) != ptrs:
            self.err(f"abi: circ pointers {ptrs}, module {f.get('private', {}).get('pointers')}")
        want = [({"i32": "0x00000001", "f32": "0x00000002", "midi": "0x0000000e"} if s[2] == "async_in" else
                 {"i32": "0x00008001", "f32": "0x00008002"}).get(s[3], "?") for s in pads + outs]
        if [p["type"] for p in f.get("pads", [])] != want:
            self.err("abi: pad types differ")
        if f.get("names", [])[2::2] != [s[1] for s in pads + outs]:
            self.err("abi: pad short names differ")


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


def read(path: str, abi: str | None = None) -> tuple[dict, list[str]]:
    with open(path, "rb") as fh:
        data = fh.read()
    r = Reader(data)
    try:
        r.parse()
        r.check_module()
        if abi is not None and not r.errors:
            r.check_abi(abi)
    except (ValueError, IndexError) as e:
        r.err(str(e))
    return r.facts, r.errors


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    abi = None
    if len(argv) == 3 and argv[1] == "--abi":
        abi = argv[2]
        argv = argv[:1]
    if len(argv) != 1:
        print("usage: read_module.py FILE [--abi KERNEL.abi]", file=sys.stderr)
        return 2
    facts, errors = read(argv[0], abi)
    facts["errors"] = errors
    json.dump(facts, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
