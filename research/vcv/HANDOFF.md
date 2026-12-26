# HANDOFF — A7 VCV Rack algorithm analysis (lab/vcv)

* Base commit: `aad6c51` (main, "Adopt project update v1.1")
* Branch / worktree: `lab/vcv`, `/home/ecku/projects/sharc-lab-workers/vcv`
* Final commit: the commit that adds this file (`git log -1 lab/vcv`)

## Paths changed (only these)

* `research/vcv/REPORT.md` — per-module analysis, licence notes, native SHARC
  requirements, draft mismatch record MM-001 (LINVOL vs VCA-1/8vert gain)
* `research/vcv/module-mapping.csv` — 17 rows, required header, UTF-8, LF
* `research/vcv/HANDOFF.md` — this file
* `reference-models/` — `CMakeLists.txt`, `README.md`, `vcvref/*.py`
  (common, attenuverter, vca, mixer, slew, sample_hold, adsr, lfo, binary32),
  `tests/test_*.py`, `tools/binary32_effects.py`

No root, contract, sibling-worktree or STATUS.md edits. No VCV source or
assets copied. The private `reference/` files were read only; no rows copied
(only atom/module names, pin sync flags and hashes are cited).

## Build / test

```bash
cd /home/ecku/projects/sharc-lab-workers/vcv
LAB_JOBS=4 bash scripts/test.sh                      # GCC 13 via script defaults
ctest --test-dir build -R '^refmodel\.' --output-on-failure
python3 -I -B reference-models/tools/binary32_effects.py   # ~30 s, REPORT figures
```

## Results (TEST)

* Clean build tree, `LAB_JOBS=4 bash scripts/test.sh`: 11/11 passed —
  `contract`, `vectors`, `refmodel.{common,attenuverter,vca,mixer,slew,
  sample_hold,adsr,lfo,binary32}` (64 unittest cases total).
* Environment: Ubuntu 24.04, g++-13 13.3.0, CMake 3.28.3,
  `Python3_EXECUTABLE` = Python 3.11 (`~/.local/bin/python3.11`); syntax
  checked against Python 3.10 grammar (`ast.parse(feature_version=(3,10))`).
* Deterministic: no seeds or randomness; tests are hand-derived or closed-form.
* `tools/binary32_effects.py` output (strict binary32 emulation):
  legato onset 49 samples @48 kHz; slew 0→10 V at 0.1 V/s +5.22 % long;
  ADSR decay τ = 10 s stalls 0.0143 above S = 0.5; LFO 2⁻⁸ Hz reaches phase
  0.8747 after one nominal period.

## Evidence

* DOC: VCV Fundamental `ce3326407eb49ba188509b07912d58772b22e284` (master,
  2.6.5.rc1) and `e0ade9a23a9b41124ea3f4ec9aa2cb0b98c2529e` (v2.6.4; differs
  only in VCF.cpp/VCO.cpp); VCV Rack `061ccf63c1758599396ac1bb10d47345d9d34076`
  (v2.6.6). File:line citations in REPORT.md. ADSP-21065L Technical Reference
  (sha256 `2395faeb…0c69`) pages B-36/39/41/42/44/47/48/49/62, C-4.
* OBS: catalog `dsp-catalog.json` sha256 `ae0c1ca0…eaf698` (pin names, sync
  flags, ranges only).
* TEST: as above. HYP: listed inline in REPORT (gain law of LINVOL, SCOPE
  numeric format, Rack-side binary32 effects).

## Uncertainty

* Which Fundamental version the VCV-on-SCOPE host runs (VCF/VCO differ).
* SCOPE volt ↔ full-scale mapping, pin numeric format (int32 vs binary32
  ±1.0 ranges both appear in the catalog), async update rate.
* Rack builds with `-funsafe-math-optimizations`; binary32 effects are shown
  for strict IEEE arithmetic only.
* Licence: whether a GPL-derived SHARC port could be packaged with the SCOPE
  toolchain is a project-owner/legal decision (REPORT §0.1).

## Blockers

None for this lane. MM-001 "observed" fields need a G5 measurement by a studio
operator, which is outside this assignment.

## Next check

1. Coordinator: confirm installed Rack/Fundamental versions and the
   VCV-on-SCOPE volt scaling; fill pad indices in MM-001.
2. Run MM-001 stimulus (Vol codes 0, ¼, ½, ¾, max FS on ±½ FS DC) under G5.
3. Add models for VCF (ladder linear small-signal response) and VCO
   (naive + band-limit tolerance) only if a mismatch record needs them.
