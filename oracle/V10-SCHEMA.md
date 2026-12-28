# Contract v0.10 oracle rows: `lab.v10ops.v1` and `lab.v10kernels.v1`

Binding sources: include/lab/DOMAIN_V10.md (D-030, main 5fe3799, with O10-1 from 8b34f76; V9…V2
through it), include/lab/contract_v10.hpp (field names only) and
integration/kernels/V10-KERNELS.md. Nothing in machine/, decoder/,
research/g21k/, assembler/ or integration/*.py was read. The v1 to v9
outputs and the A8 rows are unchanged; `oracle.v10.repeat` re-pins all of
them.

## Files

|Path|Purpose|
|---|---|
|v10_exact.py|Primary model: integer-mask shifter (`operand`, `shifter`, `shf_status`), `execute` in the DOMAIN_V8 §5 order, the 3 kernels from the V10-KERNELS.md *dataflow* with the rejection PC of each check|
|generate_v10.py|`--seed S --count N --mode ops\|kernels` -> lab.v10ops.v1 / lab.v10kernels.v1|
|tests/v10_second.py|Second method: a decision list on 32-character bit strings (slices, fills, character edits); a V10-KERNELS.md parser (slots, every listing line, labels, the step count) and an instruction-level machine run for I7 ∈ {0, 1} × both start statuses|
|tests/common_v10.py, tests/test_v10_{ops,kernels,repeat,second,mutation}.py|CTest `oracle.v10.ops`, `.kernels`, `.repeat`, `.second`, `.mutation`|

## Canonical outputs (TEST, Python 3.11.15 and 3.12.3, byte-identical)

~~~bash
python3 -I -B oracle/generate_v10.py --seed 21065 --count 1024 --mode ops     | sha256sum
# 04b9a7e3a557ff83046d901b87bb46e961bd972eb9378f473887c0d89e482c8b  (2295 rows: 79 fixed + 1192 sweep + 1024)
python3 -I -B oracle/generate_v10.py --seed 21065 --count 1024 --mode kernels | sha256sum
# 97d06a951deae7288088077e5643c19449e98a3bcb2973aeae3a0da50935ffc2  (1226 rows: 18 fixed + 184 sweep + 1024)
~~~

Bytes as v9: `{"schema":"…","mode":"v10-ops"|"v10-kernels","rows":[\n` + one
compact JSON row per line joined by `,\n` + `]}\n`. Hex words are lowercase,
8 digits. Status values use the v10 text encoding: 6 hex digits, bits 0–18 as
DOMAIN_V3, bit 19 = sv, bit 20 = sz, bit 21 = ss (DOMAIN_V10 §5).

## lab.v10ops.v1 row (exact keys, in this order)

One instruction executed on an explicit state (`execute(m, ins)`; no PC,
no delay slot, no loop).

Inputs:

|key|type|meaning|
|---|---|---|
|`op`|string|`<base>_r` (Type 2, Ry form) or `<base>_i` (Type 6 immediate), base ∈ lshift, ashift, rot, or_lshift, or_ashift, bclr, bset, btgl, btst, fdep, fdep_se, or_fdep, or_fdep_se, fext, fext_se (30 ops, the lab::v10::Op names)|
|`cond`|string|`always`, `eq`, `ne`, `lt`, `ge`, `le`, `gt` (Instruction::cond)|
|`rn`|int|Instruction::rn (0–15; a few rows 16–31 → bad_register). btst rows have rn = 0, except one fixed row (rn = 16, unused, ignored)|
|`rx`|int|Instruction::rx (0–15; a few 16–31)|
|`ry`|int|Instruction::ry: the operand register of _r ops (0–15; a few 16–31); 0 for _i ops except one fixed row (ry = 17, unused, ignored)|
|`imm`|hex8|Instruction::imm: the raw 12-bit {DATAEX, DATA} of _i ops (a few rows ≥ 4096 → unsupported); 0 for _r ops except one fixed row (0x1234, unused, ignored)|
|`in`|object|`"R<k>"` -> hex8 for every register the op reads: R[rx]; R[ry] for _r; the old R[rn] (z) for the OR forms. A shared index appears once (e.g. Rn = Rx: z = x). Indices > 15 are left out|
|`status_in`|hex6|Machine::status before (22 bits)|

Outcome:

|key|ok row|error row|
|---|---|---|
|`status`|`"ok"`|`"unsupported"`, `"bad_register"`, `"unsupported_state"` or `"unsupported_number"`|
|`result`|`{"R<rn>": hex8}` (the written register); `{}` for btst and for a false condition|null|
|`status_out`|Machine::status after (hex6); equals `status_in` for a false condition|null|

Everything not listed is unchanged. An error leaves the Machine
bit-identical.

### Semantics (DOMAIN_V10; DOC unless noted)

- **Order** (DOMAIN_V8 §5): (1) `unsupported`: an _i op with imm ≥ 4096,
  or (O10-1) a data8 _i op (every _i op except fdep*/fext*) whose imm[11:8]
  is not the sign extension of imm[7];
  (2) `bad_register`: a used field > 15 (rn except btst, rx, ry for _r);
  (3) `unsupported_state`: the DOMAIN_V3 condition cases (lt/ge/le/gt with
  AZ = AN = 1, or AV = 1 with AF = 0); (4) a false condition: ok, nothing
  changes and **no domain check**; (5) `unsupported_number`: the §3 domain.
- **Operand.** Shift ops n = s32(R[ry]) (_r) or s8(imm[7:0]) (_i), domain
  −31…31. Bit ops p, the same readings, 0…127. Field ops _r: R[ry][31:12] =
  0, bit6 = y[5:0], len6 = y[11:6]; _i: bit6 = imm[5:0], len6 = imm[11:6];
  1 ≤ len6 and bit6 + len6 ≤ 32.
- **Values** (§4): lshift zero fill both ways; ashift left zero fill, right
  sign fill; rot by n mod 32; OR forms z | value; bclr/bset/btgl at p ≤ 31,
  unchanged for 32 ≤ p ≤ 127; btst writes nothing; fdep f << bit6 (SE: fill
  above bit6 + len6 − 1 with f[len6 − 1]); fext (x >> bit6) & (2^len6 − 1)
  (SE: sign extend from bit len6 − 1).
- **Flags:** only sv, sz, ss change; ss = 0. sz = (final 32-bit result == 0),
  for OR forms the final R[rn] (HYP, HV-orsz); btst sz = (p > 31 or x[p] = 0).
  sv = (n > 0) for lshift/ashift and their OR forms (HYP, HV-shsv); 0 for rot
  and the field ops; (p > 31) for the bit ops.

### Fixed rows (79, `FIXED_OPS`, hand expectations asserted in the generator and in `oracle.v10.ops`)

HV-shsv triple (LSHIFT 1/0 BY 1, ASHIFT 1 BY 1), fills at −31 and −1,
LSHIFT BY 31, ROT ±1 and −31, start 3fffff (only sv/sz/ss change; ss
cleared), OR LSHIFT with a zero shifted value and Rn ≠ 0 (sz = 0) and with
everything 0, OR ASHIFT with Rn = Rx, counts 32, −32, 0x100, 2³¹, data8 −128
and 127; BSET 31/32, BCLR 0, BTGL 127 (r and i), BTST 31/30/32/0, btst with
rn = 16 (ignored), positions −1/128/data8 −1; FEXT 4:4 with both SE signs,
0:32, 31:1 (SE), FDEP 28:4 (bit + len = 32), FDEP (SE) with both signs, OR
FDEP with a zero field and Rn = 1, OR FDEP (SE) 8:8; len6 = 0, bit6 + len6
= 33, 63:63, y[31:12] ≠ 0 (bit 12 and bit 31); false IF EQ/NE/LT/GT with an
out-of-domain operand (ok, nothing changes), a true IF LT;
unsupported_state before unsupported_number (AZ = AN = 1; AV with AF = 0);
imm = 4096; unsupported before bad_register; O10-1: lshift_i imm 0fd
(unsupported) and ffd (n = −3), ashift_i f7f, rot_i 101, bset_i 180, btst_i
77f, or_lshift_i 0fd with rn 16 and bclr_i 803 with rx 20 (unsupported
before bad_register, both imm[7] values), 0fd under a false IF EQ
(unsupported), a canonical imm with rn 16 (bad_register), fext_i 1c4 (field
op, rule not applied: 4:7); bad_register (rn 16, ry 16,
rx 31) before the domain; unused ry on _i and imm on _r ignored; BCLR R5 BY
R5.

### Sweep rows (1192, `sweep_rows()`, seed-independent; checked by the second method)

Per op and form:
- **Shift ops** (10): every n in −31…31 (x and z from fixed patterns, start
  status alternating 000000 / 3fffff), then out-of-domain counts — _r: 32,
  −32, 128, −128, 0x100, 2³¹; _i: 32, −32, −128, 127. **+128 and 0x100 and
  2³¹ have no data8 encoding**, so they exist only for _r.
- **Bit ops** (8): positions 0, 1, 3, 30, 31, 32, 33, 127, each with x and
  ~x (both values of the bit); out-of-domain _r: −1, 128, 0x100, 2³¹; _i:
  −1, −128 (128 has no data8 encoding).
- **Field ops** (12): specs 0:1, 31:1, 0:32, 20:12, 16:16, 4:12, 8:8, 24:8,
  1:31, 5:3, each with x and ~x (both SE signs); out-of-domain 0:0, 5:0,
  1:32, 31:2, 63:63, 0:33 (= len6 33, bit6 0); _r also y = 0x1104,
  0x80000104, 0xfffff104.
- Every op: one false condition (EQ/NE/LT/GE/LE/GT on a status that makes it
  false) with an out-of-domain operand.

### Drawing (seed XOR 0x5631300000000000, SplitMix64 of generate.py)

Round robin over the 30 ops. cond `always` 3/4, else one of the 6 others;
status 000000 1/8, 3fffff 1/8, else uniform 22-bit (for lt/ge/le/gt, 3/4 of
the time AN is cleared when AZ = AN = 1 and AF set when AV = 1). rn, rx, ry
0–15, each 16–31 with 1/64. Operand in domain 7/8: shift n uniform −31…31;
bit p one of 0/31/32/127 1/4, 0–31 1/2, 32–127 1/4; field len6 uniform 1–32,
bit6 = 32 − len6 1/4, 0 1/4, else uniform. Out of domain 1/8: shift _r one
of the listed counts or a random |n| ≥ 32, _i data8 in 32…127 or −128…−32;
bit _r one of −1/128/0x100/2³¹, a random p ≥ 128 or a random negative, _i
−128…−1; field len6 = 0, bit6 + len6 > 32, or (_r) y[31:12] ≠ 0. _i imm ≥
4096 with 1/64. _i imm is always the canonical {sext(DATA[7]), DATA} for
shift and bit ops. x and z: 0 1/16, a pattern 1/16, a single bit (or its
complement) 1/16, else uniform. Aliased indices share one value. Duplicates
are redrawn.

### Seed 21065 counts (TEST, fixed and sweep rows included)

`ok` = condition true (or none); `skip` = ok with a false condition.

| op | ok | skip | unsupported | bad_register | unsupported_state | unsupported_number | rows |
|---|---|---|---|---|---|---|---|
| lshift_r | 92 | 6 | 0 | 1 | 1 | 15 | 115 |
| ashift_r | 95 | 5 | 0 | 1 | 0 | 8 | 109 |
| rot_r | 89 | 6 | 0 | 3 | 0 | 11 | 109 |
| or_lshift_r | 89 | 6 | 0 | 1 | 0 | 11 | 107 |
| or_ashift_r | 89 | 2 | 0 | 1 | 1 | 12 | 105 |
| bclr_r | 44 | 4 | 0 | 0 | 1 | 8 | 57 |
| bset_r | 40 | 6 | 0 | 3 | 0 | 12 | 61 |
| btgl_r | 42 | 3 | 0 | 0 | 0 | 11 | 56 |
| btst_r | 43 | 0* | 0 | 0 | 2 | 13 | 58 |
| fdep_r | 45 | 5 | 0 | 0 | 1 | 14 | 65 |
| fdep_se_r | 42 | 6 | 0 | 2 | 1 | 15 | 66 |
| or_fdep_r | 40 | 4 | 0 | 2 | 2 | 17 | 65 |
| or_fdep_se_r | 45 | 5 | 0 | 1 | 1 | 12 | 64 |
| fext_r | 48 | 5 | 0 | 1 | 0 | 14 | 68 |
| fext_se_r | 42 | 4 | 0 | 2 | 0 | 18 | 66 |
| lshift_i | 93 | 5 | 3 | 1 | 0 | 6 | 108 |
| ashift_i | 88 | 5 | 1 | 3 | 1 | 8 | 106 |
| rot_i | 84 | 6 | 3 | 0 | 3 | 10 | 106 |
| or_lshift_i | 91 | 2 | 2 | 1 | 0 | 8 | 104 |
| or_ashift_i | 89 | 3 | 0 | 2 | 1 | 8 | 103 |
| bclr_i | 42 | 6 | 3 | 0 | 0 | 4 | 55 |
| bset_i | 44 | 2 | 1 | 0 | 0 | 7 | 54 |
| btgl_i | 42 | 5 | 0 | 0 | 0 | 7 | 54 |
| btst_i | 46 | 0* | 1 | 0 | 1 | 10 | 58 |
| fdep_i | 44 | 4 | 0 | 3 | 2 | 11 | 64 |
| fdep_se_i | 49 | 2 | 1 | 0 | 0 | 10 | 62 |
| or_fdep_i | 42 | 4 | 0 | 4 | 0 | 11 | 61 |
| or_fdep_se_i | 46 | 3 | 1 | 3 | 0 | 9 | 62 |
| fext_i | 50 | 5 | 1 | 0 | 1 | 8 | 65 |
| fext_se_i | 46 | 6 | 0 | 1 | 0 | 9 | 62 |
| total | 1781 | 125 | 17 | 36 | 19 | 317 | 2295 |

\* btst false-condition rows are counted under ok (they also have `result`
`{}`; the false condition is visible from `cond` and `status_in`). By
status: ok 1906, unsupported_number 317, bad_register 36,
unsupported_state 19, unsupported 17.

## lab.v10kernels.v1 row

`{"kernel","inputs","out","state","steps","max_depth","max_loops","status_out_000000","status_out_3fffff"[,"error","reject_pc"]}`:
lab.v9kernels.v1 with the v10 status text (6 hex digits, start statuses
000000 and 3fffff).

- `inputs`: the slots in listing order, hex8 (shifts `x, n`; fields `x, s`;
  bits `x, k, s`).
- `out`: shifts `a, b, c, d, e, f`; fields `p, q, r, t`; bits `g, h, u, v`,
  read at +I7.
- `state` = {}, `max_depth` = `max_loops` = 0 (no state slots, calls or
  loops); `steps` 19, 17, 17.
- An error row has every key from `out` to `status_out_3fffff` null, then
  `error` (always `unsupported_number`) and `reject_pc` (hex8, the PC of the
  instruction that returned it; the Machine is unchanged by it).
- Runs: entry 0x9000, `run(m, 0x8192, 128)`, I7 ∈ {0, 1} × start status
  {000000, 3fffff}, every other DAG register 0, region C000–C3FF rw, dm
  holds exactly the input slots (x at C100 + I7). All four runs agree; the
  final status depends only on the start status. The row does not carry I7:
  it is valid for both (the second method runs both and asserts this).

Rejection PCs (listing index + 0x9000; label lines do not count): shifts
`R2 = LSHIFT R0 BY R1` 9002 (s32(n) outside −31…31); fields `R2 = FEXT R0
BY R1` 9002 (s[31:12] ≠ 0, len6 = 0 or bit6 + len6 > 32); bits `R2 = BSET R0
BY R1` 9003 (s32(k) outside 0…127), and for x ≥ 0 the Type 9 `IF LT JUMP
(PC, bits_neg), ELSE R6 = ASHIFT R0 BY R7` 9008 (s32(s) outside −31…31). For
x < 0 the ELSE compute is not executed and s is not checked.

Final status (both start statuses): ss = 0; shifts: ALU flags from the XOR
(AZ = (f == 0), AN = f[31], the rest of the ALU ASTAT 0), sv = 1, sz =
(e == 0); fields: no ALU op (`R8 = 0` is a load_imm), so the ALU and every
other bit keep the start value, sv = 0, sz = (t == 0); bits: ALU from the
PASS (AN = x[31]), x < 0: sv = 0, sz = (v == 0); x ≥ 0: sv = (s > 0), sz =
(v == 0). MUL and sticky bits are unchanged.

### Method

- **Primary (v10_exact)** from the dataflow prose: shifts a = lshift(x, n),
  b = ashift(x, n), c = rot(x, n), d = lshift(x, −16) | lshift(x, 16), f = a
  XOR c, e = ashift(b, −4) | ashift(f, 1); fields p = fext(x, s), q =
  fdep(fext(x, 8:8), 0:8) | fdep(fext_se(x, 24:8), 16:8), r =
  fdep_se(fext_se(x, 24:8), s), t = 0 | fdep_se(p, 4:12); bits g = bset(x,
  k), h = bclr(g, 3), u = btgl(h, k), BTST u BY 31, PASS x, v = lshift(x, −1)
  if x < 0 else ashift(x, s). The flags are threaded through each op.
- **Second (tests/v10_second.py)**: the listings are parsed and executed
  instruction by instruction (DM loads/stores with I7 premodify, the
  shifter text forms of §1 including `BY <bit6>:<len6>` and `(SE)`, XOR,
  PASS, `R8 = 0`, Type 9 IF … JUMP, ELSE compute, non-delayed JUMP, JUMP
  (DB) with two delay slots), with the bit-string shifter.
- **Listing vs dataflow:** they agree on every row of seeds 21065 (1024) and
  3 (512), including the rejection class and PC, and the step counts (19,
  17, 17) match the listing on both bits paths. No disagreement found.

### Fixed and sweep rows

18 fixed (`FIXED_KERNELS`, hand values and statuses): shifts n = 0 (f = 0,
e = x >> 4, d swaps halves), x = 2³¹ with n = −31, x = 0, n = 32 and 0x100;
fields 0:32, 24:4 with x[31] = 1 and the r field sign 1, x = 0 (sz = 1), len6
= 0, bit6 + len6 = 33, s[31:12] ≠ 0; bits x ≥ 0 (ELSE ashift), x < 0
(bits_neg), k = 32 (unchanged), k = 128, k = −1, s = 32 with x ≥ 0 (9008)
and with x < 0 (ok).

184 sweep (`sweep_kernels()`): shifts every n in −31…31 and 32, −32, 128,
−128, 0x100, 2³¹, −2³¹, 0xffffff00; fields 10 specs (0:1, 31:1, 0:32, 20:12,
24:8, 4:12, 8:8, 1:31, 12:20, 16:16) × 6 x values (both x[31], both field
signs) and 8 out-of-domain specs; bits k ∈ {0, 3, 31, 32, 127, 1, 30, 64} ×
x ∈ {0x12345678, 0x92345678, 0, 0xffffffff}, k ∈ {−1, 128, 0x100, 2³¹,
−128}, s ∈ {32, −32, 0x100, 2³¹} with x of both signs.

### Drawing (seed XOR 0x5631300000000000 XOR 0x4b)

Round robin over the 3 kernels. x as the ops drawing. shifts n in domain
7/8 (uniform), else one of the out-of-domain counts or uniform 32-bit. fields
s in domain 7/8 (len6 uniform 1–32, bit6 = 32 − len6 1/4, 0 1/4, else
uniform), else len6 = 0, bit6 + len6 > 32, or a high bit set. bits k out of
domain 1/16, one of 0/3/31/32/127 3/16, else uniform 0–127; s uniform
−31…31 7/8, else uniform 32-bit.

### Seed 21065 counts (TEST, fixed and sweep rows included)

| kernel | rows | ok | unsupported_number |
|---|---|---|---|
| shifts | 418 | 368 | 50 (9002) |
| fields | 415 | 370 | 45 (9002) |
| bits | 393 | 352 (x < 0: 189, x ≥ 0: 163) | 18 (9003), 23 (9008) |

## Uncertainty and exclusions

- **DATAEX ≠ sext(DATA[7]) at execute level:** settled by the coordinator
  (O10-1, main 8b34f76): `unsupported`, as a field check, for the data8 _i
  ops; the drawn rows still use canonical imm only, the fixed rows pin it.
- **Unused fields:** rows with btst rn = 16, _i ry = 17 and _r imm = 0x1234
  follow "Unused register fields are ignored" (§1, O9-1).
- **HYP flags** (sv of left shifts, sz of the OR forms) are the stated
  readings; they are model state only in v0.10.
