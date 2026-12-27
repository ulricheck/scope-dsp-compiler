#pragma once
// SHARC Lab contract v0.5 (G3d: PC-relative jumps, MUL/ALU same-destination precedence).
// Coordinator-owned. v0.1-v0.4 stay frozen as regression contracts.
//
// Numeric/state domain: include/lab/DOMAIN_V5.md (binding; it builds on DOMAIN_V4.md and DOMAIN_V3.md v0.3.1).
// Scope: every v0.4 form, plus
//   jump_pc       [IF c] JUMP (PC, <reladdr24>) [(DB)]   (Type 8 PC-relative, no LA, no CI)
// and, for multifunction, a multiplier and an ALU result may name the same register (the ALU
// write wins, UM p. 2-10). Two ALU results to one register stay `unsupported`.
// v0.4 scope, unchanged:
//   jump          [IF c] JUMP <addr24> [(DB)]       (Type 8 direct; v0.3 allowed only TRUE + DB)
//   mf_mul_add    [IF c] Fm = F3-0 * F7-4, Fa = F11-8 + F15-12          (multifunction, opcode 011000)
//   mf_mul_sub    [IF c] Fm = F3-0 * F7-4, Fa = F11-8 - F15-12          (multifunction, opcode 011001)
//   addsub_f32    [IF c] Fa = Fx + Fy, Fs = Fx - Fy                     (dual add/subtract, float)
//   mf_mul_addsub [IF c] Fm = F3-0 * F7-4, Fa = F11-8 + F15-12, Fs = F11-8 - F15-12
// Out of scope (`unsupported`): CALL, (LA), (CI), indirect branches and Types 9/10 PC-relative,
// fixed-point multifunction, FLOAT/FIX/ABS/MIN/MAX/average multifunction, two ALU results to the same
// register, and everything v0.3 excluded.
// Conditions c: TRUE, EQ, NE, LT, GE, LE, GT (compute ops and jump). Fields are logical, never encodings.
#include <array>
#include <cstdint>
#include <map>
#include <optional>
#include <vector>

namespace lab::v5 {

inline constexpr int contract_minor = 5;

enum class Op {
  mul_f32, mul_ssfr, add_f32, sub_f32, pass_f32, comp_f32, add_i32,
  dm_load, dm_store, dm_load_abs, dm_store_abs, load_imm, jump, nop,
  mf_mul_add, mf_mul_sub, addsub_f32, mf_mul_addsub, jump_pc
};

enum class Cond { always, eq, ne, lt, ge, le, gt };  // `always` = TRUE

// Field usage (unused fields must be 0 / false / Cond::always in decoder output):
//   v0.3 ops: exactly as lab::v3 (contract_v3.hpp), except
//   jump: imm (< 2^24), delayed (true = (DB), false = nondelayed), cond
//   jump_pc: imm = the raw 24-bit RELADDR field (< 2^24, two's complement), delayed, cond
//   mf_mul_add, mf_mul_sub: rn = Fm, rx = Fxm (0-3), ry = Fym (4-7),
//                           ra = Fa, rxa = Fxa (8-11), rya = Fya (12-15), cond; rn == ra allowed
//   addsub_f32: ra = Fa (sum), rs = Fs (difference), rxa = Fx, rya = Fy (any 0-15), cond; ra != rs
//   mf_mul_addsub: rn, rx (0-3), ry (4-7), ra (sum), rs (difference), rxa (8-11), rya (12-15), cond;
//                  ra != rs; rn may equal ra or rs
// Register numbers are full R-file indices (0-15), never the 2-bit bank fields.
struct Instruction {
  Op op{};
  Cond cond = Cond::always;
  unsigned rn = 0;
  unsigned rx = 0, ry = 0;
  unsigned ireg = 0;
  std::uint32_t imm = 0;
  bool delayed = false;
  unsigned ra = 0, rs = 0;
  unsigned rxa = 0, rya = 0;
  friend bool operator==(const Instruction&, const Instruction&) = default;
};

enum class Error {
  ok, bad_word, unsupported, bad_register, unsupported_number,
  bad_address, unsupported_state, step_limit, bad_sequence
};

struct Decoded { Error error; std::optional<Instruction> instruction; };
Decoded decode(std::uint64_t word);  // decoder lane

// ASTAT / STKY projection, identical to lab::v3::Status and lab::v4::Status (DOMAIN_V3.md bit order).
struct Status {
  bool az = false, av = false, an = false, ac = false, as = false, ai = false, af = false;
  bool mn = false, mv = false, mu = false, mi = false;
  bool aus = false, avs = false, aos = false, ais = false;
  bool mos = false, mvs = false, mus = false, mis = false;
  friend bool operator==(const Status&, const Status&) = default;
};

struct Region {
  std::uint32_t first, last;
  bool readable, writable;
  friend bool operator==(const Region&, const Region&) = default;
};

struct Machine {
  std::array<std::uint32_t, 16> r{};
  std::array<std::uint32_t, 8> i{};
  std::array<std::uint32_t, 8> l{};
  Status status{};
  std::uint32_t pc = 0;
  unsigned pending_slots = 0;
  std::uint32_t pending_target = 0;
  std::map<std::uint32_t, std::uint64_t> pm;
  std::map<std::uint32_t, std::uint32_t> dm;
  std::vector<Region> regions;
  friend bool operator==(const Machine&, const Machine&) = default;
};

// Semantics: DOMAIN_V5.md. Atomicity as v0.2: any error leaves the Machine bit-identical.
Error step(Machine& m);                                                     // machine lane
struct RunResult { Error error; std::uint64_t steps; std::uint32_t pc; };
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);  // machine lane
Error execute(Machine& m, const Instruction& ins);                          // machine lane

}  // namespace lab::v5
