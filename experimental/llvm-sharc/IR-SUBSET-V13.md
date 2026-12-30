# sharc-kc IR subset V13 (register spilling)

Lane A8 (lab/llvm), D-050. This file extends `IR-SUBSET-V12.md`,
`IR-SUBSET-V11.md`, `IR-SUBSET-V10.md`, `IR-SUBSET-V9.md`, `IR-SUBSET-V8.md`,
`IR-SUBSET-V7.md` and `research/llvm/IR-SUBSET.md`. Those rules stay valid
except where this file widens them. Diagnostics cite this file as
`IR-SUBSET-V13.md §n`. Everything not listed here is still rejected with exit
status 2 and a diagnostic. Each new rejection has a case in
`negative/cases.tsv` or in `tools/check_abi.py`.

Before V13, a kernel whose values did not fit the sixteen data registers
(or the `max_regs` of its `.abi`) was rejected with "register pressure exceeds
max_regs=N ... spilling is not implemented". Sequencers, arpeggiators and
shift registers hit this limit with ordinary C. V13 keeps such values in
memory words when, and only when, they do not fit.

**No new contract form.** Spill code uses only forms that sharc-kc already
emits:
- a spill store is `DM(<addr>) = Rn` and a reload is `Rn = DM(<addr>)`: the
  Type 14 absolute moves of the slot words (contract v0.1);
- a rematerialised constant is `Rn = <data32>`: the Type 17 immediate load
  (contract v0.8).

A Type 14 move copies all 32 bits and sets no flag, so f32, i32 and i1 values
(and each half of an i64) are spilled the same way, bit-exactly. No DAG
register is used, so DAG1 streams, circular buffers (IR-SUBSET-V9.md) and the
DAG stall rule of the cycle model are not affected.

The rule has not changed: **the emitted code computes the LLVM IR result on
every in-domain input.** Spilling adds no input-domain restriction.

Hard limits (all enforced, and all checked by `tools/check_asm.py --v13`, by
the lane-local executor or by `llvm_sharc.v13.*`):
- **only when needed.** A kernel that fits its registers produces
  byte-identical output (assembly, listings, `--module`) with or without a
  spill area (`llvm_sharc.v13.nospill`). No earlier expected file changed;
- the V11 setter rule holds: no spill code sits between a flag setter
  (`COMP`, `PASS`, an ALU op) and the conditional or carry instructions that
  read its flags;
- every spill word lies inside the `.abi` spill area (§2) and is used only by
  Type 14 spill stores and reloads. Each word that is reloaded has been
  stored earlier in the same sample on every path, and no value is carried
  from one sample to the next in a spill word;
- at most 256 spill words (`spill <addr> <N>`, N in 1..256).

## 1. What changes for the user

Nothing, unless a kernel needs more registers than `max_regs` (16 by
default). For such a kernel the `.abi` must declare a spill area (§2); without
one the diagnostic is

```
register pressure exceeds max_regs=16 at machine instruction 37: the values do not fit the
register file, and the .abi declares no spill area (add `spill <addr> <N>`, IR-SUBSET-V13.md §2)
```

The diagnostic still contains `register pressure exceeds max_regs=N`, as
before.

`--stats` prints four more fields at the end of its line:

```
kernel shift16 instructions 260 body 259 nops 0 regs 16 s2 1 spills 11 reloads 32 remats 0 spill_words 10
```

`spills` and `reloads` count the Type 14 spill stores and reloads in the
code, `remats` the rematerialised constants (Type 17), and `spill_words` the
words of the spill area used. A kernel without spill code prints
`spills 0 reloads 0 remats 0 spill_words 0`. The assembly header of a kernel
with spill code names the area and the counts:

```
 * Spill area (experimental/llvm-sharc/IR-SUBSET-V13.md section 2): DM 0xC380..0xC39F (32 words), 10 used.
 * Spill code (IR-SUBSET-V13.md section 3): 11 spill stores, 32 reloads (Type 14), 0 rematerialised constants (Type 17).
```

A kernel without spill code gets no such lines.

## 2. The ABI field: `spill <addr> <N>`

One new manifest line (`include/lab/` contracts are unchanged; this is the
sharc-kc `.abi` manifest of `research/llvm/IR-SUBSET.md` §3):

```
spill <DM address> <N>
```

- `<DM address>` is the first word of the area, `<N>` its length in words,
  1..256. Both accept decimal or `0x` hex, as the slot lines do.
- The area `[addr, addr + N)` must not overlap a slot word: both words of a
  `sync_in`/`sync_out` pair, every word of an array or circular buffer, and a
  circular buffer's pointer word.
- It must not intersect the short-word space `0x10000-0x1FFFF`, and it must
  not wrap past `0xFFFFFFFF`.
- At most one `spill` line. The line is optional.

Diagnostics (exit 1, malformed manifest):

| text | when |
|---|---|
| `expected: spill <DM address> <N>` | the line does not have two fields |
| `the spill area must be 1..256 words` | N = 0 or N > 256 |
| `duplicate spill line` | a second `spill` line |
| `the spill area exceeds the 32-bit DM space` | addr + N wraps |
| `the spill area intersects the short-word space 0x10000-0x1FFFF` | as it says |
| `the spill area overlaps a slot word` | as it says |

**Absolute mode** (the default output). Spill word w (w = 0, 1, ...) is the
DM word `addr + w`. The kernel uses the words `0 .. spill_words-1`, densely;
a larger area is allowed and the rest is never touched.

What the caller must provide:
- the area is data memory that the kernel may read and write during its
  sync call, like a state word;
- nothing else may write the area while the kernel runs;
- its contents between calls do not matter. The kernel never reads a spill
  word before it has written it in the same call, and it carries no value
  from one call to the next. The area is not state and needs no
  initialisation. Two kernels that never run at the same time may share an
  area.

The tests run every kernel with junk in the whole area. They also check that
no word outside `0 .. spill_words-1` changes.

**Module mode** (`--module`): see §4. There the `addr` of the line only
identifies the spill words in the absolute code; the words themselves are
relocated into `_priv`.

## 3. The allocator

sharc-kc allocates registers as before: lowering to virtual registers,
multifunction pairing, liveness, coalescing of ties and copies (union-find),
then greedy colouring in order of first occupancy, with bank classes,
precoloured call arguments and results, and clobber masks. If colouring fails
with multifunction pairs, the existing retry runs without pairing first.
**Spilling starts only when colouring fails and no pairs are left.**

Spilling is iterated spill-everywhere with runs and rematerialisation:

1. **Candidates.** The colouring reports the node (a coalesced set of
   virtual registers) that found no register, and the coloured nodes that
   block it: those that interfere with it and hold one of its allowed
   registers. The candidates are those nodes plus the failing node, minus
   any node that:
   - contains a precoloured register (a call argument or result);
   - contains a spill temporary made in an earlier round;
   - is defined or read by a pseudo op (a helper's parameters at its entry);
   - has a definition in a flag group that ends in a branch, `DO` or exit
     and is live after that group. A store would have to follow the branch,
     and the taken path would skip it.
2. **Rematerialisation.** If every definition of a node is the same
   unconditional `Rk = <data32>`, alone in its group, the node needs no
   word. Each use gets a fresh `Rk = <data32>` (Type 17), and the original
   definitions are deleted.
3. **Choice.** For each candidate:
   - *cost* = Σ 10^min(d, 4) over the instructions that reference the node,
     where d is the instruction's `DO` loop depth. Definitions are not
     counted for a rematerialised node;
   - *score* = (instructions the node occupies) / cost, doubled for a
     rematerialised node.

   The highest score wins. A tie goes to the earlier first occupancy, then to
   the lower node number. The score is one IEEE double division of integer
   counts, and every container is ordered, so the choice is
   **deterministic**: the same IR and `.abi` always give the same code.
4. **Rewrite.** The code is cut into flag groups: a setter together with the
   flag readers that directly follow it. Readers are conditional
   instructions and add/sub with carry. A group without readers is a single
   instruction. Spill code is placed only between groups. A *run* is a
   sequence of consecutive groups that reference the spilled node; the run
   ends at a label, a loop end or another pseudo op, at a group that does not
   reference the node, and after a group with a branch. In each run:
   - one fresh temporary replaces the node;
   - it is reloaded once before the run, if the run reads the value before
     defining it;
   - it is stored once after the run, if the run defines the value and the
     value is live afterwards.

   A pending store is placed before a group that contains a branch, so every
   path sees the stored word.

   A phi, argument or result copy:
   - whose source and destination are both in the node disappears;
   - whose destination is in the node becomes a store of the source, or
     nothing if the destination is dead;
   - whose source is in the node becomes a reload (or a rematerialised
     constant) into the destination.

   A node whose stores turn out to be dead (its only uses were copies inside
   the node, an unused phi) loses its stores and its word.
5. **Repeat.** Allocation is redone from the start on the rewritten code. It
   stops when colouring succeeds, when no candidate is left (diagnostic, §7),
   or after 20000 rounds (a non-convergence diagnostic; never seen).

Each spilled node gets its own spill word. Words are numbered in spill
order, across the kernel and its helpers, so a helper call never overwrites
a caller's spill word. No live-range splitting is done and words are not
shared between nodes. The word count can therefore exceed the minimum; the
proof kernels need 6..10.

**Why this is exact.**
- *Value.* Between runs, a spilled node's value lives only in its word.
  - Every run that defines the value and leaves it live ends with a store,
    placed before any branch of the run.
  - Every run that reads the value first begins with a reload.
  - Phi copies into the node are stores of the incoming value on the
    incoming edge; phi copies out of the node are reloads.
  - SSA dominance therefore places a store on every path before each reload,
    in the same call. The lane-local executor refuses any read of a DM word
    that was not written in that call ("read of unwritten DM word"), so every
    test run checks this. Its DM holds only the slot words and starts empty
    for each call.
  - A Type 14 move copies the 32-bit word unchanged, so f32 (including the
    sign of zero), i32 and i1 0/1 values are exact.
- *Flags.* Spill code goes only between flag groups. A setter and its
  readers stay adjacent, so the V11 setter rule holds (checked on every
  kernel, variant and random program: `llvm_sharc.v13.golden` and `.random`
  on the compiler's own instructions, `.emulator` on the decoded words).
  Type 14 and Type 17 instructions also leave ASTAT unchanged.
- *Delay slots.* The delay-slot fill and the Type 9/11 folding run after
  allocation. They see spill code as ordinary Type 14/17 instructions, with
  their usual rules.
- *Loops.* A `DO` is a branch group: a pending store goes before it, and the
  loop end closes every run. Values carried round a loop are phi nodes and
  follow the copy rules. The cost weights keep spill code out of loop bodies
  where a value outside the loop can be spilled instead. A register trip
  count is an ordinary value: it can be spilled and is reloaded before the
  `DO`.
- *DAG.* Spill code names no I, M, L or B register.
- *Calls.* Values live across a helper call are no longer forced into the
  registers the callee leaves alone: they can be spilled around the call.
  Call arguments and results stay precoloured.

## 4. Module packaging (`--module`)

The spill words become private words of the module (MODULE-PACKAGING.md §2,
`_priv`):
- **Place.** Spill word w is `_priv + spill_off + w`. `spill_off` is the size
  of the §2 slot layout plus the G4-A4 scratch words (MODULE-PACKAGING.md
  §9), so the spill words come right after the scratch words.
- **Header.** The `private words` count of the header includes the spill
  words, and one header line lists them:

  ```
   * Module: pads 19, outputs 8, private words 8
   * Spill words (IR-SUBSET-V13.md section 4: _priv + off after the slot layout and the scratch words,
   * Type 14 only, each written before it is read in every sample; not state):
   *   spill 2 6
  ```

  `spill <off> <n>`: n words from `_priv + off`.
- **Access.** Every access to a spill word is a Type 14 `DM(_priv + k) = Rn`
  (store) or `Rn = DM(_priv + k)` (reload), and each word is both stored and
  loaded. `emit_module_asm` refuses any other access to a spill word.
  `tools/check_module.py` checks:
  - the placement;
  - the header line;
  - the Type 14 rule;
  - that the body equals the absolute body with the spill addresses mapped
    to `_priv + spill_off + w`.
- **Not state.** Like the G4-A4 scratch words, spill words are written
  before they are read in every sample. A host may leave them uninitialised
  and need not preserve them between calls.

The module writer (`module/writer/write_kernel_module.py`) rejects every
`.abi` line it does not know, so today it rejects `spill` (as it rejects
`max_regs`). Packaging a V13 kernel with that writer needs a coordinator
change: either accept the line, or ignore it because the header already
carries the spill words. See HANDOFF.md.

## 5. Proof kernels

Original kernels (`kernels/<k>.c`, `.ll` from Clang 18.1.3 with the flags of
`tools/build_kernels.sh`, `abi/<k>.abi`, each with `spill 0xC380 32`).
`expected/<k>.s`, `<k>.v13.tsv` (v0.10-format listing),
`expected/module_v13/<k>.s` and `expected/module_v13/cycles.tsv` are the
goldens. The asm21k words are in `expected/asm21k_words_v13.tsv`.

| kernel | what | instructions | regs | spills | reloads | remats | spill words | steps on lab::v10 | syncCycles |
|---|---|---|---|---|---|---|---|---|---|
| shift16 | 16-stage i32 shift register in one pass: clock edge, reset, sixteen outputs, wrapping sum, XOR, a 16-bit pattern of the low bits | 260 | 16 | 11 | 32 | 0 | 10 | 253..260 | 262 |
| arp8 | arpeggiator: clock and gate edges, an 8-note table in state (push on a key edge, clear), up/down/up-down modes, octave range 1..4, note, CV (f32), gate, pos, oct, lowest/highest note | 325 | 16 | 16 | 30 | 0 | 9 | 206..325 | 326 |
| chord4 | four-step chord sequencer: 16 params (4 chords × 4 voices), length, inversion, reset, four notes and four CVs (f32), step, gate, span, preview | 209 | 16 | 12 | 21 | 16 | 8 | 201..209 | 210 |
| stress13 | 8 f32 and 6 i32 values through a 6-pass counted loop, 4 more values live across the loop, then a branch on `sel` | 147 | 16 | 8 | 17 | 11 | 6 | 387..389 | 392 |

- **instructions** include the final `JUMP ret_sync (DB)` and its slot.
- **syncCycles** is the `module/cycles/flow_model.py` bound of the `lab-asm
  --format obj` object of `expected/module_v13/<k>.s`. Every spill store,
  reload and rematerialised constant on a path counts 1 cycle. They use no
  DAG register, so they add no stall.
- **steps** are the range over the test vectors on the real lab::v10 machine.
  The module images take exactly the steps of the absolute image.

Input domain:
- `shift16`, `arp8`, `chord4`: none. Every 32-bit word at every input,
  param and state word is in the domain. The CVs of arp8 and chord4 convert
  a note clamped to −120..120, so they are exact.
- `stress13`: the eight f32 inputs, g0, g1 and the f32 state must be in N0.
  Normal inputs between 2^−6 and 2^6 stay normal through the loop.

## 6. A lowering fix found by arp8

A `select` lowers to a copy of the false value, then the conditional
`PASS` of the true value. The copy is tied to the result, so it is dropped
when the false value dies at the select (`last_use_is`).

A signed or equality `icmp`, or an `fcmp`, used only as a select or branch
condition is not computed at the compare. Its `COMP` is emitted again at
every select or branch it steers (`flag_prep`). So an operand of such a
compare is also read at those later selects. `last_use_is` did not see that
read. In arp8 the false value of one select was an operand of a compare that
steered a later select, and the tied result overwrote it.

`last_use_is` now treats those later readers as uses. No committed kernel
used this pattern before V13; every earlier expected file is unchanged.
`arp8` and the random programs cover it.

## 7. Rejections

| case | rejected because |
|---|---|
| spill_noarea (`negative/`) | the values do not fit and the `.abi` declares no spill area (§1) |
| spill_small (`negative/`) | the kernel needs 4 spill words, the area has 2 (§2) |
| spill_helper_args (`negative/`) | max_regs 3 with a three-argument helper: every blocker is a call operand or a helper parameter (§3 rule 1) |
| pressure (`negative/`, unchanged) | as before: no spill area (the text now ends with the V13 hint) |
| v13_spill_len0, v13_spill_len257 (`check_abi.py`) | N outside 1..256 |
| v13_spill_overlap, v13_spill_overlap_sync | the area covers a state word / the second word of a sync pair |
| v13_spill_shortword | the area reaches into 0x10000-0x1FFFF |
| v13_spill_wrap | addr + N wraps past 0xFFFFFFFF |
| v13_spill_twice | two `spill` lines |
| v13_spill_fields | `spill` with one field |
| v13_maxregs_noarea | biquad at max_regs 6 without an area |
| v13_spill_small | biquad at max_regs 6 with a 1-word area (needs 2) |

`check_abi.py` also accepts `v13_spill_good` (biquad at max_regs 6 with an
area: 2 spills, 3 reloads) and `v13_spill_unused` (an area that a fitting
kernel does not use).

What still cannot be handled, with the diagnostic
`register pressure exceeds max_regs=N at machine instruction i even with spilling: ...`:
- pressure caused only by values that §3 rule 1 excludes. These are call
  operands and results, a helper's parameters, values defined in a group
  ending in a branch and live after it, and spill temporaries;
- a single instruction whose operands and result together need more than
  max_regs registers.

In practice these show up only at max_regs 3 or 4. The squeeze test refuses
9 of its 216 variants this way: 8 at max_regs 3 and phase64 at max_regs 4.
Every refusal is this diagnostic. Also rejected: more spill words than the
area holds (`the kernel needs N spill words, but the .abi spill area has M`).

## 8. Tests

| CTest | what |
|---|---|
| `llvm_sharc.v13.asm.<k>` | `check_asm.py --v13`: `expected/<k>.s` and `<k>.v13.tsv`. Every spill line is a Type 14 move inside the area, every rematerialised constant a Type 17 immediate, and the header note matches the code |
| `llvm_sharc.v13.module.asm.<k>` | `check_module.py`: `expected/module_v13/<k>.s` plus the §4 rules |
| `llvm_sharc.v13.nospill` | the 36 earlier kernels and the clip_knee_abs variant: `spills 0 reloads 0 remats 0 spill_words 0`, and byte-identical `.s`, `--listing10` and `--module` output (or the same refusal) when a `spill ... 64` line is added |
| `llvm_sharc.v13.cycles` | `--stats` and the flow-model syncCycles of each kernel equal `expected/module_v13/cycles.tsv` |
| `llvm_sharc.v13.golden` | 512 seeded vectors × 24 samples per kernel, state carried: IR interpreter == native C (GCC 13, `tests/host_kernels13.cpp`) == lane-local executor, for 4 option variants and I7 = 0/1. Also checks the spill rules on the compiler's instructions, and covers four hand-written IR cases at max_regs 4..6 (values live across helper calls; an i64 add with carry next to i1 values; a register-count DO loop; a six-phi diamond with f32, i32 and i1 phis) and the two diagnostics |
| `llvm_sharc.v13.squeeze` | the 36 earlier kernels at max_regs 12, 8, 6, 5, 4, 3, each with a free 64-word area. Of 216 variants, 207 compile and 54 of them spill; every compiled variant agrees with the interpreter on the executor (48 vectors, 4 options, I7 = 0/1, states carried) and keeps `regs ≤ max_regs` |
| `llvm_sharc.v13.random.<seed>` | the allocator property test, four seeds × 40 programs. Each random IR kernel has 18 inputs and state, 12 outputs, straight code, diamonds with f32/i32/i1 phis, counted loops with carried values and LCSSA exit phis, selects, shifts, mul by a constant, i1 logic, and is compiled at max_regs 16, 8 or 5. Each must agree with the interpreter on 24 vectors × 4 samples. A failure prints the seed, the index and the IR; `llvm_sharc_v13_test dump <seed> <index>` prints one program |
| `llvm_sharc.v13.emulator` | the asm21k words (route-2 build) == lab-asm words of `expected/<k>.s`, decoded by the real `lab::v10::decode` to sharc-kc's listing. The real `lab::v10::run` (junk in every register, flag and spill word) agrees bit-exactly with the interpreter and native C (256 vectors × 24 samples, I7 = 0/1), with the lane-local executor's steps, empty stacks, and no DM change outside the outputs, the state and the used spill words. The setter rule is checked on the decoded listing. The IR cases, 40 squeeze variants and 40 random programs run there too |
| `llvm_sharc.v13.module` | `--module` == `expected/module_v13/<k>.s`, one `spill` header line right after the layout, each spill word stored and loaded only by Type 14. Two placements of pads, outputs and `_priv` are substituted, assembled with lab-asm and run on lab::v10 with junk in the spill words (128 vectors × 24 samples × I7 = 0/1 × 3 images): bit-exact against the interpreter and native C, the same steps as the absolute image, and steps ≤ syncCycles |

Evidence classes (SPEC.md):
- **OBS-sim**: the lab::v10 runs and the lane-local executor runs.
- **OBS-tool**: the asm21k route-2 words in the fixture.
- **Analytic**: the exactness argument of §3 and the cycle bound of the flow
  model.

Nothing here has run on hardware.

## 9. Out of scope

- Live-range splitting and spill-word sharing (colouring of spill words).
  Every spilled node has its own word.
- Spilling call operands and results, and a helper's parameters.
- Spill words in DAG-addressed memory, or spilling of I/M/L/B registers
  (sharc-kc keeps DAG state in DAG registers only).
- Values carried between samples in spill words (that is state, and needs a
  `state` slot).
- `alloca` (local arrays): still rejected. The proof kernels are written
  without local arrays for this reason.
