// Seeded random machines and instructions for the machine.v10.* tests.
// v0.9 forms come from gen9 (converted; unknown v0.9 op values stay unknown);
// the D-030 shifter ops get operands aimed at the DOMAIN_V10 §3 edges
// (counts -33..33, positions -2..129, len6 = 0 / 1 / 32, bit6 + len6 = 32 / 33,
// Ry[31:12] != 0), as standalone ops with IF c or as the cop of a Type 9/11.
#pragma once
#include "gen_v9.hpp"
#include "ref_v10.hpp"

namespace gen10 {

using namespace mt10;
using gen7::pick;
using gen7::u32;

inline constexpr unsigned n_new = 30;
inline Op new_op() { return static_cast<Op>(static_cast<unsigned>(Op::lshift_r) + pick(n_new)); }
inline Op new_r() { return static_cast<Op>(static_cast<unsigned>(Op::lshift_r) + pick(15)); }

inline Machine machine() {
  Machine m = ref10::from9(gen9::machine());
  m.status.sv = pick(2) == 0; m.status.sz = pick(2) == 0; m.status.ss = pick(2) == 0;
  return m;
}

// x operand: random, or with a sign / edge pattern.
inline std::uint32_t xval() {
  switch (pick(8)) {
    case 0: return 0u;
    case 1: return 0x80000000u >> pick(2);
    case 2: return 0xffffffffu;
    case 3: return 1u << pick(32);
    case 4: return u32() | 0x80000000u;
    default: return u32();
  }
}
// A shift count / bit position as a 32-bit Ry.
inline std::uint32_t count(bool bit) {
  switch (pick(8)) {
    case 0: return pick(2) ? 31u + pick(3) : static_cast<std::uint32_t>(-31 - static_cast<int>(pick(3)));
    case 1: return bit ? 31u + pick(3) : 0u;
    case 2: return bit ? 126u + pick(4) : u32();
    case 3: return pick(2) ? 0x100u + pick(4) : 0xffffff00u + pick(4);  // shf8 vs 32-bit readings
    case 4: return static_cast<std::uint32_t>(-static_cast<int>(pick(3)));
    default: return bit ? pick(140) : static_cast<std::uint32_t>(static_cast<int>(pick(63)) - 31);
  }
}
// A {len6, bit6} value (12 bits) near the §3 edges.
inline std::uint32_t field_val() {
  unsigned bit = pick(32), len = 1;
  switch (pick(6)) {
    case 0: len = 32u - bit; break;                                    // bit + len = 32
    case 1: len = 1; break;
    case 2: len = 32; bit = pick(4) == 0 ? 1u : 0u; break;             // len = 32 (bit 1: out)
    case 3: len = pick(4) == 0 ? 0u : 33u - bit; break;                // len = 0 / bit + len = 33
    case 4: bit = pick(64); len = pick(64); break;                     // anything
    default: len = 1u + pick(32u - bit); break;                        // in domain
  }
  return ((len & 63u) << 6) | (bit & 63u);
}
inline std::uint32_t y_for(Op f) {
  if (ref10::field(f)) {
    std::uint32_t y = field_val();
    if (pick(10) == 0) y |= (1u + pick(0xfffff)) << 12;  // y[31:12] != 0
    return y;
  }
  return count(ref10::kind(f) >= ref10::BCLR);
}
inline std::uint32_t imm_for(Op f) {
  if (ref10::field(f)) return field_val();
  return static_cast<std::uint32_t>(static_cast<std::int32_t>(static_cast<std::int8_t>(y_for(f) & 0xffu))) & 0xfffu;
}

// Load Rx / Ry with edge operands for the shifter op f carried by ins.
inline void operands(Machine& m, const Instruction& ins, Op f) {
  if (ins.rx < 16u && pick(5) != 0) m.r[ins.rx] = xval();
  if (ref10::shift_r(f) && ins.ry < 16u && pick(6) != 0) m.r[ins.ry] = y_for(f);
  if (ins.rn < 16u && pick(4) == 0) m.r[ins.rn] = pick(2) ? 0u : u32();
}

// A D-030 instruction. wild breaks field rules (unknown cond, delayed, cop or
// ELSE on a standalone op, count, dag, imm >= 4096, DATAEX, an *_i cop),
// registers out of range, and puts sentinels in unused fields.
inline Instruction new_instruction(bool wild, Op f) {
  Instruction i;
  if (ref10::shift_r(f) && pick(4) == 0) {
    static const Op t[3] = {Op::rts, Op::jump_pc6, Op::call_pc6};
    i.op = t[pick(3)];
    i.cop = f;
    if (pick(2) == 0) {
      i.else_compute = true;
      i.cond = static_cast<Cond>(1 + pick(6));
    }
    if (wild && pick(6) == 0) i.cond = static_cast<Cond>(pick(7));
    if (wild && pick(20) == 0) i.else_compute = !i.else_compute;
    if (wild && pick(10) == 0) i.cop = imm_of(f);  // never a cop
    i.imm = i.op == Op::rts ? 0u : pick(64);
    i.delayed = pick(2) == 0;
  } else {
    i.op = f;
    i.cond = pick(3) == 0 ? Cond::always : static_cast<Cond>(pick(7));
    if (ref10::shift_i(f)) i.imm = imm_for(f);
    if (wild) {
      switch (pick(20)) {
        case 0: i.delayed = true; break;
        case 1: i.cop = pick(2) ? new_r() : Op::add_i32; break;
        case 2: i.else_compute = true; break;
        case 3: i.count = 1u + pick(0xffff); break;
        case 4: i.dag = static_cast<Dag>(1 + pick(4)); break;
        case 5: if (ref10::shift_i(f)) i.imm = 0x1000u + (pick(2) ? pick(16) : u32() >> 12); break;
        case 6: if (ref10::shift_i(f) && !ref10::field(f)) i.imm ^= (1u + pick(15)) << 8; break;  // DATAEX
        default: break;
      }
    }
  }
  if (wild && pick(40) == 0) i.cond = static_cast<Cond>(7 + pick(4));
  i.rn = gen7::idx(0, 16, wild);
  i.rx = gen7::idx(0, 16, wild);
  i.ry = gen7::idx(0, 16, wild);
  switch (pick(6)) {
    case 0: i.rn = i.rx; break;
    case 1: i.rn = i.ry; break;
    case 2: i.ry = i.rx; break;
    default: break;
  }
  // Unused fields: zero, or sentinels that execute() must ignore.
  if (pick(4) == 0) {
    i.ra = pick(40); i.rs = pick(40); i.rxa = pick(40); i.rya = pick(40); i.ireg = pick(20); i.mreg = pick(20);
    if (ref10::shift_r(i.op)) i.imm = u32();
    if (ref10::shift_i(f) && i.op == f) i.ry = pick(100);
  }
  if (ref10::is_btst(f) && pick(3) == 0) i.rn = 16u + pick(100);
  return i;
}

inline Instruction old_instruction(bool wild) { return ref10::from9(gen9::instruction(wild)); }

// Mixed stream: a quarter v0.9 forms, the rest D-030 ops.
inline Instruction instruction(bool wild) {
  if (pick(4) == 0) return old_instruction(wild);
  return new_instruction(wild, new_op());
}

}  // namespace gen10
