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

## Next milestones (recommended order, 2026-12-28)

1. **T3 round 2: remaining HV items as value probes.** About 30 HV items of contracts v0.3–v0.10 are not yet
   observed:
   - HV-zero, HV-tie (v0.3);
   - HV-pcrel, HV-prec (v0.5);
   - HV-call, HV-par (v0.6);
   - HV-short, HV-lcnt, HV-dot, HV-lbr (v0.7);
   - HV-cvtaf, HV-sub, HV-truncneg (v0.8);
   - HV-circ, HV-imm6wrap, HV-modwrap, HV-cb7, HV-lwrite, HV-premod, HV-condmove (v0.9).
   Most need only a probe module and rows, like T3 round 1, which makes them one studio visit.
2. **Flag probes (T3 round 3).** HV-shsv, HV-shflags and the flag parts of HV-bitneg, HV-orsz and
   HV-fix40edge. They need the SV/SZ/AV conditions or ASTAT stores in lab-asm as a probe-only
   extension (assembler lane). HV-dataex and HV-shiftop need hand-made words.
3. **Contract v0.12 (owner decision).** Bring the T3-observed behaviours (T3-S1, T3-B1, T3-F1, T3-X1) into the
   contract, so that the lab predicts them instead of returning `unsupported_number`. First check the FIX
   overflow value (0xFFFFFFFF) against the TR.
4. **First audio-path use (not authorised).** Until now every module writes only to the trace node. The next
   real milestone is a lab module (gain or mixer) wired into audio on the card, heard and measured. It needs
   an abort and restore plan for the audio path and an owner decision.
5. **Wider hardware coverage.** Other DSPs of the Pulsar II, and the Scope SP (14 DSPs; board-ID question
   A6 Q12).
6. **Open items:**
   - MM-001 needs the R8/R9 captures;
   - pow_n exceeds its cycle budget;
   - R3 board photos;
   - the VCV report (research/vcv) may also be marked GPL-3.0-or-later (D-037 note).

The G3 feasibility assessment of 2026-12-26 that stood here is in the git history (ROADMAP.md before D-037).
