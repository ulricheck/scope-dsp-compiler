# Artifact requests to the project owner

Supply every artifact outside tracked paths (`reference/` or `private/`, both
gitignored), with sha256, date and provenance. Ask only for material you are
entitled to share. Nothing here asks for keys, licence files, scrambling
algorithms, decoded protected files, vendor installers or decompilations.

Priority: **P0** blocks a decision now. **P1** is needed for the next gate
(G3/G4 or the first mismatch). **P2** refines.

| ID | Prio | Artifact or decision | Purpose | Source lane |
|---|---|---|---|---|
| R1 | done | **RESOLVED 2026-12-26: yes (D-010).** Reuse of upstream snd-pulsar (GPL-2.0) code and constants derived from reverse engineering is allowed. | AGENTS.md requires cleared sources. Until decided, upstream is only an external tool and a description of behaviour. | A6 Q10, A5 |
| R2 | done | **RESOLVED 2026-12-26: option B, original gain kernel, mismatch in parallel (D-011).** Scope of G3: Which authorized example kernel should the ISA work grow toward (e.g. a gain or pass-through sync module)? | SPEC G3 says to extend only the operations an authorized example needs. | coordinator |
| R3 | P1 (partly done, D-012) | Chip marking reported: ADSP-21065L KS-240 (≤60 MHz). **Owner has two cards: Pulsar II (6 DSPs) and Scope SP (14 DSPs) (2026-12-26, D-015). Photo set requested per card:** both sides of the board; every DSP marking; every crystal/oscillator; silkscreen and revision; the PCI bridge and board ASIC markings; optionally a dated `lspci -nn -vv`. Store them in `private/<date>-boards/` (gitignored). The Scope SP also bears on A6 Q12: the upstream loader boots only board ID 6. **Board and DSP identity evidence** for 04:01.0 Pulsar2 (and the second card): chip-marking photos or reliable board documentation, and the core clock. | Every encoding, ABI and timing claim assumes the ADSP-21065L at 60 MHz (HYP). | SPEC, A6 Q1 |
| R4 | P1 | **Authorized plain (magic 0x521c) module objects**, ideally an official DSP-kit sample. | First real bytes for the inspector. Turns DOC-3P format rows into OBS. | A5 A1 |
| R5 | P1 | **A trivial module the owner authored with the official kit** (gain or pass-through), with its source or assembly listing and build log. | Ground truth for G3 decoding of real code and for G4 packaging. It is the only "authorized example" in sight. | A5 A3 |
| R6 | P1 | **Official SDK / DSP-kit documentation** (pad-type tables, `seg_desc`, atom programming guide), vendor-published or shared with permission. | Replaces third-party descriptions with DOC. | A5 A2 |
| R7 | P1 | **Written authorization statement** saying which SCOPE files may be analysed, and in what form. | Sets the confidentiality boundary. Without it the lab stays at catalog metadata. | A5 A5 |
| R8 | P1 | **Current VCV-on-SCOPE implementation issue** (the actual module mismatch, if one exists beyond the LINVOL hypothesis): Rack revision, patch, atom, observed behaviour. | SPEC: start the behavioural track from the actual issue when supplied. | coordinator |
| R9 | P1 | **Operator capture of existing atoms** per HARDWARE-VALIDATION.md (LINVOL gain steps first), plus the operator's restore procedure. | The first OBS for the gain mismatch. Fixes the latency and scaling of the measurement path. | coordinator, A7 |
| R10 | P2 | **Decision: a 32-bit container for running ADI's old `asm21k` (sergev/g21k)** as an external, uncopied encoder oracle. | It is the only independent *encoder* found. It needs `sizeof(long)==4`. | A4 |
| R11 | P2 | Plain module examples from **other generations** (Pulsar 1, SRB/Home, XTC/Xite). | Documents generation differences instead of assuming them. | A5 A4 |
| R12 | P2 | Dated **directory listing** (names, sizes, sha256) of STUDIOPC `App/Dsp`, made by the operator. | Explains the 1,098 vs 1,117 catalog gap. | A5 A6 |
| R13 | P2 | Extended catalog export: per-module `seg_desc` fields (sync/async cycles, flags, output pad types) and before/after `baseline-status` around one load/unload. | Checks the cycle and memory accounting hypotheses. | A5 A7/A8, A6 Q4 |
| R14 | P2 | Licensed ADI simulator traces, or hardware traces, for a few multiply words with flags (MN/MV/MU/MI) and RND32 on and off. | The only route from DOC to OBS for the numeric projection (D-005). | machine, A4 |

Already available and verified: the five manuals in `~/sharc-manuals`
(manuals.sha256 OK), and the three 24 December STUDIOPC exports plus
fundamental.csv in `reference/` (scripts/check.py PASS).
