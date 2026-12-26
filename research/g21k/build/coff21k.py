#!/usr/bin/env python3
"""Minimal reader for the ADI 21k COFF object files written by g21k a21000.

SHARC Lab original code (2026-12-26). It does not copy g21k source; the layout
was read from g21k headers (filehdr.h, aouthdr.h, scnhdr.h, reloc.h, syms.h at
sergev/g21k@4a1ac30) and checked against cdump output. See research/g21k/BUILD.md
"Object format".

The headers are raw C structs written with fwrite() by an ILP32 x86 build,
so all header integers are little-endian with sizeof(long) == 4 and packed:

  file header   20 bytes  <HHiiiHH   magic(0x521C) nscns timdat symptr nsyms opthdr flags
  opt header    28 bytes  (skipped, size from f_opthdr)
  section hdr   40 bytes  <8siiiiiiHHi name paddr vaddr size scnptr relptr lnnoptr nreloc nlnno flags
  relocation    10 bytes  <iiH       vaddr symndx type
  symbol        18 bytes  <8sihHbb   name value scnum type sclass numaux

Raw section data: a PM section (s_flags & 1) holds 48-bit words, 6 bytes each,
most significant byte first (codegen.c writes instr_value[0..5] in order).
DM sections (s_flags & 2) are not interpreted here.

Usage: coff21k.py OBJ            -> TSV: section, index, word (12 lowercase hex)
       coff21k.py --relocs OBJ   -> TSV: section, vaddr, symndx, type
"""
import struct
import sys

F_MAGIC = 0x521C
SECTION_PM = 0x1


class CoffError(Exception):
    pass


def parse(data):
    if len(data) < 20:
        raise CoffError("short file")
    magic, nscns, _timdat, symptr, nsyms, opthdr, flags = struct.unpack_from("<HHiiiHH", data, 0)
    if magic != F_MAGIC:
        raise CoffError("bad magic 0x%04x" % magic)
    off = 20 + opthdr
    sections = []
    for i in range(nscns):
        if off + 40 > len(data):
            raise CoffError("truncated section header %d" % i)
        (name, paddr, vaddr, size, scnptr, relptr, lnnoptr,
         nreloc, nlnno, sflags) = struct.unpack_from("<8siiiiiiHHi", data, off)
        off += 40
        name = name.split(b"\0", 1)[0].decode("ascii", "replace")
        raw = data[scnptr:scnptr + size] if size else b""
        if len(raw) != size:
            raise CoffError("truncated raw data in %s" % name)
        relocs = []
        for r in range(nreloc):
            relocs.append(struct.unpack_from("<iiH", data, relptr + 10 * r))
        sections.append(dict(name=name, paddr=paddr, vaddr=vaddr, size=size,
                             flags=sflags, raw=raw, relocs=relocs))
    return dict(flags=flags, nsyms=nsyms, symptr=symptr, sections=sections)


def pm_words(section):
    raw = section["raw"]
    if not section["flags"] & SECTION_PM:
        return []
    if len(raw) % 6:
        raise CoffError("PM section %s size %d not a multiple of 6" % (section["name"], len(raw)))
    return [int.from_bytes(raw[i:i + 6], "big") for i in range(0, len(raw), 6)]


def main(argv):
    relocs = False
    if argv and argv[0] == "--relocs":
        relocs = True
        argv = argv[1:]
    if len(argv) != 1:
        sys.stderr.write(__doc__)
        return 2
    with open(argv[0], "rb") as f:
        obj = parse(f.read())
    for s in obj["sections"]:
        if relocs:
            for vaddr, symndx, rtype in s["relocs"]:
                print("%s\t%d\t%d\t%d" % (s["name"], vaddr, symndx, rtype))
        else:
            for i, w in enumerate(pm_words(s)):
                print("%s\t%d\t%012x" % (s["name"], i, w))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
