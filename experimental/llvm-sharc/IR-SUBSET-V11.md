# sharc-kc IR subset V11 (compares as values, unsigned compares)

Lane A8 (lab/llvm), D-047. This file extends `IR-SUBSET-V10.md`,
`IR-SUBSET-V9.md`, `IR-SUBSET-V8.md`, `IR-SUBSET-V7.md` and
`research/llvm/IR-SUBSET.md`. Those rules stay valid except where this file
widens them. Diagnostics cite this file as `IR-SUBSET-V11.md §n`. Everything
not listed here is still rejected with exit status 2 and a diagnostic. Each
new rejection has a case in `negative/cases.tsv`.

**No new contract form.** Everything here is built from contract v0.8 forms
(`include/lab/DOMAIN_V8.md`): `COMP(Rx, Ry)` (comp_i32), `COMP(Fx, Fy)`
(comp_f32), `Rn = PASS Rx` (pass_i32), `AND`, `OR`, `XOR`, `MIN`, `MAX`,
`Rn = Rx - Ry`, `Rn = Rx + Ry`, the 32-bit immediate load and the
conditional compute and jump. The contract references are
`include/lab/contract_v10.hpp` and `include/lab/DOMAIN_V8.md` /
`DOMAIN_V10.md`. The listing is the v0.10 format (`--listing10`).

The rule has not changed: **the emitted code computes the LLVM IR result on
every in-domain input.** The i32 forms of this file add no input-domain
restriction: every 32-bit word at every i32 input is in the domain, except
where LLVM itself gives poison (nsw/nuw overflow, §3). The float compares
keep the domain of `research/llvm/IR-SUBSET.md` §5 (N0: finite normal values
and +0).

Hard limits (all enforced, and all checked by `tools/check_asm.py --v11`, by
the lane-local executor or by `llvm_sharc.v11.emulator`):
- every conditional instruction directly follows the ALU instruction that
  sets its flags (IR-SUBSET-V10.md §5). The only instruction allowed between
  them is the exit `JUMP ret_sync (DB)`, when the reader sits in its delay
  slot; that jump writes no flag;
- the conditions used are EQ, NE, LT, GE, LE, GT only, each read after a
  `COMP` or a `PASS` (never after another ALU op), so the flags are always
  in the v0.8 domain: `COMP` of i32 sets AZ = (x = y), AN = (x < y) signed,
  AV = 0, so AZ and AN are never both set; `PASS` sets AZ = (r = 0), AN =
  sign of r, AV = 0;
- an i1 value in a register is always exactly 0 or 1;
- no i1 value is stored, passed to a call or converted to a float.

## 1. Compares as values

An `icmp` (eq, ne, slt, sle, sgt, sge, ult, ule, ugt, uge of i32 values) or
an `fcmp` with a predicate accepted by IR-SUBSET.md §4 (the in-domain
predicates; `uno`/`ord`/`true`/`false` stay rejected) is an ordinary i1
value. It may
have any number of uses, in any block. Its users may be:
- a `select` (the condition), in any block;
- a conditional `br`, in any block;
- `zext i1 to i32` (0/1) and `sext i1 to i32` (0/−1);
- `and`, `or`, `xor` of i1 values (including `xor i1 %c, true`);
- an i1 `select` arm or another i1 `select`'s condition;
- an i1 `phi`.

Anything else (a store, a call argument, `uitofp`, an i1 compare, i1
arithmetic, `zext i1 to i64`) is rejected with
"the i1 value is used by `…`; an i1 value may only steer a select or a
branch, be an i1 select arm or phi input, an operand of i1 and/or/xor, or
become an i32 by zext/sext (IR-SUBSET-V11.md §1)".

Lowering:
- **Steering only.** A compare whose only users are selects (as their
  condition) and branches is not materialised. Its `COMP` is emitted again
  directly before every reader (the old V8 forms, unchanged), so its
  operands stay live instead of a flag.
- **Materialised value.** Otherwise the compare becomes a 0/1 register:
  ```
  Rv = 0x00000000;        /* i1 value: 0 unless the condition holds */
  COMP(Rx, Ry);           /* value of icmp <pred> */
  IF <cond> Rv = PASS Rk; /* i1 value: 1 if the condition holds */
  ```
  where Rk holds the constant 1. The `COMP` and the conditional `PASS` are
  adjacent.
- **Generic i1 condition.** A select or branch on an i1 value that is not a
  compare (an and/or/xor, an i1 phi or select) reads `PASS Rv` (AZ = (v = 0))
  directly followed by the `IF NE` reader.
- `zext i1 to i32` is the 0/1 register itself (no instruction).
  `sext i1 to i32` is `Rd = Rz - Rv` with Rz = 0 (0 or −1).
- `and`/`or`/`xor` of i1 are `AND`/`OR`/`XOR` of the 0/1 registers; the
  result is 0/1. Clang's `select i1 c, i1 x, i1 false` is `c AND x` and
  `select i1 c, i1 true, i1 x` is `c OR x`. Any other i1 select is the
  ordinary integer select (conditional `PASS`) of two 0/1 registers.
- **i32 and i1 phis** are accepted (former negative case `int_phi`, now
  `accepted/int_phi.ll`). Their copies are `Rn = PASS Rx` (pass_i32, v0.8)
  instead of the float `PASS`. The copies sit at the end of the
  predecessor, as for float phis (IR-SUBSET-V7.md §1); a `PASS` copy sets
  flags, but no reader follows it before the next setter (the setter rule
  above).

The checker no longer requires a compare to have exactly one use, or a
branch condition to be an fcmp in the same block. The former negative cases
`icmp_two_uses` and `oge` (one use through `uitofp`) are now accepted and
rejected with the §1 message, respectively.

## 2. Unsigned compares and `llvm.umin` / `llvm.umax` (i32)

Let B = 0x80000000 and s(x) = int32(x xor B). For all 32-bit words x, y:

1. x xor B = x + B (mod 2^32). Proof: B has only bit 31 set, and adding it
   flips bit 31 with the carry out of bit 31 discarded; no other bit
   changes. Hence (x + k) xor B = x + (k xor B) (mod 2^32).
2. s is the order isomorphism from unsigned to signed words: s(0) =
   int32(B) = −2^31, and s(x + 1) = s(x) + 1 for x < 2^32 − 1 (by 1., x xor
   B = x − 2^31 as an integer in −2^31..2^31 − 1). So s(x) = x − 2^31 for
   all x, which is strictly increasing. Therefore x <u y ⇔ s(x) <s s(y)
   (likewise ≤, >, ≥), umin(x, y) = s⁻¹(min_s(s(x), s(y))) and
   umax(x, y) = s⁻¹(max_s(s(x), s(y))), where s⁻¹(r) = r xor B.

Both facts are also checked exhaustively over all 2^32 words by the CTest
`llvm_sharc.v11.bias` (about 18 s in a Debug build), and the lowerings
below are checked on every pair of 18 edge words (0, 1, 2, 3, 4, 5, 7, 8, 9,
999, 1000, 1001, 0x7FFFFFFE, 0x7FFFFFFF, 0x80000000, 0x80000001,
0xFFFFFFFE, 0xFFFFFFFF) and on random words, through the IR interpreter,
the lane-local executor and the real lab::v10 machine.

Lowering:
- `icmp ult/ule/ugt/uge x, y` is `COMP(x', y')` with the signed condition
  LT/LE/GT/GE, where x' = x xor B. A constant operand k folds: x' is the
  immediate k xor B ("constant k xor 0x80000000"). A non-constant operand is
  `Rx' = Rx XOR Rb` with Rb = 0x80000000 (one shared constant); the biased
  value is computed once per block and reused.
- `icmp u… (add x, k), c` where the add has no other use and is in the
  same block folds the add into the bias by fact 1:
  x' = `Rx + (k xor B)` (one `ADD`, it wraps). Clang's range check
  `x > 0 && x <= 8` → `icmp ult (add x, −1), 8` becomes
  `R2 = R0 + 0x7FFFFFFF; COMP(R2, 0x80000008); IF LT …`. An add with
  another use is not folded (it is computed and then biased by `XOR`).
- `llvm.umin.i32(x, y)` / `llvm.umax.i32(x, y)`: bias both operands,
  `MIN`/`MAX` (signed), then `XOR` with B to unbias. Constants fold as
  above. `smin`/`smax` are unchanged (IR-SUBSET-V8.md).
- A signed `select` of a compare with its own operands may become
  `MIN`/`MAX` as before (IR-SUBSET-V8.md); an unsigned one never does (it is
  the biased `COMP` and a conditional `PASS`).

`eq`/`ne` need no bias (equality does not depend on the order). The former
negative cases `icmp_ult`, `icmp_ult_br` and `umin` are now accepted
(`accepted/`). i64 compares and i64 `umin`/`umax` are still rejected.

## 3. `nsw` / `nuw` on i32 `add` and `sub`

The flags are accepted on i32 `add` and `sub`. The emitted code is the
ordinary wrapping `Rn = Rx + Ry` / `Rn = Rx - Ry` (ALUSAT = 0, K-1). On
every input where LLVM's result is defined the two agree. Where the flag is
violated (signed overflow for nsw, unsigned carry or borrow for nuw) the LLVM
result is poison: the IR interpreter marks the input out of domain ("add nsw
overflows (poison)", "add nuw wraps (poison)", "sub nsw overflows
(poison)", "sub nuw wraps (poison)"), and the tests skip it. This is an
input-domain restriction of LLVM, not of the machine; a kernel whose C
source has no signed overflow (as `clock_div`) never reaches it.

The former negative cases `nsw` and `sub_nsw` are now accepted
(`accepted/`). `nsw`/`nuw` on an i64 add/sub (the carry chain) is still
rejected.

## 4. Listing and checks

`--listing10` writes the v0.10-format listing; `--listing7` is refused (the
kernels use v0.8 integer forms). `tools/check_asm.py --v11` compares
`expected/<k>.s` and `expected/<k>.v11.tsv`. `--module` packaging is
unchanged (MODULE-PACKAGING.md §2); the module texts of these kernels are in
`expected/module_v11/` because `expected/module/` is the kernel list of the
module and g21k lanes.

## 5. Proof kernels

Original kernels (`kernels/<k>.c`, `.ll` from Clang 18 with
`tools/build_kernels.sh`, `abi/<k>.abi`):

| kernel | what | instructions (body) | regs | `--module` syncCycles |
|---|---|---|---|---|
| gate_hyst | i32 gate with hysteresis (on/off thresholds, state) | 19 (18) | 5 | 20 |
| gate_hyst_f | the same on f32 input and thresholds, plus a gated output | 23 (22) | 5 | 25 |
| gate_edge | "on and sounding" (two compares, `&&`), rising edge (`g && !prev`), edge (`g ^ prev`), mask (`-g`), select on `g \|\| prev` | 32 (31) | 8 | 33 |
| clock_div | clock edge counter with reset and run, divide by N, `add nsw`, the range check `n > 0 && n <= 8`, `icmp ult` of two values, `umin`/`umax` | 77 (76) | 10 | 79 |

syncCycles is the `module/cycles/flow_model.py` bound of the `lab-asm
--format obj` object of `expected/module_v11/<k>.s`; the longest path in
steps on lab::v10 is 19, 23, 32 and 76.

Input domain:
- gate_hyst, gate_edge, clock_div: none. Every 32-bit word at every input,
  param and state word is in the domain (the tests feed edge words and
  random words everywhere and require every vector to be accepted).
- gate_hyst_f: `in`, `on` and `off` must be in N0 (finite normal or +0).
  NaN, ±Inf, −0 and subnormals are out of the domain where they are
  compared: the interpreter marks them out of domain and the machine stops
  with `unsupported_number` (both tested for NaN, ±Inf, −0 and subnormal
  words at each float input). A float that is not compared on that path
  (e.g. `off` when `in ≥ on`) is not read and the result is exact. The i32
  `state` has no restriction.

## 6. Rejections (negative cases)

| case | rejected because |
|---|---|
| v11_nsw_i64 | nsw on an i64 add (§3) |
| v11_phi_i64 | an i64 phi (only float, i32 and i1 phis, §1) |
| v11_umin_i64 | `llvm.umin.i64` (only i32, §2) |
| v11_umin_i16 | `llvm.umin.i16` (only i32, §2) |
| v11_icmp_i1 | a compare of i1 values (only i32 compares) |
| v11_i1_store | an i1 value stored to memory (§1) |
| v11_zext_i1_i64 | `zext i1 to i64` (§1; only zext i32 to i64) |
| v11_i1_add | `add i1` (only i32 add; §1) |
| v11_fcmp_uno | an unordered fcmp as a value (NaN is outside the domain) |
| oge (changed text) | an fcmp used by `uitofp` (§1) |
| icmp_i64 (unchanged) | an i64 compare |
| v11_selptr_load | a load through a `select` of two slot pointers (§7); accepted since IR-SUBSET-V12.md §1 |

## 7. Known Clang patterns

**Choosing between two inputs.** `*out = c ? *a : *b`, and also an `if`/`else`
whose branches each load a different input, does not reach sharc-kc as two
loads. At `-O1` Clang 18 merges them into one load through a pointer chosen by
`c`: InstCombine sinks the two loads into one load of a `phi` of pointers, and
SimplifyCFG turns that `phi` into a `select` (checked with clang 18.1.3 and the
`tools/build_kernels.sh` flags):

```
%p = select i1 %c, ptr %a, ptr %b
%v = load float, ptr %p, align 4
```

sharc-kc rejects it (exit 2; negative case `v11_selptr_load`):

```
error: @t: `%p = select i1 %c, ptr %a, ptr %b`: a select of pointers is a conditional address (a conditional store or load): an IF condition on a Type 3/4 move is outside contract v0.9 (DOMAIN_V9 A9-6), and an address must be an affine array element (IR-SUBSET-V9.md §2)
error: @t: `%v = load float, ptr %p, align 4`: load address must be a kernel argument (slot) itself; pointer arithmetic, GEPs and other pointers are outside the slot model (MEMORY-MODEL.md §3)
```

Workaround: load both inputs into locals first, then choose the value:

```c
float x = *a, y = *b;
*out = c ? x : y;   /* two loads and a float select: accepted */
```

`-mllvm -simplifycfg-sink-common=false` does **not** help here: with clang
18.1.3 at `-O1` it still gives the same `select` of pointers, for both the `?:`
and the `if`/`else` form, because InstCombine, not SimplifyCFG sinking, merges
the loads. Proper support (two loads plus a value `select` when every
candidate pointer is a slot argument) is planned, not done.

**Update (IR-SUBSET-V12.md §1):** a load through a select or phi of slot
pointers is now accepted, and `v11_selptr_load` has moved to `accepted/`. The
workaround above is no longer needed.

## 8. Out of scope

- Spilling: more than 16 live registers is still rejected (`pressure`).
- i64 compares, i64 `umin`/`umax`/`smin`/`smax`, nsw/nuw on i64.
- Input pads beyond the MODULE-PACKAGING.md limits.
- i1 values in memory, i1 arguments, i1 vectors.
- Compares of narrower integers (i8/i16) and pointer compares.
