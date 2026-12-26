# SHARC Lab — Architecture and Resource Update v1.1

## 1. Confirmed development environment

Host: i16se2
OS: Ubuntu 24.04
CPU: 2 × Intel Xeon Silver 4216
Physical cores: 32
Hardware threads: 64
NUMA nodes: 2
RAM: 251 GiB total, approximately 224 GiB available
Available storage: 1.9 TB
GPUs:
- NVIDIA A40, 45 GiB
- NVIDIA A40, 48 GiB
- NVIDIA RTX A6000, 48 GiB

Compiler: GCC/G++ 13.3.0
Python: 3.11.15

G0 baseline compilation and both tests have passed.

Ensure all worktrees use GCC 13 or newer.
The system default GCC 10.5 is insufficient.

## 2. Expanded project mandate

Continue the existing G1 and G2 implementation as planned.

In parallel, establish four additional independent research
workstreams. These are authorized extensions to the original
project specification.

You may delegate these to additional agents if supported by
your execution environment and available model quotas.

Maintain the existing shared contracts and ownership rules.

## 3. Additional research agents

### A4 — SHARC toolchain research

Investigate existing open-source implementations of:

- ADSP-2106x instruction decoders
- SHARC disassemblers
- SHARC assemblers
- SHARC instruction interpreters
- Ghidra processor modules
- MAME SHARC processor implementation
- Historical GNU binutils or LLVM support
- Alternative development toolchains

Determine architectural compatibility with ADSP-21065L
and related first-generation SHARC processors.

Evaluate implementation quality, completeness, licensing,
test coverage and potential for reuse.

Deliver:
research/toolchain/REPORT.md
research/toolchain/compatibility.csv

Avoid unnecessary duplication of existing implementations.

### A5 — SCOPE module format

Investigate the structure of authorized Creamware/Sonic Core
DSP module files and available SDK documentation.

Research:

- File headers and container structure
- Module identifiers
- Input and output descriptors
- Parameter representations
- Program and data memory sections
- Instruction storage and alignment
- Relocation information
- Resource declarations
- Initialization and persistent state
- Differences between module generations

Correlate findings with the existing DSP catalog.

Develop read-only inspection tools where appropriate.

Clearly distinguish confirmed structures, hypotheses and
unknown fields. Do not circumvent protection mechanisms.

Deliver:
research/module-format/REPORT.md
research/module-format/FORMAT.md
tools/module-inspector/

### A6 — SCOPE runtime architecture

Investigate the Linux snd-pulsar ecosystem and the documented
SCOPE SDK execution model.

Primary references:

https://github.com/faghy/SONIC_CORE_SCOPE_PCI_x64-Linux-driver
https://pulsar.faghy.it/

Determine:

- Responsibilities of the kernel driver
- Responsibilities of pulsard
- Public control interfaces
- DSP operating system responsibilities
- Module loading and instantiation
- DSP resource allocation
- Inter-DSP communication
- Audio-rate versus asynchronous processing
- Parameter update mechanisms
- Requirements for independently authored DSP modules
- Availability of supported custom module loading interfaces

Identify which components are open source, proprietary,
documented, inferred or currently inaccessible.

Deliver:
research/runtime/REPORT.md
research/runtime/ARCHITECTURE.md
research/runtime/OPEN-QUESTIONS.md

Do not contact or modify STUDIOPC.

### A7 — VCV Rack algorithm analysis

Investigate the algorithms implemented by VCV Rack and
open-source Fundamental modules.

Prioritize:

1. Attenuverter
2. VCA
3. Mixer
4. LFO
5. ADSR
6. VCO
7. VCF
8. Sample and Hold
9. Slew limiter
10. MIDI-to-CV

For each module document:

- Mathematical signal processing model
- Input and output voltage conventions
- Parameter mappings
- Internal state
- Sample-rate dependencies
- Numerical precision requirements
- Computational complexity
- Existing SCOPE atom equivalents
- Behavioral differences
- Requirements for a native SHARC implementation

Develop independent portable numerical reference models
where appropriate.

Deliver:
research/vcv/REPORT.md
research/vcv/module-mapping.csv
reference-models/

Respect source and asset licensing.

## 4. Resource management

Initial recommended concurrency:

- Coordinator: 2 CPU threads
- Decoder: 4
- Emulator: 8
- Numerical oracle: 4
- Toolchain research: 4
- Module format: 4
- Runtime research: 4
- VCV research: 4

Default LAB_JOBS=4.

These are upper starting budgets, not reserved resources.

Check actual system load, memory pressure and cgroup limits
before scheduling intensive tasks.

Do not allocate GPU resources initially.
Do not install local LLM infrastructure.
Do not interfere with unrelated server workloads.

## 5. Repository organization

Create separate branches and worktrees for additional
research agents as appropriate.

Suggested branches:

lab/toolchain
lab/module-format
lab/runtime
lab/vcv

Keep the existing decoder, machine and oracle ownership
boundaries unchanged.

Each research agent must maintain its own HANDOFF.md.

The coordinator owns integration and STATUS.md.

## 6. Strategic objectives

The long-term objective is an independent development
environment for producing, inspecting, testing and deploying
original SHARC DSP algorithms suitable for VCV on SCOPE.

Maintain three complementary development paths:

A. Composition of existing SCOPE DSP modules.
B. Mathematical reconstruction and independent implementation
   of required DSP behavior.
C. Native SHARC instruction generation and module development.

Evaluate each path independently.

A missing capability in one path must not unnecessarily
block progress in the others.

The production target remains execution of audio, CV and
musical processing on the Creamware DSP boards.

The Ubuntu server is an offline development, simulation,
research and verification environment.

## 7. Additional deliverables

Maintain the following project-level documents:

- STATUS.md
- ARCHITECTURE.md
- ROADMAP.md
- DECISIONS.md
- RISKS.md
- HARDWARE-VALIDATION.md
- ARTIFACT-REQUESTS.md

ARTIFACT-REQUESTS.md should identify any additional files,
manuals, SDK components, sample modules or hardware
measurements needed from the project owner.

For each requested artifact, explain its purpose and
priority.

## 8. Execution instructions

Continue autonomously with G1 and G2.

Start additional research workstreams wherever practical.

Do not wait for all research activities to finish before
integrating independently verified components.

Avoid speculative implementation based on undocumented
architectural assumptions.

Maintain reproducible tests and persistent progress records.

Report:

- Implemented functionality
- Verified findings
- Remaining architectural uncertainties
- Missing artifacts
- Recommended next milestones
- Feasibility of native SCOPE module generation

No hardware deployment or STUDIOPC access is authorized
within this assignment.
