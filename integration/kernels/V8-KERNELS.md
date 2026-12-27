# Contract v0.8 kernel set (coordinator-owned)

These are original, hand-written listings that exercise the v0.8 forms:
- 1.31 ↔ float conversion with scaling;
- integer clamp and logic;
- a 64-bit carry chain;
- a float limiter with ABS/NEG/MIN/MAX and a conditional PASS.

The conventions are the same as V7-KERNELS.md:
- the g21k lane assembles the listings verbatim into
  `research/g21k/fixtures/v8_words.tsv`;
- the decoder lane must not read this file;
- the oracle computes from this file and DOMAIN_V8.md only;
- runs are `run(m, 0x8192, 128)` with empty PC and loop stacks;
- state slots are read and then written, as in V3-KERNELS.md.

Notation: RZ32 means round toward zero to binary32, RNE means round to
nearest integer with ties to even, and RZI means round toward zero to an
integer (DOMAIN_V8 §4).

## Listings

### cvt_gain (1.31 in, float gain, 1.31 out)
Slots: x C100 (sync in, int32 1.31); g C300 (param, float); out C104 (sync
out, int32).
```
cvt_gain:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = 0xFFFFFFE1;
        F3 = FLOAT R0 BY R2;
        F3 = F3 * F1;
        R4 = 31;
        R5 = FIX F3 BY R4;
        DM(0xC104, I7) = R5;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
Dataflow:
- v = RZ32(sx · 2⁻³¹), with v = +0 when x = 0;
- p = v ⊗ g;
- out = RNE(p · 2³¹).

It is in domain iff p is in the mul domain and FIX accepts p · 2³¹, so
|p| < 1 in particular. Steps 11.

### clamp_i (integer clamp, logic, CLIP)
Slots: x C100 (sync in, int32); lo C300, hi C302, k C304 (params, int32);
q C104, c C106 (sync out).
```
clamp_i:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        R3 = DM(0xC304);
        R0 = MAX(R0, R1);
        R0 = MIN(R0, R2);
        R4 = R0 AND R3;
        R5 = R0 XOR R3;
        R5 = NOT R5;
        R4 = R4 OR R5;
        R6 = CLIP R0 BY R3;
        DM(0xC104, I7) = R4;
        DM(0xC106, I7) = R6;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
Dataflow:
- t = min(max(sx, lo), hi), signed;
- q = (t ∧ k) ∨ ¬(t ⊕ k);
- c = CLIP t BY k.

It is in domain iff neither t nor k is 0x80000000. Steps 16.

### carry64 (64-bit accumulator with carry, and the inverse with borrow)
Slots: a C100 (sync in, low word of the increment); b C300 (param, high
word); lo C200, hi C202 (state); d C104 (sync out).
```
carry64:
        R0 = DM(0xC200);
        R1 = DM(0xC202);
        R2 = DM(0xC100, I7);
        R3 = DM(0xC300);
        R0 = R0 + R2;
        R1 = R1 + R3 + CI;
        DM(0xC200) = R0;
        DM(0xC202) = R1;
        R4 = R0 - R2;
        R5 = R1 - R3 + CI - 1;
        DM(0xC104, I7) = R5;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
Dataflow:
- (hi:lo) ← (hi:lo) + (b:a) mod 2⁶⁴;
- R4 = the new lo − a, which is the old lo, with AC = no borrow;
- d = the new hi − b − borrow = the old hi.

Every input is in domain. The final status follows the sub_ci flags, with
aos ORed in from any av along the way. Steps 14.

### rect_lim (float clamp to ±lim, TRUNC with scale, FLOAT back)
Slots: x C100 (sync in, float); lim C300 (param, float), s C302 (param,
int32); y C104, q C106, f C108 (sync out).
```
rect_lim:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R5 = DM(0xC302);
        F2 = ABS F0;
        F2 = MIN(F2, F1);
        F3 = -F2;
        F3 = MAX(F3, F0);
        COMP(F0, F1);
        IF GT F3 = PASS F2;
        R4 = TRUNC F3 BY R5;
        F6 = FLOAT R4;
        DM(0xC104, I7) = R3;
        DM(0xC106, I7) = R4;
        DM(0xC108, I7) = R6;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
Dataflow:
- m = min(|x|, lim) and y = max(−m, x); then y = m if x > lim;
- this gives y = clamp(x, −lim, lim) for lim > 0;
- q = RZI(y · 2ˢ) and f = RZ32(q).

It is in domain iff all of these hold:
- x and lim are in N0;
- m ≠ +0 (for neg_f32), i.e. x ≠ +0 and lim ≠ +0;
- TRUNC accepts y · 2ˢ, with −128 ≤ s ≤ 127.

Steps 17.
