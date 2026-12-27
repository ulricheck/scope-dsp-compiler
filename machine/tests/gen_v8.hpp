// Seeded random machines and instructions for the machine.v8.* tests.
// v0.7 forms come from gen7 (converted; unknown v0.7 op values stay unknown);
// the D-027 ops get operands aimed at their edges.
#pragma once
#include "gen_v7.hpp"
#include "ref_v8.hpp"

namespace gen8 {

using namespace mt8;
using gen7::pick;
using gen7::u32;

inline constexpr unsigned n_new = 22;
inline Op new_op() { return static_cast<Op>(static_cast<unsigned>(Op::sub_i32) + pick(n_new)); }

inline bool is_conv_f(Op o) {
  return o == Op::fix_f32 || o == Op::trunc_f32 || o == Op::fix_by_f32 || o == Op::trunc_by_f32;
}
inline bool is_float_conv(Op o) { return o == Op::float_i32 || o == Op::float_by_i32; }
inline bool is_by(Op o) { return o == Op::fix_by_f32 || o == Op::trunc_by_f32 || o == Op::float_by_i32; }
inline bool is_float_alu(Op o) {
  return o == Op::abs_f32 || o == Op::neg_f32 || o == Op::min_f32 || o == Op::max_f32;
}

// Integers: zero, the int32 extremes, +-1, small, sign-boundary neighbours, random.
inline std::uint32_t int_value() {
  switch (pick(12)) {
    case 0: return 0u;
    case 1: return 0x80000000u;
    case 2: return 0x7fffffffu;
    case 3: return 0xffffffffu;
    case 4: return 1u;
    case 5: return pick(16);
    case 6: return 0u - pick(16);
    case 7: return 0x80000000u + pick(4);
    case 8: return 0x7fffffffu - pick(4);
    case 9: return 0x01000000u + pick(8);                     // > 24 significant bits
    case 10: return u32() >> pick(32);
    default: return u32();
  }
}
// Floats for FIX/TRUNC: halves (ties), near 2^31, tiny, short significands.
inline std::uint32_t conv_float() {
  const std::uint32_t sign = pick(2) ? 0x80000000u : 0u;
  switch (pick(8)) {
    case 0: {  // exact ties: E = 127 + j, fraction bits 100...0
      const unsigned j = pick(23);
      const std::uint32_t low = (1u << (23u - j)) - 1u;
      return sign | ((127u + j) << 23) | ((u32() & 0x7fffffu & ~low) | (1u << (22u - j)));
    }
    case 1: return sign | ((155u + pick(4)) << 23) | (u32() & 0x7fffffu);  // near 2^31
    case 2: return sign | 0x4f000000u;                                      // 2^31
    case 3: return sign | ((pick(6) + 1u) << 23) | (u32() & 0x7fffffu);    // tiny
    case 4: return sign | ((120u + pick(12)) << 23) | (u32() & 0x7fffffu); // |v| near 1
    default: return gen7::value();
  }
}
// Scales: in range, the bounds and one past, and random words.
inline std::uint32_t scale() {
  switch (pick(8)) {
    case 0: return static_cast<std::uint32_t>(-128);
    case 1: return 127u;
    case 2: return pick(2) ? 128u : static_cast<std::uint32_t>(-129);
    case 3: return pick(2) ? static_cast<std::uint32_t>(-128 - static_cast<int>(pick(4))) : 127u + pick(4);
    case 4: return u32();
    default: return static_cast<std::uint32_t>(static_cast<int>(pick(64)) - 32);
  }
}

// Operands of a v0.8 op `f` into m (rx, ry when in range).
inline void operands(Machine& m, const Instruction& i, Op f) {
  if (i.rx < 16u) {
    if (is_conv_f(f)) m.r[i.rx] = conv_float();
    else if (is_float_alu(f)) m.r[i.rx] = pick(4) ? conv_float() : gen7::value();
    else if (pick(8) != 0) m.r[i.rx] = int_value();
  }
  if (i.ry < 16u && i.ry != i.rx) {
    if (is_by(f)) m.r[i.ry] = scale();
    else if (is_float_alu(f)) m.r[i.ry] = pick(4) ? conv_float() : gen7::value();
    else if (pick(8) != 0) m.r[i.ry] = int_value();
  }
}

inline Machine machine() { return ref8::from7(gen7::machine()); }

// A D-027 instruction, standalone (with a condition) or as the cop of a T9/11
// op. wild breaks field rules: unknown cond, delayed, cop or ELSE on a
// standalone op, count, out-of-range registers, sentinel unused fields.
inline Instruction new_instruction(bool wild, Op f) {
  Instruction i;
  if (pick(4) == 0) {
    static const Op t[3] = {Op::rts, Op::jump_pc6, Op::call_pc6};
    i.op = t[pick(3)];
    i.cop = f;
    i.cond = static_cast<Cond>(pick(7));
    if (pick(2) == 0) {
      i.else_compute = true;
      if (i.cond == Cond::always) i.cond = static_cast<Cond>(1 + pick(6));
    } else {
      i.cond = Cond::always;
    }
    if (wild && pick(6) == 0) i.cond = static_cast<Cond>(pick(7));
    if (wild && pick(20) == 0) i.else_compute = !i.else_compute;
    i.imm = i.op == Op::rts ? 0u : pick(64);
    if (wild && pick(20) == 0) i.imm = 64u + pick(64);
    i.delayed = pick(2) == 0;
  } else {
    i.op = f;
    i.cond = pick(3) == 0 ? Cond::always : static_cast<Cond>(pick(7));
    if (wild) {
      switch (pick(24)) {
        case 0: i.delayed = true; break;
        case 1: i.cop = pick(2) ? new_op() : ref8::op8(gen7::compute_op()); break;
        case 2: i.else_compute = true; break;
        case 3: i.count = 1u + pick(0xffff); break;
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
    i.ra = pick(40); i.rs = pick(40); i.rxa = pick(40); i.rya = pick(40); i.ireg = pick(20);
    if (i.op == f) i.imm = u32();
  }
  if (!ref8::uses_rn(f) && pick(3) == 0) i.rn = 16u + pick(100);
  if (!ref8::uses_ry(f) && pick(3) == 0) i.ry = 16u + pick(100);
  return i;
}

// Mixed stream: a third v0.7 forms (gen7, converted), the rest D-027 ops.
inline Instruction instruction(bool wild) {
  if (pick(3) == 0) return ref8::from7(gen7::instruction(wild));
  return new_instruction(wild, new_op());
}

}  // namespace gen8
