# Oracle: independent exact binary32 gain vectors

Lane: lab/oracle, `oracle/` only. Pure Python 3.10+ standard library. No numpy,
no host float arithmetic as source of truth, no import of decoder/ or machine/.

## Files

|Path|Purpose|
|---|---|
|f32exact.py|Exact binary32 field decode to `fractions.Fraction`, exact encoder that raises, restricted-domain `gain_product`|
|generate.py|`python3 oracle/generate.py --seed S --count N` -> lab.gain.v1 JSON on stdout|
|make_rejected.py|Writes / `--check`s rejected.json and REJECTED.md from one hand-curated table|
|rejected.json, REJECTED.md|45 lab.reject.v1 rows; REJECTED.md gives each row's excluded class|
|validate_capture.py|Structural validator for a lab.capture.v1 exchange directory (optional declared `extra_files`)|
|make_capture_example.py, capture-example/|Invented SYNTHETIC run (writes / `--check`s)|
|tests/test_{exact,repeat,capture}.py|CTest `oracle.exact`, `oracle.repeat`, `oracle.capture`|

## Canonical output (TEST)

~~~bash
python3 oracle/generate.py --seed 21065 --count 1024 | sha256sum
# e2eb62f186d50e16f32363f8dfebf289e6cc9b647225b7b75ec972cdb7978141
~~~

1029 rows (5 fixed + 1024 generated). Same hash with Python 3.11.15 and 3.12.3
on Ubuntu 24.04. `oracle.repeat` pins it.

Output bytes: `{"schema":"lab.gain.v1","mode":"synthetic-f32","rows":[` + LF, then
rows as `["xxxxxxxx","gggggggg","yyyyyyyy"]` joined by `,` LF, then `]}` LF.
With `--count 0` the output is byte-identical to fixtures/gain.json.

## PRNG and drawing (the contract)

SplitMix64 with explicit 64-bit masking (M = 2^64-1); state = seed, seed must be
an integer in [0, 2^64):

    state = (state + 0x9E3779B97F4A7C15) & M
    z = state
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & M
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & M
    return z ^ (z >> 31)

`below(n)`: n == 1 -> 0 without consuming; else k = bitlen(n-1), draw
`next64() >> (64-k)` until < n (rejection, no modulo bias).
`between(lo, hi) = lo + below(hi-lo+1)`. Python's `random` is not used.

Per generated row, in this order:

1. `below(64) == 0` -> zero row: `k = below(3)`, `pos = (between(1,254) << 23) | below(2^23)`
   (a positive normal); k = 0: (+0, pos); 1: (pos, +0); 2: (+0, +0). Expected +0.
2. Otherwise a normal row:
   - `la = between(1,24)`, `a = odd_with_bits(la)` where odd_with_bits(1) = 1 and
     otherwise `2^(n-1) | below(2^(n-2)) << 1 | 1`.
   - repeat: `lb = between(1, max(1, 25-la))`, `b = odd_with_bits(lb)` until
     bitlen(a*b) <= 24. Let lp = bitlen(a*b), carry c = lp - la - lb + 1 (0 or 1).
   - product exponent `ep`: `mode = below(8)`; 0 -> between(-126,-119);
     1 -> between(120,127); 2,3 -> between(-8,8); else between(-126,127).
   - lo = max(-126, ep-c-127), hi = min(127, ep-c+126); if `below(16) == 0` take
     `(lo,hi)[below(2)]` else `between(lo,hi)`; that is ex. eg = ep - c - ex.
   - signs `sx = below(2)`, `sg = below(2)`.
   - x = (-1)^sx * a * 2^(ex-la+1), g = (-1)^sg * b * 2^(eg-lb+1), encoded with the
     exact encoder.
3. Rows are distinct (x, gain) pairs, also distinct from the five fixed rows: a
   duplicate draw is discarded and drawing continues. Hence a run with smaller
   count is a prefix of a larger run with the same seed (tested).

## Proof rows are in-domain

- a has la <= 24 significant bits and x = a * 2^(ex-la+1) has unbiased exponent
  ex in [-126,127]: x is a normal binary32 exactly. Likewise g (lb <= 24 because
  bitlen(a*b) <= 24).
- x*g = ±(a*b) * 2^(ex+eg-la-lb+2); a*b has lp <= 24 bits and the leading bit has
  exponent ex + eg + c = ep in [-126,127], so the product is an exact normal
  binary32. Zero rows are exactly the permitted +0 forms.
- Independently of the construction, every row is re-checked: operands decoded
  from bits to Fraction, multiplied exactly, re-encoded by an encoder that
  raises on inexact, overflow, underflow or subnormal, and compared to the
  emitted bits. The five fixed rows go through the same check.
- `oracle.exact` additionally checks every row via a second path: `struct`
  decode to binary64, binary64 multiply (24x24-bit significands are exact in
  53 bits, no binary64 overflow/underflow for normal binary32 inputs), verified
  equal to the Fraction product, then `struct` pack to binary32.

## Restricted domain and exclusions (SPEC.md G1)

Valid: signed normal operands with an exact normal product; +0 * positive
normal in either order; +0 * +0 -> +0. Rejected as `unsupported_number`:
-0 (either operand), +0 * negative normal, ±inf, quiet and signalling NaN,
subnormal operands (even if the product would be normal), inexact products,
overflow, underflow to an exact or inexact subnormal, underflow to zero.
Boundary products exactly equal to ±max normal (7f7fffff) and ±min normal
(00800000) are valid and tested in `oracle.exact`, not in rejected.json.
This is a lab policy, not a claim about ADSP-21065L exception, flag or
rounding behaviour; no processor claim is made here.

## Capture exchange and validator plan (SPEC.md G5)

capture-example/ is invented. Every identity value starts with `SYNTHETIC`,
`"synthetic": true`, the response is computed (0.25 constant stimulus, gain
step 0.5 -> 1.0 at sample 8, 2-sample latency). It demonstrates the format only
and is not hardware evidence.

Manifest fields (lab.capture.v1): schema, synthetic, run_id, utc_timestamp
(ISO-8601 ending Z), board{identity,...}, dsp{identity,...}, driver_version,
daemon_version, rate_hz, clock_source, graph_hash (`sha256:` of graph.json
bytes), atom, pins{input,output}, parameters[{name,unit,...}], reset_sequence,
capture_path, sample_count, signal_unit, expected_latency{value,unit:"samples"},
tolerance{max_abs,rms,unit}, conversions (record any resampling/format change).
events.json: `{"events":[{"sample","param","value"}]}`, nondecreasing sample in
[0, sample_count), param declared in manifest, finite value. SHA256SUMS lists
exactly the five data/manifest files, `<sha256>  <name>`, not itself.

`python3 oracle/validate_capture.py DIR` rejects: wrong schema, missing/ill-typed
fields, missing units, bad timestamp, byte length not a multiple of 4 or not
4*sample_count, nonfinite samples, out-of-range/unordered/unknown-param events,
NaN/Infinity tokens in JSON, graph hash mismatch, SHA256SUMS mismatch, missing
or extra entries. It never modifies or executes anything in DIR.

Declared extra files (G3 extension, requested by the mismatch lane for a
captured Vol channel). The manifest may carry an optional `extra_files` list,
at most 16 entries `{"name", "sha256", "format", "unit"}`:

- name: `[A-Za-z0-9._-]+`; it must not be one of the five data files or
  SHA256SUMS, and it must be unique;
- sha256: 64 lowercase hex characters, the SHA-256 of the file;
- format: `f32le`, `json` or `bytes`;
- unit: required for `f32le`.

Each declared file must exist and match its manifest hash. The manifest hash in
SHA256SUMS therefore also covers the extras: a file rewritten together with
SHA256SUMS but not the manifest still fails. A declared file must also be
listed in SHA256SUMS. An `f32le` extra must have sample_count finite samples,
and a `json` extra must be strict JSON.

Any file in the directory or in SHA256SUMS that is neither one of the five
standard files, SHA256SUMS itself nor declared is rejected
(`undeclared file X` / `must list exactly`). This directory scan is new: before
it, an unlisted stray file was ignored. A manifest without `extra_files` follows
exactly the original five-file rules. capture-example/ is unchanged, and
`oracle.capture` pins the SHA-256 of its SHA256SUMS (9064bdcb…5da15).

Measurement protocol for a future real capture (to be run by the studio
operator only; nothing here contacts hardware):

1. Before collection, fix and commit acceptance thresholds (max_abs, rms in
   full-scale units) derived from intended Rack behaviour and the capture
   chain's precision; write them into the manifest tolerance. Never tune them
   after seeing data.
2. Validate the directory structurally (this validator) and keep the original
   immutable; work on copies.
3. Measure latency independently first: a separate impulse/loopback run,
   cross-correlation peak located to an integer sample, repeated trials to
   estimate jitter. Compare with expected_latency; a mismatch is reported, not
   silently compensated.
4. Build the expected response from stimulus + events with exact arithmetic
   (this oracle for scalar gain), shift by the measured latency, and compute
   max |error| and RMS error over the overlapped region, plus clipping counts.
5. Report OBS evidence with manifest hash, run_id, latency, jitter, max/RMS
   error and pass/fail against the pre-registered thresholds. Repeat identical
   trials for event modules and vary event offsets.
6. A trace produced by a simulator or by make_capture_example.py is never
   hardware evidence; `"synthetic": true` runs must be labelled TEST at most.

## G3: contract v0.2 SSFR 1.31 and gain-kernel vectors

Binding domain: include/lab/DOMAIN_V2.md (implemented exactly). Target kernel:
integration/kernels/GAIN.md (`R2 = R0 * R1 (SSFR)`, R0 = In, R1 = Vol).
The G1 files above are unchanged; `generate.py --seed 21065 --count 1024` still
hashes to e2eb62f1…8141 (checked by `oracle.v2.repeat`).

### Files

|Path|Purpose|
|---|---|
|ssfr_exact.py|Exact SSFR model with `fractions.Fraction`: `classify` (None/a/b/c), `ssfr` -> (R, status)|
|generate_v2.py|`--seed S --count N --mode ssfr|kernel` -> lab.ssfr.v1 / lab.gainkernel.v1 on stdout|
|make_rejected_v2.py|Writes / `--check`s rejected_v2.json and REJECTED_V2.md from one table|
|rejected_v2.json, REJECTED_V2.md|27 lab.reject.v2 rows: a = 1, b = 14, c = 12|
|f32_status.py|lab.f32status.v1: G1 rows plus expected mul_f32 status|
|tests/common_v2.py|Second exact method: 80-bit MR bit emulation with integer shifts|
|tests/test_v2_{exact,repeat,rejected}.py|CTest `oracle.v2.exact`, `oracle.v2.repeat`, `oracle.v2.rejected`|

### Manual reading (DOC)

UM = ADSP-21065L SHARC DSP User's Manual (sha256 f13a9673…ef5ef), TR =
ADSP-21065L SHARC DSP Technical Reference Rev 2.0 (sha256 2395faeb…14c69),
both read from ~/sharc-manuals via pdftotext (text not committed).

- UM p.2-27: "If both inputs are fractional and signed, the Multiplier
  automatically shifts the result left one bit". Hence M = 2·x·y for (SSFR).
- UM p.2-28, Fig. 2-2: fractional result in MR bits 63:32 (MR1), MR0 = bits
  31:0 below it, overflow in 79:64. Rn receives bits 63:32 and the eight
  extension LSBs are zero-filled (also TR p.B-54 "extension field … all 0s").
  So T = floor(M / 2^32), F = M mod 2^32, as in DOMAIN_V2 rule 2.
- UM p.2-30/2-31 ("Rounding MR Register"): rounds the 80-bit MR "to nearest at
  bit 32; that is, at the MR1-MR0 boundary". No tie rule is given -> (b).
- UM p.2-32: for fixed-point fraction data the multiplier performs
  round-to-nearest only (TRUNC has no effect on it). Agrees with rule 6.
- TR p.B-54 (`Rn = Rx * Ry mod2`): MN set if result negative; MU set if the
  upper 48 bits of a fractional result are all 0s or all 1s and the lower 32
  bits are not all 0s (-> (c); before/after rounding unstated); MI cleared.
  UM Table 2-11 (p.2-37) states the same MU rule.
- UM Table 2-10 (p.2-35): signed fractional MV/MOS when the upper 17 bits of
  MR (79:63) are not all equal. For M = 2xy this fires only for x = y = -2^31
  (M = 2^63) -> (a). TR p.B-54 says 33 bits for a signed fractional result;
  see HANDOFF.md G3 for this contradiction.
- UM p.2-34 (Tables 2-8/2-9): sticky flags "remain high until explicitly
  cleared"; UM p.2-35/2-36 set MOS with MV and MUS with MU. With MV = MU = 0
  in the domain no sticky bit is ever set from an all-clear start.

Resulting model (both modes): for valid (x, y), R = T + (F > 2^31), status =
0x01 (MN) if R < 0 else 0x00. In the domain MN = (R < 0) = (M < 0), because
T = -1 with F != 0 is excluded. Status bitmask (lab encoding, not ASTAT bit
positions): mn=01 mv=02 mu=04 mi=08 mos=10 mvs=20 mus=40 mis=80.

### Two exact methods

1. Generator (`ssfr_exact`): Fraction value (x/2^31)(y/2^31)·2^31 split into
   floor T and fractional part; tie, MU region and rounding decided on the
   fraction.
2. Tests (`common_v2.mr_emulate`): integer `((x*y) << 1) & (2^80-1)` as 80-bit
   MR, overflow from bits 79:63, tie from MR0 == 0x80000000, MU from bits 79:32,
   rounding by adding 2^31 and taking bits 63:32, MN from MR bit 79.
   Every generated row (seeds 21065 and 7, both modes), every fixed row, every
   rejected row and a 10000-pair structured grid (all classes) must agree.
   Mutations (truncation instead of rounding, MN on zero, narrower MU region,
   missing left shift in the emulation) were each caught by oracle.v2.exact and
   oracle.v2.rejected (TEST, scratch copy).

### Fixed rows

Each file starts with hand-worked rows (expected r and status written by hand
in `FIXED_SSFR` / `FIXED_KERNEL`, re-asserted against the model every run):
zero; ±0.5·±0.5 (both orders); -1·(2^31-1)/2^31 = 0x80000001 (both orders);
max·max = 0x7ffffffe (F = 2, round down); -1·-(2^31-1)/2^31 = 0x7fffffff;
-(max²) = 0x80000002 (round up); 0x7fffffff·3 = 3 (round up); 0x80000001·3 =
-3 (round down); 0x7fffffff·0x40000001 (F = 2^31-2, just below tie); MU-adjacent
exact T = -1, F = 0 (0x80000000·1, 0xfffffffe·0.5) and T = 1, F = 0; vol = 0;
vol = 2^31-1. Kernel adds in = -1 with vol = 0 and vol = 2^31-1 with
|in| < 2^30 (out = in) and in > 2^30 (out = in-1). 18 ssfr and 15 kernel rows.

Observation for MM-001 (TEST, from the model): vol = 2^31-1 is not an exact
unity gain. out = in for |in| < 2^30, |out| = |in| - 1 for |in| > 2^30, and
|in| = 2^30 is a tie (excluded, rejected row b).

### PRNG and drawing (the v0.2 contract)

SplitMix64, `below`, `between` exactly as in G1 (imported from generate.py),
state = seed; both modes use the same seed and stream definition. Per candidate
row, `cat = below(8)`:

- 0, 1 uniform: x = below(2^32) - 2^31; y likewise, kernel vol = below(2^31).
- 2, 3 magnitudes: l = between(0, 32) (kernel vol: between(0, 31)); l = 0 -> 0,
  l = 32 -> -2^31, else 2^(l-1) | below(2^(l-1)), negated if below(2) (not vol).
- 4, 5 near rounding boundary: swap = below(2); k = between(0, 28),
  e = 2^k | below(2^k), negated if below(2); a = 2·below(2^30) + 1, negated if
  below(2) (not when it becomes vol); b0 = (2^30 + e)·a^-1 mod 2^31, b1 =
  b0 - 2^31, b = b1 if below(2) else b0. Then 2ab mod 2^32 = 2^31 + 2e: never a
  tie, distance 2|e| in [2, 2^30). ssfr: (b, a) if swap else (a, b). kernel:
  swap -> (in, vol) = (b, a) with a > 0, else (a, b0).
- 6 near the MU boundary: lx = between(1, 31), ly = clamp(31 - lx +
  between(-1, 2), 1, 31), magnitudes with exactly those bit lengths, x negated
  if below(2), y negated if below(2) (not vol), then ssfr swaps if below(2).
  |xy| lands around 2^31 (M around 2^32), on both sides of the MU region.
- 7 special: x = SPECIAL[below(18)] if below(2) else uniform; y likewise from
  SPECIAL (kernel: its 11 nonnegative entries). SPECIAL = 0, ±1, ±2, 3,
  2^31-1, -2^31, -2^31+1, ±2^30, 2^30±1, ±0x55555555, 0x12345678, ±0x10000.

A candidate equal to an earlier (x, y) (including fixed rows) or in class
a/b/c is discarded and drawing continues; a shorter run is therefore a prefix
of a longer one. Coverage of seed 21065, 1024 rows (ssfr / kernel): near-tie
|F - 2^31| <= 2^16: 188 / 176; |T| <= 4: 124 / 125; F = 0: 60 / 48; negative
results: 496 / 493 (`oracle.v2.exact` asserts lower bounds).

### Canonical outputs (TEST)

~~~bash
python3 oracle/generate_v2.py --seed 21065 --count 1024 --mode ssfr   | sha256sum
# 1622258eae3adf55e2aeaad914daf5b356633ee45d5cefcafbe32c30301caa14  (1042 rows)
python3 oracle/generate_v2.py --seed 21065 --count 1024 --mode kernel | sha256sum
# 5494fe935806ed4d6af4fe4a388b5704c704a9bb587ca12b0a7c40a53e2e449a  (1039 rows)
python3 oracle/f32_status.py --seed 21065 --count 1024 | sha256sum
# 745fd575fdfeda03eadfdeca2bd9ba6165e3c3c5a8921399f5e82ae89432b678  (1029 rows)
python3 oracle/make_rejected_v2.py --check
~~~

Output bytes: `{"schema":"<schema>","mode":"<mode>","rows":[` + LF, rows
`["xxxxxxxx","yyyyyyyy","rrrrrrrr","ss"]` joined by `,` LF, then `]}` LF.
All scripts run under `python3 -I` (integration style). `oracle.v2.repeat` pins
all three hashes.

## Contract v0.3 (D-019): float/int ops and the 11 V3 kernels

**Revision v0.3.1 (D-021) is implemented.** Float ties round to even, and
mul_f32 with a +0 operand is +0 when the other operand is +0 or positive. See
"v0.3.1 changes" at the end of this section. Hashes and counts below are v0.3.1.

Binding sources: include/lab/DOMAIN_V3.md (with "Text encodings") and
integration/kernels/V3-KERNELS.md. Nothing in machine/, decoder/,
experimental/llvm-sharc/ or the asm21k/A8 fixtures was read. The v1 and v2
outputs are unchanged, and `oracle.v3.repeat` re-pins all three of their hashes.

### Files

|Path|Purpose|
|---|---|
|v3_exact.py|Primary model: Fraction values, RN to binary32, status bitmask rules, the 11 kernels|
|generate_v3.py|`--seed S --count N --mode ops|kernels` -> lab.v3ops.v1 / lab.v3kernels.v1|
|make_rejected_v3.py, rejected_v3.json|62 lab.reject.v3 rows `[op, x, y, "unsupported_number", class]`|
|tests/v3_second.py|Second method: integer significand/exponent with shifts, flag-name sets, MR emulation|
|tests/test_v3_{exact,repeat,kernels}.py|CTest `oracle.v3.exact`, `oracle.v3.repeat`, `oracle.v3.kernels`|

### Canonical outputs (TEST, Python 3.11.15 and 3.12.3)

~~~bash
python3 oracle/generate_v3.py --seed 21065 --count 1024 --mode ops     | sha256sum
# 5cecf5a3549b4781e2fca718c85b97dd31aa56961e1dd3e9ae3b2149fd5c1927  (1188 rows: 164 fixed + 1024)
python3 oracle/generate_v3.py --seed 21065 --count 1024 --mode kernels | sha256sum
# 2be4cd8f8c46e5feaf27b75a7586b1f700a6d36a9e7441778e66deb0ba6fcc37  (1079 rows: 55 fixed + 1024)
python3 oracle/make_rejected_v3.py --check
~~~

Bytes: `{"schema":"<schema>","mode":"v3-ops|v3-kernels","rows":[` LF, one compact
JSON object per row joined by `,` LF, `]}` LF.

**ops row:** `{"op","x","y","status_in","result","status_out"}`.
- y is `"-"` for pass_f32; result is `"-"` for an accepted comp_f32.
- A rejected row has result = status_out = null plus `"error":"unsupported_number"`.
- Values are 8 hex digits; statuses are 5 hex digits (the DOMAIN_V3 19-bit mask).

**kernels row:** `{"kernel","inputs":{slot: hex8},"out","state","status_out_00000","status_out_7ffff"}`.
- Slots are listed in V3-KERNELS.md order.
- state is the new state word for onepole, phase_acc, phase_u32 and
  graph_fb_comb, and null for the others.
- A rejected row has every result null plus `"error"`.

### Method

- **Floats.** Operand ∉ N0 → operand. e is computed exactly as a Fraction;
  RN works on the exact value with an unbounded exponent.
  - mul_f32 with a +0 operand: +0 if the other operand is >= 0, else class
    neg_zero.
  - Rejection classes, in order: zero (zero sum), tiny (0 < |e| < 2^-126,
    before rounding), overflow if even the lower neighbour exceeds MAX,
    overflow after rounding.
  - A tie takes the neighbour with an even significand. The tie at MAX + 2^103
    therefore rounds to 2^128 and is classed overflow.
- **Status (primary).** The rules are applied as bit masks exactly per the
  DOMAIN_V3 table; mul_ssfr reuses ssfr_exact (v0.2).
- **Kernels.** The ops run in the V3-KERNELS.md executed order, threading the
  status, once from `00000` and once from `7ffff`.
  - phase_acc: load_imm leaves the status unchanged. PASS runs iff LT on the
    status after COMP. az ∧ an would be `unsupported_state`, but it cannot
    occur.
  - The model asserts that the domain and the data do not depend on the start
    status.
- **Second method (tests/v3_second.py).** It shares no code with the primary
  model.
  - Floats are (sign, 24-bit significand, exponent) integers. Addends are
    aligned by left shifts to the smaller exponent, then rounded by shifting
    with remainder/half comparison.
  - COMP uses a sign-magnitude ordering key.
  - add_i32 uses bitwise carry and overflow formulas.
  - Status is a set of flag names.
  - SSFR uses the 80-bit MR emulation.
  - The kernels are rewritten independently from V3-KERNELS.md.
- **Third path (mul and add/sub only).** Host binary64 is used where it is
  exact (mul always; add/sub when exponents differ by ≤ 29), packed by
  `struct`, on accepted rows.
- **Agreement and mutation checks (TEST).**
  - All rows of seeds 21065 and 11 (ops) and 21065 and 5 (kernels) agree, as
    do all 62 rejected_v3 rows.
  - Mutations checked in a scratch copy: tie → round, inverted COMP an,
    missing AOS, inverted phase_acc condition, tiny checked at 2^-127. Each is
    caught by oracle.v3.exact and/or oracle.v3.kernels.

### Drawing (PRNG as G1/G2)

**ops.** Per row: op = OP_NAMES[below(7)]. status_in = 00000, 7ffff or
below(2^19), each chosen with probability 1/4, 1/4, 1/2.
- Float operand: 1/32 +0, 1/32 invalid (subnormal, ±0x80000000, inf, NaN),
  1/8 exponent in [-8, 8], else exponent in [-126, 127], with random mantissa
  and sign.
- mul (v0.3.1 weights, of 16): 7 independent pairs; 2 exact ties (tie_sigs:
  A = oa·2^i, B = ob·2^j, oa, ob odd, i + j ∈ {22, 23}, kept when oa·ob has 25
  bits); 1 zero product (+0 with a draw_f32 operand, either order, 1/8 +0·+0);
  1 near-tie; 4 tiny/overflow boundary; 1 special.
- add/sub (of 16): 7 independent pairs; 2 exact ties (tie_partner: y = k·2^(Ex-24),
  k odd < 2^20, verified by is_tie and redrawn otherwise; sub negates y); 3
  near-tie; 2 cancellations; 2 large exponents.
- Near-tie constructions: mul a·b ≡ 2^23 + e (mod 2^24) with b = target·a⁻¹;
  add/sub y = (2^23 + d)·2^(Ex-47), about half an ulp of x. Boundary rows:
  ex + ey in [-129, -124] or [125, 129]; cancellations have the same exponent
  and mantissas within ±3; large adds have both exponents in [125, 127].
- comp: 1/4 x = y, 1/8 adjacent values.
- add_i32: uniform pairs, the signed-overflow boundary, the carry boundary,
  x + (-x), and small values.
- mul_ssfr: generate_v2.draw_row (ssfr).
- Rejected candidates are kept as rejected rows. Duplicate (op, x, y,
  status_in) tuples are redrawn.

Fixed rows (`FIXED_OPS`, 82, each emitted with 00000 and 7ffff; hand-derived
expected result or class, asserted every run) cover:
- near-ties above and below, exact ties;
- tiny before rounding, including 3f7ffffe·00800001 = 2^-126(1-2^-46), which
  RN would round up to 2^-126;
- exactly 2^-126;
- MAX·1, MAX·2, MAX(1+u);
- MAX + 2^102 (accepted, rounds down), MAX + 2^103 (tie), MAX + 2^103(1+u)
  (overflow);
- ties to even, up and down, for mul, add and sub, and both MAX + 2^103 ties
  (mul 655a1700·59964000 = 55831·2^60 · 601·2^43 = (2^25-1)·2^103, and add);
- +0 products (+0·1, 1·+0, +0·+0, +0·MAX, 2^-126·+0) and the rejected −0
  products (+0·−1, −1·+0, +0·−MAX, −2^-126·+0);
- -0, subnormal, inf, NaN;
- x = y for COMP;
- add_i32 overflow, carry and both;
- SSFR a/b/c.

**kernels.** Kernels are generated round-robin (row j uses kernel j mod 11).
Realistic VCV ranges:
- signals: ±10 V (+0, ±1, ±5, ±10, 0.5, or exponent -20..3 capped at 10);
- coefficients: (0, 1), signed for attenuators, gains and the comb g;
- dp: (0, 0.1); phase: [0, 1);
- gain_q31: in from the v0.2 draw, vol in [0, 2^31-1];
- phase_u32: dp < 0.1·2^32.

phase_acc: half the rows draw phase = floor_f32(1 - dp·u), u ∈ (0, 1], so the
wrap path is taken. Seed 21065 gives 47 wrap, 44 no-wrap and 2 rejected generated rows (v0.3.1).
Half the phase_u32 rows are near the 2^32 wrap; 29 of 93 generated rows carry (v0.3.1).

Fixed kernel rows (`FIXED_KERNELS`, 55) give each kernel accepted and rejected
edges. Examples: phase_acc s = 1.0 (t = 0, rejected); the wrap
3f7fffff + 3dcccccd → 3dccccc0; graph_fb_comb with z = +0 (y = x since
v0.3.1); onepole k = +0 with d > 0 (y = y1) and d < 0 (rejected, t = −0).

Kernel buckets (v0.3.1), for the 8 kernels with a mul_f32 (`MUL_KERNELS`):
after the base draw, 3/16 rows set one slot of `ZERO_SLOTS` to +0 (gain_f32
a/b, attenuverter in/att, mixer2 level, muladd a/b, onepole k,
graph_att_mix att1/att2/level, graph_att_mix_const att1/att2, graph_fb_comb
g/z). In 3/4 of those the partner operands are made non-negative (onepole:
x and y1 swapped so that x ≥ y1), and 1/8 of those also zero the partner.
2/16 rows make the first mul an exact tie (mixer2: a = b = s/2; onepole:
y1 = +0 or x = 2·y1 so d is exact); muladd and graph_fb_comb use an add tie
instead for half of them (exact p with b or g = ±0.5/±0.25, then the addend is
a tie_partner).

### Manual confirmations (DOC; UM sha256 f13a9673…, TR Rev 2.0 sha256 2395faeb…)

- **Ties-to-even statement found** (UM p.2-8, "Rounding Modes",
  Round-Toward-Nearest): "If the result before rounding is exactly halfway
  between two numbers in the destination format (differing by an LSB), the
  processor rounds the result to the number that has an LSB equal to 0." The
  same paragraph says "a result that is halfway between the maximum
  floating-point value and Infinity rounds to Infinity". TR p.B-26/B-27 say
  "Rounding is to nearest (IEEE)". Since v0.3.1 the oracle
  rounds ties to even, as DOMAIN_V3 now requires.
- **Float ALU flags.**
  - add/sub, TR p.B-26/B-27: AZ only for a denormal or zero post-rounded
    result, AN = negative, AV only for overflow, AC and AS cleared, AI only for
    NaN or inf. So in-domain az = 0, an = sign, av = ac = as = ai = 0.
  - AF = 1 for floating-point ALU ops and 0 for fixed-point ones (UM p.2-19,
    Table 2-3 p.2-16).
- **PASS**, TR p.B-34: AZ if ±Zero, AN if negative, AV, AC and AS cleared.
  **COMP**, TR p.B-31: AZ if Fx = Fy, AN if Fx < Fy, AV, AC and AS cleared.
  UM p.2-18: AC is cleared for PASS and COMP.
- **add_i32**, TR p.B-6: AZ = all 0s, AN = MSB, AV = XOR of the carries of the
  two MS stages (signed overflow), AC = carry out, AS and AI cleared.
  UM p.2-18 sets AOS with AV; UM p.2-19 clears AF for fixed-point ops.
- **mul_f32**, TR p.B-62: MN = negative, MV only if exponent > 127, MU only if
  < -126, MI only for NaN or inf·0, so in-domain mv = mu = mi = 0. The sticky
  bits MVS/MUS/MIS go with MV/MU/MI (UM p.2-35/2-36).
- **Sticky bits** are only ever set (UM p.2-16 for the ALU, p.2-34 for the
  multiplier).

### v0.3.1 changes (D-021)

- `v3_exact.rn` and `v3_second.pack_rounded` round an exact halfway value to
  the even significand. `is_tie(e)` is a helper used only for drawing and
  counting.
- mul_f32: a +0 operand with the other +0 or positive gives 00000000 and
  mn = mv = mu = mi = 0 (other bits unchanged). With a negative other operand
  the row is rejected, class neg_zero. Operands outside N0 (−0, subnormal,
  inf, NaN) are still class operand, even with +0 (for example inf·+0).
- Zero sums (add/sub with e = 0) stay class zero. The SSFR tie stays ssfr_b.
- The float tie class is gone from rejected_v3.json. Former tie rows are now
  in-domain fixed rows, and the MAX ties are overflow rows.
- Tests: `oracle.v3.exact` checks at least 16 ties per op with both
  directions, at least 16 +0 products (including +0·+0 and both orders), at
  least 8 neg_zero rows and the MAX-tie overflows, and the HV-tie/HV-zero
  predictions. `oracle.v3.kernels` checks at least 8 in-domain +0-gain rows and
  at least 3 tie rows per mul kernel. The host binary64 path now also covers
  the tie rows, because struct packs with ties-to-even.
- Mutation checks (scratch copy, TEST), each caught: tie away from zero in the
  primary, in the second method, or in both (fixed rows and host path); −0
  product accepted; mu = 1 on a +0 product; +0 product still rejected.

Seed 21065 counts (TEST):

| ops | ok | rejected | ties (down / up / rejected MAX tie) | +0 products ok / neg_zero |
|---|---|---|---|---|
| mul_f32 | 144 | 71 | 11 / 23 / 4 | 24 / 13 |
| add_f32 | 167 | 27 | 28 / 21 / 7 | n/a |
| sub_f32 | 125 | 14 | 7 / 18 / 1 | n/a |

All ops: 1014 ok, 174 rejected (1188 rows).

| kernel | ok | rejected | ok with a +0 slot | ok with a tie |
|---|---|---|---|---|
| gain_f32 | 96 | 6 | 19 | 12 |
| attenuverter | 94 | 3 | 12 | 10 |
| mixer2 | 93 | 5 | 19 | 20 |
| muladd | 90 | 9 | 13 | 19 |
| onepole | 90 | 9 | 18 | 24 |
| graph_att_mix | 90 | 8 | 17 | 19 |
| graph_att_mix_const | 90 | 7 | 22 | 20 |
| graph_fb_comb | 89 | 9 | 22 | 8 |
| gain_q31 | 91 | 6 | n/a | n/a |
| phase_acc | 95 | 3 | n/a | 6 (incidental) |
| phase_u32 | 96 | 0 | n/a | n/a |

All kernels: 1014 ok, 65 rejected (1079 rows).

Manual check for v0.3.1 (DOC, same UM/TR files):
- UM p.2-8 confirms ties to even and the MAX/Infinity halfway case.
- UM p.2-35 MN: "sets MN whenever the result of a multiplier operation is
  negative", so mn = 0 for +0. Whether −0 counts as negative is not stated,
  which agrees with rejecting it.
- UM p.2-36 MU: set when the result "is smaller than the smallest number the
  processor can represent", and for floats when "the post-rounded result
  underflows (unbiased exponent < –126)". UM p.2-4 flushes "any denormal or
  underflow result" to 0 with an underflow exception, which concerns results
  that are not exactly zero. So mu = 0 for an exact +0 is the natural reading.
- TR p.B-62 MU: "Set if the unbiased exponent of the result is less than
  –126". Read literally on the encoding of +0 (exponent field 0, unbiased
  −127) it would set MU. This is the HV-zero ambiguity. The oracle follows the
  contract (mu = 0).

## Contract v0.4 (D-022): float multifunction and the 8 V4 kernels

Binding sources: include/lab/DOMAIN_V4.md (with "Text encodings"),
include/lab/DOMAIN_V3.md (v0.3.1), integration/kernels/V4-KERNELS.md and
D-022. Nothing in machine/, decoder/, research/g21k/ or integration/*.py was
read. The v1, v2 and v3.1 outputs are unchanged; `oracle.v4.repeat` re-pins
all five of their hashes.

### Files

|Path|Purpose|
|---|---|
|v4_exact.py|Primary model: the 4 multifunction ops on top of v3_exact, and the 8 kernels written from the V4-KERNELS.md *dataflow and step formulas*|
|generate_v4.py|`--seed S --count N --mode ops|kernels` -> lab.v4ops.v1 / lab.v4kernels.v1|
|tests/v4_second.py|Second method: v3_second components, flag-set union for the ALU OR, and a parser + instruction-level interpreter for the V4-KERNELS.md listings|
|tests/test_v4_{exact,kernels,repeat,mutation}.py|CTest `oracle.v4.exact`, `oracle.v4.kernels`, `oracle.v4.repeat`, `oracle.v4.mutation`|

### Canonical outputs (TEST, Python 3.11.15 and 3.12.3, byte-identical)

~~~bash
python3 -I -B oracle/generate_v4.py --seed 21065 --count 1024 --mode ops     | sha256sum
# 16f8a2689c64af6b8776721dba2888c71765d5064ee05c21a84b0e2cde6eb9dc  (1104 rows: 80 fixed + 1024)
python3 -I -B oracle/generate_v4.py --seed 21065 --count 1024 --mode kernels | sha256sum
# 91ab443609c5682740e445f7e78176454e72931e0414619e8944b85d2639a3a1  (1071 rows: 47 fixed + 1024)
~~~

Bytes as v3: `{"schema":"<schema>","mode":"v4-ops|v4-kernels","rows":[` LF, one
compact JSON object per row joined by `,` LF, `]}` LF. (The `"mode"` key is
kept from v3 for symmetry; DOMAIN_V4 names only `schema` and `rows`.)

**ops row:** `{"op","xm","ym","xa","ya","status_in","result","status_out"[,"error"]}`.
- xm = ym = `"-"` for addsub_f32 (xa, ya are its Fx, Fy).
- result keys in this order: mf_mul_add / mf_mul_sub `m, a`; addsub_f32
  `a, s`; mf_mul_addsub `m, a, s`.
- Rejected: result = status_out = null, `"error":"unsupported_number"`.

**kernels row:** `{"kernel","inputs","out","state","steps","status_out_00000","status_out_7ffff"[,"error"]}`.
- inputs: slot names of the V4-KERNELS.md "Slots:" line, in that order
  (repeat_gain n is int32 hex, 1..8). out: `{"out"}`, or `{"mid","side"}`
  (midside), `{"mid","side","y"}` (ms_gain). state: `{"phase"}` for
  phase_wrap, `{}` for the others.
- steps: integer, RunResult.steps of the `ok` run.
- Rejected: out, state, steps and both statuses null, plus `"error"`.

### Method

- **Multifunction (primary).** All components are computed from the
  operands, each checked with the v0.3.1 primary rules; if any fails the
  op is rejected (class lists every failing component, e.g. `m:neg_zero`,
  `a:zero+s:zero`) and nothing is written. Status: MUL ASTAT from the product
  (mn = sign, +0 → mn = 0); ALU ASTAT az = 0, av = ac = as = ai = 0, af = 1,
  an = sign(a), or sign(a) ∨ sign(s) for the dual forms; addsub_f32 keeps MUL
  ASTAT; STKY never changes.
- **Kernels (primary).** Straight from the V4-KERNELS.md dataflow lines and
  step formulas: mf_mac3/_sub 11, midside 6, ms_gain 9, clip_hi 8/9,
  clip_lo_gain 10/11, repeat_gain 4 + 4n + 3, phase_wrap 9/10. Conditions use
  the v0.3 rules (LE, GE, LT after COMP; NE after add_i32), including the
  unsupported_state cases, which cannot occur in these kernels. Ops on a skipped
  or suppressed path are not evaluated. The model asserts that the domain,
  data, steps and branch outcome do not depend on the start status.
- **Second method (tests/v4_second.py).** It shares no code with the primary.
  - Components come from tests/v3_second.py (integer significands, flag-name sets).
  - Multifunction flags: the MUL set from the product, and the *union* of the
    ALU flag sets of the ALU components.
  - Kernels: the listings are **parsed from V4-KERNELS.md** (mf_mac3_sub by
    applying the "line 7 replaced" rule to mf_mac3, see the notes). The parser
    also checks the TR B-101 operand banks and the distinct destinations. They
    are then executed instruction by instruction. The machine has pc,
    pending_slots/target and steps, and follows the DOMAIN_V4 jump order:
    bad_sequence in a slot, then the condition; false → pc + 1; delayed →
    2 slots; nondelayed → pc = target. `run` stops at 0x8192 with no pending
    slots, or at 128 steps. DM is used with I7 = 0 and 1 (sync slot B + I7),
    from both start statuses, and all runs must agree.
  - The interpreter also confirms that repeat_gain n = 0 ends `step_limit` at
    128, and that suppressed instructions are never executed.
- **Agreement (TEST).** Every row of ops seeds 21065 and 11 (1024 each) and
  kernels seeds 21065 (1024) and 5 (512) agrees with the second method in
  result, status, steps and acceptance. All fixed-row hand values (results,
  and the listed statuses and steps) are asserted against both methods.
- **Mutation sensitivity (`oracle.v4.mutation`, TEST).** Each of 12 one-line
  mutations is applied to a scratch copy of v4_exact.py. Each must
  (1) disagree with the second method on at least one canonical row and
  (2) make the scratch generator fail its fixed-row checks or change its
  bytes. All 12 are caught:
  - no an-OR (addsub, mf_mul_addsub);
  - MUL flags not updated;
  - only valid components rejected (partial domain);
  - mf_mul_sub computed as add;
  - nondelayed jump counted with slots;
  - GE read as GT;
  - LT read as LE;
  - repeat_gain step formula off by 2;
  - one extra loop iteration;
  - the skipped clip_lo_gain product checked;
  - suppressed PASS executed.

### Drawing (PRNG as G1/G2/G3)

**ops.** Rows run round-robin over mf_mul_add, mf_mul_sub, addsub_f32 and
mf_mul_addsub (256 each). status_in is 00000, 7ffff or below(2^19) with
probabilities 1/4, 1/4 and 1/2. Each row takes one of 16 buckets,
`<mul kind>/<alu kind>`:
- mul kinds: ok and bad (generate_v3.draw_mul, redrawn until in / out of
  domain); tie (generate_v3.tie_mul); zero (+0 with a +0 or positive other
  operand, either order).
- single ALU kinds: ok, bad, tie (tie_partner, negated for sub).
- dual kinds:
  - ok;
  - tie (in the sum or the difference);
  - anor (|y| > |x|, so the sum and the difference have opposite signs);
  - a_bad and s_bad, where exactly that component fails. These are built
    from a zero (y = −x or y = x), overflow (exponent 127, same or opposite
    sign), tiny (exponent −126, opposite or same sign), or a filtered
    random draw.

Bucket tables:
- mf_mul_add and mf_mul_sub: 4 ok/ok, 2 tie/ok, ok/tie, 2 zero/ok, tie/tie,
  3 bad/ok, 3 ok/bad.
- addsub_f32: 5 ok, 2 tie, 2 anor, 3 a_bad, 3 s_bad, 1 any.
- mf_mul_addsub: 3 ok/ok, tie/ok, zero/ok, ok/tie, ok/anor, zero/anor, 2 bad/ok,
  2 ok/a_bad, 2 ok/s_bad, any/any, tie/anor.

Duplicate (op, operands, status_in) tuples are redrawn.

**kernels.** Rows run round-robin over the 8 kernels (128 each). They use
realistic ranges (signals ±10 V, coefficients |c| < 1, dp < 0.1) from the v3
drawers, plus these buckets:
- **mf_mac3 / mf_mac3_sub:** +0 products (b or d = +0, partner ≥ 0); a p2 tie;
  a t tie; an m component out (d = +0 with c < 0, or invalid d); an a
  component out (e = −p1 or e = p1, or invalid e); final zero o = t + p2
  (c = −t, d = 1).
- **midside:** a +0 input, ties, an-OR, mid = 0, side = 0, both, invalid.
- **ms_gain:** g = +0 with x ≥ 0 (y = +0), a y tie, m out (g = +0 with
  x < 0, or invalid g), a out, s out, mid/side ties.
- **clip_hi:** lim in [0.5, 10]; forced x > lim, x < lim, x = lim (LE via
  az), lim = +0, x = +0, invalid x or lim, signed lim.
- **clip_lo_gain:**
  - forced taken / not taken, and x = floor;
  - h = +0 where only the skipped value would give −0 (in domain);
  - h ≈ 2^100..2^120 where only the skipped value would overflow (in domain);
  - the same two cases with the value on the path taken (rejected);
  - invalid slots.
- **repeat_gain:**
  - n uniform in 1..8; g in [0.5, 2), negative with probability 1/8;
  - x = +0;
  - a first-product tie;
  - g = 2^±k with x placed so that y_n is in domain and y_(n+1) (never
    executed) would overflow or be tiny;
  - the same with the boundary at some j ≤ n (rejected);
  - −x · +0 or +0 · −g (rejected);
  - invalid x or g.
- **phase_wrap:** phase = floor_f32(1 − dp·u) (wrap); v3 phase draw; s = 1.0
  exactly (dp = 2^−k, phase = 1 − dp: rejected on the executed subtraction);
  phase = +0; phase = −dp or invalid; phase = 1 − 2^−24.

Fixed rows:
- `FIXED_OPS` (40 rows, each with 00000 and 7ffff): hand-derived results or
  rejection classes, with explicit statuses for 7 of them (an-OR in both
  directions, mn on a negative product, MUL ASTAT kept by addsub_f32). They
  cover only-m, only-a and only-s rejections (zero, overflow, tiny, neg_zero,
  operand) and both-component rejections.
- `FIXED_KERNELS` (47 rows): hand-derived outputs, steps and some statuses for
  both start statuses, covering every branch outcome, n = 1, 2, 3 and 8, and
  the taken versus skipped-path cases.

### Seed 21065 counts (TEST, fixed rows included)

| op | ok | rejected | only m | only a | only s | >1 component | +0 products ok | an-OR (a ≥ 0 > s / a < 0 ≤ s) |
|---|---|---|---|---|---|---|---|---|
| mf_mul_add | 172 | 106 | 48 | 56 | – | 2 | 41 | – |
| mf_mul_sub | 178 | 90 | 45 | 45 | – | 0 | 42 | – |
| addsub_f32 | 182 | 102 | – | 47 | 51 | 4 | – | 44 / 30 |
| mf_mul_addsub | 163 | 111 | 43 | 35 | 33 | 0 | 42 | 52 / 40 |

In-domain tie components: mf_mul_add m 65, a 64; mf_mul_sub m 66, a 60;
addsub_f32 a 76, s 63; mf_mul_addsub m 50, a 52, s 42.

| kernel | ok | rejected | branch / loop (ok rows) | notable rejections |
|---|---|---|---|---|
| mf_mac3 | 99 | 34 | – | in mf: m 17, a 9, m+a 1 |
| mf_mac3_sub | 105 | 26 | – | in mf: m 10, a 5 |
| midside | 113 | 20 | – | in mf: a 8, s 10, a+s 2 |
| ms_gain | 100 | 32 | – | in mf: m 12, a 12, s 7, a+s 1 |
| clip_hi | 123 | 12 | taken (x ≤ lim, 8 steps) 73, not taken (9) 50 | COMP operand |
| clip_lo_gain | 110 | 26 | taken (10) 63, not taken (11) 47 | path taken: taken 9, not taken 7 |
| repeat_gain | 103 | 34 | n = 1..8: 14 16 12 15 10 11 14 11 | |
| phase_wrap | 119 | 15 | taken (s < 1, 9) 62, not taken (10) 57 | s = 1.0: 8 |

In-domain rows where only the skipped path would have been out of domain:
- clip_lo_gain: 7 taken and 10 not taken;
- repeat_gain: 8, where one more product would leave the domain.

### Manual confirmations (DOC; UM sha256 f13a9673…, TR Rev 2.0 sha256 2395faeb…)

- **UM p.2-10:** "the read occurs in the first half of the cycle, and the write
  occurs in the second half". Write precedence is "Data memory or universal
  register, Program memory, ALU, Multiplier, Shifter". There is nothing for
  two ALU results, so excluding coincident destinations is right. Agree.
- **UM p.2-50:** flags are determined "the same way it does for the same
  single-function computations, except that in the dual add and subtract
  computation, it ORs together the ALU flags from the two operations". The
  input-bank constraint applies to "computations that use both the ALU and
  Multiplier". Table 2-18 gives `Fa=Fx+Fy, Fs=Fx−Fy` with any Fx, Fy.
  UM p.2-51 Tables 2-20/2-21 give the banks F3-0, F7-4, F11-8, F15-12. Agree.
- **TR p.B-98/B-99 (float dual add/sub):** AZ is set "if either postrounded
  result is a denormal … or 0", AN "if either … is negative", and AV, AI
  likewise "either"; AC and AS are cleared. In domain this gives az = 0,
  an = sign(a) ∨ sign(s), and av = ac = as = ai = 0. AF is not listed there;
  AF = 1 for float ALU ops comes from UM p.2-19, as in v0.3. Agree.
- **TR p.B-101 Table B-9** gives the Multiplier X R3-R0, Y R7-R4 and ALU
  X R11-R8, Y R15-R12, "The result operands can be returned to any registers".
  TR p.B-104 (mul + dual add/sub) uses the same banks and refers to the
  individual Multiplier and dual add/sub descriptions for flags. Agree.
- **TR p.A-45 to A-47 (Type 8):** `IF COND JUMP <addr24> (DB)`. The opcode
  is 000 00110 B A COND J CI + ADDR; 00111 is PC-relative. RELADDR "is added
  to the current PC value", and UM p.3-17 says "adds this value to the current
  PC value", with no reference point stated. Excluding PC-relative jumps is
  right. COND: "If no condition is specified, COND is TRUE". Agree.
- **UM p.3-17/3-18:** "In a nondelayed branch, the Program Sequencer
  suppresses the execution of the two immediately following instructions, so
  the processor executes NOPs instead". Table 3-5 shows n+1 and n+2
  suppressed. Agree with "not executed, not counted".
- **No disagreement.** Residual wording notes (not disagreements):
  - TR p.B-94 says "Each of the four input operands for multifunction
    computations are constrained", which read literally would include the
    dual add/sub. But its compute field (p.B-98) has full 4-bit FX/FY
    fields, and UM p.2-50 limits the constraint to ALU+multiplier forms. The
    contract ("Fx, Fy any of F0–F15") follows the latter.
  - UM p.3-17/3-18 describe the suppression for a branch that is taken. These
    pages do not spell out the false-condition case. DOMAIN_V4 rule 3 (pc + 1,
    nothing suppressed) is the natural reading.

## Contract v0.5 (D-023): MUL/ALU same destination and the 3 V5 kernels

Binding sources: include/lab/DOMAIN_V5.md (with its text encodings),
DOMAIN_V4.md, DOMAIN_V3.md (v0.3.1), integration/kernels/V5-KERNELS.md and
D-023. Nothing in machine/, decoder/, research/g21k/ or integration/*.py was
read. The v1 to v4 outputs are unchanged; `oracle.v5.repeat` re-pins all
seven of their hashes. The merged V4-KERNELS.md now lists mf_mac3_sub in
full; tests/v4_second.py parses it unchanged (its "line N replaced" branch
is simply no longer used) and `oracle.v4.*` pass with the v4 hashes intact.

### Files

|Path|Purpose|
|---|---|
|v5_exact.py|Primary model: `op5` (v4 op + `written` after precedence) and the 3 kernels from the V5-KERNELS.md dataflow/steps (clip_hi_pc and repeat_gain_pc reuse the v4 clip_hi / repeat_gain functions, as the document states they share dataflow and steps)|
|generate_v5.py|`--seed S --count N --mode ops|kernels` -> lab.v5ops.v1 / lab.v5kernels.v1|
|tests/v5_second.py|Second method: register-level precedence resolution (UM p. 2-10 list), parser for `JUMP (PC, lbl)` with 24-bit RELADDR encode/decode and the range check, instruction-level interpreter for the V5 listings|
|tests/test_v5_{ops,kernels,repeat,mutation}.py|CTest `oracle.v5.ops`, `oracle.v5.kernels`, `oracle.v5.repeat`, `oracle.v5.mutation`|

### Canonical outputs (TEST, Python 3.11.15 and 3.12.3, byte-identical)

~~~bash
python3 -I -B oracle/generate_v5.py --seed 21065 --count 1024 --mode ops     | sha256sum
# 723ce5949d55254883831bcffee75f4282871bb7fe56919c70b35f1193183474  (1136 rows: 112 fixed + 1024)
python3 -I -B oracle/generate_v5.py --seed 21065 --count 1024 --mode kernels | sha256sum
# 8018e41f783d739b3633307b4bb57f983b0f17145319dfd9c05bf90aed5a5b1d  (1053 rows: 29 fixed + 1024)
~~~

Bytes as v4, with `"mode":"v5-ops"|"v5-kernels"`.

**ops row:** `{"op","xm","ym","xa","ya","status_in","overlap","result","written","status_out"[,"error"]}`.
- overlap: `none` for every op, `m=a` for the three mf ops, `m=s` for
  mf_mul_addsub only.
- result as v4 (keys m, a[, s] / a, s). written: equals result for `none`,
  result without `m` for `m=a` and `m=s` (key order kept).
- status_out does not depend on the overlap: the discarded product still
  sets mn mv mu mi.
- Rejected: result = written = status_out = null, `"error":"unsupported_number"`.
  A discarded product out of domain rejects the row.

**kernels row:** as lab.v4kernels.v1. Slots: clip_hi_pc `x, lim` -> `out`;
repeat_gain_pc `x, g, n` -> `out`; mf_overlap `a, b, x, y` -> `s1, d`.
state is `{}` for all three. steps: clip_hi_pc 8 (x ≤ lim) / 9,
repeat_gain_pc 4 + 4n + 3, mf_overlap 9.

### Method

- **Primary.** `op5` runs the v4 op (all components checked, flags as v0.4)
  and then drops `m` from the written map when it shares a register with an
  ALU result. mf_overlap: (p1 = a ⊗ b ∥ s1 = x ⊕ y) with F8 ← s1, then
  (p2 = a ⊗ b ∥ t = s1 ⊕ y ∥ d = s1 ⊖ y) with F10 ← t, F9 ← d; outputs s1, d;
  final status mn = sign(p2), an = sign(t) ∨ sign(d), af = 1.
- **Second method (tests/v5_second.py)**, no code shared with v5_exact:
  - ops: the v4_second components; the overlap is turned into concrete
    registers (none: F2/F9/F10, m=a: F9/F9/F10, m=s: F10/F9/F10) and the
    writes are resolved per register by the UM p. 2-10 precedence order
    (`dm, pm, alu, mul, shifter`). Two writes of one unit to one register are
    an error (ra = rs stays excluded).
  - kernels: V5-KERNELS.md is parsed; `IF c JUMP (PC, lbl) (DB)` becomes
    RELADDR = lbl − own address, encoded as a 24-bit two's-complement field
    and decoded again; a taken jump checks 0 ≤ P + rel < 2^24
    (unsupported_state otherwise, with the machine unchanged), a false one
    does not. The V5 listings are rejected if they contain an absolute jump.
    Multifunction lines allow the multiplier to share one ALU destination
    (bank checks as v4 with the shared register renamed); the interpreter
    records which component reached each register.
  - Runs: I7 ∈ {0, 1} × start status {00000, 7ffff}; all must agree.
- **Facts checked through the interpreter (`oracle.v5.kernels`):** the
  RELADDR fields are clip_hi_pc 000002 and fff18c, repeat_gain_pc ffffff and
  fff18a, mf_overlap fff18c; clip_hi_pc never executes the suppressed PASS;
  repeat_gain_pc with n = 0 ends step_limit at 128; in mf_overlap F8 and F9
  are written by the ALU components. Reading the target as P + 1 + rel makes
  clip_hi_pc skip its store and leave the kernel, so the rows pin the DOMAIN_V5
  reference point.
- **Agreement (TEST).** Every row of ops seeds 21065 and 7 (1024 each) and
  kernels seeds 21065 (1024) and 3 (512) agrees with the second method in
  result, written, status, steps and acceptance. Fixed-row hand values are
  asserted in both methods.
- **Mutations (`oracle.v5.mutation`, TEST), 9, all caught:** written keeps
  the product; product wins over ALU; `none` loses the product; both product
  checks of mf_overlap removed (one alone is invisible, since both lines
  compute the same a ⊗ b); s1 taken from the product; d taken from the sum;
  mf_overlap steps 10; second multifunction reads x instead of s1; clip_hi_pc
  with swapped operands.

### Drawing

PRNG SplitMix64(seed XOR 0x5635000000000000) so that the v5 stream is not
the v4 stream for the same seed.

**ops.** Round robin over the 4 ops (256 each). Per row: the overlap from an
8-entry table (mf_mul_add/sub: 3 none, 5 m=a; mf_mul_addsub: 2 none, 3 m=a,
3 m=s; addsub_f32: none), then status and operands exactly as
`generate_v4.draw_op` (same buckets: ok, tie, +0 product, bad m, bad ALU, an-OR).
Duplicate (op, operands, status_in, overlap) tuples are redrawn. Fixed rows
first: the 40 v4 `FIXED_OPS` with overlap none, then 16 `FIXED_OVERLAP`
rows (each with 00000 and 7ffff): overlap results with +0, negative and
positive discarded products, discarded −0 / overflow / tiny products
(rejected) and ALU-zero rejections, with explicit statuses for 6 of them.

**kernels.** Round robin over clip_hi_pc, repeat_gain_pc (the v4 drawers)
and mf_overlap. mf_overlap buckets of 16: plain; +0 product; discarded
product out of domain (−x·+0, +0·−y, overflow 2^64..2^127 squared, tiny,
sometimes an invalid a or b); x and y of opposite sign and similar size
(sign(t) ≠ sign(d), both ways); s1 = 0; t = 0 (x = −2y); d = 0 (x = +0 or x
absorbed by y); invalid x or y; a tie in s1. Fixed rows: the 7 clip_hi and
9 repeat_gain rows of v4 under the new names, and 13 mf_overlap rows.

### Seed 21065 counts (TEST, fixed rows included)

| op | none ok / rej | m=a ok / rej | m=s ok / rej | overlap ok: +0 / neg / pos product | overlap rejected by the product only |
|---|---|---|---|---|---|
| mf_mul_add | 76 / 43 | 104 / 67 | – | 30 / 28 / 46 | 33 |
| mf_mul_sub | 59 / 46 | 108 / 61 | – | 23 / 39 / 46 | 29 |
| mf_mul_addsub | 49 / 41 | 63 / 45 | 47 / 43 | 38 / 30 / 42 | 28 |
| addsub_f32 | 168 / 116 | – | – | – | – |

| kernel | ok | rejected | detail (ok rows) |
|---|---|---|---|
| clip_hi_pc | 326 | 23 | taken (8 steps) 183, not taken (9) 143 |
| repeat_gain_pc | 295 | 55 | n = 1..8: 37 43 32 32 43 30 41 37 |
| mf_overlap | 200 | 154 | product +0 21, neg 79, pos 100; t < 0 ≤ d 32, d < 0 ≤ t 40; d ≠ x by rounding 82; rejected by the discarded product only: 50 |

### Manual confirmations (DOC; same UM and TR files as v0.4)

- **TR p. A-47 (Type 8, PC-relative):** opcode `000 00111 B A COND J CI`
  with RELADDR in bits 23–0; "RELADDR Holds a 24-bit, twos-complement value
  that is added to the current PC value to generate the branch address."
  (The opcode figure begins after the A-46 page footer, so it sits on
  A-47.) Agree.
- **TR pp. A-59/A-61 (Types 12, 13, DO loops):** "Specifies the end-of-loop
  address relative to the DO LOOP instruction address. The Assembler also
  accepts an absolute address and converts the absolute address to the
  equivalent relative address." Supports P = the instruction's own address
  by analogy. Agree.
- **UM p. 3-17:** "PC-relative branches also use a value that the
  instruction specifies, but the Program Sequencer adds this value to the
  current PC value". Still no explicit pipeline stage for "current PC". The
  contract's reading is DOC by analogy plus assembler OBS (HV-pcrel). Not a
  disagreement.
- **UM p. 2-10:** "If writes to the same location take place in the same
  cycle, only the write with higher precedence actually occurs. The source of
  the write data determines the precedence." Order: "Data memory or
  universal register, Program memory, ALU, Multiplier, Shifter". ALU over
  multiplier: agree. Nothing for two ALU writes, so ra = rs stays excluded:
  agree.
- **No disagreement.** Note only: the manuals do not say whether a discarded
  (lower-precedence) product still raises its flags or exceptions; the
  contract keeps it checked and flag-setting (DOMAIN_V5 §2), and the oracle
  implements that. A row that would show the difference:
  `mf_mul_add m=a xm=bf800000 ym=00000000 xa=3f800000 ya=3f800000` is rejected
  here (−0 product), whereas "discarded products are not checked" would give
  a = 40000000.

## Contract v0.6 (D-024): calls, returns, PC stack, Type 9/11 branch with compute, 4 V6 kernels

Binding sources: include/lab/DOMAIN_V6.md (and V5/V4/V3.1 through it),
include/lab/contract_v6.hpp, integration/kernels/V6-KERNELS.md, D-024.
Nothing in machine/, decoder/, research/g21k/ or integration/*.py was read.
The v1 to v5 outputs are unchanged; `oracle.v6.repeat` re-pins all nine of
their hashes.

### Files

|Path|Purpose|
|---|---|
|v6_exact.py|Primary model: `compute` (COMPUTE field as the standalone op, v0.5 written map), `execute` (one branch op in the DOMAIN_V6 §3 order of checks plus step() bookkeeping), the 4 kernels from the V6-KERNELS.md dataflow/step formulas|
|generate_v6.py|`--seed S --count N --mode ops|kernels` -> lab.v6ops.v1 / lab.v6kernels.v1|
|tests/v6_second.py|Second method: transactional CPU (deep copy, commit on success), decision table, explicit PC stack; V6-KERNELS.md parser (labels, Type 8 vs Type 9 by the text convention, assembler-style field encode/decode) and step interpreter|
|tests/common_v6.py, tests/test_v6_{ops,kernels,repeat,mutation}.py|CTest `oracle.v6.ops`, `oracle.v6.kernels`, `oracle.v6.repeat`, `oracle.v6.mutation`|

### Canonical outputs (TEST, Python 3.11.15 and 3.12.3, byte-identical)

~~~bash
python3 -I -B oracle/generate_v6.py --seed 21065 --count 1024 --mode ops     | sha256sum
# a05b382a07110e0739284b8cd9b0901da0bee2a178b4c575e07d2dcb86c6bfad  (1058 rows: 34 fixed + 1024)
python3 -I -B oracle/generate_v6.py --seed 21065 --count 1024 --mode kernels | sha256sum
# f561a0a00ebf2379f26b3cd4d709c39bcb3178bde6498614ffe9f42290ba4fcc  (1040 rows: 16 fixed + 1024)
~~~

Bytes as v5, with `"mode":"v6-ops"|"v6-kernels"`.

### lab.v6ops.v1 row (exact keys, in this order)

Inputs (the Instruction and the Machine before the step):

|key|type|meaning|
|---|---|---|
|`op`|string|`rts`, `jump_pc6`, `call_pc6`, `call`, `call_pc`|
|`cond`|string|contract Cond name: `always` (TRUE), `eq`, `ne`, `lt`, `ge`, `le`, `gt`|
|`delayed`|0/1|Instruction::delayed|
|`else`|0/1|Instruction::else_compute|
|`cop`|string|compute op name or `nop`; always `nop` for call and call_pc|
|`imm`|hex8|Instruction::imm: absolute target (call), raw 24-bit RELADDR (call_pc), raw 6-bit RELADDR (jump_pc6, call_pc6), 0 (rts)|
|`regs`|object|the register fields cop uses, as integers, in contract order (`rn rx ry ra rs rxa rya`, only those used: e.g. pass_f32 `{rn, rx}`, comp_f32 `{rx, ry}`, mf_mul_add `{rn, rx, ry, ra, rxa, rya}`); `{}` for nop|
|`in`|object|`"R<k>"` -> hex8: the value of every source register of cop (distinct registers); every other register is unconstrained|
|`status_in`|hex5|status before|
|`stack_in`|list of hex6|Machine::pc_stack, bottom first, top last (as runner `stk=`)|
|`slots_in`|int 0/1/2|Machine::pending_slots|
|`target_in`|hex8|Machine::pending_target (`00000000` when slots_in = 0)|
|`pc`|hex8|P = Machine::pc|

Outcome (after execute() and the step() bookkeeping):

|key|ok row|error row|
|---|---|---|
|`status`|`"ok"`|`"bad_sequence"`, `"unsupported_state"` or `"unsupported_number"`|
|`taken`|bool: the condition (old status) was true|null|
|`computed`|bool: the compute executed (parallel with TRUE, or ELSE with a false condition)|null|
|`result`|as lab.v5ops.v1 when computed: `{"r"}` for mul_f32/mul_ssfr/add_f32/sub_f32/pass_f32/add_i32, `{}` for comp_f32, `{"m","a"[,"s"]}` / `{"a","s"}` for multifunction; null when not computed|null|
|`written`|as lab.v5ops.v1 when computed (multifunction without `m` when rn = ra or rn = rs); `{}` when not computed|null|
|`status_out`|hex5|null|
|`stack_out`|list of hex6, top last|null|
|`next`|`{"pc": hex8, "slots": 0 or 2, "target": hex8 or null}`: pc after step(); for a taken delayed branch pc = P + 1, slots 2, target = the branch target; otherwise slots 0 and target null|null|

Any error leaves the Machine unchanged, so every outcome key except `status`
is null. Rows carry only the in-scope forms: ELSE only with a condition and
a compute; a compute without ELSE only with `always` (HV-par); call and
call_pc never carry a compute.

### lab.v6kernels.v1 row

`{"kernel","inputs","out","state","steps","max_depth","status_out_00000","status_out_7ffff"[,"error"]}`:
lab.v5kernels.v1 with `max_depth` (largest PC stack depth of the run, an
integer) after `steps`; null in a rejected row. Slots: call_gain `x, g`;
nest_db `x, g, c`; loop6 `x, g, n`; cond_call `x, lim`; output `out`, state
`{}`. steps: call_gain 9; nest_db 16 (u > c) / 17; loop6 4 + 3n + 4; cond_call
14 (x > lim) / 10. max_depth: 1, 2, 0, 1 (taken) / 0.

### Method

- **Primary (v6_exact.execute).** bad_sequence if slots ≠ 0; condition on the
  old status (v0.3/D-020 rules); computed = (cop ≠ nop) ∧ (¬else ∨ ¬taken);
  the compute through the v3/v5 ops; if taken: target (imm, P + s24(imm),
  P + s6(imm), or the stack top), return address P + 3 (delayed) / P + 1,
  target range, return-address range (calls), depth ≥ 28 (calls) or empty
  (rts) → unsupported_state; commit: push/pop, then pc = target or the
  pending state. Kernels from the dataflow: call_gain y = x ⊗ g; nest_db
  t = x ⊗ g, F3 = PASS c, u = t ⊕ c, COMP(u, c), w = u if GT else PASS c,
  v = w ⊗ g; loop6 n × (y ⊗ g, count − 1), then the ELSE y ⊕ g; cond_call
  COMP(x, lim), then PASS lim if GT.
- **Second (tests/v6_second.py)**, no code shared with v3/v4/v5/v6_exact:
  - transactional CPU: each branch works on a deep copy that replaces the
    state only on success;
  - a decision table (clause none / par / else × condition) gives taken and
    computed;
  - the return address is "the instruction after the delay slots", the
    capacity test is "the push would make more than 28 entries", fields are
    sign-extended with xor/subtract;
  - compute through v3_second/v4_second ops and the v5_second write
    precedence;
  - kernels: the listings are parsed; `JUMP/CALL (PC, lbl)` with a compute
    clause is Type 9 (6-bit field, assembly fails if lbl − P is outside
    [−32, 31]), without it Type 8 (24-bit), `CALL lbl` Type 8 direct; a
    conditional branch with a parallel compute, ELSE without IF and any
    direct JUMP are parse errors. Runs from 0x9000 to 0x8192 with I7 ∈ {0, 1}
    × both start statuses; the stack must be empty at `ok`.
- **Facts checked through the interpreter (`oracle.v6.kernels`):** fields
  call_gain 009007 (direct), fff18e (ret_sync); nest_db 7 (Type 8) and 4
  (Type 9); loop6 3e (−2); cond_call 7 and 3. nest_db's not-GT path runs the
  ELSE PASS without returning and returns at the next RTS. loop6 with n = 0
  ends step_limit at 128.
- **Agreement (TEST):** every row of ops seeds 21065 and 7 (1024 each) and
  kernels seeds 21065 (1024) and 3 (512) agrees with the second method in
  every outcome key (ops) and in out, state, steps, max_depth and both
  statuses (kernels).
- **Mutations (`oracle.v6.mutation`, TEST), 11, all caught:** return address
  P + 1 for delayed; ELSE compute running when the condition is true;
  parallel compute skipped; stack limit off by one (> 28); pop order (bottom
  instead of top); condition re-read after the compute flags; no target range
  check; slot check only for taken branches; loop6 ELSE compute skipped;
  nest_db ELSE keeps u; cond_call max_depth 0.

### Drawing

PRNG SplitMix64(seed XOR 0x5636000000000000).

**ops.** Round robin over `rts jump_pc6 call_pc6 rts jump_pc6 call_pc6 call
call_pc`. Per row: the clause (compute ops: 2/8 none, 3/8 parallel, 3/8
ELSE; calls: none); cond (none: any of 7; parallel: always; ELSE: one of the
6 others); status = random 19 bits with (az, an, af, av) forced to one of 9
defined combinations, or (1/12) one of 5 unsupported_state combinations;
delayed 1/2; cop uniform over the 11 compute ops with registers drawn per
op (mf banks; rn = ra 1/3, or for mf_mul_addsub rn = ra / rs 1/4 each;
ra ≠ rs; distinct sources) and values from the v0.3/v0.4 drawers
(`draw_mul`, `draw_addsub`, `draw_f32`, `draw_comp`, `draw_i32`, the v0.2
SSFR draw, `generate_v4.draw_op`); stack depth 0 (3/16), 27 (2/16), 28 (2/16),
26, 1–4 (5/16) or 5–25 with random 24-bit entries; pc/imm bucket of 8:
ordinary (5), pc < 40, pc > 2^24 − 41, exact edges (target −1, 0, 2^24 − 1,
2^24 by solving pc; return address P + 1/P + 3 at 2^24 − 1 or 2^24; rts top
0 or 2^24 − 1); slots_in 1 or 2 with probability 1/32 each. Duplicate inputs
are redrawn. Fixed rows first: 34 hand-derived rows (FIXED_OPS) for every
edge in this section, asserted on (status, taken, computed, next pc, slots,
stack_out).

**kernels.** Round robin over the 4 kernels after 16 fixed rows
(FIXED_KERNELS: hand values for out, steps, max_depth and both statuses,
including rejections). call_gain: signal × signed coefficient, −0 / overflow / tiny /
invalid / tie buckets. nest_db: t ≤ 0 and t > 0 buckets (both GT outcomes),
u = 0 (c = −t), c = +0, t overflow, invalid, +0 · negative g, a tie in u.
loop6: n uniform in 1..8, gain 2^±k toward overflow / tiny within or after n,
ELSE sum zero (y_n = −g), x = +0 (−0 products when g < 0), invalid. cond_call:
the v4 clip_hi buckets (ordered, equal, +0, invalid).

### Seed 21065 counts (TEST, fixed rows included)

| op | ok | bad_sequence | unsupported_state | unsupported_number |
|---|---|---|---|---|
| rts | 181 | 16 | 45 | 22 |
| jump_pc6 | 206 | 15 | 27 | 16 |
| call_pc6 | 178 | 18 | 39 | 26 |
| call | 105 | 13 | 19 | 0 |
| call_pc | 106 | 6 | 20 | 0 |

ok rows by clause: none taken 186 / not 181, parallel 194, ELSE taken 112 /
not (compute ran) 103; computed 297; rejected by the compute: parallel 43,
ELSE 21. Taken delayed 249. Depth 27 taken call ok 29; depth 28 call
rejected 38, not taken 21; rts at depth 0 rejected 36, not taken 14. Exact
target edges among taken or rejected rows: −1 → unsupported_state 9, 0 ok 15,
2^24 − 1 ok 19, 2^24 → unsupported_state 6; return address 2^24 − 1 ok 11,
2^24 → unsupported_state 7.

| kernel | ok | rejected | detail (ok rows) |
|---|---|---|---|
| call_gain | 206 | 53 | steps 9 |
| nest_db | 177 | 84 | u > c (16 steps) 75, else (17) 102 |
| loop6 | 185 | 75 | n = 1..8: 31 14 29 20 18 26 21 26 |
| cond_call | 241 | 19 | taken (14) 105, not taken (10) 136 |

### Manual confirmations (DOC; same UM and TR files as v0.4)

- **TR p. A-47 (Type 8):** "B Selects the branch type, jump or call. For
  calls, A and CI are ignored." The contract requires A = CI = 0 (D-004
  policy). Agree.
- **TR p. A-48 (Type 9 function):** "If a compute operation is specified
  without the ELSE, it is performed in parallel with the jump or call. If a
  compute operation is specified with the ELSE, it is performed only if the
  condition specified is false. Note that a condition must be specified if an
  ELSE compute clause is specified." The parallel-with-false-condition case is
  not stated: exclusion (HV-par) agrees. Example on p. A-49:
  `IF EQ CALL(PC,17)(DB) , ELSE R6=R6-1;`.
- **TR pp. A-50/A-51 (Type 9 PC-relative):** opcode `000 01001 B A COND
  RELADDR J E CI`, COMPUTE in bits 22–0; "RELADDR Holds a 6-bit, twos-complement
  value that is added to the current PC value". Agree (P as HV-pcrel).
- **TR p. A-55 (Type 11):** "A return causes the processor to branch to the
  address stored at the top of the PC stack." and the same parallel / ELSE
  sentences as Type 9. Opcode on p. A-56: `000 01010 COND J E LR`, COMPUTE
  22–0. Agree.
- **UM p. 3-18 (Table 3-5):** "For a call, the decode address (the address of
  the instruction after the call) is the return address"; "for call, n+1
  pushed on PC stack". Table 3-6: nondelayed return, r popped. Agree (P + 1).
- **UM p. 3-19 (Table 3-7):** "In the case of a call, the return address is
  the third address after the branch instruction"; "For call, n+3 pushed on PC
  stack". Agree (P + 3). Table 3-8 (p. 3-20): delayed return, r popped in
  CLK2.
- **UM p. 3-24:** "You can read the PC stack or PC stack pointer immediately
  after a delayed call or return, but the result will indicate that the
  return address on the PC stack has been pushed or popped, even though the
  branch has not actually occurred." Supports push/pop in the branch's own
  execute(). "The PC stack is thirty locations deep by 24-bits wide"; "A PC
  stack interrupt occurs when twenty-nine locations in the PC stack are
  filled". With interrupts not modelled, at most 28 entries: agree. 24 bits
  wide also supports rejecting a return address ≥ 2^24.
- **UM pp. 3-20 and 3-22:** "None of the following instructions can occupy
  the two locations immediately following a delayed branch instruction"
  (p. 3-20); "You cannot have a jump, call, or return after a jump in a delay
  branch" (p. 3-22). Agree (bad_sequence). Citation note: DOMAIN_V6 §3 cites
  p. 3-21; in this PDF the branch bullet is on p. 3-22 (PDF page 124), the
  list header on p. 3-20.
- **UM p. 2-10** (cited by DOMAIN_V6 §2 for the condition timing) is about
  Register File read/write order, not ASTAT. The rule "the compute's flags
  never affect the branch decision" follows instead from TR pp. A-48/A-55: the
  ELSE compute is "performed only if the condition specified is false", so the
  condition is decided before the compute; for the parallel form COND is
  TRUE. Not a behavioural disagreement.
- **UM p. 3-54 (Table 3-21):** STKY bits 21 PCFL and 22 PCEM (PC stack full /
  empty, not sticky) are not in the lab Status projection, so status_out
  never shows a push or pop. Not a disagreement; a note for hardware
  comparisons.
- **No behavioural disagreement with DOMAIN_V6.**

## Contract v0.7 (D-025): counter-based DO UNTIL LCE loops, loop stack, 4 V7 kernels

Binding sources: include/lab/DOMAIN_V7.md (as amended in main 82f47d9, and
V6/V5/V4/V3.1 through it), include/lab/contract_v7.hpp,
integration/kernels/V7-KERNELS.md, D-025. Nothing in machine/, decoder/,
research/g21k/ or integration/*.py was read. The v1 to v6 outputs are
unchanged; `oracle.v7.repeat` re-pins all eleven of their hashes.

### Files

|Path|Purpose|
|---|---|
|v7_exact.py|Primary model: `execute_do` (DOMAIN_V7 §2 order: fields, bad_sequence, domain checks, push), `step_end` (§3 loop test), the 4 kernels from the V7-KERNELS.md dataflow/step formulas|
|generate_v7.py|`--seed S --count N --mode ops|kernels` -> lab.v7ops.v1 / lab.v7kernels.v1|
|tests/v7_second.py|Second method: loop records whose top-of-loop address is read from the PC stack slot the DO pushed, transactional DO, interval nesting test, decrement-then-test loop end; V7-KERNELS.md parser (labels, `LCNTR = n|Rk, DO lbl|(PC, n) UNTIL LCE`, assembler RELADDR encode/decode) and step interpreter with explicit PC and loop stacks|
|tests/common_v7.py, tests/test_v7_{ops,kernels,repeat,mutation}.py|CTest `oracle.v7.ops`, `oracle.v7.kernels`, `oracle.v7.repeat`, `oracle.v7.mutation`|

### Canonical outputs (TEST, Python 3.11.15 and 3.12.3, byte-identical)

~~~bash
python3 -I -B oracle/generate_v7.py --seed 21065 --count 1024 --mode ops     | sha256sum
# e56aa39358d49a83a3e68469fbffcedd07975179e060c1d5d05386d94ace4bd3  (1069 rows: 45 fixed + 1024)
python3 -I -B oracle/generate_v7.py --seed 21065 --count 1024 --mode kernels | sha256sum
# d6e0ebe0072e39bf956a9828a7fb67154165ca2e8b3217bbbe228eba1d931486  (1041 rows: 17 fixed + 1024)
~~~

Bytes as v6, with `"mode":"v7-ops"|"v7-kernels"`.

### lab.v7ops.v1 row (exact keys, in this order)

Inputs (the Instruction and the Machine before the step):

|key|type|meaning|
|---|---|---|
|`op`|string|`do_lce`, `do_lce_r` or `step_end`|
|`imm`|hex8|Instruction::imm, the raw RELADDR (end − P, 24-bit two's complement); `00000000` for step_end. A few field rows carry imm ≥ 2^24|
|`count`|hex8|Instruction::count (DATA) for do_lce; `00000000` for do_lce_r and step_end. A few field rows carry count ≥ 2^16|
|`rx`|int|Instruction::rx for do_lce_r (0–15; a few rows 16–31 → bad_register); 0 otherwise|
|`in`|object|do_lce_r with rx ≤ 15: `{"R<rx>": hex8}`, the count register; `{}` otherwise|
|`pc`|hex8|Machine::pc: P for a DO; the innermost loop end e for step_end|
|`stack_in`|list of hex6|Machine::pc_stack, bottom first, top last (runner `stk=`)|
|`loops_in`|list of `{"end": hex6, "remaining": hex8}`|Machine::loop_stack, outermost first, innermost last (runner `lstk=`)|
|`slots_in`|int 0/1/2|Machine::pending_slots (always 0 for step_end); pending_target is irrelevant (a DO in a slot is bad_sequence)|

Every state is reachable: the top len(loops_in) entries of stack_in are the
loops' top-of-loop addresses b (the PC stack entries pushed with them), every
loop has 1 ≤ remaining ≤ 0xFFFF and b ≤ end < 2^24, and each inner loop obeys
the §2 nesting rule against its outer loop (b_in − 1 ≥ b_out,
end_in ≤ end_out − 3). Entries below them are random 24-bit call return
addresses.

Outcome:

|key|ok row|error row|
|---|---|---|
|`status`|`"ok"`|`"unsupported"`, `"bad_register"`, `"bad_sequence"` or `"unsupported_state"`|
|`stack_out`|list of hex6, top last|null|
|`loops_out`|list of `{"end","remaining"}`, innermost last|null|
|`next`|`{"pc": hex8, "slots": 0, "target": null}` (the v6 shape; a DO or a loop end never arms slots)|null|

- **do_lce / do_lce_r** (execute() then step()): next.pc = P + 1; the push
  adds `{end: P + s24(imm), remaining: n}` and the PC stack entry P + 1.
- **step_end**: a NOP at pc = innermost end has executed with no slot
  pending. remaining > 1: remaining − 1, next.pc = the top of the PC stack (b).
  remaining = 1: both stacks pop, next.pc = e + 1 (`01000000` when
  e = 0xffffff, as v6). step_end rows are always ok.

### lab.v7kernels.v1 row

`{"kernel","inputs","out","state","steps","max_depth","max_loops","status_out_00000","status_out_7ffff"[,"error"]}`:
lab.v6kernels.v1 with `max_loops` (deepest loop nesting) after `max_depth`.
`max_depth` is the largest PC stack depth and **counts the top-of-loop
entries the DOs push** (no kernel calls): pow_loop 1, two_step 1, nest_acc 2,
mf_loop 1. In a rejected row every key from `out` to `status_out_7ffff` is
null and `error` is `unsupported_number` (a float out of domain) or
`unsupported_state` (an out-of-domain loop count at a DO). Slots: pow_loop
`x, g, n`; two_step `x, a, b`; nest_acc `x, g, c, m`; mf_loop `a, s, k, d`;
outputs `out` (mf_loop `a_out, s_out`), state `{}`. steps: pow_loop 8 + n,
two_step 14, nest_acc 2m + 18, mf_loop 22.

Inputs: pow_loop n ∈ 1..8 and nest_acc m ∈ 1..6 (the kernel domains), or a
count the DO rejects (0, 0x10000, 0x80000000, 0xffffffff, or random
> 0x10000). Counts 9..0xffff are contract-valid but outside the stated kernel
domains and are not drawn. In nest_acc the PASS of x precedes the inner DO,
so a NaN x with m = 0 is unsupported_number.

### Method

- **Primary (v7_exact).** execute_do: imm ≥ 2^24 or DATA ≥ 2^16 →
  unsupported; do_lce_r rx > 15 → bad_register; slots ≠ 0 → bad_sequence;
  then n (DATA or R[rx]) ∉ [1, 0xffff], e = P + s24(imm) ≤ P or ≥ 2^24, 6
  loops, 28 PC stack entries, or (with a loop active) e > e_out − 3,
  P < b_out (= PC stack top) or P > e_out − 3 → unsupported_state; commit
  push. step_end: `remaining > 1` → decrement and pc = stack top, else pop
  both and pc + 1. Kernels from the dataflow, with `passes(n) = range(n)`
  and the same count check at each DO.
- **Second (tests/v7_second.py)**, no code shared with v3..v7_exact: loop
  records `{slot, last, left}` whose top-of-loop address is read from the
  PC stack slot; the DO works on a deep copy; nesting is "P and e both in
  range(top_out, last_out − 3 + 1)"; the end test decrements `left` first and
  loops back while non-zero. Kernels: listings parsed (`LCNTR = n|Rk, DO
  lbl|(PC, n) UNTIL LCE`; other LCNTR/UNTIL forms are parse errors), the end
  label assembled to RELADDR = lbl − P (24 bits) and sign-extended back,
  executed with the v6 listing machinery, a branch while a loop is active is
  unsupported_state (after bad_sequence), the loop test runs after each
  non-branch instruction executed with no slot pending; I7 ∈ {0, 1} × both
  start statuses; both stacks empty at `ok`.
- **Facts checked through the interpreter (`oracle.v7.kernels`):** RELADDR
  fields pow_loop 1, two_step 2, nest_acc outer 5 and inner 1 (executed
  twice), mf_loop 3 (`(PC, 3)`); the pow_loop body runs n times, each mf_loop
  body line 4 times.
- **Agreement (TEST):** every row of ops seeds 21065 and 7 (1024 each) and
  kernels seeds 21065 (1024) and 3 (512) agrees with the second method in
  every outcome key (ops) and in out, state, steps, max_depth, max_loops,
  both statuses and the error class (kernels).
- **Mutations (`oracle.v7.mutation`, TEST), 15, all caught:** body runs
  n + 1 times; n − 1 times; end = P + 1 + rel; inner pop pops the outer
  loop; loop back to the bottom PC stack entry; nesting end limit off by one
  (e_out − 2); nesting top limit off by one (b_out − 1); count 0 accepted;
  32-bit register count accepted; 7 loop levels; 29 PC stack entries;
  e = P accepted; slot check before the field checks; nest_acc max_loops 1;
  mf_loop d not updated.

### Drawing

PRNG SplitMix64(seed XOR 0x5637000000000000).

**ops.** 45 fixed rows (FIXED_OPS, asserted on status, next pc, loops_out,
stack_out) cover every edge below by hand, then round robin over
`do_lce do_lce_r step_end do_lce do_lce_r`. A state: loop depth 0 (5/16),
1–4 (7/16), 5 (2/16), 6 (2/16) (step_end at least 1); a reachable nesting
drawn inside-out (innermost span 0, 1–3 or 4–40; per level a top gap 0–3 and
an end gap 0–3 beyond the required 3; 1/16 with the outermost end at
2^24 − 1 − 0..2); remaining 1 (2/8), 2, 0xffff or uniform; PC stack total 27
(2/16), 28 (1/16) or depth + 0..3, filled with random call entries below.
DO pc/imm with a loop active: in-domain inside the innermost body (8/16),
e = e_in − 3 / e_in − 2, P = b_in / b_in − 1, P = e_in − 3, e = e_in, or
near-random; with no loop: ordinary, rel 0, negative rel, e = 2^24 − 1 /
2^24, imm 0x7fffff / 0x800000 near 2^23, pc near 0 or 2^24. Counts: DATA 0
(1/16), 1 (2/16), 0xffff, 2–16 (4/16), uniform; R[rx] 0, 1, 0xffff,
0x10000, 0xffffffff / 0x80000000, random > 0x10000 (1/16 each), 1–16
(4/16), uniform. Field rows: imm ≥ 2^24, DATA ≥ 2^16, rx 16–31 (1/64 each).
slots_in 1 or 2 with probability 1/32 each. step_end: remaining of the
innermost loop 1 (4/8), 2, 0xffff or 3..0xffff. Duplicate inputs are
redrawn.

**kernels.** 17 fixed rows (FIXED_KERNELS: hand values for out, steps,
max_depth, max_loops, some statuses, and rejections), then round robin.
pow_loop: v6 loop6-style gains, 2^±k toward overflow / tiny, x = +0, invalid,
rejected count (2/16), tie. two_step: y1 = 0, b = +0, overflow, invalid,
x = +0, exact powers of two. nest_acc: 2^±k gains, y ⊕ c = 0, invalid,
rejected m (2/16, a quarter with an invalid x), exact values. mf_loop: d =
j·k (zero in pass j ≤ 4), s ⊕ d = 0, invalid, a toward overflow, exact
values, a = +0.

### Seed 21065 counts (TEST, fixed rows included)

| op | ok | unsupported | bad_register | bad_sequence | unsupported_state |
|---|---|---|---|---|---|
| do_lce | 159 | 13 | 0 | 28 | 237 |
| do_lce_r | 148 | 9 | 6 | 25 | 230 |
| step_end | 214 | 0 | 0 | 0 | 0 |

DO rows outside delay slots and with valid fields: count 0 rejected 26
(DATA) / 24 (register); count 1 ok 17 / 15; 0xffff ok 13 / 19; register
0x10000 rejected 18, > 0x10000 rejected 43. rel 0 rejected 20, rel 1 ok 33,
negative rel rejected 43. e = 2^24 − 1 ok 14, e = 2^24 rejected 23. Depth 0
ok 151, depth 5 ok 36, depth 6 rejected 91. PC stack 27 ok 44, 28 rejected
47. Nesting (other checks passing): e = e_out − 3 ok 52, e_out − 2 rejected
27; P = b_out ok 34, b_out − 1 rejected 13; P = e_out − 3 rejected 34;
same end rejected 36. step_end (last pass, nested): (yes, no) 46, (yes, yes)
57, (no, no) 50, (no, yes) 61.

| kernel | ok | unsupported_number | unsupported_state | detail (ok rows) |
|---|---|---|---|---|
| pow_loop | 170 | 47 | 46 | n = 1..8: 28 18 30 11 25 21 26 11 |
| two_step | 197 | 61 | 0 | steps 14 |
| nest_acc | 177 | 59 | 25 | m = 1..6: 36 33 27 28 22 31 |
| mf_loop | 190 | 69 | 0 | steps 22 |

### Manual confirmations (DOC; same UM and TR files as v0.4)

- **TR p. A-58 (Type 12):** opcode `000 01100 DATA` / RELADDR in 23–0, and
  (p. A-59) `000 01101 UREG`: bits 47–40 00001100 / 00001101, as DOMAIN_V7
  §1. Function: "The loop start address is pushed on the PC stack. The loop
  end address and the LCE termination condition are pushed on the loop
  address stack. … The loop executes until the CURLCNTR reaches zero."
  Examples `LCNTR=100, DO fmax UNTIL LCE;` and `LCNTR=R12, DO (PC,16) UNTIL
  LCE;`. Agree.
- **TR p. A-59:** RELADDR "Specifies the end-of-loop address relative to the
  DO LOOP instruction address. The Assembler also accepts an absolute address
  and converts the absolute address to the equivalent relative address";
  DATA and UREG "a 16-bit value". Agree (e = P + s24(imm); register count
  ≤ 0xffff).
- **UM p. 3-24:** "The PC stack holds return addresses for subroutines,
  interrupt service routines, and top-of-loop addresses for loops"; the
  Program Sequencer pops it at "terminations of loops". Agree (one PC stack
  shared with calls, 28-entry domain).
- **UM pp. 3-25/3-26:** the DO pushes "the address of the last loop
  instruction" and "the top-of-loop address, which is the address of the
  instruction following the DO UNTIL instruction, onto the PC stack"; on a
  false test the next fetch is "from the top-of-loop address stored on the top
  of the PC stack"; on a true test "the next instruction after the end of the
  loop and pops the loop stack and PC stack" (Tables 3-9, 3-10). Agree
  (b = P + 1; exit to e + 1).
- **UM p. 3-27 (General Restrictions):** "Nested loops cannot terminate on the
  same instruction"; "The last three instructions of a loop cannot be a
  branch". The contract's e ≤ e_out − 3 and "no branch while a loop is
  active" are stricter. Agree.
- **UM pp. 3-28/3-29 (Tables 3-11, 3-12) and pp. 3-31/3-32 (Tables 3-13,
  3-14):** one-instruction loops with 3 and 2 iterations execute the body 3
  and 2 times, two-instruction loops with 2 and 1 iterations 2 and 1 times;
  the short-loop handling only adds NOP cycles. Agree (body exactly n times).
- **UM p. 3-21:** a DO inside a delayed branch's slots "does a sequential
  operation after executing the loop and does not jump to the label … the
  loop is restricted inside the delay branch". Agree (bad_sequence).
- **UM p. 3-32:** "The loop address stack is six levels deep"; **UM p. 3-34:**
  "The loop counter stack is six levels deep by 32-bits wide"; **UM
  pp. 3-36/3-37 (Figure 3-3):** with six nested loops the counter stack is
  full and "the processor discards any data written to LCNTR". Agree (6).
- **UM p. 3-35:** "A value of 0 in LCNTR causes a loop to execute 2^32
  times". The exclusion of n = 0 is a boundedness choice: agree.
- **UM pp. 3-33…3-35:** the loop address stack pops "two instructions before
  the end of the last loop iteration"; CURLCNTR is decremented while e − 2
  executes. Not observable in v0.7 (DOMAIN_V7 §3, HV-lcnt): agree.
- **No behavioural disagreement with DOMAIN_V7** (notes in HANDOFF.md).

## Contract v0.8 (D-027): conversions, fixed-point ALU and logic, float ABS/NEG/MIN/MAX, 4 V8 kernels

Binding sources: include/lab/DOMAIN_V8.md (as amended in main e69634b: TRUNC of
−1 < v < 0 excluded, HV-truncneg; scale checked first; and V7/V6/V5/V4/V3.1 through it),
include/lab/contract_v8.hpp, integration/kernels/V8-KERNELS.md, D-027.
Nothing in machine/, decoder/, research/g21k/ or integration/*.py was read.
The v1 to v7 outputs are unchanged; `oracle.v8.repeat` re-pins all thirteen
of their hashes.

### Files

|Path|Purpose|
|---|---|
|v8_exact.py|Primary model: the 22 ops (Fraction values for floats and conversions), `execute` (DOMAIN_V8 §5 order: bad_register, condition, domain; unused fields ignored, §1), the 4 kernels from the V8-KERNELS.md dataflow|
|generate_v8.py|`--seed S --count N --mode ops|kernels` -> lab.v8ops.v1 / lab.v8kernels.v1|
|tests/v8_second.py|Second method: integer-only (unpacked significand/exponent, explicit shifted-out bits for FIX, significand truncation for FLOAT), adder bit formulas for AV/AC, CLIP as a clamp, flag-name sets, decision list for rows; V8-KERNELS.md parser (all v0.8 text forms, decimal immediates, `IF c <compute>`) on the v7 listing machine|
|tests/common_v8.py, tests/test_v8_{ops,kernels,repeat,mutation}.py|CTest `oracle.v8.ops`, `oracle.v8.kernels`, `oracle.v8.repeat`, `oracle.v8.mutation`|

### Canonical outputs (TEST, Python 3.11.15 and 3.12.3, byte-identical)

~~~bash
python3 -I -B oracle/generate_v8.py --seed 21065 --count 1024 --mode ops     | sha256sum
# 3d0cba3e1ea1cc66532f09b51ada00708a3f97d9df0a0e768b570b7593385b6e  (1338 rows: 314 fixed + 1024)
python3 -I -B oracle/generate_v8.py --seed 21065 --count 1024 --mode kernels | sha256sum
# f8a40694660b9eb36d6403e28c16c2e3d72c34debc25cb4ade08db700117b1f2  (1056 rows: 32 fixed + 1024)
~~~

Bytes as v7, with `"mode":"v8-ops"|"v8-kernels"`.

### lab.v8ops.v1 row (exact keys, in this order)

|key|type|meaning|
|---|---|---|
|`op`|string|one of the 22 v0.8 op names (contract_v8.hpp)|
|`cond`|string|`always` (TRUE), `eq`, `ne`, `lt`, `ge`, `le`, `gt`|
|`rn`, `rx`, `ry`|int|Instruction fields. Unused fields are 0 except in 15 rows (1–31), which execute() ignores (DOMAIN_V8 §1, a decoder-only rule); a few rows carry a used field 16–31 (bad_register)|
|`in`|object|`"R<k>"` -> hex8 for every register the op reads (rx, then ry for the two-operand, COMP and `_by` forms), each index once, only indices ≤ 15|
|`status_in`|hex5|status before (DOMAIN_V3 bit order); AC is the carry in of add_ci/sub_ci|
|`status`|string|`ok`, `bad_register`, `unsupported_state`, `unsupported_number` (never `unsupported`)|
|`computed`|bool / null|the condition was true and the op executed|
|`result`|object / null|`{"R<rn>": hex8}`; `{}` for comp_i32 and when not computed|
|`status_out`|hex5 / null|status after; equals status_in when not computed|

On error every key after `status` is null.

### lab.v8kernels.v1 row

Identical to lab.v7kernels.v1. Slots (listing order): cvt_gain `x, g` ->
`out`; clamp_i `x, lo, hi, k` -> `q, c`; carry64 `a, b, lo, hi` -> `d`,
state `{lo, hi}` (the new words); rect_lim `x, lim, s` -> `y, q, f`. steps
11, 16, 14, 17 (straight line); max_depth = max_loops = 0. A rejected row has
`error` = `unsupported_number` (no kernel has another rejection).

### Method

- **Primary (v8_exact).** Fixed adds: r = (x + (y or ¬y) + cin) mod 2^32
  with cin = 1 (sub), AC (add_ci, sub_ci); AC = bit 32; AV = the exact signed
  value sx ± sy (+ c − 1) outside int32; aos |= av. Float ops on
  `v3.value_n0` (N0). FIX/TRUNC: v = value(x)·2^s as a Fraction, domain
  v = 0 or 2^-126 ≤ |v| < 2^31, and for TRUNC also not −1 < v < 0
  (HV-truncneg); RNE (floor plus a tie test) or `math.trunc`. FLOAT: x = 0 → +0; else v = sx·2^s, 2^-126 ≤ |v| < 2^128,
  `rz32` = floor of |v|/2^(E−23). Scale s = sy in [−128, 127] (checked first).
  `execute` order: unused fields ignored; used field > 15 →
  bad_register; `v6.cond_true` (unsupported_state for LT/GE/LE/GT with
  az ∧ an or ¬af ∧ av); false → no change; then the op. Kernels from the
  dataflow; carry64 asserts d = old hi and R4 = old lo.
- **Second (tests/v8_second.py)**, no code shared with v3..v8_exact: integers
  only (no Fraction); AV from sign bits (same-sign addends, different result
  sign), AC from the 33-bit sum; FIX rounds from the shifted-out remainder
  (half and odd test); TRUNC rejects a negative v with floor(log2 |v|) < 0; FLOAT keeps the 24 leading significand bits; the row
  evaluator is a decision list on a copy of the flag set; listings parsed and
  executed instruction by instruction with I7 ∈ {0, 1} and both start
  statuses (the v4..v7 listing machine).
- **Agreement (TEST):** every row of ops seeds 21065 and 7 (1024 each) and
  kernels seeds 21065 (1024) and 3 (512).
- **Mutations (`oracle.v8.mutation`, TEST), 27, all caught** by the second
  method and changing or breaking the generator: FLOAT RN instead of RZ; FIX
  ties up; FIX ties to odd; TRUNC toward −∞; sub AC as borrow; sub_ci carry
  inverted; add_ci ignores the carry; sub AV from the add formula; aos not
  sticky; FIX af = 0; FLOAT af = 0; FIX accepts −2^31; FIX without the 2^-126
  bound; TRUNC accepts −1 < v < 0; scale bound 128; FLOAT lower bound 2^-127; FLOAT upper bound
  inclusive; CLIP accepts −2^31; COMP unsigned; MIN unsigned; ABS clears AS;
  NEG accepts +0; float MIN picks the larger; false condition checks the
  domain; nonzero unused field rejected; rect_lim without the IF GT PASS; cvt_gain
  scale −32.

### Drawing

PRNG SplitMix64(seed XOR 0x5638000000000000).

**ops.** 309 fixed rows (FIXED_OPS, asserted on status, result and
status_out): 182 hand rows (every edge listed in DOMAIN_V8 §6: both c for
add_ci/sub_ci, AV/AC edges, signed COMP/MIN/MAX, CLIP cases and −2^31, ABS/
NEG/MIN/MAX incl. +0 and invalid operands, FIX/TRUNC ties ±0.5, ±1.5,
±2.5, 3.5, −3.5, TRUNC −0.5 / −0.75 BY 0 / −2^-126 BY 125 rejected,
TRUNC −1.0 → −1, FIX −0.5 → 0 and −0.75 → −1, ±2^31 and 2^31 − 2^7, 2^-126 bounds, s = −128/127/128/
−129/−2^31, FLOAT 0x01000003 → 0x4b800001, 0x7fffffff → 0x4effffff, ±2^128
and 2^-126 bounds; condition true/false/no domain check, unsupported_state
after av = 1, az ∧ an; field and register order) plus 132 mechanical rows
(per op: condition true, condition false, GT after av = 1, bad_register on
each used field, each nonzero unused field (ignored: ok as the true condition)). Then round robin over the 22 ops
plus the 6 conversions and 3 adders again. Integers: specials 3/16, small
±300 4/16, random bit length 5/16, uniform 4/16; pairs y = x, −x, ¬x, CLIP
with −2^31 or |x| = |y|. Floats: +0 1/16 (NEG 1/8), invalid 3/64, normal
with exponent −10..10 or −126..127. FIX/TRUNC: scale edges 2/16, −40..40,
or −128..127; v exponent −2..30 mostly, 31..33, −130..−122, −40..−3, ties
(n + 1/2), ±2^31 and 2^31 − 2^7 edges, invalid / +0. FLOAT: 0, specials,
25–32-bit magnitudes (7/16), 1–31 bits; scales near lead 127/128 and
−126/−127, edges, uniform. Condition `always` 10/16; status 00000 / 7ffff
1/4 each, av ∧ ¬af 1/8, random. Nonzero unused field 1/64 (ignored), register rows 1/64.
Duplicate inputs are redrawn.

**kernels.** 32 fixed rows (FIXED_KERNELS: hand values for out, state and
some statuses, and rejections), then round robin. cvt_gain: 1.31 x with
random bit length, |g| < 1, |g| ≥ 1 (FIX rejects), +0 / invalid g, ±1,
tiny products, x = 0, ties. clamp_i: lo ≤ hi mostly, k / hi / x = lo =
−2^31, k = ±x, k = 0. carry64: carry out of lo, hi overflow, lo + a = 2^32.
rect_lim: lim > 0, x in ±2^±10, invalid or +0 x / lim, negative lim,
s 25..40, tiny s or scale edges, |x| = lim, small values.

### Seed 21065 counts (TEST, fixed rows included)

| op | ok computed | ok not computed | unsupported | bad_register | unsupported_state | unsupported_number |
|---|---|---|---|---|---|---|
| sub_i32 | 65 | 9 | 0 | 5 | 4 | 0 |
| add_ci_i32 | 47 | 9 | 0 | 4 | 19 | 0 |
| sub_ci_i32 | 60 | 5 | 0 | 3 | 12 | 0 |
| comp_i32 | 37 | 1 | 0 | 4 | 4 | 0 |
| pass_i32 | 32 | 3 | 0 | 3 | 7 | 0 |
| and_i32 | 24 | 5 | 0 | 4 | 8 | 0 |
| or_i32 | 24 | 2 | 0 | 6 | 9 | 0 |
| xor_i32 | 28 | 5 | 0 | 3 | 5 | 0 |
| not_i32 | 28 | 6 | 0 | 3 | 5 | 0 |
| min_i32 | 25 | 4 | 0 | 3 | 9 | 0 |
| max_i32 | 29 | 6 | 0 | 3 | 3 | 0 |
| clip_i32 | 32 | 5 | 0 | 4 | 7 | 4 |
| abs_f32 | 31 | 2 | 0 | 4 | 8 | 5 |
| neg_f32 | 27 | 5 | 0 | 3 | 4 | 6 |
| min_f32 | 18 | 8 | 0 | 3 | 9 | 6 |
| max_f32 | 24 | 4 | 0 | 4 | 7 | 5 |
| fix_f32 | 66 | 10 | 0 | 3 | 6 | 8 |
| trunc_f32 | 49 | 9 | 0 | 4 | 7 | 13 |
| fix_by_f32 | 47 | 7 | 0 | 4 | 8 | 22 |
| trunc_by_f32 | 38 | 12 | 0 | 4 | 9 | 23 |
| float_i32 | 56 | 14 | 0 | 5 | 10 | 0 |
| float_by_i32 | 38 | 9 | 0 | 5 | 10 | 27 |
| total | 825 | 140 | 0 | 84 | 170 | 119 |

Computed rows: ties fix 15, trunc 9, fix_by 6, trunc_by 7 (FIX results all
even); |v| in [2^30, 2^31) 4/5/4/5; FLOAT operands > 24 bits 37 (30
inexact) and 21 (15 inexact) for float_i32 / float_by_i32; carry in 0 / 1:
add_ci 20 / 27, sub_ci 35 / 25; AV = 1: sub 7, add_ci 5, sub_ci 3.
TRUNC rejected for −1 < v < 0: 8 rows.

| kernel | ok | unsupported_number | detail |
|---|---|---|---|
| cvt_gain | 223 | 43 | out = 0 in 35 |
| clamp_i | 215 | 47 | |
| carry64 | 260 | 0 | every input in domain; aos set 52, carry out of lo 150 |
| rect_lim | 157 | 111 | IF GT taken 42, not taken 115; 41 rejections are TRUNC of −1 < v < 0 |

### Manual confirmations (DOC; same UM and TR files as v0.4)

- **TR Table B-1 (pp. B-3/B-4), Table B-2 (pp. B-4/B-5):** opcodes
  `Rn = Rx – Ry 0000 0010`, `+ CI 0000 0101`, `– Ry + CI – 1 0000 0110`,
  `COMP(Rx, Ry) 0000 1010`, `PASS Rx 0010 0001`, `AND/OR/XOR 0100 0000/0001/0010`,
  `NOT 0100 0011`, `MIN/MAX/CLIP 0110 0001/0010/0011`; `Fn = –Fx 1010 0010`,
  `ABS Fx 1011 0000`, `FIX BY 1101 1001`, `FIX 1100 1001`, `TRUNC BY 1101 1101`,
  `TRUNC 1100 1101`, `FLOAT BY 1101 1010`, `FLOAT 1100 1010`, and (left to
  the decoder lane by DOMAIN_V8) `Fn = MIN(Fx, Fy) 1110 0001`,
  `FN = MAX(Fx, Fy) 1110 0010`. Agree with DOMAIN_V8 §1.
- **TR pp. B-7, B-8, B-9 (subtract, add with carry, subtract with borrow):**
  "AV Set if the XOR of the carries of the two most significant adder stages
  is 1"; "AC Set if the carry from the most significant adder stage is 1";
  "AS Cleared"; B-9: "Subtracts with borrow (AC −1 from ASTAT)". Agree (the
  ¬y + cin reading, HV-sub).
- **TR p. B-11 (COMP):** "Sets the AZ flag if the two operands are equal,
  and the AN flag if the operand in register Rx is smaller"; AV, AC, AS
  cleared. Agree (signed; CACC not modelled).
- **TR pp. B-18…B-25 (PASS, AND, OR, XOR, NOT, MIN, MAX, CLIP):** AZ "output
  is all 0s", AN "most significant output bit is 1", AV/AC/AS cleared; CLIP
  "Returns the fixed-point operand in Rx if the absolute value of the operand
  in Rx is less than the absolute value of the fixed-point operand in Ry.
  Otherwise, returns |Ry| if Rx is positive, and –|Ry| if Rx is negative."
  Agree.
- **UM p. 2-18:** "The ALU clears AC for fixed-point logic, PASS, MIN, MAX,
  COMP, ABS, and CLIP operations. The ALU reads the AC flag in fixed-point
  addition with carry operations and in fixed-point subtraction with carry";
  **UM p. 2-19:** AS only for "ABS operations and the MANT operation"; AF
  "set if the last operation was a floating-point operation". Agree.
- **TR p. B-32 (`Fn = –Fx`):** "Complements the sign bit"; AZ ±Zero, AN
  "result is negative", AV/AC/AS cleared. **TR p. B-33 (ABS):** sign bit to 0;
  AZ "+Zero", AN cleared, AS "Set if the input operand is negative".
  **TR pp. B-47/B-48 (MIN/MAX):** smaller / larger; AZ ±Zero, AN negative,
  AS cleared. Agree (no rounding; ±0 mixtures are outside N0).
- **TR p. B-39 (FIX/TRUNC):** "If the TRUNC bit=0, the FIX operation rounds
  the mantissa towards the nearest integer. The TRUNC operation always
  truncates toward 0"; "the fixed-point twos-complement integer in Ry is
  added to the exponent … The result … is right-justified (32.0 format)".
  **TR p. B-40:** AZ "fixed-point result is Zero", AN "negative", AV "if the
  floating-point exponent + scale bias is >157 (127 + 31 – 1)", AU "if the
  pre-rounded result is a denormal", AC/AS cleared; AF not listed. **UM
  p. 2-8:** halfway rounds "to the number that has an LSB equal to 0". Agree
  (|v| < 2^31, ties to even, af = 1 as the HV-cvtaf reading).
- **TR p. B-41 (FLOAT):** "Rounding is to nearest (IEEE) or by truncation …
  to a 40-bit boundary, regardless of the values of the rounding boundary
  bits"; AZ only for denormal/zero, AV "unbiased exponent >127". **UM
  p. 2-15:** "In fixed-point to floating-point conversion, the rounding
  boundary is always forty bits, even if RND32=1"; RND32=1: the ALU "flushes
  the eight LSBs of each input operand to 0s". **UM p. 2-5:** RND32=0 format
  "eight bits of exponent and thirty-two bits of mantissa". **UM p. 2-7:**
  units read 32-bit operands "ignoring the eight LSBs". **UM p. 2-33:** the
  multiplier under RND32=1 "flushes the eight LSBs of each input operand".
  **UM pp. 1-13, 5-11:** 32-bit data "is aligned to the upper 32 bits of
  the DM Data bus". Agree (exact 40-bit value, consumers see RZ32).
- **TR p. B-39** "negative underflows that are rounded by truncation return
  –1 (0xFF FFFF FF00)": reported as a possible disagreement; DOMAIN_V8 now
  excludes TRUNC of −1 < v < 0 (e69634b, HV-truncneg), implemented here.

## A8 (LLVM sharc-kc) kernels: C-semantics rows `lab.a8kernels.v1`

The schema, the outcome classes (`ok`, `ok_or_rejected`, `rejected`), the C-semantics choices and the drawing are
in [A8-KERNELS-SCHEMA.md](A8-KERNELS-SCHEMA.md). The files are `a8/<kernel>.tsv` (14) and `a8/MANIFEST.sha256`,
written by `generate_a8.py --seed 21065 --count 150 --out oracle/a8`. The primary is `a8_exact.py`
(Fractions through v3_exact/v8_exact). The second is `tests/a8_second.py` (integers only, with no oracle
imports). The CTests are `oracle.a8.rows`, `oracle.a8.second` and `oracle.a8.mutation`.

## Contract v0.12 (D-039): lifted domains L1-L10, unknown flags (`lab.v12ops.v1`)

Binding semantics: include/lab/DOMAIN_V12.md and include/lab/contract_v12.hpp at 7b06b53 (D-039 plus the
coordinator rulings O12-1, O12-2, A12-1, A12-3…A12-6 and D12-1). No file under machine/ was read. From
integration/ only the two observed T3 tables were read, as OBS data. One attempt to read the T3 probe
listings was refused by the session's permission check, and they were not read (see "T3 replays").

### Files

| Path | Purpose |
|---|---|
| v12_exact.py | Primary model: the v11_exact state plus `unknown` (22-bit mask, Status order), conditions over the unknown az/an/af/av, the flag-group merge, L1-L10 |
| generate_v12.py | `python3 -I -B oracle/generate_v12.py --seed S --count N` -> lab.v12ops.v1 on stdout |
| v12/ops.json | The committed seed-21065 count-1024 output (checked byte-identical by oracle.v12.repeat) |
| tests/v12_second.py | Second method: integer formulas for L1-L10 (big-int shifts, bit loops for ROT and the field ops, (sign, significand, exponent) integers for FIX/TRUNC and zero sums, B + (I − B + M) mod L), v11_exact for every v0.11 case, brute force over the unknown input flags |
| tests/test_v12_{exact,repeat,coverage,v11,studio}.py | CTest `oracle.v12.exact`, `.repeat`, `.coverage`, `.v11`, `.studio` |

### Canonical output (TEST, Python 3.11.15 and 3.12.3, byte-identical)

~~~bash
python3 -I -B oracle/generate_v12.py --seed 21065 --count 1024 | sha256sum
# 59942e27738edc6dfeea91e0e8d7f21e98aad53a812cc5262c53b50ddb46aa17  (6497 rows)
~~~

### Row (keys in this order)

`tag source op cond rn rx ry ra rs rxa rya ireg mreg imm dag mode1 in dag_in dm_in regions status_in status
computed result dag_out dm_out status_out`: lab.v11ops.v1 (oracle/V11-SCHEMA.md) with two additions.

- `unknown`: `in` ends with `"unknown": [names]` (the unknown input flags); the `result` of an ok row ends
  with `"unknown": [names]` (after the instruction; for a false condition, the input list). Names are Status
  field names in Status order (az av an ac as ai af mn mv mu mi aus avs aos ais mos mvs mus mis sv sz ss),
  always present, possibly empty. Error rows are as before (`result` null). Status words are canonical,
  except the `rule:A12-1` rows and two hand rows, which test non-canonical input.
- `source`: null, or for a T3 replay row `{"table", "module", "tag", "outputs"}`. `outputs` maps observed
  output columns to what the row gives: `"R5"` is the r field of R5; `"I1-B1"` is I1 after the row minus B1.

### Sections (tag)

1. `hand` (64): rows with an asserted expectation, at least one per L-case, per "not lifted" item, per
   unknown rule and per ruling.
2. Seed-independent coverage (MODE1 0x00000000 and 0x00010000; DAG rows 0x00000000 and 0x000014FC):
   - `rule:O12-1` (38): add_ci_i32 / sub_ci_i32 with ac unknown under true, false and
     unknown-dependent conditions, and with ac known. `rule:A12-1` (8): non-canonical input, also with a
     required-0 MODE1 bit, a bad register and a false condition, on ALU, load_imm and DAG ops.
   - `L<k>:inside` (v0.11 accepts), `L<k>:lifted` (v0.11 rejects, v0.12 accepts), `L<k>:notlifted` (both
     reject with the same error), `L<k>:rnd32_1` (rejected under RND32 = 1, accepted with RND32 = 0). The
     side is computed from the outcomes and checked again by oracle.v12.coverage. Values per case:
     - L1: counts 0, 1, ±31, ±32, ±33, ±40, 63, −64, 0x100, 0x101, 0x1FF, 0xFFFFFF00, 2³¹ − 1, −2³¹, ±255;
       `_i` counts ±32, 127, −128 (not lifted).
     - L2: p = 0, 5, 31, 32, 127, 128, −1, −32, 0x100, 0x101, 2³¹ − 1, −2³¹; btst and the `_i` bit ops
       outside 0…127 (not lifted).
     - L3: 23 specs (len6 = 0, 1, 31, 32, 33, 40, 63; bit6 + len6 = 32, 33 and more; bit6 ≥ 32;
       y[31:12] ≠ 0) on 4 words; `_i` fields out of range (not lifted).
     - L4: FIX/TRUNC (and BY) at 2³¹ − 1, 2³¹ − ½, ±2³¹, −(2³¹ − ½), ±(2³¹ + 1), 2³², with STKY clear,
       avs set, and all other STKY bits set.
     - L5: TRUNC (and BY) of −1, −1 ± 2⁻³¹, −(1 − 2⁻²⁴), −½, −¼, −¾, −2⁻¹²⁶, and −2⁻¹²⁷ (tiny: not lifted).
     - L6: x + (−x) and x − x for 9 pairs, nonzero results next to zero, tiny nonzero sums, −0 and
       non-N0₄₀ operands, all four multifunction ALU parts with and without the product discarded.
     - L7: +0 × negative in both orders, the multifunction product written and discarded, −0 operands.
     - L8: three overflowing products (rn = ra; rn = rs for mf_mul_addsub) with various MUL STKY bits; the
       largest finite product (inside); tiny and Inf products discarded, an overflow with an ALU
       rejection, an overflow kept (not lifted).
     - L9: L = 4 with M = 3, 4, −3, −4, 5; L = 1 and 8; L = 2³¹ − 1 with M = L; I7.
     - L10: L = 0 (inside); L = 4 with d = +1, −1, +3, −3, ±4; L = 1, 8, 32, 33, 40; I outside; I7.
   - `unk:*` (251): unknown flags produced (sv an av ai avs ais mn mv mu mi mvs mus mis), absorbed by a later
     known write (12 writers over 6 unknown sets, one of them all 22 flags), carried by ops that write no
     flag, unchanged by errors, sticky flags already 1 / 0 / unknown, known 0 and known 1 contributions,
     and produce-then-absorb chains (`unk:chain:n:j`: the input of row j is the outcome of row j − 1).
   - `cond:<cond>:<flags>:<same|differ|fixed>` (344): every condition with each of az, an, af, av unknown
     alone over the 8 assignments of the other three, and pairs and all four over half of them, on 6 probe
     ops. `same`: one supported outcome (row ok); `differ`: unsupported_state. `cond:<cond>:unread:same`:
     unknown flags that no condition reads.
3. `obs:t3` (238), `obs:t3r2` (105): the T3 replays (below).
4. `v11:<v0.11 tag>` (3161): the regression slice, every row of the pinned v0.11 output (seed 21065, count
   1024, sha256 fa628380…7b35) that v0.11 does not reject with unsupported_number or unsupported_state,
   inputs unchanged and `unknown` empty; the generator asserts the v0.11 outcome.
5. `draw`: `count` rows from SplitMix64(seed ^ 0x5631320000000000), the G1 PRNG of generate.py on a "V12"
   stream. Kinds go round robin over shift, bit, field, fix, trunc, sum, mul0, prec, dag3, dag4, v11 (a
   v0.11 draw_row, then an unknown set) and cond.
   - All kinds except `cond` pick MODE1 from {0, 0, 0x00010000, 0x000014FC, 0x00001800}, a condition
     (always with probability 2/3), a status (0, all set, or uniform) and, half the time, an unknown set
     (each of az an af av sv mn mv mu mi avs mvs mus mis aos ac with probability 1/5). The status bits of
     the unknown flags are cleared, so drawn inputs are canonical.
   - `cond` draws a condition other than always, each condition flag unknown with probability 1/3, a
     uniform status and one of the 6 probe ops.
   - A draw that repeats an earlier row's inputs is drawn again. A shorter count gives a prefix; count 0
     gives sections 1-4 for any seed.

### Semantics as implemented (v12_exact.py)

- **Order:** MODE1 required-0 bits; then non-canonical input → unsupported_state (A12-1); then the family's
  v0.11 order: field checks, bad_register, the condition, the carry-in rule (O12-1), the numeric domain
  with L1-L10 at the place of the old exclusions, memory.
- **Conditions:** every assignment of the unknown az/an/af/av is evaluated with the DOMAIN_V3 rules,
  including their unsupported_state cases. Anything but one common supported outcome is unsupported_state.
- **Flag writes:** each family writes a fixed group with known values: float and fixed ALU ops ALU ASTAT;
  mul_f32 and mul_ssfr MUL ASTAT; multifunction both (addsub_f32 ALU only); the shifter sv sz ss; memory ops
  and MODE1 stores none. A known write clears unknown. Flags outside the group keep value and unknown bit,
  through false conditions and errors too.
- **Sticky flags (O12-2):** new = old OR contribution on known values. A known 1 gives a known 1, a known 0
  changes nothing, an unknown contribution keeps a known 1 and otherwise gives unknown.
- **L-cases:** DOMAIN_V12 §3 as written. Named points:
  - L3: SE extends from bit w − 1 only when the field is not clipped (k = w, w < 32), so FEXT 28:8 (SE) of
    a5c3f00f is 0000000a. sv is unknown whenever y is outside the V10 domain, y[31:12] ≠ 0 included (A12-6).
  - L4: the domain is v = 0 or 2⁻¹²⁶ ≤ |v| ≤ 2³¹; R = ±2³¹ gives an, av unknown (an = 1 for −2³¹), ai
    unknown, avs and ais unknown unless already 1, az = ac = as = 0, af = 1 (D12-1).
  - L5: the 2⁻¹²⁶ lower bound stays (A12-5).
  - L6 dual forms (A12-4): every ALU flag is ORed over the sum and the difference, so −1 ± −1 gives −2 and
    +0 with az = an = 1.
  - L8: the product is discarded only when rule 4 (overflow) alone rejects it; a discarded −0 is L7.
  - L9/L10: the v0.9 check order (I7, L ≤ 2³¹ − 1, B + L ≤ 2³², B ≤ I < B + L, then |M| < L, or M = L for
    Type 3 only; Type 4 M = L stays unsupported_state, A12-3).

### Readings and rulings

- **R12-1 (schema):** `unknown` is the last key of the `in` and `result` maps and is always present;
  `source` is an added top-level key. Error rows carry no output unknown list.
- **R12-2 (modes):** L4/L5 hold under RND32 = 1 too, L6-L8 only at RND32 = 0. Confirmed by DOMAIN_V12 §2
  "Modes" (7b06b53). Value evidence is OBS at RND32 = 0 only.
- **R12-3 (dual forms):** first read as "az ORed"; superseded by ruling A12-4 (all flags ORed). The rows
  were re-checked: an = sign(sum) ∨ sign(difference) was already implemented, and the hand row −1 ± −1
  now pins az = an = 1.
- **R12-4 (carried flags):** confirmed by DOMAIN_V12 §1 "Carried flags".
- **R12-5 (T3 replays):** the probe dataflow is inferred from the observed words, not read (below).
- **Former open points, now ruled and covered:** O12-1 (carry op with ac unknown → unsupported_state,
  rows `rule:O12-1`), O12-2 (sticky OR on known values, rows `unk:sticky_known1`, hand rows), A12-1
  (non-canonical input, rows `rule:A12-1`).
- **Coverage note (§4, conditions):** some (condition, flag) pairs have only one possible outcome (EQ/NE
  with only an, af or av unknown never differ; EQ/NE with az, LT/GE with an, LE/GT with az or an always
  differ). Every possible outcome is covered, and oracle.v12.coverage derives the possible set from the
  DOMAIN_V3 condition table (v6_exact).

### T3 replays (OBS inputs, R12-5)

- Inputs are the measured words of `integration/studio_kit/observed/t3-20261228-224105.tsv` and
  `t3r2-20261229-094758.tsv`, copied into generate_v12.T3_IN. oracle.v12.studio re-reads both tables,
  checks the inputs, and checks every replayed output against both halves (I7 = 0 and 1). MODE1 is the
  card's 0x000014FC (RND32 = 0), status 0, unknown empty.
- **The probe dataflow was inferred, not read.** It comes from the observed words and HARDWARE-VALIDATION.md
  ("T3 round 1", "T3 round 2"). It reproduces all 361 replayed outputs exactly; that is TEST evidence for
  the inference, not a reading of the listings:
  - t3_shift (x, y, z): LSHIFT, ASHIFT, ROT x BY y; z OR LSHIFT, z OR ASHIFT.
  - t3_bit (x, p): BSET, BCLR, BTGL x BY p.
  - t3_fd (x, y, z): FDEP, FDEP (SE), FEXT, FEXT (SE) x BY y; z OR FDEP, z OR FDEP (SE).
  - t3_fix (a, b), both rounds: F = FLOAT a; FIX(F + b), TRUNC(F + b), F + b, F × b, FIX F, F (stored
    words are the r field).
  - t3_fadd (a, b): s = a + b; s − a; p = a × b; p − a.
  - t3_prec (f0, f4, f8, f12): `F8 = F0 * F4, F8 = F8 + F12`.
  - t3_dagc (off, M, L): `R = DM(I1, M1)` from I1 = B + off with L1 = L; out1 = I1' − B, out2 = the word
    read. B is not in the table; the rows use B = 0xC200 with marker words 0x64 + k at B + k. out3-out6
    (premodify and the L write, v0.11 forms) are not replayed.
  - t3_dagi (off, -, L): `R = DM(I1, d)` for d = +1, −1, +3, each from I1 = B + off.
  - t3_flow (control flow) has no ops row.
- t3r2 t3_fix prod_pos_m0 (b = 80000000, i.e. −0) is not lifted: its F + b and F × b rows are
  unsupported_number (the card gives 5 and 80000000), and the FIX/TRUNC rows reading F + b are not
  generated.

### Tests

- oracle.v12.exact: keys, widths, canonical form, hand rows, every row equal to the second method, false
  conditions, lifted rows need the formulas, the rulings.
- oracle.v12.repeat: pinned hash and row count, committed v12/ops.json, python3.11 / 3.12, prefix, seeds,
  the v0.11 hash unchanged, bad arguments.
- oracle.v12.coverage: classes against v11_exact, both sides per op and at the bound, the not-lifted list
  item by item, unknown produced / absorbed / carried / sticky already 1, conditions, counts.
- oracle.v12.v11: the regression slice equals the v0.11 output and v11_exact; §5 for the v0.11 output of
  seed 7 and for every v0.12 row with unknown empty.
- oracle.v12.studio: T3 inputs, 361 outputs on both halves, the not-lifted replay rows, lifted forms
  exercised.

## Contract v0.13 (D-042): flag rules F1-F11, MODIFY, conditional moves, IF cond JUMP with a compute, DO UNTIL (`lab.v13ops.v1`)

Binding semantics: include/lab/DOMAIN_V13.md (with rulings A13-1…A13-6 and row F2i, 75ae906) and
include/lab/contract_v13.hpp. No file under
machine/ was read. From integration/ only the observed table t3r3-20261229-142157.tsv (data), the T3 round 3
probe sources integration/studio_kit/t3r3/*.s and t3r3_model.py (for the probe bodies) were read.

### Files

| Path | Purpose |
|---|---|
| v13_exact.py | Primary model: v12_exact plus F1-F11 (sv per F1-F7, FIX/TRUNC ±2³¹, −0 product, discarded overflow), `modify`, conditional dm_load_post / dm_store_post, and a program model (`step`, `run`: pm, pc, slots, PC stack, loop stack with `term`/`ending`; jump_pc6, do_lce, do_lce_r, do_until, nop and every single-instruction op) |
| generate_v13.py | `python3 -I -B oracle/generate_v13.py --seed S --count N` -> lab.v13ops.v1 on stdout |
| v13/ops.json | The committed seed-21065 count-1024 output (checked byte-identical by oracle.v13.repeat) |
| tests/v13_second.py | Second method: the v0.12 second method on a concrete status plus concrete F formulas (ashift sv from the redundant sign bits, field sv from the set of field bit positions, btst bit by bit, FIX ±2³¹ and products from signs), MODIFY as B + (I − B + M) mod L, brute force over the unknown flags; a separate program interpreter whose loop frames keep the e − 2 test outcome as a snapshot |
| tests/test_v13_{exact,second,repeat,coverage,equivalence,studio}.py | CTest `oracle.v13.*` |

### Canonical output (TEST, Python 3.11.15 and 3.12.3, byte-identical)

~~~bash
python3 -I -B oracle/generate_v13.py --seed 21065 --count 1024 | sha256sum
# f4d9add1486376b5e89a9499ce9547e5a767063afd5ff522964b3cc5a0c3e302  (12336 rows, 623 programs)
~~~

### Format

`{"schema": "lab.v13ops.v1", "mode": "v13-ops", "rows": [...], "programs": [...]}`.

- **rows:** exactly the lab.v12ops.v1 row (keys, order, encodings; ORACLE.md "Contract v0.12"). New: op
  `modify` (`ireg`, `mreg`; `in` holds only `unknown`; `dag_in` I/M/L/B; `dag_out` the four registers with
  I updated) and `cond` ≠ always on dm_load_post / dm_store_post. A false condition gives `computed` false,
  `dag_out` = `dm_out` = {}.
- **programs:** keys `tag source pm state_in stop_pc max_steps status steps pc state_out`.
  - `pm`: `[[addr6, word], ...]` in address order; a word is a logical Instruction with every field
    `op cond rn rx ry ra rs rxa rya ireg mreg imm dag cop else delayed count` (`imm`, `count` 8 hex digits,
    `cop` an op name or `nop`, `else`/`delayed` booleans). Decoding is not involved.
  - `state_in` / `state_out`: the full Machine except pm: `r` (16 × hex8), `x` (16 × hex2), `mode1`,
    `dag` (I0-I7, M0-M7, L0-L7, B0-B7), `status` (hex6), `unknown` (names), `pc` (hex6), `slots`, `target`
    (hex6, pending_target), `dm`, `regions`, `pc_stack` (hex6, top last), `loop_stack` (innermost last;
    `end` hex6, `remaining` hex8, `term` cond name, `always` for a counter loop, `ending` boolean).
  - The outcome is DOMAIN_V2 run(m, stop_pc, max_steps): `status` (ok, step_limit or the error of the
    failing step), `steps`, `pc`, and `state_out` (after the last successful step). Single-step rows use
    `stop_pc` = ffffff and `max_steps` = 1, so they end `step_limit` after one step or with the error.

### Sections

Rows (tag): `hand` (61, asserted, including the I after MODIFY / postmodify and one row per A13-1, A13-2, A13-6); F rules `F<k>:<side>`; not
changed `nc:*`; `B2:<case>`; `B3:<cond>:<true|false|unknown|unsupported>[:<DAG case>]`; `obs:t3r3` (the
round 3 flag probes as chained rows); `v12:<tag>` (every lab.v12ops.v1 row of oracle/v12/ops.json under
v0.13, all 6497); `draw` (count rows, SplitMix64 of
seed ^ 0x5631330000000000, round robin over shift, bit, field, fix, mul0, prec, modify, cmove).

- F1 ashift_r: 11 words × 22 counts (n = 1…256, 2³¹ − 1, 0, −1…−2³¹) under MODE1 0 and 0x14FC:
  `F1:sv1`, `F1:sv0` (n > 0 without overflow), `F1:nle0`. F2 or_ashift_r: `F2:unknown` (n > 0),
  `F2:nle0` (−31 ≤ n ≤ 0, sv 0), `F2:le_m32` (n ≤ −32, unknown; A13-1). F2i (A13-2) ashift_i / or_ashift_i:
  `F2i:pos` (unknown), `F2i:nle0` (0). F3 lshift_r / or_lshift_r: `F3:pos`, `F3:nle0`, `:big` for |n| ≥ 32 (x = 0 included).
- F4 bclr/bset/btgl and F5 btst_r: p = 0, 1, 5, 31, 32, 33, 63, 64, 127, 128, 255, 256, 2³¹ − 1, −1, −2,
  −31, −32, −33, −128, −2³¹ on 4 words: `F4:in`/`out`, `F5:inside`/`lifted`.
- F6 (fdep, fdep_se, or_fdep, fext, fext_se) and F7 (or_fdep_se): 30 specs including len6 = 0 with bit6
  = 0, 4, 31, 32, 33, 40, 63 and y[31:12] ≠ 0: `F6:len_ge1`, `F6:len0_le32`, `F6:len0_gt32` (unknown),
  `F7:inside`, `F7:unknown`.
- F8: FIX/TRUNC of 2³¹ − ½, ±2³¹, −(2³¹ − ½) and neighbours, with avs/ais 0, 1 and unknown, under three
  MODE1 values; the side (`F8:pos`/`neg`/`inside`) is taken from the result word. BY forms: `F8`.
- F9: −0 products (mul_f32, multifunction written and discarded), `F9:rnd32_1` still rejected.
- F10: positive and negative discarded overflowing products with MUL STKY 0, 1, unknown; `F10:neg:q13_2`
  (ruling Q13-2: negative product with mus/mis known 0 or mixed; the v0.12 L8 rule, a known 0 becomes
  unknown); `F10:rnd32_1`.
- F11: 5 + (−5), −5 + 5, the dual-form zero difference (OBS) and other zero sums (HYP).
- nc: the other `_i` forms (lshift_i, or_lshift_i, rot_i keep V10), rot, FIX above 2³¹, −0 operands, RND32 = 1 L6-L8,
  the overflowing product written, M = −L, I7 postmodify.
- B2 MODIFY: linear (also mod 2³²), wrap up, wrap down, inside, M = L, M = −L, |M| > L, I outside, L too
  large, B + L > 2³², I7, bad registers, MODE1 required-0 bit, non-canonical input.
- B3: both ops × six conditions × 16 status/unknown states (true, false, unknown-dependent, the D-020
  unsupported cases), L = 0 and L ≠ 0; false conditions with a failing DAG check (I outside, M = −L,
  |M| > L, bad address, I7: ok, nothing done); true ones fail; bad_register before the condition.

Programs (tag): `obs:t3r3` (26: t3_par, t3_modw, t3_cmov, t3_dot, t3_dote1, t3_dot4), `B4:*` (427), `B1:*`
(136), `A13-*` (34, one group per ruling):

- `A13-3:short_body` (imm 0, −1, −2²³, 1, 2: e ≤ P and e < P + 3, bad_sequence), `:before_loop_stack`,
  `:before_pc_stack`, `:before_nesting` (bad_sequence wins over those limits), `:end_range` (e ≥ 2²⁴ as V7).
- `A13-4:<error>`: an instruction at e − 2 that is bad_register / unsupported_number / unsupported, with az
  unknown (unsupported_state at the test) and known (the instruction's own error).
- `A13-5:counter_ending`, `:until_remaining`, `:until_remaining_ending` (ignored input fields, entered at
  P + 1 and at e), `:invalid_term` (unsupported_state at the test), `:slot_pending` (no test while a delay
  slot is pending; az unknown), `:no_slot` (the same Machine with no slot: unsupported_state).
- `A13-6:modify_<cop|delayed|count|else|dag|cond>` (unsupported), `:modify_ignored`, `:do_until_rx`
  (unsupported), `:do_until_ignored`.

- `B4:flag_e-<d>:len<n>`: every placement of PASS (the AZ writer), MODIFY (the pass counter) and the
  halving shift in 3-, 4- and 5-instruction bodies, k = 1…3, so the flag is written at e − 4 … e.
- `B4:cond:<c>` (HYP conditions): decrement/increment writers, six start values, three bodies.
- `B4:unknown_at_test` (unsupported_state at the test, the state of that step), `B4:known_at_test` (the
  same unknown overwritten at e − 3), `B4:unread_unknown`, `B4:cond_state` (D-020 cases at the test).
- `B4:nest_in_counter`, `B4:counter_in_until`, `B4:until_in_until`; `B4:partial` and `B4:stop_inside`
  (runs that stop inside a loop, `ending` visible); `B4:step_limit`.
- Errors: `B4:short_body` (e = P + 1, P + 2: bad_sequence), `B4:field`, `B4:slot`, `B4:end_range`,
  `B4:loop_stack_full`, `B4:pc_stack_full`, `B4:nesting`, `B4:mode1`, `B4:error_at_e-2`,
  `B4:branch_in_loop`, `B4:end_top` (the V7 address bound at 0xFFFFFF).
- `B1:<cond>:<label>`: jump_pc6 with six cops (add_i32, mul_f32, lshift_r, mf_mul_add, fix_f32 to +2³¹,
  ashift_r overflowing) under the 16 states, targets +2, −2, +5; `:cop_error` (only when taken),
  `:target_range` (after the compute), `:bad_register` (before the condition), `:delayed` (unsupported),
  `B1:slot`, `B1:in_loop`, `B1:v6_form` (TRUE and ELSE forms), `B1:prog:<cond>` (the t3_par sequence).

### Rulings applied (A13-1…A13-6, 75ae906)

A13-1 or_ashift_r sv unknown for n ≤ −32 (was Q13-1); A13-2 F2i (ashift_i / or_ashift_i sv unknown for
n > 0; was Q13-5); A13-3 e < P + 3 incl. e ≤ P bad_sequence at the V7 e ≤ P position (was Q13-3, Q13-4);
A13-4 the test after MODE1, canonical, pc bound and fetch, before the instruction's checks (as R13-4);
A13-5 ignored input loop fields, invalid term unsupported_state at the test, no test with a slot pending;
A13-6 unused modify / do_until fields. Q13-2 (c830698): a negative discarded overflowing product keeps
the v0.12 L8 rule (mn mv mu mi unknown; mvs mus mis unknown unless already 1).

### Readings (implemented; no open question after ruling Q13-2)

- R13-1 (B3): bad_register (rn > 15, ireg > 7, mreg > 7) before the condition; the condition before every
  DAG check, I7 included, so a false condition with I7 is ok and does nothing ("a false condition never
  fails a DAG check").
- R13-2 (B1): the cop's register fields are checked (bad_register) before bad_sequence, the loop rule and
  the condition, also when the cop will not execute (DOMAIN_V6 §3, step 0).
- R13-3 (B1): IF cond JUMP (PC, n) (DB) with a compute and no ELSE is `unsupported` (not lifted; the
  field-check class of the V6 rule it replaces).
- R13-4 (B4): step() order: MODE1 check, canonical check, pm fetch (bad_address), the e − 2 test, then
  the instruction. The test outcome is stored only if the instruction succeeds.
- R13-5: (superseded by A13-2) the `_i` forms other than F2i keep the V10 sv.
- R13-6: F8 at +2³¹ writes av = ai = 1 known while avs/ais are unknown unless already 1, as written.
- R13-7: (superseded by A13-6) modify with cond ≠ always or a set cop/else/delayed/count/dag and DO UNTIL
  with rx ≠ 0 are `unsupported`; their other fields are ignored.
- R13-8: pending_target is left as it was when the slots run out (DOMAIN_V2 does not say); no program
  completes a delayed branch.
- The T3 round 3 replays start from an all-unknown ASTAT (and STKY except where out0 records it); the
  probe's own priming instruction (PASS, FLOAT, COMP) makes the flags known. A row the contract rejects
  (prec_ovf's written overflowing product) makes the flags it would write unknown for the next row.

### Tests

- oracle.v13.exact: top-level keys, row keys/widths/canonical form, hand rows, false conditions change
  nothing, program format, programs re-run.
- oracle.v13.second: every row and every program equals the second method; mutations (v0.12 ashift sv,
  the test after e − 2) are caught.
- oracle.v13.repeat: pinned hash and counts, committed file, python3.11 / 3.12, Python 3.10 grammar
  (ast feature_version), seeds, prefix, the v0.12 hash unchanged, bad arguments.
- oracle.v13.coverage: each F side recomputed from the inputs, the A13 ruling programs, MM-002 and or_ashift changes against
  v12_exact, F8/F10 values, the not-changed list against v12_exact, B2/B3/B1/B4 items, error classes.
- oracle.v13.equivalence: DOMAIN_V13 §6 (F2i included) on all 6497 lab.v12ops.v1 rows.
- oracle.v13.studio: the round 3 inputs, every known flag (2000+ comparisons) and value on both halves,
  the §1 OBS cells, the form programs' outputs and the DO UNTIL pass counts.

## Contract v0.14 (D-044): G1-G3 flags (`lab.v14ops.v1`)

Binding semantics: include/lab/DOMAIN_V14.md as amended at df90afc (G3: mvs = 1). No file under machine/ was
read and the lab machine was not run. Nothing from integration/ was read for v0.14 (the OBS values are the ones
DOMAIN_V14 §1 lists).

### Files

| Path | Purpose |
|---|---|
| v14_exact.py | Primary, from the DOMAIN_V14 §1 text: G1 (or_ashift_r sv = F1 of x = R[rx], n = s32(R[ry])), G2 (ashift_i / or_ashift_i sv = F1 with n = s8(DATA)), G3 (a discarded overflowing product of either sign: mn = sign, mv = 1, mu = mi = 0, mvs = 1, mus/mis unchanged), passed as `rules` to v13_exact.execute; programs through v13_exact.step/run with this execute |
| generate_v14.py | `python3 -I -B oracle/generate_v14.py --seed 21414 --count 512` -> lab.v14ops.v1 on stdout |
| v14/ops.json | The committed seed-21414 count-512 output (byte-identical check in oracle.v14.repeat) |
| tests/v14_second.py | Second method: the v0.13 second method (concrete status, brute force over unknown flags, its own program interpreter) with sv by exact arithmetic on the signed range (s32(x)·2ⁿ outside [−2³¹, 2³¹)) and G3 by explicit sign logic (mn = sign(x) XOR sign(y)), the L8 case recognised from the v0.12 second method's integer formulas |
| tests/test_v14_{exact,repeat,coverage,diff}.py | CTest `oracle.v14.*` |

v13_exact.py and tests/v13_second.py gained optional `rules` / `exe` / `core` parameters (default: v0.13);
the v0.13 output is unchanged (hash f4d9add1…, checked by oracle.v13.repeat and oracle.v14.repeat).

### Canonical output (TEST, Python 3.11 and 3.12, byte-identical)

~~~bash
python3 -I -B oracle/generate_v14.py --seed 21414 --count 512 | sha256sum
# d15957f8719e33dfbfa9b45f599aa165b7db8f1e0d0a4ed2ea68cc0c6736c2ff  (5863 rows, 666 programs)
~~~

### Format

`{"schema": "lab.v14ops.v1", "mode": "v14-ops", "rows": [...], "programs": [...]}`; rows and programs are
exactly the lab.v13ops.v1 encodings (ORACLE.md "Contract v0.13"), so a lab.v13ops.v1 runner reads it unchanged.

### Sections and seed

Rows (tag): `hand` (45, asserted: every DOMAIN_V14 OBS cell for G1, G2, G3 plus the OR'ed-register and sticky
cases); `G1:<sv1|sv0|nle0|le_m32>` (402, or_ashift_r, MODE1 0, 0x14FC and RND32 = 1); `G2:<sv1|sv0|nle0>`
(204) and `G2:outside_v10` (120); `G3:pos`, `G3:neg` (624 each: 4 + 4 sign-pair products × 3 ops × m = a and
m = s × 13 prior STKY/ASTAT states × MODE1 0 and 0x14FC); `nc:*` (509: ashift_r pairs, other `_i` forms,
non-overflowing and written products, RND32 = 1, mul_f32); `v13:<tag>` (2823: all 892 rows of oracle/v13/ops.json
whose outcome changes under v0.14, and 1931 unchanged ones: the first row of each v0.13 tag plus one in 8 chosen
by SplitMix64(seed ^ 0x5631345300000000), drawn once per v0.13 row in file order); `draw` (count rows,
SplitMix64(seed ^ 0x5631340000000000), round robin over or_ashift_r, ashift_i/or_ashift_i, overflowing
multifunction products, other shifts).

Programs: `v13:<tag>` (all 623 lab.v13ops.v1 programs under v0.14; none changes) and `G:*` (43: IF cond JUMP
with an or_ashift_r or a discarded negative product as the compute, a straight line of G1-G3 instructions, a
counter loop and a DO UNTIL body containing them).

Seed 21414, count 512 (recorded here, in HANDOFF.md and in tests/common_v14.py).

### Readings

- R14-1 (G2 domain): v0.14 is flags only (§1 "No new op, no new encoding, no new form"), so ashift_i /
  or_ashift_i with |n| ≥ 32 (s8(DATA) = 32…127 or −128…−32) stay outside the V10 domain (`unsupported_number`,
  not lifted by V12/V13). §4's "n ≥ 32 … n ≤ −32" for G2 is covered by these rows (`G2:outside_v10`); for G1
  (register count) they are ordinary rows.
- R14-2 (G3 mus/mis "unchanged"): the output equals the input (known 0, known 1 or unknown).
- R14-3: G3 under RND32 = 1 stays as v0.13 (L8 RND32 = 0 only).

### Tests

- oracle.v14.exact: format, hand rows, every row and program equals the second method, programs re-run,
  three mutations of the second method (V10 sv, v0.13 mvs, mn from one operand) are caught.
- oracle.v14.repeat: pinned hash and counts, committed file, python3.11 / 3.12, Python 3.10 grammar, seeds,
  prefix, the v0.13 hash unchanged, bad arguments.
- oracle.v14.coverage: §4 recomputed from the inputs (sv by exact arithmetic; G3 each sign pair with mvs, mus,
  mis 0, 1 and unknown before), nc rows equal v13_exact, regression sample covers every v0.13 tag.
- oracle.v14.diff: §5 on the v0.13 slice and all v0.13 programs: only G1-G3 flags differ, only unknown → known;
  every changed v0.13 row (found with the second method) is in the slice.

## Contract v0.15 (D-046): H1, the written overflowing product (`lab.v15ops.v1`)

Binding semantics: include/lab/DOMAIN_V15.md (main e39cd29, with the rulings R15-1…R15-5 and O15-2). No file under machine/ was read and the lab machine
was not run. Nothing from integration/ was read for v0.15 (the OBS values are the ones DOMAIN_V15 §1 lists).

### Files

| Path | Purpose |
|---|---|
| v15_exact.py | Primary, from the DOMAIN_V15 §1 text: H1 for mul_f32 (a `float_fn` rule) and for mf_mul_* with the product written (overlap "none"), RND32 = 0, the product rejected only by L8 rule 4 (v12 `overflow`): R[rn] = sign \| 0x7F800000, X = 0; mn = sign, mv = 1, mu = mi = 0, mvs = 1, mos/mus/mis unchanged. The multifunction runs the v0.14 G3 path for the ALU part and the (identical) flags and adds the written ±Inf; everything else is v14_exact |
| generate_v15.py | `python3 -I -B oracle/generate_v15.py --seed 21515 --count 512` -> lab.v15ops.v1 on stdout |
| v15/ops.json | The committed seed-21515 count-512 output (byte-identical check in oracle.v15.repeat) |
| tests/v15_second.py | Second method: the v0.14 second method with H1 recognised on its `unsupported_number`: integer decoding of the multiplier operands and the v0.12 integer rounding formula for rule 4, the ALU part from decoded operands (exact zero sum, else v11 add/sub), the Inf word and the flags by explicit sign logic |
| tests/test_v15_{exact,repeat,coverage,diff}.py | CTest `oracle.v15.*` |

v13_exact.execute gained an optional `rules.float_fn` (default: this module's FLOAT_FN); the v0.13 and v0.14
outputs are unchanged (hashes f4d9add1… and d15957f8…, checked by oracle.v13.repeat, oracle.v14.repeat and
oracle.v15.repeat).

### Canonical output (TEST, Python 3.11 and 3.12, byte-identical)

~~~bash
python3 -I -B oracle/generate_v15.py --seed 21515 --count 512 | sha256sum
# be2d27d13209f6da4537cc846c96d8446664d0a13767a1b557f13789bc9a6d4c  (4012 rows, 803 programs)
~~~

### Format

`{"schema": "lab.v15ops.v1", "mode": "v15-ops", "rows": [...], "programs": [...]}`; rows and programs are
exactly the lab.v14ops.v1 (= lab.v13ops.v1) encodings, so a lab.v14ops.v1 runner reads it unchanged.

### Sections and seed

Rows (tag): `hand` (27, asserted: the DOMAIN_V15 OBS cells t4_mvw / t5_mvw (mf_mul_add, four sign orders) and
t5_mvx (mul_f32), HYP neighbours for mf_mul_sub / mf_mul_addsub, sticky and ALU-flag cases, exact boundary
values, unchanged cases); `H1:pos` (791), `H1:neg` (789): 4 ops × 12 overflowing sign-pair products × 16 prior
STKY/ASTAT states (mvs, mus, mis, mos each 0, 1, unknown) × MODE1 0 and 0x14FC, plus other written destinations
(an operand register of the multiplier or of the ALU part) and true conditions; `bound:finite` (78),
`bound:overflow` (78), `bound:tie` (16): the rule-4 boundary, significand pairs one 32-bit ulp apart around
(2³² − ½)·2⁹⁶ (Ea + Eb = 127, 16 significands: 9 fixed, 7 from SplitMix64(seed ^ 0x5631354200000000)), each
sign pair, the exact powers of two (2¹²⁷ × (2 − 2⁻³¹), 2⁶⁴ × 2⁶⁴, …) and the exact tie 599479·2¹² × 14329·2¹⁸
(rounds to even, 2¹²⁸, overflows); `C:float_read` (42, unsupported_number), `C:int_read` (14), `C:store` (4,
the ±Inf word in DM); `nc:*` (404: discarded products (G3), the boundary with the product discarded, RND32 = 1,
the ALU part outside the domain, non-overflowing products, other mul_f32 operands, false conditions);
`v14:<tag>` (1257: all 45 rows of oracle/v14/ops.json whose outcome changes under v0.15, and 1212 unchanged
ones: the first row of each v0.14 tag plus one in 8 chosen by SplitMix64(seed ^ 0x5631355300000000), drawn once
per v0.14 row in file order); `draw` (count rows, SplitMix64(seed ^ 0x5631350000000000), round robin over
overflowing mul_f32, overflowing mf_mul_* written or discarded, near-boundary products, and the v0.14 draw
kinds).

Programs: `v14:<tag>` (all 666 lab.v14ops.v1 programs under v0.15; none changes) and `H:*` (137: `H:r15_5:*` (35: words at pc = 0xFFFFFF (nop, mul_f32, pass_i32, a DM store, a float
read, JUMP not taken / delayed / taken / with an H1 compute) under three prior states, delay slots 2 and 1, a
counter loop ending at 0xFFFFFF, a straight line into 0xFFFFFF: R15-5); `H:r15_1`
(45: JUMP (PC, d) with an H1 compute (mul_f32, mf_mul_add, mf_mul_addsub), always / true / false, targets −1,
−32, 2²⁴ and 2²⁴ + 29 out of range and one in range: R15-1); IF cond JUMP
with mul_f32, a written and a discarded mf_mul_add as the compute; a straight line mul_f32 → DM store of −Inf →
integer read → written mf_mul_add (+Inf) → DM store → float read of −Inf (unsupported_number), under three prior
states; RND32 = 1; a counter loop and a DO UNTIL body writing and storing ±Inf).

Seed 21515, count 512 (recorded here, in HANDOFF.md and in tests/common_v15.py).

### Readings and rulings

The oracle follows the coordinator rulings of DOMAIN_V15 §1 (2026-12-30); the first version of this oracle
already read the text the same way except that it had no R15-1 rows.
- R15-1 (error order): the compute of a Type 9 word is applied to a copy before the target check
  (v13_exact.branch_execute, DOMAIN_V6 §3 / V8 §5), so an H1 compute with an out-of-range target gives
  `unsupported_state` and the Machine unchanged (programs `H:r15_1`, checked against v14_exact, which gives
  `unsupported_number`). Single-instruction rows have no check after the product.
- R15-2 (ALU part outside the domain): stays `unsupported_number` (rows `nc:alu_outside`: an Inf or −0
  operand, an overflowing or tiny sum).
- R15-3 (destination = an ALU input rxa / rya, not the ALU destination): written (H1); reads before writes
  (V5), so the ALU part sees the old value (rows `H1:*` with rn = 8, 12; also rn = 0, 4).
- R15-4 (HYP items binding): x = 0, mvs = 1 for every sign order and op, the round-to-nearest-even boundary
  (rows `bound:*`, the tie rounds to 2¹²⁸).
- R15-5 (the sequential bound, since v0.4): v13_exact.step (so v0.13, v0.14 and v0.15) returns `bad_address`,
  Machine unchanged, before the word's own checks when the next pc would be pc + 1 ≥ 2²⁴; waived in the last
  delay slot, for a taken nondelayed jump_pc6 outside a slot (condition on the status before the word) and at the
  innermost loop end (the DOMAIN_V7 loop rule, checked after the step as before). The second method
  (tests/v13_second.next_is_sequential) decides the same from the state before the word. All 623 v0.13 and 666
  v0.14 programs give the same result with and without the bound (their pinned hashes are unchanged), and the
  v0.4–v0.12 oracles have no step() at pc = 0xFFFFFF outside a loop end (v6/v7 `next.pc` = 2²⁴ rows describe
  execute(), as DOMAIN_V6 §3 says), so no earlier output changes.
- O15-2 (coordinator ruling, main e39cd29): the waiver needs a branch known to be taken. A nondelayed jump_pc6
  at 0xFFFFFF whose condition cannot be decided (an unknown flag) is not, so the bound applies: `bad_address`,
  0 steps, Machine unchanged (programs `H:r15_5:top` with az unknown). Invalid branch fields never come from
  decode; the oracle leaves them to the branch's own checks (no program has them at 0xFFFFFF).
- O15-1 (the H1 case): exactly the products v12's rule 4 rejects with both operands nonzero N0₄₀ values; an
  operand outside N0₄₀ (including ±Inf and −0) or a tiny product is not H1 and is unchanged.

### Tests

- oracle.v15.exact: format, hand rows, every row and program equals the second method, programs re-run, six
  mutations of the second method (H1 off, X = 0xFF, mvs left alone, mn from one operand, mos set, af of
  mul_f32 toggled) and the second method without R15-5 are caught.
- oracle.v15.repeat: pinned hash and counts, committed file, python3.10 / 3.11 / 3.12 when installed, Python
  3.10 grammar, seeds, prefix, the v0.14 hash and committed oracle/v14/ops.json unchanged, bad arguments.
- oracle.v15.coverage: §4 recomputed from the inputs (H1 table per op, sign pair and prior mvs/mus/mis/mos 0, 1,
  unknown; the ALU part equal to v14_exact with the product discarded; the boundary by exact Fraction arithmetic
  with an own RN₃₂, straddling pairs, the tie, the largest finite F40 reached; discarded still G3; RND32 = 1
  rejected; consumers in rows and programs; R15-1 against v14_exact; R15-5 at pc = 0xFFFFFF), nc and C rows equal v14_exact, the regression sample covers every
  v0.14 tag.
- oracle.v15.diff: §5 against the committed oracle/v14/ops.json: rows and programs differ only where v0.14
  returns `unsupported_number` on an H1 instruction; every changed v0.14 row (found with the second method) is
  H1 and in the slice.

## Contract v0.16 (D-051): SSFR ties and region c, SZ / NOT SZ, sz only after BTST (`lab.v16ops.v1`)

Binding semantics: include/lab/DOMAIN_V16.md and include/lab/contract_v16.hpp (main 9d7852d, with the rulings R16-1 and R16-3). Independence: no file
under machine/, decoder/, assembler/ or research/g21k was read and no lab binary was run. The condition codes and
layouts come from the manuals (UM Table 3-4 pp. 3-13…3-15; TR Appendix A, pp. A-19…A-26, A-32, A-34, A-46, A-47,
A-50, A-56, A-60; TR p. B-2 compute field), the Type 6 layout and SHIFTOP rule from DOMAIN_V10 §1.

### Files

| Path | Purpose |
|---|---|
| v16_exact.py | Primary. S1: own big-integer SSFR (M = 2xy, T = M >> 32, F = M mod 2³²; R = T + 1 iff F > 2³¹ or F = 2³¹ with T odd; (a) unsupported_number; flags via v3 mul_status) as `rules.int_fn`. C1: sz / not_sz conditions (unknown sz → unsupported_state); on one instruction the v0.15 checks before the condition are taken from the v0.15 path with a known-false EQ, then the condition, then the op unconditional. Programs: `branch_execute` for jump, jump_pc, call, call_pc, rts, jump_pc6, call_pc6 (DOMAIN_V4–V7 order, B1, PC stack) and `sequential_bound` (R15-5 / O15-2 for every branch op), through v13_exact.step hooks. F1: sz unknown after every shifter op but btst_r / btst_i |
| v16_encode.py | The oracle's own 48-bit encoder for every condition-field form (Types 2, 3, 6, 8, 9, 11, 13) and the `words` list with the expected decode outcome |
| generate_v16.py | `python3 -I -B oracle/generate_v16.py --seed 21616 --count 512` -> lab.v16ops.v1 on stdout |
| v16/ops.json | The committed seed-21616 count-512 output (byte-identical check in oracle.v16.repeat) |
| tests/v16_second.py | Second method: SSFR as Python round() of the exact Fraction xy / 2³¹ (half to even) on the v0.15 method's unsupported_number; per-family field / register checks written out before an SZ condition on the concrete sz bit; sz "U" after a non-BTST shifter op; its own branch-word interpreter (explicit PC stack, all seven branch ops) and R15-5 for every branch op, plugged into the v0.13 program interpreter |
| tests/test_v16_{exact,repeat,coverage,diff,words}.py | CTest `oracle.v16.*` |

v13_exact.execute gained an optional `rules.int_fn` and v13_exact.step / run an optional `hooks` (branch ops,
branch_execute, sequential_bound); tests/v13_second.step2 / run_program an optional `hooks`. Defaults are the
v0.13–v0.15 behaviour: the v0.13, v0.14 and v0.15 outputs are unchanged (f4d9add1…, d15957f8…, be2d27d1…, checked
by oracle.v16.repeat and the earlier repeat tests).

### Canonical output (TEST, Python 3.11 and 3.12, byte-identical)

~~~bash
python3 -I -B oracle/generate_v16.py --seed 21616 --count 512 | sha256sum
# 9269029f3e0c5ee92c1b0fce69dd1da03687153d3abf88bcf2bc0f88b43ad37d  (3265 rows, 1774 programs, 95 words)
~~~

### Format

`{"schema": "lab.v16ops.v1", "mode": "v16-ops", "rows": [...], "programs": [...], "words": [...]}`. Rows and
programs are the lab.v15ops.v1 (= lab.v13ops.v1) encodings; `cond` (rows and program words) may also be `"sz"` or
`"not_sz"`; program words may use the ops jump, jump_pc, call, call_pc, rts, call_pc6 (fields as contract_v13.hpp:
imm = absolute address (jump, call), raw 24-bit RELADDR (jump_pc, call_pc), raw 6-bit RELADDR (jump_pc6,
call_pc6), 0 (rts); `delayed`, `cop`, `else`). A loop `term` is never sz / not_sz. A lab.v15ops.v1 runner reads
rows and programs unchanged once its Cond map has the two new values. `words`: `{"form", "text", "word" (12 hex
digits), "decode" ("ok" / "unsupported"), "ins" (the expected lab::v16::decode Instruction in the program-word
encoding, null when unsupported)}`.

### Sections and seed

Rows (tag): `hand` (42, asserted: the OBS SSFR ties ±0.5, ±2.5, ±3.5 LSB → 0, ±2, ±4; region c 0, +1, −1 LSB with
mn = R < 0, mu = 0, sticky unchanged; (a) still rejected; IF SZ / IF NOT SZ true, false, unknown; bad_register before
the condition; B3 false without a DAG check; MODIFY with a condition; BTST sz / sv; sz unknown after LSHIFT and ROT;
an ALU op keeps sz; R16-1 BTST p = −1 and 128); `S:*` (mul_ssfr: `S:in`, `S:a`, `S:b:even` / `S:b:odd` (the parity of T), `S:c:t0` / `S:c:tm1`,
`S:bc:t0` / `S:bc:tm1`, both signs, near ties F = 2³¹ ± 2, operands from SplitMix64(seed ^ 0x5631364600000000);
`S:rn_rx`, `S:square`, `S:rnd32` (MODE1 RND32 = 1: fixed point, unaffected), `S:cond`); `Z:sz`, `Z:not_sz` (24
forms: ALU, float, FIX, FLOAT, SSFR, multifunction, register and immediate shifter ops, BTST, Type 3 load / store
true / with a failing DAG / I7, each with sz 1, 0, unknown and other flags set or unknown); `Z:order` (bad_register,
unsupported immediate, MODIFY, bad MODE1 before the condition); `F:*` (every one of the 30 shifter ops with sz 1 /
0 / unknown before; BTST at every count 0…127, register and immediate, bit set and clear; zero results; `F:btst_f5`: btst_r with p = −1,
−128, 128, 256, 0x80000000 under four sz / sv states and IF SZ / IF NOT SZ / IF EQ (R16-1));
`v15:<tag>` (1355: every v0.15 row whose outcome changes (399, all sz after a non-BTST shifter op) plus the first of
each v0.15 tag and one in 8 from SplitMix64(seed ^ 0x5631365300000000), including the 2 v0.15 btst_r rows with p = 128, unchanged); `draw`
(count rows, SplitMix64(seed ^ 0x5631360000000000), round robin over SSFR (ties, region c, random), a v0.15 draw
with an SZ condition and a drawn sz state, a v0.13 shifter draw with a drawn sz state, the v0.15 draw kinds).

Programs: `v15:<tag>` (all 803 lab.v15ops.v1 programs under v0.16; 333 change, only in the final sz: known →
unknown after a shifter op) and `Z:*` (971): `Z:count:btst_r` / `Z:count:btst_i` (BTST at P0 with count 0…127 and x
from SplitMix64(seed ^ 0x5631365400000000), then one of 23 readers at P0 + 1 with IF SZ or IF NOT SZ, cycling);
`Z:cross` (every reader × both conditions × sz 0 and 1, at counts 0, 31, 32, 127 (btst_r) and 5, 100 (btst_i));
readers: compute (add_i32), SSFR (the 2.5 LSB tie), lshift_r, rot_i, Type 3 load / store, jump, jump (DB), jump_pc,
jump_pc (DB), call, call (DB), call_pc, call_pc (DB), jump_pc6, jump_pc6 with a compute (B1), jump_pc6 ELSE SSFR,
jump_pc6 (DB), call_pc6, call_pc6 (DB) ELSE compute, rts, rts (DB), rts ELSE compute; markers R8…R13 at the next six
words and a subroutine (R14 += 1; RTS) at P0 + 0x10; `Z:f5` (128: btst_r with p = −1, 128 (every reader) and −128, 256, 0x80000000 (six readers), IF SZ
/ IF NOT SZ, sz unknown at entry: sz = 1 known after the BTST (R16-1)); `Z:unknown:shift` (LSHIFT between BTST and the reader) and
`Z:unknown:entry` (sz unknown at entry): unsupported_state at the reader; `Z:cond_shift` (IF SZ / IF NOT SZ ROT
between: sz unknown only when it ran); `Z:keep` (a float add or a DM store between: sz stays known); `Z:do_until` (DO
UNTIL SZ / NOT SZ: unsupported, Machine unchanged); `Z:do_body` (BTST and IF SZ inside a DO UNTIL EQ body);
`Z:r15_5` (IF SZ / NOT SZ jump_pc6, jump_pc6 with a compute, jump, call, a compute, a delayed jump at 0xFFFFFF with sz
1, 0, unknown); `Z:slot`, `Z:loop` (bad_sequence / unsupported_state before the condition, sz unknown or not);
`Z:stack` (rts with an empty stack, call with 28 entries, taken and not taken).

Words (95, `v16_encode.words()`): Type 2 ALU and shifter, Type 6 shifter, Type 3 load and store, Type 8 jump / call
direct and PC-relative, nondelayed and delayed, Type 9 jump_pc6 plain / with a compute / ELSE / and call_pc6 (DB),
Type 11 RTS / RTS (DB) / ELSE, each with TRUE, EQ, SZ, NOT SZ; controls: IF SV / NOT SV (unsupported), a condition
with a parallel compute on RTS, CALL (PC, n) and JUMP (PC, n) (DB) (unsupported, B1 not lifted), DO (PC, 3) UNTIL EQ
/ GE (ok) and SZ / NOT SZ / SV / FOREVER (unsupported). COND 8 = SZ and 24 = NOT SZ (UM Table 3-4); the encoder
reproduces DOMAIN_V10's asm21k example `023e7801fd01` (ASHIFT R1 BY −3).

Seed 21616, count 512 (recorded here, in HANDOFF.md and in tests/common_v16.py).

### Readings

- R16-1 (order on one instruction): an SZ condition is evaluated where v0.15 evaluates eq…gt: after the MODE1
  check, the canonical-status check, the field checks (unsupported) and the register checks (bad_register); a false
  condition makes no DAG check (B3). An unknown sz is unsupported_state even when the op would fail later.
- R16-2 (branches): the jump, jump_pc, call, call_pc, rts, jump_pc6 and call_pc6 rules of DOMAIN_V4–V7 and B1 with
  the condition generalised: fields, cop registers, bad_sequence in a slot, unsupported_state inside a loop, the
  condition, the compute (ELSE: when false; B1: when true), then target / return range and stack depth / emptiness.
  A condition with a parallel compute stays unsupported except on a nondelayed jump_pc6 (B1).
- R16-3' (R15-5 for every branch op, the oracle's reading): the waiver needs a nondelayed branch outside a slot, valid fields and a
  condition known to be true (O15-2); `IF NOT SZ CALL` at 0xFFFFFF taken is unsupported_state (return address 2²⁴).
- R16-4 (F1): only the shifter family writes sz (written group SHF); every shifter op but btst_r / btst_i leaves sz
  unknown (also when the v0.15 value was 1 for a zero result), including a conditional one that ran; a false
  conditional shifter op leaves sz as it was.
- R16-5 (SSFR flags): mn = R < 0 (the rounded result, so −0.5 LSB → 0 gives mn = 0), mv = mu = mi = 0, every
  sticky bit and every unknown non-MUL flag unchanged; RND32 does not affect it.
- R16-1 (coordinator ruling on Q16-1, DOMAIN_V16 §3, main 9d7852d): btst_r with p = s32(y) outside 0…127 keeps
  DOMAIN_V13 F5 unchanged: no register written, sz = 1 (known), sv = 1, ss = 0; btst_i keeps 0 ≤ p ≤ 127. The first
  v0.16 commit held these inputs back (Ambiguous); they are now emitted (`F:btst_f5`, `Z:f5`, the 2 v0.15 rows).
- R16-3 (confirmed): a taken nondelayed `IF NOT SZ CALL` at 0xFFFFFF behaves as the same CALL with any true
  condition (R15-5 waiver, then the return-address check: unsupported_state).

### Tests

- oracle.v16.exact: format (incl. the new conds and branch ops), hand rows, every row and program equals the second
  method, programs re-run, mutations of the second method caught (ties away from zero, truncation, mn from the
  operands, sz kept known after a shifter op, BTST sz unknown, IF SZ inverted, unknown sz read as 0 in branches,
  call pushing pc + 2, rts not popping, no R15-5 bound).
- oracle.v16.repeat: pinned hash and counts, committed file, python3.10 / 3.11 / 3.12 when installed, Python 3.10
  grammar, seeds, prefix, the v0.13 / v0.14 / v0.15 hashes and committed files unchanged, bad arguments.
- oracle.v16.coverage: SSFR recomputed with a third formula ((2xy + 2³¹) >> 32, minus 1 on an odd exact tie) and the
  region recomputed per row; every region, both signs; every Z form × condition × sz 0 / 1 / unknown against the
  unconditional op; every shifter op × sz before; BTST every count both forms; every BTST program against the same
  program with the reader TRUE / removed (ELSE: the compute alone); unknown-sz and DO UNTIL programs; R16-1 rows (F5 flags, nothing written) and `Z:f5` programs equal the same
  program with p = 32.
- oracle.v16.diff: against the committed oracle/v15/ops.json: rows differ only by S1 (unsupported_number → ok) or F1
  (sz known → unknown, all else equal); programs keep status, steps and pc and differ only in sz; completeness over
  all 4012 v0.15 rows with the second method; the v0.15 btst_r rows with p outside 0…127 are in the slice unchanged.
- oracle.v16.words: words equal the encoder; every field re-read with positions typed again from the TR; the expected
  decode outcome by the DOMAIN_V16 §2 rule; the Type 6 example; distinct words, SZ and NOT SZ for every form.

## Contract v0.17 (D-053): per-module RND32, MODE1 load, BIT SET / CLR MODE1, settling (`lab.v17ops.v1`)

Binding semantics: include/lab/DOMAIN_V17.md (with the section 3.1 rulings R17-1…R17-4) and include/lab/contract_v17.hpp (main 78f6865). Independence: no file
under machine/, decoder/, assembler/ or research/g21k was read and no lab binary was run. The word layouts come from
the TR opcode figures (Type 14 p. A-63, Type 18 p. A-72, read from the rendered PDF pages), Table A-5 (BOP p. A-19,
DMD p. A-20, G p. A-21, SREG p. A-22) and the universal register codes (section p. A-24, Table A-9 p. A-26).

### Files

| Path | Purpose |
|---|---|
| v17_exact.py | Primary. The three forms (`mode1_write`: mask == 0x00010000; loaded word: readable address, then XOR with MODE1 ⊆ {bit 16}); `execute` (rows: MODE1 / canonical checks, the settling refusal ordered by R17-1, then the v0.16 execute or the form; returns `mode1` and `settling`); programs: `step` = v13_exact.step with the v0.16 hooks plus `extra_ops` for the three forms, wrapped by the v0.17 refusals (settling, delay slot, the end of any active loop) and the flag update |
| v17_encode.py | The oracle's own 48-bit encoder for Type 14 and Type 18 and the `words` list with the expected decode outcome |
| generate_v17.py | `python3 -I -B oracle/generate_v17.py --seed 21717 --count 512` -> lab.v17ops.v1 on stdout |
| v17/ops.json | The committed seed-21717 count-512 output (byte-identical check in oracle.v17.repeat) |
| tests/v17_second.py | Second method: the forms from the DOMAIN_V17 table; the safe set built by name; in programs each form runs as a NOP through the v0.16 second-method interpreter (pc, slots, loops, B4, R15-5) with the MODE1 effect applied on top; refusals checked against the outcome without them |
| tests/test_v17_{exact,repeat,coverage,diff,words}.py | CTest `oracle.v17.*` |

v13_exact.step gained an optional `hooks.extra_ops` / `hooks.extra_execute` (default absent: the v0.13–v0.16
outputs are unchanged, checked by oracle.v17.repeat and the earlier repeat tests).

### Canonical output (TEST, Python 3.11 and 3.12, byte-identical)

~~~bash
python3 -I -B oracle/generate_v17.py --seed 21717 --count 512 | sha256sum
# 38e6dc3123f195b1c46d0cc8f97134187d8c1295a01bf1f563a525fe6babdeab  (2128 rows, 2363 programs, 44 words)
~~~

### Format

`{"schema": "lab.v17ops.v1", "mode": "v17-ops", "rows": [...], "programs": [...], "words": [...]}`. As
lab.v16ops.v1, plus:
- ops `mode1_load_abs` (imm = the DM address), `bit_set_mode1`, `bit_clr_mode1` (imm = the mask); cond always, no
  cop, `in` = `{"unknown": [...]}` (no register read);
- rows: input key `settling` (bool, Machine::mode1_settling before the instruction) after `status_in`; outcome keys
  `mode1_out` (MODE1 after, 8 hex digits) and `settling_out` (the flag after: true exactly after one of the three
  forms) after `status_out`, both null on an error;
- program states: `mode1_settling` (bool) after `mode1`;
- `words`: as lab.v16ops.v1 (`form`, `text`, `word`, `decode`, `ins`); `ins` in the program-word encoding.

### Sections and seed

Rows (tag): `hand` (44, asserted: each form, the four mask classes, loads differing in RND32 only / required-zero
bit / another bit / everything, bad_address before the value, a read-only region, a bad MODE1; settling: add_i32,
load_imm, a shifter op, dm_load_abs, modify safe and clearing the flag; mul_f32, IF EQ mul_f32 (false), mul_ssfr,
fix_f32, DM(save) = MODE1, BIT SET, MODE1 = DM unsupported_state; the mul_f32 probe 1 + 2⁻²³ times 1.5 under 0x14FC
(3fc00001, x 80) and 0x154FC (3fc00002); R17-1: settling with a bad register (bad_register), before
unsupported_number, before bad_address, before an unknown condition; R17-2: a safe form with a false condition
clears the flag); `M:bit` (seven MODE1 values × SET / CLR × nine masks, settling on every
fifth); `M:load` (seven MODE1 values × 18 words: the same, RND32 flipped, 0, ~0, seven other bits with and without
RND32); `M:address` (readable / read-only / write-only regions, outside, not in DM, 0, 0xFFFFFFFF); `M:mode1_bad`,
`M:noncanonical` (before everything, settling or not); `T:<op>` (a v0.16 row with settling = true, for the first
row of each op of oracle/v16/ops.json and one in 4 of the slice rows, SplitMix64(seed ^ 0x5631375400000000));
`v16:<tag>` (932: every v0.16 row whose outcome changes (none), the first of each tag and one in 8,
SplitMix64(seed ^ 0x5631375300000000)); `draw` (count rows, SplitMix64(seed ^ 0x5631370000000000), round robin over
a drawn form (MODE1, mask or loaded word, address class, settling one in 4), a v0.16 draw with settling = true and a
v0.16 draw).

Programs: `v16:<tag>` (all 1774 lab.v16ops.v1 programs, mode1_settling = false; unchanged) and `K:*` (589):
- `K:seq` (43): before (R8 = R2 × R3), `DM(0xC100) = MODE1`, BIT SET or a MODE1 load, a settle form, the body
  (R9 = R2 × R3, R10 = R9 + R7, a multifunction), `MODE1 = DM(0xC100)` or BIT CLR, a settle form, after (R12); nine
  settle forms in both positions; entry MODE1 0x14FC, 0 and 0x154FC; `K:seq_broken` (3): a settle missing;
- `K:call:*` (4): the sequence as a subroutine, exits `NOP; RTS`, `NOP; RTS (DB); NOP; NOP` (ok, the caller's
  probe sees RND32 = 0), `RTS` directly after the restore (unsupported_state), the restore in the RTS (DB) slot
  (unsupported);
- `K:safe:<writer>` (256 = 4 writers × 64: every safe op of the contract, plus IF NE / IF EQ add and IF NE Type 3
  load) and `K:unsafe:<writer>` (152 = 4 × 38: every other op of the contract, plus IF EQ mul_f32 (false) and a
  jump_pc6 with a compute) after BIT SET, BIT CLR, MODE1 = DM (to 0x154FC and to 0x14FC); `K:safe_err` (10: the
  safe follower fails on its own; the flag stays set);
- `K:entry` (11: mode1_settling = true at entry); `K:domain` (20: bad masks, a loaded word with another bit, two
  unreadable addresses, the save word);
- `K:slot` (37: each form in slot 1 and slot 2 of JUMP / CALL / RTS / JUMP (PC, 6) / CALL (PC, 6) (DB) and IF NE
  JUMP (DB); a not-taken IF EQ JUMP (DB): no slots, allowed); `K:loop:*` (16: DO LCE / DO UNTIL EQ with the form as
  the last instruction (unsupported), at e − 1 with a safe / float / MODE1-store word at e, at e − 2 (the B4 test),
  first in the body; nested loops; `K:loop:outer_end_entry` (3, R17-3: the form at the end of the outer loop of
  two, entered there); `K:order:*` (30, R17-1: after each writer a follower with a bad register, bad fields,
  a short DO UNTIL body (bad_sequence), a bad DO count field: their own error; FIX of a NaN, RTS with an empty
  stack, a jump out of range, a store outside the region, DO with count 0, IF EQ CALL with az unknown: the
  refusal; the flag at entry with a pending delay slot (branch / DO: bad_sequence; float: refused) or inside a loop
  (a branch: unsupported_state)); `K:r15_5` (4).

Words (44, `v17_encode.words()`): `MODE1 = DM(a)` for five addresses and `DM(a) = MODE1` (0xC106, 0xC000) ok; PM
forms and five other system registers in Type 14 unsupported; BIT SET / CLR MODE1 with seven masks ok (the mask is
checked at execution, DOMAIN_V17 §2); BIT TGL / TST / XOR MODE1, BIT SET / CLR on five other system registers, the
undefined BOP codes 011, 110, 111: unsupported.

- `MODE1 = DM(0x0000C000)` = `107b0000c000`; `BIT SET MODE1 0x00010000` = `140b00010000`;
  `BIT CLR MODE1 0x00010000` = `142b00010000`; `DM(0x0000C106) = MODE1` = `117b0000c106` (equal to the asm21k
  word in STATUS.md, g21k f179cf8, OBS).

Seed 21717, count 512 (recorded here, in HANDOFF.md and in tests/common_v17.py).

### Readings

- R17-1 (SREG): the SREG field is defined in TR Table A-5 (p. A-22: "System Register code 0–15, see Universal
  Register Codes on page A-24"); the 16-row column of system registers in Table A-9 (p. A-26) is bits 7654 = 0111,
  so SREG MODE1 = the row code 1011 = 0xB, the low nibble of UREG 0x7B. DOMAIN_V17 §1 (main 78f6865) records the same
  reading and that asm21k agrees. Bit 36 is blank in the p. A-72 figure and is 0 in every word here.
- R17-2 (D bit): Type 14 D is read as DMD (TR p. A-20: 0 read, 1 write), as DOMAIN_V11 does for the store; the
  store word matches asm21k (117b0000c106).
- R17-3 (decode of masks): BIT SET / CLR MODE1 decode as ok with any mask; the mask is a domain check at execution
  (DOMAIN_V17 §2: unsupported_state).
- R17-4 (safe set): "the integer ALU forms (add_i32 … clip_i32)" is read as add_i32 and sub_i32 … clip_i32 of the
  Op list (the integer ALU ops), not as the enum range, which would include jump, nop, the multifunction ops and
  call that §3 lists as unsafe. abs_f32, neg_f32, min_f32, max_f32 and comp_f32 are float computes (unsafe).
- R17-5 (execute and the flag): `execute` checks and updates `mode1_settling` as `step` does (DOMAIN_V17 §3 names
  both); a refused instruction leaves the flag (the Machine is unchanged); a safe instruction that fails on its own
  error also leaves it set.
- Coordinator rulings (DOMAIN_V17 §3.1), implemented as written: R17-1 (error order: the MODE1 and canonical checks
  first; field (unsupported) and register (bad_register) errors, and for branches / DO bad_sequence (slot, short DO
  UNTIL body) and the loop-active check, before the settling refusal; the refusal before the condition and every
  later error (unsupported_number, bad_address, target / stack / count errors); bad_address of mode1_load_abs before
  the domain check); R17-2 (a safe form with a false condition clears the flag; an unsafe form is refused whatever
  its condition); R17-3 (the loop-end refusal at the end of any loop on the stack); R17-4 (an unchanged write sets
  the flag).

### Questions (not settled by §3.1; the oracle holds these back: Ambiguous, never emitted)

- Q17-1: the settling refusal against the R15-5 bound (bad_address before execute). Minimal example:
  `BIT SET MODE1 0x00010000` at 0xFFFFFE, then `R9 = R2 * R3` at 0xFFFFFF.
- Q17-2: the delay-slot / loop-end refusal (unsupported) against the form's own error of another class (mask or
  loaded word: unsupported_state; bad_address) or the R15-5 bound, and a loop-end refusal meeting the settling
  refusal. Minimal examples: `JUMP 0x9008 (DB)` then `BIT SET MODE1 0x00000000` in slot 1; `LCNTR = 2, DO (PC, 3)`
  with `BIT SET MODE1 0x00010000` at e − 1 and `BIT CLR MODE1 0x00010000` at e.

### Tests

- oracle.v17.exact: format (the new keys, ops and state key), hand rows, every row and program equals the second
  method, programs re-run, mutations of the second method caught (no settling rule, the flag not cleared, no DM
  forms in the safe set, any mask accepted, no slot refusal, no loop-end refusal, the loop-end refusal only at the
  innermost loop, the settling refusal before field / register / bad_sequence errors).
- oracle.v17.repeat: pinned hash and counts, committed file, python3.10 / 3.11 / 3.12 when installed, Python 3.10
  grammar, seeds, prefix, the v0.13 / v0.14 / v0.15 / v0.16 hashes and committed files unchanged, bad arguments.
- oracle.v17.coverage: the Op enum of contract_v17.hpp split into safe / unsafe, the safe set equal to a typed list
  and to the second method's; every form row recomputed (MODE1 after, flag, status kept) with every case seen; MODE1
  changes only in RND32 in every row and program; each safe and each unsafe op after each writer; the slot and loop
  refusals; the full sequence (before = RND32 0, body = RND32 1, after = entry, save word = entry MODE1); the call
  kernels; entry flag and domain programs; the §3.1 rulings (K:order, the outer loop end, the false condition); the
  Ambiguous guards on the Q17-1 / Q17-2 examples (and Open in the second
  method).
- oracle.v17.diff: against oracle/v16/ops.json: slice rows unchanged (MODE1 kept, flag clear); every v0.16 row keeps
  its outcome under the second method with settling = false; T rows = the v0.16 outcome for safe ops, else
  unsupported_state (unless the v0.16 error is unsupported / bad_register, R17-1); every v0.16 op has T rows; every v0.16 program unchanged
  except the added mode1_settling = false.
- oracle.v17.words: words equal the encoder; the requested words; the fields re-read with positions typed again from
  the figures and checked against the text; the decode rule; distinct words, every BOP code named.
