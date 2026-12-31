# sharc-kc IR subset V18 (`table[i]` with a proven run-time index)

Lane A8 (lab/llvm). This file extends `IR-SUBSET-V17.md` and the earlier
subsets, whose rules stay valid. A kernel may now read a `param_array`, and
read or write a `state_array`, at a **data-dependent index**, as long as the
compiler proves `0 <= index < N` from the IR. Until now an array slot needed
an affine index of a counted loop's induction variable (IR-SUBSET-V9.md §2).
The V15 local arrays use the same proof: an index that cannot be proven is
refused. No new machine form is used. The access is the V15 sequence: a
Type 14 store to a transfer word, a Type 14 load into M, and a Type 3
premodify `DM(Mm, Ia)`. Diagnostics cite this file as `IR-SUBSET-V18.md §n`.

Kernels without such an access compile exactly as before, and every earlier
golden is unchanged (TEST, llvm_sharc.*).

Evidence classes are those of SPEC.md:
- **DOC:** public manual, page cited.
- **OBS:** authorized measurement.
- **TEST:** a named CTest of this lane.
- **HYP:** not established.

## 1. The proof

The index is the one variable GEP index over 4-byte elements: an i32, or a
zext/sext of an i32 to i64. A constant element offset may be added (`x + k`).
The compiler computes a signed range `[lo, hi]` for the i32 value `x`, adds
`k`, and accepts the access only if `0 <= lo + k` and `hi + k <= N - 1`. It
gets the range from two sources.

**1. The definition of `x`.** This is a separate function from the range used
by the earlier proofs, which is unchanged.

| IR form | range |
|---|---|
| constant `c` | `[c, c]` |
| `and x, m` with a constant `m >= 0` | `[0, m]`; so `x & (2^k - 1)` gives `[0, 2^k - 1]` |
| `lshr x, k` with `1 <= k <= 31` | `[0, 2^(32-k) - 1]` |
| `umin(x, m)` with a constant `m >= 0` | `[0, m]` |
| `smax(a, b)` and `smin(a, b)` | the max or min of the two bounds; `min(max(x, 0), N - 1)` gives `[0, N - 1]` |
| `zext iN y to i32` with `N < 32` | `[0, 2^N - 1]`; this covers a narrow bit field |
| `select c, a, b` | the union of the two ranges |
| `add x, c`, `mul x, c` (`0 <= c <= 65535`), `shl x, c` (`c <= 15`) | the range of `x` moved or scaled; only if the range of `x` is bounded and the result cannot leave i32 |
| anything else, for example a load | unbounded |

**2. Dominating compares on the same value `x`.** These are a conditional
branch on `icmp pred x, C` or `icmp pred C, x`, where the edge taken
dominates the access (on the false edge the inverse predicate applies).

- `ult C` (with `C > 0`) bounds both sides: `[0, C - 1]`. `ule C` gives
  `[0, C]`. This is the C form `(uint32_t)i < N`.
- `slt`, `sle`, `sgt` and `sge` each bound one side. So `if (i >= 0 && i < N)`
  needs both compares.
- `eq` fixes the value. `ne`, `ugt` and `uge` give no bound.

The compare must test the same IR value as the index. A compare of `x + 1`
does not bound `x`.

**urem.** `urem i, N` is still refused as an opcode. The contract has no
divide instruction, so `urem` by a constant that is not a power of two has no
exact lowering in it. clang -O1 already turns `i % 2^k` on an unsigned value
into `and i, 2^k - 1`, and that form is accepted.

**The refusal** names the bound that is missing (TEST, llvm_sharc.v18.negative):

```
array slot 'tab': ... (IR-SUBSET-V9.md §2); nor a proven data-dependent index:
the index `%i = and i32 %x, 16` has the proven range [0, 16], not inside [0, 16);
the upper bound 16 is >= N = 16 (a mask needs 2^k <= N, a compare or clamp N - 1)
(IR-SUBSET-V18.md §1)
```

The other messages are "missing upper bound: no mask, clamp, shift or
dominating compare bounds it below N" and "missing lower bound: a signed
index needs i >= 0 (...)". They print the range as far as it is proven, for
example `[unbounded, 11]`.

**V15 locals.** A data-dependent local index needs the same proof. Before
V18 it was accepted unproven, and the IR interpreter flagged an
out-of-bounds index as UB. Every earlier kernel and test still passes
(TEST), so no accepted kernel relied on an unproven local index.

## 2. The lowering

Each array with a data-dependent access gets one I register. The prologue
sets it with `B a = <base>`, a B write that also sets I. L is never set because the premodify form does not change I and ignores L
(DOMAIN_V9 A9-1, as in IR-SUBSET-V15.md §3; the V18 emulator test runs with
junk L, TEST).

One M register serves all such accesses. The contract has no
register-to-M move (IR-SUBSET-V15.md §3). So the index reaches M through a
private transfer word, and the DAG-write stall after the M load is counted
by the flow model (UM p. 13-4, DOC):

```
DM(xfer) = Rx;          T14  table index to the transfer word
M0 = DM(xfer);          T14  table index into M
R1 = DM(M0, I1);        T3   pattern[x]          (or DM(M0, I0) = R1 for a store)
```

There are two improvements over the V15 sequence. Neither changes code that
has no array-slot access, so local-array code is unchanged.

- **M reuse.** A later table access in the same block, with the same index
  value and offset, reuses M and costs one Type 3 word. M only ever holds
  these indices. The reuse is reset at every block start and at every helper
  call.
- **Offset I registers.** An access at `x + k` with `0 < k < N` gets its own
  I register, based at element `k` (`B j = base + k`), while DAG1 registers
  remain. It then shares M with the access at `x`. For example, chordstep's
  `chords[3c]`, `chords[3c+1]` and `chords[3c+2]` cost one transfer and
  three Type 3 words. When no register remains, `x + k` is added and
  transferred.

**The transfer word** is one word of the `.abi` local area. A kernel that
reads an array slot at a data-dependent index must declare `local <DM
address> 1`. Without it, the access is refused: "add `local <DM address> 1`
(IR-SUBSET-V18.md §2)". In the module form, the local area is `_priv + off`
after the spill words, as in V15.

Array slots stay as they were (IR-SUBSET-V9.md):
- A `param_array` is read-only. A store at a proven index is still refused.
- A state_array element written at a data-dependent index has no
  read-before-write check: it is state and carries over from sample to
  sample.
- I7 is never used.

## 3. What the compiler assumes about the table's layout

This section is the contract for the host side, and the input to the module
lane.

1. **Contiguous words.** A table of N elements is N consecutive 32-bit DM
   words. Element `e` is at `base + e`, with no stride, no double buffer and
   no I7 offset. In the absolute form, `base` is the `.abi` address. In the
   module form, it is `_priv + off`, from the writer's private layout in
   `.abi` order, as MODULE-PACKAGING.md lays out every array.
2. **A fixed base.** The base is an immediate that is resolved when the code
   is linked or relocated (`B a = _priv + off`), and it is set again at every
   sample entry. There is no pointer word, so the host cannot move the table
   at run time.
3. **The host owns the values.** The kernel never writes a param_array. A
   state_array is the kernel's own state. The host may initialize it, but it
   should not write it while the module runs.
4. **Word atomicity only.** Each element is read once per access as one word.
   A host write in the middle of a sample can therefore give that sample a mix
   of old and new elements, but never a torn word (HYP for the real host; the
   single-word behaviour is shown for async words in IR-SUBSET-V17.md §4,
   TEST). A kernel that needs a consistent table must get it from the host,
   for example by double-buffering a whole table under a select param.
5. **Range.** The kernel itself guarantees `0 <= index < N` (§1). The host
   does not need to clamp or pad the table.

**"A table made of pads that lie one after the other"** (the VCV developer's
suggestion) fits this model only if those pads are single words at
consecutive addresses (stride 1, no I7 pair). That describes the V17 async
pads, not the double-buffered sync/param pads, whose pairs are selected by
I7. A table of double-buffered pads would need a stride-2 form with an I7
base, which this subset does not have. How the host writes a table, and
whether pads can be laid out like this, is the module/driver lane's question
(HANDOFF.md, "For the module lane").

## 4. Kernels (tables/)

The kernels are original code: C, clang-18 .ll (the flags of
tools/build_kernels.sh) and .abi.

- **ptable:** `out = table[place & 15] * gain`, with a 16-entry f32
  `param_array` and `place` an i32 param. This is the VCV example. 15
  instructions, 1 Type 3 access.
- **seq3:** an SEQ-3-like 8-step sequencer.
  - A rising clock edge advances `step` (mod 2^31).
  - `cv = pattern[step & 7]` (a param_array).
  - With `rec` set, the input is written to `rows[step & 7]` (a
    state_array), and `recorded = rows[step & 7]`.
  - 37 instructions, 3 Type 3 accesses (one store, two loads).
- **chordstep:** a Chord-Steps-like chord table, 4 chords of 3 i32 notes
  (N = 12, not a power of two).
  - The selector is clamped with smax/umin to 0..3, and the notes are
    `chords[3c + {0,1,2}] + transpose`.
  - The bass note `chords[pos] + transpose` is read only under
    `(uint32_t)pos < 12` (a dominating unsigned compare).
  - 37 instructions, 4 Type 3 accesses, 3 offset I registers.

## 5. Cost against a switch lookup (TEST, llvm_sharc.v18.cycles)

`out = tab[x & (N-1)] * gain` is written two ways:
- **table:** the V18 index form;
- **switch:** `switch` on `x & (N-1)`, with one block per case that loads a
  constant element, and a phi. This IR is generated, because clang -O1 folds
  such a C switch into a select of pointers, which the subset refuses.

Both are compiled with `--contract 17 --module` and bounded by the module
lane's flow model (syncCycles, the worst path). The flow model counts Type 18
as one cycle, as in check_cycles16.py (HYP).

| N | table: instructions / syncCycles | switch: instructions / syncCycles |
|---|---|---|
| 4 | 15 / 17 | 27 / 26 |
| 8 | 15 / 17 | 50 / 29 |
| 16 | 15 / 17 | 90 / 33 |

The table form has a fixed cost: three words plus the DAG-write stall of
`M0 = DM(xfer)` after the store. It does not depend on N. The switch costs
more cycles as N grows and more code words for every case. ptable, seq3 and
chordstep are bounded at 17, 41 and 40 cycles. The table is
expected/v18/cycles.tsv. These numbers come from the model, not from
hardware (HYP until measured).

## 6. Tests

| CTest | what it checks |
|---|---|
| `llvm_sharc.v18.golden` | IR interpreter == native C (GCC 13) == lane-local executor (4 option sets x I7 0/1). 64 vectors x 24 samples per kernel, with index sources that include INT32_MIN/MAX, -1, N - 1, N, 2N and random values. Goldens expected/v18/<k>.s17 and module/<k>.s17. Nine IR cases (mask, a narrow mask on N = 12, lshr, umin, smin/smax clamp, a narrow-field zext, a dominating ult, two dominating signed compares, mul of a clamp with an offset), 1,280 executor runs each. |
| `llvm_sharc.v18.negative` | Refused: an off-by-one mask (`& 16`, N = 16); `& 15` on N = 12; no bound; `slt 12` without a lower bound; `sge 0` only; the compare on the wrong edge; a compare of another value; `smax(x, 0)` only; `lshr 27` on N = 16; a mul that may wrap; `(x & 7) + 5` on N = 12; urem; no local area; a store into a param_array. Each message is checked for the bound it names. |
| `llvm_sharc.v18.emulator` | lab-asm `--contract 17` words decode with the real `lab::v17::decode` to the listing and run on `lab::v17::run` under MODE1 0x14FC. 6,144 runs per kernel are bit-exact with the IR interpreter and native C, and take the same steps as the executor. Also checked: MODE1 restored; only outputs, state, state arrays, the transfer word and the MODE1 save word change; junk L registers. The asm21k words (expected/v18/asm21k_words.tsv) equal the lab-asm words. |
| `llvm_sharc.v18.module` | The --module texts, with the tables as private words at an odd `_priv` (0xD601) and I7 alternating, agree with the IR interpreter (768 samples per kernel). |
| `llvm_sharc.v18.cycles` | §5. |

## 7. Open

- **HV (HYP).** The real host and DSP behaviour of a host-written
  param_array (§3.4), and the cycle numbers on hardware.
- **urem.** `urem` by a constant that is not a power of two stays refused.
  An exact lowering would need a multiply-high sequence, which is outside
  the contract's integer subset.
- **The proof is local.** It does not see facts proven in other functions,
  facts carried through a phi (except a select), or loop-carried ranges.
  Such a kernel must mask or clamp at the access.
