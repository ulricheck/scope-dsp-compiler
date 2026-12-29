#pragma once
// SPDX-License-Identifier: GPL-2.0-or-later
// SHARC Lab contract v0.14 (T3 round 4 draft run: flag rules; D-044).
// Coordinator-owned. v0.1-v0.13 stay frozen as regression contracts.
//
// Numeric/state domain: include/lab/DOMAIN_V14.md (binding; builds on DOMAIN_V13 ... V3.1).
// Changes (flags only, DOMAIN_V14 section 1):
//   G1  or_ashift_r sv as F1 for every n (v0.13: unknown for n > 0 and n <= -32)
//   G2  ashift_i, or_ashift_i sv as F1 (v0.13: unknown for n > 0)
//   G3  a discarded overflowing product, either sign: mn = sign, mv = 1, mu = mi = 0, mvs = 1, mus/mis unchanged
//       (amended 2026-12-29 after the T3 round 4 run: mvs attributed)
// Every type is lab::v13's; decode is lab::v13::decode. Only the semantics (step/run/execute) are new.
#include "lab/contract_v13.hpp"

namespace lab::v14 {

inline constexpr int contract_minor = 14;
using lab::v13::mode1_default;
using lab::v13::Op;
using lab::v13::Dag;
using lab::v13::Cond;
using lab::v13::Error;
using lab::v13::Status;
using lab::v13::Region;
using lab::v13::Instruction;
using lab::v13::Decoded;
using lab::v13::decode;
using lab::v13::Loop;
using lab::v13::Machine;
using lab::v13::RunResult;

// Semantics: DOMAIN_V14.md. Atomicity as v0.2: any error leaves the Machine bit-identical.
Error step(Machine& m);                                                     // machine lane
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);  // machine lane
Error execute(Machine& m, const Instruction& ins);                          // machine lane

}  // namespace lab::v14
