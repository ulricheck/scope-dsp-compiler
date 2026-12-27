# Machine lane notes, contract v0.5 (D-023)

`lab::v5::execute`, `step` and `run` live in `machine/execute_v5.cpp`. They
follow `include/lab/DOMAIN_V5.md` (main d2e7644), which builds on
DOMAIN_V4.md and DOMAIN_V3.md v0.3.1. Everything not listed here is as in
NOTES_V4.md. Where I read a manual passage differently, the code still
follows the contract; such points are under "Observations", each with a
minimal example. The v0.1 to v0.4 sources and tests are unchanged.

Manuals (DOC, printed page numbers, text via `pdftotext -layout`; only short
quotes are committed):
- UM = User's Manual, sha256 f13a9673…b5ef
- TR = Technical Reference, sha256 2395faeb…4c69

I did not read decoder/, oracle/, research/g21k/ or the V5-KERNELS.md
listings.

## Implementation

- `execute_v5.cpp` is `execute_v4.cpp` copied into `lab::v5`. Only the two
  D-023 amendments differ. `machine.v5.v4same` runs v4 and v5 on 200k random
  v0.4 instructions, through execute() and step(). Without a MUL/ALU overlap,
  both must give the same error and the same Machine.
- **jump_pc** (shares the `jump` code path):
  - rel = imm read as 24-bit two's complement: imm − 2²⁴ if bit 23 is set;
  - target = P + rel, where P = m.pc when execute() runs (the jump's own
    address). The sum is computed in 64-bit signed arithmetic;
  - if the jump is taken and the target is outside [0, 2²⁴), the result is
    `unsupported_state` and nothing changes;
  - otherwise it is exactly `jump` with target in place of imm. Delayed:
    pending_slots = 2 and pending_target = target, pc unchanged. Nondelayed:
    pc = target.
  - step() treats jump_pc like jump. A taken nondelayed jump_pc is one step,
    and the next two PM words are never looked up.
- **MUL/ALU same destination**:
  - `registers_ok` no longer requires rn ≠ ra (mf_mul_add, mf_mul_sub) or
    rn ∉ {ra, rs} (mf_mul_addsub). ra ≠ rs is still required for
    mf_mul_addsub and addsub_f32;
  - `multifunction()` is unchanged otherwise:
    1. read all four operands into locals;
    2. compute every component;
    3. if any component is out of domain, return `unsupported_number`
       before any write;
    4. write Fm, then Fa, then Fs. When rn equals ra or rs, the ALU write
       lands last, so the ALU value wins;
    5. the product sets mn and clears mv mu mi, even when its register
       write is overridden.

## Error precedence

`execute()` (first match wins):

1. `unsupported`:
   - unknown op or condition;
   - a condition other than TRUE on an op that is neither compute nor
     `jump`/`jump_pc`;
   - `delayed` on an op other than `jump`/`jump_pc`;
   - `jump` or `jump_pc` with imm ≥ 2²⁴.
2. `bad_register`:
   - any index the op uses is ≥ 16 (ireg ≥ 8);
   - a multifunction operand outside its bank;
   - ra = rs (mf_mul_addsub, addsub_f32).
   - rn = ra and rn = rs are no longer errors.
3. `bad_sequence`: `jump` or `jump_pc` while pending_slots ≠ 0. This comes
   before the condition and before the jump_pc range check (DOMAIN_V5 order,
   step 1).
4. Condition: LT/GE/LE/GT with az ∧ an, or with ¬af ∧ av, gives
   `unsupported_state`. A false condition gives `ok` with no change. There
   is then no numeric check and no jump_pc range check.
5. `unsupported_state`:
   - a taken jump_pc with P + rel < 0 or P + rel ≥ 2²⁴ (DOMAIN_V5 step 4);
   - L[ireg] ≠ 0 (dm_load/dm_store).
   The two never apply to the same op.
6. `bad_address`: region or initialisation checks.
7. `unsupported_number`: any out-of-domain component. With an overlap this
   includes the product, even though its value is never stored.

`step()` (v0.4 rules, with jump_pc treated as jump):

1. pc ≥ 2²⁴, or no pm[pc] → `bad_address`;
2. decoder errors are returned unchanged; `{ok, nullopt}` → `unsupported`;
3. the next sequential pc = pc + 1 must be < 2²⁴, otherwise `bad_address`.
   This does not apply in the last delay slot, or to a jump or jump_pc whose
   condition is taken, that is nondelayed and that is not in a delay slot.
   For such a jump_pc with an out-of-range target, execute() then reports
   `unsupported_state`. This is the lane's own rule, as in v0.4. Examples at
   pc = 0xFFFFFF:
   - `JUMP (PC, 1)`, nondelayed: `unsupported_state`;
   - `JUMP (PC, 1) (DB)`: `bad_address`;
   - `JUMP (PC, -0xFF)`, nondelayed: ok, pc = 0xFFFF00;
4. `execute()` precedence as above;
5. pc and slot bookkeeping (as v0.4).

Any error leaves the Machine bit-identical. This is checked by
`machine.v5.atomic` and by `exec_atomic` in every hand test.

## Manual confirmation of each DOMAIN_V5 rule

| Rule | Manual | Verdict |
|---|---|---|
| jump_pc is Type 8 PC-relative: bits 44–40 = 00111, B, A, COND, J, CI, 24-bit RELADDR | TR p. A-47 (opcode figure `000 00111 B A COND … J CI`, RELADDR in bits 23–0; the COND, B, J, A and CI bit table) | confirmed (the decoder owns the encoding; the machine only takes the logical op) |
| rel is 24-bit two's complement | TR p. A-47: RELADDR "Holds a 24-bit, twos-complement value" | confirmed |
| target = the address of the jump + rel | TR p. A-47: "added to the current PC value to generate the branch address"; UM p. 3-17: "the Program Sequencer adds this value to the current PC value to compute the destination address"; UM p. 3-6: "The fetch address register, decode address register, and program counter (PC) contain the addresses of the instructions the processor's core is currently fetching, decoding, and executing, respectively"; TR pp. A-59/A-61 (DO loop RELADDR): "relative to the DO LOOP instruction address" | consistent. "Current PC" plus the p. 3-6 definition of PC as the address of the executing instruction gives P = the jump's own address. The text does not say at which pipeline stage the add happens. DOC plus the g21k OBS that D-023 cites; HV-pcrel |
| Targets outside [0, 2²⁴) are `unsupported_state` | Not stated. TR p. A-47 gives only a 24-bit ADDR/RELADDR, and no wrap-around rule | consistent, conservative (lab rule) |
| A false condition never checks the range | TR p. A-47: COND "Specifies the test condition", with nothing further for a false one. Same as v0.4 jumps (NOTES_V4.md) | consistent |
| Delayed / nondelayed / delay-slot rules as `jump` | UM pp. 3-17/3-18 (as NOTES_V4.md); TR p. A-47 J bit, the same for both Type 8 forms | confirmed |
| Types 9/10 PC-relative stay excluded | TR p. A-51 (Type 9) and p. A-54 (Type 10) (6-bit RELADDR "added to the current PC value", with a compute and a transfer) | consistent (out of scope) |
| A MUL/ALU result to the same register: the ALU write wins | UM p. 2-10: "If writes to the same location take place in the same cycle, only the write with higher precedence actually occurs. The source of the write data determines the precedence." The list there is DM or universal register, PM, ALU, Multiplier, Shifter. UM pp. 13-7/13-8 ("Writing Twice to the Same Location in the Register File") repeat the rule and the order | confirmed |
| Two ALU results to one register stay excluded | UM p. 2-10 and pp. 13-7/13-8 rank sources, and the sum and difference have the same source | consistent: no stated winner, so excluded (ra = rs → bad_register) |
| The product is still checked and still sets mn mv mu mi | UM p. 2-50 (multifunction flags "the same way" as the single-function ops). UM p. 2-10 says only that the lower-precedence *write* does not occur. It says nothing about flags | consistent with the contract, not stated (see O5-2) |
| Reads before writes, also with an overlap | UM p. 2-10: "the read occurs in the first half of the cycle, and the write occurs in the second half" | confirmed |

## Observations (no change of behaviour)

- **O5-1. Reference point of "current PC".** TR p. A-47 and UM p. 3-17
  name only "the current PC value". Only UM p. 3-6, which defines the PC as
  the address of the instruction being executed, ties it to the jump's own
  address. A reading with the fetch address (P + 2) would move every target.
  Minimal example: pm[0x100] = `JUMP (PC, 0x10)`, nondelayed. The contract
  and this lane give pc = 0x110; the fetch-address reading gives 0x112.
  Not a disagreement with the contract. HV-pcrel should settle it.
- **O5-2. MUL flags when the product write loses.** UM p. 2-10 says only
  that the lower-precedence write "does not occur". It does not say whether
  the multiplier flags are still updated. DOMAIN_V5 says they are, and the
  code does so. Minimal example: F0 = −2.0, F4 = 3.0, F8 = 1.0, F12 = 0.5,
  `F1 = F0 * F4, F1 = F8 + F12` gives F1 = 1.5 and mn = 1 (ALU an = 0).
  This is tested in machine.v5.overlap. HV candidate only.
- **O5-3. Range check at the top of PM via step().** For a delayed jump_pc
  at pc = 0xFFFFFF, the v0.4 pc + 1 bound in step() comes first
  (`bad_address`), even when the target is out of range. A direct execute()
  of the same jump at m.pc = 0xFFFFFF gives `unsupported_state`. This is
  the lane's own v0.4 rule; DOMAIN_V5 does not order the two.

No disagreement with DOMAIN_V5.

## Tests (machine.v5.*)

- `jumppc`: execute() over 7 conditions × 64 statuses × delayed/nondelayed
  × 77 (P, rel) pairs (duplicates included). P is one of 0, 1, 0x123, 0x7FFFFF, 0x800000,
  0xFFFFFE or 0xFFFFFF. rel is one of 0, ±1, ±2, ±0x1234, 0x7FFFFF,
  −0x800000, or the edge values giving targets 0, −1, 2²⁴ − 1 and 2²⁴. The
  expectation is written out in the test. Each case also runs through step()
  (including the pc + 1 bound at 0xFFFFFF) and, for taken in-range jumps,
  through run() with exact step counts.
  Further cases:
  - bad_sequence in slot 1 and slot 2, for every condition and status and
    for in-range and out-of-range targets;
  - a false condition with an out-of-range target;
  - counted backward IF NE loops, delayed and nondelayed, with exact step
    counts and the exact pc at every step limit;
  - unconditional backward loops to step_limit;
  - a suppressed bad word after a taken nondelayed jump_pc;
  - field checks.
- `overlap`:
  - every (rn, ra) and (rn, ra, rs) choice on three initial statuses. A
    shared register holds the ALU value, and mn comes from a negative
    product;
  - overlaps that also alias a source;
  - seven out-of-domain products (−0 product, overflow, tiny, Inf, denormal
    and −0 operands) with rn = ra and rn = rs, all rejected;
  - out-of-domain ALU components with an overlap;
  - +0 products with rn = ra and rn = rs (mn = 0, mv mu mi cleared);
  - an ORed with an overlap;
  - ra = rs → bad_register before the condition;
  - banks still enforced;
  - a false condition with an overlap and an overflowing product.
- `random`: 200k random instructions (all 19 ops; a third jump_pc, half the
  rest multifunction; overlaps likely; pc near both ends of PM). The whole
  machine must equal `tests/ref_v5.hpp` through both execute() and step(). A
  coverage guard counts each outcome per op, taken out-of-range jump_pc
  targets, and overlaps that are accepted or rejected.
- `program`: 20k random programs with absolute and PC-relative jumps
  (conditional, delayed and nondelayed; forward, backward and sometimes
  below 0). RunResult and the whole machine must equal the reference run
  loop.
- `atomic`: 40k random machines and instructions. The machine is unchanged
  on every error of execute(), step() and run(). Coverage per error class,
  including jump_pc's.
- `v4same`: lab::v5 against lab::v4 on 200k random v0.4 instructions,
  through execute() and step().

`tests/ref_v5.hpp` is the independent reference model. It is based on
ref_v4.hpp:
- jump_pc rel by an arithmetic shift (`int32(imm << 8) >> 8`);
- the range check on a 64-bit sum;
- overlaps resolved by an explicit list of (register, unit, value) writes,
  where the lowest UM p. 2-10 rank wins;
- copy-then-commit.
