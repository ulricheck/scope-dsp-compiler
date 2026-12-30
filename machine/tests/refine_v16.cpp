// machine.v16.refine: lab::v16 against lab::v15 (DOMAIN_V16 §1 "v0.15 relation", §3).
// For every Machine and v0.15 instruction (mapped to the v0.16 types), through execute() and step():
//  - if the instruction involves none of S1 / F1 (no mul_ssfr outside the v0.15 domain, no shifter
//    op that runs), v16 returns v15's error and a bit-identical Machine;
//  - mul_ssfr (standalone, conditional, as a branch compute) where v15 returns unsupported_number
//    and the operands are not (a): the expected v16 result is derived from lab::v15 alone: v15 runs
//    the same instruction with both operands replaced by 0 (a product in the domain), and on ok rn
//    gets R of the independent formula (round half to even of p / 2^31), mn = R < 0 (mv = mu = mi = 0
//    as for any in-domain product); a v15 error of the substituted run is the expected error;
//  - a shifter op: whether it ran is probed by running v15 with sz unknown before (v15 never reads
//    sz; every v15 shifter write of sz is known); the expected v16 Machine is v15's, with sz unknown
//    (status.sz = 0, unknown.sz = 1) if it ran, except btst_r / btst_i (v15's sz: DOMAIN_V10 §4, and F5
//    for btst_r outside 0..127, ruling R16-1).
// The generators are machine.v15.extend's (copied: gen10 forms, the v0.12-aimed families, B1 / B3
// neighbours, the G and H families, v0.13 loop states) plus an SSFR-aimed and a shifter-aimed family
// with random flags. Never reads oracle files. argv: seed count.
#include "check_v11.hpp"
#include "gen_v10.hpp"
#include "stub10.hpp"
#include "stub11.hpp"
#include "lab/contract_v12.hpp"
#include "lab/contract_v13.hpp"
#include "lab/contract_v14.hpp"
#include "lab/contract_v15.hpp"
#include "stub13.hpp"
#include "lab/contract_v16.hpp"
#include "check_v16.hpp"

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

bool branch_op(O13 op) { return op == O13::rts || op == O13::jump_pc6 || op == O13::call_pc6; }
I13 ran_of(const I13& ins) {
  if (!branch_op(ins.op)) return ins;
  I13 k = ins;
  k.op = ins.cop;
  return k;
}

// ---- the S1 / F1-aimed families -----------------------------------------------------------
// An SSFR pair in a random DOMAIN_V2 region (in, a, b, c, b and c).
void ssfr_pair(std::uint32_t& x, std::uint32_t& y) {
  switch (pick(6)) {
    case 0: x = u32(); y = u32(); break;
    case 1: x = y = 0x80000000u; break;  // (a)
    case 2: {  // a tie: 2^a u * 2^(30 - a) v, u, v odd
      const unsigned a = pick(31);
      const std::uint32_t ulim = (1u << (31u - a)) - 1u, vlim = a == 30u ? 0x7fffffffu : (1u << (1u + a)) - 1u;
      std::int64_t u = static_cast<std::int64_t>((u32() % ulim) | 1u), v = static_cast<std::int64_t>((u32() % vlim) | 1u);
      if (pick(4) == 0) u = v = 1;
      if (pick(2)) u = -u;
      if (pick(2)) v = -v;
      x = static_cast<std::uint32_t>(static_cast<std::int32_t>(u * (std::int64_t{1} << a)));
      y = static_cast<std::uint32_t>(static_cast<std::int32_t>(v * (std::int64_t{1} << (30u - a))));
      break;
    }
    default: {  // (c): |p| < 2^31
      const unsigned a = 1u + pick(30);
      x = u32() >> (32u - a);
      y = u32() >> (a + 1u);
      if (pick(2)) x = 0u - x;
      if (pick(2)) y = 0u - y;
      break;
    }
  }
}
void ssfr_case(M13& m, I13& i) {
  m = M13{};
  m.mode1 = pick(3) == 0 ? mode1_13() : 0x000014FCu;
  for (unsigned k = 0; k < 16; ++k) {
    m.r[k] = u32();
    m.x[k] = pick(4) == 0 ? static_cast<std::uint8_t>(u32()) : std::uint8_t{0};
  }
  random_flags(m);
  I13 c;
  c.op = O13::mul_ssfr; c.rn = pick(16); c.rx = pick(16); c.ry = pick(16);
  if (pick(10) == 0) c.rx = 16u + pick(4);  // bad_register before the domain
  std::uint32_t x = 0, y = 0;
  ssfr_pair(x, y);
  if (c.rx < 16u) m.r[c.rx] = x;
  if (c.ry != c.rx) m.r[c.ry] = y;
  if (pick(4) == 0) c.cond = static_cast<C13>(pick(7));
  if (pick(4) == 0) {
    i = I13{};
    i.op = pick(3) == 0 ? O13::rts : (pick(4) == 0 ? O13::call_pc6 : O13::jump_pc6);
    i.cond = static_cast<C13>(pick(7));
    i.imm = i.op == O13::rts ? 0u : pick(64);
    i.cop = c.op; i.rn = c.rn; i.rx = c.rx; i.ry = c.ry;
    i.else_compute = i.cond != C13::always && pick(3) == 0;
    if (i.op == O13::jump_pc6 && i.cond != C13::always && !i.else_compute) i.delayed = false;
    else i.delayed = pick(4) == 0;
    m.pc = pick(4) == 0 ? pick(8) : 0x100u + pick(64);
    if (i.op == O13::rts && pick(4) != 0) m.pc_stack.push_back(pick(4) == 0 ? 0xffffffu : 0x300u);
    if (pick(6) == 0) m.pending_slots = 1u + pick(2);
  } else {
    i = c;
  }
}
// Every shifter op (btst included), r / i forms, standalone, conditional or a branch compute, with
// random flags (sz known 0 / 1 or unknown).
void shift_case(M13& m, I13& i) {
  m = M13{};
  m.mode1 = pick(3) == 0 ? mode1_13() : 0u;
  for (unsigned k = 0; k < 16; ++k) m.r[k] = pick(5) == 0 ? 0u : u32();
  random_flags(m);
  I13 c;
  const bool imm = pick(3) == 0;
  const unsigned base = static_cast<unsigned>(imm ? O13::lshift_i : O13::lshift_r);
  c.op = static_cast<O13>(base + pick(15));
  c.rn = pick(16); c.rx = pick(16); c.ry = pick(16);
  const O13 b = static_cast<O13>(static_cast<unsigned>(c.op) - base + static_cast<unsigned>(O13::lshift_r));
  const bool field = b >= O13::fdep_r;
  const bool bit = b >= O13::bclr_r && b <= O13::btst_r;
  std::uint32_t operand = 0;
  if (field) {
    const unsigned len = pick(8) == 0 ? pick(64) : 1u + pick(32), bt = pick(8) == 0 ? pick(64) : pick(33u - (len > 32u ? 32u : len));
    operand = (len << 6) | bt;
  } else if (bit) {
    operand = pick(4) == 0 ? u32() : pick(8) == 0 ? static_cast<std::uint32_t>(-static_cast<int>(1u + pick(140))) : pick(140);
  } else {
    operand = pick(5) == 0 ? u32() : static_cast<std::uint32_t>(static_cast<int>(pick(81)) - 40);
  }
  if (imm) {
    if (field) c.imm = operand & 0xfffu;
    else c.imm = static_cast<std::uint32_t>(static_cast<std::int8_t>(operand & 0xffu)) & 0xfffu;
    if (pick(10) == 0) c.imm = u32() & 0xfffu;  // DATAEX mismatches -> unsupported
  } else {
    m.r[c.ry] = operand;
  }
  if (b == O13::btst_r) c.rn = 0;
  if (pick(4) == 0) c.cond = static_cast<C13>(pick(7));
  if (!imm && pick(4) == 0) {
    i = I13{};
    i.op = pick(3) == 0 ? O13::rts : (pick(4) == 0 ? O13::call_pc6 : O13::jump_pc6);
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
}

// ---- the expected v16 result from lab::v15 -------------------------------------------------
bool shifter(O13 op) { return op >= O13::lshift_r && op <= O13::fext_se_i; }
bool btst(O13 op) { return op == O13::btst_r || op == O13::btst_i; }

// Independent SSFR reference (as machine.v16.ssfr): floor(p / 2^31), round half to even.
struct Ref { bool ok; std::uint32_t r; };
Ref ssfr_ref(std::uint32_t xb, std::uint32_t yb) {
  const std::int64_t p = std::int64_t{static_cast<std::int32_t>(xb)} * std::int64_t{static_cast<std::int32_t>(yb)};
  const std::int64_t d = std::int64_t{1} << 31;
  std::int64_t q = p / d, rem = p % d;
  if (rem < 0) { rem += d; q -= 1; }
  if (rem > d / 2 || (rem == d / 2 && (q & 1) != 0)) q += 1;
  if (q > 0x7fffffffLL || q < -0x80000000LL) return {false, 0u};
  return {true, static_cast<std::uint32_t>(static_cast<std::int32_t>(q))};
}

struct Counts {
  std::uint64_t ok = 0, err = 0, same = 0, ssfr_lifted = 0, ssfr_later = 0, ssfr_a = 0, sz_unknown = 0,
                btst_known = 0, btst_outside = 0, shift_skipped = 0;
};

// The expected v16 outcome (error, Machine as v13 type) of running `run15` semantics on `before`.
template <class Run>
E expect(const M13& before, const I13& ins, M13& want, Counts& c, Run run15) {
  M13 a = before;
  const E e15 = run15(a, ins);
  const I13 k = ran_of(ins);
  // S1: a v15-rejected SSFR product outside (a).
  if (e15 == E::unsupported_number && k.op == O13::mul_ssfr && k.rx < 16u && k.ry < 16u) {
    const Ref r = ssfr_ref(before.r[k.rx], before.r[k.ry]);
    if (!r.ok) { ++c.ssfr_a; want = before; return e15; }
    M13 s = before;
    s.r[k.rx] = 0u; s.r[k.ry] = 0u;
    M13 t = s;
    const E es = run15(t, ins);
    if (es != E::ok) { ++c.ssfr_later; want = before; return es; }
    t.r[k.rx] = before.r[k.rx]; t.r[k.ry] = before.r[k.ry];
    t.r[k.rn] = r.r; t.x[k.rn] = 0u;
    t.status.mn = (r.r >> 31) != 0u; t.unknown.mn = false;
    ++c.ssfr_lifted;
    want = t;
    return E::ok;
  }
  want = a;
  if (e15 != E::ok || !shifter(k.op)) { ++c.same; return e15; }
  // F1: did the shifter run? v15 with sz unknown before (v15 never reads sz) makes it known iff it ran.
  M13 p = before;
  p.status.sz = false; p.unknown.sz = true;
  const E ep = run15(p, ins);
  if (ep != E::ok) { std::fprintf(stderr, "FAIL probe error\n"); ++failures; return e15; }
  if (p.unknown.sz) { ++c.shift_skipped; return e15; }
  if (btst(k.op)) {
    const std::int64_t pos = k.op == O13::btst_i ? static_cast<std::int8_t>(k.imm & 0xffu)
                                                 : static_cast<std::int32_t>(before.r[k.ry]);
    // v15's sz in both cases (DOMAIN_V10 §4 inside 0..127; F5 sz = 1 known outside, ruling R16-1).
    ++(pos >= 0 && pos <= 127 ? c.btst_known : c.btst_outside);
    return e15;
  }
  ++c.sz_unknown;
  want.status.sz = false;
  want.unknown.sz = true;
  return e15;
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 300000u;
  gen7::rng.seed(seed);
  Counts c;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    M13 m13;
    I13 ins13;
    const unsigned kind = pick(14);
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
      if (pick(3) == 0)
        for (bool Status::* f : all_fields)
          if (pick(4) == 0) { m13.unknown.*f = true; m13.status.*f = false; }
    } else if (kind <= 5u) {
      g_case(m13, ins13);
    } else if (kind == 6u) {
      h_case(m13, ins13);
    } else if (kind == 7u) {
      loop_case(m13, ins13);
    } else if (kind <= 10u) {
      ssfr_case(m13, ins13);
    } else {
      shift_case(m13, ins13);
    }
    bool bad = false;
    // execute()
    {
      M13 want;
      const E ew = expect(m13, ins13, want, c, [](M13& t, const I13& i) { return lab::v15::execute(t, i); });
      lab::v16::Machine b = mt16::from13(m13);
      const E e16 = lab::v16::execute(b, mt16::from13(ins13));
      if (e16 != ew || !(b == mt16::from13(want))) bad = true;
      if (ew != E::ok && !(want == m13)) bad = true;
      (ew == E::ok ? c.ok : c.err)++;
    }
    // step(): one stub13 word; v15 decodes it with lab::v13::decode, v16 with the v13 adapter.
    {
      M13 s = m13;
      s.pm[s.pc] = stub13::word(ins13);
      M13 want;
      const E ew = expect(s, ins13, want, c, [](M13& t, const I13&) { return lab::v15::step(t); });
      lab::v16::Machine b = mt16::from13(s);
      const E t16 = lab::v16::step(b);
      if (t16 != ew || !(b == mt16::from13(want))) bad = true;
      (ew == E::ok ? c.ok : c.err)++;
    }
    if (bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu kind %u op %u cop %u cond %u mode1 %08x\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), kind,
                   static_cast<unsigned>(ins13.op), static_cast<unsigned>(ins13.cop),
                   static_cast<unsigned>(ins13.cond), m13.mode1);
      ++failures;
    }
    if (stub13::table().size() > 4096u) stub13::table().clear();
  }
  std::printf("seed %llu count %llu: ok rows %llu, error rows %llu, identical %llu, SSFR lifted %llu, SSFR with a "
              "later error %llu, SSFR (a) kept %llu, sz unknown %llu, btst sz known %llu, btst outside 0..127 %llu, "
              "shifter skipped %llu\n",
              static_cast<unsigned long long>(seed), static_cast<unsigned long long>(count),
              static_cast<unsigned long long>(c.ok), static_cast<unsigned long long>(c.err),
              static_cast<unsigned long long>(c.same), static_cast<unsigned long long>(c.ssfr_lifted),
              static_cast<unsigned long long>(c.ssfr_later), static_cast<unsigned long long>(c.ssfr_a),
              static_cast<unsigned long long>(c.sz_unknown), static_cast<unsigned long long>(c.btst_known),
              static_cast<unsigned long long>(c.btst_outside), static_cast<unsigned long long>(c.shift_skipped));
  if (count >= 100000u && (c.ok < count / 2 || c.err < count / 20 || c.ssfr_lifted < count / 20 ||
                           c.ssfr_later < 100u || c.ssfr_a < 1000u || c.sz_unknown < count / 10 ||
                           c.btst_known < 1000u || c.btst_outside < 500u || c.shift_skipped < 500u)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  if (failures != 0) {
    std::fprintf(stderr, "machine.v16.refine: %d failure(s)\n", failures);
    return EXIT_FAILURE;
  }
  std::printf("machine.v16.refine: PASS\n");
  return EXIT_SUCCESS;
}
