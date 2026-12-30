#pragma once
// SPDX-License-Identifier: GPL-2.0-or-later
// SHARC Lab contract v0.15 (T3 round 5 run: the written overflowing product; D-046).
// Coordinator-owned. v0.1-v0.14 stay frozen as regression contracts.
//
// Numeric/state domain: include/lab/DOMAIN_V15.md (binding; builds on DOMAIN_V14 ... V3.1).
// Change (DOMAIN_V15 section 1):
//   H1  a written overflowing product (mul_f32, the multiplier part of mf_mul_*), RND32 = 0: the result is +-Inf
//       (x = 0), mn = sign, mv = 1, mu = mi = 0, mvs = 1, mos/mus/mis unchanged (v0.14: unsupported_number)
// Every type is lab::v13's; decode is lab::v13::decode. Only the semantics (step/run/execute) are new.
#include "lab/contract_v13.hpp"

namespace lab::v15 {

inline constexpr int contract_minor = 15;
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

// Semantics: DOMAIN_V15.md. Atomicity as v0.2: any error leaves the Machine bit-identical.
Error step(Machine& m);                                                     // machine lane
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);  // machine lane
Error execute(Machine& m, const Instruction& ins);                          // machine lane

}  // namespace lab::v15
