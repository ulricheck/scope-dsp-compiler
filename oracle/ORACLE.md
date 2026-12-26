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
|validate_capture.py|Structural validator for a lab.capture.v1 exchange directory|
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
