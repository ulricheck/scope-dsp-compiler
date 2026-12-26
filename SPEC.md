# VCV on SCOPE | Offline SHARC development on Ubuntu 24.04

Specification v1.0 · 26 December 2026 · contracts v0.1

## Decision and scope

Start with one coordinator and three concurrent workers. Use the server to understand a specific module mismatch, develop independent mathematical models and test a small processor model. Keep the existing Rack integration and live card host independent. The long-term goal is familiar controls with production audio, CV and musical event processing on the cards. Host-side numerical work here is for offline verification only.

There are two distinct routes to useful results.

1. For a module with the wrong response, compare measured behavior to the intended Rack algorithm. Test scaling, signal versus event rate, latency, reset and saturation before considering replacement. A mapping or a graph of existing atoms may suffice.
2. For a genuinely missing primitive, investigate a native kernel. A disassembler translates instructions. A lifter expresses register operations as data flow. Neither recovers original names or source code. An assembler alone cannot establish compatibility with the SCOPE loader.

**First deliverable** is a documented, independently tested scalar gain experiment plus a measurement plan for the first actual mismatch. It does not require opening a vendor binary. Success does not establish that LINVOL uses that instruction, that a particular board uses this exact processor, or that custom modules can load. If the behavior problem is resolved sooner, prioritize that result over extending the emulator.

## Evidence and inputs

Mark claims as DOC (manual revision, page, figure and file hash), OBS (dated export or captured trace and hash), TEST (commit, command, environment and seed), or HYP (assumption and falsifying experiment). Keep discrepant sources visible. Never validate the decoder exclusively against its own encoder.

The 24 December STUDIOPC exports supplied in the private ZIP show 1,098 catalog entries, 17,974 pads, 35 devices, six DSPs in the reported runtime and 48 kHz. The 39-row Rack mapping is a planning input. The Linux driver bound both PCI functions. Treat 04:01.0 Pulsar2 as the initial measurement candidate. Neither usable dual-card scheduling nor ADAT or Sync Plate lock follows from enumeration. Recheck live identity before any later trial. Driver 0.6.1 is the historical reference only.

Target ADSP-21065L as a working hypothesis. Check chip markings or reliable board documentation separately for each board. Use the ADSP-21065L Technical Reference, including appendices A–C as applicable, and User's Manual. Match the supplied manuals.sha256. Record mode assumptions and distinguish 32-bit test storage from wider internal precision. VisualDSP++ manuals may help with syntax and object conventions. No paid tool is a baseline dependency.

Research starting points

- https://github.com/faghy/SONIC_CORE_SCOPE_PCI_x64-Linux-driver and https://pulsar.faghy.it/ for driver boundaries. Pin the version relevant to the installed daemon.
- https://github.com/VCVRack/Fundamental for desired behavior. Pin a commit, module, parameters and sample rate. Check reuse terms before incorporating code or assets.
- https://github.com/mamedev/mame/tree/master/src/devices/cpu/sharc for comparative study. Check model coverage and licence before reuse. Support for 21060/21062 alone is insufficient evidence for 21065L behavior. Evaluate existing tools on original fixtures before committing to a new full disassembler.

Do not upload private artifacts to external model providers without authorization. Worktrees isolate edits only. Use separate accounts or containers with scoped mounts if confidentiality boundaries are needed. Keep vendor files, recordings, credentials and raw exports outside tracked paths. Use only material authorized for this analysis. Stop at protected content and continue with original examples and permitted observations.

## Server scheduling and ownership

Ubuntu 24.04, C++20, CMake 3.22+, Python 3.10+, Git and a local filesystem. README.md provides install and launch commands. START.md supplies prompts. No audio service, PCI access, GPU or privileged worker required. Remote inference may be quota-bound. Local model memory is additional to the build budget.

Before launch record nproc, free -h, df -h ., ulimit -a and, when available, cgroup v2 cpu.max and memory.max for the session. Use the smaller of visible CPUs and sustained CPU quota, rounding down to at least one. Reserve capacity for the coordinator and other workloads. Start with LAB_JOBS=2 per worker if eight CPUs and sufficient available RAM are present. Otherwise use one job and queue workers as needed. Limit simultaneous build jobs to available capacity, including coordinator tests. Measure peak resident memory during the first build and keep at least 25% memory headroom. Reduce concurrency on swapping, throttling or provider rate limits. These are starting heuristics.

|Owner|Branch and writable paths|G1 output|
|---|---|---|
|Coordinator|main, root files, integration/ and status|Reproducible baseline, cross-tests, mismatch brief|
|Decoder|lab/decoder, decoder/|Validated scalar word to logical instruction|
|Machine|lab/machine, machine/|Logical instruction to next register state|
|Oracle|lab/oracle, oracle/|Independent exact vectors and measurement protocol|

One writer per path. Use the same frozen base. Each worker adds a local CMakeLists.txt, tests and HANDOFF.md. Only the coordinator changes shared headers or schemas, after reproducing a conflict. For a breaking change issue a new contract version and explicitly realign branches. Report by commit, never by copying uncommitted source. Integrate small reviewed commits on a temporary branch before advancing main. No automatic push or deployment.

## Frozen interfaces and acceptance

**G0 — environment.** Verify archive hashes, run scripts/check.py --reference reference and bash scripts/test.sh on the server. Confirm the two baseline tests pass and Git tracks no private reference files. Record versions and base SHA. Each worker builds independently without reference/. Only G0 code ships in this kit.

**G1 — independent work.** include/lab/contract.hpp is authoritative. lab_contract is an interface target. All new C++ targets link to it. No external build downloads. Add CTest cases discoverable from the root. Tests must fail in Release on mismatches even with assertions disabled.

- Decoder provides lab_decoder and lab::decode. Input is a normalized unsigned 48-bit word held in uint64_t. Upper bits set means bad_word. Unsupported forms yield unsupported. Errors carry no instruction. Support only documented unconditional standalone scalar floating multiply with no additional effects required by the test. Record status effects excluded from the projection. If unavailable, block G2 and document the nearest valid alternative. No guessed opcodes.
- decoder/cases.tsv uses literal tabs, UTF-8, LF and header word, status, dst, lhs, rhs in that order. Word is 12 lowercase hex digits, or 16 for overflow tests. Status is ok, unsupported or bad_word. Success rows use decimal register indices for mul_f32. Error rows use three hyphens, one per field. Provide at least two independently derived positive words with distinct inputs and destination and three negative cases. Document field derivations separately.
- Machine provides lab_machine and lab::execute. Support mul_f32 only in G1. Other logical ops return unsupported. For multiply validate all indices 0–15 before reading, else bad_register. Read both sources before writing. Project only register results. Preserve every register on failure and all except dst on success.
- Restricted domain for both numerical lanes is signed normal binary32 operands whose exact product is representable as a normal binary32, plus positive zero times a positive normal in either order and positive zero squared. Reject all other cases as unsupported_number, including negative zero, nonfinite, subnormal, inexact and out-of-range products. No flags, rounding mode or cycle accuracy claims. This conservative policy is a lab contract, not processor exception behavior.
- Oracle provides python3 oracle/generate.py --seed 21065 --count 1024 on stdout. Emit a single JSON object with schema lab.gain.v1, mode synthetic-f32 and rows as in fixtures/gain.json. Each row has x, gain and expected as eight lowercase hex digits representing binary32 bits. Count denotes generated valid rows excluding the five fixed vectors. Use deterministic integer generation and exact rational math. Keep rejected cases separate in oracle/rejected.json with schema lab.reject.v1 and rows of x, gain, error string. Do not import the machine or decoder.

**G2 — integrated proof.** Coordinator adds a C++ runner linked to both libraries and a Python CTest driver. Pass normalized words and operands via text to the runner. Verify decoded indices against the independent TSV before seeding registers. Run every distinct-register success word over five fixed and 1,024 generated rows. Compare exact output bits and every untouched register. Replay rejected inputs and bad words, test aliasing separately, record first failing word and row. Run Debug and Release in clean trees. Require zero unexplained differences, passing negative tests and independent manual review of at least one encoding. Missing evidence is a blocked gate. Report tested cases and exclusions explicitly.

## Behavioral track and later gates

The coordinator opens one mismatch record per module. Include Rack revision, atom name and pad indices, wiring, raw control values, expected and observed behavior, sample rate, event schedule, tolerance and smallest discriminating stimulus. Start from the actual implementation issue when supplied. Until then use LINVOL as a gain hypothesis. Check ADSR-EG5 output type and index before timing comparisons. For MMF12S distinguish cutoff and resonance update rates. Metadata cannot establish the transfer function.

**G3 — dependency-driven expansion.** Only extend operations needed for an authorized example. Split decoder, interpreter and independent trace tests again. Model status, predicates, loops, delayed branches, program/data memory, address generators and parallel reads before writes where required. Bound execution by steps and address ranges. Reject missing state. A separate worker may lift supported operations into single-assignment expressions with explicit state and sample delays. Compare lifted expressions to interpreter traces and independent measurements. Mark unknown paths. Do not infer complete algorithms from matching a finite trace.

**G4 — original kernel feasibility.** Separately prove instruction assembly, module packaging, relocation, port ABI, initialization, runtime scheduling and loader acceptance using documented or authorized interfaces. Validate independent vectors before round trips. Track instruction, memory and interconnect budgets per DSP and sample rate. Treat catalog cycles as estimates. If the Linux runtime lacks a supported path for custom modules, report that dependency and continue with existing-atom graphs. Do not assume a commercial compiler resolves it.

**G5 — optional hardware validation.** A separate studio operator controls all hardware actions. First measure existing atoms in an isolated muted capture path with monitoring disconnected and a known restore procedure. No automatic server connection. Confirm board, clock, routing, signal scaling and baseline loopback. Exchange files only. Keep original captures immutable. Test gain steps, impulses and bipolar values at conservative levels. Measure latency independently before comparing samples. For event modules vary event offsets and repeat identical trials. Record maximum and RMS error, latency, jitter and clipping. Set acceptance thresholds before collection based on intended Rack behavior and capture precision. Require separate review before testing any new native code.

Exchange one directory per run. Use manifest.json with schema lab.capture.v1, run_id, UTC timestamp, board and DSP identity, driver and daemon versions, rate_hz, clock source, graph hash, atom and pins, parameter units, reset sequence, capture path, sample count, expected latency and tolerance. Include stimulus.f32le and response.f32le as mono little-endian binary32, events.json as ordered sample-indexed changes, graph.json and SHA256SUMS. Hash all data and manifest files, excluding the checksum file itself. Reject invalid lengths, nonfinite values, missing units and out-of-range events. Record any resampling or conversion. Never compare a simulated trace as hardware evidence.

## Completion report

For this assignment stop after G2 or an evidenced blocker. Deliver merged SHA, tests and resource use, supported instruction forms, unknowns, one reproducible mismatch plan and a recommendation on whether further ISA work is justified. Later gates require a new scope decision. Additional agents are useful for independent module investigations once the schemas stabilize. Partition large test batches by deterministic seed range before adding more source editors.
