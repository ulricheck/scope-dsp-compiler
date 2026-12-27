# Contract v0.4 kernel set (coordinator-owned)

These are original, hand-written sync-module bodies that exercise the v0.4
forms. The g21k lane assembles and links them **verbatim** with historical
asm21k, using the A8 architecture file and the ret_sync stub at 0x8192. It
records the linked words in `research/g21k/fixtures/v4_words.tsv`.

- **Decoder lane:** must not read this file or v4_words.tsv; it derives
  encodings from the TR only.
- **Oracle lane:** computes results and step counts from this document and
  DOMAIN_V4.md only.
- **Integration:** runs the linked words in lab_machine v4 and compares them
  with the oracle and the coordinator model.

## Conventions

As V3-KERNELS.md:
- PM 0x9000 entry, I7 ∈ {0, 1}, L7 = 0;
- a sync slot at B is the word B + I7;
- params and state are absolute DM words.

In addition:
- A run is `run(m, 0x8192, 128)`. It must end ok with pc = 0x8192 and
  RunResult.steps = `steps`.
- The step formulas below count executed instructions, including delay
  slots. A suppressed instruction (taken nondelayed jump) or a skipped one is
  not counted and not domain-checked.
- Notation: ⊗, ⊕ and ⊖ are under DOMAIN_V3 v0.3.1. `∥` means one
  multifunction instruction, whose components are all checked. `+₃₂` is
  add_i32. `int(n)` is the int32 value of a slot.

## Listings

Each listing is a complete `.SEGMENT /PM seg_sync;` body with `.GLOBAL` for
the kernel label. `!` starts a comment.

### mf_mac3 (mf_mul_add)
Slots: a C100, b C102, c C104, d C106, e C108 (sync in); out C10A (sync out).
```
mf_mac3:
        R1 = DM(0xC100, I7);
        R5 = DM(0xC102, I7);
        R0 = DM(0xC104, I7);
        R4 = DM(0xC106, I7);
        R12 = DM(0xC108, I7);
        F8 = F1 * F5;
        F2 = F0 * F4, F9 = F8 + F12;
        F3 = F9 + F2;
        JUMP ret_sync (DB);
        DM(0xC10A, I7) = R3;
        NOP;
```
Dataflow: p1 = a ⊗ b; (p2 = c ⊗ d ∥ t = p1 ⊕ e); o = t ⊕ p2. Steps 11.

### mf_mac3_sub (mf_mul_sub)
Slots: a C100, b C102, c C104, d C106, e C108 (sync in); out C10A (sync out).
```
mf_mac3_sub:
        R1 = DM(0xC100, I7);
        R5 = DM(0xC102, I7);
        R0 = DM(0xC104, I7);
        R4 = DM(0xC106, I7);
        R12 = DM(0xC108, I7);
        F8 = F1 * F5;
        F2 = F0 * F4, F9 = F8 - F12;
        F3 = F9 + F2;
        JUMP ret_sync (DB);
        DM(0xC10A, I7) = R3;
        NOP;
```
Dataflow: p1 = a ⊗ b; (p2 = c ⊗ d ∥ t = p1 ⊖ e); o = t ⊕ p2. Steps 11.

### midside (addsub_f32)
Slots: l C100, r C102 (sync in); mid C104, side C106 (sync out).
```
midside:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC102, I7);
        F2 = F0 + F1, F3 = F0 - F1;
        JUMP ret_sync (DB);
        DM(0xC104, I7) = R2;
        DM(0xC106, I7) = R3;
```
Dataflow: (mid = l ⊕ r ∥ side = l ⊖ r). Steps 6.

### ms_gain (mf_mul_addsub)
Slots: l C100, r C102, x C104 (sync in); g C300 (param); mid C106, side C108,
y C10A (sync out).
```
ms_gain:
        R8 = DM(0xC100, I7);
        R12 = DM(0xC102, I7);
        R0 = DM(0xC104, I7);
        R4 = DM(0xC300);
        F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12;
        DM(0xC10A, I7) = R1;
        JUMP ret_sync (DB);
        DM(0xC106, I7) = R2;
        DM(0xC108, I7) = R3;
```
Dataflow: (y = x ⊗ g ∥ mid = l ⊕ r ∥ side = l ⊖ r). Steps 9.

### clip_hi (conditional nondelayed forward jump)
Slots: x C100 (sync in); lim C300 (param); out C104 (sync out).
```
clip_hi:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        COMP(F0, F1);
        IF LE JUMP clip_hi_keep;
        F0 = PASS F1;
clip_hi_keep:
        DM(0xC104, I7) = R0;
        JUMP ret_sync (DB);
        NOP;
        NOP;
```
Dataflow: COMP(x, lim); if x ≤ lim, o = x and steps = 8 (PASS suppressed);
otherwise o = PASS lim and steps = 9.

### clip_lo_gain (conditional delayed forward jump, work in the slots)
Slots: x C100 (sync in); floor C300, h C302 (params); out C104 (sync out).
```
clip_lo_gain:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        COMP(F0, F1);
        IF GE JUMP clip_lo_gain_done (DB);
        R2 = DM(0xC302);
        NOP;
        F0 = PASS F1;
clip_lo_gain_done:
        F3 = F0 * F2;
        JUMP ret_sync (DB);
        DM(0xC104, I7) = R3;
        NOP;
```
Dataflow: COMP(x, floor); the two slots always execute. If x ≥ floor,
v = x and steps = 10; otherwise v = PASS floor and steps = 11. Then
o = v ⊗ h.

### repeat_gain (conditional delayed backward loop, data-dependent count)
Slots: x C100 (sync in); g C300 (param, float), n C302 (param, int32);
out C104 (sync out).
```
repeat_gain:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        R3 = 0xFFFFFFFF;
repeat_gain_loop:
        R2 = R2 + R3;
        IF NE JUMP repeat_gain_loop (DB);
        F0 = F0 * F1;
        NOP;
        JUMP ret_sync (DB);
        DM(0xC104, I7) = R0;
        NOP;
```
- Kernel input domain: 1 ≤ int(n) ≤ 8. The oracle generates only these.
- Dataflow: y0 = x, then for k = 1..n: (n_k = n_(k−1) +₃₂ (−1), then
  y_k = y_(k−1) ⊗ g). o = y_n.
- Steps = 4 + 4n + 3. The final status reflects the last add_i32 (az = 1,
  ac = 1, af = 0) and the last mul.
- Integration also runs n = 0 as a negative case. That must end
  `step_limit` at 128 steps, with no domain error unless a product leaves
  the domain first.

### phase_wrap (conditional nondelayed jump over the wrap)
Slots: phase C200 (state); dp C300 (param); out C104 (sync out).
```
phase_wrap:
        R0 = DM(0xC200);
        R1 = DM(0xC300);
        F2 = F0 + F1;
        R3 = 0x3F800000;
        COMP(F2, F3);
        IF LT JUMP phase_wrap_store;
        F2 = F2 - F3;
phase_wrap_store:
        JUMP ret_sync (DB);
        DM(0xC200) = R2;
        DM(0xC104, I7) = R2;
```
Dataflow: s = phase ⊕ dp; COMP(s, 1.0). If s < 1, o = s and steps = 9 (the
subtraction is suppressed). Otherwise o = s ⊖ 1.0 and steps = 10. Note that
s = 1.0 makes a zero sum, which is rejected. The state is set to o.
