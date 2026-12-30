# Probe-only assembler extension (coordinator-owned, binding; D-040, P1 extended by D-045)

The studio T3 round 3 probes need a few instruction forms that contract v0.12 excludes. lab-asm accepts
them **only** with `--probe-ext`. They are for hardware probe modules only, never for kernels.

- **Contract unchanged:** the decoder, the machine and the oracle treat every form here as before
  (`unsupported`, or the existing v0.12 error).
- **Without `--probe-ext`,** lab-asm rejects them with its current messages.
- **Encodings:** from the TR (DOC), derived by the assembler lane. The g21k lane checks them independently
  against asm21k (OBS). If the two disagree, stop and report; do not pick one.

## Forms

Every operand syntax is the existing lab-asm syntax: `<data32>` and `<addr32>` take numbers or symbols as
for mode1_store. cond ∈ {EQ, NE, LT, GE, LE, GT}, plus TRUE where stated.

| ID | Text | Encoding | Purpose |
|---|---|---|---|
| P1 | `DM(<addr32>) = S;` and `DM(<data32>, Ia) = S;`, S ∈ {ASTAT, STKY, CURLCNTR, LCNTR, IMASK, IRPTL, IMASKP}, Ia = I0…I7 | Type 14 / Type 15, as mode1_store (DOMAIN_V11 §1) with the UREG of S (TR Table A-9) | read flags, loop counters and the interrupt registers (every flag HV item, HV-cb7, HV-lcnt; IMASK/IRPTL/IMASKP since D-045) |
| P2 | `IF cond JUMP (PC, <reladdr6>), <compute>;` and `IF cond JUMP (PC, <label>), <compute>;`, without ELSE | Type 9 (TR), the jump_pc6 encoding with a cop and COND ≠ TRUE | HV-par |
| P3 | `MODIFY (Ia, Mb);`, a, b = 0…7 | Type 7 (TR), DAG1, compute field 0 | HV-modwrap |
| P4 | `IF cond Rn = DM(Ia, Mb);` and `IF cond DM(Ia, Mb) = Rn;` | Type 3 (TR) with COND ≠ TRUE | HV-condmove |
| P5 | `DO <label> UNTIL cond;` | Type 13 (TR), termination condition cond, RELADDR as do_lce | HV-dot |

- **Relocation:** symbolic operands relocate as their v0.11 counterparts (type-3 for a data32 or address
  symbol, PC-relative labels resolved at assembly).
- **Not included:**
  - conditions outside the list (SV, SZ, MV, …: not needed, because P1 reads ASTAT);
  - P1 loads (`S = DM(…)`): P1 only stores, so a probe never writes IMASK, IRPTL or IMASKP (UM p. 3-44: writing the
    reset bit of IRPTL places the processor in an illegal state);
  - any other system register (MODE2, USTAT1/2, PX, the PC and loop stacks, …);
  - MODIFY with an immediate (Type 19);
  - DATAEX words (HV-dataex, HV-shiftop).

## Use

- `integration/studio_kit/build_kit.py` passes `--probe-ext` only for kits that list a module as needing
  it.
- Rows of such modules are record-only: lab::v12 cannot run them. The kit's controls live in modules
  without probe-ext forms.
- The observations are judged afterwards by an observation model, and by comparing every flag that
  lab::v12 knows with the recorded ASTAT/STKY words.
