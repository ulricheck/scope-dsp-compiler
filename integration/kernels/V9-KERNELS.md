# Contract v0.9 kernel set (coordinator-owned)

These are original, hand-written listings that exercise the v0.9 DAG1
forms (DOMAIN_V9):
- a circular delay line;
- a 4-tap FIR whose history is a circular buffer, inside a DO loop;
- a two-tap echo with negative and maximal modifies, DAG register save and
  restore, and an immediate premodify.

**Conventions** (as V8-KERNELS.md):
- **Who uses this file:**
  - the g21k lane assembles the listings verbatim into
    `research/g21k/fixtures/v9_words.tsv`;
  - the decoder lane must not read this file;
  - the oracle computes from this file and DOMAIN_V9.md only.
- **Runs:** `run(m, 0x8192, 128)`. The PC and loop stacks must be empty at
  the end.
- **Initial machine:**
  - I7 ∈ {0, 1}; every other I, M, L and B register is 0;
  - the region is 0xC000–0xC3FF, readable and writable;
  - dm holds exactly the input slots.
- **State slots** are read and then written. A pointer slot holds a 32-bit
  DM address.

## Listings

### delay4 (4-sample circular delay line)
Slots: x C100 (sync in, raw 32-bit); p C210 (state, pointer); buf C220–C223
(state, 4 words); out C104 (sync out).
```
delay4:
        B0 = 0xC220;
        L0 = 4;
        I0 = DM(0xC210);
        M0 = 1;
        M1 = 0;
        R0 = DM(0xC100, I7);
        R1 = DM(M1, I0);
        DM(I0, M0) = R0;
        DM(0xC210) = I0;
        DM(0xC104, I7) = R1;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
- **Dataflow:** out = buf[p]; buf[p] = x; p' = p + 1, wrapping from C223 to
  C220.
- **Domain:** C220 ≤ p ≤ C223. Otherwise:
  - if p is outside every initialised readable word,
    `R1 = DM(M1, I0)` returns `bad_address`;
  - else `DM(I0, M0) = R0` returns `unsupported_state` (I outside
    [B, B + L)).
- **Steps:** 13.

### fir4 (4-tap FIR, circular history, DO loop, immediate postmodify)
Slots: x C100 (sync in, float); h C211 (state, pointer); hist C230–C233
(state, 4 floats); c C300–C303 (params, float); y C104 (sync out, float).
```
fir4:
        B2 = 0xC230;
        L2 = 4;
        I2 = DM(0xC211);
        I1 = 0xC300;
        L1 = 0;
        M0 = 1;
        R8 = 0;
        R0 = DM(0xC100, I7);
        DM(I2, M0) = R0;
        LCNTR = 4, DO fir4_end UNTIL LCE;
        R1 = DM(I2, M0);
        R2 = DM(I1, 1);
        F3 = F1 * F2;
fir4_end:
        F8 = F8 + F3;
        DM(0xC211) = I2;
        DM(0xC104, I7) = R8;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
- **Dataflow:**
  1. hist[h] = x. The pointer advances circularly, so it then points at the
     oldest sample.
  2. The loop reads the 4 history words oldest first (s0…s3, where
     s3 = x), together with c0…c3.
  3. y = (((+0 ⊕ c0⊗s0) ⊕ c1⊗s1) ⊕ c2⊗s2) ⊕ c3⊗s3.
  4. h' = h + 1 circularly. Four reads of +1 with L = 4 bring it back to
     the slot after the write.
- **Domain:** C230 ≤ h ≤ C233, and every product and sum in the binary32
  domain (DOMAIN_V3).
- **Steps:** 31.

### echo4 (two taps, negative and L − 1 modifies, DAG save/restore, premodify immediate)
Slots: x C100 (sync in, float); p C212 (state, pointer); buf C240–C243
(state, 4 floats); g C304, k C302 (params, float); out C104 (sync out,
float); q C213, l C214, m C215 (sync-independent outputs: the final I4, L4
and M3).
```
echo4:
        B3 = 0xC240;
        L3 = 4;
        I3 = DM(0xC212);
        M3 = 0xFFFFFFFF;
        B4 = 0xC240;
        L4 = 4;
        M4 = 3;
        R0 = DM(0xC100, I7);
        DM(I3, M3) = R0;
        DM(0xC212) = I3;
        I4 = DM(0xC212);
        R1 = DM(I4, M4);
        R2 = DM(I4, M4);
        R3 = DM(0xC304);
        I5 = 0xC300;
        R4 = DM(2, I5);
        F1 = F1 * F3;
        F2 = F2 * F4;
        F5 = F1 + F2;
        DM(0xC104, I7) = R5;
        DM(0xC213) = I4;
        DM(0xC214) = L4;
        DM(0xC215) = M3;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
- **Dataflow:**
  1. buf[p] = x; p' = p − 1 circularly (C240 wraps to C243); p is saved.
  2. I4 = p'. The value B4 = C240 that was copied into I4 is overwritten.
  3. a = buf[p'], then I4 = p' + 3 circularly; b = buf[p' + 3], then
     I4 = p' + 6 circularly.
  4. out = (a ⊗ g) ⊕ (b ⊗ k), where k = dm[C302] is read by the immediate
     premodify `DM(2, I5)`.
  5. q = I4 (final), l = 4, m = 0xFFFFFFFF.
- **Domain:** C240 ≤ p ≤ C243, and the products and the sum in the binary32
  domain.
- **Encoding note:** `R4 = DM(2, I5)` may assemble as Type 4 (dm_load_pre6)
  or Type 15 (dm_load). Both have the same semantics. The g21k lane records
  which one asm21k picks (OBS).
- **Steps:** 26.

## Oracle row requirements

- seed 21065, ≥ 150 rows per kernel;
- every pointer position, plus an out-of-buffer pointer (each side, both
  error classes);
- FIR sums that go out of domain;
- I7 = 0/1 equivalence.
