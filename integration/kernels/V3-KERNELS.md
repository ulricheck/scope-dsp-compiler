# Contract v0.3 kernel set (coordinator-owned)

These are the 11 sync-module bodies emitted by A8 `sharc-kc` (lab/llvm
e64bdf7). They were assembled and linked by historical asm21k, with all 84
words agreeing in meaning (lab/g21k f869f02). Linked words with PM addresses
are in `research/g21k/fixtures/a8_words.tsv`.

- **Decoder lane:** must NOT read that file, `a8_check.tsv`, or
  `experimental/llvm-sharc/`. It derives encodings from the TR only.
- **Oracle lane:** computes kernel results from this document and DOMAIN_V3.md
  only.
- **Integration:** runs the asm21k words in lab_machine v3 and compares them
  with the oracle (three-way, as G3).

## Common conventions (GAIN.md, D-011)

- Each kernel starts at PM 0x9000. `JUMP ret_sync (DB)` links to 0x8192.
- A run is `run(m, 0x8192, 64)`. It must end ok with pc = 0x8192 and
  steps = the listing length.
- I7 ∈ {0, 1} selects the double-buffer half, and L7 = 0.
  - **sync slots:** a `sync_in` / `sync_out` slot at base B is word B + I7.
  - **param slots:** absolute DM words, read only.
  - **state slots:** absolute DM words, read, then written.
- Execution order is PM order. The jump only arms the branch, and the two
  delay-slot instructions after it execute before control reaches ret_sync.
  Every op in the order below executes, including results that are never
  stored, and each must be in the DOMAIN_V3 domain.
- Notation: ⊗, ⊕ and ⊖ are mul_f32, add_f32 and sub_f32 under DOMAIN_V3
  rounding. `ssfr` is DOMAIN_V2 SSFR. `+₃₂` is add_i32.

## Kernels

`a` = operand order as written (rx, ry). Out-slot and state writes happen in
the delay slots.

| kernel | slots | dataflow in executed order | words |
|---|---|---|---|
| gain_f32 | in a C100, b C102 (sync); out C104 | o = a ⊗ b | 5 |
| attenuverter | in C100, att C102 (sync); out C104 | o = in ⊗ att | 5 |
| gain_q31 | in C100, vol C102 (sync); out C104 | o = ssfr(in, vol) | 5 |
| mixer2 | a C100, b C102 (sync); level C300 (param); out C104 | s = a ⊕ b; o = s ⊗ level | 7 |
| muladd | a C100, b C102, c C104 (sync); out C106 | p = a ⊗ b; o = p ⊕ c | 7 |
| onepole | x C100 (sync); k C300 (param); y1 C200 (state); out C104 | d = x ⊖ y1; t = k ⊗ d; y = y1 ⊕ t; y1 ← y; o = y | 9 |
| phase_acc | dp C300 (param); phase C200 (state); out C104 | s = phase ⊕ dp; R0 = 1.0f; t = s ⊖ 1.0; COMP(s, 1.0); v = (s < 1.0) ? s : t, via `IF LT F1 = PASS F2` (otherwise F1 keeps t); phase ← v; o = v | 10 |
| phase_u32 | dp C300 (param, i32); phase C200 (state, i32); out C104 | v = dp +₃₂ phase; phase ← v; o = v | 6 |
| graph_att_mix | in1 C100, att1 C102, in2 C104, att2 C106 (sync); level C300 (param); out C108 | p1 = in1 ⊗ att1; p2 = in2 ⊗ att2; s = p1 ⊕ p2; o = s ⊗ level | 11 |
| graph_att_mix_const | as graph_att_mix, but level = 0x3F000000 (0.5) via load_imm | same, with level = 0.5 | 11 |
| graph_fb_comb | x C100 (sync); g C300 (param); z C200 (state); out C104 | p = z ⊗ g; y = x ⊕ p; z ← y; o = y | 8 |

(Addresses are hex DM words.)

## phase_acc details

- PASS executes iff LT. LT = an from the COMP, and az ∧ an cannot occur.
- **When PASS executes:** status after the kernel = PASS flags (az = 0,
  an = sign(s), af = 1).
- **When it does not:** status = COMP flags (az = (s = 1.0), an = 0, af = 1).
  s = 1.0 is rejected anyway, because t = 0.
- Multiplier flags are unchanged throughout this kernel.

## What a correct run must show (integration acceptance, per kernel and I7 ∈ {0, 1})

1. ok, pc = 0x8192, steps = listing length, pending_slots = 0.
2. R registers that are not a destination in the kernel listing are unchanged,
   and so are all I and L registers. Destination registers are not compared
   individually; their effect is checked through the out and state slots.
3. The full Status equals the oracle's, sticky bits included. Both initial statuses `00000` and `7ffff` are run (DOMAIN_V3 text encodings).
4. Out slot = o and state slot = new state. Every other DM word, including
   guard words around each slot, is unchanged.
5. Out-of-domain vectors return `unsupported_number`. The oracle marks them
   rejected and need not name the op.
   - Integration checks that the machine after the error is identical to a
     fresh machine run with `max_steps = RunResult.steps`. That run must
     return `step_limit`.
   - The failing step must lie on a compute op of the listing.

## v0.3.1 domain effect (D-021)

- A gain, att, level, k or g of +0 is now in domain only when the other
  multiplicand is +0 or positive, because the product is then +0. Examples
  (oracle lane, 684b0d8):
  - onepole with k = +0 holds y1 only if d = x ⊖ y1 > 0;
  - graph_fb_comb with g = +0 passes x only if z ≥ 0;
  - mixer2 and graph_att_mix with level = +0 need s > 0.
- A +0 factor times a negative value gives −0, which is still rejected.
- Exact ties in any float op round to even.
- Still rejected: zero sums. These include mixer2 with a = −b, muladd with
  a·b = −c, onepole at rest (x = y1) and phase_acc with s = 1.
