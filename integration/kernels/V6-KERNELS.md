# Contract v0.6 kernel set (coordinator-owned)

These are original, hand-written listings that exercise calls, returns, the
PC stack and the Type 9/11 branch-with-compute forms. The conventions are
the same as V4-KERNELS.md and V5-KERNELS.md:
- the g21k lane assembles them verbatim into
  `research/g21k/fixtures/v6_words.tsv`;
- the decoder lane must not read this file;
- the oracle computes from this file and DOMAIN_V6.md only;
- runs are `run(m, 0x8192, 128)` with an empty PC stack, and the stack must
  be empty again at the end.

Text conventions: `JUMP (PC, lbl)` and `CALL (PC, lbl)` without a compute
are the Type 8 forms (24-bit RELADDR). With a `, compute` or `, ELSE
compute` clause they are the Type 9 forms (6-bit RELADDR). `CALL lbl` is the
Type 8 direct form (absolute address after linking). The assembler encodes
lbl − (the branch's own address), the DOMAIN_V5 reading.

## Listings

### call_gain (direct nondelayed call, nondelayed return)
Slots: x C100 (sync in); g C300 (param); out C104 (sync out).
```
call_gain:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        CALL call_gain_mul;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
call_gain_mul:
        F0 = F0 * F1;
        RTS;
```
Dataflow: y = x ⊗ g. The call pushes its own address + 1 (the store).
Steps 9, max_depth 1.

### nest_db (delayed call, nested Type 9 call with compute, Type 11 returns)
Slots: x C100 (sync in); g C300, c C302 (params); out C104 (sync out).
```
nest_db:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        CALL (PC, nest_db_outer) (DB);
        F0 = F0 * F1;
        F3 = PASS F2;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
nest_db_outer:
        CALL (PC, nest_db_inner), F0 = F0 + F3;
        RTS (DB), F0 = F0 * F1;
        NOP;
        NOP;
nest_db_inner:
        COMP(F0, F3);
        IF GT RTS, ELSE F0 = PASS F3;
        RTS;
```
Dataflow:
1. The delayed call pushes its own address + 3 (the store); its slots give
   t = x ⊗ g in F0 and F3 = PASS c.
2. The Type 9 call (TRUE, parallel compute) gives u = t ⊕ c and pushes its
   own address + 1 (the RTS (DB) line).
3. inner: COMP(u, c). If u > c, the conditional return is taken and the
   ELSE compute does not execute (w = u). Otherwise F0 = PASS c (w = c), and
   the following RTS returns.
4. RTS (DB) with compute: v = w ⊗ g, then the two NOP slots, then the
   return to the store. out = v.

Steps 16 (u > c) or 17. max_depth 2.

### loop6 (conditional nondelayed Type 9 backward jump with ELSE compute)
Slots: x C100 (sync in); g C300 (param, float), n C302 (param, int32);
out C104 (sync out).
```
loop6:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        R2 = DM(0xC302);
        R3 = 0xFFFFFFFF;
loop6_top:
        F0 = F0 * F1;
        R2 = R2 + R3;
        IF NE JUMP (PC, loop6_top), ELSE F0 = F0 + F1;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
```
Dataflow: 1 ≤ int(n) ≤ 8. y = x, then n times y = y ⊗ g. On the last pass
the condition is false, so the ELSE compute gives y = y ⊕ g and execution
falls through. out = y. Steps = 4 + 3n + 4, max_depth 0.

### cond_call (conditional delayed PC-relative call, delayed Type 9 jump with compute)
Slots: x C100 (sync in); lim C300 (param); out C104 (sync out).
```
cond_call:
        R0 = DM(0xC100, I7);
        R1 = DM(0xC300);
        COMP(F0, F1);
        IF GT CALL (PC, cond_call_clip) (DB);
        NOP;
        NOP;
        DM(0xC104, I7) = R0;
        JUMP (PC, ret_sync) (DB);
        NOP;
        NOP;
cond_call_clip:
        JUMP (PC, cond_call_ret) (DB), F0 = PASS F1;
        NOP;
        NOP;
cond_call_ret:
        RTS;
```
Dataflow: if x > lim, the call is taken and pushes its own address + 3 (the
store). The Type 9 jump (TRUE, delayed, parallel compute) gives F0 = PASS
lim, its two NOP slots run, then the RTS returns: out = PASS lim, steps 14,
max_depth 1. Otherwise out = x, steps 10, max_depth 0.
