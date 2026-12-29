#pragma once
// SPDX-License-Identifier: GPL-2.0-or-later
// SHARC Lab contract v0.13 (T3 round 3: flag rules and four forms; D-042).
// Coordinator-owned. v0.1-v0.12 stay frozen as regression contracts.
//
// Numeric/state domain: include/lab/DOMAIN_V13.md (binding; builds on DOMAIN_V12 ... V3.1).
// Changes:
//   - Part A (flags, DOMAIN_V13 section 1): MM-002 (ashift sv only on overflow), and rules F1-F11 for flags
//     v0.12 left unknown. or_ashift_r sv for n > 0 becomes unknown.
//   - Part B (forms, DOMAIN_V13 section 2; encodings: include/lab/PROBE-EXT.md P2-P5):
//       jump_pc6 IF cond with a parallel compute and no ELSE (B1, HV-par)
//       modify       MODIFY (Ia, Mb)                (Type 7, B2, HV-modwrap): ireg, mreg
//       dm_load_post / dm_store_post with cond      (Type 3, B3, HV-condmove)
//       do_until     DO <label> UNTIL cond           (Type 13, B4, HV-dot): imm = raw RELADDR, cond
//   - Loop: term (Cond::always = counter loop) and ending (the e-2 test outcome of the current pass).
// P1 (stores of ASTAT, STKY, CURLCNTR, LCNTR) stays probe-only (lab-asm --probe-ext).
#include "lab/contract_v12.hpp"

namespace lab::v13 {

inline constexpr int contract_minor = 13;
using lab::v11::mode1_v10;
using lab::v11::mode1_pulsar2;
using lab::v11::mode1_default;
using lab::v11::mode1_required_zero;
using lab::v11::mode1_rnd32;

// v0.11 list, unchanged and in the same order, then the v0.13 ops.
enum class Op {
  mul_f32, mul_ssfr, add_f32, sub_f32, pass_f32, comp_f32, add_i32,
  dm_load, dm_store, dm_load_abs, dm_store_abs, load_imm, jump, nop,
  mf_mul_add, mf_mul_sub, addsub_f32, mf_mul_addsub, jump_pc,
  call, call_pc, rts, jump_pc6, call_pc6,
  do_lce, do_lce_r,
  sub_i32, add_ci_i32, sub_ci_i32, pass_i32, comp_i32,
  and_i32, or_i32, xor_i32, not_i32, min_i32, max_i32, clip_i32,
  abs_f32, neg_f32, min_f32, max_f32,
  fix_f32, trunc_f32, fix_by_f32, trunc_by_f32, float_i32, float_by_i32,
  dm_load_post, dm_store_post, dm_load_pre, dm_store_pre,
  dm_load_post6, dm_store_post6, dm_load_pre6, dm_store_pre6,
  dag_load_imm, dag_load_abs, dag_store_abs,
  lshift_r, ashift_r, rot_r, or_lshift_r, or_ashift_r, bclr_r, bset_r, btgl_r,
  btst_r, fdep_r, fdep_se_r, or_fdep_r, or_fdep_se_r, fext_r, fext_se_r,
  lshift_i, ashift_i, rot_i, or_lshift_i, or_ashift_i, bclr_i, bset_i, btgl_i,
  btst_i, fdep_i, fdep_se_i, or_fdep_i, or_fdep_se_i, fext_i, fext_se_i,
  mode1_store_abs, mode1_store,  // v0.11
  modify, do_until               // v0.13
};

using lab::v11::Dag;
using lab::v11::Cond;
using lab::v11::Error;
using lab::v11::Status;
using lab::v11::Region;

// Field usage: as lab::v11 (contract_v11.hpp), plus
//   modify: ireg (Ia, 0-7), mreg (Mb, 0-7); cond = always; every other field default. Never a cop.
//   do_until: imm = raw 24-bit RELADDR, cond = the termination condition (eq, ne, lt, ge, le, gt). Never a cop.
//   jump_pc6 may have cond != always with cop != nop and else_compute = false (B1).
//   dm_load_post, dm_store_post may have cond != always (B3).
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
Decoded decode(std::uint64_t word);  // decoder lane

// One active loop (DOMAIN_V7 section 3, DOMAIN_V13 B4).
struct Loop {
  std::uint32_t end = 0;
  std::uint32_t remaining = 0;   // counter loops; 0 for a condition loop
  Cond term = Cond::always;      // v0.13: always = counter loop, else the DO UNTIL condition
  bool ending = false;           // v0.13: the termination test at e-2 of the current pass was true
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

// Semantics: DOMAIN_V13.md. Atomicity as v0.2: any error leaves the Machine bit-identical.
Error step(Machine& m);                                                     // machine lane
struct RunResult { Error error; std::uint64_t steps; std::uint32_t pc; };
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);  // machine lane
Error execute(Machine& m, const Instruction& ins);                          // machine lane

}  // namespace lab::v13
