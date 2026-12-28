# lab.a8v11.v1: A8 kernels under contract v0.11 MODE1

Binding semantics: include/lab/DOMAIN_V11.md (D-033). Kernels, C text, ABI
and domains as in A8-KERNELS-SCHEMA.md, A8V9-SCHEMA.md and A8V10-SCHEMA.md.
Primary model oracle/a8v11_exact.py, generator oracle/generate_a8v11.py,
second method oracle/tests/a8v11_second.py.

~~~bash
python3 -I -B oracle/generate_a8v11.py --check oracle/a8v11/rows.json
python3 -I -B oracle/generate_a8v11.py --studio --check oracle/a8v11/studio_t2_predicted.json
sha256sum oracle/a8v11/rows.json oracle/a8v11/studio_t2_predicted.json
# 7139cf80bdb9f20b74e9744bb28c29f345f3f83fd9cec31aa2e795d434a20a30  rows.json (9954 rows)
# 590fd70dc999dea28d5afe29fa8a5f21d104bbbaedbe1440220b346be20bd742  studio_t2_predicted.json (136 rows)
~~~

No seed: the rows follow the committed source rows (oracle/a8/*.tsv,
oracle/a8v9/rows.json, oracle/a8v10/rows.json).

## Register and memory rule (HYP, from the C text)

- A C scalar (local, argument, loop-carried value) is a 40-bit register: under
  RND32 = 0 every intermediate keeps 40 bits.
- Every access through a pointer slot (`*p`, `p[i]`, circ builtins) is a DM
  access: a load gives (word, x = 0), a store writes bits 39:8 (truncation).
  blockgain's `buf[k]` is stored and reloaded; fir8's `snap[k]` is reloaded
  (forced in the C text); stores are not forwarded to loads.
- FLOAT is exact in 40 bits (both modes); FIX/TRUNC read the 40-bit value;
  the float_q31 outputs of xorshift and bitcrush are FLOAT BY −31 then a
  store (= the a8v10 RZ32 value).
- MODE1 with BR8, BR0, ALUSAT or TRUNC set: `unsupported_state` at the entry
  0x00009000 (`reject_pc`). Other bits are carried and change nothing.

## rows.json

`{"schema":"lab.a8v11.v1","rows":[...]}`; keys: family (a8, a8v9, a8v10),
kernel, tag, chain, seq, i7, mode1, inputs, outcome (ok, ok_or_rejected,
rejected), error, reject_pc (null, `any`, `00009000`), out, state. Words are
8 hex digits; inputs and state use the source schema's encoding.

Per source row (a8) or chain (a8v9, a8v10; re-run carrying the state, ending
at a rejected sample):
- MODE1 0x00010000: asserted equal to the source (outcome, error, reject_pc,
  out, state);
- MODE1 0x00000000 (RND32 = 0);
- edge rows/chains: also 0x00001800 and 0x00011800 (IRPTEN | NESTM);
- every 16th: also 0xFFFE5FFC and 0xFFFF5FFC (all carried and reserved bits);
- a8v10 (integer kernels): edge chains and every 4th drawn chain are emitted
  (all are checked against the source);
- O11-1 ruling (DOMAIN_V11 section 3.2): tag `edge:o11_1`, chains
  `<kernel>.o11_<j>`, under 0x00010000 and 0x00000000: q31_pan with
  aux = ±0x55555555, pan = 1.5 (outa: FLOAT then a product of exactly
  ±(2³¹ − ½), FIX → unsupported_number) and quant with in = ±65535,
  steps = 32768.5 (rcode likewise); under RND32 = 1 the product rounds to
  2³¹ and is outside the domain as before;
- per kernel and required-0 bit: one row, MODE1 = bit | 0x00010000, tag
  `mode1:required0`, rejected at 00009000.

## studio_t2_predicted.json (lab.a8v11.studio.v1)

Blind predictions for the 136 studio T2 vectors of
integration/studio_kit/observed/t2-20261228-182048.tsv under MODE1 =
0x00000000. The generator reads columns 1 (module `lab_<kernel>.dsp`),
2 (tag) and 4 (inputs, comma separated, pad order) only; each line is split
at most 4 times and the rest (columns 5-7: want, got, ok) is never indexed.
Pads are the sync_in and param slots of
experimental/llvm-sharc/abi/<kernel>.abi in .abi order.

Head: mode1, source, source_sha256 (of the TSV), columns_read [1,2,4].
Rows: idx, module, tag, kernel, inputs (pad → word), outcome, error, out
(sync_out → word, MODE1 = 0), out_rnd32_1 (the same under 0x00010000, for
information), modes_differ. 33 of 136 rows differ between the modes; the
integer kernels (gain_q31, iclamp, bitcrush, field12, flagrot) never do.

## Tests

oracle.a8v11.rows, oracle.a8v11.studio, oracle.a8v11.repeat,
oracle.a8v11.second (every row, every studio row, both modes),
oracle.a8v11.mutation (27 mutations of a8v11_exact.py).
