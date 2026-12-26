# A5 module-format: handoff

- Base commit: `aad6c51` (branch `lab/module-format`)
- Date: 2026-12-26

## Paths changed (only these)
- `research/module-format/REPORT.md`: sources, findings split CONFIRMED (DOC-3P/OBS-cat), HYPOTHESIS (H1–H8 with falsifiers), UNKNOWN; generations; protection note
- `research/module-format/FORMAT.md`: field tables (header, sections, relocations, symbols, seg_mod, seg_desc, flags, pad type) with an evidence class per row
- `research/module-format/ARTIFACT-REQUESTS.md`: A1–A8, P1–P3
- `research/module-format/HANDOFF.md`: this file
- `tools/module-inspector/modinspect.py`: read-only, stdlib-only inspector, JSON schema `lab.modinspect.v1`
- `tools/module-inspector/make_synthetic.py`: deterministic generator of the original fixtures
- `tools/module-inspector/fixtures/synthetic-*.bin` (8 files, 7.7 KB total, all generated from constants and seed 21065)
- `tools/module-inspector/test_modinspect.py`, `tools/module-inspector/CMakeLists.txt`: 12 CTests `module_inspector.*`

## Commands
```
LAB_JOBS=4 bash scripts/test.sh                       # full suite, GCC 13 via scripts/test.sh
ctest --test-dir build -R '^module_inspector\.' --output-on-failure
python3 -I tools/module-inspector/modinspect.py FILE [--max-bytes N --block-size N --window N]
python3 tools/module-inspector/make_synthetic.py tools/module-inspector/fixtures   # regenerate (must be byte-identical)
```

## Results (TEST)
- Environment: commit = this branch HEAD; Ubuntu 24.04; GNU 13.3.0; CMake Python3 = 3.11.15; Debug; clean `build/`.
- Result: `100% tests passed, 0 tests failed out of 14` (2 G0 baseline + 12 `module_inspector.*`).
- Fuzz: seed 21065, 400 mutations (bit flips, truncation, insertion, planted 0x521c headers). No exception. Worst case about 10 ms per input.
- Bound check (manual, not in CTest): a 64 MiB random file took 7.3 s wall time with 90 MB max RSS (`/usr/bin/time -v`). The default `--max-bytes` is 64 MiB, and the word/strided heuristics are limited to `--window` (256 KiB).

## Evidence
- Format statements: DOC-3P from the faghy driver repo @ `ff06f2154de5a1fd07518792c2a24ff0b2a7b4bd`. The doc sha256 values are in REPORT.md §1. The descrambler/licence parts were not used.
- Catalog correlations: OBS-cat, computed read-only from `reference/*.json` (24-Dec exports). Aggregates only, no copies. Key items:
  - sync ⇔ type&0xC000 holds on 13,072/13,072 inputs;
  - float nibble ↔ ±1.0f bounds on 4,610/4,686;
  - free PM/DM of DSP3–5 equal the documented OS layout exactly;
  - DSP1 PM used 108 = 57 sync + 51 P2_IO.ol;
  - DSP1 cycles 57 = sum of the catalog cycles.
- Caveat H1: the exporter probably uses the same parser, so most matches are internal consistency.

## Uncertainty
- No real module file was inspected, so every offset table row is unverified by us.
- The pad-type nibble semantics conflict inside the source (S1b vs S1c).
- Generation differences are documented only at the level of "loader handling".

## Blockers
- No authorized plain module, SDK documentation or owner-authored module is available (ARTIFACT-REQUESTS A1–A3, P1).
- The scrambled `SC`/`XG`/`S3` forms and `seg_id`/licence handling are protection measures: out of scope, not circumvented.

## Next check
On receipt of A1 or A3, run `modinspect.py` on it. Confirm the following against FORMAT.md §1–§8 and the matching catalog row:
- `checks.headers_end_at_first_section` and `strtab_ends_at_eof` are both true;
- the PM/DM word sizes divide each section;
- the reloc types are in {2,3,4,6}.

This falsifies or confirms H1/H2/H8.
