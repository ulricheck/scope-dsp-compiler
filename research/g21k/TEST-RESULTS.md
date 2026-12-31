# g21k independent verification — test results (Task 4)

Evidence class **TEST**. Commit: see HANDOFF.md. Date 2026-12-26.
- Host: Ubuntu 24.04, Linux 6.8, x86_64. Containers: BUILD.md.
- Input: sergev/g21k @ `4a1ac30`.
- Deterministic: there are no random inputs, so no seed. The only nondeterministic byte range is the COFF timestamp, which is masked.

**Reproduce everything:**
`LAB_JOBS=4 research/g21k/build/run_all.sh <g21k clone> <out dir> <sharc-lab checkout> 590ac4f`.
It exits 0 only if all 8 committed tables regenerate byte-identically (result 2026-12-26: all 8 "same").

**What agreement means.** "Agree" means *consistent with ADI's historical assembler* (and, for `tr_check`, with our reading of the TR). It is **not** hardware truth. g21k output was not fed to any other lane.

## Inputs (original synthetic, `fixtures/`)

| File | Rows | Content |
|---|---|---|
| f01_moves.asm | 27 | NOP, IDLE, IDLE16; Type 5 ureg moves; Type 17 immediates (int, float); PX, TPERIOD/TCOUNT probes |
| f02_fmul.asm | 17 | `Fn=Fx*Fy` for every G1/review register triple, plus 3 conditional forms |
| f03_faddsub.asm | 27 | float ALU, including dual add/sub, FIX/FLOAT/TRUNC, RECIPS |
| f04_fixed.asm | 57 | fixed ALU; **all 16 mod2 spellings**, MRF/MRB, SAT/RND, MR transfers; shifter |
| f05_memory.asm | 30 | Types 1, 3, 4, 14, **15**, 16; MODIFY |
| f06_branch.asm | 29 | Types 8, 9 (incl. ELSE), 11, 12, 13, 24; labels and relocations |
| f07_conditions.asm | 32 | `IF cond R0=R1+R2` for all 32 condition codes |
| f08_multifunction.asm | 10 | Mult+ALU float and fixed, mult+dual add/sub, compute with parallel DM/PM |
| f09_gain.asm | 5 | **exactly** the 5 instructions of integration/kernels/GAIN.md |
| f10_misc.asm | 20 | stacks, BIT ops, BITREV, FPACK/FUNPACK, EMUIDLE, RFRAME |
| f11_decoder_negatives.asm | 13 | our reading of the lanes' `unsupported` words as other instructions |
| reject.tsv | 12 | negative cases: 9 must be rejected, 3 accepted controls or probes |

## Outputs (`fixtures/`)

- `asm21k_words.tsv` (`source line text word`): 268 rows. The word is the object word (section-relative).
- `asm21k_relocs.tsv`: 11 relocated rows (8 × `R_ADDR24`, 2 × `R_PCRLONG`, 1 CJUMP `R_ADDR24`).
- `asm21k_linked9000.tsv`: all 268 rows linked by `ld21k` at PM 0x9000 (`fixtures/lab9000.ach`).
- `a8_words.tsv` (84 rows), `a8_check.tsv`, `a8/` stub and `.ach`: see R9.
- `v8_words.tsv` (58 rows), `v8_check.tsv`, `asm21k_words_v8.tsv` (695), `asm21k_relocs_v8.tsv` (0), `asm21k_linked_v8.tsv` (695), `tr_check_v8.tsv`, `asm21k_reject_v8.tsv` (85); inputs `v8/*.asm`, `f15_v8.asm` and `reject_v8.tsv`: see R14. `assemble_fixtures.sh` also skips `*_v8.asm`.
- `v7_words.tsv` (47 rows), `v7_check.tsv`, `asm21k_words_v7.tsv` (176), `asm21k_relocs_v7.tsv` (29), `asm21k_linked_v7.tsv` (176), `tr_check_v7.tsv`, `asm21k_reject_v7.tsv` (56); inputs `v7/*.asm`, `f15_v7.asm` and `reject_v7.tsv`: see R13. `assemble_fixtures.sh` also skips `*_v7.asm`.
- `v6_words.tsv` (51 rows), `v6_check.tsv`, `asm21k_words_v6.tsv` (126), `asm21k_relocs_v6.tsv` (10), `asm21k_linked_v6.tsv` (126), `tr_check_v6.tsv`, `asm21k_reject_v6.tsv` (60); inputs `v6/*.asm`, `f14_v6.asm` and `reject_v6.tsv`: see R12. `assemble_fixtures.sh` also skips `*_v6.asm`.
- `v5_words.tsv` (29 rows), `v5_check.tsv`, `asm21k_words_v5.tsv` (76), `asm21k_relocs_v5.tsv` (17), `asm21k_linked_v5.tsv` (76), `tr_check_v5.tsv`, `asm21k_reject_v5.tsv` (45); inputs `v5/*.asm`, `f13_v5.asm` and `reject_v5.tsv`: see R11. `assemble_fixtures.sh` also skips `*_v5.asm`.
- `v4_words.tsv` (78 rows), `v4_check.tsv`, `asm21k_words_v4.tsv` (57), `tr_check_v4.tsv`, `asm21k_reject_v4.tsv` (66), `pcrel_probe.tsv` (19); inputs `v4/*.asm`, `f12_v4.asm`, `reject_v4.tsv` and `pcrel/pcrel_probe.asm`: see R10. `f12_v4.asm` is not part of the 268-row v1 corpus. `assemble_fixtures.sh` skips `*_v4.asm`.
- `v11_mode1_{status,words,relocs,symbols,linked,fields}.tsv` (33 sources, 33 words, 3 relocations); inputs `v11/*.s` and the G4 stub `reloc/link/`: see R19.
- `probe_ext_{status,words,relocs,symbols,linked,fields,departures}.tsv` (108 sources, 529 words, 50 relocations); inputs `probe_ext/*.s` (from `build/gen_probe_ext.py`) and the G4 stub `reloc/link/`: see R20.
- `asm21k_reject.tsv`, `tr_check.tsv`, `lane_compare.tsv`, `cc/kernels.{c,s}`, `cc/kernels_words.tsv`.

Extraction uses our own COFF reader (`build/coff21k.py`). `make_tsv.py` fails unless the following all match for every row:
1. the instruction lines of the `.asm`;
2. the object words;
3. g21k `cdump` "Section Data";
4. the listing's address, line and word (listing word for unrelocated rows only).

TEST: all 11 fixtures pass these checks.

## Results

### R1. Build routes agree

- Route 2 (`-m32`) vs route 3 (i386 Debian): objects (timestamp masked), word, relocation, reject and linked tables are byte-identical.
- Route 2 vs route 1 (native LP64, rewritten): objects byte-identical. The linker was not run on route 1.
- 11 objects compared, 0 differences.

### R2. Lane fixtures (`lane_compare.tsv`)

| Fixture (snapshot) | ok rows | agree | disagree | negative rows | of which g21k emits as another instruction | never emitted by g21k |
|---|---|---|---|---|---|---|
| decoder/cases.tsv (9feb29c) | 10 | **10** | 0 | 22 | 8 | 14 |
| integration/review_cases.tsv (9feb29c) | 3 | **3** | 0 | 5 | 4 | 1 |
| integration/kernels/gain.tsv (9feb29c), linked at 0x9000 | 5 | **5** (word and PM address) | 0 | — | — | — |
| decoder/cases_v2.tsv (main **590ac4f**) | 23 (4 mul_f32, 5 mul_ssfr, 5 dm_load, 5 dm_store, 4 jump) | **23** | 0 | 73 | 4 | 69 |

How the cases_v2 ok rows were compared:
- `build/lane_rows_asm.py` turned each row's fields into text, e.g. `R3 = DM(0x80000001, I0);` or `JUMP 0xffffff (DB);`.
- g21k assembled the text in a scratch directory.
- The g21k word was compared with the row's word.

This independently confirms three readings in the lanes:
- the mod2 (SSFR) opcode `0x79`;
- the Type 15 G/I/D/UREG layout, with D = 0 load and D = 1 store (root A-7);
- the Type 8 J bit and the 24-bit address field, including `0x800000` and `0xffffff`.

**Negative rows.**
- 16 lane negative rows (8 + 4 + 4, some words repeated across files) are words that g21k emits for a *different* documented instruction. Each is decoded in `lane_compare.tsv` with the fixture line. Examples: `013e00081259` = `F2 = F5 + F9`, `013c00130259` = `IF NOT BM F2 = F5 * F9`, `200000130259` = `F2 = F5*F9, R0 = DM(I0,M0), R0 = PM(I8,M8)`.
  - All 13 of our textual readings in f11 reproduced the lane's word exactly.
  - Not one of them is an unconditional form inside the lanes' supported set, so "unsupported" is consistent with g21k.
- No unsupported v2 word coincides with a g21k word for a supported form.
- The other negatives are never produced by g21k for any fixture. These are non-zero unspecified bits (D-004), undefined opcodes (`0x31`, multifunction `0x13`), CU = 11, and 64-bit overflow words. For example, `013e00030259` is ABS with a stray Ry; g21k writes `013e00030250`.
- **First differing word: none.** No lane word disagrees with g21k.

### R3. TR-derived cross-check (`tr_check.tsv`)

`build/tr_check.py` builds a word from the text using only TR tables. It uses no g21k source and no lane code.

| Verdict | Rows | Detail |
|---|---|---|
| agree | **260** | includes 11 relocated rows, checked on the linked word against label addresses resolved from the source; 3 Type 6 rows compared with DATAEX masked (TR defines it only for 12-bit operands; g21k sign-extends) |
| DISAGREE | **0** | |
| not-in-tr | 7 | TPERIOD and TCOUNT as ureg (f01:23-24); `(SSIR) (SUIR) (USIR) (UUIR)` (f04:34-37); EMUIDLE (f10:13) |
| uncovered | 1 | `R0 = R1 * R2` with no mod2: the TR states no default; g21k uses SSF (= f04:30) |

The two encoders are independent: ADI's from the 1990s and ours from the TR in 2026. Their agreement covers every instruction type 1–24 used by the lab, and all 32 condition codes.

### R4. Negative cases (`asm21k_reject.tsv`): 12/12 as expected

- **Rejected, consistent with the TR:**
  - (SSF) and (UUFR) on `Rm=` multifunction;
  - `F0 = MANT F1`;
  - multiplier X operand outside F3-F0;
  - R16;
  - unknown condition;
  - DM with an M8 modifier;
  - PM with I0/M0;
  - `F0 = SIN F1`.
- **Accepted, as expected:**
  - legal `Fa` destination F4;
  - `IF ECE` (alias of code 14);
  - **`JUMP (PC, 0x800000)` → `073e00800000`. This is a g21k defect:** +2²³ silently wraps to −2²³, with no range check.

### R5. Linking (`asm21k_linked9000.tsv`)

- `ld21k` resolved all 11 relocations. Example: `JUMP target` → `063e00009014` (target at 0x9014).
- DO loops became PC-relative. `DO end UNTIL LCE` at 0x9015 with end at 0x9018 gives RELADDR 3, which is TR A-60 Type 13 semantics.
- All 257 unrelocated words were unchanged by linking (checked by `link_tsv.py`).

### R6. 21020 mode (no `-adsp21060`)

- 10 of 11 fixtures assemble with words identical to `-adsp21060` mode.
- `f01` fails on `PX = R0` ("User Error").
- Warnings appear for IDLE16, TRUNC, (CI), ELSE, CJUMP/RFRAME, BM/NOT BM, FLUSH CACHE, EMUIDLE, FPACK/FUNPACK and TRUNC BY.
- The switch is therefore a diagnostics gate, not an encoder variant.

### R7. Compiler (secondary)

- `cc1` (GCC 2.3.3-based, "rel3.3.4 21k/SHARC 3.3.4") compiles `fixtures/cc/kernels.c`. The kernels are `fmul`, `madd` and a gain loop. Command: `cc1 -O2`; result: `fixtures/cc/kernels.s`.
- The output uses register-parameter, rtrts and DM-stack conventions, a hardware loop (`lcntr = r4, do _L$4-1 until lce`), a delayed return `jump (m14,i12) (DB)`, and a multifunction-style `r2=pass r4, r4=dm(1,i6)`.
- `madd` compiles to separate `f8=f4*f8; f0=f8+f12`: there is no fused multiply-add on this ISA.
- `a21000` assembles the output (32 words, `fixtures/cc/kernels_words.tsv`).
- Not tested: the runtime and C library are absent, and no execution has been checked.

### R8. Lab suite

`LAB_JOBS=4 bash scripts/test.sh` on lab/g21k was green on 2026-12-26 (all CTest tests passed, 3.2 s). After the fast-forward to main `0f0f78c` and the R9 work: 104/104 passed, 2 skipped by design (module.loader.upstream, module.encoder.sharc_dis). This lane adds no CTest.

### R9. A8 sharc-kc output through route 2 (coordinator follow-up, main `0f0f78c`)

**Input:** every `experimental/llvm-sharc/expected/*.s` at main `0f0f78c`. These are 11 files: 8 `kernels/*.ll` kernels plus 3 `graph_*` kernels, 84 instructions in total. A8's files were copied read-only into the run directory and not edited.

**Repro:** `research/g21k/build/assemble_a8.sh <route-2 build> experimental/llvm-sharc/expected <fresh out dir>`. It writes `a8_words.tsv` and `a8_check.tsv`, and exits non-zero on any failure or mismatch. Rerunning it reproduces both committed tables byte-for-byte.

**Wrapper.** Both files are original lab files in `fixtures/a8/`, documented here:
- `a8_ret_sync.asm` defines `.GLOBAL ret_sync` as one `NOP` in `seg_ret`.
- `a8_lab.ach` places `seg_ret` at PM 0x8192 and A8's `seg_sync` at PM 0x9000.
  - 0x8192 is A8's default `ret_sync` (research/llvm/MEMORY-MODEL.md; integration/kernels/GAIN.md).
  - The `.ach` uses `.PROCESSOR = ADSP21020` for the memory map only (R6).
- No input or output symbols are needed: A8 emits every slot as a numeric address. `ret_sync` is the only external, and A8 already declares it with `.EXTERN`.

**Pipeline and results**

| Step | Tool | Result |
|---|---|---|
| preprocess | `asm21k -pp K.s` → `K.cpp` | 11/11 complete output, **but asm21k aborts at exit (rc 134)**; see the defect below |
| check preprocessor | `a8_tsv.py` | 11/11: same line count, and every instruction line equals the `.s` line with its `/* */` comment removed |
| assemble | `a21000 -adsp21060 -l K.is` | **11/11 assembled, 0 failed**, 0 errors, 0 warnings |
| 21020 mode | `a21000 K.is` (no `-adsp21060`; this is what asm21k would pass on) | 11/11 assembled, no warnings, objects identical |
| three-way check | object = `cdump` = listing | 84/84 rows |
| relocations | object | exactly 1 per kernel: `R_ADDR24` on `JUMP ret_sync (DB)` |
| link | `ld21k -a a8_lab.ach K.obj a8_ret_sync.obj` | 11/11. JUMP → `063e04008192`; the 73 unrelocated words are unchanged by linking |

**A8 needs no source change** to assemble through asm21k.

**Two tool facts for the A8 lane:**
1. **`a21000` alone rejects C comments.** The assembler proper has only `!` comments. Minimal example: a file containing `/* x */` and then `NOP;` gives `%asm21000 - K.s, line 1: User Error … Badly Formed Instruction.` A8 output therefore has to go through asm21k's preprocessor (or another C preprocessor) first. This is how ADI intended the tool chain to be used, so it is not an A8 defect.
2. **g21k defect: asm21k double `fclose`.** `readline()` closes the input at EOF (`binutils/app/mp.c:734`), and `main` closes it again (`mp.c:341`). glibc 2.39 aborts with `free(): double free detected in tcache 2`. The output file is closed first (`mp.c:340`), so the `.cpp` is complete, and the check above verifies it. Consequences:
   - **every asm21k invocation fails on route 2**, and also on route 3, whose glibc check is the same;
   - asm21k itself never runs a21000;
   - asm21k has no option to pass `-adsp21060` (`mp.c:139-230`).

   `assemble_a8.sh` therefore runs `asm21k -pp` and accepts rc 134 only with that exact message and a non-empty output, then runs `a21000` itself. No g21k source was patched.

**Outputs:**
- `fixtures/a8_words.tsv`: 84 rows. Header `source line text word`, the same as `asm21k_words.tsv`. `line` is 1-based in the `.s` file, and `word` is the object word (JUMP address field 0, relocated).
- `fixtures/a8_check.tsv`: per row, the PM address, the linked word, the TR type, the TR meaning, the A8-intended meaning and two verdicts.

**Semantic check (`build/a8_tsv.py`).** Each linked word is decoded with field layouts written from the TR, not from g21k. The decoded meaning is compared with the meaning parsed from A8's source line, using sharc-kc's emit grammar (`src/codegen.cpp`). It is also compared with A8's own `expected/*.tsv` where one exists (attenuverter, gain_f32, gain_q31: 15 rows).
- **Result: 84/84 agree with the A8 meaning and 15/15 agree with A8's tsv columns. 0 semantic mismatches.**
- Four distinct lines also appear in `asm21k_words.tsv` (the GAIN rows). Their words are identical.

| A8 form | Rows | Word (example) | TR field reading | A8 intent | Verdict |
|---|---|---|---|---|---|
| `Rd = DM(0xA, I7)` / `DM(0xA, I7) = Rs` | 21 / 11 | `ae000000c100` / `af020000c104` | Type 15 (TR A-65/A-66): `101`, G=0 (DM, DAG1), I=7, **D=0 load / D=1 store**, UREG = Rn, data32 = A; address = I7 + A, I7 not updated | slot A + I7 (double buffer), K-3 L7 = 0 | = |
| `Rd = DM(0xA)` / `DM(0xA) = Rs` | 10 / 4 | `10000000c200` / `11010000c200` | **Type 14** (TR A-63): `000100`, G(41)=0 DM, **D(40)=0 load / 1 store**, UREG 39:32, absolute addr 31:0 | absolute state/param slot | = |
| `Rd = 0xHHHHHHHH` | 2 | `0f003f800000` | **Type 17** (TR A-69): `00001111`, UREG 39:32, data32 31:0. The register gets the 32-bit pattern, so `F0` = 1.0f, and `0x3F000000` = 0.5f | f32 constant as a bit pattern | = |
| `Fn = Fx * Fy` | 12 | `013e00130201` | Type 2 (TR A-32), cond 31 (TRUE); multiplier opcode `0011 0000` (TR B-62) | fmul | = |
| `Fn = Fx + Fy` / `Fx - Fy` | 8 / 2 | `013e00081201` | ALU `1000 0001` / `1000 0010` (TR Table B-1) | fadd / fsub (`x + (-1)` emitted as `x - 1`, exact in IEEE) | = |
| `Rn = Rx + Ry` | 1 | `013e00001210` | ALU `0000 0001`; wraps when ALUSAT=0 (K-1) | i32 add mod 2³² | = |
| `Rn = Rx * Ry (SSFR)` | 1 | `013e00179201` | `01yx f00r` = `0111 1001`: signed×signed, fractional, rounded. Rn gets bits 63:32 (TR B-52 Table B-4, B-54) | 1.31 rounded multiply | = |
| **`COMP(Fx, Fy)`** | 1 | `013e0008a020` | ALU `1000 1010`, **Rn field 0** (TR B-31). AZ = (Fx == Fy), AN = (Fx < Fy), AI = NaN input | flags for `fcmp ult Fx, Fy` | = |
| **`IF LT Fn = PASS Fx`** | 1 | `0102000a1120` | Type 2 **cond 37:33 = 1 = LT** (UM Table 3-4 p. 3-12); ALU **`1010 0001` (float PASS, TR B-34)**, not the fixed PASS `0010 0001` | select: true arm if Fx < Fy | = |
| `JUMP ret_sync (DB)` | 11 | `063e04008192` | **Type 8 direct, absolute** (`00000110`, TR A-45): B=0 jump, LA=0, cond 31 TRUE, **J(26)=1 delayed**, CI=0, addr 0x8192 after linking | exit with 2 delay slots | = |

**PASS/COMP detail (TR, with UM for LT):**
- After `COMP(F2, F0)` (AF=1, AV=0), LT is UM footnote 1 on p. 3-15. In the pdftotext extract the overbars of that footnote are lost. Under either placement, LT reduces to AN=1 here, because COMP never sets AN and AZ together (TR B-31). So `IF LT` tests F2 < F0 exactly.
- UM p. 2-17: "The ALU updates a flag at the end of the cycle in which the status is generated, and the new value is available on the next cycle." The `IF LT` immediately after `COMP` therefore sees COMP's flags.
- The earlier `F1 = F2 - F0` sets flags too, but COMP overwrites them.
- `fcmp ult` is true for NaN, while COMP+LT is false for NaN (AN is not set; AI is set). This differs only outside A8's numeric domain, which excludes NaN (research/llvm/IR-SUBSET.md §6). It is not a mismatch inside the stated domain.

**D-018 g21k divergences:**

| Divergence | Applies? |
|---|---|
| Silent default modifier on fixed multiplies | not triggered: the one fixed multiply has an explicit `(SSFR)` |
| Unknown names become external symbols | not triggered: the only symbol is the declared `.EXTERN ret_sync`, and `a8_tsv.py` fails if there is any other relocation. Latent risk: a misspelled register in future sharc-kc output would assemble silently as a symbol and only fail at link |
| No PC-relative range check | not applicable: A8's JUMP is Type 8 absolute (`0x06`), not PC-relative (`0x07`) |
| TPERIOD/TCOUNT, EMUIDLE, IR multiply modifiers, ECE alias | not used |

**A-1 dependence:** none of these forms differs between the 21060 and the 21065L (all are in TR Rev 2.0). The 0xC1xx–0xC3xx DM slots are A8's memory model, not an assembler question.

**Not checked:**
- execution;
- the cycle estimate;
- RND32, rounding and denormal behaviour (K-1/K-2);
- the I7 = wclk&1 convention (K-3/K-4).

These are A8 and machine-lane questions.

### R10. Contract v0.4 (D-022) through route 2 (main `9335a85`, 2026-12-27)

**Repro:** `research/g21k/build/assemble_v4.sh <route-2 build> <fresh out dir>`. This is also the last step of `run_all.sh`. It runs one `--network none` container, then host Python with `-I`, and compares all 6 tables byte for byte with `fixtures/`. TEST, 2026-12-27: all 6 were the same on a second run.

**1. The 8 V4 kernels, verbatim.**
- **Sources.** `fixtures/v4/<kernel>.asm`. Each file has 5 wrapper lines of ours (2 comments, `.SEGMENT /PM seg_sync;`, `.GLOBAL <kernel>;`, `.EXTERN ret_sync;`), then the V4-KERNELS.md listing unchanged, then `.ENDSEG;`. In the TSVs, `line` is the line in this file, so listing line n (label = line 1) is file line n + 5.
- **mf_mac3_sub.** V4-KERNELS.md gives no full listing for it, only "As mf_mac3, with line 7 replaced by `F2 = F0 * F4, F9 = F8 - F12;`". We read that as: replace the one line of the form `F2 = F0 * F4, F9 = F8 + F12;`, and use the label `mf_mac3_sub:`. Counting the label as line 1, line 7 is `F8 = F1 * F5;`; "line 7" fits only if instructions are counted without the label. The replacement text itself is unambiguous.
- **Pipeline.** As R9: `asm21k -pp` (rc 134 double free tolerated, line-for-line check), then `a21000 -adsp21060 -l`, `cdump`, and `ld21k -a fixtures/a8/a8_lab.ach K.obj a8_ret_sync.obj`.
- **Result.** **8/8 assembled and linked, 0 errors, 0 warnings.** Each kernel starts at PM 0x9000, and `ret_sync` is the NOP at 0x8192.
- **Relocations.** These are exactly the JUMP rows, all `R_ADDR24`. The object holds the section-relative target for local labels and 0 for `ret_sync`. The linked word holds the absolute address, e.g. `IF LE JUMP clip_hi_keep;` → `060400009005`.
- **Unrelocated words** are unchanged by linking.

| kernel | words | kernel | words |
|---|---|---|---|
| mf_mac3 | 11 | clip_hi | 9 |
| mf_mac3_sub | 11 | clip_lo_gain | 11 |
| midside | 6 | repeat_gain | 11 |
| ms_gain | 9 | phase_wrap | 10 |

Total: 78 words.

**TR meaning check (`v4_check.tsv`, `build/v4_tsv.py`).**
- Each linked word is decoded with TR field layouts written in this lane: A-46 Type 8 (B, A, COND, J, CI must be as stated), A-32 Type 2, B-1 ALU, B-62, B-98 dual add/sub, B-101/B-103 Table B-9/B-10 (011000/011001) and B-104 (1 11 FS FM FA).
- The multifunction operand registers are reconstructed from the 2-bit selectors with the Table B-9 banks (Fxm = sel, Fym = 4 + sel, Fxa = 8 + sel, Fya = 12 + sel).
- The decoded meaning is compared with the meaning parsed from the listing text, with labels resolved from the source.
- **Result: 78/78 agree, 0 mismatches. No listing line was rejected, and no encoding differs from TR A-45..A-47 or B-94..B-104.** Examples:
  - `F2 = F0 * F4, F9 = F8 + F12;` → `013e00582900` (opcode 011000, FM 2, FA 9, selectors 0/0/0/0).
  - `F2 = F0 + F1, F3 = F0 - F1;` → `013e000f3201`.
  - `F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12;` → `013e00731200`.
  - `IF GE JUMP clip_lo_gain_done (DB);` → `062204009007` (COND 17, J = 1).
  - `IF NE JUMP repeat_gain_loop (DB);` → `062004009004` (backward).

**2. Corpus `f12_v4.asm` → `asm21k_words_v4.tsv` (57 rows, 0 relocations), `tr_check_v4.tsv`: 57/57 agree.**

| Group | Rows |
|---|---|
| `IF c JUMP <addr>` for EQ NE LT GE LE GT TRUE, nondelayed and delayed, at the 24-bit edges (0x000000, 0x800000, 0xFFFFFF) and ordinary addresses; plus plain `JUMP` | 16 |
| `Fm = Fxm * Fym, Fa = Fxa ± Fya`. For each of + and −, every bank index occurs in every operand position, with destinations F0–F15 | 16 |
| `Fa = Fx + Fy, Fs = Fx - Fy`, including registers above 7, Fx = Fy, and destinations equal to sources | 10 |
| `Fm = .., Fa = .., Fs = ..` with all bank indices | 8 |
| Conditional multifunction (NE EQ LT GE LE GT on all three forms) | 7 |

All 57 rows pass the object = cdump = listing check (make_tsv.py) and are unchanged by linking at 0x9000.

**3. Negative and out-of-contract forms (`reject_v4.tsv` → `asm21k_reject_v4.tsv`): 66 rows, 48 accepted, 18 rejected.**
- `expect` is our TR reading: accept, reject or undefined.
- Every accepted row also carries the word that `tr_check.py` builds from the TR. All rows that tr_check covers agree with it.

| Result | Rows |
|---|---|
| TR form accepted, as expected | 37. CALL (DB/cond), JUMP (LA)/(CI)/(DB,LA)/(DB,CI), PC-relative jump/call, Type 9 indirect, conditions AV AC MV MS SV SZ FLAG0_IN TF BM NOT AV/AC/LCE and FOREVER, fixed multifunction (SSFR add/sub/average, MRF±, 3-part, dual add/sub), float FLOAT-BY, `R8 = FIX .. BY`, ABS, MIN, MAX, and multifunction with a move (Type 3) |
| TR-invalid form rejected, as expected | 17. `CALL (LA)`, `IF LCE JUMP`, fixed `Rm=` without (SSFR), FLOAT without BY, float/fixed mixes, each of the 4 operand banks violated, dual add/sub operands that differ between + and −, reversed order, and Type 1 with IF |
| **Differs from our TR reading** | **3** (below) |
| TR gives no rule | 9. Coincident destinations and float average, all accepted. **Only ra = rs draws a warning:** "Destination register in dual add/subtract is the same." rn = ra and rn = rs are silent |

The 3 differences, as g21k observations rather than lab defects:
- `CALL 0x9000 (CI);` is accepted as `06be01009000`, with CI bit 24 set on a call. TR A-45 lists only (DB) for CALL and says "For calls, A and CI are ignored". g21k rejects (LA) on CALL but not (CI).
- `JUMP 0x9000 (LA, CI);` is accepted as `067e01009000`. The TR syntax lists (DB, LA) and (DB, CI) but not (LA, CI).
- `F0 = F3 * F7, F8 = FIX F11 BY R15;`, spelled as in TR Table B-10 ("Fa = FIX F11-8 by R15-12"), is **rejected**: "Illegal register operands in FIX instruction." The `R8 = FIX F11 BY R15` spelling is accepted as `013e005b08ff` (opcode 011011). FIX gives a fixed-point result, so this is a TR text slip, not a g21k error.
- Related: `F8 = (F11 + F15)/2` in multifunction is accepted with opcode **011100**. That row is **absent from TR Table B-10**, checked on the rendered page B-103. It is outside v0.4 anyway.

**4. PC-relative probe (`pcrel_probe.tsv`): 19 rows.**
- 15 label rows match "RELADDR = target − address of the jump itself", and 0 match "− (address + 1)".
- 3 numeric or backward-difference rows encode the constant.
- 1 forward label difference is wrong: a new silent g21k defect.
- Details and source references: REPORT.md, "Contract v0.5 research".

**Not checked:** execution and step counts (machine and oracle lanes), and route 3 for the v0.4 tables. Route 3 was byte-identical for every earlier table.

### R11. Contract v0.5 (D-023) through route 2 (main `d2e7644`, 2026-12-27)

**Repro:** `research/g21k/build/assemble_v5.sh <route-2 build> <fresh out dir>` (also the last step of `run_all.sh`). One `--network none` container, then host Python with `-I`. All 7 tables are compared byte for byte with `fixtures/`. TEST, 2026-12-27: all 7 "same" on a second run.

**1. The 3 V5 kernels, verbatim** (`fixtures/v5/<kernel>.asm`, same 5 wrapper lines as R10, so `line` = listing line + 5).
- Pipeline as R10: `asm21k -pp` (rc 134 tolerated), `a21000 -adsp21060 -l`, `cdump`, `ld21k -a fixtures/a8/a8_lab.ach K.obj a8_ret_sync.obj`. Entry 0x9000, `ret_sync` the NOP at 0x8192.
- **3/3 assembled and linked, 0 rejected lines, 0 errors, 0 warnings. 29 words:** clip_hi_pc 9, repeat_gain_pc 11, mf_overlap 9.
- **Relocations** are exactly the 4 `JUMP (PC, lbl)` rows, all `R_PCRLONG` (6). The object field holds the section-relative target (0 for `ret_sync`); `ld21k` writes target − own address.
- **TR meaning check (`v5_check.tsv`, `build/v5_tsv.py`): 29/29 agree.** The decoder adds TR A-47 Type 8 PC-relative (00111, B = A = CI = 0) and reports target = P + sext24(RELADDR) with P = the jump's own address (DOMAIN_V5 §1). The listing meaning resolves the label. Rows:
  - `IF LE JUMP (PC, clip_hi_pc_keep);` at 0x9003 → `070400000002` (+2 → 0x9005, COND 2, J = 0).
  - `JUMP (PC, ret_sync) (DB);` → `073e04fff18c` (−3700, from 0x9006) in clip_hi_pc and mf_overlap; `073e04fff18a` (−3702, from 0x9008) in repeat_gain_pc.
  - `IF NE JUMP (PC, repeat_gain_pc_loop) (DB);` at 0x9005 → `072004ffffff` (−1 → 0x9004).
  - `F8 = F0 * F4, F8 = F8 + F12;` → `013e00588800` (011000, FM = FA = 8).
  - `F9 = F0 * F4, F10 = F8 + F12, F9 = F8 - F12;` → `013e00799a00` (1 11, FS = FM = 9, FA = 10).
- **Coincident destinations:** a21000 gives **no warning** for either mf_overlap line (rn = ra, rn = rs). `v5_check.tsv` has an `asm_warnings` column; it is `-` on all 29 rows.

**2. Corpus `f13_v5.asm` → `asm21k_words_v5.tsv` (76 rows, object words), `asm21k_relocs_v5.tsv` (17), `asm21k_linked_v5.tsv` (76, linked at 0x9000 with `lab9000.ach`), `tr_check_v5.tsv`: 76/76 agree, 0 warnings.**

| Group | Rows |
|---|---|
| `IF c JUMP (PC, n)` numeric: EQ NE LT GE LE GT TRUE and plain JUMP, nondelayed and delayed; n = 0, ±1, ±2, ±4096, ±0x123456, ±0x400000, 32, −33, 0x7FFFFE, −0x7FFFFF, and the extremes 0x7FFFFF / 8388607 and −0x800000 / −8388608 (both accepted, `…7fffff` / `…800000`) | 28 |
| `(PC, lbl)`: forward and backward, every condition, delayed and nondelayed; displacements 0 (self), +1, +2, −2, −4, −6 … +0x25 / −0x2d, linked at known addresses | 17 |
| `Fm = Fxm * Fym, Fm = Fxa ± Fya` (rn = ra), 12 register sets including rn = an operand, plus IF NE / IF LT | 14 |
| `Fm = .., Fm = Fxa + Fya, Fs = ..` (rn = ra), incl. IF EQ | 6 |
| `Fm = .., Fa = .., Fm = Fxa − Fya` (rn = rs), incl. IF GE | 6 |
| NOP padding / label anchors | 5 |

- `asm21k_words_v5.tsv` holds the **object** word, as `asm21k_words.tsv` does. For the 17 label rows that is the section-relative target, not the displacement. Use `asm21k_linked_v5.tsv` for the final words.
- `tr_check.py` now builds `(PC, lbl)` as lbl − own address (DOMAIN_V5 §1), parses modifier lists like `(DB, LA)`, and covers Types 9/10 PC-relative (TR A-48..A-54, RELADDR 32:27). The v1 `tr_check.tsv` and all R10 tables regenerate unchanged, except `asm21k_reject_v4.tsv`: its 3 rows `JUMP 0x9000 (DB, LA)`, `(DB, CI)` and `(LA, CI)` go from `uncovered` to `agree` (same g21k words).

**3. Negative and out-of-contract forms (`reject_v5.tsv` → `asm21k_reject_v5.tsv`, same columns as v4): 45 rows, 42 accepted (8 with a warning), 3 rejected.**

| Result | Rows |
|---|---|
| ra = rs (`undefined`): 3-part float incl. rn = ra = rs and conditional, float and fixed dual add/sub, fixed SSFR 3-part | 8, **all accepted with the warning** "Destination register in dual add/subtract is the same."; words agree with the TR builder |
| Type 9 PC-relative (`, compute` and `, ELSE compute`, DB/LA/CI, CALL, ±31/−32 edges, multifunction compute) | 8 accepted as expected, TR agree |
| Type 10 PC-relative (ELSE DM read, write, compute + DM read) | 3 accepted as expected, TR agree |
| `CALL (PC, n)` (DB, cond, 24-bit extremes) | 5 accepted as expected, TR agree |
| `JUMP (PC, n)` (LA), (CI), (DB, LA), (DB, CI), cond | 6 accepted as expected, TR agree |
| Rejected as expected | 3: Type 10 with (DB); `CALL (PC, 5) (LA)`; `CALL (PC, 5) (DB, LA)` |
| **Differs from our TR reading (accepted)** | **11**, below |
| TR A-53 example `IF NE JUMP(PC, 0x20), ELSE …` (`undefined`) | accepted as `ea21030daca3`: RELADDR field 100000 = **−32**, not +32 |

The 11 differences (g21k observations, OBS/TEST):
- **6-bit RELADDR is not range-checked for numeric operands; it wraps silently:** `(PC, 32)` → field −32 (`090102001012`), `(PC, −33)` → +31 (`0900fa001012`), Type 10 `(PC, 40)` → −24 (`e00140000000`). This corrects REPORT.md finding 7: the "out of range" error exists only for label operands. The TR's own Type 10 example uses 0x20, which does not fit its 6-bit two's-complement field.
- **24-bit RELADDR, no range check (extends R4):** `0x800000` → `073e00800000` (= −2²³), `−0x800001` → `…7fffff` (+2²³−1), `0xFFFFFF` → `…ffffff` (−1), `0x1000000` → `…000000` (truncated to 0).
- `JUMP (PC, 3), ELSE F0 = F1 + F2;` with no condition is accepted (`093e1a081012`: COND TRUE, E = 1). TR A-48: "a condition must be specified if an ELSE compute clause is specified."
- `CALL (PC, 5) (CI)` accepted with CI set (`07be01000005`), as for absolute CALL in R10.
- `JUMP (PC, 5) (LA, CI)` → `077e01000005` and `(DB, LA, CI)` → `077e05000005`: combinations the TR syntax does not list.

**Not checked:** execution and step counts (machine and oracle lanes), route 3 for the v0.5 tables, and whether hardware adds RELADDR to the jump's own address (HV-pcrel; this lane shows only the assembler convention).

### R12. Contract v0.6 (D-024) through route 2 (main `6f1a2a5`, 2026-12-27)

**Repro:** `research/g21k/build/assemble_v6.sh <route-2 build> <fresh out dir>` (also the last step of `run_all.sh`). The pipeline and the 7 byte-for-byte table comparisons are the same as R11. TEST, 2026-12-27: a second run reports all 7 tables "same" (exit 0).

**1. The 4 V6 kernels, verbatim** (`fixtures/v6/<kernel>.asm`, same 5 wrapper lines, so `line` = listing line + 5).
- **4/4 assembled and linked, 0 errors, 0 warnings. 51 words:** call_gain 9, nest_db 17, loop6 11, cond_call 14. Entry 0x9000, `ret_sync` 0x8192.
- **Relocations:** `CALL call_gain_mul` R_ADDR24. Every Type 8 `(PC, lbl)` (CALL and JUMP) is R_PCRLONG. Type 9 label rows have **no** relocation: the assembler resolves them (REPORT v0.5 finding 4).
- **Listing vs object:** for Type 9 label rows the listing prints RELADDR (32:27) = 0, and the object holds the resolved field. `make_tsv.short_pcrel_pending` accepts exactly this difference. The v1, v4 and v5 tables regenerate unchanged with the relaxed check.
- **TR meaning check (`v6_check.tsv`, `build/v6_tsv.py`): 51/51 agree.** The decoder adds Type 8 CALL (B = 1, direct and PC-relative), Type 9 PC-relative (target P + sext6) and Type 11 RTS with compute and ELSE. It requires A = CI = LR = 0 and the blank bits = 0.

**2. Corpus `f14_v6.asm` → `asm21k_words_v6.tsv` (126 object words), `asm21k_relocs_v6.tsv` (10), `asm21k_linked_v6.tsv` (126, linked at 0x9000), `tr_check_v6.tsv`: 126/126 agree, 0 warnings.**

| Group | Rows |
|---|---|
| `CALL <addr>` numeric, every v0.3 condition and IF TRUE, nondelayed and delayed (0, 0x8192, 0x9000…, 0xFFFFFF) | 15 |
| `CALL lbl` (R_ADDR24), forward and backward, (DB) | 4 |
| `CALL (PC, n)` numeric, every condition, (DB); 0, ±1…±3, ±4096, 0x7FFFFF, −0x800000, 0x123456, 32, −33 (Type 8) | 16 |
| `CALL (PC, lbl)` Type 8, forward and backward, (DB) | 6 |
| Type 9 `JUMP/CALL (PC, n), compute` (TRUE), delayed and nondelayed, 0, ±1, ±2, 31, −32 …; F mul/add/sub/PASS/COMP, R add, mul + add/sub, dual add/sub | 22 |
| Type 9 `IF c JUMP/CALL (PC, n), ELSE compute`, EQ NE LT GE LE GT, delayed and nondelayed, 31 / −32 edges | 20 |
| Type 9 with label targets (6 TRUE, 4 ELSE), backward and forward | 10 |
| Type 11 `RTS`, `RTS (DB)`, every condition | 9 |
| `RTS[ (DB)], compute` | 9 |
| `IF c RTS[ (DB)], ELSE compute` | 9 |
| NOP anchors | 6 |

`tr_check.py` now covers Type 11 with compute or ELSE (E bit 25) and modifier lists such as `(DB, LR)`. The Type 9 indirect builder no longer sets E for a compute without ELSE (`JUMP (M8, I12), F0 = F1 + F2;` → `083f00081012`, E = 0); it was a checker gap. No committed v1–v5 table changes.

**3. Negatives (`reject_v6.tsv` → `asm21k_reject_v6.tsv`, v4/v5 columns): 60 rows, 49 accepted (0 warnings), 11 rejected.** Results: 28 accepted as expected (all TR agree), 8 rejected as expected, 3 `undefined` rejected (NOP as compute: syntax error), and **21 accepted although our TR reading rejects them**:
- 10 out-of-range 6-bit offsets: they wrap modulo 64 and stay Type 9 (32 → −32, −33 → +31, 0x20 → −32, 63 → −1, 64 → 0, 100 → −28);
- 5 ELSE without a condition (JUMP, CALL, CALL (DB), RTS, RTS (DB)): COND = TRUE, E = 1;
- 2 `IF TRUE … , ELSE …`, with the same words as without IF TRUE;
- `RTI (LR)` → `0b3e01000000`;
- Type 9 `CALL (PC, 2) (LA)` → `09fe10081012` and `(CI)` → `09be11081012`;
- Type 8 direct `CALL 0x9000 (CI)` → `06be01009000`.

Rejected as expected: `CALL 0x9000 (LA)` and `(DB, LA)` ("The loop abort modifier is illegal on call instructions"), `JUMP (M0, I0)`, a DM access in CALL or RTS compute (syntax error), multifunction operands outside Table B-9, and `RTS (DB) (DB)`.

**4. Offline CTests** (`research/g21k/CMakeLists.txt`, `tests/check_v6.py`, no g21k needed): `research.g21k.v6.{kernels,corpus,reject,fields}`.
- `kernels` checks the verbatim listing against V6-KERNELS.md and re-decodes the words.
- `corpus` re-runs the TR builder.
- `reject` checks row order and TR words.
- `fields` asserts the Type 9/11 bit positions and the wrap behaviour.

TEST: 4/4 pass, using a scratch CMake project that adds the directory. They are not yet registered in the lab build, because the root component list is coordinator-owned (HANDOFF). Mutation check: changing loop6's RELADDR in `v6_words.tsv` makes `kernels` fail with the row named.

**Not checked:** execution, return addresses, PC-stack depth and HV-par (machine/oracle lanes, hardware), and route 3 for the v0.6 tables.

### R13. Contract v0.7 (D-025) through route 2 (main `d59c444`, 2026-12-27)

**Repro:** `research/g21k/build/assemble_v7.sh <route-2 build> <fresh out dir>` (also the last step of `run_all.sh`). Same pipeline as R12, except the negatives: each text is followed by `neg_end: NOP;`, assembled with a 20 s timeout and, if it assembles, linked with `lab9000.ach` (P = 0x9000, `neg_end` = 0x9001), so label rows show the linked word (`build/v7_reject.py`). TEST, 2026-12-27: a second run reports all 7 tables "same" (exit 0).

**1. The 4 V7 kernels, verbatim** (`fixtures/v7/<kernel>.asm`, same 5 wrapper lines).
- **4/4 assembled and linked, 0 errors, 0 warnings. 47 words:** pow_loop 9, two_step 10, nest_acc 15, mf_loop 13.
- **Relocations:** the 4 label-end DO rows and the 4 `JUMP (PC, ret_sync)` rows, all R_PCRLONG. `DO (PC, 3)` has none.
- **TR meaning check (`v7_check.tsv`, `build/v7_tsv.py`): 47/47 agree.** The decoder adds Type 12 immediate and ureg (UREG must be R0–R15, bits 31:24 = 0), loop end = P + sext24(RELADDR).

**2. Corpus `f15_v7.asm` → `asm21k_words_v7.tsv` (176 object words), `asm21k_relocs_v7.tsv` (29), `asm21k_linked_v7.tsv` (176), `tr_check_v7.tsv`: 176/176 agree, 0 warnings.**

| Group | Rows |
|---|---|
| `LCNTR = n, DO (PC, m)`: n ∈ {1, 2, 3, 0x7FFF, 0xFFFF} × m ∈ {1, 2, 3, 0x1000, 0x7FFFFF, −1, −2, −0x800000}, plus 2 others | 42 |
| `LCNTR = Rk, DO (PC, k+1)` for k = 0…15, plus R0/R7/R15/R12 with 0x7FFFFF, −1, −0x800000, 16 | 20 |
| `LCNTR = n, DO lbl` (R_PCRLONG): counts 1, 2, 3 at +1, +2, +3, 0x7FFF at +1, 0xFFFF at +2, backward −1 and −127, far forward +46, `(PC, lbl)` +2 | 9 |
| `LCNTR = Rk, DO lbl` for k = 0…15 (+1/+2/+3), plus backward −2, −128, far +45, `(PC, lbl)` −10 | 20 |
| NOP body/padding | 85 |

`tr_check.py` now builds Type 12 with a UREG count (000 01101, UREG 39:32), `(PC, n)`, `(PC, lbl)` and absolute numeric ends (converted to end − P per TR A-59), with DATA and RELADDR range checks, and marks UNTIL other than LCE, and R16-style names, as not-in-tr. The v1, v5 and v6 `tr_check` tables regenerate byte-identically.

**3. Negatives (`reject_v7.tsv` → `asm21k_reject_v7.tsv`): 56 rows, 44 accepted (0 warnings), 11 rejected, 1 hang.** 30 accepted as expected (28 TR agree, 2 DISAGREE: the absolute numeric end is not converted, `DO 0x9005` → `0c0005009005`, `DO 0x8FFF` → `0d0400008fff`); 11 rejected as expected; `fmax` (undefined label) assembles but does not link, as expected; `DO (PC, 2) UNTIL LCE` (Type 13 with TERM LCE, `undefined`) accepted as `0e1e00000002`; **12 accepted although our TR reading rejects them**:
- `UNTIL NOT LCE` (immediate and ureg) → same word as UNTIL LCE;
- counts −1, 0xFFFFFFFF → DATA 0xFFFF; −32768 → 0x8000;
- `LCNTR = TPERIOD` → UREG 0xDE; `LCNTR = R16` → immediate count 0 (symbol);
- 5 out-of-range 24-bit `(PC, n)`: wrap modulo 2^24.
- **Hang:** `LCNTR = 5, DO (PC, 2);` makes a21000 repeat its syntax error without end; the runner kills it after 20 s.

**4. Offline CTests** (`tests/check_v7.py`, registered by `research/g21k/CMakeLists.txt`, now part of the root build): `research.g21k.v7.{kernels,corpus,reject,fields}`.
- `kernels`: verbatim listing vs V7-KERNELS.md, re-decode, 5 DO rows.
- `corpus`: TR builder on every linked word; label-end DO rows (only) carry R_PCRLONG; coverage of counts, offsets and R0–R15.
- `reject`: row order, TR words, the 2 known disagreements pinned.
- `fields`: 15 assertions on Type 12 bit positions, UREG codes, lbl − P, wrap and the silent acceptances.

TEST: 4/4 pass inside `scripts/test.sh` (232/232); mutation check: changing nest_acc's inner DO RELADDR in `v7_words.tsv` makes `kernels` fail with the row named.

**Not checked:** execution, loop sequencing, CURLCNTR timing, nesting limits (machine/oracle lanes, hardware), and route 3 for the v0.7 tables.

### R14. Contract v0.8 (D-027) through route 2 (main `cc84bde`, 2026-12-27)

**Repro:** `research/g21k/build/assemble_v8.sh <route-2 build> <fresh out dir>` (also the last step of `run_all.sh`). Same pipeline as R13 (`v7_tsv.main` checks, run with `build/v8_tsv.py`'s decoder; negatives through `build/v7_reject.py`, which now also accepts the masked Type 6 TR words). TEST, 2026-12-27: a second run reports all 7 tables "same" (exit 0); the v4, v5, v6 and v7 scripts also still report all tables "same", and the v1 `tr_check.tsv` regenerates byte-identically with the edited `tr_check.py`.

**1. The 4 V8 kernels, verbatim** (`fixtures/v8/<kernel>.asm`, same 5 wrapper lines, `line` = listing line + 5).
- **4/4 assembled and linked, 0 errors, 0 warnings, no listing line needed a change. 58 words:** cvt_gain 11, clamp_i 16, carry64 14, rect_lim 17 (= the "Steps" of V8-KERNELS.md).
- `R2 = 0xFFFFFFE1;` → `0f02ffffffe1` (the same word as `R2 = -31;`); `F3 = -F2;` → `013e000a2320`.
- **TR meaning check (`v8_check.tsv`): 58/58 agree.** Relocations: only the 4 `JUMP (PC, ret_sync)` rows (R_PCRLONG).

**2. Corpus `f15_v8.asm` → `asm21k_words_v8.tsv` / `asm21k_linked_v8.tsv` (695 rows, 0 relocations, `asm21k_relocs_v8.tsv` header only), `tr_check_v8.tsv`: 695/695 agree, 0 warnings.**

| Group | Rows |
|---|---|
| 22 v0.8 ops × 16 rows (Rn = k, Rx = k+5, Ry = k+11 mod 16: R0–R15 in every used field) | 352 |
| 22 ops × `IF EQ/NE/LT/GE/LE/GT/TRUE` | 154 |
| 22 ops with Rn = Rx = Ry = R15 | 22 |
| fixed/float pairs: `COMP(F..)`, `F = PASS F`, `MIN`/`MAX` R and F, 2 each | 12 |
| Type 9/11 per op: `IF c JUMP (PC, n), ELSE op`; `IF c JUMP (PC, n) (DB), op`; `JUMP (PC, n) (DB), op`; `IF c CALL (PC, n), ELSE op`; `IF c RTS, ELSE op`; `IF c RTS (DB), op`; `RTS, op` (n ∈ {1, −1, 31, −32, 5, −7}) | 154 |
| final NOP | 1 |

**3. Negatives (`reject_v8.tsv` → `asm21k_reject_v8.tsv`): 85 rows, 51 accepted (0 warnings), 33 rejected, 1 hang.**
- 48 accepted as expected, every word = the TR word: the 18 excluded Table B-1/B-2 neighbours (`Rn = -Rx`, `ABS Rx`, `Rx ± 1`, `Rx + CI`, `Rx + CI - 1`, `(Rx + Ry)/2`, float CLIP, RND, SCALB, MANT, LOGB, RECIPS, RSQRTS, COPYSIGN, `ABS (Fx ± Fy)`, `(Fx + Fy)/2`), 16 shifter forms (14 Type 2 + 2 Type 6, DATAEX masked), and 14 spellings (lower case, no spaces, `MIN (`, `COMP (`, `- F2`, `CI -1`, `R1 -R2`, explicit `IF TRUE`, `R2 = -31`).
- 33 rejected as expected: mixed F/R prefixes in PASS, MIN, unary minus, ABS, COMP and CLIP (10); wrong FIX/FLOAT operand kinds, incl. an F scale (6); float AND, NOT, add with carry, subtract with borrow (4); and 13 others: `R16` (2), immediate FIX scale and CLIP operand, `IF NOT EQ`, `NAND`, three-operand MIN, `Rx + CI + Ry`, `CI + Rx + Ry`, `Rx + Ry + CI - 1`, `Rx - Ry - 1`, `ABS F1 BY R2`, and SUB with borrow paired with an ALU add.
- **3 accepted although the TR excludes them** (match `DIFFERS`, tr_verdict not-in-tr): `JUMP (PC, 3), ELSE …` and `RTS, ELSE …` (ELSE without a condition, TR A-48/A-55; as v0.6), and `IF NE JUMP (PC, 32), ELSE …` (6-bit RELADDR wraps to −32).
- **Hang:** `R3 = R1 - R2 + CI;` (no `- 1`) makes a21000 repeat its syntax error without end; killed after 20 s.

**4. Offline CTests** (`tests/check_v8.py`): `research.g21k.v8.{kernels,corpus,reject,fields}`.
- `kernels`: verbatim listings, step counts, line = listing line + 5, re-decode.
- `corpus`: TR builder on all 695 words; coverage R0–R15 per used field, 7 conditions and 7 branch forms per op, fixed/float pairs.
- `reject`: row order, TR words, the 3 known acceptances and the hang pinned.
- `fields`: the TR-only decode (`tr_check.alu_decode` from `TABLE_B1_B2`) of all 695 corpus words and 29 accepted Type 2 ALU negatives equals their text; 13 bit-position assertions (CU, OPCODE, RN/RX/RY, unused fields 0, COND for 7 conditions, E/J bits, Type 9/11 compute = Type 2 compute, min_f32/max_f32 = 0xE1/0xE2).

TEST: 4/4 pass inside `scripts/test.sh` (273/273, 3 skipped by design); mutation checks on a scratch copy: flipping rect_lim's MIN opcode to MAX in `v8_words.tsv` fails `kernels` with the row named; setting RY = 1 in a corpus `NOT` word fails `fields` ("unused Ry field") and `corpus`.

**Not checked:** execution, flags, rounding (HV-float40, HV-fixtie, HV-cvtaf, HV-sub), and route 3 for the v0.8 tables.

### R15. Contract v0.9 (D-029) through route 2 (main `e6f28f0`, 2026-12-27)

**Repro:** `research/g21k/build/assemble_v9.sh <route-2 build> <fresh out dir>` (also the last step of `run_all.sh`). Same pipeline as R14 (`v7_tsv.main` checks, run with `build/v9_tsv.py`'s decoder; negatives through `build/v9_reject.py` = `v7_reject.py` with the TR same-DAG rule; `tr_check.py --same-dag` for the corpus). The corpus `fixtures/f16_v9.asm` is the output of `build/gen_v9_corpus.py`; the script and the `corpus` test both regenerate and compare it. TEST, 2026-12-27: a second run reports all 7 tables "same" (exit 0). The v4…v8 scripts still report all their tables "same", and the v1 `tr_check.tsv` regenerates byte-identically with the edited `tr_check.py`.

**1. The 3 V9 kernels, verbatim** (`fixtures/v9/<kernel>.asm`, same 5 wrapper lines, `line` = listing line + 5).
- **3/3 assembled and linked, 0 errors, 0 warnings, no listing line needed a change. 58 words:** delay4 13, fir4 19, echo4 26. Entry 0x9000, `ret_sync` 0x8192. Relocations: the 3 `JUMP (PC, ret_sync)` rows and the fir4 `DO fir4_end` row (all R_PCRLONG; DO links to `0c0004000004`).
- **TR meaning check (`v9_check.tsv`): 58/58 agree.**
- **OBS: `R4 = DM(2, I5);` assembles as Type 15, `aa0400000002`** (dm_load, DATA = 2), not as Type 4.
- Other kernel words: `R1 = DM(M1, I0);` `407e00800000` (Type 3 U = 0), `DM(I0, M0) = R0;` `503e80000000` (U = 1, D = 1), `R2 = DM(I1, 1);` `627e09000000` (Type 4 U = 1), `B0 = 0xC220;` `0f400000c220`, `M3 = 0xFFFFFFFF;` `0f23ffffffff`, `I0 = DM(0xC210);` `10100000c210`, `DM(0xC210) = I0;` `11100000c210`, `DM(0xC214) = L4;` `11340000c214`.

**2. Corpus `f16_v9.asm` → `asm21k_words_v9.tsv` / `asm21k_linked_v9.tsv` (800 rows, 0 relocations, `asm21k_relocs_v9.tsv` header only), `tr_check_v9.tsv`: 800/800 agree, 0 warnings.**

| Section | Content | Rows |
|---|---|---|
| T3 | 4 forms (load/store × post/pre) with R0–R15, plus the full 8 × 8 I × M grid in every form | 320 |
| T4post | load and store for every d in −32…31 (R0–R15, I0–I7), plus `0x1F`, `-0x20`, `0x0`, an F spelling | 132 |
| T4pre | `IF TRUE Rn = DM(d, Ia)` / `IF TRUE DM(d, Ia) = Rn` for every d in −32…31 | 128 |
| T15 | `DM(n, Ia)` load/store, n inside 6 bits (−32, −1, 0, 1, 2, 31, 0x1F) and outside (32, −33, 63, 64, 0xC100, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, −0x80000000), plus R0–R15 at 0xC100 | 48 |
| T17 | every I/M/L/B 0–7 = value, plus 9 edge values into M3 | 41 |
| T14 | every I/M/L/B 0–7, load and store, 8 addresses | 64 |
| neighbours | DAG2/PM (Types 3, 4, 15, 14, 17, Type 1 pair), 6 conditions × 4 forms, MODIFY (Types 7/19), compute plus move, other ureg classes | 67 |

The 733 in-contract rows classify from their bits (DOMAIN_V9 §1 decoder rules) as the 13 v0.9 ops, and all 67 neighbours as unsupported.

**3. Negatives (`reject_v9.tsv` → `asm21k_reject_v9.tsv`): 89 rows, 41 accepted (8 with a warning), 48 rejected, 0 hangs.**
- 17 accepted as expected; 16 of them equal the TR word: DAG2 uregs through DAG1 (`M8 = DM(I0, M0)`, `DM(M1, I2) = L12`), PX and LCNTR, Type 16 `DM(I5, M2) = 5`, the Type 1 pair, BITREV, and these spellings: no spaces, lower case, inner spaces, `F4` for `R4`, and explicit `IF TRUE`. `IF NOT LCE MODIFY(I3, M1);` (TR A-42 example) is accepted, but `tr_check` does not cover it.
- 48 rejected as expected:
  - DM(Ia, n) with n ∈ {64, −33, 0x100, −64};
  - IF/compute + `DM(n, Ia)` with n ∈ {−33, 0xC100};
  - DAG mixing (9);
  - same-DAG stores and postmodify loads (`I1 = DM(I0, M0)`, `DM(M0, I0) = I1`, `M1`, `L1`, `I9 = PM(I8, M8)`, `DM(0xC100, I0) = B3`);
  - Type 4 with a non-dreg (5);
  - IF/compute on Types 14/17 (4);
  - malformed addresses, R16/I16/M16;
  - immediate writes with data6 or a direct address;
  - a label as data6 ("must be a constant");
  - Type 1 with data6 or with two DM accesses;
  - `MODIFY(I1, M10)`.
- **18 accepted although the TR excludes them** (match `DIFFERS`, tr_verdict not-in-tr):
  - 8 out-of-range data6 values wrap with a warning: `DM(I5, 32|0x20)` → −32, 33 → −31, 63 → −1, `DM(I5, 40) = R4` → −24, `IF TRUE R4 = DM(32|40, I5)` → Type 4 U = 0 with −32 / −24, and `R1 = R2 + R3, DM(40, I5) = R4` → −24.
  - 5 out-of-range 32-bit values **saturate silently**: `DM(0x100000000, I5)` → `ffffffff`, `DM(-0x80000001, I5)` → `7fffffff`, `I0 = DM(0x100000000)`, `L0 = 0x100000000`, `M0 = -0x80000001`.
  - 5 same-DAG transfers that the TR A-33/A-65 rule forbids are accepted: premodify reads `I1 = DM(M0, I0)`, `B1 = DM(M3, I2)`, `M12 = PM(M9, I10)`, and Type 15 reads `I1 = DM(2, I0)`, `L7 = DM(0, I7)`. a21000 `instr_type3` exempts "premodify read" from its same-DAG error, while Type 15 has no check for loads. Same-DAG stores are rejected.
- 6 `undefined` expression spellings are evaluated: `+2`, `1+1`, `0x02` and `-0` give the same words as `2` and `0`, and `DM(2+0xC0FE, I5)` gives DATA 0xC100.

**4. Offline CTests** (`tests/check_v9.py`): `research.g21k.v9.{kernels,corpus,reject,fields}`.
- `kernels`: verbatim listings, instruction counts, line = listing line + 5, re-decode, and the Type 15 OBS for `R4 = DM(2, I5)`.
- `corpus`: generator equality; the TR builder on all 800 words; coverage of R0–R15, I0–I7, M0–M7 and the 64 I/M pairs in every Type 3 form, every data6 value in both Type 4 directions, all 32 DAG1 registers in Types 17/14, DM(n, Ia) inside and outside 6 bits, and the 5 neighbour kinds; plus the bit classification.
- `reject`: row order, TR words, and the 18 known acceptances and 6 undefined spellings pinned.
- `fields`: the TR-only decode (`v9_tsv.decode`) of all 800 words equals their text. Every field of the 733 in-contract words is asserted against the text (Type 3 U 44 / I 43:41 / M 40:38 / COND / G 32 / D 31 / UREG 30:23; Type 4 bit 44 = 0, I, G 40, D 39, U 38, DATA 32:27, DREG 26:23; Type 15 G 44 / I / D 40 / UREG 39:32 / DATA; Type 14 000100, G 41, D 40, UREG, ADDR; Type 17 UREG, DATA). The 8 wraps and 9 extra checks are asserted too: G for PM in every type, the Table A-9 codes, COND in Types 3 and 4, and the Type 4 / Type 15 choice.

TEST: 4/4 pass, also inside `scripts/test.sh`. Mutation checks on a scratch copy: setting bit 23 in the first corpus word makes `corpus` fail (TR word) and makes `fields` fail (the decode gives R1).

**Not checked:** execution, circular-buffer wrap and the I update (HV-circ, HV-premod, HV-imm6wrap, HV-cb7, HV-lwrite), and route 3 for the v0.9 tables.

### R16. Contract v0.10 (D-030, shifter) through route 2 (main `5fe3799`, 2026-12-28)

**Repro:** `research/g21k/build/assemble_v10.sh <route-2 build> <fresh out dir>` (also the last step of `run_all.sh`). Same pipeline as R15 (`v7_tsv.main` checks, run with `build/v10_tsv.py`'s decoder; negatives through `build/v10_reject.py` = `v7_reject.py` with `tr_check.V10`; `tr_check.py --v10` for the corpus; `build/v10_shiftop.py` for the SHIFTOP table). `fixtures/f16_v10.asm` is the output of `build/gen_v10_corpus.py`. TEST, 2026-12-28: a second run reports all 8 tables "same" (exit 0); `assemble_v4.sh` … `assemble_v9.sh` still report every table "same", and the v1 `tr_check.tsv` regenerates byte-identically (the v0.10 reading is behind `tr_check.V10`).

**1. The 3 V10 kernels, verbatim** (`fixtures/v10/<kernel>.asm`, same 5 wrapper lines, `line` = listing line + 5).
- **3/3 assembled and linked, 0 errors, 0 warnings; no spelling was rejected** (`R5 = R5 OR FDEP R4 BY 16:8`, `(SE)`, `BY 4:12`, `BTST R4 BY 31` and the Type 9 ELSE with `R6 = ASHIFT R0 BY R7` all assemble). **54 words:** shifts 19, fields 17, bits 18. Relocations: the 3 `JUMP (PC, ret_sync)` rows and, in bits, `IF LT JUMP (PC, bits_neg), ELSE …` and `JUMP (PC, bits_done)` (all R_PCRLONG).
- **TR meaning check (`v10_check.tsv`): 54/54 agree.**
- Words: `R2 = LSHIFT R0 BY R1;` `013e00200201`, `R5 = LSHIFT R0 BY -16;` `023e7800f050` (DATAEX 1111), `R5 = R5 OR LSHIFT R0 BY 16;` `023e00081050`, `R6 = R6 OR ASHIFT R7 BY 1;` `023e00090167`, `R4 = FEXT R0 BY 24:8 (SE);` `023e10121840` (imm 0x218), `R8 = R8 OR FDEP R2 BY 4:12 (SE);` `023e181b0482` (imm 0x304), `R6 = FDEP R4 BY R1 (SE);` `013e0024c641`, `BTST R4 BY 31;` `023e00331f04` (RN = 0), `IF LT JUMP (PC, bits_neg), ELSE R6 = ASHIFT R0 BY R7;` `090212204607` (Type 9, COND LT, RELADDR +2, E = 1).

**2. Corpus `f16_v10.asm` → `asm21k_words_v10.tsv` / `asm21k_linked_v10.tsv` (1625 rows, 0 relocations), `tr_check_v10.tsv`: 1625/1625 agree, 0 warnings.**

| Section | Content | Rows |
|---|---|---|
| R | the 15 in-scope Table B-6 ops in register form (Type 2, CU = 10), 16 rows each: R0–R15 in every field | 240 |
| D8 | the 9 data8 ops in Type 6 with R0–R15 and 16 edge values each; every data8 −128…127 for LSHIFT and for BCLR; 5 hex spellings | 661 |
| FLD | the 6 field ops with R0–R15 and 14 bit6:len6 pairs each (len6 = 1, len6 = 32, bit6 + len6 = 32, 31:1, 0:31 …) | 182 |
| RANGE | encodable, outside the DOMAIN_V10 §3 operand domain: counts ±32, ±33, ±40, ±64, 127, −128; positions 32…127, −1, −32, −128; fields 0:0, 63:63, 32:32, 31:2, 0:33, 32:1, 1:0, 0:63, 63:0, 17:16 | 142 |
| COND | IF c, c ∈ {EQ, NE, LT, GE, LE, GT, TRUE}, for every op in both forms | 210 |
| COP | every op (register form) as the compute of `RTS`, `IF c RTS`, `IF c RTS (DB), ELSE`, `JUMP (PC, n)`, `IF c JUMP (PC, n) (DB)`, `IF c JUMP (PC, n), ELSE`, `CALL (PC, n)`, `IF c CALL (PC, n) (DB), ELSE` | 120 |
| X-EXP / X-T6DM / X-SVSZ / X-T3 | neighbours: EXP, EXP (EX), LEFTZ, LEFTO, FPACK, FUNPACK; Type 6 with DM/PM access; IF SV / NOT SV / SZ / NOT SZ; shifter compute + DM move (Type 3) | 29 / 12 / 25 / 4 |

The 1555 in-contract rows classify from their bits (DOMAIN_V10 §1) as the op their text names; all 70 neighbours classify as unsupported. **`shiftop_v10.tsv`: for all 15 ops the Type 6 SHIFTOP is OPCODE[7:2] of the Type 2 opcode, and OPCODE[1:0] = 00** (lshift 00, or_lshift 08, ashift 01, or_ashift 09, rot 02, bclr 31, bset 30, btgl 32, btst 33, fdep 11, or_fdep 19, fdep_se 13, or_fdep_se 1b, fext 10, fext_se 12).

**3. Negatives (`reject_v10.tsv` → `asm21k_reject_v10.tsv`): 99 rows, 55 accepted (0 with a warning), 41 rejected, 3 hangs.**
- 13 accepted as expected, all equal to the TR word: data8 edges 127 / −128 / −0x80, BCLR BY −128, FDEP 63:63 and 0:0, the TR A-39 examples in Table B-6 order (`IF GT R2 = LSHIFT R6 BY 30, DM(I4,M4)=R0;` → `892480001e26`, `IF NOT SZ R3=FEXT R1 BY 8:4;` → `023008100831`), Type 6 with `F4` and with PM(I8, M8), IF TRUE, IF SZ RTS.
- 41 rejected as expected: bit6/len6 ≥ 64 ("Bit field specifier is out of range."), `BY 8:8:8`, `bit6:len6` on LSHIFT/BCLR, `(SE)` on LSHIFT/ROT, Rn ≠ Rn in OR forms ("Illegal register specification in shifter instruction."), OR ROT / OR FEXT / OR BSET, `R1 = BTST`, one-operand ops with BY, FPACK/FUNPACK with the wrong register class, F registers, R16, `BY M1`, the TR A-39 example as printed (`R2=R6 LSHIFT BY 30`), **every immediate shifter compute outside Type 6** (Type 9 ELSE, JUMP/CALL (PC, n), RTS; matches TR p. B-63), shifter multifunction, and Type 6 accesses with data6, premodify, an absolute address, mixed DAGs, a non-dreg or two accesses.
- **3 hangs** (a21000 loops printing the syntax error, killed after 20 s): `R1 = FEXT R2 BY 8;`, `R1 = FDEP R2 BY 8;`, `R1 = LSHIFT R2 BY;`.
- **32 accepted although the TR excludes them** (match `DIFFERS`, tr_verdict not-in-tr), all silently:
  - 22 out-of-range data8: asm21k writes **value mod 4096 into the 12-bit DATAEX:DATA** (`assemble.c:217`, `:591`, `:599`; no range check). 128 → `0x080` (DATAEX 0000), 255 → `0x0ff`, 256 → `0x100`, 1000 → `0x3e8`, 2047 → `0x7ff`, 2048 → `0x800`, 4095 → `0xfff`, 4096 → `0x000`, −129 → `0xf7f`, −2049 → `0x7ff`, `0x100000000` → `0xfff` (32-bit saturation first). The v0.10 decoder rule "DATAEX = sext(DATA[7])" makes 18 of these words `unsupported`; 4 wrap back to a valid word and are **silently misread**: `BY 4095`, `BY 0xFFFFFFFF` and `BY 0x100000000` give the word of `BY -1`, and `BY 4096` gives the word of `BY 0`.
  - 6 negative bit6/len6 values wrap modulo 64 (`y_tab.c:5258-5274` checks only `> 63`): `-1:8` → 63:8, `8:-1` → 8:63, `-64:8` → 0:8, `0:-64` → 0:0, `-65:8` → 63:8, `63:-1` → 63:63.
  - 2 `(EX)` on FEXT is ignored: `R1 = FEXT R2 BY 8:8 (EX);` = plain FEXT `023e10100812`, `R1 = FEXT R2 BY R3 (EX);` = `013e00240123`.
  - 2 ELSE without a condition (Type 9 and Type 11), as v0.6.
- 10 `undefined` spellings are evaluated: `+3`, `1+2`, `-0`, `2*3`, `8 : 8`, `4+4:8`, `0x08:010` (010 is decimal 10, not octal), extra spaces, no spaces, lower case.

**4. Offline CTests** (`tests/check_v10.py`): `research.g21k.v10.{kernels,corpus,reject,fields}`.
- `kernels`: verbatim listings, counts, line = listing line + 5, re-decode, 6 pinned words.
- `corpus`: generator equality; the TR builder on all 1625 words; bit classification; coverage of R0–R15 in every field of every op and form, data8 −128…127 (LSHIFT, BCLR), data8 edges for every op, the bit6:len6 edges and out-of-domain fields for every field op, all 7 conditions for every op in both forms, every op as the cop of RTS/JUMP/CALL with and without ELSE, and the neighbour kinds.
- `reject`: row order, TR words, the 32 known acceptances, 10 undefined spellings and 3 hangs pinned; the mod-4096 rule and the DATAEX decoder rule per accepted data8 row.
- `fields`: the TR-only decode (`v10_tsv.decode`) of all 1625 words equals their text; every field of the 1555 in-contract words is asserted (Type 2 CU 21:20 = 10, OPCODE 19:12, RN/RX/RY; Type 6 blanks, COND, DATAEX 30:27, bit 22, SHIFTOP 21:16, DATA 15:8, RN 7:4, RX 3:0; Type 9/11 B, COND, RELADDR, J, E); `shiftop_v10.tsv` regenerates; 4 extra checks (Type 6 with access, DATAEX polarity, SV/NOT SZ codes, EXP opcode).

TEST: 4/4 pass, also inside `scripts/test.sh`. Mutation checks on a scratch copy: changing the FEXT (SE) kernel word's SHIFTOP makes `kernels` fail; changing a corpus LSHIFT opcode to FEXT makes `corpus` (TR word) and `fields` (decode) fail.

**Not checked:** execution, flags (sz/sv/ss) and every HV-* item of DOMAIN_V10 §6, and route 3 for the v0.10 tables.

### R17. G4 relocation reference (D-031) through route 2 (main `289b9e3`, 2026-12-28)

**Repro:** `research/g21k/build/assemble_reloc.sh <route-2 build> <fresh out dir>` (also the last step of `run_all.sh`) = `build/reloc_table.sh <build> fixtures/reloc <out> fixtures/reloc/link`, then a byte comparison with the 5 committed tables. Pipeline per `K.s`: `asm21k -pp` (rc 134 tolerated as R9), `a21000 -adsp21060 -l` (killed after 20 s), `cdump`, `ld21k -a reloc_lab.ach K.obj reloc_stub.obj`; then `build/reloc_coff.py table` (our reader; every object is cross-checked against cdump: words, relocation entries, symbol names/values/sections/classes). TEST, 2026-12-28: two fresh runs, all 5 tables "same".

- **25 sources: 21 assembled (0 warnings), 4 rejected; 20 linked, 1 link failure (x06, undeclared names).**
- **209 object words, 121 relocations:** type 2 ×47, type 3 ×62, type 4 ×2, type 6 ×10; at most one per word; sorted by word.
- **ld21k: 118/118 linked relocations agree** with linked field = S + addend (− word address for type 6), modulo the field width, other bits unchanged; every unrelocated word is unchanged by the link.
- Findings: REPORT.md "G4 relocation reference"; coordinator questions: HANDOFF.md.
- **Smoke run on another directory:** `reloc_table.sh` on `experimental/llvm-sharc/expected` (33 A8 `.s`, no LINK_DIR): 33 ok, 46 relocations (33 `ret_sync` type 2, 2 internal absolute JUMP type 2, 11 DO type 6). Not committed.

**Offline CTests** (`tests/check_reloc.py`): `research.g21k.reloc.{fixture,consistency,findings,reader}`.
- `fixture`: with `LAB_G21K_BUILD=<route-2 build>` and the local image, reruns `assemble_reloc.sh` into a temporary directory and requires all 5 tables byte-identical; otherwise runs `consistency` and says the toolchain is not available (the `scripts/test.sh` case).
- `consistency`: one status row per `fixtures/reloc/*.s`; contiguous indexes; words.reloc = relocs rows; field, field_s and addend recomputed from the word; symbol columns = `reloc_g4_symbols.tsv`; linked_field and link_check recomputed from `reloc_g4_linked.tsv` and the stub addresses.
- `findings`: r_type from the instruction form (DM/Type 17 → 3, JUMP/CALL/PM → 2, (PC, …)/DO → 6, DM .VAR → 4); the symbol named occurs in the operand; field = value of the operand expression modulo the width (1 pinned saturating row); 4 rejects with their messages; 7 pinned silently unrelocated words; unused externs absent; object-wide numbering in r04; type counts.
- `reader`: synthetic COFF objects built from the committed tables (both spaces, aux-entry gaps, a string-table name) read back unchanged by `reloc_coff.read_coff`.

TEST: 4/4 pass (fixture both with and without `LAB_G21K_BUILD`); `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 407/407 passed (3 skipped by design). Mutation checks on a scratch copy: a changed field, addend, linked word, object word or link_check each makes `consistency` fail.

**Not checked:** the Pulsar loader itself (§1 is DOC-3P, not run here), route 3 for these tables, and the real sharc-kc `--module` outputs (not yet available).

### R18. sharc-kc `--module` outputs through route 2 (main `0543aca`, G4-A1/G4-A2, 2026-12-28)

**Repro:** `research/g21k/build/assemble_kmod.sh <route-2 build> <fresh out dir>` (also the last step of `run_all.sh`) = `reloc_table.sh <build> experimental/llvm-sharc/expected/module <out> fixtures/reloc_kmod_link`, then a byte comparison with `fixtures/reloc_kmod_{status,words,relocs,symbols,linked}.tsv`. The sources are read in place (copied into the out dir only). The stub `fixtures/reloc_kmod_link/` (original) puts ret_sync at 0x8192, input<i> at 0xC000 + 2i and _out<j> at 0xC010 + 2j (i, j = 0..7), _priv at 0xC020 (512 words) and seg_sync at 0x9000. The R17 stub was too small (the kernels use _out4…_out6 and _priv + 131). TEST: two fresh runs, all 5 tables byte-identical.

- **29/29 `.s` assembled (asm21k -pp + a21000), 0 warnings, 0 rejects; 29/29 linked.** delayv is `.refused` (G4-A2 G4-1) and has no `.s`.
- **453 words, 237 relocations, all 237 link_check agree.** Extern relocations: 195 type 3 (Type 14/15/17 on `_priv`, `input<i>`, `_out<j>`), 29 type 2 (`JUMP ret_sync (DB)`). Internal relocations (local labels, addend 0): 11 type 6 (DO ends in blockgain ×3, decay_nest ×2, fir8, smooth8, pow_n; `(PC, lbl)` in clip_knee, comp_knee, pow_n) and 2 type 2 (clip_knee_abs absolute JUMPs).
- Each object has exactly one section, `seg_sync` (PM). Its one C_EXT defined symbol `<kernel>_sync` is at 0; clip_knee and clip_knee_abs both use `clip_knee_sync`. In each source the undefined symbols are exactly its `.EXTERN` names (no unused or undeclared ones). Every extern addend is inside the G4-A1 ranges (largest `_priv + 131`).
- Per kernel (words / relocations / of them internal): attenuverter 5/4/0, biquad 23/16/0, bitcrush 19/9/0, blockgain 32/17/3, clip_knee 18/8/1, clip_knee_abs 19/9/2, comb 26/12/0, comp_knee 12/7/1, decay_nest 12/7/2, field12 20/11/0, fir8 22/9/1, flagrot 20/10/0, gain_f32 5/4/0, gain_q31 5/4/0, iclamp 28/13/0, mixer2 7/5/0, ms_width 11/7/0, muladd 7/5/0, onepole 9/6/0, phase64 15/11/0, phase_acc 10/5/0, phase_u32 6/5/0, pow_n 13/7/2, q31_pan 22/8/0, quant 33/11/0, rect_limit 16/8/0, shaper2 13/6/0, smooth8 10/7/1, xorshift 15/6/0.

- **Update (main `fbf4153`, G4-A4 delayv param routing):** `delayv.s` replaces `delayv.refused`. **30/30 now assemble (0 warnings, 0 rejects) and link; 479 words, 253 relocations, all link_check agree** (extern type 3 ×210, type 2 ×30; internal type 6 ×11, type 2 ×2). delayv: 26 words, 16 relocations, all extern and 0 internal: type 3 ×15 (`input0`…`input3`, `_out0`, `_priv` + 0/16 ×4/17 ×2/18 ×2) and type 2 ×1 (`ret_sync`); all agree. The rows of the other 29 kernels are byte-identical to the previous tables. The stub's 512 `_priv` words cover delayv's 19. `scripts/test.sh`: see HANDOFF.

**Offline CTests** (`tests/check_reloc.py kmod-*`): `research.g21k.kmod.{fixture,consistency,findings}`. `fixture` and `consistency` work as in R17, over the module directory and the kmod stub; the consistency check fails if a `.s` is added or removed without regenerating. `findings` checks the bullets above: clean status, a single seg_sync, the entry at 0, undefined = `.EXTERN`, the extern types and G4-A1 addend ranges, internal type 2/6 against local labels with addend 0, and every link_check agree.

### R19. Contract v0.11 MODE1 stores (D-033) through route 2 (main `8801cce`, 2026-12-28)

**Repro:** `research/g21k/build/assemble_v11.sh <route-2 build> <fresh out dir>` (also the last step of `run_all.sh`) = `reloc_table.sh <build> fixtures/v11 <out> fixtures/reloc/link`, then `v11_mode1.py` (TR-only field decode + `tr_check.py` word) and a byte comparison with `fixtures/v11_mode1_{status,words,relocs,symbols,linked,fields}.tsv`. TEST: two fresh runs, all 6 tables byte-identical.

- **33 probes: 23 assembled (0 warnings) and linked, 10 rejected; 33 words, 3 relocations (type 3, `_out0`, all link_check agree).**
- **Every word decodes, from TR bit positions alone, as the text says** (Type 14/15/3/17, G, D, I, UREG with Table A-9 names); 28/28 words `tr_check.py` can build are equal, 0 disagree. Words: REPORT.md "Contract v0.11 MODE1 stores".
- Rejected (TR excludes too): DM with I8/I15, PM with I7, IF on Type 14/15 forms, a compute on Type 14/15, `DM(I7,<imm>)=MODE1`, `DM(…,M7)`, `(DB)`.
- Accepted silently although the TR excludes the operand: hex > 2³²−1 saturates to 0xFFFFFFFF (Type 14 and 15), −1 is written as 0xFFFFFFFF.

**Offline CTests** (`tests/check_v11.py`): `research.g21k.v11.{fixture,consistency,fields,findings}`. `fixture` reruns g21k with `LAB_G21K_BUILD` (else consistency); `consistency` is the R17 table check over the v11 set; `fields` regenerates `v11_mode1_fields.tsv` and re-derives G/D/I/UREG/imm from each `DM(…)=MODE1` text; `findings` pins the words, relocations, rejects and saturations above.

### R20. D-040 probe-ext P1–P5 through route 2 (`coord/t3r3` `27281e1`, 2026-12-29)

**Repro:** `research/g21k/build/assemble_probe_ext.sh <route-2 build> <fresh out dir>` (also the last step of `run_all.sh`). It runs:
1. `gen_probe_ext.py --check`;
2. `reloc_table.sh <build> fixtures/probe_ext <out> fixtures/reloc/link`;
3. `probe_ext.py` (TR-only field decode, the `tr_check.py` word, and the departures table);
4. a byte comparison with `fixtures/probe_ext_{status,words,relocs,symbols,linked,fields,departures}.tsv`.

TEST: two fresh runs, and all 7 tables are byte-identical.

- **108 probes:** 83 assembled with 0 warnings, and 81 of them linked. Two have an undeclared name, which asm21k takes as an extern, so the link fails. 24 were rejected and 1 hangs (`b0:` label). There are 529 words and 50 relocations: 16 R_ADDR32 `_out0` (P1), 31 internal R_PCRLONG (DO labels), 1 R_PCRLONG to the extern `ret_sync`, and the 2 on undeclared names. Every link_check agrees.
- **There are 261 P1–P5 form rows** (P1 72, P2 52, P3 64, P4 48, P5 25). **Every one decodes from TR bit positions as its text says, and is equal to the `tr_check.py` word: 0 DISAGREE, 0 reserved bits set.**
- **Departures:**
  - ACCEPTED-TR-EXCLUDES 12: saturating or wrapping operands, RELADDR wrap, ELSE without IF, and P2 to an extern;
  - VALUE-DIFFERS 2: decimal ≥ 2³¹ saturates to 0x7FFFFFFF;
  - ACCEPTED-UNDEFINED 1;
  - LINK-FAIL 2;
  - HANG 1;
  - REJECTED-TR-VALID 0.
  The details are in REPORT.md "Probe-ext".

**Offline CTests** (`tests/check_probe_ext.py`): `research.g21k.probeext.{probes,fixture,consistency,fields,findings}`.
- `fixture` reruns g21k with `LAB_G21K_BUILD`. Without it, it exits 77, which CTest counts as skipped.
- `consistency` is the R17 table check over the probe-ext set.
- `fields` regenerates fields and departures and re-derives every field of each form row from its text.
- `findings` pins the words, departures, rejects and relocations.

### R21. D-045 probe-ext P1 IRQ stores through route 2 (main `7b5583a`, 2026-12-30)

**Repro:** `research/g21k/build/assemble_probe_ext_irq.sh <route-2 build> <fresh out dir>` (also in `run_all.sh`):
`gen_probe_ext_irq.py --check`, `reloc_table.sh … fixtures/probe_ext_irq … fixtures/reloc/link`, `threeway.py`,
`probe_ext.py`, then a byte comparison with `fixtures/probe_ext_irq_{status,words,relocs,symbols,linked,threeway,fields,departures}.tsv`.

TEST: two fresh runs, all 8 tables byte-identical.

- 22 probes: 15 assembled and linked with 0 warnings, 7 rejected. 111 words, 12 R_ADDR32 `_out0` relocations.
- Three-way extraction: 111/111 words equal in object, cdump and listing.
- 87 P1 rows (IMASK, IRPTL, IMASKP × 29): 87/87 equal the TR word, 0 DISAGREE, 0 reserved bits. 23 neighbour
  rows all agree. Departures: ACCEPTED-TR-EXCLUDES 1 (hex > 2³²−1 saturates), REJECTED-TR-VALID 0.

**Offline CTests** (`tests/check_probe_ext_irq.py`): `research.g21k.probeextirq.{probes,fixture,consistency,fields,findings}`;
`fixture` exits 77 without `LAB_G21K_BUILD`. `consistency` adds the three-way check; `fields` re-derives each P1
word from the TR bit layout independently of `tr_check.py`.

### R22. D-051 IF SZ / IF NOT SZ through route 2 (main `4c7f2f2`, 2026-12-30)

**Repro:** `research/g21k/build/assemble_v16sz.sh <route-2 build> <fresh out dir>` (also in `run_all.sh`):
`gen_v16sz.py --check`, `reloc_table.sh … fixtures/v16sz` (no link), `v16sz_tsv.py`, then a byte comparison with
`fixtures/v16_sz_words.tsv`. Comparison with lab-asm: `python3 -B -I research/g21k/build/v16sz_compare.py
research/g21k/fixtures/v16_sz_words.tsv <assembler>/assembler/V16_SZ_WORDS.tsv`.

TEST: two fresh runs, byte-identical.

- 40 one-line probes (26 pos and 2 neg texts of the assembler lane's table, 12 IF EQ/NE/NOT SV controls): 40/40
  assembled, 0 warnings, 0 adaptations. One relocation: `DO end1 UNTIL SZ;` R_PCRLONG `end1` (implicit extern).
- COND bits 37:33: SZ 0x08 and NOT SZ 0x18 on every pos row; each control differs from its SZ twin in bits 37:33 only.
- Against lab-asm `V16_SZ_WORDS.tsv` (assembler worktree `0ffca4c`): **26/26 pos rows equal, 0 different.**
- Negatives: asm21k accepts both (`DO end1 UNTIL SZ;` `0e1000000000`, `IF SV R5 = PASS R6;` `010e00021560`).

**Offline CTests** (`tests/check_v16sz.py`): `research.g21k.v16sz.{probes,fixture,fields,compare}`; `fixture` exits 77
without `LAB_G21K_BUILD`, `compare` exits 77 unless `$LAB_V16SZ_TABLE` or `assembler/V16_SZ_WORDS.tsv` exists.

### R23. D-053 contract v0.17 MODE1 forms through route 2 (main `af5c506`, 2026-12-31)

**Repro:** `research/g21k/build/assemble_v17mode1.sh <route-2 build> <fresh out dir>` (also in `run_all.sh`):
`gen_v17mode1.py --check`, `reloc_table.sh … fixtures/v17mode1` (no link), `v17mode1_tsv.py`, then a byte comparison
with `fixtures/v17_mode1_words.tsv`.

TEST: two fresh runs, byte-identical.

- 33 one-line probes (10 pos, 12 enc, 3 ref, 8 neg): 33/33 assembled, 0 warnings, 0 relocations, 33/33 equal the
  `tr_check.py` TR word.
- `MODE1 = DM(a)` → `107b` ‖ a; `BIT SET MODE1 m` → `140b` ‖ m; `BIT CLR MODE1 m` → `142b` ‖ m for all 16 BIT rows;
  `DM(a) = MODE1` → `117b` ‖ a (as R19).
- Type 18: BOP 39:37 (Set 000, Clear 001, Toggle 010, Test 100, XOR 101), bit 36 = 0, SREG 35:32 (MODE1 0xB,
  MODE2 0xA). Agrees with TR pp. A-19, A-24…A-26, A-71/A-72.

**Offline CTests** (`tests/check_v17mode1.py`, never run asm21k): `research.g21k.v17mode1.{probes,fields,compare}`.
`fields` re-derives every field from the word bits and the text; `compare` runs `lab-asm --contract 17` on every row
(pos/ref: equal word; enc: equal word if accepted; neg: must be refused) and exits 77 while lab-asm rejects
`--contract 17` as a usage error.

## Uncertainties

- U1. TR figures were read from pdftotext layout, not rendered pages. Field positions agree with g21k and with the earlier rendered-page derivations (GAIN.md), but Type 6 DATAEX (bits 30:27) and Type 19 I (34:32) were inferred from text column alignment. Their agreement with g21k is TEST; their TR reading is HYP.
- U2. `tr_check.py` covers the forms present in the fixtures, not the whole ISA.
- U4. R9's TR decoder (`a8_tsv.py`) covers only the 10 forms A8 emits. It shares field readings with `tr_check.py` but is separate code.
- U5. `v4_tsv.py` decodes only the forms in the 8 V4 kernels, and `tr_check.py`'s multifunction support covers the float rows used here. The fixed-point and FLOAT/FIX/ABS/MIN/MAX rows in `asm21k_reject_v4.tsv` are compared with tr_check where it covers them, and are otherwise marked `uncovered`.
- U3. Agreement with g21k shows consistency with a 1997 21020/2106x tool. That tool never targeted the 21065L (A-1).
