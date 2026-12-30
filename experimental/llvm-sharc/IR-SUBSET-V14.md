# sharc-kc IR subset V14 (single-bit tests: BTST + IF SZ / IF NOT SZ)

Lane A8 (lab/llvm), D-051, contract v0.16. This file extends `IR-SUBSET-V13.md`
and the earlier subsets. Those rules stay valid. V14 accepts no new IR: it
changes how already accepted IR is lowered, and only when `sharc-kc
--contract 16` is given. Diagnostics cite this file as `IR-SUBSET-V14.md §n`.

Evidence classes are those of SPEC.md: **DOC** (public manual, page cited),
**OBS** (authorized measurement, cited through the contract file that records
it), **TEST** (a named CTest of this lane), **HYP** (not established).

## 1. What changes for the user

- `--contract 15` (the default) is unchanged: no BTST, no SZ condition, and
  every earlier expected file is byte-identical (TEST: all `llvm_sharc.*`
  goldens; `llvm_sharc.v14.cycles` compares every kernel's text).
- `--contract 16` lowers single-bit tests (§2) to `BTST Rx BY n` or
  `BTST Rx BY Ry` followed by `IF SZ` / `IF NOT SZ` readers. Everything else
  in the output is the contract 15 lowering.
- The asm header of a kernel that reads SZ says so ("Bit tests (contract
  v0.16 ...): assemble with lab-asm --contract 16"). Such text assembles only
  with `lab-asm --contract 16`; the default lab-asm refuses `IF SZ` ("condition
  SZ is outside contract v0.10"). TEST: `llvm_sharc.v14.asm.<k>`.
- `--listing16 out.tsv` writes the logical listing with the condition names
  `sz` / `not_sz`. When the kernel reads SZ, the older listings (`--listing`,
  `--listing7` … `--listing10`) are refused with a note pointing to
  `--listing16`, exit status 3 (they cannot name the condition). TEST:
  `llvm_sharc.v14.asm.<k>`.
- `--module` works as before; the module text also needs
  `lab-asm --contract 16`.

## 2. Which IR is lowered to BTST

An `icmp eq` or `icmp ne` of an i32 value with 0, used as the condition of a
`select`, a conditional `br` (including a branch the checker treats as a
range guard), or read as a value (`zext`), where the compared value is one of

| IR | bit position p | BTST form |
|---|---|---|
| `and X, C`, C a constant with one bit set, C = 1 << p | p = 0..31 | `BTST Rx BY p` (data8) |
| `and X, (shl 1, N)` (either operand order) | N | `BTST Rx BY Rn` |
| `and (lshr X, K), 1`, K constant 0..31 | K | `BTST Rx BY K` |
| `and (lshr X, N), 1` | N | `BTST Rx BY Rn` |

X must not be a constant. `icmp ne` gives `IF NOT SZ`, `icmp eq` gives `IF SZ`
(sz = 1 exactly when the bit is 0, §3).

- The `and` (and a `shl` / `lshr` read only by such `and`s) is not emitted
  when all its users are lowered bit tests. Otherwise it is computed as before
  and the bit test still uses BTST on X.
- Clang writes a test of bit 31 as `icmp slt X, 0` (or `sgt X, -1`). That is
  not a bit test in this sense and stays `COMP` + `IF LT` / `IF GE`, which costs
  the same. An `and X, 0x80000000` in IR is lowered to `BTST Rx BY 31` (TEST:
  IR case `bits` of `llvm_sharc.v14.golden` / `.emulator`).
- A loop that exits on a bit test is not a counted loop and is rejected by
  the checker as before (IR-SUBSET-V7.md §3). sharc-kc emits only
  `DO ... UNTIL LCE`; it never emits `DO ... UNTIL SZ`. TEST:
  `llvm_sharc.v14.negative` (`bit_test_loop_exit`, `do_until_sz`).

## 3. Semantics relied on

| fact | evidence |
|---|---|
| COND 8 = SZ (true iff sz = 1), COND 24 = NOT SZ (true iff sz = 0) | DOC: UM Table 3-4, pp. 3-13…3-15; TR Table A-2, pp. A-13/A-14 (DOMAIN_V16 §2) |
| SZ / NOT SZ are allowed where EQ…GT are, not as the DO UNTIL termination | DOMAIN_V16 §2 (coordinator contract); TEST: `llvm_sharc.v14.negative` (lab-asm refuses `DO … UNTIL SZ`, lab::v16::decode refuses TERM 8 and 24, lab::v16::execute refuses do_until with cond sz / not_sz) |
| BTST writes no register; sz = 1 iff p > 31 or bit p of x is 0 (p = 0..127) | DOC: TR p. B-73 (BTST); OBS 151/151 (DOMAIN_V16 §3) |
| `btst_r` with p = s32(Ry) outside 0..127: no register written, sz = 1 | OBS (DOMAIN_V16 §3, ruling R16-1) |
| every other shifter op makes sz unknown; reading unknown sz is `unsupported_state` | DOMAIN_V16 §3 (rule, not a hardware claim) |
| the words of `BTST` and of `IF SZ` / `IF NOT SZ` compute, PASS and JUMP forms equal asm21k's | TEST: `llvm_sharc.v14.emulator` (asm21k route-2 fixture, 50 BTST/SZ words, decoded by the real lab::v16 decoder) |

**Exactness.** For p in 0..31, `(X & (1 << p)) == 0` is exactly "bit p of X
is 0", which is sz = 1 after `BTST X BY p`. So `IF SZ` executes exactly when
the `icmp eq` is true, and `IF NOT SZ` exactly when `icmp ne` is true. For the
`lshr` form, `((X >> p) & 1) == 0` is the same predicate.

**Variable positions.** For `shl 1, N` and `lshr X, N`, LLVM IR defines the
result as poison when N ≥ 32 (unsigned). So the IR has no defined value for
such N, and any machine result refines it. On the machine, `BTST Rx BY Rn` is
total: sz = 1 for p > 31 and for p outside 0..127 (R16-1, OBS). No count check
is needed and none is emitted; the machine never stops on such a word.
sharc-kc relies on no range for N. The interpreter treats N ≥ 32 as out of the
input domain, and the tests skip those vectors on the reference side while
still running the machine on them (TEST: IR case `unmasked`: 129 of 512
vectors out of domain in `.golden`, and the lab::v16 runs on those inputs end
without error in `.emulator`). The kernels mask every variable position
(`& 31` or `& 15`), so for them every input word is in the domain.

The ordinary shifts keep the V10 rule: a register count outside 0..31 is
`unsupported_number` on the machine (unchanged).

## 4. The SZ rule (enforced)

sz is known only directly after a BTST (§3). The emitted code keeps every SZ
reader on a known sz:

1. each SZ reader is preceded by its BTST. Between them may stand only other
   SZ readers that are not branches, and the exit `JUMP ret_sync (DB)` whose
   delay slots hold the reader;
2. no label, loop end or kernel entry lies between the BTST and a reader;
3. nothing that writes sz (any shifter op) lies between them;
4. no shifter op, DO or pseudo op reads SZ, and no DO loop terminates on SZ.

This follows from the lowering: like a COMP, the BTST is re-emitted directly
before each reader group (`flag_emit`), spill code goes only between flag
groups (IR-SUBSET-V13.md), the pairing pass does not move shifter ops, and
the delay-slot fill keeps the order. `sharc_kc::sz_rule_violation` checks the
machine code of every compile at contract 16 and makes a violation an
internal error (no output). TEST: `llvm_sharc.v14.negative` (14 crafted
sequences: LSHIFT, FEXT, BSET, COMP, ALU op, label or conditional jump between
the BTST and the reader; no BTST; `DO … UNTIL SZ`; a conditional shifter op;
and the four accepted shapes), `llvm_sharc.v14.asm.<k>` (the same rule on the
emitted text) and `.emulator` (on the decoded listing).

The lane-local executor (`src/mexec.cpp`) models sz as unknown at entry and
after every other shifter op, and fails a run that reads it then. The real
lab::v16 machine does the same (`unsupported_state`); the emulator runs start
with `unknown.sz = true`. TEST: `llvm_sharc.v14.negative` (lab::v16::run stops
on LSHIFT or FEXT between BTST and reader and on a reader without BTST).

The machine accepts a COMP between BTST and reader (COMP does not write sz).
The rule refuses it anyway: it is stricter than the machine, never weaker.

## 5. Cost

BTST is used only where it is not slower. Each lowered test replaces a
`COMP (R, 0)` on an `and` result (or on a `PASS`), so the reader count is
unchanged. The `and`, its mask constant load and a `shl` / `lshr` feeding it
disappear when nothing else reads them. `llvm_sharc.v14.cycles` compiles
every committed kernel at both contracts and fails if any kernel at contract
16 has more instructions or more syncCycles (module/cycles/flow_model.py,
lab-asm `--contract 16` object) than at contract 15.

| kernel | BTST | instructions 15 → 16 | syncCycles 15 → 16 | lab::v16 steps at 16 |
|---|---|---|---|---|
| bitgate | 8 | 58 → 45 | 59 → 46 | 45 |
| trigmask | 8 | 87 → 65 | 83 → 60 | 45..57 |
| bitrev | 3 | 67 → 63 | 188 → 169 | 162..168 |
| clkdiv2n | 5 | 73 → 64 | 74 → 65 | 58..64 |
| step_seq (V12) | 1 | 78 → 77 | 75 → 74 | 63..71 |

All other 39 kernels are byte-identical at both contracts (table:
`expected/v14/cycles.tsv`). The step ranges are over the seeded vectors of
`llvm_sharc.v14.emulator`; every observed step count is within syncCycles
(TEST: `llvm_sharc.v14.module`).

## 6. Kernels (original, synthetic)

- **bitgate:** a flag word (`flags ^ invert`) gates four float inputs (bits 0,
  1, 14, 30), swaps two outputs (bit 8), resets a hold counter (bit 4),
  selects a lamp level (bit 20), and outputs bit 25 as 0/1.
- **trigmask:** a trigger/mode bitmask selector: rising edges of a trigger
  word under a mask, a mode word whose bits pick the output, a channel
  `chan & 31` tested with a variable BTST, an armed flag and a wrapping
  counter.
- **bitrev:** a bit-reversed step pattern: a clocked 16-step position, its
  4-bit reversal through two nibble tables, gate and CV from variable BTSTs of
  the pattern and accent words, and a 16-pass DO loop testing bit 0 of a
  shifted word (weight sum).
- **clkdiv2n:** a clock divider by 2, 4, 8, 16 from the bits of a counter, a
  selectable division `sel & 31` (variable BTST), and a beat output.
- **step_seq** (IR-SUBSET-V12.md) is the one earlier kernel with a single-bit
  test; its contract 16 lowering is in `expected/v14/`. The other VCV-style
  kernels in the tree (gate_edge, clock_div, flagrot, …) have no single-bit
  test in their IR and were not rewritten (rewriting their C would change
  their goldens without a reason).

Sources: `kernels/<k>.c`, IR `kernels/<k>.ll` (Clang 18, `-O1
-ffp-contract=off -fno-fast-math -fno-unroll-loops`), slots `abi/<k>.abi`.

## 7. Tests

| test | what |
|---|---|
| `llvm_sharc.v14.asm.<k>` (5) | goldens `expected/v14/<k>.s`, `<k>.v16.tsv`, `module/<k>.s`; SZ rule on the text; header note; lab-asm `--contract 16` accepts, default lab-asm refuses; older listings refused; contract 15 has no BTST |
| `llvm_sharc.v14.cycles` | §5 over every kernel |
| `llvm_sharc.v14.golden` | IR interpreter == native C (GCC 13) == lane-local executor, four option variants, I7 = 0/1, 256 vectors × 24 samples, at contract 16 and 15; five hand-written IR cases |
| `llvm_sharc.v14.negative` | §4, §2 (loop exit), contract 15 output, lab-asm / lab::v16 decode / execute / run refusals |
| `llvm_sharc.v14.emulator` | asm21k words == lab-asm `--contract 16` words, real lab::v16::decode == listing, real lab::v16::run bit-exact against interpreter and native C, steps == lane-local executor, sz unknown at entry, junk registers, no stray DM writes |
| `llvm_sharc.v14.module` | `--module` text at two placements and the absolute image on lab::v16, same results and steps, steps ≤ syncCycles |

Inputs (`tests/v14_inputs.hpp`) include, every 8 vectors, single bits at
random positions, their complements, 0, all ones, bit 0 alone and bit 31
alone; positions 0, 31, random 0..31 and edge words (the kernels mask them).

## 8. Open

| item | what |
|---|---|
| HYP-bt-1 | BTST with an immediate p > 31 is never emitted (constant masks give p ≤ 31). |
| HV-sz-other | (contract) once sz after other shifter ops is observed, a `LSHIFT` result could feed `IF SZ` without BTST. Not used. |
| bit 31 | `icmp slt X, 0` stays COMP; BTST would cost the same. |
