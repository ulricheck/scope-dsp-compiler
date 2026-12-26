#!/usr/bin/env python3
"""Read-only, stdlib-only structural inspector for untrusted binary containers.

SHARC Lab A5 (module format research). Reports generic container features of
one file as JSON on stdout:

  * size, SHA-256 of the bytes read, leading magic bytes and a magic guess
  * Shannon entropy overall and per block
  * printable ASCII strings, plus "strided" strings (one character per
    k-byte word, padding bytes zero) as used by word-oriented DSP data
  * per-column entropy and zero-word statistics for 4/5/6-byte word strides
    (6 bytes = one 48-bit SHARC PM word, 5 bytes = one 40-bit DM word)
  * a bounds-checked parse of a *plain* (unprotected) ADI 21k COFF-like
    layout when the 0x521c magic is present
  * simple chunk/TLV chain heuristics

Safety properties (tested in test_modinspect.py):
  * the input is opened read-only, never written, never executed, never
    imported, never decompressed, never descrambled or decrypted;
  * only regular files are accepted; at most --max-bytes are read;
  * all derived counts are capped so run time and memory are linear in the
    bytes read and bounded by the caps;
  * malformed input produces "errors" entries, never an exception.

Files whose magic matches a scrambled SCOPE container ('SC'/'XG', per a
third-party description) are identified only. Descrambling is a protection
measure and is out of scope; this tool does not attempt it.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
import os
import re
import stat
import struct
import sys
from typing import Any

TOOL = "modinspect"
VERSION = "0.1.0"
SCHEMA = "lab.modinspect.v1"

DEFAULT_MAX_BYTES = 64 * 1024 * 1024
DEFAULT_BLOCK = 256
DEFAULT_MAX_STRINGS = 200
DEFAULT_MIN_STRING = 4
DEFAULT_WINDOW = 256 * 1024  # bytes analysed by the word/strided heuristics
MAX_BLOCKS_REPORTED = 4096
MAX_SECTIONS = 256          # sanity cap for COFF-like section counts
MAX_SYMBOLS = 65536
MAX_CHUNKS = 4096

# Magic table: (bytes at offset 0, label, note). Purely descriptive.
MAGICS: list[tuple[bytes, str, str]] = [
    (b"\x1c\x52", "adi21k-coff-plain",
     "0x521c little-endian: plain ADI 21k (SHARC) COFF per third-party doc; "
     "layout parsed with bounds checks"),
    (b"SC", "scope-sc-scrambled",
     "'SC' magic: scrambled SCOPE COFF variant per third-party doc; "
     "descrambling is a protection measure, out of scope, not attempted"),
    (b"XG", "scope-xg-scrambled",
     "'XG' magic: scrambled SCOPE COFF variant per third-party doc; "
     "descrambling is a protection measure, out of scope, not attempted"),
    (b"S3", "scope-s3-container",
     "'S3' magic: modified-gzip SCOPE object container per third-party doc; "
     "not decompressed by this tool"),
    (b"\x1f\x8b", "gzip", "gzip stream; not decompressed by this tool"),
    (b"PK\x03\x04", "zip", "zip archive; not extracted by this tool"),
    (b"\x7fELF", "elf", "ELF object"),
    (b"MZ", "dos-mz", "DOS/PE executable; never executed"),
    (b"RIFF", "riff", "RIFF chunk container"),
]


# --------------------------------------------------------------------------
# primitive helpers


def entropy(data: bytes | bytearray | memoryview) -> float:
    """Shannon entropy in bits per byte (0.0 for empty input)."""
    data = bytes(data)
    n = len(data)
    if n == 0:
        return 0.0
    h = 0.0
    for c in Counter(data).values():  # single C-level pass over the bytes
        p = c / n
        h -= p * math.log2(p)
    return round(h, 4)


def _printable(b: int) -> bool:
    return 0x20 <= b < 0x7F


def ascii_strings(data: bytes, min_len: int, cap: int) -> tuple[list[dict], int]:
    """Contiguous printable ASCII runs. Returns (first `cap` hits, total)."""
    out: list[dict] = []
    total = 0
    for m in re.finditer(rb"[\x20-\x7e]{%d,}" % min_len, data):
        total += 1
        if len(out) < cap:
            out.append({"offset": m.start(), "text": m.group().decode("ascii")})
    return out, total


def strided_strings(data: bytes, stride: int, min_len: int,
                    cap: int) -> tuple[list[dict], int]:
    """Strings stored one character per `stride`-byte word.

    A word qualifies when exactly one byte holds a printable character and
    all other bytes are zero; a run needs the same character position in
    every word. Generic heuristic, not a claim about any vendor format.
    """
    out: list[dict] = []
    total = 0

    def flush(start: int, pos: int, chars: list[str]) -> None:
        nonlocal total
        if start >= 0 and len(chars) >= min_len:
            total += 1
            if len(out) < cap:
                out.append({"offset": start, "stride": stride,
                            "char_byte": pos, "text": "".join(chars)})

    for phase in range(stride):
        run_start, run_pos, chars = -1, -1, []
        for i in range(phase, len(data) - stride + 1, stride):
            w = data[i:i + stride]
            pos = -1
            nz = len(w) - w.count(0)
            if nz == 1:
                for k in range(stride):
                    if w[k]:
                        pos = k if _printable(w[k]) else -1
                        break
            if pos >= 0 and (run_start < 0 or pos == run_pos):
                if run_start < 0:
                    run_start, run_pos = i, pos
                chars.append(chr(w[pos]))
                continue
            flush(run_start, run_pos, chars)
            run_start, run_pos, chars = -1, -1, []
            if pos >= 0:
                run_start, run_pos, chars = i, pos, [chr(w[pos])]
        flush(run_start, run_pos, chars)
    # The same run is visible at several word phases when neighbouring
    # padding is zero; merge those by absolute offset of the first character.
    merged: dict[tuple[int, str], dict] = {}
    for item in out:
        key = (item["offset"] + item["char_byte"], item["text"])
        if key in merged:
            merged[key]["alignments"] += 1
        else:
            item["char_offset"] = key[0]
            item["alignments"] = 1
            merged[key] = item
    uniq = sorted(merged.values(), key=lambda s: (s["char_offset"], s["offset"]))
    return uniq, total - (len(out) - len(uniq))


def word_stats(data: bytes, stride: int) -> dict[str, Any]:
    """Per-column entropy and per-phase zero-word counts for a word stride."""
    cols = [data[k::stride] for k in range(stride)]
    col_h = [entropy(c) for c in cols]
    phases = []
    for phase in range(stride):
        n = (len(data) - phase) // stride if len(data) > phase else 0
        zero = 0
        distinct: set[bytes] = set()
        for j in range(n):
            w = data[phase + j * stride: phase + (j + 1) * stride]
            if not any(w):
                zero += 1
            if len(distinct) < 65536:
                distinct.add(w)
        phases.append({"phase": phase, "words": n, "zero_words": zero,
                       "distinct_words": len(distinct)})
    spread = round(max(col_h) - min(col_h), 4) if col_h else 0.0
    return {"stride": stride, "column_entropy": col_h,
            "column_entropy_spread": spread,
            "trailing_bytes_phase0": len(data) % stride,
            "phases": phases}


def guess_magic(data: bytes) -> list[dict]:
    hits = []
    for m, label, note in MAGICS:
        if data.startswith(m):
            hits.append({"label": label, "note": note})
    return hits


# --------------------------------------------------------------------------
# plain ADI 21k COFF-like layout (no descrambling, plain magic only)

COFF_FH = struct.Struct("<HHIIIHH")          # 20 bytes
COFF_SH = struct.Struct("<8sIIIIIIHHI")       # 40 bytes
COFF_REL = struct.Struct("<IIH")              # 10 bytes
COFF_SYM = struct.Struct("<8sIhHBB")          # 18 bytes


def _name8(raw: bytes, strtab: bytes | None) -> str:
    if raw[:4] == b"\0\0\0\0":
        off = struct.unpack("<I", raw[4:8])[0]
        if strtab is not None and 4 <= off < len(strtab):
            end = strtab.find(b"\0", off)
            end = len(strtab) if end < 0 else end
            return strtab[off:end].decode("ascii", "replace")
        return f"<strtab+{off}>"
    return raw.split(b"\0", 1)[0].decode("ascii", "replace")


def parse_coff_plain(data: bytes, file_size: int) -> dict[str, Any]:
    """Bounds-checked parse of a plain 0x521c COFF-like layout.

    Field layout follows a third-party description (see FORMAT.md). Every
    offset is checked against the bytes actually read; inconsistencies are
    reported in "errors" and parsing stops at the first unsafe step.
    """
    res: dict[str, Any] = {"errors": [], "checks": {}}
    errs = res["errors"]
    if len(data) < COFF_FH.size:
        errs.append("file shorter than 20-byte header")
        return res
    magic, nscns, timdat, symptr, nsyms, opthdr, flags = COFF_FH.unpack_from(data, 0)
    res["header"] = {"magic": f"0x{magic:04x}", "nscns": nscns, "timdat": timdat,
                     "symptr": symptr, "nsyms": nsyms, "opthdr": opthdr,
                     "flags": f"0x{flags:04x}"}
    if nscns > MAX_SECTIONS:
        errs.append(f"nscns {nscns} exceeds cap {MAX_SECTIONS}")
        return res
    sh_off = COFF_FH.size + opthdr
    if sh_off + nscns * COFF_SH.size > len(data):
        errs.append("section headers extend past end of data")
        return res
    # string table (after symbols) for long names
    strtab = None
    st_off = symptr + nsyms * COFF_SYM.size
    if nsyms > MAX_SYMBOLS:
        errs.append(f"nsyms {nsyms} exceeds cap {MAX_SYMBOLS}")
    elif symptr and st_off + 4 <= len(data):
        st_len = struct.unpack_from("<I", data, st_off)[0]
        if st_len >= 4 and st_off + st_len <= len(data):
            strtab = data[st_off:st_off + st_len]
            res["checks"]["strtab_ends_at_eof"] = (st_off + st_len == file_size)
        else:
            errs.append("string table length out of bounds")
    sections = []
    first_scnptr = None
    for i in range(nscns):
        (name, paddr, vaddr, size, scnptr, relptr, lnnoptr, nreloc, nlnno,
         sflags) = COFF_SH.unpack_from(data, sh_off + i * COFF_SH.size)
        space = "PM" if sflags & 1 else ("DM" if sflags & 2 else "other")
        wsize = 6 if space == "PM" else (5 if space == "DM" else 0)
        sec: dict[str, Any] = {
            "index": i + 1, "name": _name8(name, strtab), "space": space,
            "paddr": paddr, "vaddr": vaddr, "size_bytes": size,
            "scnptr": scnptr, "relptr": relptr, "nreloc": nreloc,
            "flags": f"0x{sflags:08x}"}
        if wsize:
            sec["word_bytes"] = wsize
            sec["size_multiple_of_word"] = (size % wsize == 0)
            sec["words"] = size // wsize
        if size and scnptr + size > len(data):
            errs.append(f"section {i + 1} data past end of data")
        elif size:
            body = data[scnptr:scnptr + size]
            sec["entropy"] = entropy(body)
            if first_scnptr is None or scnptr < first_scnptr:
                first_scnptr = scnptr
        if nreloc:
            if relptr + nreloc * COFF_REL.size > len(data):
                errs.append(f"section {i + 1} relocations past end of data")
            else:
                types: dict[str, int] = {}
                for r in range(nreloc):
                    _, _, rtype = COFF_REL.unpack_from(data, relptr + r * COFF_REL.size)
                    types[str(rtype)] = types.get(str(rtype), 0) + 1
                sec["reloc_types"] = dict(sorted(types.items()))
        sections.append(sec)
    res["sections"] = sections
    if first_scnptr is not None:
        res["checks"]["headers_end_at_first_section"] = (
            sh_off + nscns * COFF_SH.size == first_scnptr)
    # symbols (bounded)
    if symptr and nsyms <= MAX_SYMBOLS:
        if symptr + nsyms * COFF_SYM.size > len(data):
            errs.append("symbol table past end of data")
        else:
            syms = []
            undefined = 0
            j = 0
            while j < nsyms:
                name, value, scnum, styp, sclass, numaux = COFF_SYM.unpack_from(
                    data, symptr + j * COFF_SYM.size)
                if scnum == 0:
                    undefined += 1
                if len(syms) < 64:
                    syms.append({"name": _name8(name, strtab), "value": value,
                                 "scnum": scnum, "sclass": sclass})
                j += 1 + numaux
            res["symbols"] = {"count": nsyms, "undefined": undefined,
                              "first": syms}
    return res


# --------------------------------------------------------------------------
# chunk / TLV heuristics


def chunk_chains(data: bytes) -> list[dict]:
    """Try simple tag+length chains from offset 0; report how far they reach."""
    results = []
    layouts = [
        ("tag4_len_u32le", "<4sI", 8),
        ("tag4_len_u32be", ">4sI", 8),
        ("tag_u16_len_u16le", "<HH", 4),
        ("tag_u16_len_u16be", ">HH", 4),
    ]
    for label, fmt, hdr in layouts:
        st = struct.Struct(fmt)
        off = 0
        n = 0
        while off + hdr <= len(data) and n < MAX_CHUNKS:
            _, ln = st.unpack_from(data, off)
            nxt = off + hdr + ln
            if nxt > len(data) or (ln == 0 and hdr == 4):
                break
            off = nxt
            n += 1
        results.append({"layout": label, "chunks": n, "reached": off,
                        "exact_eof": (n > 0 and off == len(data))})
    return results


# --------------------------------------------------------------------------
# driver


def inspect_file(path: str, max_bytes: int = DEFAULT_MAX_BYTES,
                 block: int = DEFAULT_BLOCK, max_strings: int = DEFAULT_MAX_STRINGS,
                 min_string: int = DEFAULT_MIN_STRING,
                 window: int = DEFAULT_WINDOW) -> dict[str, Any]:
    rep: dict[str, Any] = {"schema": SCHEMA, "tool": TOOL, "version": VERSION,
                           "path": os.path.basename(path), "errors": []}
    try:
        st = os.stat(path)  # follows symlinks; target must be a regular file
    except OSError as e:
        rep["errors"].append(f"stat failed: {e.__class__.__name__}")
        return rep
    if not stat.S_ISREG(st.st_mode):
        rep["errors"].append("not a regular file; refused")
        return rep
    try:
        with open(path, "rb") as fh:  # read-only
            data = fh.read(max_bytes + 1)
    except OSError as e:
        rep["errors"].append(f"read failed: {e.__class__.__name__}")
        return rep
    truncated = len(data) > max_bytes
    data = data[:max_bytes]
    rep["size"] = st.st_size
    rep["bytes_read"] = len(data)
    rep["truncated"] = truncated
    rep["sha256"] = hashlib.sha256(data).hexdigest()
    rep["head_hex"] = data[:16].hex()
    rep["magic"] = guess_magic(data)
    rep["entropy"] = entropy(data)
    blocks = []
    for i in range(0, len(data), block):
        if len(blocks) >= MAX_BLOCKS_REPORTED:
            rep["errors"].append("block list capped")
            break
        blocks.append(entropy(data[i:i + block]))
    rep["block_size"] = block
    rep["block_entropy"] = blocks
    strs, total = ascii_strings(data, min_string, max_strings)
    rep["strings"] = {"min_len": min_string, "total": total, "items": strs}
    head = data[:window]
    rep["heuristic_window"] = len(head)
    sstr = []
    stotal = 0
    for k in (4, 5, 6):
        items, t = strided_strings(head, k, min_string, max_strings)
        sstr.extend(items)
        stotal += t
    sstr.sort(key=lambda s: (s["offset"], s["stride"]))
    rep["strided_strings"] = {"min_len": min_string, "total": stotal,
                              "items": sstr[:max_strings]}
    rep["word_alignment"] = [word_stats(head, k) for k in (4, 5, 6)]
    rep["chunk_chains"] = chunk_chains(data)
    labels = {m["label"] for m in rep["magic"]}
    if "adi21k-coff-plain" in labels:
        rep["coff"] = parse_coff_plain(data, st.st_size)
    else:
        rep["coff"] = None
    if labels & {"scope-sc-scrambled", "scope-xg-scrambled"}:
        rep["protection"] = ("scrambled container recognised by magic only; "
                             "out of scope, not circumvented")
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file")
    ap.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    ap.add_argument("--block-size", type=int, default=DEFAULT_BLOCK)
    ap.add_argument("--max-strings", type=int, default=DEFAULT_MAX_STRINGS)
    ap.add_argument("--min-string", type=int, default=DEFAULT_MIN_STRING)
    ap.add_argument("--window", type=int, default=DEFAULT_WINDOW,
                    help="bytes analysed by word-stride heuristics")
    a = ap.parse_args(argv)
    if a.max_bytes < 0 or a.block_size < 1 or a.max_strings < 0 or a.min_string < 1 \
            or a.window < 0:
        ap.error("limits must be positive")
    rep = inspect_file(a.file, a.max_bytes, a.block_size, a.max_strings,
                       a.min_string, a.window)
    json.dump(rep, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if "size" in rep else 1


if __name__ == "__main__":
    sys.exit(main())
