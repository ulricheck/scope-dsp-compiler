# Oracle schema `lab.a8v10.v1`: rows for the four A8 contract v0.10 kernels

Expected results for the sharc-kc v0.10 (shifter) kernels xorshift,
bitcrush, field12 and flagrot, for a three-way check (lab-asm words, lab
machine, this oracle).

Derived only from:
- the C text, `experimental/llvm-sharc/kernels/<k>.c`;
- the slot lists, `experimental/llvm-sharc/abi/<k>.abi`;
- the stated input domains, `experimental/llvm-sharc/HANDOFF.md` (the v0.10
  kernel table) and `IR-SUBSET-V10.md` §1 (a register shift count outside
  0..31 is poison, out of domain) and §2 (rotates use k mod 32, no
  restriction);
- `__sharc_float_q31` as `IR-SUBSET-V8.md` §4 states it: RZ32(x · 2⁻³¹),
  +0 for x = 0, every x;
- C / LLVM i32 semantics (shl, lshr, ashr; the modular int conversions and
  the i16 / i8 truncation then sign extension the field12 comment states);
- `include/lab/DOMAIN_V10.md` only for the class of the one rejection
  (bitcrush, s outside 0..31 → `unsupported_number`).

Not used: the sharc-kc IR interpreter, the native C harness
(tests/host_kernels10.cpp), the expected `.s` / `.v10.tsv`, the `.ll` files,
the lane's executor, lab-asm, the decoder and the machine.

## Files

| path | content |
|---|---|
| `oracle/a8v10/rows.json` | the rows, seed 21065, count 160 (committed; equals the generator output) |
| `oracle/generate_a8v10.py` | `--seed S --count N` (N drawn rows per kernel) to stdout; `--check FILE` |
| `oracle/a8v10_exact.py` | primary model: Python int ops masked to 32 bits; a shift helper raises on a count outside 0..31; float_q31 by bit_length and truncation |
| `oracle/tests/a8v10_second.py` | second method: parses the .abi files, builds a DM map for I7 = 0 and 1, holds every word as a 32-character bit string (shifts and rotates are slices, logic per character, negation by ripple carry), decides the bitcrush domain on the string, float_q31 from the first '1' |
| `oracle/tests/test_a8v10_{rows,repeat,second,mutation}.py` | CTest `oracle.a8v10.rows`, `.repeat`, `.second`, `.mutation` |

~~~bash
python3 -I -B oracle/generate_a8v10.py --seed 21065 --count 160 | sha256sum
# 5589cdfcfb2e9d77ad4a4af560d04889ef64fd979f2b30b6ea2aaefcbe1c7fef  (1197 rows: 557 fixed + 4 x 160 drawn)
~~~

Bytes: `{"schema":"lab.a8v10.v1","rows":[\n` + one compact JSON row per line
joined by `,\n` + `]}\n`. Words are 8 lowercase hex digits (two's
complement for i32 slots, binary32 bits for f32 slots).

## Row (exact keys, in this order; as lab.a8v9.v1)

|key|meaning|
|---|---|
|`kernel`|`xorshift`, `bitcrush`, `field12`, `flagrot`|
|`tag`|`edge:<what>` for a fixed row; the draw bucket of a drawn row or chain start (`rand`, `small`, `bit`, `holes`, `s_edge`, `s_ood`, `s_word`, `k_small`, `k_word`, `k_neg`, `k_big`); `chain` for later samples. Information only|
|`chain`|string id, `<kernel>.e<i>` (fixed) or `<kernel>.<n>` (drawn)|
|`seq`|position in the chain, 0, 1, …|
|`i7`|the I7 value to run with (alternates within a chain). The outcome does not depend on it|
|`inputs`|every non-`sync_out` slot in ABI order (`sync_in`, `param`, `state`), a word each|
|`outcome`|`ok` or `rejected`|
|`error`|null or `unsupported_number`|
|`reject_pc`|null for ok; `any` for rejected|
|`out`|ok: every `sync_out` slot in ABI order, a word; null when rejected|
|`state`|ok: every `state` slot after the call (xorshift: `{"state": word}`; the other kernels have none: `{}`); null when rejected|

Running a row (research/llvm/MEMORY-MODEL.md, as for a8v9): write `sync_in`
at addr + I7, `param` and `state` words at their addresses; run; read
`sync_out` at addr + I7 and the state word back.

**Chains** (xorshift only, the one kernel with a state slot): sample seq + 1
has as its `state` input exactly the `state` of sample seq (asserted). A
runner may run each row on its own or a chain on one Machine, carrying DM.
The other kernels' rows are all single samples.

## Kernel models (C order)

- **xorshift:** x = state; x ^= x << 13; x ^= x >> 17 (logical); x ^= x << 5;
  state = raw = x; noise24 = (int32)x >> 8 (arithmetic); noisef =
  float_q31(x). 0 is a fixed point.
- **bitcrush:** s = s32(drop). If s ∉ 0..31: rejected. q = (x >>ₐ s) << s,
  a = x >>ₐ s, u = x >>ₗ s, h = x << s, g = x >>ₐ 3, qf = float_q31(q).
- **field12:** ua = (w >> 4) & 0xFFF; sb = (int32)(w << 8) >>ₐ 20 (bits
  12..23 signed); s16 = sext16(w >> 4) (bits 4..19); s8 = sext8(w);
  packed = (a << 20) | ((b & 0xFFF) << 8) | 4; pk2 = (c << 16) | (w & 0xFFFF).
- **flagrot:** set = x | 8, clr = x & ~(1 << 17), tgl = t = x ^ (1 << 31),
  r7 = rotl(x, 7), rl = rotl(x, k mod 32), rr = rotr(x, k mod 32),
  mix = t | (x >> 9). k is any word (mod 32 on the unsigned word, so
  k = −31 = 0xFFFFFFE1 is class 1).
- **float_q31(x):** +0 for 0; else sign, m = |s32(x)| (2³¹ for INT32_MIN),
  value m · 2⁻³¹ with the magnitude truncated to 24 significant bits
  (round toward zero); always normal (exponent −31 … 0). Examples:
  0x7FFFFFFF → 0x3F7FFFFF (not 1.0), INT32_MIN → 0xBF800000,
  0x01000001 → 0x3C000000.

## Rejections

- **`unsupported_number`** only for bitcrush with s = s32(drop) outside
  0..31 (C: undefined shift; LLVM: poison; the stated domain of the HANDOFF
  v0.10 table; DOMAIN_V10 gives the class). Whether x is 0 does not matter
  (fixed rows s = 32 and s = −1 with x = 0).
- xorshift, field12 and flagrot have no rejected row: every input word is in
  their stated domain.
- **`reject_pc` is `any`:** the stopping instruction (the BCLR check or the
  shift) depends on the listing, which this oracle does not use. Compare the
  error class only.

## Fixed rows (557)

- **xorshift (25 starts, 77 rows):** 11 edge states (0, 1, sign bit, all
  ones, INT32_MAX, 0x55…, 0xAA…, single bits 13 / 17 / 5, 0x12345678); 11
  preimages chosen so that the new state is 0x80000000, 0x7FFFFFFF,
  0xFFFFFFFF, 1, 0x00FFFFFF, 0x01000001, 0xFF, 0xFFFFFF80, 0x80, 0x80000001,
  0xFFFFFFFE (the map inverted step by step in the generator and checked
  forward); chains of 40 samples from 1, 3 from 0 (fixed point) and 12 from
  0x80000000.
- **bitcrush (283):** every s ∈ 0..31 with 8 x each (sign bit, all ones,
  INT32_MAX and 5 rotating word edges, 256 rows); the 24 out-of-domain s of
  the HANDOFF table (32, 33, 63, 64, 100, 127, 128, 255, 256, 0x1000, −1,
  −2, −16, −31, −32, −33, −127, −128, −129, INT32_MIN, INT32_MAX,
  0x80000005, 0xFFFFFF00, 0x120); s = 32 and s = −1 with x = 0; s = 31 with
  all ones.
- **field12 (31):** 28 word edges at every field's sign and length border
  (ua 0xFFF0 / 0x10; sb 0x00800000 / 0x007FF000 / 0x00FFF000; s16
  0x00080000 / 0x0007FFF0; s8 0x80 / 0x7F / 0xFF; …) with a, b, c from 12
  param edges (b = 0x1000 masked to 0, a ≥ 0x1000 shifted out, …); all zero;
  all ones; field maximum.
- **flagrot (166):** every class r = k mod 32 as k = r, r + 32, r − 32
  (negative), 0x80000000 | r and 0x7FFFFFE0 | r (160 rows); x ∈ {0, all
  ones, bit 3, bit 17, bit 31, 0xFFFDFFF7} for the flag ops.

## Drawing (SplitMix64 of generate.py, seed XOR 0x4138313000000000 XOR (kernel index + 1))

Per kernel, `count` drawn rows. Word draws are a random edge 1/4, else
uniform 32 bits.
- xorshift: chains, one sample with probability 1/2, else 2…40; start
  state small (< 256) 1/8, a single bit 1/8, all ones but one bit 1/8, else
  uniform; then the state carries.
- bitcrush: x a word draw; s uniform 0..31 13/16, {0, 1, 30, 31} 1/16, one
  of the 24 out-of-domain values 1/16, a uniform word forced above 31 1/16.
- field12: word, a, b, c word draws (word edges from the field list).
- flagrot: x a word draw; k uniform 0..31, a uniform word, −1…−64, or
  32…1023, 1/4 each.

## Seed 21065 counts (TEST)

| kernel | rows | fixed | ok | unsupported_number | chains (> 1 sample) | longest |
|---|---|---|---|---|---|---|
| xorshift | 237 | 77 | 237 | 0 | 41 (11) | 40 |
| bitcrush | 443 | 283 | 392 | 51 | 443 (0) | 1 |
| field12 | 191 | 31 | 191 | 0 | 191 (0) | 1 |
| flagrot | 326 | 166 | 326 | 0 | 326 (0) | 1 |
| total | 1197 | 557 | 1146 | 51 | | |

Every bitcrush s ∈ 0..31 has at least 8 ok rows; every flagrot class has
a small, a negative and a ≥ 32 k; I7 0 and 1 occur for every kernel.
