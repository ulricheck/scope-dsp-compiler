# Contract v0.7 kernel set (coordinator-owned)

These are original, hand-written listings that exercise counter-based
DO UNTIL LCE loops: one-, two- and three-instruction bodies, an immediate
count and a count from a register, absolute-label and PC-relative end
addresses, and one level of nesting. The conventions are the same as
V4…V6-KERNELS.md:
- the g21k lane assembles them verbatim into
  `research/g21k/fixtures/v7_words.tsv`;
- the decoder lane must not read this file;
- the oracle computes from this file and DOMAIN_V7.md only;
- runs are `run(m, 0x8192, 128)` with empty PC and loop stacks, and both
  must be empty again at the end.

A label on a line by itself names the address of the next instruction. The
end label of a loop names the loop's last instruction. Loop bodies contain no
branch (DOMAIN_V7 §3).

## Listings

### pow_loop (one-instruction loop, count from a register)
Slots: x C100 (sync in); g C300 (param, float), n C302 (param, int32);
out C104 (sync out).
```
pow_loop:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        LCNTR = R2, DO pow_loop_end UNTIL LCE;
pow_loop_end:
        F0 = F0 * F1;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
Dataflow: 1 ≤ int(n) ≤ 8; y = x, then n times y = y ⊗ g; out = y.
Steps = 8 + n. max_loops 1.

### two_step (two-instruction loop, immediate count)
Slots: x C100 (sync in); a C300, b C302 (params); out C104 (sync out).
```
two_step:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        LCNTR = 3, DO two_step_end UNTIL LCE;
        F0 = F0 * F1;
two_step_end:
        F0 = F0 + F2;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
Dataflow: y = x, then three times y = (y ⊗ a) ⊕ b; out = y. Steps 14,
max_loops 1.

### nest_acc (nested loops: outer immediate count 2, inner one-instruction loop counted by a register)
Slots: x C100 (sync in); g C300, c C302 (params, float), m C304 (param,
int32); out C104 (sync out).
```
nest_acc:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        R3 = DM(0xC304);
        F4 = PASS F0;
        LCNTR = 2, DO nest_acc_outer UNTIL LCE;
        LCNTR = R3, DO nest_acc_inner UNTIL LCE;
nest_acc_inner:
        F0 = F0 * F1;
        F0 = F0 + F2;
        F5 = PASS F0;
nest_acc_outer:
        F4 = F4 + F5;
        DM(0xC104, I7) = R4;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
Nesting check (DOMAIN_V7 §2):
- the outer top of loop b_out is the inner DO itself, so P_in = b_out;
- e_in = b_out + 1 and e_out = e_in + 3, so e_in ≤ e_out − 3 and
  P_in ≤ e_out − 3.

Dataflow:
- acc = PASS x and y = x;
- each of the two outer passes runs y = y ⊗ g m times, then y = y ⊕ c,
  s = PASS y and acc = acc ⊕ s;
- out = acc;
- 1 ≤ int(m) ≤ 6.

Steps = 2m + 18. max_loops 2.

### mf_loop (three-instruction loop with multifunction, PC-relative end address)
Slots: a C100, s C102 (sync in); k C300, d C302 (params); a_out C104,
s_out C106 (sync out).
```
mf_loop:
        R0 = DM(0xC100, I7);
        R8 = DM(0xC102, I7);
        R4 = DM(0xC300);
        R12 = DM(0xC302);
        LCNTR = 4, DO (PC, 3) UNTIL LCE;
        F1 = F0 * F4, F8 = F8 + F12;
        F0 = PASS F1;
        F12 = F12 - F4;
        DM(0xC104, I7) = R0;
        DM(0xC106, I7) = R8;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
Dataflow: each of the four passes runs (p = a ⊗ k ∥ s = s ⊕ d), then
a = PASS p, then d = d ⊖ k. Outputs a → C104 and s → C106. Steps 22,
max_loops 1.
