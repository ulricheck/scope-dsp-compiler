"""Plain ADI 21k COFF (magic 0x521c) object writer. SHARC Lab module lane.

Original implementation from the field tables in research/module-format/FORMAT.md
(DOC-3P: faghy snd-pulsar docs/sc_format.md @ ff06f21). No upstream code is
copied. Only the plain, unscrambled form is written; there is deliberately no
code path, option or constant for the scrambled 'SC'/'XG' variants (protection
measure, out of scope: AGENTS.md, D-010).

Layout written (all container integers little-endian, FORMAT.md §1-§5):

    file header (20) | optional header (opthdr bytes, zero) |
    section headers (40 each) | section raw data (in header order) |
    relocations (10 each, per section in header order) |
    symbol table (18 each) | string table (u32 length incl. itself, ends at EOF)

Section data is big-endian DSP words: PM = 6 bytes per 48-bit word, DM = 5
bytes per 40-bit word with the 32-bit value in bytes 0..3 (FORMAT.md §3).
The output depends only on the inputs (no clock, no environment).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

MAGIC_PLAIN = 0x521C
FH = struct.Struct("<HHIIIHH")       # FORMAT.md §1
SH = struct.Struct("<8sIIIIIIHHI")   # FORMAT.md §3
REL = struct.Struct("<IIH")          # FORMAT.md §4
SYM = struct.Struct("<8sIhHBB")      # FORMAT.md §5

STYP_PM = 0x1
STYP_DM = 0x2
RELOC_TYPES = (2, 3, 4, 6)
C_EXT, C_STAT = 2, 3

OPTHDR_SIZE = 16                     # "16 in SCOPE files" (FORMAT.md §1); contents written as zeros (§2, HYP)


class WriterError(Exception):
    pass


@dataclass
class Reloc:
    word: int          # word offset inside the section (section vaddr is 0)
    symbol: str
    rtype: int


@dataclass
class Section:
    name: str
    space: str                         # "PM" or "DM"
    words: list[int]
    relocs: list[Reloc] = field(default_factory=list)
    vaddr: int = 0                      # 0 for relocatable objects (FORMAT.md §3)

    def raw(self) -> bytes:
        out = bytearray()
        for w in self.words:
            if self.space == "PM":
                if not 0 <= w < 1 << 48:
                    raise WriterError(f"{self.name}: PM word 0x{w:x} exceeds 48 bits")
                out += w.to_bytes(6, "big")
            elif self.space == "DM":
                if not 0 <= w < 1 << 32:
                    raise WriterError(f"{self.name}: DM value 0x{w:x} exceeds 32 bits")
                out += w.to_bytes(4, "big") + b"\0"   # 40-bit word, value in the top 32 bits
            else:
                raise WriterError(f"{self.name}: unknown space {self.space}")
        return bytes(out)


@dataclass
class Symbol:
    name: str
    value: int = 0
    section: str | None = None          # None = undefined import (scnum 0)
    sclass: int = C_EXT
    absolute: bool = False              # scnum -1 (only for the synthetic test OS stub)


def _name_field(name: str, strtab: bytearray) -> bytes:
    raw = name.encode("ascii")
    if b"\0" in raw or not raw:
        raise WriterError(f"bad symbol/section name {name!r}")
    if len(raw) <= 8:
        return raw.ljust(8, b"\0")
    off = len(strtab)
    strtab += raw + b"\0"
    return struct.pack("<II", 0, off)


def build(sections: list[Section], symbols: list[Symbol], flags: int = 0, timdat: int = 0) -> bytes:
    """Serialise a plain 0x521c object. Deterministic for identical inputs."""
    if not 0 < len(sections) < 0x100:
        raise WriterError("section count must be 1..255")
    names = [s.name for s in sections]
    if len(set(names)) != len(names):
        raise WriterError("duplicate section names")
    for s in sections:
        if len(s.name.encode("ascii")) > 8:
            raise WriterError(f"section name {s.name!r} longer than 8 characters")
    symidx = {}
    for i, sy in enumerate(symbols):
        if sy.name in symidx:
            raise WriterError(f"duplicate symbol {sy.name}")
        symidx[sy.name] = i                    # no aux entries are written, so index == position
        if sy.section is not None and sy.section not in names:
            raise WriterError(f"symbol {sy.name}: unknown section {sy.section}")
    for s in sections:
        for r in s.relocs:
            if r.rtype not in RELOC_TYPES:
                raise WriterError(f"{s.name}: relocation type {r.rtype} not in {RELOC_TYPES}")
            if r.symbol not in symidx:
                raise WriterError(f"{s.name}: relocation against unknown symbol {r.symbol}")
            if not 0 <= r.word < len(s.words):
                raise WriterError(f"{s.name}: relocation word {r.word} outside section")
            if (s.space == "PM") != (r.rtype in (2, 3, 6)):
                raise WriterError(f"{s.name}: relocation type {r.rtype} does not match space {s.space}")
    raws = [s.raw() for s in sections]
    off = FH.size + OPTHDR_SIZE + SH.size * len(sections)
    scnptr = []
    for raw in raws:
        scnptr.append(off if raw else 0)
        off += len(raw)
    relptr = []
    for s in sections:
        relptr.append(off if s.relocs else 0)
        off += REL.size * len(s.relocs)
    symptr = off
    strtab = bytearray(b"\0\0\0\0")            # length placeholder, offsets count from here
    symbytes = bytearray()
    for sy in symbols:
        if sy.absolute:
            scnum = -1
        elif sy.section is None:
            scnum = 0
        else:
            scnum = names.index(sy.section) + 1
        if not 0 <= sy.value < 1 << 32:
            raise WriterError(f"symbol {sy.name}: value out of range")
        symbytes += SYM.pack(_name_field(sy.name, strtab), sy.value, scnum, 0, sy.sclass, 0)
    struct.pack_into("<I", strtab, 0, len(strtab))
    out = bytearray()
    out += FH.pack(MAGIC_PLAIN, len(sections), timdat, symptr, len(symbols), OPTHDR_SIZE, flags)
    out += b"\0" * OPTHDR_SIZE
    for i, s in enumerate(sections):
        out += SH.pack(s.name.encode("ascii").ljust(8, b"\0"), s.vaddr, s.vaddr, len(raws[i]),
                       scnptr[i], relptr[i], 0, len(s.relocs), 0,
                       STYP_PM if s.space == "PM" else STYP_DM)
    for raw in raws:
        out += raw
    for s in sections:
        for r in s.relocs:
            out += REL.pack(s.vaddr + r.word, symidx[r.symbol], r.rtype)
    if len(out) != symptr:
        raise WriterError("internal layout error")
    out += symbytes
    out += strtab
    return bytes(out)
