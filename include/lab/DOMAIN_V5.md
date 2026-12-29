# Contract v0.5 domain (coordinator-owned, binding for decoder, machine and oracle)

v0.5 extends v0.4. **Every rule of DOMAIN_V4.md, and through it DOMAIN_V3.md
v0.3.1, applies unchanged**, except the two amendments below. As before,
lanes confirm each rule against `~/sharc-manuals` and cite pages, and report
any disagreement with a minimal example rather than changing behaviour.

## 1. PC-relative jumps (`jump_pc`)

**Form.** Type 8 with bits 44–40 = 00111 (TR p. A-47), B = 0, A = 0, CI = 0,
and a COND from the v0.3 set. J selects delayed or nondelayed. imm is the raw
24-bit RELADDR field, and rel = imm read as 24-bit two's complement. Still
`unsupported`: CALL, (LA), (CI), the 6-bit PC-relative forms (Types 9 and
10), and indirect jumps.

**Target.** target = P + rel, where P is the address of the jump instruction
itself, i.e. m.pc when execute() runs. Evidence:
- **DOC:** TR p. A-47 says RELADDR is "added to the current PC value". TR
  pp. A-59/A-61 define the same sequencer field for DO loops as relative to
  "the DO LOOP instruction address".
- **OBS (assembler, not hardware):** asm21k/ld21k encode `(PC, lbl)` as lbl
  minus the jump's own address, in 15 of 15 probe rows (research/g21k
  REPORT.md, "Contract v0.5 research").
- This is recorded as HARDWARE-VALIDATION HV-pcrel. **OBS 2026-12-29 (T3 round 2, `integration.studio.t3r2.model`):** `JUMP (PC, 2)` lands on P + 2.

**Range.** If P + rel < 0 or P + rel ≥ 2²⁴, a taken jump returns
`unsupported_state` with the Machine unchanged. Wrap-around is not stated in
the manuals. A false condition never checks the range.

**Order of checks in execute():**
1. `bad_sequence` if pending_slots ≠ 0;
2. the condition, with the v0.3/D-020 rules;
3. if false, no change;
4. if taken, the range check;
5. then exactly as `jump`, with target in place of imm: delayed arms
   pending_target = target, and nondelayed sets pc = target.

step() treats jump_pc exactly as jump (DOMAIN_V4).

## 2. Multiplier/ALU same-destination precedence

UM p. 2-10: "If writes to the same location take place in the same cycle,
only the write with higher precedence actually occurs … Data memory or
universal register, Program memory, ALU, Multiplier, Shifter."

- **mf_mul_add / mf_mul_sub:** rn = ra is allowed. The register receives the
  ALU result.
- **mf_mul_addsub:** rn = ra or rn = rs is allowed. The register receives the
  ALU result (sum or difference). ra = rs stays `unsupported` (decoder) and
  `bad_register` (execute), because two ALU writes have no stated precedence.
- **addsub_f32:** ra = rs stays excluded.
- **Unchanged otherwise:**
  - the product is still computed and domain-checked;
  - it sets mn mv mu mi exactly as in v0.4;
  - a product out of domain still rejects the whole instruction;
  - all operands are still read before any write.
- Bank rules are unchanged.

## Kernel-level semantics and text encodings

As DOMAIN_V4, with the kernel set in integration/kernels/V5-KERNELS.md and
these additions:

- **Runner `decode`/`exec`:** the same 13 fields as v0.4, with op name
  `jump_pc`. imm is printed and parsed as the raw 8-hex-digit field.
- **Oracle ops schema `lab.v5ops.v1`:** the lab.v4ops.v1 row format plus
  two keys.
  - `"overlap"` is one of `"none"`, `"m=a"` (rn = ra) or `"m=s"` (rn = rs).
    The m=s case exists only for mf_mul_addsub.
  - `"written"`: for an in-domain row, an object giving, per destination
    register, the value it holds afterwards, keyed by the component that
    reached it after precedence. For "none" it equals `result`. For "m=a" it
    is `result` without "m", because the shared register holds "a"; for
    "m=s" it is `result` without "m". For a rejected row it is null.
  - Rows cover all four multifunction ops; jump_pc is checked through jumps
    and kernels, not ops rows.
- **Oracle kernels schema `lab.v5kernels.v1`:** identical to
  lab.v4kernels.v1.
