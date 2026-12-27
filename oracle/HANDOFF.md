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
