# sharc-kc IR subset V17 (`async_in`, phase 1)

Lane A8 (lab/llvm). This file extends `IR-SUBSET-V16.md` and the earlier
subsets; those rules stay valid. It implements phase 1 of the module lane's
design, module/ASYNC-PADS.md (§6.1): a sync kernel may read **async input
pads**. Async outputs are phase 2 and stay refused. No new machine form is
used: an async read is the Type 14 load `Rn = DM(<addr>)` that a `param`
already uses in the absolute emission. Diagnostics cite this file as
`IR-SUBSET-V17.md §n`. Kernels without an async_in slot compile exactly as
before (every earlier golden is unchanged).

Evidence classes are those of SPEC.md: **DOC** (public manual, page cited),
**DOC-3P** (third-party code or documentation, as module/ASYNC-PADS.md uses
it), **OBS** (authorized measurement), **TEST** (a named CTest of this lane),
**HYP** (not established).

## 1. The slot kind

```
slot <arg> <name> async_in <f32|i32|midi> <DM word address>
```

- **One word.** An async pad is a plain 32-bit DM word, not a double-buffered
  pair. The host writes it with one SetValue, or another module's async
  output writes it (DOC-3P, module/ASYNC-PADS.md §0, §3.1). It takes one word
  in the overlap check, like a param.
- **Types:**
  - `f32` and `i32` read the word as that type.
  - `midi` is an i32 word, `status << 16 | d1 << 8 | d2`, whose bit 31 the
    sender toggles on every new message (DOC-3P, ASYNC-PADS.md §3.3). The
    compiler gives `midi` the i32 semantics and nothing else: the header
    prints `midi` so that the module writer can choose the pad type (nibble
    0xE), but there is no MIDI decoding, no message queue and no
    toggle-detection builtin. A kernel detects new messages itself, as
    midiclk does (§4): it keeps the last word in a `state` slot and tests
    `(w ^ last) < 0`. `midi` on any other kind is refused.
- **Refused:** `async_out` ("not supported yet (phase 2: an async output needs
  a seg_asyn part, module/ASYNC-PADS.md §6.6)"), array forms, other types.
  TEST: `llvm_sharc.v17.negative`.
- **Host reference:** the slot is a per-sample input value, like a param. The
  IR interpreter and the native C build read the word given for that sample.

## 2. Reads: one Type 14 load per sample

- **Why one load.** The word can change at any instruction boundary: the
  host's EPB0 DMA lands at any point of a sample, and async code on the same
  DSP runs between sync interrupts (DOC-3P, ASYNC-PADS.md §3.2). Two loads in
  one sample could see two different values. One load gives the kernel one
  consistent value per sample, the value of the word at that load. A single
  word does not tear (HYP-A2, ASYNC-PADS.md §3.3), so that value is a word
  that was written.
- **The rewrite** (`hoist_async_loads`, src/subset.cpp, before the subset
  check):
  - The kernel argument of an async_in slot may only be the address of plain
    loads of one type.
  - Refused: a store to it, any other use (a call argument for a helper, a
    pointer `select` or `phi`, a GEP), a volatile or atomic load, loads of
    two types.
  - All its loads are replaced by one load at the start of the entry block.
- **Why the rewrite keeps the meaning:**
  - The kernel never writes the slot.
  - Slots do not alias (MEMORY-MODEL.md §3). So a second load in the IR comes
    only from C: C must assume that a store through another pointer may alias
    the slot. asyncgain is that case: clang loads `*g` again after the store
    to `*oa`, and sharc-kc loads it once.
  - The host reference passes one value per sample, so the result is the one
    the C source gives when nothing aliases.
- **The form.** The load is `Rn = DM(<addr>)` (Type 14) in the absolute text
  and `Rn = DM(input<i>)` (Type 14 with the `input<i>` relocation) in the
  `--module` text. **Never** `DM(input<i>, I7)`. A sync pad's I7 read takes
  `input<i> + (wclk & 1)`, which for an async source is the value on even
  samples and the word after it on odd samples. For a same-DSP async output
  that word is the export word (HYP-A1, ASYNC-PADS.md §3.4).
- **Checker** (`async_rule_violation`, run on every compiled kernel; a
  violation is `error: internal: the async_in rule is broken: …`): each
  async_in word is accessed by at most one instruction, an unconditional
  Type 14 load outside any DO loop. The lane-local executor checks the same
  rule dynamically: a second load in one sample, or an I7 read, is refused.
- **Other uses stay refused:**
  - an async_in i32 as a circular-buffer offset or step: that must be a param
    (IR-SUBSET-V9.md §3; the G4-A4 routing is for params only);
  - an async_in as a pointer-select candidate (IR-SUBSET-V12.md §1).

## 3. Writes, async_out, module form

- **Writes:** a store to an async_in is refused ("async_in is read-only;
  writing an async pad is async_out, phase 2").
- **No `async_out` kind** (phase 2). It needs seg_asyn, fnAsync and the async
  chain (ASYNC-PADS.md §6.6).
- **`--module`:**
  - An async_in is an input pad, numbered with sync_in and param in `.abi`
    order (`input<i>`, ASYNC-PADS.md §6.1).
  - The header line of the pad says "async input pad: one word, read once per
    sample as Type 14 DM(input<i>), no I7". Any other access to it is refused
    when the text is emitted.
  - The seg_mod layout does not change: an async input has no extra words
    (ASYNC-PADS.md §1).

## 4. Kernels (original, synthetic; async/)

- **midiclk** (`async/midiclk.c`): a MIDI-clock divider.
  - Slots: `midi` (async_in midi), `div` (async_in i32), `last` and `count`
    (state), `pulse` (sync_out f32), `ticks` (sync_out i32).
  - A new message is detected by a changed bit 31 (`(w ^ last) < 0`). Only
    then is the status checked: a clock message (status 0xF8) advances the
    tick counter, and at `div` ticks (at once when div <= 1) the counter
    restarts and `pulse` is 1.0. A start message (0xFA) resets the counter.
    A word that changes without a toggle is not a message.
  - The status test is `w & 0x00FF0000` against `0x00F80000` / `0x00FA0000`.
    Clang turns it into a `switch i32` (IR-SUBSET-V15.md §1).
- **asyncgain** (`async/asyncgain.c`):
  - Computes `oa = a*g + bias`, `ob = b*g - bias`, with `g` an async_in f32
    control and `bias` a param.
  - The IR loads `g` twice, which shows the rewrite of §2. It has float
    arithmetic, so `--contract 17` adds the IR-SUBSET-V16 MODE1 sequence
    (`mode1save` in its .abi).
- **The async/ directory:** the kernels live there, not in kernels/ and abi/.
  Other lanes' tools pair every `abi/*.abi` with the module writer, and the
  writer does not accept `async_in` yet (§6).
- `tools/build_kernels.sh` regenerates `async/*.ll` with the pinned clang-18.

## 5. Tests (`llvm_sharc.v17.*`)

- **`llvm_sharc.v17.golden`:**
  - Agreement: the IR interpreter, native C (GCC 13, strict FP) and the
    lane-local executor (4 option sets × I7 0/1) agree bit for bit. The
    inputs are 64 vectors × 40 samples with state carried. For midiclk they
    are MIDI words with toggles: clock, start, other and random status, words
    that change without a toggle, and div values 24, 1, 2, 3, 0, −1, 6, 12,
    INT32_MIN, INT32_MAX, 4, 96 and random. midiclk gives 199 clock pulses in
    2560 samples. For asyncgain they are random normal floats, with the
    control changing between samples.
  - One load: every async_in has exactly one Type 14 load in all option
    sets, and in the absolute and module texts. The module text has no
    `DM(input<i>, I7)` for it. asyncgain's IR has 2 loads of `g` and the code
    has 1.
  - Goldens: `expected/v17/<k>.s17` and `expected/v17/module/<k>.s17`
    (`--contract 17`). The suffix is `.s17` as in IR-SUBSET-V16.md §7.
- **`llvm_sharc.v17.emulator`:**
  - Agreement on the real machine: the lab-asm `--contract 17` words decode
    with the real lab::v17::decode to sharc-kc's listing. They run on
    lab::v17::run under MODE1 0x14FC and agree bit for bit with the IR
    interpreter and native C. The run covers 7,680 runs per kernel. Steps
    equal the lane-local executor's, MODE1 is restored, the stacks are empty,
    and only the outputs, state and private words change.
  - **Tearing:** on lab::v17, at every instruction boundary j of a sample,
    the async word is overwritten after j steps with lab::v17::step, the way
    a DMA write or an async module lands. The result must be the IR
    interpreter's result for the new word when j is at most the load's step,
    and for the old word after it, never a mix of the two. midiclk had 8,956
    such writes and asyncgain 4,320.
  - **asm21k:** the asm21k words (`expected/v17/asm21k_words.tsv`, made with
    `tools/asm21k_words.sh <g21k build> <dir> expected/v17`, the same result
    twice) equal the lab-asm words. The async loads are `10000000c300` and
    `10010000c300` (Type 14, top byte 0x10), the same form as a param's
    absolute load.
- **`llvm_sharc.v17.module`:**
  - The module text: the `--module` texts are placed with each async pad as
    one word followed by a junk export word `0x00300C30` (ASYNC-PADS.md
    §3.1). They run on lab::v17 with I7 alternating per sample and give the
    IR interpreter's results.
  - **HYP-A1 contrast:** the same kernel with the pad declared `param` (a
    sync pad, read with I7) is fed by the same async cell. It differs on
    32/32 vectors for both kernels, because it reads the export word on odd
    samples.
- **`llvm_sharc.v17.negative`:**
  - refused IR: store, helper call, pointer select, GEP, volatile load, two
    types, wrong type, async_in as a circular offset;
  - refused `.abi` lines: async_out, midi on a param, f64, an extra field, an
    overlap;
  - mutations of compiled code: a second load and an I7 load are refused by
    the checker and by the lane-local executor; a load inside a DO loop is
    refused by the checker.

## 6. Module writer (module lane; HANDOFF.md)

The syntax is the one in ASYNC-PADS.md §6.1. The writer side is the module
lane's (ASYNC-PADS.md §6.2). This lane needs:

- `PAD_KINDS` gains `async_in`, with pad types 0x0001 (i32), 0x0002 (f32) and
  0x000E (midi).
- `check_site` accepts, for an async_in input, only the Type 14 load: top
  byte 0x10, type-3 relocation against `input<i>`, addend 0.
- Minimal example: `expected/v17/module/midiclk.s17` with `async/midiclk.abi`.
  Today the writer stops with `midiclk.abi:5: unknown slot kind 'async_in'`.

## 7. Open

- **HYP-A2 (one word does not tear):** card test C1 (ASYNC-PADS.md §7).
- **HYP-A1** on the card (C2), and MIDI on a same-DSP wire (C3).
- **OPEN-9 of ASYNC-PADS.md** (one load per sample: verifier rule or
  documented property): this lane makes it a compiler rule. The rewrite and
  the internal checker enforce it, and the kernel author does not have to.
