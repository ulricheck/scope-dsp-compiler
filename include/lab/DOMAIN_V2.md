# Contract v0.2 numeric and state domain (coordinator-owned, binding for machine and oracle)

This is a lab contract, not processor exception behaviour. Anything the
manuals leave ambiguous is excluded. It is never guessed.

## `Rn = Rx * Ry (SSFR)` (mul_ssfr)

Inputs are x = R[rx] and y = R[ry], read as int32 two's complement 1.31
fractions.

1. P = x · y as an exact integer. The fractional MR value is M = 2·P: the 1.63
   result in bits 63:0, sign-extended in the 80-bit MR (UM p. 2-28, Fig. 2-2;
   lanes must confirm).
2. T = floor(M / 2³²) is bits 63:32, signed. F = M mod 2³² is bits 31:0,
   unsigned.
3. **Reject `unsupported_number`** if any of these holds:
   - **(a)** x = y = −2³¹ (the overflow case; Rn behaviour without SAT is not
     settled);
   - **(b)** F = 2³¹ (exact tie; the manual does not state the tie rule for
     fixed-point fractions);
   - **(c)** T ∈ {0, −1} and F ≠ 0 (the MU region; the manual does not settle
     whether MU is evaluated before or after rounding).
4. Otherwise R = T + (F > 2³¹ ? 1 : 0), which cannot overflow outside (a), and
   R[rn] = R. The extension bits stay zero (UM p. 2-28, "zero-fills the eight
   LSBs").
5. Status: MN = (R < 0), MV = 0, MU = 0, MI = 0. Sticky bits are unchanged,
   because MOS, MVS, MUS and MIS are only set when the corresponding condition
   occurs (lanes cite TR B-54 and UM p. 2-34).
6. Rounding follows TR B-54 / UM p. 2-30: round to nearest at bit 32, applied
   to fractional results with (…R). MODE1 TRUNC does not affect the fixed-point
   multiplier rounding (UM p. 2-32). Lanes must confirm both points; a
   disagreement goes to the coordinator.

## `Fn = Fx * Fy` (mul_f32)

The domain is exactly the v0.1 domain (SPEC.md restricted domain). Status in
the domain: MN = sign bit of the result (+0 → 0), MV = MU = MI = 0. Sticky bits
are unchanged. RND32 = 1 and zero input extension bits are assumed (D-005).

## Memory and flow

- `dm_load` / `dm_store`: address A = (I[ireg] + imm) mod 2³². The I register
  is not updated.
  - L[ireg] ≠ 0 → `unsupported_state`.
  - Load: A must lie in a readable region and hold a value in `dm`, otherwise
    `bad_address`. R[rn] = dm[A] (32-bit field, extension zero).
  - Store: A must lie in a writable region, otherwise `bad_address`.
    dm[A] = R[rn]. Status is unchanged for both.
- `jump`: imm < 2²⁴ and delayed = true. Arms pending_slots = 2 and
  pending_target = imm. If pending_slots ≠ 0 → `bad_sequence`.
- `step`:
  1. pm[pc] must exist, otherwise `bad_address`.
  2. Decode errors (`bad_word`, `unsupported`) are returned unchanged.
  3. After a successful execute:
     - if the step began with pending_slots > 0, decrement it; if it reaches
       0, pc = pending_target, otherwise pc = pc + 1;
     - if the executed instruction was the jump, pc = pc + 1 (slots armed).
  4. Any error leaves the Machine bit-identical.
- `run`:
  - Before each step, if pc = stop_pc and pending_slots = 0, return `ok`.
  - Before each step, if steps = max_steps, return `step_limit`.
  - A step error returns that error, with the state before the failing step.
  - `RunResult.steps` is the number of steps completed successfully, and
    `RunResult.pc` is `m.pc` on return. For example, a numeric rejection in the
    first delay slot of the gain kernel gives steps = 3, pc = 0x9003 and
    pending_slots = 2.
