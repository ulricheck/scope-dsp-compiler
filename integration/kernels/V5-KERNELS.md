# Contract v0.5 kernel set (coordinator-owned)

These are original, hand-written listings that exercise jump_pc and the
MUL/ALU same-destination rule. The conventions are the same as
V4-KERNELS.md:
- the g21k lane assembles them verbatim into
  `research/g21k/fixtures/v5_words.tsv`;
- the decoder lane must not read this file;
- the oracle computes from this file and DOMAIN_V5.md only;
- runs are `run(m, 0x8192, 128)`.

`JUMP (PC, lbl)` names the target label. The assembler encodes lbl − (the
jump's own address), which is the DOMAIN_V5 reading.

## Listings

### clip_hi_pc (conditional nondelayed PC-relative forward jump)
Slots: x C100 (sync in); lim C300 (param); out C104 (sync out).
```
clip_hi_pc:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        COMP(F0, F1);
        IF LE JUMP (PC, clip_hi_pc_keep);
        F0 = PASS F1;
clip_hi_pc_keep:
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
Dataflow as clip_hi: if x ≤ lim, o = x and steps = 8; otherwise o = PASS lim
and steps = 9.

### repeat_gain_pc (conditional delayed PC-relative backward loop)
Slots: x C100 (sync in); g C300 (param, float), n C302 (param, int32);
out C104 (sync out).
```
repeat_gain_pc:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        R3 = 0xFFFFFFFF;
repeat_gain_pc_loop:
        R2 = R2 + R3;
        IF NE JUMP (PC, repeat_gain_pc_loop) (DB);
        F0 = F0 * F1;
        NOP;
        JUMP (PC, ret_sync) (DB);
        DM(0xC104, I7) = R0;
        NOP;
```
Dataflow and steps as repeat_gain: 1 ≤ int(n) ≤ 8, y = x ⊗ g applied n
times, and steps = 4 + 4n + 3.

### mf_overlap (MUL/ALU same destination, ALU wins)
Slots: a C100, b C102, x C104, y C106 (sync in); s1 C108, d C10A (sync out).
```
mf_overlap:
        R0 = DM(0xC100, I7);
        R4 = DM(0xC102, I7);
        R8 = DM(0xC104, I7);
        R12 = DM(0xC106, I7);
        F8 = F0 * F4, F8 = F8 + F12;
        F9 = F0 * F4, F10 = F8 + F12, F9 = F8 - F12;
        JUMP (PC, ret_sync) (DB);
        DM(0xC108, I7) = R8;
        DM(0xC10A, I7) = R9;
```
Dataflow:
1. (p1 = a ⊗ b ∥ s1 = x ⊕ y). F8 receives s1, and p1 is discarded but checked
   and sets the MUL flags.
2. (p2 = a ⊗ b ∥ t = s1 ⊕ y ∥ d = s1 ⊖ y). F10 = t and F9 receives d; p2 is
   discarded but checked.
3. Outputs: s1 → C108 and d → C10A. Steps 9.

The final status follows from step 2: mn = sign(p2), an = sign(t) ∨ sign(d),
af = 1.
