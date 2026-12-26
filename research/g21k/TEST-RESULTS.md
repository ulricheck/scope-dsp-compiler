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

`LAB_JOBS=4 bash scripts/test.sh` on lab/g21k was green on 2026-12-26 (all CTest tests passed, 3.2 s). This lane adds no CTest.

## Uncertainties

- U1. TR figures were read from pdftotext layout, not rendered pages. Field positions agree with g21k and with the earlier rendered-page derivations (GAIN.md), but Type 6 DATAEX (bits 30:27) and Type 19 I (34:32) were inferred from text column alignment. Their agreement with g21k is TEST; their TR reading is HYP.
- U2. `tr_check.py` covers the forms present in the fixtures, not the whole ISA.
- U3. Agreement with g21k shows consistency with a 1997 21020/2106x tool. That tool never targeted the 21065L (A-1).
