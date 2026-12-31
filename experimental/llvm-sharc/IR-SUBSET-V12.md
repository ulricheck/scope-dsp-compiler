# sharc-kc IR subset V12 (chosen slot pointers, constant stores, mul by a constant)

Lane A8 (lab/llvm), D-048. This file extends `IR-SUBSET-V11.md`,
`IR-SUBSET-V10.md`, `IR-SUBSET-V9.md`, `IR-SUBSET-V8.md`, `IR-SUBSET-V7.md`
and `research/llvm/IR-SUBSET.md`. Those rules stay valid except where this
file widens them. Diagnostics cite this file as `IR-SUBSET-V12.md §n`.
Everything not listed here is still rejected with exit status 2 and a
diagnostic. Each new rejection has a case in `negative/cases.tsv`.

The three features come from an external developer who compiles VCV-style
modules with Clang 18 at `-O1`; each one is a pattern Clang emits for
ordinary C.

**No new contract form.** Everything here is built from forms that sharc-kc
already emits:
- contract v0.8 (`include/lab/DOMAIN_V8.md`): the 32-bit immediate load
  (Type 17), the slot moves (Type 14 absolute, Type 15 with I7), `COMP(Rx,
  Ry)`, `COMP(Fx, Fy)`, the conditional `Rn = PASS Rx` / `Fn = PASS Fx`,
  `Rn = Rx + Ry` and `Rn = Rx - Ry` (ALUSAT = 0: both wrap mod 2^32);
- contract v0.9 (`DOMAIN_V9.md`): the DAG1 moves of array streams and
  circular buffers (only for constant stores into them, §2);
- contract v0.10 (`DOMAIN_V10.md`, D-030): `Rn = LSHIFT Rx BY <data8>`
  (`lshift_i`, Type 6) with a count n in 1..31.

No integer multiply is used. No contract has one, and §3 does not need one.
The listing is the v0.10 format (`--listing10`), as in V11.

The rule has not changed: **the emitted code computes the LLVM IR result on
every in-domain input.** The i32 forms of this file add no input-domain
restriction, except where LLVM itself gives poison (nsw/nuw on mul, §3).
Floats keep the domain of `research/llvm/IR-SUBSET.md` §5 (N0: finite normal
values and +0).

Hard limits (all enforced, and all checked by `tools/check_asm.py --v12`, by
the lane-local executor or by `llvm_sharc.v12.emulator`):
- the V11 setter rule holds: every conditional instruction directly follows
  the `COMP` or `PASS` that sets its flags (the exit `JUMP ret_sync (DB)` may
  sit between them). No shifter op is ever conditional or directly before a
  conditional reader;
- every `LSHIFT` count is a Type 6 immediate in 1..31 (never 0, never
  negative), so DATAEX is 0 and the count lies inside DOMAIN_V10 §3;
- a chosen pointer has at most 8 candidates, and each candidate is a scalar
  slot argument;
- no store goes through a chosen pointer.

## 1. Loads through a chosen slot pointer

Clang 18 at `-O1` turns `*out = c ? *a : *b`, and an `if`/`else` whose arms
each load a different input, into one load through a chosen pointer
(IR-SUBSET-V11.md §7):

```
%p = select i1 %c, ptr %a, ptr %b          ; or: %p = phi ptr [ %a, %bb1 ], [ %q, %bb2 ]
%v = load float, ptr %p, align 4
```

**Accepted.** A `load` whose address is a *candidate tree* is accepted:
- a **leaf** is a kernel argument whose slot is `sync_in`, `param` or `state`
  (one word, always readable) and whose declared type is the load's type;
- an **inner node** is `select i1 %c, ptr X, ptr Y`, whose condition is any
  accepted i1 value (a compare, an i1 and/or/xor/select/phi; IR-SUBSET-V11.md
  §1). The select may be in another block than the load;
- the **root** may also be a `phi ptr` in the load's own block, whose incoming
  values are trees of selects and leaves. That block must not be in a counted
  loop, and every predecessor must come before it in the layout (no back
  edge). No store to a candidate slot may come between the start of that block
  and the load;
- at most 8 leaves per load;
- every user of a pointer select or pointer phi must be a load through it, or
  another pointer select (as an arm) or pointer phi with the same property.
  So a chosen pointer is never stored through, stored, compared or passed on.

The select and phi instructions of the tree emit nothing themselves.

**Lowering.**
- **Select root.** At the load, every leaf is loaded into its own register
  with the slot's ordinary move (`Rk = DM(addr, I7)` for sync_in,
  `Rk = DM(addr)` for param and state). Then each select node, innermost
  first, becomes the V8 select of the two values:
  ```
  COMP(...);                 /* or PASS Rv for a non-compare i1, condition NE */
  IF <cond> Rf = PASS Rt;    /* Fn = PASS Fx for float loads; Rf is the false value's register (tied) */
  ```
  Each loaded or selected value is used once, so the false value's register is
  reused without a copy.
- **Phi root.** The load is lowered as a value phi. At the end of each
  predecessor, next to the ordinary phi copies, the tree of that incoming value
  is lowered as above. Its result is copied into the phi register (an i32
  `PASS` or a float copy, as for every phi, IR-SUBSET-V11.md §1). The load
  itself emits nothing.

**Why this is exact.**
1. **A slot read has no side effect.** A Type 14 absolute read or a Type 15
   read through I7 writes only its destination register. It changes no DAG
   register (Type 15 is a premodify without update) and no flag. Its address is
   a fixed slot word of the kernel's region, inside the DM the sync ABI
   provides (K-1..K-4). It therefore cannot fault, and loading a candidate that
   is not chosen changes nothing that the code reads later, except the
   register that receives it.
2. **The loaded word is the word the IR load reads.** For a select root, every
   candidate is loaded at the program point of the IR load. For a phi root, the
   candidates of the incoming edge are loaded at the end of the predecessor.
   Between that point and the IR load, only instructions of the load's block
   run. Of these, only a store writes slot memory. Slots never overlap (ABI
   rule), helpers have no slot access, array stores write only array words and
   circular writes only circ words. The checker refuses every store to a
   candidate slot before the load in that block. So in both cases each
   candidate register holds the word at that slot at the IR load.
3. **Selecting values selects addresses.** `load (select c, p, q)` reads the
   word at p if c holds, else the word at q. By 1 and 2, the two registers hold
   those two words, and the conditional `PASS` keeps the word of p exactly when
   c holds (the V8 select, exact in the domain of IR-SUBSET-V8.md §1). Nested
   selects follow by induction on the tree. For a phi root, the value phi takes,
   on each edge, the word at the pointer the pointer phi takes on that edge.
4. **Domain.** The IR loads only the chosen candidate, so only that word is
   subject to the float domain (the interpreter marks a float load outside N0
   as out of domain). The machine loads every candidate, but a load is a
   32-bit move with no domain check. An unchosen candidate may therefore hold
   any word, NaN included, and the result is still exact (tested at every
   float candidate). A chosen float outside N0 is outside the claim, as
   before. The machine then stops with `unsupported_number` where the word
   reaches `PASS` (true side), or moves it unchanged (false side, tied); both
   are observed and reported by the tests.

**Cost.** One move per leaf and one `COMP` (or `PASS`) plus one conditional
`PASS` per select node. A phi root costs this on each edge, plus the copy.

`c ? *a : *b` no longer needs the "load both first" workaround of
IR-SUBSET-V11.md §7. The former negative case `v11_selptr_load` is accepted
(`accepted/`). Stores through a chosen pointer stay rejected (`v9_selptr`,
`v12_selptr_store`, `v12_phiptr_store`). A select of array element pointers
stays rejected: a GEP may only be a load or store address (IR-SUBSET-V9.md §2),
and a chosen-pointer candidate must be a slot argument (`v12_selptr_gep`).

## 2. Storing constants

`store <constant>, ptr %slot` is accepted for every writable slot:
- `sync_out` and `state` slots;
- `state_array` elements (at a constant index or as a stream in a counted loop,
  IR-SUBSET-V9.md §2);
- circular buffers through `__sharc_circ_write(buf, <constant>)`
  (IR-SUBSET-V9.md §3).

Accepted constants:
- **i32:** every constant.
- **f32:** a constant in N0 (finite normal or +0). NaN, ±Inf, −0 and
  subnormals are rejected with a diagnostic ("the float constant 0x… … is
  outside the numeric domain N0"; cases `v12_store_nan`, `v12_store_negzero`,
  `v12_store_inf`). The machine would move these words unchanged. But every
  float value in this lane must lie in N0 (IR-SUBSET.md §5), and accepting
  them would widen that domain. No constant-only exception is made.

**Lowering.** The constant is the ordinary shared immediate of the block
(`Rk = <data32>`, Type 17; hoisted to the preheader inside a counted loop, as
every immediate), followed by the slot's ordinary store. Type 17 writes the 32
bits unchanged, and a store writes the register's 32 bits. The stored word is
therefore the IR constant's bit pattern. There is nothing else to prove.

The former negative case `v9_store_const` (a float constant into an array
element) is accepted (`accepted/`).

## 3. `mul` by a constant (i32)

`mul i32 %x, C` and `mul i32 C, %x`, with C a `ConstantInt`, are accepted
(also with `nsw` and/or `nuw`). A mul of two non-constant values stays
rejected ("mul of two non-constant i32 values: no contract has an integer
multiply"; `v12_mul_var`), as does every non-i32 mul (`i64_mul`,
`v12_mul_i16`). A mul of two constants is rejected as unfolded.

**The shift form (checked before use).** `lshift_i` is in contract v0.10
(DOMAIN_V10 §1, TR Table B-6, D-030). Its value rule is DOC under the v0.10
principle that the TR and the UM agree on the result bits (DOMAIN_V10
"Principle"):
- DOMAIN_V10 §3: the operand domain is −31 ≤ n ≤ 31;
- DOMAIN_V10 §4: for n ≥ 0 the result is x << n on the 32-bit word, zero
  filled;
- DOMAIN_V10 §1: the Type 6 data8 field has DATAEX = sext(DATA[7]), so a
  count of 1..31 has DATAEX = 0.

Later contracts do not change this value. DOMAIN_V12 lifts only out-of-domain
`_r` counts. DOMAIN_V13/V14 change only the SV flag, which no emitted
instruction reads. ALU flags are not touched by shifter ops, and sharc-kc does
not rely on that either (IR-SUBSET-V10.md §5). So LSHIFT x BY n = x · 2^n
mod 2^32 for 1 ≤ n ≤ 31, exactly. This shift form is what this section needs,
so there was no reason to stop.

**Decomposition.** Let s = int32(C), so s ≡ C (mod 2^32) and −2^31 ≤ s < 2^31.
Write s in its non-adjacent form (NAF):

    s = d_1 2^p_1 + d_2 2^p_2 + … + d_w 2^p_w,   d_j ∈ {+1, −1},   p_1 > p_2 > … > p_w,   p_j − p_(j+1) ≥ 2.

`sharc::mul_naf` computes it by the standard rule: while s ≠ 0, if s is odd
take d = 2 − (s mod 4) (so d is +1 for s ≡ 1 and −1 for s ≡ 3 mod 4) and
subtract it; then halve s. The rule terminates, is exact (the digits sum to s)
and gives non-adjacent digits: after subtracting d, s ≡ 0 (mod 4), so the next
bit is 0.

**Bounds.**
- **Highest bit ≤ 31.** The smallest positive value of a NAF whose top digit
  is at bit k is 2^k − 2^(k−2) − 2^(k−4) − … > 2^k − 2^k/3 = (2/3) 2^k.
  Hence |s| > (2/3) 2^p_1. With |s| ≤ 2^31 this gives 2^p_1 < 1.5 · 2^31 <
  2^32, so p_1 ≤ 31.
- **At most 16 digits.** The digits are non-adjacent and lie in bits 0..31.

**Emitted code (Horner's rule).** With a_1 = d_1 x and
a_j = a_(j−1) · 2^(p_(j−1) − p_j) + d_j x:

    x · C ≡ s · x = a_w · 2^p_w   (mod 2^32)

The code is:
- start: acc = x (no instruction);
- for j = 2..w: `LSHIFT acc BY (p_(j−1) − p_j)`, then `+ x` or `− x`;
- if p_w > 0: a final `LSHIFT acc BY p_w`.

Every count is a gap of 2..31 or p_w ≤ 31, so it lies in 1..31. A count of 0
never occurs.

The sign of d_1 is handled without an extra instruction where possible:
- **Top digit at bit 31.** (−x) 2^31 ≡ x 2^31 (mod 2^32), so its sign is
  irrelevant.
- **d_1 = −1 otherwise.** acc holds the negated partial sum −a_j. Shifts
  commute with negation mod 2^32. The next +x step becomes `x − acc`, which
  leaves the negated form. A −x step becomes `acc + x`, which stays negated.
  If acc is still negated at the end, one `0 − acc` follows; its 0 is the
  block's shared immediate.

Two degenerate cases (Clang folds them, but the IR is accepted):
- C = 0 is an immediate 0;
- C = 1 is `Rn = PASS Rx`, which gives the product a register of its own.

**Why this is exact.**
- Every step is a map of Z/2^32. `LSHIFT acc BY n` multiplies by 2^n mod
  2^32 (above), and `+`/`−` wrap mod 2^32 (ALUSAT = 0, K-1).
- By induction, acc = a_j (or −a_j) mod 2^32 after step j, and the final value
  is s·x ≡ C·x (mod 2^32) for every 32-bit x. That is LLVM's `mul` result.
- **Linearity.** Every emitted map is Z-linear (multiplication by 2^n, sums and
  differences of linear maps, negation). The code therefore computes f(x) =
  f(1) · x mod 2^32. Running the compiled code once at x = 1 checks its
  coefficient for all 2^32 x at once. The test does that for every tested
  constant, in addition to dense and random x.

**nsw / nuw.** As for add/sub (IR-SUBSET-V11.md §3):
- the emitted code is the wrapping product;
- with `nsw`, a product outside int32 is poison ("mul nsw overflows (poison)");
- with `nuw`, a product above 2^32 − 1 is poison ("mul nuw wraps (poison)");
- the interpreter marks both out of domain;
- a kernel without signed overflow in C (as `mul_const`) never reaches them.

**Length, and why no constant is rejected.**
- Instructions per product: (w − 1) shifts + (w − 1) adds or subs +
  [p_w > 0] + [final negation].
- w ≤ 16 gives at most 32 words with the shared zero immediate. The worst case
  is s = −0x55555555 (C = 0xAAAAAAAB): 16 negative digits at bits 0, 2, …,
  30, so 15 + 15 + 0 + 1, plus the zero.
- The measured maximum over the tested constants is 32. Typical constants are
  short: 3 → 2 instructions, 10 → 3, 12 → 3, 1000 → 5, 1664525 → 18.
- Registers: x, acc and one temporary. The bound is fixed, so the sequence
  cannot become unbounded.
- Its cost is visible in the instruction count and in `syncCycles` like every
  other instruction. A per-constant limit would only refuse correct code
  (LCG multipliers are typical in VCV noise sources), so none is imposed.
- A shorter addition chain (for example factoring 45 = 5 · 9) is possible but
  not implemented. NAF is optimal among signed-digit forms in the number of
  nonzero digits.

## 4. Listing and checks

- `--listing10` writes the v0.10-format listing. `--listing7` is refused: the
  kernels use v0.8 forms, and `step_seq` and `mul_const` also use v0.10
  shifter forms.
- `tools/check_asm.py --v12` compares `expected/<k>.s` and
  `expected/<k>.v12.tsv`.
- `--module` packaging is unchanged (MODULE-PACKAGING.md §2). The module texts
  of these kernels are in `expected/module_v12/`, for the reason of
  IR-SUBSET-V11.md §4 (HANDOFF Q11-1): `expected/module/` is the kernel list of
  the module and g21k lanes.

## 5. Proof kernels

Original kernels (`kernels/<k>.c`, `.ll` from Clang 18.1.3 with the flags of
`tools/build_kernels.sh`, `abi/<k>.abi`):

| kernel | what | instructions (body) | regs | steps on lab::v10 | `--module` syncCycles |
|---|---|---|---|---|---|
| chooser | input switch: a select of two pointers, a select of a select, a three-entry pointer phi whose third entry is a select, i32 candidates on an unsigned compare, a sample and hold whose candidate is the state slot itself | 50 (49) | 7 | 36..50 | 51 |
| step_seq | eight-step sequencer: clock edge, length 1..8, reset, CV per step (phi of float selects of constants), gate, end of cycle, and the constant stores `chans = 1`, `zero = 0.0f`, `code = 0x9E3779B9` | 78 (77) | 7 | 64..72 | 75 |
| mul_const | `(oct & 15) * 12 + (semi & 15)` (`mul nuw nsw` by 12), x·3, x·10, x·−5, x·1000 (wrapping), LCG `seed * 1664525 + 1013904223` and `seed >> 9` | 53 (52) | 4 | 53 | 54 |

syncCycles is the `module/cycles/flow_model.py` bound of the `lab-asm
--format obj` object of `expected/module_v12/<k>.s`. The steps are the range
over the test vectors on the real lab::v10 machine.

Input domain:
- `step_seq`, `mul_const`: none. Every 32-bit word at every input, param and
  state word is in the domain.
- `chooser`:
  - `cv` is always compared, so it must be in N0;
  - a float input or the float state must be in N0 when it is chosen;
  - an unchosen float may hold any word (§1, 4);
  - `sel`, `k`, `ia` and `ib` have no restriction.

## 6. Rejections (negative cases)

| case | rejected because |
|---|---|
| v12_selptr_gep | a candidate is an element of a state array (GEP with a variable index), not a slot argument (§1) |
| v12_selptr_store | a store through a select of two scalar slot pointers (§1) |
| v12_selptr_out | a candidate is a sync_out slot (write-only, §1) |
| v12_selptr_type | a candidate slot's declared type differs from the load's (§1) |
| v12_selptr_array | a candidate is a param_array slot itself (§1) |
| v12_selptr_many | nine candidates (at most eight, §1) |
| v12_phiptr_store | a store through a pointer phi (§1) |
| v12_phiptr_late | a load through a pointer phi after a store to a candidate in the same block (§1) |
| v12_phiptr_nested | a pointer phi inside a select of pointers (only a root phi, §1) |
| v12_phiptr_loop | a pointer phi in a counted loop header (back edge, §1) |
| v12_store_nan | a NaN float constant stored (§2) |
| v12_store_negzero | −0.0 stored into a state word (§2) |
| v12_store_inf | +Inf stored into a state array element (§2) |
| v12_mul_var | mul of two non-constant i32 values (§3) |
| v12_mul_i16 | an i16 mul by a constant (only i32, §3) |
| v9_selptr (unchanged) | a store through a select of array element pointers |
| i64_mul (unchanged) | an i64 mul |

Former negative cases now in `accepted/`: `v11_selptr_load` (§1) and
`v9_store_const` (§2).

## 7. Known Clang patterns

These were checked with clang 18.1.3 and the `tools/build_kernels.sh` flags.
- **`c ? *a : *b`**: a select of two pointers.
- **`if (s < 0) v = *a; else if (s > 9) v = *b; else v = *c;`**: a select of a
  select.
- **Four choices on mixed conditions**: a three-entry `phi ptr` whose third
  entry is a select. The same happens when several values are chosen by the
  same `if`/`else` (the sample and hold of `chooser`: two more pointer phis).
- **A chain of `==` tests on one value** (`s == 0 … s == 1 …`) becomes a
  `switch`. That is still rejected ("terminator 'switch' is not supported").
  With constant results Clang may also build a lookup table, which is a global
  and is rejected too. Use `<`/`>` tests, or selects of constants, as
  `step_seq` does.
- **`*out = 0`, `*out = 1.0f`**: plain constant stores. Constants stored in
  both arms of an `if` become a phi of constants and one store.
- **`x * 2^k`** arrives as `shl` (IR-SUBSET-V10.md §1). Other constants arrive
  as `mul`, signed ones with `nsw`, and with `nuw nsw` when Clang can prove
  the range (`(oct & 15) * 12`).
- **`-mllvm -simplifycfg-sink-common=false`** (Clang flag; the two claims
  below are about different things):
  - **It does not stop the pointer merge (TEST).** With the flag, `*out = *c ?
    *a : *b` and the `if (*c) *out = *a; else *out = *b;` form still give
    `select i1 …, ptr %b, ptr %a` and one load through it, the same IR as
    without the flag. Check: clang 18.1.3 (Ubuntu 18.1.3-1ubuntu1), the
    `tools/build_kernels.sh` flags with and without `-mllvm
    -simplifycfg-sink-common=false`, at lab/llvm 8e4c036; deterministic, no
    seed. The merge comes from InstCombine, not from SimplifyCFG sinking
    (IR-SUBSET-V11.md §7). The flag is not needed for that pattern: §1
    accepts the load through a chosen slot pointer.
  - **It helps the branch tree of SEQ 3 (third-party OBS).** The VCV developer
    reports that SEQ 3's 8-way branch tree compiles to 182 cycles with the flag
    and 185 without. This lane has not reproduced it (SEQ 3's source is not
    in this tree); treat the numbers as the developer's report, not as a lane
    result.

## 8. Out of scope

- Stores through a chosen pointer (an `IF` condition on a Type 3/4 move is
  outside contract v0.9, DOMAIN_V9 A9-6), and chosen pointers into arrays or
  circular buffers.
- Pointer phis in counted loops or with back edges.
- `mul` of two variables, and i64/i16/i8 mul.
- Float constants outside N0.
- `switch` (including the Clang lookup tables it produces).
