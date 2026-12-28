#pragma once
// SHARC Lab contract v0.10 (G3i: shifter compute ops; D-030).
// Coordinator-owned. v0.1-v0.9 stay frozen as regression contracts.
//
// Numeric/state domain: include/lab/DOMAIN_V10.md (binding; builds on DOMAIN_V9 ... V3.1).
// Scope: every v0.9 form, plus the shifter (TR Table B-6, pp. B-63..B-85):
//   Type 2 compute (CU = 10), [IF c] and as the cop of Type 9/11, Ry form ("_r"):
//     lshift  Rn = LSHIFT Rx BY Ry          or_lshift  Rn = Rn OR LSHIFT Rx BY Ry
//     ashift  Rn = ASHIFT Rx BY Ry          or_ashift  Rn = Rn OR ASHIFT Rx BY Ry
//     rot     Rn = ROT Rx BY Ry
//     bclr / bset / btgl   Rn = BCLR|BSET|BTGL Rx BY Ry       btst   BTST Rx BY Ry
//     fdep    Rn = FDEP Rx BY Ry            fdep_se    Rn = FDEP Rx BY Ry (SE)
//     or_fdep Rn = Rn OR FDEP Rx BY Ry      or_fdep_se Rn = Rn OR FDEP Rx BY Ry (SE)
//     fext    Rn = FEXT Rx BY Ry            fext_se    Rn = FEXT Rx BY Ry (SE)
//   Type 6 without data access (immediate, "_i"), [IF c]: the same 15 ops BY <data8> or BY <bit6>:<len6>.
// Out of scope (`unsupported`): Type 6 with a data access, EXP, EXP (EX), LEFTZ, LEFTO, FPACK, FUNPACK,
// the SV / SZ / NOT SV / NOT SZ conditions. Shifter ops are never multifunction (TR p. B-94).
// v0.9 scope, unchanged (see contract_v9.hpp header).
// v0.7 scope, unchanged:
//   do_lce     LCNTR = <data16>, DO (PC, <reladdr24>) UNTIL LCE;   (Type 12, immediate count)
//   do_lce_r   LCNTR = Rk,       DO (PC, <reladdr24>) UNTIL LCE;   (Type 12, count from R0-R15)
// Out of scope (`unsupported`): Type 13 (DO UNTIL <condition>), LCNTR from other universal registers,
// and (`unsupported_state`, DOMAIN_V7) any branch op while a loop is active.
// v0.6 scope, unchanged:
//   call       [IF c] CALL <addr24> [(DB)]                      (Type 8 direct, B = 1, A = CI = 0)
//   call_pc    [IF c] CALL (PC, <reladdr24>) [(DB)]             (Type 8 PC-relative, B = 1, A = CI = 0)
//   rts        [IF c] RTS [(DB)] [, [ELSE] compute]             (Type 11 RTS, LR = 0)
//   jump_pc6   [IF c] JUMP (PC, <reladdr6>) [(DB)] [, [ELSE] compute]   (Type 9 PC-relative, B = 0, A = CI = 0)
//   call_pc6   [IF c] CALL (PC, <reladdr6>) [(DB)] [, [ELSE] compute]   (Type 9 PC-relative, B = 1, A = CI = 0)
// A compute without ELSE requires COND = TRUE; ELSE requires COND != TRUE (DOMAIN_V6).
// v0.5 scope, unchanged:
//   jump_pc       [IF c] JUMP (PC, <reladdr24>) [(DB)]   (Type 8 PC-relative, no LA, no CI)
// and, for multifunction, a multiplier and an ALU result may name the same register (the ALU
// write wins, UM p. 2-10). Two ALU results to one register stay `unsupported`.
// v0.4 scope, unchanged:
//   jump          [IF c] JUMP <addr24> [(DB)]       (Type 8 direct; v0.3 allowed only TRUE + DB)
//   mf_mul_add    [IF c] Fm = F3-0 * F7-4, Fa = F11-8 + F15-12          (multifunction, opcode 011000)
//   mf_mul_sub    [IF c] Fm = F3-0 * F7-4, Fa = F11-8 - F15-12          (multifunction, opcode 011001)
//   addsub_f32    [IF c] Fa = Fx + Fy, Fs = Fx - Fy                     (dual add/subtract, float)
//   mf_mul_addsub [IF c] Fm = F3-0 * F7-4, Fa = F11-8 + F15-12, Fs = F11-8 - F15-12
// Out of scope (`unsupported`): RTI, RTS (LR), (LA), (CI), indirect branches (Types 9/10 with Md, Ic),
// Type 10, conditional branch + parallel compute without ELSE,
// fixed-point multifunction, FLOAT/FIX/ABS/MIN/MAX/average multifunction, two ALU results to the same
// register, and everything v0.3 excluded.
// Conditions c: TRUE, EQ, NE, LT, GE, LE, GT (compute ops and jump). Fields are logical, never encodings.
#include <array>
#include <cstdint>
#include <map>
#include <optional>
#include <vector>

namespace lab::v10 {

inline constexpr int contract_minor = 10;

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
  btst_i, fdep_i, fdep_se_i, or_fdep_i, or_fdep_se_i, fext_i, fext_se_i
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

// ASTAT / STKY projection: lab::v3..v9::Status plus the shifter flags (DOMAIN_V10 text encoding).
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
  std::array<std::uint32_t, 16> r{};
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

// Semantics: DOMAIN_V10.md. Atomicity as v0.2: any error leaves the Machine bit-identical.
Error step(Machine& m);                                                     // machine lane
struct RunResult { Error error; std::uint64_t steps; std::uint32_t pc; };
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);  // machine lane
Error execute(Machine& m, const Instruction& ins);                          // machine lane

}  // namespace lab::v10
