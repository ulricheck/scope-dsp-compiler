# HANDOFF — lab/g21k (g21k research lane, PROJECT-UPDATE-v1.2)

- **Base commit:** main `9feb29c` (worktree `/home/ecku/projects/sharc-lab-workers/g21k`). `decoder/cases_v2.tsv` was compared at main `590ac4f` (read with `git show`, not merged).
- **Paths changed:** `research/g21k/` only. Contents: REPORT, BUILD, ISA-COMPATIBILITY, LICENSE-REVIEW, TEST-RESULTS, HANDOFF, `build/` and `fixtures/`.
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
