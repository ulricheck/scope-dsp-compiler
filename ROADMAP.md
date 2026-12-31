# Roadmap

| Gate | State (2026-12-28) | Exit criterion |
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
| G3j contract v0.11 | **accepted** (D-033): MODE1 state (RND32 modelled; BR8/BR0/ALUSAT/TRUNC must be 0), 40-bit register file, MODE1 stores; **D-034** default MODE1 = the measured 0x000014FC; `scripts/g4p.sh` 514/514 Debug+Release | studio T2 replay 136/136, oracle blind 136/136 |
| G5 hardware validation | **in progress**, owner-run on DSP 3 of the Pulsar II (D-032, D-033, D-036): T0 dry link, T1 no-op load/unload, T2 17 kernels (integer exact; float mismatches → finding R1, RND32 = 0), T2b MODE1 read-back 0x000014FC + 136/136 fresh rows, T3 round 1 shifter/FIX edge values (47/47 modelled) | HARDWARE-VALIDATION.md; open HV items below |
| Publication | **prepared** (D-035, D-037): GPL-2.0-or-later (reference-models GPL-3.0-or-later), audit clean, fresh clone 514 tests with external checkouts skipped | owner creates the repository and instructs the push |

## State and next milestones (2026-12-31)

- **Contract:** v0.16 (D-051): SSFR ties and region (c), IF SZ / IF NOT SZ, sz known only after BTST.
- **Compiler (sharc-kc, strategy B):** IR subsets V7–V14 are merged.
  - V11 covers compares as values and unsigned ops.
  - V12 covers chosen-pointer loads, constant stores and mul by a constant.
  - V13 adds register spilling and V14 BTST lowering.
  - Roadmap steps 1–8 of research/llvm/ROADMAP.md are done.
- **Hardware (G5):** T3 rounds 1–7 have run on DSP 3 (round 7 also used DSP 4).
  - gate_hyst, bitgate and trigmask are compiler output equal on the card.
  - Cross-DSP sync works at 2 samples per hop.
  - The driver is pinned to f13e583.

Next, in order. The owner chose this on 2026-12-31: exact features first, keep bit-exact.

1. **IR-SUBSET-V15: `switch` and local arrays (`alloca`), bit-exact.** In progress in the llvm lane.
2. **Round 8 card test:** spilled kernels (V13), V12 chooser/mul_const, the switch/local-array kernels, the syncCycles
   length-floor option, and the DOMAIN_V16 §5 open items. DSP 3 and DSP 4.
3. **Division and math functions:** these need an accuracy contract (owner decision). Division would use a reciprocal seed
   plus refinement, and `sinf`, `expf` and `tanhf` would be polynomial. Neither is bit-exact with host IEEE.
4. **Graph compiler driver** (research/llvm/ROADMAP.md step 9): patch graph → one module per DSP plus cross-DSP slots.
5. **Optimisation, measured on the VCV-on-SCOPE parts:**
   - scheduling;
   - more multifunction pairing;
   - spill-word sharing;
   - `IF SZ` after other shifter ops, once HV-sz-other is observed.
6. **First audio-path use (not authorised):** a lab module wired into audio, heard and measured. It needs an abort and
   restore plan and an owner decision.
7. **Wider hardware coverage:** other Pulsar II DSPs, and the SCOPE SP.
8. **Open:**
   - the MM-001 captures;
   - the pow_n cycle budget;
   - R3 board photos;
   - the daemon's bus-full refusal at 96 kHz, which is not modelled;
   - spill-area support in module.kmod.

The 2026-12-29 list that stood here is in the git history.
