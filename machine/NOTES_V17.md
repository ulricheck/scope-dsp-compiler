# Machine lane notes, contract v0.17 (D-053)

`lab::v17::execute`, `step` and `run` are in `machine/execute_v17.cpp`. They follow `include/lab/DOMAIN_V17.md`
and `include/lab/contract_v17.hpp` at main af5c506. DOMAIN_V16 … V2 apply underneath. The v0.1 to v0.16 sources
and tests are unchanged, so lab::v1 … v16 are frozen.

Sources read: DOMAIN_V17.md, DECISIONS.md D-053 and D-051, contract_v17.hpp, tests/contract_v17.cpp, the lane's
own v0.16 sources and notes. `decoder/` and `oracle/` were not read.

## Implementation

`execute_v17.cpp` is `execute_v16.cpp` copied into `lab::v17` (it compiles against the v0.17 Op, Instruction
and Machine). Changes:

- **§1 forms:** `known_op` accepts mode1_load_abs, bit_set_mode1 and bit_clr_mode1. They have no register field
  (`registers_ok` is true; rn, rx, ry, ireg and mreg are ignored, as for mode1_store_abs). A condition, (DB), a
  cop / ELSE, a count or a DAG field is `unsupported` through the generic v0.16 field rules.
- **§1 refusals:** a v0.17 form with `pending_slots != 0` (either delay slot) or with `m.pc` equal to the end of
  any loop on `loop_stack` is `unsupported`. execute() uses `m.pc` as the instruction's address, as it does for
  the branch targets. step() reaches the same check with the loop-end pc.
- **§2 domain (`mode1_write`):** BIT SET / CLR: `imm == mode1_rnd32` exactly, otherwise `unsupported_state`;
  then MODE1 |= or &= ~RND32. The load: the dm_load access rule first (readable region and an initialised
  word, otherwise `bad_address`), then `((w ^ mode1) & ~RND32) != 0` is `unsupported_state`, else MODE1 = w.
  The required-zero bits therefore never change.
- **§3 settling:** `exec_impl` wraps the v0.16 body. When it returns ok, `mode1_settling = is_mode1_write(op)`:
  a successful MODE1 write sets the flag, and any other instruction that executes clears it. On an error the
  Machine is unchanged, and so is the flag. While the flag is set, an op outside `settling_safe` is
  `unsupported_state` (positions below).
  - `settling_safe`: nop, load_imm, add_i32 and sub_i32 … clip_i32 (13), the 30 shifter forms, the 12
    dm_load* / dm_store* forms (Types 1, 3, 4, 14), dag_load_imm / dag_load_abs / dag_store_abs and modify.
    That is 61 of the 96 ops. The other 35 ops (the float computes including abs / neg / min / max_f32, the
    conversions, multifunction, mul_ssfr, the MODE1 stores, the three writes, every branch and DO) are not
    safe.
  - **MODE1 is written at once.** No safe form reads MODE1 (none rounds, ALUSAT and TRUNC are required-zero,
    and mode1_store is not safe). So the new value is first seen by the instruction after the settling one,
    which is the §3 rule, without a pending-MODE1 field in the Machine.
- **RND32 = 1:** the float paths read `(m.mode1 & mode1_rnd32) != 0` exactly as in v0.11 … v0.16 (`Regs::rnd32`).
  RND32 = 1 after the switch is therefore the DOMAIN_V11 §2 semantics, bit for bit. machine.v17.mode1 checks
  this against lab::v16::execute on the same MODE1.

## Decode switch (step)

In `execute_v17.cpp`, step() calls `decode_word(w)`:

    #ifndef LAB_MACHINE_V17_DECODE
    #define LAB_MACHINE_V17_DECODE 1
    #endif

- **1 (current):** `lab::v17::decode(w)`. That function is the decoder lane's (D-053) and has not merged yet.
  It is an external symbol of execute_v17.o, as lab::v2::decode was before the decoder lane merged. Only
  users of lab::v17::step / run need it. No existing target references a lab::v17 symbol, so the build is
  unaffected until integration adds a v17 probe, and by then lab_decoder provides it. The machine.v17.* tests
  link a TEST-ONLY stub (tests/stub_decoder_v17.cpp): its own words have tag 0xE0, and every other word
  decodes through lab::v16::decode (the stub16 / stub13 tables) mapped to the v0.17 types.
- **0:** `from16(lab::v16::decode(w))`. Op ordinals map one-to-one (v0.17 extends the v0.13 / v0.16 list in the
  same order, tests/contract_v17.cpp), and every other field is copied. The v0.17 words then decode to
  whatever lab::v16::decode returns for them, which is not a v0.17 op.
- **Changing it:** one line, the `#define`. machine.v17.switched is built with 1 and machine.v17.switch0 with 0.
  The tests that link lab_machine use the line as committed.

## Readings (for a coordinator ruling; none changes a supported result)

DOMAIN_V17 does not give error positions. These are the lane's readings. They follow the v0.16 ladder
(NOTES_V13.md positions 1 to 7).

- **R17-1, positions.**
  - A v0.17 form in a delay slot or at a loop end is `unsupported`. The check comes after positions 1 and 2,
    next to the v0.16 delay-slot checks (position 3). The forms have no register field, so for them positions
    1 to 3 cannot compete.
  - The settling refusal is a new position, 3b. For a branch it comes after bad_sequence and the DOMAIN_V7
    loop-active check. For a DO it comes after bad_sequence (both v0.16 cases). For every other op it comes
    after the v0.17 delay-slot and loop-end check. It is always before the condition (4).
  - So an unknown op, a bad field or a bad register on the settling instruction keep their v0.16 errors. Only
    a valid unsafe instruction gets `unsupported_state` from §3.
  - The domain checks: for BIT SET / CLR, `unsupported_state` takes the place of the number domain, after the
    condition (always). For the load it comes after the access (`bad_address` first), because the test needs
    the loaded word. step()'s own checks before execution (fetch, decode, the B4 test, the address bound)
    come first, as in v0.16.
- **R17-2, a conditional safe form whose condition is false.** It counts as the settling instruction and
  clears the flag. §3 classifies forms by op, and §3 says the flag is "cleared by the next instruction that
  executes". A false-condition instruction occupies the slot and returns ok. An unsafe form is refused
  whatever its condition is, false or unknown flags, because the condition is position 4.
- **R17-3, "the last instruction of a DO loop"** is checked against every loop on the stack, not only the
  innermost one. In a step() run the two are the same (an outer end cannot be the pc while an inner loop is
  active). For execute() on a constructed Machine, the wider check is the conservative one.
- **R17-4, BIT SET with RND32 already 1 and BIT CLR with RND32 already 0** are allowed: the new value differs
  from MODE1 in no bit. They still set mode1_settling, because §3 says "after a MODE1 write". A load of a word
  equal to MODE1 is treated the same way.

No ambiguity in the semantics of a supported program was found. The readings above decide only which error is
reported when two refusals apply, plus R17-2 and R17-4, which follow the §3 text.
