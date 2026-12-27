# assembler lane HANDOFF (D-028)

- **Branch:** lab/assembler
- **Worktree:** /home/ecku/projects/sharc-lab-workers/assembler
- **Base commit:** e6f28f0 (main, contract v0.9), fast-forwarded from 1691348

## v0.9 follow-up: g21k v9 tables (lab/g21k f70c830)

- **Base:** 4ef6fcc. The v9 tables were copied read-only into a scratch tree
  (`/tmp/claude-1000/s/467824994861/scratchpad/assembler-v9/root`) and not into this worktree.
- **Fixed:** lab-asm now rejects a unary `+` on a DM modifier or address (`R4 = DM(I5, +2)`,
  `R4 = DM(+2, I5)`) with a diagnostic, as asm21k does.
- **Changed to match asm21k:** `IF TRUE Rn = DM(<n>, Ia)` and its store now select Type 4 premodify
  (`dm_*_pre6`) for n in -32..31; other n are rejected. Without IF, the choice stays Type 15. The
  128 f16_v9.asm rows 460-587 are now bit-exact.
- **Confirmed** (unit tests and V9_REJECT probes added): lab-asm rejects every one of these with a
  diagnostic:
  - data6 values 32..63;
  - 32-bit out-of-range values (Types 14, 15 and 17);
  - same-DAG transfers (`I1 = DM(M0, I0)`, `I1 = DM(2, I0)`, `B1 = DM(M3, I2)`, `L7 = DM(0, I7)`);
  - `IF TRUE` on Type 14.
- **Against the v9 tables (scratch tree):**
  - `asm21k_words_v9` and `asm21k_linked_v9`: 800 rows, 733 accepted and bit-exact, 67 rejected.
    The rejected rows are PM/DAG2, COND != TRUE, MODIFY, compute + move and non-DAG1 uregs, all
    reviewed.
  - `asm21k_reject_v9`: 89 rows, 11 accepted (all equal to the TR word), and all 66 expected
    rejections rejected.
  - `v9_words`: the 3 kernels, 58 words, are bit-exact from both the fixture .asm and
    V9-KERNELS.md.

  These counts are pinned in check.py and apply only when the tables are present. On this branch
  the tests SKIP them.
- **Tests:**
  - `assembler.unit`: 316 checks.
  - `assembler.roundtrip`: seed 21065, 204373 text round trips. `dm_*_pre6` is now round-tripped
    through `IF TRUE`.
  - V9_REJECT: 39 probes.
  - Mutation: 3 new mutants (the unary-plus check, the IF TRUE choice, the IF TRUE range), all
    killed.

## v0.9 update (D-029, commit 4ef6fcc)

- **Encoder** moved to `lab::v9::Instruction`. New forms: Type 3 `dm_load_post/pre`,
  `dm_store_post/pre` (TR A-33/A-34), Type 4 `dm_*_post6/pre6` (A-35/A-36), Type 17 `dag_load_imm`
  (A-69) and Type 14 `dag_load_abs/dag_store_abs` (A-63), with the DAG1 ureg codes from Table A-9
  (A-26). U/D/G come from Table A-5 (A-20 to A-22). The Type 3 and Type 4 fields were read from
  the page renders (PNG of PDF pp. 54 and 56). Tables A-5 and A-9 (PDF pp. 40-42 and 46) were
  read from the extracted text. The Type 14/17 layouts are the v0.8 ones; only the UREG value is new.
- **v0.8 kept byte-identical:** `encode(const lab::v8::Instruction&)` remains, as a field-for-field
  copy into v9. It keeps `integration.asm.roundtrip` building unchanged. All v1 to v8 corpus, kernel,
  A8, sharc-kc and reject results are unchanged, apart from the 9 new v1 rows below.
- **Text assembler:** accepts the DOMAIN_V9 s.6 spellings and rejects every DOMAIN_V9 exclusion with a
  diagnostic: COND != TRUE on Types 3/4 (A9-6), PM/DAG2, MODIFY/BITREV, compute + move, other uregs,
  Type 4 immediates outside -32..31, and Type 16.
- **Type 4/15 overlap:** the assembler chooses **Type 15** for `DM(<n>, Ia)`, also for small n, and
  never Type 4 premodify. The `research/g21k/fixtures/v9_*.tsv` tables were not on main (e6f28f0).
  The choice therefore rests on the TR plus asm21k words that are already in the fixtures (OBS):
  - `F0 = DM(0x4, I5)` -> `aa0000000004`
  - `DM(0x0, I3) = R8` -> `a70800000000`
  - cc `r5=dm(-2,i6)` -> `ac05fffffffe`

  asm21k emits Type 4 premodify only together with a compute, which is outside v0.9. See ENCODING.md.
  The corpus, reject and kernels tests pick up `asm21k_words_v9.tsv`, `asm21k_linked_v9.tsv`,
  `asm21k_reject_v9.tsv` and `v9_words.tsv` automatically when they land, and print `SKIP` until then.
- **`lab-asm --encode`** takes 17 fields: the 15 v0.8 fields plus `mreg dag`.
- **Evidence for the new fields:** 9 v1 corpus rows that v0.8 rejected are now accepted and match
  asm21k bit for bit (TEST):
  - f05_memory.asm 16-19: Type 3 pre/post, load/store;
  - f05_memory.asm 22, 23: Type 4 post +3 and -1;
  - f05_memory.asm 26: F0 via Type 3;
  - f01_moves.asm 14 and 16: `L7 = 0`, `I0 = 0x9000`.

  The Type 4 premodify, Type 14 DAG and B/M Type 17 words have no asm21k row yet. They are DOC only
  (TR fields) until `v9_*.tsv` lands.

### v0.9 results

`CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 338/338 tests passed (3 module.* tests skipped as on main) with no compiler warnings (-Werror). integration.asm.roundtrip (the v8 overload) also passes.

- `assembler.unit`: 294 checks, including 17 v0.9 encoder words, 18 v0.9 encoder rejections, 3 v8
  overload checks, 22 v0.9 text spellings and 38 v0.9 text rejections, all with page citations.
- `assembler.roundtrip`: seed 21065, 200000 instructions over all 59 ops. It has new Type 3/4/DAG
  structural checks and checks that the Type 4 premodify text selects Type 15. Results: 159833
  distinct words, 197711 text round trips, 200000 unused-field mutants rejected (`mreg`, `dag`, `rx`,
  `cond` on the v9 ops), 0 failures. Seeds 1, 2 and 3 (50000 each) also pass.
- `assembler.corpus`: 2739 rows, 2337 accepted and bit-exact. The v1 pins went from 102 to 111. v9
  tables: SKIP (not on main).
- `assembler.reject`: all v1 to v8 tables are unchanged, and 31/31 DOMAIN_V9 exclusion probes are
  rejected with the expected diagnostic. `asm21k_reject_v9.tsv`: SKIP.
- `assembler.kernels`: the 3 V9-KERNELS.md listings assemble (13 + 19 + 26 = 58 words), with 17
  TR-derived v0.9 words pinned. The v0.9 `--encode` path has 7 lines. The V4 to V8, A8, sharc-kc and
  pcrel results are unchanged. V9 against asm21k: SKIP (`v9_words.tsv` is not on main).
- **Mutation check** (scratch only: `/tmp/claude-1000/s/467824994861/scratchpad/assembler-v9/mutate.py`,
  restored in try/finally): 21 hand-written mutants of the v0.9 code in `encode.cpp` and
  `assemble.cpp`. They cover:
  - Type 3/4 field shifts, the U/D swap, G and the opcode;
  - the DAG ureg nibble and Type 14 D;
  - the range and register checks, and the `mreg`/`dag` unused checks;
  - the v8 overload range;
  - the assembler DAG class, Type 4/15 choice, COND rule, Type 4 range, DAG-only-with-Type 14 rule,
    DAG2 index and pre/post swap.

  All 21 were killed.

### v0.9 uncertainty and next check

- **Type 4/15 choice:** if `v9_words.tsv` or `asm21k_words_v9.tsv` shows asm21k picking Type 4 for a
  standalone `DM(<small>, Ia)`, the corpus or kernel check fails on that row. Then change the rule in
  `parse_dm` / `set_dm` and the echo4 word-15 pin.
- **`IF TRUE` on Types 3/4:** accepted, because COND = TRUE. On Types 14/15/17, which have no COND
  field, it is still rejected as before.
- **Type 4 immediate:** read as a signed value as written. `DM(I0, 0x3F)` is rejected rather than
  taken as a raw -1, and asm21k's behaviour for this case is unknown.
- **Next check:** when the g21k v9 tables land, rerun `assembler.corpus`, `assembler.reject` and
  `assembler.kernels`, then pin their counts.

## Earlier (v0.3 to v0.8) handoff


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
