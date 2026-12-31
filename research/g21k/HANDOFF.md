# HANDOFF — lab/g21k (g21k research lane, PROJECT-UPDATE-v1.2)

- **Base commit:** main `9feb29c` for the original task. The A8 follow-up was fast-forwarded to main `0f0f78c` (worktree `<projects>/sharc-lab-workers/g21k`). `decoder/cases_v2.tsv` was compared at main `590ac4f` (read with `git show`, not merged).
- **Paths changed:** `research/g21k/` only (the follow-up adds `build/assemble_a8.sh`, `build/a8_tsv.py`, `fixtures/a8/`, `fixtures/a8_words.tsv` and `fixtures/a8_check.tsv`). Contents: REPORT, BUILD, ISA-COMPATIBILITY, LICENSE-REVIEW, TEST-RESULTS, HANDOFF, `build/` and `fixtures/`.
- **External, untracked state:** `<projects>/sharc-lab-external/g21k/` holds `src/` (sergev/g21k @ 4a1ac30), build trees, results and `runall/`.
- **Docker images created:** `sharc-lab-g21k-multilib:1`, `sharc-lab-g21k-i386:1` and `sharc-lab-g21k-gcc:1`. Public bases pulled: `ubuntu:24.04` and `i386/debian:bookworm`. Every container was run with `--rm`, so none remain.

## Commands

```bash
LAB_JOBS=4 research/g21k/build/run_all.sh <projects>/sharc-lab-external/g21k/src \
    <projects>/sharc-lab-external/g21k/runall <projects>/sharc-lab 590ac4f
LAB_JOBS=4 bash scripts/test.sh
```

## Results (TEST, 2026-12-26)

- **Build routes:**
  - Route 2 (gcc-13 `-m32` container) builds with no patches. It is the recommended route.
  - Route 3 (i386 Debian 12) is byte-identical to route 2.
  - Route 1 (native LP64) gives identical objects after a scripted rewrite, but the linker is excluded.
  - `cc1` builds after 2 bison edits.
- **Extraction:** 268 words from 11 original fixtures, checked three ways: object, cdump and listing. 11 relocations are resolved by `ld21k` at 0x9000.
- **Lane comparison:** 41/41 `ok` rows agree (G1 10, review 3, GAIN 5, cases_v2 23), with 0 disagreements.
  - 16 negative rows are other valid instructions, none of them in the supported set.
  - The other negatives are never emitted by g21k.
- **TR-only encoder:** 260 agree, 0 disagree, 7 not-in-TR, 1 uncovered.
- **Negative cases:** 12/12 behave as expected. One of them exposes a g21k defect: no range check on PC-relative offsets.
- **`run_all.sh`:** all 8 committed tables regenerate byte-identically.
- **`scripts/test.sh`:** green.

## A8 follow-up (coordinator, main `0f0f78c`): TEST, 2026-12-26

- **Command:** `research/g21k/build/assemble_a8.sh <projects>/sharc-lab-external/g21k/runall/build-m32 experimental/llvm-sharc/expected <fresh dir>`. Rerunning gives byte-identical tables.
- **Assembled:** all 11 `expected/*.s` files (8 kernels plus 3 graphs, 84 instructions). **11 assembled, 0 failed**, 0 warnings. All 11 linked with `ld21k`.
  - The link uses an original stub: `fixtures/a8/a8_ret_sync.asm` puts `ret_sync` at PM 0x8192, and `fixtures/a8/a8_lab.ach` puts `seg_sync` at 0x9000.
  - Each kernel has exactly one relocation (`R_ADDR24`, on the JUMP). The JUMP links to `063e04008192`.
- **Output:** `fixtures/a8_words.tsv` (84 rows, same header as `asm21k_words.tsv`) and `fixtures/a8_check.tsv`.
- **Semantics:** 84/84 TR-decoded meanings equal the A8-intended meaning, and 15/15 equal A8's `expected/*.tsv` columns. **0 mismatches.**
  - COMP: `013e0008a020`, ALU `0x8A`, Rn=0.
  - `IF LT … PASS`: `0102000a1120`, cond 1, float PASS `0xA1`.
  - Type 14: D bit 40 (load 0, store 1).
  - Type 17: `0f…` data32.
  - Type 15 + I7: no I update (TR A-65).
  - Type 8: absolute, J=1.
- **D-018:** no divergence is triggered. SSFR is explicit, `ret_sync` is the only external (declared), and the JUMP is absolute, not PC-relative. Latent risk: a misspelled register would silently become a symbol. `a8_tsv.py` catches this by allowing only one relocation.
- **For the A8 lane (no source change needed):**
  - `a21000` alone rejects `/* */` comments: `/* x */` followed by `NOP;` gives "line 1: User Error … Badly Formed Instruction". Run asm21k's preprocessor first.
  - **g21k defect:** `asm21k` aborts on modern glibc (double `fclose`, `mp.c:734`/`:341`, routes 2 and 3). It also cannot pass `-adsp21060`. Workaround: `asm21k -pp`, then `a21000` (TEST-RESULTS R9).
  - `fcmp ult` → `COMP` + `LT` is false for NaN, whereas `ult` is true. This is outside A8's stated no-NaN domain.
- **Observation:** TR A-65's own example `DM(24,I5)=TCOUNT;` uses a bare TCOUNT ureg. Everywhere else the 21065L TR has only the TCOUNT0/1 IOP registers (TR App. E). The example text looks inherited from the 21020/21060 manuals. This does not change the classification of TPERIOD/TCOUNT as g21k-only for the 21065L (Table A-10), but the TR is internally inconsistent here.

## Contract v0.4 follow-up (D-022, coordinator): TEST, 2026-12-27

- **Base.** `git merge --no-edit main` fast-forwarded lab/g21k to main `9335a85`. Inputs: `integration/kernels/V4-KERNELS.md`, `include/lab/DOMAIN_V4.md` and D-022.
- **Paths changed** (all under `research/g21k/`):
  - new: `build/assemble_v4.sh`, `build/v4_tsv.py`, `build/v4_reject.py`, `build/pcrel_tsv.py`, `fixtures/v4/*.asm` (8), `fixtures/f12_v4.asm`, `fixtures/reject_v4.tsv`, `fixtures/pcrel/pcrel_probe.asm`;
  - outputs: `fixtures/v4_words.tsv`, `v4_check.tsv`, `asm21k_words_v4.tsv`, `tr_check_v4.tsv`, `asm21k_reject_v4.tsv`, `pcrel_probe.tsv`;
  - edited: `build/assemble_fixtures.sh` skips `*_v4.asm` and reads sources from its own copy; `build/run_all.sh` runs `assemble_v4.sh` last. REPORT, TEST-RESULTS (R10) and this file were also updated.
- **Commands:**
  - `research/g21k/build/assemble_v4.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>` (TEST: exit 0, all 6 tables "same" on rerun);
  - `assemble_fixtures.sh m32 …` was rerun after the edit, and the v1 tables are byte-identical: words, relocs, linked, reject and tr_check;
  - `LAB_JOBS=4 bash scripts/test.sh`: 136/136 passed (3 skipped by design).
- **Kernels.** **8/8 assembled and linked verbatim, 0 errors, 0 warnings, 78 words**: mf_mac3 11, mf_mac3_sub 11, midside 6, ms_gain 9, clip_hi 9, clip_lo_gain 11, repeat_gain 11, phase_wrap 10.
  - Each kernel starts at 0x9000 and `ret_sync` is at 0x8192.
  - The relocations are the JUMP rows only (`R_ADDR24`).
  - **TR meaning: 78/78 agree.** No listing line failed, and no encoding disagrees with TR A-45..A-47 or B-94..B-104.
  - `v4_words.tsv` `line` = line in `fixtures/v4/K.asm` = listing line (label = 1) + 5.
- **mf_mac3_sub interpretation.** "line 7" was taken as the one `F2 = F0 * F4, F9 = F8 + F12;` line, with label `mf_mac3_sub:`. Counting the label as line 1, line 7 would be `F8 = F1 * F5;`. Please confirm, or add a full listing.
- **Corpus.**
  - `asm21k_words_v4.tsv`: 57 positive rows, 57/57 agree with the TR encoder.
  - `asm21k_reject_v4.tsv`: 66 negative or out-of-contract rows, **48 accepted, 18 rejected**. 3 differ from our TR reading: CALL (CI) accepted, JUMP (LA, CI) accepted, and the TR-text spelling `Fa = FIX …` rejected (Ra accepted). The float average multifunction (011100) is accepted although TR Table B-10 has no such row.
  - Coincident destinations are all accepted; only ra = rs warns.
- **PC-relative (v0.5 research, OBS).** g21k encodes `(PC, lbl)` as **lbl − address of the jump instruction itself**. This holds for all 15 label rows (Types 8, 9, 10, 12, 13), via the linker `R_PCRLONG` (`link/relocate.c:184-191`) and the assembler's short resolution (`asm/action.c` `reloc_pc_rel_short`). No `+1` or pipeline offset is applied. A numeric `(PC, n)` encodes n.
  - New silent defect: a forward label inside an absolute expression evaluates to 0.
  - This is assembler convention, not hardware. See REPORT.md.

## Contract v0.5 follow-up (D-023, coordinator): TEST, 2026-12-27

- **Base.** `git merge --no-edit main` fast-forwarded lab/g21k from 82ffc2f to main `d2e7644`. Inputs: `integration/kernels/V5-KERNELS.md`, `include/lab/DOMAIN_V5.md` and D-023.
- **Paths changed** (all under `research/g21k/`):
  - new: `build/assemble_v5.sh`, `build/v5_tsv.py`, `fixtures/v5/*.asm` (3), `fixtures/f13_v5.asm`, `fixtures/reject_v5.tsv`;
  - outputs: `fixtures/v5_words.tsv`, `v5_check.tsv`, `asm21k_words_v5.tsv`, `asm21k_relocs_v5.tsv`, `asm21k_linked_v5.tsv`, `tr_check_v5.tsv`, `asm21k_reject_v5.tsv`;
  - edited: `build/tr_check.py` (`(PC, lbl)` = lbl − own address, Types 9/10 PC-relative, modifier lists such as `(DB, LA)`), `build/v4_reject.py` (summary label only), `build/assemble_fixtures.sh` (skips `*_v5.asm`), `build/run_all.sh` (runs `assemble_v5.sh` last), `fixtures/asm21k_reject_v4.tsv` (3 rows uncovered → agree, same words), BUILD, REPORT (finding 7 corrected), TEST-RESULTS (R11) and this file.
- **Commands:**
  - `research/g21k/build/assemble_v5.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>`: exit 0, all 7 tables "same" on rerun;
  - `assemble_v4.sh` rerun: 5 of 6 tables same, `asm21k_reject_v4.tsv` differs only in the 3 rows above (regenerated and committed); v1 `tr_check.tsv`, words, relocs, linked and reject tables regenerate byte-identically;
  - `LAB_JOBS=4 bash scripts/test.sh`: 162/162 passed (3 skipped by design).
- **Kernels.** **3/3 assembled and linked verbatim, 0 rejected lines, 0 errors, 0 warnings, 29 words:** clip_hi_pc 9, repeat_gain_pc 11, mf_overlap 9. Entry 0x9000, `ret_sync` 0x8192. The relocations are the 4 PC-relative JUMP rows, all `R_PCRLONG`.
  - **TR meaning: 29/29 agree**; every PC-relative word lands on its label with target = own address + RELADDR (e.g. `IF LE JUMP (PC, clip_hi_pc_keep);` → `070400000002`; `IF NE JUMP (PC, repeat_gain_pc_loop) (DB);` → `072004ffffff`; `JUMP (PC, ret_sync) (DB);` → `073e04fff18c` / `073e04fff18a`).
  - mf_overlap: **no assembler warning** for rn = ra (`013e00588800`) or rn = rs (`013e00799a00`). g21k warns only for ra = rs.
  - `v5_words.tsv` `line` = listing line (label = 1) + 5, as v4.
- **Corpus.** `asm21k_words_v5.tsv` 76 rows (object words; 17 label rows relocated, final words in `asm21k_linked_v5.tsv`), **76/76 agree** with the TR builder, 0 warnings. 28 numeric `(PC, n)` (7 conditions × delayed/nondelayed, 0, ±1, ±2, large, 0x7FFFFF and −0x800000 accepted), 17 label rows forward/backward, 26 overlap rows (14 rn = ra two-part, 6 rn = ra three-part, 6 rn = rs three-part), 5 NOPs.
- **Negatives.** `asm21k_reject_v5.tsv` 45 rows: **42 accepted (8 with warning), 3 rejected.** ra = rs: 8/8 accepted with "Destination register in dual add/subtract is the same." Rejected: Type 10 with (DB), CALL (PC) (LA), CALL (PC) (DB, LA). 11 differ from our TR reading, all silently accepted: numeric 6-bit RELADDR out of range wraps (32 → −32, −33 → +31, 40 → −24); 24-bit out of range wraps or truncates (0x1000000 → 0); ELSE without a condition; CALL (PC) (CI); JUMP (PC) (LA, CI) and (DB, LA, CI). The TR A-53 example `JUMP(PC, 0x20)` is itself out of the 6-bit range (encodes −32).

## Contract v0.6 follow-up (D-024, coordinator): TEST, 2026-12-27

- **Base.** `git merge --no-edit main` fast-forwarded lab/g21k from aae4464 to main `6f1a2a5`. Inputs: `include/lab/DOMAIN_V6.md`, `include/lab/contract_v6.hpp`, `integration/kernels/V6-KERNELS.md`.
- **Paths changed** (all under `research/g21k/`):
  - new: `build/assemble_v6.sh`, `build/v6_tsv.py`, `fixtures/v6/*.asm` (4), `fixtures/f14_v6.asm`, `fixtures/reject_v6.tsv`, `tests/check_v6.py`, `CMakeLists.txt`;
  - outputs: `fixtures/v6_words.tsv`, `v6_check.tsv`, `asm21k_words_v6.tsv`, `asm21k_relocs_v6.tsv`, `asm21k_linked_v6.tsv`, `tr_check_v6.tsv`, `asm21k_reject_v6.tsv`;
  - edited: `build/tr_check.py` (Type 11 compute/ELSE/(DB, LR); the Type 9 indirect E bit set only for ELSE), `build/make_tsv.py` (`short_pcrel_pending`: the listing may show a Type 9/10 label RELADDR as 0), `build/assemble_fixtures.sh` (skips `*_v6.asm`), `build/run_all.sh` (runs `assemble_v6.sh` last), REPORT, TEST-RESULTS (R12), BUILD and this file.
- **Commands:**
  - `research/g21k/build/assemble_v6.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>`: exit 0, all 7 tables "same" on rerun;
  - `assemble_v4.sh` and `assemble_v5.sh` rerun: all 13 tables same; `assemble_fixtures.sh m32` plus `tr_check.py`: the v1 words, relocs, linked9000 and tr_check tables are byte-identical;
  - `python3 -B -I research/g21k/tests/check_v6.py . {kernels|corpus|reject|fields}`: 4/4 pass, also through CTest in a scratch project that adds `research/g21k`;
  - `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 191/191 passed, 3 skipped by design. The new research tests are not part of this count (see Coordinator action).
- **Kernels.** **4/4 assembled and linked verbatim, 0 errors, 0 warnings, 51 words:** call_gain 9, nest_db 17, loop6 11, cond_call 14. **TR meaning: 51/51 agree.** `v6_words.tsv` `line` = listing line + 5.
- **Corpus.** `asm21k_words_v6.tsv` has 126 rows (10 relocated: 4 R_ADDR24 `CALL lbl` and 6 R_PCRLONG `CALL (PC, lbl)`). **126/126 agree** with the TR builder.
- **Negatives.** `asm21k_reject_v6.tsv` has 60 rows: **49 accepted, 11 rejected.** 21 rows differ from our TR reading, and all of them are accepted silently:
  - 10 are 6-bit offsets that wrap modulo 64 and stay Type 9;
  - 7 have ELSE without a condition or with IF TRUE;
  - 1 is `RTI (LR)`;
  - 3 are CALL with LA or CI.
- **Bit positions (OBS/TEST): they agree with the TR.**
  - Type 9: B 39, A 38, COND 37:33, RELADDR 32:27, J 26, E 25, CI 24, COMPUTE 22:0.
  - Type 11 (01010 RTS / 01011 RTI): COND 37:33, J 26, E 25, LR 24, COMPUTE 22:0.
  - `JUMP/CALL (PC, n)` without a compute is always Type 8. NOP as a compute is a syntax error.
- **Coordinator action.** To run `research.g21k.v6.{kernels,corpus,reject,fields}` in the lab build, add `research/g21k` to the component list in the root `CMakeLists.txt`. That file is root-owned. Minimal change: append `research/g21k` to the `foreach(component IN ITEMS ...)` list. The tests need only Python.
- **Evidence:** the tables are TEST, the field positions OBS of g21k plus TR DOC (A-45..A-51, A-55). The return address (P + 1 / P + 3), PC-stack behaviour and HV-par are **not** evidenced by this lane.
- **Next check:** the decoder lane can diff `decoder/cases_v6.tsv` against `asm21k_linked_v6.tsv`. The lab assembler/lint must reject the 21 silently accepted forms, in particular 6-bit wrap and ELSE with TRUE, which g21k emits as E = 1 with COND = TRUE.

## Contract v0.8 follow-up (D-027, coordinator): TEST, 2026-12-27

- **Base.** `git merge --ff-only main` fast-forwarded lab/g21k from ec41ab9 to main `cc84bde`. Inputs: `include/lab/DOMAIN_V8.md`, `integration/kernels/V8-KERNELS.md`, TR Tables B-1/B-2 (pp. B-3…B-5), TR pp. B-47/B-48, A-32.
- **Paths changed** (all under `research/g21k/`):
  - new: `build/assemble_v8.sh`, `build/v8_tsv.py`, `fixtures/v8/*.asm` (4), `fixtures/f15_v8.asm`, `fixtures/reject_v8.tsv`, `tests/check_v8.py`;
  - outputs: `fixtures/v8_words.tsv`, `v8_check.tsv`, `asm21k_words_v8.tsv`, `asm21k_relocs_v8.tsv` (header only), `asm21k_linked_v8.tsv`, `tr_check_v8.tsv`, `asm21k_reject_v8.tsv`;
  - edited: `build/tr_check.py` (`TABLE_B1_B2` + `alu_decode`, the TR-only reverse decode; encoder unchanged), `build/v7_reject.py` (accepts masked Type 6 TR words; v7 output unchanged), `CMakeLists.txt` (v8 tests), `build/assemble_fixtures.sh` (skips `*_v8.asm`), `build/run_all.sh` (runs `assemble_v8.sh` last), BUILD, REPORT, TEST-RESULTS (R14) and this file.
- **Commands:**
  - `research/g21k/build/assemble_v8.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>`: exit 0; a second run reports all 7 tables "same";
  - `assemble_v4.sh` … `assemble_v7.sh` rerun: all tables "same"; v1 `tr_check.tsv` regenerates byte-identically;
  - `python3 -B -I research/g21k/tests/check_v8.py . {kernels|corpus|reject|fields}`: 4/4 pass;
  - `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: **273/273 passed** (3 skipped by design), including `research.g21k.v8.{kernels,corpus,reject,fields}`.
- **Kernels.** **4/4 verbatim, 0 errors, 0 warnings, 58 words:** cvt_gain 11, clamp_i 16, carry64 14, rect_lim 17. **TR meaning 58/58 agree.** No listing needs an amendment: `R2 = 0xFFFFFFE1;` → `0f02ffffffe1` (= `R2 = -31;`), `F3 = -F2;` → `013e000a2320`, `F2 = MIN(F2, F1);` → `013e000e1221`, `F3 = MAX(F3, F0);` → `013e000e2330`.
- **Corpus.** 695 rows, 0 relocations, **695/695 agree** with the TR builder and with the TR-only field decode. Every v0.8 op with R0–R15 in each used field, IF EQ/NE/LT/GE/LE/GT/TRUE, fixed/float pairs, and 7 Type 9/11 forms (incl. ELSE, (DB), CALL).
- **Negatives.** 85 rows: 51 accepted (48 as expected, all TR agree; 3 the TR excludes: ELSE without condition ×2, `(PC, 32)` wrap), 33 rejected as expected, **1 hang** (`R3 = R1 - R2 + CI;`).
- **Opcode table for min_f32/max_f32:** TR Table B-2 p. B-5, `1110 0001` = 0xE1 and `1110 0010` = 0xE2 (the TR prints `FN = MAX`); g21k agrees. **No word where asm21k disagrees with the TR.**
- **Evidence:** tables TEST; opcodes DOC (TR B-1/B-2); assembler behaviour OBS/TEST of g21k. Execution, flags and rounding (HV-float40/fixtie/cvtaf/sub) are **not** evidenced by this lane.
- **Uncertainty:** the hang message depends on a21000 printing the same first 100 bytes (deterministic in two runs). The TR typo `Fn = COMP(Fx, Fy)` is read as COMP with no result register.
- **Next check:** decoder can diff its v8 cases against `asm21k_linked_v8.tsv` (all `ok`) and the accepted rows of `asm21k_reject_v8.tsv` (excluded neighbours → `unsupported`). The lab assembler/lint must reject `Rn = Rx - Ry + CI` cleanly, ELSE without a condition and 6-bit offsets outside −32…31.

## Contract v0.7 follow-up (D-025, coordinator): TEST, 2026-12-27

- **Base.** `git merge --no-edit main` fast-forwarded lab/g21k from 2adf951 to main `d59c444`. Inputs: `include/lab/DOMAIN_V7.md`, `include/lab/contract_v7.hpp`, `integration/kernels/V7-KERNELS.md`, TR pp. A-58…A-61 (rendered pages 78/79 of the TR PDF).
- **Paths changed** (all under `research/g21k/`):
  - new: `build/assemble_v7.sh`, `build/v7_tsv.py`, `build/v7_reject.py`, `fixtures/v7/*.asm` (4), `fixtures/f15_v7.asm`, `fixtures/reject_v7.tsv`, `tests/check_v7.py`;
  - outputs: `fixtures/v7_words.tsv`, `v7_check.tsv`, `asm21k_words_v7.tsv`, `asm21k_relocs_v7.tsv`, `asm21k_linked_v7.tsv`, `tr_check_v7.tsv`, `asm21k_reject_v7.tsv`;
  - edited: `build/tr_check.py` (Type 12 ureg form, `(PC, n)`/`(PC, lbl)`/absolute ends, range checks; `R16`-style names not-in-tr), `CMakeLists.txt` (v7 tests), `build/assemble_fixtures.sh` (skips `*_v7.asm`), `build/run_all.sh` (runs `assemble_v7.sh` last), BUILD, REPORT, TEST-RESULTS (R13) and this file.
- **Commands:**
  - `research/g21k/build/assemble_v7.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>`: exit 0; a second run reports all 7 tables "same";
  - v1, v5 and v6 `tr_check` tables regenerate byte-identically with the edited `tr_check.py` (Python only);
  - `python3 -B -I research/g21k/tests/check_v7.py . {kernels|corpus|reject|fields}`: 4/4 pass;
  - `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: **232/232 passed** (3 skipped by design), including `research.g21k.v6.*` and the new `research.g21k.v7.{kernels,corpus,reject,fields}`.
- **Kernels.** **4/4 assembled and linked verbatim, 0 errors, 0 warnings, 47 words:** pow_loop 9, two_step 10, nest_acc 15, mf_loop 13. **TR meaning 47/47 agree.** DO words: `0d0200000001`, `0c0003000002`, `0c0002000005`, `0d0300000001`, `0c0004000003`. `line` = listing line + 5.
- **Corpus.** `asm21k_words_v7.tsv` 176 rows (91 DO, 85 NOP), 29 relocated (all R_PCRLONG, the label-end DO rows). **176/176 agree** with the TR builder. Header as v0.6: words `source line text word`, linked `source line pm_addr text word`.
- **Negatives.** 56 rows: 44 accepted, 11 rejected, 1 assembler hang. 12 accepted although the TR excludes them (UNTIL NOT LCE ×2, negative counts ×3, TPERIOD, R16, 5 wrapped 24-bit offsets). 2 accepted with a word that **disagrees with TR A-59** (absolute numeric end not converted).
- **OBS answers (REPORT v0.7 section):**
  - Type 12 immediate: 000 01100, **DATA 39:24**, **RELADDR 23:0**. Type 12 ureg: 000 01101, **UREG 39:32**, bits 31:24 = 0, RELADDR 23:0. Both agree with the rendered TR figures.
  - **UREG codes:** R0–R15 = 0x00–0x0F; F2 = 0x02; I0 0x10, I15 0x1F, M3 0x23, L5 0x35, B2 0x42, PCSTK 0x64, CURLCNTR 0x67, LCNTR 0x68, USTAT1 0x70, MODE1 0x7B, ASTAT 0x7C, PX 0xDB (all TR Table A-9/A-10 codes); TPERIOD 0xDE (g21k-only).
  - **RELADDR for a label end = lbl − (DO address)**, 33/33 label rows, forward and backward, no +1.
  - **Disagreements with the TR:** numeric absolute end stored raw (`DO 0x9005` at 0x9000 → RELADDR 0x009005, TR says 5); `UNTIL NOT LCE` accepted as LCE; negative counts truncated; R16 becomes count 0; 24-bit wrap; a21000 hangs on `LCNTR = 5, DO (PC, 2);`.
- **Evidence:** the tables are TEST; field positions OBS of g21k plus TR DOC (A-58…A-61, rendered). Loop execution, CURLCNTR timing (HV-lcnt), n = 0 and n > 0xFFFF are **not** evidenced by this lane.
- **Uncertainty:** the `head -c 100` message of the hang row depends on a21000 printing the same first 100 bytes (deterministic in two runs). `DO (PC, 2) UNTIL LCE` without LCNTR (Type 13, TERM 15) has no TR rule.
- **Next check:** the decoder lane can diff its v7 cases against `asm21k_linked_v7.tsv` (Type 12 rows) and `asm21k_reject_v7.tsv` (UREG ≠ R0–R15 → `unsupported`). The lab assembler/lint must reject `UNTIL NOT LCE`, negative or symbolic counts, out-of-range offsets, and must convert absolute numeric ends (or reject them) rather than copy g21k.

## Evidence

- TEST: the tables in `fixtures/` and the commands above.
- DOC: TR Rev 2.0 page references in ISA-COMPATIBILITY.md.
- OBS: g21k `file:line` references and licence quotations.
- Task 5 web facts are OBS-3P, with URLs in REPORT.md.

## Uncertainty

- A-1 and A-4 (ISA-COMPATIBILITY, last section).
- The Type 6 DATAEX and Type 19 I field positions were read from pdftotext layout (HYP). Their agreement with g21k is TEST.
- The ADI–FSF GPL agreement is not independently confirmed.

## Blockers

None. Owner questions Q1–Q4 are in LICENSE-REVIEW.md.

## Next checks

0. **G4 (D-031):** run `build/reloc_table.sh` on the sharc-kc `--module` outputs and decide Q-G4-1…8 (section "G4 relocation reference" below).
0. **v0.10:** integration can read `fixtures/v10_words.tsv`; decoder can diff `asm21k_linked_v10.tsv`/`asm21k_reject_v10.tsv`; `research.g21k.v10.*` run in `scripts/test.sh`.
0. **v0.8:** integration can read `fixtures/v8_words.tsv`; decoder can diff `asm21k_linked_v8.tsv`/`asm21k_reject_v8.tsv`; `research.g21k.v8.*` run in `scripts/test.sh`.
0. **v0.7:** integration can read `fixtures/v7_words.tsv`; decoder can diff `asm21k_linked_v7.tsv`/`asm21k_reject_v7.tsv`. `research/g21k` is now in the root build, so `research.g21k.v6.*` and `research.g21k.v7.*` run in `scripts/test.sh`.
0. **v0.6:** (done in main) wire `research/g21k` into the root build. Integration can read `fixtures/v6_words.tsv` and `asm21k_linked_v6.tsv`/`asm21k_reject_v6.tsv`.
0. **v0.5:**
   - Integration can read `fixtures/v5_words.tsv` for the V5 kernels and `asm21k_linked_v5.tsv` (linked at 0x9000) for jump_pc and overlap decoder cases.
   - A decoder/assembler for the lab should range-check RELADDR itself; g21k does not for numeric operands (6- and 24-bit).
   - HV-pcrel remains open: this lane shows only the assembler convention.
0. **v0.4:**
   - Integration can read `fixtures/v4_words.tsv` (the linked words) for lab_machine v4 runs.
   - The coordinator may confirm the mf_mac3_sub reading.
   - For v0.5, decide whether to adopt the "own address" convention, as a DOC/OBS-backed assumption or after a measurement.

1. **Coordinator:** add a CTest that reads `fixtures/asm21k_words.tsv` and checks the supported rows through `lab::decode` (no g21k needed at test time).
2. Extend the fixtures whenever G3/G4 add an instruction form, and regenerate via `run_all.sh`.
3. **G4:** lint rules for 21065L-invalid forms that g21k accepts (REPORT option A).
4. Compare A5/A6 module captures with ADI-COFF before assuming any relation.

## Contract v0.9 follow-up (D-029, coordinator): TEST, 2026-12-27

- **Base.** `git merge --ff-only main` fast-forwarded lab/g21k to main `e6f28f0`. Inputs: `include/lab/DOMAIN_V9.md`, `include/lab/contract_v9.hpp`, `integration/kernels/V9-KERNELS.md`, and TR A-33…A-36, A-63, A-65, A-69, Table A-5 and Table A-9 (pdftotext of the TR, sha256 `2395faeb…`).
- **Paths changed** (all under `research/g21k/`):
  - new: `build/assemble_v9.sh`, `build/v9_tsv.py`, `build/v9_reject.py`, `build/gen_v9_corpus.py`, `fixtures/v9/*.asm` (3), `fixtures/f16_v9.asm` (generated), `fixtures/reject_v9.tsv`, `tests/check_v9.py`;
  - outputs: `fixtures/v9_words.tsv`, `v9_check.tsv`, `asm21k_words_v9.tsv`, `asm21k_relocs_v9.tsv` (header only), `asm21k_linked_v9.tsv`, `tr_check_v9.tsv`, `asm21k_reject_v9.tsv`;
  - edited:
    - `build/tr_check.py`: Type 4 premodify; decimal/hex data6 with range check; negative Type 15 data; 32-bit range checks; decimal Type 16 data; `tr_alternative()`; the TR same-DAG rule behind `SAME_DAG_RULE` / `--same-dag`, off by default so the frozen v1 row `I0 = DM(0x1, I1);` stays agree;
    - `CMakeLists.txt` (v9 tests), `build/assemble_fixtures.sh` (skips `*_v9.asm`), `build/run_all.sh` (runs `assemble_v9.sh` last);
    - BUILD, REPORT, TEST-RESULTS (R15) and this file.
- **Commands:**
  - `research/g21k/build/assemble_v9.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>`: exit 0; a second run reports all 7 tables "same";
  - `assemble_v4.sh` … `assemble_v8.sh` rerun into scratch: exit 0, all tables "same". The v1 `tr_check.tsv` regenerates byte-identically;
  - `python3 -B -I research/g21k/tests/check_v9.py . {kernels|corpus|reject|fields}`: 4/4 pass;
  - `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: **342/342 passed** (6 skipped by design), including `research.g21k.v9.{kernels,corpus,reject,fields}`.
- **Kernels.** **3/3 verbatim, 0 errors, 0 warnings, 58 words:** delay4 13, fir4 19, echo4 26. **TR meaning: 58/58 agree.** No listing needs an amendment.
- **OBS (the V9-KERNELS question): `R4 = DM(2, I5);` assembles as Type 15, `aa0400000002`** (dm_load). asm21k never picks Type 4 for a plain `DM(<n>, Ia)`, whatever n is. It uses Type 4 premodify (U = 0) only when the instruction has an `IF` (including `IF TRUE`) or a compute. So the in-contract dm_*_pre6 words (COND = TRUE, COMPUTE = 0) come only from `IF TRUE Rn = DM(d, Ia);`, for example `6a3e12000000`. With an IF or a compute, n outside −32…31 wraps (32…63, with a warning) or is rejected, even 0xC100.
- **Corpus.** 800 rows, 0 relocations, **800/800 agree** with the TR builder and with the TR-only field decode.
  - 733 in-contract rows classify from their bits as the 13 v0.9 ops: Type 3 (4 forms × R0–R15 × the full I × M grid), Type 4 (every d in −32…31, both directions), Type 15 (n inside and outside 6 bits), and Types 17/14 with all 32 DAG1 I/M/L/B registers.
  - 67 neighbours classify as unsupported: DAG2/PM, conditional moves, MODIFY, compute plus move, and other ureg classes.
- **Negatives.** 89 rows: 41 accepted (8 with a warning), 48 rejected, 0 hangs. **18 accepted although the TR excludes them** (see *asm21k vs TR* below). 6 expression spellings (`+2`, `1+1`, `2+0xC0FE`, …) are evaluated.
- **Where asm21k and the TR disagree** (no in-contract word is affected):
  1. `DM(Ia, 32…63)` and IF/compute `DM(32…63, Ia)` wrap to n − 64, with only a warning (TR A-36: 6-bit range). ≤ −33 and ≥ 64 are rejected.
  2. 32-bit values out of range saturate silently to 0xFFFFFFFF or 0x7FFFFFFF (Types 15, 14 and 17).
  3. The TR A-33/A-65 same-DAG rule: asm21k accepts Type 3 premodify reads (`I1 = DM(M0, I0)`, `B1 = DM(M3, I2)`, `M12 = PM(M9, I10)`) and Type 15 reads (`I1 = DM(2, I0)`, `L7 = DM(0, I7)`). It rejects the other same-DAG forms.
  4. D bit polarity: the type figures do not state it. Read = 0 / write = 1 is taken from Table A-5 DMD/PMD (DOC by analogy); g21k agrees.
- **Evidence:**
  - tables: TEST;
  - Type 4 vs Type 15 choice, wraps and saturation: OBS/TEST of g21k;
  - field positions: DOC (TR figures, Table A-5, Table A-9), and they agree with g21k on every word;
  - not evidenced by this lane: addressing semantics, circular wrap and I update (HV-premod, HV-imm6wrap, HV-modwrap, HV-cb7, HV-lwrite, HV-circ).
- **Uncertainty:**
  - the TR figures were read from pdftotext layout (U1);
  - the same-DAG exemption is a21000 behaviour, and no manual explains it;
  - `IF NOT LCE MODIFY(I3, M1);` is accepted but uncovered by `tr_check` (its condition parser stops at MODIFY).
- **Blockers:** none.
- **Next checks:**
  - the decoder lane can diff its v9 cases against `asm21k_linked_v9.tsv`: the in-contract sections are `ok`, and the neighbours and accepted negatives are `unsupported`;
  - the lab assembler must emit Type 15 for a plain `DM(n, Ia)` and Type 4 U = 0 for `IF TRUE … DM(d, Ia)`;
  - it must also reject data6 outside −32…31, 32-bit overflow and same-DAG transfers.

## Contract v0.10 follow-up (D-030, shifter, coordinator): TEST, 2026-12-28

- **Base.** `git merge --ff-only main` fast-forwarded lab/g21k from f70c830 to main `5fe3799`. Inputs: `include/lab/DOMAIN_V10.md`, `include/lab/contract_v10.hpp`, `integration/kernels/V10-KERNELS.md`, TR Table B-6 (pp. B-63/B-64), p. B-1/B-2 and Type 6 (pp. A-39…A-41), pdftotext of the TR (sha256 `2395faeb…`).
- **Paths changed** (all under `research/g21k/`):
  - new: `build/assemble_v10.sh`, `build/v10_tsv.py`, `build/v10_reject.py`, `build/v10_shiftop.py`, `build/gen_v10_corpus.py`, `fixtures/v10/*.asm` (3), `fixtures/f16_v10.asm` (generated), `fixtures/reject_v10.tsv`, `tests/check_v10.py`;
  - outputs: `fixtures/v10_words.tsv`, `v10_check.tsv`, `asm21k_words_v10.tsv`, `asm21k_relocs_v10.tsv` (header only), `asm21k_linked_v10.tsv`, `tr_check_v10.tsv`, `asm21k_reject_v10.tsv`, `shiftop_v10.tsv`;
  - edited: `build/tr_check.py` (Table B-6 OR/(SE) rows, Type 6 with and without access, data8 and bit6:len6 range checks, DATAEX = sext for data8, immediate operands outside Type 6 not-in-tr, `(EX)` on FEXT/FDEP not-in-tr, IF … BTST; all behind `V10` / `--v10`, so the older tables are unchanged), `CMakeLists.txt` (v10 tests), `build/assemble_fixtures.sh` (skips `*_v10.asm`), `build/run_all.sh` (runs `assemble_v10.sh` last), BUILD, REPORT, TEST-RESULTS (R16) and this file.
- **Commands:**
  - `research/g21k/build/assemble_v10.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>`: exit 0; a second run reports all 8 tables "same";
  - `assemble_v4.sh` … `assemble_v9.sh` rerun into scratch: exit 0, every table "same"; v1 and v5…v9 `tr_check` tables regenerate byte-identically from Python alone;
  - `python3 -B -I research/g21k/tests/check_v10.py . {kernels|corpus|reject|fields}`: 4/4 pass;
  - `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: **364/364 passed** (3 skipped by design), including `research.g21k.v10.{kernels,corpus,reject,fields}`.
- **Kernels.** **3/3 verbatim, 0 errors, 0 warnings, 54 words:** shifts 19, fields 17, bits 18. **TR meaning 54/54 agree. asm21k rejects none of the listed spellings** (`R5 = R5 OR FDEP R4 BY 16:8`, `(SE)`, `BY 4:12`, the Type 9 ELSE with `R6 = ASHIFT R0 BY R7` → `090212204607`). No listing needs an amendment.
- **Corpus.** 1625 rows, 0 relocations, **1625/1625 agree** with the TR builder and with the TR-only field decode. 1555 in-contract rows (15 ops × register form × R0–R15; 9 data8 ops and 6 field ops in Type 6 × R0–R15; data8 −128…127 for LSHIFT and BCLR; bit6:len6 edges; out-of-domain but encodable immediates; 7 conditions × every op × both forms; every op as the cop of RTS/JUMP/CALL (PC, n) with and without ELSE and (DB)) classify from bits as their op; 70 neighbours (EXP, EXP (EX), LEFTZ, LEFTO, FPACK, FUNPACK, Type 6 with DM/PM access, SV/NOT SV/SZ/NOT SZ, Type 3 compute + move) classify as unsupported.
- **SHIFTOP = OPCODE[7:2]:** holds for all 15 ops, OPCODE[1:0] = 00 for all (`fixtures/shiftop_v10.tsv`). OBS of asm21k; the TR does not state the mapping.
- **Negatives.** 99 rows: 55 accepted (13 as expected and TR agree, 32 the TR excludes, 10 undefined spellings), 41 rejected as expected, **3 hangs** (`R1 = FEXT R2 BY 8;`, `R1 = FDEP R2 BY 8;`, `R1 = LSHIFT R2 BY;`).
- **DATAEX for negative data8 (the task's question):** 1111, i.e. sext(DATA[7]) — but only because asm21k writes the operand modulo 4096 into DATAEX:DATA (`asm/assemble.c:217`, `:591`, `:599`). **data8 outside −128…127 is not rejected and not warned; it wraps:** 128 → DATAEX 0000 / DATA 0x80, 256 → 0x100, 1000 → 0x3E8, −129 → 0xF7F, 4096 → 0x000 (= `BY 0`), 0xFFFFFFFF and 0x100000000 → 0xFFF (= `BY -1`).
- **Where asm21k and the TR disagree** (no in-contract word is affected):
  1. data8 wraps modulo 4096 into the 12-bit DATAEX:DATA (TR A-40: DATA is 8 bits; DATAEX only for the two 6-bit values). 18 such words fail the v0.10 DATAEX rule (decoder `unsupported`); 4 are silently the words of `BY 0` / `BY -1`.
  2. Negative bit6 / len6 wrap modulo 64 (only > 63 is rejected, `asm/y_tab.c:5258-5274`).
  3. `(EX)` on FEXT is dropped silently (Table B-6 has (EX) on EXP only).
  4. ELSE without a condition on Type 9 / Type 11 with a shifter compute (as v0.6).
  5. The TR A-39 example `IF GT R2=R6 LSHIFT BY 30, …` is rejected (TR typo; Table B-6 order assembles).
  6. TR-only reading, not a disagreement: DATAEX for data8 is undefined in the TR; asm21k and DOMAIN_V10 use sext(DATA[7]).
- **Evidence:** tables TEST; Table B-6 opcodes and Type 6 / compute field positions DOC (they agree with asm21k on every word); SHIFTOP mapping, DATAEX fill, wraps and hangs OBS/TEST of g21k (source lines cited above). Execution, flags and every HV-* item of DOMAIN_V10 §6 are **not** evidenced by this lane.
- **Uncertainty:** the TR figures were read from pdftotext layout (U1); the signedness of data8 (−128…127) is the DOMAIN_V10 reading, the TR gives only "8-bit"; hang messages depend on a21000 printing the same first 100 bytes (deterministic in two runs).
- **Blockers:** none.
- **Next checks:**
  - the decoder lane can diff its v10 cases against `asm21k_linked_v10.tsv` (in-contract sections `ok`, neighbours `unsupported`) and the accepted rows of `asm21k_reject_v10.tsv` (data8 128…255 → `unsupported` by the DATAEX rule);
  - the lab assembler must range-check data8 (−128…127) and bit6/len6 (0…63) itself, reject `(EX)` on FEXT, and not copy asm21k's modulo-4096 fill;
  - HV-shiftop and HV-dataex remain hardware checks.

## G4 relocation reference (D-031, coordinator): TEST, 2026-12-28

- **Base.** lab/g21k at main `289b9e3` (no merge needed). Inputs: `include/lab/MODULE-PACKAGING.md` (§1 loader facts, §3 `lab.obj.v1`), AGENTS.md, SPEC.md, BUILD.md, LICENSE-REVIEW.md. No g21k code was copied; only outputs of original sources are committed. Container `sharc-lab-g21k-multilib:1` (present, no pull), `--network none`.
- **Paths changed** (all under `research/g21k/`):
  - new: `fixtures/reloc/*.s` (25 original sources: r01…r06 forms, x01…x19 spelling probes), `fixtures/reloc/link/{reloc_lab.ach,reloc_stub.asm}` (original link stub), `build/reloc_coff.py` (own COFF reader: words, relocations, symbols, string table, linked images; cross-checked against cdump), `build/reloc_table.sh` (generic: any directory of `.s`), `build/assemble_reloc.sh` (fixture driver + byte comparison), `tests/check_reloc.py`;
  - outputs: `fixtures/reloc_g4_{status,words,relocs,symbols,linked}.tsv` (column layout: `reloc_coff.py` docstring);
  - edited: `CMakeLists.txt` (`research.g21k.reloc.{fixture,consistency,findings,reader}`), `build/run_all.sh` (runs `assemble_reloc.sh` last), BUILD (2 command lines), REPORT ("G4 relocation reference"), TEST-RESULTS (R17) and this file.
- **Commands:**
  - `research/g21k/build/assemble_reloc.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>`: exit 0, all 5 tables "same" (two fresh runs);
  - for the sharc-kc `--module` outputs (not yet on main; not waited for): `research/g21k/build/reloc_table.sh <projects>/sharc-lab-external/g21k/runall/build-m32 experimental/llvm-sharc/expected/module <fresh dir> research/g21k/fixtures/reloc/link` → `reloc_{status,words,relocs,symbols,linked}.tsv`. The stub defines ret_sync, input0…7, _out0…3 and _priv; omit LINK_DIR to skip linking. Smoke run on the 33 A8 absolute `.s`: 33 ok;
  - `python3 -B -I research/g21k/tests/check_reloc.py . {fixture|consistency|findings|reader}`: 4/4 pass; `LAB_G21K_BUILD=<build> … fixture` reruns g21k and passes;
  - `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: **407/407 passed** (3 skipped by design), including `research.g21k.reloc.{fixture,consistency,findings,reader}` (`fixture` in its no-toolchain mode).
- **Results.** 25 sources: 21 assembled (0 warnings), 4 rejected, 20 linked. 209 words, 121 relocations (type 2 ×47, 3 ×62, 4 ×2, 6 ×10), ≤ 1 per word, sorted. **ld21k: 118/118 relocated fields = S + addend (− own address for type 6)**, nothing else changes.
- **What asm21k does (OBS/TEST; details REPORT.md):**
  - Type 14 `DM(sym ± k)`, Type 15 `DM(sym ± k, I7)`, Type 17 `R/I/B/M/L = sym ± k`, MODIFY data32 → **type 3**; Type 8 absolute JUMP/CALL (incl. IF, (DB)) → **type 2**; DM `.VAR p = sym` → type 4.
  - Field: **the addend k for an extern** (two's complement in the field), **sym.value + k for a defined symbol**. Externs are C_EXT scnum 0 value 0.
  - Internal absolute JUMP/CALL and `ureg = lbl`: relocated (type 2 / 3) **against the label's own symbol** (C_STAT, or C_EXT if `.GLOBAL`).
  - Internal `(PC, lbl)` and DO UNTIL label ends: **type 6 against the label, object field = the label's absolute object word**, ld21k makes it lbl − own address.
  - Type 9 6-bit `(PC, lbl)`: resolved by a21000, no relocation.
- **Differences from MODULE-PACKAGING.md — coordinator questions (not resolved here):**
  - **Q-G4-1 (§3 "PC-relative internal references need no relocation", "Type 6 is not emitted"):** asm21k emits a type 6 relocation for every internal Type 12 DO end and Type 8 `(PC, lbl)`, and its object word holds the absolute label offset, not the relative offset. So on those words neither the seg_sync words nor the relocation table equal `lab.obj.v1` as §3/§5 specify. All 11 DO ends in the A8 kernels are of this kind. Which comparison rule should the G4p gate use? For example: resolve asm21k type-6 internal rows to lbl − site and drop them, or compare linked images only.
  - **Q-G4-2 (§3 "an absolute internal reference uses the symbol `sync` with the label offset as addend"):** asm21k names the label itself, and its field = label value + k. The field equals the §3 addend only when seg_sync is the object's first section and `sync` is at word 0. Is a normalisation (label → `sync`, addend = field − value(sync)) acceptable for §5's "symbol" equality?
  - **Q-G4-3 (object-wide numbering):** s_vaddr and symbol values continue across sections of both spaces (r04: a DM section first puts seg_sync at 8, `sync` = 8, every internal field +8). Please confirm that `--module` `.s` files contain seg_sync only, or only as the first section. Otherwise asm21k fields are offset against §3.
  - **Q-G4-4 (§3 "a symbol in any other field … is rejected"):** asm21k accepts several such forms **silently with no relocation**: extern difference `DM(_priv - input0)` → 0; `LSHIFT … BY _priv` → 1; `LCNTR = _priv` → 0; Type 9 `JUMP (PC, ret_sync), compute` → RELADDR 0 − site; forward label difference → 0. It also relocates `MODIFY(I7, _priv)` (type 3) and `PM(_priv)` (type 2). It rejects only symbol + symbol, symbol × k and symbols in the 6-bit Type 4 field. The gate therefore cannot rely on asm21k to reject such forms. Lab-asm must reject them itself. Should the coordinator add negative `.s` cases for lab-asm?
  - **Q-G4-5 (externs in PC-relative fields):** `JUMP/CALL (PC, ext)` and `DO ext UNTIL LCE` give type 6 against the extern (addend 0). §1 lists type 6 as a loader type, while §3 forbids it. Should lab-asm reject these forms (they are outside §2's emission) or emit type 6?
  - **Q-G4-6 (undeclared names, §3 "an undeclared name is rejected"):** a21000 turns any undeclared name into an extern silently (`asm/reloc.c:73-79`). Only ld21k reports it. Any misspelled register or slot in a `--module` `.s` would pass asm21k.
  - **Q-G4-7 (addend range):** §3 says "two's complement in the field width" but sets no range. asm21k wraps 24-bit addends modulo 2^24 and 32-bit ones modulo 2^32, except that 0x100000000 saturates to 0xFFFFFFFF. ld21k does not check overflow. Should lab-asm reject addends outside the signed field range?
  - **Q-G4-8 (externs list):** asm21k drops `.EXTERN` names that are never used from the symbol table. §2 says `.EXTERN` lists only used names, and §3 `externs` does not say. Please confirm that `externs` = the used names, so that the lists compare equal.
  - Agreements: types 2/3 for externs and the field = addend rule for undefined symbols (= §1/§3); sym.value + addend for defined symbols (= §1); ≤ 1 relocation per word, sorted (= §3); `sync` `.GLOBAL` = C_EXT at 0.
- **Evidence:** tables TEST; relocation rules OBS of g21k (`asm/action.c` :749-760, :789-799, :827-837, :864-880, :900-915, `asm/reloc.c` :41-90, cited, not copied); §1 loader facts are DOC-3P from the coordinator and were **not** exercised by this lane (no loader run).
- **Uncertainty:** these are conventions of a 1997 21020/2106x toolchain (A-1), not of the Pulsar loader. The DM word layout (5 bytes, value in bits 39:8) and the object-wide numbering are OBS from these objects only. The listing-based `line`/`text` columns are `-` for DM `.VAR` rows.
- **Blockers:** none. The sharc-kc `--module` outputs are not yet available, so the gate comparison itself has not been run.
- **Next checks:** when `experimental/llvm-sharc/expected/module/*.s` lands, run `reloc_table.sh` (command above) and diff against lab-asm `lab.obj.v1` under the rule chosen for Q-G4-1/2. Add negative lab-asm cases for Q-G4-4…7.

## sharc-kc `--module` tables (G4-A1/G4-A2 follow-up, coordinator): TEST, 2026-12-28

- **Base.** `git merge --ff-only 0543aca` fast-forwarded lab/g21k from 76f0caf to main `0543aca`. The answers to Q-G4-1…8 are in MODULE-PACKAGING.md §6 (G4-A1) and §7 (G4-A2).
- **Paths changed** (all under `research/g21k/`):
  - new: `fixtures/reloc_kmod_link/{kmod_lab.ach,kmod_stub.asm}` (original stub; the R17 stub lacked _out4…_out6 and had too few _priv words), `build/assemble_kmod.sh`;
  - outputs: `fixtures/reloc_kmod_{status,words,relocs,symbols,linked}.tsv` (same columns as reloc_g4_*);
  - edited: `tests/check_reloc.py` (table sets g4/kmod, modes `kmod-{fixture,consistency,findings}`), `CMakeLists.txt` (`research.g21k.kmod.*`), `build/run_all.sh` (runs `assemble_kmod.sh` last), BUILD, TEST-RESULTS (R18), this file. No module source was copied into the repo.
- **Commands:** `research/g21k/build/assemble_kmod.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>`: exit 0, 5 tables same on rerun. `python3 -B -I research/g21k/tests/check_reloc.py . kmod-{fixture,consistency,findings}`: 3/3 pass. `LAB_G21K_BUILD=… kmod-fixture` reruns g21k and passes. `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: **444/444 passed** (3 skipped by design), including `research.g21k.kmod.*` and `research.g21k.reloc.*`.
- **Results.** **29/29 kernels: asm21k ok, 0 warnings, 0 rejects, 29/29 linked.** No source is rejected or warned on. 453 words, 237 relocations, all of them link_check agree. Extern relocations: type 3 ×195 and type 2 ×29 (`ret_sync`). Internal relocations: type 6 ×11 and type 2 ×2 (clip_knee_abs), all against local labels with addend 0. Under G4-A1 these internal rows are compared only at the linked level. Per-kernel counts are in TEST-RESULTS R18.
- **Observations (no question):** the entry symbol is `<kernel>_sync`, not `sync`, and clip_knee and clip_knee_abs share `clip_knee_sync`. §3 allows "<global label>", but §4 names the STAT symbol `sync`; that symbol is the module writer's, so asm21k is not involved. The undefined symbols equal the `.EXTERN` names in all 29 files, and nothing is unused or undeclared.
- **Evidence:** TEST (tables, link check); OBS of g21k as in the G4 section.
- **Uncertainty:** the stub addresses are arbitrary. The G4-A1 rule's "two different seg_sync bases" check needs a second link, which is not done here; only base 0x9000 was used.
- **Blockers:** none.
- **Next check:** the coordinator can diff `reloc_kmod_relocs.tsv` extern rows (word, type, symbol, field) against lab-asm `lab.obj.v1`, and compare `reloc_kmod_linked.tsv` with lab.obj.v1 relocated against the same stub values (seg_sync 0x9000). A second base needs another `.ach` (a one-line change in a copy of `kmod_lab.ach`).

## delayv update (G4-A4, coordinator): TEST, 2026-12-28

- **Base.** `git merge --ff-only fbf4153` (integration "Merge lab/llvm 83ac948 (G4-A4 delayv param routing)"). Paths changed: `fixtures/reloc_kmod_*.tsv` (regenerated), TEST-RESULTS R18 (update bullet), this file. The stub is unchanged: its `_priv` region has 512 words, and delayv needs 19.
- **Command:** `research/g21k/build/assemble_kmod.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>`, then the tables were copied to fixtures. A rerun with `LAB_G21K_BUILD` set (`kmod-fixture`) gives byte-identical tables.
- **Results.** 30/30 kernels ok, 0 warnings, 0 rejects, 30/30 linked. 479 words, 253 relocations, all link_check agree. **delayv: ok, 0 warnings, no reject, linked; 26 words, 16 relocations, all extern:** type 3 ×15 (`input0`…`input3` ×1 each, `_out0` ×1, `_priv` + 0 ×2, + 16 ×4, + 17 ×2, + 18 ×2) and type 2 ×1 (`JUMP ret_sync`). It has no internal relocations. The other 29 kernels' rows are unchanged.
- **Tests:** `research.g21k.kmod.{fixture,consistency,findings}` pass; `scripts/test.sh` result is below.
- **`scripts/test.sh` (`CC=gcc-13 CXX=g++-13 LAB_JOBS=4`): 454/456 passed, 4 skipped by design, 2 failed. Neither failure is in this lane, and both come from delayv.s arriving at fbf4153:**
  - `integration.g4.reloc.kmod` fails with "FAIL delayv: lab-asm accepted a source outside the comparable set". `delayv` is missing from the COMPARABLE list in `integration/CMakeLists.txt:308-311`, which the coordinator owns. Run by hand with that list + `delayv`, `integration/g4_reloc.py build/assembler/lab-asm experimental/llvm-sharc/expected/module research/g21k/fixtures reloc_kmod <list>,delayv` passes: "delayv: 26 words, 16 extern relocations equal; linked equal at 9000, 8a37 and ld21k", 240 extern relocations in total, and both negative controls fail all 30 sources.
  - `module.kmod.build` fails with "delayv.s: llvm --module source missing from modules.tsv" (`module/tests/test_kmod.py:141`). This belongs to the module lane: `module/kernels/modules.tsv` needs a delayv row.
  - `research.g21k.kmod.{fixture,consistency,findings}` and `research.g21k.reloc.*` all pass.

## Contract v0.11 MODE1 stores (D-033, coordinator): TEST, 2026-12-28

- **Base.** lab/g21k at main `8801cce` (no merge needed). Inputs: AGENTS.md, D-018, D-033, `include/lab/DOMAIN_V11.md` §1, `include/lab/contract_v11.hpp`; TR p. A-63 (Type 14), pp. A-65/A-66 (Type 15), Table A-5 (pp. A-19…A-22) and Table A-9 (p. A-25), from `pdftotext -layout` of `~/sharc-manuals/3789835185494138226006565L_book_tr.pdf`.
- **Paths changed** (all under `research/g21k/`):
  - new: `fixtures/v11/*.s` (33 original one-instruction-form probes: `m01…m08` contract forms, `c01…c10` neighbours, `x01…x15` TR-excluded spellings), `build/assemble_v11.sh`, `build/v11_mode1.py` (TR-only field decode, plus the `tr_check.py` word), `tests/check_v11.py`;
  - outputs: `fixtures/v11_mode1_{status,words,relocs,symbols,linked,fields}.tsv` (the first five in the `reloc_coff.py` layout; linked against the G4 stub `fixtures/reloc/link`, seg_sync 0x9000, `_out0` = 0xC010);
  - edited: `CMakeLists.txt` (`research.g21k.v11.{fixture,consistency,fields,findings}`), `build/run_all.sh` (runs `assemble_v11.sh` last), BUILD (1 line), REPORT ("Contract v0.11 MODE1 stores", the findings note), TEST-RESULTS (R19) and this file. No g21k code was copied.
- **Commands:**
  - `research/g21k/build/assemble_v11.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>`: exit 0; a second fresh run reports all 6 tables "same";
  - `python3 -B -I research/g21k/tests/check_v11.py . {fixture|consistency|fields|findings}`: 4/4 pass; `LAB_G21K_BUILD=…/build-m32 … fixture` reruns g21k and passes; hand-mutated tables (one word, one fields row) fail consistency, fields and findings;
  - `CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: **472/472 passed, 0 failed** (14 skipped by design: module upstream/fork/rack and studio-kit rehearsals), including `research.g21k.v11.*`.
- **Words (OBS of asm21k; linked where relocated):**
  - `DM(0xC106)=MODE1;` → `117b0000c106` (Type 14, G 0, D 1, UREG 0x7B, ADDR 0xC106)
  - `DM(0xC106,I7)=MODE1;` → `af7b0000c106` (Type 15, G 0, I 7, D 1, UREG 0x7B, DATA 0xC106)
  - `DM(0,I0)=MODE1;` → `a17b00000000`; `DM(0xFFFFFFFF,I7)=MODE1;` → `af7bffffffff`
  - `DM(_out0,I7)=MODE1;` → object `af7b00000000`, **r_type 3 R_ADDR32, field 31:0, against C_EXT undefined `_out0`, field = addend 0**; ld21k → `af7b0000c010` (link_check agree). Also `DM(_out0)=MODE1;` → `117b00000000` / `117b0000c010`, `DM(_out0+1,I7)=MODE1;` → `af7b00000001` / `af7b0000c011`.
  - neighbours: `DM(0xC106)=MODE2;` `117a0000c106`, `DM(0xC106)=ASTAT;` `117c0000c106`, `DM(0xC106,I7)=R1;` `af010000c106`, `MODE1=DM(0xC106);` `107b0000c106`; further `MODE1=DM(0xC106,I7);` `ae7b0000c106`, `PM(0xC106)=MODE1;` `137b0000c106`, `PM(0xC106,I8)=MODE1;` `b17b0000c106`, `DM(I7,M7)=MODE1;` `5ffebd800000` (Type 3), `MODE1=0x00010000;` `0f7b00010000`, `DM(5,I7)=MODE1;` `af7b00000005` (Type 15, not Type 4).
  - `DM(0xC106,Ik)=MODE1;` k = 0…7: `a17b…`, `a37b…`, …, `af7b0000c106` (I = bits 43:41).
- **TR agreement: asm21k agrees with the TR on G, D, I and UREG of every word** (33/33 decoded from TR bit positions; 28/28 words `tr_check.py` can build are equal, 0 disagree). The words match DOMAIN_V11 §1 and contract_v11.hpp. No disagreement, so there is nothing to stop on.
- **asm21k accepts what the TR forbids** (0 warnings, links): operands above 2³²−1 saturate to 0xFFFFFFFF (`DM(0x100000000)=MODE1` and `DM(0x10000C106)=MODE1` → `117bffffffff`; Type 15 → `af7bffffffff`; `asm/lex_yy.c:134` `sscanf("%lx")` into a 32-bit long); negative operands become two's complement (`DM(-1)=MODE1` → `117bffffffff`, `DM(-1,I7)=MODE1` → `af7bffffffff`). TR A-63/A-65 give 0…2³²−1. For Type 15, −1 is the same mod-2³² modifier (DOMAIN_V9), so only Type 14 negatives and the saturations are real departures.
- **asm21k rejects all 10 TR-excluded spellings tried** (DM with I8/I15, PM with I7, IF on Type 14/15, compute on Type 14/15, `DM(I7,<imm>)=MODE1`, M as index, `(DB)`). Among these forms it rejects nothing the TR allows.
- **D-018:** not triggered. These are plain direct/indirect transfers, the only symbol is a declared extern, and there is no PC-relative field.
- **Evidence:** words, relocations, rejects and saturation: OBS/TEST of g21k (route 2, two fresh runs). Field positions and Table A-9: DOC (TR, pdftotext layout, U1). The saturation cause is OBS of the g21k lexer on an ILP32 glibc build; LP64 routes were not run. Execution of a MODE1 store is **not** evidenced by this lane.
- **Uncertainty:** the TR has no plain D entry in Table A-5; read 0 / write 1 comes from DMD/PMD (as since v0.9), and asm21k agrees. The Type 15 I-field / DAG pairing (Ia = I0…7 for DM) comes from the syntax and G text, not a table. Decimal operands above 2³¹−1 (`atol`, `lex_yy.c:146`) were not probed.
- **Blockers:** none.
- **Next checks:** the decoder lane can diff its v0.11 words against `v11_mode1_fields.tsv` (`m*` rows and `c10_small_data` are `ok` mode1_store(_abs), `c03_r1_i7` is the v0.9 `ok` dm_store, and the other `c*` rows are `unsupported`). The lab assembler must range-check `<addr32>` / `<data32>` itself, since asm21k saturates silently. HV of MODE1 stores is the T2b read-back module (D-033), not this lane.

## D-040 probe-ext P1–P5 (T3 round 3, coordinator): OBS, 2026-12-29

- **Base.** `git merge --ff-only 27281e1` (`coord/t3r3`, "D-040 T3 round 3: PROBE-EXT.md"), on top of lab/g21k `f179cf8`. The fast-forward succeeded.
- **Inputs:**
  - AGENTS.md, SPEC.md, `include/lab/PROBE-EXT.md` and D-040;
  - this lane's v0.11 tooling;
  - the TR, pp. A-33, A-42, A-48…A-51, A-60, A-63 and A-65 (`pdftotext -layout`).
- **Independence:** `assembler/` was not read and lab-asm was not run. One exception: a `grep SKIP_RETURN_CODE` over all CMakeLists printed a single CTest-property line from `assembler/CMakeLists.txt`. It contains no encoding.
- **g21k:** `sergev/g21k` `4a1ac30113973f051941b1b6a4645f8eb1622011`, route-2 build `<projects>/sharc-lab-external/g21k/runall/build-m32` (`a21000` sha256 `17ba9bfd6ea5a7f3…`). It was read only, and nothing was written into `sharc-lab-external/`.
- **Paths changed** (all under `research/g21k/`):
  - new:
    - `build/gen_probe_ext.py` (the probe generator, with `--check`);
    - `fixtures/probe_ext/*.s` (108 original probes, generated);
    - `build/assemble_probe_ext.sh`;
    - `build/probe_ext.py` (TR-only decode, TR word and departures);
    - `tests/check_probe_ext.py`.
  - outputs: `fixtures/probe_ext_{status,words,relocs,symbols,linked,fields,departures}.tsv`. **The fixture is `fixtures/probe_ext_words.tsv`, with 529 word rows.** Of these, 261 are P1–P5 form rows, 197 are NOP fillers that set label distances, and 71 are neighbour or negative words.
  - edited:
    - `CMakeLists.txt` (`research.g21k.probeext.{probes,fixture,consistency,fields,findings}`, SKIP_RETURN_CODE 77);
    - `build/run_all.sh` (it now runs `assemble_probe_ext.sh` last);
    - BUILD.md (1 line);
    - REPORT.md ("Probe-ext");
    - TEST-RESULTS.md (R20);
    - this file.
- **Exact asm21k invocation**, per probe K in one `--network none` container `sharc-lab-g21k-multilib:1` (`build/reloc_table.sh`):
  1. `ADI_DSP=/o/adi asm21k -pp K.s`, then `cp K.cpp K.is`;
  2. `timeout 20 a21000 -adsp21060 -l -o K.obj K.is`;
  3. `cdump K.obj`;
  4. `ld21k -a reloc_lab.ach -o K.exe K.obj reloc_stub.obj`.
- **Commands:**
  - `research/g21k/build/assemble_probe_ext.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>`: run twice from fresh directories, and all 7 tables "same";
  - `python3 -B -I research/g21k/tests/check_probe_ext.py . {probes|fixture|consistency|fields|findings}`: 4 pass, and `fixture` exits 77 without the toolchain. With `LAB_G21K_BUILD=…/build-m32`, `fixture` passes ("all 7 tables byte-identical"). Hand mutations fail as expected: one word in `probe_ext_words.tsv` (consistency, fields and findings fail), one agree cell in fields (fields fails), and one edited probe source (probes fails).
- **`CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 100% passed, 0 failed out of 542** (521 run and passed, 21 skipped). The skips are 20 by design (module upstream/fork/rack, studio-kit rehearsals) plus `research.g21k.probeext.fixture`, which exits 77 because `LAB_G21K_BUILD` is unset. `research.g21k.probeext.{probes,consistency,fields,findings}` pass.
- **Results:** 261/261 form rows are equal to the lane's TR encoder, with 0 DISAGREE and no reserved bit set. The field layouts, relocations and departures are in REPORT.md "Probe-ext". These are the departures:
  - decimal ≥ 2³¹ → 0x7FFFFFFF (TR-valid values; new);
  - hex > 2³²−1 → 0xFFFFFFFF;
  - negative Type 14 addresses accepted;
  - `-2147483649` → 0x80000001;
  - P2 numeric RELADDR wraps mod 64 (labels out of range are rejected);
  - P2 to an extern or an undeclared label → RELADDR 0 with no relocation (the undeclared case even links);
  - ELSE without IF accepted;
  - P5 `(PC, n)` wraps at 24 bits;
  - undeclared names become implicit externs (`DO nowhere`, and `MODIFY (I0, M16)` → Type 19 with symbol `M16`);
  - the label `b0:` hangs a21000.

  No TR-valid form was rejected.
- **Surprise relative to PROBE-EXT "PC-relative labels resolved at assembly":** asm21k resolves P2 labels at assembly but emits **R_PCRLONG for P5**. Its object field is the label's section offset, and the linked field is label − DO address. That is the same as do_lce (v0.7/G4). Compare lab-asm P5 words with `probe_ext_linked.tsv`, not with the object words.
- **Evidence:**
  - OBS/TEST of asm21k: words, relocations, rejects and departures;
  - DOC: TR field positions;
  - OBS of the ILP32 lexer: the cause of the decimal saturation (`asm/lex_yy.c:146` `atol`).

  No execution is evidenced.
- **Uncertainty:**
  - Table A-5 has no plain D entry, so D read 0 / write 1 is read from DMD/PMD, as since v0.9.
  - The P2 RELADDR base (the jump's own address) is D-023. Type 13's base is stated by TR A-60.
  - The 20 s hang is timeout-bounded and appears in two runs. Its message prefix is stable.
  - Only route 2 was run; routes 1 and 3 were not rerun.
  - `tr_check.py` misses IF on Type 14. `probe_ext.py` covers this, and the gap is noted in REPORT.
- **Blockers:** none. No disagreement between asm21k and the TR, so nothing to stop on.
- **Next check:** the coordinator diffs lab-asm `--probe-ext` words against `probe_ext_fields.tsv`, using column `linked` for relocated rows. It also checks that lab-asm rejects every `x_` text, including those asm21k accepts.

## D-045 probe-ext P1 IRQ stores (T3 round 5, coordinator): OBS, 2026-12-30

- **Base.** `git merge --ff-only main` (`7b5583a`, "D-045: T3 round 5 plan; PROBE-EXT P1 extended to stores of IMASK, IRPTL, IMASKP") from lab/g21k `8302d7c`.
- **Inputs:** AGENTS.md, `include/lab/PROBE-EXT.md`, this file; TR Table A-9 p. A-26, Type 14 p. A-63, Type 15 pp. A-65/A-66 (`pdftotext -layout`).
- **Independence:** `assembler/` was not read and lab-asm was not run (the ASTAT/STKY/MODE1 anchors are compared with this lane's own D-040 and v0.11 asm21k tables).
- **g21k:** as D-040 (`4a1ac30`, route-2 build `<projects>/sharc-lab-external/g21k/runall/build-m32`, image `sharc-lab-g21k-multilib:1`, `--rm --network none`, no pull). Nothing written into `sharc-lab-external/`.
- **Paths changed** (all under `research/g21k/`):
  - new: `build/gen_probe_ext_irq.py`, `fixtures/probe_ext_irq/*.s` (22 probes), `build/assemble_probe_ext_irq.sh`, `build/threeway.py`, `tests/check_probe_ext_irq.py`;
  - outputs: `fixtures/probe_ext_irq_{status,words,relocs,symbols,linked,threeway,fields,departures}.tsv`. **The fixture is `fixtures/probe_ext_irq_words.tsv`** (same columns as `probe_ext_words.tsv`, 111 rows: 87 P1 form rows, 24 neighbour/negative rows; `form` in `probe_ext_irq_fields.tsv` marks P1 rows `p1`, loads and other neighbours `nbr`);
  - edited: `CMakeLists.txt` (`research.g21k.probeextirq.{probes,fixture,consistency,fields,findings}`), `build/run_all.sh`, BUILD.md, REPORT.md ("Probe-ext IRQ stores"), TEST-RESULTS.md (R21), this file.
- **Commands:** `research/g21k/build/assemble_probe_ext_irq.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>` twice: all 8 tables "same". `python3 -B -I research/g21k/tests/check_probe_ext_irq.py . {probes|consistency|fields|findings}` pass; `fixture` passes with `LAB_G21K_BUILD` and exits 77 without. Hand mutations: one listing word in the threeway table (consistency fails), one word in fields (fields fails).
- **Results:** 87/87 P1 rows equal the TR word (0 DISAGREE, no reserved bit); 111/111 words agree object = cdump = listing; 12/12 R_ADDR32 link_checks agree. Key words: `DM(0xC106)=IRPTL;` `11790000c106`, `=IMASK;` `117d0000c106`, `=IMASKP;` `117f0000c106`; `DM(0x1,I7)=IRPTL;` `af7900000001`, `=IMASK;` `af7d00000001`, `=IMASKP;` `af7f00000001`. One departure: `DM(0x100000000)=IMASK;` saturates to `117dffffffff` (as D-040).
- **Evidence:** OBS/TEST of asm21k (words, relocations, rejects); DOC: TR field positions and UREG codes. No execution is evidenced.
- **Uncertainty:** D = 1 for a write is read from DMD/PMD (Table A-5 has no plain D entry), as since v0.9; asm21k agrees. Only route 2 was run. The D-040 docstring of `build/probe_ext.py` cites Type 15 as A-65; its opcode figure is on A-66 (no effect on any word).
- **Blockers:** none; no disagreement between asm21k and the TR reading.
- **Next check:** the coordinator diffs lab-asm `--probe-ext` words for these forms against `probe_ext_irq_fields.tsv` (column `linked` for the `_out0` rows) and checks that lab-asm rejects the loads and the `x_irq_*` texts.
- **`CC=gcc-13 CXX=g++-13 LAB_JOBS=4 bash scripts/test.sh`: 100% passed, 0 failed out of 606**; the only new skip is `research.g21k.probeextirq.fixture` (77, `LAB_G21K_BUILD` unset).

## D-051 IF SZ / IF NOT SZ (contract v0.16, coordinator): OBS/TEST, 2026-12-30

- **Base.** `git merge --ff-only main` fast-forwarded lab/g21k from `b2f0227` to main `4c7f2f2` (D-051).
- **Inputs:** AGENTS.md, `include/lab/DOMAIN_V16.md` s.2, this file; the `text` column only of the assembler lane's
  `<projects>/sharc-lab-workers/assembler/assembler/V16_SZ_WORDS.tsv` (read only, assembler worktree `0ffca4c`). Its
  `word` column was read only after `fixtures/v16_sz_words.tsv` had been produced, for the comparison.
- **g21k:** as D-045 (route-2 build `<projects>/sharc-lab-external/g21k/runall/build-m32`, image
  `sharc-lab-g21k-multilib:1`, `--rm --network none`, no pull). Nothing written into `sharc-lab-external/`.
- **Paths changed** (all under `research/g21k/`):
  - new: `build/gen_v16sz.py`, `fixtures/v16sz/*.s` (40 one-line probes), `build/assemble_v16sz.sh`,
    `build/v16sz_tsv.py`, `build/v16sz_compare.py`, `tests/check_v16sz.py`;
  - output: **`fixtures/v16_sz_words.tsv`** (columns `id kind text asm_text status warnings message word reloc cond`;
    `kind` pos 26 / neg 2 = the assembler table's ids and texts, nbr 12 = this lane's controls);
  - edited: `CMakeLists.txt` (`research.g21k.v16sz.{probes,fixture,fields,compare}`), `build/run_all.sh`, BUILD.md,
    REPORT.md ("IF SZ / IF NOT SZ"), TEST-RESULTS.md (R22), this file.
- **Commands:**
  - `research/g21k/build/assemble_v16sz.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>` twice: "same";
  - coordinator rerun of the comparison: `python3 -B -I research/g21k/build/v16sz_compare.py
    research/g21k/fixtures/v16_sz_words.tsv <projects>/sharc-lab-workers/assembler/assembler/V16_SZ_WORDS.tsv`
    (exit 0 iff all pos rows equal), or `LAB_V16SZ_TABLE=<that file> python3 -B -I research/g21k/tests/check_v16sz.py . compare`.
    After the assembler branch is merged, CTest `research.g21k.v16sz.compare` reads `assembler/V16_SZ_WORDS.tsv` itself;
  - hand mutations: one lab-asm word changed → `compare` fails naming the row; one control word changed → `fields` fails;
  - `CC=gcc-13 CXX=g++-13 LAB_JOBS=24 bash scripts/test.sh`: **100% passed, 0 failed out of 677**; new skips
    `research.g21k.v16sz.fixture` (77, `LAB_G21K_BUILD` unset) and `research.g21k.v16sz.compare` (77, table not on main);
    both pass when given the toolchain / the table.
- **Results:**
  - **26/26 pos rows equal lab-asm's words, 0 different.** COND bits 37:33 are 0x08 (SZ) and 0x18 (NOT SZ) on every row.
  - **Adaptations: none.** asm21k accepted all 40 texts verbatim, 0 warnings.
  - **Negatives (data; v0.16 still refuses both):** `DO end1 UNTIL SZ;` accepted → `0e1000000000` (Type 13, TERM 0x08;
    `end1` undeclared, made an implicit extern with R_PCRLONG, the known g21k behaviour). `IF SV R5 = PASS R6;` accepted →
    `010e00021560` (COND 0x07).
  - Controls: 12/12 IF EQ / NE / NOT SV twins differ from their SZ twin in bits 37:33 only (EQ 00, NE 10, NOT SV 17).
- **Evidence:** OBS/TEST of asm21k (words, relocation); DOC: COND codes (UM Table 3-4, TR Table A-2) and the 37:33 field
  position. No execution is evidenced (when sz is set is DOMAIN_V16 s.2's concern, not this lane's).
- **Uncertainty:** only route 2 was run. The comparison is against the assembler worktree's file at `0ffca4c`; a later
  edit of that table needs a rerun.
- **Blockers:** none.
- **Next check:** the coordinator reruns `v16sz_compare.py` after merging lab/assembler; `research.g21k.v16sz.compare`
  then runs in every gate.

## D-053 MODE1 load, BIT SET/CLR MODE1 (contract v0.17, coordinator): OBS/TEST, 2026-12-31

- **Base.** `git merge --ff-only main` fast-forwarded lab/g21k to main `af5c506` (D-053).
- **Inputs:** AGENTS.md, D-053, D-051 (v16sz as the template), `include/lab/DOMAIN_V17.md` s.1; TR p. A-19 (BOP, SREG),
  pp. A-24…A-26 (universal register codes, Table A-9), p. A-63 (Type 14), pp. A-71/A-72 (Type 18; the A-72 figure was
  also checked on the rendered page).
- **g21k:** as D-051 (route-2 build `<projects>/sharc-lab-external/g21k/runall/build-m32`, image
  `sharc-lab-g21k-multilib:1`, `--rm --network none`, no pull). Nothing written into `sharc-lab-external/`.
- **Paths changed** (all under `research/g21k/`):
  - new: `build/gen_v17mode1.py`, `fixtures/v17mode1/*.s` (33 one-line probes), `build/assemble_v17mode1.sh`,
    `build/v17mode1_tsv.py`, `build/v17mode1_compare.py`, `tests/check_v17mode1.py`;
  - output: **`fixtures/v17_mode1_words.tsv`** (columns `id kind text status warnings message word type bop b36 reg
    reg_name imm tr_word tr_agree`; `kind` pos 10 / enc 12 / ref 3 / neg 8);
  - edited: `CMakeLists.txt` (`research.g21k.v17mode1.{probes,fields,compare}`), `build/run_all.sh`,
    `build/tr_check.py` (comment only: SREG 35:32, bit 36 blank), BUILD.md, REPORT.md, TEST-RESULTS.md (R23), this file.
- **Commands:**
  - `research/g21k/build/assemble_v17mode1.sh <projects>/sharc-lab-external/g21k/runall/build-m32 <fresh dir>` twice:
    "same";
  - `python3 -B -I research/g21k/tests/check_v17mode1.py . {probes|fields|compare} [LAB_ASM]`;
  - hand mutations: one word bit changed in the table → `fields` fails naming the row and field; a mock lab-asm with
    one wrong word / accepting the neg rows → `compare` fails naming the rows; refusing the enc rows → passes;
  - `LAB_JOBS=24 bash scripts/test.sh` (Debug): **100% passed, 0 failed out of 746**; new skip
    `research.g21k.v17mode1.compare` (77, lab-asm has no `--contract 17` yet). A fresh Release build (CC/CXX gcc-13,
    `-DCMAKE_BUILD_TYPE=Release`, scratch tree): 0 compiler warnings, ctest 746/746 passed, same skips.
- **Words (OBS of asm21k, 0 warnings, 0 relocations, 33/33 equal the `tr_check.py` TR word):**

  | text | word |
  |---|---|
  | `MODE1 = DM(0xC106);` (also `MODE1=DM(0xC106);`) | `107b0000c106` |
  | `MODE1 = DM(0x0);` / `DM(0x0000C010)` / `DM(0x12345678)` / `DM(0xFFFFFFFF)` | `107b00000000` / `107b0000c010` / `107b12345678` / `107bffffffff` |
  | `BIT SET MODE1 0x00010000;` (also `0x10000`) | `140b00010000` |
  | `BIT CLR MODE1 0x00010000;` (also `0x10000`) | `142b00010000` |
  | `BIT SET MODE1 m;`, m = 0, 1, 0x1000, 0x14FC, 0x80000000, 0xA5A5A5A5, 0xFFFFFFFF | `140b` ‖ m |
  | `BIT CLR MODE1 m;`, m = 0, 1, 0x14FC, 0x5A5A5A5A, 0xFFFFFFFF | `142b` ‖ m |
  | ref `DM(0xC106) = MODE1;` / `DM(0x0)` / `DM(0xFFFFFFFF)` | `117b0000c106` / `117b00000000` / `117bffffffff` |
  | neg `BIT TGL MODE1 0x00010000;` | `144b00010000` |
  | neg `BIT TST MODE1 0x00010000;` | `148b00010000` |
  | neg `BIT XOR MODE1 0x00010000;` | `14ab00010000` |
  | neg `BIT SET MODE2 0x00010000;` / `BIT CLR MODE2 0x00010000;` | `140a00010000` / `142a00010000` |
  | neg `MODE1 = DM(0xC106, I7);` (Type 15) | `ae7b0000c106` |
  | neg `MODE1 = 0x00010000;` (Type 17) | `0f7b00010000` |
  | neg `MODE1 = PM(0xC106);` (Type 14, G 1) | `127b0000c106` |

- **SREG and BOP.** asm21k writes bits 39:32 as `bop << 5 | sreg & 0xF` (`asm/assemble.c` `instr_type20`): BOP 39:37,
  bit 36 = 0, SREG 35:32. **MODE1 SREG = 0xB** (MODE2 0xA). **BOP Set 000, Clear 001** (Toggle 010, Test 100, XOR 101).
  The encoding is independent of the mask.
- **TR agreement: no disagreement.** TR p. A-19 BOP codes are the same five values. The rendered A-72 figure has BOP
  39:37, an unlabelled bit 36, SREG 35:32 and DATA 31:0. TR p. A-19 gives SREG as "0–15 (see Universal Register
  Codes on page A-24)"; MODE1 is column 0111, row 1011 of Table A-9 (p. A-26; UREG 0x7B, the v0.11 code), so the
  SREG is its low nibble 0xB. That nibble rule is a reading of the TR (it has no separate SREG table), and asm21k
  agrees with it here and for ASTAT 0xC and STKY 0xE (R1). Type 14 load: G 0, D 0 (read), UREG 0x7B, TR p. A-63.
- **`compare` (lab-asm).** `research.g21k.v17mode1.compare` gets `$<TARGET_FILE:lab-asm>` and runs
  `lab-asm --contract 17 --format words -` on every row: pos and ref must give asm21k's word; enc may be refused (the
  DOMAIN_V17 s.2 mask rule is an execution rule) but if accepted must give asm21k's word; neg must be refused. **It
  skips (77) with "lab-asm does not accept --contract 17 yet" while lab-asm answers `--contract 17` with a usage
  error**, which is the case on main `af5c506`. It runs by itself once the assembler lane's `--contract 17` is merged.
- **Evidence:** OBS/TEST of asm21k (words, two fresh runs); DOC: TR field positions and codes. No execution is
  evidenced (effect latency and RND32 rounding are DOMAIN_V17 s.3 / HV-rnd32-*).
- **Uncertainty:** only route 2 was run. The SREG nibble rule is a reading, not a sentence of the TR (see above).
- **Blockers:** none.
- **Next check:** after lab/assembler with `--contract 17` is merged, the coordinator confirms
  `research.g21k.v17mode1.compare` passes rather than skips. The decoder lane can use the neg rows as `unsupported`
  fixtures and the pos/enc rows as `bit_set_mode1` / `bit_clr_mode1` / `mode1_load_abs` words.
