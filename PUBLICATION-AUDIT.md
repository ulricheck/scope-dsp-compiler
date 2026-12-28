# Publication audit (D-035), 2026-12-28

- **Scope:** the integration tree at 935c1b1/e0c74d0, which main will fast-forward to after the gate,
  and the full history of every branch: 14 branches, 327 commits.
- **Method:** read-only scans and spot reads, run by the coordinator. This is an engineering review,
  not legal advice.
- **Decision still open:** whether to publish. Nothing is pushed or made public by this audit (D-035).

## 1. Clean

| check | method | result |
|---|---|---|
| Secrets and credentials | regex over every blob of all 327 commits (API keys, tokens, private keys, passwords) | none |
| Vendor and private files | history of every added path; `.gitignore` | no `.dsp`, `.21k`, `.ol`, PDF, OS image, catalog export or studio result ever committed. `reference/`, `private/` and `evidence/` were never tracked. The 10 tracked binaries are synthetic fixtures (module-inspector, oracle capture example) |
| Code copied from snd-pulsar | identical non-trivial lines (≥ 30 characters) between every tracked file and the fork at 739a2a6, including the MAME-derived `sharc_dis.py` | only generic idioms (argparse setup, AF_UNIX boilerplate, `sys.dont_write_bytecode`). `reimpl_check.py` shares one `struct.unpack_from` line |
| Code copied from g21k | the same check against sergev/g21k @ 4a1ac30 | only the GPL-2 text in `COPYING` |
| Code copied from MAME | the same check against `src/devices/cpu/sharc` (mamedev/mame HEAD) | none |
| Code copied from VCV | the same check against Fundamental ce33264 and Rack v2.6.6 | no identical lines (but see F1) |
| Commit messages | grep of all messages for paths, addresses and credentials | clean |
| Email addresses | all blobs and metadata | only the owner's, in author metadata, plus the `noreply` co-author line |

## 2. Findings

### F1 — `reference-models/vcvref` follows VCV Fundamental's structure (decision)

- **Observation:**
  - The spot check of `vcvref/adsr.py` against `src/ADSR.cpp` @ ce33264 shows the same constant names
    (`MIN_TIME`, `MAX_TIME`, `LAMBDA_BASE`, attack target 1.2), the same attacking flag, the same
    16-sample parameter recompute, and the same knob + CV/10 × amount clamp.
  - No line is identical, and the docstring cites the lab's own REPORT.md.
  - research/vcv/REPORT.md §0.1 states that the models are independent reimplementations from its §2
    text. That text describes the code closely.
- **Risk:** on a conservative reading, `vcvref` (used by `mismatch/` and `experimental/llvm-sharc/tools`)
  is a derivative of GPL-3.0-or-later code.
- **Options:**
  1. **(recommended)** License `reference-models/` as GPL-3.0-or-later with a VCV attribution notice.
     GPL-2.0-or-later code may be combined with it. The repository stays GPL-2.0-or-later and this
     directory is GPL-3.0-or-later.
  2. Clean-room rewrite by a lane that has not read the VCV source. This is hard, because the report it
     would work from already mirrors the code.
- **Coverage gap:** the other eight vcvref modules were not read individually; assume they are the same
  kind of work.

### F2 — VCV trademark missing from NOTICE.md (fix)

VCV is named in about 43 files, all descriptive use. Add it to the trademark list. The REPORT's own rule
(no VCV module names or logos in panels) already applies.

### F3 — Absolute home paths (fix)

- 47 lines in 15 files contain `/home/ecku/…`. They are in docs (DECISIONS, STATUS, HANDOFFs, research
  reports, roles/assembler.md) and in the defaults of `scripts/g4p.sh`.
- Effect: they reveal the account name and break portability.
- Fix: make the g4p.sh defaults relative to the repository root, and replace the doc paths with
  `<home>/projects/…`.

### F4 — Identity in history (decision)

- All 327 commits carry the owner's name and email, and DECISIONS.md names the fork
  `github.com/ulricheck/…`. That is normal for a public project.
- Removing it would need a history rewrite. That is not recommended, and it is not reversible for
  existing clones.

### F5 — Facts from private exports (information)

- research/module-format and research/vcv cite aggregate counts (for example 1,098 catalog entries and
  341/348 modules with 0 cycles), the sha256 of private files, and the file names
  `reference/dsp-catalog.json` and `reference/fundamental.csv`.
- No file contents are reproduced.
- Acceptable as aggregate facts. Delete or generalise them if you prefer not to show that the exports
  exist.

### F6 — LLVM linkage (information)

- `experimental/llvm-sharc` includes LLVM headers and links LLVM 18 (Apache-2.0 WITH LLVM-exception).
  There is no LLVM source in the repository.
- Source publication: fine.
- A distributed binary of `sharc-kc` would need GPL-3 terms. The or-later grant permits that, because
  Apache-2.0 is GPL-3-compatible but not GPL-2-compatible.
- Add a sentence to NOTICE.md.

### F7 — Per-file licence markers (optional)

- No file carries an SPDX header.
- Option: add a `REUSE.toml` mapping `**` → GPL-2.0-or-later and `reference-models/**` →
  GPL-3.0-or-later (if F1 option 1). That gives a machine-readable licence without touching 1,273 files.

### F8 — Internal workflow files (information)

- AGENTS.md, roles/, START.md, PROJECT-UPDATE-v1.x.md and the HANDOFF.md files are the agent workflow.
  They can be published as they are.
- A short "for outside readers" paragraph at the top of README.md would help, with the entry points:
  - SPEC.md;
  - include/lab;
  - module/;
  - integration/studio_kit;
  - HARDWARE-VALIDATION.md.

## 3. Not covered

- A legal review.
- The volume of verbatim quotations from the ADI manuals in docs. They are short and cited by page;
  this was not measured.
- A read of every research note for wording copied from snd-pulsar documentation, as opposed to code.
- The eight other vcvref modules (F1).

## 4. Before publishing

1. Decide F1 and F4.
2. Apply F2, F3, F6 and, optionally, F7 and F8.
3. Choose a host and visibility. A push needs the owner's explicit instruction.
