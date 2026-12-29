// machine.v13.v12same: DOMAIN_V13 §6. For every Machine and instruction that
// lab::v12 executes without unsupported_number / unsupported_state, lab::v13
// agrees on error, registers (r and x), memory, pc, stacks and status, except
// the flags changed in DOMAIN_V13 §1: where v12 reports a flag unknown, v13 may
// write a known value (F3 for |n| >= 32, F4, F6, F8-F10), and the sv of ashift_r
// (F1 MM-002) may differ from v12's known value. v13 never reports a flag
// unknown that v12 knows, except sv of or_ashift_r (F2, n > 0) and of ashift_i /
// or_ashift_i (F2i, n > 0); where those stay known they equal v12. Where
// v12 returns `unsupported` for a form v0.13 adds (B1: jump_pc6 with a cop
// under a condition without ELSE; B3: conditional dm_load_post / dm_store_post)
// v13 may execute it; likewise a wild op value that v0.13 numbers as modify /
// do_until. Any v13 error must leave the Machine unchanged.
//
// Seeded random cases, through execute() and through step() (stub words): the
// machine.v12.v11same generators (gen10 forms and the v0.12-aimed families), a
// random canonical unknown set on a third of the cases, and a family aimed at
// the B1 / B3 neighbours. argv: seed count.
#include "check_v11.hpp"
#include "gen_v10.hpp"
#include "stub10.hpp"
#include "stub11.hpp"
#include "lab/contract_v12.hpp"
#include "lab/contract_v13.hpp"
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
bool unsup(E e) { return e == E::unsupported_number || e == E::unsupported_state; }

constexpr bool Status::* all_fields[22] = {
    &Status::az,  &Status::av,  &Status::an,  &Status::ac,  &Status::as,  &Status::ai,  &Status::af,  &Status::mn,
    &Status::mv,  &Status::mu,  &Status::mi,  &Status::aus, &Status::avs, &Status::aos, &Status::ais, &Status::mos,
    &Status::mvs, &Status::mus, &Status::mis, &Status::sv,  &Status::sz,  &Status::ss};

// §6 comparison of v12 result a and v13 result b; op = the compute that ran (op or cop).
bool agrees(const lab::v12::Machine& a, const lab::v13::Machine& b, Op op, std::uint64_t& changed) {
  lab::v13::Machine t = to13(a);
  // Loop records: v12 has no term / ending; every v12 loop is a counter loop.
  if (t.loop_stack.size() != b.loop_stack.size()) return false;
  for (std::size_t k = 0; k < t.loop_stack.size(); ++k)
    if (!(t.loop_stack[k] == b.loop_stack[k])) return false;
  // sv: ashift_r may change value (F1); or_ashift_r (F2, n > 0), ashift_i and or_ashift_i (F2i, n > 0)
  // may become unknown, but where they stay known they equal v12.
  const bool sv_value_free = op == Op::ashift_r;
  const bool sv_may_unknown = op == Op::or_ashift_r || op == Op::ashift_i || op == Op::or_ashift_i;
  bool diff = false;
  for (bool Status::* f : all_fields) {
    const bool sv = f == &Status::sv;
    if (a.unknown.*f) {
      if (b.unknown.*f != a.unknown.*f || b.status.*f != a.status.*f) diff = true;
      t.status.*f = b.status.*f; t.unknown.*f = b.unknown.*f;  // F3-F10: unknown -> known allowed
      continue;
    }
    if (b.unknown.*f && !(sv && sv_may_unknown)) return false;  // v13 never loses a known flag (F2, F2i aside)
    if (sv && (sv_value_free || (sv_may_unknown && b.unknown.*f))) {
      if (b.status.*f != a.status.*f || b.unknown.*f) diff = true;
      t.status.*f = b.status.*f; t.unknown.*f = b.unknown.*f;
    }
  }
  if (diff) ++changed;
  return t == b;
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
bool new_form(const I& i) {
  // Op values past v0.12's list are v0.13's modify / do_until (gen10 draws wild op values).
  if (static_cast<unsigned>(i.op) > static_cast<unsigned>(Op::mode1_store)) return true;
  if (i.cond == lab::v11::Cond::always) return false;
  if (i.op == Op::dm_load_post || i.op == Op::dm_store_post) return true;
  return i.op == Op::jump_pc6 && i.cop != Op::nop && !i.else_compute && !i.delayed;
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 250000u;
  gen7::rng.seed(seed);
  std::uint64_t agree_rows = 0, changed = 0, new_rows = 0, both_unsup = 0, with_unknown = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    lab::v11::Machine m11;
    I ins;
    const unsigned kind = pick(5);
    if (kind <= 1u) {
      lab::v10::Machine m10 = gen10::machine();
      lab::v10::Instruction j = gen10::instruction(pick(4) == 0);
      {  // gen10 setup, as machine.v10.random does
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
      }
      m11 = mt11::from10(m10, mode1());
      for (unsigned k = 0; k < 16; ++k)
        if (pick(4) == 0) m11.x[k] = static_cast<std::uint8_t>(u32());
      ins = mt11::from10(j);
    } else if (kind <= 3u) {
      (void)targeted(m11, ins);
    } else {
      forms_case(m11, ins);
    }
    lab::v12::Machine m12 = to12(m11);
    if (pick(3) == 0) {  // a random canonical unknown set
      ++with_unknown;
      for (bool Status::* f : all_fields)
        if (pick(4) == 0) { m12.unknown.*f = true; m12.status.*f = false; }
    }
    const lab::v13::Machine m13 = to13(m12);
    const lab::v13::Instruction ins13 = to13(ins);
    const Op ran = (ins.op == Op::rts || ins.op == Op::jump_pc6 || ins.op == Op::call_pc6) ? ins.cop : ins.op;
    lab::v12::Machine a = m12;
    lab::v13::Machine b = m13;
    const E e12 = lab::v12::execute(a, ins);
    const E e13 = lab::v13::execute(b, ins13);
    lab::v12::Machine s12 = m12;
    lab::v13::Machine s13 = m13;
    s12.pm[s12.pc] = stub11::word(ins);
    s13.pm[s13.pc] = stub13::word(ins13);
    const lab::v13::Machine s13_before = s13;
    const E t12 = lab::v12::step(s12);
    const E t13 = lab::v13::step(s13);
    bool bad = false;
    struct Row { E e12, e13; const lab::v12::Machine* x12; const lab::v13::Machine* x13; const lab::v13::Machine* before; };
    const Row rows[2] = {{e12, e13, &a, &b, &m13}, {t12, t13, &s12, &s13, &s13_before}};
    const bool is_new = e12 == E::unsupported && new_form(ins);
    for (const Row& r : rows) {
      if (!unsup(r.e12) && !is_new) {
        if (r.e12 != r.e13) bad = true;
        // For step() the pm words differ (stub11 vs stub13 tables): compare without pm.
        lab::v12::Machine x = *r.x12;
        lab::v13::Machine y = *r.x13;
        x.pm.clear(); y.pm.clear();
        if (r.e12 == E::ok && !agrees(x, y, ran, changed)) bad = true;
        if (r.e12 != E::ok) {
          lab::v13::Machine z = *r.before;
          z.pm.clear();
          if (!(y == z)) bad = true;
        }
      } else if (r.e13 != E::ok && !(*r.x13 == *r.before)) {
        bad = true;  // v13 error must be atomic
      }
    }
    if (is_new) ++new_rows;
    else if (!unsup(e12)) ++agree_rows;
    else ++both_unsup;
    if (bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu kind %u op %u cop %u cond %u mode1 %08x: execute v12 %s v13 %s; "
                   "step v12 %s v13 %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), kind,
                   static_cast<unsigned>(ins.op), static_cast<unsigned>(ins.cop), static_cast<unsigned>(ins.cond),
                   m11.mode1, mt11::name(e12), mt11::name(e13), mt11::name(t12), mt11::name(t13));
      ++failures;
    }
    if (stub11::table().size() > 4096u) stub11::table().clear();
    if (stub13::table().size() > 4096u) stub13::table().clear();
  }
  std::printf("seed %llu count %llu: v12-domain rows %llu (flag changes %llu), new-form rows %llu, "
              "v12-rejected %llu, with unknown flags %llu\n",
              static_cast<unsigned long long>(seed), static_cast<unsigned long long>(count),
              static_cast<unsigned long long>(agree_rows), static_cast<unsigned long long>(changed),
              static_cast<unsigned long long>(new_rows), static_cast<unsigned long long>(both_unsup),
              static_cast<unsigned long long>(with_unknown));
  if (count >= 100000u && (agree_rows < count / 4 || changed < 1000u || new_rows < 1000u)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  if (failures != 0) {
    std::fprintf(stderr, "machine.v13.v12same: %d failure(s)\n", failures);
    return EXIT_FAILURE;
  }
  std::printf("machine.v13.v12same: PASS\n");
  return EXIT_SUCCESS;
}
