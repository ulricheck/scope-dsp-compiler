# assembler lane HANDOFF (D-028)

- **Branch:** lab/assembler
- **Worktree:** /home/ecku/projects/sharc-lab-workers/assembler
- **Base commit:** 9a722dd (main)

## Paths changed (assembler/ only)

- `CMakeLists.txt`: builds the `lab_assembler` library, `lab-asm` and the tests (`-Wall -Wextra -Wpedantic
  -Wconversion -Wsign-conversion -Wshadow -Werror`).
- `include/lab_assembler/encode.hpp`, `src/encode.cpp`: `encode(const lab::v8::Instruction&)`,
  `encode_compute` and the op and condition names.
- `include/lab_assembler/assemble.hpp`, `src/assemble.cpp`: the text assembler, with labels, fixups,
  relocations and a listing.
- `src/main.cpp`: the `lab-asm` CLI.
- `tests/unit.cpp`, `tests/roundtrip.cpp`, `tests/check.py`.
- `ENCODING.md`: bit fields with TR page citations, the encoder domain, the accepted syntax and
  the cases where TR and asm21k differ.
- `README.md`.

No root, include/, integration/ or sibling files changed. No new dependencies: C++20, CMake and
Python 3.10+ stdlib only.

## Build / test

    CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh
    ctest --test-dir build -R '^assembler\.' --output-on-failure
    build/assembler/lab-asm --format listing research/g21k/fixtures/v8/<kernel>.asm
    python3 -B -I assembler/tests/check.py "$PWD" build/assembler/lab-asm corpus|reject|kernels [-v]

## Results

`scripts/test.sh`: 326/326 tests passed with no compiler warnings. The assembler tests are
`assembler.unit`, `assembler.roundtrip`, `assembler.corpus`, `assembler.reject` and
`assembler.kernels`.

- **assembler.kernels:**
  - V4 to V8 kernels, from both the fixture `.asm` files and the `V*-KERNELS.md` listings, are
    bit-exact against `v*_words.tsv` (linked at 0x9000):
    - V4: 8 kernels, 78 words
    - V5: 3 kernels, 29 words
    - V6: 4 kernels, 51 words
    - V7: 4 kernels, 47 words
    - V8: 4 kernels, 58 words
  - A8: 11 programs, 84 words. These match both `a8_words.tsv` (object) and `a8_check.tsv`
    (linked).
  - sharc-kc: 17 programs, 185 words, matching `experimental/llvm-sharc/expected/asm21k_words.tsv`.
  - Encoder path: the 185 logical instructions from the sharc-kc `*.v7.tsv` files, run through
    `encode()`, give the asm21k words.
  - `pcrel_probe`: 13 rows match in both object and linked mode. The other 6 rows (label
    arithmetic, Type 10 and Type 13) are rejected.
- **assembler.corpus:** 11 tables, 2739 rows. 2319 rows are accepted and bit-exact, with 0
  mismatches. Counts are pinned.

  | table | rows | accepted |
  |---|---|---|
  | v1 words | 268 | 102 |
  | v1 linked | 268 | 102 |
  | v4 words | 57 | 57 |
  | v5 words | 76 | 76 |
  | v5 linked | 76 | 76 |
  | v6 words | 126 | 126 |
  | v6 linked | 126 | 126 |
  | v7 words | 176 | 176 |
  | v7 linked | 176 | 176 |
  | v8 words | 695 | 651 |
  | v8 linked | 695 | 651 |

  I reviewed every rejected row:
  - The 166 v1 rejections are forms outside contract v0.8. Examples: Type 5 moves, parallel data
    moves, PM accesses, post-modify addressing, BIT, PUSH/POP, MODIFY, RTI, CJUMP, RFRAME,
    fixed multifunction, NOT BM/NOT LCE/MV conditions, ureg destinations, RND, average, and
    ABS(x +/- y).
  - The 44 v8 rejections are all conditional branch plus parallel compute with no ELSE (HV-par).

  The 63 in-contract asm21k relocation rows match by kind (r_type 2 = abs24, 6 = PC-relative
  24-bit) and by object word.
- **assembler.reject:** every row in `asm21k_reject*.tsv` that is expected to be rejected is
  rejected. The accepted rows equal the TR word. Pinned (rows, accepted):
  - reject: (12, 1)
  - v4: (66, 10)
  - v5: (45, 9)
  - v6: (60, 2)
  - v7: (56, 7)
  - v8: (85, 14)
- **assembler.unit:** 197 hand checks with TR page citations. They cover every op and condition
  code, the multifunction banks, every encoder rejection class, text spellings, the asm21k quirk
  rejections, the listing, relocations, object mode and frame overrides.
- **assembler.roundtrip:** seed 21065, 200000 random valid instructions. The test checks:
  - word structure, using TR field positions written out independently in the test
  - injectivity (162298 distinct words)
  - 197196 text round trips (print, then reassemble with random case and spacing)
  - 199999 unused-field mutants, all rejected

  The test uses no decoder. Seeds 1, 2 and 3 (50000 each) also pass.
- **Mutation check (scratch only, not committed):** the scratch script mutated a private copy of `src/encode.cpp`, one change per mutant,
  restoring it in try/finally. The mutations were shift amount + 1, hex constant ^ 1, `<` to
  `<=`, `==`/`!=` flip, removing a rejection check, and a CU bit flip. Each mutant was rebuilt and
  checked by the unit, roundtrip (20000), corpus, kernels and reject tests.

  Result: 254 mutants. 233 were killed, 17 did not compile and 4 survived. All 4 survivors are
  equivalent:
  - the `use == 0` check in `compute_bits`, which callers already guarantee
  - two `valid_op` early returns, where later paths still return `bad_op`
  - `<=` in the `op_from_name` loop, which is an out-of-bounds read only for unknown names

  An earlier run left 10 non-equivalent survivors: register > 15 and bank checks for
  rx/ry/ra/rs/rxa/rya, DO imm >= 2^24, and op 48. Unit tests were added for each.

## Evidence

Evidence classes are as defined in SPEC.md.

- DOC: the TR page renders (citations in ENCODING.md and in the encode.cpp comments).
- TEST: the asm21k corpora, recorded tool output in `research/g21k/fixtures` and
  `experimental/llvm-sharc/expected`, which this lane reproduces bit for bit.

The encodings were derived from the TR first, and no field was fitted to the corpus. decoder/
was not read.

## Decisions and uncertainty

See the ENCODING.md decision table.

- **LCNTR = 0:** the text assembler rejects it, but the encoder accepts `count = 0`, because
  DATA can hold any 16-bit value. If the coordinator wants the encoder to reject it too, that
  is a one-line change in `encode.cpp` `do_lce`.
- **Numeric absolute `DO <addr>`:** rejected as ambiguous. TR p. A-59 says the assembler converts
  the address, but asm21k stores the raw number.
- **`jump_pc6`/`call_pc6` with `cop = nop`:** encodable as Type 9 with COMPUTE 0. The text
  assembler never produces this, because `JUMP (PC, n)` without a compute gives Type 8.
  Round-trip text checks skip these cases.
- **Label arithmetic (`fwd + 1`, `back - fwd2`):** not supported. asm21k's `back - fwd2`
  result does not match plain arithmetic (pcrel_probe line 23).
- **Float literals:** they must be exactly representable in binary32. Integer literals into Fn
  are rejected.
- **Not covered:** `research/g21k/fixtures/cc/kernels.s` (compiler output that uses DAG
  addressing and indirect jumps outside the contract).

## Blockers

None.

## Next check

The coordinator runs encoder → lab decoder → machine round trips:
- `lab-asm --format words` on the V4 to V8 kernels and the sharc-kc programs, decoded by
  lab/decoder
- `encode()` over decoder `cases_*.tsv` logical fields

This lane did not do either, to stay independent of the decoder.
