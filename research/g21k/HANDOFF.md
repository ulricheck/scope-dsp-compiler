# HANDOFF — lab/g21k (g21k research lane, PROJECT-UPDATE-v1.2)

- **Base commit:** main `9feb29c` for the original task. The A8 follow-up was fast-forwarded to main `0f0f78c` (worktree `/home/ecku/projects/sharc-lab-workers/g21k`). `decoder/cases_v2.tsv` was compared at main `590ac4f` (read with `git show`, not merged).
- **Paths changed:** `research/g21k/` only (the follow-up adds `build/assemble_a8.sh`, `build/a8_tsv.py`, `fixtures/a8/`, `fixtures/a8_words.tsv` and `fixtures/a8_check.tsv`). Contents: REPORT, BUILD, ISA-COMPATIBILITY, LICENSE-REVIEW, TEST-RESULTS, HANDOFF, `build/` and `fixtures/`.
- **External, untracked state:** `/home/ecku/projects/sharc-lab-external/g21k/` holds `src/` (sergev/g21k @ 4a1ac30), build trees, results and `runall/`.
- **Docker images created:** `sharc-lab-g21k-multilib:1`, `sharc-lab-g21k-i386:1` and `sharc-lab-g21k-gcc:1`. Public bases pulled: `ubuntu:24.04` and `i386/debian:bookworm`. Every container was run with `--rm`, so none remain.

## Commands

```bash
LAB_JOBS=4 research/g21k/build/run_all.sh /home/ecku/projects/sharc-lab-external/g21k/src \
    /home/ecku/projects/sharc-lab-external/g21k/runall /home/ecku/projects/sharc-lab 590ac4f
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

- **Command:** `research/g21k/build/assemble_a8.sh /home/ecku/projects/sharc-lab-external/g21k/runall/build-m32 experimental/llvm-sharc/expected <fresh dir>`. Rerunning gives byte-identical tables.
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

1. **Coordinator:** add a CTest that reads `fixtures/asm21k_words.tsv` and checks the supported rows through `lab::decode` (no g21k needed at test time).
2. Extend the fixtures whenever G3/G4 add an instruction form, and regenerate via `run_all.sh`.
3. **G4:** lint rules for 21065L-invalid forms that g21k accepts (REPORT option A).
4. Compare A5/A6 module captures with ADI-COFF before assuming any relation.
