// Seeded random machines and instructions for the machine.v9.* tests.
// v0.8 forms come from gen8 (converted; unknown v0.8 op values stay unknown);
// the D-029 moves get index, length, base and modify values aimed at the
// DOMAIN_V9 §3 edges (wrap points, |M| = L - 1 / L, B + L = 2^32, I7).
#pragma once
#include "gen_v8.hpp"
#include "ref_v9.hpp"

namespace gen9 {

using namespace mt9;
using gen7::pick;
using gen7::u32;

inline constexpr unsigned n_new = 11;
inline Op new_op() { return static_cast<Op>(static_cast<unsigned>(Op::dm_load_post) + pick(n_new)); }

inline Machine machine() {
  Machine m = ref9::from8(gen8::machine());
  for (unsigned k = 0; k < 8; ++k) {
    m.m[k] = pick(2) ? u32() : static_cast<std::uint32_t>(static_cast<int>(pick(17)) - 8);
    m.b[k] = pick(2) ? u32() : 0x5000u + pick(0x100);
  }
  if (pick(2) == 0) {  // a buffer at the top of the address space
    m.regions.push_back({0xffffff00u, 0xffffffffu, true, true});
    for (int k = 0; k < 16; ++k) m.dm[0xffffff00u + pick(0x100)] = u32();
  }
  return m;
}

// Signed modify value in (-L, L), or at / past its bounds.
inline std::int64_t modify(std::int64_t L) {
  switch (pick(8)) {
    case 0: return L - 1;
    case 1: return 1 - L;
    case 2: return pick(2) ? 1 : -1;
    case 3: return 0;
    case 4: return pick(2) ? L : -L;  // out of domain
    default: {
      const std::int64_t r = static_cast<std::int64_t>(u32() % static_cast<std::uint32_t>(2 * L - 1));
      return r - (L - 1);
    }
  }
}

// Set up DAG register a (and M[mreg] or the Type 4 field) for a postmodify or
// premodify through a, aimed at the edges.
inline void setup(Machine& m, Instruction& ins) {
  const unsigned a = ins.ireg;
  if (ins.op == Op::dm_load || ins.op == Op::dm_store) {  // Type 15: any L, B (premodify)
    if (a < 8u && pick(2) == 0) {
      m.l[a] = pick(2) ? u32() : 1u + pick(8);
      m.b[a] = u32();
      const std::uint32_t addr = m.i[a] + ins.imm;
      m.dm[addr] = u32();
      if (pick(2) == 0) m.regions.push_back({addr, addr, true, true});
    }
    return;
  }
  if (ins.op == Op::dag_load_abs && pick(4) != 0) {
    m.dm[ins.imm] = u32();
    if (pick(2) == 0) m.regions.push_back({ins.imm, ins.imm, true, pick(2) == 0});
  }
  if (ref9::dagop(ins.op) || a > 7u) return;
  const bool t3 = ref9::type3(ins.op);
  std::int64_t mod = 0;
  switch (pick(8)) {
    case 0: case 1: {  // linear
      m.l[a] = 0u;
      m.i[a] = pick(8) == 0 ? (pick(2) ? 0xffffffffu - pick(4) : pick(4)) : 0x5000u + pick(0x140);
      mod = t3 ? static_cast<std::int64_t>(static_cast<int>(pick(65)) - 32) : static_cast<int>(pick(64)) - 32;
      if (t3 && pick(6) == 0) mod = pick(2) ? -2147483648LL : 2147483647LL;
      break;
    }
    case 2: case 3: case 4: {  // circular, small buffer in 0x5000..
      const std::int64_t L = 1 + pick(pick(4) == 0 ? 0x100 : 12);
      const std::int64_t B = 0x5000 + pick(0x100);
      m.l[a] = static_cast<std::uint32_t>(L);
      m.b[a] = static_cast<std::uint32_t>(B);
      std::int64_t I = B + pick(static_cast<unsigned>(L));
      if (pick(3) == 0) I = pick(2) ? B : B + L - 1;
      if (pick(16) == 0) I = pick(2) ? B - 1 : B + L;  // out of domain
      m.i[a] = static_cast<std::uint32_t>(I);
      mod = modify(L);
      break;
    }
    case 5: {  // B + L = 2^32 (or one past)
      const std::int64_t L = 1 + pick(pick(2) ? 0x100 : 4);
      const std::int64_t B = (std::int64_t{1} << 32) - L + (pick(8) == 0 ? 1 : 0);
      m.l[a] = static_cast<std::uint32_t>(L);
      m.b[a] = static_cast<std::uint32_t>(B);
      m.i[a] = static_cast<std::uint32_t>(B + pick(static_cast<unsigned>(L)));
      if (pick(3) == 0) m.i[a] = 0xffffffffu;
      mod = modify(L);
      break;
    }
    case 6: {  // the largest lengths
      const std::int64_t L = pick(2) ? 0x7fffffffLL : 0x7fffffffLL + pick(3);
      const std::int64_t B = pick(2) ? 0 : 0x80000001LL - pick(2);
      m.l[a] = static_cast<std::uint32_t>(L);
      m.b[a] = static_cast<std::uint32_t>(B);
      m.i[a] = static_cast<std::uint32_t>(B + (pick(2) ? 0 : L - 1));
      mod = modify(std::min<std::int64_t>(L, 0x7fffffffLL));
      if (pick(4) == 0) mod = -2147483648LL;
      break;
    }
    default:  // whatever the machine had
      mod = t3 ? static_cast<std::int32_t>(m.m[ins.mreg < 8u ? ins.mreg : 0u]) : static_cast<int>(pick(64)) - 32;
      break;
  }
  if (t3) {
    if (ins.mreg < 8u) m.m[ins.mreg] = static_cast<std::uint32_t>(mod);
  } else if (ref9::type4(ins.op) && ins.imm < 64u) {
    ins.imm = static_cast<std::uint32_t>(mod) & 0x3fu;
  }
  // Make the address readable most of the time.
  if (pick(4) != 0) {
    const std::uint32_t addr = ref9::posts(ins.op) ? m.i[a]
                             : static_cast<std::uint32_t>(m.i[a] + static_cast<std::uint32_t>(mod));
    if (pick(8) != 0) m.dm[addr] = u32();
    if (pick(2) == 0) m.regions.push_back({addr, addr, pick(8) != 0, pick(8) != 0});
  }
}

// A D-029 move. wild breaks the field rules (cond, delayed, cop, ELSE,
// count, Type 4 imm >= 64, dag class), registers out of range, and puts
// sentinels in unused fields.
inline Instruction new_instruction(bool wild, Op f) {
  Instruction i;
  i.op = f;
  i.rn = gen7::idx(0, 16, wild);
  i.ireg = pick(4) == 0 ? 7u : pick(8);
  if (wild && pick(10) == 0) i.ireg = 8u + pick(pick(2) ? 4 : 200);
  i.mreg = pick(8);
  if (wild && pick(10) == 0) i.mreg = 8u + pick(100);
  if (ref9::type4(f)) i.imm = pick(64);
  else if (f == Op::dag_load_imm) i.imm = u32();
  else if (ref9::dagop(f)) i.imm = pick(3) == 0 ? u32() : 0x5000u + pick(0x40) + 0x1000u * pick(3);
  if (ref9::dagop(f)) i.dag = static_cast<Dag>(1 + pick(4));
  if (wild) {
    switch (pick(16)) {
      case 0: i.cond = static_cast<Cond>(1 + pick(pick(4) == 0 ? 10 : 6)); break;
      case 1: i.delayed = true; break;
      case 2: i.cop = pick(2) ? Op::add_f32 : new_op(); break;
      case 3: i.else_compute = true; break;
      case 4: i.count = 1u + pick(0xffff); break;
      case 5: if (ref9::type4(f)) i.imm = 64u + (pick(2) ? pick(64) : u32() >> 6); break;
      case 6: i.dag = static_cast<Dag>(pick(2) ? 0 : 5 + pick(100)); break;
      default: break;
    }
  }
  // Unused fields: zero, or sentinels that execute() must ignore.
  if (pick(4) == 0) {
    i.rx = pick(40); i.ry = pick(40); i.ra = pick(40); i.rs = pick(40); i.rxa = pick(40); i.rya = pick(40);
    if (ref9::type3(f)) i.imm = u32();
    if (!ref9::type3(f)) i.mreg = pick(100);
    if (ref9::dagop(f)) i.rn = pick(100);
  }
  return i;
}

// A v0.8 instruction (gen8), with the dag / mreg fields at their defaults,
// or a wild dag field (unsupported) or a wild mreg (ignored).
inline Instruction old_instruction(bool wild) {
  Instruction i = ref9::from8(gen8::instruction(wild));
  if (wild && pick(30) == 0) i.dag = static_cast<Dag>(1 + pick(10));
  if (pick(8) == 0) i.mreg = pick(100);
  return i;
}

// Mixed stream: a third v0.8 forms, the rest D-029 moves.
inline Instruction instruction(bool wild) {
  if (pick(3) == 0) return old_instruction(wild);
  return new_instruction(wild, new_op());
}

}  // namespace gen9
