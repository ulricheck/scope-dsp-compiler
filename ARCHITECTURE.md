# SHARC Lab architecture

Two architectures matter here: the **lab** (offline development and
verification on the Ubuntu server, which this repository implements) and the
**target** (SCOPE boards running VCV-like processing, which is only researched
here). The production target is execution on the Creamware DSP boards. The
server is offline development, simulation, research and verification only.

## 1. Lab components (implemented, main)

```
 ~/sharc-manuals (DOC, hashed) ──hand derivation──► decoder/cases.tsv ◄── integration/review_cases.tsv
                                                         │                    (coordinator, independent)
 48-bit word ─► lab_decoder (decoder/) ─► lab::Instruction ─► lab_machine (machine/) ─► lab::State
                         ▲                                            ▲
                         └──────── integration/runner (text protocol) ┘
                                              ▲
 oracle/generate.py (Fraction, SplitMix64) ───┤ integration/g2.py (+ its own exact model)
 oracle/rejected.json ────────────────────────┘
```

- **Contract**: `include/lab/contract.hpp` v0.1. Logical ops, 16 × 32-bit
  registers, and error codes. It is not a SHARC encoding.
- **Decoder**: exactly one form, `Fn = Fx*Fy` (Type 2, COND=TRUE, single
  function, CU=01, opcode 0x30, unspecified bits zero). Everything else returns
  `unsupported` or `bad_word`.
- **Machine**: exact integer product in the restricted domain. Precedence is
  D-003. State is preserved on failure, and both sources are read before the
  write.
- **Oracle**: an independent exact-rational vector generator, the rejected set,
  and a capture-format validator.
- **Integration**: a runner linked to both libraries, a Python driver, and
  `scripts/g2.sh` (clean Debug and Release builds, compiler and test-list
  checks).
- **Research lanes**:
  - `research/toolchain` (A4)
  - `research/module-format` with `tools/module-inspector` (A5, read-only and
    stdlib only)
  - `research/runtime` (A6)
  - `research/vcv` with `reference-models/` (A7)
- **Independence rules**: no lane imports another lane's code. Expected values
  never come from the implementation under test. External tools such as MAME's
  disassembler are run only from scratch builds and never vendored.

## 2. Target system (research summary, evidence classes from A6 and A5)

See `research/runtime/ARCHITECTURE.md` for the full diagram and citations.
These are summary points only. The upstream sources are third-party
reverse-engineering descriptions (DOC-3P), not vendor documentation.

- **Kernel driver snd-pulsar** (open, GPL-2.0, pinned ff06f21; v0.6.1 =
  36bcc39):
  - covers BAR0 MMIO, the IRQ, ALSA PCM and mixer, and seven ioctls;
  - does not boot the DSPs.
- **Userspace and pulsard** (open):
  - Python mmap boot of the DSP OS images (needs CAP_SYS_RAWIO);
  - pulsard is the module linker: allocation, COFF relocation, upload, chain
    patching and cycle budgeting.
- **DSP OS** (proprietary images `puls2os0..5.21k`): a polled executive. A
  per-sample word-clock IRQ runs straight-line sync chains. An async chain
  runs at fs/asRatio.
- **Inter-DSP**: a board ASIC token ring, not SHARC link ports. The 21065L
  manuals do not mention link ports (DOC).
- **Modules**: ADI 21k COFF. Magic 0x521c is plain; SC and XG are scrambled and
  out of scope. Sections include `seg_mod`, `seg_desc`, `seg_sync` and
  `seg_init`.
  - Four relocation types.
  - The licence gate applies only to modules with `seg_id`.
- **Budget**: 937 cycles/sample at 48 kHz, which matches 60 MHz / 48 kHz × 0.75
  (pulsard heuristic; OBS from the snapshot, HYP for the clock).

## 3. Three development paths (PROJECT-UPDATE v1.1 §6)

| Path | What | Depends on | State |
|---|---|---|---|
| A | Composition of existing SCOPE atoms | catalog, Rack mapping, measurements | Mapping research (A7). Needs operator captures (R9). |
| B | Mathematical reconstruction and independent models | Rack source analysis, oracle methods | `reference-models/` (A7). Capture validator ready. |
| C | Native SHARC instruction generation and modules | decoder/machine (G1–G3), encoder, COFF writer, OS symbols, loader trial | One instruction verified (G2). Loader path documented but untested. |

A missing capability in one path does not block the others.
