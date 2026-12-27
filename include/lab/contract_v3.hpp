#pragma once
// SHARC Lab contract v0.3 (G3b: A8 kernel set, no-op module). Coordinator-owned.
// v0.1 (contract.hpp) and v0.2 (contract_v2.hpp) stay frozen as regression contracts.
//
// Numeric/state domain: include/lab/DOMAIN_V3.md (binding).
// Scope: exactly the ADSP-21065L forms used by the A8 kernels and by labnoop.dsp
// (integration/kernels/V3-KERNELS.md):
//   mul_f32      [IF c] Fn = Fx * Fy               (Type 2 compute, multiplier)
//   mul_ssfr     [IF c] Rn = Rx * Ry (SSFR)        (Type 2 compute, multiplier)
//   add_f32      [IF c] Fn = Fx + Fy               (Type 2 compute, ALU)
//   sub_f32      [IF c] Fn = Fx - Fy               (Type 2 compute, ALU)
//   pass_f32     [IF c] Fn = PASS Fx               (Type 2 compute, ALU)
//   comp_f32     [IF c] COMP(Fx, Fy)               (Type 2 compute, ALU)
//   add_i32      [IF c] Rn = Rx + Ry               (Type 2 compute, ALU fixed-point)
//   dm_load      Rn = DM(<data32>, Ia)             (Type 15, as v0.2)
//   dm_store     DM(<data32>, Ia) = Rn             (Type 15, as v0.2)
//   dm_load_abs  Rn = DM(<addr32>)                 (Type 14, G=DM, ureg R0-R15)
//   dm_store_abs DM(<addr32>) = Rn                 (Type 14, same restrictions)
//   load_imm     Rn = <data32>                     (Type 17, ureg R0-R15)
//   jump         JUMP <addr24> (DB)                (Type 8 direct, COND TRUE, no LA, no CI)
//   nop          NOP                               (Type 21)
// Conditions c (compute ops only): TRUE, EQ, NE, LT, GE, LE, GT. Everything else
// (other conditions, multifunction, other ops, other uregs) is `unsupported`.
// Fields are logical, never encodings.
#include <array>
#include <cstdint>
#include <map>
#include <optional>
#include <vector>

namespace lab::v3 {

inline constexpr int contract_minor = 3;
// v0.3.1 (D-021): DOMAIN_V3 float ties-to-even and +0 products. Interface unchanged.
inline constexpr int contract_patch = 1;

enum class Op {
  mul_f32, mul_ssfr, add_f32, sub_f32, pass_f32, comp_f32, add_i32,
  dm_load, dm_store, dm_load_abs, dm_store_abs, load_imm, jump, nop
};

enum class Cond { always, eq, ne, lt, ge, le, gt };  // `always` = TRUE

// Field usage (unused fields must be 0 / false / Cond::always in decoder output):
//   mul_f32, mul_ssfr, add_f32, sub_f32, add_i32: rn, rx, ry, cond
//   pass_f32: rn, rx, cond          comp_f32: rx, ry, cond
//   dm_load, dm_store: rn, ireg, imm            dm_load_abs, dm_store_abs: rn, imm (address)
//   load_imm: rn, imm (value)       jump: imm (< 2^24), delayed = true       nop: none
struct Instruction {
  Op op{};
  Cond cond = Cond::always;
  unsigned rn = 0;
  unsigned rx = 0, ry = 0;
  unsigned ireg = 0;
  std::uint32_t imm = 0;
  bool delayed = false;
  friend bool operator==(const Instruction&, const Instruction&) = default;
};

enum class Error {
  ok, bad_word, unsupported, bad_register, unsupported_number,
  bad_address, unsupported_state, step_limit, bad_sequence
};

struct Decoded { Error error; std::optional<Instruction> instruction; };
Decoded decode(std::uint64_t word);  // decoder lane

// ASTAT / STKY projection for the implemented ops (DOMAIN_V3.md).
struct Status {
  // ASTAT, ALU
  bool az = false, av = false, an = false, ac = false, as = false, ai = false, af = false;
  // ASTAT, multiplier
  bool mn = false, mv = false, mu = false, mi = false;
  // STKY (sticky, only ever set)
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
  std::array<std::uint32_t, 16> r{};  // 32-bit projection of R0-R15 (extension modelled as zero)
  std::array<std::uint32_t, 8> i{};   // DAG1 I0-I7
  std::array<std::uint32_t, 8> l{};   // DAG1 L0-L7
  Status status{};
  std::uint32_t pc = 0;
  unsigned pending_slots = 0;
  std::uint32_t pending_target = 0;
  std::map<std::uint32_t, std::uint64_t> pm;
  std::map<std::uint32_t, std::uint32_t> dm;
  std::vector<Region> regions;
  friend bool operator==(const Machine&, const Machine&) = default;
};

// Same semantics and atomicity rules as v0.2 (DOMAIN_V3.md "Memory and flow").
Error step(Machine& m);                                                     // machine lane
struct RunResult { Error error; std::uint64_t steps; std::uint32_t pc; };
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);  // machine lane
Error execute(Machine& m, const Instruction& ins);                          // machine lane

}  // namespace lab::v3
