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
