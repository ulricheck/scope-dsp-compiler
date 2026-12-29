# Contract v0.9 numeric and state domain (coordinator-owned, binding; D-029)

This builds on DOMAIN_V8 (and through it V7…V3.1, V2). Everything there
still holds unless this file changes it. Sources: TR rev 2.0 and UM rev 2.0.
The scope comes from PROPOSAL-V9.md, which the owner approved on 2026-12-27.
Claims are DOC unless marked HYP.

## 1. Forms (contract_v9.hpp)

| Op | Text | TR type | Fields |
|---|---|---|---|
| dm_load_post / dm_store_post | `Rn = DM(Ia, Mb)` / `DM(Ia, Mb) = Rn` | Type 3, U = 1 (A-33/A-34) | rn, ireg = a, mreg = b |
| dm_load_pre / dm_store_pre | `Rn = DM(Mb, Ia)` / `DM(Mb, Ia) = Rn` | Type 3, U = 0 | rn, ireg, mreg |
| dm_load_post6 / dm_store_post6 | `Rn = DM(Ia, <data6>)` / store | Type 4, U = 1 (A-35/A-36) | rn, ireg, imm = raw 6-bit field |
| dm_load_pre6 / dm_store_pre6 | `Rn = DM(<data6>, Ia)` / store | Type 4, U = 0 | rn, ireg, imm |
| dag_load_imm | `Ia / Ma / La / Ba = <data32>` | Type 17 (A-69), ureg 0x10–0x17, 0x20–0x27, 0x30–0x37, 0x40–0x47 | dag, ireg, imm = value |
| dag_load_abs / dag_store_abs | `Ia… = DM(<addr32>)` / `DM(<addr32>) = Ia…` | Type 14 (A-63), G = DM | dag, ireg, imm = address |

- **Decoder rules.** Every v0.9 move needs G = 0 (DM), COMPUTE = 0 and
  COND = TRUE, with the data register (ureg or dreg) in R0–R15. Anything
  else is `unsupported`:
  - G = 1 (PM / DAG2);
  - a nonzero COMPUTE field;
  - COND ≠ TRUE (A9-6);
  - another ureg class;
  - a DAG2 register in a dag_* op.
- **Blank fields** inside a recognised type must be 0, otherwise the word is
  `unsupported` (v0.6 precedent; the TR leaving them blank is HYP).
- **Encoder overlap.** Type 4 premodify `DM(<data6>, Ia)` and Type 15
  `DM(<data32>, Ia)` cover overlapping text. Both encodings are valid words
  and decode to different ops: dm_*_pre6 and dm_load/dm_store. Which
  encoding an assembler picks is a text-level question; see §6.
- **Fields.**
  - `imm` of the Type 4 forms is the raw 6-bit two's-complement DATA field;
    the modify value is d = sext6(imm).
  - Type 3 M values are read as s32(M[b]).
  - The v0.9 ops never appear as a cop, and all other Instruction fields stay
    at their defaults.

## 2. State

- **New registers:** `Machine::m[8]` and `Machine::b[8]` (DAG1 M and B).
  I, M, L and B are explicit input state. The manual documents no reset
  values for them (UM 4-7), and the model does not invent any.
- **dag_load_imm and dag_load_abs** write the value v to the selected
  register:
  - I: i[k] = v.
  - M: m[k] = v.
  - L: l[k] = v. Writing L changes neither I nor B (HYP, HV-lwrite).
  - B: b[k] = v **and** i[k] = v. Loading B also loads I; loading I never
    changes B (UM 4-11/4-12).
- **dag_store_abs** writes the 32-bit register value to dm[A].
- **dag_load_abs** reads dm[A]; the address must be readable and initialised,
  as for dm_load_abs.
- Status is unchanged by every v0.9 op.

## 3. Address and update rules

Let I = i[a], L = l[a], B = b[a]. M is s32(m[b]) for Type 3, or
sext6(imm) for Type 4.

- **Premodify (dm_*_pre, dm_*_pre6, and Type 15 dm_load/dm_store):**
  - A = (I + M) mod 2³². I is not updated.
  - L and B are ignored; premodify is always linear (UM 4-6).
  - **Change from v0.2:** Type 15 no longer returns `unsupported_state` for
    L ≠ 0.
- **Postmodify (dm_*_post, dm_*_post6):** A = I, then I is updated.
  - **a = 7 → `unsupported_state`** for every postmodify through I7 (A9-4,
    HV-cb7). This keeps the sync ABI's I7 untouched.
  - **L = 0:** I' = (I + M) mod 2³² (linear).
  - **Type 4 postmodify with L ≠ 0 → `unsupported_state`** (A9-2,
    HV-imm6wrap).
  - **Type 3 with L ≠ 0 (circular)** requires all of the following,
    otherwise `unsupported_state`:
    - L ≤ 2³¹ − 1 (UM 4-11; widths UM 4-2);
    - B + L ≤ 2³², using exact integer arithmetic;
    - B ≤ I < B + L (on entry);
    - |M| < L (UM 4-11).

    Then (UM 4-10), using exact integers with no mod 2³² needed inside the
    domain:
    - M ≥ 0: I' = I + M if I + M < B + L, otherwise I + M − L.
    - M < 0: I' = I + M if I + M ≥ B, otherwise I + M + L.
- **Access:**
  - Load: A must be readable and initialised, otherwise `bad_address`. Then
    R[rn] = dm[A].
  - Store: A must be writable, otherwise `bad_address`. Then dm[A] = R[rn].
  - The I update and the access happen together: on any error neither
    happens.
- **Excluded addresses:** a computed address in the short-word space
  0x10000–0x1FFFF is outside the domain. In-domain region lists never
  contain it.

## 4. Errors

- **Error order** (extends DOMAIN_V8 §5):
  1. decoder field checks (`unsupported`);
  2. `bad_register`, for a used field > 15 (rn) or > 7 (ireg, mreg);
  3. `bad_sequence` (as v0.6/v0.7);
  4. `unsupported_state` (§3 domain rules, in the order listed there, then
     the existing loop and branch rules);
  5. `bad_address`.
- **Atomicity:** any error leaves the Machine bit-identical (v0.2).
- **Unused-field rules for execute()** (O9-1, machine lane):
  - A `dag` value other than `none` on a non-dag op is `unsupported`, like
    `count`.
  - `mreg`, Type 3 `imm`, and `rn` on dag ops are ignored, like other unused
    register fields (DOMAIN_V8 amendment).
  - The decoder always emits defaults, so this is visible only to direct
    execute() callers.
- **Loops and delay slots:** every v0.9 op is a non-branch op. It may stand
  in a delay slot and inside a DO loop body, including as the last
  instruction, under the v0.6/v0.7 rules.

## 5. Ambiguities kept out (PROPOSAL-V9 §4)

| ID | Question | Handling |
|---|---|---|
| A9-1 | premodify on older silicon (UM 4-6) | HV-premod. **OBS 2026-12-29 (T3 round 2, `integration.studio.t3r2.model`):** `DM(M1, I1)` reads I + M without wrap and leaves I1 unchanged |
| A9-2 | does a Type 4 postmodify wrap? | excluded when L ≠ 0 (HV-imm6wrap). **OBS 2026-12-29 (T3 round 2, `integration.studio.t3r2.model`):** it wraps like a register M (+1, −1, +3 with L = 4); still excluded until an amendment |
| A9-3 | does MODIFY wrap? | Types 7/19 excluded (HV-modwrap) |
| A9-4 | CB7S on a postmodify through I7 | I7 postmodify excluded (HV-cb7) |
| A9-5 | does an L write affect I or B? | HYP no (HV-lwrite). **OBS 2026-12-29 (T3 round 2, `integration.studio.t3r2.model`):** no |
| A9-6 | conditional moves: whether a false COND also suppresses the I update | COND ≠ TRUE is `unsupported` in v0.9 (narrower than the proposal, which said "any COND"; recorded in D-029) |

## 6. Text and assembler

- The kernels (integration/kernels/V9-KERNELS.md) use these spellings:
  - `R0 = DM(I0, M1);`
  - `DM(I0, M0) = R0;`
  - `R1 = DM(M1, I0);`
  - `R2 = DM(I1, 1);`
  - `B0 = 0xC220;` `L0 = 4;` `M0 = 1;`
  - `I0 = DM(0xC210);` `DM(0xC210) = I0;`
- **asm21k's choice between Type 4 and Type 15** for `DM(<small>, Ia)` is an
  observation for the g21k lane (OBS). The lab assembler must reproduce what
  asm21k does on every in-contract row.
- Hardware checks: HV-premod, HV-imm6wrap, HV-modwrap, HV-cb7, HV-lwrite,
  HV-circ (the UM 4-10 wrap rule at its edges). **OBS 2026-12-29 (T3 round 2, `integration.studio.t3r2.model`):** HV-circ matches the
  wrap rule at I = B + L − 1 with M = +1, I = B with M = −1, M = ±3 with L = 4, |M| = L, and L = 8.
