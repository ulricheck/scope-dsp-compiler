# Oracle schema `lab.a8v9.v1`: rows for the four A8 contract v0.9 kernels

Expected results for the sharc-kc v0.9 kernels delayv, fir8, comb and
blockgain, for a three-way check (lab-asm words, lab machine, this oracle).

Derived only from:
- the C text, `experimental/llvm-sharc/kernels/<k>.c`;
- the slot lists, `experimental/llvm-sharc/abi/<k>.abi`;
- the stated input domains, `experimental/llvm-sharc/HANDOFF.md` (the v0.9
  kernel table) and `IR-SUBSET-V9.md` §1 and §3 (the `__sharc_circ_*`
  builtins: wrap(q) = B + ((q − B) mod L), p ∈ [B, B + L), |k| < L, |s| < L);
- `include/lab/DOMAIN_V9.md` §3 (Type 3 circular rules and the UM 4-10
  update) and `DOMAIN_V3.md` v0.3.1 (mul_f32, add_f32).

Not used: the sharc-kc IR interpreter, the native C harness
(tests/host_kernels9.cpp), the expected `.s` / `.v9.tsv`, the lane's
executor, lab-asm, the decoder and the machine.

## Files

| path | content |
|---|---|
| `oracle/a8v9/rows.json` | the rows, seed 21065, count 160 (committed; equals the generator output) |
| `oracle/generate_a8v9.py` | `--seed S --count N` (N drawn rows per kernel) to stdout; `--check FILE` |
| `oracle/a8v9_exact.py` | primary model: a `Circ` object with the DOMAIN_V9 §3 checks and v9_exact.circular (UM 4-10); floats through v3_exact |
| `oracle/tests/a8v9_second.py` | second method: parses the .abi files, builds a DM word map for I7 = 0 and 1, runs the C bodies on it with the mod-L wrap, decides the circular domain before computing values, integer binary32 from tests/a8_second.py |
| `oracle/tests/test_a8v9_{rows,repeat,second,mutation}.py` | CTest `oracle.a8v9.rows`, `.repeat`, `.second`, `.mutation` |

~~~bash
python3 -I -B oracle/generate_a8v9.py --seed 21065 --count 160 | sha256sum
# e7b77a8a9244785ba0b3bed41d95bc9c813b163acf7aaef64e268128791b50b9  (726 rows: 86 fixed + 4 x 160 drawn)
~~~

Bytes: `{"schema":"lab.a8v9.v1","rows":[\n` + one compact JSON row per line
joined by `,\n` + `]}\n`. Words are 8 lowercase hex digits (binary32 bits for
f32 slots, two's complement for i32 slots and pointers).

## Row (exact keys, in this order)

|key|meaning|
|---|---|
|`kernel`|`delayv`, `fir8`, `comb`, `blockgain`|
|`tag`|`edge:<what>` for a fixed row; the draw bucket of a chain's first sample (`rand`, `bad_p`, `bad_d`, `bad_step`, `g_ood`, `c_ood`, `big`, `t_ood`, `g_big`, `w_ood`); `chain` for later samples. Information only|
|`chain`|string id, `<kernel>.e<i>` (fixed) or `<kernel>.<n>` (drawn)|
|`seq`|position in the chain, 0, 1, …|
|`i7`|the I7 value to run with (alternates within a chain, like the double-buffer select). The outcome does not depend on it|
|`inputs`|every non-`sync_out` slot in ABI order: `sync_in` and `param` a word; `param_array` / `state_array` a list of N words; `circ` `{"ptr": word, "buf": [L words]}` (the pointer word and the buffer, lowest address first)|
|`outcome`|`ok` or `rejected`|
|`error`|null, `unsupported_state` or `unsupported_number`|
|`reject_pc`|null for ok; `any` for rejected (see below)|
|`out`|ok: every `sync_out` slot in ABI order, a word; null when rejected|
|`state`|ok: every `circ` and `state_array` slot after the call (same form as `inputs`; the circ `ptr` is the pointer word stored back at exit); null when rejected|

Running a row (research/llvm/MEMORY-MODEL.md, IR-SUBSET-V9 §1): write
`sync_in` at addr + I7, `param` and array words at their addresses, a circ
slot's words at base…base + L − 1 and its pointer at the ptr address; run;
read `sync_out` at addr + I7 and the state words and pointer word back. The
region and the junk-filled DAG registers are the runner's (IR-SUBSET-V9 §4).

**Chains.** Within a chain, sample seq + 1 has as its state inputs exactly
the `state` of sample seq (asserted), with new `x` (and, for delayv, `d` and
sometimes `step`). A runner may run each row on its own or a chain on one
Machine, carrying the DM state. A chain ends at a rejected sample.

## Kernel models (C order, one rounding per operator)

- **delayv** (B C240, L 16, ptr C210): y = buf[wrap(p + s32(d))];
  buf[p] = x (moved, never computed on: any bits); p = wrap(p + s32(step));
  out = y ⊗ g.
- **fir8** (B C230, L 8, ptr C211): hist[p] = x; p += 1; for k = 0…7:
  snap[k] = hist[p], p += 1, acc = acc ⊕ (c[k] ⊗ snap[k]) from acc = +0. So
  snap = history oldest first, ending with x, and p ends at wrap(p₀ + 1).
  The first add is +0 ⊕ product (a zero product gives a zero sum, rejected).
- **comb** (B C250, L 12, ptr C212): d = buf[p], m = buf[wrap(p + 5)],
  y = x ⊕ (g ⊗ d), buf[p] = y, p = wrap(p − 1); out = y, tap = m ⊗ t.
- **blockgain** (no circ): buf[0] = x; buf[k] = buf[k] ⊗ g (k = 0…15);
  y = (…((buf[0] ⊗ w[15]) ⊕ buf[1] ⊗ w[14]) ⊕ …) ⊕ buf[15] ⊗ w[0];
  mat[32r + 3] = mat[32r + 3] ⊗ g (r = 0…3); edge = buf[15] ⊕ mat[99] (the
  new mat[99]). Input buf[0] and the other 124 mat words are never computed
  on and may hold any bits.

## Rejections

- **`unsupported_state`** where DOMAIN_V9 §3 decides it: the saved pointer
  outside [B, B + L) (i_outside), or |d| ≥ 16 / |step| ≥ 16 for delayv
  (m_range; INT32_MIN included). Every circular access of these kernels is
  a validating Type 3 (IR-SUBSET-V9 §3), so a bad p is caught before any
  wrong word is touched. blockgain has no circular buffer and no such row.
- **`unsupported_number`**: a float operation C executes is outside
  DOMAIN_V3 (invalid operand such as NaN, ±Inf, a denormal or −0, overflow,
  a result below 2⁻¹²⁶, a zero sum, a −0 product).
- **Order.** In fir8 and comb every float op depends on a circular read, and
  in delayv the product depends on the read at offset d. The only input with
  two possible classes is delayv with a bad step *and* an out-of-domain
  product (the listing may compute the product before the advance); such
  inputs raise `Ambiguous` in the primary and are never drawn.
- **`reject_pc` is `any`:** the rejecting instruction depends on the
  listing, which this oracle does not use. A runner compares the error class
  only (a rejected run may already have written earlier words, e.g. delayv's
  buf[p] before a bad step).

## Fixed rows (86)

- **delayv (39):** every p with d ∈ {15, −15, 8, 0} and step ∈ {1, −1, 15,
  −15} (both wrap directions); top wrap (p = C24F, d = step = +1 → C240);
  bottom wrap (p = C240, d = step = −1 → C24F); a NaN x stored (ok); p ∈
  {C23F, C250, C251, C260, 0, ffffffff}; d and step ∈ {16, −16, 17,
  INT32_MAX, INT32_MIN}; product overflow, NaN g, −0 read, product
  underflow.
- **fir8 (18):** every p with c = 1, 1/2, …, 1/128; p ∈ {C22F, C238, C239,
  C240, 0, ffffffff}; a zero first product, a sum overflow, c[0] = −0, x
  cancelling the oldest sample in a partial sum that is not zero overall.
- **comb (23):** every p (p = C250 walks back to C25B); the same 6 bad
  pointers; a zero sum; g ⊗ d overflow; t = +Inf; g = +0 with d > 0 (ok) and
  with d < 0 (−0 product, rejected).
- **blockgain (6):** buf[0] input NaN (overwritten, ok); all ones (y = 16,
  edge = 1 + mat[99]); gain overflow; w[0] = −Inf; mat[99] = −0; edge zero
  sum.

## Drawing (SplitMix64 of generate.py, seed XOR 0x4138563900000000 XOR (kernel index + 1))

Per kernel, chains until `count` drawn rows. A chain is one sample with
probability 1/2, else 2…35 (delayv), 2…19 (fir8), 2…27 (comb), 2…4
(blockgain) samples; the first sample's I7 is random and then alternates.
First sample: buffer and state words normal with exponent −6…6 (blockgain
mat: random bits except the four used words), gains exponent −2…0;
p = B 1/4, B + L − 1 1/4, else uniform; offsets |k| ≤ L − 1 (edges 1/8).
Out-of-domain starts (2/16 bad pointer from {B − 1, B + L, B + L + 1,
B + 2L, 0, ffffffff, B − L, below, above}; 1/16 each of the kernel's other
buckets: delayv bad d / bad step / g invalid or huge; fir8 invalid c / huge
products; comb invalid t / huge g; blockgain invalid w / huge g). Later
samples: a new normal x; delayv new d, and a new step 3/4 of the time.

## Seed 21065 counts (TEST)

| kernel | rows | fixed | ok | unsupported_state | unsupported_number | chains (> 1 sample) | longest |
|---|---|---|---|---|---|---|---|
| delayv | 199 | 39 | 176 | 18 | 5 | 54 (8) | 33 |
| fir8 | 178 | 18 | 162 | 10 | 6 | 49 (14) | 17 |
| comb | 183 | 23 | 171 | 8 | 4 | 39 (10) | 23 |
| blockgain | 166 | 6 | 149 | 0 | 17 | 93 (39) | 4 |
| total | 726 | 86 | 658 | 36 | 32 | | |

Every pointer position has ok rows; each circ kernel has a chain longer than
L (a full walk around the buffer); I7 0 and 1 both occur for every kernel.
