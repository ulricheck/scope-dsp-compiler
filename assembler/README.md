# assembler/: lab encoder and assembler lane (D-028)

Owned by lab/assembler. See DECISIONS.md D-028 and roles/assembler.md.

- `lab_assembler` library:
  - `encode(const lab::v8::Instruction&)` turns one instruction into a 48-bit word. It covers all
    v0.3-v0.8 forms and rejects out-of-domain and non-default unused fields.
  - `assemble(text)` runs the text assembler: labels, PC-relative fixups, a relocation list and a
    listing.
- `lab-asm` CLI: `lab-asm [--base ADDR] [--extern SYM=ADDR] [--object] [--keep-going] [--format listing|words|tsv|relocs] FILE|-`.
  `lab-asm --encode` reads logical fields, one instruction per line (see src/main.cpp).
- ENCODING.md gives the bit fields with TR page citations, the encoder domain, the accepted
  syntax and the cases where TR and asm21k differ. HANDOFF.md has the lane status.
- Tests: `assembler.unit`, `assembler.roundtrip`, `assembler.corpus`, `assembler.reject`, `assembler.kernels`.
