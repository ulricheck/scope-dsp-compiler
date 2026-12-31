# Contract v0.17 numeric and state domain (coordinator-owned, binding; D-053)

This builds on DOMAIN_V16 (and through it V15…V3.1, V2). Everything there still holds unless this file
changes it.

- **Why:** finding R1 (T2, HARDWARE-VALIDATION.md) and the T2b MODE1 read-back (0x000014FC, OBS) show that the
  Pulsar II OS runs sync modules with MODE1 RND32 = 0. sharc-kc assumes K-1 (RND32 = 1, IEEE single
  rounding), which is what the host C reference and VCV Rack compute. Under RND32 = 0, float results can
  differ from the host by 1 ulp (IR-SUBSET-V15 emulator, TEST).
- **Owner decision (2026-12-31):** each module that does float arithmetic sets RND32 for its own body and
  restores MODE1 before it exits. This is tested on the card in round 8.
- **Scope:**
  - three new forms: a MODE1 load from DM, BIT SET MODE1, and BIT CLR MODE1 (§1);
  - a domain that allows only RND32 to change (§2);
  - the MODE1 effect-latency rule (§3).
  - No other op or flag rule changes.
- **Evidence classes:** as DOMAIN_V16.

## 1. Forms

| op | syntax | encoding | evidence |
|---|---|---|---|
| mode1_load_abs | `MODE1 = DM(<addr32>)` | Type 14, G = DM, D = read, UREG 0x7B (the v0.11 MODE1 code) | TR p. A-63 (Type 14), p. A-24 and Table A-9 on p. A-26 (universal register codes); DOC. Words: asm21k (TEST, g21k lane) |
| bit_set_mode1 | `BIT SET MODE1 <data32>` | Type 18: bits 47–45 = 000, 44–40 = 10100, BOP = 000 (Set), SREG = MODE1, DATA = mask | TR p. A-71/A-72 (Type 18), p. A-19 (BOP codes), Table A-5 on p. A-22 (SREG = 0–15, see p. A-24) and Table A-9 on p. A-26: MODE1 is the low nibble of UREG 0x7B (a reading of the TR; asm21k agrees, TEST); DOC. Words: asm21k (TEST) |
| bit_clr_mode1 | `BIT CLR MODE1 <data32>` | as above, BOP = 001 (Clear) | same |

- **SREG code:** the decoder lane must take MODE1's SREG code from TR Table A-9 (p. A-26) and confirm it with asm21k. If the
  table and asm21k disagree, stop and report; do not choose.
- **Instruction fields:** `imm` = the address (load) or the mask (BIT). `cond` = always. Never a cop.
- **Where they are refused:** in a delay slot, and as the last instruction of a DO loop (`unsupported`).
- **Out of scope** (`unsupported`):
  - BIT TGL, TST and XOR;
  - BIT operations on every other system register;
  - MODE1 loads in Types 3, 5, 15 and 17, and MODE1 with PM.

## 2. Domain: only RND32 may change

`unsupported_state` is returned for any MODE1 write whose new value is not allowed. The Machine is left
unchanged.

| op | the new value must satisfy |
|---|---|
| bit_set_mode1, bit_clr_mode1 | mask == `mode1_rnd32` (0x00010000) exactly |
| mode1_load_abs | the loaded word differs from the current MODE1 in no bit except RND32 |

- **Required-zero bits:** every MODE1 value still has the v0.11 required-zero bits (`mode1_required_zero`:
  BR8, BR0, ALUSAT, TRUNC) at 0. This holds because those bits cannot change.
- **Float semantics:** with RND32 = 1, the float semantics are exactly the v0.11 RND32 = 1 semantics
  (DOMAIN_V11 §2). This is the mode the v0.10 contract and the host model assume.

## 3. MODE1 effect latency

- **The manual:** MODE1 has read latency 0 and effect latency 1 (UM Table 3-3, p. 3-9). UM p. 3-8 explains that
  a MODE1 write "occurs two cycles after the write". The UM p. 2-13 SRRFL example puts a NOP between
  `BIT SET MODE1` and the first dependent instruction.
- **The contract rule:**
  - After a MODE1 write, the next executed instruction is **settling** (`Machine::mode1_settling = true`
    while it executes).
  - A settling instruction must be one of the safe forms below. Otherwise step/execute return
    `unsupported_state`, and the Machine is unchanged.
  - The new MODE1 value counts for the instruction after the settling one. MODE1 itself (for a MODE1 store)
    is never read while settling.
- **Safe forms:**
  - `nop`;
  - `load_imm`;
  - the integer ALU forms (`add_i32` … `clip_i32`) and the shifter forms;
  - `dm_load*` and `dm_store*`, which move bits and do not round;
  - the DAG forms and `modify`.
- **Everything else is not settling-safe:**
  - every float compute, multifunction compute and conversion;
  - `mul_ssfr`;
  - `mode1_store*` and another MODE1 write;
  - every jump, call, return and DO form.
- **The flag:** `mode1_settling` is set by the three v0.17 forms and cleared by the next instruction that
  executes.
- **Evidence:** the rule is HYP-safe. It asks nothing the manual leaves open, because no dependent
  instruction runs in the slot where the manual does not say which MODE1 value applies.

### 3.1 Rulings (coordinator, 2026-12-31; from the machine lane's reading, machine/NOTES_V17.md)

- **R17-1, error order:**
  - Field and register errors keep their v16 error, even while settling.
  - The settling refusal (`unsupported_state`) comes after the branch/DO `bad_sequence` and loop-active checks,
    and before the condition is evaluated.
  - For mode1_load_abs, `bad_address` comes before the §2 domain check, because the check needs the loaded
    word.
- **R17-2, conditions:** a settling-safe form with a false condition still counts as the settling instruction
  and clears the flag. An unsafe form is refused whatever its condition.
- **R17-3, DO loops:** the loop-end refusal applies to the last instruction of any loop on the loop stack, not
  only the innermost one.
- **R17-4, unchanged writes:** a MODE1 write that leaves MODE1 unchanged (for example BIT SET when RND32 is
  already 1) is allowed and still sets `mode1_settling`.

- **R17-5, unsettled combinations (excluded):** two kinds of combination are outside the v0.17 domain:
  - a settling refusal against the R15-5 address bound (Q17-1);
  - a delay-slot or loop-end refusal against another error class, the bound, or a second settling refusal (Q17-2).

  The corpus has no rows for them, and sharc-kc never emits them. Both models must still refuse them, but the
  error class is not part of the contract.
- **R17-6, integer ALU forms:** in the §3 safe-form list, "the integer ALU forms (`add_i32` … `clip_i32`)" means the
  integer ALU ops (`add_i32`, `sub_i32`, `add_ci_i32`, `sub_ci_i32`, `pass_i32`, `comp_i32`, the logic ops,
  `min_i32`, `max_i32`, `clip_i32`). It is not the enum range, which would include `jump`, `nop` and the
  multifunction ops; `nop` is listed separately. This is the oracle's reading (oracle/ORACLE.md), adopted.

## 4. Use by sharc-kc (informative)

A kernel with float arithmetic runs this sequence:

1. `DM(save) = MODE1` (v0.11 mode1_store_abs).
2. `BIT SET MODE1 0x00010000`.
3. A settling-safe instruction or NOP.
4. The body.
5. `MODE1 = DM(save)`.
6. A settling-safe instruction before the exit jump's delay slots end.

The save word is a module-private word. The exit path must restore MODE1 on every path. A kernel without
float arithmetic emits none of this.

## 5. Open (HV, round 8)

- **HV-rnd32-switch:** on the card, float results after `BIT SET MODE1 RND32` equal the host IEEE single
  results.
- **HV-rnd32-restore:** MODE1 is back to 0x000014FC after the module returns, read back by a following module.
- **HV-rnd32-nest:** if an interrupt nests inside a module body, it runs with RND32 = 1. Whether any OS
  handler that can nest there does float arithmetic is unknown (HYP). Round 8 records MODE1 seen by a later
  module across many samples.
