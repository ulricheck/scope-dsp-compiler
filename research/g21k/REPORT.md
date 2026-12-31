# g21k research report (A4 priority lane, PROJECT-UPDATE-v1.2)

Lane lab/g21k, worker report, 2026-12-26.
- Upstream: https://github.com/sergev/g21k @ `4a1ac30113973f051941b1b6a4645f8eb1622011` (2008-09-15, 3 commits, by Serge Vakulenko).
- The clone is outside all checkouts (`<projects>/sharc-lab-external/g21k/src`). Nothing from it is vendored.
- Companion documents: BUILD.md (Task 2), ISA-COMPATIBILITY.md (Task 3), TEST-RESULTS.md (Task 4), LICENSE-REVIEW.md, HANDOFF.md.

## Executive summary

- **The historical ADI assembler builds and runs.**
  - Builds with **zero source changes** in a 32-bit container (gcc-13 `-m32`, or i386 Debian gcc-12). The two builds give byte-identical output.
  - A natively rewritten LP64 build also gives identical output, but its linker is unusable.
  - The linker, loader and `cdump` also build. The GCC 2.3.3-based `cc1` builds after two bison-compatibility edits.
- **Independent agreement** (TEST):
  - Every `ok` word in the lab fixtures matches what ADI's assembler emits for the corresponding text: G1 10/10, review 3/3, GAIN kernel 5/5, cases_v2 23/23.
  - A TR-only encoder written in this lane agrees with g21k on all 260 rows it covers, with 0 disagreements.
  - Three independent encoders now coincide: ADI 1997, the lab lanes, and the lane's TR re-derivation.
- **g21k is not a 21065L tool.**
  - It accepts several 21020/2106x-only or undocumented constructs: TPERIOD/TCOUNT as registers, EMUIDLE, (xxIR) rounding and function-unit opcodes.
  - It knows neither the 21065L memory map nor its IOP names.
  - It silently wraps out-of-range PC-relative offsets.
- **Contract v0.4 (D-022, 2026-12-27).** All 8 V4 kernels assemble and link verbatim (78 words). The TR meaning matches the listing for 78/78 words. The f12 corpus has 57/57 TR agree. For v0.5, g21k encodes `(PC, lbl)` as lbl − address of the jump itself (OBS; section below and TEST-RESULTS R10).
- **Contract v0.7 (D-025, 2026-12-27).** All 4 V7 kernels assemble and link verbatim (47 words, 47/47 TR agree). Type 12 fields as emitted agree with TR A-58/A-59 (DATA 39:24, UREG 39:32, RELADDR 23:0); a label end encodes lbl − DO address. g21k does not convert a numeric absolute end address (TR A-59 says it should), accepts `UNTIL NOT LCE`, negative counts and `R16` silently, and hangs on a DO without UNTIL (section below).
- **Contract v0.8 (D-027, 2026-12-27).** All 4 V8 kernels assemble and link verbatim (58 words, 58/58 TR agree; no listing amendment needed). 695 corpus words (22 ops × R0–R15 × 7 conditions × Type 2/9/11) and 48 accepted negatives equal the TR Table B-1/B-2 words; min_f32 = 0xE1, max_f32 = 0xE2. g21k rejects F/R mixtures, still accepts ELSE without a condition and `(PC, 32)`, and hangs on `Rn = Rx - Ry + CI` (section below).
- **Contract v0.10 (D-030, 2026-12-28).** All 3 V10 shifter kernels assemble and link verbatim (54 words, 54/54 TR agree; no spelling rejected). 1625 corpus words (15 Table B-6 ops × R0–R15 × register/immediate forms, data8 −128…127, bit6:len6 edges, 7 conditions, Type 9/11 cops) equal the TR words; SHIFTOP = OPCODE[7:2] for all 15 ops (OBS). asm21k writes data8 modulo 4096 into DATAEX:DATA without a range check, wraps negative bit6/len6 modulo 64, drops `(EX)` on FEXT, and hangs on `FEXT/FDEP Rx BY <n>` (section below).
- **Licence.** The binutils are GPL-2.0-or-later per the README and Makefiles. Two unused headers are "All Rights Reserved". The compiler backend is GPL-1.0-or-later. The lab ran the tools and committed only original material.
- **Historical archives** (Task 5). The original ADI archives (`sharcdebug.zip`, `g21k-3.3-src.tar.Z`), and with them the ADI debugger and emulator sources, are not publicly retrievable today.

## Task 1 — Source inventory

### Provenance chain (OBS, plus Task 5 web evidence)

1. **ADI, 1991–1997, Release 3.3.** Distributed from ftp.analog.com/pub/dsp/dev_tool/21k_tool/gnu_src/ as `sharcdebug.zip` (binutils, debugger, emulator; README) and `g21k-3.3-src.tar.Z` (compiler; `gcc/README`).
2. **Egil Kvaleberg, 1999–2001.** Unix adaptation: makefiles, autoconf, packed structs, PL1–PL4 (`binutils/README`) and g21k-3.3.4 PL3. Published at kvaleberg.com/g21.html (Wayback captures 2000–2005).
3. **Gna! "ueagleatm" project (Eagle USB ADSL modem driver), 2006.** Mirrored `g21k-3.3.4PL3.tar.gz` and `g21k-binutils-PL4.tar.gz` (Wayback listing 2010-03-25). Gna! closed in 2017.
4. **sergev/g21k, 2008.** Imported those tarballs, then made two small Linux build commits whose diffs are recorded in `binutils.pch` and `gcc.pch`. The changes are added `#include`s, double-`fclose` fixes and yacc conflict counts.
5. **Later GitHub forks.** Ka-zam/g21k (2025, gcc14/bison 3.8 fixes) and stellar-aria/sharc-toolchain (2026, adds a MAME-derived "ADSP-21060 simulator" and an EDG front-end submodule of unclear licence). Neither is used here.

### Architecture

| Component | Path | Size | Role |
|---|---|---|---|
| `a21000` assembler | `binutils/asm` | 56 files, 17.0 kLOC | two-pass assembler, COFF writer |
| — grammar | `asm/y_tab.c` | 5473 lines | **generated** yacc parser (no `.y`), encodes syntax and semantic checks, e.g. "Use of ADSP21060 instruction without -ADSP21060 switch" (`y_tab.c:1699`) |
| — lexer | `asm/lex_yy.c`, `token_init.c` | 1172 + 414 | generated lex scanner (no `.l`) and keyword table |
| — encoder | `asm/assemble.c` | 1761 | `instr_typeN()` per instruction type writes the 6-byte word (`this_is_it[0..5]`, big-endian). Internal types 1–20, 25a (IDLE16), 27 (RFRAME), 28 (EMUIDLE), 29 (CJUMP) |
| — IL build | `asm/make_ilnode.c` | | maps parsed operands to opcodes. Default fixed multiply modifier = SSF (`:388`) |
| — code gen | `asm/codegen.c` | 191 | reads the intermediate temp file (packed `long` action words) and writes PM words (6 B) or DM words |
| — object | `asm/object.c` | 588 | COFF file and section headers, symbol table, relocations. `time()` stamp at `:115` |
| — relocation | `asm/reloc.c` | 138 | `make_reloc()` records internal relocations. Types used: `R_ADDR24` (jump/call), `R_ADDR32` (data32), `R_ADDR_VAR`, `R_PCRLONG` (DO loops) (`asm/action.c:759-915`) |
| definitions | `include/opcodes.h` | 404 | field codes (G, D, U, J, CI, LA), condition codes (`COND_*`, incl. ECE/BM alias 0x0E), ALU, multiplier, shifter and multifunction opcodes, the 21000 "function unit" (CU = 3) and `ADSPZ3` (21060) conditionals |
| | `include/reg.h`, `regid.h` | 481 + | debugger register model: register types, MODE1/MODE2/ASTAT/STKY/IRPTL/IMASK bit masks for the 21020 and Z3 (21060) variants, internal register ids (PX = 0xDB etc., equal to the UREG codes) |
| | `include/{filehdr,scnhdr,aouthdr,reloc,syms,linenum}.h` | | ADI COFF (magic 0x521C), raw ILP32 structs |
| `ld21k` linker | `binutils/link` | 70 files, 7.5 kLOC | `.ach` architecture file (`lib/achparse.c`), relocation (`relocate.c:175-279`), memory map. 21060/62 internal-memory checks only |
| `mem21k` loader | `binutils/ldr` | 12 files | builds PROM/boot images |
| `cdump`, `coffdump` | `binutils/cdump` | `cdump.c` 800, `dump.c` 344 | object dump: headers, raw section data, relocations, symbols. `dump.c` is a minimal dumper; `cdump` is the full one |
| `asm21k`, `cc21k` | `binutils/app` | | preprocessor/driver and compiler driver shell |
| compiler | `gcc/g21k` | 174 files, 230 kLOC | GCC 2.3.3 with 21k backend `config/21k/21k.{c,h,md}` (5384 + 2221 + 4695 = 12,300 lines). Targets ADSP21010/21020/21060/21061/21062 (`21k.h:628ff`). `BITS_PER_UNIT` 32 |
| other | `gcc/g21xx`, `gcc/adiach` | | ADSP-21xx (16-bit) compiler; `.ach` parser for gcc |

**Build dependencies:**
- binutils: a C compiler with ILP32 data model, make, and `/bin/sh` for the autoconf 2.13 `configure`.
- compiler: in addition, bison and gperf.

**Processor variants:**
- 21010/21020 is the default.
- 21060 ("Z3") is selected with `-adsp21060`. In the assembler this switch gates diagnostics only (TEST).
- 21061 and 21062 ("Z4") appear in `.ach` and gcc.
- **There is no 21065L variant anywhere** (`grep 21065` finds nothing).

## Task 2 — Build feasibility

See BUILD.md. Summary:
- **Route 2** (multilib `-m32`, no patches) is recommended.
- **Route 3** (i386 Debian) is an identical second build.
- **Route 1** (native LP64) needs a 1167-site mechanical rewrite and 8 targeted fixes. It is correct for the assembler and `cdump` but cannot host `ld21k`, whose in-memory symbol struct holds a pointer.
- A pre-2010 legacy distribution was not needed.
- Reproduce everything with `research/g21k/build/run_all.sh`.

## Task 3 — Instruction compatibility

See ISA-COMPATIBILITY.md. For the forms the lab uses, g21k and the 21065L TR agree bit for bit. The divergences are confined to constructs that g21k accepts and the 21065L does not document, plus the memory map and IOP names. Conclusions are conditional on **A-1** (chips are 21065L) and **A-4** (Rev 2.0 behaviour). The core encodings would also hold if A-1 were wrong.

## Task 4 — Independent verification

See TEST-RESULTS.md: 268 words from 11 original fixtures, three-way extraction checks, the TR cross-check (260 agree, 0 disagree) and the lane cross-check (41/41 `ok` rows agree; 0 first differing words). Two findings are useful to other lanes:
1. **Root A-7.** The Type 15 D bit is D = 0 load / D = 1 store in ADI's own encoder. This is OBS-tool support, not DOC.
2. **Unspecified-bit and malformed negatives.** These are words no ADI-assembled program contains. They are safe as `unsupported`, but they cannot be cross-checked with g21k (D-004 stays a decoder policy).

## Task 5 — Historical source research

The research was web-based and read-only. Only listings and HTML were fetched.

| Item | Status | Where |
|---|---|---|
| `sharcdebug.zip` (ADI binutils, debugger, emulator) | **not publicly available**. Wayback has no captures of `ftp.analog.com`, and no mirror was found | — |
| `g21k-3.3-src.tar.Z` | **not found** | — |
| Kvaleberg packages (PL2–PL4, g21k-3.3.4) | listed, but the tarballs are not archived. Their content survives in sergev/g21k | https://web.archive.org/web/20100325092232/http://download.gna.org/ueagleatm/ ; kvaleberg.com/g21.html captures 2000-03-04…2005-02-15 |
| Kvaleberg 2001 statement | "The source code for the Analog Devices debugger and emulator is also available, but porting to X and Unix has not been performed" | https://web.archive.org/web/20040806124058/http://www.kvaleberg.com:80/g21.html |
| ADI simulator, debugger or disassembler sources | **none found publicly** | — |
| `deadsp` (public-domain disassembler) on Gna! | exists, but targets the **ADSP-21xx (16-bit)**, not SHARC | Gna! listing above |
| MAME `sharc_dasm.cpp` | oldest open SHARC disassembler found (git history 2007), BSD-3-Clause | already used by A4 |
| gforth `arch/sharc/g21k-3.3.4-bp1.diff` | small g21k compiler patch | https://sources.debian.org/src/gforth/0.7.3%2Bdfsg-9/arch/sharc/g21k-3.3.4-bp1.diff |
| ESA/Spacebel DSP21020 toolset ("rebuild … recompiling the Analog Devices source code", includes a "DSP21020 Target Simulator") | **unverified lead**: ESA pages return 404 and no Wayback copy loaded; licence unknown | esa.int TEC pages (see the A4 lead list) |
| ADI–FSF GPL agreement | **no public confirmation found** | — |
| comp.dsp 2005: the GPL toolset "does not support the 21065L" | secondary, consistent with our OBS | https://www.dsprelated.com/showthread/comp.dsp/47324-1.php |

Recommendation:
- Do not pursue unofficial copies of the ADI archives.
- If a simulator reference is wanted, ask ESA/Spacebel through official channels (owner decision).
- Keep stellar-aria's EDG and simulator components out of the lab (LICENSE-REVIEW Q4).

## Strategic decision (each option evaluated independently)

| | Option | Assessment | Recommendation |
|---|---|---|---|
| **A** | Independent reference assembler | **Yes. High value, low cost.** It is the only encoder with ADI provenance. It builds reproducibly and agrees with the TR on every covered form. Caveats: no 21065L mode, accepts non-21065L forms, no range check on PC-relative offsets, no 21065L memory map. Agreement shows consistency with a 21020/2106x tool, not hardware truth | **Adopt as an external test oracle**, run from `research/g21k/build` (route 2). The coordinator wires `asm21k_words.tsv`, `asm21k_linked9000.tsv` and `tr_check.tsv` into integration tests. Pair every use with a 21065L lint: reject TPERIOD/TCOUNT/EMUCLK ureg, EMUIDLE, (xxIR), PC-relative offsets out of range, and undefined symbols that shadow IOP names |
| **B** | Foundation of our native assembler | **No.** GPL (it would make G4 tooling GPL), the grammar source is missing (only generated `y_tab.c`/`lex_yy.c`), K&R ILP32 code, 21065L unaware, and it would cost the verification independence that A provides | Write the G4 assembler from DOC. Use g21k as its differential oracle and as a syntax reference. Revisit only if the owner accepts a GPL tool **and** the grammar can be reconstructed |
| **C** | Usable SHARC C compiler | **Partially, for experiments only.** `cc1` builds and emits plausible 2106x assembly (hardware loops, delayed branches, register-parameter ABI) that `a21000` accepts. Missing: preprocessor driver integration, C runtime and library, a 21065L `.ach`/memory map, any correctness verification ("NOT verified for correctness", `gcc/README`). It is GCC 2.3.3 from 1993 | Keep as a **reference for compiler idioms and ABI** (useful to A8/LLVM, LICENSE-REVIEW Q3). Do not use it for production kernels. Do not invest in restoring it beyond `cc1` |
| **D** | Reference for object and relocation handling | **Yes, for ADI-COFF.** It is the authoritative description of the 1990s 21k COFF layout (magic 0x521C, 6-byte BE PM words, relocation types 2/3/4/6) and of the `ld21k` semantics (24-bit absolute, PC-relative DO loops). **But** the SCOPE runtime's module format is a separate question (A5/A6). Nothing here shows that the SCOPE loader consumes ADI COFF | Use `coff21k.py` and the relocation findings as DOC-3P input to A5/A6. Compare against the observed module format before assuming any link |
| **E** | Source of instruction-level regression tests | **Yes.** Original fixtures produce deterministic words that are reproducible from a clean clone, cross-checked three ways, plus 12 negative cases | Adopt. The coordinator may add a CTest that reads the committed TSVs (no g21k needed at test time) and checks them against the decoder lane. Regenerate the TSVs only through `run_all.sh` |

## Roadmap impact (proposed to the coordinator)

1. **G3 now.**
   - Cite TEST-RESULTS R2 as the independent manual-review evidence for the five GAIN words and the cases_v2 `ok` rows.
   - Cite ISA-COMPATIBILITY for Type 15 D (A-7).
2. **G3 integration.** Add `integration.g21k_words` reading `research/g21k/fixtures/asm21k_words.tsv` and comparing with `lab::decode` for supported rows, plus `tr_check.tsv` as a status table. This is a coordinator-owned change.
3. **G4 (assembly).**
   - Write the lab assembler from DOC.
   - Use a21000 (route 2) as the differential oracle with the 21065L lint described in option A.
   - Expand the fixtures alongside each new instruction form.
4. **A5/A6.** Compare the module format seen in SCOPE captures with ADI-COFF (option D) before assuming any relation.
5. **A8 (LLVM).**
   - Use `cc1` output (`fixtures/cc/kernels.s`) and `21k.{c,h,md}` as idiom and ABI references only (GPL; Q3).
   - The g21k assembler can be A8's back-end assembler for experiments.

## Contract v0.5 research: what g21k encodes for PC-relative label references (OBS, 2026-12-27)

D-022 excludes PC-relative jumps because the TR's "added to the current PC
value" (TR A-47; UM p. 3-17) does not say which address is the current PC.
The evidence below is **assembler convention (OBS/TEST of g21k), not hardware**.
It says what ADI's 1990s tool chain writes into RELADDR. It does not say what
the sequencer adds RELADDR to.

**Probe:** `fixtures/pcrel/pcrel_probe.asm` (original), assembled by
`build/assemble_v4.sh` and linked like the v0.4 kernels (seg_sync at 0x9000,
ret_sync at 0x8192). The table is `fixtures/pcrel_probe.tsv`, with 19
PC-relative rows. For each row it lists the object field, the linked field,
the target address taken from the source, and two hypotheses:
- `own`: RELADDR = target − address of the jump itself;
- `next`: RELADDR = target − (address of the jump + 1).

**Findings:**
1. **Syntax.** `JUMP (PC, lbl)`, `CALL (PC, lbl)`, `IF c JUMP (PC, lbl) (DB)` and `(PC, lbl + n)` are accepted. A label operand names the **target**, not a displacement. A numeric operand (`(PC, 3)`) is the displacement itself, so `JUMP (PC, 3)` and `JUMP (PC, lbl)` with lbl three words ahead give the same word. The VisualDSP++ 5.0 assembler manual (rev 3.4, p. 2-12, `ccall` macro: `JUMP (pc, x) (db);`) uses the same label form (DOC-3P, later ADI tools).
2. **All 15 label rows match `own` and none match `next`.** This covers Type 8 jump/call (forward, backward, delayed, conditional), a jump to the label just before it (`JUMP (PC, back)` at 0x900b, back = 0x900a, gives −1), the external `ret_sync` (0x9005 → 0x8192 gives −3699 = 0x8192 − 0x9005), `lbl + 1`, Type 9 and Type 10 6-bit forms, and DO (Types 12 and 13).
3. **Mechanism, 24-bit forms.** The assembler writes the section-relative target into the field with an `R_PCRLONG` (6) relocation (`binutils/asm/action.c` `reloc_pc_rel_long`: field += symbol value, nothing subtracted). `ld21k` then computes field + relocation offset − *output address of the relocated instruction* (`binutils/link/relocate.c:184-191`: `value.l -= (r_vaddr - s_vaddr) + vaddr`). The subtrahend is the instruction's own address. There is no +1 or +2 pipeline offset anywhere.
4. **Mechanism, 6-bit forms (Types 9 and 10).** These are resolved by the assembler with no relocation (`action.c` `reloc_pc_rel_short`: `rel_val = value - newpc`, where newpc is the address of the instruction being emitted). This is the same convention.
5. **Consistency with the TR.** For DO loops, TR A-59/A-61 states the convention explicitly: "RELADDR specifies the end-of-loop address relative to the DO LOOP instruction address". g21k applies the same rule to Type 8, 9 and 10 jumps. The TR states no such sentence for jumps.
6. **g21k defect (new, silent).** In an absolute expression, a **forward** label counts as 0 and no relocation is emitted. `JUMP (PC, back - fwd2)` with fwd2 defined later encodes 10 (the section offset of `back`) instead of −13. With both labels already defined, `(PC, fwd - start)` encodes the correct constant 7. Lab assembler tests must not use g21k for label-difference operands with forward references.
7. Already known (TEST-RESULTS R4): there is no range check on numeric 24-bit PC-relative operands. The 6-bit range check ("PC relative short branch is out of range.") is in `reloc_pc_rel_short` (`asm/action.c:879-880`), the label-resolution path. **Correction (TEST-RESULTS R11):** a numeric 6-bit operand is not checked and wraps silently, e.g. `IF EQ JUMP (PC, 32), ELSE R0 = R1 + R2;` encodes −32.

**What this means for v0.5 (proposal only, for the coordinator):** g21k's
convention is that `(PC, lbl)` encodes lbl − address of the jump. If v0.5
adopts "branch target = address of the jump + RELADDR", every g21k-assembled
word in `pcrel_probe.tsv` lands on its label. That is a statement about the
tool's convention. Hardware confirmation (UM p. 3-17 "current PC") would still
need an authorized measurement, or another ADI DOC that names the address.

## Contract v0.6 research: calls, returns, Type 9/11 with compute (OBS/TEST, 2026-12-27)

Inputs: main `6f1a2a5` (D-024), `include/lab/DOMAIN_V6.md`, `integration/kernels/V6-KERNELS.md`.
Repro: `build/assemble_v6.sh` (TEST-RESULTS R12). As before, this is what ADI's
assembler writes (assembler convention), not hardware behaviour.

**Kernels.** All 4 V6 kernels (call_gain, nest_db, loop6, cond_call) assemble
and link verbatim, with 0 errors and 0 warnings, into 51 words (`fixtures/v6_words.tsv`).
51/51 TR-decoded meanings match the listing. Key words:
- `CALL call_gain_mul;` → `06be00009007` (R_ADDR24, absolute after linking);
- `CALL (PC, nest_db_outer) (DB);` → `07be04000007`;
- `CALL (PC, nest_db_inner), F0 = F0 + F3;` → `09be20081003` (+4);
- `RTS (DB), F0 = F0 * F1;` → `0a3e04130001`;
- `IF GT RTS, ELSE F0 = PASS F3;` → `0a24020a1030`;
- `IF NE JUMP (PC, loop6_top), ELSE F0 = F0 + F1;` → `0921f2081001` (−2);
- `JUMP (PC, cond_call_ret) (DB), F0 = PASS F1;` → `093e1c0a1010` (+3).

**Bit positions as emitted (`tests/check_v6.py fields` asserts these on committed words):**

| Type | Bits as emitted | TR text | Verdict |
|---|---|---|---|
| 9 PC-relative | 47:40 = 000 01001, B 39 (CALL = 1), A 38 (LA), COND 37:33, RELADDR 32:27 (two's complement), J 26 (DB), E 25 (ELSE), CI 24, bit 23 = 0, COMPUTE 22:0 | 000 01001 B A COND RELADDR(6) J E CI COMPUTE (TR A-48..A-51) | **agree** |
| 11 | 47:40 = 000 01010 (RTS) / 000 01011 (RTI), COND 37:33, J 26, E 25, LR 24, bits 39:38, 32:27 and 23 = 0, COMPUTE 22:0 | 000 0101x COND J E LR COMPUTE (TR A-55) | **agree** |
| 8 CALL | as JUMP with B = 1 (bit 39): direct `06be…`, PC-relative `07be…` | TR A-45..A-47 | agree |

There is no disagreement with the TR field layout. Across 126 corpus rows and 30
accepted negative rows, every word equals the TR-built word (`tr_check.py`).

**Findings:**
1. **`JUMP/CALL (PC, n)` without a compute never becomes Type 9.** Short
   offsets give Type 8 PC-relative (`IF EQ JUMP (PC, 2);` → `070000000002`,
   `CALL (PC, -1) (DB);` → `07be04ffffff`). A compute clause always selects
   Type 9, whatever the offset. A compute of `NOP` (`JUMP (PC, 2), NOP;`,
   `RTS, NOP;`, `ELSE NOP`) is a syntax error. So g21k cannot write a Type 9
   word with an all-zero compute, and it writes E = 1 only when a compute is present.
2. **6-bit offsets out of range wrap modulo 64 and stay Type 9.** There is no
   error and no switch to Type 8: `(PC, 32)` and `(PC, 0x20)` → −32,
   `(PC, -33)` → +31, `(PC, 63)` → −1, `(PC, 64)` → 0, `(PC, 100)` → −28. This
   holds for JUMP and CALL, with or without ELSE. (Label operands are range-checked,
   REPORT v0.5 finding 7.)
3. **Type 9 label operands are resolved by the assembler, without a relocation.**
   The listing shows RELADDR = 0 for them; the object holds the resolved field.
   `make_tsv.py` now allows exactly that difference, and only in bits 32:27
   (`short_pcrel_pending`). Type 8 `(PC, lbl)` uses R_PCRLONG, and `CALL lbl` uses R_ADDR24.
4. **Accepted silently although the TR or the contract excludes them:**
   - ELSE without a condition: `JUMP/CALL (PC, n), ELSE …` and `RTS, ELSE …`
     encode COND = TRUE with E = 1. `IF TRUE … ELSE` gives the same words. DOMAIN_V6 §2 makes these `unsupported`.
   - A conditional branch with a parallel compute (no ELSE) is accepted with E = 0, e.g.
     `IF EQ JUMP (PC, 2), R1 = R1 + R2;` → `090010001112`. The TR allows it; the contract excludes it (HV-par).
   - `RTI (LR)` → `0b3e01000000` (LR bit on RTI).
   - LA on Type 9 CALL (`09fe10081012`), although Type 8 `CALL … (LA)` is
     rejected ("The loop abort modifier is illegal on call instructions").
   - CI on CALL (Type 9 `09be11…`, Type 8 direct `06be01009000`).
5. **Return addresses.** The assembler encodes nothing about the return
   address. CALL differs from JUMP only in B (bit 39), and `(DB)` sets J (bit 26)
   for both. `RTS (LR)` only sets bit 24. g21k gives no evidence for the
   P + 1 / P + 3 rule (DOMAIN_V6 §3): that rule is UM DOC, and the PC stack is hardware.
6. **Rejected as the TR says:** Type 8 CALL with LA, indirect jumps through DAG1
   (`JUMP (M0, I0)`), a data access in a Type 11 or CALL compute, multifunction
   operands outside the Table B-9 sets, and duplicated modifiers. The DAG2 indirect forms
   `JUMP (M8, I12)` and similar are accepted with the TR words; the contract keeps them `unsupported`.

## Contract v0.7 research: Type 12 DO UNTIL LCE (OBS/TEST, 2026-12-27)

Inputs: main `d59c444` (D-025), `include/lab/DOMAIN_V7.md`, `include/lab/contract_v7.hpp`,
`integration/kernels/V7-KERNELS.md`, TR pp. A-58…A-61 (rendered page images, not only pdftotext).
Repro: `build/assemble_v7.sh` (TEST-RESULTS R13). This is assembler convention, not hardware.

**Kernels.** All 4 V7 kernels (pow_loop, two_step, nest_acc, mf_loop) assemble and
link verbatim, with 0 errors and 0 warnings, into 47 words (`fixtures/v7_words.tsv`;
pow_loop 9, two_step 10, nest_acc 15, mf_loop 13). 47/47 TR-decoded meanings match the
listing. Same frame as v0.4–v0.6: entry 0x9000, `ret_sync` stub at 0x8192, 5 wrapper
lines (`line` = listing line + 5). The DO words, linked:

| Kernel | Text | P | Linked word | Loop end |
|---|---|---|---|---|
| pow_loop | `LCNTR = R2, DO pow_loop_end UNTIL LCE;` | 0x9003 | `0d0200000001` | 0x9004 (+1) |
| two_step | `LCNTR = 3, DO two_step_end UNTIL LCE;` | 0x9003 | `0c0003000002` | 0x9005 (+2) |
| nest_acc | `LCNTR = 2, DO nest_acc_outer UNTIL LCE;` | 0x9005 | `0c0002000005` | 0x900a (+5) |
| nest_acc | `LCNTR = R3, DO nest_acc_inner UNTIL LCE;` | 0x9006 | `0d0300000001` | 0x9007 (+1) |
| mf_loop | `LCNTR = 4, DO (PC, 3) UNTIL LCE;` | 0x9004 | `0c0004000003` | 0x9007 (+3) |

The four label-end DO rows carry an R_PCRLONG relocation (the object field holds the label's
section offset; ld21k writes lbl − P). `DO (PC, 3)` has no relocation.

**Bit positions as emitted (`tests/check_v7.py fields` asserts these on committed words):**

| Form | Bits as emitted | TR (rendered A-58/A-59) | Verdict |
|---|---|---|---|
| Type 12 immediate | 47:40 = 000 01100, DATA 39:24 (16-bit count), RELADDR 23:0 (two's complement) | 000 01100 DATA(39:24) RELADDR(23:0) | **agree** |
| Type 12 ureg | 47:40 = 000 01101, UREG 39:32 (8-bit ureg code), bits 31:24 = 0, RELADDR 23:0 | 000 01101 UREG(39:32) blank(31:24) RELADDR(23:0) | **agree** |
| Type 13 (probe) | 47:40 = 000 01110, TERM 37:33, RELADDR 23:0 | TR A-60 | agree |

**UREG codes as emitted** (TR Tables A-9/A-10 agree on every one): R0…R15 → 0x00…0x0F
(16/16, `LCNTR = Rk, DO (PC, k+1)` and label forms); F2 → 0x02 (same as R2); I0 0x10,
I15 0x1F, M3 0x23, L5 0x35, B2 0x42, PCSTK 0x64, CURLCNTR 0x67, LCNTR 0x68, USTAT1 0x70,
MODE1 0x7B, ASTAT 0x7C, PX 0xDB. TPERIOD → 0xDE (g21k-only, not a 21065L ureg).

**RELADDR for a label end = lbl − P, P = the DO's own address.** This holds for all 33 label
rows (29 corpus, 4 kernel): forward +1/+2/+3, backward −1, −2, −10, −127/−128, far forward
+45/+46, and the `DO (PC, lbl)` spelling. No +1 or pipeline offset. It is the same linker
rule as `(PC, lbl)` jumps (REPORT v0.5) and matches TR A-59 "relative to the DO LOOP
instruction address" and DOMAIN_V7 §2 (e = P + s24(imm)). A numeric `(PC, n)` encodes n.

**Findings (disagreements with the TR, all in `asm21k_reject_v7.tsv`):**
1. **A numeric absolute end address is not converted.** TR A-59: "The Assembler also accepts an
   absolute address and converts the absolute address to the equivalent relative address".
   g21k stores the number unchanged as RELADDR: `LCNTR = 5, DO 0x9005 UNTIL LCE;` at P = 0x9000
   → `0c0005009005` (TR: `0c0005000005`); `LCNTR = R4, DO 0x8FFF UNTIL LCE;` → `0d0400008fff`
   (TR: `0d0400ffffff`). Label ends are converted correctly (via the relocation). A lab
   assembler must not copy g21k here; DOMAIN_V7 text forms use labels or `(PC, n)` only.
2. **`UNTIL NOT LCE` is accepted and encodes exactly as `UNTIL LCE`** (`0c0005000002`,
   `0d0200000002`), silently. Other terminations (EQ, FOREVER) are rejected for Type 12
   ("Illegal loop termination condition").
3. **The 16-bit count check is one-sided.** 0x10000 and 65536 are rejected ("LCNTR has max of
   16 bits in this instruction"), but negative values pass and are truncated: −1 and 0xFFFFFFFF
   (a negative 32-bit int) → DATA 0xFFFF, −32768 → 0x8000. `LCNTR = 0` is accepted
   (`0c0000000002`); that is a valid 16-bit value (UM p. 3-35: 2^32 passes) and
   DOMAIN_V7 §2 makes it `unsupported_state`.
4. **`LCNTR = R16, …` assembles and links as an immediate count of 0** (`0c0000000002`, no
   error): R16 is not a register, so it is taken as a symbol and the value is 0. That is the
   known "misspelled register becomes a symbol" risk (A8 note), here giving a 2^32-pass loop.
5. **24-bit `(PC, n)` out of range wraps modulo 2^24, silently:** 0x800000 → −0x800000,
   0xFFFFFF → −1, 0x1000000 → 0, −0x800001 → +0x7FFFFF, −0x1000000 → 0. Same defect as Type 8
   (REPORT v0.5).
6. **Any ureg is accepted as the count source**, with the TR code in 39:32 (I, M, L, B, system
   registers, PX, LCNTR, CURLCNTR, PCSTK). That agrees with the TR syntax ("ureg");
   DOMAIN_V7 §1 restricts the contract to R0–R15 and makes the others `unsupported`.
7. **`LCNTR = 5, DO (PC, 2);` (no UNTIL) hangs a21000**: it prints the syntax error and then
   does not terminate, repeating the error output (about 24 MB in the 20 s before the
   runner kills it). A new g21k defect, like the `asm21k` double fclose.
8. Rejected as expected: UNTIL EQ/FOREVER with LCNTR, MR0F as count, condition prefix (`IF EQ
   LCNTR = …`), `(DB)`, a parallel compute, `CURLCNTR = 5, DO …` ("Illegal register for loop
   initialization"), and wrong operand order. `DO (PC, 2) UNTIL LCE;` without a count load is
   accepted as Type 13 with TERM = LCE (`0e1e00000002`); the TR gives no rule for it.
   `LCNTR = 100, DO fmax UNTIL LCE;` (TR example, undefined label) assembles and then fails to link.
   `DO (PC, 0)` encodes RELADDR 0 without a warning (DOMAIN_V7 §2: e ≤ P is `unsupported_state`).

Nothing disagrees with the TR field layout. Across 176 corpus rows, 47 kernel words and 30
accepted negative rows with TR words, every word equals the TR-built word except the two rows
of finding 1.

## Contract v0.8 research: ALU computes and conversions (OBS/TEST, 2026-12-27)

Inputs: main `cc84bde` (D-027), `include/lab/DOMAIN_V8.md`, `integration/kernels/V8-KERNELS.md`,
TR Table B-1 (pp. B-3/B-4) and Table B-2 (pp. B-4/B-5), TR pp. B-47/B-48 (MIN/MAX), TR A-32
(Type 2). Repro: `build/assemble_v8.sh` (TEST-RESULTS R14). Assembler convention, not hardware.

**Kernels.** cvt_gain, clamp_i, carry64 and rect_lim assemble and link verbatim (0 errors,
0 warnings) into 58 words (`fixtures/v8_words.tsv`: 11, 16, 14, 17), same frame as v0.7
(entry 0x9000, `ret_sync` at 0x8192, `line` = listing line + 5). 58/58 TR-decoded meanings
match the listing. **No listing line needs an amendment**: `R2 = 0xFFFFFFE1;` assembles as
Type 17 `0f02ffffffe1` (the same word as `R2 = -31;`), and `F3 = -F2;` as `013e000a2320`.

**Opcode table used by the TR-only decode** (`build/tr_check.py` `TABLE_B1_B2`, copied from the
TR tables as printed; compute field bit 22 = 0, CU 21:20 = 00, OPCODE 19:12, RN 11:8, RX 7:4,
RY 3:0):

| op | opcode | op | opcode |
|---|---|---|---|
| sub_i32 | 0x02 | neg_f32 | 0xA2 |
| add_ci_i32 | 0x05 | abs_f32 | 0xB0 |
| sub_ci_i32 | 0x06 | **min_f32** | **0xE1** (1110 0001) |
| comp_i32 | 0x0A | **max_f32** | **0xE2** (1110 0010) |
| pass_i32 | 0x21 | fix_f32 / fix_by_f32 | 0xC9 / 0xD9 |
| and / or / xor_i32 | 0x40 / 0x41 / 0x42 | trunc_f32 / trunc_by_f32 | 0xCD / 0xDD |
| not_i32 | 0x43 | float_i32 / float_by_i32 | 0xCA / 0xDA |
| min_i32 / max_i32 / clip_i32 | 0x61 / 0x62 / 0x63 | | |

The excluded neighbours decode with the same table: −Rx 0x22, ABS Rx 0x30, Rx+1 0x29, Rx−1 0x2A,
Rx+CI 0x25, Rx+CI−1 0x26, (Rx+Ry)/2 0x09, ABS(Fx+Fy) 0x91, ABS(Fx−Fy) 0x92, (Fx+Fy)/2 0x89,
RND 0xA5, SCALB 0xBD, MANT 0xAD, LOGB 0xC1, RECIPS 0xC4, RSQRTS 0xC5, COPYSIGN 0xE0, CLIP F 0xE3.
TR typos read through: Table B-2 prints `Fn = COMP(Fx, Fy)` (no Fn is written; g21k leaves RN = 0)
and `FN = MAX(Fx, Fy)`.

**Findings (TEST):**
1. **No word disagrees with the TR.** 695 corpus words, 58 kernel words and 48 accepted
   negatives equal the TR-built word; the TR-only field decode gives back the text of all 695
   corpus words and of the 29 accepted Type 2 ALU negatives.
2. **Unused register fields are 0** in every g21k word: RN for COMP (fixed and float), RY for
   PASS, NOT, −Fx, ABS Fx, FIX, TRUNC, FLOAT without BY (DOMAIN_V8 §1 / FIELDS_V3 U2).
3. **Prefixes decide the opcode and must agree**: g21k rejects every F/R mixture ("Float and
   scalar registers cannot be mixed", "Illegal register usage in alu max instruction" — also
   printed for MIN), FIX/TRUNC with an F result or R operand, FLOAT the other way, a float
   scale register, and float AND/NOT/carry forms. The fixed/float pairs (COMP, PASS, MIN, MAX)
   differ only in the opcode (0x0A/0x8A, 0x21/0xA1, 0x61/0xE1, 0x62/0xE2).
4. **Spellings**: case-insensitive; spaces optional (`R3=MIN(R1,R2)`, `MIN (`, `COMP (`,
   `- F2`, `CI -1`); explicit `IF TRUE` gives COND 11111, the same word as no condition.
   `R2 = -31` and `R2 = 0xFFFFFFE1` give the same Type 17 word.
5. **Assembler quirks**: `R3 = R1 - R2 + CI;` (TR has no such form) **hangs** a21000 (error
   repeated without end; killed after 20 s). ELSE without a condition is still accepted on
   Type 9 and Type 11 (E = 1, COND = TRUE), and `(PC, 32)` still wraps to −32 (as v0.5/v0.6).
   `Rx + CI + Ry`, `Rx + Ry + CI - 1`, `Rx - Ry - 1`, immediate FIX scales and CLIP operands
   are rejected as syntax errors.
6. **Branch-with-compute**: in all 154 Type 9 / Type 11 rows the COMPUTE field 22:0 is exactly
   the Type 2 compute of the same text; E (bit 25) = ELSE and J (bit 26) = (DB).

## Contract v0.9 research: DAG1 data addressing (OBS/TEST, 2026-12-27)

Inputs: main `e6f28f0` (D-029), `include/lab/DOMAIN_V9.md`, `include/lab/contract_v9.hpp`,
`integration/kernels/V9-KERNELS.md`, TR A-33…A-36 (Types 3/4), A-63 (Type 14), A-65 (Type 15),
A-69 (Type 17), Table A-5 (U, G, DMD/PMD states, p. A-19…A-22) and Table A-9 (p. A-26).
Repro: `build/assemble_v9.sh` (TEST-RESULTS R15). These are assembler conventions, not hardware behaviour.

**Kernels.** delay4, fir4 and echo4 assemble and link verbatim (0 errors, 0 warnings) into
58 words (13, 19, 26). 58/58 TR-decoded meanings match the listing.

**Type 4 or Type 15 for `DM(<n>, Ia)` (OBS, the §6 question).** asm21k picks by context, not by
the value of n:
- **No condition and no compute:** always Type 15, for any n that fits 32 bits. Examples:
  `R4 = DM(2, I5);` → `aa0400000002` (the echo4 word); `DM(-32, I5)` → `aa04ffffffe0`;
  `DM(32, I5)` → `aa0400000020`.
- **An `IF` (TRUE included) or a compute:** always Type 4 premodify (U = 0). n outside
  −32…31 is then wrapped with a warning (32…63) or rejected (≤ −33, ≥ 64; the message is
  "Relative displacement is out of range", even for 0xC100). Examples:
  `IF TRUE R4 = DM(2, I5);` → `6a3e12000000`, `R1 = R2 + R3, R4 = DM(2, I5);` → `6a3e12001123`.
- **So the in-contract dm_load_pre6 / dm_store_pre6 words (COND = TRUE, COMPUTE = 0) come
  only from the spelling `IF TRUE … DM(d, Ia) …`.** A lab assembler that reproduces asm21k
  must emit Type 15 for the plain spelling and Type 4 for the `IF TRUE` spelling.

**`DM(Ia, <n>)` (Type 4 postmodify only).** n in −32…31 encodes directly. 32…63 is accepted
with the warning "The displacement n will be treated as n−64" and wraps. ≤ −33 and ≥ 64 are
rejected. There is no fallback to another type: the TR has no 32-bit postmodify form.

**Where asm21k and the TR disagree** (all on forms outside v0.9, each recorded in
`asm21k_reject_v9.tsv`):
1. **data6 32…63 wraps** with only a warning (TR A-36: 6-bit two's complement).
2. **32-bit overflow saturates silently.** A Type 15/14/17 value above 0xFFFFFFFF becomes
   0xFFFFFFFF; one below −0x80000000 becomes 0x7FFFFFFF. There is no message.
3. **Same-DAG rule (TR A-33, A-65: "the ureg may not be from the same DAG as Ia/Mb").**
   asm21k rejects same-DAG Type 3 postmodify transfers and stores. It accepts:
   - Type 3 **premodify reads** (`I1 = DM(M0, I0)`, `B1 = DM(M3, I2)`, `M12 = PM(M9, I10)`);
   - Type 15 **reads** (`I1 = DM(2, I0)`, `L7 = DM(0, I7)`).
   The TR states the rule without exceptions. a21000's exemption looks deliberate (`assemble.c`
   `instr_type3`), but neither manual documents it. The lab assembler should reject these forms.
4. TR A-65's example `DM(24,I5)=TCOUNT;` names a register that the 21065L tables lack
   (already noted for A8).

**No in-contract word disagrees with the TR.** That covers 733 in-contract corpus words,
67 neighbours, 58 kernel words and 16 TR-agreeing accepted negatives.

**Bit polarities.** Table A-5 gives U = 0 for premodify (no update) and U = 1 for postmodify
(update), and G = 0 for DAG1/DM, G = 1 for DAG2/PM. The type figures (A-34, A-36, A-64, A-66)
call D only "access type". Read = 0 / write = 1 is taken from the DMD/PMD rows of Table A-5;
g21k agrees on every word.

**Other observations.** Spellings are case-insensitive and spaces are optional, and `F4`
assembles the same as `R4`. `IF TRUE` gives COND 11111 in Types 3 and 4 but is a syntax
error on Types 14 and 17, which have no COND field. Expressions are evaluated:
`DM(I5, 1+1)` is the same as `DM(I5, 2)`. A DAG2 index or modify in DM, or a DAG1 one in
PM, is rejected ("Illegal data/program memory index/modify register").

## Contract v0.10 research: the shifter (OBS/TEST, 2026-12-28)

Inputs: main `5fe3799` (D-030), `include/lab/DOMAIN_V10.md`, `include/lab/contract_v10.hpp`,
`integration/kernels/V10-KERNELS.md`, TR Table B-6 (pp. B-63/B-64), the compute field layout
(p. B-1/B-2) and Type 6 (pp. A-39…A-41). Repro: `build/assemble_v10.sh` (TEST-RESULTS R16).
These are assembler conventions, not hardware behaviour.

**Kernels.** shifts, fields and bits assemble and link verbatim (0 errors, 0 warnings) into
54 words (19, 17, 18). None of the spellings the task flagged is rejected: `R5 = R5 OR FDEP
R4 BY 16:8`, `(SE)`, `BY 4:12` and `IF LT JUMP (PC, bits_neg), ELSE R6 = ASHIFT R0 BY R7`
(Type 9 `090212204607`, E = 1). 54/54 TR-decoded meanings match the listing.

**Field positions (TEST, 1625 corpus words).** Type 2 compute CU 21:20 = 10, OPCODE 19:12,
RN 11:8, RX 7:4, RY 3:0, with the Table B-6 opcodes exactly as printed; BTST has RN = 0.
Type 6 without access is 000 00010, COND 37:33, DATAEX 30:27, bits 39:38, 32:31, 26:22 = 0,
SHIFTOP 21:16, DATA 15:8, RN 7:4, RX 3:0. With access it is 100 0 I M COND G(32) D(31)
DATAEX DREG(26:23), G = 1 for PM and D = 1 for a write, as in v0.9. <bit6>:<len6> is
imm = len6 << 6 | bit6 in DATAEX:DATA (TR A-40 text); e.g. `BY 4:12` → imm 0x304.

**SHIFTOP = OPCODE[7:2] (OBS, HV-shiftop).** For all 15 in-scope ops, every Type 6 word
carries OPCODE[7:2] of the op's Table B-6 opcode, and every opcode has OPCODE[1:0] = 00
(`fixtures/shiftop_v10.tsv`). The TR names the field only ("Specifies the Shifter operation"),
so this stays OBS of asm21k. The six excluded ops (EXP, EXP (EX), LEFTZ, LEFTO, FPACK,
FUNPACK) have no immediate form, so no Type 6 word exists for them.

**DATAEX for data8 (OBS, HV-dataex).** asm21k takes the operand as an integer and writes its
low 12 bits into DATAEX:DATA (`asm/assemble.c:217` DATA = y & 0xFF, `:591`/`:599`
DATAEX = (y & 0xF00) >> 8), with no range check and no message. Inside −128…127 this is
exactly sext(DATA[7]) (DATAEX 1111 for negative values, 0000 otherwise), the reading
DOMAIN_V10 §1 adopts. Outside it the value wraps modulo 4096: 128…255 give DATAEX 0000 with
DATA[7] = 1 (the v0.10 decoder rejects them), 256…4095 set DATAEX bits, and 4096 or
0xFFFFFFFF wrap back to the words of `BY 0` and `BY -1`.

**Where asm21k and the TR disagree** (all outside v0.10; every case is in `asm21k_reject_v10.tsv`):
1. **data8 is not range-checked**; it wraps modulo 4096 into DATAEX:DATA (above). The TR says
   DATA is an 8-bit value and DATAEX is used only for the two 6-bit values.
2. **Negative bit6/len6 wrap modulo 64.** `y_tab.c:5258-5274` rejects only values > 63 ("Bit
   field specifier is out of range"), then masks each with 0x3F: `-1:8` is 63:8, `0:-64` is 0:0.
3. **`(EX)` on FEXT is silently dropped**: `FEXT R2 BY 8:8 (EX)` and `FEXT R2 BY R3 (EX)` give
   plain FEXT. Table B-6 has (EX) only on EXP.
4. **ELSE without a condition** on Type 9 and Type 11 with a shifter compute (as v0.6).
5. **TR A-39 example text** `IF GT R2=R6 LSHIFT BY 30, DM(I4,M4)=R0;` is a syntax error. The
   Table B-6 order `R2 = LSHIFT R6 BY 30` assembles (`892480001e26`). This is a TR typo.
6. **Assembler hangs**: `FEXT R2 BY 8`, `FDEP R2 BY 8` and `LSHIFT R2 BY` make a21000 print
   the syntax error in a loop (killed after 20 s).

**Agreements worth noting.** asm21k rejects every immediate shifter operand outside Type 6
(Type 9 ELSE, JUMP/CALL (PC, n), RTS), as TR p. B-63 requires ("instruction types must obtain
the y-input from the Register File"). OR forms need the same Rn on both sides; OR exists only
for LSHIFT, ASHIFT and FDEP; (SE) only for FDEP/FEXT; BTST takes no Rn. No in-contract word
disagrees with the TR (1555 corpus words, 70 neighbours, 54 kernel words, 13 accepted
negatives).

## G4 relocation reference: what asm21k relocates (OBS/TEST, 2026-12-28)

Inputs: main `289b9e3` (D-031), `include/lab/MODULE-PACKAGING.md` §1/§3. Sources: 25 original
synthetic files `fixtures/reloc/*.s` (6 `r*` forms, 19 `x*` spelling probes), linked with the
original stub `fixtures/reloc/link/` (seg_sync at 0x9000, ret_sync 0x8192, input<i> 0xC000 + 2i,
_out<j> 0xC010 + 2j, _priv 0xC018). Repro: `build/assemble_reloc.sh` (TEST-RESULTS R17); for any
other directory of `.s` (e.g. sharc-kc `--module`): `build/reloc_table.sh BUILD SRC OUT [LINK]`.
The reader `build/reloc_coff.py` is new code, independent of tools/module-inspector, the module
lane and `coff21k.py`; it is cross-checked against g21k `cdump` on every object. These are
assembler/linker conventions of a 1997 tool, not loader or hardware facts.

**Tables** (`fixtures/reloc_g4_*.tsv`; column layout in the `reloc_coff.py` docstring):
`status` (per source: ok/reject, warnings, message, link), `words` (every object word),
`relocs` (per relocation: word index, r_type, symbol, class, value, field bits/value, derived
addend, linked field, link check), `symbols` (COFF symbol table), `linked` (ld21k words).

**Relocation type per form (TEST, 121 relocations in 21 objects).**

| Form | r_type | Symbol named | Field in the object |
|---|---|---|---|
| Type 14 `DM(sym ± k)` load/store, Type 15 `DM(sym ± k, Ia)` load/store | 3 R_ADDR32 (bits 31:0) | the symbol written | k for an extern; sym.value + k for a defined one |
| Type 17 `R/I/M/L/B = sym ± k` | 3 | as above | as above |
| `MODIFY(I7, sym)` (word `16…`) | 3 | as above | as above |
| Type 8 absolute `JUMP/CALL sym ± k` (with IF, (DB)) | 2 R_ADDR24 (bits 23:0) | extern, or the **label itself** (C_STAT, or C_EXT if `.GLOBAL`), never `sync` unless written | k, or label value + k |
| Type 14/15 `PM(sym)`, `PM(sym, I15)` | 2 (24-bit) | the symbol | k |
| Type 8 `JUMP/CALL (PC, lbl)`, Type 12 `DO lbl UNTIL LCE` (internal) | **6 R_PCRLONG** | the label | **label value (absolute object word), not the relative offset** |
| Type 8 `(PC, ext)`, `DO ext UNTIL LCE` | 6 | the extern | k (0) |
| Type 9 `IF c JUMP (PC, lbl), compute` (6-bit) | none | — | resolved by a21000: lbl − own address |
| DM `.VAR p = sym ± k` | 4 R_ADDR_VAR (DM word bits 39:8) | the symbol | sym.value + k |

Source of the rule (OBS, `asm/action.c` :749-760, :789-799, :827-837, :900-915, `asm/reloc.c`
:41-90): each routine adds `symbol->value` (0 for an undefined name) to the constant already in
the field and calls `make_reloc` with the symbol itself, so a relocation always names the
referenced symbol, never the section symbol. `reloc_pc_rel_short` (:864-880) has no
`make_reloc`.

**ld21k model (TEST, 118/118 linked relocations `agree`; x06 does not link).** linked field = S + addend (types
2, 3, 4) and S + addend − address of the word (type 6), S = the symbol's linked address, modulo
the field width; no other bit changes; unrelocated words are unchanged. For a defined symbol
the object field already holds sym.value + k, i.e. MODULE-PACKAGING §1's reading "field =
addend for an undefined symbol, sym.value + addend for a defined one" holds for asm21k objects.

**Numbering quirk (OBS/TEST).** s_vaddr, r_vaddr and defined symbol values are a running word
count over all preceding sections of the object, both spaces: in r04 (DM `seg_dmda` of 8 words
first) `seg_sync` starts at 8, `sync` = 8 and every internal field is +8; in r03 the second PM
section starts at 0x1F and `other` = 0x20. With seg_sync as the only (or first) section, values
are section offsets.

**Addend range (TEST, r06).** 24-bit fields wrap modulo 2^24 silently (`ret_sync + 0x1000000`
→ 0, also for `sync + 0x1000000`). 32-bit fields wrap for −2^31 − 1 … 2^32 − 1
(`_priv − 0x80000001` → 0x7FFFFFFF), but `_priv + 0x100000000` **saturates** to 0xFFFFFFFF
(as v0.9 finding 2). ld21k does not check overflow (`_priv + 0x7FFFFFFF` links to 0x8000C017).

**Spellings.** Accepted as expected: `1 + sym`, `-1 + sym`, `sym + 1 + 2`, `sym + (-1)`,
`sym - 1 - 1`. **Rejected** (4): sum of two symbols ("Cannot add two symbols"), `sym * 2`
("Cannot multiply a symbol"), `DM(I7, sym)` and `IF TRUE R0 = DM(sym, I7)` ("Relative
displacement must be a constant": the 6-bit Type 4 field takes no symbol). **Silently accepted
without a relocation** (wrong code, no message): extern difference `DM(_priv - input0)` → 0;
`LSHIFT R1 BY _priv` → data8 1; `LCNTR = _priv` → count 0; `IF EQ JUMP (PC, ret_sync),
compute` (Type 9 to an extern) → RELADDR = 0 − own address (0 here); forward label difference
`lab_d - lab_c` → 0 (backward `lab_b - lab_a` → 1, correct). **Undeclared names** become
externs silently (C_EXT, relocated); only ld21k fails ("Undefined symbols encountered").
Unused `.EXTERN` names do not appear in the symbol table.

**Same behaviour on the A8 absolute kernels (TEST, not committed).** `reloc_table.sh` on
`experimental/llvm-sharc/expected/*.s` (33 files): 33 ok, 46 relocations: 33 `JUMP ret_sync`
type 2, 2 internal absolute JUMPs type 2 against their labels, 11 DO ends type 6.

## Contract v0.11 MODE1 stores: asm21k OBS encodings (OBS/TEST/DOC, 2026-12-28)

Inputs: main `8801cce` (D-033), `include/lab/DOMAIN_V11.md` §1, `include/lab/contract_v11.hpp`;
TR p. A-63 (Type 14), pp. A-65/A-66 (Type 15), Table A-5 (pp. A-19…A-22), Table A-9 (p. A-25),
read from `pdftotext -layout` of `~/sharc-manuals/…65L_book_tr.pdf`. Sources: 33 original
one-probe files `fixtures/v11/*.s` (`m*` the contract forms, `c*` neighbours, `x*` TR-excluded
spellings), assembled with `asm21k -pp` + `a21000 -adsp21060` and linked with `ld21k` against the
G4 stub `fixtures/reloc/link/` (seg_sync 0x9000, `_out0` = 0xC010). Repro: `build/assemble_v11.sh`
(TEST-RESULTS R19). Tables: `fixtures/v11_mode1_{status,words,relocs,symbols,linked}.tsv`
(`reloc_coff.py` layout) and `v11_mode1_fields.tsv` (`build/v11_mode1.py`: TR-only field decode
of every word plus the `tr_check.py` word).

**Words (OBS of asm21k; the linked word where relocated).**

| Text | Word | Type | G | D | I | UREG |
|---|---|---|---|---|---|---|
| `DM(0xC106)=MODE1;` | `117b0000c106` | 14 | 0 DM | 1 write | – | 0x7B MODE1 |
| `DM(0xC106,I7)=MODE1;` | `af7b0000c106` | 15 | 0 DM | 1 write | 7 | 0x7B MODE1 |
| `DM(0,I0)=MODE1;` | `a17b00000000` | 15 | 0 | 1 | 0 | 0x7B |
| `DM(0xFFFFFFFF,I7)=MODE1;` | `af7bffffffff` | 15 | 0 | 1 | 7 | 0x7B |
| `DM(_out0,I7)=MODE1;` | object `af7b00000000`, linked `af7b0000c010` | 15 | 0 | 1 | 7 | 0x7B |
| `DM(_out0)=MODE1;` | object `117b00000000`, linked `117b0000c010` | 14 | 0 | 1 | – | 0x7B |
| `DM(_out0+1,I7)=MODE1;` | object `af7b00000001`, linked `af7b0000c011` | 15 | 0 | 1 | 7 | 0x7B |
| `DM(0xC106)=MODE2;` | `117a0000c106` | 14 | 0 | 1 | – | 0x7A MODE2 |
| `DM(0xC106)=ASTAT;` | `117c0000c106` | 14 | 0 | 1 | – | 0x7C ASTAT |
| `DM(0xC106,I7)=R1;` | `af010000c106` | 15 | 0 | 1 | 7 | 0x01 R1 |
| `MODE1=DM(0xC106);` | `107b0000c106` | 14 | 0 | 0 read | – | 0x7B |
| `MODE1=DM(0xC106,I7);` | `ae7b0000c106` | 15 | 0 | 0 read | 7 | 0x7B |
| `PM(0xC106)=MODE1;` | `137b0000c106` | 14 | 1 PM | 1 | – | 0x7B |
| `PM(0xC106,I8)=MODE1;` | `b17b0000c106` | 15 | 1 PM | 1 | 0 (I8) | 0x7B |
| `DM(I7,M7)=MODE1;` | `5ffebd800000` | 3 (U 1, M 7, COND 31, G 32, D 31, UREG 30:23) | 0 | 1 | 7 | 0x7B |
| `MODE1=0x00010000;` | `0f7b00010000` | 17 | – | – | – | 0x7B |
| `DM(5,I7)=MODE1;` | `af7b00000005` | 15 (not Type 4: Type 4 is dreg only) | 0 | 1 | 7 | 0x7B |

`DM(0xC106,Ik)=MODE1;` for k = 0…7 gives `a17b…`, `a37b…`, …, `af7b0000c106`: bits 43:41 = k.
Lower-case and spaced spellings give the same words.

**Relocation.** `DM(_out0,I7)=MODE1;` (and `DM(_out0)=MODE1;`) carry one relocation: r_type 3
`R_ADDR32` against the C_EXT undefined `_out0`, field bits 31:0 = the addend (0; `_out0+1` → 1),
ld21k writes `_out0` + addend there (link_check agree). This is the same rule as R17 for every
other Type 14/15 data field; the UREG and the upper bits are not touched.

**Field decode against the TR (DOC, TEST).** Type 14 (A-63): 47:45 `000`, 44:42 `100`, G 41,
D 40, UREG 39:32, ADDR 31:0. Type 15 (A-65/A-66): 47:45 `101`, G 44, I 43:41, D 40, UREG 39:32,
DATA 31:0. Table A-5: G 0 = DAG1 / data memory; D has no entry of its own, DMD/PMD give
0 = read, 1 = write. Table A-9 (p. A-25): MODE1 = group 0111, register 1011 = 0x7B (MODE2 0x7A,
ASTAT 0x7C). **asm21k agrees with the TR on every field of every word (33/33 decoded; 28/28
words that `tr_check.py` can build are equal, 0 disagree).** The words agree with DOMAIN_V11 §1
and `contract_v11.hpp` (Type 14/15, G = DM, write, UREG 0x7B). There is nothing to stop on.
The TR's own Type 14 example is `DM(temp)=MODE1;` (A-63).

**asm21k rejects what the TR excludes** (10 probes, no object written): `DM(…,I8)=MODE1` and
`DM(…,I15)=MODE1` ("Illegal data memory index register"), `PM(…,I7)=MODE1` ("Illegal program
memory index register"), `IF EQ DM(0xC106)=MODE1` and the two compute forms (syntax error),
`IF EQ DM(5,I7)=MODE1` and `DM(I7,0xC106)=MODE1` ("Illegal data file register": Type 4 takes a
dreg only, and the TR has no ureg postmodify-immediate form), `DM(0xC106,M7)=MODE1` and
`… (DB)` (syntax error).

**asm21k accepts what the TR excludes** (silently, 0 warnings, all link):
1. Operands above 2³²−1 **saturate** to 0xFFFFFFFF: `DM(0x100000000)=MODE1` and
   `DM(0x10000C106)=MODE1` → `117bffffffff`; the Type 15 forms → `af7bffffffff`. TR A-63/A-65:
   0 … 2³²−1. Cause (OBS): the lexer reads hex with `sscanf("%lx")` into a 32-bit `long`
   (`asm/lex_yy.c:134`), and the ILP32 glibc conversion saturates. So a wrapped address is not
   possible, but an out-of-range one silently becomes the top word of DM.
2. Negative operands are two's complement: `DM(-1)=MODE1` → `117bffffffff`, `DM(-1,I7)=MODE1`
   → `af7bffffffff`. TR: addresses and modifiers 0 … 2³²−1. For Type 15 this equals the
   mod-2³² modifier of DOMAIN_V9/V11 (premodify, address = I + data32 mod 2³²), so it is a
   spelling extension, not a different encoding. For Type 14 a negative absolute address is
   not TR syntax.
3. Nothing the TR allows is rejected by asm21k among these forms (loads, PM, Type 3, Type 17
   included).

**For the lab assembler and decoder.** Emit the words above. Reject `DM(<addr>)` / `DM(<data>,
Ia)` operands outside 0 … 2³²−1 (or, for Type 15, −2³¹ … 2³²−1 if the v0.9 two's-complement
spelling is kept), since asm21k will not catch them. The decoder classifies `107b…`/`ae7b…`
(MODE1 loads), `137b…`/`b17b…` (PM), `5ffebd800000` (Type 3) and `0f7b…` (Type 17) as
`unsupported` per DOMAIN_V11 §1. MODE2/ASTAT stores (`117a…`, `117c…`) are "every other system
register in a Type 14/15 transfer": `unsupported`.

**Evidence.** Words, rejects, relocations and saturation: OBS of g21k asm21k/a21000/ld21k (route
2), TEST (two fresh runs byte-identical, `research.g21k.v11.*`). Field positions and Table A-9:
DOC (TR, pdftotext layout, U1). The saturation cause is OBS of the g21k lexer plus the host C
library, so another route (LP64) could behave differently; it was not run. No execution of a
MODE1 store is evidenced here (no simulator, no hardware).

## Probe-ext (D-040, PROBE-EXT.md P1–P5): asm21k OBS encodings (OBS/TEST/DOC, 2026-12-29)

Inputs: `coord/t3r3` `27281e1` (`include/lab/PROBE-EXT.md`, D-040); TR pp. A-33 (Type 3), A-42
(Type 7), A-48…A-51 (Type 9), A-60 (Type 13), A-63 (Type 14), A-65 (Type 15), Tables A-5/A-9 and UM
Table 3-4, from `pdftotext -layout` of `~/sharc-manuals/…65L_book_tr.pdf`. The lab assembler lane's
files were not read, and lab-asm was not run. Sources: 108 original probes `fixtures/probe_ext/*.s`,
written by `build/gen_probe_ext.py` (`p1_`…`p5_` the forms, `c_` TR-valid neighbours, `x_`
negatives with one text per file). They were assembled with g21k `4a1ac30113973f051941b1b6a4645f8eb1622011`
(route-2 build, `asm21k -pp K.s`, then `a21000 -adsp21060 -l -o K.obj K.is`) and linked with
`ld21k -a reloc_lab.ach` against the G4 stub `fixtures/reloc/link/` (seg_sync 0x9000, `_out0` =
0xC010, `ret_sync` = 0x8192). The steps are in `build/reloc_table.sh`, and the repro is
`build/assemble_probe_ext.sh` (TEST-RESULTS R20).

The tables are `fixtures/probe_ext_{status,words,relocs,symbols,linked}.tsv` (the `reloc_coff.py`
layout, the same as `v11_mode1_*`), `probe_ext_fields.tsv` (`build/probe_ext.py`, which decodes every
word from TR bit positions alone, adds the `tr_check.py` word and reports reserved bits as `rsv`) and
`probe_ext_departures.tsv` (one row per neighbour or negative text, with a class).

**Result:** there are **261 form rows**: P1 72, P2 52, P3 64, P4 48 and P5 25. **All 261 are equal to the lane's
TR encoder (0 DISAGREE), and none sets a reserved bit.** The P1 anchors (`DM(0xC106)=ASTAT;` →
`117c0000c106`, and the MODE1 rows) are equal to `v11_mode1_words.tsv`.

**Field layout produced (linked words; COND codes from UM Table 3-4: EQ 0, LT 1, LE 2, NE 16, GE 17,
GT 18, TRUE 31):**

| Form | Layout as emitted | Examples |
|---|---|---|
| P1 Type 14 `DM(<addr32>) = S` | `000 100` G=0 D=1 UREG(39:32) ADDR(31:0) → `11 uu aaaaaaaa` | `DM(0xC106)=STKY;` `117e0000c106`; `DM(_out0+1)=LCNTR;` object `116800000001`, linked `11680000c011` |
| P1 Type 15 `DM(<data32>, Ia) = S` | `101` G=0 I(43:41) D=1 UREG DATA → first byte `a1 + 2·a` | `DM(0xC106,I7)=LCNTR;` `af680000c106`; `DM(_out0+3,I1)=CURLCNTR;` linked `a3670000c013` |
| UREG of S (Table A-9) | ASTAT 0x7C, STKY 0x7E, CURLCNTR 0x67, LCNTR 0x68 | |
| P2 Type 9 `IF c JUMP (PC, n), cop` | `000 01001` B=0 A=0 COND(37:33) RELADDR(32:27) J=0 E=0 CI=0 bit 23=0 COMPUTE(22:0) | `IF EQ JUMP (PC, 5), R1 = R2 + R3;` `090028001123`; `IF GT … LSHIFT R2 BY R3` `092428200123`; `IF GE JUMP (PC, 31), F1=F2+F3` `0922f8081123`; `IF LT JUMP (PC, -32), …` `090300001123` |
| P2 with a label | RELADDR = label − address of the jump itself, **resolved at assembly, no relocation** | `back2` at −2 → `0901f0001123`; `lo32`/`hi31` at −32/+31 are accepted |
| P3 Type 7 `MODIFY (Ia, Mb)` | `000 00100` bit 39 = 0, G(38)=0, COND=31, I(32:30), M(29:27), 26:23 = 0, COMPUTE = 0 → `043e…` | `MODIFY (I0, M0);` `043e00000000`; `MODIFY (I3, M5);` `043ee8000000`; `MODIFY (I7, M7);` `043ff8000000` |
| P4 Type 3 `IF c Rn = DM(Ia, Mb)` / `IF c DM(Ia, Mb) = Rn` | `010` U=1 I M COND G=0 D(31) (0 load, 1 store) UREG(30:23)=Rn COMPUTE=0 | `IF EQ R0 = DM(I0, M0);` `500000000000`; `IF NE DM(I1, M2) = R5;` `52a082800000`; `IF GT R15 = DM(I7, M7);` `5fe407800000` |
| P5 Type 13 `DO lbl UNTIL c` | `000 01110` bits 39:38 = 0, TERM(37:33), 32:24 = 0, RELADDR(23:0) | `DO e_ne_8 UNTIL NE;` object `0e2000000011` (R_PCRLONG), linked `0e2000000008`; `DO far40 UNTIL GT;` linked `0e2400000028` |

- **P1 relocation:** as in v0.11. All 16 symbolic rows carry r_type 3 `R_ADDR32`, field 31:0,
  against the C_EXT `_out0`, with the addend in the field. Every link_check agrees.
- **P5 relocation:** as do_lce (v0.7, G4). The object field holds the label's **section offset**
  (absolute), with an internal `R_PCRLONG` (6), and ld21k subtracts the DO's own address. All 25
  link_checks agree. PROBE-EXT says "PC-relative labels resolved at assembly", but asm21k resolves
  **P2** labels at assembly and leaves **P5** labels to the linker. The linked words are what the TR
  defines (TR A-60: "relative to the DO LOOP instruction address"). The object words differ, and a
  lab-asm that resolves P5 at assembly will match asm21k's **linked** word, not its object word.
- **Spelling:** asm21k accepts lower case and spaces (`c_p1_spelling`). The TR order is compute
  *first* for Type 7 and Type 3 (`IF EQ R2 = R3 + R4, R1 = DM(I0, M0);`, `R1 = R2 + R3, MODIFY (I1, M2);`,
  and both assemble). asm21k rejects compute-after spellings with "Syntax Error", and the TR does
  not allow them either.
- **Neighbours (TR-valid, outside PROBE-EXT; all equal to the TR word):**
  - COND TRUE `JUMP (PC, 5), R1 = R2 + R3;` gives `093e28001123`;
  - ELSE gives E=1, as `09002a001123`;
  - (DB) and (LA) give J and A;
  - SV, NOT SZ and AC give COND 7, 24 and 3;
  - `IF EQ JUMP (PC, 5);` without a compute is **Type 8** `070000000005`, not Type 9;
  - DAG2 `MODIFY (I8, M8);` gives G=1, as `047e00000000`;
  - `IF GT MODIFY (I7, M1);` gives `0425c8000000`;
  - premodify `IF EQ R1 = DM(M0, I0);` gives U=0, as `400000800000`;
  - `IF GT DM(I4, M5) = ASTAT;` gives `5964be000000`;
  - PM/DAG2 Type 3 gives G=1;
  - `DO … UNTIL LCE / FOREVER / SV / NOT AC` gives TERM 15, 31, 7 and 19;
  - a backward label gives RELADDR −1, and a self label gives 0;
  - `DO (PC, 0x7FFFFF)` and `DO (PC, -8388608)` assemble;
  - the P1 loads (`ASTAT=DM(0xC106);` `107c0000c106`) give D=0.

**Departures and surprises (OBS; `probe_ext_departures.tsv`, pinned by `research.g21k.probeext.findings`):**

1. **Decimal operands ≥ 2³¹ saturate to 0x7FFFFFFF, although they are in the TR range.** This is
   VALUE-DIFFERS and is **new**: v0.11 left it unprobed. `DM(2147483648)=STKY;` gives `117e7fffffff`,
   where the TR value is 0x80000000. `DM(4294967295,I0)=ASTAT;` gives `a17c7fffffff`, where the TR
   value is 0xFFFFFFFF. The cause is the `atol` path on the ILP32 build (`asm/lex_yy.c:146`, noted in
   v0.11). Hex spellings are exact.
2. **Hex operands > 2³²−1 saturate to 0xFFFFFFFF** (Type 14 and Type 15, as in v0.11):
   - `DM(0x100000000)=ASTAT;` gives `117cffffffff`;
   - `DM(0x10000C106)=CURLCNTR;` gives `1167ffffffff`;
   - `DM(0x100000000,I3)=LCNTR;` gives `a768ffffffff`.
3. **A negative Type 14 address is accepted** as two's complement: `DM(-1)=STKY;` gives
   `117effffffff`. A negative Type 15 DATA is the mod-2³² modifier (`DM(-1,I5)=CURLCNTR;`
   `ab67ffffffff`, equal to the TR word). However, **`DM(-2147483649,I6)=ASTAT;` gives `ad7c80000001`**:
   the magnitude saturates to 2³¹−1 and is then negated, so the result is neither a wrap nor a
   rejection.
4. **P2 numeric RELADDR outside −32…31 wraps silently, mod 64:**
   - `(PC, 32)` gives −32 (`090100001123`);
   - `(PC, -33)` gives +31 (`0920f8001123`);
   - `(PC, 0x100)` gives 0 (`090200081123`).
   A **label** out of range is rejected ("PC relative short branch is out of range", at +32 and −33).
5. **P2 to an extern or an undeclared label gives RELADDR 0, with no relocation and no message:**
   - `IF EQ JUMP (PC, ret_sync), …` gives `090000001123` (as G4 x15);
   - `IF EQ JUMP (PC, nowhere), …` gives the same word, **and links**.
   The result is a silently wrong word.
6. **ELSE without IF is accepted:** `JUMP (PC, 5), ELSE R1 = R2 + R3;` gives `093e2a001123` (E=1,
   COND TRUE). TR A-48 requires a condition.
7. **P5 `(PC, n)` outside the signed 24-bit range wraps:** `DO (PC, 0x800000) UNTIL EQ;` gives
   `0e0000800000` (−2²³), and `DO (PC, -8388609) UNTIL NE;` gives `0e20007fffff`.
8. **Undeclared names become implicit externs; only ld21k fails.** `DO nowhere UNTIL EQ;` gives
   `0e0000000000` with R_PCRLONG against `nowhere`. `MODIFY (I0, M16);` is read as **Type 19
   `MODIFY (I0, <symbol M16>)`**, giving `160000000000` with R_ADDR32 against `M16`. Both assemble
   with 0 warnings.
9. **A label spelled like a register hangs a21000.** `b0:` (base register B0) gives "Syntax Error b0:",
   and a21000 then loops until the 20 s timeout. This is status `hang`, and the probe is `x_label_regname`.
10. **Diagnostics are odd but correct.** `IF EQ DM(0xC106,I7)=LCNTR;` gives "Illegal data file register",
    and `DM(I2,0xC106)=STKY;` gives the same message. `IF EQ DM(0xC106)=ASTAT;` gives "Syntax Error".
11. **No TR-valid form tried is rejected** (REJECTED-TR-VALID 0). The 24 rejects are all forms the TR
    excludes:
    - DAG mixes, DM with I8 and PM with I0/I7;
    - I16/M16 as index, R16 and `MODIFY (M0, I0)`;
    - IF on Type 14/15 and a compute on Type 15;
    - an immediate shifter op in a Type 9 cop;
    - a data access in Type 9 without ELSE;
    - unknown conditions;
    - P2 labels out of range;
    - compute-after spellings.

**Lane tooling note:** `tr_check.py` builds `IF EQ DM(<addr32>) = ureg` as a Type 14 word and drops
the IF. `probe_ext.py` adds that check (Type 14/15/19 have no COND field), together with the TR A-63
negative-address check, the TR A-60 24-bit DO range and a Type 7 builder for `IF c compute, MODIFY`.
`tr_check.py` itself is unchanged, so every older table regenerates byte-identically.

**Consequences for lab-asm `--probe-ext`:**
- range-check `<addr32>`, `<data32>`, `<reladdr6>` and `<reladdr24>` itself, and reject the
  operands asm21k saturates or wraps (items 1–4 and 7);
- reject undeclared labels (items 5 and 8);
- compare P5 against asm21k's linked word.

**Evidence:**
- words, relocations, rejects and departures: OBS/TEST of g21k (route 2, two fresh runs
  byte-identical);
- field positions: DOC (TR, pdftotext layout, U1);
- the cause of item 1: OBS of the lexer on ILP32.

Execution of any probe-ext form is **not** evidenced by this lane.

## Probe-ext IRQ stores (D-045, PROBE-EXT.md P1 for IMASK, IRPTL, IMASKP): asm21k OBS encodings (OBS/TEST/DOC, 2026-12-30)

Inputs: main `7b5583a` (`include/lab/PROBE-EXT.md`, P1 extended by D-045); TR Table A-9 (p. A-26), Type 14
(opcode figure p. A-63) and Type 15 (syntax p. A-65, opcode figure p. A-66; the D-040 section above cites
A-65 for both), from `pdftotext -layout`. The assembler lane's files were not read, and lab-asm was not run.
Sources: 22 original probes `fixtures/probe_ext_irq/*.s` written by `build/gen_probe_ext_irq.py`, assembled and
linked exactly as D-040 (route 2, G4 stub, `_out0` = 0xC010; repro `build/assemble_probe_ext_irq.sh`,
TEST-RESULTS R21). New: `build/threeway.py` takes every PM word three ways (our COFF reader, g21k `cdump`, the
a21000 `-l` listing) into `fixtures/probe_ext_irq_threeway.tsv`.

**Result:** 87 P1 form rows (3 registers × (7 Type 14 + 16 Type 15 with I0…I7 at 0x1 and 0xC106 + 6 Type 15
offsets/symbols)). **All 87 equal the lane's TR encoder and an independent bit assembly in
`tests/check_probe_ext_irq.py` (0 DISAGREE, no reserved bit). All 111 words agree three ways.**

| Text | asm21k word (OBS) |
|---|---|
| `DM(0xC106)=IRPTL;` | `11790000c106` |
| `DM(0xC106)=IMASK;` | `117d0000c106` |
| `DM(0xC106)=IMASKP;` | `117f0000c106` |
| `DM(0x0000C10E)=IRPTL;` / `=IMASK;` / `=IMASKP;` | `11790000c10e` / `117d0000c10e` / `117f0000c10e` |
| `DM(0x1,I7)=IRPTL;` | `af7900000001` |
| `DM(0x1,I7)=IMASK;` | `af7d00000001` |
| `DM(0x1,I7)=IMASKP;` | `af7f00000001` |
| `DM(_out0)=IMASK;` | object `117d00000000`, R_ADDR32 `_out0`, linked `117d0000c010` |

- UREG (Table A-9, group 0111): IRPTL 0x79, IMASK 0x7D, IMASKP 0x7F. Layout as the D-040 P1 rows: Type 14
  `11 uu aaaaaaaa`, Type 15 first byte `a1 + 2·a`.
- Relocation: the 12 symbolic rows carry R_ADDR32, field 31:0, addend in the field; every link_check agrees.
- Neighbours (all equal to the TR word): the ASTAT/STKY anchors equal `probe_ext_words.tsv` and the MODE1 rows
  equal `v11_mode1_words.tsv`; the loads (not P1) give D=0 (`IRPTL=DM(0xC106);` `10790000c106`,
  `IMASK=DM(0x1,I7);` `ae7d00000001`); PM forms give G=1; USTAT1/USTAT2/MODE2 give 0x70/0x71/0x7A; lower case
  is accepted.
- Departures: only `DM(0x100000000)=IMASK;` → `117dffffffff` (hex saturation, as D-040). The 7 other
  negatives are rejected, as the TR excludes them (IF on Type 14/15, I8 with DM, I7 with PM, compute on Type 15,
  postmodify spelling, `IMASKX`).
- Not shown: what a store of these registers reads at run time (latch timing, IMASKP nesting); that is hardware.

## IF SZ / IF NOT SZ (D-051, DOMAIN_V16 s.2): asm21k OBS words (OBS/TEST/DOC, 2026-12-30)

Sources: 40 original one-line probes `fixtures/v16sz/*.s` written by `build/gen_v16sz.py`. The 28 table texts are the
`text` column of the assembler lane's `assembler/V16_SZ_WORDS.tsv` (its `word` column was read only after this
table was produced); 12 controls are IF EQ / IF NE / IF NOT SV twins. Repro `build/assemble_v16sz.sh` (route 2,
no link); table `fixtures/v16_sz_words.tsv`.

- **No dialect adaptation:** asm21k accepted every text verbatim (`asm_text` = `text`). g21k knows SZ as COND 0x08
  and NOT SZ as 0x18 (`binutils/include/opcodes.h` `COND_NOT_SZ 0x18L`, `asm/token_init.c` `SZ`), matching UM
  Table 3-4 / TR Table A-2 (DOC).
- **26/26 pos words equal lab-asm's** (Types 2 ALU and shifter, 6, 8 absolute and PC-relative JUMP/CALL with and
  without (DB), 11 RTS incl. (DB) and ELSE, 9 with compute and ELSE, 3 conditional DM load/store).
  E.g. `IF SZ R5 = PASS R6;` `011000021560`, `IF NOT SZ R5 = PASS R6;` `013000021560`,
  `IF NOT SZ CALL (PC, 3), ELSE R1 = R2 - R3;` `09b01a002123`.
- **Negatives (data; contract v0.16 refuses both):** asm21k accepts `DO end1 UNTIL SZ;` as Type 13 with TERM 0x08
  (`0e1000000000`, `end1` an undeclared name made an implicit extern, R_PCRLONG) and `IF SV R5 = PASS R6;` with
  COND 0x07 (`010e00021560`).
- Controls: each IF EQ/NE/NOT SV word differs from its SZ twin in bits 37:33 only (EQ 0x00, NE 0x10, NOT SV 0x17).
- Not shown: when sz is set or cleared at run time (DOMAIN_V16 s.2: known only after BTST); that is hardware.

## Contract v0.17 MODE1 load and BIT SET/CLR MODE1 (D-053, DOMAIN_V17 s.1): asm21k OBS words (OBS/TEST/DOC, 2026-12-31)

Sources: 33 original one-line probes `fixtures/v17mode1/*.s` written by `build/gen_v17mode1.py` (10 pos contract
forms, 12 enc other masks, 3 ref v0.11 stores, 8 neg out-of-scope forms). Repro `build/assemble_v17mode1.sh`
(route 2, `--network none`, no link); table `fixtures/v17_mode1_words.tsv`.

- **All 33 assembled verbatim, 0 warnings, 0 relocations; 33/33 equal the lane's TR-only encoder** (`tr_check.py`).
- `MODE1 = DM(<addr32>);` is Type 14 with G 0, D 0 (read), UREG 0x7B: `107b` followed by the 32-bit address
  (`MODE1 = DM(0xC106);` `107b0000c106`, `0x0` `107b00000000`, `0xFFFFFFFF` `107bffffffff`).
- `BIT SET MODE1 <m>;` = `140b` followed by m, `BIT CLR MODE1 <m>;` = `142b` followed by m, for every mask tried
  (0, 1, 0x1000, 0x14FC, 0x10000, 0x80000000, 0xA5A5A5A5, 0x5A5A5A5A, 0xFFFFFFFF; the spelling `0x10000` gives the
  same word as `0x00010000`). The encoding does not depend on the mask.
- **Type 18 fields (TR pp. A-71/A-72, rendered page):** 47:45 000, 44:40 10100, BOP 39:37, bit 36 an unlabelled
  blank field, SREG 35:32, DATA 31:0. asm21k writes `bop << 5 | sreg & 0xF` into bits 39:32
  (`asm/assemble.c` `instr_type20`), so bit 36 is always 0, as the TR figure has it.
- **BOP (TR p. A-19):** Set 000, Clear 001, Toggle 010, Test 100, XOR 101. asm21k uses the same codes
  (`140b`, `142b`, `144b`, `148b`, `14ab` for MODE1).
- **SREG for MODE1 = 0xB** (MODE2 = 0xA). TR p. A-19 gives SREG as "0–15 (see Universal Register Codes on page
  A-24)"; the system registers are column 0111 of Table A-9 (p. A-26), where MODE1 is row 1011, so SREG is the
  low nibble of the MODE1 UREG 0x7B. The TR does not state this nibble rule in words: it is the reading the 4-bit
  field and the A-24 reference allow, and asm21k agrees with it (also for ASTAT 0xC and STKY 0xE, R1 fixtures).
- Neg fixtures (the decoder must answer `unsupported`): `BIT TGL MODE1 0x00010000;` `144b00010000`,
  `BIT TST …` `148b00010000`, `BIT XOR …` `14ab00010000`, `BIT SET MODE2 …` `140a00010000`, `BIT CLR MODE2 …`
  `142a00010000`, `MODE1 = DM(0xC106, I7);` `ae7b0000c106` (Type 15), `MODE1 = 0x00010000;` `0f7b00010000`
  (Type 17), `MODE1 = PM(0xC106);` `127b0000c106` (Type 14, G 1).
- Not shown: the effect latency of a MODE1 write and the rounding it selects (DOMAIN_V17 s.3, HV-rnd32-*).

## Remaining uncertainty

- Everything rests on A-1 and A-4 (ISA-COMPATIBILITY, last section).
- U1–U3 in TEST-RESULTS: TR field positions for Type 6 DATAEX and Type 19 I come from pdftotext layout, and the checker's coverage is limited.
- The licence status of the ADI–FSF agreement is unconfirmed (LICENSE-REVIEW).
- v0.6: g21k confirms only the encoding. Whether a parallel compute runs under a false condition (HV-par), the return address and PC-stack behaviour are not shown by any assembler output.
- v0.7: g21k confirms only the Type 12 encoding. Loop sequencing, the counter decrement at e − 2, nesting limits and the n = 0 / n > 0xFFFF behaviour are hardware (HV-lcnt) and are not shown by any assembler output.
