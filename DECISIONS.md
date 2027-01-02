# Decisions log (coordinator-owned)

Format: ID · date · decision · rationale · evidence · revisit when.

**D-001 · 2026-12-26 · GCC 13 is mandatory.** The system default GCC 10.5 lacks
`std::bit_cast`, so `tests/contract.cpp` fails with it. The root CMakeLists now
stops at configure time for GNU < 13 (commit aad6c51). `scripts/test.sh` and
`scripts/g2.sh` export `CC=/usr/bin/gcc-13 CXX=/usr/bin/g++-13`. Evidence:
TEST, a configure with `CC=gcc CXX=g++` fails with the guard message.
Source: PROJECT-UPDATE-v1.1 §1.

**D-002 · 2026-12-26 · Python interpreter.** CMake's FindPython3 picks
`<home>/.local/bin/python3.11` (3.11.15). The system `/usr/bin/python3` is
3.12.3. The oracle's canonical output hash is identical under both (TEST, oracle
lane). Python tests always run through `${Python3_EXECUTABLE}`.

**D-003 · 2026-12-26 · Machine error precedence.** SPEC.md does not order the
errors. Coordinator decision: (1) op ≠ mul_f32 → `unsupported`, regardless of
indices; (2) any index > 15 → `bad_register`; (3) operand or product outside the
domain → `unsupported_number`; (4) `ok`. Implemented in machine 29db16c. Tested
by `machine.errors` and `integration.negative`.

**D-004 · 2026-12-26 · Decoder rejects non-zero unspecified bits.** TR p. A-19
says the processor *ignores* unspecified bits (DOC). The lab decoder
nevertheless accepts only the canonical encoding (bits 39:38 and 32:23 zero). This
follows the rule that unsupported forms must never silently become a multiply, and
keeps the decoder injective for now. Consequence: the decoder rejects some words
the hardware would execute (HYP). Before G3 lifts real code, revisit and either
decode with "ignored" semantics or report such words as a distinct diagnostic.

**D-005 · 2026-12-26 · Restricted numeric domain is a lab contract.** It is not
processor behaviour. The lab rejects -0 entirely: for example -0 × -1 is rejected,
although IEEE gives +0. Rounding, flags, 40-bit extended precision, denormal
flushing and the SHARC NaN form are not modelled. Bit agreement with hardware
additionally requires RND32=1 and zero extension bits in the 40-bit sources (DOC
per the machine lane's NOTES.md; OBS missing).

**D-006 · 2026-12-26 · Oracle output pinned.** `integration/g2.py` pins
SHA-256 `e2eb62f1…8141` of `oracle/generate.py --seed 21065 --count 1024`. Any
generator change is a contract change and needs review.

**D-007 · 2026-12-26 · Independent cross-checks in G2.**
- `integration/g2.py` contains a third exact binary32 product model (Fraction
  based), and every oracle row and rejection is re-checked against it.
- Aliasing squares are derived from that model plus oracle rows with x == gain.
- The coordinator derived `integration/review_cases.tsv` from the manuals before
  reading the decoder's FIELDS.md.

**D-008 · 2026-12-26 · v1.1 research lanes.** Four new branches and worktrees:
lab/toolchain (`research/toolchain/`), lab/module-format
(`research/module-format/`, `tools/module-inspector/`), lab/runtime
(`research/runtime/`) and lab/vcv (`research/vcv/`, `reference-models/`). The
root CMake discovers `tools/module-inspector` and `reference-models`. The
existing three lanes are unchanged. Research lanes may read `reference/`
read-only but never commit or transmit raw exports.

**D-009 · 2026-12-26 · Concurrency.** The host has 64 hardware threads,
251 GiB RAM, cgroup cpu.max/memory.max unlimited and 8 GiB swap (fully used by
other workloads). Builds are tiny: peak RSS of the full G2 run is 163 MB, wall
time 11.6 s. LAB_JOBS=4 by default and 8 for machine. No GPUs are used. Other
users' load (~6–8) is left alone.

**D-010 · 2026-12-26 · Owner decision R1: upstream reuse allowed.** The project
owner approved reusing the upstream snd-pulsar code
(faghy/SONIC_CORE_SCOPE_PCI_x64-Linux-driver, GPL-2.0) and the constants it
derives from reverse engineering (A6 Q10). Conditions set by the coordinator:
- Any file that incorporates upstream code keeps the GPL-2.0 notice and records
  the upstream commit (ff06f21 or later, pinned).
- A component containing such code is GPL-2.0, so record this before any
  distribution.
- Verification independence still holds: the decoder, machine and oracle lanes
  do not copy upstream or MAME code. External tools stay test oracles.
- Upstream statements stay DOC-3P evidence, not vendor DOC.
- The descrambler and licence-unlock code remain out of scope (protection
  mechanisms; AGENTS.md).

**D-011 · 2026-12-26 · Owner decision R2: G3 = original gain kernel (option B),
with the MM-001 mismatch work in parallel.** Target: integration/kernels/GAIN.md.
Instruction scope is frozen by contract v0.2 (`include/lab/contract_v2.hpp`):
- `Fn=Fx*Fy` and `Rn=Rx*Ry (SSFR)` (Type 2, COND TRUE);
- `Rn ↔ DM(data32, Ia)` (Type 15, DM, R0–R15, I0–I7);
- `JUMP addr24 (DB)` (Type 8 direct, COND TRUE, no LA or CI).
v0.1 stays frozen as the G2 regression. Lane branches are realigned to main by
fast-forward before G3 work.

**D-012 · 2026-12-26 · Chip identity (owner report, OBS-owner).** The owner
reports the marking `ADSP-21065L KS-240 EDC5245A-0.3 0021`.
- `-240`: at most 60 MHz core, CLKIN 10–30 MHz, according to an ADI engineer on
  EngineerZone (secondary; the datasheet ordering guide was not retrieved).
- `K` = commercial temperature, `S` = MQFP package (HYP, usual ADI suffixes).
- `0021` is probably the date code (2000, week 21) and `EDC5245A-0.3` the lot or
  revision (HYP).
Not yet established:
- which board(s) and how many chips carry this marking;
- the actual crystal frequency, so 60 MHz is an upper bound, not a measurement.
The 21065L target hypothesis is upgraded to OBS-owner for the chip(s) inspected.

**D-013 · 2026-12-26 · Kernel numeric format is 1.31 fixed point.** Basis
(DOC-3P): upstream describes ALSA gain controls as 1.31, and its I/O modules
extract 24-bit fields from 32-bit fixed-point slot words. LINVOL's Vol range in
the catalog is 0..2³¹−1 (OBS-cat). The kernel therefore uses
`Rn = Rx*Ry (SSFR)`. The float form stays supported but is unused by this
kernel.

# v1.2 (2026-12-26): owner prioritised g21k (sergev/g21k @ 4a1ac30) in A4; dedicated lane lab/g21k owns research/g21k/. Third-party clones and build trees live outside all checkouts in <projects>/sharc-lab-external/ (untracked, durable).

**D-014 · 2026-12-26 · SSFR MV width: the UM governs, and the TR is treated as
a probable erratum (HYP).**
- TR p. B-54 says MV is set unless 33 upper bits are equal (signed fractional).
- UM Table 2-10 (p. 2-35) gives 17 bits (MR 79:63). That matches UM Fig. 2-2,
  which places the fractional result at bits 63:32 with overflow bits 79:64.
- The TR reading would set MV for nearly every 1.31 product, e.g. 0.5 × 0.5.
- The lab therefore projects MV = 0 and leaves MOS unchanged for every
  in-domain SSFR product (DOMAIN_V2 unchanged). Exclusion (a) is exactly the
  17-bit overflow set.
- Falsify with a simulator or hardware trace of `R2 = R0*R1 (SSFR)` with
  R0 = R1 = 0x40000000, reading ASTAT/STKY (R14). Reported by the oracle lane
  (6d69a10).
- Related note for MM-001: Vol = 2³¹−1 is not exact unity under SSFR. The output
  loses 1 LSB of magnitude for |in| > 2³⁰, and |in| = 2³⁰ is an excluded tie.

**D-015 · 2026-12-26 · Boards (owner report, OBS-owner).** The owner has two
cards: a Pulsar II with 6 DSPs and a Scope SP with 14 DSPs.
- The 24 Dec snapshot shows 6 DSPs in the runtime, so only the Pulsar II is
  booted under Linux. This is consistent with the upstream loader accepting
  only board ID 6 (A6 Q12).
- The Scope SP is a 14-DSP board. A6 reports, from a secondary source, that the
  historical SCOPE SDK required a 14/15-DSP board.
- Per-card chip markings and crystal frequencies are still pending (photo set,
  R3).
- G3/G4 work continues to target the Pulsar II (04:01.0).

**D-016 · 2026-12-26 · A8 LLVM lane (v1.3).**
- New branch lab/llvm owns `research/llvm/` and `experimental/llvm-sharc/`.
  The root CMake discovers `experimental/llvm-sharc`.
- Pinned toolchain: the installed Ubuntu packages llvm-18-dev, clang-18 and
  libclang-18-dev, version 18.1.3 (`/usr/lib/llvm-18`). No LLVM build and no
  new packages.
- The experimental target must be guarded: without LLVM 18 it is skipped with
  a configure STATUS message, so other lanes keep building.
- g21k GPL backend code is studied, never copied (pending the g21k licence
  review).
- Emulator integration goes through the contract v0.2 *logical* instruction
  interface. An encoder or assembler is not required for the proof of concept.

**D-017 · 2026-12-26 · G4 offline preparation lane.**
- New branch lab/module owns `module/`. Scope: an encoder for the five v0.2
  forms, a plain 0x521c COFF module writer, a static cycle model, and an offline
  check against the upstream loader parsing logic.
- Encoder validation must never come from the decoder alone (SPEC). External
  references: the coordinator's hand words, MAME, and the g21k assembler output
  once available.
- The A-1 and A-2 assumptions apply.
- No module goes to hardware. The operator no-op trial (A6 Q2) remains
  owner-gated.

**D-018 · 2026-12-26 · g21k adopted as external reference assembler (lane f7aa68e).**
- Option A (reference assembler): adopted, run through route 2 (an Ubuntu 24.04
  container with gcc-13 `-m32`, no source changes). D (ADI-COFF object
  reference) and E (regression source) also adopted.
- B (foundation for our assembler): rejected. The code is GPL, the grammar
  source is missing, it is ILP32 K&R and knows nothing of the 21065L.
- C (C compiler): experiments only.
- The committed `research/g21k/fixtures/asm21k_words.tsv` (268 words from
  original synthetic sources) is wired as `integration.g21k.v1` and
  `integration.g21k.v2`. A coordinator text parser maps each source line to the
  expected logical instruction. Rows in the subset must decode with exactly
  those fields; all other rows must be rejected.
- Known g21k divergences from the 21065L (TR) must never be treated as truth:
  - TPERIOD/TCOUNT accepted as registers;
  - EMUIDLE and the SSIR/SUIR/USIR/UUIR modifiers;
  - silent (SSF) default on multiplies;
  - the ECE alias;
  - unknown registers silently becoming externals;
  - no PC-relative range check.
- Type 15 D = 0 is load in g21k, which supports A-7 (tool evidence).
- Licence: run the tools and commit our own fixtures and outputs. No g21k code
  or patches in the repo. Owner questions are in research/g21k/LICENSE-REVIEW.md,
  Q1–Q4.

**D-019 · 2026-12-27 · Contract v0.3 (owner-approved scope: A8 kernels + NOP).**
- New `include/lab/contract_v3.hpp` (namespace lab::v3) and binding
  `DOMAIN_V3.md`. v0.1 and v0.2 stay frozen.
- The kernel set is `integration/kernels/V3-KERNELS.md`: 11 A8 kernels whose
  linked words come from asm21k (`research/g21k/fixtures/a8_words.tsv`).
- Float mul, add and sub round to nearest. The domain excludes non-N0
  operands, zero, tiny and overflowing results, and **exact ties** (conservative
  until each lane cites a ties-to-even statement).
- Conditions EQ and NE are supported. LT, GE, LE and GT are supported except
  when az ∧ an, which gives `unsupported_state`.
- Independence:
  - The decoder lane must not read the asm21k or A8 files.
  - The oracle derives results from V3-KERNELS.md and DOMAIN_V3.md only.
  - Integration compares all three.

**D-020 · 2026-12-27 · DOMAIN_V3 amendment: fixed-overflow conditions.**
- The machine lane (f48a8bf, D3-1) read the rendered UM Table 3-4 footnotes:
  LT = (¬AF ∧ (AN ⊕ (AV ∧ ¬ALUSAT))) ∨ (AF ∧ AN ∧ ¬AZ).
- DOMAIN_V3's LT = an was therefore wrong when af = 0 and av = 1.
  Minimal example: R2 = R0 + R1 with 0x7FFFFFFF + 1, then IF LT.
- Amendment: LT, GE, LE and GT also return `unsupported_state` when ¬af ∧ av.
  This is the conservative choice; modelling the xor is deferred.
- None of the 11 kernels is affected.
- Pending, batched for v0.3.1:
  - Lift exclusion 5 (ties) for float ops. UM p. 2-8 states ties-to-even, as
    found independently by both the machine and oracle lanes. It does not cover
    the SSFR tie.
  - The owner's decision on +0 results.

**D-021 · 2026-12-27 · Contract v0.3.1: float ties and +0 products.**
- Owner instruction: "go ahead with v0.3.1 as recommended".
- **Ties:** exclusion 5 is lifted for mul_f32, add_f32 and sub_f32, which now
  round ties to even (UM p. 2-8, quoted by the machine and oracle lanes). The
  SSFR tie exclusion (v0.2 (b)) stays.
- **+0 products:** mul_f32 with e = 0 gives +0 when the other operand is +0 or
  positive. The flags are mn = mv = mu = mi = 0. When the other operand is
  negative, the product (−0) is still rejected, because MN on −0 is not stated.
- **Zero sums:** still rejected until a manual statement or a trace gives the
  sign of x + (−x).
- **MU on an exact zero:** this is a documented reading (UM p. 2-36 definition
  plus the IEEE clause on p. 2-4) against the terse TR p. B-62. It is recorded
  as HV-zero and must be confirmed independently by both lanes.
- **Unchanged:** tiny-before-rounding stays stricter than the hardware's
  after-rounding test, and the fixed-point AV wording follows the TR. Both are
  conservative.
- **Interface:** unchanged. `lab::v3::contract_patch = 1`.


**D-022 · 2026-12-27 · Contract v0.4 (G3c): conditional jumps and float multifunction.**
- Owner instruction: "go ahead with the next contract step".
- Interface: `include/lab/contract_v4.hpp` (lab::v4). Domain: `DOMAIN_V4.md`,
  which builds on DOMAIN_V3 v0.3.1. Kernels: `integration/kernels/V4-KERNELS.md`,
  8 original listings written by the coordinator.
- **In scope:**
  - Type 8 direct jumps with the v0.3 conditions, delayed or nondelayed. A taken
    nondelayed jump is one step; the suppressed instructions are not executed.
  - mf_mul_add, mf_mul_sub, addsub_f32 and mf_mul_addsub (float), with the TR
    B-9 operand banks. Reads come before writes (UM p. 2-10). Dual ALU flags are
    ORed (UM p. 2-50).
- **Excluded:**
  - PC-relative jumps, because the "current PC" reference point is not stated
    (UM p. 3-17). The g21k lane collects assembler evidence for v0.5.
  - CALL, LA, CI and indirect jumps.
  - Fixed-point and other multifunction forms.
  - Coincident destinations. UM p. 2-10 precedence covers ALU over MUL only;
    this is a candidate for later.
- **Kernel steps:** step counts become part of the oracle schema, so
  jump timing is checked independently.

**D-023 · 2026-12-27 · Contract v0.5 (G3d): PC-relative jumps, MUL/ALU same destination.**
- Owner instruction: "go ahead with v0.5".
- Interface: `include/lab/contract_v5.hpp` (lab::v5, new op `jump_pc`).
  Domain: `DOMAIN_V5.md`. Kernels: `V5-KERNELS.md` (clip_hi_pc,
  repeat_gain_pc, mf_overlap).
- **PC-relative target:** the jump's own address + RELADDR.
  - Evidence: DOC (TR p. A-47 "current PC value", with the analogous DO-loop
    rule on pp. A-59/A-61 "relative to the DO LOOP instruction address")
    plus OBS of the assembler only (g21k lane, 15/15 probe rows).
  - Targets outside [0, 2²⁴) are `unsupported_state`.
  - Recorded as HV-pcrel. This is weaker evidence than other contract rules;
    a hardware check should confirm it.
- **Precedence:** when a multiplier and an ALU result name the same register,
  the ALU result is written (UM p. 2-10 precedence list). The product is still
  checked and still sets the MUL flags. Two ALU results to one register stay
  excluded.
- Unchanged: Types 9/10 PC-relative, CALL, LA, CI, and other multifunction
  forms.

**D-024 · 2026-12-27 · Contract v0.6 (G3e): calls, returns, PC stack, Type 9/11 branch with compute.**
- Owner instruction: "go ahead with v0.6".
- Interface: `include/lab/contract_v6.hpp` (lab::v6; new ops `call`,
  `call_pc`, `rts`, `jump_pc6`, `call_pc6`; Instruction gains `cop` and
  `else_compute`; Machine gains `pc_stack`). Domain: `DOMAIN_V6.md`.
  Kernels: `V6-KERNELS.md` (call_gain, nest_db, loop6, cond_call).
- **Return address:** P + 1 nondelayed, P + 3 delayed (DOC: UM pp. 3-18/3-19).
- **PC stack:** at most 28 entries in domain, so the almost-full interrupt
  at 29 (UM p. 3-24) is never reached; a call at depth 28 or an RTS on an
  empty stack is `unsupported_state`.
- **Branch with compute:** ELSE compute executes exactly when the condition
  is false (DOC: TR Types 9/11). Conditional branch + parallel compute
  without ELSE is excluded, because the TR does not say whether that compute
  runs under a false condition (HV-par). Stop rather than invent.
- **Type 9 RELADDR:** 6-bit two's complement, measured from the branch's own
  address, the D-023 reading (HV-pcrel covers it).
- Every branch op in a delay slot stays `bad_sequence` (UM p. 3-21).
- Unchanged exclusions: RTI, RTS (LR), LA, CI, indirect branches, Type 10,
  DO loops.

**D-025 · 2026-12-27 · Contract v0.7 (G3f): counter-based DO UNTIL LCE loops.**
- Owner instruction: "go ahead with v0.7".
- Interface: `include/lab/contract_v7.hpp` (lab::v7; ops `do_lce`,
  `do_lce_r`; Instruction gains `count`; Machine gains `loop_stack` of
  {end, remaining}). Domain: `DOMAIN_V7.md`. Kernels: `V7-KERNELS.md`
  (pow_loop, two_step, nest_acc, mf_loop).
- **Model:** the body b…e runs exactly n times, then the loop exits to e + 1
  and both stacks pop. The end address is the DO's own address + RELADDR
  (DOC: TR p. A-59).
- **Domain bounds:**
  - 1 ≤ n ≤ 0xFFFF. n = 0 means 2³² passes (DOC) and is excluded only to
    keep runs bounded; register values above 16 bits are excluded because
    the TR and UM disagree.
  - At most 6 loops (DOC) and 28 PC stack entries.
  - Nesting keeps the inner loop and its DO out of the outer loop's last
    three instructions (contract choice, stricter than the UM).
- **Excluded, because the manual leaves timing open:**
  - Type 13 condition loops (HV-dot);
  - any branch while a loop is active, since the e − 2 counter decrement
    interacts with branches in undocumented ways (HV-lbr).
  These are stops, not inventions.
- The internal counter representation (`remaining`, decremented at e) is not
  observable in v0.7 (HV-lcnt).

**D-026 · 2026-12-27 · LLVM strategy B confirmed; emission of v0.4–v0.7 forms follows G3f.**
- Owner instruction: "yes, strategy B, and do LLVM emission after v0.7".
- Strategy B (restricted LLVM IR → SHARC translator, `experimental/llvm-sharc`,
  research/llvm/REPORT.md §4) is the compiler path. A (g21k) stays a
  reference and an assembler source. C (a full LLVM target) is deferred
  until general C code is needed.
- **Next A8 task, once G3f is accepted:** sharc-kc emits the contract
  v0.4–v0.7 forms. These are:
  - conditional and PC-relative jumps;
  - multifunction and dual add/subtract;
  - calls and returns;
  - Type 9/11 branches with compute;
  - DO UNTIL LCE loops.

  Every emitted form must be checked through asm21k, the oracle and the lab
  emulator, as in G3b.

**D-027 · 2026-12-27 · Contract v0.8 (G3g): conversions, fixed-point ALU and logic, float ABS/NEG/MIN/MAX.**
- Owner instruction: "go ahead with v0.8".
- Interface: `include/lab/contract_v8.hpp` (lab::v8, 22 new ops, no new
  state). Domain: `DOMAIN_V8.md`. Kernels: `V8-KERNELS.md` (cvt_gain,
  clamp_i, carry64, rect_lim).
- **Readings (DOC with inference; each has a hardware check):**
  - The visible FLOAT result is round-toward-zero to binary32. It is rounded
    at 40 bits, and RND32 = 1 consumers drop the 8 LSBs (HV-float40).
  - FIX rounds ties to even (HV-fixtie).
  - FIX, TRUNC and FLOAT set AF (HV-cvtaf).
  - The subtract carry means "no borrow" (HV-sub).
- **Excluded, because the sources disagree or are silent:**
  - fixed `ABS` (TR p. B-17 and UM p. 2-18 disagree on AC);
  - fixed negation (its carry is not stated);
  - FIX of −2³¹, which TR p. B-40 flags as an overflow;
  - CLIP with an operand of −2³¹;
  - conversion scales outside −128…127;
  - pre-rounded denormals.
- **Deferred:** the shifter (it adds the SV/SZ/SS flags to Status); DAG
  addressing and circular buffers are v0.9.
- **A8 consequence:** `sitofp` (round to nearest) is not FLOAT for values
  with more than 24 significant bits. The translator must use an explicit
  builtin or prove the operand range.

**D-028 · 2026-12-27 · Lab encoder/assembler is the next tooling step after G3g.**
- Owner instruction: "yes, please add the encoder/assembler to the list next".
- **Goal:** take g21k (asm21k/a21000/ld21k) out of the build path. It stays
  only as an offline test reference, never shipped.
- **Scope:**
  - encode every contract v0.3–v0.8 form;
  - a text assembler for the spellings sharc-kc emits, with labels,
    PC-relative fixups and a ret_sync relocation;
  - output words and listings that feed the module writer (G4) directly.
- **Acceptance:**
  - it reproduces every asm21k corpus and kernel word bit for bit (v1–v8
    tables);
  - it rejects every form the contract excludes, including the asm21k quirks
    recorded in STATUS: raw absolute DO ends, UNTIL NOT LCE, truncated
    counts, ELSE without a condition, wrapped 6-bit offsets and
    `Rx - Ry + CI`.
- **Independence:**
  - the encoder lane must not reuse decoder code;
  - the coordinator checks encoder → decoder → machine round trips and
    compares the encoder against the asm21k corpora.
- **Not covered:** general C still needs strategy C (D-026).

**D-029 · 2026-12-27 · APPROVED (owner: "go ahead with v0.9"): contract v0.9 = DAG1 addressing and circular buffers.**
- See PROPOSAL-V9.md: forms F1–F7, the exclusions, and the ambiguities
  A9-1…A9-5, which are kept out of scope.
- Awaiting owner approval. No lane has started.
- **Binding documents:** contract_v9.hpp, DOMAIN_V9.md and
  integration/kernels/V9-KERNELS.md.
- **One narrowing against the proposal (A9-6):** v0.9 moves require
  COND = TRUE. The manual does not settle whether a false condition also
  suppresses the postmodify update.
- **Gate:** G3h, run by scripts/g3v9.sh.

**D-030 · 2026-12-28 · Contract v0.10 = the shifter (G3i).**
- Owner instruction: "go ahead with contract v0.10 shifter in parallel" (in
  parallel with the A8 v0.9 emission).
- **Binding documents:** contract_v10.hpp, DOMAIN_V10.md and
  integration/kernels/V10-KERNELS.md.
- **Scope:**
  - 15 shifter ops, in register form (Type 2, IF c, branch cop) and immediate
    form (Type 6 without access);
  - Status gains sv, sz and ss.
- **New principle:**
  - value ambiguities are excluded;
  - flag-only ambiguities that no in-scope instruction can observe get one
    stated reading (HYP) plus an HV check (SV for left shifts follows the
    per-op TR text; SZ of the OR forms uses the final value);
  - SV/SZ conditions stay out of scope until those checks are settled.
- **Type 6 SHIFTOP = OPCODE[7:2]** is OBS (asm21k), not DOC (HV-shiftop).
- **Excluded:** EXP, LEFTZ/LEFTO, FPACK/FUNPACK, and Type 6 with a data
  access.
- **Gate:** G3i, run by scripts/g3v10.sh.

**D-031 · 2026-12-28 · G4 packaging of lab-asm output (G4p).**
- Amendment G4-A4 (MODULE-PACKAGING §9, owner "go ahead with delayv param routing"): DAG-destined params routed via a data register and a private scratch word.
- Amendment G4-A1 (MODULE-PACKAGING §6): extern relocations compared exactly, internal references at the linked level; lab-asm rejects what asm21k silently accepts.
- Owner instruction: "go ahead with G4 packaging of lab-asm output".
- **Binding document:** include/lab/MODULE-PACKAGING.md (interfaces between
  sharc-kc `--module`, lab-asm `lab.obj.v1`, the module writer and the
  coordinator checks).
- **Design** (loader facts DOC-3P, snd-pulsar ff06f21, read only):
  - per-instance state lives in seg_mod (seg_dmda is shared by instances);
  - slot operands become relocations: `inputN` (type 3, I7), `_out<j>`
    (type 3, remapped by the loader to the sync slot), `_priv + off`
    (type 3), `ret_sync` (type 2);
  - **HYP-P1:** a scalar param is a sync input pad read with I7 (LINVOL Vol
    precedent);
  - **HYP-P2:** no preset words in seg_mod (FORMAT §7 [L]/UNK);
  - **HYP-P3:** pad type/min/max for f32 pads.
- **Independence:** asm21k assembles the same symbolic sources to COFF; its
  words and relocation tables must equal lab-asm's. Relocated images are run
  on lab::v10 against the existing oracle rows.
- **Lanes:** llvm (`--module`), assembler (`lab.obj.v1`), g21k (asm21k
  relocation fixtures), then module (writer, reader, loaders).
- No module goes to hardware; every operator trial stays owner-gated.

**D-032 · 2026-12-28 · Studio trials T0, T1, T2 authorised (owner).**
- Owner instruction: "yes, build the kit for T0+T1+2 on DSP 3, operator-name:
  sharc-lab-verification01". The driver on the studio PC (Debian 13) is the owner's fork
  of snd-pulsar, branch `integration`
  (github.com/ulricheck/SONIC_CORE_SCOPE_PCI_x64-Linux-driver, read-only clone at
  6a1f116 in sharc-lab-external/studio/fork; ff06f21 + 63 commits, `relocate()` unchanged).
- **Scope (operator only; no agent touches STUDIOPC):**
  - **T0:** preflight and dry link of the kit modules with the installed
    `pulsar_modules.py` against the card's own OS images. No DSP access.
  - **T1:** TRIAL-NOOP on **DSP 3**: labnoop.dsp load and unload, 3 cycles.
  - **T2:** stateless kernel modules, one at a time, on DSP 3. Inputs are set to
    constants with pulsard `set`. Each output is wired only to the `trace` node,
    with no audio path. Outputs are read with `peek` (both halves of the slot)
    and compared bit for bit with the expected rows.
- **Delivery:** prebuilt studio kit (`.dsp` files, expected values,
  SHA256SUMS, a stdlib-only Python driver of pulsard's JSON socket). No
  compilation on the host, and no snd-pulsar code in the kit. Results come back as one
  tarball by file exchange.
- Abort criteria and restore as in module/TRIAL-NOOP.md §5. Baseline:
  `save_project` before any change, `load_project` to restore.
- Not authorised: any other DSP, audio-path wiring, pow_n (over budget),
  T3 contract HV probes.

**D-033 · 2026-12-28 · Contract v0.11 = MODE1 and the 40-bit register file; T2b kit (owner).**
- Owner instruction: "go ahead with contract v0.11 and prepare the T2b kit", in answer to finding R1
  (studio T2, HARDWARE-VALIDATION.md 2026-12-28: float results match RND32 = 0, contradicting A-8).
- **Binding documents:** contract_v11.hpp and DOMAIN_V11.md.
- **Scope:**
  - MODE1 becomes Machine state. RND32 is modelled. BR8, BR0, ALUSAT and TRUNC must be 0
    (unsupported_state otherwise). The other bits are carried.
  - The data registers become 40 bits: an 8-bit extension per register.
  - Float ops follow RND32: a 24- or 32-bit significand. Fixed-point writes, loads and immediates
    zero the extension; DM stores drop it.
  - Two new ops: `DM(<addr32>) = MODE1` (Type 14) and `DM(<data32>, Ia) = MODE1` (Type 15).
    Loads into MODE1 stay out of scope.
  - With MODE1 = 0x00010000, v0.11 must equal v0.10 on every v0.10 row. This is a regression
    requirement.
- **Acceptance:**
  - the usual three-way (decoder, machine, oracle) on lab.v11ops.v1 and the A8 kernels under both
    RND32 values;
  - the studio replay: the 17 kit modules on v0.11 with RND32 = 0 must reproduce all 136 rows
    observed in T2.
- **T2b kit (prepared, not run):**
  - a MODE1 read-back module on DSP 3;
  - fresh rows for the 17 T2 kernels, predicted by v0.11 with RND32 = 0 and by the oracle.

  Running T2b needs the owner's explicit go-ahead (same operator and DSP as D-032).

**D-034 · 2026-12-28 · Default MODE1 = the measured Pulsar II word 0x000014FC (owner).**
- Owner instruction: "yes, go ahead with D-034". This answers the question raised after studio T2b
  (HARDWARE-VALIDATION.md, T2b results): MODE1 read on the card = 0x000014FC, with RND32 = 0.
- **Contract (v0.11 amended, coordinator):**
  - `lab::v11::mode1_default` = `mode1_pulsar2` = 0x000014FC. `Machine{}` and the v11 runner text
    default (DOMAIN_V11 §5) follow it.
  - The D-033 default stays available as `mode1_v10` = 0x00010000.
  - No semantics change: 0x000014FC passes the §2 check, and its extra bits are carried (HYP-M1).
- **Regression requirement (unchanged in substance):** v0.11 with `mode1_v10` equals v0.10 on every v0.10
  row. Tests that meant "the v0.10 word" must name `mode1_v10`, not `mode1_default`.
- **Unchanged:**
  - The frozen contracts v0.1-v0.10 and their rows: they keep A-8's RND32 = 1.
  - The oracle's row sets, which name MODE1 explicitly per row.
- **A-8 for the Pulsar II OS:** contradicted (OBS) and superseded by this default for v0.11 consumers.
  Earlier-contract consumers (g4_exec, lab::v10) still model RND32 = 1 and do not predict card float
  results.

**D-032 amendment · 2026-12-28 · Kit fork pin 739a2a6 (owner).**
- Owner instruction: "re-pin the kit to the studio pulsard.py".
- The studio PC runs the fork's integration branch at 739a2a6, as recorded by the T2b preflight. Since
  6a1f116 it changes `tools/pulsard.py` (status gains `feedback_order`) and `tools/scope_device.py`.
- **Kit:** `FORK_COMMIT` is now 739a2a6, and build_kit refuses a fork checkout at any other HEAD.
  - The default checkout is `sharc-lab-external/studio/fork-739a2a6`, a fresh clone; the 6a1f116 clone
    is kept.
  - All 15 tool hashes the studio preflight recorded equal the clone.
- **Module harness:** its pin `6a1f116` names the four loader files it imports by hash. They are
  identical at 739a2a6, so the pin stays.
- **Gate:** `scripts/g4p.sh` 512/512 in Debug and Release on 97e509e.

**D-035 · 2026-12-28 · Licence: GPL-2.0-or-later for the whole repository (owner).**
- Owner instruction: "GPL-2.0-or-later for the whole repo, run the publication audit", answering the
  licence choice (WRITER.md §7 trigger 2; research/g21k/LICENSE-REVIEW.md Q1–Q4).
- `COPYING` holds the GPL-2 text. `NOTICE.md` holds the or-later grant, the trademark and
  non-affiliation notice, the excluded material, and the sources of third-party facts. README.md gains a
  licence section.
- **Consequences:**
  - `module/loader/upstream_harness.py` (runs in-process with the GPL snd-pulsar modules) and
    `reimpl_check.py` (written by reading snd-pulsar) are compatible as they are.
  - **Q1:** no g21k patch files in the repo.
  - **Q2:** g21k is run-only; its binaries are never redistributed.
  - **Q3:** A8 (LLVM) stays clean-room by policy (independence, SPEC.md). Porting from GPL sources
    would now be licence-compatible.
  - **Q4:** stellar-aria and its EDG front end are not used.
- **Not decided here:** publication itself. Nothing is pushed or made public until the owner reviews
  the publication audit and says so.

**D-036 · 2026-12-28 · Studio T3 round 1: value probes on DSP 3 (owner).**
- Owner answer "Both: A now, B later", to running the re-pinned T2b kit now and building a T3 probe kit
  to run at the studio.
- **Kit:** `sharc-lab-studio-kit-t3`, built with `build_kit.py --t3`.
  - Four original probe modules (integration/studio_kit/t3/) and 47 rows: 17 controls judged against
    lab::v11 at MODE1 0x000014FC, and 30 HV rows recorded only.
  - The HV rows cover HV-shcount, HV-shfill, HV-rot, HV-orsz, HV-bitneg, HV-fd, HV-fix40edge and
    HV-float40, values only.
- **Out of scope for round 1:** flags (SV, SZ, AV) need conditions or ASTAT stores outside contract
  v0.11 and lab-asm, so HV-shsv, HV-shflags and the flag parts wait. HV-dataex and HV-shiftop need
  hand-made instruction words.
- **Operator and target:** sharc-lab-verification01, DSP 3 only, as D-032. Abort criteria as in
  TRIAL-NOOP.md §5.

**D-037 · 2026-12-28 · Publication audit decisions F1/F4 and fixes (owner).**
- Owner instruction: "F1: ok, F4: ok, then go ahead with the fixes" (PUBLICATION-AUDIT.md).
- **F1:** `reference-models/` is GPL-3.0-or-later, with `reference-models/COPYING` (GPL-3 text),
  `reference-models/NOTICE.md` (VCV attribution and pins), and an SPDX header in every Python file there.
- **F4:** the history keeps the owner's name and email and the fork URL. There is no history rewrite.
- **F2:** NOTICE.md names VCV in the trademark list.
- **F3:** absolute home paths are replaced with `<projects>/…` in 15 docs, a mechanical edit including
  lane HANDOFF files (recorded here, content unchanged). `scripts/g4p.sh` takes the external checkouts
  from `LAB_EXTERNAL` (default `<repo>/../sharc-lab-external`).
- **F6:** NOTICE.md states that LLVM is linked, not included, and that sharc-kc binaries are conveyed
  under GPL-3.0-or-later.
- **F7:** `REUSE.toml`: `**` is GPL-2.0-or-later and `reference-models/**` is GPL-3.0-or-later.
- **F8:** README.md starts with a guide for outside readers.
- **Still not decided:** publication itself (host, visibility, push). It needs an explicit owner
  instruction.

**D-038 · 2026-12-29 · Studio T3 round 2: control flow, float ties and DAG probes on DSP 3 (owner).**
- Owner instruction: "go ahead with T3 round 2".
- **Kit:** `sharc-lab-studio-kit-t3r2`, built with `scripts/build_studio_kit.sh --t3r2`.
  - Six original probe modules (integration/studio_kit/t3r2/) and 33 rows: 17 judged against lab::v11 at
    MODE1 0x000014FC, and 16 recorded.
  - **Items:** HV-pcrel, HV-call, HV-short, HV-tie (at the card's 32-bit precision), HV-prec,
    HV-fixtie, HV-truncneg, the sign of x + (−x) and x × 0, HV-circ, HV-premod, HV-lwrite and
    HV-imm6wrap.
- **DAG safety:**
  - The DAG probes change only I1, M1, L1 and B1. They save them on entry and restore them before the
    exit jump (B first, because writing B also sets I).
  - They never touch I7, I8 or the OS's preset M5–M7/M13/M14 (snd-pulsar docs/module_loading.md, DOC-3P:
    the OS presets the secondary set every word clock).
  - Checked on lab::v11 for every row it runs to completion: every DAG register is unchanged at exit.
- **Not in this round:**
  - HV-par, HV-modwrap and HV-condmove: lab-asm rejects those forms.
  - The flags (HV-zero, HV-mfor, HV-cvtaf, HV-sub, HV-cb7, HV-shsv, HV-shflags).
  - HV-dot and HV-lbr: condition loops are outside lab-asm, and HV-lbr could hang the loop.
  - HV-tie at RND32 = 1: that would need MODE1 to be changed inside a module.
  - These need round 3 (a probe-only assembler extension).
- **Operator and target:** sharc-lab-verification01, DSP 3 only, abort criteria as in TRIAL-NOOP.md §5.

**D-039 · 2026-12-29 · Contract v0.12: the T3-observed values, with unknown flags (owner).**
- Owner instruction: "go ahead with contract v0.12".
- **Scope:** DOMAIN_V12.md and contract_v12.hpp.
  - Lifted domains L1–L10, each limited to what T3 rounds 1/2 observed:
    - register-count shifts, bit ops and field ops for every Ry (T3-S1/B1/F1);
    - FIX/TRUNC to ±2³¹ (0xFFFFFFFF / 0x80000000, T3-X1);
    - TRUNC of −1 < v < 0 (0);
    - exact zero sums (+0), −0 products and discarded overflowing products, under RND32 = 0;
    - Type 3 with M = L;
    - Type 4 circular postmodify.
  - **No new forms or encodings.** Decoder, assembler, llvm and module lanes are unaffected.
- **Unknown flags (new state `Machine::unknown`):** flags the card did not show (sv on the lifted shifter
  cases, av/an/avs at +2³¹, mn of −0, the multiplier flags of a discarded product) are unknown, never
  guessed.
  - A condition whose outcome depends on an unknown flag is `unsupported_state`. This generalises the
    v0.3/v0.8 `unsupported_state` condition rules.
  - Chosen over leaving these forms excluded: the values are OBS, and soundness is kept.
- **Not lifted:** immediate shifter forms, btst outside V10, |FIX| > 2³¹, −0 operands, RND32 = 1 variants,
  M = −L, I7 postmodify.
- **Lanes:** machine (lab::v12) and oracle (lab.v12ops.v1, independent).
- **Acceptance:**
  - lab::v12 equals the oracle on every row.
  - v0.11 equivalence holds (DOMAIN_V12 §5).
  - Replaying both T3 observed tables on lab::v12 reproduces every row it supports, and every
    lifted-case row is supported.
- **TR check (resolved the same day, ruling D12-1):**
  - TR pp. B-39/B-40 (`~/sharc-manuals`, TR rev 2.0) agree with 0xFFFFFFFF for +2³¹.
  - AI is set on overflow there, so L4 has ai/ais unknown.
  - −2³¹ is ambiguous in the TR; OBS governs its value.
  - The earlier "no manuals on this host" was wrong: they have been in `~/sharc-manuals` since the project start (manuals.sha256).

**D-040 · 2026-12-29 · Studio T3 round 3: flag and form probes, via a probe-only assembler extension (owner).**
- Owner instruction: "go ahead with T3 round 3".
- **Extension:** include/lab/PROBE-EXT.md: lab-asm `--probe-ext` forms P1–P5.
  - P1: ASTAT/STKY/CURLCNTR/LCNTR stores.
  - P2: IF-jump with compute.
  - P3: MODIFY.
  - P4: conditional Type 3.
  - P5: DO UNTIL cond.
  - The contract is unchanged; the decoder keeps rejecting these forms.
  - Encodings: DOC (assembler lane, TR) checked against OBS (g21k lane, asm21k).
- **Items:**
  - Every flag the card has not shown: HV-zero, HV-mfor, HV-cvtaf, HV-sub, HV-shsv, HV-shflags, and the
    flag parts of HV-bitneg, HV-orsz, HV-fd and HV-fix40edge.
  - The −0 product MN, HV-prec flags and HV-zsum.
  - HV-cb7, HV-lcnt, HV-par, HV-modwrap, HV-condmove and HV-dot.
- **Excluded:**
  - HV-lbr: leaving a loop through a delayed jump can corrupt the loop stack the OS shares.
  - HV-dataex/HV-shiftop: they need hand-made words.
- **Safety:**
  - DSP 3 only, operator sharc-lab-verification01, TRIAL-NOOP.md §5 abort criteria.
  - DAG probes save and restore I1/M1/L1/B1.
  - I7 is never changed. (The draft HV-cb7 probe postmodified I7 with M = 0; see the review amendment below.)
  - Every P5 condition loop terminates under both readings.
  - Probe modules are reviewed independently before the kit is handed over.
- **Review amendment (same day, independent review of the draft probes):**
  - Loop counts and buffer offsets taken from inputs were unbounded. Before `set` the inputs are unconnected,
    so t3_lcnt could have swept DM and t3_dot could have looped ~2³² times. Every such input is now clamped in
    the code (loops 1..3, offsets 0..5).
  - HV-cb7 is **deferred**: a MODIFY through I7 is only safe once L7 and B7 are known (the L7 = 0 assumption
    has no evidence, and an unmasked CB7 interrupt could fire every sample). Round 3 records I7, M7, L7, B7
    read-only (t3_dag7).
  - t3_dot now takes AZ from a value that stays 0 once reached, so the loop ends under every timing reading,
    and two variants (flag at e−1, 4-instruction body with the flag at e−3) separate the readings.
  - Recorded STKY words are running totals over rows; only the first row that shows a bit is attributable.
- **Second review (same day):** no memory-safety or termination fault for any 32-bit input. Fixed: the t3_cmov
  readback used postmodify loads (now premodify), t3_dag7 now clears I7 bit 0 so its halves agree, clamp rows
  for negative and 0x80000000 inputs added. Documented: t3_lcnt leaves LCNTR = k; the arithmetic exception
  interrupts are masked during the sync chain (DOC-3P, fork docs/dsp_boot_analysis.md) and earlier overflow
  rows ran safely (OBS); the ASTAT masking rule and STKY attribution in README_T3R3.md.

**D-041 · 2026-12-29 · Owner decision: corpus survey of local Scope modules, handled as snd-pulsar does (amends D-010).**
- Owner instructions: "run the coverage survey on my local modules"; policy "the same thing as the snd-pulsar driver
  we depend on .. provide the tooling to extract the relevant data, store / use it outside of the repo (or
  gitignored)"; answer "Yes, unlicensed only" to descrambling under the conditions below.
- **Amends D-010 for `integration/corpus/` only:** the survey may descramble the owner's local copies of SC/XG
  modules. It runs the pinned upstream `tools/sc_decode.py` (snd-pulsar fork 739a2a6, sha256 de105941…) as an
  external program, as the snd-pulsar loader does at load time. No upstream code is copied into the repository, and
  the lab writer still has no scrambling path (`module.writer.no_scrambled`).
- **Licence gate untouched:** a module with a `seg_id` section is deleted as soon as it is identified; only the fact
  "licensed, skipped" is kept. No licence key file, serial number or unlock code is read, requested or used, and
  `pulsar_license.py` is never run. The owner's offer of serial numbers is declined.
- **Data stays outside the repository:** every vendor-derived byte (raw copies, unpacked installers, decoded COFF,
  per-word tables, summaries) lives in `$LAB_CORPUS` (default `../sharc-lab-external/corpus`). The tool refuses a
  corpus directory inside the checkout. Committing any derived figure needs a separate owner decision.
- **Installers** are unpacked with innoextract (installed by the owner) and never executed.
- **Untrusted metadata:** archive member names and module strings are recorded as sanitised data and never used as
  paths (raw files are stored by sha256).
- **Tests** use synthetic, lab-made inputs only (`integration.corpus.tools`); no test needs a corpus.
- Evidence class of survey figures: OBS-local (owner's files, not reproducible from the repository).

**D-042 · 2026-12-29 · Contract v0.13: T3 round 3 flag rules (MM-002 fix) and four forms (owner).**
- Owner instruction: "go ahead with contract v0.13".
- **Scope:** DOMAIN_V13.md, contract_v13.hpp (`contract.v13`).
  - **Part A, flags:** MM-002 corrected (ashift sv = arithmetic overflow, not "any left shift"; or_ashift_r sv for
    n > 0 becomes unknown, since the TR reading it followed is refuted for ashift and it was not observed). Rules
    F3–F11 turn v0.12-unknown flags known where a round 3 row shows them; each rule lists its OBS rows and its
    HYP extensions. Unobserved cases stay unknown (no guessing, as D-039).
  - **Part B, forms:** PROBE-EXT P2–P5 enter the contract with the PROBE-EXT encodings (TR-derived by the
    assembler lane, equal to asm21k on the fixtures, `integration.probeext.asm`):
    conditional jump_pc6 with a compute and no ELSE (B1), MODIFY (Ia, Mb) (B2), conditional Type 3 load/store
    (B3), DO UNTIL cond with the observed e−2 test timing (B4).
  - **Not included:** P1 (ASTAT/STKY/CURLCNTR/LCNTR stores: the machine does not model those registers), I7
    (HV-cb7), 1- and 2-instruction condition loops, delayed/call/rts variants of B1, pre-modify/Type 4 variants of B3.
- **MM-002** is a mismatch between the card and the contract (v0.10–v0.12), found by `integration.studio.t3r3.flags`.
  It needs no mismatch-lane run: the contract is corrected in v0.13; v0.10–v0.12 stay frozen and are marked by
  this entry. Consumers needing ashift sv must use v0.13.
- **Lanes:** decoder (lab::v13::decode), assembler (P2–P5 without `--probe-ext`, as v0.13 forms), machine
  (lab::v13), oracle (lab.v13ops.v1, independent; condition-loop programs as sequences).
- **Acceptance:**
  - lab::v13 equals the oracle on every row; v0.12 equivalence as DOMAIN_V13 §6.
  - decoder and assembler round-trip every v0.13 form; decode equals the asm21k fixtures for P2–P5.
  - Replaying the round 3 table on lab::v13 gives **no** flag difference (the 3 MM-002 rows now agree), and the
    form rows (t3_par, t3_modw, t3_cmov, t3_dot*) run on lab::v13 and reproduce the record.
- **Lane results (2026-12-29):** decoder a688b70, assembler 0332fe4, machine e844b38, oracle e098a98 (lab.v13ops.v1,
  12336 rows and 623 programs, sha256 f4d9add1…). Rulings A13-1…A13-6 and Q13-2 are in DOMAIN_V13 ("Rulings", F2, F2i,
  F10); the lanes' readings of B1/B3 error order agree (machine and oracle independently).
- **Coordinator decision:** `lab-asm --probe-ext` keeps accepting DO UNTIL bodies shorter than 3 instructions (the
  PROBE-EXT P5 form, compared with asm21k); v0.13 normal mode rejects them. Probe kits only.
- **Independence note:** the machine lane reported running, once and by mistake, a scratch script that imported oracle
  modules; it failed at once, no oracle source was read and no result was used. Lane scratch files now live in
  per-lane folders.
- **Integration (coordinator):** `integration.v13.ops` (every oracle row through lab::v13::execute; 599 programs
  through lab::v13::run from encoder-made words, the whole final Machine compared; 24 programs hold instructions the
  decoder can never produce and are only listed), `integration.v13.asm` (asm21k corpora and probe_ext words through
  lab-asm and lab::v13::decode), `integration.studio.t3r3.flags_v13` (round 3 on lab::v13: 1227 flags and 200 values
  equal, no difference and no unknown flag; only t3_mffl prec_ovf's written overflowing product stays outside). The
  frozen v9–v11 asm checks route the v0.13 words (8/10/10) to lab::v13 (`--probe13`, integration/v13form.py).

**D-043 · 2026-12-29 · Studio T3 round 4: the hardware checks contract v0.13 left open (owner).**
- Owner instruction: "go ahead with T3 round 4".
- **Items (DOMAIN_V13 §7):** HV-ashi (immediate ASHIFT/OR ASHIFT sv, F2i), HV-ashsv0 (ASHIFT/LSHIFT of 0 by n ≥ 32;
  OR ASHIFT sv for n > 0 and n ≤ −32, F2/A13-1), HV-zsum (more exact zero sums, F11 HYP), HV-mvneg (multiplier flags of
  a negative discarded overflowing product, F10), HV-condL (conditional Type 3 with L ≠ 0, B3), HV-cb7 (MODIFY through
  I7 with the OS DAG7 state, B2).
- **Kit:** integration/studio_kit/t3r4 (7 modules; t3_fix is the judged control), `scripts/build_studio_kit.sh --t3r4`,
  README_T3R4.md, `integration.studio_kit.t3r4.rehearsal`. t4_condl uses contract v0.13 forms only (no `--probe-ext`).
- **Excluded:** HV-lbr (loop exit by delayed jump; loop stack shared with the OS), STKY clearing for sticky attribution
  (would write a system register), the written overflowing product as a contract case (recorded only).
- **Safety:** DSP 3 only, operator sharc-lab-verification01, TRIAL-NOOP.md §5 abort criteria. New compared with round 3:
  t4_cb7 changes I7 (two MODIFY by M7, no I7-indexed access until I7 is reloaded from its saved copy), justified by the
  round 3 OBS L7 = 0, M7 = −1, B7 = 0xFFFFFFFF; t4_condl runs a circular buffer (L1 = 4) inside its private buffer with
  clamped offset and modifier, saving and restoring I1/M1/L1/B1. Independent review before the kit is handed over.
- **Review amendment (same day, independent review of the draft kit):**
  - **t4_cb7 dropped; HV-cb7 deferred again.** UM p. 4-13: L = 0 does not disable circular-buffer interrupts, and
    with B7 = 0xFFFFFFFF, M7 = −1 the CB7 condition of UM p. 4-12 holds for I7 = 0 or 1 under either compare reading.
    The only protection would be the unmeasured DOC-3P claim IMASK = EP1I; an unmasked CB7I could vector every
    sample. Prerequisite for any I7 modify: record IMASK and IRPTL read-only (a P1 extension, UREGs in TR Table A-9).
  - t4_mvneg loaded no R8 (the ALU flags and F8 would depend on the previous sample): R8 is now input2. STKY is now
    stored between the two products, so MVS is attributable if the DSP was reset since round 3.
  - Rows added: add-form cancellations x + (−x) at ±1.5, large, tiny and 1e30 (replacing an overflowing 'big' row),
    and OR ASHIFT of a positive x by −32 (bits lost).
  - The kit is built from committed sources (`lab_commit` names them).
- **Draft run (same day, 17:31):** the owner ran the unreviewed draft kit (sha256 92f54cb6…, with t4_cb7), copied
  from the handover path before the review finished. Nothing hung, and DSP 3 equals its baseline afterwards.
  t4_cb7 set STKY.CB7S, so the CB7 condition does fire with L7 = 0. The owner is advised to reset DSP 3 before the
  next run. Results: HARDWARE-VALIDATION.md, round 4 draft. Process change: drafts are built outside
  build-studio-kit/kit, and a kit path is given only after its review.
- **Corrected kit after the draft run:** the draft showed that STKY words are read at steady state, so an `s_mid`
  word cannot separate two products in one module. t4_mvneg is split into t4_mvd (discarded product) and t4_mvw
  (written product). Alphabetical run order puts t4_mvd after the modules without a multiplier op and before
  t4_mvw; its first row does not overflow. Second independent review before the kit is handed over.
- **Second review (same day):** no blockers. Applied:
  - the README now says t3_fix does multiply (no overflowing state) and that the small_neg row gates MVS;
  - `big_cancel` becomes ±2¹²⁶, because ±2¹²⁷ overflowed the difference;
  - the CB7I mask is marked DOC-3P;
  - the README warns that T3 prints `RESULT FAIL` for CACC-only halves;
  - the residual caveat (OS setting MVS between two readouts) is stated.

**D-044 · 2026-12-29 · Contract v0.14: flag rules from the T3 round 4 draft run (owner).**
- Owner instruction: "yes, start v0.14 with the build-script fix". The corrected round 4 kit (t3r4, sha256
  78f585ec…) is built and reviewed, but not run; the owner may run it later.
- **Contract:** include/lab/DOMAIN_V14.md, include/lab/contract_v14.hpp. Flags only:
  - G1: or_ashift_r sv as F1 for every n;
  - G2: ashift_i and or_ashift_i sv as F1;
  - G3: a negative discarded overflowing product gives mn = 1, mv = 1, mu = mi = 0.
  - Evidence-only updates: F11, B3 with L ≠ 0, and F1/F3 for x = 0 with n ≥ 32.
  Types and decode are lab::v13's; v0.14 refines v0.13 (DOMAIN_V14 §5).
- **Lanes:** machine (lab::v14 step/run/execute) and oracle (lab.v14ops.v1), independently, as v0.13. The decoder
  and assembler have no v0.14 work.
- **Left open:** the written overflowing product, HV-cb7 and HV-lbr (DOMAIN_V14 §3, §6).
- **Amendment (same day, after the corrected round 4 run at 19:25):** the owner ran the released kit after a DSP 3
  reset. t4_mvd attributed MVS = 1 to a discarded overflowing product (MUS, MIS unchanged). G3 now covers both
  signs, with mvs = 1. Both lanes were told of the amendment while implementing.
- **Integration (same day):** merged oracle b2a1867 and machine 2b034a2.
  - Rulings: A14-1 (G2 covers immediate counts −31..31; |n| ≥ 32 stays `unsupported_number`) and R14-1 (§5 lists
    mvs, mus, mis among the G3 flags).
  - `integration.v14.ops`: lab::v14 equals the oracle on all 5863 rows and 642 programs; 24 programs are
    unencodable, the same set as v0.13.
  - The T3 round 3 and round 4 records replay on lab::v14 with no difference and, for round 4, no flag left
    unknown.
  - The machine lane's refinement test covers 300000 cases (seed 21065). Lane independence held: neither read the
    other's folder.
- **Build script:** build_studio_kit.sh no longer deletes foreign files in build-studio-kit/kit; a results
  tarball the owner copied there was lost to a rebuild on 2026-12-29 (the kept copy was intact).

**D-045 · 2026-12-30 · Studio T3 round 5: interrupt registers read-only, and the MVS of a written product (owner).**
- Owner instruction: "yes, go ahead with T3 round 5".
- **Why:** every overflow row since round 1 relies on the exception and circular-buffer interrupts being masked
  during the sync chain. That is DOC-3P (the fork's static analysis), never measured. HV-cb7 also needs IMASK and
  IRPTL first (DOMAIN_V14 §6). The MVS of a written overflowing product is the last open multiplier item.
- **P1 extended (PROBE-EXT.md):** stores of IMASK (UREG 0x7D), IRPTL (0x79) and IMASKP (0x7F), TR Table A-9
  p. A-26. Stores only; no probe writes a system register. Assembler lane implements, g21k lane checks the words
  against asm21k (OBS), as for D-040.
- **Modules** (alphabetical run order): t3_fix (control); t5_irq (MODE1, IMASK, IRPTL, IMASKP, STKY at the
  post-reset baseline); t5_mvw (the t4_mvw form with t4_mvd's five sign orders, first module with an overflowing product; its first row
  does not overflow and gates MVS; IRPTL before and after the product); t5_mvx (single-function `F9 = F0 * F4`,
  recorded only); t5_post (the t5_irq readout after the overflows: does FLTOI, IRPTL bit 25, TR Table E-5 p. E-15,
  latch while masked?).
- **Not in this round:** HV-cb7 itself (any I7 change), HV-lbr.
- **Encodings (same day):** assembler 0b2ed4d (DOC, from the TR) and g21k b2f0227 (OBS, asm21k) were made
  independently; lab-asm `--probe-ext` equals asm21k on all 87 P1 rows of the g21k fixture, and on the 11 valid
  neighbour rows; it rejects the 13 others (loads, PM, MODE2/USTAT, x_irq negatives).
- **Independent review of the draft kit (same day):** no blockers. Every word decodes to stores from registers,
  Type 15 on I7 without update, the two computes and the exit jump; the MVS gate holds through intermediate input
  states. Applied: the README now says to reset DSP 3 after the run unconditionally (MVS is set by design, and
  masked interrupts latch, UM p. 3-46), corrects two page citations, and says IRPTL/IMASKP halves may differ;
  the released kit is built at the commit that holds its sources.
- **Run (2026-12-30 12:18, after a DSP 3 reset):** results in HARDWARE-VALIDATION.md, round 5. The exception and
  circular-buffer interrupts are masked (IMASK 0x00020003, OBS), FLTOI latches while masked, and a written
  overflowing product sets MVS. Test `integration.studio.t3r5run.facts`. HV-mvw-s is closed.


**D-046 · 2026-12-30 · Contract v0.15: the written overflowing product (owner).**
- Owner instruction: "then go ahead with v0.15", after the T3 round 5 run (D-045).
- **Contract:** include/lab/DOMAIN_V15.md, include/lab/contract_v15.hpp. One case lifted (H1): a written overflowing
  float product (mul_f32, the multiplier part of mf_mul_*), RND32 = 0, gives ±Inf (x = 0), mn = sign, mv = 1,
  mu = mi = 0, mvs = 1, mos/mus/mis unchanged; v0.14 returned `unsupported_number`. Types and decode stay
  lab::v13's; v0.15 extends v0.14 (DOMAIN_V15 §5).
- **Lanes:** machine (lab::v15 step/run/execute) and oracle (lab.v15ops.v1), independently, as v0.14. The decoder
  and assembler have no v0.15 work.
- **HYP kept explicit:** x = 0 of the Inf register (HV-h1x), mvs for the sign orders after the first, mf_mul_sub and
  mf_mul_addsub, and the rounding boundary.
- **Integration (same day):** merged machine bfa3535, oracle 2285c68, 988cf84 and 18e0312.
  - Rulings R15-1..R15-4 (machine lane questions), R15-5 (the pc + 1 < 2²⁴ step bound, a machine-lane rule since
    v0.4 that DOMAIN_V6/V7 refer to, written out after integration.v15.ops found three disagreeing programs at
    0xFFFFFF) and O15-2 (the bound's waiver needs a branch known to be taken). The v13 and v14 oracle pins are
    unchanged; no earlier output depends on R15-5.
  - `integration.v15.ops`: lab::v15 equals the oracle on all 4012 rows and 779 programs; 24 unencodable, the same
    set as v0.13.
  - The T3 round 3, 4 and 5 records replay on lab::v15 with no difference; every recorded written overflowing
    product (t3_mffl, t4_mvw, t5_mvw, t5_mvx) is predicted, values, multiplier flags and MVS.

**D-047 · 2026-12-30 · sharc-kc IR-SUBSET-V11: what the VCV-on-SCOPE musical logic needs (owner).**
- Owner instruction: "yes, push and start the VCV compiler work". Input: a request from the VCV-on-SCOPE developer
  (read at de7c8ee; treated as a requirements note, none of its code or files enter this repository).
- **Scope (llvm lane only, no contract change):**
  1. a compare is a value: icmp (and the in-domain fcmp predicates) with several uses, joined by and/or/xor, zext/sext
     of i1, select and branch on any i1 value;
  2. `nsw`/`nuw` on add/sub accepted (poison = outside the kernel input domain; the emitted add wraps); unsigned
     icmp of two values and `llvm.umin`/`llvm.umax` by the sign-bias (xor 0x80000000) method;
  3. not now: more than 16 live values (spilling to private words), until a kernel needs it.
- **Proof kernels:** original, written by the lane from the request's description: a gate with hysteresis (on at one
  threshold, off below another, state kept), then a clock counter (clock, reset, run, divide by N).
- Every instruction needed is a contract form since v0.10; contract v0.15 is the current machine.
- Open, not in this scope: the input-pad limit per module (to be read from the catalogue tables, then a kit row).
- **Integration (same day):** merged llvm a58a86d. No contract form was needed beyond v0.8. Ruling Q11-1: the four
  V11 `--module` texts stay in `experimental/llvm-sharc/expected/module_v11/` until a kernel is packaged for a kit
  (moving them to expected/module/ needs modules.tsv rows and a g21k reloc fixture regeneration). Kernels
  (syncCycles from the cycle model): gate_hyst 20, gate_hyst_f 25, gate_edge 33, clock_div 79. The i32 kernels
  accept every 32-bit word at every input; gate_hyst_f needs finite normal or +0 floats. Gate 630/630.
- **Noted for the machine lane:** `machine/execute_v1{1..4}.cpp` (`mask40`) fail under Clang 18 with
  `-Werror,-Wunused-const-variable` (GCC 13, the gate compiler, is clean).

**D-048 · 2026-12-30 · sharc-kc IR-SUBSET-V12 and the sync-output capacity check.**
- Owner instruction: "yes, start the compiler work and the sync-output check".
- llvm lane (IR-SUBSET-V12): (1) loads through a select/phi of slot-argument pointers, lowered as loads of every
  candidate and a select of the values (stores through a chosen pointer stay rejected); (2) constant stores;
  (3) i32 mul by a constant as a shift/add sequence, exact mod 2^32, with no integer-multiply contract form (stop
  if no exact shift form exists in the contract). Existing expected/ outputs must not change.
- module lane: resolve the conflict between the loader model (12 sync outputs per DSP 0-4) and the catalogue
  (73 of 1098 modules have more than 12 sync-flagged outputs, OBS-cat aggregate), in module/SYNC-SLOTS.md.
- **Sync outputs (module 87df506, DOC-3P fork-739a2a6):** the driver gives a sync-block slot only to an output read on another DSP or by
  the PC (pulsar_modules.py `_map_syncout` :515, `alloc_sync_output` :734, `share_sync_output` :824). Unshared outputs keep their seg_mod
  word. Capacity 12 shared outputs per DSP 0-4 (all modules together), 236 on DSP 5; the fork refuses a 13th. The catalogue `sync` flag is
  the audio-rate pad type, so there is no conflict. `link_image --shared-outputs` (default `all`, unchanged images) models it. Open:
  integration callers (`v11run.py`, `mock_pulsard.py`, `g4_exec.py`) still pass the default; the card test plan in SYNC-SLOTS.md is not run.
- **Compiler (llvm 25a77ce):** IR-SUBSET-V12, no new contract form (v0.8 forms, v0.9 DAG moves, v0.10 `LSHIFT Rx BY n`). Loads through
  a select/phi tree of up to 8 slot pointers (all candidates loaded, then a value select); constant stores (i32, in-domain f32); i32
  `mul` by a constant as a NAF Horner chain, at most 32 words, exact mod 2^32 (linear-map argument, 3.15M digit strings and 226 constants
  tested). Kernels chooser 51, step_seq 75, mul_const 54 syncCycles. Existing expected/ unchanged. Q11-1 extends to expected/module_v12/.
- **Integration callers keep `--shared-outputs all`:** the kits read every output from the PC, which is the driver's shared case.
- **Note (D-052, 2026-12-31):** the round 7 driver pin f13e583 gives 28 cross-DSP sync slots on DSPs 0-4 and 156 on
  DSP 5 (blocks 0x40 apart; module 66c69b2, module/SYNC-SLOTS.md "Pin f13e583"). The 12 / 236 above are the
  739a2a6 model, kept for the kits of rounds up to 6 (`link_image.py --driver 739a2a6`).

**D-049 · 2026-12-30 · T3 round 6 kit: gate_hyst (first sharc-kc module, judged), SSFR edges, BTST flags.**
- Owner instruction: "go ahead with the round 6 kit with gate_hyst". Scope (coordinator): gate_hyst, the SSFR
  probes for the VCV request (DOMAIN_V2 step 3 (a)/(b)/(c)), and, added by the coordinator, BTST with ASTAT
  readouts for `x & (1 << n) ? a : b`. t3_fix stays the control. Not in this round: HV-cb7 (changes the OS's I7)
  and the SYNC-SLOTS.md cross-DSP plan (needs a second DSP; the kit's operator authority is DSP 3).
- **Stateful judged rows (new, build_kit.seq_rows):** a module marked `stateful` in modules.txt keeps its private
  words across its rows, which run in file order. The builder runs every mix of old and new pad values (the kit sets
  pads one at a time while the DSP runs) from every state, on lab::v11 at MODE1 0x000014FC and on lab::v10, and
  requires both to equal the kernel formula (integration/studio_kit/t3r6_model.py). A row is kept only if every
  order of pad changes ends in one state. Mutations checked: a wrong formula (`>` for `>=`) and an order-dependent
  hold row both stop the build. mock_pulsard now keeps a module's memory and runs it on every `set`.
- **gate_hyst:** 25 judged rows (holds both ways, in = on / in = off, negative and extreme words, on < off,
  re-close); syncCycles 20 checked at load. i32 only, so RND32 = 0 on the card is irrelevant.
- **SSFR:** t6_ssfr (`--probe-ext`: STKY, ASTAT, STKY, R; recorded) and t6_ssfrv (contract forms; 8 in-domain rows
  judged against lab::v11 and the DOMAIN_V2 step 4 model, 14 recorded). Rows: controls, (c) at 0.375/0.75 LSB of
  both signs and small-CV products, (b) ±2.5/±3.5 LSB (tie rule), (b)∩(c) ±0.5 LSB, 0x80000000 × 0x80000001
  (D-014, UM vs TR MV width), (a). The builder checks every region label and that no pad mix before the first (c)
  row leaves the domain (MUS attribution). Sources: UM pp. 2-28, 2-30/2-31, 2-35/2-37 (Tables 2-10, 2-11), TR
  p. B-54.
- **BTST:** t6_btst (`--probe-ext`, recorded): ASTAT after `BTST R0 BY R1` and `BTST R0 BY n` for n = 0, 1, 15, 30,
  31, 32, 63, 127; x = 0, 0xFFFFFFFF, 0x80000000, 1, 0x9E3779B9; p sweep incl. 32/63/127; p = −1, −128 recorded
  as HV-bitneg. `IF SZ` / `IF NOT SZ` are not probed: lab-asm refuses them (DOMAIN_V10), no encoding invented. Only
  existing P1 forms (ASTAT, STKY stores), so no new g21k cross-check is needed.
- Safety: reset DSP 3 before and after the run (MOS from row (a)). Rehearsal
  `integration.studio_kit.t3r6.rehearsal`: 35/35 judged rows equal, 53 recorded. Release only after the
  independent review.

**D-050 · 2026-12-30 · sharc-kc register spilling (IR-SUBSET-V13).**
- Owner instruction: "yes go ahead" (spilling first, as the VCV-on-SCOPE developer's main blocker).
- Spill slots are module private words with existing contract forms; kernels that fit today stay byte-identical.
  Proof kernels: 16-stage shift register in one pass, arpeggiator, chord sequencer, a float/int stress kernel.
- Owner note (same day): kits may use DSP 3 and DSP 4 when a test needs them. The cross-DSP sync-slot plan
  (module/SYNC-SLOTS.md) is planned as round 7; vos8 driver capacities reported by the developer (28 Pulsar II,
  18/30 SCOPE SP) are third-party OBS until we have the source or our own run.
- **Review fixes (independent review at 61e98d6, no blocking findings):** S1 the MUS gate is read from
  `ctl_rnd_dn` (s_in/s_out clear before (c)) and `c_neg_to0` s_out (rows are read after thousands of samples of
  their own product); S2 BTST sv = (p > 31), ss = 0 (DOMAIN_V10 §4); S3 CTest `integration.studio_kit.t3r6.guards`
  runs the builder on mutated rows/model copies (test-only overrides; such a build never writes a kit): an
  order-dependent hold row, `>` for `>=`, a (c) row labelled `in`, a first (c) row changing both pads, and the old
  hold_hi value, each stops the build; S4 hold_hi `in` = 356, and seq_rows now also runs the formula over
  half-written pad words (any byte old or new), which the old value 300 failed; S5 reset steps and a T3 duration
  estimate in the README; N1 ctl_cv is 1.00003 LSB; N2 one 2-sample step per pad mix is exact only for idempotent
  single-word kernels (t3r6_model.IDEMPOTENT; others are refused).

**D-051 · 2026-12-30 · Contract v0.16: SSFR ties and near-zero products, the SZ conditions.**
- Owner instruction: "yes, start v0.16 and push main after the gate and scan".
- Evidence: T3 round 6 (HARDWARE-VALIDATION.md). include/lab/DOMAIN_V16.md, contract_v16.hpp, tests/contract_v16.cpp.
- S1: mul_ssfr regions (b) and (c) lifted; ties round half to even (OBS ±0.5/±2.5/±3.5); mu = 0, sticky unchanged
  (OBS). (a) stays excluded. C1: Cond::sz (COND 8) / not_sz (COND 24), UM Table 3-4, everywhere eq..gt are
  accepted except DO UNTIL. F1: sz known only after btst (OBS 151/151); other sz writers leave it unknown.
- Lanes: decoder (lab::v16::decode), assembler (IF SZ / IF NOT SZ), g21k (asm21k cross-check of the words),
  machine (lab::v16), oracle (lab.v16ops.v1). Then sharc-kc BTST lowering.
- **Integration (D-051, same day):** integration/v16probe.cpp (lab::v16 with the real lab_decoder; pmi: through
  encode(lab::v16::Instruction); new `wordchk`). integration.v16.ops: lab.v16ops.v1 (pin 9269029f…) 3265 rows,
  1748 programs run, 26 unencodable (the 24 of v15 plus the 2 DO UNTIL SZ programs), and all 95 corpus words: decode
  result and Instruction equal the oracle's, and re-encoding gives the word back (80 ok, 15 refused). With the g21k
  fixture (asm21k = lab-asm, 26/26) this is the three-way encoding check DOMAIN_V16 §2 asks for.
  Records replayed on lab::v16 (`t3r3_compare.py --contract 16`): t3r3 1130 flags equal + 119 sz unknown by F1
  (v15: 1249), t3r4 717 + 87 (v15: 804), t3r5 67, and the new round t3r6 (t6_ssfr, t6_ssfrv, t6_btst) 543 flags and
  42 values equal, both I7 halves agreeing on every compared flag; only (a) −1 × −1 does not run (expected).
  t3r6_facts.py asserts the HARDWARE-VALIDATION round 6 facts (mutation-checked); observed/t3r6-20261230-205816.tsv.

**D-052 · 2026-12-31 · T3 round 7 kit (DRAFT): BTST + IF SZ on the card, DSP 3 → DSP 4 sync slot.**
- Owner instruction: "yes, push main and continue" (after IR-SUBSET-V14); DSP 3 and DSP 4 authority (2026-12-30).
  Draft only: built outside build-studio-kit/kit, not released until an independent review passes.
- T3 step (DSP 3): sharc-kc `--contract 16` modules bitgate (13 rows) and trigmask (8), judged on steady-state
  outputs: lab::v16 at MODE1 0x000014FC from 65 start states (image + 64 random private states, three 2-sample
  steps) must give one outcome, equal halves, and equal t3r7_model.steady (written from the C sources). t7_sz
  (hand-written; BTST R0 BY R1, IF SZ / IF NOT SZ, BTST BY 31 / BY 0): 12 rows with counts 0..31 judged, 7 with
  counts 32, 63, 127, 128, −1, −128 and a 32 on another x recorded (R16-1 predicts sz = 1; written into the source).
  t3_fix control, 2 rows. 35 judged, 7 recorded. lab::v16 runs with sz unknown at entry (UNK bit 20), so a module
  reading SZ before its BTST stops the build.
- xdsp step (DSP 3 and DSP 4, phrase "sharc-lab-verification01 DSP3 DSP4"): t7_cnt (sample counter + constant pad)
  on DSP 3, t7_rd (copies 2 inputs) on DSP 4, wired 0→0, 1→1, then t7_rd's outputs and the counter to trace. Judged:
  counter +1 per traced sample, the constant 0x5A0F3C96 in every sample and by peek in both halves of the DSP 3 slot
  and DSP 4 output, one constant lag 0..16 (the latency; not predicted, HYP-X1 1–2 samples from the fork's notes).
  Recorded: local words, slot addresses and the 64 words of DSP 3's sync block (0xC140 at f13e583).
- Kit rules: recorded rows of ASTAT outputs (modules.txt `astat=`) exclude 0x0D00000D from "halves agree" (round 6
  defect); preflight prints the installed driver tools commit against the pin (round 6: 57f785d vs 739a2a6), and
  DSP 4's state when the kit has an xdsp plan.
- Tests: `integration.studio_kit.t3r7.rehearsal` (mock: lab::v16, sz unknown at entry, cross-DSP transfer once per
  sample, lag 2) and `integration.studio_kit.t3r7.guards` (halves mask, driver line, 7 trace-rule cases, and 6
  builder mutations: formula, sz rule, mask bit, a count-32 row judged, SZ read before BTST, SZ swapped in bitgate).
- Set tear (same day; third-party report from the VCV developer: up to driver 57f785d `set` writes the two halves
  of a sync input in two messages, seen as new, old, new; reported fixed at f13e583, simulation only; the pin
  739a2a6's set_in_pad issues two writes too, DOC-3P): no judged row depends on how a set arrives (steady-state rows
  only; xdsp sets its constant before wiring). New recorded probe t7_tear (DSP 3, after the rows): 32 sets, the
  module's own change counter, excess = changes − 32 (0 whole, 2 per torn set). Preflight names the known issue for
  57f785d and 739a2a6. Mock MOCK_TEAR=1 tears every set; the guards rehearse with it: all 35 judged rows still
  equal, excess 64. Later the same day the VCV developer reported f13e583 on their Pulsar II: 64 changes, none
  doubled (third party). Preflight warns only for 57f785d and 739a2a6, and t7_tear stays recorded so it shows the
  fix.
- **Driver pin f13e583 (owner decision, same day; replaces 739a2a6).** build_kit FORK_COMMIT, g4p.sh and
  build_studio_kit.sh defaults (studio/fork-f13e583), CMake cache comment. From the pin's text (DOC-3P, checked by
  t3r7.guards): one "both" op per sync pad set (tools/pulsar_modules.py:900, :902) sent at once by Board.set_both
  (tools/pulsar_loader.py:507), so the tear is gone at the pin; sync blocks 0x40 apart on a Pulsar II
  (tools/pulsar_boards.py:30; block COMM_BASE + span·d, pulsar_modules.py:47, :405; slot base − 4 + 2·count,
  :743), so DSP 3's first slots are 0xC144/0xC146 (round 6 saw 0xC144 on 57f785d). The kit reads the span from the
  installed tools; t0 passes sync_span to PlutoDsp when the tools take it (pulsar_modules.py:388). The daemon
  protocol the kit uses is unchanged (peek pulsard.py:1523, max 64 words :1546, an output read in its slot :1545;
  trace :712). README_T3R7 asks the owner to install f13e583 with install.sh (DKMS) and reboot before the run.
  (Corrected by the review below: the kernel module did not change between 57f785d and f13e583.) Earlier rounds' rehearsals pass with the
  f13e583 checkout (t2, t3, t3r6, t3r7 run offline).
- **Module re-pin merged (module 66c69b2):** at f13e583 28 cross-DSP slots on DSPs 0-4 and 156 on DSP 5,
  DSP 3's first slot 0xC144; `link_image.py --driver f13e583|739a2a6` (default f13e583). The kits up to round 6
  and T2/T2b rebuild as recorded: build_kit FORK_COMMIT 739a2a6 for them (f13e583 for t3r7), their rehearsals and
  guards take `LAB_SNDPULSAR_FORK_DIR_OLD` (739a2a6 checkout), and v11run / mock_pulsard pass `--driver` per round
  (v11run default 739a2a6 for the record replays). g4p.sh exports LAB_SNDPULSAR_FORK_DIR_OLD and requires the 11
  new module tests; build_studio_kit.sh picks the pin per round and builds `--t3r7` as a draft into
  build-studio-kit-draft/.
- **Independent review of d8e559b, fixes (same day).**
  - B1, running driver: preflight, t3 and xdsp check the running pulsard, not only `--tools`. Read only through
    /proc: exactly one process with an argument ending in pulsard.py (a relative path resolved by /proc/PID/cwd);
    every pinned file in its directory has the f13e583 hash (round 7 pins pulsar_loader.py and pulsar_delay.py
    too); the fix is present by feature (`"both" if pad.sync`, `def set_both`); the process started (stat field
    22 + btime) after the newest pinned file's mtime. Any failure: preflight FAIL, t3 and xdsp refuse.
    expected.json `driver_check: "running"` (t3r7 only; earlier kits rebuild as recorded). The commit-prefix line
    stays as information. Guards: 12 cases on fake /proc and tools trees. The rehearsal uses a fake /proc
    (SHARC_KIT_PROC), honoured only against the mock daemon.
  - S1, slot reuse: pulsard hands freed slots out again, FIFO (pulsard.py:325-351, :393-399), so after t3 xdsp
    may get e.g. 0xC14C/0xC14E. Judged now: distinct even slots inside the DSP's block [base + 4, base + 4 + 2·28);
    the fresh-block addresses 0xC144/0xC146 are recorded next to them.
  - S2: t0 dry-links each module on the OS image of its own DSP (t7_rd: puls2os4.21k, DSP 4, which also holds the
    Sync Plate); the rehearsal writes a DSP 4 stub.
  - S3, latency: the forward lag is trace-relative (HYP: both DSPs captured in the same phase). New round trip in
    one timebase: t7_rd out0 is wired back to t7_cnt input1 (DSP 4 → DSP 3), t7_cnt out2 copies it, and trace
    channel 3 takes it; counter − out2 must be one lag in 0..32. Two lags that alternate by sample parity are a
    recorded timing finding (with histogram), not a failure. t7_rd's outputs must sit in DSP 4's block
    [0xC184, 0xC1BC). Mock: forward 2, round trip 4.
  - S4, README install: the kernel did not change 57f785d → f13e583 (only pulsar_loader.py, pulsar_modules.py,
    CHANGES.md and a test; VERSION 0.6.1); a clean `git status` first; install.sh may apt-get and rebuilds DKMS;
    reboot (also resets the DSPs; a pulsard restart would load the tools); pulsard restores the last rack, so DSP 3
    and DSP 4 must be emptied; rollback `git checkout 57f785d && sudo ./install.sh`, reboot.
  - NITs: "count starts at 3 for a block that has not grown"; 64 words; README says trigmask's out and hit are 0 in
    the steady state; xdsp prints its success line only if the peeks and DSP 4 slots pass too; the confirmation
    and /proc rehearsal hooks only against the mock (board "mock"); `git --no-optional-locks` in preflight; excess
    "even, at least 2 per torn set"; `rehearse.py --corrupt` handles t3 kits, new CTest
    `integration.studio_kit.t3r7.rehearsal.negative` (all 4 modules with judged rows fail t3; xdsp fails on the
    constant peeks without its success line), required by g4p.sh.
- **Follow-up review of c50a6f7 (no blocking, no should-fix; owner: fix the NITs before release).** A pulsard
  counts only if argv[0] is python3 / python3.N and a later argument ends in /pulsard.py (an editor or pager on the
  file is ignored; two real ones still fail). The socket-ownership check (/proc/net/unix and fd links) was skipped:
  the socket path differs per board (pulsard.py:191-192) and the interpreter rule already removes the decoys. The
  start rule allows 2 s (btime is whole seconds) and its failure prints the process start and the newest pinned
  mtime. Guards: decoys ignored, two real fail, 1 s early passes, 3 s early fails, message has both times. README:
  the fork's CHANGES.md at f13e583 still says "Not yet on a card" for the fix (t7_tear is the lab's own check);
  `restore` (load_project) touches every DSP; `dkms status` is information only (0.6.1 for both drivers).
- **Studio preflight of the released kit (187ed907) failed: "2 pulsard processes ([924, 931])" (same day).**
  STUDIOPC runs one pulsard per card by design (/run/pulsard.sock for the Pulsar II, /run/pulsard-scope.sock for
  the SCOPE SP; naming pulsard.py:189-193). Fix (suggested by the VCV developer, third party; checked here):
  driver_check takes the PID behind the kit's own SOCK via SO_PEERCRED (connect, getsockopt, close without a
  request; harmless for pulsard: one thread per connection, pulsard.py:2064-2065, `for line in self.rfile` ends at
  EOF, :1982, replies only after a request line, :2060-2061), requires that PID to be a python3 pulsard.py
  process, and runs the hash, feature and start-time checks on it only; other pulsards are listed with PID and
  script. Connect refused, no SO_PEERCRED, or a peer that is not a pulsard: FAIL "driver not verified: <reason>".
  "is not the kit pin" only when files were compared and differ. The rehearsal goes through the same path: the
  socket peer is the mock process, whose fake /proc entry (mock only) claims pulsard.py from the fork checkout,
  plus a second listed pulsard. Guards: two pulsards with the right peer PASS, the peer is the scope pulsard with
  a wrong hash FAIL, the peer is not a pulsard FAIL (pulsarctl, editor, no /proc entry), connect refused FAIL,
  a real listener gives this process's PID, and the follow-up wording.
- **Focused review of fef4f8b (no blocking; one should-fix, same day).** The kit now checks which card it talks to:
  preflight prints board and socket, and preflight, t3 and xdsp require status board "pulsar2" (pulsard.py:441,
  BoardType.name, pulsar_boards.py:30), or "mock" only in a rehearsal, refusing before the confirmation phrase
  (a PULSARD_SOCKET at /run/pulsard-scope.sock would otherwise reach the SCOPE SP's DSP 3 and DSP 4). NITs: the
  rehearsal's second fake pulsard has the lower PID and tools without set_both, so a first-pulsard regression fails
  the rehearsal (checked by mutation); the success line prints the checked process's PID; a missing pinned file is
  "pinned file missing: <name>" (driver not verified), not "is not the kit pin". Guards: board pulsar2 PASS, scope
  FAIL, mock outside a rehearsal FAIL.

## D-053: contract v0.17, per-module RND32 (owner, 2026-12-31)

**Decision.** The owner chose option A: each module that does float arithmetic sets RND32 for its own body and
restores MODE1 before it exits. It is tested on the card in round 8.

**Why.** sharc-kc assumes K-1 (RND32 = 1), and the host C reference and VCV Rack round the same way. The Pulsar II
OS runs sync modules with MODE1 0x000014FC, which has RND32 = 0. The evidence:
- finding R1 (T2, TEST against OBS);
- the T2b read-back (OBS).

The IR-SUBSET-V15 emulator tests showed 1-ulp float differences under that MODE1 (TEST). Two options were not
chosen:
- B: compile to RND32 = 0, which would be bit-exact with the card but not with the host;
- C: document the difference.

**Contract v0.17** (include/lab/contract_v17.hpp, DOMAIN_V17.md):
- **New forms:** `MODE1 = DM(<addr32>)` (Type 14 load, UREG 0x7B), `BIT SET MODE1 <mask>` and
  `BIT CLR MODE1 <mask>` (Type 18).
- **Domain:** a MODE1 write may change only RND32. The mask must be exactly 0x00010000, and a loaded word may
  differ from the current MODE1 only in RND32.
- **Effect latency:** MODE1's effect latency is 1 (UM Table 3-3, p. 3-9). The instruction after a MODE1 write is
  settling and must be a settling-safe form; otherwise the result is unsupported_state.
- **Refused:** the new forms in delay slots and as the last instruction of a DO loop.

**Lanes:**
- decoder, assembler (`lab-asm --contract 17`), g21k (asm21k words for the three forms), machine and oracle
  (lab.v17ops.v1);
- then sharc-kc: a prologue and epilogue for float kernels, with a save word in module-private memory;
- then the module writer, if the save word needs a declared area;
- then integration;
- then the round 8 kit.

**Open (HV, round 8):**
- HV-rnd32-switch: float results equal the host;
- HV-rnd32-restore: MODE1 is back to 0x14FC for the next module;
- HV-rnd32-nest: nested interrupts during the body (HYP).

**VCV developer requests (third party, 2026-12-31), recorded for planning.** Nothing is blocking them. In their
order:
1. Control-rate inputs and outputs. MIDI Clock and the other MIDI modules need them; MIDI Clock takes 614 cycles
   today.
2. Table lookup with a computed position. This needs initialised constant data in the module writer, beyond
   V15's switch-back.
3. A numbered release for their build pipeline. The owner decided (2026-12-31): tag `v0.1.0` on main after round 8
   confirms the RND32 switch on the card.

**Quantizer files (owner, 2026-12-31).** Accept the VCV developer's quantizer.c, .abi, .dsp and own_check.py into the
record:
- They are kept outside the public repository, under sharc-lab-external/vcv/, as untrusted third-party data
  unpacked into a new directory.
- The record holds their sha256 and the check results only.
- They go into the public repository only if their author grants a licence compatible with REUSE.toml.
- own_check.py is read, not run; any check of ours is run with python3 -I on a copy.

## D-054: async_in phase 1, round 9, host tables, graph study (owner, 2026-12-31 and 2027-01-01)

- **async_in phase 1** (owner: "start async_in after RND32").
  - sharc-kc IR-SUBSET-V17: one Type 14 `DM(input<i>)` load per sample, never I7.
  - Writer, reader and loader model, with pad types 0x0001, 0x0002 and 0x000E.
  - async_out is phase 2 and not scheduled; the VCV developer does not need it now.
- **Round 9 (owner: "start round 9")** runs on DSP 3 only.
  - C1: a host-written async word never tears.
  - C3: midiclk on host-set MIDI words; no message lost at the rates tried.
  - C2 is narrowed to C1, because there is no original async source module yet.
  - C4, the cross-DSP async wire, is excluded until the owner explicitly permits it.
- **Host-written tables** follow the VCV developer's proposal (2027-01-01).
  - A param_array stays in `_priv`, and the writer emits a defined C_EXT symbol `<instance>.<slot>` at its first word.
  - N is in the facts JSON.
  - The daemon command, its bounds check and the rewrite after reload are on their side.
  - The naming scheme is chosen to stay unique under later module fusion.
- **Graph compilation** (owner: "consider longer term goals like graph compilation/optimization").
  - A study lane, lab/graph: graph/GRAPH-SEMANTICS.md (proposal) and a per-module overhead table from the flow model.
  - No fusion code until the semantics are agreed.
  - The VCV developer has been asked for their view.

## D-055: cycle measurement on the card, M1 and M2 (owner, 2027-01-01)

Owner: "yes, add the M1 peek to round 9, 2: yes allow m2".

- **M1 (round 9): read only.**
  - What: peek DM 0xC40D (`_tcount`, per the fork's OS notes: timer 0 runs freely and is zeroed at each sample
    interrupt; `ret_sync` keeps minus the longest chain time). DSP 3 only, through the daemon's existing peek
    command; nothing is written.
  - When: recorded at baseline (DSP 3 empty) and with each kit module loaded.
  - Judging: not judged. It is a record for the graph lane's measurement study (graph/GRAPH-SEMANTICS.md,
    FUSION-V0.md). The UM calls the timer register the OS writes read-only, so the meaning stays HYP until
    the values are plausible.
- **M2 (a later round, not round 9): allowed.**
  - What: write one OS statistics word on DSP 3 (clear `_tcount`), then re-read it, to measure real module
    costs and settle HYP-C5 (BIT SET is 1 cycle).
  - Conditions:
    - it needs its own kit, with an independent review and the usual "Ready to run" signal;
    - DSP 3 only, reset before and after;
    - only the one word named in the kit;
    - only differences between runs are interpreted, since the value includes OS entry and bus-token wait.
- **Missed-sample measurement** (the wclk comparison at DM 0xC400 under overload) is not covered by this decision.
  It still needs the owner's explicit OK.
- **Round 10 combines the two** (owner, 2027-01-01: "combine output-pairs and M2 in round 10").
  - The module/OUTPUT-PAIRS.md §6 card check (DSP 3: a lab reader loaded before a 3-output lab writer, with the
    default layout, `--output-pairs`, and reader-after as a control).
  - M2 as above.
  - `--output-pairs` reaches main and the VCV developer only after round 10 has passed on the card.
- **M2 moves to round 11, on a new driver pin** (owner, 2027-01-01: "round 10 first, then M2 as round 11").
  - The pinned f13e583 daemon has no one-word DM write (pulsard.py:1992-2052), so the round 10 kit writes no DSP
    address.
  - The VCV developer is adding `poke dsp=N addr=0xC40D value=0`, refusing any other address or value, about a
    dozen lines in tools/pulsard.py plus tests/test_poke.py.
  - They will send the commit hash once their tests pass, and keep f13e583 on the studio PC until the lab says
    round 10 is done.
  - Round 11 needs the pin moved to that commit (diff review as in round 7). The kit sends no poke except
    `dsp=3 addr=0xC40D value=0`.
  - Their notes on measuring:
    - clear after loading, then wait, then read;
    - a lost clear is possible, so clear again if the old mark remains;
    - success shows as movement towards 0;
    - the word covers the whole chain, so take the difference from an empty DSP;
    - timer steps per header cycle are unverified and need calibration with a known-count module.
- **Round 11 pin: 53ea7cdb** (fork origin/integration, "Merge feature/clear-high-water"; VCV developer, 2027-01-02).
  - Reviewed against f13e583: only tools/pulsard.py (+15 lines), tests/test_poke.py (new) and CHANGES.md change.
    The other 7 pinned tool files are identical.
  - `Graph.poke` runs under the board lock. It refuses any address other than 0xC40D and any value other than 0,
    then sends one `Board.set_value` message (pulsar_loader.py, the same message `set` uses for one half).
  - It is not in MUTATING, which only means "autosave the project", so that is correct. `status` offers
    `"poke": [0xC40D]`.
  - The daemon accepts every DSP of the card, because the VCV developer wants to measure the others too. The lab
    kit does not need a daemon-side limit: its own request guard refuses, before sending, any poke other than
    `dsp=3 addr=0xC40D value=0`, and a kit test covers that. Measurements on the other DSPs are runs by the VCV
    developer or the owner, outside this decision.
  - Minor: `int()` in the handler accepts JSON true/false and floats. This is harmless here, because the address
    and value are fixed. It is not yet on a card (simulated only). DOC-3P for the code, HYP for the effect on the
    card until round 11.
