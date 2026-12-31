#pragma once
// SPDX-License-Identifier: GPL-2.0-or-later
// SHARC Lab contract v0.17 (per-module RND32: MODE1 load and BIT SET/CLR MODE1; D-053).
// Coordinator-owned. v0.1-v0.16 stay frozen as regression contracts.
//
// Numeric/state domain: include/lab/DOMAIN_V17.md (binding; builds on DOMAIN_V16 ... V3.1).
// New forms (section 1):
//   mode1_load_abs   MODE1 = DM(<addr32>)        (Type 14, G = DM, read, UREG 0x7B); imm = address
//   bit_set_mode1    BIT SET MODE1 <data32>      (Type 18, BOP SET, SREG MODE1); imm = mask
//   bit_clr_mode1    BIT CLR MODE1 <data32>      (Type 18, BOP CLR, SREG MODE1); imm = mask
// Domain (sections 2-3): a MODE1 write may change only RND32 (bit 16); MODE1 effect latency 1 (UM Table 3-3,
// p. 3-9): the instruction directly after a MODE1 write must not depend on MODE1, otherwise unsupported_state.
// All three: cond = always, never a cop, never in a delay slot or as the last instruction of a DO loop.
#include "lab/contract_v16.hpp"

namespace lab::v17 {

inline constexpr int contract_minor = 17;
using lab::v13::mode1_v10;
using lab::v13::mode1_pulsar2;
using lab::v13::mode1_default;
using lab::v13::mode1_required_zero;
using lab::v13::mode1_rnd32;
using lab::v13::Dag;
using lab::v13::Error;
using lab::v13::Status;
using lab::v13::Region;
using lab::v16::Cond;

// v0.13 list, unchanged and in the same order, then the v0.17 ops.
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
  modify, do_until,              // v0.13
  mode1_load_abs, bit_set_mode1, bit_clr_mode1  // v0.17
};

// Field usage: as lab::v16, plus mode1_load_abs: imm (address); bit_set_mode1 / bit_clr_mode1: imm (mask).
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
Decoded decode(std::uint64_t word);  // decoder lane: lab::v16::decode plus the three v0.17 forms

using Loop = lab::v16::Loop;

struct Machine {
  std::array<std::uint32_t, 16> r{};
  std::array<std::uint8_t, 16> x{};
  std::uint32_t mode1 = mode1_default;
  bool mode1_settling = false;  // v0.17: the previous instruction wrote MODE1 (DOMAIN_V17 section 3)
  std::array<std::uint32_t, 8> i{};
  std::array<std::uint32_t, 8> l{};
  std::array<std::uint32_t, 8> m{};
  std::array<std::uint32_t, 8> b{};
  Status status{};
  Status unknown{};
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

// Semantics: DOMAIN_V17.md. Atomicity as v0.2: any error leaves the Machine bit-identical.
Error step(Machine& m);                                                     // machine lane
struct RunResult { Error error; std::uint64_t steps; std::uint32_t pc; };
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);  // machine lane
Error execute(Machine& m, const Instruction& ins);                          // machine lane

}  // namespace lab::v17
