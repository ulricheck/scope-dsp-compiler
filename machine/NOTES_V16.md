# Machine lane notes, contract v0.16 (D-051)

`lab::v16::execute`, `step` and `run` are in `machine/execute_v16.cpp`. They follow
`include/lab/DOMAIN_V16.md` (with the 9d7852d rulings R16-1, R16-3) and `include/lab/contract_v16.hpp` at main
5c3ffce (started at 4c7f2f2). DOMAIN_V15 … V2 apply
underneath. The v0.1 to v0.15 sources and tests are unchanged, so lab::v1 … v15 are frozen.

Sources read: DOMAIN_V16.md, DOMAIN_V15/V13/V12 (unknown flags, F5, L2), DOMAIN_V10 (shifter flags),
DOMAIN_V2 (mul_ssfr), contract_v16.hpp, the lane's own v0.15 sources, integration/studio_kit/t3r6/rows.tsv
(inputs), HARDWARE-VALIDATION.md "T3 round 6" and, for the exact R and ASTAT words of the 22 t6_ssfr rows,
the run summary `results/t3-20261230-205816/summary.txt` in the owner's results archive
`sharc-lab-studio-results-20261230-205845.tar.gz` (read as data only; nothing from it is committed apart from the
22 transcribed values in tests/ssfr_v16.cpp). `decoder/` was not read. `oracle/` was not read.

## Implementation

`execute_v16.cpp` is `execute_v15.cpp` copied into `lab::v16` (it compiles against the v0.16 Cond,
Instruction, Loop and Machine). Changes:

- **S1 (`ssfr`):** exclusions (b) and (c) are removed. R = T + 1 if F > 2³¹ or (F = 2³¹ and T odd), else T.
  (a) still returns `unsupported_number`. The flag code is unchanged and already gives the §1 flags:
  `set_mul_float(R < 0)` sets mn = R < 0 and mv = mu = mi = 0 (known). The sticky bits are not touched.
  The card rows are `static_assert`s too.
- **C1:** `known_cond` accepts sz and not_sz. `evaluate` handles them first: an unknown sz gives
  `unknown` (→ `unsupported_state` at the condition position 4, Machine unchanged). Otherwise the result is
  taken iff sz = 1 (SZ) or sz = 0 (NOT SZ). No other flag is read, so unknown az / an / af / av do not
  matter. Every place that takes a condition (compute, the branches, B1 jump_pc6 with a compute, ELSE
  computes, B3 dm_load_post / dm_store_post) goes through `evaluate`, so all of them accept sz.
  `known_term` (eq…gt) replaces the do_until check `cond == always` and the step() loop-term check: a
  do_until with sz / not_sz is `unsupported` (position 1), and a Loop on the stack whose term is sz /
  not_sz is `unsupported_state` at its e − 2 test, as any loop v0.16 cannot create.
- **F1 (`shifter`):** `sz_known` is set for btst (btst_r / btst_i). For 0 ≤ p ≤ 127 this is DOMAIN_V10 §4.
  For btst_r with p outside 0…127 it is DOMAIN_V13 F5: sz = 1 known, sv = 1, ss = 0, no write (ruling R16-1).
  btst_i outside 0…127 is still `unsupported_number`. For every other shifter op, `st.unk(sz)` (status.sz = 0,
  unknown.sz = 1). sv and ss are unchanged from v0.15. No other op wrote sz in v0.15.
- **Errors and their order:** as v0.15. S1 only turns position-5 `unsupported_number` results into values,
  so a later position (the taken branch's target or stack, position 6) can now be reached (as R15-1).

## Decode switch (step)

`lab::v16::decode` is the decoder lane's (merged into main at 6ddcdcd). In `execute_v16.cpp`, step() calls
`decode_word(w)`:

    #ifndef LAB_MACHINE_V16_DECODE
    #define LAB_MACHINE_V16_DECODE 1
    #endif

- **1 (current):** `lab::v16::decode(w)`, so COND 8 / 24 words decode. Integration gets the real decoder
  from lab_decoder. The machine.v16.* tests link a TEST-ONLY stub instead (tests/stub_decoder_v16.cpp): its own
  words have tag 0xDF, and stub13 words (tag 0xDE) decode through lab::v13::decode with the Cond mapping.
- **0:** `from13(lab::v13::decode(w))`. Cond always…gt map one-to-one, and every other field is copied.
  COND 8 / 24 words then come out `unsupported`. An out-of-set v0.13 Cond value maps outside the v0.16 set,
  never onto sz / not_sz. Position 0 is kept for a build without lab::v16::decode: there, `lab::v16::decode`
  is preprocessed out and not referenced.
- **Changing it:** one line, the `#define`. No CMake or test change is needed. All four machine.v16.* tests
  pass in both positions (checked). machine.v16.switched always builds with 1.

## Readings and questions

- **R16-1 (ruled, DOMAIN_V16 §3 at 9d7852d):** btst_r with p = s32(y) outside 0…127 keeps DOMAIN_V13 F5: no
  register written, sz = 1 (known), sv = 1, ss = 0. btst_i keeps 0 ≤ p ≤ 127. An earlier version of this lane
  made that sz unknown, following the draft §3. That reading is withdrawn.
- **R16-2:** a v0.13 Cond value outside always…gt is mapped by the adapter to a value outside the v0.16
  set, never to sz / not_sz. No real decoder output is affected.
- **R16-3 (ruled):** at pc = 0xFFFFFF, a taken nondelayed `IF NOT SZ CALL` behaves like the same CALL under any
  true condition: the R15-5 pc + 1 waiver (`nondelayed_taken` evaluates sz like every other condition), then
  the return-address check, which gives `unsupported_state`. An unknown sz is not known to be taken, so the
  result is `bad_address` (O15-2). Tested in machine.v16.switched (step) and machine.v16.sz (execute).
- **R16-4:** the sz test uses the old status (as every condition, DOMAIN_V3). A shifter op as the ELSE
  compute of an IF SZ branch reads the known sz first, then makes it unknown.
