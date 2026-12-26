# g21k licence review

Lane lab/g21k, 2026-12-26. Scope: sergev/g21k @ `4a1ac30`. This is an
engineering survey, not legal advice. Evidence class OBS (file contents at
the pinned commit); quotations are verbatim.

## Statements found

| Where | Statement | Applies to |
|---|---|---|
| `binutils/README` "COPYRIGHT" | "These source files have been licensed under the GPL in accordance to an agreement between Analog Devices and the Free Software Foundation … Copyright (c) 1991-1997 Analog Devices, Inc. … either version 2 of the License, or (at your option) any later version." | the binutils tarball as a whole |
| `binutils/COPYING`, `gcc/COPYING` | GNU GPL version 2, June 1991 (full text) | package level |
| `binutils/Makefile`, `make.def`, `asm/Makefile`, `cdump/Makefile`, `lib/Makefile`, … | "Copyright (c) 1991-1997 Analog Devices, Inc. / Copyright (c) 1999 Egil Kvaleberg … GPL … version 2 … or (at your option) any later version" | the per-directory build units |
| `binutils/lib/release.c:13,17` | `copyright_notice[] = "Copyright (c) 1991-1997 Analog Devices, Inc."`, `license_notice[] = "This is free software licensed under the GNU General Public License."` | printed by every tool at run time |
| `binutils/g21k-binutils.spec.in` | `Copyright: GPL` | RPM metadata |
| **`binutils/include/elf_sharc.h:7`, `elf_sh.h`** | **"Copyright (c) 1996 Analog Devices Inc., All Rights Reserved"** (SourceSafe headers, "Mainline/DebugTools/SHARC (3.3 Release)") | these two headers only |
| other binutils `.c/.h` (≈200 files) | No per-file licence text. Most carry only an SCCS id (`@(#)… 1.8 3/21/91`), and two others carry an ADI copyright line | covered by the README/Makefile grant |
| `binutils/asm/y_tab.c`, `lex_yy.c` | Generated yacc and lex output. The grammar (`.y`) and lexer (`.l`) sources are absent: `asm/Makefile` says "y_tab.c is auto-generated, but I think we don't have the source for it" | GPL "preferred form for modification" question, see Q2 |
| `gcc/g21k/config/21k/21k.c`, `21k.h` | "Copyright (C) 1990 Free Software Foundation … GNU General Public License … either version **1**, or (at your option) any later version" | the SHARC backend (21k.c, 21k.h) |
| `gcc/g21k/config/21k/21k.md` | no notice | package `gcc/COPYING` (GPL-2) |
| `gcc/g21k/gmon.c` (BSD-4-clause UC Regents), `enquire.c` (Pemberton, custom), `floatlib.c` (Pipeline Associates, "All rights reserved" plus permission text) | third-party notices inside the compiler tree | not used by `cc1` targets we build. `floatlib.c` is not linked into `cc1` (OBS: absent from `make-cc1.log`) |

The ADI–FSF agreement cited in the README is **not independently
confirmed**. A Task 5 web search found no ADI or FSF statement, only the
g21k README itself and a 2002 gcc-help post saying "based on what is released
under GPL by ADI". ADI distributed these files from its own FTP site with GPL
text attached (`gcc/README`, Kvaleberg page captures from 2000 to 2004). This
is consistent with a deliberate GPL release, but it is OBS-3P, not a licence
document from ADI.

## What the built tools contain

- `elf_sharc.h` and `elf_sh.h` are not included by any `.c` file (OBS: `grep -rl elf_sh binutils` matches only the two headers). The binaries we build therefore contain **no** "All Rights Reserved" file.
- Every compiled binutils file falls under the README/Makefile GPL-2.0-or-later grant.

## Verdict per use

| Use | Allowed? | Basis / condition |
|---|---|---|
| Clone and **run** the tools locally as an external test oracle | **Yes** | GPL places no restriction on running. This is what the lane does |
| Commit **our** scripts, Dockerfiles, `coff21k.py`, fixtures, TSV outputs and docs under the lab's terms | **Yes** | All are original. The TSVs are program *output* for our original inputs. `coff21k.py` re-implements a struct layout (facts), not code |
| Commit `fixtures/cc/kernels.s` (cc1 output) | **Yes** | Compiler output for our input. GCC 2.3.3 adds no runtime/library code to `.s` |
| Commit g21k sources or **patch files** (diffs) into the repo | **Not done.** Permissible under GPL-2.0-or-later *if* the GPL text and notices travel with them, but they would make those repo paths GPL | We applied every patch by script to external copies (BUILD.md R1–R11, C1–C2), so no GPL text entered the repository and the question does not arise now |
| Copy g21k code into lab components (decoder, machine, oracle, G4 assembler) | **No** (policy) | It would make the component GPL (compare D-010), and it would also destroy independence (SPEC.md) |
| Redistribute built binaries | Only with corresponding source and the licence text | GPL-2 §3. There is no plan to distribute; the missing `.y`/`.l` complicates "complete source" (Q2) |
| Use `elf_sharc.h` / `elf_sh.h` | **No** | "All Rights Reserved". Unused and untouched |
| Derive a 21065L table or encoding *facts* from g21k (opcode values, field positions) | Yes, as evidence | Facts are not copyrightable, but each one must also be checked against the TR (done in `tr_check.py`, which uses the TR only) |

## Questions for the owner

1. **Q1. Patch files in the repo.** Should a future lane commit GPL patch files for g21k under, for example, `research/g21k/patches/` with a GPL notice? Today they are not needed: the scripts carry the edits as `sed`/regex rules written by us.
2. **Q2. Missing grammar.** The assembler's yacc grammar and lex sources are not in the archive. If the lab ever redistributes a modified a21000, it could only ship the generated `y_tab.c`. Accept that, or treat g21k as run-only?
3. **Q3. Licence of the compiler backend.** `21k.c`/`21k.h` are GPL-1.0-or-later and the package is GPL-2. If A8 (LLVM) ever wants to *port* backend logic rather than consult it, that component becomes GPL. Is a GPL A8 component acceptable, or must A8 stay clean-room (consulting only DOC facts)?
4. **Q4. stellar-aria/sharc-toolchain.** This 2026 fork adds an "EDG C++ front end" submodule with unclear licence (Task 5). Do not use it until its provenance is cleared.
