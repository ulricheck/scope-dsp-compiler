# Contract v0.10 kernel set (coordinator-owned)

These are original, hand-written listings that exercise the v0.10 shifter
forms (DOMAIN_V10).

**Conventions** (as V9-KERNELS.md):
- **Who uses this file:**
  - the g21k lane assembles the listings verbatim into
    `research/g21k/fixtures/v10_words.tsv`, and reports any spelling asm21k
    rejects instead of changing it;
  - the decoder lane must not read this file;
  - the oracle computes from this file and DOMAIN_V10.md only.
- **Runs:** `run(m, 0x8192, 128)`. The PC and loop stacks must be empty at
  the end.
- **Initial machine:**
  - I7 ∈ {0, 1}; every other DAG register is 0;
  - the region is 0xC000–0xC3FF, readable and writable;
  - dm holds exactly the input slots.
- **Start status** ∈ {000000, 3fffff} (v10 text encoding). The final status
  is compared, including sz, sv and ss.

## Listings

### shifts (register and immediate shifts, rotate, OR-shift)
Slots: x C100 (sync in, raw 32-bit); n C300 (param, int32 count). Outputs
(sync out, at +I7): a C104, b C106, c C108, d C10A, e C10C, f C10E.
```
shifts:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = LSHIFT R0 BY R1;
        R3 = ASHIFT R0 BY R1;
        R4 = ROT R0 BY R1;
        R5 = LSHIFT R0 BY -16;
        R5 = R5 OR LSHIFT R0 BY 16;
        R6 = ASHIFT R3 BY -4;
        R7 = R2 XOR R4;
        R6 = R6 OR ASHIFT R7 BY 1;
        DM(0xC104, I7) = R2;
        DM(0xC106, I7) = R3;
        DM(0xC108, I7) = R4;
        DM(0xC10A, I7) = R5;
        DM(0xC10C, I7) = R6;
        DM(0xC10E, I7) = R7;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
- **Dataflow** (DOMAIN_V10 §4):
  - a = lshift(x, n), b = ashift(x, n), c = rot(x, n);
  - d = lshift(x, −16) | lshift(x, 16), which swaps the 16-bit halves;
  - f = a XOR c, with the ALU flags as DOMAIN_V8;
  - e = ashift(b, −4) | ashift(f, 1).
- **Domain:** −31 ≤ s32(n) ≤ 31. Otherwise `unsupported_number` at
  `R2 = LSHIFT R0 BY R1`.
- **Steps:** 19.
- **Final flags:** the shifter flags come from the last shifter op (`R6 = R6
  OR ASHIFT R7 BY 1`: sz = (e == 0), sv = 1). The ALU flags come from the
  XOR.

### fields (FEXT / FDEP, both register and bit6:len6 forms, SE and OR)
Slots: x C100 (sync in, raw 32-bit); s C300 (param: a field spec, bit6 in
bits 5:0 and len6 in bits 11:6). Outputs (sync out): p C104, q C106,
r C108, t C10A.
```
fields:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = FEXT R0 BY R1;
        R3 = FEXT R0 BY 8:8;
        R4 = FEXT R0 BY 24:8 (SE);
        R5 = FDEP R3 BY 0:8;
        R5 = R5 OR FDEP R4 BY 16:8;
        R6 = FDEP R4 BY R1 (SE);
        R8 = 0;
        R8 = R8 OR FDEP R2 BY 4:12 (SE);
        DM(0xC104, I7) = R2;
        DM(0xC106, I7) = R5;
        DM(0xC108, I7) = R6;
        DM(0xC10A, I7) = R8;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
- **Dataflow** (§4):
  - p = fext(x, s);
  - q = fdep(fext(x, 8:8), 0:8) | fdep(fext_se(x, 24:8), 16:8);
  - r = fdep_se(fext_se(x, 24:8), s);
  - t = 0 | fdep_se(p, 4:12).
- **Domain:** s[31:12] = 0, len6 ≥ 1 and bit6 + len6 ≤ 32. Otherwise
  `unsupported_number` at `R2 = FEXT R0 BY R1`.
- **Steps:** 17.

### bits (BSET / BCLR / BTGL / BTST, a shifter compute in a Type 9 ELSE)
Slots: x C100 (sync in, raw 32-bit); k C300 (param, bit position);
s C302 (param, shift count). Outputs (sync out): g C104, h C106, u C108,
v C10A.
```
bits:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R7 = DM(0xC302);
        R2 = BSET R0 BY R1;
        R3 = BCLR R2 BY 3;
        R4 = BTGL R3 BY R1;
        BTST R4 BY 31;
        R5 = PASS R0;
        IF LT JUMP (PC, bits_neg), ELSE R6 = ASHIFT R0 BY R7;
        JUMP (PC, bits_done);
bits_neg:
        R6 = LSHIFT R0 BY -1;
bits_done:
        DM(0xC104, I7) = R2;
        DM(0xC106, I7) = R3;
        DM(0xC108, I7) = R4;
        DM(0xC10A, I7) = R6;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
- **Dataflow:**
  - g = bset(x, k), h = bclr(g, 3), u = btgl(h, k);
  - BTST u BY 31 sets sz = (u[31] == 0) and sv = 0. No register is written.
  - The `PASS` sets AN = x[31].
  - If x < 0 (signed): the jump is taken, the ELSE compute is skipped, and
    v = lshift(x, −1).
  - Otherwise: the ELSE compute gives v = ashift(x, s), then
    `JUMP (PC, bits_done)`.
- **Domain:**
  - 0 ≤ s32(k) ≤ 127, otherwise `unsupported_number` at `R2 = BSET R0 BY
    R1`. A k > 31 leaves the value unchanged with sv = 1.
  - For x ≥ 0: −31 ≤ s32(s) ≤ 31, otherwise `unsupported_number` at the
    Type 9 instruction.
  - For x < 0, s is not checked: the ELSE compute is not executed (DOMAIN_V6
    §2).
- **Steps:** 17 on both paths.
  - x < 0: 9 instructions up to the Type 9 jump, then `bits_neg`, the 4
    stores, the JUMP and 2 NOPs. The Type 9 jump is non-delayed, and the ELSE
    compute is skipped.
  - x ≥ 0: 9 instructions, then `JUMP (PC, bits_done)`, the 4 stores, the
    JUMP and 2 NOPs.
- **Final flags:**
  - x < 0: from `R6 = LSHIFT R0 BY -1` (sz = (v == 0), sv = 0);
  - x ≥ 0: from the ELSE ashift (sv = (s > 0)).

  The ALU flags come from the PASS.

## Oracle row requirements

- seed 21065, ≥ 150 rows per kernel;
- shifts: every n in −31…31 at least once, plus out-of-domain counts (±32,
  ±128, 0x100);
- fields: len6 = 1, len6 = 32, bit6 + len6 = 32, and each SE sign;
- bits: k ∈ {0, 3, 31, 32, 127} and out-of-domain values, with x of both
  signs;
- both I7 values and both start statuses.
