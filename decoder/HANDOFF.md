# Decoder lane handoff (G1)

- Branch: `lab/decoder`. Base commit: `1abe375` (SHARC Lab G0 baseline).
- Worktree: `<projects>/sharc-lab-workers/decoder`. Only `decoder/` is changed.

## Paths changed

- `decoder/CMakeLists.txt`: the `lab_decoder` static library (links `lab_contract`), `decoder_test`, and 4 CTest entries
- `decoder/src/decode.cpp`: `lab::Decoded lab::decode(std::uint64_t)`
- `decoder/cases.tsv`: 10 ok rows, 18 unsupported rows and 4 bad_word rows, in SPEC format
- `decoder/FIELDS.md`: bit-by-bit derivations, DOC citations, excluded status effects, uncertainties
- `decoder/tests/decoder_test.cpp`: `decoder.valid`, `decoder.invalid` and `decoder.sweep`. It parses the TSV, whose path CMake passes in.
- `decoder/tests/check_cases.py`: `decoder.tsv_format`, a TSV format and coverage check that does not depend on the decoder
- `decoder/HANDOFF.md`

No new dependencies. The C++ code uses only the standard library and the Python code only the standard library.

## Supported form

Only `Fn = Fx * Fy` (≡ `IF TRUE Fn = Fx*Fy`): Type 2 compute with COND=31
(TRUE) and a single-function multiplier compute field (bit22=0, CU=01,
OPCODE=0x30). Every reserved bit must be zero. Canonical mask:
`(w & 0xfffffffff000) == 0x013e00130000`. The result is `mul_f32{dst=RN (11-8), lhs=RX (7-4), rhs=RY (3-0)}`.
Any bit at position 48 or higher gives `bad_word`. Every other word gives `unsupported`. Neither error carries an instruction.

Positive words: `013e00130259` F2=F5*F9 (2,5,9) and `013e00130c3e` F12=F3*F14
(12,3,14) are the primary words. Further distinct-register words: `013e0013001f` (0,1,15),
`013e00130fe0` (15,14,0), `013e00130786` (7,8,6), `013e00130ad4` (10,13,4).
Aliasing words (test separately): `013e0013044b` (4,4,11), `013e00130611` (6,1,1),
`013e00130333` (3,3,3), `013e00130bab` (11,10,11).

## Build / test commands

```
cd <projects>/sharc-lab-workers/decoder
LAB_JOBS=4 bash scripts/test.sh                       # Debug, ./build
rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 \
  cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release && \
  cmake --build build-release --parallel 4 && \
  ctest --test-dir build-release --output-on-failure
```

## Results (TEST, 2026-12-26, run from clean trees)

Environment: Ubuntu 24.04, g++-13 13.3.0. Both `build/CMakeCache.txt` and
`build-release/CMakeCache.txt` show `CMAKE_CXX_COMPILER:FILEPATH=/usr/bin/g++-13`.
CMake 3.28.3. Python3 found by CMake is `<home>/.local/bin/python3.11` (3.11.15). Release flags are `-O3 -DNDEBUG`.

| Test | Debug | Release | Content |
|---|---|---|---|
| contract, vectors (G0) | pass | pass | unchanged |
| decoder.valid | pass | pass | 10 ok rows (6 distinct-register), 10 checks |
| decoder.invalid | pass | pass | 22 error rows; plus every bit 48-63 OR'd onto 12 base words (192 checks); 214 checks |
| decoder.sweep | pass | pass | 48 single-bit flips × 10 positive words; all 4096 register combinations; COND 0-30; all 1023 other CU/opcode combinations; 1,000,000 random words with seed 21065 (125,000 forced onto the pattern were accepted, and every other word was rejected); 1,005,630 checks |
| decoder.tsv_format | pass | pass | header, tabs, LF, UTF-8, hex width, `---` fields, coverage |

6/6 tests pass in each build. Tests use explicit failure counters, never `assert`.

Mutation check (manual, Debug): each of the following decoder changes makes at least one
ctest fail: removing the COND check, removing the 32-23 reserved check, removing the CU check,
swapping lhs/rhs, returning unsupported instead of bad_word, and removing the bit-22 check.
Row `013e00530259` was added so that `decoder.invalid` itself catches the bit-22 mutation.

## Evidence

DOC: ADSP-21065L Technical Reference Rev 2.0 (sha256 `2395faeb…4c69`):
- p. A-32 / PDF 52: Type 2 opcode figure
- p. A-19 / PDF 39: unspecified bits
- p. A-20 / PDF 40: Table A-5 (CU codes)
- p. B-2 / PDF 106: single-function compute field
- p. B-51 / PDF 155: Table B-3 (`Fn = Fx*Fy` = `0011 0000`)
- p. B-62 / PDF 166: flags

User's Manual Rev 2.0 (sha256 `f13a9673…85d8`):
- p. 3-15 / PDF 117: Table 3-4 (TRUE = 31)
- pp. 2-33 and 2-34: rounding, ASTAT and STKY flags

Full table in FIELDS.md. The figures were checked visually on page renders, in addition to the extracted text.
Independence: positive words were assembled by hand from the figures. A separate
Python one-liner that composes fields arithmetically reproduced all 16 derived
words (10 ok rows plus 6 constructed negatives). The one-liner was not committed and
shares no code with the decoder.

## Uncertainty

- U1: the TR says hardware *ignores* unspecified bits (39-38 and 32-23 in Type 2). The decoder
  rejects non-zero values on purpose, as conservative lab policy, so
  `017e00130259` etc. are `unsupported` here even though silicon would probably
  multiply. HYP. It is not a hardware claim.
- U2: UM Table 3-4 numbers LCE and NOT LCE both as 15. This does not matter because only COND=31 is accepted.
- Excluded effects (FIELDS.md): MN/MV/MU/MI, MVS/MUS/MIS, TRUNC/RND32, the 40-bit
  register file, denormal flush, no inexact flag, exceptions, timing. MODE1 bit
  positions for TRUNC/RND32 disagree between UM Table 2-7 (bits 0/1) and UM
  Table 2-2 / TR Table E-6 (bits 15/16). This does not affect the decoder.

## Blockers

None.

## Next check

- G2 still needs an independent manual review of at least one encoding by someone other
  than the decoder lane. Suggested: re-derive `013e00130c3e` from TR pp. A-32, B-2 and B-51
  and UM p. 3-15.
- The integrator should use the 6 distinct-register rows for the main run and the 4
  aliasing rows separately.

---

# Decoder lane handoff (G3, contract v0.2)

- Branch `lab/decoder`, fast-forwarded to main `4236c74` (base commit for G3).
- Only `decoder/` was changed. `lab::decode` (v0.1) and its tests are unchanged.
- Independence: `integration/kernels/` and `integration/review_cases.tsv` were
  not read. The register and address values are my own choice.

## Paths changed

- `decoder/src/decode_v2.cpp`: `lab::v2::decode`, built into `lab_decoder`. It still links only `lab_contract`.
- `decoder/cases_v2.tsv`: 96 rows: 23 ok, 68 unsupported, 5 bad_word. Header `word status op rn rx ry ireg imm delayed`.
- `decoder/FIELDS_V2.md`: bit-by-bit derivations, citations E1-E14, negatives, excluded effects, U1-U4.
- `decoder/tests/decoder_v2_test.cpp`: `decoder.v2.valid`, `decoder.v2.invalid`, `decoder.v2.sweep`.
- `decoder/CMakeLists.txt`: the source, the test executable and 3 CTest entries.

No new dependencies.

## Supported forms (all other words: unsupported; bits >= 48: bad_word)

| op | Encoding (mask / value) | Fields |
|---|---|---|
| mul_f32 | `fffffffff000` / `013e00130000` | rn 11-8, rx 7-4, ry 3-0 |
| mul_ssfr | `fffffffff000` / `013e00179000` (opcode 0x79 = `01yx f00r`, SSFR) | rn 11-8, rx 7-4, ry 3-0 |
| dm_load | `f1f000000000` / `a00000000000` (Type 15, G=0, D=0, UREG 0x00-0x0F) | ireg 43-41, rn 35-32, imm 31-0 |
| dm_store | `f1f000000000` / `a10000000000` (D=1) | same |
| jump | `ffffff000000` / `063e04000000` (Type 8 direct, B=0, A=0, COND 31, J=1, CI=0) | imm 23-0, delayed=1 |

Positive words: mul_f32 4, mul_ssfr 5, dm_load 5, dm_store 5, jump 4.

## Commands and results (GCC 13.3, 2026-12-26)

    LAB_JOBS=4 bash scripts/test.sh            # Debug ./build: 45/45 passed
    rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release \
      && cmake --build build-release -j4 && ctest --test-dir build-release --output-on-failure   # 45/45 passed

- `decoder.v2.valid`: 23 checks. Each TSV row is checked against the decoder and against the test's mask/value oracle.
- `decoder.v2.invalid`: 473 checks. These are the 73 error rows plus bits 48-63 set on every positive word, on 0 and on all ones.
- `decoder.v2.sweep`: 1,523,228 checks, 0 failures. It covers:
  - every single-bit flip of every positive word;
  - all 4096 register combinations for both multiplies;
  - all 32 COND values;
  - all 1024 CU/opcode values times bit 22;
  - all 256 UREG values times D times G;
  - every Ia × Rn combination;
  - all 512 B/A/J/CI/COND combinations;
  - all 256 values of bits 47-40 on each base;
  - every combination of the Type 2 and Type 8 blank bits;
  - 1,500,000 random words (seed `0x21065`, half biased toward the patterns, 578,399 accepted), all equal to the oracle.
- Hand mutation check (not committed, Release build): 16 of 16 mutants killed. The mutants were:
  - G check dropped;
  - UREG check narrowed to 39-37;
  - D polarity swapped;
  - J check dropped;
  - bit-25 check dropped;
  - SSFR opcode 0x78;
  - bits 32-27 check dropped;
  - CI check dropped;
  - imm truncated to 24 bits;
  - Type 2 bits 39-38 check dropped;
  - bad_word threshold at bit 47;
  - LA check dropped;
  - B check dropped;
  - bit 22 check dropped;
  - ireg width 2;
  - delayed flag not set.

## Evidence

DOC: TR Rev 2.0 (sha256 `2395faeb…4c69`):
- A-19..A-23, Table A-5;
- A-26, Table A-9;
- A-45..A-47, Type 8;
- A-63, A-65..A-67, Types 14, 15 and 16;
- B-2, B-50..B-52, Tables B-3 and B-4;
- B-54.

DOC: UM Table 3-4.

The figures for Type 8, Type 15 and Table B-4 were checked on page renders. A scratch field composer (Python, not committed) reproduced all 23 positive words.

TEST: the commands above.

## Uncertainty

- **U1 (needs an independent check): the polarity of the Type 15 D bit.** TR A-66 defines D only as "read or write". D = 0 read / 1 write is taken from Table A-5 DMD/PMD, the only direction definition in the manual. It is DOC by analogy, not an explicit statement. If an independent source disagrees, swap dm_load and dm_store in `type15()` and the TSV.
- U2: with G = 0 the I field is read as I0-I7 (Table A-5 G and DMI).
- U3: the D-004 policy applies to the blank bits: Type 2 39-38 and 32-23, Type 8 32-27 and 25. Type 15 has no blank bits and no COND field, so it has no conditional variant.

## Blockers

None.

## Next check

- The coordinator or oracle lane should confirm U1, for example with a MAME or snd-pulsar Type 15 decode, or by comparing with the hand-assembled kernel words in `integration/kernels/`.
- Then compare the kernel words with `lab::v2::decode` in integration.

---

# Decoder lane handoff (G3b, contract v0.3, D-019)

- Base commit: branch `lab/decoder` fast-forwarded to main `684908e`.
- Only `decoder/` changed. The v0.1 and v0.2 decoders and their tests are unchanged.
- **Independence:** these inputs were not read:
  - `research/g21k/fixtures/`
  - the `research/g21k/*.md` tables
  - `experimental/llvm-sharc/`
  - `integration/kernels/gain.tsv`

  From V3-KERNELS.md only the forms list was read.

## Paths changed

- `decoder/src/decode_v3.cpp`: `lab::v3::decode`, built into `lab_decoder`. lab_decoder still links only `lab_contract`.
- `decoder/cases_v3.tsv`: 129 rows (50 ok, 74 unsupported, 5 bad_word).
- `decoder/FIELDS_V3.md`: citations F1-F16, per-form derivations, unused-field policy, negatives, uncertainties U1-U5.
- `decoder/tests/decoder_v3_test.cpp`: `decoder.v3.valid`, `decoder.v3.invalid` and `decoder.v3.sweep`.
- `decoder/CMakeLists.txt`.

## Supported (everything else unsupported; bits >= 48 give bad_word)

Type 2 compute takes COND ∈ {31 always, 0 eq, 16 ne, 1 lt, 17 ge, 2 le, 18 gt}. Bit 22 must be 0, and the blank bits 39-38 and 32-23 must be 0. The supported compute ops:

| op | CU | opcode | rule for unused fields |
|---|---|---|---|
| add_i32 | 00 | 0x01 | – |
| add_f32 | 00 | 0x81 | – |
| sub_f32 | 00 | 0x82 | – |
| pass_f32 | 00 | 0xA1 | RY must be 0 |
| comp_f32 | 00 | 0x8A | RN must be 0 |
| mul_f32 | 01 | 0x30 | – |
| mul_ssfr | 01 | 0x79 | – |

The other forms:
- **Type 14** (`000 100 G D UREG ADDR`): G = 0. D = 0 gives dm_load_abs, D = 1 gives dm_store_abs. UREG must be 0x00-0x0F.
- **Type 15:** as in v0.2.
- **Type 17** (`000 01111 UREG DATA`): load_imm, with UREG 0x00-0x0F.
- **Type 8:** JUMP (DB), as in v0.2.
- **Type 21:** NOP is the single word `000000000000`. Bits 47-39 are fixed at zero by the figure, and bits 38-0 are blank and must be zero under D-004.

Positive rows per op:

| op | rows |
|---|---|
| mul_f32 | 3 |
| mul_ssfr | 3 |
| add_f32 | 4 |
| sub_f32 | 4 |
| pass_f32 | 4 |
| comp_f32 | 4 |
| add_i32 | 4 |
| dm_load | 3 |
| dm_store | 4 |
| dm_load_abs | 4 |
| dm_store_abs | 4 |
| load_imm | 4 |
| jump | 4 |
| nop | 1 (unique word) |

Every condition has at least 2 rows.

## Commands and results (GCC 13.3, 2026-12-27)

    LAB_JOBS=4 bash scripts/test.sh     # Debug: 116/116 passed
    rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release \
      && cmake --build build-release -j4 && ctest --test-dir build-release --output-on-failure   # 116/116 passed

- **decoder.v3.valid:** 50 checks. Each TSV row is checked against both the decoder and the independent mask/value oracle.
- **decoder.v3.invalid:** 911 checks. The oracle agrees on every error row.
- **decoder.v3.sweep:** 2,053,004 checks, 0 failures. The sweep covers:
  - bit flips of every positive word;
  - 4096 register combinations × 7 compute ops;
  - all 32 COND values;
  - all CU × opcode × bit-22 combinations;
  - all 256 UREG codes for Types 14, 15 and 17, crossed with G and D;
  - jump B/A/J/CI/COND;
  - bits 47-40 on every base;
  - every NOP body bit;
  - Type 2 blank bits;
  - 2,000,000 random words (seed 0x21065; 489,551 accepted).
- **Mutation check by hand (not committed):** 18 mutants run, and the tests killed 17. The killed mutants covered:
  - the GT code;
  - LE decoded as LT;
  - the PASS RY check;
  - the COMP RN check;
  - the add_i32 opcode;
  - the Type 14 G check;
  - the Type 14 D polarity;
  - the Type 17 code;
  - NOP bit 39;
  - the NOP blank bits;
  - the UREG width;
  - the multifunction check;
  - the Type 2 blank bits;
  - jump accepting conditions;
  - CU 10 accepted;
  - the Type 14 selector, killed by the sweep only;
  - the cond field dropped.

  The one survivor writes RY into the output for PASS. That field is already forced to 0, so the mutant is equivalent.

## Uncertainties

- **U1: D polarity for Type 14.** D = 0 is read and D = 1 is write, by analogy with Table A-5's DMD entry; this is the same reasoning as assumption A-7. No TR statement gives the polarity for Type 14 explicitly. It needs a cross-check against asm21k by the coordinator.
- **U2: unused register fields.** COMP's RN and PASS's RY must be zero as lab policy. The TR does not call them unspecified.
- **U3: TR Table B-2 wording.** The table says "Fn = COMP(Fx, Fy)", but page B-31 gives no destination. I follow B-31. The opcode is 0x8A either way.
- **U4: condition evaluation.** Questions about how conditions evaluate (DOMAIN_V3) do not affect decoding. The code numbers themselves are unambiguous.
- **U5: blank bits.** The D-004 rule applies as listed in FIELDS_V3.md.

## Blockers

None.

## Next check

- The coordinator compares `lab::v3::decode` with the asm21k a8 words, through integration.
- Any disagreement on U1 or U2 should come back with the exact word.

---

# Decoder lane handoff (G3c, contract v0.4, D-022)

- **Base commit:** `lab/decoder` was at `0f0ac23`. `git merge --no-edit main` fast-forwarded it to main `9335a85`. No merge commit was needed.
- Only `decoder/` changed. The v0.1, v0.2 and v0.3 decoders and their tests are unchanged.
- **Independence:** I did not read `integration/kernels/V4-KERNELS.md`, `research/g21k/`, `experimental/llvm-sharc/` or the other lanes' folders. The encodings come from TR A-45..A-47, B-94..B-105 and Table A-5 (FIELDS_V4.md G1-G14).

## Paths changed

- `decoder/src/decode_v4.cpp`: `lab::v4::decode`, added to `lab_decoder`, which still links only `lab_contract`. It handles Type 8 direct and the Type 2 multifunction fields itself and passes every other word to `lab::v3::decode`. The v0.3 forms therefore decode identically by construction.
- `decoder/cases_v4.tsv`: 238 rows (93 ok, 140 unsupported, 5 bad_word). Each row has its bit-level working in `comment`.
- `decoder/FIELDS_V4.md`: citations, field tables, hand examples, negatives and uncertainties U1-U4.
- `decoder/tests/decoder_v4_test.cpp`: the tests `decoder.v4.valid`, `decoder.v4.invalid`, `decoder.v4.sweep` and `decoder.v4.v3_equiv`.
- `decoder/tests/mutants_v4.py`: a manual mutation-sensitivity script. It is not a CTest because it rebuilds once per mutant.
- `decoder/CMakeLists.txt`: adds the source, the test executable and 4 CTest entries.

No new dependencies.

## cases_v4.tsv header (exact, tab-separated, LF)

    word	status	op	cond	rn	rx	ry	ireg	imm	delayed	ra	rs	rxa	rya	comment

These are the cases_v3.tsv columns, then `ra rs rxa rya`, then a final
`comment` column. Conventions:
- **ok rows:** an unused field is `-`, register fields are decimal, and `imm` is 8 hex digits.
- **`delayed` column:** 0/1 for jump and 0 otherwise.
- **error rows:** columns 3-14 are `---`.
- **comment:** free text with no tabs. It is never empty.

## Supported (everything else unsupported; bits >= 48 give bad_word)

- **All v0.3 forms**, unchanged.
- **jump:** Type 8 direct (`000 00110`). B = 0, A = 0, CI = 0, and the blank bits 32-27 and 25 must be 0. COND must be in {TRUE, EQ, NE, LT, GE, LE, GT}. J (bit 26) gives `delayed`, and `imm` = ADDR.
- **The four new compute forms** use the Type 2 outer word, with the v0.3 COND set and blank bits:
  - **mf_mul_add / mf_mul_sub:** 22 = 1 and 21-16 = `011000` / `011001`.
  - **mf_mul_addsub:** 22 = 1, 21-20 = `11`, and FS in 19-16.
  - **addsub_f32:** 22 = 0, 21-20 = `00` and 19-16 = `1111`.
  - **Fields:** FM → rn, FA → ra and FS → rs. The bank fields map as FXM → 0-3, FYM → 4-7, FXA → 8-11 and FYA → 12-15. In addsub_f32, FX and FY (4 bits each) go to rxa and rya.
  - **Destinations** must be pairwise distinct. Any coincidence is unsupported.

## Commands and results (GCC 13.3, 2026-12-27)

    LAB_JOBS=4 bash scripts/test.sh     # Debug: 140/140 passed (3 module.* tests skip as before)
    rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release \
      && cmake --build build-release -j4 && ctest --test-dir build-release --output-on-failure   # 140/140 passed
    LAB_JOBS=4 python3 decoder/tests/mutants_v4.py <scratch dir>   # 37 of 37 mutants killed

- **decoder.v4.valid:** 186 checks, 0 failures. Each row is checked against the decoder, the independent mask/value oracle and the v0.3 rule. The coverage gates are:
  - every bank index in every field of each multifunction op;
  - every condition on the new compute forms;
  - every condition × delayed/nondelayed for jumps.
- **decoder.v4.invalid:** 1,810 checks, 0 failures.
- **decoder.v4.sweep:** 18,872,532 checks, 0 failures. It covers:
  - all 2^23 compute fields under TRUE and GT, with exactly 2,088,960 new-form words accepted, as predicted;
  - all 2^16 Type 8 control-bit combinations;
  - the COND, bits 47-40 and blank-bit sweeps;
  - 2,000,000 random words (seed 0x21065; 382,595 accepted).
- **decoder.v4.v3_equiv:** 21,174,222 checks, 0 failures. Wherever v3 accepts a word, v4 returns the identical instruction. Where v3 rejects a word and v4 accepts it, the result is a new op or a new jump variant. The random part used seed 0x30004, and 436,912 of its words were v3-accepted.
- **Mutants**, all killed:
  - mf blank bits and cond;
  - the dual add/sub selector (0111, ignoring CU);
  - each of the distinct-destination checks;
  - sum and difference swapped, Fx and Fy swapped, FM and FA swapped, FXM and FYM swapped;
  - each bank base;
  - the 10 (fixed) selector;
  - the FLOAT and FIX opcodes;
  - add and sub swapped;
  - the rs field width;
  - jump B, LA, CI, blank 25, blank 32-27, cond, J polarity, always-delayed and imm width;
  - the GT code and LE → LT;
  - PC-relative accepted;
  - from_v3 dropping cond, imm or ireg;
  - multifunction routed to v3.

  One mutant was left out as equivalent: from_v3 dropping `delayed`, because every Type 8 word is routed to `type8_direct`.

## Evidence

- **DOC:** TR Rev 2.0 (sha256 `2395faeb…4c69`):
  - A-45..A-47 (Type 8);
  - Table A-5 (J: 0 nondelayed, 1 delayed);
  - B-94..B-105 (Figure B-4, B-96, B-98, B-100, B-101, Table B-10, B-104, Table B-11);
  - B-3..B-5 (Tables B-1 and B-2, checked for opcode collisions).

  UM Table 3-4. I checked the B-98, B-101 and B-104 figures on page renders.
- **TEST:** the commands above.

## Uncertainty

- **U1 (bank code → register).** I map code k to base + k. The TR gives the banks only as sets ("R3-R0", `F3-0 * F7-4`), and no code table. The contract states the same mapping. This is DOC-implied, not DOC-explicit, and it needs the asm21k cross-check in integration.
- **U2 (Table B-10 typos).** "R15-122" and the missing `011100` are irrelevant, because both opcodes are rejected.
- **U3 (no float average).** Table B-10 lists no float average form.
- **U4 (D-004).** This is the existing D-004 policy. The new compute fields have no blank bits.
- No ambiguity blocked a supported form, so I rejected no word for TR doubt beyond what the contract already excludes.
- The v0.3 U1, the Type 14/15 D polarity, still stands.

## Blockers

None.

## Next check

- The coordinator should compare `lab::v4::decode` with the asm21k words for the V4 kernels through integration, starting with U1: a multifunction word with a non-zero code in each bank field.
- Any disagreement should come back with the exact word.

---

# Decoder lane handoff (G3d, contract v0.5, D-023)

- **Base commit:** `lab/decoder` was at `49cc35f`. `git merge --no-edit main` fast-forwarded it to main `d2e7644`. No merge commit was needed.
- Only `decoder/` changed. The v0.1-v0.4 decoders, their TSVs and tests are unchanged.
- **Independence:** I did not read `integration/kernels/V5-KERNELS.md`, `research/g21k/`, `experimental/` or the other lanes' folders. The jump_pc encoding comes from TR A-45/A-47 (figure checked on a page render), Types 9/10 from A-50/A-53, precedence from UM p. 2-10 (FIELDS_V5.md H1-H8).

## Paths changed

- `decoder/src/decode_v5.cpp`: `lab::v5::decode`, added to `lab_decoder` (still links only `lab_contract`). It decodes Type 8 (direct and PC-relative) and the Type 2 multifunction fields itself and passes every other word to `lab::v4::decode`.
- `decoder/cases_v5.tsv`: 312 rows (140 ok, 165 unsupported, 7 bad_word).
- `decoder/FIELDS_V5.md`: citations, the jump_pc field table, hand examples, the destination-rule table, negatives, uncertainties.
- `decoder/tests/decoder_v5_test.cpp`: `decoder.v5.valid`, `decoder.v5.invalid`, `decoder.v5.sweep`, `decoder.v5.v4_equiv`.
- `decoder/tests/mutants_v5.py`: manual mutation script (not a CTest).
- `decoder/CMakeLists.txt`: source, test executable, 4 CTest entries.

No new dependencies. The integration CMake can require `decoder/cases_v5.tsv` and `decoder/src/decode_v5.cpp`; both exist.

## cases_v5.tsv header (identical to cases_v4.tsv)

    word	status	op	cond	rn	rx	ry	ireg	imm	delayed	ra	rs	rxa	rya	comment

Conventions as v0.4. For `jump_pc`, `imm` is the raw 24-bit RELADDR as 8 hex digits (e.g. `00ffffff` = -1) and `delayed` is 0/1.

Row composition (312):
- 26 jump_pc ok rows: every COND × delayed/nondelayed; RELADDR edges `000000`, `000001`, `7fffff`, `800000`, `ffffff` (each twice), forward and backward values (`000002`, `000003`, `000004`, `0000a4`, `000100`, `123456`, `7ffffe`; `fffffe`, `fffffd`, `fffffc`, `fffff0`, `edcba9`, `800001`).
- 21 overlap ok rows: mf_mul_add m=a 6, mf_mul_sub m=a 6, mf_mul_addsub m=a 4 and m=s 5 (6 of them are former v0.4 negatives).
- ra == rs negatives: 5 new mf_mul_addsub + 3 new addsub_f32, plus the 5 carried over from v0.4 (3 mf_mul_addsub incl. FS=FM=FA, 2 addsub_f32).
- jump_pc / Type 9 / Type 10 negatives: CALL (3), LA (2), CI (2), CALL+A+CI, blank 25, blank 27, blank 32, blank 32-27, 8 conditions outside the set, Type 9 indirect and PC-relative (4), Type 10 (3); 2 bad_word on jump_pc words.
- All other cases_v4.tsv rows as v0.4 regression rows (comment prefixed `v0.4 regression |`).

**Former v0.4 negatives that are ok in v0.5 (10):**

| word | v0.5 decode |
|---|---|
| `013e0058551b` | mf_mul_add always, F5=F0*F5, F5=F10+F15 (m=a) |
| `010000589955` | mf_mul_add eq, F9=F1*F5, F9=F9+F13 (m=a) |
| `013e0059551b` | mf_mul_sub always, F5=F0*F5, F5=F10-F15 (m=a) |
| `010000599955` | mf_mul_sub eq, F9=F1*F5, F9=F9-F13 (m=a) |
| `013e0072291b` | mf_mul_addsub always, rn=2 ra=9 rs=2 (m=s) |
| `013e0072991b` | mf_mul_addsub always, rn=9 ra=9 rs=2 (m=a) |
| `073e04000002` | jump_pc always, imm 000002, delayed |
| `073e00000002` | jump_pc always, imm 000002, nondelayed |
| `072400fffffe` | jump_pc gt, imm fffffe (rel -2), nondelayed |
| `073e04000100` | jump_pc always, imm 000100, delayed (was a v0.3 regression negative) |

Still unsupported from that v0.4 group: `013e0075251b`, `013e0079291b` (FS = FA) and `013e0076661b` (FS = FM = FA).

## Commands and results (GCC 13.3, 2026-12-27)

    LAB_JOBS=4 bash scripts/test.sh     # Debug: 166/166 passed (3 module.* tests skip as before)
    rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release \
      && cmake --build build-release -j4 && ctest --test-dir build-release --output-on-failure   # 166/166 passed
    LAB_JOBS=4 python3 decoder/tests/mutants_v5.py <scratch dir>   # 35 of 35 mutants killed

- **decoder.v5.valid:** 280 checks, 0 failures. Every ok row is checked against the decoder, the independent mask/value oracle and the v0.4 rule. Gates: every COND × delayed for jump and jump_pc; all five RELADDR edges; ≥3 forward and ≥3 backward jump_pc rows; ≥3 m=a rows per multifunction op and ≥3 m=s rows; every bank index in every field.
- **decoder.v5.invalid:** 490,040 checks, 0 failures: the 172 error rows, bits 48-63 on every ok word, and ra == rs for every register/bank combination under all 7 conditions (mf_mul_addsub and addsub_f32).
- **decoder.v5.sweep:** 52,609,197 checks, 0 failures:
  - all 2^23 compute fields under TRUE and GT: 2,351,104 new-form words accepted, 262,144 of them overlap words, both as predicted;
  - all 2^16 Type 8 control-bit combinations for both selectors;
  - every RELADDR value (2^24) under TRUE/delayed and LT/nondelayed: imm equals the raw field;
  - bit 40 flip swaps jump and jump_pc with identical fields;
  - Types 9 (`08`, `09`), `04`, `05` and 100,000 Type 10 words (seed 0x10010) all unsupported;
  - COND, bits 47-40 and Type 2 blank-bit sweeps; 2,000,000 random words (seed 0x21065; 375,715 accepted).
- **decoder.v5.v4_equiv:** 36,079,032 checks, 0 failures. Deterministic part: all 2^23 compute fields under COND 31, 0, 18 and 3, and all Type 8 control bits for both selectors × 4 RELADDR values (3,196,565 v0.4-accepted words identical; 393,319 v0.5-only words, each a jump_pc or an overlap multifunction). Random seed 0x40005: 383,668 v0.4-accepted, 2,258 v0.5-only. Words both reject have the same error class.
- **Mutants** (all killed): the v0.4 rn==ra / rn==rs rules restored, ra==rs allowed (both ops), mf blank/cond, selectors, FM/FA swap, bank base, mf routed to v4, PC-relative rejected / decoded as jump / direct decoded as jump_pc, Type 9 PC-relative accepted, RELADDR sign-extended or 23 bits, jump_pc B/LA/CI/blank 25/blank 32-27/cond ignored, cond dropped, J polarity, jump_pc always delayed, GT code, LE → LT, from_v4 dropping cond/imm/ireg/rn. Not listed as equivalent: from_v4 dropping ra/rs/rxa/rya/delayed (those words never reach from_v4).

## Evidence

- **DOC:** TR Rev 2.0 (sha256 `2395faeb…4c69`): A-45, A-46, A-47 (Type 8, figures checked on render), A-50 and A-53 (Types 9/10), Table A-5; FIELDS_V4.md G6-G12 for the multifunction fields. UM Table 3-4; UM p. 2-10 and p. 13-7 (write precedence).
- **TEST:** the commands above.

## Uncertainty

- U1 (v0.4, unchanged): bank code k → base + k is DOC-implied.
- U2: blank bits 32-27 and 25 of the PC-relative form follow D-004, as for the direct form.
- U3: the decoder keeps RELADDR raw; the target rule (own address + rel, HV-pcrel) belongs to the machine lane and is not tested here.
- The cases_v4.tsv comments for `043e04000000` / `053e00000000` call them "Type 9"; TR A-50 shows Type 9 is `08`/`09`. Status unaffected (both unsupported); corrected in cases_v5.tsv only, cases_v4.tsv left frozen.
- No ambiguous ISA semantics blocked a supported form.

## Blockers

None.

## Next check

- The coordinator compares `lab::v5::decode` with the asm21k words for the V5 kernels through integration, especially a backward jump_pc (RELADDR with bit 23 set) and an mf_mul_addsub word with rn = rs.

---

# Decoder lane handoff (G3e, contract v0.6, D-024)

- **Base commit:** `lab/decoder` was at `a337e05`. `git merge --no-edit main` fast-forwarded it to main `6f1a2a5`. No merge commit was needed.
- Only `decoder/` changed. The v0.1-v0.5 decoders, their TSVs and tests are unchanged.
- **Independence:** I did not read `integration/kernels/V6-KERNELS.md`, `research/g21k/`, `experimental/` or the other lanes' folders. The encodings come from TR A-46/A-47 (Type 8), A-48..A-51 (Type 9), A-55..A-57 (Type 11) and Table A-5; the A-46, A-50, A-56 and A-57 figures were checked on page renders (FIELDS_V6.md K1-K10).

## Bit positions confirmed on the renders

- Type 9 PC-relative (A-50): 47-40 `00001001`, 39 B, 38 A, 37-33 COND, 32-27 RELADDR, 26 J, 25 E, 24 CI, 23 blank (empty cell), 22-0 COMPUTE. Indirect `00001000` has PMI 32-30, PMM 29-27.
- Type 11 RTS (A-56): 47-40 `00001010`, 39-38 blank, 37-33 COND, 32-27 blank, 26 J, 25 E, 24 LR, 23 blank, 22-0 COMPUTE. RTI (A-57) is `00001011`.
- Table A-5: E 0 = no ELSE, 1 = ELSE; LR 0 = no loop reentry; B 1 = call; J 1 = delayed.
- No bit used by a supported form was ambiguous.

## Paths changed

- `decoder/src/decode_v6.cpp`: `lab::v6::decode`, added to `lab_decoder` (still links only `lab_contract`). It decodes Type 8 (jump/call, direct and PC-relative), Type 9 PC-relative and Type 11 RTS itself; the Type 9/11 compute field is decoded by passing the Type 2 word `013e` + field (COND TRUE) to `lab::v5::decode`, with the all-zero field as cop = nop. Every other word goes to `lab::v5::decode`.
- `decoder/cases_v6.tsv`: 554 rows (288 ok, 253 unsupported, 13 bad_word); header `word status op cond rn rx ry ireg imm delayed ra rs rxa rya cop else comment`.
- `decoder/FIELDS_V6.md`: citations, field tables, hand examples, compute/ELSE rules, former negatives, uncertainties.
- `decoder/tests/decoder_v6_test.cpp`: `decoder.v6.valid`, `decoder.v6.invalid`, `decoder.v6.sweep`, `decoder.v6.v5_equiv`.
- `decoder/tests/mutants_v6.py`: manual mutation script (not a CTest).
- `decoder/CMakeLists.txt`: source, test executable, 4 CTest entries.

No new dependencies.

## cases_v6.tsv conventions

- `cop` is an op name (`nop` if no compute; always `nop` for non-branch-with-compute ops); `else` is 0/1 (always 0 for other ops). Error rows have `---` in all 14 field columns.
- For rts / jump_pc6 / call_pc6 the register columns carry the cop's operands, with the cop's usage rules. `imm` is 8 hex digits: raw 24-bit field for call/call_pc, raw 6-bit RELADDR (`00000000`..`0000003f`) for jump_pc6/call_pc6, `-` for rts.

Row composition (554):
- 242 new rows (139 ok, 97 unsupported, 6 bad_word):
  - call and call_pc: every COND × delayed/nondelayed (14 each), address/RELADDR edges `000000`, `ffffff`, `7fffff`, `800000`;
  - jump_pc6 and call_pc6 without compute: every COND × delayed (14 each), RELADDR `00 1f 20 3f 01 3e 11 2a 10 30 04 3c 02 21`;
  - rts without compute: every COND × delayed (14);
  - parallel compute under TRUE: each of the 11 in-scope compute ops × {jump_pc6, call_pc6, rts} (33);
  - ELSE compute: each of the 11 ops × the 3 branch ops (33), covering all six non-TRUE conditions; plus a TR A-49-shaped `IF EQ CALL (PC,17) (DB), ELSE R6=R6+R1`, and D-023 overlap cops (rn = ra, rn = rs);
  - negatives: calls with LA, CI, LA+CI, blank 25/27/32, COND outside the set; jump (CI)/(LA) on both selectors; Type 9 with A, CI, A+CI, blank 23, COND outside the set, ELSE+TRUE, ELSE+nop, cond + parallel compute (single-function and multifunction), Type 9 indirect; 10 unsupported compute fields in Types 9/11 (unlisted ALU/multiplier opcodes, shifter, PASS with RY ≠ 0, COMP with RN ≠ 0, ra = rs in addsub/mf_mul_addsub, fixed-point multifunction, unlisted multifunction opcode); RTS (LR) ×3, RTI ×3, RTS blank 39/38/39-38/27/32/32-27/23, COND outside the set, ELSE+TRUE, ELSE+nop, cond + parallel compute; Type 10 ×3.
- 312 rows from cases_v5.tsv (comment prefixed `v0.5 regression |`). Four new negatives that duplicated v0.5 words were dropped in favour of the v0.5 rows.

**Former v0.5 negatives that are ok in v0.6 (9):** `07be04000010`, `07be00000010`, `078000000010` (call_pc); `06be04000200`, `06be00000200`, `068000000200`, `06be04000100` (call); `093e24000000` (jump_pc6 always, imm 04, delayed); `093ff8000000` (jump_pc6 always, imm 3f). Their comments say "v0.5 unsupported, v0.6 ok" and keep the old comment.

## Commands and results (GCC 13.3, 2026-12-27)

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh     # Debug: 195/195 passed (3 module.* tests skip as before)
    rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release \
      && cmake --build build-release -j4 && ctest --test-dir build-release --output-on-failure -j4   # 195/195 passed
    LAB_JOBS=4 python3 decoder/tests/mutants_v6.py <fresh scratch dir>   # 46 of 46 mutants killed

- **decoder.v6.valid:** 576 checks, 0 failures. Every ok row is checked against the decoder, the independent mask/value oracle in the test (its own Type 2 patterns for the compute field) and the v0.5 rule. Gates: every COND × delayed for jump, jump_pc, call, call_pc, rts, jump_pc6, call_pc6; RELADDR 00/1f/20/3f for both Type 9 ops; every compute op as cop, parallel and ELSE, for each of the three branch-with-compute ops; an ELSE row for every non-TRUE condition.
- **decoder.v6.invalid:** 7,188,020 checks, 0 failures: the 266 error rows; bits 48-63 on every ok word; for every accepted compute field (1,196,544) under Type 9 jump, Type 9 call and Type 11: ELSE with TRUE and conditional + parallel compute (7,179,264 words); ELSE with no compute for every COND × RELADDR × B × J.
- **decoder.v6.sweep:** 92,132,754 checks, 0 failures:
  - single-bit flips of every ok word against the oracle, with explicit expectations for A/CI/LR/blank bits, B (jump ↔ call, fields identical) and J;
  - all 2^23 compute fields in 6 Type 9/11 settings; accepted counts exactly 1,196,545 (TRUE, E=0: all cops + nop), 1,196,544 (E=1, non-TRUE) and 1 (non-TRUE, E=0: only nop);
  - all 2^17 combinations of bits 39-23 for Types 9 and 11 × 18 compute fields;
  - all 2^16 Type 8 control combinations for both selectors; every 24-bit address for call and call_pc;
  - every RELADDR6 × B × J × all 32 COND codes;
  - 300,000 Type 9 indirect / RTI / Type 10 words (seed 0x10010) all unsupported;
  - bits 47-40 under every ok word; 3,000,000 random words (seed 0x21066; 647,125 accepted).
- **Mutants** (46, all killed; none by a build failure): call B/ops/A/CI/blank 25/cond/J; Type 9 rejected, indirect accepted, B ignored/inverted, A/CI/blank 23 ignored, RELADDR6 at 31-26 / 5 bits / sign-extended; Type 11 rejected, RTI accepted, LR/blank 23/39-38/32-27/bit 32 ignored; shared tail: cond ignored/dropped, J polarity, E from bit 24, ELSE+TRUE allowed, ELSE+nop allowed, cond+parallel allowed, cond+nop rejected, zero field rejected, synthesized Type 2 with a bad COND or the wrong selector, field 22-1, unsupported compute accepted, cop not recorded, compute registers dropped; GT code, NE→EQ; from_v5 dropping cond/imm/ireg/rs/rya. Listed as equivalent in the script and not run: from_v5 dropping `delayed`, an in-set COND in the synthesized Type 2 word, field read as 23-0 (bit 23 is rejected first). The script copies with fresh mtimes so a reused WORKDIR rebuilds (a stale object made a reused WORKDIR abort once; use a fresh directory with mutants_v5.py).
- **decoder.v6.v5_equiv:** 38,700,714 checks, 0 failures. Deterministic part (Type 2 compute fields under 4 CONDs, Type 8 control bits, Types 9 indirect / 9 / 11 / RTI control bits × 5 fields): 3,589,884 v0.5-accepted words identical, 7,484 v0.6-only words, all new ops. Random seed 0x50006: 339,806 v0.5-accepted, 17,627 v0.6-only. Words both reject have the same error class.

## Evidence

- **DOC:** TR Rev 2.0 (sha256 `2395faeb…4c69`): A-46, A-47, A-48..A-51, A-55..A-57, Table A-5 (figures A-46, A-50, A-56, A-57 checked on render); UM Table 3-4.
- **TEST:** the commands above.

## Uncertainty

- U1 (v0.4, unchanged): bank code k → base + k is DOC-implied.
- U2: D-004 applied to Type 9 bit 23 and Type 11 bits 39-38, 32-27, 23 (empty cells in the figures). Calls with A or CI set are rejected per DOMAIN_V6 §1 although the TR says "ignored".
- U3: RELADDR (6- and 24-bit) is kept raw; s6/s24, targets and return addresses are machine-lane rules, not tested here.
- The cases_v5.tsv comment on `093e24000000` says "with compute"; its compute field is zero. Corrected in the v0.6 row comment only; cases_v5.tsv stays frozen.
- No ambiguous ISA semantics blocked a supported form.

## Blockers

None.

## Next check

- The coordinator compares `lab::v6::decode` with the asm21k words for the V6 kernels through integration, especially a backward jump_pc6/call_pc6 (RELADDR bit 32 set), an ELSE compute word, an rts with a parallel compute, and a call_pc with a negative RELADDR.

---

# Decoder lane handoff (G3f, contract v0.7, D-025)

- **Base commit:** `lab/decoder` was at `120d07b`. `git merge --no-edit main` fast-forwarded it to main `d59c444`. No merge commit was needed.
- Only `decoder/` changed. The v0.1-v0.6 decoders, their TSVs and their tests are unchanged.
- **Independence:** I did not read `integration/kernels/V7-KERNELS.md`, `research/g21k/`, `experimental/` or the other lanes' folders. The encodings come from TR A-58/A-59 (Type 12), A-60 (Type 13), A-22 (Table A-5) and A-24..A-27 (Tables A-6..A-10). I checked the A-58, A-59 and A-26 figures on page renders (FIELDS_V7.md L1-L8).

## Bit positions confirmed on the renders

- Type 12 immediate (A-58): 47-40 `00001100`, DATA 39-24 as one 16-bit cell, RELADDR 23-0.
- Type 12 ureg (A-59): 47-40 `00001101`, UREG 39-32 (8 bits), 31-24 an empty cell (blank), RELADDR 23-0.
- Table A-9 (A-26): R0..R15 = UREG `0000 kkkk` (0x00..0x0F). Every other code is I, M, L, B, a system register, an empty cell or Map 2 (PX/PX1/PX2 = 0xDB/0xDC/0xDD).
- No bit used by a supported form was ambiguous.

## Paths changed

- `decoder/src/decode_v7.cpp`: `lab::v7::decode`, added to `lab_decoder`. It decodes Type 12 immediate and ureg itself and sends every other word to `lab::v6::decode`, converting the result (count = 0).
- `decoder/cases_v7.tsv`: 670 rows (343 ok, 309 unsupported, 18 bad_word). Header: `word status op cond rn rx ry ireg imm delayed ra rs rxa rya cop else count comment`.
- `decoder/FIELDS_V7.md`: citations, field tables, hand examples, the former negative, uncertainties.
- `decoder/tests/decoder_v7_test.cpp`: `decoder.v7.valid`, `decoder.v7.invalid`, `decoder.v7.sweep`, `decoder.v7.v6_equiv`.
- `decoder/tests/mutants_v7.py`: manual mutation script (not a CTest).
- `decoder/CMakeLists.txt`: the new source, the test executable and 4 CTest entries.

No new dependencies.

## cases_v7.tsv conventions

- `count` holds 8 hex digits for do_lce (raw DATA, `00000000`..`0000ffff`). It is `-` for every other ok row and `---` in error rows. For both DO ops, `imm` holds 8 hex digits (the raw 24-bit RELADDR), and `rx` (do_lce_r) is the decimal register number. `cond` is `always`, `delayed` 0, `cop` nop and `else` 0.
- 116 new rows (54 ok, 57 unsupported, 5 bad_word):
  - do_lce: counts 0, 1 and 0xFFFF × RELADDR 000000, 000001, 7fffff, 800000 and ffffff (15 rows), the TR A-58 example (count 100), and 8 further DATA/RELADDR mixes.
  - do_lce_r: every R0..R15 (R12 is the TR A-58 example `0d0c00000010`), plus all five RELADDR edges for R0, R15 and R7. With the converted regression row, that makes 31 rows.
  - Negatives:
    - 31 non-R UREG codes: I0, I15, M0, M12, L0, L15, B0, B15, the empty column 0x50, every 0x6x/0x7x system register (FADDR, DADDR, PC, PCSTK, PCSTKP, LADDR, CURLCNTR, LCNTR, USTAT1/2, IRPTL, MODE1/2, ASTAT, IMASK, STKY, IMASKP), 0x80, PX, PX1, PX2 and 0xFF;
    - each blank bit 31..24 set, under R0 and R9 (16 rows), blank bits = 0xff, and a non-R UREG together with a blank bit;
    - 8 Type 13 words (a ninth duplicated the v0.6 row `0e0000000000` and was dropped);
    - 5 bad_word rows.
- All 554 cases_v6.tsv rows are kept, with the comment prefixed `v0.6 regression |`. The former v0.6 negative `0d0000000000` is now ok (do_lce_r R0, RELADDR 0), and its comment says "v0.6 unsupported, v0.7 ok". `0e0000000000` stays unsupported as a regression row.

## Commands and results (GCC 13.3, 2026-12-27)

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh     # Debug: 232/232 passed (3 module.* tests skip as before)
    rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release \
      && cmake --build build-release -j4 && ctest --test-dir build-release --output-on-failure -j4   # 232/232 passed
    LAB_JOBS=4 python3 decoder/tests/mutants_v7.py <fresh scratch dir>   # 40 of 40 mutants killed

- **decoder.v7.valid:** 686 checks, 0 failures.
  - Each ok row is checked three ways: against the decoder, against the test's independent Type 12 mask/value oracle (or, outside Type 12, `lab::v6::decode` lifted by the test's own conversion), and against the v0.6 rule.
  - Coverage gates: do_lce counts 0, 1 and 0xFFFF; all five RELADDR edges for both forms; every R0..R15; ≥ 20 rows per DO op; ≥ 288 v0.6 regression ok rows.
- **decoder.v7.invalid:** 533,806 checks, 0 failures:
  - the 327 error rows;
  - bits 48-63 on every ok word;
  - every UREG (256) × every blank 31-24 (256) except the 16 accepted combinations, × 5 RELADDR edges (327,600 words, all unsupported);
  - 200,000 random Type 13 words (seed 0x13013).
- **decoder.v7.sweep:** 103,425,159 checks, 0 failures:
  - single-bit flips of every ok word against the oracle. Type 12 has explicit expectations: a DATA, RELADDR or UREG low-nibble flip changes only that field; a blank or UREG bit 39-36 flip gives unsupported; bit 40 turns ureg into imm with count = k << 8;
  - every DATA × 5 RELADDR edges, and every 24-bit RELADDR under DATA 0, 1, 0xFFFF and 0x8000;
  - all 2^16 values of bits 39-24 in the ureg form × 5 RELADDR edges (exactly 80 accepted);
  - every RELADDR for R0 and R15;
  - bits 47-40 under every ok word;
  - 2,000,000 random words (seed 0x7012, biased to Types 12/13; 1,112,509 accepted).
- **decoder.v7.v6_equiv:** 70,158,110 checks, 0 failures. Outside Type 12, v7 must equal the lifted `lab::v6::decode` exactly, errors included. On Type 12 words, v6 must give `unsupported` and v7 must give a DO op or `unsupported`.
  - Deterministic part: every 47-40 × 39-24 combination (2^24) × 3 low fields, every Type 2 compute field under TRUE and GE, and Type 9/11 control bits × 4 fields. It found 67,764,790 identical words and 196,711 accepted Type 12 words.
  - Random part (seed 0x60007): 1,984,466 identical words and 7,737 accepted Type 12 words.
- **Mutants:** 40 of 40 were killed, none by a build failure.
  - Dispatch mutants: imm or ureg rejected, Type 13 accepted as either form, selectors swapped, bad_word dropped.
  - Immediate-form mutants: DATA as 15 bits, DATA at 40-25, DATA/RELADDR swapped, count 0 rejected, RELADDR as 23 bits, RELADDR sign-extended, RELADDR 0 rejected, wrong op.
  - Ureg-form mutants: blank check dropped, blank check narrowed to 31-25 or 30-24, I registers accepted, R15 rejected, bits 7-4 ignored, bit 7 ignored, UREG at 38-31, rx as 3 bits, rx dropped, count set, RELADDR as 23 bits, wrong op.
  - Conversion mutants: from_v6 dropping cop, else, delayed, cond, imm, ireg, rn, rx, ry, ra, rs, rxa or rya.
  - One mutant is equivalent, so the script lists it in a comment and does not run it: from_v6 mapping every error to unsupported. decode() handles bad_word first, and `lab::v6::decode` returns only `unsupported` below 2^48. I ran it once and it survived all four modes.

## Evidence

- **DOC:** TR Rev 2.0 (sha256 `2395faeb…4c69`): A-58, A-59 and A-60, Table A-5 (A-22), and Tables A-6..A-10 (A-24..A-27). The A-58, A-59 and A-26 figures were checked on renders.
- **TEST:** the commands above.

## Uncertainty

- U1: the TR's "UREG 0–256" and the "16-bit value" wording do not affect decoding, which reads the 8-bit field. The question of LCNTR width belongs to the machine lane (DOMAIN_V7 §2).
- U2: D-004 is applied to Type 12 ureg bits 31-24, which the render draws as an empty cell.
- U3: RELADDR and DATA are kept raw. Count 0, e ≤ P and the nesting rules belong to the machine lane, so the decoder accepts these words.
- I did not cross-check against the g21k corpus, because the lane independence rule excludes it.
- No ambiguous ISA semantics blocked a supported form.

## Blockers

None.

## Next check

- The coordinator compares `lab::v7::decode` with the asm21k words for the V7 kernels through integration. The cases worth checking first: a `LCNTR = Rk` word (UREG at 39-32, 31-24 zero), an immediate count with the DATA high byte non-zero (e.g. 0x0100), and a loop whose end is given as a label (so the assembler fills in RELADDR).

---

# Decoder lane handoff (G3g, contract v0.8, D-027)

- **Base commit:** `lab/decoder` was at `d3efe18`. `git merge --ff-only main` fast-forwarded it to main `cc84bde` (contract v0.8).
- Only `decoder/` changed. The v0.1-v0.7 decoders, their TSVs and their tests are unchanged.
- **Independence:** I did not read `integration/kernels/V8-KERNELS.md`, the g21k v8 outputs, `research/g21k/`, `experimental/` or the other lanes' folders. The opcodes come from TR Tables B-1/B-2 (pp. B-3..B-5), which I checked on page renders. The compute field layout comes from TR p. B-2. Citations per opcode are in FIELDS_V8.md.

## Opcodes derived (compute field 19-12; CU 21-20 = 00; bit 22 = 0)

All 20 opcodes in DOMAIN_V8 §1 agree with the TR. The two left to this lane, from TR Table B-2 (cont.), p. B-5:

| op | Syntax | OPCODE | Neighbours (unsupported) |
|---|---|---|---|
| min_f32 | `Fn = MIN(Fx, Fy)` | `1110 0001` (0xE1) | `1110 0000` COPYSIGN |
| max_f32 | `FN = MAX(Fx, Fy)` (TR typo) | `1110 0010` (0xE2) | `1110 0011` CLIP Fx BY Fy |

Fields: RN 11-8, RX 7-4, RY 3-0. For the BY forms, RX holds the operand and RY the scale (B-39, B-41). COMP's RN and RY of the seven one-operand forms must be 0 (FIELDS_V3 U2).

## Paths changed

- `decoder/src/decode_v8.cpp`: `lab::v8::decode`, added to `lab_decoder`.
  - `lab::v7::decode` runs first. A word it accepts is returned converted, so v0.7 words decode identically by construction.
  - Rejected Type 2 / Type 9 PC-relative / Type 11 RTS words are re-examined and accepted only with a v0.8 compute field, under the v0.6 field rules (blank bits, COND set, A = CI = LR = 0, ELSE rules).
- `decoder/cases_v8.tsv`: 1650 rows. The header and columns are unchanged from v7. 980 new rows (374 ok, 598 unsupported, 8 bad_word) plus the 670 v7 rows, prefixed `v0.7 regression |`. Nine former v7 negatives are now ok and marked `v0.7 unsupported, v0.8 ok`.
- `decoder/FIELDS_V8.md`: citations, opcode table with table and detail pages, the still-unsupported table, hand examples, row inventory, uncertainties.
- `decoder/tests/decoder_v8_test.cpp`: `decoder.v8.valid`, `decoder.v8.invalid`, `decoder.v8.sweep`, `decoder.v8.v7_equiv`.
- `decoder/CMakeLists.txt`: the source, the test executable and 4 CTest entries.

No new dependencies. The TSV generator and the mutation script were scratch-only and are not committed (task instruction).

## Test oracle (independent of decode_v8.cpp)

The test has its own copy of the 22 opcodes and their register uses. For a Type 2/9/11 word with such a compute field, it substitutes the field with `0x001000` (R0 = R0 + R0, a v0.3 form) and asks `lab::v7::decode`, which checks every non-compute bit. On success it patches in the v0.8 (c)op and its registers. Every other word must equal the lifted `lab::v7::decode`, which has its own oracle in decoder_v7_test.cpp.

## Commands and results (GCC 13.3, 2026-12-27)

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh                       # Debug: 273/273 passed (3 module.* skip as before)
    LAB_JOBS=4 python3 <scratch>/mutants_v8.py <fresh dir>   # scratch-only script, not committed

- **decoder.v8.valid:** 1452 checks, 0 failures.
  - Each ok row is checked against the decoder, against the oracle and against the v7 rule.
  - Coverage gates per new op: ≥ 11 standalone rows covering all 7 conditions, and ≥ 6 cop rows covering RTS / JUMP (PC) / CALL (PC), without and with ELSE.
  - Every value 0-15 appears in each of RN/RX/RY. There are ≥ 343 v7 regression ok rows.
- **decoder.v8.invalid:** 2,634,749 checks, 0 failures.
  - The error rows; bits 48-63 on every ok word.
  - Every CU=00 opcode 0x00-0xEF that is neither v0.3 nor v0.8, × 4096 register combinations × (Type 2 TRUE, Type 2 LE, RTS cop). Opcodes 0xF0-0xFF are the v0.4 dual add/subtract field and are covered by the sweep oracle instead.
  - Every non-zero unused field × 7 conditions.
  - Every out-of-set COND code × 22 ops.
- **decoder.v8.sweep:** 72,027,296 checks, 0 failures.
  - Single-bit flips of every ok word against the oracle.
  - 22 ops × 32 COND codes × 4096 register combinations with explicit expectations: exactly 415,744 accepted, as predicted.
  - Every compute field (2^23) under 8 heads (Type 2 TRUE/LT/code 3; Type 9 JUMP TRUE, CALL GT DB ELSE, EQ without ELSE; Type 11 RTS DB, IF NE RTS ELSE) against the oracle.
  - 2,000,000 random words, seed 0x8008, biased to Types 2/9/11 with new opcodes; 143,021 accepted.
- **decoder.v8.v7_equiv:** 71,207,666 checks, 0 failures. A v7-accepted word must decode identically. A v7-rejected word must give the same error, or be accepted only as Type 2 / 9 / 11 with a v0.8 (c)op.
  - Deterministic part: TSV rows, every 47-40 × 39-24 (2^24) × 3 low fields, every Type 2 compute field under TRUE/GE, and Type 9/11 control bits (2^17) × 8 fields. 69,079,462 words matched v7, and 128,204 were accepted only by v0.8.
  - Random part, seed 0x70008: 2,000,000 words, all identical to v7.
- **Mutation check:** 98 of 98 mutants killed, none by a build failure: 66 by `valid` and 32 by `invalid`, so the fast table modes alone kill every mutant. One earlier run killed "branch cond unchecked" only in `sweep`. I added Type 9/11 rows with an out-of-set COND and no ELSE so that `invalid` catches it.
  - Dispatch: v7 result ignored, each new path dropped, Type 9/11 swapped, indirect Type 9 accepted, bad_word dropped.
  - Compute field: bit 22 / CU ignored, CU bit 21 only, OPC at 18-11, unused RN/RY accepted, RX/RY swapped, RN at 12-9, RN/RX/RY dropped.
  - Opcode table: each of the 22 cases removed; MIN/MAX and FIX/TRUNC swapped; FLOAT BY as FLOAT; wrong field uses (COMP takes RN, PASS/–Fx/FLOAT take RY, FIX BY drops RY); –Rx, ABS Rx, CLIP Fx and COPYSIGN accepted.
  - Type 2: blank 39-38 / 32-23 ignored, blank checked only at 32-24, COND unchecked or at 36-32, GT code 19, NE as EQ, code 3 accepted.
  - Branch tail: ELSE rule dropped or half-dropped either way, cop not recorded, cond dropped/unchecked, J dropped or inverted, E from bit 24, field 22-1.
  - Type 9: A / CI / bit 23 ignored, B ignored or inverted, RELADDR at 32-28 or dropped. Type 11: 39-38 / 32-27 / 32-28 / LR / 23 ignored, wrong op.
  - from_v7 dropping each of the 14 fields.
  - Equivalent mutants, not run: writing RN/RY unconditionally (the field is already forced to 0), and the default branch returning `unsupported` instead of the v7 error.

## Evidence

- **DOC:** TR Rev 2.0 (sha256 `2395faeb…4c69`):
  - B-2: compute field;
  - B-3, B-4, B-5: Tables B-1/B-2, checked on renders (PDF 107-109);
  - detail pages B-7, B-8, B-9, B-11, B-18..B-25, B-32, B-33, B-39, B-41, B-47, B-48;
  - A-32, A-50, A-56: Types 2, 9 and 11 (unchanged from v0.3/v0.6);
  - UM Table 3-4: COND codes.
- **TEST:** the commands above.
- **HYP:** the unused-field policy (U2) assumes assemblers emit 0 in unused register fields.

## Uncertainty

- Not cross-checked against the g21k corpus, by the independence rule. DOMAIN_V8 §1 asks for that cross-check, and the coordinator does it against asm21k.
- The unused-field policy is a lab policy (FIELDS_V3 U2), not a TR statement.
- The TR prints `FN = MAX(Fx, Fy)`, which I read as a typo. It does not affect the encoding.
- No ambiguous ISA encoding blocked a v0.8 form, so nothing was invented.

## Blockers

None.

## Next check

- Coordinator: compare `lab::v8::decode` with the asm21k words for the V8 kernels. Worth checking first:
  - `F1 = MIN(F3, F4)` / `MAX` (0xE1/0xE2);
  - `R0 = FIX F1 BY R2` (scale in RY);
  - `COMP(R3, R9)` (RN = 0);
  - `R6 = PASS R11` (RY = 0);
  - a v0.8 op as an RTS ELSE cop.
- If asm21k emits non-zero unused fields, revisit U2.

---

# Decoder lane handoff (G3h, contract v0.9, D-029)

- **Base commit:** `lab/decoder` fast-forwarded to main `e6f28f0` (contract v0.9).
- Only `decoder/` changed. The v0.1-v0.8 decoders, TSVs and tests are unchanged.
- **Independence:** I did not read `integration/kernels/V9-KERNELS.md`, `research/g21k/`, or the `assembler/` and `oracle/` sources. Bit fields come from TR page renders: A-34 (Type 3), A-36 (Type 4), A-63 (Type 14), A-69 (Type 17), A-26 (Table A-9 UREG), plus Table A-5 (A-20..A-22) for G, U and DMD. Citations per field are in FIELDS_V9.md.

## TR reading vs the coordinator's (PROPOSAL-V9 §2, DOMAIN_V9 §1)

Confirmed: no disagreement, nothing ambiguous.
- Type 3: 47-45 `010`, 44 U, 43-41 I, 40-38 M, 37-33 COND, 32 G, 31 D, 30-23 UREG, 22-0 COMPUTE.
- Type 4: 47-45 `011`, 44 `0`, 43-41 I, 40 G, 39 D, 38 U, 37-33 COND, 32-27 DATA, 26-23 DREG, 22-0 COMPUTE.
- Type 14: `000 100` G D UREG(39-32) ADDR(31-0). Type 17: `000 01111` UREG(39-32) DATA(31-0).
- U: 0 = premodify (`*_pre`), 1 = postmodify (`*_post`), explicit in Table A-5. D: 0 = load, 1 = store (Table A-5 DMD by analogy, as FIELDS_V2 U1).
- UREG: I 0x10-0x17, M 0x20-0x27, L 0x30-0x37, B 0x40-0x47 (Table A-9 render).
- **None of the four types has a blank bit** (all 48 bits named on the renders), so the DOMAIN_V9 blank-field rule has nothing to check. The fixed opcode bits are checked, including Type 4 bit 44.

## Paths changed

- `decoder/src/decode_v9.cpp`: `lab::v9::decode`. `lab::v8::decode` runs first, and a word it accepts is returned converted (op indices 1:1). Rejected words with top bits `010` (Type 3), `011` (Type 4), `000 01111` (Type 17) or `000 100` (Type 14) are checked against the v0.9 rules.
- `decoder/cases_v9.tsv`: 2460 rows, in the v8 columns plus `mreg` and `dag` before `comment`.
  - 810 new rows: 245 ok, 557 unsupported, 8 bad_word.
  - The 1650 v8 rows are prefixed `v0.8 regression |`. Four former v8 negatives are now ok (Type 14/17 with I0, M0, L7) and are marked `v0.8 unsupported, v0.9 ok`.
- `decoder/FIELDS_V9.md`: citations, field table, the blank-field finding, hand examples, the Type 4/15 overlap, row inventory, uncertainties.
- `decoder/tests/decoder_v9_test.cpp`: `decoder.v9.valid`, `.invalid`, `.sweep`, `.v8_equiv`.
- `decoder/CMakeLists.txt`: the source, the test executable and 4 CTest entries.

No new dependencies. The TSV generator and the mutation script were scratch-only and are not committed.

## Test oracle (independent of decode_v9.cpp)

The oracle re-encodes. It reads a candidate v0.9 instruction off the field positions, then this file's own encoder builds the canonical word for it (G = 0, COND = TRUE, COMPUTE = 0, R or DAG1 ureg). The word is a v0.9 form only if the two words are equal. Every other word must equal the lifted `lab::v8::decode`.

## Commands and results (GCC 13.3, 2026-12-27)

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh     # 342/342 passed (3 module.* skipped as before)
    LAB_JOBS=4 python3 <scratch>/mutants_v9.py <fresh dir>   # scratch-only script, not committed

- **decoder.v9.valid:** 1950 checks, 0 failures.
  - Each ok row is checked against the decoder, the oracle and the v8 rule, and must re-encode to its word.
  - Coverage gates for each of the 11 new ops: at least 16 rows; all 8 I values; all 16 R values (Types 3/4); all 8 M values (Type 3); DATA 0/1/31/32/63 (Type 4); every DAG1 class with index 0 and 7 (dag ops).
  - At least two load and two store Type 4/Type 15 overlap pairs; at least 700 v8 regression ok rows.
- **decoder.v9.invalid:** 21,226 checks, 0 failures.
  - The error rows; bits 48-63 on every ok word.
  - Every COND ≠ TRUE and every COMPUTE bit, for Types 3/4 × U × D.
  - Every non-R ureg in Type 3. G = 1 and Type 4 bit 44 = 1 for every I.
  - Every non-R, non-DAG1 ureg in Types 14 (G = 0) and 17; every ureg with Type 14 G = 1.
- **decoder.v9.sweep:** 37,650,384 checks, 0 failures.
  - Single-bit flips of every ok word, against the oracle.
  - Types 3 and 4: all 2^22 values of bits 44-23 × 4 COMPUTE values, with explicit expectations. Exactly 4096 (T3) and 32768 (T4) words are accepted, as predicted.
  - Group 000: bits 44-32 (2^13) × 6 low words; exactly 576 v0.9 forms.
  - 4,000,000 random words, seed 0x9009, biased to the four types; 784,876 accepted.
- **decoder.v9.v8_equiv:** 56,528,412 checks, 0 failures.
  - Outside the v0.9 forms, v9 equals v8 exactly. Inside them, v8 returns `unsupported` and v9 returns the oracle instruction.
  - Inputs: TSV rows; every 47-40 × 39-24 (2^24) × 3 low fields; every Type 3/4 head × 39-24 with bit 23 set; 2,000,000 random words, seed 0x80009.
- **Mutation check:** 78 of 78 mutants killed: 58 by `valid`, 20 by `invalid`, none by `sweep` alone and none by a build failure.
  - Dispatch: v8 result ignored; each new path rejected; T3/T4 swapped; Type 14 selector loosened or narrowed; Type 17 selector narrowed; bad_word dropped.
  - Type 3: COND unchecked or shifted; G / ureg / COMPUTE checks dropped or narrowed; U or D inverted or moved; I/M/RN moved, swapped, narrowed or dropped; ops swapped.
  - Type 4: the same field mutants, plus bit 44 ignored, EQ accepted, DATA narrowed, moved, sign-extended or dropped, and mreg set.
  - DAG1 ureg: DAG2 accepted; each group missing; I/M and L/B swapped; group 0101 accepted; index narrowed.
  - Type 14/17: G ignored, D inverted or moved, UREG moved, ADDR/DATA narrowed, wrong op.
  - from_v8 dropping each of the 15 fields.
  - Equivalent mutants, not counted (listed in the script; two were run once and survived as expected):
    - group 000 or default branch returning `unsupported` instead of the v8 error (v8 returns only `unsupported` below 2^48);
    - from_v8 mapping every error to `unsupported`;
    - group 0000 (R) accepted as I (R uregs are always taken by v8 first);
    - 4-bit DAG1 index (bit 3 is already forced to 0).
  - An earlier run killed two selector mutants only in `sweep`, and four "path dropped" mutants only by the build (unused-function warning). I added 48 group-000 neighbour rows and replaced those four with behavioural mutants. Both groups are now killed by the table modes.

## Evidence

- **DOC:** TR Rev 2.0 (sha256 `2395faeb…4c69`):
  - A-33/A-34 and A-35/A-36 (Types 3 and 4), A-63, A-69, A-26 (Table A-9), A-18, A-20..A-22 (Table A-5: DMD, DMI, DMM, G, U), each checked on a render (PDF = page + 20);
  - UM Table 3-4 (TRUE = 31).
- **TEST:** the commands above.
- **HYP / lab policy:** the D polarity (U1, by analogy with DMD); rejecting COND ≠ TRUE and COMPUTE ≠ 0 (contract scope, not a TR limit).

## Uncertainty

- No asm21k cross-check, by the independence rule. The D polarity of Types 3/4/14 is the main point worth confirming against assembler output.
- Type 4 `imm` is the raw 6-bit field; sign extension is left to the machine (DOMAIN_V9 §1).

## Blockers

None. No root change needed.

## Next check

- Coordinator: compare `lab::v9::decode` with asm21k words for the V9 kernels, first of all:
  - `R0 = DM(I0, M1)` → `507e00000000`;
  - `DM(M5, I3) = R6` → `477e83000000`;
  - `R2 = DM(I1, 1)` → `627e09000000`;
  - `B0 = 0xC220` → `0f400000c220`;
  - `I0 = DM(0xC210)` → `10100000c210`.
- Which encoding asm21k picks for `DM(<small>, Ia)` (Type 4 or Type 15) is a question for the g21k lane. Both encodings decode correctly here.

# Decoder lane handoff (G3i, contract v0.10, D-030)

- **Base commit:** `lab/decoder` fast-forwarded to main `5fe3799` (contract v0.10).
- Only `decoder/` changed. The v0.1-v0.9 decoders, TSVs and tests are unchanged.
- **Independence:** I did not read `integration/kernels/V10-KERNELS.md`, `research/g21k/`, or the `assembler/` and `oracle/` sources. The bit fields come from TR page renders: B-2 (compute field), B-63/B-64 (Table B-6), A-39/A-40 (Type 6), plus A-32/A-50/A-56 as before. The B-65…B-84 per-op page headers were checked in the extracted text. Citations per field are in FIELDS_V10.md.

## TR reading vs the contract (DOMAIN_V10 §1)

No contradiction.
- Type 2 compute field: 22 `0`, CU 21-20 (`10` = shifter), OPCODE 19-12, RN 11-8, RX 7-4, RY 3-0 (B-2).
- The 15 opcodes and the 6 excluded opcodes are exactly as in DOMAIN_V10 §1 (B-63/B-64 renders).
- Type 6 without access (A-40 render) has this layout:
  - 47-40 `00000010`, 39-38 blank, 37-33 COND, 32-31 blank, 30-27 DATAEX, 26-23 blank;
  - 22 `0`, 21-16 SHIFTOP, 15-8 DATA, 7-4 RN, 3-0 RX.
- **SHIFTOP = OPCODE[7:2] is not stated in the TR.** The TR says only "SHIFTOP Specifies the Shifter operation", with no table. I implemented the mapping as the contract specifies (OBS, HV-shiftop).
  - The mapping is consistent with the TR: every Table B-6 opcode has bits 1:0 = `00`, and B-63 says the immediate form "uses the same opcode".
- The TR does not mention DATAEX for the data8 ops. The rule DATAEX = sext(DATA[7]) comes from the contract only (HV-dataex).

## Paths changed

- `decoder/src/decode_v10.cpp`: `lab::v10::decode`.
  - `lab::v9::decode` runs first. A word it accepts is returned converted, with op indices 1:1.
  - Rejected words with top byte 0x01 (Type 2), 0x02 (Type 6 without access), 0x09 (Type 9 PC-relative) or 0x0a (Type 11 RTS) are checked against the v0.10 shifter rules.
- `decoder/cases_v10.tsv`: 4651 rows, in the cases_v9.tsv layout.
  - 2213 new rows: 755 ok, 1438 unsupported, 20 bad_word.
  - 2438 v0.9 rows, prefixed `v0.9 regression |`. A further 22 v0.9 rows share a word with a new row; they are `unsupported` in both files, so they are merged.
  - Six former v0.9 negatives are now ok and are marked `v0.9 unsupported, v0.10 ok`: one Type 2 FEXT, four Type 6 words, and one RTS with an LSHIFT cop.
- `decoder/FIELDS_V10.md`: citations, the TR-vs-contract notes, the SHIFTOP table, the field table, hand examples, the row inventory and uncertainties.
- `decoder/tests/decoder_v10_test.cpp`: `decoder.v10.valid`, `.invalid`, `.sweep` and `.v9_equiv`.
- `decoder/CMakeLists.txt`: the source, the test executable and 4 CTest entries.

No new dependencies. The TSV composer and the mutation script were scratch-only and are not committed. The mutation script works on a copy of the tree, restores the source in a `finally`, and writes the log `mut2.log`.

## Test oracle (independent of decode_v10.cpp)

The oracle re-encodes:
1. It reads a candidate shifter instruction off the field positions, using its own opcode table.
2. Its own encoder builds the canonical word: blanks 0, DATAEX = sext(DATA[7]) for data8 ops, BTST RN = 0.
3. The word is a v0.10 form only if the two words are equal, the COND is in the set and the ELSE rule holds.

Every other word must equal the lifted `lab::v9::decode`.

## Commands and results (GCC 13.3, 2026-12-28)

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh     # 364/364 passed (3 module.* skipped as before)
    LAB_JOBS=4 python3 <scratch>/mutants_v10.py <fresh dir>   # scratch-only script, not committed

- **decoder.v10.valid:** 3472 checks, 0 failures.
  - Each ok row is checked against the decoder, the oracle and the v9 rule. Each new-form row must also re-encode to its word.
  - Coverage gates, for each of the 30 new ops: at least 16 rows; every RN (except btst), RX and RY (`_r`) value 0-15; all 7 conditions.
  - Data8 `_i` ops: DATA 0, 1, 0x7f, 0x80, 0xfd, 0xff.
  - Field `_i` ops: imm 0, 0xfff, 0:32, 31:1, DATAEX ∉ {0, F}, and bit6 + len6 > 32.
  - Every `_r` op appears as a cop of rts, jump_pc6 and call_pc6, with and without ELSE.
- **decoder.v10.invalid:** 81,158 checks, 0 failures.
  - The error rows, and bits 48-63 on every ok word.
  - Explicit exclusions:
    - every CU = 10 opcode outside the 15, every CU = 11 opcode, and bit 22 = 1, in Type 2 and as a cop;
    - every COND outside the set, in all four types;
    - every blank bit of Types 2, 6, 9 and 11;
    - both ELSE-rule directions for every COND;
    - Type 6 with access (47-40 = 0x80-0x9f);
    - every DATA × every wrong DATAEX for the 9 data8 ops;
    - every SHIFTOP outside the 15;
    - BTST with RN 1-15, in both forms and as a cop.
- **decoder.v10.sweep:** 48,696,384 checks, 0 failures. Every predicted acceptance count matched exactly.
  - Single-bit flips of every ok word, against the oracle.
  - Type 6, all 2^24 values of bits 39-16: exactly 735 forms.
  - Type 6, COND TRUE, SHIFTOP × DATAEX × DATA × RN, with explicit expectations: 426,240.
  - Type 2, every compute field (2^23) × {TRUE, GT}: 115,200.
  - Types 2/9/11, bits 39-23 (2^17) × 20 compute fields: 27,195.
  - 3,000,000 random words, seed 0x10010, biased: 339,980 accepted.
- **decoder.v10.v9_equiv:** 69,113,515 checks, 0 failures.
  - Outside the v0.10 forms, v10 equals v9 exactly. Inside them, v9 returns `unsupported`.
  - Inputs: the TSV rows; every 47-40 × 39-24 (2^24) × 4 low fields (0, 0x7fffff, an LSHIFT compute field, a Type 6 ASHIFT tail); 2,000,000 random words, seed 0x90010.
- **Mutation check: 96 of 96 mutants killed**, 62 by `valid` and 34 by `invalid`. None needed `sweep` alone, and none died only from a build failure.
  - Dispatch: v9 result ignored; each path rejected; Type 6 at a wrong top byte; extra top bytes; Type 9 decoded as rts.
  - Condition mapping errors.
  - Opcode table: swaps, missing ops, EXP/FUNPACK accepted, data8 flag flipped.
  - Compute field: bit 22 or CU unchecked; opcode, RN, RX or RY moved, narrowed or dropped; BTST RN check dropped or narrowed.
  - Blanks of Types 2, 9 and 11; the ELSE rule (dropped or one-sided); J, E, B and RELADDR.
  - Type 6:
    - each blank group and bit 22;
    - COND forced;
    - SHIFTOP unshifted, widened or moved;
    - the DATAEX rule dropped, applied to the field ops, reduced to one bit, or taking its sign from the wrong DATA bit;
    - DATAEX, DATA, RN and RX moved;
    - imm narrowed or reordered;
    - the r op used for the i op.
  - `from_v9` dropping each of its 17 fields.
  - A first run killed 3 mutants only by the build (duplicate case labels or an unused function), and 1 mutant (an extra Type 2 top byte) only in `sweep`. I replaced the 3 with behavioural mutants, and added 35 Type 2 neighbour rows (47-40 = 0x00, 0x03, 0x05, 0x11, 0x21, 0x41, 0x81). All are now killed by the table modes.
  - Equivalent mutants, not counted:
    - the default branch returning `unsupported` instead of the v9 error;
    - `from_v9` mapping every error to `unsupported`.

## Evidence

- **DOC:** TR Rev 2.0 (sha256 `2395faeb…4c69`), all checked on renders:
  - B-2, B-63/B-64 (Table B-6) and A-39/A-40 (Type 6);
  - A-32, A-50 and A-56, unchanged;
  - UM Table 3-4 (COND codes).
- **OBS (contract):** SHIFTOP = OPCODE[7:2], and the DATAEX rule for data8 ops. Both come from asm21k via DOMAIN_V10 and are not in the TR. The one asm21k word quoted in DOMAIN_V10 (`023e7801fd01`) decodes as `ashift_i rn=0 rx=1 imm=0xffd`.
- **TEST:** the commands above.
- **HYP / lab policy:** the Type 6 blank bits must be 0, and BTST RN must be 0.

## Uncertainty

- No asm21k cross-check beyond `023e7801fd01`, by the independence rule.
- SHIFTOP mapping (HV-shiftop) and the DATAEX rule (HV-dataex) depend on the contract's OBS, not on the TR.
- The decoder outputs the raw 12-bit `imm`. Every operand domain check is left to execute (DOMAIN_V10 §3).

## Blockers

None. No root change needed.

## Next check

- Coordinator: compare `lab::v10::decode` with the asm21k words for the V10 kernels, first of all:
  - `R3 = FEXT R1 BY 8:4` → `023e08100831`;
  - `IF GT R2 = LSHIFT R6 BY 30` → `022400001e26`;
  - `R4 = ASHIFT R5 BY R6` → `013e00204456`;
  - `BTST R7 BY R8` → `013e002cc078`.
- Confirm that asm21k emits Type 6 FDEP/FEXT with the length in imm[11:6] (TR A-40: "the six MSBs are the length value").

# Decoder lane handoff (G3j, contract v0.11, D-033)

- **Base commit:** `lab/decoder` at main `8801cce` (contract v0.11).
- Only `decoder/` changed. The v0.1-v0.10 decoders, TSVs and tests are unchanged.
- **Independence:** I did not read `research/g21k/`, the integration kernels, or the `assembler/` and `oracle/` sources, and I had no asm21k word for the two forms. The bit fields come from TR page renders: A-63 (Type 14), A-64, A-65/A-66 (Type 15), A-26 (Table A-9), A-20/A-21 (Table A-5 DMD, G), and A-37 (Type 5, for rejections). Citations per field are in FIELDS_V11.md.

## Bit layout used

- **mode1_store_abs, Type 14 (A-63):** 47-42 `000100`, 41 G = 0, 40 D = 1, 39-32 UREG = `01111011`, 31-0 ADDR → `imm`.
- **mode1_store, Type 15 (A-66):** 47-45 `101`, 44 G = 0, 43-41 I → `ireg` (0-7), 40 D = 1, 39-32 UREG = `01111011`, 31-0 DATA → `imm`.
- UREG MODE1 = 0x7B: Table A-9 column `0111`, row `1011`. **Table A-9 is on p. A-26 in this TR, not A-25** (A-25 is Tables A-7/A-8). The code is the same.
- These are the positions the earlier decoders already use for Type 14 DAG registers (decode_v9 `type14`) and Type 15 R registers (decode_v2/v3 `type15`). No disagreement.
- Hand-derived words: `DM(0xC106)=MODE1;` → `117b0000c106`; `DM(0xC106,I7)=MODE1;` → `af7b0000c106`.

## Ambiguity

None that blocks. Every bit of both layouts is named on the renders. The only soft point is the long-standing one: TR A-64/A-66 describe D only as "read or write". D = 1 = write comes from Table A-5 DMD (A-20) by analogy, with g21k tool evidence for Type 15 (D-018). The asm21k fixtures will confirm or refute it for these two words.

## Paths changed

- `decoder/src/decode_v11.cpp`: `lab::v11::decode`.
  - `lab::v10::decode` runs first. Any result other than `unsupported` (ok, or `bad_word`) is returned converted, field by field (`from_v10`, all 17 fields).
  - An `unsupported` word with 47-45 = `101` or 47-42 = `000100` is accepted only as a MODE1 store (G = 0, D = 1, UREG = 0x7B). Everything else stays `unsupported`.
- `decoder/cases_v11.tsv`: 5252 rows, in the cases_v10.tsv layout.
  - All 4651 v0.10 rows, prefixed `v0.10 regression |`. None changes status.
  - 601 new rows: 88 ok, 473 unsupported, 40 bad_word. The rejections cover D = 0, G = 1, the neighbours 0x79 IRPTL, 0x7A MODE2 and 0x7C ASTAT in every G × D (× every I for Type 15), 25 other system/blank/DAG2 codes, MODE1 in Types 3, 5 and 17, and opcode neighbours.
- `decoder/FIELDS_V11.md`: citations, field table, D polarity, hand examples, row inventory.
- `decoder/tests/decoder_v11_test.cpp`: `decoder.v11.valid`, `.invalid`, `.sweep`, `.v10_equiv`.
- `decoder/CMakeLists.txt`: the source, the test executable and 4 CTest entries.

No new dependencies. The TSV composer was scratch-only and is not committed.

## Test oracle (independent of decode_v11.cpp)

The oracle re-encodes. It reads a candidate MODE1 store off the field positions, and this file's own encoder builds the canonical word (G = 0, D = 1, UREG = 0x7B). The word is a v0.11 form only if the two are equal. Every other word must equal the lifted `lab::v10::decode`, error included.

## Commands and results (GCC 13.3, 2026-12-28)

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh     # 472/472 passed (14 skipped: the 11 module.* hardware/upstream tests and the 3 studio_kit.rehearsal tests, as on main)

- **decoder.v11.valid:** 3648 checks, 0 failures. Each ok row against the decoder, the oracle and the v10 rule; new rows re-encode. Gates: ≥ 16 rows per new op, all I0-I7, imm 0/1/0x7fffffff/0x80000000/0xffffffff/0xC106 for both ops, both fixture texts present, ≥ 1700 v0.10 regression ok rows.
- **decoder.v11.invalid:** 40,264 checks, 0 failures. The error rows; bits 48-63 on every ok word; 4160 explicit exclusions (MODE1 loads and PM forms for every I; neighbours 0x79/0x7A/0x7C in every G × D × I; MODE1 in Type 3 for every U/I/M/G/D × 3 COND; Type 5 with MODE1 as source or destination against all 256 other codes × 3 COND; Type 17).
- **decoder.v11.sweep:** 3,685,568 checks, 0 failures.
  - Single-bit flips of every ok word, against the oracle.
  - Field sweep with explicit expectations: Type 14 every G × D × UREG, Type 15 every G × I × D × UREG, × 8 low words. Exactly 8 / 64 MODE1 stores, as predicted.
  - Every value of bits 47-32 (2^16) × 8 low words: exactly 72 v0.11 forms (1 + 8 per low word).
  - 3,000,000 random words, seed 0x11011, biased to Types 14/15 with UREG 0x78-0x7F: 231,828 MODE1 stores.
- **decoder.v11.v10_equiv:** 4,398,468 checks, 0 failures. Outside the two forms v11 equals v10 exactly (errors included); inside them v10 returns `unsupported`. Inputs: all TSV rows (every v0.10 case); bits 47-32 (2^16) × 6 low words; 4,000,000 random words, seed 0x100011, half with UREG forced to 0x7B.
- **Mutation check (manual, scratch):** 14 of 14 behavioural mutants killed (G check dropped in either type; D check dropped in either type; UREG 0x7A; I moved or narrowed; ADDR narrowed; Type 14/15 selectors loosened; v10 errors other than `unsupported` re-examined; ops swapped; `from_v10` dropping mreg or dag). One equivalent mutant survived as expected: the default branch returning `kUnsupported` instead of the v10 result, which is always `unsupported` there.

## Evidence

- **DOC:** TR Rev 2.0 (sha256 `2395faeb…4c69`), on renders: A-63/A-64, A-65/A-66, A-26 (Table A-9), A-20/A-21 (Table A-5), A-37.
- **TEST:** the commands above.
- **HYP (DOC by analogy):** D = 1 = write, from Table A-5 DMD (as FIELDS_V2/V3 U1).

## Uncertainty

- D polarity for these two forms, as above.
- The citation of Table A-9 as p. A-25 in the brief and in DOMAIN_V11 §1 / its Sources line looks like an off-by-one; the table is on A-26. Coordinator-owned text, not changed.

## Blockers

None. No root change needed.

## Next check

- Coordinator: compare with the g21k lane's asm21k fixtures. Expected:
  - `DM(0xC106)=MODE1;` → `117b0000c106` (`mode1_store_abs imm=0x0000c106`);
  - `DM(0xC106,I7)=MODE1;` → `af7b0000c106` (`mode1_store ireg=7 imm=0x0000c106`).
- If asm21k emits D = 0 for either, stop: the polarity reading of Table A-5 would be wrong for Types 14/15 and the v0.2-v0.10 R/DAG decoders too.

---

# Decoder lane handoff (G3k, contract v0.13, D-042)

- **Base commit:** `lab/decoder` was at `a4f0e78`. `git merge main` fast-forwarded it to main `5627bc4` (contract v0.13). No merge commit, no conflict.
- Only `decoder/` changed. The v0.1-v0.11 decoders, TSVs and tests are unchanged.
- **Sources:** TR page renders A-42 (Type 7) and A-60 (Type 13), checked at 110 dpi; TR A-43, A-61, Table A-5 (A-20 G, A-22 TERM), Table A-2 (A-13/A-14); UM Table 3-4 (pp. 3-13..3-15). Types 3 (A-34) and 9 (A-50) as already checked for v0.9 / v0.6. Page numbers only; no manual text in the repo.
- **Independence:** I did not read `assembler/` or its tests. The acceptance corpus is the g21k lane's asm21k fixtures `research/g21k/fixtures/probe_ext_*.tsv`, read only by the test (`decoder.v13.fixtures`), never by the decoder.

## Bit layout used (FIELDS_V13.md)

- **B1, Type 9:** 47-40 `00001001`, B 39 = 0, A 38 = 0, COND 37-33 ∈ {0, 1, 2, 16, 17, 18}, RELADDR 32-27 → imm (raw), J 26 = 0, E 25 = 0, CI 24 = 0, 23 = 0, COMPUTE 22-0 ≠ 0 and in scope. The decoder substitutes COND = TRUE, asks `lab::v11::decode` for `jump_pc6` with a cop, and restores the condition, so every other rule is v0.11's.
- **B2, Type 7 (A-42):** 47-45 `000`, 44-40 `00100`, 39 empty = 0, G 38 = 0 (DAG1, Table A-5), COND 37-33 = 31, I 32-30 → ireg, M 29-27 → mreg, 26-23 empty = 0, COMPUTE 22-0 = 0.
- **B3, Type 3:** COND ∈ six, then v0.11 under COND = TRUE must give `dm_load_post` / `dm_store_post` (U = 1, G = 0, R0-R15, COMPUTE = 0).
- **B4, Type 13 (A-60):** 47-45 `000`, 44-40 `01110`, 39-38 empty = 0, TERM 37-33 ∈ six, 32-24 empty = 0, RELADDR 23-0 → imm (raw). TERM codes are the COND codes (Table A-2 is one table for IF and DO UNTIL; UM Table 3-4: LCE 15, FOREVER 31).
- Hand examples (all equal to the asm21k words): `MODIFY (I3, M5);` → `043ee8000000`; `IF EQ JUMP (PC, 5), R1 = R2 + R3;` → `090028001123`; `IF GT R15 = DM(I7, M7);` → `5fe407800000`; `IF LE DM(I1, M2) = R5;` → `528482800000`; `DO (PC, 8) UNTIL NE;` → `0e2000000008`.

## TR versus fixtures

- **No disagreement on any v0.13 field.** All 529 `probe_ext_fields.tsv` rows decode as the g21k field columns predict under the TR reading above.
- **The two departures** (`x_p1_dec_2g`: asm21k `117e7fffffff`, TR `117e80000000`; `x_p1_dec_4g`: asm21k `a17c7fffffff`, TR `a17cffffffff`): the TR wins for the text. Both are P1 stores (STKY / ASTAT), probe-only in v0.13 (DOMAIN_V13 §4), so the decoder returns `unsupported` for the asm21k word **and** the TR word. The test requires exactly these two departures and pins both words of each.
- **TR-excluded texts that asm21k assembles** (`ACCEPTED-TR-EXCLUDES`, e.g. `x_p2_rel32` → `090100001123`, `x_p5_pc_big` → `0e0000800000`): the decoder judges bits only. Each such word is a well-formed word for a different instruction (RELADDR reduced modulo 2^6 or 2^24) and decodes as that. This is not a TR-versus-fixture disagreement about encodings.

## Paths changed

- `decoder/src/decode_v13.cpp`: `lab::v13::decode`. `lab::v11::decode` runs first; any result other than `unsupported` is returned converted (op indices 1:1, Cond/Error/Dag the same types). Rejected words are re-examined for B1 (top byte 0x09), B2 (0x04), B3 (47-45 `010`) and B4 (0x0e).
- `decoder/cases_v13.tsv`: 4731 new rows (835 ok, 3888 unsupported, 8 bad_word), in the cases_v11.tsv layout. cases_v11.tsv is used as the regression table rather than copied.
- `decoder/FIELDS_V13.md`: citations, field rules, hand examples, fixture treatment, row inventory.
- `decoder/tests/decoder_v13_test.cpp`: `decoder.v13.valid`, `.invalid`, `.sweep`, `.v11_equiv`, `.fixtures`.
- `decoder/CMakeLists.txt`: the source, the test executable and 5 CTest entries.

No new dependencies. The TSV composer and the mutation script were scratch-only and are not committed.

## Test oracle (independent of decode_v13.cpp)

- B2, B4 and B3: the test reads a candidate off its own field positions and re-encodes it with its own encoder; the word is a v0.13 form iff the two are equal.
- B1: the test re-encodes the control bits itself and takes the cop from `lab::v11::decode` of the **ELSE form** of the same word (E = 1, same condition). That is a different v0.11 path from the one the decoder uses (TRUE substitution). The compute sweep below shows the two sets are identical.
- Every other word: `lab::v11::decode`, lifted.
- The fixtures mode does not use this oracle for its expectations: it derives them from the g21k columns (and for a P2 cop, from the Type 2 reading of the same COMPUTE field).

## Commands and results (GCC 13.3, 2026-12-29)

    LAB_JOBS=4 bash scripts/test.sh     # Debug: 565/565 passed (22 skipped, as on main: module.*, studio_kit rehearsals, research.g21k.probeext.fixture)
    rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release \
      && cmake --build build-release --parallel 4 && ctest --test-dir build-release --output-on-failure --parallel 4   # Release (-O3 -DNDEBUG, g++-13): 565/565 passed, the same 22 skipped
    python3 <scratch>/mutants_v13.py <worktree> <fresh build dir>

- **decoder.v13.valid:** 5318 checks, 0 failures. Every cases_v13.tsv ok row against the decoder, the oracle and the v0.11 rule; v0.13 rows re-encode (B2-B4) or match the A-50 bits (B1). Gates: ≥ 60 B1 rows per condition (582, 48 distinct cops), ≥ 8 B3 rows per condition and direction, every R0-R15 both directions, every I and M, all 64 (Ia, Mb), do_until RELADDR 0, 1, 2, 0x7fffff, 0x800000, 0xffffff, 0x123456 under each condition. All 1824 cases_v11.tsv ok rows decode as written.
- **decoder.v13.invalid:** 270,258 checks, 0 failures. The 3896 cases_v13 error rows and 3428 cases_v11 error rows (32 of the latter are v0.13 forms now, conditional Type 3 / Type 9 and Types 7 / 13, and are expected as the oracle says); bits 48-63 on every ok word; 224,598 explicit neighbours:
  - every in-scope compute field from cases_v11.tsv (≥ 40) × all 32 COND codes × 4 RELADDR: delayed B1, call_pc6 and call_pc6 (DB) with cond + cop, rts and rts (DB) with cond + cop, other conditions, A = 1, CI = 1, bit 23;
  - Type 7 G = 1 × every COND, every non-TRUE COND, each compute, blank 39 and every blank 26-23 value, for every I × M;
  - Type 3 premodify with each condition, G = 1 with each condition, Type 4 with each condition, every I × M × D × R;
  - Type 13 every TERM outside the six, every blank bit 39-38 and 32-24, × 7 RELADDR.
- **decoder.v13.sweep:** 38,495,055 checks, 0 failures:
  - single-bit flips of every ok row, against the oracle;
  - Type 7, every bits 39-23 × 4 compute fields, explicit expectation: exactly 64 accepted;
  - Type 13, every bits 39-24 × 7 RELADDR: exactly 42; every 24-bit RELADDR under GT;
  - Type 3, every bits 44-23 × 2 compute fields: exactly 12,288 v0.13 forms (6 conds × 8 I × 8 M × 2 D × 16 R);
  - Type 9, every bits 39-23 × 7 compute fields: exactly 1536 (4 in-scope fields × 6 conds × 64 RELADDR);
  - every compute field (2^23) under `IF GT JUMP (PC, 0x2a)`: accepted exactly when v0.11 accepts it under TRUE, 1,313,536 each, fields identical;
  - 3,000,000 random words, seed 0x13013, biased to the four heads: 450,405 v0.13 forms.
- **decoder.v13.v11_equiv:** 71,118,847 checks, 0 failures. Outside the v0.13 forms v13 equals the lifted v11 exactly, errors included; inside them v11 returns `unsupported`. Inputs: both TSVs; every 47-24 (2^24) × 4 low fields (67,105,222 as v11, 13,625 v0.13-only); 4,000,000 random words, seed 0x110013, half with a condition in the six.
- **decoder.v13.fixtures:** 4037 checks, 0 failures. 529 probe_ext_fields rows: v0.13 forms accepted are modify 64, jump_pc6 57, dm_load_post 25, dm_store_post 25, do_until 35; all neighbours (IF EQ MODIFY, MODIFY (I12, M9), compute + MODIFY, delayed/LA/ELSE/SV/NOT SZ/AC jumps, UNTIL LCE / FOREVER / SV / NOT AC, PM and premodify moves) as expected; the 2 departures as above. Plus 1183 words of probe_ext_words / linked / departures (both columns) against the oracle and the v0.11 rule.
- **Mutation check:** 29 of 30 behavioural mutants killed (none by a build failure): conditions TRUE / LCE accepted, EQ↔NE and LE↔LT swapped; B1 J or B checks dropped together with the downstream op/delayed check, condition not restored, path rejected; B3 premodify accepted, condition not restored, path rejected; Type 4 with a condition accepted (killed by `sweep`); Type 7 G / COND / compute / blank 39 / blank 26-23 dropped, I and M swapped, M at 28-26, wrong op, path rejected; Type 13 blanks dropped or narrowed, RELADDR as 23 bits, path rejected; `from_v11` dropping mreg or count; TRUE substitution at the wrong bits. The survivor is equivalent: dropping the E = 0 check in B1 (E = 1 words with a condition and an in-scope cop are v0.11 ELSE forms and never reach the path; with an out-of-scope cop the TRUE substitution rejects them too). Dropping the J or B check alone is also equivalent (the v0.11 result is then delayed or call_pc6 and is rejected), so those were run only together with the downstream check.

## Evidence

- **DOC:** TR A-42/A-43 (Type 7), A-60/A-61 (Type 13), A-50 (Type 9), A-34 (Type 3), Table A-5 (A-20 G, A-22 TERM), Table A-2 (A-13/A-14); UM Table 3-4.
- **OBS:** the asm21k fixture words (g21k lane), which agree with every DOC field above.
- **TEST:** the commands above.
- **Lab policy (HYP):** empty cells must be 0 (D-004) in Types 7 and 13; I7 accepted by the decoder (the machine rejects it, DOMAIN_V13 B2).

## Uncertainty

- G polarity in Type 7 is DOC (Table A-5) and OBS (`MODIFY (I12, M9)` → G = 1); no doubt left.
- The two departures are P1 words, so they do not touch any v0.13 decoder path. If P1 ever enters the contract, the decimal-address departure matters for the assembler lane, not the decoder (the decoder reads bits).

## Blockers

None. No root change needed. No ambiguous ISA semantics.

## Next check

- Machine lane: `lab::v13::decode` of the fixture words gives `do_until` with RELADDR 0, 1 or 2 for some texts (`DO self UNTIL NE` → RELADDR 0); the e ≥ P + 3 rule (`bad_sequence`) is the machine's.
- Coordinator: integration can now decode the T3 round 3 probe modules (P2-P5) with `lab::v13::decode`; P1 words stay `unsupported`.

---

# Decoder lane handoff (G3l, contract v0.16, D-051)

- **Base commit:** `lab/decoder` was at `8f0c055`. `git merge --ff-only main` fast-forwarded it to main `4c7f2f2` (contract v0.16). No merge commit.
- Only `decoder/` changed. The v0.1-v0.13 decoders, TSVs and tests are unchanged.
- **Sources (DOC):**
  - UM Table 3-4: p. 3-13 (8 SZ, SZ = 1), p. 3-14 (24 NOT SZ, SZ = 0);
  - TR Table A-2: p. A-13 (SZ, entry 8), p. A-14 (NOT SZ, entry 24; the contract cites A-13, but NOT SZ is on the continuation page);
  - TR examples on A-39 (`IF NOT SZ R3=FEXT R1 BY 8:4;`) and A-56 (`IF SZ RTS, ELSE R0=LSHIFT R1 BY R15;`), both rows in cases_v16.tsv;
  - field positions as already render-checked for v0.2-v0.13.

  Page numbers only.
- **Independence:** I did not read `research/g21k/`, `assembler/` or the integration kernels. The words in cases_v16.tsv were composed from the TR layouts, and their expected fields were written from the manual reading, not from decoder output.

## Rule (FIELDS_V16.md)

`lab::v16::decode(w)`:
1. Run `lab::v13::decode(w)`. If the result is not `unsupported`, return it, converted (Cond 0-6 coincide; Op, Dag and Error are the same types).
2. Otherwise, if 37-33 is 8 or 24, put each of the six v0.13 codes into 37-33 and decode with v13. Accept only if all six give ok with exactly that cond and identical other fields, and op ≠ do_until. Return the EQ reading with cond = `sz` / `not_sz`.
3. Everything else is `unsupported`.

The affected types are 2, 6, 8 (direct and PC-relative), 9, 11 and 3. Every v0.13 condition field is at 37-33. Type 13 TERM 8 / 24, MODIFY (Type 7) and Type 4 stay `unsupported`.

## Paths changed

- `decoder/src/decode_v16.cpp`: `lab::v16::decode`
- `decoder/cases_v16.tsv`: 170 new rows, in the cases_v11.tsv layout with cond names `sz` / `not_sz`: 44 ok (22 per condition, all six types), 120 unsupported, 6 bad_word
- `decoder/FIELDS_V16.md`: citations, affected types and fields, the rule, 17 worked words, rows, tests
- `decoder/tests/decoder_v16_test.cpp`: `decoder.v16.valid`, `.invalid`, `.sweep`, `.v13_equiv`
- `decoder/CMakeLists.txt`: the source, the executable and 4 CTest entries
- `decoder/HANDOFF.md`

No new dependencies. The TSV composer was scratch-only and is not committed.

## Commands and results (GCC 13.3, 2026-12-30)

    LAB_JOBS=24 bash scripts/test.sh    # Debug: exit 0; 677 tests, 0 failed (the usual env-gated skips:
                                        # research.g21k.probeext*.fixture, integration.studio_kit.*rehearsal*, module.syncslots.fork)
    g++-13 -std=c++20 -O3 -DNDEBUG -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror \
      -Iinclude decoder/src/decode*.cpp decoder/tests/decoder_v16_test.cpp -o <scratch>/rel   # Release: all 4 modes 0 failures

- **decoder.v16.valid:** 10,308 checks, 0 failures (0.5 s).
  - Every cases_v16 row is checked. Each ok row also equals the v13 decode of the same word with COND = EQ, field for field.
  - Gates: at least 20 rows each for sz and not_sz, and an ok row for each of Types 2, 3, 6, 8, 9 and 11.
  - Every ok row of cases_v11.tsv and cases_v13.tsv decodes unchanged.
  - 35 earlier error rows (code 8 / 24 neighbours) are now ok. Each is checked against the oracle and none is ok for any other reason.
- **decoder.v16.invalid:** 33,572,659 checks, 0 failures (21 s). It covers:
  - every error row;
  - bits 48-63 on every ok row;
  - the 23 codes outside {0, 1, 2, 16, 17, 18, 31, 8, 24} on every ok row;
  - TERM 8 / 24 in Type 13 for every 24-bit RELADDR, and for every blank combination (39-38, 32-24) × 4 RELADDRs.
- **decoder.v16.sweep:** 7,209,342 checks, 0 failures (17 s). It checks structural equivalence:
  - For each type (and Type 13), the control bits are enumerated exhaustively and crossed with a pool of low fields: the fields of every decoder fixture word plus random values. Every fixture word is also checked with COND 8 / 24, with single-bit flips and with random double flips. All 256 opcode heads are checked with random low bits. Seed 160051.
  - Each accepted word must lie in Types 2/3/6/8/9/11. v13 must accept it under all six codes with identical fields.
  - Accepted: 48 Type 2 ops, 15 Type 6 ops, jump / call / jump_pc / call_pc, jump_pc6 / call_pc6, rts, dm_load_post / dm_store_post. No do_until.
- **decoder.v16.v13_equiv:** 9,696,545 words, 0 failures (7 s). Inputs: every word of the 13 decoder cases*.tsv files, their single-bit flips and all 32 codes, plus 8 M random words (seed 160052). Where v13 gives ok or bad_word, v16 gives the identical result (338,810 v13-ok words). Elsewhere v16 gives unsupported, or sz / not_sz when 37-33 holds 8 / 24.
- **Mutation check (manual, scratch):** 9 of 10 mutants were killed:
  - do_until accepted;
  - code 7 (SV) accepted;
  - sz ↔ not_sz swapped;
  - cond not set;
  - NOT SZ read as code 23;
  - one of the six probe codes replaced by 31;
  - bad_word path dropped;
  - mreg dropped in the conversion;
  - COND read at 36-32.

  The survivor is equivalent: dropping the per-code cond equality while keeping the field equality. v13 maps 37-33 to one cond deterministically, so the check can never fail.

## Evidence

- **DOC:** UM Table 3-4 pp. 3-13 / 3-14, TR Table A-2 pp. A-13 / A-14, TR A-39 and A-56 examples, and the layouts in FIELDS_V2…V13.
- **TEST:** the results above.
- No OBS for the encoding yet.

## Uncertainty

- DOMAIN_V16 §2 requires an asm21k cross-check of `IF SZ` / `IF NOT SZ` words (g21k lane) before integration. I have not done it, on purpose (independence).
- TR Table A-2 lists the codes in order without numbers. The numbers come from UM Table 3-4, and the order agrees with them.
- TERM SZ is a hardware encoding (one code table for IF and DO UNTIL); its exclusion is a contract choice.

## Blockers

None. No root change needed. No ambiguous ISA semantics.

## Next check

- g21k lane: compare asm21k words for `IF SZ` / `IF NOT SZ` in each of Types 2, 3, 6, 8, 9 and 11 with the FIELDS_V16 worked words (C1-D2). Examples: `IF NOT SZ R3=FEXT R1 BY 8:4;` → `023008100831`, `IF SZ RTS, ELSE R0=LSHIFT R1 BY R15;` → `0a100220001f`.
- Machine lane: `lab::v16::decode` is now available. Execution reads sz only when `unknown.sz` is false (DOMAIN_V16 §2/§3).

---

# Decoder lane handoff (G3m, contract v0.17, D-053)

- **Base commit:** `git merge --ff-only main` fast-forwarded `lab/decoder` to main `af5c506` (contract v0.17). No merge commit.
- Only `decoder/` changed. The v0.1-v0.16 decoders, TSVs and tests are unchanged.
- **Sources (DOC), page numbers only:** TR p. A-63 (Type 14), pp. A-71 / A-72 (Type 18; figure checked on a page render), Table A-5 p. A-19 (BOP), p. A-22 (SREG), pp. A-20 / A-21 (DMD, G), Table A-7 p. A-25, Table A-9 p. A-26; UM pp. 2-11, 3-46, 9-95 (examples, MODE1 bit numbers). Details in `decoder/FIELDS_V17.md`.
- **asm21k cross-check (TEST, existing g21k fixtures, not our encoder):** `BIT SET MODE1 0x1000;` = `140b00001000`, `BIT CLR MODE1 0x1000;` = `142b00001000` (asm21k_words.tsv, f10_misc.asm), `MODE1=DM(0xC106);` = `107b0000c106` (v11_mode1_words.tsv). The words composed from the TR layouts are identical. The neighbouring asm21k words for TGL ASTAT / TST ASTAT / XOR STKY confirm BOP 010 / 100 / 101 at 39-37 and SREG = the Table A-9 row in column 0111.
- **MODE1 SREG code:** 1011 (0xB). TR p. A-22 defines SREG as 0-15 referring to the universal register codes; Table A-9 (p. A-26) puts all system registers in column 0111, MODE1 at row 1011. asm21k agrees. The table and asm21k do not disagree, so nothing was escalated.

## Rule

1. `lab::v16::decode(w)`; any result but `unsupported` is returned converted (Op index 1:1, Cond / Dag / Error same types).
2. 47-42 = 000100 (T14), G = 0, D = 0, UREG 0x7B → `mode1_load_abs`, imm = ADDR.
3. 47-40 = 00010100 (T18), bit 36 = 0, SREG 1011, BOP 000 → `bit_set_mode1` / 001 → `bit_clr_mode1`, imm = DATA.
4. Everything else `unsupported`: TGL / TST / XOR / undefined BOPs, other SREGs, bit 36 = 1, G = 1, MODE1 loads in Types 3 / 5 / 15 / 17, other system-register loads. The DOMAIN_V17 §2 value rule and §3 settling rule are left to execution.

## Paths changed

- `decoder/src/decode_v17.cpp`: `lab::v17::decode`
- `decoder/cases_v17.tsv`: 75 rows: 19 ok (8 set, 5 clr, 6 load), 50 unsupported, 6 bad_word (cases_v16 layout)
- `decoder/FIELDS_V17.md`: citations, SREG derivation, forms, worked words, rule
- `decoder/tests/decoder_v17_test.cpp`: six modes (below)
- `decoder/CMakeLists.txt`: the source, the executable and 6 CTest entries
- `decoder/HANDOFF.md`

No new dependencies. The TSV composer was scratch-only.

## Tests (CTest names)

`decoder.v17.valid`, `decoder.v17.invalid`, `decoder.v17.sweep`, `decoder.v17.v16_equiv`, `decoder.v17.manual`, `decoder.v17.fixtures`.

## Commands and results (GCC 13.3, 2026-12-31)

    LAB_JOBS=24 bash scripts/test.sh     # Debug: exit 0; 749 tests, 0 failed, 41 env-gated skips (studio_kit rehearsals,
                                         # module upstream/fork/rack, research.g21k.*.fixture)
    CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 cmake -S . -B <scratch>/dec17/rel -DCMAKE_BUILD_TYPE=Release
    cmake --build <scratch>/dec17/rel --parallel 24   # every target, 0 warnings
    ctest --test-dir <scratch>/dec17/rel -R '^decoder\.'   # 51/51 passed

- **valid:** 21,170 checks. Every cases_v17 row against the row and the mask/value oracle; at least 5 ok rows per op; every word of the 13 earlier decoder tables decodes exactly as under v16.
- **invalid:** 138,552 checks. Bits 48-63 on every ok row; all BOP × bit 36 × SREG on Type 18 and all G × D × UREG on Type 14, each with a 76-value DATA pool (seed 170531); the asm21k MODE1 loads in Types 3 / 15 and a Type 17 MODE1 load.
- **sweep:** 6,348,143 checks. All 65,536 values of bits 47-32 × 48 DATA values; single and random double flips of every seed word; 2 M random words, half forced onto the three patterns (seed 170532). It also proves that v16 rejects every pattern word.
- **v16_equiv:** 9,371,175 words (fixture words, their 64 single-bit flips, 8 M random words, seed 170533). Where v16 gives ok or bad_word, v17 is identical (247,472 v16-ok words). Elsewhere v17 gives unsupported or one of the three ops on its pattern (1,763 words).
- **manual:** TR p. A-71 examples (`BIT SET MODE2 0x70`, `BIT TST ASTAT 0x2000`: unsupported); UM p. 2-11 `BIT SET MODE1 SRRFL` and UM p. 9-95 `bit set mode1 IRPTEN` (ok, imm = bit 10 / bit 12).
- **fixtures:** 14,526 asm21k words from research/g21k/fixtures. Text `BIT SET|CLR MODE1 <n>;` and `MODE1 = DM(<n>);` must decode to the v0.17 op with imm = n (3 set, 3 clr, 2 load hits); every other word decodes as under v16.
- **Mutation check (manual, scratch):** 9 of 10 killed (bit-36 check dropped, SREG 0xA, CLR = 010, G check dropped, imm 24 bits, set/clr swapped, bad_word path dropped, SREG read at 35-33, Type 14 path removed (build fails on the unused function)). Survivor: dropping the D = 0 check is equivalent, because v16 already accepts G = 0, D = 1, UREG 0x7B as `mode1_store_abs`.

## Evidence

- **DOC:** the pages above. **TEST:** the results above and the asm21k fixture agreement. No OBS for these encodings yet (round 8).

## Uncertainty

- The SREG-to-Table-A-9 mapping (column 0111 row) is not stated as a formula in the TR; it follows from SREG "0-15" plus Table A-9, and asm21k agrees for MODE1, MODE2 (UREG only), ASTAT and STKY.
- Bit 36 in Type 18 is unlabelled in the figure; refusing a nonzero value is lab policy (D-004), not a hardware claim.

## Blockers

None. No root change needed.

## Next check

- g21k lane: when its v0.17 asm21k words land, `decoder.v17.fixtures` picks up any new fixture `.tsv` with `text` / `word` columns automatically; rerun it.
- Machine lane: `lab::v17::decode` is available; the §2 value rule and §3 settling rule are execution checks.

# Decoder lane handoff (G3n, ASYNC-PADS.md §8 OPEN-1)

- Branch `lab/decoder`, base `3176bce` (fast-forwarded from main). Only `decoder/` changed. No decoder change.

## Answer to OPEN-1

`Rn = DM(input<i>)` / `Fn = DM(input<i>)` is Type 14 G = 0, D = 0, UREG `0000 nnnn`, bits 47-32 = `0x100n`, with
the type-3 relocation on ADDR = bits 31-0 (TR p. A-63; loader bytes 2..5 of the PM word). Fn and Rn are the same
word (asm21k `F4 = DM(_priv + 0x10);` = `100400000010`). `lab::v17::decode` (and every version back to v0.3) gives
`dm_load_abs`, rn = n, ireg 0, dag none, cond always for every one of the 2^32 addresses; only imm = ADDR changes. No I
register is read. The decoder refuses no address, including 0, the short-word region 0x10000-0x1FFFF and bit 31.
The limits are elsewhere: the loader takes inputs 1..0xFFFF (unlinked = `_null` 0xC514) and refuses a resolved 0;
the sysmsg 6 rewire changes bits 15-0 only; the machine checks the region at run time (`bad_address`). sharc-kc's
absolute `param` read assembles to exactly this word (`10 0n AAAAAAAA`, and `10 2m ...` for a step into Mm), the
same form `_priv` uses. Details: FIELDS_V17.md "Type 14 relocation".

## Paths changed

- `decoder/tests/decoder_v17_reloc_test.cpp`, `decoder/CMakeLists.txt` (test `decoder.v17.type14_reloc`)
- `decoder/FIELDS_V17.md` (section "Type 14 relocation"), `decoder/HANDOFF.md`

## Test `decoder.v17.type14_reloc` (11,986,830 checks, about 10 s Debug)

- 98 forms: Rn loads n = 0..15 (the OPEN-1 form), Rn stores, DAG1 I/M/L/B loads and stores, MODE1 load and store.
  Address list: every value 0..0x1FFFF, every upper half with low 0 / 0xFFFF / 0xC514, every one- and two-bit
  mask and its complement, edges; plus random addresses (seed 0x0E1A17). Rn loads take the whole list and 200 k
  random values; the other forms take every 16th value and 20 k random values. Each address must decode ok, with
  imm = ADDR and every other field equal to ADDR = 0.
- Patch model: the byte-level type-3 patch is exactly bits 31-0, and the low-16 patch leaves bits 47-16 alone
  (100 k random words, seed 0x0E1A18).
- Fixtures: all 68 Type 14 relocation rows of reloc_g4_relocs.tsv / reloc_kmod_relocs.tsv must be type 3 on 31:0
  with field = word bits 31-0. Each row is then linked to the ld21000 field and to input values 1, 0xC000,
  0xC100, 0xC514 and 0xFFFF (plus addend), and each linked word is rewired with sysmsg 6. Every result must decode
  to the same Instruction. The F4 row must equal the R4 word.
- Mutation (manual, restored): when `decode_v3` type14 refuses ADDR 0x1xxxx, 1,114,656 checks fail; when rn
  depends on ADDR bit 31, 3,439,948 fail.

## Commands and results

    LAB_JOBS=24 bash scripts/test.sh     # 787/787 passed (Debug, GCC 13.3, 2026-12-31), decoder.v17.type14_reloc 10.5 s

## Evidence

DOC (TR p. A-63, Table A-9), TEST (above, asm21k/ld21000 fixtures), and a read of module/loader and module/writer.
No OBS: no card run of an input-relocated Type 14 load.

## Uncertainty

- The decoder settles only the decode question. Whether the DSP reads a short-word address the way the lab
  machine does is not covered here, and the loader keeps inputs below 0x10000 anyway.
- The writer's planned `check_site` for async_in (top byte 0x10, type 3, addend 0) matches this form. The DAG1
  (`0x101x` / `0x102x`) and MODE1 (`0x107B`) loads also have top byte 0x10. If only Rn is wanted, the writer should
  check UREG >> 4 == 0 as well as the top byte.

## Blockers

None.

## Next check

Module lane: accept `0x100n` + type-3 `input<i>` for async_in, and link_image the result. Then decode it with
`lab::v17::decode` in a module test.
