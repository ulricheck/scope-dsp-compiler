// machine.v14.refine: DOMAIN_V14 §5. For every Machine and instruction,
// lab::v14 refines lab::v13: the same error; on an error both leave the
// Machine unchanged; on success the same registers (r and x), memory, pc,
// loop / pc stacks, pending state and mode, unknown_v14 ⊆ unknown_v13, every
// flag v13 knows has the same value in v14, and any difference is confined to
// the G1-G3 flags: sv of or_ashift_r / ashift_i / or_ashift_i (G1, G2), and
// mn mv mu mi mvs (and mus mis, see NOTES_V14.md R14-1) of a mf_mul_* (G3).
// Every G1 / G2 / G3 difference is also checked to be the v0.14 value
// (independent 64-bit sv reference; mn = sign of the product, mv = 1,
// mu = mi = 0, mvs = 1, mus / mis = their value before).
//
// Seeded random cases through execute() and through step() (stub words; the
// v14 decode is lab::v13::decode, so one stub13 word serves both): the
// machine.v13.v12same generators (gen10 forms, the v0.12-aimed families, the
// B1 / B3 neighbours, copied below), a family aimed at G1-G3, and v0.13 loop
// states (condition loops at e - 2 and e, MODIFY, DO UNTIL); a random
// canonical unknown set on a third of the cases. Never reads oracle files.
// argv: seed count.
#include "check_v11.hpp"
#include "gen_v10.hpp"
#include "stub10.hpp"
#include "stub11.hpp"
#include "lab/contract_v12.hpp"
#include "lab/contract_v13.hpp"
#include "lab/contract_v14.hpp"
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

// Independent sv reference (DOMAIN_V14 G1, G2 = F1): 64-bit arithmetic.
bool sv_ref(std::uint32_t x, std::int64_t n) {
  if (n <= 0) return false;
  if (n >= 32) return x != 0u;
  const std::int64_t p = static_cast<std::int64_t>(static_cast<std::int32_t>(x)) * (std::int64_t{1} << n);
  return p < -(std::int64_t{1} << 31) || p >= (std::int64_t{1} << 31);
}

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

struct Counts { std::uint64_t ok = 0, err = 0, g1 = 0, g3 = 0; };

bool is_g12(O13 op) { return op == O13::or_ashift_r || op == O13::ashift_i || op == O13::or_ashift_i; }
bool is_g3(O13 op) { return op == O13::mf_mul_add || op == O13::mf_mul_sub || op == O13::mf_mul_addsub; }

// DOMAIN_V14 §5 refinement of v13 result a by v14 result b from Machine `before`.
bool refines(const M13& before, const M13& a, const M13& b, const I13& ins, Counts& c) {
  const bool branch = ins.op == O13::rts || ins.op == O13::jump_pc6 || ins.op == O13::call_pc6;
  const I13 ran = [&] {
    if (!branch) return ins;
    I13 k = ins;
    k.op = ins.cop;
    return k;
  }();
  M13 t = b;
  bool g1 = false, g3 = false;
  for (bool Status::* f : all_fields) {
    if (!(a.unknown.*f)) {
      if (b.unknown.*f || b.status.*f != a.status.*f) return false;  // a known v13 bit changed or lost
      continue;
    }
    if (b.unknown.*f) continue;  // both unknown (canonical status 0 checked by t == a below)
    // v13 unknown, v14 known: only the G1-G3 flags, with the v0.14 value.
    if (f == &Status::sv && is_g12(ran.op)) {
      const bool imm = ran.op != O13::or_ashift_r;
      const std::int64_t n = imm ? static_cast<std::int8_t>(ran.imm & 0xffu)
                                 : static_cast<std::int64_t>(static_cast<std::int32_t>(before.r[ran.ry]));
      if (b.status.sv != sv_ref(before.r[ran.rx], n)) return false;
      g1 = true;
    } else if (is_g3(ran.op) && (f == &Status::mn || f == &Status::mv || f == &Status::mu || f == &Status::mi ||
                                 f == &Status::mvs || f == &Status::mus || f == &Status::mis)) {
      const bool neg = ((before.r[ran.rx] ^ before.r[ran.ry]) & 0x80000000u) != 0u;
      bool want = false;
      if (f == &Status::mn) want = neg;
      else if (f == &Status::mv || f == &Status::mvs) want = true;
      else if (f == &Status::mus || f == &Status::mis) {
        if (before.unknown.*f) return false;  // unknown before stays unknown
        want = before.status.*f;               // unchanged (mu = mi = 0 contribute 0)
      }
      if (b.status.*f != want) return false;
      g3 = true;
    } else {
      return false;
    }
    t.status.*f = a.status.*f; t.unknown.*f = a.unknown.*f;
  }
  if (g1) ++c.g1;
  if (g3) ++c.g3;
  return t == a;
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
    const unsigned kind = pick(8);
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
      if (pick(3) == 0) {  // a random canonical unknown set
        ++with_unknown;
        for (bool Status::* f : all_fields)
          if (pick(4) == 0) { m13.unknown.*f = true; m13.status.*f = false; }
      }
    } else if (kind <= 5u) {
      g_case(m13, ins13);
      ++with_unknown;
    } else {
      loop_case(m13, ins13);
      ++with_unknown;
      ++loops;
    }
    bool bad = false;
    // execute()
    {
      M13 a = m13, b = m13;
      const E e13 = lab::v13::execute(a, ins13);
      const E e14 = lab::v14::execute(b, ins13);
      if (e13 != e14) bad = true;
      else if (e13 != E::ok) { ++c.err; if (!(a == m13) || !(b == m13)) bad = true; }
      else { ++c.ok; if (!refines(m13, a, b, ins13, c)) bad = true; }
    }
    // step(): one stub13 word, decoded by lab::v13::decode for both.
    {
      M13 s = m13;
      s.pm[s.pc] = stub13::word(ins13);
      M13 a = s, b = s;
      const E t13 = lab::v13::step(a);
      const E t14 = lab::v14::step(b);
      if (t13 != t14) bad = true;
      else if (t13 != E::ok) { ++c.err; if (!(a == s) || !(b == s)) bad = true; }
      else { ++c.ok; if (!refines(s, a, b, ins13, c)) bad = true; }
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
  std::printf("seed %llu count %llu: ok rows %llu, error rows %llu, G1/G2 sv refined %llu, G3 refined %llu, "
              "with unknown flags %llu, loop states %llu\n",
              static_cast<unsigned long long>(seed), static_cast<unsigned long long>(count),
              static_cast<unsigned long long>(c.ok), static_cast<unsigned long long>(c.err),
              static_cast<unsigned long long>(c.g1), static_cast<unsigned long long>(c.g3),
              static_cast<unsigned long long>(with_unknown), static_cast<unsigned long long>(loops));
  if (count >= 100000u && (c.ok < count / 2 || c.err < count / 20 || c.g1 < 1000u || c.g3 < 1000u)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  if (failures != 0) {
    std::fprintf(stderr, "machine.v14.refine: %d failure(s)\n", failures);
    return EXIT_FAILURE;
  }
  std::printf("machine.v14.refine: PASS\n");
  return EXIT_SUCCESS;
}
