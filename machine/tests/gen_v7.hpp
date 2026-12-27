// Seeded random machines and instructions for the machine.v7.* tests.
#pragma once
#include "check_v7.hpp"

#include <random>
#include <vector>

namespace gen7 {

using namespace mt7;

inline std::mt19937_64 rng;
inline std::uint32_t u32() { return static_cast<std::uint32_t>(rng()); }
inline unsigned pick(unsigned n) { return static_cast<unsigned>(rng() % n); }

inline std::uint32_t value() {
  switch (pick(10)) {
    case 0: return 0u;
    case 1: return 0x80000000u;
    case 2: return (u32() & 0x80ffffffu) | ((120u + pick(16)) << 23);  // near 1
    case 3: return (u32() & 0x80f00000u) | ((120u + pick(16)) << 23);  // short significands
    case 4: return (u32() & 0x80000000u) | ((126u + pick(3)) << 23);   // powers of two (ties)
    case 5: return 0x3f800000u ^ (pick(2) << 31);
    case 6: return (u32() & 0x807fffffu) | ((1u + pick(4)) << 23);     // near tiny
    case 7: return (u32() & 0x807fffffu) | ((250u + pick(5)) << 23);   // near overflow
    default: return u32();
  }
}

// Raw RELADDR fields: small offsets, large offsets, the extremes, random.
inline std::uint32_t rel_imm() {
  switch (pick(6)) {
    case 0: return rel24(static_cast<std::int64_t>(pick(9)) - 4);
    case 1: return rel24(static_cast<std::int64_t>(pick(0x2000)) - 0x1000);
    case 2: return 0x7fffffu - pick(4);
    case 3: return 0x800000u + pick(4);
    default: return u32() & 0xffffffu;
  }
}

// lim-bounded index, occasionally out of range when `wild`.
inline unsigned idx(unsigned lo, unsigned n, bool wild) {
  if (wild && pick(12) == 0) return pick(2) ? lo + n + pick(4) : 16u + pick(200);
  return lo + pick(n);
}

inline bool is_compute_op(Op o) {
  const unsigned k = static_cast<unsigned>(o);
  return k <= 6u || (k >= 14u && k < 18u);
}
inline bool is_mf(Op o) { return o == Op::mf_mul_add || o == Op::mf_mul_sub || o == Op::mf_mul_addsub; }
inline bool is_branch_op(Op o) {
  return o == Op::jump || o == Op::jump_pc || o == Op::call || o == Op::call_pc || o == Op::rts ||
         o == Op::jump_pc6 || o == Op::call_pc6;
}
inline bool is_t9(Op o) { return o == Op::rts || o == Op::jump_pc6 || o == Op::call_pc6; }
inline Op compute_op() {
  static const Op c[11] = {Op::mul_f32, Op::mul_ssfr, Op::add_f32, Op::sub_f32, Op::pass_f32,
                           Op::comp_f32, Op::add_i32, Op::mf_mul_add, Op::mf_mul_sub,
                           Op::addsub_f32, Op::mf_mul_addsub};
  return c[pick(11)];
}

// Register fields for a compute op `fo` (standalone or as cop): banks for
// multifunction, destinations mostly distinct, sometimes overlapping.
inline void reg_fields(Instruction& i, Op fo, bool wild) {
  const bool mfb = is_mf(fo);
  i.rn = idx(0, 16, wild);
  i.rx = mfb && pick(8) != 0 ? idx(0, 4, wild) : idx(0, 16, wild);
  i.ry = mfb && pick(8) != 0 ? idx(4, 4, wild) : idx(0, 16, wild);
  i.ra = idx(0, 16, wild);
  i.rs = idx(0, 16, wild);
  i.rxa = mfb && pick(8) != 0 ? idx(8, 4, wild) : idx(0, 16, wild);
  i.rya = mfb && pick(8) != 0 ? idx(12, 4, wild) : idx(0, 16, wild);
  switch (pick(8)) {
    case 0: case 1: case 2: case 3:
      while (i.ra == i.rn) i.ra = pick(16);
      while (i.rs == i.rn || i.rs == i.ra) i.rs = pick(16);
      break;
    case 4: i.ra = i.rn; while (i.rs == i.ra) i.rs = pick(16); break;
    case 5: i.rs = i.rn; while (i.ra == i.rs) i.ra = pick(16); break;
    default: break;  // random, ra == rs possible
  }
}

inline bool is_do_op(Op o) { return o == Op::do_lce || o == Op::do_lce_r; }

// DO end offsets: 1-3 instruction bodies, short and long, 0 and negative,
// and the raw-field extremes.
inline std::uint32_t do_rel() {
  switch (pick(8)) {
    case 0: case 1: case 2: return 1u + pick(3);
    case 3: return 1u + pick(40);
    case 4: return rel24(-static_cast<std::int64_t>(pick(4)));  // e <= P
    case 5: return 0x7fffffu - pick(3);
    case 6: return 0x800000u + pick(3);
    default: return u32() & 0xffffffu;
  }
}
inline std::uint32_t do_count() {
  switch (pick(8)) {
    case 0: return 0u;
    case 1: return 0xffffu - pick(2);
    case 2: return 1u;
    case 3: case 4: return 2u + pick(3);
    default: return u32() & 0xffffu;
  }
}
// A DO instruction; wild may break the field rules (cond, delayed, cop, imm,
// count, rx).
inline Instruction do_instruction(bool wild) {
  Instruction i;
  i.op = pick(2) ? Op::do_lce : Op::do_lce_r;
  i.imm = do_rel();
  if (i.op == Op::do_lce) i.count = do_count();
  else i.rx = pick(16);
  if (wild) {
    switch (pick(16)) {
      case 0: i.imm = (1u << 24) + pick(9); break;
      case 1: i.count = 0x10000u + pick(9); break;
      case 2: if (i.op == Op::do_lce_r) i.rx = 16u + pick(40); else i.rx = 1u + pick(15); break;
      case 8: if (i.op == Op::do_lce_r) i.count = 1u + pick(0xffff); else i.rx = pick(40); break;
      case 3: i.cond = static_cast<Cond>(1 + pick(6)); break;
      case 4: i.delayed = true; break;
      case 5: i.cop = compute_op(); break;
      case 6: i.else_compute = true; break;
      case 7: i.ry = pick(300); i.rn = pick(300); break;  // unused fields
      default: break;
    }
  }
  return i;
}

// wild = true lets fields go out of range / ops, conds and cop go unknown or
// violate the step 0 field rules.
inline Instruction instruction(bool wild) {
  Instruction i;
  if (wild && pick(30) == 0) i.op = static_cast<Op>(26 + pick(20));
  else if (pick(4) == 0) return do_instruction(wild);
  else if (pick(2) == 0) i.op = static_cast<Op>(19 + pick(5));   // weight the v0.6 forms
  else if (pick(4) == 0) i.op = pick(2) ? Op::jump : Op::jump_pc;
  else if (pick(3) == 0) i.op = static_cast<Op>(14 + pick(4));   // multifunction
  else i.op = static_cast<Op>(pick(24));
  const bool condable = is_compute_op(i.op) || is_branch_op(i.op);
  i.cond = condable || (wild && pick(10) == 0) ? static_cast<Cond>(pick(7)) : Cond::always;
  if (condable && pick(3) == 0) i.cond = Cond::always;
  if (wild && pick(40) == 0) i.cond = static_cast<Cond>(7 + pick(4));
  Op fo = i.op;
  if (is_t9(i.op)) {
    if (pick(3) != 0) {
      i.cop = wild && pick(15) == 0 ? static_cast<Op>(pick(30)) : compute_op();
      if (pick(2) == 0) {  // ELSE form: needs a condition
        i.else_compute = true;
        if (i.cond == Cond::always) i.cond = static_cast<Cond>(1 + pick(6));
      } else {             // parallel form: needs TRUE
        i.cond = Cond::always;
      }
      if (wild && pick(6) == 0) i.cond = static_cast<Cond>(pick(7));  // may break the rules
    }
    if (wild && pick(20) == 0) i.else_compute = !i.else_compute;
    fo = i.cop;
  } else if (wild && pick(40) == 0) {
    i.cop = pick(2) ? compute_op() : Op::nop;
    i.else_compute = pick(2) == 0;
  }
  reg_fields(i, fo, wild);
  i.ireg = wild && pick(10) == 0 ? 8u + pick(4) : pick(8);
  const bool big = wild && pick(10) == 0;
  switch (i.op) {
    case Op::jump: case Op::call: i.imm = big ? (1u << 24) + pick(9) : u32() & 0xffffffu; break;
    case Op::jump_pc: case Op::call_pc: i.imm = big ? (1u << 24) + pick(9) : rel_imm(); break;
    case Op::jump_pc6: case Op::call_pc6: i.imm = big ? 64u + pick(64) : pick(64); break;
    case Op::rts: i.imm = big ? 1u + pick(0x40) : 0u; break;
    case Op::load_imm: i.imm = value(); break;
    case Op::dm_load: case Op::dm_store: i.imm = pick(0x140) - 0x20u; break;
    default: i.imm = 0x5000u + pick(0x140); break;
  }
  i.delayed = is_branch_op(i.op) ? pick(2) == 0 : (wild && pick(20) == 0);
  if (wild && pick(20) == 0) i.count = u32();  // unused on non-DO ops
  return i;
}

// A PC stack: empty, full (28), near full, random depth; mostly in-range
// entries, sometimes an out-of-range top (only reachable by a bad Machine).
inline std::vector<std::uint32_t> stack() {
  std::size_t n = 0;
  switch (pick(6)) {
    case 0: case 1: n = 0; break;
    case 2: n = 28; break;
    case 3: n = 27; break;
    default: n = pick(29); break;
  }
  std::vector<std::uint32_t> s;
  for (std::size_t k = 0; k < n; ++k) {
    switch (pick(5)) {
      case 0: s.push_back(pick(8)); break;
      case 1: s.push_back(0xffffffu - pick(8)); break;
      default: s.push_back(u32() & 0xffffffu); break;
    }
  }
  if (n > 0 && pick(30) == 0) s.back() = (1u << 24) + pick(16);
  return s;
}

// Active loops around m.pc: mostly consistent (nested ends at least 3
// apart, pc on or inside the innermost body, each top-of-loop address on the
// PC stack above the other entries), sometimes at the limits or one past, and
// occasionally inconsistent (PC stack shorter than the loop stack, remaining
// 0, ends out of order).
inline void loops(Machine& m) {
  m.loop_stack.clear();
  if (pick(5) < 2) return;
  const unsigned d = pick(12) == 0 ? 7u : 1u + pick(6);
  if (m.pc_stack.size() + d > 28u && pick(4) != 0) m.pc_stack.resize(28u - d);
  std::vector<lab::v7::Loop> ls;  // innermost first
  std::vector<std::uint32_t> bs;
  std::uint32_t end = m.pc + (pick(3) == 0 ? 0u : pick(5));
  std::uint32_t b = m.pc - (m.pc > 6u ? pick(4) : 0u);
  for (unsigned k = 0; k < d; ++k) {
    std::uint32_t rem = 1u + pick(3);
    if (pick(8) == 0) rem = u32() & 0xffffu;
    if (pick(40) == 0) rem = 0u;
    ls.push_back({end, rem});
    bs.push_back(b);
    end += pick(10) == 0 ? pick(3) : 3u + pick(5);
    b = b > 4u ? b - 1u - pick(3) : 0u;
  }
  for (unsigned k = d; k-- > 0;) {
    m.loop_stack.push_back(ls[k]);
    m.pc_stack.push_back(bs[k]);
  }
  if (pick(25) == 0) m.pc_stack.clear();
  else if (pick(25) == 0) m.pc_stack.resize(d / 2u);
}

inline Machine machine() {
  Machine m = sentinel_machine();
  for (auto& r : m.r) r = value();
  for (auto& i : m.i) i = 0x5000u + pick(0x40);
  for (auto& l : m.l) l = pick(8) == 0 ? 1u + pick(5) : 0u;
  m.status = status_of(u32() & 0x7ffffu);
  for (int k = 0; k < 16; ++k) m.dm[0x5000u + pick(0x140)] = value();
  m.pending_slots = pick(4) == 0 ? 1u + pick(2) : 0u;
  m.pending_target = u32() & 0xffffffu;
  m.pc_stack = stack();
  if (pick(3) == 0) m.pc_stack.resize(pick(4));
  // pc near both ends of program memory, so jump_pc targets cross 0 and 2^24
  switch (pick(4)) {
    case 0: m.pc = pick(8); break;
    case 1: m.pc = 0xffffffu - pick(8); break;
    case 2: m.pc = u32() & 0xffffffu; break;
    default: break;  // sentinel pc
  }
  loops(m);
  return m;
}

}  // namespace gen7
