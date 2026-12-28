# G4 module packaging interface (coordinator-owned, binding; D-031)

This document fixes the interfaces between sharc-kc (`--module`), lab-asm (relocatable
object `lab.obj.v1`), the module writer and the coordinator checks. Evidence classes as SPEC.md.
Loader facts cite snd-pulsar @ ff06f21 `tools/pulsar_modules.py` (DOC-3P, read only, never copied).

## 1. Loader facts the design relies on (DOC-3P)

- Per instance only `seg_mod` (DM) and `seg_sync` (PM) are allocated; `seg_pmco`/`seg_dmda` are
  shared by every instance of a class (`_allocate`). Per-instance state therefore lives in `seg_mod`.
- Relocation types (`relocate`): **2** = absolute, low 24 bits of a PM word (bits 23:0);
  **6** = as 2, PC-relative to the instruction; **3** = low 32 bits of a PM word (bits 31:0);
  **4** = the 32-bit value of a DM word. Any other type is a link error.
- The relocated field holds the addend for an undefined symbol and `sym.value + addend` for a
  defined one. A resolved value < 1 is an unresolved-symbol error.
- `inputN` is resolved to the source's sync-slot address; own sync outputs are the seg_mod words
  `5 + 2nA + j`, and every type-3 site that resolves into that range is remapped to the allocated
  slot (`_map_syncout`). Both are accessed with I7 (double-buffered pair).
- The exit is `JUMP ret_sync (DB)` with a type-2 relocation; the entry is symbol `sync`.

## 2. sharc-kc `--module` emission (A8 lane)

Same instruction selection as the absolute emission, except the slot operands:

| .abi slot | operand in the `.s` | access |
|---|---|---|
| sync_in, i-th pad | `input<i>` | `DM(input<i>, I7)` (Type 15) |
| param (scalar), i-th pad | `input<i>` | `DM(input<i>, I7)` (Type 15): a param is a **sync input pad** (HYP-P1, the LINVOL Vol precedent, WRITER.md) |
| sync_out, j-th | `_out<j>` | `DM(_out<j>, I7)` (Type 15) |
| state, state_array, param_array, circ buffer, circ pointer | `_priv + off` | Type 14 `DM(_priv + off)` or Type 17 `Ik/Bk = _priv + off` |

- Pads are numbered 0.. in `.abi` slot order over the sync_in and param slots.
- `off` follows the `.abi` slot order: each state 1 word, state_array/param_array N words,
  circ: L buffer words then 1 pointer word. The layout is written in the `.s` header.
- The `.s` declares `.EXTERN ret_sync, input0.., _out0.., _priv;` (only those used).
- Internal branches stay as in the absolute emission (labels in the same section).
- All other code (registers, DAG rules, I7 use) is unchanged; `--module` changes no instruction
  form except param reads (Type 14 → Type 15 with I7).

## 3. Relocatable object `lab.obj.v1` (assembler lane)

`lab-asm --format obj FILE.s` writes one JSON object (UTF-8, keys in this order, `\n` at end):

    {"schema":"lab.obj.v1","section":"seg_sync","space":"pm","entry":"<global label>",
     "words":["<12 hex>",...],
     "relocs":[{"word":i,"type":2|3,"symbol":"<name>","addend":a},...],
     "externs":["<name>",...]}

- `words` are the assembled words with every relocated field holding the **addend**
  (two's complement in the field width).
- `relocs` sorted by word; at most one per word. Type 3 for a symbol in a Type 14/15 address or a
  Type 17 data field; type 2 for an extern or an absolute internal code address in a 24-bit field
  (Type 8 absolute jump/call). An absolute internal reference uses the symbol `sync` (the section
  start) with the label offset as addend. PC-relative internal references (DO UNTIL ends, `(PC, k)`
  jumps) need no relocation. Type 6 is not emitted.
- `symbol + k` with a constant k is the addend. A symbol in any other field, a symbol difference
  or an undeclared name is rejected.
- `--format words` with `--extern NAME=ADDR` stays byte-identical to today.
- Words in an object with all externs resolved to addresses A must equal `--format words` with
  `--extern NAME=A` (checked by the coordinator).

## 4. Module (module lane)

`.dsp` built from one `lab.obj.v1` + the kernel `.abi`:

- `seg_sync` = the object words and relocations (symbols `inputN`, `ret_sync` imported EXT;
  `sync` STAT at 0; `_out<j>` STAT at seg_mod word `5 + j`; `_priv` STAT at seg_mod word
  `6 + nS + nIn`).
- `seg_mod`: next, fnInit 0, fnSync (type 4 → `sync`), fnAsync 0, changed 0, nS syncOut words + 1
  spare, nIn input words (type 4 → `inputN`), then the private region in §2 order, **with no preset
  words** (HYP-P2: FORMAT §7 "preset parameter words, then private state" is [L]/UNK). Initial
  values: state 0, param_array from the `.abi` default (0 if none), circ pointer = buffer start.
- `seg_desc`: nIn, 0, nS, syncCycles, 0, flags 0, then per pad type/min/max: sync pads `0x8001`
  (i32) or `0x8002` (f32) with the full range (int: 0x80000000..0x7FFFFFFF; f32: −1.0f..1.0f,
  HYP-P3), outputs likewise.
- `syncCycles` from the module cycle model over the listing, including loop trip counts; ≥ the
  maximum step count of the kernel's oracle rows (checked by the coordinator).
- The writer, the independent reader, the inspector, the re-implemented loader and the upstream
  host-only loader must all accept the module. No scrambling, no `seg_id`, no `.ol`.

## 5. Coordinator checks (G4p gate)

- asm21k assembles each `--module` `.s` to a COFF object (g21k lane); its seg_sync words and
  relocation table (site, type, symbol, field) equal lab.obj.v1's (independent of lab-asm).
- Every kernel module loads host-only (upstream and re-implemented loader agree on placement and
  relocated words); the relocated image, run on lab::v10::run with inputs placed at the linked
  source slots, reproduces every oracle row (lab.a8.*, lab.a8v9.v1, lab.a8v10.v1) as the
  absolute kernels do.
- No module goes to hardware. TRIAL-NOOP and every operator trial stay owner-gated.

## 6. Amendment G4-A1 (2026-12-28, after the g21k relocation reference 76f0caf, Q-G4-1…8)

asm21k (OBS, research/g21k REPORT "G4 relocation reference") relocates internal references
(type 6 against the label for `(PC, lbl)` and DO UNTIL ends; type 2 against the label for internal
absolute jumps and `ureg = lbl`). lab.obj.v1 keeps §3 (no type 6; internal absolute → `sync` +
offset). Both are valid loader input (§1). Hence:

- **Comparison rule (Q-G4-1, Q-G4-2):** for every relocation against an **extern**, (word, type,
  symbol, field) must be equal between asm21k and lab.obj.v1. Internal references are compared at
  the **linked** level: the asm21k object linked by ld21k and the lab.obj.v1 object with its
  relocations applied must give identical words for at least two different seg_sync bases, with
  the same extern values. No other word may differ.
- **Q-G4-3:** a `--module` `.s` contains exactly one section, `seg_sync` (PM). Any other
  `.SEGMENT` is an error in sharc-kc and in `lab-asm --format obj`.
- **Q-G4-4, Q-G4-5, Q-G4-6:** lab-asm itself must reject (asm21k does not, so the gate cannot rely
  on it), each with a negative case: symbol differences (extern or label), symbols in shifter
  immediates, `LCNTR =`, Type 9 `(PC, ext)` and any `(PC, ext)`, `DO ext UNTIL`, `MODIFY(Ik, sym)`,
  `PM(sym)` / `PM(sym, Ik)`, DM `.VAR` initialisers, and undeclared names.
- **Q-G4-7:** addend range (signed, no aliasing): type 3 −2^31 ≤ k ≤ 2^31 − 1; type 2
  −2^23 ≤ k ≤ 2^23 − 1; otherwise rejected (asm21k wraps or saturates silently; not copied).
  The JSON `addend` is the signed integer; the object is one compact JSON line (no spaces) + `\n`.
  `entry` is the single `.GLOBAL` label, at offset 0.
- **Q-G4-8:** `externs` lists only the referenced declared names, sorted by byte value.
  Declared but unused names are allowed and omitted.

## 7. Amendment G4-A2 (2026-12-28, after the llvm lane's --module delivery eb7fcbd, G4-1…5)

- **G4-1 (delayv):** delayv loads params into M registers (Type 14 only in v0.10); a pad read would
  need a Type 15 DAG move (outside the contract) or a different instruction selection. delayv stays
  **absolute-only** in G4p (sharc-kc `--module` refuses it, exit 4). A later step may route such
  params through a data register; that is an instruction-selection change, not part of G4p.
- **G4-2 (param_array):** a param_array is private seg_mod words initialised to **0** in the file.
  How the host writes them is UNK (HYP-P4: preset or host DM write; to be settled against an
  authorised module). The coordinator check writes each row's values into those words before the
  run, exactly as the absolute checks write them to their slot.
- **G4-4 (circ pointer):** the pointer word's initial value is the buffer start, written as a
  **type-4 relocation** against `_priv` with the buffer offset as field (`sym.value + addend`).
- **G4-5:** `_priv` alone (offset 0) and `_priv + k` are both valid; asm21k accepts both.

## 8. Amendment G4-A3 (2026-12-28, after the module lane's delivery e96193f)

- **Register loop bounds:** kept in `module/kernels/modules.tsv` (`trips WORD=N`, HYP-C2, the bounding
  guard named in the note) for G4p. A later step may move them into the `.abi`.
- **Budget:** syncCycles is reported, not limited. A module whose syncCycles exceeds the per-sample
  budget (937 cycles at 60 MHz, A-2) is packaged and checked but marked **over budget, not
  loadable** in STATUS. In G4p this is only pow_n (65550, from its 0..65535 register count).
- **syncCycles floor:** max(model bound, seg_sync length) is accepted (clip_knee 18, clip_knee_abs 19).
- **Names:** seg_name `lab_<kernel>`, pads `<slot>` / `<slot> (<kind> <type>)` are accepted.

## 9. Amendment G4-A4 (2026-12-28, owner: "go ahead with delayv param routing"; replaces G4-1 in §7)

- **Param routing (sharc-kc `--module` only):** a scalar param whose absolute emission loads it
  straight into a DAG register (I/M/L/B by Type 14) is read in three instructions:
  `Rk = DM(input<i>, I7);` (Type 15), `DM(_priv + s) = Rk;` (Type 14), `<dag> = DM(_priv + s);`
  (Type 14). Rk is a data register that is dead at that point (chosen by the register allocator;
  no other instruction changes). The value reaching the DAG register is identical, so every
  domain rule (DOMAIN_V9 §3) and every rejection is unchanged.
- **Scratch words:** one private word per routed param, placed **after** the §2 slot layout, in
  `.abi` slot order. They are listed in the `.s` header as `scratch <param> <off>`.
- **Module writer:** the private region is sized max(§2 layout, highest `_priv` offset referenced by
  the object + 1). Words beyond the §2 layout are scratch, initialised 0 and reported in the
  facts JSON (`layout.scratch`). A referenced offset that is neither a slot word nor follows the
  layout contiguously is rejected.
- **Coordinator check:** scratch words may change during a run; they are not state and are not
  compared, but no other DM word may change.
- The absolute emission is unchanged. delayv joins G4p; the delayv.refused file goes.
