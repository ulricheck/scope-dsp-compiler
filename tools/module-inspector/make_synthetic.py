#!/usr/bin/env python3
"""Deterministically generate the original synthetic inspector fixtures.

Every byte is produced here from constants and a seeded PRNG. No vendor file,
SDK, firmware or capture contributes to these fixtures. Instruction-like
words are arbitrary patterns; they make no claim about any opcode.

    python3 make_synthetic.py OUTDIR      # writes synthetic-*.bin
"""
from __future__ import annotations

import random
import struct
import sys
from pathlib import Path

SEED = 21065


def coff_plain() -> bytes:
    """A tiny plain-magic (0x521c) COFF-like object built from scratch."""
    pm_words = [0x000000000000, 0x112233445566, 0xA5A5A5000000, 0x0F0F0F0F0F0F]
    pm = b"".join(w.to_bytes(6, "big") for w in pm_words)
    dm_vals = [0x3F800000, 0x00000001, 0xFFFFFFFF]
    dm = b"".join(v.to_bytes(4, "big") + b"\0" for v in dm_vals)
    name = b"".join(b"\0\0\0" + bytes([c]) + b"\0" for c in b"SYNTH")
    sections = [(b"syn_pm", 1, pm), (b"syn_dm", 2, dm), (b"syn_nam", 2, name)]
    nscns = len(sections)
    hdr_end = 20 + 0 + 40 * nscns
    # data placement
    off = hdr_end
    placed = []
    for nm, fl, body in sections:
        placed.append((nm, fl, body, off))
        off += len(body)
    relocs = [(0, 2, 2), (2, 2, 3)]          # (word offset, symndx, type)
    relptr = off
    reloc_bytes = b"".join(struct.pack("<IIH", *r) for r in relocs)
    off += len(reloc_bytes)
    symptr = off
    strtab_names = b"a_long_symbol_name\0"
    strtab = struct.pack("<I", 4 + len(strtab_names)) + strtab_names
    syms = [
        struct.pack("<8sIhHBB", b"syn_a", 0, 1, 0, 2, 0),
        struct.pack("<8sIhHBB", b"\0\0\0\0" + struct.pack("<I", 4), 1, 2, 0, 3, 0),
        struct.pack("<8sIhHBB", b"ext_imp", 0, 0, 0, 2, 0),
    ]
    fh = struct.pack("<HHIIIHH", 0x521C, nscns, 0, symptr, len(syms), 0, 0)
    shs = b""
    for i, (nm, fl, body, scnptr) in enumerate(placed):
        nrel = len(relocs) if i == 0 else 0
        shs += struct.pack("<8sIIIIIIHHI", nm, 0, 0, len(body), scnptr,
                           relptr if nrel else 0, 0, nrel, 0, fl)
    out = fh + shs + b"".join(p[2] for p in placed) + reloc_bytes + b"".join(syms) + strtab
    assert len(fh + shs) == hdr_end
    return out


def coff_badcounts() -> bytes:
    """Header claiming absurd counts; parser must refuse safely."""
    return struct.pack("<HHIIIHH", 0x521C, 0xFFFF, 0, 0xFFFFFFF0, 0xFFFFFFFF, 0, 0) + b"\0" * 44


def words48() -> bytes:
    """512 six-byte big-endian words with a skewed leading byte (low column entropy)."""
    r = random.Random(SEED + 1)
    out = bytearray()
    for _ in range(512):
        lead = r.choice([0x0A, 0x0F, 0x06, 0x06, 0x0F])
        mid = r.randrange(0, 256)
        out += bytes([lead, mid, 0, 0, r.randrange(0, 16), r.randrange(0, 256)])
    return bytes(out)


def tlv() -> bytes:
    r = random.Random(SEED + 2)
    out = bytearray()
    for i in range(6):
        body = bytes(r.randrange(0, 256) for _ in range(r.randrange(0, 40)))
        out += b"SYN" + bytes([0x30 + i]) + struct.pack("<I", len(body)) + body
    return bytes(out)


def fixtures() -> dict[str, bytes]:
    coff = coff_plain()
    return {
        "synthetic-empty.bin": b"",
        "synthetic-random.bin": random.Random(SEED).randbytes(4096),
        "synthetic-coff21k.bin": coff,
        "synthetic-coff21k-truncated.bin": coff[:100],
        "synthetic-coff21k-badcounts.bin": coff_badcounts(),
        "synthetic-words48.bin": words48(),
        "synthetic-tlv.bin": tlv(),
        "synthetic-sc-magic.bin": b"SC" + random.Random(SEED + 3).randbytes(254),
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    out = Path(argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for name, data in fixtures().items():
        (out / name).write_bytes(data)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
