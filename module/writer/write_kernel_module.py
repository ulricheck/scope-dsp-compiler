#!/usr/bin/env python3
"""Build a G4 kernel module (.dsp, plain 0x521c COFF) from a lab.obj.v1 object and a kernel .abi.

Binding interface: include/lab/MODULE-PACKAGING.md s.4 with amendments G4-A1 (s.6)
G4-A2 (s.7), G4-A3 (s.8) and G4-A4 (s.9), D-031. Field evidence: module/WRITER.md s.8.

- seg_sync: the object words and relocations. Imports (EXT, scnum 0): input0..
  input<nIn-1> and ret_sync. Defined (STAT): sync = seg_sync word 0, _out<j> =
  seg_mod word 5 + j, _priv = seg_mod word 6 + nS + nIn (only if the kernel has
  private words). A relocated field holds the addend for an import and
  sym.value + addend for a defined symbol (s.1).
- seg_mod: next, fnInit 0, fnSync (type 4 -> sync), fnAsync 0, changed 0, nS
  sync-out words + 1 spare, nIn input words (type 4 -> inputN), then the private
  region in .abi slot order (state 1, state_array/param_array N, circ L + 1),
  no preset words (HYP-P2). Initial values: 0, except the circ pointer = buffer
  start as a type-4 relocation against _priv (G4-A2, G4-4). param_array words
  are 0 (HYP-P4). G4-A4: the region is sized max(s.2 layout, highest referenced
  _priv offset + 1); words past the s.2 layout are scratch words of routed
  params (0, Type 14 only, written and read, contiguous after the layout).
  IR-SUBSET-V15 s.3: with an .abi `local <addr> <N>` line, a local area of N words
  follows the scratch words (0; Type 14 and Type 17 references, accessed through
  DAG registers; gaps allowed); the region is then sized to its end.
  IR-SUBSET-V16 s.3 (contract v0.17): with an .abi `mode1save <addr>` line, the MODE1 save word
  is _priv + k after the slot layout, scratch and spill words and before the local area. It is
  the scratch word that Type 14 `DM(_priv + k) = MODE1` writes once and `MODE1 = DM(_priv + k)`
  reads; no other form touches it, and a MODE1 access needs the line.
- seg_desc: nIn, 0, nS, syncCycles, 0, flags 0, then type/min/max per pad:
  0x8001 i32 full range, 0x8002 f32 -1.0f..1.0f (HYP-P3); inputs, then outputs.
  async_in pads (module/ASYNC-PADS.md phase 1): 0x0001 i32, 0x0002 f32, 0x000E midi (0..0xFFFFFFFF);
  one plain word read only by Type 14 Rn = DM(input<i>); sync_in and param pads only by Type 15 with I7.
- seg_name: module short/long name, then short/long name per pad (from the .abi).
- syncCycles = max(flow_model bound, seg_sync length) (cycles/flow_model.py).

- --output-pairs (WRITER.md s.8.5, module/OUTPUT-PAIRS.md): with 2 or more sync outputs each output
  owns a 2-word pair: 2 nS declared outputs, _out<j> = seg_mod word 5 + 2j, the odd declared outputs
  are the pairs' second words (`<name>_w2`, never written as outputs of their own). Off: unchanged bytes.

Usage: write_kernel_module.py OBJ.json KERNEL.abi OUT.dsp [--json FACTS] [--trip WORD=N ...]
       [--instance NAME] [--output-pairs]
Exit 0 ok, 1 refused (diagnostic on stderr, nothing written).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "cycles"))

import coff21k as C  # noqa: E402
import flow_model  # noqa: E402

PAD_KINDS = ("sync_in", "param", "async_in")
PRIV_KINDS = ("state", "state_array", "param_array", "circ")
KINDS = PAD_KINDS + PRIV_KINDS + ("sync_out",)
PAD_DESC = {  # HYP-P3 (MODULE-PACKAGING.md s.4)
    "i32": (0x00008001, 0x80000000, 0x7FFFFFFF),
    "f32": (0x00008002, 0xBF800000, 0x3F800000),
}
# async_in (module/ASYNC-PADS.md s.6.2): one plain DM word, type & 0xC000 == 0 (pulsar_modules.py:57, DOC-3P);
# low nibble 1 int / 2 float / 0xE MIDI word (the catalogue's 0xE rows: bounds 0..0xFFFFFFFF, OBS-cat)
ASYNC_DESC = {
    "i32": (0x00000001, 0x80000000, 0x7FFFFFFF),
    "f32": (0x00000002, 0xBF800000, 0x3F800000),
    "midi": (0x0000000E, 0x00000000, 0xFFFFFFFF),
}
TOP_T15_I7_LOAD = 0xAE                               # Rn = DM(data32, I7): sync_in / param pads
TOP_T14_LOAD = 0x10                                  # Rn = DM(addr32): async_in pads (decoder lane OPEN-1)
OBJ_KEYS = ["schema", "section", "space", "entry", "words", "relocs", "externs"]
FIELD = {2: (0xFFFFFF, 24), 3: (0xFFFFFFFF, 32)}
MODULE_FLAGS = 0
ASYNC_CYCLES = 0
PAIR_SUFFIX = "_w2"                                   # s.8.5: name of an output pair's second word
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
U32_RE = re.compile(r"0[xX][0-9a-fA-F]+|[0-9]+")    # decimal or 0x hex, as sharc-kc's parse_u32 takes them
MAX_SPILL = 256                                      # IR-SUBSET-V13.md s.2
MAX_LOCAL = 1024                                     # IR-SUBSET-V15.md s.3
UREG_MODE1 = 0x7B                                    # TR Table A-9 (assembler/ENCODING.md)
T14_LOAD, T14_STORE = 0x10, 0x11
T18_TOP = 0x14                                       # BIT SET/CLR sreg data32 (Type 18, TR p. A-72)


class KmodError(Exception):
    pass


# ------------------------------------------------------------------ inputs
def parse_abi(path: str) -> dict:
    """sharc-kc kernel ABI manifest: `kernel`, `code_base`, `ret_sync`, `slot`, `spill` and `local` lines.

    `spill <addr> <N>` (experimental/llvm-sharc/IR-SUBSET-V13.md s.2, D-050) is checked and then
    ignored: in a module the spill words are _priv offsets past the slot layout (V13 s.4), i.e.
    G4-A4 scratch words that scratch_words() sizes and checks from the object.
    `local <addr> <N>` (IR-SUBSET-V15.md s.3): the same checks, and no overlap with the spill area.
    The address is ignored; N sizes the module's local area (private_words()).
    `mode1save <addr>` (IR-SUBSET-V16.md s.3): one word with sharc-kc's refusals (duplicate, fields,
    short-word space, a slot word, the spill or the local area). The address is ignored; in a module
    the word is a _priv offset (mode1_word())."""
    kernel, slots, spill, spill_where = None, [], None, None
    local, local_where = None, None
    mode1, mode1_where = None, None
    with open(path, encoding="utf-8") as fh:
        for ln, line in enumerate(fh, 1):
            f = line.split("#", 1)[0].split()
            if not f:
                continue
            where = f"{os.path.basename(path)}:{ln}"
            if f[0] == "kernel" and len(f) == 2 and kernel is None:
                kernel = f[1]
            elif f[0] in ("code_base", "ret_sync") and len(f) == 2:
                int(f[1], 0)                               # absolute-form addresses: unused in a module
            elif f[0] == "spill":
                if len(f) != 3 or not all(U32_RE.fullmatch(x) and int(x, 0) <= 0xFFFFFFFF for x in f[1:]):
                    raise KmodError(f"{where}: expected: spill <DM address> <N> (IR-SUBSET-V13.md s.2)")
                if spill is not None:
                    raise KmodError(f"{where}: duplicate spill line (IR-SUBSET-V13.md s.2)")
                spill, spill_where = (int(f[1], 0), int(f[2], 0)), where
                if not 1 <= spill[1] <= MAX_SPILL:
                    raise KmodError(f"{where}: the spill area must be 1..{MAX_SPILL} words (IR-SUBSET-V13.md s.2)")
            elif f[0] == "mode1save":
                if len(f) != 2 or not (U32_RE.fullmatch(f[1]) and int(f[1], 0) <= 0xFFFFFFFF):
                    raise KmodError(f"{where}: expected: mode1save <DM address> (IR-SUBSET-V16.md s.3)")
                if mode1 is not None:
                    raise KmodError(f"{where}: duplicate mode1save line (IR-SUBSET-V16.md s.3)")
                mode1, mode1_where = int(f[1], 0), where
            elif f[0] == "local":
                if len(f) != 3 or not all(U32_RE.fullmatch(x) and int(x, 0) <= 0xFFFFFFFF for x in f[1:]):
                    raise KmodError(f"{where}: expected: local <DM address> <N> (IR-SUBSET-V15.md s.3)")
                if local is not None:
                    raise KmodError(f"{where}: duplicate local line (IR-SUBSET-V15.md s.3)")
                local, local_where = (int(f[1], 0), int(f[2], 0)), where
                if not 1 <= local[1] <= MAX_LOCAL:
                    raise KmodError(f"{where}: the local area must be 1..{MAX_LOCAL} words (IR-SUBSET-V15.md s.3)")
            elif f[0] == "slot" and len(f) >= 6:
                kind = f[3]
                if kind not in KINDS:
                    raise KmodError(f"{where}: unknown slot kind {kind!r}")
                if f[4] not in (ASYNC_DESC if kind == "async_in" else PAD_DESC):
                    raise KmodError(f"{where}: unknown slot type {f[4]!r}" +
                                    (" (midi is an async_in type only)" if f[4] == "midi" else ""))
                want = {"state_array": 7, "param_array": 7, "circ": 8}.get(kind, 6)
                if len(f) != want:
                    raise KmodError(f"{where}: {kind} slot needs {want} fields")
                s = {"arg": int(f[1], 0), "name": f[2], "kind": kind, "type": f[4], "len": 1,
                     "where": where, "words": f[5:]}       # addresses: checked only against a spill line
                if not NAME_RE.match(s["name"]):
                    raise KmodError(f"{where}: bad slot name {s['name']!r}")
                if kind in ("state_array", "param_array", "circ"):
                    s["len"] = int(f[6], 0)
                    if s["len"] < 1:
                        raise KmodError(f"{where}: length must be >= 1")
                slots.append(s)
            else:
                raise KmodError(f"{where}: unrecognised line {line.strip()!r}")
    if kernel is None or not NAME_RE.match(kernel):
        raise KmodError(f"{path}: missing or bad `kernel` line")
    slots.sort(key=lambda s: s["arg"])
    if [s["arg"] for s in slots] != list(range(len(slots))):
        raise KmodError(f"{path}: slot args must be 0..{len(slots) - 1} without gaps or duplicates")
    if spill is not None:
        check_spill_area(spill, slots, spill_where)
    if local is not None:
        check_spill_area(local, slots, local_where, "local", "IR-SUBSET-V15.md s.3")
        if spill is not None and local[0] < spill[0] + spill[1] and spill[0] < local[0] + local[1]:
            raise KmodError(f"{local_where}: the local area overlaps the spill area (IR-SUBSET-V15.md s.3)")
    if mode1 is not None:
        ref = "IR-SUBSET-V16.md s.3"
        if 0x10000 <= mode1 < 0x20000:
            raise KmodError(f"{mode1_where}: the mode1save word lies in the short-word space 0x10000-0x1FFFF ({ref})")
        check_spill_area((mode1, 1), slots, mode1_where, "mode1save", ref)
        for area, what in ((spill, "spill"), (local, "local")):
            if area is not None and area[0] <= mode1 < area[0] + area[1]:
                raise KmodError(f"{mode1_where}: the mode1save word lies in the {what} area ({ref})")
    out = {"kernel": kernel, "slots": slots, "mode1save": mode1 is not None}
    if local is not None:
        out["local"] = local[1]                       # words of the module's local area
    return out


def check_spill_area(spill: tuple[int, int], slots: list[dict], where: str, what: str = "spill",
                     ref: str = "IR-SUBSET-V13.md s.2") -> None:
    """IR-SUBSET-V13.md s.2 (spill), V15 s.3 (local): [addr, addr + N) does not wrap, misses
    0x10000-0x1FFFF and every slot word (both words of a sync_in/sync_out pair, each array or buffer
    word, a circ pointer word)."""
    lo, hi = spill[0], spill[0] + spill[1]
    if hi - 1 > 0xFFFFFFFF:
        raise KmodError(f"{where}: the {what} area exceeds the 32-bit DM space ({ref})")
    if lo < 0x20000 and hi > 0x10000:
        raise KmodError(f"{where}: the {what} area intersects the short-word space 0x10000-0x1FFFF ({ref})")
    for s in slots:
        addrs = [s["words"][0]] + ([s["words"][2]] if s["kind"] == "circ" else [])
        if not all(U32_RE.fullmatch(x) and int(x, 0) <= 0xFFFFFFFF for x in addrs):
            raise KmodError(f"{s['where']}: bad slot address in {addrs}")
        addr = int(addrs[0], 0)
        width = 2 if s["kind"] in ("sync_in", "sync_out") else s["len"] if s["kind"] in ("state_array", "param_array", "circ") else 1
        ranges = [(addr, addr + width)] + ([(int(addrs[1], 0), int(addrs[1], 0) + 1)] if s["kind"] == "circ" else [])
        if any(lo < b and a < hi for a, b in ranges):
            raise KmodError(f"{where}: the {what} area overlaps a slot word ({s['name']}) ({ref})")


def layout(abi: dict, pairs: bool = False) -> dict:
    """Pads, outputs and private offsets (MODULE-PACKAGING.md s.2 / s.4).

    pairs (WRITER.md s.8.5, module/OUTPUT-PAIRS.md): with 2 or more sync outputs, the module declares
    2 nS sync outputs; output j is declared output 2j at seg_mod word 5 + 2j and owns the pair
    5 + 2j, 5 + 2j + 1 (written with I7), declared output 2j + 1 is its unwritten second word. The
    driver places declared output k at 5 + 2nA + k (pin pulsar_modules.py:296-297), so no two
    outputs share a word. With fewer than 2 outputs nothing changes (no overlap exists)."""
    pads = [s for s in abi["slots"] if s["kind"] in PAD_KINDS]
    outs = [s for s in abi["slots"] if s["kind"] == "sync_out"]
    n_in, n_s = len(pads), len(outs)
    pairs = pairs and n_s >= 2
    n_decl = 2 * n_s if pairs else n_s
    priv_base = 6 + n_decl + n_in
    priv, off = [], 0
    for s in abi["slots"]:
        if s["kind"] not in PRIV_KINDS:
            continue
        size = s["len"] + 1 if s["kind"] == "circ" else s["len"]
        priv.append(dict(s, off=off, size=size))
        off += size
    return {"pads": pads, "outs": outs, "nIn": n_in, "nS": n_s, "nS_decl": n_decl, "pairs": pairs,
            "out_word": [5 + (2 * j if pairs else j) for j in range(n_s)], "priv_base": priv_base,
            "priv": priv, "priv_size": off}


def read_obj(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    try:
        pairs = json.loads(text, object_pairs_hook=lambda kv: kv)
        obj = json.loads(text)
    except json.JSONDecodeError as e:
        raise KmodError(f"{path}: not JSON ({e})") from None
    if [k for k, _ in pairs] != OBJ_KEYS:
        raise KmodError(f"{path}: keys are not the lab.obj.v1 keys {OBJ_KEYS}")
    if (obj["schema"], obj["section"], obj["space"]) != ("lab.obj.v1", "seg_sync", "pm"):
        raise KmodError(f"{path}: not a lab.obj.v1 seg_sync/pm object")
    words = []
    for w in obj["words"]:
        if not (isinstance(w, str) and re.fullmatch(r"[0-9a-f]{12}", w)):
            raise KmodError(f"{path}: word {w!r} is not 12 lowercase hex digits")
        words.append(int(w, 16))
    if not words:
        raise KmodError(f"{path}: no words")
    last = -1
    for r in obj["relocs"]:
        if list(r) != ["word", "type", "symbol", "addend"] or r["type"] not in FIELD:
            raise KmodError(f"{path}: bad relocation {r}")
        if not last < r["word"] < len(words):
            raise KmodError(f"{path}: relocations not sorted, duplicated or outside the words")
        last = r["word"]
        mask, width = FIELD[r["type"]]
        if not -(1 << (width - 1)) <= r["addend"] < (1 << (width - 1)):
            raise KmodError(f"{path}: addend {r['addend']} out of the signed {width}-bit range (G4-A1 Q-G4-7)")
        if words[r["word"]] & mask != r["addend"] & mask:
            raise KmodError(f"{path}: word {r['word']} field does not hold the addend")
    used = sorted({r["symbol"] for r in obj["relocs"]} - {"sync"}, key=lambda s: s.encode())
    if obj["externs"] != used:
        raise KmodError(f"{path}: externs {obj['externs']} != referenced externs {used} (G4-A1 Q-G4-8)")
    return {"words": words, "relocs": obj["relocs"], "entry": obj["entry"]}


# ------------------------------------------------------------------ module
def name_words(strings: list[str]) -> list[int]:
    out = []
    for s in strings:
        for ch in s.encode("ascii"):
            if not 0x20 <= ch < 0x7F:
                raise KmodError("non-printable name character")
            out.append(ch)
        out.append(0)
    return out


def check_site(r: dict, w: int, lay: dict, n: int, local: bool = False) -> None:
    """Allowed symbol/form pairs (MODULE-PACKAGING.md s.2, s.3; scratch words G4-A4 s.9)."""
    sym, t, k, top = r["symbol"], r["type"], r["addend"], w >> 40
    where = f"seg_sync[{r['word']}] {sym}"
    m_in, m_out = re.fullmatch(r"input(\d+)", sym), re.fullmatch(r"_out(\d+)", sym)
    if sym == "ret_sync":
        ok = t == 2 and top == 0x06 and k == 0
    elif sym == "sync":
        ok = t == 2 and top == 0x06 and 0 <= k < n
    elif m_in:
        ok = t == 3 and k == 0 and int(m_in.group(1)) < lay["nIn"] and m_in.group(1) == str(int(m_in.group(1)))
        if ok and lay["pads"][int(m_in.group(1))]["kind"] == "async_in":
            # ASYNC-PADS.md s.6.2: Type 14 Rn/Fn = DM(input<i>) only (top 0x10, UREG column 0: R0-R15; not
            # the DAG1 loads 0x101x-0x104x nor MODE1 0x107B); never DM(input<i>, I7), never a store
            if top != TOP_T14_LOAD or ((w >> 32) & 0xFF) >> 4 != 0:
                raise KmodError(f"{where}: an async_in pad is read only as Rn = DM({sym}) (Type 14, top byte 0x10, "
                                f"UREG R0-R15), not top byte 0x{top:02x} UREG 0x{(w >> 32) & 0xFF:02x} "
                                "(module/ASYNC-PADS.md s.6.2)")
        elif ok and top != TOP_T15_I7_LOAD:
            raise KmodError(f"{where}: a sync_in or param pad is read only as Rn = DM({sym}, I7) (Type 15), not "
                            f"top byte 0x{top:02x} (an async_in slot is read with Type 14)")
    elif m_out:
        ok = t == 3 and top in (0xAE, 0xAF) and k == 0 and int(m_out.group(1)) < lay["nS"] \
            and m_out.group(1) == str(int(m_out.group(1)))
    elif sym == "_priv":
        ok = t == 3 and top in (0x0F, 0x10, 0x11) and k >= 0
        if ok and k >= lay["priv_size"] and top == 0x0F and not local:
            raise KmodError(f"{where}: scratch word _priv + {k} (past the s.2 layout of {lay['priv_size']} words) "
                            "is referenced by Type 17; scratch words are only Type 14 DM(_priv + k) (G4-A4)")
        if ok and top == 0x0F:
            ok = ((w >> 32) & 0xFF) >> 4 in (1, 4)     # Type 17 into an I or B register (TR Table A-9)
    else:
        raise KmodError(f"{where}: symbol is not ret_sync, sync, inputN, _out<j> or _priv")
    if not ok:
        raise KmodError(f"{where}: type {t}, addend {k} or instruction form (top byte 0x{top:02x}) not allowed")


def private_words(obj: dict, lay: dict, local: int | None) -> tuple[list[int], int | None]:
    """_priv offsets past the s.2 layout: (G4-A4 scratch words, start of the local area or None).

    Without a `local` line every such offset is a scratch word (scratch_words). With one
    (IR-SUBSET-V15.md s.3) the local area starts at the lowest offset past the layout that a
    Type 17 `B/I = _priv + k` references (the first DAG-addressed array; sharc-kc lays the
    arrays out from local_off = slot words + scratch + spill words), or right after the last
    referenced offset if no Type 17 points past the layout (right after the MODE1 save word if
    there is one, IR-SUBSET-V16 s.3). The words before it are scratch
    words; the area is `local` words long, and every _priv offset at or past its start must lie
    inside it. Words reached only through DAG registers (Types 3, 4, 15) are not referenced by
    a relocation, so the area is sized from the .abi, not from the object."""
    past = [(r["addend"], obj["words"][r["word"]] >> 40) for r in obj["relocs"]
            if r["symbol"] == "_priv" and r["addend"] >= lay["priv_size"]]
    if local is None:
        return scratch_words(obj, lay), None
    t17 = [k for k, top in past if top == 0x0F]
    # IR-SUBSET-V16 s.3: the MODE1 save word is the last word before the local area, so with no
    # Type 17 into the area it bounds the area from below (a Type 14 local word, such as the V18
    # table-index transfer word, is otherwise indistinguishable from a scratch word).
    m1 = [r["addend"] for r in obj["relocs"] if r["symbol"] == "_priv" and r["addend"] >= lay["priv_size"]
          and obj["words"][r["word"]] >> 40 in (T14_LOAD, T14_STORE)
          and (obj["words"][r["word"]] >> 32) & 0xFF == UREG_MODE1]
    start = min(t17) if t17 else (max(m1) + 1 if m1 else max([k + 1 for k, _ in past], default=lay["priv_size"]))
    for k, _ in past:
        if k >= start + local:
            raise KmodError(f"_priv + {k} is past the local area (_priv + {start}, {local} words of the .abi `local` "
                            "line, IR-SUBSET-V15.md s.3)")
    return scratch_words(obj, lay, start), start


def scratch_words(obj: dict, lay: dict, end: int | None = None) -> list[int]:
    """G4-A4 (s.9): _priv offsets past the s.2 layout (and below `end`, the local area). They must
    follow the layout contiguously (no gap, no unreferenced word) and each must be written (Type 14
    store) and read (Type 14 load)."""
    uses: dict[int, set[int]] = {}
    for r in obj["relocs"]:
        if r["symbol"] == "_priv" and r["addend"] >= lay["priv_size"] and (end is None or r["addend"] < end):
            uses.setdefault(r["addend"], set()).add(obj["words"][r["word"]] >> 40)
    offs = sorted(uses)
    if end is not None and offs != list(range(lay["priv_size"], end)):
        raise KmodError(f"_priv offsets {offs} past the s.2 layout ({lay['priv_size']} words) leave a gap before the "
                        f"local area at _priv + {end}: scratch words must follow the layout contiguously (G4-A4)")
    want = list(range(lay["priv_size"], lay["priv_size"] + len(offs)))
    if offs != want:
        gap = sorted(set(range(lay["priv_size"], offs[-1] + 1)) - set(offs))
        raise KmodError(f"_priv offsets {offs} past the s.2 layout ({lay['priv_size']} words) leave a gap at {gap}: "
                        "scratch words must follow the layout contiguously (G4-A4)")
    for k in offs:
        if 0x11 not in uses[k] or 0x10 not in uses[k]:
            raise KmodError(f"scratch word _priv + {k} is {'never written' if 0x11 not in uses[k] else 'never read'}"
                            " by Type 14: a routed param (G4-A4) or a spill word (IR-SUBSET-V13.md s.4) is stored and loaded through it")
    return offs


def mode1_word(obj: dict, lay: dict, scratch: list[int], has_line: bool) -> int | None:
    """IR-SUBSET-V16.md s.3: the _priv offset of the MODE1 save word, or None (no MODE1 sequence).

    Every Type 14 access with UREG MODE1 must be to one _priv offset k past the slot layout, which is
    the last scratch word (after the routed-param and spill words, before the local area); k is written
    once (DM(_priv + k) = MODE1) and read (MODE1 = DM(_priv + k)) and no other access touches it. A
    MODE1 access or a Type 18 word needs the .abi line."""
    ref = "IR-SUBSET-V16.md s.3"
    m1 = {}
    other = set()
    for r in obj["relocs"]:
        if r["symbol"] != "_priv":
            continue
        w = obj["words"][r["word"]]
        top, ureg = w >> 40, (w >> 32) & 0xFF
        if top in (T14_LOAD, T14_STORE) and ureg == UREG_MODE1:
            m1.setdefault(r["addend"], []).append(top)
        else:
            other.add(r["addend"])
    t18 = [i for i, w in enumerate(obj["words"]) if w >> 40 == T18_TOP]
    if not m1:
        if t18:
            raise KmodError(f"seg_sync[{t18[0]}]: BIT SET/CLR MODE1 without a MODE1 save and restore through a "
                            f"mode1save word ({ref})")
        return None
    if not has_line:
        raise KmodError(f"MODE1 is saved to _priv + {min(m1)} but the .abi has no mode1save line ({ref})")
    if len(m1) != 1:
        raise KmodError(f"MODE1 is saved to or restored from several private words {sorted(m1)} ({ref})")
    (k, tops), = m1.items()
    if k < lay["priv_size"] or not scratch or k != scratch[-1]:
        raise KmodError(f"the MODE1 save word _priv + {k} is not the last word after the slot layout, scratch and "
                        f"spill words (scratch {scratch}) ({ref})")
    if tops.count(T14_STORE) != 1 or T14_LOAD not in tops:
        raise KmodError(f"the MODE1 save word _priv + {k} must be written once and read ({ref})")
    if k in other:
        raise KmodError(f"the MODE1 save word _priv + {k} is also accessed by a form other than the MODE1 save and "
                        f"restore ({ref})")
    return k


def table_symbols(abi: dict, lay: dict, instance: str | None, fixed: list[str]) -> list[dict]:
    """WRITER.md s.8.4: one defined C_EXT seg_mod symbol per param_array, `<instance>.<slot>`
    (instance = the kernel name by default), at the array's first private word _priv + off, so a
    host can write element e with the pin's module_set_value(mod, name, value, e).

    Names are C identifiers joined by one '.', which no identifier contains, so the rule stays
    unique when one module later holds several kernel instances. The native lookup compares a
    stored name of 8 characters or fewer with strncmp(8) (fork docs/module_loading.md s.1.1), so a
    stored name of exactly 8 characters also matches any query that starts with it: no symbol of
    the module may start with another symbol's 8-character name."""
    inst = abi["kernel"] if instance is None else instance
    if not NAME_RE.match(inst):
        raise KmodError(f"bad instance name {inst!r} (a C identifier, WRITER.md s.8.4)")
    out = [{"symbol": f"{inst}.{p['name']}", "slot": p["name"], "type": p["type"], "off": p["off"],
            "n": p["len"], "seg_mod_word": lay["priv_base"] + p["off"]}
           for p in lay["priv"] if p["kind"] == "param_array"]
    names = fixed + [t["symbol"] for t in out]
    if len(set(names)) != len(names):
        raise KmodError(f"duplicate symbol names {sorted(n for n in set(names) if names.count(n) > 1)} "
                        "(WRITER.md s.8.4)")
    for a in names:
        for b in names:
            if a != b and len(a) == 8 and b.startswith(a):
                raise KmodError(f"symbol {b} starts with the 8-character symbol {a}: the native 8-character "
                                "name match cannot tell them apart (WRITER.md s.8.4)")
    return out


def build(obj: dict, abi: dict, trips: dict[int, int] | None = None,
          instance: str | None = None, pairs: bool = False) -> tuple[bytes, dict]:
    lay = layout(abi, pairs)
    n_in, n_s, pb = lay["nIn"], lay["nS"], lay["priv_base"]
    n_d, ow = lay["nS_decl"], lay["out_word"]
    words, n = list(obj["words"]), len(obj["words"])
    for r in obj["relocs"]:
        check_site(r, words[r["word"]], lay, n, abi.get("local") is not None)
    scratch, local_off = private_words(obj, lay, abi.get("local"))
    m1 = mode1_word(obj, lay, scratch, abi.get("mode1save", False))
    slot_words = lay["priv_size"]
    priv_size = slot_words + len(scratch) if local_off is None else local_off + abi["local"]
    value = {"sync": 0, "_priv": pb}
    value.update({f"_out{j}": ow[j] for j in range(n_s)})
    sync_relocs = []
    for r in obj["relocs"]:
        if r["symbol"] in value:                      # defined: field = sym.value + addend
            mask, width = FIELD[r["type"]]
            v = value[r["symbol"]] + r["addend"]
            if not 0 <= v <= mask:
                raise KmodError(f"seg_sync[{r['word']}]: value {v} does not fit {width} bits")
            words[r["word"]] = (words[r["word"]] & ~mask) | v
        sync_relocs.append(C.Reloc(r["word"], r["symbol"], r["type"]))
    if not any(r["symbol"] == "ret_sync" for r in obj["relocs"]):
        raise KmodError("seg_sync has no JUMP ret_sync (DB) exit")
    cyc = flow_model.model_words(obj["words"], obj["relocs"], trips)
    sync_cycles = max(cyc["sync_cycles"], n)
    # seg_mod
    mod = [0] * (pb + priv_size)                     # scratch words: 0 (G4-A4); local words: 0 (V15 s.3)
    mod_relocs = [C.Reloc(2, "sync", 4)] + [C.Reloc(6 + n_d + i, f"input{i}", 4) for i in range(n_in)]
    for p in lay["priv"]:
        if p["kind"] == "circ":
            ptr = pb + p["off"] + p["len"]
            mod[ptr] = pb + p["off"]                 # _priv.value + buffer offset (G4-4)
            mod_relocs.append(C.Reloc(ptr, "_priv", 4))
    # seg_desc, seg_name
    desc = [n_in, 0, n_d, sync_cycles, ASYNC_CYCLES, MODULE_FLAGS]
    names = [f"lab_{abi['kernel']}"[:31], f"SHARC Lab {abi['kernel']} kernel (original, sharc-kc)"]
    for s in lay["pads"] + lay["outs"]:
        desc += list((ASYNC_DESC if s["kind"] == "async_in" else PAD_DESC)[s["type"]])
        names += [s["name"], f"{s['name']} ({s['kind']} {s['type']})"]
        if lay["pairs"] and s["kind"] == "sync_out":    # s.8.5: the pair's second word, never wired
            desc += list(PAD_DESC[s["type"]])
            names += [f"{s['name']}{PAIR_SUFFIX}", f"{s['name']} 2nd word (unused)"]
    sections = [
        C.Section("seg_sync", "PM", words, sync_relocs),
        C.Section("seg_mod", "DM", mod, mod_relocs),
        C.Section("seg_desc", "DM", desc),
        C.Section("seg_name", "DM", name_words(names)),
    ]
    symbols = [C.Symbol(f"input{i}") for i in range(n_in)] + [C.Symbol("ret_sync")]
    symbols.append(C.Symbol("sync", 0, "seg_sync", C.C_STAT))
    symbols += [C.Symbol(f"_out{j}", ow[j], "seg_mod", C.C_STAT) for j in range(n_s)]
    if priv_size:
        symbols.append(C.Symbol("_priv", pb, "seg_mod", C.C_STAT))
    tables = table_symbols(abi, lay, instance, [s.name for s in symbols])
    symbols += [C.Symbol(t["symbol"], t["seg_mod_word"], "seg_mod", C.C_EXT) for t in tables]
    data = C.build(sections, symbols, flags=0, timdat=0)
    facts = {
        "schema": "lab.module.kfacts.v1",
        "kernel": abi["kernel"],
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "names": names,
        "numIn": n_in, "numAsyncOut": 0, "numSyncOut": n_d, **({"output_pairs": True} if lay["pairs"] else {}),
        "syncCycles": sync_cycles, "syncCycles_model": cyc["sync_cycles"], "seg_sync_words": n,
        "sections": {s.name: {"space": s.space, "words": len(s.words), "nreloc": len(s.relocs)} for s in sections},
        "layout": {
            "inputs": {f"input{i}": {"pad": i, "slot": s["name"], "kind": s["kind"], "type": s["type"],
                                     "pad_type": f"0x{(ASYNC_DESC if s['kind'] == 'async_in' else PAD_DESC)[s['type']][0]:08x}",
                                     "seg_mod_word": 6 + n_d + i} for i, s in enumerate(lay["pads"])},
            "outputs": {f"_out{j}": {"slot": s["name"], "type": s["type"], "seg_mod_word": ow[j],
                                     **({"out_pad": 2 * j} if lay["pairs"] else {})}
                        for j, s in enumerate(lay["outs"])},
            "priv_base": pb, "priv_size": priv_size, "slot_words": slot_words,
            "scratch": [{"off": k, "seg_mod_word": pb + k} for k in scratch],
            **({"mode1save": {"off": m1, "seg_mod_word": pb + m1}} if m1 is not None else {}),
            **({"local": {"off": local_off, "words": abi["local"], "seg_mod_word": pb + local_off}}
               if local_off is not None else {}),
            **({"tables": tables, "instance": abi["kernel"] if instance is None else instance} if tables else {}),
            "private": [{"slot": p["name"], "kind": p["kind"], "type": p["type"], "off": p["off"], "size": p["size"]}
                        for p in lay["priv"]],
        },
        "imports": sorted(s.name for s in symbols if s.section is None),
        "cycle_model": {k: cyc[k] for k in ("sync_cycles", "stalls", "loops", "entry_margin")},
    }
    return data, facts


def parse_trips(items: list[str]) -> dict[int, int]:
    out = {}
    for t in items:
        if t in ("", "-"):
            continue
        k, _, v = t.partition("=")
        out[int(k, 0)] = int(v, 0)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("obj")
    ap.add_argument("abi")
    ap.add_argument("out")
    ap.add_argument("--json")
    ap.add_argument("--trip", action="append", default=[], metavar="WORD=N",
                    help="upper trip/pass bound for the LCNTR = ureg or DO UNTIL cond loop at word WORD (HYP-C2)")
    ap.add_argument("--output-pairs", action="store_true",
                    help="give each of 2 or more sync outputs its own 2-word pair (WRITER.md s.8.5)")
    ap.add_argument("--instance", help="instance name for the param_array symbols <instance>.<slot> "
                    "(default: the kernel name, WRITER.md s.8.4)")
    a = ap.parse_args(argv)
    try:
        data, facts = build(read_obj(a.obj), parse_abi(a.abi), parse_trips(a.trip), a.instance, a.output_pairs)
    except (KmodError, C.WriterError, flow_model.FlowError, OSError, ValueError, KeyError, TypeError) as e:
        print(f"write_kernel_module: {e}", file=sys.stderr)
        return 1
    with open(a.out, "wb") as fh:
        fh.write(data)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(facts, fh, indent=1, sort_keys=True)
            fh.write("\n")
    print(f"{facts['sha256']}  {os.path.basename(a.out)}  ({len(data)} bytes, syncCycles {facts['syncCycles']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
