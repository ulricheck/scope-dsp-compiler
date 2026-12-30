#pragma once
// SPDX-License-Identifier: GPL-2.0-or-later
// SHARC Lab contract v0.16 (T3 round 6 run: SSFR ties and near-zero products, the SZ conditions; D-051).
// Coordinator-owned. v0.1-v0.15 stay frozen as regression contracts.
//
// Numeric/state domain: include/lab/DOMAIN_V16.md (binding; builds on DOMAIN_V15 ... V3.1).
// Changes:
//   S1  mul_ssfr: DOMAIN_V2 exclusions (b) (the tie) and (c) (T in {0,-1}, F != 0) lifted; ties round to even;
//       mn = R < 0, mv = mu = mi = 0, sticky unchanged (section 1). (a) stays unsupported_number.
//   C1  Cond::sz (COND 8) and Cond::not_sz (COND 24) wherever eq..gt are accepted, except the DO UNTIL
//       termination (section 2). Reading an unknown sz is unsupported_state.
//   F1  sz is known only after btst_r / btst_i; every other op that writes sz leaves it unknown (section 3).
#include "lab/contract_v13.hpp"

namespace lab::v16 {

inline constexpr int contract_minor = 16;
using lab::v13::mode1_default;
using lab::v13::Op;
using lab::v13::Dag;
using lab::v13::Error;
using lab::v13::Status;
using lab::v13::Region;

enum class Cond { always, eq, ne, lt, ge, le, gt, sz, not_sz };  // `always` = TRUE; sz = COND 8, not_sz = 24

// Field usage: as lab::v13 (contract_v13.hpp). cond may be sz / not_sz wherever v0.15 allows eq..gt;
// do_until's cond stays in {eq, ne, lt, ge, le, gt}.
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
  Op cop = Op::nop;
  bool else_compute = false;
  std::uint32_t count = 0;
  unsigned mreg = 0;
  Dag dag = Dag::none;
  friend bool operator==(const Instruction&, const Instruction&) = default;
};

struct Decoded { Error error; std::optional<Instruction> instruction; };
Decoded decode(std::uint64_t word);  // decoder lane: lab::v13::decode plus COND 8 / 24

struct Loop {
  std::uint32_t end = 0;
  std::uint32_t remaining = 0;
  Cond term = Cond::always;  // always = counter loop; never sz / not_sz
  bool ending = false;
  friend bool operator==(const Loop&, const Loop&) = default;
};

struct Machine {
  std::array<std::uint32_t, 16> r{};
  std::array<std::uint8_t, 16> x{};
  std::uint32_t mode1 = mode1_default;
  std::array<std::uint32_t, 8> i{};
  std::array<std::uint32_t, 8> l{};
  std::array<std::uint32_t, 8> m{};
  std::array<std::uint32_t, 8> b{};
  Status status{};
  Status unknown{};  // DOMAIN_V12 section 1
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

// Semantics: DOMAIN_V16.md. Atomicity as v0.2: any error leaves the Machine bit-identical.
Error step(Machine& m);                                                     // machine lane
struct RunResult { Error error; std::uint64_t steps; std::uint32_t pc; };
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);  // machine lane
Error execute(Machine& m, const Instruction& ins);                          // machine lane

}  // namespace lab::v16
