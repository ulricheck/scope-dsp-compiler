# assembler/: lab encoder and assembler lane (D-028)

Owned by lab/assembler. See DECISIONS.md D-028 and roles/assembler.md.

- `lab_assembler` library:
  - `encode(const lab::v10::Instruction&)` turns one instruction into a 48-bit word. It covers all
    v0.3-v0.10 forms (v0.10: the shifter, Types 2 and 6) and rejects out-of-domain and non-default
    unused fields. The `encode(const lab::v9::Instruction&)` and `encode(const lab::v8::Instruction&)`
    overloads give the v0.9 and v0.8 results unchanged. `encode(const lab::v11::Instruction&)` adds the
    contract v0.11 MODE1 stores (`DM(<addr32>) = MODE1`, `DM(<data32>, Ia) = MODE1`; D-033), and lab-asm
    accepts them in every output format. `encode(const lab::v13::Instruction&)` adds the contract v0.13
    forms (D-042, DOMAIN_V13 s.2): `modify`, `do_until`, `jump_pc6` IF c with a cop and no ELSE, and the
    conditional `dm_load_post` / `dm_store_post`.
    `encode(const lab::v16::Instruction&)` adds the contract v0.16 conditions `sz` / `not_sz` (COND 8 / 24,
    D-051) wherever eq..gt are accepted, except `do_until`.
    `encode(const lab::v17::Instruction&)` adds the contract v0.17 MODE1 writes (D-053): `mode1_load_abs`
    (Type 14 `MODE1 = DM(<addr32>)`), `bit_set_mode1` / `bit_clr_mode1` (Type 18, any 32-bit mask).
  - `assemble(text)` runs the text assembler: labels, PC-relative fixups, a relocation list and a
    listing.
- `lab-asm` CLI: `lab-asm [--base ADDR] [--extern SYM=ADDR] [--object] [--keep-going] [--probe-ext] [--contract 13|14|15|16|17] [--format listing|words|tsv|relocs] FILE|-`.
  `--contract 16` (D-051) accepts `IF SZ` / `IF NOT SZ` (not DO UNTIL SZ); the default (15) refuses them as before
  (ENCODING.md "Contract v0.16").
  `--contract 17` (D-053) also accepts `MODE1 = DM(<addr32>)`, `BIT SET MODE1 0x00010000` and `BIT CLR MODE1
  0x00010000`; other masks, BIT TGL/TST/XOR, other system registers and other MODE1 loads are refused, as are the
  new forms in a (DB) delay slot or at a DO loop end of the source (ENCODING.md "Contract v0.17").
  PROBE-EXT P2-P5 are contract v0.13 forms and need no option (ENCODING.md "Contract v0.13").
  `--probe-ext` adds only the probe-only forms: P1 (stores of ASTAT, STKY, CURLCNTR, LCNTR, and since D-045
  of IRPTL, IMASK, IMASKP; loads and writes of those stay rejected) and DO UNTIL
  loops with a body under three instructions, in every output format including `--format obj`
  (ENCODING.md "Probe-only extension", `encode_probe` in include/lab_assembler/probe_ext.hpp).
  `lab-asm --format obj FILE|-` writes the `lab.obj.v1` relocatable object of include/lab/MODULE-PACKAGING.md
  s.3 (D-031); see ENCODING.md "Symbolic operands".
  `lab-asm --encode` reads logical fields, one instruction per line, 15 fields or 17 with the v0.9
  `mreg dag`, with lab::v13 op names (see src/main.cpp).
- ENCODING.md gives the bit fields with TR page citations, the encoder domain, the accepted
  syntax and the cases where TR and asm21k differ. HANDOFF.md has the lane status.
- Tests: `assembler.unit`, `assembler.roundtrip`, `assembler.corpus`, `assembler.reject`, `assembler.kernels`,
  `assembler.obj.forms`, `assembler.obj.reject`, `assembler.obj.property` (tests/obj.py, sources in tests/obj/),
  `assembler.v11.encode|text|decode` (tests/v11.cpp) and `assembler.v11.fixtures|obj` (tests/v11.py),
  `assembler.probeext.encode|text|decode` (tests/probe_ext.cpp) and
  `assembler.probeext.fixture|obj|reject|normal` (tests/probe_ext.py, fixture tests/probe_ext_expected.tsv).
  `assembler.v13.encode|text` (tests/v13.cpp) and `assembler.v13.fixture|corpus|cli` (tests/v13.py).
