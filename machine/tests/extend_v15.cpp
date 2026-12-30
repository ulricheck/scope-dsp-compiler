// machine.v15.extend: DOMAIN_V15 §5. For every Machine and instruction,
// lab::v15 extends lab::v14:
//  - where v14 returns anything other than unsupported_number, v15 returns the
//    same error and a bit-identical Machine (registers r and x, memory, pc,
//    stacks, pending state, mode, status and unknown set);
//  - where v14 returns unsupported_number, v15 returns the same with the
//    Machine unchanged, except in the H1 case (an independent predicate below:
//    RND32 = 0, mul_f32 or a mf_mul_* whose rn is no ALU destination, standalone
//    or as a branch compute, operands in N0_40 and nonzero, RN_32 of the exact
//    product above the largest finite F40). In the H1 case the expected v15
//    result is derived from lab::v14 alone: v14 runs the same instruction with
//    the two multiplier operands replaced by 1.0 (the ALU part and everything
//    else then behave as in the original instruction), and on ok the product
//    register is set to +-Inf (x = 0) and mn = sign, mv = 1, mu = mi = 0,
//    mvs = 1 (DOMAIN_V15 §1). A v14 error of the substituted run is the
//    expected v15 error (the ALU part rejected, or a later error position:
//    NOTES_V15.md R15-1), with the Machine unchanged.
//
// Seeded random cases through execute() and through step() (stub13 words):
// the machine.v14.refine generators (copied: gen10 forms, the v0.12-aimed
// families, B1 / B3 neighbours, the G1-G3 family, v0.13 loop states) plus an
// H1-aimed family (both sides of the rule-4 bound, every op, branch computes,
// RND32 = 0 / 1, a random canonical unknown set). Never reads oracle files.
// argv: seed count.
#include "check_v11.hpp"
#include "gen_v10.hpp"
#include "stub10.hpp"
#include "stub11.hpp"
#include "lab/contract_v12.hpp"
#include "lab/contract_v13.hpp"
#include "lab/contract_v14.hpp"
#include "lab/contract_v15.hpp"
#include "stub13.hpp"

#include <string>
#include <tuple>

using gen7::pick;
using gen7::u32;

namespace {
int failures = 0;
using I = lab::v11::Instruction;
using Op = lab::v11::Op;
using E = lab::v11::Error;

lab::v12::Machine to12(const lab::v11::Machine& a) {
  lab::v12::Machine b;
  b.r = a.r; b.x = a.x; b.mode1 = a.mode1; b.i = a.i; b.l = a.l; b.m = a.m; b.b = a.b;
  b.status = a.status; b.unknown = {};
  b.pc = a.pc; b.pending_slots = a.pending_slots; b.pending_target = a.pending_target;
  b.pm = a.pm; b.dm = a.dm; b.regions = a.regions; b.pc_stack = a.pc_stack; b.loop_stack = a.loop_stack;
  return b;
}

std::uint32_t fval() {
  switch (pick(10)) {
    case 0: return 0u;
    case 1: return 0x80000000u;  // -0
    case 2: return pick(2) ? 0x3f800000u : 0xbf800000u;
    case 3: return (pick(2) ? 0x80000000u : 0u) | 0x7e967699u;  // big
    case 4: return (pick(2) ? 0x80000000u : 0u) | (0x00800000u + pick(0x100));
    case 5: return (pick(2) ? 0x80000000u : 0u) | 0x7f7fffffu;
    default: return (u32() & 0x80000000u) | ((100u + pick(56)) << 23) | (u32() & 0x7fffffu);
  }
}
std::uint32_t mode1() {
  switch (pick(4)) {
    case 0: return lab::v11::mode1_v10;
    case 1: return lab::v11::mode1_default;
    case 2: return 0u;
    default: return (u32() & ~lab::v11::mode1_required_zero);
  }
}

enum Family { F_SHIFT, F_BIT, F_FIELD, F_FIX, F_ADD, F_MUL, F_MF, F_DAG, F_GEN, F_N };
const char* const family_name[F_N] = {"shift", "bit", "field", "fix", "add", "mul", "mf", "dag", "gen10"};
using lab::v11::Status;

// A v0.12-aimed case: machine m, instruction i.
Family targeted(lab::v11::Machine& m, I& i) {
  m.mode1 = mode1();
  for (unsigned k = 0; k < 16; ++k) {
    m.r[k] = fval();
    m.x[k] = pick(3) == 0 ? static_cast<std::uint8_t>(u32()) : std::uint8_t{0};
  }
  const Family f = static_cast<Family>(pick(F_GEN));
  i = I{};
  i.cond = pick(6) == 0 ? static_cast<lab::v11::Cond>(pick(7)) : lab::v11::Cond::always;
  i.rn = pick(16); i.rx = pick(16); i.ry = pick(16);
  switch (f) {
    case F_SHIFT: {
      static const Op o[] = {Op::lshift_r, Op::ashift_r, Op::rot_r, Op::or_lshift_r, Op::or_ashift_r,
                             Op::lshift_i, Op::ashift_i, Op::rot_i};
      i.op = o[pick(8)];
      const std::int32_t n = pick(4) == 0 ? static_cast<std::int32_t>(u32()) : static_cast<std::int32_t>(pick(81)) - 40;
      m.r[i.rx] = u32();
      if (i.op >= Op::lshift_i) {
        i.imm = static_cast<std::uint32_t>(static_cast<std::int8_t>(n & 0xff)) & 0xfffu;
      } else {
        m.r[i.ry] = static_cast<std::uint32_t>(n);
      }
      break;
    }
    case F_BIT: {
      static const Op o[] = {Op::bclr_r, Op::bset_r, Op::btgl_r, Op::btst_r, Op::bclr_i, Op::bset_i, Op::btgl_i};
      i.op = o[pick(7)];
      const std::int32_t p = pick(4) == 0 ? static_cast<std::int32_t>(u32()) : static_cast<std::int32_t>(pick(270)) - 135;
      m.r[i.rx] = u32();
      if (i.op >= Op::lshift_i) i.imm = static_cast<std::uint32_t>(static_cast<std::int8_t>(p & 0xff)) & 0xfffu;
      else m.r[i.ry] = static_cast<std::uint32_t>(p);
      break;
    }
    case F_FIELD: {
      static const Op o[] = {Op::fdep_r, Op::fdep_se_r, Op::or_fdep_r, Op::or_fdep_se_r, Op::fext_r, Op::fext_se_r,
                             Op::fdep_i, Op::fext_se_i};
      i.op = o[pick(8)];
      const std::uint32_t y = (pick(64) << 6) | pick(64) | (pick(5) == 0 ? (u32() & ~0xfffu) : 0u);
      m.r[i.rx] = u32();
      if (i.op == Op::fdep_i || i.op == Op::fext_se_i) i.imm = y & 0xfffu;
      else m.r[i.ry] = y;
      break;
    }
    case F_FIX: {
      static const Op o[] = {Op::fix_f32, Op::trunc_f32, Op::fix_by_f32, Op::trunc_by_f32};
      i.op = o[pick(4)];
      const bool by = i.op == Op::fix_by_f32 || i.op == Op::trunc_by_f32;
      const unsigned s = pick(2);
      const int sc = by ? static_cast<int>(pick(9)) - 4 : 0;
      switch (pick(4)) {
        case 0: m.r[i.rx] = (s << 31) | (static_cast<std::uint32_t>(158 - sc) << 23) | (pick(3) == 0 ? pick(4) : 0u); break;
        case 1: m.r[i.rx] = (s << 31) | (static_cast<std::uint32_t>(157 - sc) << 23) | (0x7fffffu - pick(4)); break;
        case 2: m.r[i.rx] = 0x80000000u | (static_cast<std::uint32_t>(120 + static_cast<int>(pick(8)) - sc) << 23) | (u32() & 0x7fffffu); break;
        default: m.r[i.rx] = fval(); break;
      }
      if (by) m.r[i.ry] = static_cast<std::uint32_t>(sc);
      if (pick(2) == 0) m.x[i.rx] = static_cast<std::uint8_t>(pick(2) ? 0xffu : u32());
      break;
    }
    case F_ADD: {
      i.op = pick(2) ? Op::add_f32 : Op::sub_f32;
      const std::uint32_t a = fval();
      m.r[i.rx] = a;
      if (pick(2) == 0) {  // exact cancellation (or +0 + +0)
        m.r[i.ry] = i.op == Op::add_f32 ? a ^ 0x80000000u : a;
        if (a == 0u || a == 0x80000000u) m.r[i.ry] = 0u, m.r[i.rx] = 0u;
        m.x[i.ry] = m.x[i.rx];
        if (pick(4) == 0) m.x[i.ry] ^= 1u;
      }
      break;
    }
    case F_MUL: {
      i.op = Op::mul_f32;
      if (pick(2) == 0) m.r[i.rx] = 0u;
      break;
    }
    default: {
      if (f == F_MF) {
        static const Op o[] = {Op::mf_mul_add, Op::mf_mul_sub, Op::addsub_f32, Op::mf_mul_addsub};
        i.op = o[pick(4)];
        i.rx = pick(4); i.ry = 4 + pick(4); i.rxa = 8 + pick(4); i.rya = 12 + pick(4);
        i.ra = pick(16);
        i.rs = pick(16);
        if (i.rs == i.ra) i.rs = (i.ra + 1u) % 16u;
        switch (pick(3)) {
          case 0: i.rn = i.ra; break;
          case 1: i.rn = i.rs; break;
          default: i.rn = pick(16); break;
        }
        if (pick(2) == 0) m.r[i.rx] = m.r[i.ry] = (pick(2) ? 0x80000000u : 0u) | 0x7e967699u;  // overflow
        if (pick(3) == 0) m.r[i.rx] = 0u;
        if (pick(2) == 0) {
          m.r[i.rya] = (i.op == Op::mf_mul_sub ? 0u : 0x80000000u) ^ m.r[i.rxa];
          m.x[i.rya] = m.x[i.rxa];
        }
        break;
      }
      // F_DAG: Type 3 / Type 4 postmodify with L != 0, M near +-L.
      static const Op o[] = {Op::dm_load_post, Op::dm_store_post, Op::dm_load_post6, Op::dm_store_post6};
      i.op = o[pick(4)];
      i.rx = i.ry = 0;
      i.cond = lab::v11::Cond::always;
      i.ireg = pick(10) == 0 ? 7u : pick(7);
      i.mreg = pick(8);
      const unsigned a = i.ireg;
      const std::uint32_t L = pick(4) == 0 ? 1u + pick(40) : 1u + pick(8);
      m.l[a] = pick(8) == 0 ? 0u : L;
      m.b[a] = 0x2000u + pick(16);
      m.i[a] = m.b[a] + (pick(8) == 0 ? L : pick(L));
      std::int64_t mod = 0;
      switch (pick(4)) {
        case 0: mod = L; break;
        case 1: mod = -static_cast<std::int64_t>(L); break;
        case 2: mod = static_cast<std::int64_t>(L) - 1; break;
        default: mod = static_cast<std::int64_t>(pick(2 * L + 3)) - static_cast<std::int64_t>(L) - 1; break;
      }
      if (i.op == Op::dm_load_post || i.op == Op::dm_store_post) m.m[i.mreg] = static_cast<std::uint32_t>(mod);
      else i.imm = static_cast<std::uint32_t>(mod < -32 ? -32 : mod > 31 ? 31 : mod) & 0x3fu;
      m.regions.push_back({0x2000u, 0x20ffu, true, pick(4) != 0});
      for (std::uint32_t k = 0x2000u; k < 0x2040u; ++k)
        if (pick(8) != 0) m.dm[k] = u32();
      break;
    }
  }
  if (i.op == Op::btst_r) i.rn = 0;
  return f;
}


lab::v13::Machine to13(const lab::v12::Machine& a) {
  lab::v13::Machine b;
  b.r = a.r; b.x = a.x; b.mode1 = a.mode1; b.i = a.i; b.l = a.l; b.m = a.m; b.b = a.b;
  b.status = a.status; b.unknown = a.unknown;
  b.pc = a.pc; b.pending_slots = a.pending_slots; b.pending_target = a.pending_target;
  b.pm = a.pm; b.dm = a.dm; b.regions = a.regions; b.pc_stack = a.pc_stack;
  for (const lab::v12::Loop& l : a.loop_stack) b.loop_stack.push_back({l.end, l.remaining, lab::v13::Cond::always, false});
  return b;
}
lab::v13::Instruction to13(const I& a) {
  lab::v13::Instruction b;
  b.op = static_cast<lab::v13::Op>(static_cast<unsigned>(a.op));
  b.cond = a.cond; b.rn = a.rn; b.rx = a.rx; b.ry = a.ry; b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed;
  b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa; b.rya = a.rya;
  b.cop = static_cast<lab::v13::Op>(static_cast<unsigned>(a.cop));
  b.else_compute = a.else_compute; b.count = a.count; b.mreg = a.mreg; b.dag = a.dag;
  return b;
}

// B1 / B3 neighbours: conditional forms v12 rejects (and their always / ELSE / delayed variants).
void forms_case(lab::v11::Machine& m, I& i) {
  i = I{};
  m.status = {};
  m.status.az = pick(2) != 0; m.status.an = pick(2) != 0 && !m.status.az;
  i.cond = static_cast<lab::v11::Cond>(pick(7));
  if (pick(2) == 0) {
    i.op = pick(4) == 0 ? (pick(2) ? Op::call_pc6 : Op::rts) : Op::jump_pc6;
    i.imm = i.op == Op::rts ? 0u : pick(64);
    i.cop = pick(4) == 0 ? Op::nop : Op::add_i32;
    i.rn = pick(16); i.rx = pick(16); i.ry = pick(16);
    i.delayed = pick(4) == 0;
    i.else_compute = pick(4) == 0;
    m.pc = 0x100u + pick(64);
    if (i.op == Op::rts) m.pc_stack.push_back(0x300u);
  } else {
    i.op = pick(2) ? Op::dm_load_post : Op::dm_store_post;
    i.rn = pick(16); i.ireg = pick(8); i.mreg = pick(8);
    m.regions.push_back({0x2000u, 0x20ffu, true, true});
    for (std::uint32_t k = 0x2000u; k < 0x2010u; ++k) m.dm[k] = u32();
    m.i[i.ireg] = 0x2000u + pick(16);
    m.m[i.mreg] = pick(3);
  }
}

constexpr bool Status::* all_fields[22] = {
    &Status::az,  &Status::av,  &Status::an,  &Status::ac,  &Status::as,  &Status::ai,  &Status::af,  &Status::mn,
    &Status::mv,  &Status::mu,  &Status::mi,  &Status::aus, &Status::avs, &Status::aos, &Status::ais, &Status::mos,
    &Status::mvs, &Status::mus, &Status::mis, &Status::sv,  &Status::sz,  &Status::ss};

using M13 = lab::v13::Machine;
using I13 = lab::v13::Instruction;
using O13 = lab::v13::Op;
using C13 = lab::v13::Cond;

std::uint32_t mode1_13() {
  switch (pick(4)) {
    case 0: return lab::v13::mode1_v10;
    case 1: return lab::v13::mode1_default;
    case 2: return 0u;
    default: return u32() & ~lab::v13::mode1_required_zero;
  }
}
std::uint32_t edge_x(std::int64_t n) {
  if (n >= 1 && n <= 31 && pick(2) == 0) {
    const std::int64_t lim = std::int64_t{1} << (31 - n);
    const std::int64_t xs[] = {lim - 1, lim, -lim, -lim - 1};
    return static_cast<std::uint32_t>(static_cast<std::int32_t>(xs[pick(4)]));
  }
  switch (pick(5)) {
    case 0: return 0u;
    case 1: return pick(2) ? 0xffffffffu : 0x80000000u;
    case 2: return pick(2) ? 0x40000000u : 0xc0000000u;
    default: return u32();
  }
}
std::int64_t edge_n(bool imm) {
  if (imm) return static_cast<std::int64_t>(pick(2) == 0 ? static_cast<int>(pick(5)) + (pick(2) ? 0 : 27)
                                                         : static_cast<int>(pick(256)) - 128);
  switch (pick(5)) {
    case 0: return static_cast<std::int32_t>(u32());
    case 1: return static_cast<std::int64_t>(pick(2) ? 32 + pick(4) : 256);
    case 2: return -static_cast<std::int64_t>(32 + pick(16));
    default: return static_cast<std::int64_t>(pick(81)) - 40;
  }
}
void random_flags(M13& m) {
  for (bool Status::* f : all_fields) {
    const unsigned s = pick(3);
    m.status.*f = s == 1u;
    m.unknown.*f = s == 2u;
  }
}

// G1-G3-aimed case on a v13 Machine.
void g_case(M13& m, I13& i) {
  m = M13{};
  m.mode1 = pick(3) == 0 ? mode1_13() : (pick(2) ? lab::v13::mode1_default : 0u);
  for (unsigned k = 0; k < 16; ++k) {
    m.r[k] = u32();
    m.x[k] = pick(4) == 0 ? static_cast<std::uint8_t>(u32()) : std::uint8_t{0};
  }
  random_flags(m);
  i = I13{};
  if (pick(2) == 0) {
    static const O13 o[] = {O13::ashift_r, O13::or_ashift_r, O13::ashift_i, O13::or_ashift_i,
                            O13::lshift_r, O13::or_lshift_r, O13::lshift_i, O13::rot_r};
    const O13 op = o[pick(8)];
    const bool imm = op == O13::ashift_i || op == O13::or_ashift_i || op == O13::lshift_i;
    const std::int64_t n = edge_n(imm);
    I13 c;
    c.op = op; c.rn = pick(16); c.rx = pick(16); c.ry = pick(16);
    if (pick(6) == 0) c.cond = static_cast<C13>(pick(7));
    if (pick(6) == 0) c.rn = c.rx;
    if (imm) c.imm = static_cast<std::uint32_t>(n) & 0xfffu;
    else m.r[c.ry] = static_cast<std::uint32_t>(n);
    if (c.rx != c.ry || imm) m.r[c.rx] = edge_x(n);
    if (!imm && pick(5) == 0) {  // as the cop of a branch (v0.10 *_r ops may be one)
      i.op = pick(3) == 0 ? O13::rts : O13::jump_pc6;
      i.cond = static_cast<C13>(pick(7));
      i.imm = i.op == O13::rts ? 0u : pick(64);
      i.cop = c.op; i.rn = c.rn; i.rx = c.rx; i.ry = c.ry;
      i.else_compute = i.cond != C13::always && pick(3) == 0;
      if (i.op == O13::jump_pc6 && i.cond != C13::always && !i.else_compute) i.delayed = false;
      else i.delayed = pick(4) == 0;
      m.pc = 0x100u + pick(64);
      if (i.op == O13::rts) m.pc_stack.push_back(0x300u);
    } else {
      i = c;
    }
  } else {
    static const O13 o[] = {O13::mf_mul_add, O13::mf_mul_sub, O13::mf_mul_addsub};
    i.op = o[pick(3)];
    i.rx = pick(4); i.ry = 4 + pick(4); i.rxa = 8 + pick(4); i.rya = 12 + pick(4);
    i.ra = pick(16); i.rs = pick(16);
    if (i.rs == i.ra) i.rs = (i.ra + 1u) % 16u;
    switch (pick(4)) {
      case 0: i.rn = i.rs; break;
      case 1: i.rn = pick(16); break;
      default: i.rn = i.ra; break;
    }
    auto bigv = [] { return (pick(2) ? 0x80000000u : 0u) | (pick(2) ? 0x7e967699u : 0x7f7fffffu - pick(1u << 20)); };
    for (const unsigned k : {i.rx, i.ry, i.rxa, i.rya}) {
      m.r[k] = (pick(2) ? 0x80000000u : 0u) | ((100u + pick(56)) << 23) | (u32() & 0x7fffffu);
      m.x[k] = pick(4) == 0 ? static_cast<std::uint8_t>(u32()) : std::uint8_t{0};
    }
    if (pick(4) != 0) { m.r[i.rx] = bigv(); m.r[i.ry] = bigv(); }
    if (pick(8) == 0) m.r[i.rx] = 0u;
  }
}

// v0.13 loop states: a condition loop (or a counter loop) on the loop stack,
// pc at e - 2, e - 1, e or elsewhere, the instruction a G op, MODIFY, DO UNTIL,
// or a plain compute. Step only (execute ignores the loop sequencing).
void loop_case(M13& m, I13& i) {
  g_case(m, i);
  if (pick(3) == 0) {
    i = I13{};
    switch (pick(3)) {
      case 0: i.op = O13::modify; i.ireg = pick(8); i.mreg = pick(8); m.i[i.ireg] = u32() & 0xffffu;
              m.m[i.mreg] = static_cast<std::uint32_t>(static_cast<int>(pick(9)) - 4); m.l[i.ireg] = pick(3) == 0 ? 4u : 0u;
              m.b[i.ireg] = m.i[i.ireg] - pick(4); break;
      case 1: i.op = O13::do_until; i.cond = static_cast<C13>(1 + pick(6)); i.imm = pick(3) == 0 ? pick(4) : 2u + pick(8); break;
      default: i.op = O13::pass_i32; i.rn = pick(16); i.rx = pick(16); break;
    }
  }
  const std::uint32_t b = 0x400u + pick(32);
  const std::uint32_t e = b + 2u + pick(6);
  lab::v13::Loop l;
  l.end = e;
  if (pick(4) == 0) l.remaining = 1u + pick(3);
  else { l.term = static_cast<C13>(1 + pick(6)); l.ending = pick(2) != 0; }
  m.loop_stack.clear(); m.pc_stack.clear();
  m.loop_stack.push_back(l);
  m.pc_stack.push_back(b);
  m.pending_slots = 0;
  switch (pick(4)) {
    case 0: m.pc = e - 2u; break;
    case 1: m.pc = e; break;
    case 2: m.pc = e - 1u; break;
    default: m.pc = b; break;
  }
  if (i.op == O13::rts || i.op == O13::jump_pc6) {  // no branch inside a loop body: the bare compute
    i.op = i.cop; i.cop = O13::nop; i.cond = C13::always; i.imm = 0u;
    i.delayed = false; i.else_compute = false;
  }
}


// ---- the H1-aimed family -----------------------------------------------------------------
// A F40 near the overflow bound: E in 126..129 with large or small significands, or 1e38.
std::uint64_t near_bound() {
  const std::uint64_t s = pick(2) ? std::uint64_t{0x80000000u} << 8 : 0u;
  switch (pick(5)) {
    case 0: return s | (std::uint64_t{0x7e967699u} << 8);                                 // 1e38
    case 1: return s | (std::uint64_t{252u + pick(3)} << 31) | (0x7fffffffu - pick(1u << 16));
    case 2: return s | (std::uint64_t{126u + pick(4)} << 31) | (0x7fffffffu - pick(1u << 16));
    case 3: return s | (std::uint64_t{126u + pick(4)} << 31) | pick(1u << 16);
    default: return s | (std::uint64_t{120u + pick(135)} << 31) | (u32() & 0x7fffffffu);
  }
}
void set40(M13& m, unsigned k, std::uint64_t w) {
  m.r[k] = static_cast<std::uint32_t>(w >> 8);
  m.x[k] = static_cast<std::uint8_t>(w & 0xffu);
}
void h_case(M13& m, I13& i) {
  m = M13{};
  m.mode1 = pick(5) == 0 ? lab::v13::mode1_v10 : (pick(4) == 0 ? mode1_13() : 0u);
  for (unsigned k = 0; k < 16; ++k) {
    m.r[k] = (pick(2) ? 0x80000000u : 0u) | ((100u + pick(56)) << 23) | (u32() & 0x7fffffu);
    m.x[k] = pick(4) == 0 ? static_cast<std::uint8_t>(u32()) : std::uint8_t{0};
  }
  if (pick(2) == 0) random_flags(m);
  I13 c;
  static const O13 o[] = {O13::mul_f32, O13::mf_mul_add, O13::mf_mul_sub, O13::mf_mul_addsub};
  c.op = o[pick(4)];
  if (c.op == O13::mul_f32) {
    c.rn = pick(16); c.rx = pick(16); c.ry = pick(16);
  } else {
    c.rx = pick(4); c.ry = 4 + pick(4); c.rxa = 8 + pick(4); c.rya = 12 + pick(4);
    c.ra = pick(16); c.rs = pick(16);
    if (c.rs == c.ra) c.rs = (c.ra + 1u) % 16u;
    switch (pick(4)) {
      case 0: c.rn = c.ra; break;
      case 1: c.rn = c.rs; break;
      default: c.rn = pick(16); break;
    }
    if (pick(6) == 0) m.r[c.rya] = 0x00000001u;  // ALU part outside the domain
  }
  set40(m, c.rx, near_bound());
  if (c.ry != c.rx) set40(m, c.ry, near_bound());
  if (pick(10) == 0) m.r[c.rx] = pick(2) ? 0x7f800000u : 0u;  // Inf / zero operand
  if (pick(4) == 0) c.cond = static_cast<C13>(pick(7));
  if (pick(4) == 0) {  // as the compute of a branch
    i = I13{};
    i.op = pick(3) == 0 ? O13::rts : (pick(4) == 0 ? O13::call_pc6 : O13::jump_pc6);
    i.cond = static_cast<C13>(pick(7));
    i.imm = i.op == O13::rts ? 0u : pick(64);
    i.cop = c.op; i.rn = c.rn; i.rx = c.rx; i.ry = c.ry; i.ra = c.ra; i.rs = c.rs; i.rxa = c.rxa; i.rya = c.rya;
    i.else_compute = i.cond != C13::always && pick(3) == 0;
    if (i.op == O13::jump_pc6 && i.cond != C13::always && !i.else_compute) i.delayed = false;
    else i.delayed = pick(4) == 0;
    m.pc = pick(4) == 0 ? pick(8) : 0x100u + pick(64);  // pc < 32: backward targets may leave [0, 2^24)
    if (i.op == O13::rts && pick(4) != 0) m.pc_stack.push_back(pick(4) == 0 ? 0xffffffu : 0x300u);
  } else {
    i = c;
  }
}

// ---- the independent H1 predicate ---------------------------------------------------------
bool is_mul(O13 op) {
  return op == O13::mul_f32 || op == O13::mf_mul_add || op == O13::mf_mul_sub || op == O13::mf_mul_addsub;
}
bool branch_op(O13 op) { return op == O13::rts || op == O13::jump_pc6 || op == O13::call_pc6; }
I13 ran_of(const I13& ins) {
  if (!branch_op(ins.op)) return ins;
  I13 k = ins;
  k.op = ins.cop;
  return k;
}
std::uint64_t w40(const M13& m, unsigned k) { return (std::uint64_t{m.r[k]} << 8) | m.x[k]; }
bool normal40(std::uint64_t w) {
  const unsigned e = static_cast<unsigned>((w >> 31) & 0xffu);
  return e >= 1u && e <= 254u;
}
// RN_32 of Sa * Sb * 2^(Ea + Eb - 316) is above (2 - 2^-31) * 2^127: the leading-bit exponent after
// rounding to 32 significant bits (ties to even) exceeds 127.
bool overflows(std::uint64_t a, std::uint64_t b) {
  const std::uint64_t sa = (a & 0x7fffffffu) | 0x80000000u, sb = (b & 0x7fffffffu) | 0x80000000u;
  const std::uint64_t p = sa * sb;  // in [2^62, 2^64)
  const int n = (p >> 63) != 0u ? 64 : 63;
  int lead = n - 1 + static_cast<int>((a >> 31) & 0xffu) + static_cast<int>((b >> 31) & 0xffu) - 316;
  const unsigned drop = static_cast<unsigned>(n - 32);
  std::uint64_t q = p >> drop;
  const std::uint64_t rem = p & ((std::uint64_t{1} << drop) - 1u), half = std::uint64_t{1} << (drop - 1u);
  if (rem > half || (rem == half && (q & 1u) != 0u)) ++q;
  if (q == (std::uint64_t{1} << 32)) ++lead;
  return lead > 127;
}
bool h1_case(const M13& m, const I13& ins) {
  if ((m.mode1 & lab::v13::mode1_rnd32) != 0u) return false;
  const I13 k = ran_of(ins);
  if (!is_mul(k.op)) return false;
  if (k.op != O13::mul_f32 && (k.rn == k.ra || (k.op == O13::mf_mul_addsub && k.rn == k.rs))) return false;
  if (k.rx >= 16u || k.ry >= 16u) return false;
  const std::uint64_t a = w40(m, k.rx), b = w40(m, k.ry);
  if (!normal40(a) || !normal40(b)) return false;  // zero products never overflow
  return overflows(a, b);
}

struct Counts { std::uint64_t ok = 0, err = 0, h1 = 0, h1_later = 0, h1_alu = 0, num_same = 0; };

// The expected v15 result of an H1 case, from lab::v14 only (see the header).
template <class Run>
E expect_h1(const M13& before, const I13& ins, M13& want, Counts& c, Run run14) {
  const I13 k = ran_of(ins);
  M13 s = before;
  s.r[k.rx] = 0x3f800000u; s.x[k.rx] = 0u;
  s.r[k.ry] = 0x3f800000u; s.x[k.ry] = 0u;
  M13 t = s;
  const E e = run14(t);
  if (e != E::ok) {
    want = before;
    if (e == E::unsupported_number) ++c.h1_alu;
    else ++c.h1_later;
    return e;
  }
  const bool neg = ((w40(before, k.rx) ^ w40(before, k.ry)) >> 39 & 1u) != 0u;
  // The multiplier operands get their values back unless the instruction wrote them (an ALU destination:
  // its value from the substituted run, the ALU inputs being other registers; or rn: the Inf below).
  const bool mf = k.op != O13::mul_f32;
  for (const unsigned r : {k.rx, k.ry}) {
    const bool alu_dest = mf && (r == k.ra || (k.op == O13::mf_mul_addsub && r == k.rs));
    if (!alu_dest) { t.r[r] = before.r[r]; t.x[r] = before.x[r]; }
  }
  t.r[k.rn] = neg ? 0xff800000u : 0x7f800000u;
  t.x[k.rn] = 0u;
  auto set = [&](bool Status::* f, bool v) { t.status.*f = v; t.unknown.*f = false; };
  set(&Status::mn, neg); set(&Status::mv, true); set(&Status::mu, false); set(&Status::mi, false);
  set(&Status::mvs, true);
  want = t;
  ++c.h1;
  return E::ok;
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 300000u;
  gen7::rng.seed(seed);
  Counts c;
  std::uint64_t with_unknown = 0, loops = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    M13 m13;
    I13 ins13;
    const unsigned kind = pick(10);
    if (kind <= 3u) {
      lab::v11::Machine m11;
      I ins;
      if (kind <= 1u) {
        lab::v10::Machine m10 = gen10::machine();
        lab::v10::Instruction j = gen10::instruction(pick(4) == 0);
        const bool as_cop = ref10::shifter(j.cop) && ref10::branch(j.op);
        const lab::v10::Op f = as_cop ? j.cop : j.op;
        if (ref10::shifter(f)) {
          gen10::operands(m10, j, f);
          if (pick(2) == 0) m10.loop_stack.clear();
          if (pick(2) == 0) m10.pending_slots = 0;
        } else if (j.op == lab::v10::Op::dm_load || j.op == lab::v10::Op::dm_store ||
                   ref9::new_op(ref10::to9(j).op)) {
          lab::v9::Machine t = ref10::to9(m10);
          lab::v9::Instruction k = ref10::to9(j);
          gen9::setup(t, k);
          m10 = ref10::from9(t, m10.status);
          j = ref10::from9(k);
        }
        if (j.op == lab::v10::Op::do_lce_r && j.rx < 16u && pick(2) == 0) m10.r[j.rx] = gen7::do_count();
        m11 = mt11::from10(m10, mode1());
        for (unsigned k = 0; k < 16; ++k)
          if (pick(4) == 0) m11.x[k] = static_cast<std::uint8_t>(u32());
        ins = mt11::from10(j);
      } else if (kind == 2u) {
        (void)targeted(m11, ins);
      } else {
        forms_case(m11, ins);
      }
      m13 = to13(to12(m11));
      ins13 = to13(ins);
      if (pick(3) == 0) {
        ++with_unknown;
        for (bool Status::* f : all_fields)
          if (pick(4) == 0) { m13.unknown.*f = true; m13.status.*f = false; }
      }
    } else if (kind <= 5u) {
      g_case(m13, ins13);
      ++with_unknown;
    } else if (kind <= 7u) {
      h_case(m13, ins13);
    } else {
      if (pick(2) == 0) {
        loop_case(m13, ins13);
      } else {  // an H1 case at a loop position (bare compute, as loop_case)
        h_case(m13, ins13);
        I13 keep = ins13;
        M13 regs = m13;
        loop_case(m13, ins13);
        m13.r = regs.r; m13.x = regs.x; m13.mode1 = regs.mode1;
        ins13 = ran_of(keep);
        ins13.delayed = false; ins13.else_compute = false; ins13.cop = O13::nop; ins13.imm = 0u;
      }
      ++with_unknown;
      ++loops;
    }
    bool bad = false;
    const bool h1 = h1_case(m13, ins13);
    // execute()
    {
      M13 a = m13, b = m13;
      const E e14 = lab::v14::execute(a, ins13);
      const E e15 = lab::v15::execute(b, ins13);
      if (e14 != E::unsupported_number || !h1) {
        if (e14 == E::unsupported_number) ++c.num_same;
        if (e15 != e14 || !(a == b)) bad = true;
        if (e14 != E::ok && !(a == m13)) bad = true;
        (e14 == E::ok ? c.ok : c.err)++;
      } else {
        M13 want;
        const E ew = expect_h1(m13, ins13, want, c, [&](M13& t) { return lab::v14::execute(t, ins13); });
        if (e15 != ew || !(b == want) || !(a == m13)) bad = true;
        (ew == E::ok ? c.ok : c.err)++;
      }
    }
    // step(): one stub13 word, decoded by lab::v13::decode for both.
    {
      M13 s = m13;
      s.pm[s.pc] = stub13::word(ins13);
      M13 a = s, b = s;
      const E t14 = lab::v14::step(a);
      const E t15 = lab::v15::step(b);
      if (t14 != E::unsupported_number || !h1) {
        if (t15 != t14 || !(a == b)) bad = true;
        if (t14 != E::ok && !(a == s)) bad = true;
        (t14 == E::ok ? c.ok : c.err)++;
      } else {
        M13 want;
        const E ew = expect_h1(s, ins13, want, c, [](M13& t) { return lab::v14::step(t); });
        if (t15 != ew || !(b == want) || !(a == s)) bad = true;
        (ew == E::ok ? c.ok : c.err)++;
      }
    }
    if (bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu kind %u op %u cop %u cond %u mode1 %08x h1 %d\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), kind,
                   static_cast<unsigned>(ins13.op), static_cast<unsigned>(ins13.cop),
                   static_cast<unsigned>(ins13.cond), m13.mode1, h1 ? 1 : 0);
      ++failures;
    }
    if (stub13::table().size() > 4096u) stub13::table().clear();
  }
  std::printf("seed %llu count %llu: ok rows %llu, error rows %llu, H1 lifted %llu, H1 with the ALU part rejected "
              "%llu, H1 with a later error %llu, unsupported_number kept %llu, with unknown flags %llu, loop states "
              "%llu\n",
              static_cast<unsigned long long>(seed), static_cast<unsigned long long>(count),
              static_cast<unsigned long long>(c.ok), static_cast<unsigned long long>(c.err),
              static_cast<unsigned long long>(c.h1), static_cast<unsigned long long>(c.h1_alu),
              static_cast<unsigned long long>(c.h1_later), static_cast<unsigned long long>(c.num_same),
              static_cast<unsigned long long>(with_unknown), static_cast<unsigned long long>(loops));
  if (count >= 100000u && (c.ok < count / 2 || c.err < count / 20 || c.h1 < 5000u || c.h1_alu < 100u ||
                           c.h1_later < 50u || c.num_same < 5000u)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  if (failures != 0) {
    std::fprintf(stderr, "machine.v15.extend: %d failure(s)\n", failures);
    return EXIT_FAILURE;
  }
  std::printf("machine.v15.extend: PASS\n");
  return EXIT_SUCCESS;
}
