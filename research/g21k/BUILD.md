# g21k build feasibility (Task 2)

Lane lab/g21k, 2026-12-26. Upstream: https://github.com/sergev/g21k at
`4a1ac30113973f051941b1b6a4645f8eb1622011`. The clone lives outside every
checkout, at `<projects>/sharc-lab-external/g21k/src`. Nothing from
it is vendored into the repository.

## Result summary

| Route | Environment | Source changes | a21000 + cdump | ld21k | mem21k / asm21k | Output vs route 2 | Verdict |
|---|---|---|---|---|---|---|---|
| 1 native LP64 | host `/usr/bin/gcc-13` 13.3.0, Ubuntu 24.04 x86_64, `-no-pie` | mechanical rewrite (`build/lp64_rewrite.py`), forced-include `build/lp64_compat.h`, 8 targeted fixes (R4–R10) | builds; **byte-identical objects** for all 11 fixtures | **not LP64-safe**: in-memory `SYMENT` holds a 64-bit `char *`, so not used | builds, untested | identical (timestamp masked) | experimental only |
| **2 multilib ILP32** (recommended) | container `sharc-lab-g21k-multilib:1`: `ubuntu@sha256:541f4bc6…2f09`, gcc-13 13.3.0-6ubuntu2~24.04.2 `-m32`, gcc-13-multilib, libc6-dev-i386 2.39-0ubuntu8.14, make 4.3-4.1build2 | **none** | builds, all fixtures pass | links (used for `asm21k_linked9000.tsv`) | build | reference | **use this** |
| 3 legacy ILP32 | container `sharc-lab-g21k-i386:1`: `i386/debian@sha256:99ac38fb…403a` (Debian 12 i386), gcc 12.2.0-14+deb12u1, libc6-dev 2.36-9+deb12u15 | none | builds | links | build | **byte-identical** objects, words, relocations, linked words | independent second build |
| compiler (secondary) | container `sharc-lab-g21k-gcc:1`: same i386 Debian 12 digest + bison 3.8.2, gperf 3.1 | 2 grammar edits (C1, C2), applied by script to the external copy | — | — | `cc1` builds; compiles the lab kernels; `a21000` accepts its output | — | usable for experiments |

A "legacy distro" (pre-2010 gcc) was **not needed**. Routes 2 and 3 build
the unmodified sources with current compilers in ILP32 mode. The K&R code
draws 200+ warnings (implicit int, implicit declarations) but no errors with
GCC ≤ 13. GCC 14 would turn implicit function declarations into errors. Pin
gcc-13 / gcc-12 or pass `-fpermissive`-style flags if images are rebuilt later.

Host rules were respected:
- No global packages were installed and no system compiler was changed.
- Only uniquely named images were created: `sharc-lab-g21k-{multilib,i386,gcc}:1`. The public bases `ubuntu:24.04` and `i386/debian:bookworm` were pulled.
- Every build and test container ran with `--rm --network none` as uid 1000. No other image or container was touched.

## Reproduce (commands)

```bash
SRC=<projects>/sharc-lab-external/g21k/src
git clone https://github.com/sergev/g21k "$SRC" && git -C "$SRC" checkout 4a1ac30113973f051941b1b6a4645f8eb1622011
cd research/g21k/build
LAB_JOBS=4 ./run_all.sh "$SRC" <projects>/sharc-lab-external/g21k/runall <projects>/sharc-lab
# or piecewise:
LAB_JOBS=4 ./build.sh "$SRC" /path/out/build-m32 m32       # route 2 (also: legacy, native)
./smoke.sh /path/out/build-m32 m32                          # F0=F1*F2 -> 013e00130012
./assemble_fixtures.sh m32 /path/out/build-m32 /path/out/out-m32
./build_gcc.sh "$SRC" /path/out/build-gcc && ./cc_fixture.sh /path/out/build-gcc /path/out/build-legacy /path/out/out-cc
./assemble_a8.sh /path/out/build-m32 ../../../experimental/llvm-sharc/expected /path/out/out-a8   # A8 output (TEST-RESULTS R9)
./assemble_v4.sh /path/out/build-m32 /path/out/out-v4   # contract v0.4 kernels, f12 corpus, PC-relative probe (TEST-RESULTS R10)
./assemble_v5.sh /path/out/build-m32 /path/out/out-v5   # contract v0.5 kernels, f13 corpus, v5 negatives (TEST-RESULTS R11)
./assemble_v6.sh /path/out/build-m32 /path/out/out-v6   # contract v0.6 kernels, f14 corpus, v6 negatives (TEST-RESULTS R12)
./assemble_v7.sh /path/out/build-m32 /path/out/out-v7   # contract v0.7 kernels, f15 corpus, v7 negatives (TEST-RESULTS R13)
./assemble_v8.sh /path/out/build-m32 /path/out/out-v8   # contract v0.8 kernels, f15_v8 corpus, v8 negatives (TEST-RESULTS R14)
./assemble_v9.sh /path/out/build-m32 /path/out/out-v9   # contract v0.9 kernels, f16_v9 corpus (gen_v9_corpus.py), v9 negatives (TEST-RESULTS R15)
./assemble_v10.sh /path/out/build-m32 /path/out/out-v10 # contract v0.10 shifter kernels, f16_v10 corpus (gen_v10_corpus.py), v10 negatives, shiftop_v10 (TEST-RESULTS R16)
./assemble_reloc.sh /path/out/build-m32 /path/out/out-reloc # G4 relocation reference, fixtures/reloc/*.s (TEST-RESULTS R17)
./reloc_table.sh /path/out/build-m32 SRC_DIR /path/out/out-mod [LINK_DIR]  # same tables for any directory of .s (e.g. sharc-kc --module)
./assemble_kmod.sh /path/out/build-m32 /path/out/out-kmod # sharc-kc --module outputs (experimental/llvm-sharc/expected/module), TEST-RESULTS R18
./assemble_v11.sh /path/out/build-m32 /path/out/out-v11 # contract v0.11 MODE1 stores, fixtures/v11/*.s (TEST-RESULTS R19)
./assemble_probe_ext.sh /path/out/build-m32 /path/out/out-probe-ext # D-040 probe-ext P1-P5, fixtures/probe_ext/*.s from gen_probe_ext.py (TEST-RESULTS R20)
./assemble_probe_ext_irq.sh /path/out/build-m32 /path/out/out-probe-ext-irq # D-045 P1 IMASK/IRPTL/IMASKP stores, fixtures/probe_ext_irq/*.s from gen_probe_ext_irq.py (TEST-RESULTS R21)
./assemble_v16sz.sh /path/out/build-m32 /path/out/out-v16sz # D-051 IF SZ / IF NOT SZ, fixtures/v16sz/*.s from gen_v16sz.py (TEST-RESULTS R22)
./assemble_v17mode1.sh /path/out/build-m32 /path/out/out-v17mode1 # D-053 MODE1 load, BIT SET/CLR MODE1, fixtures/v17mode1/*.s from gen_v17mode1.py (TEST-RESULTS R23)
```

- The images need the network once, when they are built: `docker build -f Dockerfile.{multilib,i386,gcc}`. After that every step runs with `--network none`.
- `build.sh` refuses a dirty clone, a HEAD other than the pin, or an output directory inside a lab checkout.
- **asm21k driver on glibc ≥ 2.36 (routes 2 and 3):** it aborts at exit with a double free (`binutils/app/mp.c:734` and `:341`) after its preprocessor output is complete, so it never runs `a21000`. Use `asm21k -pp`, then `a21000`, as `assemble_a8.sh` does. `a21000` alone has no `/* */` comments.
- `run_all.sh` regenerates every committed table and compares it byte for byte. TEST, 2026-12-26: all 8 tables were the same.
- Wall time is about 4 min for the full `run_all.sh`. The compiler build dominates, because it runs serially.
- Peak memory is negligible; each tool is under 50 MB.

## Route 1 patch inventory (native LP64)

All edits are made by our scripts to a throw-away copy in the build directory.

| # | What | Why |
|---|---|---|
| R1 | `long` → `int` in all 136 `.c/.h` files (1167 sites; `long long`/`long double` kept) | On-disk COFF structs and the temp-file format are raw `fwrite`s of `long` fields (`include/{filehdr,scnhdr,reloc,syms}.h`, `asm/tempio.c`, `asm/codegen.c:100`) |
| R2 | `%l[dioxXu]` → `%[dioxXu]` (99 sites) | Keep printf formats consistent with R1 |
| R3 | `config.h` `SIZEOF_LONG 8→4` | Guard in `include/reloc.h:13`. reloc.h already forces `SIZEOF_CHAR_P 4` (line 12) |
| R4 | `asm/object.c:115` `time(&f_timdat)` → `f_timdat = (int) time(0)` | `time()` writes 8 bytes into a 4-byte field |
| R5 | `cdump/cdump.c:247` `ctime(&f_timdat)` → `ctime(&(time_t){…})` | Same type mismatch |
| R6, R7 | `link/syms.c:419,456` `(int) ptr + off` → `(char *) ptr + off` | Pointer truncation |
| R8 | `asm/lex_yy.c:1048,1058` `(int)yyt` comparisons → `(char *)` | Pointer truncation |
| R9 | `asm/lexical.h:233` drop `extern double atof(char*)` | Conflicts with `<stdlib.h>` once prototypes are forced |
| R10 | `include/syms.h` `_n_p._n_nptr` → 32-bit placeholder unless `-DLINK` | Otherwise `SYMESZ` is 26 instead of 18 and cdump fails on the string table |
| R11 | `-include lp64_compat.h` (libc and `release.c` prototypes), `-no-pie` | Implicit `char *` returns (`ctime`, `get_*_notice`) would be truncated to `int` |

`build.sh native` fails if any `-Wpointer-to-int-cast`, `-Wint-to-pointer-cast`
or `-Wint-conversion` warning remains. The linker keeps a live pointer in the
on-disk symbol union (`link/output.c:405-451`, `link/memory_map_util.c:86`).
Route 1 therefore cannot provide `ld21k` without separating its in-memory
and on-disk symbol structures, which would be a real port rather than a
compatibility patch.

**Recommendation:** use route 2 (or route 3), and keep route 1 as evidence
that a native port is feasible for the assembler only.

## Compiler patches (secondary target)

`build_gcc.sh` applies the following with `sed` to `gcc/g21k/c-parse.in` in
the build copy. It also checks the site counts.

- **C1.** Four mid-rule actions `$$ = start_struct(...)` / `$$ = start_enum(...)` become `$<ttype>$ = …`, because bison ≥ 3 requires a declared type.
- **C2.** Two `yychar = YYLEX;` become `yychar = yylex ();`, because bison 3 no longer defines `YYLEX`.
- Build with `make -j1`: the 1993 Makefile races on the generated `insn-*.h`.
- The `-m32` multilib route fails on `asm/errno.h`, so the compiler is built in the i386 Debian image.
- Only `cc1` is built (no `cccp`, `xgcc`, libraries or runtime). `cc1` reads preprocessed C, so `cc_fixture.sh` strips the leading comment.

## Object format relied on (`build/coff21k.py`)

The format was read from g21k headers and cross-checked against `cdump` output for every fixture (TEST).

- **File header:** 20 bytes, `<HHiiiHH`.
  - Magic `0x521C` (`include/filehdr.h`, `M_21000`).
  - `f_timdat` is a wall-clock timestamp. It is the only non-deterministic field and is masked when objects are compared.
- **Optional header:** 28 bytes.
- **Section header:** 40 bytes, `<8siiiiiiHHi`.
  - `s_flags` bit 0 = PM, bit 1 = DM (`include/scnhdr.h`).
  - `s_size` is in bytes.
- **Relocation:** 10 bytes, `<iiH`.
  - Types: 2 = `R_ADDR24` (absolute 24-bit), 6 = `R_PCRLONG` (24-bit PC-relative), per `include/reloc.h`.
  - Observed: JUMP/CALL/CJUMP to a label use type 2. DO loops (types 12/13) use type 6. In the object the address field holds the section-relative target, and `ld21k` rewrites it (TEST: `asm21k_linked9000.tsv`).
- **Symbol:** 18 bytes.
- **PM raw data:** 6 bytes per word, most significant byte first (`asm/codegen.c` writes `instr_value[0..5]`).
- **Header byte order:** headers are host-order little-endian structs (`lib/coff_io.c` `fwrite`s them raw). Objects are therefore portable only between little-endian ILP32 builds. Route 1 reproduces the same layout.
- **Listing caveat:** the listing (`-l`) shows `0` in relocated address fields and uses 0-based line numbers. `make_tsv.py` uses the object as the source of truth and checks the listing only for unrelocated rows.

## Tool binaries

The binaries are **not** bit-reproducible: `lib/release.c:14` embeds
`__DATE__ " @ " __TIME__`. Their *outputs* are reproducible (TEST). SHA-256
values from the 2026-12-26 reproduction run, for the record only:

| Binary | sha256 (first 16) |
|---|---|
| route 2 `a21000` | 397e32533919ec8a |
| route 3 `a21000` | 60050a00b5d7cd96 |
| route 1 `a21000` | 4f234a8bb1a1524e |
| `cc1` (i386) | b2f4b3dd567392a7 |
