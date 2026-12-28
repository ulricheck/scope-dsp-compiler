# Roadmap

| Gate | State (2026-12-26) | Exit criterion |
|---|---|---|
| G0 environment | **done** | 2/2 baseline tests, hashes, resources recorded |
| G1 independent lanes | **done** (decoder 431d715, machine 29db16c, oracle a195e6a) | each lane's tests pass in Debug and Release with GCC 13 |
| G2 integrated proof | **accepted** (main 3e501a7 onward) | `scripts/g2.sh` 20/20 core tests (41/41 with research lanes) in both configurations, independent review, mutation sensitivity |
| v1.1 research A4–A7 | **all merged** (1ec0e94) |
| v1.2 g21k priority lane | **merged** (f7aa68e, D-018): reference assembler (A), COFF reference (D), regression source (E) adopted; B rejected; C experimental | integration.g21k.v1/v2 |
| MM-001 behavioural track | **offline tooling ready** (ba0f640) | operator capture (R8/R9) | reports and HANDOFFs merged, tests green |
| G3 dependency-driven expansion | **accepted for the original gain kernel** (main da63f6a, D-011) | `scripts/g3.sh` 65/65 Debug and Release |
| G4 original-kernel feasibility | **offline prep merged** (8b8dc33): labgain.dsp writer, encoder 8/8+29/29+11272 external, syncCycles 6, upstream loader host-only clean. **G4p packaging of lab-asm output accepted** (D-031; G4-A4 delayv param routing): all 29 sharc-kc kernels as relocatable .dsp modules, lab.obj.v1 = asm21k COFF relocations, relocated images = oracle on lab::v10 with both host-only loaders; `scripts/g4p.sh` 456/456. Next: owner-gated operator trial A6 Q2 (R4–R7) | — |
| A8 LLVM | **PoC merged** (e64bdf7); strategy B (D-026). **v0.4–v0.8 emission merged** (b9e1618, 3614037): 14 new kernels, 22 programs emulator-verified from asm21k words | independent three-way check passed (integration.a8.threeway, 4676 runs); **v0.9 addressing emission merged** (2e889c8, merge aad6e18): arrays, streams, circular buffers; 4 new kernels; `scripts/g3v9.sh` 366/366 Debug+Release. independent three-way check passed (integration.a8v9.threeway, 726 rows); **v0.10 shifter emission merged** (68a30c3): 4 kernels, three-way check passed (integration.a8v10.threeway, 1197 rows x 3 entry states); `scripts/g3v10.sh` 403/403 |
| G3b contract v0.3.1 | **accepted** (D-019, D-020, D-021): `scripts/g3v3.sh` 135/135 Debug+Release | HV-zero/HV-tie on hardware (owner-gated); zero-sum sign |
| G3c contract v0.4 | **accepted** (D-022): conditional/nondelayed jumps, float multifunction; `scripts/g3v4.sh` 161/161 Debug+Release | v0.5 candidates: PC-relative (assembler OBS in hand), MUL/ALU same-destination precedence, LLVM emission of the new forms |
| G3d contract v0.5 | **accepted** (D-023): PC-relative jumps, MUL/ALU same-destination precedence; `scripts/g3v5.sh` 190/190 Debug+Release | HV-pcrel/HV-prec on hardware (owner-gated); next candidates: Types 9/10 short PC-relative, CALL/RTS, LLVM emission of v0.4/v0.5 forms |
| G3e contract v0.6 | **accepted** (D-024): calls, returns, PC stack, Type 9/11 branch with compute; `scripts/g3v6.sh` 227/227 Debug+Release | HV-call/HV-par on hardware (owner-gated); next candidates: DO UNTIL loops (loop stacks), LLVM emission of v0.4–v0.6 forms, Type 4 compute + DM access |
| G3f contract v0.7 | **accepted** (D-025): DO UNTIL LCE loops, loop stack; `scripts/g3v7.sh` 268/268 Debug+Release | HV-short/HV-lcnt/HV-dot/HV-lbr on hardware (owner-gated); next: A8 emission of v0.4–v0.7 forms (D-026) |
| G3g contract v0.8 | **accepted** (D-027): FIX/TRUNC/FLOAT, fixed ALU and logic, float ABS/NEG/MIN/MAX; `scripts/g3v8.sh` 321/321 Debug+Release | HV-float40/fixtie/cvtaf/sub/truncneg on hardware (owner-gated); next: shifter (SV/SZ/SS), DAG + circular buffers |
| G3h contract v0.9 | **accepted** (D-029): DAG1 Type 3/4 moves, circular postmodify, DAG register load/store, Type 15 relaxation; `scripts/g3v9.sh` 359/359 Debug+Release | HV-circ/imm6wrap/modwrap/cb7/lwrite/premod/condmove on hardware (owner-gated); next: A8 addressing emission, shifter |
| G3i contract v0.10 | **accepted** (D-030): shifter, 15 ops in Type 2 (IF c, branch cop) and Type 6 (no access) forms; Status sv/sz/ss; `scripts/g3v10.sh` 392/392 Debug+Release | HV-shsv/shcount/shfill/rot/orsz/bitneg/fd/dataex/shiftop/shflags on hardware (owner-gated); A8 shifter emission done; G4 packaging done (G4p) |
| Lab encoder/assembler | **accepted** (D-028, 1691348): all v0.3–v0.8 forms; reproduces every in-contract asm21k word; integration.asm.roundtrip | g21k is out of the build path (test reference only); next: module writer packages lab-asm output |
| G5 hardware validation | not authorized | HARDWARE-VALIDATION.md |

## Next milestones (recommended order)

1. **Behavioural track first (paths A/B).** Run the LINVOL/VCA gain mismatch
   record (research/vcv REPORT, `integration/MISMATCH-LINVOL.md`) once the owner
   supplies R8/R9. No ISA work is needed for it.
2. **G3-a: the decoder as a disassembler for one authorized example.** Pick the
   example (R2/R5). Inventory the instruction forms it uses. Extend the decoder
   form by form, each with a hand-derived TSV, a coordinator review and the
   external MAME disassembly cross-check. Revisit D-004 (unspecified bits).
3. **G3-b: interpreter state model.**
   - ASTAT/STKY multiplier and ALU flags, MODE1 (RND32, TRUNC, ALUSAT);
   - 40-bit register file;
   - DAG1/DAG2 I/M/L/B with circular buffers;
   - PM/DM memory with address-range bounds, step bounds, conditions,
     delayed branches.
   Use independent trace tests and an oracle extension for rounding modes.
4. **G3-c: lifter (optional worker).** Single-assignment expressions with
   explicit state and sample delays, compared against interpreter traces.
5. **G4 preparation, offline only.**
   - an encoder that never validates against itself (R10 asm21k as the external
     oracle);
   - a plain 0x521c COFF writer;
   - an offline link check against the upstream loader as an external tool (A6
     D1/D5).
   The first operator trial would be a no-op module load and unload (A6 Q2).

## G3 feasibility and effort (assessment, HYP)

**Feasible: yes, technically.**
- G1/G2 proved the three-way method (hand-derived DOC words, an independent
  oracle, an integrated runner, mutation-checked) works and is cheap:
  - about 10 minutes of wall time per lane for one form, run in parallel;
  - a full gate run takes 12 s.
- The manuals are sufficient for encodings. Three independent decoders agree:
  ours, the coordinator's review and MAME's disassembler.

**What dominates the effort is not instruction count but state and evidence:**
- The minimum for a realistic sync gain kernel is about 8–15 instruction
  forms:
  - type-2/1 compute, ALU and multiplier float ops;
  - type-3/type-15 `DM(…, I7)` moves;
  - immediate loads, the return or jump back into the chain;
  - a few DAG modifies.
  Supporting state: flags, MODE1 rounding, 40-bit registers, DAG circular
  addressing, memory.
- Estimate with the current parallel workflow:
  - G3-a (decoder subset): 3–5 working days;
  - G3-b (interpreter state model with traces): 1–2 weeks;
  - G3-c (lifter): 1 week.
  That is roughly **2–4 weeks** of lab effort *after* an authorized example
  exists.
- Without R5 (an owner-authored or authorized example), G3 has no
  dependency-driven target. SPEC forbids extending speculatively.

**Main uncertainties:**
- no OBS for numeric or flag behaviour (R14);
- DSP identity (R3);
- whether the real code uses forms the conservative decoder rejects (D-004);
- path C ends in an unsupported loader path with an operator-only go/no-go
  trial (K6).

**Recommendation.** Do not start broad ISA expansion now. First:
1. Settle R1/R2.
2. Obtain R5, or define an original synthetic sync kernel that uses only the
   documented I7 sync-I/O forms.
3. Run the cheap behavioural track (paths A/B) in parallel.
ISA work is justified only if the mismatch cannot be solved by mapping or atom
graphs, or if native modules are a confirmed goal *and* the no-op loader trial
succeeds.
