# Oracle schema `lab.a8kernels.v1`: C-semantics rows for the A8 kernels

These are the expected results of the 14 newer A8 (LLVM sharc-kc) kernels,
for the three-way check: lab assembler words, lab machine and this oracle.
The kernels are clip_knee, clip_knee_abs, comp_knee, biquad, ms_width, pow_n,
smooth8, decay_nest, shaper2, q31_pan, iclamp, phase64, rect_limit and quant.

Every value is derived only from:
- the kernel's C text (`experimental/llvm-sharc/kernels/<k>.c`);
- its ABI manifest (`abi/<k>.abi`; clip_knee_abs uses `clip_knee.abi`,
  because it has the same C and IR built with `--abs-branches`);
- the input domains in `experimental/llvm-sharc/HANDOFF.md`;
- the builtin and conversion mapping in `IR-SUBSET-V8.md` §3–§4;
- the numeric rules of `include/lab/DOMAIN_V3.md` … `DOMAIN_V8.md`.

The sharc-kc interpreter, the native harness, the expected `.s`/`.tsv`
listings, the decoder and the machine are not used.

## Files

| path | content |
|---|---|
| `oracle/a8/<kernel>.tsv` | one TSV per kernel (14 files) |
| `oracle/a8/MANIFEST.sha256` | `sha256sum` format, `<hex>  <file>`, one line per TSV, sorted by name |
| `oracle/generate_a8.py` | the writer: `--seed 21065 --count 150 --out DIR`, `--check DIR`, `--kernel K` (stdout), `--stats` |
| `oracle/a8_exact.py` | primary model: exact Fractions, through the v3_exact/v8_exact op functions |
| `oracle/tests/a8_second.py` | second method: integers only, imports no other oracle module |

## TSV layout

The file is ASCII with LF line endings.

1. Comment lines start with `#`:
   - `# lab.a8kernels.v1`;
   - `# kernel <name> c=<path> abi=<path>`;
   - `# generator oracle/generate_a8.py seed <S> count <N> fixed <F>`;
   - one `# slot <name> <kind> <f32|i32> 0x<addr>` line per ABI slot, in
     argument order (copied from the manifest).
2. A header line: `idx tag outcome <inputs…> <outputs…> error`, separated by
   tabs.
   - **Inputs** are the `sync_in`, `param` and `state` slots, in ABI order. A
     state column holds the value before the sample.
   - **Outputs** are the `state` slots, written `<name>'` (the value after the
     sample), and the `sync_out` slots, in ABI order.
3. One line per row. The F fixed edge rows come first, then the N drawn rows.

| column | meaning |
|---|---|
| `idx` | 0, 1, … |
| `tag` | `edge:<what>` for a fixed row, or the draw bucket (for example `t_ulp`, `rand`, `in_edge+pan_half`). For information only |
| `outcome` | `ok`, `ok_or_rejected` or `rejected` (see below) |
| input and output columns | 8 lowercase hex digits: binary32 bits for `f32` slots, a two's-complement word for `i32` slots. `-` in every output column of a rejected row |
| `error` | `-` for `ok`; `unsupported_number` for `rejected` and `ok_or_rejected` |

### Registers and I7

The kernel ABI passes nothing in registers. Every input and output is a DM
slot, so a row lists only slots. The runner applies research/llvm/MEMORY-MODEL.md:
- **`sync_in` slots:** the value is written at `addr + I7`;
- **`sync_out` slots:** the value is read from `addr + I7`;
- **`param` and `state` slots:** the word at `addr` is used. A state slot's
  new value is read back from `addr`.

Rows do not depend on I7. A runner should run each row with I7 = 0 and
I7 = 1 and require the same outputs. The start status is not part of a row,
and outputs must not depend on it either. Steps, PC/loop stack depths and
final status are not in this schema, because they depend on the listing.

## Outcome classes

A kernel run is the C program with each float operator, comparison, builtin
and conversion mapped to one contract op:
- `* + -` on float map to mul_f32, add_f32 and sub_f32 (DOMAIN_V3 v0.3.1);
- `>` and `<` on float map to comp_f32;
- fabsf, fminf, fmaxf and unary minus map to abs_f32, min_f32, max_f32 and
  neg_f32 (DOMAIN_V8 §3);
- `(int32_t)x` (fptosi) maps to TRUNC and `(float)c` (sitofp, |c| ≤ 2²⁴) to
  FLOAT;
- each `__sharc_*` builtin maps to its instruction (DOMAIN_V8 §4,
  IR-SUBSET-V8 §4);
- integer operations are exact mod 2³² (iclamp, phase64, the quant clamp and
  the pow_n guard), and are always in domain except CLIP.

- **`rejected`:** an operation that C executes on this input, whatever the
  listing, is outside the contract domain. Every such case is
  `unsupported_number`. No A8 kernel can reach `unsupported_state`: the
  compares are COMP-based, and the pow_n guard keeps LCNTR in range. No PC
  is given, because the instruction that rejects depends on the listing.
- **`ok`:** every operation C executes is in domain, **and** so is every
  operation of the arm of each if/else or `?:` that C does *not* select on
  this input. The outputs therefore hold for any listing that computes only
  the operations of the C source, including one that speculates or flattens
  a branch.
- **`ok_or_rejected`:** C executes only in-domain operations, and the given
  outputs are the C result. But an unselected arm contains an out-of-domain
  operation. A listing that evaluates that arm, or the IR interpreter where
  it treats a select as evaluating both values, rejects with
  `unsupported_number`. A listing that branches or uses an IF-conditional
  compute gives the outputs. A runner must accept either the exact outputs
  or that rejection.
  - Example: rect_limit with in = +0. C selects `l`, but `-l` would be
    neg_f32(+0).
  - Unselected arms per kernel:
    - clip_knee: the other branch;
    - comp_knee: `t + (x − t)·slope` when x ≤ t;
    - rect_limit: `-l` when in ≥ 0;
    - quant: the soft-knee expression when c ≤ knee.

    Loops, the pow_n guard and integer selects have no arm with a domain
    condition.

C undefined behaviour is never drawn. In iclamp, `abs(d)` with d = INT_MIN
is undefined (both methods detect it, and the draw is replaced).

## C-semantics choices (as written, no reassociation, no contraction)

- Each binary operator rounds once, in source order and with the source
  parentheses. Examples:
  - biquad is `((b0x + b1x1) + (b2x2 − a1y1)) − a2y2`;
  - shaper2's helper is `x·k + x·(k·k)`, with `k·k` computed in each call;
  - quant's soft value is `((m − h)·0.5 + h)·0.75 + r·0.25`;
  - smooth8 is `y + k·(x − y)`.

  There is no FMA: no source or ABI asks for one. The order in which
  operands are evaluated does not change any value or domain outcome.
- clip_knee computes `d = x − t` before the `if`, so x = t is `rejected`
  (zero sum). comp_knee computes `x − t` only inside its `if`, so x = t is
  `ok_or_rejected`.
- q31_pan:
  - `__sharc_float_q31(x)` is FLOAT x BY −31 (toward zero);
  - `__sharc_fix_q31(f)` is FIX f BY 31 (nearest, ties to even);
  - `q = 1.0f − p` is sub_f32, so pan = 1 is a zero sum;
  - the outa scale is `(int32_t)(0u − (uint32_t)sh)`, i.e. −sh mod 2³². The
    two scale checks (sh and −sh in [−128, 127]) therefore leave sh in
    [−127, 127].
- quant:
  - `(int32_t)x` is TRUNC: the IR-SUBSET-V8 §3 mapping and its HV-truncneg
    domain. C itself defines `(int)(−0.5f)` = 0, but every
    contract-conforming lowering rejects −1 < v < 0, so these rows are
    `rejected`;
  - |x| ≥ 2³¹ is C undefined behaviour for the cast. The `__sharc_fix(x)`
    builtin on the same value is outside its domain as well, so these rows
    are `rejected`, not excluded;
  - the clamp to ±2²⁴ is integer, so `(float)c` is exact (FLOAT = sitofp).
- rect_limit:
  - fminf and fmaxf map to MIN and MAX on N0 operands; NaN and −0 are
    rejected as operands;
  - `x < 0.0f` is comp_f32 against +0.

## Drawing and determinism

- **PRNG:** SplitMix64 from oracle/generate.py, unchanged. Kernel number i (in
  the order of the list above, from 0) uses the seed
  `seed XOR 0x4138000000000000 XOR ((i + 1) · 0x9E3779B97F4A7C15 mod 2⁶⁴)`.
- Fixed edge rows come first. Then `count` rows are drawn per kernel. A draw
  that repeats an earlier input or is C undefined behaviour is replaced.
- The canonical files use seed 21065 and count 150. Their hashes are in
  `oracle/a8/MANIFEST.sha256`.
- The draws cover the domain edges from experimental/llvm-sharc/HANDOFF.md:
  - thr = in ± 1 ulp and thr = in;
  - FIX ties: q31_pan with odd in and pan = 0.5, and quant with in ∈ {±0.5,
    ±1.5, ±2.5, 3, 3.5, …} and steps = 1;
  - ±2³¹ and 2³¹ − 128;
  - scale bounds −129, −128, −127, 127 and 128;
  - carries, wraps and borrows in phase64;
  - pan in (0, 1), pan = 1 − 2⁻²⁴ and pan below 2⁻²⁴, plus pan = 0, 1 and
    > 1;
  - pow_n loop counts 1, 2, 65534 and 65535, and the guard edges 0, 65536,
    −1, INT_MIN, INT_MAX, 0xFFFF0001 and 0x7FFF0000;
  - INT_MIN and INT_MAX words, lo > hi and CLIP with INT_MIN;
  - rect_limit with in = ±0, ceil = |in| and |in| + 1 ulp, and env = |in|;
  - knee = 0 and ±2²⁴, c = knee ± 1, and r = ±step.

  `oracle.a8.rows` checks that the edge tags are present.
