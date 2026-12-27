// Seeded random machines and instructions for the machine.v4.* tests.
#pragma once
#include "check_v4.hpp"

#include <random>

namespace gen4 {

using namespace mt4;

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

// lim-bounded index, occasionally out of range when `wild`.
inline unsigned idx(unsigned lo, unsigned n, bool wild) {
  if (wild && pick(12) == 0) return pick(2) ? lo + n + pick(4) : 16u + pick(200);
  return lo + pick(n);
}

// valid = false lets fields go out of range / ops and conds go unknown.
inline Instruction instruction(bool wild) {
  Instruction i;
  if (wild && pick(30) == 0) i.op = static_cast<Op>(18 + pick(20));
  else if (pick(2) == 0) i.op = static_cast<Op>(14 + pick(4));  // weight the v0.4 forms
  else i.op = static_cast<Op>(pick(18));
  const bool compute = static_cast<unsigned>(i.op) <= 6u || (static_cast<unsigned>(i.op) >= 14u &&
                                                             static_cast<unsigned>(i.op) < 18u);
  const bool condable = compute || i.op == Op::jump;
  i.cond = condable || (wild && pick(10) == 0) ? static_cast<Cond>(pick(7)) : Cond::always;
  if (condable && pick(3) == 0) i.cond = Cond::always;
  if (wild && pick(40) == 0) i.cond = static_cast<Cond>(7 + pick(4));
  const bool mfb = i.op == Op::mf_mul_add || i.op == Op::mf_mul_sub || i.op == Op::mf_mul_addsub;
  i.rn = idx(0, 16, wild);
  i.rx = mfb && pick(8) != 0 ? idx(0, 4, wild) : idx(0, 16, wild);
  i.ry = mfb && pick(8) != 0 ? idx(4, 4, wild) : idx(0, 16, wild);
  i.ra = idx(0, 16, wild);
  i.rs = idx(0, 16, wild);
  i.rxa = mfb && pick(8) != 0 ? idx(8, 4, wild) : idx(0, 16, wild);
  i.rya = mfb && pick(8) != 0 ? idx(12, 4, wild) : idx(0, 16, wild);
  // make distinct destinations likely
  if (pick(4) != 0) {
    while (i.ra == i.rn) i.ra = pick(16);
    while (i.rs == i.rn || i.rs == i.ra) i.rs = pick(16);
  }
  i.ireg = wild && pick(10) == 0 ? 8u + pick(4) : pick(8);
  i.imm = i.op == Op::jump ? (wild && pick(10) == 0 ? (1u << 24) + pick(9) : u32() & 0xffffffu)
        : i.op == Op::load_imm ? value()
        : 0x5000u + pick(0x140);
  if (i.op == Op::dm_load || i.op == Op::dm_store) i.imm = pick(0x140) - 0x20u;
  i.delayed = i.op == Op::jump ? pick(2) == 0 : (wild && pick(20) == 0);
  return i;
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
  return m;
}

}  // namespace gen4
