# Coordinator ledger

Initial state 2026-12-26: G0 scaffold supplied, no attached hardware assumed,
STUDIOPC snapshot only. No native instruction, reconstructed algorithm or
measured timing is claimed beyond the entries below.

|Lane|Base SHA|Tip SHA|Tests / environment|Evidence|Blocker / next step|
|---|---|---|---|---|---|
|Coordinator|1abe375|main (G2 at 3e501a7; all lanes merged by 1ec0e94)|41/41 Debug + 41/41 Release, clean trees, GCC 13.3.0, Py 3.11.15|TEST, `scripts/g2.sh`; DOC, integration/REVIEW.md|G2 accepted; G3 needs scope decision|
|Decoder|1abe375|431d715|decoder.valid/invalid/sweep/tsv_format pass|DOC, TR A-32/B-2/B-51, UM 3-15 (decoder/FIELDS.md)|Unspecified-bit policy D-004|
|Machine|1abe375|29db16c|machine.product/alias/errors/random pass|TEST; HYP for unmodelled effects (machine/NOTES.md)|none|
|Oracle|1abe375|a195e6a|oracle.exact/repeat/capture pass|TEST, sha256 e2eb62f1…8141|none|
|Toolchain (A4)|aad6c51|cd3866a|2/2 (docs only)|DOC/TEST, 13-row compatibility.csv|asm21k needs 32-bit container (R10)|
|Module format (A5)|aad6c51|795831f|12 module_inspector.* pass|DOC-3P, OBS-cat, HYP H1–H8|needs authorized plain modules (R4–R7)|
|Runtime (A6)|aad6c51|bffe056|2/2 (docs only)|DOC-3P pinned ff06f21 / v0.6.1 36bcc39|licence decision Q10 = R1|
|VCV (A7)|aad6c51|9abc1c7|9 refmodel.* (64 cases) pass|DOC Rack 061ccf6, Fundamental e0ade9a/ce33264|volt scaling, installed versions (R8)|

Decisions: DECISIONS.md. Risks: RISKS.md. Requests to the owner: ARTIFACT-REQUESTS.md.

---

## 2026-12-26 · G0 re-verification (coordinator)

Environment (OBS, `nproc`, `free -h`, `df -h .`, `ulimit -a`, cgroup v2):

- Host i16se2, Ubuntu 24.04.5 LTS, kernel 6.8.0-147. 64 hardware threads
  (2 × Xeon Silver 4216 per PROJECT-UPDATE v1.1).
- 251 GiB RAM, about 224 GiB available. Swap is 8 GiB and fully used by other
  workloads.
- 1.9 TB free on /home. cgroup cpu.max = `max 100000` and memory.max = `max`,
  so there is no quota. `ulimit -u` is 1029197 and the stack limit is 8 MiB.
- Load average 4–8 from other users. Three GPUs are present (2 × A40, 1 × A6000)
  and none are used.
- Toolchain: g++-13 13.3.0 (the system default `gcc` is 10.5.0 and is
  rejected), CMake 3.28.3, Python 3.11.15 for CTest (`~/.local/bin`) and
  3.12.3 as the system interpreter, poppler `pdftotext`.

Checks:

- `sha256sum -c SHA256SUMS`: everything OK except `scripts/test.sh`. The G0
  commit 1abe375 added the `CC`/`CXX` gcc-13 exports, which is an explained
  deviation from the kit manifest.
- `python3 scripts/check.py --reference reference`: PASS for the five fixture
  products and the archived inventory (1098/17974/35/6/48000/39).
- `(cd ~/sharc-manuals && sha256sum -c …/manuals.sha256)`: all 5 manuals OK.
- `LAB_JOBS=4 bash scripts/test.sh`: 2/2 pass. Peak RSS 45 MB.
- Git tracks no private reference files. `git ls-files` shows no reference/, no
  PDF and no root SHA256SUMS. `oracle/capture-example/SHA256SUMS` is synthetic.
- No worker sessions were running before launch (process cwd check).

## 2026-12-26 · Contract and process changes

- aad6c51 adopts PROJECT-UPDATE-v1.1: a configure-time guard for GCC ≥ 13, and
  root discovery of `tools/module-inspector` and `reference-models` (D-001,
  D-008).
- The running workers got a correction: Release builds must set
  `CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13`. All three confirmed g++-13 in both
  CMakeCache files.
- 749b9f7 adds the guarded integration harness: `integration/runner.cpp`,
  `integration/g2.py`, `integration/review_cases.tsv`,
  `integration/REVIEW.md` and `scripts/g2.sh`.

## 2026-12-26 · G1 lanes reviewed

Each lane's diff against 1abe375 touches only its own folder, which was checked.

- **Decoder 431d715**: supports exactly one form, `Fn = Fx*Fy` (Type 2,
  COND=TRUE=31, single function, CU=01, OPCODE 0x30, unspecified bits zero),
  i.e. `(w & 0xfffffffff000) == 0x013e00130000`.
  - cases.tsv has 32 rows: 10 ok (6 with distinct registers, 4 aliasing), 18
    unsupported and 4 bad_word.
  - The sweep makes 1,005,630 checks, including 10^6 random words with seed
    21065.
  - The worker made six mutations by hand and all were detected.
- **Machine 29db16c**: computes exact products with integer significands and
  uses no host floating point. Precedence follows D-003.
  - `machine.random` (seed 21065, 200k cases) is checked against an exact
    binary64 cross-check.
  - The worker made seven mutations by hand and all were detected.
- **Oracle a195e6a**: uses SplitMix64 and fractions.Fraction. It emits 1029 rows
  (the 5 fixtures first, then 1024 distinct pairs) and 45 rejections covering 11
  classes.
  - It also provides a synthetic capture example and a validator that rejects
    24 mutated copies of it.

## 2026-12-26 · G2 integrated proof: ACCEPTED

Integration branch `integration/g2`, worktree
`/home/ecku/projects/sharc-lab-integration`. Merges were tested one at a time:

| Step | Tests |
|---|---|
| main + oracle | 6/6 |
| + machine | 10/10 |
| + decoder | 20/20 |

main was then fast-forwarded to 3e501a7.

Command (TEST, commit 3e501a7, GCC 13.3.0, Python 3.11.15, seed 21065):

```bash
cd ~/projects/sharc-lab && LAB_JOBS=4 bash scripts/g2.sh
# deletes and rebuilds build-g2-debug (Debug) and build-release (Release),
# checks g++-13 in CMakeCache, checks ctest -N lists all 16 required names,
# runs ctest. Result: Debug 20/20, Release 20/20. Wall 11.6 s, peak RSS 163 MB.
```

What G2 covers (counts are from `build-release/integration/g2-work/summary-*.json`):

- `integration.tsv`: strict format check of decoder/cases.tsv (UTF-8, LF,
  tabs, header, hex widths, `---` fields, duplicates, coverage minima). All 32
  rows decode exactly as the TSV says.
- `integration.review`: 8 words derived independently by the coordinator from
  the manuals (2 distinct-register positives, 1 aliasing word, 2 conditional, 1
  ALU add, 1 multifunction, 1 overflow). The decoder agrees on all 8. This is the
  required independent manual review (DOC, integration/REVIEW.md).
- `integration.g2`: each of the 6 distinct-register words is decoded and
  compared with the TSV before any register is seeded. It then runs over the
  1029 oracle rows (5 fixtures + 1024 generated): 6174 integrated
  decode→execute cases.
  - Registers start from deterministic distinct SplitMix64 sentinels (seed
    21065).
  - Each case checks the exact output bits and all 15 other registers.
  - The oracle's output hash is checked against the pinned value, and every row
    is re-checked by the coordinator's own Fraction model.
- `integration.negative`:
  - 270 rejected cases (45 × 6 words) return `unsupported_number` with the
    state unchanged.
  - 182 decode-error words (22 TSV rows plus bits 48–63 on each of the 10 ok
    words) return `bad_word`/`unsupported`; nothing executes and the state is
    unchanged.
  - 15 logical execs (bad_register in each position; unsupported ops with good
    and bad indices) leave the state unchanged.
- `integration.alias`: 2624 cases on the 4 decoder aliasing words, plus 4096
  logical execs (dst=lhs, dst=rhs, lhs=rhs, all equal, on every register).
  Squares come from 283 vectors.
- `integration.protocol`: the runner rejects 10 malformed inputs with a non-zero
  exit code.

Harness sensitivity (TEST, run by hand in a scratch copy, Release): 12 injected
faults, each caught by at least one integration test, with clean controls.

- 3 decoder faults: lhs/rhs swap, condition check removed, wrong dst.
- 9 machine faults: inexact check removed, write on error, neighbour register
  clobbered, dst written before reading the sources, sign bug, -0 accepted,
  non-multiply op accepted, exponent bound widened.

Pitfall seen while doing this: restoring a file with `mv` keeps an older mtime,
so make does not rebuild. Always `touch` the file after restoring it.

Zero unexplained differences. First failing word/row: none.

Exclusions (explicit; none of these are tested or claimed):

- conditions other than TRUE, every other compute op, multifunction and parallel
  moves;
- words with non-zero unspecified bits (D-004);
- ASTAT/STKY flags, RND32/TRUNC, the 40-bit registers, denormal flushing,
  exceptions and timing;
- -0 and every out-of-domain number (D-005).

Uncertainties: there is no hardware observation (OBS) that the 21065L produces
these bits. Board processor identity is still a working hypothesis (SPEC).

Recovery: the integration branch and worktree are kept. To redo the proof, run
`git worktree add ../x 3e501a7 && cd ../x && LAB_JOBS=4 bash scripts/g2.sh`.

## 2026-12-26 · v1.1 research lanes merged

Each lane's diff against aad6c51 was checked: only owned paths. No code or
assets were copied from VCV, MAME, upstream or g21k. Private reference/ files
were cited only by hash or as illustrative identifiers. Merges went through
integration/g2 and main was fast-forwarded:

| Lane | Merge commit | Tests after |
|---|---|---|
| A6 runtime bffe056 | 286af2e | 20/20 |
| A5 module-format 795831f | 1f208bf | `scripts/g2.sh` 32/32 Debug and Release |
| A4 toolchain cd3866a | 17702d1 | 32/32 |
| A7 vcv 9abc1c7 | 1ec0e94 | `scripts/g2.sh` 41/41 Debug and Release (GCC 13.3.0, Py 3.11.15) |

External decoder cross-check (TEST, not committed, not a CTest):
- MAME `sharc_dasm.cpp` @ d9c2ae3 (file header BSD-3-Clause) was built
  standalone by A4 in `$SCRATCH/toolchain/tools/harness`.
- It disassembles all 10 positive decoder/cases.tsv words and all 3 positive
  review words to exactly the expected `Fn = Fx * Fy` with the same registers.
- Every unsupported row shows as a different op, a conditional (`IF EQ`/`IF NE`/
  `IF NBM`), a multifunction form or NOP.
- The three words with non-zero unspecified bits (017e…, 013f…, 013e0093…)
  disassemble as plain multiplies. This is consistent with TR p. A-19 ("ignores
  unspecified bits") and confirms the intentional D-004 discrepancy.
- Caveat (A4): MAME is not a 21065L model, and every source traces back to ADI
  manuals, so this is DOC consistency, not OBS.

Coordinator decisions added:
- REVIEW.md corrected about unspecified bits (D-004).
- MM-001 adopted in integration/MISMATCH-LINVOL.md, with a volt-scaling
  calibration step and tolerances fixed before collection.

Open items for the owner: ARTIFACT-REQUESTS.md. R1 was resolved by the owner (yes, D-010). R2 (G3 scope or authorized
example) is still open.

## Completion summary (G2 stop point)

- Merged SHA: see `git log -1 main`; the G2 proof is at 3e501a7.
- Supported instruction forms: exactly one, ADSP-21065L Type 2 `Fn = Fx*Fy`
  with COND=TRUE, canonical encoding `(w & 0xfffffffff000) == 0x013e00130000`.
  Restricted numeric domain per SPEC; projection is register bits only.
- Resource use: full two-configuration gate takes about 15 s wall time; peak
  RSS was 163 MB at 20 tests. No GPUs. LAB_JOBS 4 (8 for machine).
- Unknowns: DSP identity and clock (R3); flag, rounding and 40-bit behaviour (no
  OBS, R14); hardware handling of unspecified bits; volt scaling of the bridge;
  whether the loader accepts a plain module (operator trial).
- Recommendation: ROADMAP.md "G3 feasibility and effort". Further ISA work is
  justified only with an authorized example (R5) and a confirmed native-module
  goal. Run the behavioural track (MM-001) first.

Reproduce everything:

```bash
cd ~/projects/sharc-lab && LAB_JOBS=4 bash scripts/g2.sh
(cd ~/sharc-manuals && sha256sum -c ~/projects/sharc-lab/manuals.sha256)
python3 scripts/check.py --reference reference
```

## 2026-12-26 · Owner decisions and G3 start

- R1 resolved: upstream reuse allowed (D-010).
- R2 resolved: G3 = an original sync gain kernel, with MM-001 in parallel
  (D-011).
- Chip marking reported by the owner: ADSP-21065L KS-240 EDC5245A-0.3 0021
  (D-012). `-240` means at most 60 MHz (secondary source: ADI EngineerZone).
  Still open: the board(s), the chip count, and the crystal frequency.
- Contract v0.2 (`include/lab/contract_v2.hpp`) and the binding domain
  `include/lab/DOMAIN_V2.md` are in place. Three SSFR cases are excluded
  because the manuals leave them ambiguous: (−1)·(−1), exact ties, and the MU
  region.
- Kernel spec `integration/kernels/GAIN.md` and listing `gain.tsv`: 5 words,
  hand-assembled by the coordinator.
  - External MAME disassembly agrees on all 5.
  - MAME does not print the mod2 suffix, so (SSFR) rests on Table B-4 and the
    hand derivations (TEST/DOC).
- The guarded G3 harness is in place (`integration/runner_v2.cpp`,
  `integration/g3.py`, `scripts/g3.sh`). The driver contains a third exact
  SSFR model. Commit 5dd1b2f; test.sh 43/43, G3 targets still blocked.
- Lanes started on G3, each realigned to main by fast-forward: decoder
  (lab::v2::decode), machine (step/run/execute), oracle (SSFR and kernel
  vectors), and the new mismatch lane (lab/mismatch, `mismatch/`, MM-001
  offline tooling).
