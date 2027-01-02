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
`<projects>/sharc-lab-integration`. Merges were tested one at a time:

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

## 2026-12-26 · G3 (original gain kernel): ACCEPTED for the contract v0.2 scope

Lane commits, each diff checked to touch only its owned folder:

| Lane | Commit | Summary |
|---|---|---|
| Decoder | 3aa421b | 5 forms; cases_v2.tsv 96 rows (23 ok); 1.52 M sweep checks; 16/16 hand mutants caught |
| Oracle | 6d69a10 | SSFR 1042 rows, sha256 1622258e…aa14; kernel 1039 rows, sha256 5494fe93…449a; rejected_v2 27 rows |
| Machine | be3d127 | execute/step/run; 200k random cases plus 4 × 10^6 seeds; 50k atomicity cases; 32 hand mutants caught |
| Mismatch | ba0f640 | MM-001 run sheet, stimulus generator, analyser; 13 synthetic scenarios classified correctly |

Merged through `integration/g2` into main at **da63f6a**.

Coordinator fixes along the way:
- `Region` gained `operator==` (contract bug found by the machine lane).
- DOMAIN_V2 now defines `RunResult.steps` and `RunResult.pc` on error.
- D-014 records the MV width contradiction between TR and UM.

Command (TEST, da63f6a, GCC 13.3.0, Python 3.11.15, seed 21065):
`LAB_JOBS=8 bash scripts/g3.sh` gives Debug 65/65 and Release 65/65 from clean
trees. Wall time 55 s, peak RSS 163 MB.

G3 integration coverage (Release summaries):
- **integration.v2.tsv**: all 96 decoder rows decode as stated.
- **integration.v2.review**: the 5 coordinator kernel words decode exactly as
  in `gain.tsv`. The decoder lane did not read them; none are shared.
- **integration.v2.kernel**: 2142 full `run()`s of the 5-word kernel.
  - 1039 oracle vectors × I7 ∈ {0, 1}, plus 64 runs with all sticky and stale
    ASTAT bits preset.
  - Each run: ok in exactly 5 steps, pc = 0x8192, R0/R1/R2 and status as the
    oracle says, dm[0xC104+I7] = out.
  - Every other register, I and L register, and the 36 guard DM words are
    unchanged.
- **integration.v2.ssfr**: 2066 logical execs (1042 oracle rows plus 1024
  aliasing cases from the coordinator's own model).
- **integration.v2.negative**:
  - 27 rejected inputs through the kernel give unsupported_number at steps 3,
    pc 0x9003, slots 2, with the state preserved.
  - 18 scenarios × I7 cover: output not writable, uninitialised input, L7 ≠ 0,
    missing PM word, step limit, jump in a delay slot, unsupported word, bad_word
    in PM, and a stop address inside the delay slots.
- The third exact model (in g3.py) agrees with all 2081 oracle rows, and all 27
  rejections fall outside its domain.

Harness sensitivity (TEST, Release, scratch copy):
- 11 faults injected into decoder v2 and machine v2:
  - truncation instead of rounding;
  - MN forced to 0 (caught at compile time by the lane's static checks);
  - I register updated, I register ignored;
  - region direction ignored;
  - one delay slot instead of two;
  - delay-slot jump allowed;
  - stop with pending slots;
  - sticky bit cleared;
  - D bit swapped.
- All 11 were detected. The stop-with-pending-slots mutant first survived, so
  the stop-inside-delay-slot scenario was added (b995a7d). Controls clean.

External encoder evidence: MAME disassembly agrees with all 5 kernel words
except the mod2 suffix, which MAME never prints. g21k asm21k results are still
pending (lab/g21k).

Exclusions and unknowns:
- conditions other than TRUE, every other op, multifunction;
- 40-bit registers and MR; MODE1 (RND32 = 1 and BR0 = 0 assumed); L ≠ 0;
- SSFR ties, the MU region and (−1)·(−1) (DOMAIN_V2);
- the MV-width erratum hypothesis (D-014);
- cycle counts. syncCycles honesty for G4 is not established.
No hardware or simulator trace exists (R14).

Open request from the mismatch lane: `oracle/validate_capture.py` only accepts
the five standard files, so an extra captured Vol channel cannot be hashed. The
minimal example is in `mismatch/HANDOFF.md`. It goes to the oracle lane when
next scheduled; it is not blocking.

## 2026-12-26 · MM-001 offline readiness

`mismatch/mm001/RUNSHEET.md` lists what the operator must return:
- `cal-t1` (step 0 calibration), plus `sweep-pos` and `sweep-neg` at offsets
  k = 1, 4, 7;
- the response as binary32 (value / 2³¹ for 1.31 captures);
- the real `graph.json` with LINVOL pad indices, and every REQUIRED manifest
  field.

Then seal the run and validate it. The analyser marks any synthetic input as
"SYNTHETIC – not hardware evidence". Blocked only on R8/R9 (owner issue and
operator run).

## 2026-12-26 · v1.2 g21k lane merged (f7aa68e), external encoder check wired (D-018)

- **Build:** asm21k, the linker, the loader and cdump build unmodified in an
  Ubuntu 24.04 container with gcc-13 `-m32` (route 2). An i386 Debian 12 build
  gives byte-identical output. The native LP64 build is experimental.
- **cc1 (GCC 2.3.3):** builds after two bison-3 edits. It is untested and has
  no C runtime.
- **Fixtures:** 268 words from 11 original sources. All 41 `ok` fixture rows
  across G1, review, GAIN and v2 agree, with zero disagreements. An independent
  encoder derived only from the TR agrees on 260 rows.
- **New tests:** `integration.g21k.v1` (14 positive / 254 rejected) and
  `integration.g21k.v2` (31 positive / 237 rejected). Both pass.
  - Mutation checks: rx↔ry swap and D-bit swap are caught by v2; dropping the
    COND check in v1 is caught by v1. Controls are clean.
  - `scripts/g3.sh` on Debug and Release: 67/67 each, clean trees, GCC 13.
- **Task 5:** sharcdebug.zip and g21k-3.3-src.tar.Z are not publicly
  retrievable. No public ADI simulator, debugger or disassembler source was
  found. MAME (BSD-3) remains the open disassembler reference.
- **Open:** owner licence questions Q1–Q4 (research/g21k/LICENSE-REVIEW.md).

## 2026-12-26 · G4 offline prep (lab/module 8b8dc33) and A8 LLVM PoC (lab/llvm e64bdf7) merged

- **Gate:** `LAB_JOBS=8 bash scripts/g3.sh`, Debug 104/104 and Release
  104/104, clean trees, GCC 13. Two tests depend on upstream and skip (77)
  without `LAB_SNDPULSAR_DIR`. With
  `-DLAB_SNDPULSAR_DIR=<projects>/sharc-lab-external/module/snd-pulsar`,
  all 33 module tests pass, nothing skipped (TEST, coordinator rerun).
- **Module encoder:** the five v0.2 forms, derived from the TR. External
  agreement: coordinator words 8/8, asm21k 29/29, upstream sharc_dis
  11 272/11 272. The 16.9 M-instruction decoder round trip is consistency only.
- **labgain.dsp:**
  - plain 0x521c, 885 bytes, sha256 60ea5a23…3af0, deterministic, not tracked
    (`*.dsp` is ignored);
  - inspector clean;
  - syncCycles = 6: 5 DOC + a 1-cycle HYP margin for an I7 write stall;
  - 0.64 % of the 937-cycle budget (A-2).
- **Loader check:** the upstream PlutoDsp load, link, alloc and unload ran
  host-only under an audit hook that blocks devices, sockets and subprocesses,
  against a synthetic OS stub. A re-implementation with file:line citations
  matches it. The relocated kernel runs in lab_machine in 5 steps.
  - Biggest unknown: the seg_mod/seg_desc conventions have never been seen in
    real module bytes (A5 A1).
- **Private catalog use:** aggregate only (LINVOL pad types and cycles = 7, the
  name collision check). No private bytes are committed (coordinator grep).
- **A8:** `sharc-kc` runs on installed LLVM 18.1.3. Its explicit IR subset
  compiles 8 kernels.
  - Emulator-verified: gain_f32, attenuverter and gain_q31. The gain_q31
    listing equals `gain.tsv`, the G3 hand listing.
  - Not emulator-verified: mixer2, muladd, onepole, phase_acc and phase_u32.
    Their checks are host-only (native C vs IR interpreter vs a lane executor,
    bit-exact).
- **Graph fusion:** 2 attenuverters + mixer take 11 instructions fused versus
  17 as separate modules. One-sample feedback survives optimisation and
  runtime parameters are not folded.
- **Recommendation (HYP):** B now, A as reference only, C deferred
  (9–12 person-months).
- **Open:**
  - A8 emitted assembly has not been through an assembler: absolute DM,
    immediates and `IF … PASS` are unchecked. This goes to the g21k lane.
  - Contract v0.3 request: float add/sub, COMP/PASS/IF, Type 14 absolute DM,
    Type 17 immediates, integer add.
  - The upstream harness imports GPL-2.0 code at run time. Record the
    obligations before any distribution.

## 2026-12-26 · No-op module and trial plan merged (lab/module e971961)

- **labnoop.dsp:** `JUMP ret_sync (DB); NOP; NOP`, 509 bytes, sha256
  62fa5159…5b38, deterministic, syncCycles = 3.
  - NOP literal 000000000000 (TR p. A-77). It agrees with 5 asm21k rows and
    with sharc_dis.
  - Inspector clean. The upstream host-only load/link/unload agrees with the
    re-implementation, and unload restores the baseline exactly.
  - Execution: contract v0.2 has no NOP, so lab_machine returns `unsupported`
    on the first slot (gap recorded). The test steps NOP words itself using the
    contract's delay-slot rule: 3 steps, stop at 0x8192.
- **module/TRIAL-NOOP.md:** the operator procedure, marked OWNER-GATED and NOT
  AUTHORISED. It gives preconditions, hashes, expected observations, abort and
  restore steps, and the evidence to return.
- **GPL notes:** WRITER.md §7. The harness imports GPL code at run time only.
  Before any publication, decide the harness licence.
- **Gate:** `scripts/g3.sh` Debug 112/112 and Release 112/112. With
  LAB_SNDPULSAR_DIR set, all 41 module tests pass with no skips (TEST,
  coordinator rerun, main at this commit).

## 2026-12-26 · A8 output assembled by asm21k (lab/g21k f869f02)

- **Result:** 11 sharc-kc outputs (8 kernels plus 3 fused graphs), 84
  instructions. All assemble and link with no A8 changes. A TR-only field
  decode agrees with A8's intended meaning on 84/84 rows. Output is in
  `research/g21k/fixtures/a8_words.tsv` and `a8_check.tsv`.
- **Forms confirmed:**
  - COMP 0x8A; `IF LT … PASS` (cond 1, float PASS 0xA1);
  - Type 14 absolute DM load/store; Type 17 immediates;
  - Type 15 with I7;
  - JUMP ret_sync (DB) = 063e04008192.
- **g21k defect:** `asm21k` aborts on exit with a double free
  (binutils/app/mp.c:734/341). The route uses `asm21k -pp`, then
  `a21000 -adsp21060`, then `ld21k`. No source patch.
- **A8 notes:**
  - Raw `a21000` rejects C comments.
  - `fcmp ult` → COMP+LT differs for NaN, which is outside A8's domain.
- **TR self-contradiction:** the example on p. A-65 uses a bare TCOUNT ureg.
- Debug 112/112.

## 2026-12-27 · G3b (contract v0.3, A8 kernel set): ACCEPTED

Lane commits (each diff checked to touch only its owned folder):

| Lane | Commit | Summary |
|---|---|---|
| decoder | 0f0ac23 | 14 ops, 7 conditions; 129 cases (50 ok); 2.05 M sweep checks; 17/18 hand mutants |
| oracle | 6e7c399 | ops: 1148 rows, sha 01892e8f…8746. kernels: 1059 rows, sha c0d7da26…34b3. Two independent exact methods |
| machine | f48a8bf + cfa9552 (D-020) | exact integer float; 100 k + 3 × 10⁶ float vectors; 13 376 kernel runs; 45 hand mutants |

Merged through `integration/g2` into main at this commit.

- **Gate:** `LAB_JOBS=8 bash scripts/g3v3.sh`, Debug 134/134 and Release
  134/134, clean trees, GCC 13.3. Wall time 82 s, peak RSS 435 MB (TEST).
- **integration.v3:**
  - **tsv:** 129/129 decoder rows.
  - **asm:** 352 asm21k words (84 A8-linked plus 268 synthetic). 146 decode
    exactly as their text says; 206 lie outside v0.3 and are rejected.
  - **ops:** 1148 oracle rows executed, results and 19-bit status exact,
    aliasing every 8th.
  - **cond:** 448 coordinator-derived cases.
  - **kernels:** 3816 runs of all 11 A8 kernels from the asm21k words
    (I7 = 0 and 1, initial status 00000 and 7ffff, guard words) agree with the
    oracle and the coordinator model. 420 rejected runs fail on a compute op,
    with the state equal to a replay stopped at the failing step.
  - **negative:** 24 scenarios. **protocol:** 10 rejects.
- The coordinator's third exact model agrees with all 2207 oracle rows.
- **Fault injection:** 14 faults in decoder v3 and machine v3.
  - 11 caught by integration.v3 and 2 by lane static_asserts.
  - 1 equivalent mutant survives: `rem >= half` is unreachable after the tie
    check.
  - Controls clean.
- **Coordinator harness fixes during integration:** the text parser now handles
  `F1 = 1.5;` (Type 17 float literal) and `IF TRUE`.
- **D-020:** fixed-overflow conditions → `unsupported_state` (machine lane
  D3-1).
- **Consequence:** A8's remaining five kernels (mixer2, muladd, onepole,
  phase_acc, phase_u32) and the three fused graphs are now emulator-verified
  from asm21k-linked words. All 11 A8 outputs are verified.
- **Open, batched for v0.3.1:**
  - lift float ties (UM p. 2-8; machine and oracle lanes);
  - the +0 results question (owner);
  - tiny-before-rounding is stricter than the hardware (oracle note);
  - the UM/TR wording on fixed AV (oracle note; TR followed).
- Still no hardware or simulator trace. MODE1 RND32, TRUNC and ALUSAT are
  assumed.

## 2026-12-27 · Contract v0.3.1 (D-021): ACCEPTED

- **Owner instruction:** "go ahead with v0.3.1 as recommended".
- **Contract:** 1df7a9b. Float ties round to even (UM p. 2-8). mul_f32 by +0
  with a non-negative other operand gives +0 with mn = mv = mu = mi = 0.
  Still rejected: −0 products, zero sums and the SSFR tie. MU = 0 on an exact
  zero is a DOC reading, recorded as HV-zero.
- **Lanes:**
  - machine f580c00: `machine.v3.v031` added, 19/19 machine tests, 12/12
    mutants caught.
  - oracle 684b0d8: new `neg_zero` class, 5/5 mutants caught.
  - Both lanes confirmed D-021 against the manuals independently. Neither
    disagreed. The oracle lane corrected the coordinator's kernel note: a +0
    coefficient needs a non-negative other factor, e.g. onepole k = +0 needs
    x > y1.
- **Harness:**
  - fc39206 and 16c3d5b: my third model now rounds ties to even and allows +0
    products. It agrees with host binary32 arithmetic on 200,000 random ops,
    7,273 of them ties.
  - The gate now checks coverage of ties, zero products and −0 rejections.
  - Oracle re-pinned: ops 5cecf5a3…, kernels 2be4cd8f….
- **Evidence (TEST):**
  - ops: 1,014 ok / 174 rejected. In-domain ties: mul 34, add 49, sub 25.
    There are 24 +0 products and 13 rejected −0 products. These counts match
    the oracle lane's own tallies.
  - kernels: 4,056 ok runs / 260 rejected runs. Zero products occur in 8
    kernels, 12–30 rows each.
  - 32 negative scenarios, including gain 0, onepole k = 0, a mixer tie and a
    −0 attenuverter.
- **Gate:** `scripts/g3v3.sh` on clean trees gives 135/135 in Debug and
  Release (3 module tests skipped by design). Wall time 105 s, RSS 434 MB.
  main = 90ebfdd.
- **Open:**
  - HV-zero and HV-tie need a hardware check (owner-gated).
  - The zero-sum sign has no manual statement, so onepole at rest and mixer2
    with a = −b stay rejected.

## 2026-12-27 · G3c, contract v0.4 (D-022): ACCEPTED

- **Owner instruction:** "go ahead with the next contract step".
- **Contract:**
  - 9335a85, with dedcdd8 adding the execute()/step() split for nondelayed
    jumps.
  - Scope: conditional jumps (7 conditions, delayed and nondelayed) and
    mf_mul_add, mf_mul_sub, addsub_f32 and mf_mul_addsub.
  - Excluded: PC-relative, CALL, LA, CI, fixed-point and other multifunction
    forms, and coincident destinations.
- **Lanes** (each touched only its own folder; none disagreed with the
  contract):

  | Lane | Commit | Result |
  |---|---|---|
  | g21k | 82ffc2f | 8 kernels, 78 words assembled verbatim, all matching the TR. Corpus: 57 positive and 66 probe forms (48 accepted by asm21k). |
  | decoder | 49cc35f | cases_v4.tsv with 238 rows; 2^23 compute-field sweep; v3 equivalence; 37/37 mutants killed. |
  | machine | 8c66e10 | Independent reference model; 6 machine.v4 tests; 52/52 mutants killed. |
  | oracle | d96a7ed | Second method runs the listings parsed from V4-KERNELS.md; 12/12 mutants killed. |

- **Harness** (g3v4.py: 415eef0, 7c9110d, ac8b705):
  - Three-way checks plus v0.3 regression on the v4 machine.
  - Pins: ops 16f8a268…, kernels 91ab4436….
  - Two parser fixes were mine and needed no decoder change: commas inside
    `DM(…, I7)`, and `IF FOREVER` (code 31 = TRUE under IF).
- **Evidence (TEST):**
  - asm: 531 asm21k words, 291 agree ok and 240 are rejected. The new forms
    include 12/11/15/12 multifunction words and every condition, delayed
    and nondelayed. This settles decoder U1 (bank code k → base + k) by
    assembler OBS.
  - ops: 1,104 multifunction execs, 881 with a destination aliasing a source.
  - kernels: 3,488 ok and 796 rejected runs, with exact step counts and both
    branch outcomes ≥ 47 rows each. repeat_gain covers n = 1..8. Each
    rejected run replays to a bit-identical state.
  - jumps: 784 execs. negative: 17 scenarios, including the n = 0 loop to
    step_limit, invalid suppressed words, a jump in a delay slot, and
    bad_register.
  - v3 regression on v4: 1,188 ops, 448 conditions, 4,056 + 260 kernel runs.
- **Integration mutation:** 13/13 faults caught (D1–D7, M1, M2, M3b, M3c, M4,
  M5). The first M3 was equivalent by construction (my error) and was
  replaced. Controls were clean before and after.
- **Gate:** `scripts/g3v4.sh` on clean trees gives 161/161 in Debug and
  Release (3 module tests skipped by design). Wall time 131 s, RSS 433 MB.
- **Findings recorded:**
  - **PC-relative (OBS, assembler only):** asm21k/ld21k encode
    `(PC, lbl)` as lbl minus the jump's own address (research/g21k
    REPORT.md). This is the v0.5 candidate.
  - **asm21k vs TR:**
    - CALL (CI) and JUMP (LA, CI) are accepted.
    - The TR's `F8 = FIX …` spelling is rejected; `R8 = FIX` is accepted.
    - The float average multifunction (011100) is accepted but is not in
      Table B-10.
    - A forward label inside a constant expression silently becomes 0.
  - **Hardware readings:** HV-mfor and HV-nd added to HARDWARE-VALIDATION.md.
  - **Machine precedence:** a taken nondelayed jump at pc 0xFFFFFF succeeds
    (NOTES_V4.md).

## 2026-12-27 · G3d, contract v0.5 (D-023): ACCEPTED

- **Owner instruction:** "go ahead with v0.5".
- **Contract:** d2e7644.
  - jump_pc: target = the jump's own address + the signed 24-bit RELADDR.
    Targets outside [0, 2²⁴) are unsupported_state; a false condition does
    no range check.
  - MUL/ALU same destination: the ALU write wins (UM p. 2-10). The discarded
    product is still checked and still sets the MUL flags.
  - ra = rs stays excluded.
- **Lanes** (each touched only its own folder; none disagreed with the
  contract):

  | Lane | Commit | Result |
  |---|---|---|
  | g21k | aae4464 | 3 kernels, 29 words verbatim. Corpus: 76 linked words. 45 probes, 42 accepted. |
  | decoder | a337e05 | cases_v5 312 rows; sweep; v4 equivalence; 35/35 mutants killed. |
  | machine | e2d1116 | 6 machine.v5 tests; 46/47 mutants killed (1 equivalent). |
  | oracle | b57eaff | Second method re-encodes `(PC, lbl)` itself; 9/9 mutants killed. |

  The g21k lane found that asm21k silently truncates out-of-range numeric PC
  offsets: 24-bit to the low 24 bits, 6-bit by wrapping. The harness models
  this for the 4 accepted probe rows.
- **Harness** (g3v5.py: f3f09f7, a1be53d, 976d1e5, plus the m=s threshold
  fix):
  - Pins: ops 723ce594…, kernels 8018e41f….
  - The v0.4 and v0.3 suites are re-run on v5 (v4 ops, jumps and kernels;
    v3 ops, cond and kernels) with identical counts.
- **Evidence (TEST):**
  - asm: 670 asm21k words, 408 agree ok and 262 are rejected. The new forms
    are jump_pc under every condition, delayed and nondelayed (17 negative
    offsets), and 32 overlap words.
  - ops: 1,136 execs, including 538 overlap rows (322 in domain, 216 rejected).
  - jumps: 1,358 jump_pc execs, including the range edges.
  - kernels: 3,284 ok and 928 rejected runs. clip_hi_pc runs both branches
    and repeat_gain_pc covers n = 1..8. 50 mf_overlap rows are rejected by
    the discarded product alone. Rejected runs replay bit-identically.
  - negative: 10 scenarios.
- **Integration mutation:** 10/10 faults caught. They include:
  - the P+1 reference point;
  - no sign extension;
  - no range check, or wrapping instead;
  - MUL winning;
  - the discarded product unchecked or not setting flags;
  - decoder ra = rs allowed, jump/jump_pc swapped, or overlap still
    rejected.
- **Gate:** `scripts/g3v5.sh` on clean trees gives 190/190 in Debug and
  Release (3 module tests skipped by design). Wall time 255 s, RSS 430 MB.
- **Open:**
  - HV-pcrel (machine lane O5-1: only UM p. 3-6 ties "PC" to the executing
    instruction);
  - HV-prec, now including the discarded-product example;
  - O5-3: at pc 0xFFFFFF a delayed out-of-range jump_pc gives bad_address
    because the pc + 1 check comes first (NOTES_V5.md).

## 2026-12-27 · G3e, contract v0.6 (D-024): ACCEPTED

- **Owner instruction:** "go ahead with v0.6".
- **Contract:** 6f1a2a5, amended in 3c40d55 (execute() field checks) and
  1173998 (citations, not-taken pc rule, STKY note).
  - New ops: call, call_pc, rts, jump_pc6, call_pc6. The return address is
    P + 1 nondelayed and P + 3 delayed. The PC stack holds at most 28
    entries.
  - Type 9/11 compute: with ELSE it runs exactly when the condition is false.
    A parallel compute is allowed only under TRUE; the conditional form is
    excluded (HV-par).
- **Lanes** (each touched only its own folder; none disagreed with the
  contract):

  | Lane | Commit | Result |
  |---|---|---|
  | g21k | 2adf951 | 4 kernels, 51 words; corpus 126 rows; 60 probes. The Type 9/11 bit layout agrees with the TR. |
  | decoder | 120d07b | cases_v6 554 rows; full sweep of 2²³ compute fields; v5 equivalence; 46/46 mutants killed. |
  | machine | 751e6d9 | 6 machine.v6 tests; 61/63 mutants killed (2 equivalent). |
  | oracle | b8fb179 | Second method runs the listings with an explicit PC stack; 11/11 mutants killed. |

  The decoder and g21k lanes derived the same Type 9/11 bit positions
  independently: one from TR page renders, the other from assembler output.
- **Assembler findings (OBS, g21k):** asm21k accepts 21 forms the contract
  excludes, with no error or warning:
  - ELSE without a condition;
  - RTI (LR);
  - LA/CI on Type 9 calls;
  - the HV-par form.

  It also wraps 6-bit offsets modulo 64. A lab assembler must reject all of
  these.
- **Harness** (g3v6.py: e6e558c, 1173998, plus the negative fix):
  - pins: ops a05b382a…, kernels f561a0a0…;
  - the v0.5, v0.4 and v0.3 suites are re-run on the v6 machine with
    identical counts.
- **Evidence (TEST):**
  - asm: 896 words, 618 agree ok and 278 are rejected. The rejected words
    include all 21 excluded forms; 16 wrapped offsets match.
  - ops: 1,058 oracle rows agree with the coordinator model, and the machine
    matches both.
  - branches: 1,400 random executions against the coordinator model.
  - kernels: 3,236 ok and 924 rejected runs, with exact steps and an empty
    final stack. Both branches of nest_db and cond_call run, and loop6 covers
    n = 1..8. Rejected runs replay bit-identically.
  - negative: 17 scenarios (empty-stack RTS, CALL at depth 28, depth 27
    preserving older entries, a branch in a delay slot, suppressed words
    after a taken RTS, the ELSE fall-through, 10 field checks).
- **Integration mutation:** 16/17 faults caught, 1 equivalent (a parallel
  compute under a false condition is unreachable after the field checks).
  The caught faults are:
  - return addresses P+1, P+2 or P for delayed and nondelayed calls;
  - stack limit 27 or 29;
  - RTS popping the bottom of the stack, or not popping;
  - ELSE compute running when taken or always, or the compute dropped on a
    taken branch;
  - an unsigned 6-bit offset, or offsets measured from P+1;
  - in the decoder: E ignored, conditional + parallel compute allowed,
    jump/call swapped, or RELADDR at the wrong bits.
- **Gate:** `scripts/g3v6.sh` on clean trees gives 227/227 in Debug and
  Release (3 module tests skipped by design). Wall time 241 s, RSS 433 MB.
  research/g21k is now part of the root build.
- **Open:**
  - HV-call and HV-par;
  - machine lane O6-1: the UM forbids branches only in a jump's delay slots,
    and the contract is stricter;
  - O6-3: a delayed call at 0xFFFFFF gives bad_address through step()
    (as O5-3).


## 2026-12-27 · G3f (contract v0.7, DO UNTIL LCE loops): ACCEPTED

| Lane | Commit | Evidence |
|---|---|---|
| decoder | d3efe18 | cases_v7 670 rows (343 ok); valid/invalid/sweep/v6_equiv; 40/40 lane mutants |
| machine | e3128c3 | loop/fields/random/program/atomic/v6same, seed 21065 plus seeds 1–3 in Release; 43/47 lane mutants killed, 4 equivalent |
| oracle | bb95d5d | lab.v7ops.v1 1069 rows, lab.v7kernels.v1 1041 rows; second method agrees on 512 rows; 15/15 mutants; v1–v6 hashes re-pinned unchanged |
| g21k | ec41ab9 | 4 kernels (47 words) and a 176-row corpus assembled and linked; TR-only encoder agrees on every word; 56 probe rows |

- **Gate:** `LAB_JOBS=4 bash scripts/g3v7.sh`: Debug 268/268, Release 268/268,
  clean trees, GCC 13 (TEST). The 3 module.* upstream tests skip by design.
- **Three-way checks (TEST):**
  - asm: 1163 asm21k words; 865 decode to the text meaning, 298 correctly
    rejected;
  - ops: 1069 oracle rows agree with the coordinator model and the machine;
  - kernels: all 4 kernels from asm21k words, 734 ok runs plus 236
    unsupported_number and 71 unsupported_state rejections, in agreement;
  - loops: 1500 exec + 250 step cases; negative: 12 scenarios; all v3–v6
    regressions reproduce their earlier counts.
- **Coordinator mutation check:** 15/15 caught (scratchpad/mutc7):
  - body runs n±1 times; end = P+1+rel; pc_stack not popped on exit;
  - loop-back to b+1; b = P pushed; nesting limit off by one;
  - count 0 or count > 0xFFFF accepted; branch allowed in a loop; 7 loops;
  - decoder: count bits, UREG range and bits, unchecked blank bits.
- **Contract amendments during G3f:**
  - 82f47d9: full DO field checks;
  - b478030: step() address bound at a loop end;
  - db09d49: unused register fields on a DO are ignored (machine O7-5).
- **asm21k observations (OBS, g21k lane):**
  - it stores an absolute numeric end address raw (the TR says relative);
  - `UNTIL NOT LCE` encodes as LCE;
  - counts truncate to 16 bits;
  - `LCNTR = R16` becomes an immediate 0;
  - `(PC, n)` wraps modulo 2^24;
  - a DO without UNTIL hangs a21000.

  The harness models these on accepted probe rows only. A lab assembler
  must reject them.
- **Hardware checks still open:** HV-short, HV-lcnt, HV-dot and HV-lbr
  (owner-gated).
- **Next (D-026):** A8 sharc-kc emits the v0.4–v0.7 forms, emulator-verified.

## 2026-12-27 · A8 LLVM: v0.4–v0.7 emission merged (lab/llvm b9e1618, D-026)

- **Gate:** `LAB_JOBS=4 bash scripts/g3v7.sh` on the merge 0690a56: Debug
  and Release 280/280, clean trees, GCC 13. All 26 `llvm_sharc.*` tests pass
  in both (TEST, coordinator rerun). The 3 module.* tests skip by design.
- **Emitted forms:** conditional and PC-relative jumps (Type 8 direct with
  `--abs-branches`), multifunction, dual add/subtract, CALL (PC)/RTS with
  folded computes, Type 9 ELSE, and DO UNTIL LCE (constant or guarded count,
  ≤ 6 deep, NOP padding for the end rule). Anything else is rejected with a
  diagnostic (IR-SUBSET-V7.md).
- **New kernels:** clip_knee, clip_knee_abs, comp_knee, biquad, ms_width,
  pow_n, smooth8, decay_nest and shaper2.
- **Evidence:**
  - TEST: 17 programs (185 words) assembled by asm21k, offline in a container
    with no network. Each word is decoded by `lab::v7::decode` and matched to
    sharc-kc's listing field by field. Each program runs on `lab::v7::run`
    and is bit-exact against the IR interpreter and native C, at I7 = 0 and 1.
  - The 11 earlier outputs are byte-identical, and gain_q31 is still equal to
    gain.tsv.
  - Lane mutation check: 15/15 killed.
  - The word table is lane-generated (`expected/asm21k_words.tsv`). The g21k
    lane has not assembled these kernels independently yet, and the oracle
    has no rows for them.
- **Limits:**
  - clang's two-pass loop shape is rejected;
  - no spilling;
  - mf_mul_sub is not emitted by any kernel;
  - helper code with branches or loops is checked only on the lane's own
    executor.
- **Incident (process isolation):** the lane stopped its own scratch
  mutation run with `kill -INT $(pgrep -f "python3 mutate.py")`. The pattern
  also matched, and interrupted, the machine lane's v8 mutation run. That run
  left a mutant applied in its scratch copy only; the worktree is intact. The
  machine lane was told to restore the copy and rerun from scratch. Rule
  reminder: stop only processes you started, by PID.
- **Next:** independent g21k assembly of the nine new kernels, plus V-kernel
  oracle rows for a coordinator three-way check, then v0.8 emission (FIX,
  FLOAT, logic). Note that FLOAT truncates toward zero, while `sitofp` rounds
  to nearest.

## 2026-12-27 · G3g (contract v0.8: conversions, fixed ALU and logic, float ABS/NEG/MIN/MAX): ACCEPTED

| Lane | Commit | Evidence |
|---|---|---|
| decoder | 65aa17d | cases_v8 1650 rows (726 ok); valid/invalid/sweep/v7_equiv, ≈146 M checks; 98/98 lane mutants |
| machine | a44920a | alu/cop/fields/random/v7same, seed 21065 (+ seeds 1, 3, 7 in Release); 64/68 + 15/16 lane mutants killed, 4 equivalent; one complete run after the incident |
| oracle | 1837890 | lab.v8ops.v1 1338 rows, lab.v8kernels.v1 1056 rows; second method agrees on 2 seeds; 27/27 mutants; v1–v7 hashes unchanged |
| g21k | dd41df8 | 4 kernels (58 words) verbatim; 695-row corpus, every word equal to the TR word; 85 probes |

- **Gate:** `LAB_JOBS=4 bash scripts/g3v8.sh`: Debug 321/321 and Release
  321/321, clean trees, GCC 13 (TEST). The 3 module.* tests skip by design.
- **Three-way checks (TEST):**
  - asm: 1967 asm21k words. 1612 decode to the text meaning and 355 are
    correctly rejected. That includes the 44 condition + parallel-compute
    rows that v0.6 excludes, and the asm21k probes with odd spellings.
  - ops: 1338 oracle rows agree with the coordinator's exact model and the
    machine, with unused fields passed through. A further 3000 random
    executes are checked against the model.
  - kernels: 3420 ok and 804 rejected runs of the 4 kernels from asm21k
    words.
  - negative: 16 scenarios. All v3–v7 regressions reproduce their earlier
    counts.
- **Coordinator mutation check:** 20/20 caught at run time, with the
  machine's static_asserts removed (scratchpad/mutc8):
  - FLOAT rounding instead of truncation; FIX ties away from even;
  - TRUNC −1 < v < 0 accepted; AC read as a borrow; carry-in errors;
  - af cleared; scale and exponent bounds off by one;
  - CLIP, NEG and ABS edge cases; MIN made unsigned; AOS not set; XOR as OR;
  - decoder: MIN/MAX swapped, unused fields unchecked, a wrong opcode, FIX
    decoded as TRUNC.
- **Contract amendments during G3g:**
  - e69634b: TRUNC of −1 < v < 0 excluded (HV-truncneg), and the scale is
    checked first;
  - a0a6dfe: execute() ignores unused register fields (only the decoder
    requires them to be zero);
  - DM citation fix.
- **Readings still to confirm on hardware (owner-gated):** HV-float40,
  HV-fixtie, HV-cvtaf, HV-sub, HV-truncneg.
- **Next:**
  - A8 phase 2: run the v0.8 emission kernels on `lab::v8::run`;
  - then the lab encoder/assembler (D-028).

## 2026-12-27 · A8 LLVM: v0.8 emission merged (lab/llvm 3614037, D-026)

- **Gate:** `LAB_JOBS=4 bash scripts/g3v8.sh` on the merge: Debug and
  Release 327/327, including all 32 `llvm_sharc.*` tests (TEST, coordinator
  rerun). The 3 module.* tests skip by design. The lane diff touches only
  `experimental/llvm-sharc/`.
- **Emitted forms (IR-SUBSET-V8.md):**
  - integer: sub, AND/OR/XOR/NOT, smin/smax → MIN/MAX; `llvm.abs` as 0 − x
    then MAX, which is exact including INT_MIN; i64 add/sub through the
    carry chain;
  - signed and equality icmp → COMP;
  - float: fabs/fneg/minnum/maxnum;
  - fptosi → TRUNC;
  - sitofp → FLOAT only with a proven ±2²⁴ range;
  - explicit q31/FIX/FLOAT/CLIP builtins defined by DOMAIN_V8;
  - IF-conditional compute folds, and v0.8 cops in Type 9/11 branches.
- **New kernels:** q31_pan, iclamp, phase64, rect_limit and quant (113
  asm21k words; all 22 v0.8 ops are used).
- **Evidence (TEST, lane):**
  - real lab::v8 decode of the asm21k words, and runs on lab::v8::run
    bit-exact against the IR interpreter and native C at I7 = 0/1;
  - all older outputs byte-identical;
  - 41 rejection cases;
  - 23/24 lane mutants killed. The survivor is a defensive pairing barrier
    that the lane argues is equivalent; the coordinator has not checked
    that.
- **Open:**
  - phase64 relies on branches leaving AC unchanged (contract DOC, not yet on
    hardware);
  - the 14 A8 kernels of v0.4–v0.8 still need independent g21k/assembler-lane
    assembly and oracle rows for a coordinator three-way check.

## 2026-12-27 · D-028 lab encoder/assembler: ACCEPTED (lab/assembler 1691348)

- **Gate:** `LAB_JOBS=4 bash scripts/g3v8.sh`: Debug 333/333 and Release
  333/333. That includes `assembler.{unit,roundtrip,corpus,reject,kernels}`
  and the new coordinator test `integration.asm.roundtrip` (TEST). The lane
  diff touches only `assembler/`.
- **Lane evidence (TEST):**
  - Every in-contract g21k fixture word is reproduced bit for bit: 2319 of
    2739 statement rows, 63 relocations, V4–V8 kernels (263 words), A8 84
    words, the sharc-kc 17 programs (185 words) and 13 pcrel probes.
  - All 6 asm21k reject tables are handled.
  - The 420 statement rows not accepted were reviewed: 376 are forms outside
    v0.8, and 44 are conditional branch + compute without ELSE (HV-par).
  - Encodings come from the TR renders. The lane did not read decoder/.
  - Lane mutation check: 254 mutants, 4 equivalent survivors.
- **Coordinator round trip (integration.asm.roundtrip, seed 21065):**
  - Every lab::v8::decode-ok word re-encodes to itself: 1716 case words,
    989622 of 20M random words, 119414 of 394680 bit-flip words.
  - 535871 encoder-accepted mutated Instructions all decode back equal.
  - 0 disagreements on the domain in either direction.
- **Assembler rejections (documented in assembler/HANDOFF.md):** LCNTR = 0
  (UM p. 3-35: 2^32 passes), numeric DO ends (TR A-59 vs asm21k ambiguity),
  UNTIL NOT LCE, ELSE without a condition, wrapping offsets, `Rx - Ry + CI`
  without `- 1`, label arithmetic, inexact float literals.
- **Encoder-level note:** `count = 0` is still encodable.
- **Consequence:** g21k is out of the build path. It remains an offline test
  reference only.
- **Open:** the module writer still encodes only v0.2 forms. Packaging
  lab-asm output (relocations, ret_sync) is G4 step 8.

## 2026-12-27 · Coordinator check: A8 surviving mutant C16 ("v0.8 ops not pairing barriers")

- **Verdict:** EQUIVALENT under the current lowering, with a caveat (TEST +
  reasoning). Scratch: scratchpad/c16.
- **Why it is equivalent:**
  - The pairing pass checks only vreg dependencies, not status flags.
  - Flag safety rests on two lowering invariants:
    1. an integer compare must have exactly one use, so COMP is emitted
       directly before its only reader (sharc-kc rejects any other form);
    2. i64 add/sub halves are emitted adjacent.
  - `merge()` only replaces s[i] or s[j] and erases the other. It can never
    place an instruction between two adjacent instructions, so no fmul/fadd
    pair can land between a flag producer and its consumer.
- **Evidence:**
  - Four targeted IR cases, built with the mutant compiler:
    - COMP + `IF LT` with fmul/fadd around them;
    - loads hoisted;
    - plain pairing;
    - i64 sub with float work after it.
  - With the mutant, one case pairs across the COMP: the fadd moves above the
    COMP, which is flag-safe. The other outputs are identical to the
    original.
- **Caveat:** the barrier is load-bearing defensively. If a later change
  separates a flag producer from its consumer (for example multi-use
  compares, or scheduling between the i64 halves), removing it would
  miscompile.
- **Recommendation to the A8 lane:** add a test that pins the adjacency
  invariant.

## 2026-12-27 · A8 independent three-way check: PASSED (oracle c4e397b; integration.a8.threeway)

- **Gate:** `LAB_JOBS=4 bash scripts/g3v8.sh`: Debug 337/337 and Release
  337/337. That includes `integration.a8.threeway` and
  `oracle.a8.{rows,second,mutation}` (TEST). The oracle lane diff touches
  only `oracle/`.
- **Method:** for each of the 14 A8 kernels of v0.4–v0.8 (clip_knee,
  clip_knee_abs, comp_knee, biquad, ms_width, pow_n, smooth8, decay_nest,
  shaper2, q31_pan, iclamp, phase64, rect_limit, quant):
  1. lab-asm assembles the sharc-kc `.s` to exactly the asm21k words
     (10–33 words per kernel);
  2. those words run on lab::v8::run with I7 = 0 and 1;
  3. every output slot is compared with the oracle rows, which are derived
     from the C source and DOMAIN_V3–V8 without sharc-kc, the decoder or the
     machine;
  4. there must be no DM write outside the declared slots.
- **Results:**
  - 4676 runs, 0 failures: 3826 exact `ok` matches, 798 expected
    `unsupported_number` rejections, and 52 `ok_or_rejected` rows that ran
    and matched.
  - Of those, rect_limit with +0 accepts when the condition is false, as
    DOMAIN_V8 §5 allows.
  - Negative controls: one zeroed word gave 248 failures, and a 1-bit
    expected-value error gave 2 of 2 failures.
- **Oracle choices** (oracle/HANDOFF.md):
  - C is evaluated as written, with no reassociation or FMA;
  - `(int32_t)` follows IR-SUBSET-V8 TRUNC;
  - C-UB inputs are not drawn.
- **Consequence:** every A8 kernel now has an independent compiler →
  assembler → machine → oracle chain.

## 2026-12-28 · G3h (contract v0.9: DAG1 addressing and circular buffers, D-029): ACCEPTED

| Lane | Commit | Evidence |
|---|---|---|
| decoder | 7a1f07c | Fields confirmed from the TR page renders. cases_v9 has 2460 rows. valid/invalid/sweep (37.7 M)/v8_equiv (56.5 M). 78/78 lane mutants killed |
| machine | f1989a6 | dag/random (200k, plus 1M with seeds 1 and 7)/v8same/seq/fields. 47/48 lane mutants killed; the survivor `mod >= 0` → `> 0` is equivalent at M = 0. NOTES_V9 cites a page for every rule |
| oracle | 3802cab | lab.v9ops.v1 1121 rows, lab.v9kernels.v1 1048 rows. A second method agrees on 2 seeds per file. 33/33 mutants caught. Earlier hashes unchanged |
| g21k | f70c830 | 3 kernels, 58 words, verbatim. 800-row corpus, all equal to the TR word. 89 probes. OBS: a plain `DM(n, Ia)` is Type 15; Type 4 premodify is produced only by `IF TRUE`/compute spellings |
| assembler | 4ef6fcc + 2c54f94 | All v0.9 forms. The `IF TRUE` → Type 4 choice and the unary `+` rejection were found by the coordinator check and fixed |

- **Gate:** `LAB_JOBS=4 bash scripts/g3v9.sh`: Debug 359/359 and Release
  359/359, clean trees, GCC 13 (TEST). The 3 module.* tests skip by design.
- **Coordinator three-way checks (integration/v9probe + g3v9.py, TEST):**
  - **asm:** every statement-level asm21k word from v4 to v9. The lab
    assembler word equals the asm21k word, lab::v9::decode accepts it, and
    the decoded fields equal the assembler's Instruction. Counts:
    - v9: 733 agree, 67 rejected by both;
    - v8: 585 / 22;
    - v7: 85, v6: 48, v5: 31, v4: 57;
    - V9 kernels: 54;
    - 306 label rows are covered elsewhere.
  - **ops:** all 1121 oracle rows through lab::v9::execute, with the full
    machine state compared (ok 734, bad_address 171, unsupported_state 150,
    bad_register 49, unsupported 17).
  - **kernels:** 1048 rows × (I7 0/1 × status 00000/7ffff) on the asm21k
    words. Compared: outputs, state, steps, status, and the rejection class
    and PC.
  - Each check has a built-in negative control.
- **Coordinator mutation check:** 21/21 caught at run time, with the
  machine's static_asserts removed (scratchpad/mutc9):
  - machine (13): B → I, L → I, I7 post, imm6 wrap, both wrap edges,
    |M| = L, B + L, premodify update, post address, the Type 15 relaxation,
    atomicity, sext6;
  - decoder (5): U polarity, D bit, L/B class, M width, Type 4 COND;
  - assembler (3): D/U bits, the Type 4/15 choice, U inversion.
- **Contract amendments during G3h:**
  - O9-1: a `dag` value on a non-dag op is unsupported, and the other unused
    fields are ignored;
  - O9-2: citation fix.
- **Narrowing against the proposal:** A9-6, COND = TRUE only.
- **Readings still to confirm on hardware (owner-gated):** HV-circ,
  HV-imm6wrap, HV-modwrap, HV-cb7, HV-lwrite, HV-premod, HV-condmove.
- **asm21k quirks recorded (g21k REPORT):**
  - 6-bit values 32..63 wrap with a warning;
  - 32-bit overflow is clamped;
  - Type 3 premodify and Type 15 same-DAG reads are accepted, although the
    TR forbids them.

  The lab assembler rejects all three.
- **Next:**
  - A8: v0.9 addressing emission (pointer increments in loops, circular
    buffers via an explicit builtin);
  - then the shifter, or the G4 packaging of lab-asm output.

## 2026-12-28 · A8 v0.9 addressing emission merged (aad6e18)

- **Lane:** llvm 2e889c8 (base 6c0eef0). It touches only
  experimental/llvm-sharc/.
- **Emitted:**
  - array and circular-buffer ABI slots;
  - constant-index Type 14 loads and stores;
  - affine DO-loop streams (Type 15 setup, then Type 4 or Type 3);
  - `__sharc_circ_*` builtins as validating Type 3 circular postmodify.
  - I7 is never postmodified or written, and every L is set explicitly.
  - New kernels: delayv, fir8, comb, blockgain.
- **Evidence (TEST, from the lane):**
  - The IR interpreter, native C and the real lab::v9::run agree bit-exactly.
  - 102 asm21k words equal the lab-asm words and decode to the listing.
  - 92 out-of-domain vectors give unsupported_state.
  - Mutation check: 22/22 killed.
  - All older outputs are byte-identical.
- **Coordinator gate:** `scripts/g3v9.sh` 366/366 in Debug and Release,
  llvm_sharc 38/38.
- **Accepted lane choices:**
  - Linear streams are initialised by writing B, which also sets I.
  - The ADI C-runtime I7/M reservation stays an open ABI point. It is not
    implemented, and the lane's note on it is from memory, not a cleared
    source.
- **Next:**
  - oracle rows for the 4 v0.9 kernels and a v9 three-way check;
  - G3i (v0.10 shifter) lanes: decoder 5145f08, oracle 5cf6365, g21k
    af5e9e7 and assembler c396e52 are done; the machine lane is running.

## 2026-12-28 · G3i (contract v0.10, shifter) accepted; A8 v0.9 three-way check passed

- **Lanes** (scope checked: each touched only its own folder):
  - decoder 5145f08;
  - machine 399e59e;
  - oracle 5cf6365 (v10 rows, including O10-1) and f896853 (a8v9 rows);
  - g21k af5e9e7;
  - assembler c396e52 and c9cb00a.
- **Contract:** DOMAIN_V10 (5fe3799), plus amendment O10-1 (8b34f76). O10-1
  makes a data8 _i op whose imm[11:8] ≠ sext(imm[7]) `unsupported` at execute
  level, matching the decoder. It came from an oracle-lane question.
- **Lane evidence (TEST):**
  - Decoder: 4651 case rows and about 118 M sweep/equivalence checks;
    mutation check 96/96.
  - Machine: every count in −31…31, the bit and field edges, a full field
    sweep of 1.83 M cases, and 200 k random cases against an independent
    reference; mutation check 38/38.
  - Oracle: 2295 op rows and 1226 kernel rows, cross-checked by a second
    method; mutation check 42/42.
  - g21k: all 3 kernels assemble verbatim (54 words); a 1625-row corpus.
    SHIFTOP = OPCODE[7:2] holds for all 15 ops (OBS, asm21k only).
  - Assembler: bit-exact on every accepted corpus word; mutation check 28/28.
- **asm21k findings** (g21k R16; the lab assembler does not copy them):
  - data8 wraps modulo 4096, with no message. 4 such words alias a different
    valid operand, e.g. `BY 4096` assembles as `BY 0`.
  - Negative bit6/len6 values wrap modulo 64.
  - `(EX)` on FEXT is dropped silently.
  - The TR p. A-39 example spelling is a syntax error.
- **Coordinator integration** (integration/v10probe.cpp, g3v10.py):
  - **asm:** 1465 v10 corpus words plus the older corpora and 49 kernel words
    agree three ways. Two Type 6 sub-checks were added after the coordinator
    mutation check:
    - the 22 wrapped asm21k data8 words decode exactly per the DATAEX rule;
    - 9945 words with a blank bit set (including bit 22) are rejected.
  - **ops:** all 2295 rows pass.
  - **kernels:** all 1226 rows pass, × I7 {0,1} × start status {000000,
    3fffff}. No DM writes outside the declared slots.
  - **Coordinator mutation check: 28/28 caught at run time**
    (scratchpad/mutc10).
    - M3 and M4 needed the machine's constexpr static_asserts disabled, since
      those already reject them at compile time.
    - D2 (DATAEX rule) and D6 (bit 22) survived the first run, which led to
      the two Type 6 sub-checks.
- **Gate fix:** with the g21k tables present, assembler.reject failed on two
  asm21k-evaluated spellings (`BY +3`, `BY 0x08:010`) that have no TR word.
  The lane changed the rule: such rows must equal the asm21k word (c9cb00a).
- **A8 v0.9 three-way** (integration.a8v9.threeway):
  - lab-asm words equal the asm21k words for delayv, fir8, comb and
    blockgain;
  - lab::v9::run, with junk DAG1 registers, reproduces all 726 independent
    oracle rows: outputs, state and pointer words, no stray DM, L is 0 or
    unchanged at exit;
  - error classes match on the 68 rejected rows;
  - this includes fir8's zero-first-product row, the oracle's one open point.
- **Gate:** `scripts/g3v10.sh` 392/392 in Debug and Release.
- **Open, owner-gated:** the 10 v0.10 HV checks (HARDWARE-VALIDATION.md).
  HV-shsv, HV-orsz and HV-shiftop must be settled before the SV/SZ conditions
  enter a contract.
- **Next candidates:**
  - A8 shifter emission (shl/lshr/ashr/and-mask patterns to LSHIFT, ASHIFT
    and FEXT/FDEP);
  - G4 packaging of lab-asm output;
  - EXP/LEFTZ in a later contract.

## 2026-12-28 · A8 v0.10 shifter emission merged; independent three-way check passed

- **Lanes** (scope checked: each touched only its own folder):
  - llvm 68a30c3 (merge 3d87d64): sharc-kc emits the v0.10 shifter
    (IR-SUBSET-V10.md). Constant shl/lshr/ashr become Type 6 LSHIFT/ASHIFT.
    Variable shifts become Type 2 by Ry or 0 − Ry, with a `BCLR Ry BY Ry`
    count check, so the machine gives unsupported_number exactly when
    y ∉ 0..31. fshl/fshr(x, x, c) become ROT, with `FEXT c BY 0:5` for a
    variable c (exact for every c). Also FEXT (SE), FDEP, OR FDEP and
    OR LSHIFT; BSET/BCLR/BTGL for constant bits. Never emitted: BTST, SV/SZ
    conditions, EXP/LEFTZ/FPACK, Type 6 with an access, conditional shifter
    ops. No emitted output reads SV/SZ/SS. Kernels: xorshift (15 words),
    bitcrush (19), field12 (20), flagrot (20); 10 new negative cases.
    Lane gate 398/398 Debug + Release; older outputs byte-identical.
  - oracle 8e0a7ac (merge in integration): `lab.a8v10.v1`, 1197 rows (1146 ok,
    51 bitcrush unsupported_number), sha256 5589cdfc…7fef, from the C, the
    .abi files and the stated domains only; second bit-string method agrees;
    mutation check 30/30.
- **Coordinator review (DOC/TEST):** the four `.s` listings were checked by
  hand against the C (field positions and lengths, count check coverage,
  register liveness across the delay slots).
- **Three-way** (integration/a8v10_threeway.py, `integration.a8v10.threeway`):
  - lab-asm words equal the asm21k words (expected/asm21k_words_v10.tsv) for
    all four kernels;
  - lab::v10::run reproduces all 1197 oracle rows from three entry states
    each (junk R0–R15 and DAG registers; status 000000, 3fffff and junk):
    outputs and state equal, no stray DM, I/M/L/B unchanged; the 51 rejected
    rows give unsupported_number. Outputs therefore do not depend on the
    entry SV/SZ.
  - Coordinator emission mutants (scratch copy, words regenerated): dropping
    `(SE)` from field12's FEXT 12:12 → 267 failures; replacing bitcrush's
    count check → 21 failures (negative counts). Both caught.
- **Gate:** `scripts/g3v10.sh` (now also requiring the llvm_sharc.v10.*,
  oracle.a8v10.* and integration.a8v10.threeway tests) 403/403 in Debug and
  Release (3 module.* skips, as designed).
- **Open:** Q10-1 (llvm lane): allow BTST, or another non-writing op that
  faults outside 0..31, to replace the scratch-register count check. Not
  blocking. The emission inherits the HYP of HV-shsv/HV-orsz only in that
  no output reads SV/SZ.
- **Next candidates:** G4 packaging of lab-asm output; EXP/LEFTZ in a later
  contract; the ADI C-runtime I7 ABI point.

## 2026-12-28 · G4p (packaging of lab-asm output, D-031): ACCEPTED offline

- **Interfaces:** include/lab/MODULE-PACKAGING.md (289b9e3) plus amendments
  G4-A1 (e4498d4, 5d5b489), G4-A2 (21e3954) and G4-A3. Loader facts are
  DOC-3P (snd-pulsar ff06f21, read only). Per-instance state lives in
  seg_mod. Slot operands become relocations (`inputN`, `_out<j>`,
  `_priv + off`, `ret_sync`). Assumptions HYP-P1 (params are sync pads),
  HYP-P2 (no preset words), HYP-P3 (f32 pad range), HYP-P4 (param_array
  written by the host, initialised 0), HYP-C1/C2 (cycle model).
- **Lanes** (scope checked: each touched only its own folder):
  - g21k 76f0caf and 751c5aa: asm21k COFF relocation reference, with its own
    COFF reader. 25 synthetic sources, then all 29 sharc-kc `--module`
    sources (0 rejects, 0 warnings, all linked; 237 relocations, of which 13
    are internal). Eight asm21k behaviours differing from the interface were
    raised as Q-G4-1…8 and answered in G4-A1.
  - assembler cf62baa and 70a962a: `lab-asm --format obj` (lab.obj.v1). 72
    rejection probes, including every form asm21k accepts silently.
    Property test: obj words with the relocations resolved equal
    `--format words`. `--format words` is byte-identical on 83 sources × 8
    option sets. Mutation check 13/13.
  - llvm eb7fcbd: `sharc-kc --module` for 29 kernels. delayv is refused
    (G4-A2: it would need Type 15 DAG moves). The absolute emission is
    byte-identical. Emulator check at two placements.
  - module e96193f: `write_kernel_module.py`, a flow cycle model with loops,
    reader/inspector/re-implemented and upstream loader extensions, and
    `link_image.py`. 32 modules (29 kernels + 3 own sources) are
    deterministic. labgain/labnoop are byte-identical.
- **Coordinator checks (TEST):**
  - `integration.g4.reloc.kmod`: for all 29 kernels, lab.obj.v1 against the
    asm21k COFF tables. The 224 extern relocations are equal (word, type,
    symbol, field). Internal references agree at the linked level at seg_sync
    0x9000 and 0x8A37, and the asm21k image reproduces ld21k's link. The
    negative control (one bit in a relocated field, or in a plain word) is
    caught in 29/29. `integration.g4.reloc.synthetic` does the same for the 3
    in-scope synthetic sources; lab-asm rejects the other 22.
  - `integration.g4.exec`: each kernel goes lab-asm obj → .dsp → link_image,
    with both loaders, which must agree, at DSP 0 (0x8200/0xC520) and DSP 5
    (0x9000/0xD000). It then runs on lab::v10, with junk registers and
    three entry statuses: 19,200 runs. 21 kernels reproduce the independent
    oracle rows (lab.a8, lab.a8v9, lab.a8v10): outputs, state,
    state_array, circ buffers and pointers (translated to the module frame),
    and the error class on rejected rows. The 8 oldest kernels (no oracle
    rows) are checked DIFFERENTIALLY against their absolute images only.
    Every run has no stray DM write and I7/M7/B7/L7 intact, and the maximum
    steps ≤ syncCycles. The negative control (`.negative`) is detected in
    29/29.
  - One harness correction: the first version also required I0–I6/M/B to be
    unchanged. That is wrong for the v0.9 kernels (IR-SUBSET-V9 §4 makes them
    scratch), so it now uses the a8v9 rule.
- **Gate:** `scripts/g4p.sh` (the G3i list plus 49 G4p tests and the
  `llvm_sharc.module.asm.*` tests; LAB_SNDPULSAR_DIR required, and the
  upstream tests must not skip): 456/456 in Debug and Release.
- **Over budget:** pow_n, syncCycles 65550 > 937 (60 MHz). It is packaged and
  checked, but not loadable within a sample period. All other kernels are
  ≤ 143 cycles.
- **Not shown (owner-gated):** acceptance by the real loader/OS on a card,
  the seg_mod/preset layout and pad attributes against an authorised plain
  module (A5 A1), and how the host writes param_array words. No module went to
  hardware; TRIAL-NOOP is not run.
- **Next candidates:** delayv via data-register param routing; register loop
  bounds in the .abi; EXP/LEFTZ contract step; the C-runtime I7 ABI point.

## 2026-12-28 · G4-A4: delayv param routing; all 29 sharc-kc kernels packaged

- **Owner instruction:** "go ahead with delayv param routing".
- **Interface:** MODULE-PACKAGING §9, G4-A4 (2a39be4). In `--module`, a
  param that the absolute emission loads into a DAG register is read as
  `Rk = DM(input<i>, I7); DM(_priv + s) = Rk; <dag> = DM(_priv + s);`. The
  scratch word follows the slot layout. Domain rules and rejections are
  unchanged.
- **Lanes** (scope checked: each touched only its own folder):
  - llvm 7b063c5 and 83ac948: delayv.s, with d → M0 via R0 (`_priv + 17`)
    and step → M2 via R1 (`_priv + 18`). It is 26 words / 26 steps (+2 per
    routed param), all other outputs byte-identical.
    - Structural rule: exactly the triple and nothing else changed;
      straight-line only, otherwise refused. 14 broken texts all flagged.
    - Emulator: 35,840 runs × 3 images bit-exact; the out-of-domain
      pointer/d/step cases give the same unsupported_state as the absolute
      image.
  - module 928f284 and fcf4cda: scratch words are sized, initialised to 0,
    used by Type 14 only, written and read, and without gaps; they are
    reported in the facts and in link_image. There is a new own source,
    kroute, and 11 negative cases. delayv.dsp is 1730 bytes, syncCycles 29,
    with 19 private words.
  - g21k f38a87b: asm21k assembles and links delayv.s with no warnings
    (26 words, 16 extern relocations). The kmod tables now cover 30 kernels
    (253 relocations); the other 29 kernels' rows are byte-identical.
- **Coordinator (TEST):**
  - `integration.g4.reloc.kmod`, with its kernel list now globbed from the
    module directory: 30 kernels, 240 extern relocations equal; delayv
    linked-equal at two bases and against ld21k.
  - `integration.g4.exec`: delayv reproduces all 199 lab.a8v9.v1 rows at two
    placements, with both loaders agreeing (176 ok; 18 unsupported_state and
    5 unsupported_number, as the oracle says). Max steps 26 ≤ syncCycles 29.
    19,598 runs in total.
  - The check now exempts only the scratch words after the slot layout, and
    treats param_array words as read-only.
  - **Gate fix:** the first g4p run failed 1 test,
    `integration.g4.exec.negative`. The differential control flipped one
    input bit, and for phase_acc that bit did not change the result on the
    drawn input (the kernel order had shifted the seeded draws). The control
    now corrupts the reference output of the first ok row (aa4d06e) and is
    detected in 30/30.
- **Gate:** `scripts/g4p.sh` 456/456 in Debug and Release, upstream loader
  tests not skipped.
- **Result:** every sharc-kc kernel (29) is packaged. Only pow_n is over
  budget.


## 2026-12-28 · Studio kit for T0/T1/T2 on DSP 3 (D-032)

- **Owner authorisation (D-032):**
  - T0 (dry link), T1 (TRIAL-NOOP) and T2 (kernel modules) on DSP 3.
  - Operator sharc-lab-verification01.
  - Driver: the owner's snd-pulsar fork, branch integration, 6a1f116.
  - T3 and the HV probes are not authorised. No agent touches the studio PC.
- **Kit:** `integration/studio_kit/` (studio_kit.py, README.md, build_kit.py, mock_pulsard.py,
  rehearse.py) and `scripts/build_studio_kit.sh`.
  - Output: a deterministic tarball containing labnoop.dsp (pinned 62fa5159…), 17 stateless kernel
    modules, expected.json (136 T2 rows), the operator README, a stdlib-only driver and SHA256SUMS.
  - No snd-pulsar code; nothing is compiled on the host.
  - T2 row sources: 12 kernels use independent oracle rows (lab.a8kernels.v1 and lab.a8v10.v1). The 5
    without oracle rows (gain_q31, gain_f32, attenuverter, mixer2, muladd) use lab::v10 predictions,
    labelled "lab-predicted" (TEST, not independent).
- **Fork facts read for the design (DOC-3P, fork 6a1f116):**
  - `load` takes a basename from pulsard's DSP dir.
  - `set` on a sync pad writes both halves of its value slot.
  - Sync-output slots are allocated only when an output is shared. Connecting an output to the `trace`
    node does this (`_capture_slot`, then `share_sync_output`, then `alloc_sync_output`). For an
    already-loaded module, this re-patches the type-3 sites through sysmsg 6, which replaces the low 16
    bits of the word. That is safe because both addresses are below 0x10000.
  - An unconnected output writes its local word with I7 aliasing, and the gap word at
    `off_sync_out(nSO)` absorbs the second half (`off_input(i) = 6 + 2·nAO + nSO + i`).
  - `peek {id, pad:"so"}` reports the slot once one is shared, and the local word otherwise. T2 therefore
    requires every output to have moved to an even, distinct slot before it judges any row.
- **Offline rehearsal (TEST):** `integration.studio_kit.rehearsal{,.corrupt,.nomove}` (skip 77 without
  LAB_SNDPULSAR_FORK_DIR).
  - Setup: the kit is unpacked as the operator would. The lab's synthetic OS stub stands in as
    puls2os3.21k. A mock pulsard (lab reimpl loader plus v10probe, two samples per peek) serves the
    socket. The fork's own pulsar_modules.py is the "installed" loader for T0.
  - preflight, t0, t1, t2, cleanup and collect all pass. T0: all 18 modules' uploaded code and seg_mod
    words are identical between the fork loader and the kit's own COFF relocation.
  - Negative controls:
    - output bit flipped: 17/17 kernels fail;
    - outputs not moved: 17/17 refused, 0 judged;
    - a kit-relocation mutant (extern +1) makes T0 fail with 34 findings (manual).
  - Full Release suite in build-studio-kit: no failures. The 4 upstream-harness tests were skipped
    because LAB_SNDPULSAR_DIR was not set at configure time.
- **Open, owner and operator:**
  - Run the kit at the studio.
  - The module lane is re-pinning its upstream harness to the fork (in progress).
- **Uncertainty:**
  - Real OS images reserve more heap than the stub, so the real placement differs. T0 compares at the
    real placement.
  - The trace ring allocation needs driver record support. Without it, T2 stops before loading anything.

## 2026-12-28 · Module lane pinned to the fork (lab/module 462ef40); kit fix

- **Module lane (TEST):** the upstream harness now pins ff06f21 and the fork 6a1f116 separately.
  - Pin selection is by file hashes. A second audit hook refuses opening any unpinned file in tools/.
  - New `rack` mode for the studio path: `Rack(PULSAR2)` on DSP 3, with set_in_pad, share_sync_output
    and unload.
  - New tests: module.{loader,noop}.{upstream,rack}_fork and module.kmod.{upstream,link,rack}_fork.
  - **ff06f21 vs fork:** identical for all 36 modules in placement, relocated words, ops, heaps after
    load and unload, and the _firstsync restore.
  - **Differences (loader-internal only):**
    - the fork drops placed_syms on unload;
    - its _allocate is all-or-nothing (path not exercised);
    - tcb_base_limit comes from `last` (5 for PULSAR2, as before).
  - **For the kit:** sync slots are never given back, and pulsard has its own slot pool, so slot
    addresses on the card depend on history. The kit already takes them from `peek` after connect.
- **Kit fix:** T0 ran the installed pulsar_modules.py without -B, which wrote __pycache__ for
  sc_decode, sharc_dis and pulsar_boards into the tools directory. The module lane reported this; it
  happened in the read-only fork clone, and I have removed that cache.
  - T0 now runs with -B and sets dont_write_bytecode before importing.
  - The rehearsal fails if tools/__pycache__ exists before or after it runs.
- `LAB_SNDPULSAR_FORK_DIR` is the checkout root everywhere. scripts/g4p.sh now requires it, plus the
  7 fork tests and the 3 kit rehearsals, with none skipped.
- **Gate:** `scripts/g4p.sh` 466/466 in Debug and Release, required tests not skipped; the fork clone is
  clean afterwards.

## 2026-12-28 · Studio results T0/T1/T2 (OBS), finding R1

- Details are in HARDWARE-VALIDATION.md.
- **Passed:** preflight, T0 (18/18 modules; installed loader = kit relocation at the real placement),
  T1 (3/3 cycles exactly as predicted) and cleanup.
- **T2:** 103/136 rows. The integer, fixed-point and shifter kernels are 40/40 exact. Every mismatch is
  in a float kernel, by 1–3 ulp.
- **Finding R1:** the float mismatches are explained exactly by MODE1 RND32 = 0 (32/32 rows of the four
  pure-float kernels with an independent exact model, versus 23/32 under A-8). This means A-8 is
  contradicted for floats on this card and OS. Pinned by `integration.studio.t2.rnd32` (with a
  store-rule negative control).
- **Kit:** unexpected errors are now written to the results. The first T1 attempt had been started
  without the needed privileges (owner; the later steps ran under sudo) and had stopped without a log
  entry.
- **Consequence:**
  - lab::v10 float results, the A8 float kernels and the oracle rows assume RND32 = 1. They stay
    correct under that assumption, but they do not predict this card.
  - The next contract step would add an RND32 = 0 mode (40-bit significand, store truncation) and
    re-check the remaining 7 float kernels' 33 rows offline.
  - This is an owner decision.

## 2026-12-28 · Contract v0.11 (D-033): ACCEPTED; T2b kit prepared

- **Scope:**
  - MODE1 as machine state: RND32 is modelled; BR8, BR0, ALUSAT and TRUNC must be 0; other bits are
    carried.
  - The 40-bit register file and RND32-dependent float precision.
  - Two new ops: `DM(<addr32>) = MODE1` (Type 14) and `DM(<data32>, Ia) = MODE1` (Type 15).
  - Documents: DOMAIN_V11.md and contract_v11.hpp. Amendment O11-1: FIX rounding to ±2³¹ is
    unsupported_number. Note O11-2 on run().
- **Lanes merged:**
  - decoder a4f0e78: lab::v11::decode; cases_v11 5252 rows; v10 equivalence over 4.4 M checks.
  - g21k f179cf8: asm21k OBS. `117b0000c106` and `af7b0000c106` agree with the TR; out-of-range
    operands saturate silently.
  - assembler eabc907: lab-asm MODE1 stores with a type-3 relocation.
  - machine 898c9e3: lab::v11 with exact 40-bit arithmetic. v10 equivalence covers 200 k cases plus all
    v10 vectors; the independent 768-bit reference covers 200 k ops.
  - oracle 132af66: lab.v11ops.v1 (3914 rows), lab.a8v11.v1 (9954 rows) and the blind studio
    prediction.
  - module e58b384: labmode1.dsp (823 B, sha256 ed85a348…, syncCycles 5).
- **Coordinator (TEST, against OBS):**
  - `integration.v11.ops`: 3914/3914 rows.
  - `integration.v11.asm`: lab-asm = asm21k = lab::v11::decode on the corpora and the MODE1 fixtures.
    The 5 out-of-range asm21k departures are rejected by lab-asm.
  - `integration.a8v11.threeway`: 9954/9954 kernel rows, with junk R and X on entry. This confirms the
    oracle's HYP that pointer slots are reloaded from DM.
  - `integration.studio.t2.replay_v11`: the 17 kit modules on lab::v11 reproduce all 136 measured T2 rows
    with RND32 = 0. With RND32 = 1 they reproduce exactly the 103 rows the kit judged equal; TRUNC = 1
    gives unsupported_state.
  - `integration.studio.t2.oracle_blind`: the oracle's blind prediction (input columns only) equals the
    hardware on 136/136 rows. This is a second, independent implementation of v0.11 matching the card.
- **Gate:** `scripts/g4p.sh` 509/509 in Debug and Release. That is every prior gate test plus the 46
  v0.11 tests and the T2b rehearsals, with no required test skipped.
- **Finding R1:** now explained by a binding model. It stays HYP-R1 until T2b reads MODE1 directly.
- **T2b kit (prepared; running it needs the owner's go-ahead):**
  - `scripts/build_studio_kit.sh --t2b` builds lab_mode1.dsp plus the 17 T2 modules (unchanged) and
    136 fresh rows.
  - The rows are predicted by lab::v11 at RND32 = 0. Where the oracle has the kernel, they equal its
    a8v11 rows; for the 4 pure-float kernels, they equal the exact model.
  - 12 kernels have rows that separate the modes.
  - Rehearsals: `integration.studio_kit.t2b.rehearsal` passes. The `.wrongmode` control (RND32 = 1)
    flags exactly bit 16 and fails all 12 mode-separating kernels.

## 2026-12-28 · Studio T2b (D-033): PASS. R1 confirmed by OBS

- **Runs:** owner-run on DSP 3, operator sharc-lab-verification01, kit sha256 70085d18….
  - preflight, t0 (19/19), t2 and cleanup at 20:45-20:51.
  - mode1 and cleanup at 20:54, after I pointed out that mode1 had not been run.
- **mode1:** MODE1 = 0x000014FC, the same on 3 loads and in both halves. RND32, TRUNC, ALUSAT, BR0 and
  BR8 are all 0.
- **t2:** 136/136 fresh rows equal. 72 of them, on 12 kernels, would differ under RND32 = 1.
- **Card state:** DSP 3 and the other DSPs were back at baseline after every step.
- **Tests (TEST against OBS):**
  - `integration.studio.t2b.mode1` pins the word.
  - `integration.studio.t2b.rnd32`: the exact model gives M32 32/32 and M24 8/32.
  - `integration.studio.t2b.replay_v11`: lab::v11 reproduces 136/136 at MODE1 = 0 and at the measured
    word; RND32 = 1 misses exactly the 72 mode-separating rows.
  - The T2 replay now also passes with the measured word.
- **Preflight note:** studio tools at 739a2a6. `pulsard.py` differs from the fork pin 6a1f116; the
  socket protocol was unaffected.
- **Implications (HYP, recorded in HARDWARE-VALIDATION.md):**
  - Modules run on the secondary register banks.
  - IRPTEN = 1, so cycle estimates are lower bounds.
- **Default MODE1:** changed to the measured word by D-034 (next entry).

## 2026-12-28 · D-034: default MODE1 = 0x000014FC (Pulsar II, OBS). ACCEPTED

- **Owner go-ahead:** "yes, go ahead with D-034".
- **Contract (1383164):**
  - `lab::v11::mode1_default` = `mode1_pulsar2` = 0x000014FC. `Machine{}` and the v11 runner default
    follow it.
  - `mode1_v10` = 0x00010000 names the v0.10-equivalent word.
  - No semantics change. DOMAIN_V11 §2 and §5 are updated, and tests/contract_v11.cpp pins the new
    values.
- **Machine lane (101ca4d, merged 448c0b5):**
  - The v0.10-equivalence tests name `mode1_v10`.
  - New case `default_mode1_d034` in machine.v11.rnd32: the default machine equals an explicit MODE1 = 0
    on a float row where RND32 matters.
- **Unaffected:** the oracle, module lane and integration scripts, which pass MODE1 explicitly per row.
  The frozen contracts v0.1-v0.10 keep A-8.
- **Gate:** `scripts/g4p.sh` 512/512 in Debug and Release, including the three T2b result tests.
- **Follow-up (non-blocking):** oracle docs (V11-SCHEMA.md, A8V11-SCHEMA.md) still call 0x00010000 "the
  default" in their own sense of the earlier-contract word. The oracle lane can reword them on its next
  task.

## 2026-12-28 · Kit re-pin 739a2a6, licence D-035, studio T3 round 1 (D-036), publication audit

- **Re-pin (D-032 amendment):**
  - The kit pins the studio tools at 739a2a6, and build_kit refuses any other fork HEAD.
  - The re-pinned T2b kit (aa78ee9b…) was offered but not run. T3's preflight confirmed the pin
    instead.
- **Licence (D-035):** GPL-2.0-or-later (`COPYING`, `NOTICE.md`, README). Publication itself is not
  decided.
- **T3 round 1 (D-036), OBS:**
  - 17/17 controls equal and 30 HV rows recorded, with the DSPs back at baseline.
  - `integration.studio.t3.model` reproduces 47/47 rows, and five alternative readings are ruled out.
  - Findings T3-S1, T3-B1, T3-F1 and T3-X1 are in HARDWARE-VALIDATION.md. Notable: FIX overflow
    returns 0xFFFFFFFF. Check it against the TR, which is not available on this host.
  - The contract is unchanged; bringing these cases in would be a v0.12 decision.
- **Publication audit:** `PUBLICATION-AUDIT.md`.
  - Clean: no secrets, no vendor or private files in history, no copied code from snd-pulsar, g21k, MAME
    or VCV.
  - Decisions F1 (vcvref follows VCV Fundamental: recommend GPL-3.0-or-later for `reference-models/`)
    and F4 (identity in history: keep).
  - Fixes F2, F3 and F6, optional F7 and F8.
- **Gate:** `scripts/g4p.sh` 513/513 in Debug and Release on e0c74d0. With the model test, 514.

## 2026-12-28 · Publication readiness

- **D-037 fixes:** applied, main a96c4a4, `scripts/g4p.sh` 514/514 with default paths.
- **Fresh clone of main, no external checkouts:** 493 passed, 19 skipped (the snd-pulsar/fork tests and the
  kit rehearsals). Two failed: `integration.studio.t{2,2b}.replay_v11`. The replay rebuilt the kit through
  the fork pin check.
  - Fixed: the replay builds an unpinned kit ("offline replay only") without the fork, and preflight
    refuses any kit without a pin.
- **ROADMAP.md:** refreshed (G3j, G5 in progress, publication, next milestones).
- **Branches:** every lane branch is merged into main, so pushing main loses nothing.

## 2026-12-29 · Studio T3 round 2 kit (D-038): prepared and rehearsed

- **Owner:** "go ahead with T3 round 2".
- **Kit:** sharc-lab-studio-kit-t3r2. Six original probe modules (integration/studio_kit/t3r2/), 33 rows: 17
  judged against lab::v11 at 0x000014FC, and 16 recorded.
- **Evidence:** TEST (offline rehearsal on the mock pulsard). The round 1 kit still builds byte-identical
  modules: the SHA256SUMS module lines match the copy in the round 1 results tarball.
- **Safety:** the DAG probes save and restore I1/M1/L1/B1. lab::v11 confirms that every DAG register is
  unchanged at exit for every row it completes.
- **Next:** the owner runs the kit on DSP 3 as sharc-lab-verification01; then derive the observed table and
  a round 2 observation model.

## 2026-12-29 · Studio T3 round 2 results (OBS): observation model 33/33

- **Run:** the owner ran sharc-lab-studio-kit-t3r2 on DSP 3 as sharc-lab-verification01.
  - Fingerprint ff06748e…, tools at 739a2a6.
  - preflight, t0 and cleanup passed. The DSP status afterwards is identical to the baseline.
- **Rows:**
  - 14 judged rows are equal to lab::v11, and 16 are recorded.
  - 3 judged t3_dagc rows differ only in a premodify read outside the probe's marker buffer
    (environment data): a probe design fault, documented in HARDWARE-VALIDATION.md.
- **Evidence:** OBS, plus TEST `integration.studio.t3r2.model`. It reproduces 33/33 rows on both halves; 12
  alternatives are ruled out.
- **Settled:** HV-pcrel, HV-call, HV-short, HV-tie (32-bit), HV-prec (value), HV-fixtie, HV-truncneg,
  the zero sign, HV-circ, HV-premod, HV-lwrite and HV-imm6wrap.
- **Contract:** unchanged. The new behaviours are candidates for v0.12 (owner decision).

## 2026-12-29 · Contract v0.12 (D-039): ACCEPTED

- **Scope:** the values measured in T3 rounds 1/2, brought into the contract (DOMAIN_V12 L1–L10).
  - Shift, bit and field ops for every register count.
  - FIX/TRUNC to ±2³¹ (0xFFFFFFFF / 0x80000000).
  - TRUNC of −1 < v < 0 (0).
  - Exact zero sums (+0), −0 products and discarded overflowing products, under RND32 = 0.
  - Type 3 with M = L, and Type 4 circular postmodify.
  - **New state:** `Machine::unknown`. Flags the card did not show are unknown, and a condition that
    depends on one is `unsupported_state`.
  - No new forms or encodings.
- **Rulings:** O12-1/2, A12-1…6 and D12-1 (TR pp. B-39/B-40 checked: the +2³¹ value agrees; AI is
  unknown).
- **Lanes merged:**
  - machine 0f11a00: lab::v12, 12 machine.v12.* tests, 16 mutants caught. The first cross-lane run caught a
    bug: bclr_i/bset_i/btgl_i lifted by mistake; now fixed.
  - oracle 4ce0098: lab.v12ops.v1, 6497 rows, sha256 59942e27…; second method; oracle.v12.*.
- **Coordinator (TEST, against OBS):**
  - `integration.v12.ops`: 6497/6497 rows, 1437 of them with unknown flags, with negative controls.
  - `integration.studio.t3.replay_v12`: 79/80 T3 rows reproduced through the real modules; 42 of them
    were newly supported. The 80th has a −0 operand, which is not lifted.
  - `integration.studio.t2.replay_v12`: 136/136.
- **Open:** the unknown flags (round 3 probes), the −0 operands, and the immediate shifter forms.

## 2026-12-29 · T3 round 3 kit (D-040): BUILT, awaiting the owner's DSP 3 run

- **Probe-only assembler extension:** `lab-asm --probe-ext` (assembler a9b0969, 76e2212), forms P1–P5 of
  include/lab/PROBE-EXT.md. The contract and the decoder are unchanged; the decoder rejects every probe word.
- **Independent encodings:** asm21k fixture (g21k 8302d7c, 529 rows). `integration.probeext.asm`: 52 probe
  sources (475 words) equal to asm21k, 2 rows where lab-asm follows the TR over an asm21k departure, 40 TR/asm21k
  rejects also rejected, 16 valid forms outside P1–P5 rejected on purpose; no differing accepted word.
- **Cycle model:** Types 7 and 13 (module 12df7b2, HYP-C3/C4 upper bounds; condition loops need a trip bound).
- **Kit:** 15 modules, 89 rows, 2 judged (t3_fix controls), the rest recorded. Two independent reviews:
  - first: unbounded loop counts from unconnected inputs (DM sweep / 2³²-pass loop), and a MODIFY through I7
    with unknown L7/B7. Fixed by clamping every count and offset; HV-cb7 deferred to a read-only DAG7 probe.
  - second: no memory-safety or termination fault for any 32-bit input; t3_cmov readback fixed.
- **Gate:** G4p 557/557 Debug and Release (commit 21c9b80).

## 2026-12-29 · Corpus survey tooling (D-041): MERGED

- `integration/corpus/` (ingest, decode via the pinned upstream sc_decode, survey with lab::v12). Licensed
  (seg_id) modules are deleted unread; all vendor-derived data stays in `$LAB_CORPUS` outside the repository.
- Local run on the owner's Scope v7/SDK/5.1 installers and the bcmodular archive: figures are OBS-local and are
  not recorded here (D-041).
- Test: `integration.corpus.tools` (synthetic inputs only).

## 2026-12-29 · T3 round 3 results (D-040): RECORDED

- Run 14:21 on DSP 3; DSP 3 back at its baseline. 89 rows (`observed/t3r3-20261229-142157.tsv`), controls 2/2 equal.
- `integration.studio.t3r3.flags`: 1140 flags and 188 values equal to lab::v12; **MM-002** (ASHIFT SV only on
  overflow, TR says any left shift) is a contract defect in v0.10–v0.12; 72 v0.12-unknown flags observed.
- `integration.studio.t3r3.model`: HV-par, HV-modwrap, HV-condmove, HV-lcnt, HV-dot settled (33 rows).
- Details: HARDWARE-VALIDATION.md, T3 round 3. Next (owner decision): contract v0.13 = MM-002 fix plus the
  observed flags and forms.

## 2026-12-29 · Contract v0.13 (D-042): INTEGRATED (gate pending at commit time)

- DOMAIN_V13 + contract_v13.hpp: MM-002 fixed (ashift sv = overflow), observed flag rules F1–F11 (F2i unknown), forms
  B1 conditional jump_pc6 with compute, B2 MODIFY, B3 conditional Type 3, B4 DO UNTIL with the observed e−2 timing.
- Lanes: decoder a688b70, assembler 0332fe4, machine e844b38, oracle e098a98. Rulings A13-1…A13-6, Q13-2.
- Round 3 on lab::v13: no flag difference, no unknown flag (`integration.studio.t3r3.flags_v13`).
- Open: HV-ashi, HV-ashsv0, HV-mvneg, HV-condL, HV-cb7 (DOMAIN_V13 §7); P1 stays probe-only.

## 2026-12-29 · T3 round 4 (D-043): draft run RECORDED; corrected kit in review

- The owner ran the unreviewed draft kit (17:31). Results are in HARDWARE-VALIDATION.md (round 4 draft):
  - the immediate and OR ASHIFT sv follow F1 (43/43);
  - HV-condL is closed for EQ/GE;
  - zero sums are as F11;
  - a discarded overflowing product gives MN = sign and MV = 1 for both signs;
  - t4_cb7 set CB7S.
- Tests: `integration.studio.t3r4.flags_v13` and `integration.studio.t3r4.condl_v13`.
- Corrected kit: t4_cb7 dropped, and t4_mvneg split into t4_mvd and t4_mvw. Pending a second independent review.
  DSP 3 needs a reset before it runs.

## 2026-12-29 · Contract v0.14 (D-044): STARTED

- The round 4 corrected kit (sha256 78f585ec…) is built and reviewed, and not run. Run it at the owner's choice;
  reset DSP 3 first.
- v0.14: DOMAIN_V14.md, contract_v14.hpp, `contract.v14`. Machine and oracle lanes briefed; integration next.

## 2026-12-29 · T3 round 4 corrected kit (D-043): run 19:25, RECORDED

- The run repeats the draft's rows exactly and attributes MVS to a discarded overflowing product. The DOMAIN_V14 G3
  amendment makes mvs = 1. New tests: `integration.studio.t3r4run.flags_v13` and `integration.studio.t3r4run.condl_v13`.

## 2026-12-29 · Contract v0.14 (D-044): INTEGRATED

- Machine lab::v14 (2b034a2) and oracle lab.v14ops.v1 (b2a1867, sha256 d15957f8…) agree on all 5863 rows and 642
  programs.
- The round 3 and round 4 hardware records replay on lab::v14 with no difference and no unknown flag left in
  round 4. Rulings: A14-1 and R14-1.
- Open (DOMAIN_V14 §6): MVS of a written overflowing product, HV-cb7 (needs read-only IMASK and IRPTL first), HV-lbr.

## 2026-12-30 · T3 round 5 (D-045): kit RELEASED
- P1 extended to stores of IMASK, IRPTL, IMASKP (PROBE-EXT.md). Merged assembler 0b2ed4d (DOC) and g21k b2f0227
  (OBS, asm21k): lab-asm equals asm21k on all 87 P1 fixture rows; tests `assembler.probeext.*`,
  `research.g21k.probeextirq.*`.
- Kit: t3_fix, t5_irq, t5_mvw, t5_mvx, t5_post (README_T3R5.md); rehearsal `integration.studio_kit.t3r5.rehearsal`.
  Independent review: no blockers; fixes applied (2e2f482), rebuilt kit confirmed.
- Released kit `sharc-lab-studio-kit-t3r5.tar.gz`, sha256 b56bbb59…, lab_commit 2e2f482. Reset DSP 3 before and
  after the run.
- Gate 607/607 Debug and Release (d77c338; 2e2f482 changes only README_T3R5 and DECISIONS).

## 2026-12-30 · T3 round 5 (D-045): run 12:18, RECORDED
- DSP 3 back at its baseline. IMASK 0x00020003: CB7I, FIXI, FLTOI, FLTUI, FLTII masked (OBS, replaces DOC-3P);
  FLTOI latches while masked; FIXI/AOS set before the first probe (source not attributed). HV-mvw-s closed: a
  written overflowing product sets MVS (MOS/MUS/MIS clear), mn = sign, mv = 1, ±Inf, both forms.
- Observed table `integration/studio_kit/observed/t3r5-20261230-121854.tsv`; test `integration.studio.t3r5run.facts`.
- Next candidates: contract v0.15 (lift the written overflowing product); IR-SUBSET-V11 for the VCV-on-SCOPE
  request (compares as values, nsw/nuw, unsigned compares); HV-cb7 with a reset after the run.


## 2026-12-30 · Contract v0.15 (D-046): INTEGRATED
- H1: a written overflowing float product gives ±Inf, mn = sign, mv = 1, mu = mi = 0, mvs = 1 (OBS, T3 rounds 4–5).
- Lanes: machine bfa3535 (`machine.v15.h1`, `machine.v15.extend` 300000 cases, seed 21065), oracle 18e0312
  (lab.v15ops.v1, pin be2d27d1…, 4012 rows, 803 programs). Rulings R15-1..R15-5, O15-2 (DOMAIN_V15 §1).
- `integration.v15.ops` PASS; `integration.studio.t3r{3,4run,5run}.flags_v15` PASS (H1 rows predicted).

## 2026-12-30 · Gate speed (owner request)
- `scripts/g4p.sh` runs Debug and Release concurrently (LAB_JOBS split; `LAB_G4P_SERIAL=1` keeps the old order).
  Gate runs use LAB_JOBS=24 (the host is shared; never all cores). First run at 32d02ec: 619/619 in both, 282 s
  wall time (the LAB_JOBS=4 serial gate took about 20–25 min). Failure in either configuration fails the gate
  (checked for an explicit exit and a set -e failure).

## 2026-12-30 · D-047 started: sharc-kc IR-SUBSET-V11 (llvm lane)
- Lane brief: compares as values, nsw/nuw add/sub, unsigned compares and umin/umax; proof kernels gate_hyst and
  clock_div (original). Spilling deferred.
- **Pad count (VCV-on-SCOPE question), OBS-cat (private catalogue, aggregate only):** the largest catalogued
  module has 384 inputs, at most 128 of them sync; 60 of 1098 modules have ≥ 45 inputs. Neither the module writer
  nor sharc-kc sets a pad limit. Not yet checked: a lab module with that many pads (packaging test, then a kit row).
- **D-047 integrated (llvm a58a86d):** IR-SUBSET-V11. Compares are values (0/1 registers, and/or/xor, zext/sext,
  select and branch on any i1, i32/i1 phis); nsw/nuw add/sub; unsigned icmp, umin/umax by sign bias (exhaustive 2³²
  check, `llvm_sharc.v11.bias`). Kernels on lab::v10, bit-exact with the IR interpreter: gate_hyst 20 cycles,
  gate_hyst_f 25, gate_edge 33, clock_div 79. Gate 630/630 at 47468f9, 286 s.
- **Debian 13 build (studio PC, 2026-12-30):** `scripts/install_deps_debian13.sh` (plus libzstd-dev and zlib1g-dev, found missing there). With
  Debian's LLVM 18.1.8, 73 llvm_sharc golden tests failed only because the sharc-kc header names the LLVM version. Fixed by llvm 51b3daa:
  the comparisons ignore just that token (negative tests prove everything else stays byte-exact). The vos-dev reports SEQ 3, a chance clock
  divider and a quantizer compiling and matching on lab::v10. Open from their feedback: SSFR MU region (card measurement), the pointer-select
  load (planned in sharc-kc; IR-SUBSET-V11 §7), constant stores, mul by constant as shift-add, the syncCycles length floor (writer option
  plus card test), and the 12-sync-output-per-DSP model, which the catalogue contradicts (73 modules have more than 12; to investigate).
- **Studio PC (Debian 13, LLVM 18.1.8, after 7c394c9):** `bash scripts/test.sh` 634/634 passed; the 25 skipped tests need the fork
  directory, asm21k fixtures or kit tools (OBS, owner run). D-048 sync outputs: module 87df506 merged (see DECISIONS D-048).
- **D-048 compiler (llvm 25a77ce) merged:** IR-SUBSET-V12: loads through chosen slot pointers, constant stores, mul by constant (NAF
  shift/add). Kernels chooser, step_seq, mul_const on lab::v10, bit-exact with the IR interpreter.
- **T3 round 6 kit released (D-049):** sharc-lab-studio-kit-t3r6.tar.gz, sha256 7fe2ea7dd32bcc86b8d565d63099a081934af16437ff097c2816e34a556a4669,
  lab_commit 2af0b81, fork pin 739a2a6. Independent review: no blocking findings; S1-S5 and N1/N2 fixed. Rehearsal: gate_hyst 25/25,
  t3_fix 2/2, t6_ssfrv 8/8 judged (35), 53 recorded (t6_ssfr 22, t6_ssfrv 14, t6_btst 17). DSP 3 only; reset before and after.
- **T3 round 6 run (2026-12-30 20:58, OBS):** gate_hyst 25/25 on the card (first compiler-made module); 35/35 judged rows equal.
  SSFR: region (c) follows step 4 with MU = MUS = 0; ties round half to even; BTST flags as DOMAIN_V10 for all 151 outputs. The 23
  FAILs are record rows of ASTAT outputs whose inherited ALU/CACC bits differ by sample parity (kit rule defect). Installed driver
  was 57f785d, not the pin. Details: HARDWARE-VALIDATION.md.
- **Contract v0.16 integrated (D-051):** decoder 35c6f5a, assembler 0ffca4c (`lab-asm --contract 16`), g21k 1117f75
  (asm21k = lab-asm on 26/26 SZ words), machine bad9914, oracle 47182b2 (lab.v16ops.v1). integration.v16.ops PASS
  (3265 rows, 1748 programs, 95 words); rounds 3-6 replayed on lab::v16 (flags_v16); round 6 facts hold.
- **Contract v0.16 pushed (32f2718):** gate 702/702 Debug and Release after assembler 5a31084 fixed a Release-only
  `-Werror=maybe-uninitialized` in `lab-asm --encode` (no behaviour change).
- **IR-SUBSET-V14 integrated (llvm 7a30f73, pushed 0d4eddc):** `sharc-kc --contract 16` lowers single-bit tests
  (`x & (1<<p)`, `x & (1<<n)`, `(x >> k) & 1`) to BTST + IF SZ / IF NOT SZ in selects, branches and values. Contract 15
  output byte-identical for all 44 kernels. syncCycles: bitgate 59 → 46, trigmask 83 → 60, bitrev 188 → 169, clkdiv2n
  74 → 65, step_seq 75 → 74. asm21k = lab-asm on 314 words (50 BTST/SZ, TEST); lab::v16 = host C bit-exact; SZ rule
  checked on every compile (10/10 bad sequences refused). Gate 712/712 Debug and Release. Not yet on the card.
- **Third-party card result (VCV developer, their Pulsar II, DSP 3; OBS, third party, not reproduced by the lab):** the
  sharc-kc quantizer (39 words, lab 0987713) ran 10 × 19,992 samples bit-exact against the host reference, also when read
  by a following module on the same DSP; driver-reported 40 cycles equals the flow model; latency 0 samples. Driver
  version and run logs not yet received.
- **VCV developer reply (2026-12-31, third party):** quantizer run details recorded in HARDWARE-VALIDATION.md (driver
  57f785d, .dsp sha256 018a46b6…, raw log not kept). `--contract 16` on their twelve parts, machine model only: Arp 728 →
  696, Chord Steps 625 → 595, shift register 231 → 194, SEQ 3 182 → 171, Pulses 139 → 110, the other seven unchanged.
  They keep contract 15 for cards until our IF SZ card test passes. Reported driver defect: `set` on a sync input tears
  across two messages up to 57f785d (fix f13e583 on their fork; their card run 2026-12-31: 64 changes, none doubled); relevant to round 7 and to a future pin.
- **Driver pin f13e583 (owner decision, 2026-12-31):** module 66c69b2 re-derives the sync-slot model from the f13e583
  source: blocks 0x40 apart, 28 cross-DSP slots on DSPs 0–4 and 156 on DSP 5 (was 12 / 236), DSP 3 slots from 0xC144
  (as the card showed in round 6). The 739a2a6 model stays behind `--driver 739a2a6` and the `*_fork_old` tests; kits up to
  round 6 rebuild at 739a2a6. Not modelled: the daemon's refusal when the inter-DSP bus is full (binds only at 96 kHz).
- **T3 round 7 kit draft (D-052, d8e559b):** BTST + IF SZ on DSP 3 (bitgate 13 and trigmask 8 rows on steady state; t7_sz
  12 judged, 7 recorded; t3_fix 2), set-tear probe t7_tear (recorded), DSP 3 → DSP 4 step (value and one constant latency
  judged; slots and block recorded). ASTAT halves compared without the inherited bits 0x0D00000D. Gate 725/725 Debug and
  Release with both checkouts. Draft sha256 98375444…, awaiting independent review. The studio PC must install f13e583
  (DKMS) and reboot before the run.
- **T3 round 7 kit released (D-052):** sharc-lab-studio-kit-t3r7.tar.gz, sha256
  187ed9073e7b1ade329057f10717238ff577b643c4a1bf17ae1718185babd277, lab_commit daec1c2, driver pin f13e583. Two
  independent reviews: the first found B1 (preflight could not see the running driver) and S1–S4, all fixed in c50a6f7;
  the follow-up found no blocking or should-fix items, and its NITs were fixed in daec1c2. Gate 726/726 Debug and Release
  with both checkouts; two builds byte-identical. DSP 3 (T3) and DSP 3 + 4 (xdsp); install f13e583 and restart pulsard
  first (README_T3R7). `scripts/build_studio_kit.sh` no longer removes released kits when it builds a draft.
- **T3 round 7 kit re-released (D-052):** the first release (187ed907…) refused on the studio PC, correctly: the PC
  runs two pulsards by design, one per card (/run/pulsard.sock Pulsar II, /run/pulsard-scope.sock SCOPE SP). fef4f8b picks
  the daemon behind the kit's socket by SO_PEERCRED; dd741d3 also requires board pulsar2. Focused review: no blocking
  findings. New kit sha256 298d4f43f364d86ddbb3e757fb8082c2c022634d908c38ffa38d1aef6d0c5913, lab_commit dd741d3, gate
  726/726 Debug and Release, two builds byte-identical. Supersedes 187ed907….
- **T3 round 7 run (2026-12-31 12:40, OBS):** preflight, T0, T3 and cleanup PASS on DSP 3, driver f13e583 verified on the
  running Pulsar II pulsard (socket peer pid 931; the SCOPE SP daemon was noted, not checked). First card run of sharc-kc
  `--contract 16` code: bitgate 13/13, trigmask 8/8 equal; t7_sz 12/12 judged; counts ≥ 32 and negative take SZ = 1 in the
  count-dependent outputs, as lab::v16 predicts (recorded); t3_fix 2/2; set tear excess 0 over 32 sets (fix confirmed by our own OBS). xdsp
  (DSP 3 → DSP 4) not run yet. Details: HARDWARE-VALIDATION.md.
- **Round 7 record (1c48de5):** observed table t3r7-20261231-124049.tsv and t3r7_facts.py (9 facts, 8 mutations each
  caught); integration.studio.t3r7run.facts in the gate, 727/727 Debug and Release.
- **T3 round 7, second run with xdsp (2026-12-31 13:09, OBS):** all steps PASS; T3 repeated identically (tear excess 0
  again). First lab cross-DSP sync on the card: a constant from DSP 3 arrives unchanged at DSP 4 in all 8896 samples;
  slots inside each DSP's f13e583 block (DSP 3 reused 0xC15A/0xC154, DSP 4 0xC184/0xC186); round trip DSP 3 → 4 → 3 is
  4 samples on DSP 3's own clock, i.e. 2 samples per hop; forward lag 2 (trace-relative). Round 7 complete.
- **VCV developer reply to round 7 (2026-12-31, third party):**
  - Their twelve parts are byte-identical at contract 15 with 6b7b461. They will adopt contract 16 part by part.
  - **Bus full:** pulsard `_fresh_slots` grants `min(tcb_room, bus_words − 1 − pc_window − used)` slots, where
    `bus_words = int(30e6/rate − 8·nDSP − 29 − 67)`. For the Pulsar II that is 536, 481 and 168 at 44.1, 48 and
    96 kHz, the same numbers the module lane derived. `pc_window` is 66 with 64 bridge channels.
  - **DSP 5 blocks over 31 pairs:** the driver does not split them (one sysmsg 0xB per new slot). Unmeasured;
    treat it as unproven.
  - **Euclid:** they wrote it themselves (668 cycles, bit-exact on both of their cards).
  - **Their next asks, in order:**
    1. async pads (`async_in` / `async_out`; reading an async input from the sync part would do to start);
    2. a run-time `table[i]` on a `param_array` whose index is proven in range (refused today, IR-SUBSET-V9
       §2), plus a way for the host to write it;
    3. the v0.1.0 release.
  - They offer the quantizer source, `.abi`, `.dsp` and check script if the owner agrees.

## 2027-01-01: v0.17 to round 8, v0.1.0

- **Pushed** 8e5644b (contract v0.17, all five lanes plus integration, 769/769), a143eeb (810/810) and 861ea06
  (812/812). The scan was clean each time.
- **Contract v0.17 (D-053):** MODE1 save/set/restore forms; only RND32 may change; a settling slot after each MODE1 write.
  - The oracle corpus lab.v17ops.v1 has 2128 rows, 2363 programs and 44 words.
  - Rulings R17-1..R17-6.
  - `integration.v17.ops` checks every row, program and word against the real decoder, machine and assembler.
- **Compiler:**
  - **IR-SUBSET-V16:** per-module RND32 under `--contract 17`, `.abi mode1save`; 26 of 49 kernels get the sequence.
  - **IR-SUBSET-V17:** `async_in` phase 1, one Type 14 load per sample, never I7.
  - **IR-SUBSET-V18:** a run-time table index with a proven range. `urem` by a non-power of two is refused. V15
    locals now need the same proof.
- **Module lane:**
  - the bus-full model, equal to f13e583 in 96 cases;
  - ASYNC-PADS.md (design);
  - `mode1save` and Type 18 in the writer and flow model (HYP-C5);
  - `async_in` in the writer, reader and loader model, with the cross-DSP wire compared with the pin.
- **Decoder:** OPEN-1. A Type 14 load with an input relocation decodes the same for every address
  (`decoder.v17.type14_reloc`).
- **VCV quantizer files accepted (D-053).** Kept outside the repository, hashes only. Rebuilt byte for byte at
  0987713; their .dsp and ours equal the host on lab::v16 in 1600 runs each.
- **Round 8, run 2027-01-01 17:27 (OBS).**
  - The kit (1d539052…, lab_commit 861ea06) was released after three review passes (S1–S3, then B1).
  - All steps PASS. T3 93/93, with the 49 rounding-distinguishing rows all on the predicted side.
  - The rnd32 chain is 4/4, with 8896 trace samples clean and MODE1 back to 0x14FC. Load order = run order was
    observed through `_firstsync`.
  - HV-rnd32-switch and HV-rnd32-restore are confirmed; HV-rnd32-nest is recorded only; HYP-C5 stays open.
  - The record is in HARDWARE-VALIDATION.md.
- **Next:**
  - the `v0.1.0` tag (owner, 2026-12-31: after round 8);
  - round 9: async_in card checks C1–C3; C4 cross-DSP only with the owner's permission;
  - the host write path for param_array tables (module lane and driver question).

## 2027-01-01 (evening): round 9 on the card; round 10 next

- **Pushed:** 7c1a0bc, with round 9 kit code, M1, D-054, D-055 and the Ctrl-C hook fix; gate 825/825, scan clean.
  v0.1.0 (61e9512) is tagged.
- **Round 9 (OBS, 20:03).** The kit (4cd940bb…) was released after two review passes (S1/S2, then clean).
  - All steps PASS.
  - T3: 16/16 async_in rows.
  - C1: 0 torn words in 82k traced samples, and never an older word back.
  - C3: 115 host MIDI messages, none lost, including the paced control.
  - The coordinator's independent recheck matches.
  - M1: `_tcount` reads −76, then −86, then −88 and stays there. It behaves as a high-water mark since boot, so
    M2 (clear, then re-read) is needed for per-module cost.
  - The record is in HARDWARE-VALIDATION.md.
- **Also on main:**
  - param_array C_EXT symbols `<instance>.<slot>`, with N in the facts, checked against the pin's
    module_set_value. The answer was sent to the VCV developer.
- **Lane branches not merged yet:**
  - module bf1a1db: `--output-pairs`, which stops the same-DSP neighbour alternation (MAXMIN), offline TEST.
  - graph 0b4d512: GRAPH-SEMANTICS.md, OVERHEAD.md and FUSION-V0.md (design).
- **VCV developer:**
  - strip1/strip2 are bit-exact on both of their cards with v0.1.0 (third party).
  - They will adopt `--output-pairs` after our card check.
  - They agree with offline graph fusion driven by a JSON graph from their planner.
- **Next, round 10 (D-055):** the output-pairs card check (OUTPUT-PAIRS.md §6) plus M2, on DSP 3.

## 2027-01-02: round 10 on the card

- **Round 10 (OBS, 09:36).** The kit (a5feb070…, lab_commit 60e2e73) was released after two review passes.
  - All steps PASS, and DSP 3 ended empty.
  - Run A, the default layout: the reader loaded before kout3 alternates y0/y2 in all 109824 samples, which is
    MAXMIN on the card.
  - Run B, `--output-pairs`: the same reader gets only y1, with delay 2, in all 109568 samples. The control
    (the reader after kout3) has delay 0.
  - The coordinator's recheck of every traced sample from the raw log found 0 mismatches.
  - The record is in HARDWARE-VALIDATION.md.
- **Local main, not pushed:** 7082827 … 60e2e73 plus this record. origin/main is 7c1a0bc.
- **Next:**
  - round 11 (M2) on the VCV developer's `poke` commit. The studio PC source checkout is already at 53ea7cdb
    (clear-high-water), which is not installed;
  - send the `--output-pairs` commit to the VCV developer after the push.

## 2027-01-02 (later): round 11 (M2) on the card

- **Pin moved to 53ea7cdb** (poke, reviewed; D-055 addendum). **Kit 152a8699…** was released after an
  independent review with verdict "release as is".
- **Round 11 (OBS, 11:01).**
  - All steps PASS; the only writes were 17 exact DSP 3 / 0xC40D / 0 pokes, and DSP 3 ended empty.
  - Measured module cost equals the header syncCycles, tick for tick, from 3 to 134 cycles.
  - nop200 and nop400 cost about 42 cycles more than their headers: a stall somewhere above 134 cycles, HYP.
  - HYP-C5 settled: BIT SET MODE1 costs 1 cycle. The RND32 sequence costs 4.
  - The record is in HARDWARE-VALIDATION.md.
- **Next:**
  - ask the owner about pushing 7e01453 … this record;
  - tell the VCV developer the poke results;
  - find where the ~42-cycle step sets in (a finer nop ladder from 134 to 200), if the graph lane needs it for
    budgets;
  - the FUSION-V0 prototype.
