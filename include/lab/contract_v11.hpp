#pragma once
// SHARC Lab contract v0.11 (MODE1 and the 40-bit register file; D-033).
// Coordinator-owned. v0.1-v0.10 stay frozen as regression contracts.
//
// Numeric/state domain: include/lab/DOMAIN_V11.md (binding; builds on DOMAIN_V10 ... V3.1).
// Scope: every v0.10 form (see contract_v10.hpp header), plus
//   mode1_store_abs   DM(<addr32>) = MODE1           (Type 14, G = DM, write, UREG 0x7B); imm = address
//   mode1_store       DM(<data32>, Ia) = MODE1       (Type 15, G = DM, write, UREG 0x7B); ireg, imm = data32
// New state:
//   Machine::mode1  MODE1 word. Default mode1_pulsar2 = 0x000014FC, the word the Pulsar II OS runs sync
//                   modules with (D-034, OBS studio T2b). mode1_v10 = 0x00010000 gives the v0.10 behaviour.
//                   Bits 0, 1, 13, 15
//                   (BR8, BR0, ALUSAT, TRUNC) must be 0, otherwise step/execute return unsupported_state.
//                   RND32 (bit 16) selects the float precision; all other bits are carried.
//   Machine::x      the 8 extension bits (39:8 is r[k], 7:0 is x[k]) of each data register.
// Out of scope (`unsupported`): loads into MODE1, MODE1 with PM or in Types 3/5/17, every other system
// register in a Type 14/15 transfer.
#include <array>
#include <cstdint>
#include <map>
#include <optional>
#include <vector>

namespace lab::v11 {

inline constexpr int contract_minor = 11;
inline constexpr std::uint32_t mode1_v10 = 0x00010000;       // RND32 = 1: a v0.10 run is a v0.11 run with this
inline constexpr std::uint32_t mode1_pulsar2 = 0x000014FC;   // OBS 2026-12-28 (T2b mode1 step), RND32 = 0
inline constexpr std::uint32_t mode1_default = mode1_pulsar2; // D-034 (was mode1_v10 under D-033)
inline constexpr std::uint32_t mode1_required_zero = 0x0000A003;  // BR8, BR0, ALUSAT, TRUNC
inline constexpr std::uint32_t mode1_rnd32 = 0x00010000;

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
  mode1_store_abs, mode1_store   // v0.11
};

// DAG1 register class of the dag_* ops (index in Instruction::ireg).
enum class Dag { none, i, m, l, b };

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
//   call: imm (< 2^24), delayed, cond          call_pc: imm = raw 24-bit RELADDR, delayed, cond
//   rts: cond, delayed, cop, else_compute, and the compute fields of cop
//   jump_pc6, call_pc6: imm = raw 6-bit RELADDR (< 64, two's complement), cond, delayed, cop,
//                       else_compute, and the compute fields of cop
//   cop (branch-with-compute ops only): Op::nop (no compute) or one of mul_f32, mul_ssfr, add_f32,
//   sub_f32, pass_f32, comp_f32, add_i32, mf_mul_add, mf_mul_sub, addsub_f32, mf_mul_addsub, using
//   rn, rx, ry, ra, rs, rxa, rya exactly as that op does standalone. For every other op cop = nop and
//   else_compute = false.
//   do_lce: imm = raw 24-bit RELADDR (end address - DO address, two's complement), count = DATA (< 2^16)
//   do_lce_r: imm = raw 24-bit RELADDR, rx = the R register (0-15) holding the count
//   v0.8 two-operand ops (sub_i32, add_ci_i32, sub_ci_i32, and/or/xor_i32, min/max/clip_i32, min/max_f32):
//     rn, rx, ry, cond.  comp_i32: rx, ry, cond.
//   v0.8 one-operand ops (pass_i32, not_i32, abs_f32, neg_f32, fix_f32, trunc_f32, float_i32): rn, rx, cond.
//   fix_by_f32, trunc_by_f32, float_by_i32: rn, rx, ry (ry = the scale register), cond.
//   cop may also be any v0.8 op, with the same fields.
//   v0.9 Type 3 (dm_*_post, dm_*_pre): rn (R0-R15 data), ireg (Ia, 0-7), mreg (Mb, 0-7).
//   v0.9 Type 4 (dm_*_post6, dm_*_pre6): rn, ireg, imm = raw 6-bit DATA field (< 64, two's complement).
//   dag_load_imm: dag, ireg (index 0-7), imm (value).  dag_load_abs, dag_store_abs: dag, ireg, imm (address).
//   v0.9 ops are never a cop, have cond = always, and leave every other field at its default.
//   v0.10 *_r ops: rn, rx, ry, cond (btst_r: rx, ry, cond; rn = 0). They may be a cop of rts/jump_pc6/call_pc6.
//   v0.10 *_i ops (Type 6): rn, rx, cond, imm = the raw 12-bit {DATAEX, DATA} field (< 4096): data8 = imm[7:0],
//   bit6 = imm[5:0], len6 = imm[11:6] (btst_i: rn = 0). *_i ops are never a cop.
//   v0.11 mode1_store_abs: imm (address).  mode1_store: ireg (Ia, 0-7), imm (data32). Never a cop; cond = always.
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
  Op cop = Op::nop;
  bool else_compute = false;
  std::uint32_t count = 0;
  unsigned mreg = 0;     // v0.9 Type 3: M register 0-7
  Dag dag = Dag::none;  // v0.9 dag_*: register class
  friend bool operator==(const Instruction&, const Instruction&) = default;
};

enum class Error {
  ok, bad_word, unsupported, bad_register, unsupported_number,
  bad_address, unsupported_state, step_limit, bad_sequence
};

struct Decoded { Error error; std::optional<Instruction> instruction; };
Decoded decode(std::uint64_t word);  // decoder lane

// ASTAT / STKY projection: as lab::v10::Status.
struct Status {
  bool az = false, av = false, an = false, ac = false, as = false, ai = false, af = false;
  bool mn = false, mv = false, mu = false, mi = false;
  bool aus = false, avs = false, aos = false, ais = false;
  bool mos = false, mvs = false, mus = false, mis = false;
  bool sv = false, sz = false, ss = false;  // v0.10 shifter flags (ASTAT bits 11, 12, 13)
  friend bool operator==(const Status&, const Status&) = default;
};

struct Region {
  std::uint32_t first, last;
  bool readable, writable;
  friend bool operator==(const Region&, const Region&) = default;
};

// One active loop: end address and the passes still to run, including the current one (DOMAIN_V7).
struct Loop {
  std::uint32_t end = 0;
  std::uint32_t remaining = 0;
  friend bool operator==(const Loop&, const Loop&) = default;
};

struct Machine {
  std::array<std::uint32_t, 16> r{};  // bits 39:8 of R0-R15
  std::array<std::uint8_t, 16> x{};   // v0.11: bits 7:0 of R0-R15 (DOMAIN_V11 section 3)
  std::uint32_t mode1 = mode1_default; // v0.11: MODE1 (DOMAIN_V11 section 2)
  std::array<std::uint32_t, 8> i{};
  std::array<std::uint32_t, 8> l{};
  std::array<std::uint32_t, 8> m{};  // v0.9: M0-M7 (32-bit, two's complement modify)
  std::array<std::uint32_t, 8> b{};  // v0.9: B0-B7
  Status status{};
  std::uint32_t pc = 0;
  unsigned pending_slots = 0;
  std::uint32_t pending_target = 0;
  std::map<std::uint32_t, std::uint64_t> pm;
  std::map<std::uint32_t, std::uint32_t> dm;
  std::vector<Region> regions;
  std::vector<std::uint32_t> pc_stack;  // PC stack, back() = top; at most 28 entries in domain (DOMAIN_V6)
  std::vector<Loop> loop_stack;         // back() = innermost; at most 6 entries; its top-of-loop address is on pc_stack
  friend bool operator==(const Machine&, const Machine&) = default;
};

// Semantics: DOMAIN_V11.md. Atomicity as v0.2: any error leaves the Machine bit-identical.
Error step(Machine& m);                                                     // machine lane
struct RunResult { Error error; std::uint64_t steps; std::uint32_t pc; };
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);  // machine lane
Error execute(Machine& m, const Instruction& ins);                          // machine lane

}  // namespace lab::v11
