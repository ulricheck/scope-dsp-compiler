# Contract v0.9 oracle rows: `lab.v9ops.v1` and `lab.v9kernels.v1`

Binding sources: include/lab/DOMAIN_V9.md (D-029, main e6f28f0; V8…V2 through
it), include/lab/contract_v9.hpp (field names) and
integration/kernels/V9-KERNELS.md. Nothing in machine/, decoder/,
research/g21k/, the lab assembler or integration/*.py was read. The v1 to v8
outputs and the A8 rows are unchanged; `oracle.v9.repeat` re-pins all of them.

## Files

|Path|Purpose|
|---|---|
|v9_exact.py|Primary model: `execute` (DOMAIN_V9 §4 order; §3 rules in the listed order; the UM 4-10 two-branch circular update), the 3 kernels from the V9-KERNELS.md *dataflow* with the rejection PC of each check|
|generate_v9.py|`--seed S --count N --mode ops\|kernels` -> lab.v9ops.v1 / lab.v9kernels.v1|
|tests/v9_second.py|Second method: decision list on a register file with the modular update B + ((I − B + M) mod L); a V9-KERNELS.md parser (slots incl. word ranges, every v0.9 text form of §6) and a generic step interpreter|
|tests/common_v9.py, tests/test_v9_{ops,kernels,repeat,second,mutation}.py|CTest `oracle.v9.ops`, `.kernels`, `.repeat`, `.second`, `.mutation`|

## Canonical outputs (TEST, Python 3.11.15 and 3.12.3, byte-identical)

~~~bash
python3 -I -B oracle/generate_v9.py --seed 21065 --count 1024 --mode ops     | sha256sum
# eba8701ddf7cf1158a87dd78345297067d6339e2798341590484cdc850bf1df4  (1121 rows: 97 fixed + 1024)
python3 -I -B oracle/generate_v9.py --seed 21065 --count 1024 --mode kernels | sha256sum
# b072b355cfb42f56c19752bfc045ef867b087407a5fd4b5e456839a9af689cbf  (1048 rows: 24 fixed + 1024)
~~~

Bytes as v8: `{"schema":"…","mode":"v9-ops"|"v9-kernels","rows":[\n` + one
compact JSON row per line joined by `,\n` + `]}\n`. Hex values are
lowercase, 8 digits.

## lab.v9ops.v1 row (exact keys, in this order)

One instruction executed on an explicit state (`execute(m, ins)`; no PC, no
delay slot, no loop: v0.9 ops are never `bad_sequence` on their own).

Inputs:

|key|type|meaning|
|---|---|---|
|`op`|string|`dm_load_post`, `dm_store_post`, `dm_load_pre`, `dm_store_pre` (Type 3), `dm_load_post6`, `dm_store_post6`, `dm_load_pre6`, `dm_store_pre6` (Type 4), `dm_load`, `dm_store` (Type 15, changed in v0.9), `dag_load_imm` (Type 17), `dag_load_abs`, `dag_store_abs` (Type 14)|
|`rn`|int|Instruction::rn, the data register (0–15; a few rows 16–31 → bad_register); 0 for dag_* ops|
|`ireg`|int|Instruction::ireg: Ia, or the DAG register index of a dag_* op (0–7; a few rows 8–15 → bad_register)|
|`mreg`|int|Instruction::mreg: Mb for Type 3 (0–7; a few 8–15); 0 otherwise|
|`imm`|hex8|Instruction::imm: Type 4 the raw 6-bit field (d = sext6; a few rows ≥ 64 → unsupported), Type 15 data32, dag_load_imm the value, dag_*_abs the address; 0 for Type 3|
|`dag`|string|Instruction::dag for dag_* ops: `i`, `m`, `l`, `b`; `none` otherwise|
|`dag_in`|object|Machine::i/m/l/b before, as `"I<a>"`, `"M<b>"`, `"L<a>"`, `"B<a>"` -> hex8. Type 3: I, M (of mreg), L, B; Types 4 and 15: I, L, B; dag_*: I, M, L, B of index ireg. Indices > 7 are left out. Every register not listed is irrelevant to the outcome|
|`in`|object|stores (not dag_store_abs) with rn ≤ 15: `{"R<rn>": hex8}`; `{}` otherwise|
|`dm_in`|object|Machine::dm, address hex8 -> hex8, sorted by address|
|`regions`|list|Machine::regions, `{"first": hex8, "last": hex8, "readable": bool, "writable": bool}`; may be empty. No region touches 0x10000–0x1FFFF, and no row computes an address there (DOMAIN_V9 §3)|

Outcome:

|key|ok row|error row|
|---|---|---|
|`status`|`"ok"`|`"unsupported"`, `"bad_register"`, `"unsupported_state"` or `"bad_address"`|
|`rule`|null|for `unsupported_state` the §3 rule that fires first: `i7_post`, `imm6_circular`, `l_max`, `b_plus_l`, `i_outside`, `m_range`; null otherwise. Informational: it is not observable through `lab::v9::Error`, but it pins the §3 order|
|`address`|hex8: the DM address accessed (A); null for dag_load_imm|null|
|`dag_out`|the registers of `dag_in` after the step (same keys); the new I is `dag_out["I<a>"]`|null|
|`result`|loads into R: `{"R<rn>": hex8}`; `{}` otherwise|null|
|`dm_out`|stores: `{address: hex8}` (the word written); `{}` otherwise|null|

Everything not listed is unchanged: status, PC, the other registers and
other dm words. An error leaves the Machine bit-identical (atomicity), so
every outcome key after `rule` is null.

### Semantics (DOMAIN_V9; DOC unless noted)

- **§4 order:** (1) field checks → `unsupported`: Type 4 imm ≥ 64 (the
  v0.7 precedent for raw fields wider than their TR field; see Uncertainty
  in HANDOFF.md); (2) `bad_register`: rn > 15 (dm ops), ireg > 7, mreg > 7
  (Type 3); (3) `bad_sequence`: n/a; (4) `unsupported_state`, §3 rules in
  this order, postmodify only: ireg = 7 (`i7_post`); Type 4 with L ≠ 0
  (`imm6_circular`); with L ≠ 0: L > 2³¹ − 1 (`l_max`), B + L > 2³² exactly
  (`b_plus_l`), not B ≤ I < B + L (`i_outside`), not |M| < L (`m_range`);
  (5) `bad_address`: load needs a readable region and an initialised word,
  store a writable region; dag_load_abs as a load, dag_store_abs as a store.
- **Premodify** (Type 3 U = 0, Type 4 U = 0, Type 15): A = (I + M) mod 2³²,
  I unchanged, L and B ignored (Type 15 with L ≠ 0 now ok). Premodify
  through I7 is ok.
- **Postmodify:** A = I. L = 0: I' = (I + M) mod 2³². L ≠ 0 (Type 3 only):
  UM 4-10 with exact integers.
- M = s32(m[b]) (Type 3), sext6(imm) (Type 4), imm (Type 15).
- dag_load_imm / dag_load_abs write the selected register; a B write also
  writes I; an L write leaves I and B (HYP, HV-lwrite); an I write leaves B.

### Fixed rows (97, `FIXED_OPS`, asserted in the generator and against the second method)

Wrap edges: I = B + L − 1 with M = +1 (load and store), I = B with M = −1
(load and store), M = ±(L − 1) with and without a wrap, M = 0, |M| = L both
signs, M = 0x80000000, L = 1 with M = 0 (ok) and M = 1 (m_range), B + L = 2³²
exactly (I = 0xffffffff + 1 → B, I = B − 1 → 0xffffffff, +3 wrap),
B + L = 2³² + 1 and B = 0xffffffff, L = 2 (b_plus_l), L = 2³¹ − 1 accepted
(I' wraps to 0), L = 2³¹ and 2³² − 1 (l_max). §3/§4 order pairs: l_max over
b_plus_l, b_plus_l over i_outside, i_outside over m_range, m_range and
i_outside over bad_address, i7_post over l_max and over imm6_circular,
imm6_circular with I outside, bad_register over unsupported_state (rn 16,
mreg 8 with I7), ireg 8, unsupported over bad_register and over
unsupported_state, bad_address last. I7: Type 3/Type 4 postmodify load and
store (i7_post), Type 3/Type 4/Type 15 premodify through I7 (ok). Type 4: post
L ≠ 0 load/store and L = 1 (imm6_circular), pre with L ≠ 0 (ok), d = −1,
+31, −32, linear wrap at 2³², pre wrap below 0. Type 3: linear M = −2³¹,
linear wrap below 0, B ignored when L = 0, premodify ignores L and B (also
L = 2³¹), pre wrap, ireg = mreg index. Type 15 load/store with L = 4, with
L = 2³¹, data32 wrap. bad_address: load uninitialised, write-only region, no
region, circular post uninitialised; store read-only, no region, circular
post read-only, below the region; load from a read-only and store to a
write-only region (ok); region edges. dag ops: I write keeps B, M write,
L write keeps I and B, B write copies to I (imm and abs), I7 = imm, B7 =
imm, abs uninitialised / write-only / read-only / no region, ireg 8 and 9.

### Drawing (seed XOR 0x5639000000000000, SplitMix64 of generate.py)

Round robin over the 13 ops plus dm_load_post and dm_store_post again.
Fields: rn 0–15, ireg 0–6, mreg 0–7; per row 1/64 rn 16–31, 1/64 ireg 8–15,
1/64 mreg 8–15, 4/64 ireg = 7. Type 3 postmodify: 1/4 linear (L = 0), else
L in {2³¹, 2³² − 1, 2³¹ − 1, random ≥ 2³¹} 1/16, random < 2³¹ 1/16, 1–16 or
17–4096; B with B + L = 2³² ± 1, random, or C000–C300; I at B − 1, B + L, B,
B + L − 1 or inside; M ∈ {±(L − 1), ±L, 0}, random, or |M| < L. Type 3
premodify: L ∈ {0, 4, random}. Type 4: imm < 64 (1/32 ≥ 64), L = 0 3/4.
Type 15: L ∈ {0, 4, < 2³¹, random}, imm aimed at C000–C3FF half the time.
dag_*: class uniform, ireg 8–15 1/32. Environment around the accessed
address A: rw region holding A (and A initialised) 11/16, read-only,
write-only, A uninitialised, no region holding A, A on a region edge 1/16
each; 0–2 more initialised words. Rows whose A falls in 0x10000–0x1FFFF are
redrawn; duplicates are redrawn.

### Seed 21065 counts (TEST, fixed rows included)

| op | ok | unsupported | bad_register | unsupported_state | bad_address |
|---|---|---|---|---|---|
| dm_load_post | 68 | 0 | 12 | 59 | 27 |
| dm_store_post | 79 | 0 | 12 | 47 | 11 |
| dm_load_pre | 54 | 0 | 2 | 0 | 20 |
| dm_store_pre | 60 | 0 | 3 | 0 | 8 |
| dm_load_post6 | 38 | 5 | 1 | 21 | 10 |
| dm_store_post6 | 41 | 4 | 2 | 23 | 6 |
| dm_load_pre6 | 44 | 2 | 2 | 0 | 22 |
| dm_store_pre6 | 52 | 6 | 5 | 0 | 8 |
| dm_load | 51 | 0 | 2 | 0 | 19 |
| dm_store | 61 | 0 | 2 | 0 | 8 |
| dag_load_imm | 73 | 0 | 2 | 0 | 0 |
| dag_load_abs | 51 | 0 | 2 | 0 | 22 |
| dag_store_abs | 62 | 0 | 2 | 0 | 10 |
| total (1121) | 734 | 17 | 49 | 150 | 171 |

unsupported_state by rule: i_outside 41, i7_post 34, imm6_circular 33,
m_range 19, l_max 12, b_plus_l 11.

## lab.v9kernels.v1 row

`{"kernel","inputs","out","state","steps","max_depth","max_loops","status_out_00000","status_out_7ffff"[,"error","reject_pc"]}`:
lab.v8kernels.v1 (= lab.v7kernels.v1) with

- **pointer slots**: a single hex8 holding a 32-bit DM address (delay4 `p`,
  fir4 `h`, echo4 `p`), in `inputs` and, with the new value, in `state`;
- **buffer slots**: a list of 4 hex8, lowest address first (delay4 `buf`
  C220–C223, fir4 `hist` C230–C233 and the param `c` C300–C303, echo4 `buf`
  C240–C243), in `inputs` and (state buffers) in `state`;
- **sync-independent outputs** (echo4 `q`, `l`, `m` at C213/C214/C215) in
  `out` after the sync output, read without the I7 offset;
- in a rejected row `error` (`bad_address`, `unsupported_state` or
  `unsupported_number`) and `reject_pc` (hex8, the PC of the instruction that
  returned the error; the Machine is unchanged by it), after the null keys.

Slots (listing order): delay4 `x, p, buf` -> `out`, state `{p, buf}`; fir4
`x, h, hist, c` -> `y`, state `{h, hist}`; echo4 `x, p, buf, g, k` ->
`out, q, l, m`, state `{p, buf}`. steps 13, 31, 26; max_depth/max_loops
0/0, 1/1, 0/0. Runs: entry 0x9000, `run(m, 0x8192, 128)`, I7 ∈ {0, 1} ×
start status {00000, 7ffff}, every other I/M/L/B 0, region C000–C3FF rw,
dm holds exactly the input slots (x at C100 + I7). All four runs must agree
(status only on the start status).

Rejection PCs (listing index + 0x9000): delay4 `R1 = DM(M1, I0)` 9006
(bad_address: p not an initialised readable word), `DM(I0, M0) = R0` 9007
(unsupported_state: p readable but outside C220–C223); fir4 `DM(I2, M0) = R0`
9008 (unsupported_state), `F3 = F1 * F2` 900c, `F8 = F8 + F3` 900d
(unsupported_number); echo4 `DM(I3, M3) = R0` 9008, `F1 = F1 * F3` 9010,
`F2 = F2 * F4` 9011, `F5 = F1 + F2` 9012.

Not drawn: delay4 p = C100/C101 (the sync input word exists only at C100 +
I7, so the class would depend on I7; `oracle.v9.second` asserts that), and
any pointer in 0x10000–0x1FFFF.

### Method

- **Primary (v9_exact).** delay4: p readable and initialised, then
  C220 ≤ p ≤ C223; out = buf[p], buf[p] = x, p' = UM 4-10(p, +1). fir4:
  h in C230–C233; hist[h] = x; four passes oldest first from
  UM 4-10(h, +1); y = (((+0 ⊕ c0⊗s0) ⊕ c1⊗s1) ⊕ c2⊗s2) ⊕ c3⊗s3 with
  v3.mul_f32 / v3.add_f32. echo4: p in C240–C243; buf[p] = x; p' = p − 1
  circularly; a = buf[p'], b = buf[p' + 3], q = p' + 6 circularly;
  out = (a ⊗ g) ⊕ (b ⊗ k).
- **Second (tests/v9_second.py)**: the listings are parsed and executed
  instruction by instruction on a generic machine (all of §6's spellings;
  `DM(<n>, Ia)` is a premodify by n whether it assembles as Type 4 or
  Type 15), with a PC stack, a loop stack, delay slots and the step limit.
- **Listing vs dataflow:** they agree on every row of seeds 21065 (1024) and
  3 (512), including the rejection class and PC. No disagreement found.

### Drawing (seed XOR 0x5639000000000000 XOR 0x4b)

24 fixed rows (FIXED_KERNELS, hand values: every pointer position of delay4,
fir4 oldest-first order and the C233 wrap, echo4 the C240 wrap, both sides
out of buffer, sums 2^128 and 2^-149, NaN coefficient), then round robin.
Pointer: in buffer 12/16 (uniform position), one below 1/16, one above 1/16,
an initialised non-buffer word 1/16 (delay4 C210; fir4 C211, C300–C303; echo4
C212, C302, C304), else 0, ffffffff, C000, C3FF, C400, BFFF or random.
Floats: normal exponent −6..6 (c, g, k −4..0), invalid 1/64, +0 1/64. fir4:
1/4 a pair of adjacent oldest-first samples with coefficients 1 that makes
the sum overflow (2^127 + 2^126..) or fall to 2^-149; 1/8 large products.
echo4: 1/4 a and b with g = k = 1 for the same; 1/8 large g.

### Seed 21065 counts (TEST, fixed rows included)

| kernel | rows | ok | bad_address | unsupported_state | unsupported_number |
|---|---|---|---|---|---|
| delay4 | 351 | 253 | 72 (9006) | 26 (9007) | 0 |
| fir4 | 350 | 165 | 0 | 95 (9008) | 62 (900c), 28 (900d) |
| echo4 | 347 | 186 | 0 | 106 (9008) | 5 (9010), 8 (9011), 42 (9012) |

ok rows per pointer position: delay4 78/65/55/55, fir4 47/40/36/42,
echo4 42/50/43/51 (C2x0…C2x3).

Error classes for out-of-buffer pointers follow from the listings:
- fir4 and echo4 write through the circular pointer *first*, so any
  out-of-buffer pointer is `unsupported_state` (i_outside) at 9008 on both
  sides.
- delay4 reads first, so a pointer that is not an initialised word is
  `bad_address` at 9006, below or above the buffer.
- delay4 can only give `unsupported_state` (9007) for an initialised
  non-buffer word, and the only such word is C210 (below the buffer). No
  initialised word lies above C223, so "above, unsupported_state" cannot
  occur for delay4.
