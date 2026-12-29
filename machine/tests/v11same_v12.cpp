// machine.v12.v11same: DOMAIN_V12 §5. For every Machine with unknown all false
// and every instruction, lab::v12 and lab::v11 agree on error, registers (r and
// x), memory, status and every other field wherever v0.11 returns something
// other than unsupported_number / unsupported_state; and then v12's unknown
// stays all false. Where v0.11 returns one of those two, v12 may differ (a
// lifted case), but an error must leave the Machine unchanged.
//
// Seeded random cases, through execute() and through step() (stub words):
//  - 1/2 gen10 instructions (every v0.10 form, edge-aimed shifter, DAG and
//    branch operands, wild fields), converted, with MODE1 = mode1_v10,
//    mode1_default or 0 and random extension bytes;
//  - 1/2 cases aimed at the v0.12 lifted bounds (L1-L10 and their "not lifted"
//    neighbours): zero sums, -0 products, overflowing products with rn = ra / rs,
//    FIX / TRUNC near +-2^31 and of -1 < v < 0, shifts by |n| near 32, bit
//    positions near 0 / 127, field values over the V10 edge, Type 3 M = +-L,
//    Type 4 with L != 0, I7. Both MODE1 RND32 values.
// A coverage guard requires lifted outcomes (v11 rejects, v12 ok) per family
// and v0.11-in-domain rows. argv: seed count.
#include "check_v11.hpp"
#include "gen_v10.hpp"
#include "stub10.hpp"
#include "stub11.hpp"
#include "lab/contract_v12.hpp"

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
bool same(const lab::v11::Machine& a, const lab::v12::Machine& b) { return to12(a) == b; }
bool v11_unsupported(E e) { return e == E::unsupported_number || e == E::unsupported_state; }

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

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen7::rng.seed(seed);
  std::uint64_t lifted[F_N] = {}, agree[F_N] = {}, both_unsup = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    lab::v11::Machine m11;
    I ins;
    Family fam = F_GEN;
    if (pick(2) == 0) {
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
    } else {
      fam = targeted(m11, ins);
    }
    const lab::v12::Machine m12 = to12(m11);
    // execute()
    lab::v11::Machine a = m11;
    lab::v12::Machine b = m12;
    const E e11 = lab::v11::execute(a, ins);
    const E e12 = lab::v12::execute(b, ins);
    // step() from pc (stub word), the same instruction
    lab::v11::Machine s11 = m11;
    lab::v12::Machine s12 = m12;
    const std::uint64_t w = stub11::word(ins);
    s11.pm[s11.pc] = w;
    s12.pm[s12.pc] = w;
    const E t11 = lab::v11::step(s11);
    const E t12 = lab::v12::step(s12);
    const lab::v12::Machine* b12p = &m12;
    lab::v12::Machine s12_before = m12;
    s12_before.pm[s12_before.pc] = w;
    bool bad = false;
    using Row = std::tuple<E, E, const lab::v11::Machine*, const lab::v12::Machine*, const lab::v12::Machine*>;
    const Row rows[2] = {Row{e11, e12, &a, &b, b12p}, Row{t11, t12, &s11, &s12, &s12_before}};
    for (const auto& [ev11, ev12, x11, x12, b12] : rows) {
      if (!v11_unsupported(ev11)) {
        if (ev11 != ev12 || !same(*x11, *x12)) bad = true;
      } else if (ev12 != E::ok && !(*x12 == *b12)) {
        bad = true;  // v12 error must be atomic
      }
    }
    {  // DOMAIN_V12 §2: the *_i shifter forms are never lifted (standalone or as a cop).
      const unsigned lo = static_cast<unsigned>(Op::lshift_i), hi = static_cast<unsigned>(Op::fext_se_i);
      const unsigned o = static_cast<unsigned>(ins.op);
      if (v11_unsupported(e11) && o >= lo && o <= hi && (e12 != e11 || t12 != t11)) bad = true;
    }
    if (!v11_unsupported(e11)) ++agree[fam];
    else if (e12 == E::ok) ++lifted[fam];
    else ++both_unsup;
    if (bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu family %s op %u cop %u mode1 %08x: execute v11 %s v12 %s; "
                   "step v11 %s v12 %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), family_name[fam],
                   static_cast<unsigned>(ins.op), static_cast<unsigned>(ins.cop), m11.mode1, mt11::name(e11),
                   mt11::name(e12), mt11::name(t11), mt11::name(t12));
      ++failures;
    }
    if (stub11::table().size() > 4096u) stub11::table().clear();
  }
  std::printf("seed %llu count %llu; v11-domain rows / lifted rows per family:", static_cast<unsigned long long>(seed),
              static_cast<unsigned long long>(count));
  bool cover = true;
  for (unsigned f = 0; f < F_N; ++f) {
    std::printf(" %s=%llu/%llu", family_name[f], static_cast<unsigned long long>(agree[f]),
                static_cast<unsigned long long>(lifted[f]));
    if (count >= 100000u && (agree[f] < 500u || lifted[f] < 200u)) cover = false;
  }
  std::printf(" both-rejected=%llu\n", static_cast<unsigned long long>(both_unsup));
  if (!cover) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  if (failures != 0) {
    std::fprintf(stderr, "machine.v12.v11same: %d failure(s)\n", failures);
    return EXIT_FAILURE;
  }
  std::printf("machine.v12.v11same: PASS\n");
  return EXIT_SUCCESS;
}
