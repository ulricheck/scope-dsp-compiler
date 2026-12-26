#pragma once
// SHARC Lab contract v0.2 (G3, original gain kernel). Coordinator-owned.
// v0.1 (contract.hpp) stays frozen as the G2 regression contract.
//
// Numeric/state domain: include/lab/DOMAIN_V2.md (binding).
// Scope: exactly the ADSP-21065L forms needed by the original sync gain kernel
// (integration/kernels/GAIN.md):
//   mul_f32   Fn = Fx * Fy                       (Type 2 compute, COND TRUE)
//   mul_ssfr  Rn = Rx * Ry (SSFR)                (Type 2 compute, COND TRUE)
//   dm_load   Rn = DM(<data32>, Ia)              (Type 15, G=DM, ureg R0-R15, Ia in I0-I7)
//   dm_store  DM(<data32>, Ia) = Rn              (Type 15, same restrictions)
//   jump      JUMP <addr24> (DB)                 (Type 8 direct, COND TRUE, no LA, no CI)
// Everything else is `unsupported`. Fields are logical, never encodings.
#include <array>
#include <cstdint>
#include <map>
#include <optional>
#include <vector>

namespace lab::v2 {

inline constexpr int contract_minor = 2;

enum class Op { mul_f32, mul_ssfr, dm_load, dm_store, jump };

struct Instruction {
  Op op{};
  unsigned rn = 0;           // mul_*: destination; dm_load: destination; dm_store: source
  unsigned rx = 0, ry = 0;   // mul_*: sources (0-15)
  unsigned ireg = 0;         // dm_*: DAG1 I-register index 0-7
  std::uint32_t imm = 0;     // dm_*: data32 modifier; jump: 24-bit absolute target (< 2^24)
  bool delayed = false;      // jump: must be true (DB); other ops: false
  friend bool operator==(const Instruction&, const Instruction&) = default;
};

enum class Error {
  ok,
  bad_word,            // bits >= 48 set
  unsupported,         // form/op outside the contract
  bad_register,        // index out of range in a logical instruction
  unsupported_number,  // operand/result outside the lab numeric domain of that op
  bad_address,         // DM access outside the declared regions, or PM fetch of an absent word
  unsupported_state,   // execution would depend on state the lab does not model (see below)
  step_limit,          // run() exceeded its step bound
  bad_sequence         // e.g. a jump inside a delay slot
};

struct Decoded { Error error; std::optional<Instruction> instruction; };
Decoded decode(std::uint64_t word);  // decoder lane

// Multiplier status as defined by TR Appendix B for the implemented ops.
struct MulStatus {
  bool mn = false, mv = false, mu = false, mi = false;  // ASTAT (overwritten by each multiply)
  bool mos = false, mvs = false, mus = false, mis = false;  // STKY (sticky, only ever set)
  friend bool operator==(const MulStatus&, const MulStatus&) = default;
};

// Data memory: sparse, 32-bit words, explicit regions. Reads outside readable
// regions or of never-written addresses inside them that have no initial value
// are bad_address; writes outside writable regions are bad_address.
struct Region {
  std::uint32_t first, last;
  bool readable, writable;
  friend bool operator==(const Region&, const Region&) = default;
};

struct Machine {
  // Register file projection: 32-bit field of R0-R15 (fixed-point bits 39:8,
  // or binary32 for float). The 8-bit extension field is modelled as zero; an
  // op that would make it non-zero must return unsupported_state.
  std::array<std::uint32_t, 16> r{};
  std::array<std::uint32_t, 8> i{};  // DAG1 I0-I7
  std::array<std::uint32_t, 8> l{};  // DAG1 L0-L7; any dm access via Ia with L != 0 -> unsupported_state
  MulStatus status{};
  std::uint32_t pc = 0;              // 24-bit program address
  // Delayed-branch bookkeeping: after a JUMP (DB) at pc p, the instructions at
  // p+1 and p+2 execute, then pc = target. pending_slots counts slots left.
  unsigned pending_slots = 0;
  std::uint32_t pending_target = 0;
  std::map<std::uint32_t, std::uint64_t> pm;   // program words (48-bit)
  std::map<std::uint32_t, std::uint32_t> dm;   // data words
  std::vector<Region> regions;
  friend bool operator==(const Machine&, const Machine&) = default;
};

// One instruction at m.pc (fetch from pm, decode via lab::v2::decode, execute).
// On any error the Machine is left exactly as before the call.
Error step(Machine& m);                         // machine lane

struct RunResult { Error error; std::uint64_t steps; std::uint32_t pc; };
// Steps until m.pc == stop_pc with no pending delay slots (returns ok), an
// error (machine state is that before the failing step), or max_steps.
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);  // machine lane

// Execute one already-decoded instruction without fetching and without
// advancing pc or consuming delay slots. For `jump` it only arms the delayed
// branch (pending_slots = 2, pending_target = imm); arming while
// pending_slots != 0 is bad_sequence. step() = fetch + decode + execute +
// pc/delay-slot bookkeeping. Same atomicity rule as step().
Error execute(Machine& m, const Instruction& ins);  // machine lane

}  // namespace lab::v2
