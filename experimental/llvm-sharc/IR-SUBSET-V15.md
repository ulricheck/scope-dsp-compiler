# sharc-kc IR subset V15 (`switch`, switch lookup tables, local arrays)

Lane A8 (lab/llvm), contract v0.15 (the default; nothing here needs
`--contract 16`). This file extends `IR-SUBSET-V14.md` and the earlier
subsets. Those rules stay valid. Diagnostics cite this file as
`IR-SUBSET-V15.md §n`. Everything is bit-exact: no rewrite or lowering here
approximates a value, and none relies on a tolerance.

Evidence classes are those of SPEC.md: **DOC** (public manual, page cited),
**OBS** (authorized measurement, cited through the contract file that records
it), **TEST** (a named CTest of this lane), **HYP** (not established).

## 1. `switch`

A `switch i32 X` (X not a constant) is rewritten in the IR, before the subset
check, into compares and conditional branches (`src/switch.cpp`). Each new
branch is `icmp eq|slt|sgt X, C` + `br` and is lowered as `COMP(Rx, Rc)` +
`IF EQ|NE|LT|GE|GT|LE JUMP` (IR-SUBSET-V8.md §1, contract v0.8 forms). No new
machine form is used for a switch.

- Cases with the default's destination are dropped. Consecutive case values
  with one destination form a cluster `[lo, hi]`.
- **chain**: the clusters in ascending order; a one-value cluster costs one
  test (`eq`), a range two (`slt lo`, `sgt hi`). Fewest instructions.
- **tree**: a balanced binary tree of `icmp slt X, pivot` on the cluster
  bounds; a leaf tests only the bounds its interval does not already imply
  (one `eq` when the interval is one value). Fewest tests on the longest path.
- `--switch auto` (default) picks per switch the form with fewer tests on the
  longest path, then on the mean path; a tie keeps the chain. `--switch chain`
  and `--switch tree` force one form.
- All compares are signed i32 compares on the whole word, so negative case
  values and the i32 extremes are ordinary values (TEST: `drumsw` has the
  cases -1, INT32_MIN and INT32_MAX; IR case `sw_extreme` has INT32_MIN,
  INT32_MIN + 1, INT32_MAX - 1, INT32_MAX; `sw_dup` has ranges, a negative
  case, a case that goes straight to the join and duplicate phi entries).
- A `switch` on another type than i32 is refused ("only a switch on an i32
  value is lowered"). A `switch` inside a counted loop body is refused like
  any conditional branch there (IR-SUBSET-V7.md §3: loop bodies stay
  straight-line). TEST: `llvm_sharc.v15.negative` (`switch_i64`,
  `switch_loop`).
- The former negative case `negative/switch` (refused since contract v0.4)
  is now `accepted/switch` and is checked by `llvm_sharc.v15.golden`.

Exactness: each input word X reaches the successor the `switch` gives it,
and phis get the same incoming value on every new edge. TEST:
`llvm_sharc.v15.golden` runs each kernel in all three modes against GCC's
own switch (native C) and the IR interpreter; a mutation of the tree pivot
(`slt` -> `sle`) or of a leaf bound (`sgt` -> `sge`) fails it with 40
reported failures.

### Indirect jumps: not used (proposal for a later contract)

No form in contract v0.16 jumps through a register: Types 9 and 10 (indirect
jump or call through `(Md, Ic)` of DAG2) are out of scope in the contract
header (`unsupported`), and DAG2 (I8-I15, M8-M15) is not modelled at all. So
sharc-kc never emits a jump table. `llvm_sharc.v15.asm.<k>` fails if any
JUMP or CALL of a V15 text has a target other than a label or
`(PC, label)`.

Proposal (for the coordinator, not used): a later contract could add
- TR p. A-48, "Indirect Jump|Call / Compute" (Type 9), and TR p. A-52,
  "Indirect Jump or Compute/dreg<->DM" (Type 10) (DOC), with
- UM p. 3-17: "An indirect branch goes to an address that DAG2 ... supplies"
  (DOC), i.e. M8-M15 / I8-I15 and the PM data path for the table,
and an OBS of the branch latency. A dense switch could then be one bounds
test plus `JUMP (M8, I8)` with a table of PM addresses (HYP: cost not
measured).

## 2. Switch lookup tables (`@switch.table.*`)

Clang -O1 turns a switch whose cases only select constants into lookup
tables: `icmp ult X, N` + `br`, then
`load (getelementptr [N x T], @switch.table.f, 0, zext X)`.

The module lane's writer has no initialised data
(`module/writer/write_kernel_module.py`: the private region has no preset
words, HYP-P2, its words start 0, and scratch words are 0, G4-A4), so a table cannot be placed in module memory bit-exactly with the existing
writer. sharc-kc therefore turns a table back into a switch, in the IR:

- Accepted: a private constant global array of i32 or float (all elements
  constants), read only by `load T` through
  `getelementptr [N x T], @t, 0, idx` or `getelementptr T, @t, idx`, where
  idx is an i32, a `zext`/`sext` of an i32 to i64, or a constant in range.
- Outside a loop the load becomes a `switch i32 idx` with one case block per
  distinct value, joined by a phi of the constants (then §1). The most
  frequent value is the default. An index outside 0..N-1 is an out-of-bounds
  `inbounds` load in the IR, undefined behaviour, so any value refines it;
  Clang's range test in front of the table keeps such indices away in any
  case.
- Inside a counted loop body the load becomes a chain of
  `select (icmp eq idx, k), v_k, ...` (straight-line). TEST: IR case
  `table_loop`.
- A constant index gives the constant directly.
- Anything else is refused: "switch lookup table @...: <reason>; compile with
  -fno-jump-tables (or -mllvm -switch-to-lookup=false) to keep the switch
  (IR-SUBSET-V15.md §2)". TEST: `llvm_sharc.v15.negative` (`table_i8`, an
  i8 table).

Both flags exist in Clang 18.1.3 and keep the `switch` in the IR (TEST,
developer run on 2026-12-31 with the flags of `tools/build_kernels.sh`:
`kernels/chordtab.c` gives 4 `@switch.table` references by default and 0 with
either flag; sharc-kc gives 48 instructions in all three cases). The flags
are not needed for sharc-kc, but give the same switch without the rewrite.

What a placed table would need (proposal for the module lane, not used): an
initialised-data line in the .abi, for example `table <name> <N> <word> ...`,
and the writer placing those words as private words with preset values. The
current writer zeroes every private word (HYP-P2), so a minimal example of
the gap is any kernel with a table:
`static const int32_t t[4] = {5, -3, 5, 1000}; *o = t[*x & 3];` needs the four
words preset in the module image before the first sample.

## 3. Local arrays (`alloca`)

A local array is a fixed-size `alloca` of i32, float, or a one-dimensional
array of them, in the kernel function's entry block. A C `bool` or `char`
array is i8 and is refused (use `int`). Local arrays live in module-private
words, like the spill area of V13:

- `.abi` line `local <addr> <N>`: N 1..1024 words at DM addr..addr+N-1. The
  checks are those of the spill line: at most one line, the area fits in the
  32-bit DM space (no wrap), it does not intersect the short-word space
  0x10000-0x1FFFF, and it does not overlap a slot word or the spill area.
  TEST: `llvm_sharc.v15.negative` (eight `.abi` cases).
- The arrays are laid out in order of their allocas from `addr`. A kernel
  that reads a local array at a data-dependent index also uses one more word,
  the index transfer word, after the arrays. The kernel must fit: "the local
  arrays need n words, but the .abi local area has m" / "the local arrays and
  the index transfer word need ...".
- In `--module` the local words are `_priv + off` after the slot layout,
  the G4-A4 scratch words and the spill words (header block "Local words").
- Constant index: `DM(addr)` (Type 14). An affine index of a counted loop's
  induction variable: an address stream (Type 4 postmodify, IR-SUBSET-V9.md).
- Data-dependent index (an i32 value i, optionally plus a constant offset,
  over 4-byte elements): `DM(xfer) = Ri` (Type 14), `Mm = DM(xfer)`
  (Type 14 to a DAG register), then `Rn = DM(Mm, Ia)` or `DM(Mm, Ia) = Rn`
  (Type 3 premodify, contract v0.9 `dm_load_pre` / `dm_store_pre`), where
  `Ia` holds the array base (`B a = base` in the prologue sets I a as well).
  Premodify does not change I a and ignores L (DOMAIN_V9 A9-1, OBS through the
  contract file). The transfer through DM is needed because the contract has
  no register-to-M move. Cost: 3 instructions per access plus one DAG-write
  stall (UM p. 13-4, DOC; counted by the flow model).
- Inside a counted loop a data-dependent access is allowed; the transfer is
  repeated each pass (TEST: IR case `local_loop`).
- `llvm.lifetime.start/end` are accepted (no code); a load after
  `lifetime.start` needs a new write (§4). `llvm.memset` with a constant byte
  and length and `llvm.memcpy` from a constant global into a local array
  become one constant store per word (TEST: IR case `local_init`). Clang turns
  a never-written local array with an initialiser into a private constant
  global, which §2 converts (TEST: `wavelut`'s `scale`).

Refused (TEST: `llvm_sharc.v15.negative`):

| case | diagnostic (start) |
|---|---|
| `alloca i32, i32 %n`, or an alloca outside the entry block | a dynamic-size alloca |
| the address passed to a call | the address of the local array escapes: it is passed to a call |
| the address stored, compared, converted or selected | the address of the local array escapes: it is used by |
| a memset/memcpy not turned into stores (variable byte) | ... a memset/memcpy that the IR rewrite could not turn into stores |
| `alloca [4 x i8]`, `alloca [2 x [2 x i32]]` | local of type ...; only i32, float and one-dimensional arrays |
| an alloca in an internal (helper) function | a local array in an internal function |
| no `local` line, or one too small | the .abi must declare a local area / the local arrays need ... |

## 4. Reads before writes: initialise, or reject

A local array is not state: its words are undefined at the start of every
sample (the module may share them, and the junk test fills them with other
words before every run). sharc-kc proves that every load reads a word
written earlier in the same sample and rejects the kernel otherwise:

"local array 'x' may be read before it is written in this sample (elements
... not written on every path to this load). A local array is not state:
write every element before reading it, or use a state slot
(IR-SUBSET-V15.md §4)".

The proof is a forward must-analysis over the function's blocks in layout
order: a store at a constant index marks that word, a store stream over a
counted loop with constant trip count marks the words it covers (on the
loop exit), merge points intersect, back edges are ignored (a loop body
marks nothing it did not mark before the loop, except the stream summary),
and `lifetime.start` clears the array. A load is accepted when

- constant index: that word is marked;
- address stream: the same pass of the same loop stores that element before
  the load, or every word the stream covers is marked;
- data-dependent index: every word in the range that `i32_range` proves for
  the index (plus offset) is marked; with no proven range, the whole array.

Data-dependent stores mark nothing (the analysis does not know which word).
So exactly these reads are rejected: any read of a word that some path from
the entry reaches without a store at a known index or a covering stream.
That includes a value carried between samples (`carry`: load before store),
a write on only one branch (`uninit_path`), a partly written array
(`uninit_part`), a read after `lifetime.start` (`lifetime_reset`) and a read
of a word that only a data-dependent store may have written
(`vidx_write_only`). The IR interpreter also flags any read of an unwritten
local word as out of the domain ("checker bug"), and the lane-local executor
flags a read of an unwritten DM word, so a gap in the analysis would fail
`llvm_sharc.v15.golden`. An index outside the array is undefined behaviour
in the IR (interpreter: "local array access out of bounds"); the kernels
mask their indices.

## 5. Kernels (original, synthetic)

| kernel | what | V15 feature |
|---|---|---|
| modesel | 8-way mode selector (pass, product, negate, halve, magnitude, minimum, square, constant) + lamp | dense switch, 8 cases |
| drumsw | MIDI-like drum map: note ranges and sparse notes, -1, INT32_MAX, INT32_MIN | sparse switch, ranges, extremes |
| chordtab | chord intervals by chord type | Clang lookup tables -> switch |
| median5 | median of five, element at a param rank | local float[5], 4x4 sort loops (streams), data-dependent read |
| wavelut | staircase table filled per sample, read at the phase and phase + 3; constant scale table; local float[2] | local filled by a loop, data-dependent reads, constant array -> switch |

Cycle table (instructions / syncCycles, flow model on the lab-asm object;
`expected/v15/cycles.tsv`, TEST `llvm_sharc.v15.cycles`):

| kernel | auto | chain | tree | lab::v16 steps (seeded) |
|---|---|---|---|---|
| modesel | 62 / 29 | 61 / 39 | 62 / 29 | 17..22 |
| drumsw | 107 / 36 | 79 / 53 | 107 / 36 | 21..27 |
| chordtab | 48 / 42 | 42 / 45 | 52 / 42 | 13..35 |
| median5 | 40 / 212 | 40 / 212 | 40 / 212 | 211 |
| wavelut | 75 / 71 | 71 / 80 | 75 / 71 | 60..65 |

The automatic choice equals the faster form in syncCycles on every V15
kernel (the test checks this); chain is the smaller code.

## 6. Tests

- `llvm_sharc.v15.asm.<k>` (k = the five kernels): goldens
  `expected/v15/<k>.s`, `<k>.v10.tsv`, `module/<k>.s`; jump targets are
  labels; local-area header and Type 14 addresses inside the area; every
  `DM(Mm, Ia)` after its `Mm = DM(xfer)`; lab-asm accepts the absolute,
  module, chain and tree texts.
- `llvm_sharc.v15.cycles`: §5 table; every non-V15 kernel gives the same text
  in all three switch modes.
- `llvm_sharc.v15.golden`: IR interpreter == native C (GCC 13) == lane-local
  executor (four option sets, I7 = 0/1), 256 vectors x 24 samples per kernel
  and mode; IR cases and `accepted/switch`.
- `llvm_sharc.v15.negative`: every rejection above and the `.abi` checks.
- `llvm_sharc.v15.emulator`: asm21k words (`expected/asm21k_words_v15.tsv`,
  route-2 build, `tools/asm21k_words.sh <build> <dir> expected/v15`) ==
  lab-asm words, decoded by the real `lab::v16::decode` to the listing, run on
  the real `lab::v16::run` with junk registers and junk local words, bit-exact
  against the IR interpreter and native C, steps == lane-local executor.
- `llvm_sharc.v15.module`: the module texts at two placements and the
  absolute image on lab::v16, same results and steps, steps <= syncCycles.

Note on K-1: the emulator tests set MODE1 = 0x14FC | RND32 (K-1 of every
sharc-kc header: RND32 = 1). With the lab::v16 default MODE1 (the observed
Pulsar II word 0x14FC, RND32 = 0, D-034) the float products of `modesel`
differ from binary32 by one unit in the last place in some samples (TEST,
developer run). This concerns every sharc-kc kernel with float arithmetic,
not only V15.
