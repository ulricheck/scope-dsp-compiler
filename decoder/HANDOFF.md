# Decoder lane handoff (G1)

- Branch: `lab/decoder`. Base commit: `1abe375` (SHARC Lab G0 baseline).
- Worktree: `/home/ecku/projects/sharc-lab-workers/decoder`. Only `decoder/` is changed.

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
cd /home/ecku/projects/sharc-lab-workers/decoder
LAB_JOBS=4 bash scripts/test.sh                       # Debug, ./build
rm -rf build-release && CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13 \
  cmake -S . -B build-release -DCMAKE_BUILD_TYPE=Release && \
  cmake --build build-release --parallel 4 && \
  ctest --test-dir build-release --output-on-failure
```

## Results (TEST, 2026-12-26, run from clean trees)

Environment: Ubuntu 24.04, g++-13 13.3.0. Both `build/CMakeCache.txt` and
`build-release/CMakeCache.txt` show `CMAKE_CXX_COMPILER:FILEPATH=/usr/bin/g++-13`.
CMake 3.28.3. Python3 found by CMake is `/home/ecku/.local/bin/python3.11` (3.11.15). Release flags are `-O3 -DNDEBUG`.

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
