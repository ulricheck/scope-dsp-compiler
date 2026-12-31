# sharc-kc IR subset V16 (per-module RND32, contract v0.17)

Lane A8 (lab/llvm), D-053. This file extends `IR-SUBSET-V15.md` and the
earlier subsets; those rules stay valid. Nothing here changes the IR subset:
the same kernels are accepted. With `--contract 17` a kernel whose results
depend on MODE1 RND32 sets RND32 for its own body and restores MODE1 before it
exits (DOMAIN_V17 §4, owner decision 2026-12-31). The default contract stays
v0.15 (`--contract 16` as before); without `--contract 17` no output changes.
Diagnostics cite this file as `IR-SUBSET-V16.md §n`.

Evidence classes are those of SPEC.md: **DOC** (public manual, page cited),
**OBS** (authorized measurement, cited through the contract file that records
it), **TEST** (a named CTest of this lane), **HYP** (not established).

## 0. Why

sharc-kc's float semantics is K-1: RND32 = 1, IEEE single rounding, which the
host C reference and VCV Rack compute. The Pulsar II OS runs sync modules with
MODE1 = 0x000014FC, RND32 = 0 (OBS, T2b read-back, recorded in DOMAIN_V17 and
DOMAIN_V11 §2). Under RND32 = 0 the ALU and multiplier round to a 32-bit
significand and keep 40 bits (DOC: DOMAIN_V11 §3.2, UM pp. 2-15, 2-33), so
results can differ from the host by 1 ulp. The V15 emulator found such cases
(modesel; TEST). This subset makes the compiled code K-1 again on the card
without changing anything for the other modules: MODE1 is restored before the
module returns.

## 1. Which kernels get the sequence ("float arithmetic")

A kernel gets the MODE1 sequence exactly when some result can depend on RND32.
The machine forms sharc-kc emits fall into three groups (DOMAIN_V11 §3,
DOMAIN_V17 §3):

1. **Rounding float ops** (`needs_rnd32`, first test): `F = F + F`, `F - F`,
   `F * F`, the multifunction forms `F*F, F±F` and the dual `F+F, F-F`. Under
   RND32 = 0 they round to 32 significand bits and write 40 bits (DOMAIN_V11
   §3.2). Any one of them in the kernel or a helper function triggers the
   sequence.
2. **F40 readers**: `PASS`, `ABS`, `-F` (neg), `MIN`, `MAX`, `COMP(F,F)`,
   conditional `F = PASS F`, `FIX`, `FIX BY`, `TRUNC`, `TRUNC BY` and a float
   register copy. Under RND32 = 0 they read the operand's 40 bits; under
   RND32 = 1 its top 32 bits (x flushed, DOMAIN_V11 §3.1/§3.2). They depend on
   RND32 only if an operand can have x != 0. Every DM load and immediate writes
   x = 0, and every fixed-point result (integer ALU, shifter, SSFR multiply,
   FIX, TRUNC) sets x = 0 (DOMAIN_V11 §3). x != 0 only comes from group 1 or
   from FLOAT (group 3). So an F40 reader triggers the sequence only together
   with a FLOAT in the same kernel.
3. **FLOAT, FLOAT BY**: they round to 40 bits whatever RND32 is (DOC: TR
   p. B-41, UM p. 2-15; DOMAIN_V11 §3.3). r is the same in both modes and only
   x can be non-zero, which only a group 2 reader can see. FLOAT alone does
   not trigger the sequence.

Not RND32-dependent: integer ALU, shifter, SSFR multiply (fixed-point,
DOMAIN_V11 §3), DM moves, DAG forms, branches, DO loops.

The rule is conservative. A FLOAT followed only by a PASS and a store gives the
same word in both modes, because the store drops x, but it still gets the
sequence. The list is the same as the forms that are not settling-safe in
DOMAIN_V17 §3, minus FLOAT/FLOAT BY and SSFR, which do not depend on RND32.
`rnd32_dependent()` in src/codegen.cpp is that list (group 1 + group 2, and
any multifunction form). `needs_rnd32()` is the kernel rule above.

Result (TEST, `llvm_sharc.v16.golden`): 26 of the 49 kernels get the sequence.
The other 23 give the same text at contract 16 and 17. Some of them read
floats with PASS or COMP but never round one and have no FLOAT (median5,
gate_hyst_f, chooser, step_seq, bitgate, bitrev, trigmask, clkdiv2n). The rest
have no float op at all (for example wavelut, chordtab, xorshift). Every one of those 23 runs
under MODE1 = 0x14FC on the real lab::v17 machine without the sequence. It
gives the IR interpreter's results bit for bit (TEST, `llvm_sharc.v16.emulator`,
"no RND32-dependent result" lines).

## 2. The sequence

```
        DM(save) = MODE1;            /* T14 (v0.11 mode1_store_abs) */
        BIT SET MODE1 0x00010000;    /* T18 (v0.17 bit_set_mode1) */
        <settling-safe instruction>  /* the body's first instruction if safe, else NOP */
        ... body ...
        MODE1 = DM(save);            /* T14 (v0.17 mode1_load_abs) */
        <settling-safe instruction>  /* an exit-block instruction if safe, else NOP */
        JUMP ret_sync (DB);
        <delay slot>
        <delay slot>
```

- **Entry:** the save and BIT SET are the first two instructions. The settling
  instruction is the body's first instruction when it is settling-safe (in
  practice a load), otherwise a NOP. The save word is read back unchanged.
  Only RND32 changes (DOMAIN_V17 §2): the mask is exactly 0x00010000.
- **Exit:** a kernel has one exit, the `JUMP ret_sync (DB)`. Every path reaches
  it through the exit block, the straight-line run of instructions after the
  last label or branch before the jump. The restore goes into that block right
  after its last instruction that is not settling-safe (or at its start). The
  next exit-block instruction (in practice an output store) is the settling
  instruction. If there is none, a NOP is used. So the restore is on every
  path, including the early exits and switch branches, which all join before
  the exit block. It is never directly before the jump, never in a delay slot,
  and no float op runs after it.
- **Delay slots:** the sequence instructions are marked and never moved. The
  exit's delay-slot filler stops at them. So the restore and its settling
  instruction are never in a delay slot, and a delay slot never holds a float
  op. The two delay slots are usually NOPs.
- **Calls and loops:** helper functions (CALL/RTS) contain no MODE1 form. They
  run inside the body with RND32 = 1. A MODE1 form is never the last
  instruction of a DO loop (it is not in a loop body at all).
- **K-1 holds in the body:** every RND32-dependent op runs with RND32 = 1, so
  the rules of DOMAIN_V3…V16 apply unchanged.

**Checker** (`mode1_rule_violation`, run on every compiled kernel at contract
17; a violation is `error: internal: the MODE1 rule is broken: ...`):

- a MODE1 form is never in a delay slot and is always unconditional;
- BIT SET uses mask 0x00010000;
- each MODE1 write is followed directly by a settling-safe, non-delay-slot
  instruction (DOMAIN_V17 §3, with R17-2: the check is by form, whatever the
  condition);
- helpers have no MODE1 form;
- a path analysis over the kernel's code (state: not set / RND32 set; joins
  at labels and loop ends must agree) checks the order on every path:
  save, then BIT SET (save done, RND32 not set), RND32-dependent op or call of
  a helper with one only while RND32 is set, restore only while set and from
  the same word, and RND32 not set at the exit jump. "a path reaches the
  exit with RND32 still set (the MODE1 restore is missing on it)" is the
  missing-restore error.

The lane-local executor (`src/mexec.cpp`) checks the same rules dynamically. It
starts with MODE1 = 0x14FC, refuses an unsafe settling instruction, refuses an
RND32-dependent op while RND32 is not in effect, refuses a MODE1 write at a
loop end, and refuses an exit with MODE1 != 0x14FC or a write still settling.

The presence of the sequence is checked too. It is an internal error if the
sequence is present without `needs_rnd32`, or missing with it.

## 3. ABI: the save word

The save word is a module-private DM word named in the `.abi`:

```
mode1save <DM address>
```

- It is needed only for a kernel that gets the sequence at `--contract 17`.
  Without it: "error: the kernel has RND32-dependent float ops; --contract 17
  sets RND32 for the body and needs a MODE1 save word: add `mode1save <DM
  address>` to the .abi (IR-SUBSET-V16.md §3)".
- Refused: a duplicate line, a missing or extra field, an address in the
  short-word space 0x10000-0x1FFFF, an address on a slot word, in the spill
  area or in the local area (TEST, `llvm_sharc.v16.negative`).
- The kernels' `abi/*.abi` files are unchanged: the module writer does not
  accept the line yet (§6). The tests add `mode1save` at the highest free word
  of 0xC000-0xC3FF (expected/v16/abi/<k>.abi for the golden set).
- **Module text** (`--module`): the save word is `_priv + k` where k follows
  the slot layout, G4-A4 scratch and spill words, and comes before the local
  area. The header says `mode1save <k>`, and the private word count includes
  it. It is accessed only by the two Type 14 forms: written by `DM(_priv+k) =
  MODE1` (0x117b…) and read by `MODE1 = DM(_priv+k)` (0x107b…). This is the
  module writer's G4-A4 scratch-word rule (Type 14 only, written and read,
  contiguous after the layout). With the `mode1save` line removed and Type 18
  modelled, the current writer builds the module (checked by hand for
  gain_f32, fir8, stress13 and modesel, TEST-level by inspection only, not a
  CTest).

## 4. Command line

- `--contract 17`: contract v0.17. The MODE1 sequence is added as described in
  §1/§2. A kernel without it gives the contract 16 text byte for byte.
- `--listing17 out.tsv`: the logical listing with the v0.17 op names
  `mode1_store_abs`, `mode1_load_abs` and `bit_set_mode1` (listing9 TSV
  format). For a kernel with the sequence the older listings (`--listing16`,
  `--listing10`, …) are refused with exit 3.
- The text header gets a MODE1 note: "assemble with lab-asm --contract 17".

## 5. Cost (syncCycles)

These are flow-model bounds (module/cycles/flow_model.py, worst path) of the
`--module` text, or of the absolute text when there is no module form, at
contract 16 and 17. The flow model does not cover Type 18 yet. BIT SET MODE1
is counted as one cycle, like every single-word non-branch instruction, by
replacing its word with the NOP word (HYP). TEST: `llvm_sharc.v16.cycles`,
expected/v16/cycles.tsv.

| kernel | instr c16 | instr c17 | syncCycles c16 | syncCycles c17 | delta |
|---|---|---|---|---|---|
| arp8 | 325 | 328 | 326 | 328 | +2 |
| attenuverter | 5 | 10 | 6 | 10 | +4 |
| biquad | 23 | 26 | 24 | 26 | +2 |
| blockgain | 32 | 37 | 143 | 148 | +5 |
| chord4 | 209 | 212 | 210 | 212 | +2 |
| clip_knee | 18 | 22 | 17 | 20 | +3 |
| comb | 26 | 29 | 28 | 31 | +3 |
| comp_knee | 12 | 17 | 13 | 17 | +4 |
| decay_nest | 12 | 16 | 36 | 39 | +3 |
| delayv | 22 | 25 | 29 | 32 | +3 |
| drumsw | 107 | 110 | 36 | 38 | +2 |
| fir8 | 22 | 25 | 65 | 68 | +3 |
| gain_f32 | 5 | 10 | 6 | 10 | +4 |
| mixer2 | 7 | 12 | 8 | 12 | +4 |
| modesel | 62 | 66 | 29 | 32 | +3 |
| ms_width | 11 | 15 | 12 | 15 | +3 |
| muladd | 7 | 12 | 8 | 12 | +4 |
| onepole | 9 | 13 | 9 | 13 | +4 |
| phase_acc | 10 | 14 | 10 | 14 | +4 |
| pow_n | 13 | 17 | unbounded | unbounded | - |
| q31_pan | 22 | 27 | 23 | 27 | +4 |
| quant | 33 | 37 | 34 | 37 | +3 |
| rect_limit | 16 | 21 | 21 | 25 | +4 |
| shaper2 | 13 | 17 | 26 | 29 | +3 |
| smooth8 | 10 | 14 | 32 | 35 | +3 |
| stress13 | 147 | 150 | 392 | 394 | +2 |

- **The cost is +2 to +5 cycles, mean 3.2.** The sequence itself is 3
  instructions: the save, BIT SET and the restore.
- **Extra cost:** a settling NOP when the body does not start with a load. On
  the shortest kernels the exit delay slots can no longer be filled, because
  the restore and its settling store must stay out of them.
- **Lower cost:** +2 where the contract 16 text had a one-cycle stall that the
  new order removes (the flow model's `stalls`).
- **The module writer's syncCycles** is max(flow bound, seg_sync length), so
  for kernels with long switch trees (modesel, drumsw) it is the length.
- **pow_n** has a data-dependent trip count: there is no bound with or without
  the sequence.

## 6. Requests to the module lane (HANDOFF.md)

1. **Accept or ignore `mode1save <addr>` in the .abi.** Today
   write_kernel_module.py refuses it: `gain_f32.abi:9: unrecognised line
   'mode1save 0xC3FF'`. The save word itself already fits the G4-A4
   scratch-word rule.
2. **Model Type 18 (BIT SET/CLR MODE1, top byte 0x14) in flow_model.py.**
   Today: `word 1: instruction type (top byte 0x14) not covered by the model`.

## 7. Tests (`llvm_sharc.v16.*`)

- `llvm_sharc.v16.golden`:
  - covers all 49 kernels at contract 16 and 17;
  - the sequence is present exactly when `needs_rnd32` holds;
  - there are no MODE1 forms at contract 16, and the text is unchanged without
    the sequence;
  - for the 26 float kernels, the IR interpreter, native C (GCC 13, strict
    FP) and the lane-local executor agree (4 option sets × I7 0/1, seeded
    vectors, multi-sample state). The executor starts with MODE1 = 0x14FC and
    checks §2 dynamically.
- `llvm_sharc.v16.emulator`:
  - every float kernel's lab-asm `--contract 17` words decode with the real
    lab::v17::decode to the sharc-kc listing;
  - they run on the real lab::v17::run under MODE1 = 0x14FC (RND32 = 0)
    bit-exactly against the IR interpreter and native C;
  - after every run MODE1 = 0x14FC and no write is settling, on every path
    (all branches, early exits and switch cases the vectors reach, 4 option
    sets, I7 0/1);
  - steps equal the lane-local executor's;
  - stacks are empty, unnamed registers are unchanged, and only the outputs,
    state, spill, local and save words change.
  - **Without the sequence** (the contract 16 text) under 0x14FC, the vectors
    differ from the IR interpreter on 3 to 48 of 48 vectors for every float kernel: for example
    modesel 3/48, quant 5/48, gain_f32 23/48, biquad 48/48 (printed per
    kernel). The test requires modesel to differ.
  - The 23 kernels without the sequence run under 0x14FC unchanged and agree
    with the IR interpreter.
  - asm21k words (expected/v16/asm21k_words.tsv, the golden set, made with
    tools/asm21k_words.sh, the same result twice) equal the lab-asm
    `--contract 17` words. They include the 30 MODE1 words: 117b…, 140b00010000
    and 107b…, the words of research/g21k/fixtures/v17_mode1_words.tsv.
- `llvm_sharc.v16.module`: the `--module` text of every float kernel, with
  pads, outputs and `_priv` placed, runs on lab::v17 under 0x14FC with the IR
  interpreter's results, and MODE1 is restored.
- `llvm_sharc.v16.negative`:
  - **Injected faults** are each an internal error from the checker, on five
    kernels (straight line, branches, nested loops, calls, switch): no restore,
    no settling instruction after the restore, a float op as BIT SET's settling
    instruction, the restore before the last float op.
  - **Mutated code** is refused by the checker. For restore removed and float
    op after the restore, the lane-local executor refuses it too. The
    mutations: restore removed, exit jump right after the restore, float op
    after the restore, BIT SET before the save, BIT SET in a delay slot.
  - A missing `mode1save` is refused, and every bad `mode1save` line too.
  - lab-asm at contract 16 refuses `BIT SET MODE1` and `MODE1 = DM(…)`.
- `llvm_sharc.v16.asm.<k>` (gain_f32 biquad clip_knee shaper2 decay_nest
  fir8 stress13 modesel drumsw q31_pan):
  - the goldens expected/v16/<k>.s17, <k>.v17.tsv, module/<k>.s17 and abi/<k>.abi
    match;
  - the structure (order, settling-safe successors, no float op after the
    restore, nothing before the save) is checked;
  - the older listings are refused;
  - lab-asm `--contract 17` accepts the absolute and module texts, and
    `--contract 16` refuses them;
  - apart from the MODE1 forms and NOPs, the code equals the contract 16 code.
- `llvm_sharc.v16.cycles`: the table of §5.

**File names.** The contract v0.17 goldens are `.s17`, and their asm21k table
is expected/v16/asm21k_words.tsv. Repository-wide scans of other lanes collect
every `.s` and every expected/asm21k_words*.tsv, and they assume contract v0.16
sources: assembler.v17.normal requires `--contract 16` == `--contract 17`
output, and integration.a8v11.threeway requires every table naming a kernel to
match expected/<k>.s. A `.s17` file is ordinary lab-asm source. Assemble it
with `lab-asm --contract 17`.

## 8. Open (HV, round 8)

- DOMAIN_V17 §5: HV-rnd32-switch, HV-rnd32-restore, HV-rnd32-nest. On the card,
  the compiled float kernels should give the host results under BIT SET RND32,
  and MODE1 should read back as 0x14FC after the module. If an interrupt nests
  in a module body it sees RND32 = 1 (HYP: no such OS handler is known to do
  float arithmetic).
- **BIT SET MODE1 timing (HYP, one cycle):** BIT SET is counted as one cycle,
  and the settling instruction is assumed to cost no stall. Both are open until
  the flow model covers Type 18 and round 8 measures them.
