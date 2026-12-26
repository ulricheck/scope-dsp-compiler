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
