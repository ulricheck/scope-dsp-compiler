#!/usr/bin/env python3
"""Build the original SHARC Lab gain or no-op module as a plain 0x521c COFF (.dsp).

Inputs: the encoder output for module/kernels/gain.kernel.tsv or
module/kernels/noop.kernel.tsv (from lab_module_encode). The syncCycles word comes from module/cycles/cycle_model.py.
Every field and its evidence is listed in module/WRITER.md. The module contains
no vendor code or data and imports only `input0`, `input1` and `ret_sync`
(gain) or only `ret_sync` (no-op) (OPEN-QUESTIONS Q9).

Usage: write_module.py ENCODED.tsv OUT.dsp [--kind gain|noop] [--json FACTS.json] [--clock-hz HZ]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "cycles"))

import coff21k as C  # noqa: E402
import cycle_model  # noqa: E402

# ---- module description (WRITER.md §3) ------------------------------------
SHORT_NAME = "LabGain"
LONG_NAME = "SHARC Lab gain 1.31 (original)"
PAD_TYPE_SYNC_FIX = 0x00008001      # sync pad (0xC000 != 0) + low nibble 1 = integer/fix 1.31 word
PADS = [  # (kind, short, long, type, min, max)
    ("in", "In", "Input", PAD_TYPE_SYNC_FIX, 0x80000000, 0x7FFFFFFF),
    ("in", "Vol", "Volume 1.31", PAD_TYPE_SYNC_FIX, 0x00000000, 0x7FFFFFFF),
    ("sync_out", "Out", "Output", PAD_TYPE_SYNC_FIX, 0x80000000, 0x7FFFFFFF),
]
MODULE_FLAGS = 0x00000000          # free DSP placement, no special bits (FORMAT.md §8.1)
ASYNC_CYCLES = 0                   # no seg_asyn

# ---- no-op module (WRITER.md §6) -------------------------------------------
NOOP_SHORT = "LabNoop"
NOOP_LONG = "SHARC Lab no-op (original)"
# NOP = Type 21, TR p. A-77: bits 47:45 000, 44:40 00000, bit 39 0, all other
# bits blank (written 0) -> 000000000000. NOP is not a contract v0.2 form, so
# the encoder rejects it; it is a documented literal here, cross-checked against
# the historical asm21k output (research/g21k/fixtures/asm21k_words.tsv, "NOP;").
NOP_WORD = 0x000000000000


def read_encoded(path: str) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n")
        if header != "idx\tword\treloc\tsymbol\top":
            raise C.WriterError(f"unexpected encoder header {header!r}")
        for line in fh:
            line = line.rstrip("\n")
            if not line:
                continue
            idx, word, reloc, sym, op = line.split("\t")
            if int(idx) != len(rows) or len(word) != 12:
                raise C.WriterError(f"bad encoder row {line!r}")
            rows.append({"idx": int(idx), "word": int(word, 16), "reloc": reloc, "symbol": sym, "op": op})
    return rows


def name_words(strings: list[str]) -> list[int]:
    """seg_name: one character per DM word in the low byte, NUL-separated (FORMAT.md §6)."""
    out = []
    for s in strings:
        for ch in s.encode("ascii"):
            if not 0x20 <= ch < 0x7F:
                raise C.WriterError("non-printable name character")
            out.append(ch)
        out.append(0)
    return out


def gain_parts(rows: list[dict], sync_cycles: int) -> tuple[list, list]:
    """Sections and symbols of the gain module (WRITER.md §3); tests mutate these."""
    n_in = sum(1 for p in PADS if p[0] == "in")
    n_async = sum(1 for p in PADS if p[0] == "async_out")
    n_sync = sum(1 for p in PADS if p[0] == "sync_out")
    if n_async:
        raise C.WriterError("async outputs not supported by this writer")
    # seg_mod layout (FORMAT.md §7): next, fnInit, fnSync, fnAsync, changed,
    # syncOut[j] (nS words + 1 spare), input[i].
    off_sync_out = 5 + 2 * n_async
    off_input = 6 + 2 * n_async + n_sync
    mod_words = [0] * (off_input + n_in)
    mod_relocs = [C.Reloc(2, "sync", 4)]                        # fnSync -> seg_sync entry
    mod_relocs += [C.Reloc(off_input + i, f"input{i}", 4) for i in range(n_in)]   # input pointers
    # seg_sync: words from the encoder; relocation fields already hold the addend
    # (undefined symbol) or sym.value + addend (defined symbol), FORMAT.md §4.
    sync_words, sync_relocs = [], []
    for r in rows:
        sync_words.append(r["word"])
        if r["reloc"] != "-":
            sync_relocs.append(C.Reloc(r["idx"], r["symbol"], int(r["reloc"])))
    desc = [n_in, n_async, n_sync, sync_cycles, ASYNC_CYCLES, MODULE_FLAGS]
    for _, _, _, typ, lo, hi in PADS:
        desc += [typ, lo, hi]
    names = [SHORT_NAME, LONG_NAME]
    for _, short, long, *_ in PADS:
        names += [short, long]
    sections = [
        C.Section("seg_sync", "PM", sync_words, sync_relocs),
        C.Section("seg_mod", "DM", mod_words, mod_relocs),
        C.Section("seg_desc", "DM", desc),
        C.Section("seg_name", "DM", name_words(names)),
    ]
    symbols = [
        C.Symbol("input0"), C.Symbol("input1"), C.Symbol("ret_sync"),       # imports (scnum 0, EXT)
        C.Symbol("sync", 0, "seg_sync", C.C_STAT),                         # sync entry (pulsar_modules Module.entry)
        C.Symbol("_out", off_sync_out, "seg_mod", C.C_STAT),               # own syncOut[0] word
    ]
    return sections, symbols


def noop_rows(rows: list[dict]) -> list[dict]:
    """The encoded exit jump followed by two literal NOP delay slots."""
    if len(rows) != 1 or rows[0]["op"] != "jump" or rows[0]["symbol"] != "ret_sync" or rows[0]["reloc"] != "2":
        raise C.WriterError("no-op kernel must be exactly one encoded JUMP ret_sync (DB) with a type-2 relocation")
    return [dict(rows[0])] + [{"idx": i, "word": NOP_WORD, "reloc": "-", "symbol": "-", "op": "nop"}
                              for i in (1, 2)]


def noop_parts(rows: list[dict], sync_cycles: int) -> tuple[list, list]:
    """Minimal sync module: no pads; seg_mod = 5 header words + 1 syncOut spare (FORMAT.md §7, nS = 0)."""
    sections = [
        C.Section("seg_sync", "PM", [r["word"] for r in rows], [C.Reloc(0, "ret_sync", 2)]),
        C.Section("seg_mod", "DM", [0] * 6, [C.Reloc(2, "sync", 4)]),
        C.Section("seg_desc", "DM", [0, 0, 0, sync_cycles, ASYNC_CYCLES, MODULE_FLAGS]),
        C.Section("seg_name", "DM", name_words([NOOP_SHORT, NOOP_LONG])),
    ]
    symbols = [C.Symbol("ret_sync"), C.Symbol("sync", 0, "seg_sync", C.C_STAT)]
    return sections, symbols


def build_gain_module(rows: list[dict], sync_cycles: int) -> tuple[bytes, dict]:
    return build_module(*gain_parts(rows, sync_cycles), SHORT_NAME, LONG_NAME)


def build_noop_module(rows: list[dict], sync_cycles: int) -> tuple[bytes, dict]:
    return build_module(*noop_parts(rows, sync_cycles), NOOP_SHORT, NOOP_LONG)


def build_module(sections, symbols, short, long) -> tuple[bytes, dict]:
    sync_cycles = sections[2].words[3]
    used = {r.symbol for s in sections for r in s.relocs}
    if used - {s.name for s in symbols}:
        raise C.WriterError(f"kernel references unknown symbols {sorted(used - {s.name for s in symbols})}")
    data = C.build(sections, symbols, flags=0, timdat=0)
    facts = {
        "schema": "lab.module.facts.v1",
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "short": short, "long": long,
        "numIn": sections[2].words[0], "numAsyncOut": sections[2].words[1], "numSyncOut": sections[2].words[2],
        "syncCycles": sync_cycles, "asyncCycles": ASYNC_CYCLES, "flags": MODULE_FLAGS,
        "sections": {s.name: {"space": s.space, "words": len(s.words), "nreloc": len(s.relocs)} for s in sections},
        "seg_sync": [f"{w:012x}" for w in sections[0].words],
        "imports": sorted(s.name for s in symbols if s.section is None),
    }
    return data, facts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("encoded")
    ap.add_argument("out")
    ap.add_argument("--json")
    ap.add_argument("--kind", choices=("gain", "noop"), default="gain")
    ap.add_argument("--clock-hz", type=float, default=cycle_model.DEFAULT_CLOCK_HZ)
    a = ap.parse_args(argv)
    try:
        rows = read_encoded(a.encoded)
        if a.kind == "noop":
            rows = noop_rows(rows)
        cyc = cycle_model.model(rows, clock_hz=a.clock_hz)
        build = build_noop_module if a.kind == "noop" else build_gain_module
        data, facts = build(rows, cyc["sync_cycles"])
    except (C.WriterError, cycle_model.ModelError, OSError, ValueError) as e:
        print(f"write_module: {e}", file=sys.stderr)
        return 1
    facts["cycle_model"] = {k: cyc[k] for k in ("kernel_cycles_doc", "sync_cycles", "budget_cycles",
                                                "budget_fraction", "clock_hz")}
    with open(a.out, "wb") as fh:
        fh.write(data)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(facts, fh, indent=1, sort_keys=True)
            fh.write("\n")
    print(f"{facts['sha256']}  {os.path.basename(a.out)}  ({len(data)} bytes, syncCycles {cyc['sync_cycles']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
