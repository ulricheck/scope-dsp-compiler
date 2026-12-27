# Machine lane notes, contract v0.9 (D-029)

`lab::v9::execute`, `step` and `run` live in `machine/execute_v9.cpp`. They
follow `include/lab/DOMAIN_V9.md` and `include/lab/contract_v9.hpp` at main
e6f28f0, which build on DOMAIN_V8 … V3.1 and V2. Everything not listed here
is as in NOTES_V8.md and the earlier notes. The v0.1 to v0.8 sources and
tests are unchanged.

Manuals (DOC, printed page numbers, text via `pdftotext -layout`; only short
quotes are committed):
- UM = User's Manual rev 2.0, sha256 f13a9673…b5ef
- TR = Technical Reference rev 2.0, sha256 2395faeb…4c69

I did not read decoder/, oracle/, research/g21k/, integration/ or the
V9-KERNELS.md listings. The tests use a test-only stub decoder (tag 0xDC).

## Implementation

- `execute_v9.cpp` is `execute_v8.cpp` copied into `lab::v9`, plus:
  - `is_type3`, `is_type4`, `is_dag_op`, `is_v9_move`. The 11 ops are added
    to `known_op`. They are not computes and not branches. So the generic
    rules reject cond ≠ TRUE, delayed, cop, ELSE and count ≠ 0 as
    `unsupported`, a pending delay slot never affects them, and step()
    sequences them like any other non-branch op (delay slots, loop ends).
  - Field checks (step 1): Type 4 `imm >= 64` → unsupported. A dag op needs
    `dag ∈ {i, m, l, b}`. Every other op needs `dag == none` (O9-1).
  - `registers_ok` (step 2): Type 3 checks rn < 16, ireg < 8, mreg < 8.
    Type 4 checks rn, ireg. The dag ops check ireg only. Unused fields are
    ignored (O8-1 rule): imm on Type 3, mreg on all but Type 3, and rn on
    the dag ops.
  - `dag_move()` does all the work for the 11 ops.
    - It computes the address and the new I into locals: `post_index()`
      for a postmodify, `(I + M) mod 2³²` for a premodify.
    - It then runs the access check (`access_ok`: a readable region and an
      initialised word for a load, a writable region for a store).
    - Only after both pass does it write R or DM, and then I. So any error
      leaves the Machine unchanged.
  - `post_index(i, mod, l, b, circ)` uses exact int64 arithmetic:
    - L = 0: linear, (I + M) mod 2³².
    - Type 4 with L ≠ 0 → unsupported_state.
    - Then, in the DOMAIN_V9 §3 order, unsupported_state for: L > 2³¹ − 1;
      B + L > 2³²; I < B or I ≥ B + L; |M| ≥ L.
    - Then the UM p. 4-10 case split. No mod 2³² is needed, because the
      result lies in [B, B + L) ⊆ [0, 2³²).
  - In `dag_move()`, I7 is checked before `post_index()`, so every
    postmodify through I7 is unsupported_state (A9-4).
  - `dag_write()`: a B write also writes I. An L write changes only L. An I
    write leaves B alone.
  - The Type 15 `dm_load` / `dm_store` lost the `L[ireg] != 0 →
    unsupported_state` line and are otherwise unchanged (premodify ignores
    L and B).
  - Status is never touched by a v0.9 op.
- `static_assert`s pin the UM p. 4-10 edges: I = B + L − 1 with M = +1;
  I = B with M = −1; |M| = L − 1 both ways; L = 1 with M = 0; B + L = 2³²;
  and the rejections |M| = L, B + L = 2³² + 1 and Type 4 with L ≠ 0.

## Error precedence (DOMAIN_V9 §4)

For a v0.9 op, the checks run in this order:
1. `unsupported`: unknown op/cond; cond ≠ TRUE; delayed; cop ≠ nop; ELSE;
   count ≠ 0; Type 4 imm ≥ 64; a bad dag class.
2. `bad_register`: rn > 15 (Type 3/4); ireg > 7; mreg > 7 (Type 3).
3. `bad_sequence`: never, because a v0.9 op is not a branch or a DO.
4. `unsupported_state`, for a postmodify only:
   - I7;
   - L = 0 → linear, no check;
   - Type 4 with L ≠ 0;
   - L > 2³¹ − 1; B + L > 2³²; I ∉ [B, B + L); |M| ≥ L.
5. `bad_address`: the access. For the dag_abs ops this is the only domain
   step.

Every error leaves the Machine bit-identical. This is checked by
`exec_atomic` in every hand test, the fields sweep, and the random test's
whole-machine comparison with the reference.

## Manual confirmation of each DOMAIN_V9 rule

| Rule | Manual | Verdict |
|---|---|---|
| Type 3 forms DM(Ia, Mb) post / DM(Mb, Ia) pre; "If it is postmodified, the I register is updated"; U bit selects | TR pp. A-33, A-34 | confirmed |
| Type 4 forms with a 6-bit two's-complement DATA; same pre/post rule | TR pp. A-35, A-36 | confirmed (d = sext6(imm)) |
| Type 14 `ureg = DM(<addr32>)` / `DM(<addr32>) = ureg`; 32-bit DM addresses | TR p. A-63 | confirmed |
| Type 17 `ureg = <data32>` | TR p. A-69 | confirmed |
| Premodify: I + M output, I not updated; "Neither the L register nor modulo logic affect a premodified address. Premodify addressing is always linear" | UM p. 4-6 | confirmed (also for Type 15 with L ≠ 0) |
| Older-silicon premodify restriction | UM p. 4-6 (→ p. 5-16) | kept out (A9-1, HV-premod) |
| Postmodify: output I, then I + M written back | UM pp. 4-6, 4-7 (Figure 4-3) | confirmed |
| L = 0 disables the circular buffer; "uninitialized L registers cause unpredictable postmodify behavior" | UM pp. 4-7, 4-11 | confirmed (L is explicit state, no reset value) |
| Wrap rule: M positive: I + M if < B + L, else I + M − L; M negative: I + M if ≥ B, else I + M + L | UM p. 4-10 | confirmed (M = 0 see O9-4) |
| Worked example L = 11, B = 0, M = 4 visits 0 4 8 1 5 9 2 6 10 3 7 | UM p. 4-9 Figure 4-4 | reproduced in machine.v9.dag |
| \|M\| < L ("must be less than the length") | UM p. 4-11 | confirmed |
| 0 < L ≤ 2³¹ − 1 for L0–L7 | UM p. 4-11 (DOMAIN cites p. 4-2, see O9-2) | confirmed |
| B write also loads I; I write leaves B; B and I readable independently | UM pp. 4-10 ("automatically loads the corresponding I register"), 4-11/4-12 | confirmed |
| L write changes neither I nor B | not stated | HYP, as DOMAIN (A9-5, HV-lwrite) |
| B + L ≤ 2³²; B ≤ I < B + L on entry | not stated (UM p. 4-9: "The value of the base address … carries no restrictions") | lab domain restriction, narrower than the manual; no conflict |
| CB7I: B7/I7/L7 raise an interrupt "during its address postmodify" | UM p. 4-12 | consistent with excluding only I7 postmodify (A9-4) |
| Type 4 wrap with L ≠ 0 | UM p. 4-11 ("You can use an immediate value or an M register value for the modifier") hints that it wraps | excluded by DOMAIN (A9-2, HV-imm6wrap), see O9-3 |
| DAG1 registers 32-bit | UM p. 4-2 Table 4-1 | confirmed |

No ambiguity was found that the contract leaves open for the machine. The
open points are the HYP / HV rows that DOMAIN_V9 already excludes or marks.

## Observations (no change of behaviour)

- **O9-1. A `dag` value on a non-dag op is `unsupported`.** The contract
  says v0.9 ops "leave every other field at its default", and that unused
  *register* fields are ignored by execute() (DOMAIN_V8 §1). `dag` is a
  class selector, not a register, so I treat it like `count`: it is checked.
  `mreg` (a register field) and `imm` on Type 3 are ignored. Minimal
  example: `{op = dm_load, dag = Dag::b}` → unsupported, and
  `{op = dm_load_post, imm = 0xdeadbeef}` → as with imm = 0. The decoder
  never produces either, so integration cannot see the difference. If the
  coordinator prefers "ignore dag on non-dag ops", it is a one-line change.
- **O9-2. Citation only.** DOMAIN_V9 §3 cites UM 4-2 for L ≤ 2³¹ − 1. The
  printed bound is on UM p. 4-11. Page 4-2 has Table 4-1 (DAG1 is 32-bit).
- **O9-3.** UM p. 4-11 lists an immediate as a valid circular-buffer
  modifier, which suggests that a Type 4 postmodify wraps. DOMAIN_V9
  excludes it (unsupported_state). That is narrower than the manual, so
  there is no conflict.
- **O9-4.** UM p. 4-10 says "If M is positive / negative"; DOMAIN_V9 says
  M ≥ 0 / M < 0. For M = 0, both branches give I' = I inside the domain.
  The mutant `mod > 0` is therefore equivalent.
- **O9-5.** A dag_load of L, B or M accepts any 32-bit value (for example
  L = 0x80000000). The domain is checked only when a postmodify uses it.
  Premodify through I7, and dag loads/stores of I7/B7/L7, are accepted.
- **O9-6.** On a Type 3 / Type 4 load, rn names an R register and the
  update names an I register, so the two writes never alias.

## Tests (machine.v9.*)

- `dag` has hand-derived cases with page citations. Each compares whole
  machines against an expected Machine built by hand. It covers:
  - linear post and pre for both types, both directions, and mod 2³² at
    0 and 2³² − 1;
  - Type 4 d ∈ {0, 1, 31, −32, −1, 17}, raw 0x20 = −32;
  - Type 15 with L ≠ 0, including I7;
  - 22 circular cases: I = B + L − 1 with M = +1; I = B with M = −1;
    |M| = L − 1 both ways; L = 1 with M = 0; B + L = 2³² at three sizes;
    L = 2³¹ − 1; B = 0 with a wrap below 0;
  - Figure 4-4 forwards and backwards;
  - 14 circular rejections × load/store;
  - every I7 form, Type 4 with L ≠ 0, and bad_address on each access kind
    with I unchanged;
  - the §4 order on combined violations;
  - unused-field sentinels;
  - every dag op × class × the B→I rule, dag_abs bad_address, and a
    B / L / M then circular store sequence.
- `random` runs 200 000 random cases, a third v0.8 forms (gen8, with Type
  15 and L ≠ 0 seeded) and the rest D-029 moves. The setups aim at the
  edges: linear, small circular, B + L = 2³² (and one past), the largest
  L, and I7 at ¼. Wild fields are mixed in. Each case is compared
  whole-machine with `tests/ref_v9.hpp` through execute() and step().
  Coverage is guarded for every op and outcome class, wraps both ways, B
  writes, and Type 15 with L ≠ 0 being ok.
- `v8same`: lab::v9 against lab::v8 on 200 000 random v0.8 instructions,
  with random M and B, through execute() and step(). For dm_load /
  dm_store with L[ireg] ≠ 0, v8 runs with L[ireg] = 0 (the one documented
  difference). The guard requires at least 400 such cases that v8 would
  reject as unsupported_state. M and B must stay untouched.
- `seq` covers v0.9 ops in delay slots (ok, and errors in slot 1 and
  slot 2 with pending state kept), DO loops with a circular load and a
  circular store as the last instruction, an out-of-domain error at a loop
  end with the loop still active, Type 15 with L ≠ 0 as a loop end, a
  straight-line B/L/M/I program with Type 14 loads and stores, the 2²⁴ pc
  bound, I7 in a program, and step_limit.
- `fields` has 190 464 cases: each of the 11 ops × every subset of the 8
  field violations × used-register errors × unused sentinels × slots
  0/1/2 × loop × domain (ok, I7, §3 rule, bad_address). The expected class
  comes from the precedence, checked through execute() and step(). Ok
  results must not depend on unused fields.

`tests/ref_v9.hpp` is the independent reference:
- v0.8 instructions go to ref8 on a converted machine (with L = 0 for
  Type 15), carrying M and B around it.
- The moves are written from DOMAIN_V9. The circular update is
  B + ((I − B + M) mod L) with a Euclidean remainder, and the domain is
  checked on uint64 offsets. It shares no code with execute_v9.cpp.

## Mutation check

See HANDOFF.md (v0.9 section).
