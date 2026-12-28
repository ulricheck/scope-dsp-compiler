# Contract v0.11 numeric and state domain (coordinator-owned, binding; D-033)

This builds on DOMAIN_V10 (and through it V9…V3.1, V2). Everything there still holds unless this file
changes it.
- **Why:** studio T2 (2026-12-28, OBS) contradicted A-8's RND32 = 1 for float results (finding R1,
  HARDWARE-VALIDATION.md). v0.11 models MODE1 and the 40-bit register file so that both modes can be
  predicted.
- **Sources:** UM rev 2.0 pp. 2-4/2-5, 2-7…2-9, 2-13…2-15, 2-27, 2-29, 2-32/2-33, 2-41, 5-40/5-41; TR
  rev 2.0 Table A-9 (p. A-26), Type 14 (p. A-63), Type 15 (pp. A-65/A-66), Table E-6 (pp. E-18…E-20; bits 15/16 on E-20).
  Lanes re-read and cite pages, and report disagreements with a minimal example.
- **Evidence classes:** DOC unless marked HYP or OBS.

## 1. Forms

- Every v0.10 form, unchanged.
- **New** (both are stores to DM; there is no condition and they are never a cop):

| Op | Text | Encoding | Fields |
|---|---|---|---|
| mode1_store_abs | `DM(<addr32>) = MODE1` | Type 14 (TR A-63), G = DM, D = write, UREG = MODE1 | imm = address |
| mode1_store | `DM(<data32>, Ia) = MODE1` | Type 15 (TR A-65), G = DM, D = write, UREG = MODE1 | ireg (0-7), imm = data32 |

  - UREG MODE1 = 0x7B: group 0111, register 1011 (TR Table A-9, p. A-26). The decoder lane takes the bit
    positions of G, D, I and UREG from the TR. asm21k gives an independent OBS encoding (g21k lane).
    If the two disagree, stop and report.
  - Still `unsupported`:
    - loads into MODE1 (any type);
    - MODE1 with PM, or in Types 3, 5 and 17;
    - every other system register in a Type 14/15 transfer.
  - Type 15 addressing is as dm_store (DOMAIN_V9: premodify, I not updated, address = I + data32 mod
    2³²).
- **The "same DAG" rule** (TR A-65) does not apply: MODE1 is not a DAG register.

## 2. MODE1

- `Machine::mode1` is the 32-bit MODE1 word.
- **Default 0x000014FC** (`mode1_pulsar2`, D-034): the word read on the card in studio T2b (OBS,
  `integration.studio.t2b.mode1`). It has RND32 = 0 and sets the carried bits SRCU, SRD1H/L, SRD2H/L,
  SRRFH/L and IRPTEN.
  - Under D-033 the default was 0x00010000 (`mode1_v10`, RND32 = 1). A v0.10 run is a v0.11 run with
    `mode1_v10`, so v0.10 equivalence must name it explicitly.
  - The reset value 0 (TR p. E-17) is not the lab default.
- **Bit numbers:** from TR Table E-6 and UM Table 2-2 (p. 2-14): TRUNC = 15, RND32 = 16, ALUSAT = 13,
  BR0 = 1, BR8 = 0. UM Table 2-7 (p. 2-32) lists TRUNC/RND32 as bits 0/1; that is a documentation
  conflict, resolved by the two agreeing sources. HV-mode1bits.
- **Modelled:** RND32 (bit 16), see §3.
- **Required 0:** BR8, BR0, ALUSAT and TRUNC (mask 0x0000A003).
  - Their semantics are out of scope: bit-reversed I0/I8 addressing, fixed-point saturation, and
    round-toward-zero.
  - step() and execute() return `unsupported_state` before anything else and change nothing when a bit
    in the mask is 1. This is the first check, ahead of the DOMAIN_V8 §5 error order.
- **Carried, not interpreted:** every other bit. The values persist, and mode1_store writes them out
  unchanged.
  - This includes the alternate register selects (SRCU, SRD1H/L, SRD2H/L, SRRFH/L, bits 2-7 and 10).
    The lab's register files are read as the currently selected ones.
  - HYP-M1: no in-scope instruction changes a select, so which bank is active is not observable.
- No in-scope instruction writes MODE1.
- **Note O11-2:** run() with pc == stop performs no step, so it returns ok with 0 steps whatever MODE1
  holds. The §2 check applies to every step that runs.

## 3. Register file

- Each data register R0-R15 is 40 bits, modelled as `r[k]` (bits 39:8, the 32-bit field of v0.10) and
  `x[k]` (bits 7:0, the extension, new).
- **Fixed-point reads and writes:**
  - Fixed-point operands are r[k]; x[k] is ignored (UM pp. 2-7, 2-8).
  - Every fixed-point result is written to r and **sets x = 0** (UM pp. 2-7, 2-13; shifter p. 2-41;
    multiplier p. 2-27).
  - This covers every _i32 op, add_i32, the shifter, mul_ssfr, FIX and TRUNC.
- **DM data:**
  - Every DM load form and load_imm writes r = the 32-bit word with x = 0. 32-bit memory "fills the
    lower eight bits of the data with zeros" (UM p. 5-40); a 32-bit register write zero-fills them
    (UM p. 2-8). Pulsar DM blocks are 32-bit (A-8, HYP; consistent with T2).
  - Every DM store form writes r; x is dropped, which is truncation (UM p. 5-40).
- **Float values:**
  - The value of a register is F40(r, x): sign r[31], exponent r[30:23], fraction {r[22:0], x[7:0]}
    (31 bits; UM pp. 2-4/2-5).
  - **N0₄₀** is +0 (r = 0 and x = 0) together with every normal finite F40, i.e. exponent 1…254.
    Anything else (−0, exponent 0 with a nonzero fraction, exponent 255) is outside N0₄₀.

### 3.1 RND32 = 1 (the v0.10 behaviour)

- Float inputs have x flushed to 0 before the operation (UM pp. 2-15, 2-33), so the operand is
  F40(r, 0), which is binary32.
- Float results are rounded to a 24-bit significand and written with x = 0.
- Every v0.10 rule (DOMAIN_V3 … V10) applies unchanged to r.

### 3.2 RND32 = 0 (extended precision)

- **mul_f32, add_f32, sub_f32 and the multifunction and dual add/subtract forms:**
  - The operands are F40(r, x) and must lie in N0₄₀.
  - e is the exact result. r40 = RN₃₂(e) is e rounded to nearest with a 32-bit significand, ties to
    even (UM p. 2-15 "outputs 40-bit results", p. 2-33 "rounding the mantissa to thirty-one bits").
  - Rejection rules 1-4 and the zero-product and zero-sum rules of DOMAIN_V3 hold with N0₄₀, RN₃₂ and
    the largest finite F40 ((2 − 2⁻³¹)·2¹²⁷).
  - The result is written as 40 bits: r = bits 39:8, x = bits 7:0.
- **pass_f32, abs_f32, neg_f32, min_f32, max_f32:**
  - Operands must be in N0₄₀.
  - The result is the selected operand's 40 bits, with the sign bit changed for abs and neg, and is
    written to r and x.
  - The neg_f32 rule (+0 is `unsupported_number`) is unchanged.
- **comp_f32, min_f32, max_f32** compare the exact F40 values.
- **fix_f32, fix_by_f32, trunc_f32, trunc_by_f32:**
  - The operand is F40(r, x) in N0₄₀, and v = F40 · 2ˢ.
  - The DOMAIN_V8 §4 domain and rounding apply to that v. The result is fixed-point, so x = 0.
  - **Amendment O11-1 (machine lane):** with a 40-bit operand, rounding can reach ±2³¹ although
    |v| < 2³¹; for example 4effffff:ff (2³¹ − ½) rounds to 2³¹ with ties to even.
    - FIX is therefore `unsupported_number` whenever the rounded magnitude is 2³¹ or more. This is the
      same exclusion v0.10 makes for −2³¹.
    - TRUNC is unaffected: it rounds toward zero.
    - The TR's AV rule (p. B-40) looks only at the exponent and does not decide this case
      (HV-fix40edge).
- **Flags** are the v0.10 definitions evaluated on the 40-bit result.
- **Conditions are unchanged.** Their inputs are flags.

### 3.3 FLOAT (both modes)

- float_i32 and float_by_i32 round "to a 40-bit boundary, regardless of RND32" (TR p. B-41; UM
  p. 2-15).
- v = sx · 2ˢ always fits in a 32-bit significand, so the register holds v exactly:
  - r = bits 39:8, which is the v0.10 result, the binary32 truncation;
  - x = the remaining 8 significand bits.
- **Change from v0.10:** x is no longer 0. Under RND32 = 1 no consumer can see it: float inputs flush
  it, fixed-point reads ignore it, and stores drop it. So every v0.10 result is unchanged. Under
  RND32 = 0 a float consumer reads the exact value (HV-float40).

## 4. mode1_store and mode1_store_abs

- These write `mode1` (32 bits) to the DM address. Address, region and error rules are those of
  dm_store_abs and dm_store (Type 15) in DOMAIN_V9.
- No flag changes, no register write.
- They are allowed under any MODE1 value that passes §2.

## 5. Text encodings

- **Runner state fields** (decode/exec/run lines):
  - `X0`…`X15` (hex2, default 00) for the extensions;
  - `MODE1` (hex8, default `mode1_default`, 000014FC since D-034; consumers comparing with v0.10 pass
    `MODE1=00010000`).
  - Output lines print `MODE1=` always. They print `X<k>=` only when nonzero, so v0.10 consumers that
    ignore unknown keys keep working.
- **Oracle ops schema lab.v11ops.v1:** lab.v10ops plus `mode1` in the inputs.
  - `in` also maps `X<k>` (hex2) for every register read; `result` also maps `X<rn>`.
  - **Coverage, for every float op in both RND32 values:**
    - operands with x ≠ 0;
    - ties at the 32-bit boundary;
    - rows where the modes give different r;
    - comp, min and max of operands equal in r but different in x;
    - FIX/TRUNC of 40-bit operands near a half and near the domain bounds;
    - FLOAT followed by a float consumer.
  - **Also:**
    - mode1_store with arbitrary carried bits;
    - every required-0 bit set (unsupported_state);
    - fixed-point ops on registers with x ≠ 0 (the result has x = 0).
- **Oracle kernels schema lab.a8v11.v1:** lab.a8v9 / lab.a8v10 rows of the A8 kernels, plus `mode1`.
  The rows cover mode1 ∈ {0x00000000, 0x00010000} and carried bits set.

## 6. Hardware checks

| ID | Check |
|---|---|
| HV-mode1bits | MODE1 read back in a sync module (T2b): RND32 = 0 and TRUNC = ALUSAT = BR0 = BR8 = 0 expected under R1; records the carried bits. **Done 2026-12-28 (OBS):** 0x000014FC on 3 loads, both halves (`integration.studio.t2b.mode1`) |
| HV-rnd32 | Fresh T2 rows predicted under RND32 = 0 (T2b). **Done 2026-12-28 (OBS):** 136/136 equal; 72 of them separate the modes (`integration.studio.t2b.replay_v11`) |
| HV-float40 | FLOAT of an int32 with more than 24 significant bits, then a float multiply (q31_pan's path; studio T2 OBS consistent); T3 OBS consistent) |
| HV-fix40edge | FIX of 4effffff:ff and ceffffff:ff under RND32 = 0: result and AV (excluded, O11-1). **OBS (T3), values:** 0xFFFFFFFF and 0x80000000 (T3-X1); AV open |
| HV-store40 | A 40-bit result stored to 32-bit DM is truncated, not rounded (studio T2 OBS: `integration.studio.t2.rnd32`) |
