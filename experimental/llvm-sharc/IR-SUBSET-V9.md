# sharc-kc IR subset, contract v0.9 extension (DAG1 addressing)

Lane A8 (lab/llvm). This file extends `IR-SUBSET-V8.md`, `IR-SUBSET-V7.md`
and `research/llvm/IR-SUBSET.md`. Those rules stay valid. Diagnostics cite
this file as `IR-SUBSET-V9.md §n`. Everything not listed here is rejected
with exit status 2 and a diagnostic. Each new rejection has a case in
`negative/cases.tsv` (or, for manifests, in `tools/check_abi.py`). The
contract references are `include/lab/contract_v9.hpp` and
`include/lab/DOMAIN_V9.md`.

The rule has not changed: **the emitted code computes the LLVM IR result on
every in-domain input.** An input on which an emitted instruction would leave
the contract domain is a documented kernel input-domain restriction. The IR
interpreter marks such an input out of domain. On the machine, every such
input in this file gives `unsupported_state`, and the tests check this.

Hard limits (all enforced, and all checked by `tools/check_asm.py --v9` or
the emulator test):
- every move is unconditional;
- I7 is never postmodified, and I7, M7, L7 and B7 are never written;
- Type 4 immediate postmodify is used only with L = 0;
- circular postmodify is used only through Type 3 with an M register, with
  |M| < L and B ≤ I < B + L;
- there is no MODIFY, no DAG2/PM data access and no compute in a move;
- every I, M, L and B the code relies on is set explicitly in the kernel. B is
  written before I. Every linear index register gets L = 0 explicitly.

## 1. ABI slots

Two new manifest forms (`src/abi.cpp`):

    slot <arg> <name> param_array|state_array <f32|i32> <addr> <N>
    slot <arg> <name> circ f32 <base> <L> <ptr>

- `param_array`: N words at addr..addr+N−1, read-only, 1 ≤ N ≤ 1024.
- `state_array`: as `param_array`, but read and write. The words persist
  across samples.
- `circ`: a circular buffer of L words at base..base+L−1, with 2 ≤ L ≤ 1024
  (the "small bound"), and a **pointer word** at ptr that holds the saved
  index pointer p, a DM address.
  - **Input domain: B ≤ p < B + L.** An out-of-range p is out of the
    kernel's domain; the machine stops with `unsupported_state` at the first
    circular access.
  - The type must be f32, because the builtins are float.
  - The pointer word must not lie inside its own buffer.
- Array and circ slots may not overlap each other or any other slot (the
  pointer word counts). They may not touch the short-word space
  0x10000–0x1FFFF (DOMAIN_V9 §3).
- Golden layout (`Abi::flat`): a scalar slot is 1 word, an array N words,
  and a circ L words followed by the pointer word. For older kernels this is
  the same as before.

## 2. Linear arrays

A load or store whose address is `getelementptr` from an array slot
argument is accepted when all of the following hold:
- **Single index.** Either a 4-byte element type (`float`, `i32`), or an
  `i8` byte offset that is a multiple of 4. Nested GEPs add up.
- **Affine index.** The index is an affine function s·iv + o of the
  innermost enclosing counted loop's induction variable, or a constant
  (s = 0). It is built from:
  - constants and the induction variable;
  - `zext`/`sext`;
  - `add`/`sub`, and `mul` by a constant;
  - `shl` by a constant;
  - `and` with 2ⁿ−1 and `xor` with 2ⁿ−1 when the operand provably lies in
    [0, 2ⁿ−1] (clang turns `15 − k` into `k ^ 15`);
  - `or` with C when the operand's low bits are provably zero (clang turns
    `32·r + 3` into `(r << 5) | 3`).

  Type wrap is checked over the induction variable's range. The induction
  variable of an outer loop is rejected.
- **In bounds.** For every iv in [init, init + max_count − 1], the element
  index lies in [0, N). Here max_count is the constant trip count, or the
  range-guard bound of a register trip count.
- **Use.** The pointer is used only as a load or store address. It does not
  escape, is not compared, stored or selected, and is not passed to a call.
- **Types.** The access type equals the slot type. A store to a
  `param_array` and a store of a constant are rejected.

The induction variable and its index arithmetic may now be used (v0.7
rejected any use), but only inside GEP indices of array slots. That
arithmetic is absorbed: it is never lowered. Any other use of the
induction variable keeps the v0.7 diagnostic.

Counted loops (DO UNTIL LCE) may now start the induction variable at a
constant 0 ≤ init ≤ 65535. Passes = N − init. A register trip count still
needs init = 0 (diagnostic "must start its induction variable at 0").

Lowering (`plan_dag`, `src/subset.cpp`):

| access | emitted | form |
|---|---|---|
| constant index o | `Rn = DM(addr + o)` / `DM(addr + o) = Rn` | Type 14 absolute |
| stream (s ≠ 0), not the last access of its stream in the pass | `Rn = DM(0x0, Ik)` / `DM(0x0, Ik) = Rn` | Type 15, premodify by 0, I unchanged |
| last access of the stream in the pass, −32 ≤ s ≤ 31 | `Rn = DM(Ik, s)` | Type 4, L = 0 |
| last access, other s | `Rn = DM(Ik, Mm)` with Mm = s | Type 3, L = 0 |
| before the loop's DO | `Bk = addr + s·init + o` | Type 17. The B write also sets I (DOMAIN_V9 §2). B is never read with L = 0 |
| kernel entry | `Lk = 0` for every linear register, `Mm = s` for each distinct M constant | Type 17 |

A stream is one (loop, slot, s, o). Its accesses share Ik: a load and a store
of `buf[k]` in an in-place loop use one register. Every access of a stream
must lie in one block that dominates the loop latch, so it runs exactly once
per pass. Otherwise the kernel is rejected. v0.7 loop bodies are straight
line anyway.

## 3. Circular buffers (`kernels/sharc_kernel.h`)

    float __sharc_circ_read(const float *buf, int32_t k);  // word at wrap(p + k); p unchanged
    void  __sharc_circ_write(float *buf, float v);         // word at p = v; p unchanged
    void  __sharc_circ_advance(float *buf, int32_t s);     // p = wrap(p + s)

Here wrap(q) = B + ((q − B) mod L), with the mod non-negative. For |k| < L
this is exactly the UM 4-10 rule of DOMAIN_V9 §3: I + M ≥ B + L gives −L,
and I + M < B gives +L.
- **Implementations.** The IR interpreter uses `circ_step` in
  `src/v8num.cpp`. The native host C (`tests/host_kernels9.cpp`) walks |k|
  single steps with its own wrap.
- **Arguments.** `buf` must be the circ slot argument itself. k and s must be
  a constant with |k| < L (checked at compile time), or a load of an `i32`
  param slot. |k| ≥ L and an out-of-range p are out of domain (the
  interpreter and the native C both report them; the machine gives
  `unsupported_state`).
- **Param offsets.** A param offset is loaded straight into an M register
  with Type 14 (`Mm = DM(addr)`), at the position of the IR load. That load
  may have no other use. R-to-M register moves are not in v0.9, so an offset
  computed in R registers is rejected.
- **Direct access.** A load, store or GEP on a circ slot is rejected.

Lowering (Ia is the buffer's index register, Ic its read cursor):

| IR | emitted |
|---|---|
| kernel entry | `Ba = B; La = L; Ia = DM(ptr)` (Type 17, 17, 14: B, then L, then I). If the buffer has a non-zero-offset read, also `Bc = B; Lc = L` |
| `read(buf, 0)` or `write(buf, v)`, followed in the same block by `advance(buf, c)` with a constant c (no other op on buf in between) | one Type 3 `R = DM(Ia, Mm)` / `DM(Ia, Mm) = R` with Mm = c: the access and the advance are fused |
| `read(buf, 0)` / `write` otherwise | Type 3 with an M register = 0. This checks B ≤ I < B + L on the machine |
| `advance(buf, s)` not fused | `Rt = DM(Ia, Mm)` with Mm = s: a dummy read, Type 3 |
| `read(buf, k)`, k ≠ 0 | `[DM(ptr) = Ia;] Ic = DM(ptr); Rd = DM(Ic, Mk); Rd = DM(0x0, Ic)`. The first store is present only if the kernel advances buf. The Type 3 checks the domain and moves the cursor to wrap(p + k); the Type 15 reads that word |
| kernel exit | `DM(ptr) = Ia` (Type 14), then `La = 0` and `Lc = 0` (the sync ABI preset of L, K-2) |

Because every circular access goes through a validating Type 3, an
out-of-domain p never reads or writes a wrong word. The machine stops first.

## 4. Register convention

- **I0–I6** are allocated in this order: one per circular buffer, plus its
  cursor if needed, then the streams of each loop. A loop's streams start
  after those of its parent loop, and sibling loops reuse registers. A
  kernel that needs an eighth index register is rejected; the diagnostic
  names I7.
- **I7** stays the sync double-buffer select (I7 = wclk & 1, L7 = 0; K-1). It
  is never postmodified or written.
- **M0–M7** are all allocatable. Constants are deduplicated, then each param
  offset load gets its own register. A ninth M is rejected.
- **L and B** follow their I register. No I, M, L or B value is assumed at
  entry. The emulator test fills every DAG1 register except I7/L7 with junk
  before each run, and it checks that unnamed DAG1 registers are unchanged
  and every named L is 0 at exit.

**Open point (not implemented): the ADI C-runtime convention.** In the ADI C
runtime, I7 is the stack pointer (with I6 the frame pointer, and M5/M6/M7 and
M13/M14/M15 holding the constants 0, 1 and −1; this is from memory of the
ADI compiler manuals and not checked against a cleared document in this
repository). The sync-module ABI used here
gives I7 the double-buffer role instead. Linking sharc-kc code with
ADI-compiled code would need a different I7 role and reserved M registers.
That decision belongs to the coordinator (ABI owner). Nothing here depends
on it.

## 5. Out-of-scope forms (rejected)

- Postmodify through I7; Type 4 with a circular L.
- Conditional moves (`IF c DM…`) and a pointer `select` feeding an address.
- MODIFY, bit-reverse, DAG2/PM data and compute-with-move.
- R-to-M or R-to-I register moves.
- A store of a constant to an array or circ slot (materialise it via
  arithmetic, as for scalar slots).
- Array access inside internal functions (only kernel arguments are slots).

## 6. Listing (`--listing9`)

- The columns are those of the v0.7/v0.8 listing plus `mreg` and `dag`,
  before `source`. `dag` is one of none, i, m, l, b. `op` uses the
  lab::v9::Op names (`dm_load_post`, `dm_store_post6`, `dag_load_imm`,
  `dag_load_abs`, `dag_store_abs`, and so on).
- For Type 4 the `imm` field holds the raw 6-bit field.
- A kernel that uses any v0.9 form refuses `--listing7` and `--listing8`
  (exit 3, note "uses contract v0.9 forms").
- Older kernels never use v0.9 forms, and their outputs are byte-identical.
