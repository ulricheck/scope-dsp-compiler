// Seeded random machines and instructions for the machine.v6.* tests.
#pragma once
#include "check_v6.hpp"

#include <random>
#include <vector>

namespace gen6 {

using namespace mt6;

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

// wild = true lets fields go out of range / ops, conds and cop go unknown or
// violate the step 0 field rules.
inline Instruction instruction(bool wild) {
  Instruction i;
  if (wild && pick(30) == 0) i.op = static_cast<Op>(24 + pick(20));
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
  // pc near both ends of program memory, so jump_pc targets cross 0 and 2^24
  switch (pick(4)) {
    case 0: m.pc = pick(8); break;
    case 1: m.pc = 0xffffffu - pick(8); break;
    case 2: m.pc = u32() & 0xffffffu; break;
    default: break;  // sentinel pc
  }
  return m;
}

}  // namespace gen6
