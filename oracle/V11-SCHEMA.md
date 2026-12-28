# lab.v11ops.v1: contract v0.11 op rows (MODE1, 40-bit register file)

Binding semantics: include/lab/DOMAIN_V11.md and include/lab/contract_v11.hpp
(D-033). This file only describes the oracle output.

~~~bash
python3 -I -B oracle/generate_v11.py --seed 21065 --count 1024 | sha256sum
# fa6283809712c025f9c0747f2e348c01ce50e90649cfbdf34ae625c175467b35  (3915 rows)
~~~

Python 3.10+ standard library, exact rationals (`fractions`). The primary
model is oracle/v11_exact.py; the second method is oracle/tests/v11_second.py
(integer significands with half/sticky rounding, flag-name sets).

## Document

`{"schema":"lab.v11ops.v1","mode":"v11-ops","rows":[...]}`, one row per
line, keys in this order:

| key | meaning |
|---|---|
| tag | section (below) |
| op, cond, rn, rx, ry, ra, rs, rxa, rya, ireg, mreg, imm, dag | the instruction, as in lab.v10ops.v1 / lab.v9ops.v1 (unused fields null) |
| mode1 | MODE1, 8 hex digits |
| in | `R<k>` (8 hex, bits 39:8) and `X<k>` (2 hex, bits 7:0) of exactly the registers the instruction reads, sorted by k |
| dag_in, dm_in, regions | DAG registers, DM words, the DM region map (memory ops) |
| status_in | 22-bit status, 6 hex digits |
| status | ok or the rejection class |
| computed | false when the condition is false (no result, status unchanged) |
| result | `R<rn>` and `X<rn>` of every written register (`{}` for stores) |
| dag_out, dm_out, status_out | after state |

A rejected row has `computed`, `result`, `dag_out`, `dm_out`, `status_out`
null. The rejection order is the contract's: required-0 MODE1 bits
(`unsupported_state`) first, then the family's v0.3/v0.4/v0.5/v0.8/v0.9/v0.10
order (register bank and distinctness: `bad_register`; v0.5 overlaps: ALU
before multiplier; condition; operands; memory).

Ops: the v0.3/v0.5/v0.8 float and fixed ops, the v0.10 shifter ops, the v0.9
memory ops, `dm_load_abs`, `dm_store_abs`, `load_imm`, and the v0.11 stores
`mode1_store` (DM(imm, I<ireg>) = MODE1: premodify, I unchanged) and
`mode1_store_abs` (DM(imm) = MODE1). A MODE1 store writes all 32 bits,
carried bits included.

## Sections (tag)

1. Hand rows (tags `fixed`, `mode1:*`, `cov:*`, each with an expectation
   asserted in the generator), e.g. 1 + 2⁻³² ties to even under RND32 = 0,
   (1 − 2⁻³¹) · 1.5 = r 3fbfffff x fe, FLOAT 0x5fffffff BY −31 then FIX BY 31
   (5fffffff under RND32 = 0, 5fffff80 under RND32 = 1), DM store truncation,
   MODE1 stores with carried bits.
2. `v3`, `v5`, `v8`, `v9`, `v10`: the fixed rows of those generators
   converted to v0.11 under MODE1 = 0x00010000 (x = 0 inputs); each is
   asserted equal to its source row. The only change: FLOAT results carry
   the 8 bits below binary32 in X (DOMAIN_V11 §3.3), r is unchanged.
3. `cov:<rnd32>:*`: per float op and RND32 value: x ≠ 0 operands, invalid
   operands, ties at bit 24 and bit 32, equal r with different x
   (COMP/MIN/MAX), FIX/TRUNC (and BY) near halves and at the domain bounds,
   FLOAT of int32 with more than 24 significant bits.
   `chain:*`: FLOAT BY −31 of a wide int32, then a consumer reading the
   40-bit result. `fixed:*`: every fixed-point op on registers with x ≠ 0.
   `mode1:*`: each required-0 bit (BR8, BR0, ALUSAT, TRUNC) over every
   family, carried bits (IRPTEN, NESTM, all) never changing an outcome,
   MODE1 stores.
4. `draw`: `count` rows, SplitMix64(seed ^ 0x5631310000000000), op round
   robin over the draw list; a draw that hits the open case below is drawn
   again. A shorter count gives a prefix of these rows.

## O11-1 ruling (DOMAIN_V11 section 3.2)

FIX / FIX BY under RND32 = 0 is `unsupported_number` whenever the rounded
magnitude is 2³¹ or more, although |v| < 2³¹: 4effffff:ff (2³¹ − ½) ties to
even 2³¹ and is rejected, ceffffff:ff (→ −2³¹) is rejected too; TRUNC is
unaffected (2³¹ − 1, −(2³¹ − 1)). Hand rows cover both signs for FIX, FIX BY
and TRUNC; oracle.v11.ops checks every row in that band. O11-2 (run() with
pc == stop checks no MODE1) is not an op row and is not covered.

## Tests

oracle.v11.ops (structure, hand rows, MODE1 default = v0.3…v0.10 for every
row of the seed-21065 outputs, coverage), oracle.v11.repeat (pinned hash,
python3.11 / 3.12, prefix, old hashes), oracle.v11.second (seeds 21065 and
7), oracle.v11.mutation (33 mutations of v11_exact.py).
