# assembler/: lab encoder and assembler lane (D-028)

Owned by lab/assembler. See DECISIONS.md D-028 and roles/assembler.md.

- `lab_assembler` library:
  - `encode(const lab::v10::Instruction&)` turns one instruction into a 48-bit word. It covers all
    v0.3-v0.10 forms (v0.10: the shifter, Types 2 and 6) and rejects out-of-domain and non-default
    unused fields. The `encode(const lab::v9::Instruction&)` and `encode(const lab::v8::Instruction&)`
    overloads give the v0.9 and v0.8 results unchanged. `encode(const lab::v11::Instruction&)` adds the
    contract v0.11 MODE1 stores (`DM(<addr32>) = MODE1`, `DM(<data32>, Ia) = MODE1`; D-033), and lab-asm
    accepts them in every output format.
  - `assemble(text)` runs the text assembler: labels, PC-relative fixups, a relocation list and a
    listing.
- `lab-asm` CLI: `lab-asm [--base ADDR] [--extern SYM=ADDR] [--object] [--keep-going] [--probe-ext] [--format listing|words|tsv|relocs] FILE|-`.
  `--probe-ext` also accepts the probe-only forms P1-P5 of include/lab/PROBE-EXT.md (D-040) in every
  output format, including `--format obj`; they are outside every contract (ENCODING.md "Probe-only
  extension", `encode_probe` in include/lab_assembler/probe_ext.hpp).
  `lab-asm --format obj FILE|-` writes the `lab.obj.v1` relocatable object of include/lab/MODULE-PACKAGING.md
  s.3 (D-031); see ENCODING.md "Symbolic operands".
  `lab-asm --encode` reads logical fields, one instruction per line, 15 fields or 17 with the v0.9
  `mreg dag`, with lab::v11 op names (see src/main.cpp).
- ENCODING.md gives the bit fields with TR page citations, the encoder domain, the accepted
  syntax and the cases where TR and asm21k differ. HANDOFF.md has the lane status.
- Tests: `assembler.unit`, `assembler.roundtrip`, `assembler.corpus`, `assembler.reject`, `assembler.kernels`,
  `assembler.obj.forms`, `assembler.obj.reject`, `assembler.obj.property` (tests/obj.py, sources in tests/obj/),
  `assembler.v11.encode|text|decode` (tests/v11.cpp) and `assembler.v11.fixtures|obj` (tests/v11.py),
  `assembler.probeext.encode|text|decode` (tests/probe_ext.cpp) and
  `assembler.probeext.fixture|obj|reject|normal` (tests/probe_ext.py, fixture tests/probe_ext_expected.tsv).
