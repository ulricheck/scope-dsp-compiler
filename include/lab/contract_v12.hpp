#pragma once
// SPDX-License-Identifier: GPL-2.0-or-later
// SHARC Lab contract v0.12 (T3-observed values; unknown flags; D-039).
// Coordinator-owned. v0.1-v0.11 stay frozen as regression contracts.
//
// Numeric/state domain: include/lab/DOMAIN_V12.md (binding; builds on DOMAIN_V11 ... V3.1).
// Forms, encodings, Op numbering, Instruction, Error and decode() are those of v0.11 (re-exported below).
// Changes:
//   - lifted domains L1-L10 (DOMAIN_V12 section 2): register-count shifts/bit ops/field ops for every Ry,
//     FIX/TRUNC to +-2^31, TRUNC of -1 < v < 0, exact zero sums (+0) and -0 products under RND32 = 0,
//     discarded overflowing products, Type 3 M = L, Type 4 circular postmodify.
//   - Machine::unknown: flags whose value is not known (DOMAIN_V12 section 1). status.f is false wherever
//     unknown.f is true. A condition whose outcome depends on an unknown flag is unsupported_state.
#include "lab/contract_v11.hpp"

namespace lab::v12 {

inline constexpr int contract_minor = 12;
using lab::v11::mode1_v10;
using lab::v11::mode1_pulsar2;
using lab::v11::mode1_default;
using lab::v11::mode1_required_zero;
using lab::v11::mode1_rnd32;

using lab::v11::Op;
using lab::v11::Dag;
using lab::v11::Cond;
using lab::v11::Instruction;
using lab::v11::Error;
using lab::v11::Decoded;
using lab::v11::decode;  // unchanged (decoder lane, v0.11)
using lab::v11::Status;
using lab::v11::Region;
using lab::v11::Loop;

struct Machine {
  std::array<std::uint32_t, 16> r{};
  std::array<std::uint8_t, 16> x{};
  std::uint32_t mode1 = mode1_default;
  std::array<std::uint32_t, 8> i{};
  std::array<std::uint32_t, 8> l{};
  std::array<std::uint32_t, 8> m{};
  std::array<std::uint32_t, 8> b{};
  Status status{};
  Status unknown{};  // v0.12: true = the flag's value is not known (DOMAIN_V12 section 1)
  std::uint32_t pc = 0;
  unsigned pending_slots = 0;
  std::uint32_t pending_target = 0;
  std::map<std::uint32_t, std::uint64_t> pm;
  std::map<std::uint32_t, std::uint32_t> dm;
  std::vector<Region> regions;
  std::vector<std::uint32_t> pc_stack;
  std::vector<Loop> loop_stack;
  friend bool operator==(const Machine&, const Machine&) = default;
};

// Semantics: DOMAIN_V12.md. Atomicity as v0.2: any error leaves the Machine bit-identical.
Error step(Machine& m);                                                     // machine lane
struct RunResult { Error error; std::uint64_t steps; std::uint32_t pc; };
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);  // machine lane
Error execute(Machine& m, const Instruction& ins);                          // machine lane

}  // namespace lab::v12
