# module/: G4 offline preparation (lab/module, D-017)

This lane builds the original SHARC Lab gain kernel into a plain 0x521c SCOPE-style module, entirely offline.
Nothing here touches hardware, PCI, /dev, a daemon or the network.

| part | files | doc |
|---|---|---|
| encoder (C++20) | `include/lab_module/encoder.hpp`, `src/encoder.cpp`, CLI `src/encode_cli.cpp` (`lab_module_encode`) | ENCODER.md |
| kernel listing | `kernels/gain.kernel.tsv` (logical instructions + relocation symbol) | WRITER.md §3 |
| COFF writer / reader | `writer/coff21k.py`, `writer/write_module.py`, `writer/read_module.py` | WRITER.md |
| cycle model | `cycles/cycle_model.py` | CYCLES.md |
| no-op module (trial step 1) | `kernels/noop.kernel.tsv`, `write_module.py --kind noop` | WRITER.md §6, TRIAL-NOOP.md (owner-gated, do not run) |
| loader checks | `loader/reimpl_check.py` (re-implementation, cites upstream file:line), `loader/upstream_harness.py` (runs pinned upstream link code host-only), `loader/os_stub.py` (synthetic OS symbols) | HANDOFF.md §Loader |
| tests | `tests/encoder_test.cpp`, `tests/kernel_exec.cpp`, `tests/test_pipeline.py`, `tests/check_g21k.py` | — |

Quick use (from a build tree):

```
build/module/lab_module_encode module/kernels/gain.kernel.tsv > /tmp/enc.tsv
python3 -I module/writer/write_module.py /tmp/enc.tsv /tmp/labgain.dsp --json /tmp/facts.json
python3 -I module/writer/read_module.py /tmp/labgain.dsp
python3 -I module/cycles/cycle_model.py /tmp/enc.tsv [--clock-hz 40e6]
python3 -I module/loader/reimpl_check.py /tmp/labgain.dsp --connect
LAB_SNDPULSAR_DIR=/path/to/snd-pulsar@ff06f21 python3 -I module/loader/upstream_harness.py link /tmp/labgain.dsp /tmp/up
```

Dependencies:
- C++: GCC 13, `lab_contract`. `lab_decoder` and `lab_machine` are used for tests only.
- Python: 3.10+ stdlib only.
- Optional: a read-only snd-pulsar checkout at ff06f21, outside all checkouts, via `LAB_SNDPULSAR_DIR`.
  It enables `module.loader.upstream` and `module.encoder.sharc_dis`. Without it those two tests are skipped
  (exit code 77).

Licence:
- Every file here is original lab code.
- `upstream_harness.py` imports GPL-2.0-or-later upstream modules (and BSD-3 `sharc_dis`) at run time from the
  external checkout. It copies none of them. Record GPL obligations before distributing it together with
  upstream (D-010).
- The generated module contains no vendor code or data.
