# Oracle handoff (G1)

- Base commit: 1abe375 (branch lab/oracle)
- Paths changed: oracle/ only (CMakeLists.txt, f32exact.py, generate.py,
  make_rejected.py, rejected.json, REJECTED.md, validate_capture.py,
  make_capture_example.py, capture-example/*, tests/*, ORACLE.md, HANDOFF.md)
- Dependencies: none beyond Python 3.10+ stdlib.

## Commands

~~~bash
python3 oracle/generate.py --seed 21065 --count 1024 | sha256sum
python3 oracle/make_rejected.py --check
python3 oracle/make_capture_example.py --check
python3 oracle/validate_capture.py oracle/capture-example
LAB_JOBS=4 bash scripts/test.sh
rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release \
  && cmake --build build-release --parallel 4 && ctest --test-dir build-release --output-on-failure
~~~

## Results (TEST)

2026-12-26, Ubuntu 24.04, CMake root interpreter Python 3.11.15, GCC 13
(`CMAKE_CXX_COMPILER:FILEPATH=/usr/bin/g++-13` in both build/ and
build-release/CMakeCache.txt; build-release recreated from scratch).

- Debug (`LAB_JOBS=4 bash scripts/test.sh`, ./build): 5/5 passed
  (contract, vectors, oracle.exact, oracle.repeat, oracle.capture).
- Release (./build-release): 5/5 passed.
- `ctest -N`: 5 tests, oracle tests uniquely named oracle.exact/.repeat/.capture.
- oracle.capture exercises 24 mutated copies in a temp dir, each rejected with
  the expected reason; the committed example is untouched.

## Evidence

- Output SHA-256 seed 21065 count 1024:
  e2eb62f186d50e16f32363f8dfebf289e6cc9b647225b7b75ec972cdb7978141 (1029 rows);
  identical under Python 3.11.15 and 3.12.3.
- rejected.json: 45 rows, 11 classes, classes in REJECTED.md.
- Every row verified by exact Fraction path and an independent struct/binary64 path.

## Uncertainty

- Domain is the lab policy; no claim about SHARC flags, rounding or denormal
  handling. The machine lane may need to treat -0 * -1 (IEEE +0) as rejected,
  as here.
- Generated distribution is weighted (1/64 zero rows, 1/4 product exponent near
  ends, 1/4 near unity); not uniform over all exact products.
- Capture validator checks structure only; it does not compare signals.

## Blockers

None.

## Next check

Coordinator G2 runner: consume `generate.py --seed 21065 --count 1024` and
rejected.json; verify the SHA-256 above before use.

# Oracle handoff (G3, contract v0.2)

- Base commit: 4236c74 (main, fast-forwarded into lab/oracle)
- Paths changed (oracle/ only): ssfr_exact.py, generate_v2.py,
  make_rejected_v2.py, rejected_v2.json, REJECTED_V2.md, f32_status.py,
  tests/common_v2.py, tests/test_v2_{exact,repeat,rejected}.py,
  CMakeLists.txt (3 new CTests), ORACLE.md (G3 section), HANDOFF.md.
  G1 files unchanged; G1 hash e2eb62f1…8141 re-checked by oracle.v2.repeat.
- Dependencies: none beyond Python 3.10+ stdlib (`pow(a, -1, m)` needs 3.8+).

## Commands

~~~bash
python3 oracle/generate_v2.py --seed 21065 --count 1024 --mode ssfr   | sha256sum
python3 oracle/generate_v2.py --seed 21065 --count 1024 --mode kernel | sha256sum
python3 oracle/f32_status.py  --seed 21065 --count 1024 | sha256sum
python3 oracle/make_rejected_v2.py --check
LAB_JOBS=4 bash scripts/test.sh
rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release \
  && cmake --build build-release --parallel 4 && ctest --test-dir build-release --output-on-failure
~~~

## Results (TEST, 2026-12-26, Ubuntu 24.04, GCC 13 /usr/bin/g++-13, root Python 3.11.15)

- ssfr  (lab.ssfr.v1):       1622258eae3adf55e2aeaad914daf5b356633ee45d5cefcafbe32c30301caa14, 1042 rows (18 fixed + 1024)
- kernel (lab.gainkernel.v1): 5494fe935806ed4d6af4fe4a388b5704c704a9bb587ca12b0a7c40a53e2e449a, 1039 rows (15 fixed + 1024)
- f32 status (lab.f32status.v1): 745fd575fdfeda03eadfdeca2bd9ba6165e3c3c5a8921399f5e82ae89432b678, 1029 rows
- Same three hashes under Python 3.12.3 (`python3.12 -I`).
- rejected_v2.json: 27 rows (a = 1, b = 14, c = 12); 19 of them kernel-applicable (y >= 0).
- Debug (scripts/test.sh, ./build): 45/45 passed. Release (clean ./build-release): 45/45 passed.
  New: oracle.v2.exact, oracle.v2.repeat, oracle.v2.rejected. G1 oracle.exact/.repeat/.capture unchanged and passing.
- Mutation check (scratch copy): truncation instead of rounding, MN set for zero,
  MU region narrowed to T = 0, emulation without the fractional left shift: each
  caught by oracle.v2.exact and oracle.v2.rejected.

## Evidence

- DOC: UM (sha256 f13a9673…ef5ef) p.2-27 (signed fractional left shift),
  p.2-28 Fig. 2-2 (fraction in MR 63:32, Rn gets 63:32, 8 LSBs zero-filled),
  p.2-30/2-31 (round to nearest at bit 32), p.2-32 (fixed-point fraction:
  round-to-nearest only), p.2-34 (sticky flags), Table 2-10 p.2-35 (MV/MOS),
  Table 2-11 p.2-37 (MU/MUS). TR Rev 2.0 (sha256 2395faeb…14c69) p.B-54 flags.
- TEST: two exact methods (Fraction value split vs 80-bit MR integer emulation)
  agree on every generated, fixed and rejected row and on a 10000-pair grid.

## Manual vs DOMAIN_V2 (reported; DOMAIN_V2 implemented as written)

1. **MV width, TR vs UM (contradiction inside the manuals; DOMAIN_V2 sides with
   UM).** TR p.B-54: MV "Set if the upper bits are not all zeros … or ones
   (signed result). … For a signed result, fractional=33". UM Table 2-10
   p.2-35: signed fractional, "Upper 17 bits of MR". Minimal example:
   x = y = 0x40000000 (0.5·0.5), MR = 2^61. Upper 17 bits (79:63) are all 0 ->
   MV = 0 (UM, DOMAIN_V2 rule 5, this oracle: status 00). Upper 33 bits
   (79:47) contain bit 61 -> a literal TR reading sets MV = 1 (and MOS). The TR
   figure would flag almost every 1.31 product, so it is probably an error, but
   only hardware OBS can settle it. Affects only the MV/MOS status columns.
2. UM Table 2-10 wording "All 1s or not all 0s" is garbled (read as "not all
   0s and not all 1s", consistent with TR). No effect on the domain.
3. Citation detail, no semantic conflict: the "to nearest at bit 32" sentence
   is on UM p.2-31 (section starts p.2-30); TR p.B-54 says only "rounded", the
   bit-32 rule is from the UM. TR p.B-54 does not mention MOS/MUS for this
   instruction; UM p.2-35/2-36 couples them with MV/MU. Irrelevant in-domain.
4. Confirmed without conflict: M = 2xy placement, bits 63:32 transfer,
   zero extension, TRUNC not affecting fixed-point rounding, MN = sign
   (equal to sign of MR and of Rn in-domain because (c) excludes T = -1, F != 0),
   (a) = exactly the UM 17-bit overflow set, (c) = TR/UM MU predicate on the
   unrounded MR.

## Uncertainty

- Ties (b) and the MU region (c) remain excluded; no claim about hardware there.
- vol = 2^31-1 is not unity gain: |out| = |in| - 1 for |in| > 2^30, tie at
  |in| = 2^30 (relevant to MM-001 LINVOL hypothesis HYP-L1).
- Distribution is weighted (1/4 near-tie, 1/8 near-MU, 1/8 specials), not uniform.
- Status encoding is the lab bitmask, not ASTAT/STKY bit positions.

## Blockers

None.

## Next check

Integration: pin the three hashes above, run the kernel over every kernel row
and every kernel-applicable rejected_v2 row for I7 in {0, 1}; machine lane
compares Rn bits and the status byte. Coordinator: decide whether the TR 33-bit
MV statement needs a DOMAIN_V2 note or a hardware observation request.

# Oracle handoff (G3 follow-up: capture extra files)

- Base: main c13e7a7 (fast-forwarded). Paths: oracle/validate_capture.py,
  oracle/tests/test_capture.py, oracle/ORACLE.md, oracle/HANDOFF.md.
- Request: the mismatch lane's HANDOFF.md says a captured `vol.f32le` cannot
  be hashed, because SHA256SUMS had to list exactly the five files.
- Change:
  - The manifest may declare `extra_files: [{name, sha256, format, unit}]`
    (format f32le|json|bytes; unit is required for f32le).
  - A declared extra must exist, match its manifest sha256, and be listed in
    SHA256SUMS. f32le extras are checked for length and finiteness, json
    extras for strict JSON.
  - Undeclared files are rejected, both in SHA256SUMS and present in the
    directory. Rejecting files that are only present in the directory is new.
  - Captures without `extra_files` keep the original rules.
  - The capture-example bytes are unchanged; the SHA256SUMS sha256
    9064bdcb7ef07292d80453e483a2a5a80995e5110afc17be1c5e5a9856c5da15 is now
    pinned in oracle.capture.
- Tests (new class CaptureExtras in oracle.capture):
  - declared extras pass: vol.f32le alone, then f32le + json + bytes together;
  - undeclared extras fail: listed in SUMS only, present in the directory
    only, declared but missing from SUMS;
  - tampered extras fail: both hash errors are reported, and when SUMS is
    rehashed but the manifest is not, only the manifest-hash error remains;
  - bad declarations fail: reserved name, path name, f32le without unit, bad
    sha256, unknown format, wrong length, NaN;
  - the old example is unchanged.
- Results (TEST): `LAB_JOBS=4 bash scripts/test.sh`: 65/65 passed (GCC 13,
  Python 3.11.15). The mismatch tests that use validate_capture still pass.
- For the mismatch lane: to record Vol, write vol.f32le, add its manifest
  entry, then reseal SHA256SUMS (`seal` must include declared extras).

# Oracle handoff (contract v0.3, D-019)

- Base: main 684908e (fast-forwarded). Paths (oracle/ only): v3_exact.py,
  generate_v3.py, make_rejected_v3.py, rejected_v3.json, tests/v3_second.py,
  tests/common_v3.py, tests/test_v3_{exact,repeat,kernels}.py, CMakeLists.txt,
  ORACLE.md, HANDOFF.md. v1/v2 files unchanged (hashes re-pinned in oracle.v3.repeat).
- Independence: derived from DOMAIN_V3.md and V3-KERNELS.md only. Did not read
  machine/, decoder/, experimental/llvm-sharc/ or the asm21k/A8 fixtures.

## Results (TEST, 2026-12-27, GCC 13, Python 3.11.15; same hashes with 3.12.3)

- ops (lab.v3ops.v1): 01892e8fc7d22323c96419432d8cb2e0f774443d8d35c31c333392e29d158746, 1148 rows
- kernels (lab.v3kernels.v1): c0d7da26d7078f7a55298ae123a35737a786f303b3ba179fcc8e977e3d1a34b3, 1059 rows
- rejected_v3.json: 60 rows (operand 19, tie 12, zero 9, overflow 8, tiny 7, ssfr_a 1, ssfr_b 2, ssfr_c 2)
- Tests: oracle.v3.exact, oracle.v3.repeat and oracle.v3.kernels are new.
  `LAB_JOBS=4 bash scripts/test.sh`: 116/116 passed (3 module.* skipped by design).
- Commands: see ORACLE.md "Contract v0.3".

## Manual vs DOMAIN_V3 (reported; behaviour = DOMAIN_V3)

1. **The ties-to-even statement exists (UM p.2-8).** Quote: "If the result
   before rounding is exactly halfway between two numbers in the destination
   format (differing by an LSB), the processor rounds the result to the number
   that has an LSB equal to 0." Example: 3f800000 + 33800000 (1 + 2^-24) would
   give 3f800000, and 3f800001 + 33800000 would give 3f800002; both are
   rejected now. The statement is in the general "Data Formats" chapter.
   Whether it also covers the SSFR bit-32 tie (v0.2 class b) is not stated.
   The coordinator can lift rule 5 once the other lanes confirm.
2. **Tiny is checked before rounding (conservative, not a contradiction).**
   TR p.B-26/B-27 define AZ/AU on the post-rounded result, and TR p.B-62 MU on
   "the result". Minimal example: 3f7ffffe * 00800001 has
   e = 2^-126(1 - 2^-46) and RN(e) = 2^-126, a normal value. DOMAIN_V3 rule 3
   rejects it; on hardware it is probably 00800000 with mu = 0.
3. **The UM p.2-18 AV wording is inconsistent with TR p.B-6.** The UM says the
   ALU "sets AV and AOS whenever the XOR of the two most significant bits is
   1"; the TR says the XOR of the carries of the two most significant adder
   stages. Minimal example: add_i32 40000000 + 00000000 = 40000000. A literal
   UM reading gives av = 1 (bits 31:30 = 01); TR and DOMAIN_V3 give av = 0. I
   implemented the TR rule, which is signed overflow.
4. Minor points with no in-domain effect:
   - TR flag tables list "AU", which is not an ASTAT bit (UM Table 2-3); only
     the sticky AUS exists, and it is never set in-domain.
   - TR p.B-31 says COMP's ASTAT MSB "is the AND of AZ and AN", which is
     self-contradictory for X > Y.
   - COMP shifts CACC (ASTAT 31:24). That is not modelled, as DOMAIN_V3 says.

## Domain observations for the coordinator (behaviour as specified)

- The e = 0 rule rejects common VCV situations:
  - attenuverter or gain with att/b = +0;
  - mixer2 with a = -b;
  - muladd with a·b = -c;
  - graph_fb_comb with the comb state at rest, z = +0 (z ⊗ g = 0);
  - onepole with x = y1, i.e. a settled filter.
  Seed 21065 gives 105 rejected kernel rows of 1059 (ops: 205 of 1148).
  - **Decision for the coordinator:** whether exact zero results (e = 0 → +0)
    should become in-domain in a later contract, at least for mul and add.
- phase_acc: s = 1.0 exactly (for example 0.75 + 0.25) is rejected because
  t = 0.

## Uncertainty

- The class names (operand, zero, tiny, overflow, tie, ssfr_*) are an oracle
  convention. Rows carry only the error; classes are only in rejected_v3.json.
- The distributions are weighted toward boundaries; they are not uniform.

## Blockers

None.

## Next check

Integration: pin both hashes. Run the asm21k words for every kernel row with
I7 ∈ {0, 1} and both start statuses. Compare out, state and the full status.

# Oracle handoff (contract v0.3.1, D-021)

- Base: lab/oracle 6e7c399, merged with main 1df7a9b (fast-forward,
  `git merge --no-edit main`). Paths (oracle/ only): v3_exact.py,
  generate_v3.py, make_rejected_v3.py, rejected_v3.json, tests/v3_second.py,
  tests/test_v3_{exact,repeat,kernels}.py, ORACLE.md, HANDOFF.md.
- Independence: derived from DOMAIN_V3.md v0.3.1, D-021, HV-zero and
  V3-KERNELS.md only. I did not read machine/. integration/g3v3.py was run
  only as a black box (see Blockers).

## Changes

- Ties round to even in both exact methods. The MAX + 2^103 tie rounds to
  2^128 and is rejected as overflow, for mul (655a1700 · 59964000 =
  (2^25-1)·2^103) and add/sub. The SSFR tie (ssfr_b) is unchanged.
- mul_f32 with a +0 operand and the other operand +0 or positive gives
  00000000 with mn = mv = mu = mi = 0. With a negative other operand it is
  rejected, class `neg_zero`. Zero sums stay class `zero`.
- Fixed rows: former reject:tie and reject:zero product rows now carry their
  in-domain results, and new tie, +0 and −0 rows were added (FIXED_OPS 62 → 82,
  FIXED_KERNELS 35 → 55). rejected_v3.json has 62 rows: operand 24,
  overflow 14, tiny 7, neg_zero 6, zero 6, ssfr_a 1, ssfr_b 2, ssfr_c 2. The
  float `tie` class is gone.
- Generator: exact-tie constructions for mul (odd·2^i × odd·2^j) and add/sub
  (k odd · half ulp), a zero-product bucket in ops, and +0-gain and tie
  buckets for the 8 mul kernels. CLI, schemas and byte format are unchanged.

## Results (TEST, 2026-12-27, GCC 13, Python 3.11.15; same hashes with 3.12.3)

- ops (lab.v3ops.v1): 5cecf5a3549b4781e2fca718c85b97dd31aa56961e1dd3e9ae3b2149fd5c1927,
  1188 rows (164 fixed + 1024): 1014 ok, 174 rejected.
- kernels (lab.v3kernels.v1): 2be4cd8f8c46e5feaf27b75a7586b1f700a6d36a9e7441778e66deb0ba6fcc37,
  1079 rows (55 fixed + 1024): 1014 ok, 65 rejected.
- The per-op and per-kernel counts are in the ORACLE.md "v0.3.1 changes"
  section. Ties (down/up): mul 11/23, add 28/21, sub 7/18. There are 24 in-domain
  +0 products (3 of them +0·+0, 11 +0·y, 10 x·+0) and 13 neg_zero rows. Each
  mul kernel has 12 to 22 in-domain +0-slot rows and 8 to 24 in-domain tie rows.
- `LAB_JOBS=4 bash scripts/test.sh`: 132 of 134 pass (the 3 module.* tests are
  skipped by design). Every oracle test passes, including
  oracle.v3.exact, oracle.v3.kernels and oracle.v3.repeat. integration.v3.ops
  and integration.v3.kernels fail on the coordinator's pinned old hashes (see
  Blockers).
- Mutation checks (scratch copy) are listed in ORACLE.md. Each one is caught.

## Manual check (DOC: UM sha256 f13a9673…, TR Rev 2.0 sha256 2395faeb…)

- UM p.2-8: ties go to LSB 0, and "a result that is halfway between the
  maximum floating-point value and Infinity rounds to Infinity". I agree.
- UM p.2-35 MN: "sets MN whenever the result … is negative". So mn = 0 for
  +0. Whether −0 counts as negative is not stated, so rejecting it is correct.
- UM p.2-36 MU: "smaller than the smallest number the processor can represent"
  and "post-rounded result underflows (unbiased exponent < –126)". UM p.2-4:
  "flushes to 0 any denormal or underflow result … and generates an underflow
  exception", which concerns non-zero tiny results. I agree with mu = 0 for an
  exact +0.
- **Residual ambiguity (not a disagreement): TR p.B-62.** The MU entry says
  "Set if the unbiased exponent of the result is less than –126". Read
  literally on the +0 encoding (exponent field 0, unbiased −127), it would set
  MU. Minimal example: `F2 = F0 * F1`, F0 = 00000000, F1 = 3f800000, status in
  7ffff. The contract and the oracle give F2 = 00000000 and status 7f87f
  (mu = 0). The literal TR reading gives 7fa7f (mu = 1, and mus stays 1). This
  is HV-zero exactly; only hardware can settle it.

## Notes for the coordinator

- **The onepole note in the task is slightly off.** k = +0 is in domain only
  when d = x ⊖ y1 > 0, not whenever d ≠ 0. For d < 0, t = +0 ⊗ d is −0 and
  is rejected (neg_zero), per DOMAIN_V3 v0.3.1. Fixed rows:
  - onepole {x 40000000, k 00000000, y1 3f800000} → 3f800000;
  - onepole {x 3f800000, k 00000000, y1 40000000} → rejected.
- The same applies to graph_fb_comb g = +0 (needs z ≥ 0), z = +0 (needs g ≥ 0),
  mixer2 level = +0 (needs s > 0), and graph_att_mix level = +0.
- In-domain +0 values propagate: muladd p = +0 then o = +0 ⊕ c, which is in
  domain iff c ≠ 0. graph_att_mix p1 = p2 = +0 is a zero sum and is rejected.

## Blockers

- integration/g3v3.py (coordinator-owned) pins the v0.3 hashes 01892e8f… and
  c0d7da26…, so integration.v3.ops and integration.v3.kernels fail on this
  branch.
- I ran a scratch copy with the new pins. Its own op/kernel model is still
  v0.3 (first mismatch: mul_f32 3fc00000 · 3f800001, where the oracle gives
  3fc00002 and the coordinator model rejects; also gain_f32 +0 · 1). The pins
  and that model need the D-021 update. I did not edit integration/.

## Uncertainty

- The class name `neg_zero` is an oracle convention, as are the others. Rows
  carry only the error string.
- HV-zero (MU on +0) and HV-tie are DOC readings, not observations.

## Next check

- Coordinator: update ORACLE_V3_SHA256 and the integration model to v0.3.1.
- Then run the machine's v0.3.1 build against both outputs for I7 ∈ {0, 1}
  and both start statuses.

# Oracle handoff (contract v0.4, D-022)

- Base: lab/oracle 684b0d8, merged with main 9335a85 (`git merge --no-edit
  main`). Paths (oracle/ only): v4_exact.py, generate_v4.py,
  tests/v4_second.py, tests/common_v4.py,
  tests/test_v4_{exact,kernels,repeat,mutation}.py, CMakeLists.txt (4 new
  CTests `oracle.v4.*`), ORACLE.md (v0.4 section), HANDOFF.md. No earlier file
  changed; the v1, v2 and v3.1 hashes are re-pinned in oracle.v4.repeat.
- Independence: written from DOMAIN_V4.md, DOMAIN_V3.md v0.3.1,
  V4-KERNELS.md and D-022 only. I did not read machine/, decoder/,
  research/g21k/ or integration/*.py. The only v3 code reused is my own
  (v3_exact, v3_second, generate_v3 drawers).
- Dependencies: none beyond the Python 3.10+ stdlib.

## Commands

~~~bash
python3 -I -B oracle/generate_v4.py --seed 21065 --count 1024 --mode ops     | sha256sum
python3 -I -B oracle/generate_v4.py --seed 21065 --count 1024 --mode kernels | sha256sum
CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
~~~

## Results (TEST, 2026-12-27, GCC 13, root Python 3.11.15; same bytes with 3.12.3)

- ops (lab.v4ops.v1): 16f8a2689c64af6b8776721dba2888c71765d5064ee05c21a84b0e2cde6eb9dc,
  1104 rows (40 fixed × 2 statuses + 1024): 695 ok, 409 rejected.
- kernels (lab.v4kernels.v1): 91ab443609c5682740e445f7e78176454e72931e0414619e8944b85d2639a3a1,
  1071 rows (47 fixed + 1024): 872 ok, 199 rejected.
- Per-op and per-kernel counts, branch outcomes and the repeat_gain n
  histogram are in the ORACLE.md "Seed 21065 counts" tables. In short:
  - ops ok/rejected: mf_mul_add 172/106, mf_mul_sub 178/90, addsub_f32
    182/102, mf_mul_addsub 163/111.
  - Every component position has at least 33 rows where it is the only one
    out of domain.
  - kernels ok/rejected: mf_mac3 99/34, mf_mac3_sub 105/26, midside 113/20,
    ms_gain 100/32, clip_hi 123/12, clip_lo_gain 110/26, repeat_gain
    103/34, phase_wrap 119/15.
  - Branch outcomes (taken / not taken, in-domain rows): clip_hi 73/50,
    clip_lo_gain 63/47, phase_wrap 62/57.
  - repeat_gain n = 1..8: 14, 16, 12, 15, 10, 11, 14, 11.
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 140 tests,
  0 failed; the 3 module.* tests are skipped by design. oracle.v4.exact,
  .kernels, .repeat and .mutation are new.

## Evidence

- TEST, two methods:
  - The primary model (v4_exact: Fraction arithmetic, kernels from the
    dataflow and step formulas) and the second method (v4_second:
    integer-shift floats, flag sets, and the V4-KERNELS.md listings parsed
    and interpreted instruction by instruction with I7 ∈ {0, 1}) agree on
    every row of two seeds per mode.
  - The hand-derived fixed values (results, 7 op rows' statuses, kernel steps and
    15 kernel status pairs) are asserted against both methods.
- TEST, mutations: `oracle.v4.mutation` applies 12 mutations, listed in
  ORACLE.md. The second method catches each one, and each changes or breaks
  the generator.
- DOC: the manual confirmations are in ORACLE.md, citing UM pp. 2-10, 2-50,
  2-51, 3-17 and 3-18, and TR pp. A-45 to A-47, B-94 to B-101 and B-104.
  **No disagreement with DOMAIN_V4.**

## Notes for the coordinator

1. **V4-KERNELS.md, mf_mac3_sub: "line 7" means the 7th instruction line,
   not counting the label line.** Counting the `mf_mac3:` line, the
   multifunction is line 8 and line 7 is `F8 = F1 * F5;`. The intended line is
   clear from the dataflow. The second method parses the document, replaces
   the 7th instruction line, and asserts that the replaced line differs from
   the replacement only in the ALU operator. Consider "the 7th instruction"
   or "line 8" in the document.
2. **The skipped-path-only case cannot occur in clip_hi or phase_wrap.**
   clip_hi skips only `PASS lim`, but lim is already checked by the COMP.
   phase_wrap skips only s ⊖ 1 for s < 1, which is always nonzero and normal
   (|s − 1| ≥ 2^-24). The case is covered where the listings allow it:
   - clip_lo_gain, in domain, where only the skipped value would fail: 7
     taken rows and 10 not-taken rows (−0 product or overflow);
   - clip_lo_gain, rejected on the path taken: 9 taken rows and 7 not-taken
     rows;
   - repeat_gain, in domain, where product n + 1 (never executed) would
     overflow or be tiny: 8 rows;
   - phase_wrap s = 1.0, rejected on the executed subtraction: 8 rows.
3. **Schema details I chose; please confirm.**
   - The top-level object also carries `"mode":"v4-ops"|"v4-kernels"`, as v3
     did. DOMAIN_V4 names only "schema" and "rows".
   - Kernel slot names follow the listing "Slots:" lines. The single output
     slot is named "out".
   - `state` is `{}` (not null) for in-domain kernels without state.
4. The oracle never emits `unsupported_state`, because COMP or add_i32
   always precedes the condition in these kernels.

## Uncertainty

- The rejection class strings (`m:neg_zero`, `mf[a:zero]`, `y2:overflow`
  and so on) are internal. Rows carry only the error string.
- No cycle counts are modelled. `steps` is the executed-instruction count
  defined by DOMAIN_V4.
- The distributions are weighted toward boundaries and are not uniform.

## Blockers

None in the oracle lane. Integration does not yet pin the v0.4 hashes; there
is no integration.v4 test in this tree.

## Next check

- Coordinator: pin both hashes and run the linked V4 words in lab_machine v4
  for every kernel row with I7 ∈ {0, 1} and both start statuses. Compare out,
  state, steps and the full status.
- Run the ops rows through the runner `exec` line with the TR B-9 banks.

# Oracle handoff (contract v0.5, D-023)

- Base: lab/oracle d96a7ed, merged with main d2e7644 (fast-forward), and
  after the v0.5 commit merged again with main a1be53d (G3d harness; no
  contract file changed). Paths (oracle/ only): v5_exact.py, generate_v5.py,
  tests/v5_second.py, tests/common_v5.py,
  tests/test_v5_{ops,kernels,repeat,mutation}.py, CMakeLists.txt (4 new
  CTests `oracle.v5.*`), ORACLE.md (v0.5 section), HANDOFF.md. No earlier
  file changed.
- Independence: written from DOMAIN_V5.md, DOMAIN_V4.md, DOMAIN_V3.md
  v0.3.1, V5-KERNELS.md and D-023 only. I did not read machine/, decoder/,
  research/g21k/ or integration/*.py.
- v4 on the merged tree: V4-KERNELS.md now lists mf_mac3_sub in full.
  tests/v4_second.py parses it without change (the "line N replaced" branch
  is now unused); oracle.v4.* pass and both v4 hashes are unchanged
  (re-pinned in oracle.v5.repeat with the v1 to v3.1 hashes).
- Dependencies: none beyond the Python 3.10+ stdlib.

## Commands

~~~bash
python3 -I -B oracle/generate_v5.py --seed 21065 --count 1024 --mode ops     | sha256sum
python3 -I -B oracle/generate_v5.py --seed 21065 --count 1024 --mode kernels | sha256sum
CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
~~~

## Results (TEST, 2026-12-27, GCC 13, root Python 3.11.15; same bytes with 3.12.3)

- ops (lab.v5ops.v1): 723ce5949d55254883831bcffee75f4282871bb7fe56919c70b35f1193183474,
  1136 rows ((40 v4 + 16 overlap) fixed × 2 statuses + 1024): 674 ok, 462 rejected.
  - In-domain overlap rows: mf_mul_add 104 (m=a), mf_mul_sub 108 (m=a),
    mf_mul_addsub 110 (m=a 63, m=s 47). Discarded product +0 / negative /
    positive: 30/28/46, 23/39/46, 38/30/42.
  - Overlap rows rejected by the discarded product only: 33, 29, 28.
  - Plain (none) ok/rejected: mf_mul_add 76/43, mf_mul_sub 59/46,
    mf_mul_addsub 49/41, addsub_f32 168/116.
- kernels (lab.v5kernels.v1): 8018e41f783d739b3633307b4bb57f983b0f17145319dfd9c05bf90aed5a5b1d,
  1053 rows (29 fixed + 1024): 821 ok, 232 rejected.
  - clip_hi_pc 326/23: taken (8 steps) 183, not taken (9) 143.
  - repeat_gain_pc 295/55: n = 1..8: 37 43 32 32 43 30 41 37.
  - mf_overlap 200/154: rejected by the discarded product only 50;
    t < 0 ≤ d 32 and d < 0 ≤ t 40 (an-OR); product +0/neg/pos 21/79/100;
    d ≠ x by rounding 82; steps 9.
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` on the merged tree
  (main a1be53d): 167 tests, 0 failed; the 3 module.* tests are skipped by
  design. integration.v5 configures as blocked (missing decoder/machine/g21k
  v5 files), so only integration.v5.selftest runs. oracle.v5.ops,
  .kernels, .repeat and .mutation are new.

## Evidence

- TEST, two methods: the primary model (v5_exact on v4_exact) and the second
  method (v5_second: register-level write precedence; the V5-KERNELS.md
  listings parsed with `JUMP (PC, lbl)` encoded and decoded as a 24-bit
  RELADDR, interpreted with I7 ∈ {0, 1} and both start statuses) agree on
  every row of two seeds per mode, including `written`.
- TEST, mutations: `oracle.v5.mutation` applies 9 mutations (listed in
  ORACLE.md); each is caught by the second method and changes or breaks the
  generator.
- TEST, jump facts: RELADDR fields 000002/fff18c (clip_hi_pc), ffffff/fff18a
  (repeat_gain_pc), fff18c (mf_overlap); range check only on a taken jump;
  the P + 1 reading breaks clip_hi_pc.
- DOC: TR pp. A-47, A-59, A-61; UM pp. 2-10, 3-17 (quotes in ORACLE.md).
  **No disagreement with DOMAIN_V5.**

## Notes for the coordinator

1. Not a disagreement: the manuals do not say whether a lower-precedence
   (discarded) product still raises flags or is still subject to its
   exceptions. The contract keeps it checked and flag-setting, and so does
   the oracle. A row that would separate the readings:
   `mf_mul_add m=a xm=bf800000 ym=00000000 xa=3f800000 ya=3f800000` is
   rejected here (−0 product); "discarded products are not checked" would
   give a = 40000000. Worth adding to HV-pcrel's hardware session.
2. Schema choices, please confirm: row key order is the v4 order with
   `overlap` after `status_in` and `written` after `result`; `written` keeps
   the result key order; addsub_f32 rows always carry `overlap: "none"`; the
   top level carries `"mode":"v5-ops"|"v5-kernels"` as before.
3. In mf_overlap both multifunction lines compute the same a ⊗ b, so the
   first product check already decides the domain; a model that dropped only
   one of the two checks is indistinguishable on any input.

## Uncertainty

- HV-pcrel: the reference point P is DOC by analogy plus assembler OBS, not
  a hardware observation.
- The distributions are weighted toward boundaries and are not uniform.

## Blockers

None in the oracle lane. integration G3d is blocked on decoder/cases_v5.tsv,
decoder/src/decode_v5.cpp, machine/NOTES_V5.md and the research/g21k v5
fixtures, so the oracle output has not yet been compared with the machine.

## Next check

- Coordinator: pin both hashes, run the linked V5 words in lab_machine v5
  for every kernel row with I7 ∈ {0, 1} and both start statuses, and run the
  ops rows through `exec` with registers chosen per `overlap`.

# Oracle handoff (contract v0.6, D-024)

- Base: lab/oracle b57eaff, fast-forwarded to main 6f1a2a5 (contract v0.6).
  Paths (oracle/ only): v6_exact.py, generate_v6.py, tests/v6_second.py,
  tests/common_v6.py, tests/test_v6_{ops,kernels,repeat,mutation}.py,
  CMakeLists.txt (4 new CTests `oracle.v6.*`), ORACLE.md (v0.6 section),
  HANDOFF.md. No earlier file changed.
- Independence: written from DOMAIN_V6.md (+ V5/V4/V3.1), contract_v6.hpp,
  V6-KERNELS.md, D-024 and the manuals. I did not read machine/, decoder/,
  research/g21k/ or integration/*.py.
- Dependencies: none beyond the Python 3.10+ stdlib.

## Commands

~~~bash
python3 -I -B oracle/generate_v6.py --seed 21065 --count 1024 --mode ops     | sha256sum
python3 -I -B oracle/generate_v6.py --seed 21065 --count 1024 --mode kernels | sha256sum
CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
~~~

## Results (TEST, 2026-12-27, GCC 13, root Python 3.11.15; same bytes with 3.12.3)

- ops (lab.v6ops.v1): a05b382a07110e0739284b8cd9b0901da0bee2a178b4c575e07d2dcb86c6bfad,
  1058 rows (34 fixed + 1024): 776 ok, 68 bad_sequence, 150 unsupported_state,
  64 unsupported_number. Per op ok/bad_seq/state/number: rts 181/16/45/22,
  jump_pc6 206/15/27/16, call_pc6 178/18/39/26, call 105/13/19/0,
  call_pc 106/6/20/0.
- kernels (lab.v6kernels.v1): f561a0a00ebf2379f26b3cd4d709c39bcb3178bde6498614ffe9f42290ba4fcc,
  1040 rows (16 fixed + 1024): 809 ok, 231 rejected. call_gain 206/53;
  nest_db 177/84 (16 steps 75, 17 steps 102); loop6 185/75 (n = 1..8:
  31 14 29 20 18 26 21 26); cond_call 241/19 (taken 105, not taken 136).
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` on main 6f1a2a5 plus
  this change (root Python 3.11.15): 195 tests, 0 failed; the 3 module.*
  tests are skipped by design. oracle.v6.ops, .kernels, .repeat and
  .mutation are new; oracle.v6.repeat re-pins the v1 to v5 hashes (9).

## Ops schema keys (lab.v6ops.v1, in row order)

Inputs: `op cond delayed else cop imm regs in status_in stack_in slots_in
target_in pc`. Outcome: `status taken computed result written status_out
stack_out next`, with `next = {pc, slots, target}`. Types and meanings in
ORACLE.md ("lab.v6ops.v1 row"). Addresses: pc, imm, target_in and next.* as
hex8 (uint32 like Machine::pc); stack entries hex6 (runner `stk=`).

## Evidence

- TEST, two methods: v6_exact (DOMAIN_V6 §3 order, dataflow kernels) and
  v6_second (transactional CPU, decision table, explicit PC stack; the
  listings parsed, labels resolved, Type 8 / Type 9 by the text convention,
  fields assembled and decoded) agree on every row of ops seeds 21065 and 7
  and kernels seeds 21065 and 3 (512).
- TEST, mutations: 11, all caught by the second method and changing or
  breaking the generator (list in ORACLE.md), including the six requested.
- TEST, listing facts: fields call_gain 009007 / fff18e, nest_db 7 / 4,
  loop6 3e, cond_call 7 / 3; max_depth 1 / 2 / 0 / (1 or 0); the stack is
  empty at the end of every ok run.
- DOC: TR pp. A-47, A-48, A-49, A-50, A-51, A-55, A-56; UM pp. 3-18, 3-19,
  3-20, 3-22, 3-24, 3-54 (quotes in ORACLE.md). **No behavioural
  disagreement with DOMAIN_V6.**

## Notes for the coordinator

1. Citation only: DOMAIN_V6 §3 cites UM p. 3-21 for "no branch in a delay
   slot"; in the PDF the bullet "You cannot have a jump, call, or return after
   a jump in a delay branch" is on p. 3-22 (PDF page 124), the list header on
   p. 3-20.
2. Citation only: DOMAIN_V6 §2 cites UM p. 2-10 for the condition reading the
   old status; that page is about Register File read/write order. The rule
   follows from TR pp. A-48/A-55 (ELSE compute "performed only if the
   condition specified is false"), so no change is needed.
3. Not stated in DOMAIN_V6: a not-taken branch (or any step) at
   P = 0xffffff gives pc = 0x01000000; the oracle reports
   `next.pc = "01000000"` (3 rows at seed 21065), e.g. `call_pc6 lt`, not
   taken, `pc = 00ffffff`. Please confirm or exclude.
4. Not stated: execute() on an out-of-scope Instruction (ELSE with TRUE or
   with cop = nop, a compute without ELSE under a condition, or a compute on
   call/call_pc). The oracle emits no such rows and its models raise
   ValueError; the decoder side is `unsupported`.
5. STKY PCFL/PCEM (UM p. 3-54) are outside the Status projection, so a
   hardware STKY compare would differ on the first push/last pop. Note for
   HV sessions.
6. Schema choices to confirm: `delayed`/`else` as 0/1, `taken`/`computed` as
   JSON booleans; `result` null and `written` {} when the compute did not
   run; on error every outcome key except `status` is null; `regs` lists only
   the fields cop uses.

## Uncertainty

- HV-pcrel (P as the branch's own address, now also for 6-bit RELADDR) and
  HV-par stay open; the rows follow the contract.
- Distributions are weighted toward edges and are not uniform.

## Blockers

None in the oracle lane. The oracle output has not been compared with the
machine (no integration.v6 harness yet).

## Next check

- Coordinator: pin both hashes; run every ops row through `exec` with the
  `in` registers, `stack`, pending state and pc set, compare the outcome
  keys; run the linked V6 words for every kernel row with I7 ∈ {0, 1} and
  both start statuses, comparing out, steps, statuses and max_depth.

# Oracle handoff (contract v0.7, D-025)

Base: main 82f47d9 (contract v0.7 d59c444 plus the DOMAIN_V7 §2 field-check
amendment), merged into lab/oracle at b8fb179 by fast-forward. Computed only
from include/lab/DOMAIN_V7.md (and V6..V3.1 through it),
include/lab/contract_v7.hpp, integration/kernels/V7-KERNELS.md and the
manuals. Nothing in decoder/, machine/, research/g21k/ or integration/*.py
was read.

## Paths changed

oracle/v7_exact.py, oracle/generate_v7.py, oracle/tests/v7_second.py,
oracle/tests/common_v7.py, oracle/tests/test_v7_{ops,kernels,repeat,mutation}.py,
oracle/CMakeLists.txt, oracle/ORACLE.md, oracle/HANDOFF.md.

## Commands

~~~bash
python3 -I -B oracle/generate_v7.py --seed 21065 --count 1024 --mode ops     | sha256sum
python3 -I -B oracle/generate_v7.py --seed 21065 --count 1024 --mode kernels | sha256sum
CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
~~~

## Results (TEST, 2026-12-27, GCC 13, root Python 3.11.15; same bytes with 3.12.3)

- ops (lab.v7ops.v1): e56aa39358d49a83a3e68469fbffcedd07975179e060c1d5d05386d94ace4bd3,
  1069 rows (45 fixed + 1024): 521 ok, 22 unsupported, 6 bad_register,
  53 bad_sequence, 467 unsupported_state. Per op: do_lce 159 ok / 13 / 0 / 28 / 237,
  do_lce_r 148 / 9 / 6 / 25 / 230, step_end 214 ok.
- kernels (lab.v7kernels.v1): d6e0ebe0072e39bf956a9828a7fb67154165ca2e8b3217bbbe228eba1d931486,
  1041 rows (17 fixed + 1024): 734 ok, 236 unsupported_number,
  71 unsupported_state. pow_loop 170/47/46 (n = 1..8: 28 18 30 11 25 21 26 11);
  two_step 197/61/0; nest_acc 177/59/25 (m = 1..6: 36 33 27 28 22 31);
  mf_loop 190/69/0.
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` on main 82f47d9 plus
  this change (root Python 3.11.15): 232 tests, 0 failed; the 3 module.*
  tests are skipped by design. oracle.v7.ops, .kernels, .repeat and
  .mutation are new; oracle.v7.repeat re-pins the v1 to v6 hashes (11).

## Ops schema keys (lab.v7ops.v1, in row order)

Inputs: `op imm count rx in pc stack_in loops_in slots_in`. Outcome:
`status stack_out loops_out next`, with `next = {pc, slots, target}` (slots
always 0, target null). imm, count, pc and next.pc are hex8; stack entries
hex6 (bottom first); loops `{"end": hex6, "remaining": hex8}`, outermost
first; rx an int; `in` = `{"R<rx>": hex8}` for do_lce_r, else `{}`. On error
every outcome key except `status` is null. step_end rows use imm = count =
`00000000`, rx 0, in `{}`, slots_in 0, pc = the innermost end. Full table in
ORACLE.md ("lab.v7ops.v1 row").

## Evidence

- TEST, two methods: v7_exact (§2 check order, §3 loop test, dataflow
  kernels) and v7_second (loop records reading the top-of-loop from the PC
  stack, transactional DO, interval nesting test; listings parsed, RELADDR
  assembled and decoded, explicit PC and loop stacks) agree on every row of
  ops seeds 21065 and 7 and kernels seeds 21065 and 3 (512).
- TEST, mutations: 15, all caught by the second method and changing or
  breaking the generator, including the requested ones (n + 1 / n − 1
  passes, end = P + 1 + rel, inner pop pops outer, nesting limit off by one,
  count 0 accepted).
- TEST, listing facts: RELADDR fields pow_loop 1, two_step 2, nest_acc 5 / 1,
  mf_loop 3; both stacks empty at the end of every ok run.
- DOC: TR pp. A-58, A-59; UM pp. 3-21, 3-24…3-29, 3-31…3-37 (quotes in
  ORACLE.md). **No behavioural disagreement with DOMAIN_V7.**

## Notes for the coordinator

1. Redundant rule (no row can isolate it): with e > P, the nesting rule
   e ≤ e_out − 3 already implies P ≤ e_out − 4, so "P ≤ e_out − 3" never
   decides a row. Minimal example: outer loop b_out = 0x201, e_out = 0x220;
   `do_lce` at P = 0x21d (= e_out − 3, the P limit) needs e ≥ 0x21e, which
   breaks e ≤ 0x21d. Rows at P = e_out − 3 are present and rejected (by the
   e rule). A mutation dropping the P rule would not be caught by any input.
2. `max_depth` in lab.v7kernels.v1 counts the PC stack entries the DOs push
   (pow_loop 1, two_step 1, nest_acc 2, mf_loop 1), since Machine::pc_stack
   holds them. V7-KERNELS.md states only max_loops; please confirm.
3. As in v0.6 note 3: step_end at e = 0xffffff on the last pass gives
   `next.pc = "01000000"` (one fixed row); the following step would be
   bad_address. Please confirm or exclude.
4. Citations only: the General Restrictions DOMAIN_V7 cites as UM
   pp. 3-26/3-27 are on p. 3-27 in this PDF; the loop address stack pop "two
   instructions before the end of the last loop iteration" is on p. 3-33
   (DOMAIN cites pp. 3-34/3-35, where the counter-stack version is).
5. UM p. 3-21 actually describes the hardware result of a DO in a delay slot
   (the loop runs and the jump target is lost); bad_sequence is the right
   lab exclusion, but this is a defined hardware behaviour, not an undefined
   one, should an HV session ever test it.
6. The amendment in 82f47d9 (all other DO fields at their defaults) needs no
   rows: the oracle emits only cond = always, no delay, no compute and
   rx = 0 on do_lce / count = 0 on do_lce_r. The few field rows kept (imm ≥
   2^24, DATA ≥ 2^16, rx 16–31, also inside a delay slot) test the "fields
   before bad_sequence" order.

## Uncertainty

- HV-lcnt (CURLCNTR and the loop stack change at e − 2 on hardware) and
  HV-pcrel stay open; the rows follow the contract model.
- Distributions are weighted toward edges and are not uniform; ops rows
  are 49% ok.

## Blockers

None in the oracle lane. Not yet compared with the machine (the G3f harness
draft on main was not read).

## Next check

- Coordinator: pin both hashes; for each ops row set `stack`, `loops`,
  pending slots, pc and the `in` register, then `exec` the DO (or a NOP at pc
  for step_end) and compare status, stk, lstk and pc; run the linked V7 words
  for every kernel row with I7 ∈ {0, 1} and both start statuses, comparing
  out, steps, statuses, max_depth, max_loops and the error class.

# Oracle handoff (contract v0.8, D-027)

- Base commit: cc84bde, then main e69634b merged (DOMAIN_V8 §4 amendment:
  TRUNC of −1 < v < 0 unsupported_number, HV-truncneg; scale checked first),
  then main a0a6dfe merged (DOMAIN_V8 §1: execute() ignores unused register
  fields; only a used field > 15 is bad_register)
- Paths changed (oracle/ only): v8_exact.py, generate_v8.py,
  tests/v8_second.py, tests/common_v8.py,
  tests/test_v8_{ops,kernels,repeat,mutation}.py, CMakeLists.txt (4 new
  CTests oracle.v8.ops, .kernels, .repeat, .mutation), ORACLE.md (v0.8
  section), HANDOFF.md. No earlier file changed.
- Dependencies: none beyond Python 3.10+ stdlib.
- Not read: machine/, decoder/, research/g21k/, integration/*.py.

## Commands

~~~bash
python3 -I -B oracle/generate_v8.py --seed 21065 --count 1024 --mode ops     | sha256sum
python3 -I -B oracle/generate_v8.py --seed 21065 --count 1024 --mode kernels | sha256sum
CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
~~~

## Results (TEST, 2026-12-27, GCC 13; same bytes with Python 3.11.15 and 3.12.3)

- ops (lab.v8ops.v1): 3d0cba3e1ea1cc66532f09b51ada00708a3f97d9df0a0e768b570b7593385b6e,
  1338 rows (314 fixed + 1024): 965 ok (825 computed, 140 condition false),
  0 unsupported, 84 bad_register, 170 unsupported_state, 119
  unsupported_number (8 of them TRUNC of −1 < v < 0). The 15 rows with a
  nonzero unused field (the former 14 "unsupported" rows plus abs with
  ry = 31) now give 12 ok, 1 condition false, 1 bad_register (not_i32 rx = 16,
  ry = 17 ignored), 1 unsupported_number (invalid operand). Per-op table in ORACLE.md.
- kernels (lab.v8kernels.v1): f8a40694660b9eb36d6403e28c16c2e3d72c34debc25cb4ade08db700117b1f2,
  1056 rows (32 fixed + 1024): 855 ok, 201 unsupported_number. cvt_gain
  223/43, clamp_i 215/47, carry64 260/0, rect_lim 157/111 (41 by the
  TRUNC rule).
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` on main a0a6dfe plus
  this change (root Python 3.11.15): 274 tests, 0 failed; the 3 module.*
  tests are skipped by design. oracle.v8.ops, .kernels, .repeat and
  .mutation are new.

## Ops schema keys (lab.v8ops.v1, in row order)

Inputs `op cond rn rx ry in status_in`; outcome `status computed result
status_out`. rn/rx/ry ints; `in` = `"R<k>"` -> hex8 for every register read
(rx, then ry where used; each index once; only ≤ 15); status hex5. `result`
`{"R<rn>": hex8}`, `{}` for comp_i32 or a false condition. On error all
outcome keys but `status` are null. Unused fields are ignored (DOMAIN_V8 §1,
a0a6dfe: COMP's rn, ry of the one-operand forms); no row is `unsupported`.
Errors: `bad_register` (a used field > 15), `unsupported_state`, `unsupported_number`. No bad_sequence (rows
have no delay-slot state).

## Evidence

- TEST, two methods: v8_exact (Fraction values) and v8_second (integer
  shifts, adder bit formulas, CLIP as a clamp; listings parsed and executed)
  agree on every row of ops seeds 21065 and 7 and kernels seeds 21065 and 3.
- TEST, 27 mutations caught (incl. TRUNC accepts −1 < v < 0) (FLOAT RN vs RZ, FIX ties up / to odd, TRUNC
  toward −∞, sub AC as borrow, sub_ci/add_ci carry, AV formula, aos, af of
  FIX and FLOAT, ±2^31 / 2^-126 / 2^128 bounds, scale 128, CLIP −2^31, COMP and
  MIN unsigned, ABS AS, NEG +0, MIN/MAX swap, false-condition domain check,
  nonzero unused field rejected, rect_lim PASS, cvt_gain scale).
- TEST, oracle.v8.repeat re-pins the 13 v1–v7 hashes unchanged.
- DOC: TR pp. B-3…B-5, B-7…B-11, B-18…B-25, B-32, B-33, B-39…B-41, B-47,
  B-48; UM pp. 1-13, 2-5, 2-7, 2-8, 2-15, 2-18, 2-19, 2-33, 5-11 (quotes in
  ORACLE.md).

## Manual vs DOMAIN_V8 (reported; behaviour = DOMAIN_V8)

1. **TRUNC of a small negative value. Resolved: DOMAIN_V8 e69634b excludes
   TRUNC of −1 < v < 0 (HV-truncneg); fixed rows TRUNC −0.5, −0.75 BY 0 and
   −2^-126 BY 125 rejected, TRUNC −1.0 → −1, FIX −0.5 → 0, FIX −0.75 → −1.**
   Original report: TR p. B-39:
   "All positive underflows return zero (0). Negative underflows that are
   rounded-to-nearest return zero (0), and negative underflows that are
   rounded by truncation return –1 (0xFF FFFF FF00)." DOMAIN_V8: TRUNC
   rounds toward zero. If "underflow" means |v| < 1 and "rounded by
   truncation" includes the TRUNC instruction, minimal example
   `R0 = TRUNC F1` with F1 = 0xbf000000 (−0.5): contract 0x00000000
   (az = 1); this TR sentence would give 0xffffffff (an = 1). The same page
   says "The TRUNC operation always truncates toward 0", and −1 matches the
   FIX-with-TRUNC=1 rounding "towards –Infinity", so I read the sentence as
   describing FIX under TRUNC = 1 (out of scope). The oracle has fixed rows
   `trunc -0.5` and `trunc -1.5` (→ −1); an HV check of TRUNC −0.5 would
   settle it.
2. **Wording only, UM p. 2-18:** "For fixed-point results, the ALU sets AV
   and AOS whenever the XOR of the two most significant bits is 1." Read
   literally (result bits 31 and 30) this would set AV for
   `R0 = R1 - R2` with R1 = 0x40000000, R2 = 0 (no overflow). TR pp. B-7…B-9
   say "carries of the two most significant adder stages"; DOMAIN_V8 and the
   oracle follow the TR (AV = 0 there).
3. **Wording only, TR p. B-11:** the CACC MSB "is set if the X operand is
   greater than the Y operand (its value is the AND of AZ and AN)"; AZ ∧ AN
   cannot both hold after COMP. CACC is not modelled, so no row depends on it.
4. FIX/TRUNC and FLOAT (TR pp. B-40, B-41) do not list AF at all; af = 1 is
   the HV-cvtaf reading of UM p. 2-19, as DOMAIN_V8 states.

## Notes for the coordinator

1. carry64 has no rejected rows by construction ("Every input is in
   domain"), so "both ok and rejected rows per kernel" holds for the other
   three only.
2. rect_lim's q always has ≤ 24 significant bits, so its FLOAT is exact; the
   RZ-vs-RN difference is exercised in cvt_gain (fixed row x = 0x7fffffff,
   g = 1.0: RZ gives out 0x7fffff80; RN would give 1.0 and FIX would reject
   2^31) and in the ops rows.
3. Scale check order (confirmed in DOMAIN_V8 e69634b): the `_by` forms reject s ∉ [−128, 127] even when the
   operand is +0 or 0 (`fix +0 by 128`, `float 0 by 128` are
   unsupported_number).
4. FIX results that are 0 from a negative v (−0.5 → 0) have an = 0,
   az = 1 (an = "r < 0"); TRUNC never gives such a 0 now.
5. rect_lim: the TRUNC rule rejects y · 2^s in (−1, 0), e.g. x = −0.5,
   lim = 1, s = 0 (41 kernel rows).

## Uncertainty

- HV-sub, HV-fixtie, HV-cvtaf and HV-float40 stay open; rows follow the
  contract readings.
- Distributions are weighted toward edges and are not uniform.

## Blockers

None in the oracle lane.

## Next check

- Coordinator: pin both hashes; for each ops row set the registers in `in`
  and the status, `exec` the op with cond/rn/rx/ry, and compare status,
  the written register (or none) and status_out; run the linked V8 words for
  every kernel row with I7 ∈ {0, 1} and both start statuses.

# Oracle handoff (A8 kernels, lab.a8kernels.v1)

- **Base commit:** b00f9f9 (main, fast-forwarded into lab/oracle).
- **Paths changed (oracle/ only):**
  - new: a8_exact.py, generate_a8.py, A8-KERNELS-SCHEMA.md, a8/*.tsv (14)
    and a8/MANIFEST.sha256, tests/a8_second.py, tests/common_a8.py,
    tests/test_a8_{rows,second,mutation}.py;
  - edited: CMakeLists.txt (3 CTests), ORACLE.md (a pointer section) and
    HANDOFF.md.
  - No older file or output changed. The v1–v8 hashes are still pinned by
    oracle.v8.repeat, which passes.
- **Dependencies:** none beyond the Python 3.10+ stdlib.

## Commands

~~~bash
python3 -I -B oracle/generate_a8.py --seed 21065 --count 150 --check oracle/a8   # exit 0
python3 -I -B oracle/generate_a8.py --seed 21065 --count 150 --stats
(cd oracle/a8 && sha256sum -c MANIFEST.sha256)
CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
ctest --test-dir build -R 'oracle\.a8\.' --output-on-failure
~~~

## Results (TEST, 2026-12-27, GCC 13, Debug)

- **Lane tests:** oracle.a8.rows, oracle.a8.second and oracle.a8.mutation
  pass, run alone and in the full run.
- **Full run:** `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` gave
  100% passed, 0 failed out of 336.
  - The three `module.*` tests were skipped by design, as on the base.
  - The first full run had one failure: a wrong hand value of mine in
    test_a8_second, shaper2 `edge:tie`. I had expected 0x40700001. The row
    holds 0x40700002, which is correct: x·k = 1.5 + 1.5 ulp is a tie and
    rounds to even, +2 ulp. I fixed the hand value; no row changed.

| kernel | rows | ok | ok_or_rejected | rejected |
|---|---|---|---|---|
| clip_knee | 172 | 146 | 8 | 18 |
| clip_knee_abs | 172 | 150 | 4 | 18 |
| comp_knee | 168 | 141 | 14 | 13 |
| biquad | 157 | 125 | 0 | 32 |
| ms_width | 158 | 126 | 0 | 32 |
| pow_n | 170 | 151 | 0 | 19 |
| smooth8 | 158 | 127 | 0 | 31 |
| decay_nest | 158 | 146 | 0 | 12 |
| shaper2 | 158 | 121 | 0 | 37 |
| q31_pan | 192 | 151 | 0 | 41 |
| iclamp | 164 | 146 | 0 | 18 |
| phase64 | 158 | 158 | 0 | 0 |
| rect_limit | 166 | 121 | 14 | 31 |
| quant | 187 | 109 | 11 | 67 |
| total | 2338 | 1918 | 51 | 369 |

- **Ties:** rows whose non-rejected evaluation contains at least one
  binary32 or FIX halfway case (`--stats`):
  - clip_knee 31, clip_knee_abs 28, comp_knee 17;
  - biquad 41, ms_width 60, pow_n 3, smooth8 66, decay_nest 15, shaper2 31;
  - q31_pan 52, quant 78.
- **Error class:** every rejected row is `unsupported_number`.
- **Manifest** (`a8/MANIFEST.sha256`; the sha256 of the manifest file itself
  is printed by `sha256sum oracle/a8/MANIFEST.sha256`):

~~~
375454bbf4f668bbe4bbcac91b732ff199dac62885b13020b2b453b81c7a349a  biquad.tsv
eb0acdfa5fd54f06de926e964e68bfc17c0cc7c726262b47584dbd51bb2f3d82  clip_knee.tsv
0492ef73bf5dc6fb0f6ec0bb0cf2552d906b91424a0aa50af5514ab44861ac36  clip_knee_abs.tsv
14d75ecbc646cc8fa6b2d9b60776893703d5ec80199c25a2fe773b6872006714  comp_knee.tsv
fbbd547782f3cdeb24be59cdcdf1b9dd89822c715a964cbf772fac43262ff23e  decay_nest.tsv
deb741127189997143f039ee9c86fbad917ccc06eb5799acc5083d18f227fc04  iclamp.tsv
0bd7f2c8216952eb1029de9c3f2d6f688638122a4631ac190ffa672441dcd301  ms_width.tsv
ebb3e3e0e5353f9c995868abc7317b5ae91f0a0f1bf01791eced21edc61023bd  phase64.tsv
58fece6212c05c64ad803abb8b395308b7d08e48bf3de67f1000d59d44656482  pow_n.tsv
0cdc19586c2b80ba711e17c42e83f5ff6c9edb46f7ef8e07e8f2c2d53f9f0551  q31_pan.tsv
111246498036584cc4d52a19d28c8fb4c40928041f29ed965ba89012f6c43f70  quant.tsv
ded6529f913f3b93a17cf5ee9d795d8bcbb1680e7f84cfa9151f1098526d36bf  rect_limit.tsv
a796842aaefeef8fbfbcfac3e199461720e73b9a94d0178673d68fbf2753d805  shaper2.tsv
26529525377805b061e55c6787e7f6be7cbdf207de22c3acf6dc5a399754d24b  smooth8.tsv
~~~

## Tests

- **oracle.a8.rows:**
  - the writer runs twice with the CMake interpreter, then with python3.11
    and python3.12; all four trees are byte-identical to `oracle/a8`;
  - `--check` passes and the manifest digests match;
  - schema checks:
    - the slot comment lines equal the `.abi` manifests;
    - header and column order, and hex8 values;
    - no duplicate input row, and every row has a valid outcome and error;
    - each kernel has ≥ 150 rows and ≥ 100 `ok` rows;
    - the HANDOFF domain-edge tags are present.
- **oracle.a8.second:**
  - the integer method agrees on every committed row (outcome and every
    output word);
  - the two methods also agree on seed 3, 60 rows per kernel;
  - 26 fixed rows are checked against hand values;
  - both methods detect abs(INT_MIN) as C UB.
- **oracle.a8.mutation:** 27 mutations, all caught:
  - 25 are model mutations of a8_exact.py. Each mutant disagrees with the
    second method on 2…157 committed rows and changes the TSV bytes.
    iclamp_unsigned also trips a generator assertion.
  - 2 are writer mutations of generate_a8.py: the bytes change.
  - The mutations cover:
    - the clip_knee arm and compare;
    - unselected-arm probing (comp_knee, rect_limit, quant, and all arms);
    - biquad reassociation and state shift; shaper2 reassociation;
    - the ms_width output sign;
    - the pow_n guard 65534; smooth8 with 7 steps; decay_nest with an inner
      count of 2;
    - q31_pan: FLOAT RN instead of RZ, FIX scale 30, sh not negated;
    - iclamp: mask, `>=` select, unsigned compare;
    - phase64: no carry, det added;
    - rect_limit: env with MIN;
    - quant: fptosi as FIX, a clamp of 2²⁴ − 1, the 0.75 constant, `>=`
      knee.
  - Each mutant is a temporary copy of oracle/*.py (tempfile, deleted
    afterwards). The committed files are never modified, and no mutant is
    committed.
  - I also ran it by hand with
    `TMPDIR=<scratch>/oracle-a8`;
    (the log stayed in a scratch directory, not committed).

## Evidence

- [TEST] Two independent exact computations agree on all 2338 committed rows
  and on the seed-3 rows: Fractions through v3/v8_exact, and pure integer
  bit manipulation in tests/a8_second.py, which imports no oracle module.
  Byte-identical under Python 3.11 and 3.12.
- [DOC] Semantics come only from the kernel C sources, the .abi manifests,
  experimental/llvm-sharc/HANDOFF.md (input domains), IR-SUBSET-V8.md §3–§4
  (builtins, fptosi → TRUNC, sitofp → FLOAT) and DOMAIN_V3…V8.
- Not read or used: the sharc-kc interpreter, the native harness
  (tests/host_kernels.cpp), expected/*.s, expected/*.tsv, the decoder and
  the machine.
- [HYP] The rows are not yet compared with the lab machine or the assembler
  words. That is the coordinator's three-way check.

## Uncertainty (read before the three-way check)

- **ok_or_rejected (new class).** For 51 rows, C executes only in-domain
  operations, but the arm it does not select contains an out-of-domain one.
  - The listing decides the result:
    - an IF-conditional compute or a real branch gives the outputs;
    - evaluating both select values rejects.
  - Example: the coordinator's suggested rejection "rect_limit with in = +0"
    is **not** a C-guaranteed rejection. `x < 0.0f ? -l : l` selects `l`,
    and the HANDOFF listing uses `IF LT F3 = -F3`, so the false condition
    performs no domain check (DOMAIN_V8 §5). Only the sharc-kc IR
    interpreter's unconditional fneg marks it out of domain. These rows are
    `ok_or_rejected` with the C outputs.
  - in = −0 is `rejected`: ABS operand outside N0.
- **quant fptosi.** I followed IR-SUBSET-V8 §3 (fptosi → TRUNC with the
  HV-truncneg domain). C itself defines `(int)(-0.5f)` as 0, but the rows
  say `rejected`. |x| ≥ 2³¹ is C UB, and `__sharc_fix(x)` is out of domain
  on the same value, so those rows are `rejected` too.
- **iclamp abs(INT_MIN).** It is C UB. Such inputs are not drawn, although
  the listing (0 − d, MAX) would give INT_MIN.
- **pow_n with the guard false.** `out = in` involves no float op, so g and
  in may be anything for C. The draws keep `in` valid, so a listing that
  copies with PASS does not matter. g = NaN with n = 0 is `ok`.
- **Speculation assumption.** `ok` assumes the listing executes only
  operations of the C source, possibly from both arms. A listing that
  introduces new float operations (none expected under strict FP) could
  still reject.
- **I7 and slot layout.**
  - A row is I7-independent: sync slots at addr + I7, params and state at
    addr, as in MEMORY-MODEL.md.
  - State outputs are the new values at addr (biquad x1' x2' y1' y2',
    smooth8 state', phase64 ph_lo' ph_hi', rect_limit env').
  - clip_knee_abs uses clip_knee.abi, because there is no
    clip_knee_abs.abi.
- **No status, steps or stack depth.** These depend on the listing. If the
  coordinator wants final statuses, a listing-level oracle (as in
  lab.v8kernels.v1) is the next step.
- **No FMA and no reassociation.** biquad, quant and shaper2 are evaluated
  with the C parentheses. The mutation test shows that reassociation is
  detected.

## Blockers

None. No root contract change is needed.

## Next check

The coordinator's three-way check, per row, with I7 = 0 and 1:
1. assemble the A8 listing with the lab assembler;
2. run it on lab::v8::run with the slot inputs placed as described above;
3. require the TSV outputs for `ok`; either those outputs or
   `unsupported_number` for `ok_or_rejected`; and `unsupported_number` for
   `rejected`.

Mismatches would show listing differences from the C (for example a select
lowered with both arms evaluated) or machine errors. Report each one with
its kernel, idx and inputs.

# Oracle handoff (contract v0.9, D-029): lab.v9ops.v1 and lab.v9kernels.v1

- Base commit: e6f28f0 (main, fast-forwarded into lab/oracle from c4e397b)
- Sources read: include/lab/DOMAIN_V9.md (and V8…V2 through it),
  include/lab/contract_v9.hpp, integration/kernels/V9-KERNELS.md. Not read
  or used: decoder/, machine/, the lab assembler, research/g21k/,
  integration/*.py.
- Paths changed (oracle/ only): v9_exact.py, generate_v9.py, V9-SCHEMA.md,
  tests/v9_second.py, tests/common_v9.py,
  tests/test_v9_{ops,kernels,repeat,second,mutation}.py, CMakeLists.txt
  (5 CTests), HANDOFF.md. No older file is changed.
- Dependencies: none beyond Python 3.10+ stdlib.

## Commands

~~~bash
python3 -I -B oracle/generate_v9.py --seed 21065 --count 1024 --mode ops     | sha256sum
python3 -I -B oracle/generate_v9.py --seed 21065 --count 1024 --mode kernels | sha256sum
CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
TMPDIR=<scratch> python3 -B oracle/tests/test_v9_mutation.py      # mutated copies only in TMPDIR
~~~

## Results (TEST)

- ops: eba8701ddf7cf1158a87dd78345297067d6339e2798341590484cdc850bf1df4
  (1121 rows: 97 fixed + 1024); identical under Python 3.11.15 and 3.12.3.
- kernels: b072b355cfb42f56c19752bfc045ef867b087407a5fd4b5e456839a9af689cbf
  (1048 rows: 24 fixed + 1024); identical under 3.11.15 and 3.12.3.
- Outcomes, ops: ok 734, bad_address 171, unsupported_state 150 (i_outside
  41, i7_post 34, imm6_circular 33, m_range 19, l_max 12, b_plus_l 11),
  bad_register 49, unsupported 17.
- Outcomes, kernels: delay4 351 rows (ok 253, bad_address@9006 72,
  unsupported_state@9007 26); fir4 350 (ok 165, unsupported_state@9008 95,
  unsupported_number@900c 62 and @900d (sums) 28); echo4 347 (ok 186,
  unsupported_state@9008 106, unsupported_number@9010 5, @9011 8, @9012 42).
  Every pointer position has ≥ 36 ok rows per kernel.
- `oracle.v9.second`: every row of ops seeds 21065 and 7 (1024 each) and
  kernels seeds 21065 (1024) and 3 (512) agrees with the second method,
  including the rejection class and PC. The listing steps are 13 / 31 / 26,
  as the document says.
- `oracle.v9.repeat`: byte-identical regeneration, both hashes pinned, the 15
  v1…v8 hashes unchanged, the A8 manifest
  (5b1c3a4f…fb36) unchanged and `generate_a8.py --check` passes.
- `oracle.v9.mutation`: 33 mutations, all caught both by the second method
  and by the generator (fixed-row failure or changed bytes). They are wrap
  boundaries (≤ vs <, > vs ≥, no down-wrap, linear instead of circular); no
  I7 rule, or the rule on premodify; Type 4 wrapping; the L_MAX, B + L and
  I-range bounds; |M| ≤ L; unsigned M; sext6 wrong; §3 order swaps (m/i,
  l_max/b_plus_l, imm6/i7); bad_register before unsupported; Type 15 L ≠ 0
  rejected; premodify circular or updating I; postmodify address = new I;
  load ignoring initialisation; store ignoring writability; B write without
  I; L write resetting I; I write setting B; delay4 without bad_address;
  fir4 newest-first; fir4 sum PC; echo4 M4 = 2; echo4 pointer not saved. The mutated copies live only in a
  tempfile directory (TMPDIR = my scratch in my runs).
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` (Debug, ./build): 343/343
  passed, including oracle.v9.{ops,kernels,repeat,second,mutation}.

## Evidence

TEST (two independent methods agree on every row; hand fixed rows asserted
in both). The semantics are DOMAIN_V9 (DOC, with HV-lwrite HYP as stated
there). No hardware or asm21k claim is made.

## Uncertainty

- **Type 4 imm ≥ 64 is `unsupported`** at execute level, by the v0.7
  precedent (DO imm ≥ 2^24 / count ≥ 2^16). DOMAIN_V9 §4 says only "decoder
  field checks". There are 17 such rows, all with status `unsupported`. If the
  coordinator rules otherwise, these rows can be dropped without changing
  any other row's outcome.
- **dag = none on a dag_* op** is never drawn. The model would say
  `unsupported`, but DOMAIN_V9 does not state it.
- **Nonzero unused fields** (for example mreg on a Type 4 op) are never
  drawn. DOMAIN_V9 says only that they stay at their defaults, and the v0.8
  "ignored at execute" rule is not restated.
- **The `rule` key** is oracle-only. lab::v9::Error cannot observe it, and a
  machine comparison should use `status` only.
- **delay4, above the buffer:** no initialised word lies above C223, so that
  side has only `bad_address`. The requirement "each side, both error
  classes" cannot be met there.
- **fir4 and echo4:** both write through the pointer first, so every
  out-of-buffer pointer is `unsupported_state` at 9008, and `bad_address`
  cannot occur. This is not a listing/dataflow disagreement: the prose
  domain only says "C230 ≤ h ≤ C233" (and C240 ≤ p ≤ C243).
- **I7 and the sync word:** p = C100/C101 (delay4) is not drawn, because the
  class would depend on I7 (the sync input exists only at C100 + I7). This
  is asserted in `oracle.v9.second`.

## Blockers

None. No root contract change is needed.

## Next check

The coordinator's integration test can do the following:
1. Run each lab.v9ops.v1 row through lab::v9::execute on a Machine built
   from dag_in, in, dm_in and regions. Compare status, the new
   I/M/L/B, R[rn] and the dm writes, ignoring `rule`.
2. Assemble the V9 listings, run them with I7 ∈ {0, 1}, and compare out,
   state, steps, error and RunResult.pc against reject_pc.

# Oracle handoff (contract v0.10, D-030): lab.v10ops.v1 and lab.v10kernels.v1

- Base commit: 5fe3799 (main, fast-forwarded into lab/oracle from 3802cab)
- Sources read: include/lab/DOMAIN_V10.md (and V9…V2 through it),
  include/lab/contract_v10.hpp (names only), integration/kernels/V10-KERNELS.md.
  Not read or used: decoder/, machine/, assembler/, research/g21k/,
  integration/*.py.
- Paths changed (oracle/ only): v10_exact.py, generate_v10.py, V10-SCHEMA.md,
  tests/v10_second.py, tests/common_v10.py,
  tests/test_v10_{ops,kernels,repeat,second,mutation}.py, CMakeLists.txt
  (5 CTests), HANDOFF.md. No older file is changed.
- Dependencies: none beyond Python 3.10+ stdlib.

## Commands

~~~bash
python3 -I -B oracle/generate_v10.py --seed 21065 --count 1024 --mode ops     | sha256sum
python3 -I -B oracle/generate_v10.py --seed 21065 --count 1024 --mode kernels | sha256sum
CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
TMPDIR=<scratch> python3 -B oracle/tests/test_v10_mutation.py      # mutated copies only in TMPDIR
~~~

## Results (TEST)

- ops (superseded by the O10-1 follow-up below): 93a8b82e5d23f192ed80ad5e0d6f4cf3ec3676de916da30d33c43ad5d3e1e250
  (2284 rows: 68 fixed + 1192 sweep + 1024); identical under Python 3.11.15 and
  3.12.3 (`oracle.v10.repeat`).
- kernels: 97d06a951deae7288088077e5643c19449e98a3bcb2973aeae3a0da50935ffc2
  (1226 rows: 18 fixed + 184 sweep + 1024).
- Outcomes, ops: ok 1904 (125 of them a false condition), unsupported_number
  317, bad_register 35, unsupported_state 19, unsupported 9. Per-op table in
  V10-SCHEMA.md.
- Outcomes, kernels: shifts 418 rows (ok 368, unsupported_number@9002 50);
  fields 415 (ok 370, @9002 45); bits 393 (ok 352: x < 0 189, x ≥ 0 163;
  @9003 18, @9008 23). Steps 19 / 17 / 17.
- Coverage asserted by `oracle.v10.ops` / `.kernels`: every n in −31…31 per
  shift op and form; out-of-domain counts (_r ±32, ±128, 0x100, 2³¹; _i ±32,
  −128, 127); positions 0/31/32/127 ok and −1/128 (_r), −1/−128 (_i)
  rejected; field len6 = 1, len6 = 32, bit6 + len6 = 32, len6 = 0, bit6 +
  len6 = 33, y[31:12] ≠ 0; both SE signs; OR forms with Rn ≠ 0; btst writes
  nothing with the stated sz/sv; a false IF c with an out-of-domain operand
  for each of the 30 ops; every computed row changes only sz/sv (ss = 0).
  Kernels: every n −31…31 and ±32, ±128, 0x100; fields len6 1/32, bit6 +
  len6 = 32 and each SE sign (x[31], the r field sign, p[11]); bits k ∈
  {0, 3, 31, 32, 127} with x of both signs, out-of-domain k for both signs,
  s out of domain at 9008 (x ≥ 0) and unchecked (x < 0); ≥ 150 rows each.
- `oracle.v10.second`: every row of ops seeds 21065 and 7 and kernels seeds
  21065 (1024) and 3 (512) agrees with the second method (bit strings; the
  listings parsed and run for I7 0/1 × both start statuses). Listing and
  dataflow prose agree on every row (class, PC, outputs, steps, status). No
  disagreement found.
- `oracle.v10.repeat`: byte-identical, both hashes pinned, the 17 v1…v9
  hashes unchanged, the A8 manifest unchanged and `generate_a8.py --check`
  passes.
- `oracle.v10.mutation` (mutated copies only in TMPDIR, my scratch): 39
  mutations, all caught by the second method and by the generator: lshift
  sign fill; ashift zero fill; rot direction; sv for rot, for n = 0, the UM
  "bits lost" reading; OR sz from the shifted value; count domain ±32; 8-bit
  count reading of Ry; position max 31 / 255; p > 31 clearing or wrapping;
  bit sv never set; btst sz inverted; btst writing; field width 33; y[31:12]
  ignored or only bit 31; FDEP (SE) no fill or fill from x[31]; FEXT (SE)
  from x[31]; FDEP keeping low bits; FEXT without mask; ss kept; ALU flags
  cleared; condition before bad_register; a false condition checking the
  domain; imm limit 256; bad_register before unsupported; shifts d without
  OR, XOR without flags, e from a; fields t without SE, q with SE, r from R3;
  bits ELSE PC, s checked on both paths, bits_neg with ASHIFT.
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` (Debug, ./build):
  365 tests, 362 passed, 3 skipped (module.loader.upstream, module.encoder.sharc_dis,
  module.noop.upstream: pre-existing skips, not oracle), 0 failed, including
  oracle.v10.{ops,kernels,repeat,second,mutation}.

## Evidence

TEST (two independent methods agree on every row; hand fixed rows asserted
in the generator and the tests). The semantics are DOMAIN_V10 (DOC, with
HV-shsv and HV-orsz HYP as stated there). No hardware or asm21k claim.

## Uncertainty

- **DATAEX ≠ sext(DATA[7]) at execute level (question for the
  coordinator).** DOMAIN_V10 §1 makes such a Type 6 word `unsupported` at
  decode, but the execute-level rule lists only imm ≥ 4096. For a direct
  `execute()` call it is not stated whether, say, `lshift_i` with imm =
  0x0fd is `unsupported` or n = s8(0xfd) = −3. No row has such an imm (the
  primary raises ValueError, the second method asserts). Minimal example:
  `{op: lshift_i, rn: 2, rx: 0, imm: 0x0fd, R0 = 1}` → `unsupported` or
  R2 = 0 with sv = 0? A one-line ruling in DOMAIN_V10 §1 would let the
  oracle add these rows.
- **Not encodable in data8:** +128, 0x100 and 2³¹ (counts) and 128
  (position) exist only for the _r forms; _i uses −128 and 127 instead.
- **Unused fields:** three fixed rows rely on "Unused register fields are
  ignored" (btst_r rn = 16, lshift_i ry = 17, lshift_r imm = 0x1234 → ok).
  If the machine lane treats them differently, those rows are the place to
  look.
- **btst rn:** every other btst row has rn = 0 (the decode rule).
- **BTST in the bits kernel** is not observable at the end (later shifter
  ops overwrite sz/sv); it is covered by the ops rows.
- **I7** is not a row key: the kernels' outputs and status do not depend on
  it, and the second method asserts that for every row.

## Blockers

None. No root contract change is required; the DATAEX question above is
optional.

## Next check

1. Run each lab.v10ops.v1 row through lab::v10::execute on a Machine with
   R from `in` and status from `status_in`; compare status, R[rn] (or no
   write) and the 22-bit status.
2. Assemble the V10 listings, run them with I7 ∈ {0, 1} and both start
   statuses, and compare out, steps, the final status, error and
   RunResult.pc against reject_pc.

## Follow-up: O10-1 (DATAEX rule at execute level)

- Base: main 8b34f76 (DOMAIN_V10 §1, O10-1) merged into lab/oracle (a
  normal merge: lab/oracle already had 21498ce, so --ff-only was not
  possible).
- Change: v10_exact.execute and the second method make a data8 _i op
  (every _i op except fdep*/fext*) with imm[11:8] != sext(imm[7])
  `unsupported`, as a field check right after imm ≥ 4096 (before
  bad_register, the condition and the domain). 11 new fixed rows (79 in
  all): lshift_i 0fd (unsupported) / ffd (n = −3, ok), ashift_i f7f,
  rot_i 101, bset_i 180, btst_i 77f, or_lshift_i 0fd with rn 16 and bclr_i
  803 with rx 20 (unsupported before bad_register; imm[7] = 1 and 0), 0fd
  under a false IF EQ (unsupported), canonical imm with rn 16
  (bad_register), fext_i 1c4 (field op, not affected: ok, 4:7). New test
  `test_dataex_rule` in oracle.v10.ops; 3 new mutations (42 in all: rule
  removed, rule applied to field ops, sign of imm[7] ignored), all caught.
- ops: 04b9a7e3a557ff83046d901b87bb46e961bd972eb9378f473887c0d89e482c8b
  (2295 rows: 79 fixed + 1192 sweep + 1024). Outcomes: ok 1906 (125 a
  false condition), unsupported_number 317, bad_register 36,
  unsupported_state 19, unsupported 17.
- kernels unchanged: 97d06a951deae7288088077e5643c19449e98a3bcb2973aeae3a0da50935ffc2.
- The 17 v1…v9 hashes and the A8 manifest are unchanged.
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 365 tests, 362 passed, 3 skipped (the same
  pre-existing module.* skips), 0 failed.
- The DATAEX uncertainty above is resolved; the three "unused fields
  ignored" rows are confirmed by the coordinator.

# Oracle handoff (A8 v0.9 kernels, lab.a8v9.v1)

- Base: main 6ca812e merged into lab/oracle (normal merge 03be255; the
  branch had the v0.10 commits).
- Sources read: experimental/llvm-sharc/kernels/{delayv,fir8,comb,blockgain}.c,
  abi/<k>.abi, HANDOFF.md (v0.9 kernel table: domains), IR-SUBSET-V9.md
  (§1 slots, §3 builtins), include/lab/DOMAIN_V9.md §3, DOMAIN_V3.md. Not
  read or used: the IR interpreter (src/), tests/host_kernels9.cpp,
  expected/*.s and *.v9.tsv, the lane executor, lab-asm, decoder, machine.
- Paths changed (oracle/ only): a8v9_exact.py, generate_a8v9.py,
  a8v9/rows.json, A8V9-SCHEMA.md, tests/a8v9_second.py, tests/common_a8v9.py,
  tests/test_a8v9_{rows,repeat,second,mutation}.py, CMakeLists.txt (4
  CTests), HANDOFF.md.

## Commands

~~~bash
python3 -I -B oracle/generate_a8v9.py --seed 21065 --count 160 | sha256sum
python3 -I -B oracle/generate_a8v9.py --seed 21065 --count 160 --check oracle/a8v9/rows.json
CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
~~~

## Results (TEST)

- oracle/a8v9/rows.json sha256
  e7b77a8a9244785ba0b3bed41d95bc9c813b163acf7aaef64e268128791b50b9
  (726 rows: 86 fixed + 160 drawn per kernel), identical under Python
  3.11.15 and 3.12.3.
- Rows: delayv 199 (ok 176, unsupported_state 18, unsupported_number 5);
  fir8 178 (162, 10, 6); comb 183 (171, 8, 4); blockgain 166 (149, 0, 17).
  reject_pc is `any` for every rejected row.
- Coverage (oracle.a8v9.rows): every pointer position ok; wraps in both
  directions (delayv d and step up/down, fir8 end, comb backward from B and
  the +5 tap across the top); chains carry state (longest 33 / 17 / 23 / 4,
  each circ kernel walks the whole buffer); I7 0 and 1; bad pointers on
  both sides and bad d / step (±16, 17, INT32_MAX, INT32_MIN) →
  unsupported_state.
- oracle.a8v9.second: every committed row and seed 5 agree with the second
  method (abi-driven DM map, I7 0 and 1, mod-L wrap, integer binary32).
- oracle.a8v9.mutation: 19 mutations, all caught (pointer check removed or
  inclusive, |M| ≤ L, wrong error class, no wrap, pointer not saved, delayv
  write after advance, unsigned d, fir8 missing first advance, newest
  first, acc without +0, comb tap 4, forward walk, reassociated y,
  blockgain w forward, x not stored, edge from the old mat[99], stride 31,
  −0 products accepted).
- oracle.a8v9.repeat: the committed file equals the generator, hash pinned,
  the 19 v1…v10 hashes and the A8 manifest unchanged.
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 375 tests, 372 passed, 3 skipped (the pre-existing
  module.* skips), 0 failed, including oracle.a8v9.{rows,repeat,second,mutation}.

## Evidence

TEST: two methods agree on every row. The semantics are the C text with the
DOMAIN_V3/V9 rules; no listing, hardware or lane output is used.

## Uncertainty

- **reject_pc `any`:** the first rejecting PC needs the listing.
- **delayv bad step with an out-of-domain product** has two possible error
  classes depending on the schedule; such inputs are not drawn.
- **fir8 `acc = 0.0f`:** the first add is +0 ⊕ c[0]·snap[0], as in the C
  text (and the v9 fir4 precedent). A zero first product is therefore a
  rejected zero sum. If the emitted code started from the first product
  instead, the edge:zero_first_product row would differ.
- Words that C only moves (delayv x, blockgain buf[0] input, the unused mat
  words, fir8 snap inputs) may hold any bits, including NaN.

## Blockers

None. The stated domains and ABIs were enough; nothing in the lane's
executor was needed.

# Oracle handoff (A8 v0.10 shifter kernels, lab.a8v10.v1)

- Base: 68a30c3 (lab/oracle fast-forwarded; includes the A8 v0.10 kernels).
- Sources read: experimental/llvm-sharc/kernels/{xorshift,bitcrush,field12,flagrot}.c,
  abi/<k>.abi, HANDOFF.md (v0.10 kernel table: domains), IR-SUBSET-V10.md
  (§1 shift counts, §2 rotates), IR-SUBSET-V8.md §4 (__sharc_float_q31),
  include/lab/DOMAIN_V10.md (only the rejection class). Not read or used:
  the IR interpreter (src/), tests/host_kernels10.cpp, expected/*.s and
  *.v10.tsv, the .ll files, the lane executor, lab-asm, decoder, machine.
- Paths changed (oracle/ only): a8v10_exact.py, generate_a8v10.py,
  a8v10/rows.json, A8V10-SCHEMA.md, tests/a8v10_second.py,
  tests/common_a8v10.py, tests/test_a8v10_{rows,repeat,second,mutation}.py,
  CMakeLists.txt (4 CTests), HANDOFF.md.

## Commands

~~~bash
python3 -I -B oracle/generate_a8v10.py --seed 21065 --count 160 | sha256sum
python3 -I -B oracle/generate_a8v10.py --seed 21065 --count 160 --check oracle/a8v10/rows.json
CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
~~~

## Results (TEST)

- oracle/a8v10/rows.json sha256
  5589cdfcfb2e9d77ad4a4af560d04889ef64fd979f2b30b6ea2aaefcbe1c7fef
  (1197 rows: 557 fixed + 160 drawn per kernel), identical under Python
  3.11 and 3.12.3 (oracle.a8v10.repeat).
- Rows: xorshift 237 (all ok; 41 chains, 11 longer than one, longest 40);
  bitcrush 443 (ok 392, unsupported_number 51); field12 191 (all ok);
  flagrot 326 (all ok). reject_pc is `any` for every rejected row.
- Coverage (oracle.a8v10.rows): every bitcrush s ∈ 0..31 ok (≥ 8 x each),
  all 24 stated out-of-domain s rejected, ok exactly when 0 ≤ s32(s) ≤ 31;
  every flagrot class k mod 32 as small, negative and ≥ 32 k; field sign
  edges; xorshift chains carry the state, 0 stays 0, the known first values
  from 1 (270369, 67634689); I7 0 and 1.
- oracle.a8v10.second: every committed row and seed 5 agree with the
  bit-string second method.
- oracle.a8v10.mutation: 30 mutations, all caught. One candidate
  (q = (x >>ₗ s) << s instead of >>ₐ) is equivalent and was replaced.
- oracle.a8v10.repeat: committed file = generator, hash pinned, the 19
  v1…v10 hashes, the A8 manifest and the a8v9 rows (e7b77a8a…50b9) unchanged.
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` (Debug, ./build): 402 tests, 399 passed, 3 skipped (the pre-existing module.* skips), 0 failed, including oracle.a8v10.{rows,repeat,second,mutation}.

## Evidence

TEST: two methods (int ops; bit strings) agree on every row. The semantics
are the C text with LLVM i32 semantics and the stated domains; no listing,
hardware or lane output is used.

## Uncertainty

- **reject_pc `any`:** the stopping instruction (BCLR count check or the
  shift) needs the listing.
- **Implementation-defined C:** `x >> s` on a negative int32 (bitcrush,
  xorshift noise24, field12 sb) and the uint32 → int32 / int16 / int8
  conversions (field12) are taken as arithmetic shifts and modular
  conversions, as the kernel comments state (GCC / clang, LLVM ashr / trunc
  + sext). No disagreement found between the C and the stated domains.
- **float_q31** is taken from IR-SUBSET-V8 §4 (RZ32(x · 2⁻³¹)); the row
  0x7FFFFFFF → 0x3F7FFFFF would differ under round to nearest.

## Blockers

None.

## Next check

Coordinator three-way (integration/): run each row on lab-asm words and the
lab machine; compare out/state words, and the error class only for the 51
bitcrush rejections. Verify the sha256 above first.

# Oracle handoff (contract v0.11: lab.v11ops.v1, lab.a8v11.v1, studio T2 predictions)

- Base: 8801cce (lab/oracle = main at D-033). The O11-1 ruling (DOMAIN_V11
  §3.2, main 7cc31f3) was received as a coordinator message and applied; this
  branch was not rebased onto 7cc31f3.
- Sources read: include/lab/DOMAIN_V11.md, contract_v11.hpp, D-033, the older
  DOMAIN_V*.md, the oracle's own v3…v10 / a8 / a8v9 / a8v10 models, kernel C
  and .abi files, TR/UM text for MODE1, RND32, FIX/FLOAT. Not read or used:
  machine/, any lab C++ output, integration/studio_kit/rnd32_check.py.
- Studio TSV: the generator reads columns 1, 2 and 4 only (split at most 4
  times, field 4 never indexed). Columns 6 (got) and 7 (ok) were never read.
  After generation, as a self-check only, out_rnd32_1 was compared with
  column 5 (want): 136/136 equal. The committed predictions were not changed
  after that comparison.
- Paths changed (oracle/ only): v11_exact.py, generate_v11.py, V11-SCHEMA.md,
  a8v11_exact.py, generate_a8v11.py, A8V11-SCHEMA.md, a8v11/rows.json,
  a8v11/studio_t2_predicted.json, tests/{v11_second,a8v11_second,common_v11,
  common_a8v11}.py, tests/test_v11_{ops,repeat,second,mutation}.py,
  tests/test_a8v11_{rows,studio,repeat,second,mutation}.py, CMakeLists.txt
  (9 CTests), HANDOFF.md.

## Commands

~~~bash
python3 -I -B oracle/generate_v11.py --seed 21065 --count 1024 | sha256sum
python3 -I -B oracle/generate_a8v11.py --check oracle/a8v11/rows.json
python3 -I -B oracle/generate_a8v11.py --studio --check oracle/a8v11/studio_t2_predicted.json
CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
~~~

## Results (TEST)

- lab.v11ops.v1 seed 21065 count 1024: sha256
  fa6283809712c025f9c0747f2e348c01ce50e90649cfbdf34ae625c175467b35,
  3915 rows (ok 3034, unsupported_number 487, unsupported_state 266,
  bad_register 87, bad_address 28, unsupported 12).
- oracle/a8v11/rows.json sha256
  7139cf80bdb9f20b74e9744bb28c29f345f3f83fd9cec31aa2e795d434a20a30 (9954 rows).
- oracle/a8v11/studio_t2_predicted.json sha256
  590fd70dc999dea28d5afe29fa8a5f21d104bbbaedbe1440220b346be20bd742
  (136 rows, 17 kernels × 8; 33 rows predict a different word under
  MODE1 = 0 than under 0x00010000: attenuverter 1, clip_knee 3,
  clip_knee_abs 3, comp_knee 2, decay_nest 2, gain_f32 3, mixer2 3,
  ms_width 4, muladd 2, q31_pan 3, quant 3, shaper2 4; all 136 ok).
- MODE1 = 0x00010000 equals v0.10: every row of the v0.3/v0.5/v0.8/v0.9/
  v0.10 outputs (seed 21065, count 1024) converted to v0.11 gives the old
  outcome (FLOAT: X carries the 8 bits below binary32, r unchanged); every
  a8 / a8v9 / a8v10 source row reproduced under 0x00010000.
- Second methods: v11_second (integer F40) agrees with every row of seeds
  21065 and 7; a8v11_second (integer F40, all arms first, DM word map for
  I7 = 0 and 1) agrees with every committed row and every studio row in
  both modes.
- Mutations: 33 of v11_exact.py, 27 of a8v11_exact.py, all caught.
- 19 older pinned outputs, the A8 manifest and the a8v9 / a8v10 rows unchanged.
- `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh` (Debug, ./build): 477 tests, 463 passed, 14 skipped (module.* and integration.studio_kit.rehearsal*, pre-existing skips), 0 failed, including oracle.v11.{ops,repeat,second,mutation} and oracle.a8v11.{rows,studio,repeat,second,mutation}.

## Evidence

TEST: two independent methods per schema agree on every emitted row; the
studio file is a blind prediction (OBS comparison is the coordinator's).

## Uncertainty

- O11-1 (resolved by ruling, DOMAIN_V11 §3.2): FIX / FIX BY with |v| < 2³¹ and
  |RNE(v)| ≥ 2³¹ is unsupported_number (RND32 = 0 only). Hand rows 4effffff:ff,
  ceffffff:ff (FIX and TRUNC), ±(1 − 2⁻³²) BY 31; a8v11 edge rows q31_pan
  (aux ±0x55555555, pan 1.5) and quant (in ±65535, steps 32768.5). Before the
  ruling the -2³¹ side was emitted as ok (0x80000000) in coverage; now rejected.
- O11-2 (run() with pc == stop checks no MODE1): not covered, as instructed.
- C memory model (HYP): C scalars in 40-bit registers, every pointer-slot
  access a 32-bit DM access, no store-to-load forwarding (blockgain buf[k],
  fir8 snap[k]). A listing that keeps a value in a register across a store
  would give different RND32 = 0 words for those kernels.
- FLOAT under RND32 = 1 now leaves X ≠ 0 (DOMAIN_V11 §3.3): the one visible
  change against v0.10 rows.
- lab.a8v11.studio.v1 head carries extra keys (mode1, source, source_sha256,
  columns_read) and rows carry out_rnd32_1 / modes_differ for information.

## Blockers

None.

## Next check

Coordinator: compare studio_t2_predicted.json `out` with T2b observations
(MODE1 = 0) and the existing column 6; run lab.v11ops.v1 and lab.a8v11.v1
three-way against the machine lane.

# Oracle handoff (contract v0.12: lab.v12ops.v1)

- Base commit: 7b06b53 (fast-forwarded from coord/v12; DOMAIN_V12 with rulings O12-1, O12-2, A12-1,
  A12-3…A12-6, D12-1), branch lab/oracle.
- Paths changed: oracle/ only. New: v12_exact.py, generate_v12.py, v12/ops.json, tests/v12_second.py,
  tests/common_v12.py, tests/test_v12_{exact,repeat,coverage,v11,studio}.py. Modified: CMakeLists.txt
  (CTest oracle.v12.*), ORACLE.md (section "Contract v0.12"), HANDOFF.md.
- Dependencies: none beyond the Python 3.10+ stdlib.
- Independence: no file under machine/ was read. From integration/, only the observed tables
  t3-20261228-224105.tsv and t3r2-20261229-094758.tsv were read, as data. No *_model.py, replay script,
  v12probe or probe listing was read.

## Commands

~~~bash
python3 -I -B oracle/generate_v12.py --seed 21065 --count 1024 | sha256sum
cmp <(python3 -I -B oracle/generate_v12.py --seed 21065 --count 1024) oracle/v12/ops.json
LAB_JOBS=4 bash scripts/test.sh
# the build stops at integration_v12probe (see Blockers); to run CTest anyway:
cmake --build build --parallel 4 -- -k; ctest --test-dir build --output-on-failure --parallel 4
~~~

## Results (TEST)

2026-12-29, Ubuntu 24.04, GCC 13, Python 3.11.15 (CMake) and 3.12.3.

- lab.v12ops.v1: oracle/v12/ops.json, 6497 rows,
  sha256 59942e27738edc6dfeea91e0e8d7f21e98aad53a812cc5262c53b50ddb46aa17, byte-identical under 3.11 and 3.12.
  Sections: hand 64, rule:O12-1 38, rule:A12-1 8, L1-L10 coverage 1494, unk 251, cond 344, obs:t3 238,
  obs:t3r2 105, v11 slice 3161, draw 1024.
- `LAB_JOBS=4 bash scripts/test.sh`: the build fails at integration_v12probe (link). With `-k`, then
  ctest on the 524 tests: 522 of 524 pass. After this file was written, `ctest -R '^oracle\.'` passed 64/64,
  including oracle.v12.{exact,repeat,coverage,v11,studio}. integration.studio.t3.replay_v12
  and integration.studio.t2.replay_v12 fail, because they need integration_v12probe. The 40 skips are
  the usual hardware/upstream ones.
- Second method: agrees with the primary on every row (oracle.v12.exact).
- The v0.11 pinned hash is unchanged. The slice equals the v0.11 output, and §5 holds for seed 7 and for
  every v0.12 row with unknown empty.

## Evidence

- TEST: two independent methods agree on every row, and coverage is checked against v11_exact.
- OBS: the T3 replay rows reproduce all 361 observed outputs, on both halves. The probe dataflow is
  inferred from the observed words and HARDWARE-VALIDATION.md, not read from the listings (see
  ORACLE.md "T3 replays").

## Uncertainty

- The T3 probe dataflow is an inference. It matches all 361 words, but it was not read from the listings.
  A listing that differs in an unobserved way (e.g. a register reused across rows) would not show up here.
- t3_dagc: B is not in the table, so the rows use B = 0xC200 with marker words. Only offsets and read
  words are compared. out3-out6 are not replayed.
- t3r2 prod_pos_m0 (b = −0) is outside L6/L7 and stays unsupported_number. The card's words (5,
  80000000) are recorded, not modelled.
- R12-3 was read as "az ORed" before A12-4. The implementation already ORed all flags, and a hand row now
  pins −1 ± −1.

## Blockers

- Base 7b06b53 does not build: integration/v12probe.cpp:132/135 references lab::v12::execute and
  lab::v12::run, which are not on main or this branch yet (machine lane). Minimal example: a fresh build
  of 7b06b53 with `LAB_JOBS=4 bash scripts/test.sh` fails at the integration_v12probe link. The oracle lane
  is not blocked by this.

## Next check

Coordinator: run lab.v12ops.v1 three-way against the machine lane's lab::v12 once it is merged. Compare
the unknown lists as well as the values, and in particular the rule:O12-1, rule:A12-1, D12-1 (L4 ai/ais)
and unk:sticky_known1 rows.

# Oracle handoff (contract v0.13: lab.v13ops.v1)

- Base commit: c830698 (main merged into lab/oracle: 5627bc4 DOMAIN_V13 / contract_v13.hpp / D-042,
  75ae906 rulings A13-1…A13-6 and F2i, c830698 ruling Q13-2), on top of the v0.12 oracle 4ce0098.
- Paths changed: oracle/ only. New: v13_exact.py, generate_v13.py, v13/ops.json, tests/v13_second.py,
  tests/common_v13.py, tests/test_v13_{exact,second,repeat,coverage,equivalence,studio}.py. Modified:
  CMakeLists.txt (CTest oracle.v13.*), ORACLE.md (section "Contract v0.13"), HANDOFF.md.
- Dependencies: none beyond the Python 3.10+ stdlib (no 3.11+/3.12-only syntax; checked with
  ast.parse(feature_version=(3, 10)) in oracle.v13.repeat; python3.10 itself is not installed here).
- Independence: no file under machine/ was read. From integration/ only the round 3 observed table
  (t3r3-20261229-142157.tsv, as data), the probe sources studio_kit/t3r3/*.s and studio_kit/t3r3_model.py
  (for the loop bodies and the clamps) were read.

## Commands

~~~bash
python3 -I -B oracle/generate_v13.py --seed 21065 --count 1024 | sha256sum
cmp <(python3 -I -B oracle/generate_v13.py --seed 21065 --count 1024) oracle/v13/ops.json
LAB_JOBS=4 bash scripts/test.sh
ctest --test-dir build -R '^oracle\.v13\.' --output-on-failure
~~~

## Results (TEST)

2026-12-29, Ubuntu 24.04, GCC 13, Python 3.11.15 (CMake) and 3.12.3.

- lab.v13ops.v1: oracle/v13/ops.json, 12336 rows and 623 programs,
  sha256 f4d9add1486376b5e89a9499ce9547e5a767063afd5ff522964b3cc5a0c3e302, byte-identical under 3.11 and 3.12.
- Rows: hand 61; F1 484, F2 484, F2i 72, F3 968, F4 480, F5 160, F6 300, F7 60, F8 276, F9 93, F10 432 (F10:neg:q13_2 80), F11 14;
  nc (not changed) 301; B2 148; B3 232; obs:t3r3 250; v12 slice 6497 (all, the 18 former Q13-2 rows
  included); draw 1024.
- Programs: B4 427 (flag at e − 4 … e in 3/4/5-instruction bodies 270, other conditions 108, nesting 9,
  unknown/known at the test 5, errors and limits 35), B1 136, obs:t3r3 26, ruling pins 34 (A13-3 9,
  A13-4 6, A13-5 10, A13-6 9).
- CTest: oracle.v13.exact (6 tests), .second (3), .repeat (7), .coverage (11), .equivalence (2),
  .studio (3): 32 unittest cases in 6 CTest entries; all pass. Full suite: `LAB_JOBS=4 bash scripts/test.sh`
  : 100% tests passed, 0 failed out of 566 (oracle.v13.* included; skips are the hardware/rehearsal tests).
- Second method: agrees with the primary on every row and every program; two mutations (v0.12 ashift sv;
  the DO UNTIL test after e − 2) are detected.
- Equivalence (§6) holds on all 6497 v0.12 rows; the only differences are the listed F flags
  (MM-002 in both directions, or_ashift_r and F2i sv known → unknown, unknown → known for F3/F4/F6/F8-F10), and the
  only v0.12 rejection v0.13 lifts on those rows is btst_r (F5).

## Evidence

- OBS (replayed): every flag v0.13 reports known after the round 3 shifter, bit, field, conversion, ALU and
  multifunction probes equals the record on both slot halves: 2387 flag comparisons (1283 flags unknown in
  the replay, not compared), 201 values. This includes every §1 OBS cell (MM-002 rows, F3-F6, F8-F10, F11)
  and the alufl rows (v0.11 sub/add/carry/comp flags, also equal).
- OBS (form programs): t3_par, t3_modw, t3_cmov and the three DO UNTIL probes reproduce every recorded
  output; pass counts k + 2 (t3_dot) and k + 1 (t3_dote1, t3_dot4) for k = 1…3, clamps included.
- TEST: two methods on every row and program; §6 against the committed v0.12 output; coverage recomputed
  from the inputs.
- HYP (as DOMAIN_V13 lists them): F1 x = 0 or other x with n ≥ 32; F3 x = 0 with n ≥ 32; F11 other zero
  sums; B1 other conditions/cops; B3 other conditions and L ≠ 0; B4 the other five conditions.

## Rulings applied (A13-1…A13-6)

- Q13-1 → A13-1 (or_ashift_r n ≤ −32 sv unknown: `F2:le_m32`, hand row); Q13-5 → A13-2 (F2i: `F2i:pos`,
  `F2i:nle0`, hand rows; lshift_i 0 BY 1 keeps sv = 1); Q13-3 and Q13-4 → A13-3 (e < P + 3 incl. e ≤ P
  bad_sequence before the loop-stack, PC-stack and nesting checks; `A13-3:*`); A13-4 (`A13-4:*`, as my
  R13-4 order); A13-5 (`A13-5:*`); A13-6 (`A13-6:*`, hand rows: modify ignores rn…imm, cond/dag unsupported).

## Ruling Q13-2 applied (c830698)

A negative discarded overflowing product keeps the v0.12 L8 rule: mn, mv, mu, mi unknown; mvs, mus, mis
unknown unless already 1 (a known 0 becomes unknown). Emitted: the 18 v0.12 rows held back before, and
`F10:neg:q13_2` (80 rows: mus/mis known 0, mvs known 0, mixed known/unknown, all other stickies 1), next
to `F10:neg` (known 1, unknown). No open question remains.

## Readings (implemented; ORACLE.md "Contract v0.13", R13-1…R13-8)

B3 condition before every DAG check including I7 (false + I7 = ok); B1 cop registers before bad_sequence;
B1 delayed form `unsupported`; F8 av = ai = 1 with avs/ais unknown unless 1; pending_target kept after the
slots; replays from an all-unknown status. (R13-4, R13-5, R13-7 are now rulings A13-4, A13-2, A13-6.)

## Uncertainty

- Program rows are logical (no decoder). The machine lane's step() must accept the same Instruction fields;
  `cop` is an op name, `else` and `delayed` booleans.
- The flag replays chain one row's outcome into the next; when a row is rejected (prec_ovf instruction 1),
  the flags it would write become unknown, so instruction 2 is compared on ASTAT only where v0.13 knows it.
- ASTAT/STKY bit positions in oracle.v13.studio are the ADSP-2106x layout (az 0 … ss 13; aus 0, avs 1,
  aos 2, ais 5, mos 6, mvs 7, mus 8, mis 9). The 2387 matching comparisons are TEST evidence for that map.

## Blockers

None.

## Next check

Coordinator: run lab.v13ops.v1 against lab::v13 (machine lane) on rows and
programs, comparing `unknown` as well as values, in particular the F2/F6 unknown rows, the F10 sticky
cases, B3 false-with-failing-DAG rows and the B4 `partial` / `unknown_at_test` programs (state of the
failing step) and the A13-* ruling programs.

# Oracle handoff (contract v0.14: lab.v14ops.v1)

- Base commit: df90afc (main merged into lab/oracle: 9d64058 DOMAIN_V14 / D-044 and the G3 amendment, mvs = 1).
- Paths changed: oracle/ only. New: v14_exact.py, generate_v14.py, v14/ops.json, tests/v14_second.py,
  tests/common_v14.py, tests/test_v14_{exact,repeat,coverage,diff}.py. Modified: v13_exact.py and
  tests/v13_second.py (optional `rules` / `exe` / `core` parameters, default v0.13; output unchanged),
  CMakeLists.txt (CTest oracle.v14.*), ORACLE.md ("Contract v0.14"), HANDOFF.md.
- Dependencies: none beyond the Python 3.10+ stdlib.
- Independence: nothing under machine/ was read or run; no integration/ file was read for v0.14.

## Commands

~~~bash
python3 -I -B oracle/generate_v14.py --seed 21414 --count 512 | sha256sum
cmp <(python3 -I -B oracle/generate_v14.py --seed 21414 --count 512) oracle/v14/ops.json
LAB_JOBS=4 bash scripts/test.sh
ctest --test-dir build -R '^oracle\.v14\.' --output-on-failure
~~~

## Results (TEST)

- lab.v14ops.v1: oracle/v14/ops.json, 5863 rows and 666 programs, seed 21414, count 512,
  sha256 d15957f8719e33dfbfa9b45f599aa165b7db8f1e0d0a4ed2ea68cc0c6736c2ff (byte-identical under 3.11 and 3.12).
- Rows: hand 45; G1 402; G2 204 + outside_v10 120; G3 pos 624, neg 624; nc 509; v13 slice 2823 (892 changed:
  or_ashift_r 486, ashift_i 26, or_ashift_i 25, mf_mul_* 355; 1931 unchanged sample); draw 512.
- Programs: v13 623 (none changes), G 43.
- Both derivations agree on every row and program; the diff set is exactly G1-G3 flags, unknown → known only.
- CTest: oracle.v14.exact (8 cases), .repeat (7), .coverage (6), .diff (3); all pass. Full suite
  `LAB_JOBS=4 bash scripts/test.sh`: 100% tests passed, 0 failed out of 594 (oracle.v13.* still pass, skips are
  the hardware/rehearsal tests).

## Evidence

- TEST: two methods; §5 refinement against the committed v0.13 output; coverage recomputed from inputs.
- OBS cells of DOMAIN_V14 §1 are hand rows (values from the contract text, not re-read from the tsv).
- HYP as DOMAIN_V14 lists it (other x and n; mvs = 1 for the three sign orders after the first).

## Uncertainty

- R14-1: G2 for |n| ≥ 32 stays `unsupported_number` (flags-only contract; V10 domain). If the coordinator
  intends G2 to lift the immediate domain, that is a contract change, not an oracle reading.
- The flag replay of the round 4 tables was not done here (the coordinator's integration checks cover it).

## Blockers

None.

## Next check

Coordinator: adapt integration/g3v13.py to lab.v14ops.v1 and run it against lab::v14; in particular G1:le_m32,
G2 rows, G3 with mus/mis unknown before (they must stay unknown) and mvs unknown before (becomes 1).

# Oracle handoff (contract v0.15: lab.v15ops.v1)

- Base commit: e39cd29 (main fast-forwarded into lab/oracle: D-046, DOMAIN_V15 with the rulings R15-1…R15-5, O15-2).
- Paths changed: oracle/ only. New: v15_exact.py, generate_v15.py, v15/ops.json, tests/v15_second.py,
  tests/common_v15.py, tests/test_v15_{exact,repeat,coverage,diff}.py. Modified: v13_exact.py (optional
  `rules.float_fn`; the R15-5 bound in step(), `sequential_bound`), tests/v13_second.py (R15-5 in step2,
  `next_is_sequential`); the v0.13 and v0.14 outputs are unchanged, CMakeLists.txt (CTest oracle.v15.*),
  ORACLE.md ("Contract v0.15"), HANDOFF.md.
- Dependencies: none beyond the Python 3.10+ stdlib.
- Independence: nothing under machine/ was read or run (lab::v15 not used); no integration/ file was read.

## Commands

~~~bash
python3 -I -B oracle/generate_v15.py --seed 21515 --count 512 | sha256sum
cmp <(python3 -I -B oracle/generate_v15.py --seed 21515 --count 512) oracle/v15/ops.json
LAB_JOBS=4 bash scripts/test.sh
ctest --test-dir build -R '^oracle\.v15\.' --output-on-failure
~~~

## Results (TEST)

- lab.v15ops.v1: oracle/v15/ops.json, 4012 rows and 803 programs, seed 21515, count 512,
  sha256 be2d27d13209f6da4537cc846c96d8446664d0a13767a1b557f13789bc9a6d4c (byte-identical under 3.11 and 3.12).
- Rows: hand 27; H1 pos 791, neg 789; bound finite 78, overflow 78, tie 16; C 60; nc 404; v14 slice 1257
  (45 changed, all H1: v14 tags draw 19, nc:overflow_written 18, v13:nc:overflow_written 2, v13:draw 2, hand 1,
  nc:mul_f32 1, v13:hand 1, v13:v12:L8:notlifted 1; 1212 unchanged sample); draw 512.
- Programs: v14 666 (none changes), H 137 (H:r15_5 35, H:r15_1 45, b1 36, line 18, rnd32_1 1, loop 1, until 1).
- R15-5: integration.v15.ops programs 740, 743, 746 (IF EQ false JUMP (PC, 1) at 0xFFFFFF) now give
  bad_address, 0 steps, pc 0xFFFFFF, state unchanged. Applying the bound in v13_exact.step changes none of the
  623 v0.13 or 666 v0.14 programs (hashes unchanged); v0.4–v0.12 have no affected step (ORACLE.md R15-5).
- Both derivations agree on every row and program; the diff set is exactly the H1 rows (v0.14
  unsupported_number → ok with ±Inf).
- CTest: oracle.v15.exact (9 cases), .repeat (7), .coverage (9), .diff (3); all pass. Full suite `LAB_JOBS=4 bash scripts/test.sh` (main e39cd29): see the commit report; integration.v15.ops fails only on its coordinator-owned pin in integration/g3v13.py (c3e8c79b…) until it is set to be2d27d1….

## Evidence

- TEST: two methods; §5 against the committed v0.14 output; coverage recomputed from inputs with exact
  Fraction arithmetic for the boundary.
- OBS cells of DOMAIN_V15 §1 are hand rows (values from the contract text, not re-read from the tsv).
- HYP as DOMAIN_V15 lists it: x = 0 (HV-h1x), mvs = 1 for mul_f32 and the other sign orders, mf_mul_sub /
  mf_mul_addsub, the rounding boundary (IEEE round-to-nearest-even to the F40 significand).

## Uncertainty

- The rulings R15-1…R15-5 (DOMAIN_V15 §1) arrived during the work; nothing in this oracle contradicts them.
  R15-1 needed no model change (the Type 9 compute is applied to a copy before the target check). R15-5 changed
  the step model (bad_address before execute at pc = 0xFFFFFF); the first commit (2285c68) gave step_limit,
  1 step, pc 0x1000000 for three programs.
- O15-2 (ruled, main e39cd29): an undecidable condition at 0xFFFFFF is not known to be taken, so the bound
  applies (`bad_address`); programs 782 and 791 changed accordingly (pin c3e8c79b… → be2d27d1…).

## Blockers

None.

## Next check

Coordinator: wire integration.v15.ops (as integration.v14.ops in integration/g3v13.py) against lab::v15 with
the generator command above and the pinned sha256; in particular bound:tie (rounds to 2¹²⁸), bound:finite rows
that round down to the largest finite F40, H1 with mos/mus/mis unknown before (must stay unknown), mvs unknown
before (becomes 1), nc:alu_outside, and the H:line programs (DM words 0xFF800000 / 0x7F800000).

# Oracle handoff (contract v0.16: lab.v16ops.v1)

- Base commit: f0ed7ce (main, includes 9d7852d: D-051 DOMAIN_V16 / contract_v16.hpp with the rulings R16-1 / R16-3; the first v0.16
  commit was rebased onto it, it was never pushed).
- Paths changed: oracle/ only. New: v16_exact.py, v16_encode.py, generate_v16.py, v16/ops.json, tests/v16_second.py,
  tests/common_v16.py, tests/test_v16_{exact,repeat,coverage,diff,words}.py. Modified: v13_exact.py (optional
  `rules.int_fn` in execute, optional `hooks` in step / run), tests/v13_second.py (optional `hooks` in step2 /
  run_program); defaults unchanged, the v0.13 / v0.14 / v0.15 outputs are byte-identical (pins f4d9add1…,
  d15957f8…, be2d27d1…). CMakeLists.txt (CTest oracle.v16.*), ORACLE.md ("Contract v0.16"), HANDOFF.md.
- Dependencies: none beyond the Python 3.10+ stdlib.
- Independence: nothing under machine/, decoder/, assembler/ or research/g21k was read or run; lab::v16 was not
  used. COND 8 / 24 and the word layouts come from UM Table 3-4 (pp. 3-13…3-15) and TR Appendix A (pp. A-19…A-26,
  A-32, A-34, A-46, A-47, A-50, A-56, A-60), the compute field from TR p. B-2, through oracle/v16_encode.py. From
  integration/ only the OPS table and the `ops` flow of g3v13.py were read (to describe the entry below).

## Commands

~~~bash
python3 -I -B oracle/generate_v16.py --seed 21616 --count 512 | sha256sum
cmp <(python3 -I -B oracle/generate_v16.py --seed 21616 --count 512) oracle/v16/ops.json
LAB_JOBS=24 bash scripts/test.sh
ctest --test-dir build -R '^oracle\.v16\.' --output-on-failure
~~~

## Results (TEST)

- lab.v16ops.v1: oracle/v16/ops.json, 3265 rows, 1774 programs and 95 words, seed 21616, count 512,
  sha256 9269029f3e0c5ee92c1b0fce69dd1da03687153d3abf88bcf2bc0f88b43ad37d (byte-identical under 3.11 and 3.12).
- Rows: hand 42; S 257 (in 36, a 1, b even 50 / odd 50, c T=0 38 / T=−1 42, b∩c 4 + 4, rn = operand, square,
  RND32, conditions); Z 414 (24 forms × IF SZ / IF NOT SZ × 8 sz states, order 30); F 685 (30 shifter ops × 4 sz
  states, BTST counts 0…127 × r / i × bit set / clear = 512, zero results 18, R16-1 btst_r p = −1, −128, 128, 256,
  0x80000000: 35); v15 slice 1355 (399 changed: all sz known → unknown after a non-BTST shifter op; the 2 btst_r
  p = 128 rows restored, unchanged); draw 512.
- Programs: v15 803 (333 change, only the final sz); Z 971 (f5 128: btst_r p = −1 / 128 × 23 readers and −128 / 256 / 0x80000000 × 6 readers, × IF SZ / IF NOT SZ;
  count 256: every count 0…127 for btst_r and btst_i;
  cross 414: 23 readers × 2 conditions × sz 0 / 1; unknown 92; cond_shift 40; keep 12; do_until 2; do_body 1;
  r15_5 18; slot 2; loop 2; stack 4).
- Words: 95 (80 ok, 15 unsupported).
- Both derivations agree on every row and program; the diff set against oracle/v15/ops.json is exactly S1 / F1.
- CTest: oracle.v16.exact (9 cases), .repeat (7), .coverage (5), .diff (3), .words (5); all pass. Full suite
  `LAB_JOBS=24 bash scripts/test.sh` (main f0ed7ce + this lane, GCC 13 /usr/bin/g++-13): 100% passed, 0 failed of
  692 (the 29 skips are the hardware / upstream / rehearsal tests); oracle.v13.* / v14.* / v15.* still pass.

## Integration entry (coordinator: integration/g3v13.py)

Add to OPS: `"16": ("generate_v16.py", 21616, 512, "9269029f3e0c5ee92c1b0fce69dd1da03687153d3abf88bcf2bc0f88b43ad37d")`
and "16" to the `--contract` choices, with a v16probe against lab::v16. Needed in the probe / runner: the Cond names
`sz` and `not_sz` (after `gt`; CONDS in g3v13.py sends "invalid" as 7 today, so the index map must change, e.g. sz =
7, not_sz = 8, invalid = 9), and programs whose words use jump, jump_pc, call, call_pc, rts, call_pc6 (and
jump_pc6) with any condition, `delayed`, `cop`, `else` (v0.13 programs only used jump_pc6). The two `Z:do_until`
programs (DO UNTIL SZ / NOT SZ) may be unencodable for lab-asm; they are counted against the 30 budget. Suggested
extra check for the `words` array: lab::v16::decode(word) must give `decode` and, when ok, an Instruction equal to
`ins` (fields as the program-word encoding); and lab-asm's encode(`ins`) must give `word`. Together with the g21k
lane's asm21k words for IF SZ / IF NOT SZ this is the three-way cross-check DOMAIN_V16 §2 asks for.

## Evidence

- DOC: COND 8 / 24 (UM Table 3-4), layouts (TR Appendix A), compute field (TR p. B-2). The encoder reproduces the
  contract's asm21k word 023e7801fd01 (DOMAIN_V10, OBS of the assembler).
- TEST: two methods (big-integer SSFR vs Fraction round-half-even; shared-path condition probe vs per-family
  checks; v13 step hooks vs an own branch-word interpreter); a third SSFR formula in oracle.v16.coverage; the diff
  against the committed v0.15 output; field positions re-typed in oracle.v16.words.
- OBS cells of DOMAIN_V16 §1 and §3 are hand rows (values from the contract text, not from the round 6 tsv).
- HYP as DOMAIN_V16 lists it: other ties (HV-ssfr-tie), MODE1 other than 0x14FC, the conditions and forms not on the
  card.

## Questions

- None open. Q16-1 was ruled (R16-1, DOMAIN_V16 §3 at main 9d7852d): btst_r with p outside 0…127 keeps F5 (no
  register written, sz = 1 known, sv = 1, ss = 0); btst_i keeps 0…127. Implemented: the Ambiguous / Open guards are
  gone, the 2 v0.15 rows (`v14:v13:F5:lifted`, `v14:v13:v12:L2:notlifted`, p = 128) are back in the slice unchanged,
  and rows `F:btst_f5` (35) and programs `Z:f5` (128) cover p = −1, −128, 128, 256, 0x80000000, plain and followed by
  an SZ reader. R16-3 (IF NOT SZ CALL at 0xFFFFFF) confirmed as read; no change.

## Uncertainty

- Program rows are logical (no decoder); the words array is the only binary part.
- jump / call / rts programs follow DOMAIN_V4–V7 as written; they were not in any earlier oracle program corpus
  (only v0.4–v0.7 rows), so the integration run is the first program-level comparison of those ops against lab::v16.

## Blockers

None.

## Next check

Coordinator: add the OPS entry above, run integration.v16.ops against lab::v16 (rows, programs, and a words check),
(Q16-1 is ruled: R16-1).

# Oracle handoff (contract v0.17: lab.v17ops.v1)

- Base commit: 282465d (main, fast-forwarded into lab/oracle; includes af5c506 D-053 / DOMAIN_V17 and the §3.1
  rulings R17-1…R17-4).
- Paths changed: oracle/ only. New: v17_exact.py, v17_encode.py, generate_v17.py, v17/ops.json, tests/v17_second.py,
  tests/common_v17.py, tests/test_v17_{exact,repeat,coverage,diff,words}.py. Modified: v13_exact.py (optional
  `hooks.extra_ops` / `hooks.extra_execute` in step; default absent, the v0.13…v0.16 outputs are byte-identical),
  CMakeLists.txt (CTest oracle.v17.*), ORACLE.md ("Contract v0.17"), HANDOFF.md.
- Dependencies: none beyond the Python 3.10+ stdlib.
- Independence: nothing under machine/, decoder/, assembler/ or research/g21k was read or run; lab::v17 was not
  used. Layouts from the TR opcode figures (Type 14 p. A-63, Type 18 p. A-72, read from the rendered PDF pages),
  Table A-5 (pp. A-19…A-22) and Table A-9 (p. A-26). Only the asm21k store word 117b0000c106 was taken from STATUS.md
  as a consistency check.

## Commands

~~~bash
python3 -I -B oracle/generate_v17.py --seed 21717 --count 512 | sha256sum
cmp <(python3 -I -B oracle/generate_v17.py --seed 21717 --count 512) oracle/v17/ops.json
LAB_JOBS=24 bash scripts/test.sh
ctest --test-dir build -R '^oracle\.v17\.' --output-on-failure
~~~

## Results (TEST)

- lab.v17ops.v1: oracle/v17/ops.json, 2128 rows, 2363 programs and 44 words, seed 21717, count 512,
  sha256 38e6dc3123f195b1c46d0cc8f97134187d8c1295a01bf1f563a525fe6babdeab.
- Rows: hand 44; M 338 (bit 126, load 126, address 56, mode1_bad 24, noncanonical 6); T 302 (v0.16 rows with
  settling = true, every v0.16 op); v16 slice 932 (none changed); draw 512.
- Programs: v16 1774 (unchanged, mode1_settling = false); K 589 (safe 256, unsafe 152, seq 43, slot 37, order 30,
  domain 20, loop 19, entry 11, safe_err 10, call 4, r15_5 4, seq_broken 3).
- Words: 44 (21 ok, 23 unsupported). `MODE1 = DM(0xC000)` = 107b0000c000; `BIT SET MODE1 0x00010000` =
  140b00010000; `BIT CLR MODE1 0x00010000` = 142b00010000.
- Both derivations agree on every row and program.
- CTest: oracle.v17.exact (9), .repeat (7), .coverage (9), .diff (4), .words (4); all pass. Full suite
  `LAB_JOBS=24 bash scripts/test.sh` (main 78f6865 + this lane; 282465d changes only scripts/g4p.sh): 100% passed,
  0 failed of 768 (41 skips: hardware / upstream / rehearsal). Release, GCC 13 (/usr/bin/g++-13), fresh build tree:
  the build succeeds and oracle.v13.* … oracle.v17.* (24 tests) pass.

## Integration entry (coordinator: integration/g3v13.py)

Add `"17": ("generate_v17.py", 21717, 512, "38e6dc3123f195b1c46d0cc8f97134187d8c1295a01bf1f563a525fe6babdeab")` and a
v17probe against lab::v17. The runner needs: the three ops; the row key `settling` (Machine::mode1_settling in) and
the outcome keys `mode1_out` / `settling_out` (null on error); the state key `mode1_settling`. Words check as for
v16: lab::v17::decode(word) gives `decode` and the `ins`.

## Evidence

- DOC: the TR figures and tables above. TEST: two methods (v17_exact via v13 step hooks; tests/v17_second.py with a
  name-built safe set and the forms run as a NOP through the v0.16 second interpreter plus the MODE1 effect);
  field positions re-typed in oracle.v17.words. OBS: 117b0000c106 (asm21k, STATUS.md) equals the encoder's store
  word.
- HYP as DOMAIN_V17 §5 lists it (HV-rnd32-switch / restore / nest): the float results here are the contract's
  RND32 = 0 / 1 models, not card readings.

## Rulings (§3.1) and what changed

- The first draft held the R17-1 cases back as Ambiguous (settling against a field / register / later error).
  After the rulings: field and register errors and branch / DO bad_sequence and loop-active checks keep their
  error; the settling refusal beats every later error and the condition. Changed in v17_exact / v17_second; the
  T rows of abs_f32 and sub_f32 (v0.16 unsupported_number) are now emitted; new rows (hand) and K:order programs.
- R17-3: the loop-end refusal now checks every loop on the stack (was the innermost); K:loop:outer_end_entry.
- R17-2 and R17-4 already matched (no change).
- SREG = 0xB: already the encoder's value.

## Questions (open, not emitted)

- Q17-1: settling refusal against the R15-5 bound. Q17-2: slot / loop-end refusal against the form's own error of
  another class or the bound, and loop end meeting settling. Minimal examples in ORACLE.md.

## Blockers

None.

## Next check

Coordinator: add the OPS entry, run integration.v17.ops against lab::v17 (rows, programs, words); rule Q17-1 / Q17-2
if wanted.
