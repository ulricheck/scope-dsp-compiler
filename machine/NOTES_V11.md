# Machine lane notes, contract v0.11 (D-033)

`lab::v11::execute`, `step` and `run` live in `machine/execute_v11.cpp`. They
follow `include/lab/DOMAIN_V11.md` and `include/lab/contract_v11.hpp` at main
8801cce (D-033), on top of DOMAIN_V10 … V2. Everything not listed here is as in
NOTES_V10.md and earlier notes. The v0.1 to v0.10 sources and tests are
unchanged.

Manuals (DOC, printed page numbers, text via `pdftotext -layout`, short quotes
only; sha256 checked against manuals.sha256): UM = User's Manual rev 2.0
(f13a9673…), TR = Technical Reference rev 2.0 (2395faeb…).

I did not read decoder/, oracle/ or integration/ beyond the one observed T2
TSV named in the task. The tests use a test-only stub decoder (tag 0xDE).

## API

- Unchanged signatures (contract_v11.hpp). New state: `Machine::mode1`
  (default `mode1_default` = `mode1_pulsar2` = 0x000014FC since D-034, RND32 = 0
  with carried bits only; the D-033 default 0x00010000 is now `mode1_v10`) and `Machine::x[16]` (bits 7:0 of R0-R15).
- `execute()` and `step()` return `unsupported_state` first, with the Machine
  unchanged, when `mode1 & 0x0000A003` is nonzero. `run()` calls `step()`, so a
  run with such a mode1 stops at once with `{unsupported_state, 0, pc}` — unless
  `pc == stop_pc` with no pending slots, where `run()` returns `ok` with 0
  steps without calling `step()` (O11-2).
- `mode1_store_abs` (imm = address) and `mode1_store` (ireg, imm = data32) are
  never a cop, take no condition, and use only those fields (rn, rx, … are
  ignored, as for every op: O8-1 / O9-1 rule).

## Implementation

- `execute_v11.cpp` is `execute_v10.cpp` copied into `lab::v11`, with the
  binary32 helpers replaced by F40 helpers on a 40-bit word
  `w = r << 8 | x` (sign bit 39, E = bits 38:31, 31-bit fraction; value
  S · 2^(E − 158), S = 2³¹ | fraction):
  - `Regs` (the register file seen by `compute()`) carries r, x and RND32.
    `f(k)` reads F40(r, x) with x flushed to 0 under RND32 = 1 (§3.1);
    `set_f` writes all 40 bits; `set_i` (every fixed-point result: the _i32
    ops, add_i32, the shifter, mul_ssfr, FIX, TRUNC) writes r and x = 0.
    Fixed-point operands read r only.
  - `round_rn(neg, mag, ebase, p)` rounds an exact integer magnitude to a
    p-bit significand (p = 24 under RND32 = 1, 32 under RND32 = 0), ties to
    even, tiny test before rounding and overflow test after (DOMAIN_V3 rules
    3-4 with the F40 bound). For p = 24 the significand is stored left-aligned,
    so x = 0 automatically.
  - `f40_mul`: S_x · S_y < 2⁶⁴ is exact in a uint64.
  - `f40_add`: exact for an exponent difference d ≤ 31; sticky reduction for
    d ≥ 32 (proof below). No 128-bit integers, no host floating point.
  - `f40_to_i32` (FIX/TRUNC), `i32_to_f40` (FLOAT, exact 40 bits in both modes:
    r is the v0.10 truncation, x the next 8 significand bits).
- Loads (dm_load*, Type 3/4, dm_load_abs) and load_imm write x = 0; stores
  write r (x dropped). DAG moves are unaffected.
- Standalone computes now run on a copy of the register file and commit on
  success (as the cop path already did), so atomicity is by construction.
- `static_assert`s pin the v0.10 binary32 vectors on the p = 24 path, the
  pinned studio row (3e29667c · be277555 → bcdd9efd:f3 / bcdd9efe:00), ties at
  the 32-bit boundary, F40 overflow on the sticky path, one-bit cancellation
  ties, FIX of 40-bit operands near halves and O11-1, and FLOAT's x.

### Addition with d ≥ 32 (exactness proof)

Let a be the operand with the larger exponent, ulp(a) its significand unit,
and b = S_b · 2^−d ulp(a) with S_b < 2³², so |b| < 2^(32−d) ulp(a) ≤ ulp(a).
The code takes u = 2^−30 ulp(a), b_h = ⌊S_b / 2^(d−30)⌋ (b in units of u,
truncated) and the sticky flag s = (b is not a multiple of u), and adds
or subtracts b' = (2 b_h + s) · u/2 to a = S_a · 2³¹ · u/2 (S_a · 2³¹ < 2⁶³).
1. a ± b and a ± b' agree in every bit of weight ≥ u, and both are or are
   not multiples of u. (Sum: clear. Difference with s = 1:
   a − b = (a − (b_h + 1)u) + (u − frac), 0 < u − frac < u, and
   a − b' = (a − (b_h + 1)u) + u/2.)
2. |a ± b| > 2³¹ ulp(a) − ulp(a) ≥ 2³⁰ ulp(a), so the result's leading bit
   is at most one position below a's, its ulp_p is ≥ ulp(a)/2, and the
   rounding half bit has weight ≥ ulp(a)/4 = 2²⁸ u. RN_p (p ≤ 32) of the
   exact value depends only on the bits of weight ≥ u and on "anything
   below u nonzero", which (1) preserves.
3. Tiny test: if E_a > 62 both values exceed 2^−126. Otherwise 2^−126 is a
   multiple of u, and T + f < 2^−126 ⇔ T < 2^−126 for T a multiple of u,
   0 ≤ f < u; (1) gives the same T.
4. Zero test: a ± b ≠ 0 since |b| < ulp(a) ≤ |a|.

The test reference (tests/ref_v11.hpp) does not use this argument: it forms
every sum exactly in 768-bit fixed point.

## Error precedence

Step 0 (new): a required-0 MODE1 bit → unsupported_state, in execute() and in
step() before the pc bound, the PM lookup and the decoder. Then the v0.10
order (NOTES_V10.md). mode1_store_abs / mode1_store follow the dm_store_abs /
dm_store rows: field rules (cond, delayed, cop, else, count, dag) at 1, ireg > 7
at 2 (mode1_store only), the region / write check (bad_address) at 7. They run
in delay slots and at loop ends, like any non-branch op.

## Manual confirmation of each DOMAIN_V11 rule

| Rule | Manual | Verdict |
|---|---|---|
| RND32 = 0: 8-bit exponent, 32-bit mantissa; RND32 = 1: inputs' 8 LSBs set to 0, result rounded to 23 + hidden bits, 8 LSBs of the 40-bit result 0 | UM p. 2-5 | confirmed |
| ALU: RND32 = 0 inputs 40-bit operands unchanged, outputs and writes all 40 bits; RND32 = 1 flushes inputs (except RND), clears the lower 8 result bits | UM p. 2-15 | confirmed; FIX/TRUNC/comp/min/max are ALU ops, so they also flush under RND32 = 1 (§3.1) |
| Fixed-to-float conversion: rounding boundary always 40 bits | UM p. 2-15; TR p. B-41 ("to a 40-bit boundary, regardless of the values of the rounding boundary bits") | confirmed; with ≤ 32 significant bits the result is exact, so TRUNC (round-to-zero) does not matter |
| Multiplier: RND32 = 0 full 40-bit inputs, "rounding the mantissa to thirty-one bits (not including the hidden bit)" | UM p. 2-33 | confirmed (32-bit significand = RN_32) |
| Add/sub: rounding "to a 32-bit or to a 40-bit boundary, as defined by the rounding mode and rounding boundary bits"; postrounded denormal → ±0 | TR p. B-26 | consistent; the lab keeps the stricter tiny-before-rounding exclusion |
| FIX: the operand is Fx, "floating-point extension field in Rn is set to all 0s"; AV if exponent + scale bias > 157; "a result that overflows returns … all 1s" | TR p. B-39 | confirmed for x = 0 on result; see O11-1 for the rounding overflow |
| 32-bit block, 40-bit read: "fills the lower eight bits of the data with zeros"; 40-bit write: lower bits truncated | UM p. 5-40 | confirmed |
| MODE1 bit 15 TRUNC, bit 16 RND32 | TR Table E-6 (cont., printed p. E-20 in this PDF; the contract cites pp. E-18/E-19) | confirmed; page offset only |

## Observations and ambiguities

- **O11-1 (contract ambiguity, FIX rounding overflow).** DOMAIN_V8 §4 admits
  2^−126 ≤ |v| < 2³¹ and rounds to nearest. With 24-bit operands v is an
  integer near the top, but a 40-bit operand can be exactly 2³¹ − 1/2, which
  rounds (ties to even) to 2³¹ — not an int32 — or, negated, to −2³¹, the value
  v0.10 excludes as an overflow. The TR AV rule is on the exponent only
  (E + s > 157 is false here) and TR p. B-39 says only that "a result that
  overflows returns … all 1s". Minimal example: `Rn = FIX F0` with RND32 = 0,
  r0 = 0x4effffff, x0 = 0xff (and the negative 0xceffffff:ff; also any
  FIX BY with E + s = 157 and S = 2³² − 1). **Implemented conservatively:**
  unsupported_number whenever the rounded magnitude is ≥ 2³¹. TRUNC is not
  affected (→ 0x7fffffff / 0x80000001). Requesting a coordinator ruling;
  the oracle lane should make the same choice.
- **O11-2.** `run()` with an invalid mode1 and `pc == stop_pc` returns ok
  with 0 steps (it never calls step). §2 names only step() and execute();
  tested as implemented. If the coordinator wants run() itself to check, it is
  a one-line change.
- **O11-3.** A FLOAT result has x ≠ 0 also under RND32 = 1 (§3.3); a later
  pass_f32 / min / max / abs / neg under RND32 = 1 writes x = 0 (flushed input),
  so `pass` is not an identity on the 40 bits in that mode. Invisible in the
  v0.10 projection (machine.v11.v10same sequences).
- **O11-4.** add_f32 of x and +0 under RND32 = 0 returns x's 40 bits
  unchanged (exact); under RND32 = 1 the flushed x. Same rule as v0.10.

## Text fields for the runner / probe (DOMAIN_V11 §5)

Coordinator-owned integration/ code; the machine API maps 1:1:

| Text key | Format | Default | Machine field |
|---|---|---|---|
| `MODE1` | hex8 | `000014FC` (D-034; was `00010000`) | `Machine::mode1` |
| `X0` … `X15` | hex2 | `00` | `Machine::x[0..15]` |

- Input (decode/exec/run lines): both optional; absent = default. Since D-034
  an absent MODE1 means 000014FC (RND32 = 0); a v0.10 line is a v0.11 line
  with `MODE1=00010000` (`mode1_v10`, RND32 = 1), which must be passed explicitly.
- Output: print `MODE1=<hex8>` always; print `X<k>=<hex2>` only when
  x[k] ≠ 0. A float result is `R<k>` (bits 39:8) plus `X<k>` (bits 7:0).
- For the T2b replay under HYP-R1 use `MODE1=00000000` (RND32 = 0,
  TRUNC = ALUSAT = BR0 = BR8 = 0) or the default 000014FC (same results:
  its extra bits are carried); for v0.10 rows pass `MODE1=00010000`.
- HV-mode1bits probe: the module's `DM(<addr>) = MODE1` output word is the
  raw MODE1. Record all 32 bits. Under R1 expect bit 16 = 0 and
  bits 0, 1, 13, 15 = 0. If any of bits 0, 1, 13, 15 reads 1, v0.11 rejects
  every row run with that MODE1 (unsupported_state) and the contract needs a
  change, not the machine. Other set bits are carried and change nothing.
- The 40-bit value is not observable through DM (stores truncate); only the
  32-bit r reaches the sync outputs. X<k> matters for replaying a kernel's
  internal state, not for comparing its outputs.

## Tests (machine.v11.*)

| Test | What |
|---|---|
| machine.v11.rnd32 | hand-derived vectors, both modes: 24 vs 32-bit mul (1.5 · (1 + 2⁻²³)), the pinned studio row, ties at the 32-bit boundary (add, mul, one-bit cancellation), x ≠ 0 operands, N0₄₀ edges (r = 0 x ≠ 0, −0 with x), F40 overflow / tiny, comp/min/max of equal r different x, FIX near halves and O11-1, FLOAT → mul → FIX (q31_pan), multifunction and addsub with rn = ra, fixed-point ops / loads / stores with x ≠ 0, a step/run kernel; D-034: `Machine{}.mode1 == 0x000014FC` and a default machine computes the pinned row exactly as MODE1 = 0 (mode1_v10 gives the v0.10 value) |
| machine.v11.mode1 | each required-0 bit (execute, step before every other check, run), every carried bit alone and all together, mode1_store(_abs) addressing, errors, unused fields, delay slot and loop end, no instruction writes mode1 |
| machine.v11.v10same | 200000 seeded cases: v11 (mode1 = `mode1_v10` = 0x00010000, or with random carried bits; x = 0) vs v10 through execute and step on gen10 instructions; projections equal, mode1 unchanged, x = 0 except a FLOAT's rn; a quarter are 6-op float sequences with x kept, so FLOAT's x reaches RND32 = 1 consumers |
| machine.v11.v10vec.{shift,cop,fields,random} | the machine.v10.* sources (every hand-derived v0.10 vector and the ref10 sweep) linked against tests/v10vec_adapter_v11.cpp, which implements lab::v10 on lab::v11 and checks x = 0 and mode1 after every call |
| machine.v11.random | 200000 seeded float computes, both modes, against the exact 768-bit reference ref_v11.hpp (whole machines), edge-aimed operands; coverage guard per op |

Mutation check (TEST, 8 mutants of execute_v11.cpp, each caught): no RND32
flush, load keeps x, sticky bit dropped (static_assert), mode1 check after the
pc bound in step, fixed-point write keeps x, comp ignores x, O11-1 removed
(static_assert), required-0 mask missing ALUSAT.
