# A8 — Supported LLVM IR subset of `sharc-kc` (v0.1)

Pinned toolchain: LLVM/Clang 18.1.3, the Ubuntu packages in `/usr/lib/llvm-18`
(D-016). The checker is `experimental/llvm-sharc/src/subset.cpp`. Every rule
below has a check there and a diagnostic that names the offending
instruction. **Anything not listed is rejected (exit 2). Nothing is
approximated.**

Manual abbreviations: UM = ADSP-21065L User's Manual (sha256 f13a9673…),
TR = Technical Reference Rev 2.0 (sha256 2395faeb…), CCM = VisualDSP++ 5.0
C/C++ Compiler Manual for SHARC rev 1.5 (sha256 6b6fa7e8…).

## 1. Input pipeline

Kernels are written in C and compiled with:

    clang-18 -target x86_64-unknown-linux-gnu -O1 -ffp-contract=off -fno-fast-math -S -emit-llvm

(`experimental/llvm-sharc/tools/build_kernels.sh`). The tool parses the .ll
with `llvm::parseIRFile` and runs `llvm::verifyModule` first. The host triple
and data layout only describe the *host* view (MEMORY-MODEL.md, layer 1). The
translator never uses byte offsets from that layout.

Clang 18 defaults to `-ffp-contract=on` for C (clang/docs/UsersManual.rst:1598-1617
at llvmorg-18.1.3; DOC-ext). Without `=off` it emits `llvm.fmuladd`, which is
rejected here.

## 2. Module level

- Exactly one function definition, the kernel. Its name must equal the
  manifest's `kernel`. A graph made of several kernels has to be linked and
  inlined first (GRAPH-COMPILATION.md). Two definitions are rejected
  (`negative/two_functions.ll`).
- Declarations are allowed but only `__sharc_mul_ssfr` may be called (§4).
- No global variables (`negative/global.c`). Persistent state has to be an
  ABI `state` slot. A global would be invisible to the module ABI and could be
  removed or promoted by the optimiser (GRAPH-COMPILATION.md §4).

## 3. Function level

- Signature `void @k(ptr, ptr, ...)`. Every argument is a pointer in
  addrspace(0) and is bound to one manifest slot, in argument order. The
  argument count must match the manifest.
- No varargs.
- Function attributes that change FP semantics are rejected:
  `denormal-fp-math(-f32)` other than `ieee`, and `unsafe-fp-math`,
  `no-nans-fp-math`, `no-infs-fp-math`, `no-signed-zeros-fp-math` or
  `approx-func-fp-math` set to true.
- Exactly **one basic block** ending in `ret void`. Branches, loops and phi
  nodes are rejected (`negative/loop.c`).

## 4. Instructions (S1 core)

| IR | Conditions | SHARC form (TR type) |
|---|---|---|
| `load float/i32, ptr %argN` | `%argN` is the slot pointer itself; not volatile or atomic; the slot kind is not `sync_out`; the type matches the slot | `Rd = DM(a, I7)` (T15) for sync slots, `Rd = DM(a)` (T14) for state and param |
| `store float/i32 %v, ptr %argN` | same conditions; the slot kind is not `sync_in` or `param`; `%v` is not a constant | `DM(a, I7) = Rs` (T15) / `DM(a) = Rs` (T14) |
| `fadd/fsub/fmul float` | **no fast-math flags at all** (`reassoc nnan ninf nsz arcp contract afn` are each rejected); not both operands constant | `Fd = Fa + Fb` / `Fa - Fb` / `Fa * Fb` (T2) |
| `add i32` | no `nsw`/`nuw` (`negative/nsw.c`) | `Rd = Ra + Rb` (T2), wraps with ALUSAT = 0 |
| `call i32 @__sharc_mul_ssfr(i32, i32)` | exact declaration `i32(i32, i32)` | `Rd = Ra * Rb (SSFR)` (T2) |
| constants (`float`, `i32`) as operands | — | `Rd = <data32>` (T17, TR p. A-69; the low 8 bits of a 40-bit register are loaded with 0) |
| `ret void` | — | `JUMP ret_sync (DB)` plus two delay slots (T8) |

The `fadd x, C` form with a negative constant C is emitted as `x - |C|`.
IEEE 754 defines subtraction as addition of the negated operand, so the two
are identical. The rewrite lets one register hold 1.0 for both the compare
and the wrap in `phase_acc`.

Rejected with a specific message (tested in `negative/`, `llvm_sharc.reject`):
`fdiv` (no exact single SHARC instruction; g21k used a RECIPS seed plus
Newton steps, which is not IEEE), `fneg`, `fpext`/`fptrunc`/double,
`getelementptr` (pointer arithmetic), `volatile`, every intrinsic (`fmuladd`,
`minnum`, `maxnum`, `fma`, …), every other call, `uitofp` and other
conversions, and compare results used as values.

`fneg` is a deliberate first-version omission. TR documents `Fn = -Fx`, but
its effect on −0 lies outside the domain (§5). It is an easy extension.

## 5. Numeric domain: exactness statement

The translation equals the IR semantics bit for bit **when every float
operand and every float result of every operation is finite, not subnormal and
not −0, and no fadd/fsub result is exactly zero.** For i32 add and SSFR:

- `add i32` is exact for all inputs (wraps modulo 2³²; UM p. 2-14, ALUSAT = 0).
- SSFR is exact on the DOMAIN_V2 domain, with exclusions (a)-(c) of
  include/lab/DOMAIN_V2.md.

Basis:

- TR p. B-26/B-27: `Fn = Fx ± Fy` rounds to nearest (IEEE) at a 32-bit
  boundary when RND32 = 1. Postrounded denormals return ±0, denormal inputs are
  flushed, and a NaN input returns all ones.
- UM p. 2-4: denormal operands are flushed to 0, NaN returns all ones, and no
  inexact flag exists.

So subnormals, NaN payloads and infinities behave differently from IEEE
binary32 in the IR. They are excluded, never approximated. The sign of an
exact-zero sum is not stated in the TR, so it is excluded too. Sign-of-zero
rules are excluded in general, by excluding −0.

Both executors in the test (`interp.cpp` and `mexec.cpp`) check the domain on
every operation. Vectors that leave it are counted and skipped, so a golden
value is never compared outside the domain. The compiler cannot prove the
domain statically. It is a stated precondition on the kernel's inputs, in the
same style as SPEC.md's restricted domain. Kernel authors keep signals in
range: VCV levels of ±10 V and coefficients in (0, 1) stay far from the
binary32 limits.

**The lab emulator's `mul_f32` domain is narrower** (SPEC.md: exact
products only). The emulator test therefore uses operands with 11-bit
significands, whose products are always exact.

Machine-state assumptions:

- **K-1:** MODE1 RND32 = 1, TRUNC = 0 (round to nearest), ALUSAT = 0
  (A-8 for RND32). The sync-chain MODE1 has not been observed.
- **K-2:** I7 = wclk & 1 and L7 = 0 (GAIN.md, A6).
- **K-3:** slot addresses are absolute DM word addresses, later supplied by
  type-3 relocations (G4).
- **K-4:** the chip is an ADSP-21065L (A-1) behaving per TR/UM Rev 2.0 (A-4).

## 6. Extension S2: compare and select

Enabled for float only:

- `fcmp <pred> float a, b` with exactly one use, the condition of a `select`
  in the same block. Predicates `false`, `true`, `ord` and `uno` are rejected:
  they test NaN-ness, which is outside the domain.
- `select i1 %c, float T, float F`, no fast-math flags. The lowering is
  `COMP(Fa, Fb)` followed by `IF cond Fd = PASS FT` (T2 conditional compute).
  Fd already holds F: it reuses F's register when F dies at the select, and
  otherwise gets an `Fd = PASS FF` copy placed **before** the COMP, because
  PASS sets the ALU flags.

Condition mapping:

- COMP sets AZ (equal) and AN (Fx < Fy) (TR p. B-31).
- With AF = 1, UM Table 3-4 footnotes (p. 3-15; read from the rendered PDF
  page 117, because pdftotext drops the overbars) give:
  - LT = AN ∧ ¬AZ
  - LE = AN ∨ AZ
  - GE = ¬LT
  - GT = ¬LE
  - EQ = AZ
  - NE = ¬AZ
- Inside the domain (no NaN), the ordered and unordered forms of each
  predicate coincide:
  - `oeq`/`ueq` → EQ
  - `one`/`une` → NE
  - `olt`/`ult` → LT
  - `ole`/`ule` → LE
  - `ogt`/`ugt` → GT
  - `oge`/`uge` → GE
- The TR does not state how COMP sets AZ/AN for NaN operands. This is
  why NaN stays excluded and why no mapping claims NaN behaviour.

All 12 predicates are tested in both select orientations against the IR
interpreter. The vectors include equal operands and operands of opposite sign
(`predicate_tests` in tests/golden.cpp). The tests killed the mutants
LT→LE, GT→GE, EQ→LE, GE→GT and NE→EQ.

Clang -O1 turns `if (p >= 1.0f) p -= 1.0f;` into
`fcmp ult` + `fadd -1.0` + `select` (kernels/phase_acc.ll). The select arm
`p - 1` is computed unconditionally.

## 7. Register allocation limits

- Linear scan over the single block, 16 registers (R0-R15; the manifest's
  `max_regs` can reduce this).
- A register is released only after the instruction holding the last use.
  A destination therefore never shares a register with an operand that dies in
  the same instruction, which reproduces the G3 listing exactly.
- **No spilling:** pressure above the limit is rejected
  (`negative/pressure.ll`, 17 live values).

Whether a sync module may use all of R0-R15 of the secondary register set is
HYP. A6 reports "secondary register set only" but no reserved Rn. If the OS
reserves registers, set `max_regs` accordingly.

## 8. What the tool emits

Assembly in ADI algebraic syntax:

- `.SEGMENT /PM seg_sync; … .ENDSEG;`
- `/* */` comments, so the source suits both the g21k `asm21k` (C
  preprocessor) and the VisualDSP style
- a header recording slots, domain, assumptions and a cycle estimate

The two delay slots are filled with the last two body instructions, or with
NOPs when the body has fewer than two. Delay slots may not hold branches,
PC-stack operations or IDLE (UM pp. 3-20..3-23). Compute and memory
instructions are allowed there, and the code generator never emits the
restricted forms in a slot.

Optionally a **contract v0.2 logical listing** (`--listing`) is written, in
the same columns as `integration/kernels/gain.tsv`. It exists only if every
instruction is `mul_f32`, `mul_ssfr`, `dm_load`/`dm_store` via I7 or
`jump (DB)`. Otherwise the tool exits 3 and names the first instruction
without a form.
