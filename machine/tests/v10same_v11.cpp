// machine.v11.v10same: with MODE1 RND32 = 1 and all x = 0, lab::v11 behaves
// exactly as lab::v10 (DOMAIN_V11 §2 "a v0.10 run is a v0.11 run with this
// value", D-033 regression requirement). Seeded random v0.10 instructions
// (gen10: every v0.10 form, edge-aimed float, shifter, DAG and branch
// operands, wild fields) on random machines, through execute() and step();
// the error and the v0.10 projection (r, status, every other field but pm)
// must agree, mode1 must be unchanged, and every x must be 0 afterwards except
// the register a FLOAT wrote.
//
// Half of the cases use mode1 = 0x00010000 exactly; the other half also set
// random carried bits (DOMAIN_V11 §2: carried, not interpreted). A quarter of
// the cases run a sequence of up to six instructions with the v11 state (x
// included) kept between them, so a FLOAT's x reaches later consumers under
// RND32 = 1, where it must stay invisible (§3.3). argv: seed count.
#include "check_v11.hpp"
#include "gen_v10.hpp"
#include "stub10.hpp"
#include "stub11.hpp"

#include <string>

using gen7::pick;

namespace {
int& failures = mt11::failures;

bool same(const lab::v10::Machine& a, const mt11::Machine& b) {
  const lab::v10::Machine c = mt11::to10(b);
  return a.r == c.r && a.i == c.i && a.l == c.l && a.m == c.m && a.b == c.b && a.status == c.status &&
         a.pc == c.pc && a.pending_slots == c.pending_slots && a.pending_target == c.pending_target &&
         a.dm == c.dm && a.regions == c.regions && a.pc_stack == c.pc_stack && a.loop_stack == c.loop_stack;
}
// x = 0 everywhere, or only rn nonzero after a FLOAT (standalone or cop).
bool x_ok(const mt11::Machine& b, const mt11::Instruction& i, bool any_float_before) {
  if (any_float_before) return true;
  for (unsigned k = 0; k < 16; ++k)
    if (b.x[k] != 0u && !(mt11::may_float(i) && k == i.rn)) return false;
  return true;
}
std::uint32_t carried() {
  // Any bit outside the required-0 mask; RND32 stays 1.
  return (gen7::u32() & ~lab::v11::mode1_required_zero) | lab::v11::mode1_rnd32;
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen7::rng.seed(seed);
  std::uint64_t outcome[9] = {}, floats = 0, float_x = 0, seq_steps = 0, seq_float_used = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    lab::v10::Machine m10 = gen10::machine();
    const std::uint32_t mode1 = pick(2) == 0 ? lab::v11::mode1_default : carried();
    if (pick(4) == 0) {
      // Sequence: up to six instructions, state kept (x included on the v11 side).
      // Edge operands for a FLOAT-then-float-consumer chain: R0..R3 hold ints.
      for (unsigned k = 0; k < 4; ++k) m10.r[k] = pick(2) ? gen7::u32() : (0x01000000u | gen7::u32()) >> pick(8);
      mt11::Machine m11 = mt11::from10(m10, mode1);
      bool had_float = false;
      for (unsigned s = 0; s < 6 && failures < 10; ++s) {
        lab::v10::Instruction j;
        if (pick(3) == 0) {
          j.op = pick(2) ? lab::v10::Op::float_i32 : lab::v10::Op::float_by_i32;
          j.rn = pick(4); j.rx = pick(4); j.ry = pick(16);
          if (j.op == lab::v10::Op::float_by_i32) m10.r[j.ry] = m11.r[j.ry] = static_cast<std::uint32_t>(static_cast<int>(pick(41)) - 20);
        } else {
          static const lab::v10::Op fops[] = {lab::v10::Op::mul_f32, lab::v10::Op::add_f32, lab::v10::Op::sub_f32,
                                              lab::v10::Op::pass_f32, lab::v10::Op::comp_f32, lab::v10::Op::min_f32,
                                              lab::v10::Op::max_f32, lab::v10::Op::abs_f32, lab::v10::Op::fix_f32,
                                              lab::v10::Op::trunc_f32, lab::v10::Op::neg_f32};
          j.op = fops[pick(11)];
          j.rn = pick(4); j.rx = pick(4); j.ry = pick(4);
          if (j.op == lab::v10::Op::comp_f32) j.rn = 0;
        }
        const mt11::Instruction i = mt11::from10(j);
        const unsigned e10 = static_cast<unsigned>(lab::v10::execute(m10, j));
        const mt11::Error e11 = lab::v11::execute(m11, i);
        ++seq_steps;
        if (had_float && e11 == mt11::Error::ok && !mt11::may_float(i)) ++seq_float_used;
        if (mt11::may_float(i) && e11 == mt11::Error::ok) had_float = true;
        if (e10 != static_cast<unsigned>(e11) || !same(m10, m11) || m11.mode1 != mode1) {
          std::fprintf(stderr, "FAIL seed %llu case %llu seq %u op%u: v10 %u v11 %s\n",
                       static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), s,
                       static_cast<unsigned>(j.op), e10, mt11::name(e11));
          ++failures;
        }
      }
      continue;
    }
    lab::v10::Instruction j = gen10::instruction(pick(4) == 0);
    {  // gen10 setup, as machine.v10.random does
      const bool as_cop = ref10::shifter(j.cop) && ref10::branch(j.op);
      const lab::v10::Op f = as_cop ? j.cop : j.op;
      if (ref10::shifter(f)) {
        gen10::operands(m10, j, f);
        if (pick(2) == 0) m10.loop_stack.clear();
        if (pick(2) == 0) m10.pending_slots = 0;
      } else if (j.op == lab::v10::Op::dm_load || j.op == lab::v10::Op::dm_store || ref9::new_op(ref10::to9(j).op)) {
        lab::v9::Machine t = ref10::to9(m10);
        lab::v9::Instruction k = ref10::to9(j);
        gen9::setup(t, k);
        m10 = ref10::from9(t, m10.status);
        j = ref10::from9(k);
      }
      if (j.op == lab::v10::Op::do_lce_r && j.rx < 16u && pick(2) == 0) m10.r[j.rx] = gen7::do_count();
    }
    const mt11::Machine m11 = mt11::from10(m10, mode1);
    const mt11::Instruction i = mt11::from10(j);
    lab::v10::Machine a = m10;
    mt11::Machine b = m11;
    const unsigned e10 = static_cast<unsigned>(lab::v10::execute(a, j));
    const mt11::Error e11 = lab::v11::execute(b, i);
    ++outcome[static_cast<unsigned>(e11)];
    if (e11 == mt11::Error::ok && mt11::may_float(i)) {
      ++floats;
      if (!mt11::all_x_zero(b)) ++float_x;
    }
    lab::v10::Machine s10 = m10;
    mt11::Machine s11 = m11;
    if (!s11.loop_stack.empty() && pick(3) == 0) s10.pc = s11.pc = s11.loop_stack.back().end;
    s10.pm[s10.pc] = stub10::word(j);
    s11.pm[s11.pc] = stub11::word(i);
    const unsigned t10 = static_cast<unsigned>(lab::v10::step(s10));
    const mt11::Error t11 = lab::v11::step(s11);
    const bool exec_bad = e10 != static_cast<unsigned>(e11) || !same(a, b) || b.mode1 != mode1 || !x_ok(b, i, false);
    const bool step_bad = t10 != static_cast<unsigned>(t11) || !same(s10, s11) || s11.mode1 != mode1 || !x_ok(s11, i, false);
    if (exec_bad || step_bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u cop%u mode1=%08x: execute v10 %u v11 %s; step v10 %u v11 %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n),
                   static_cast<unsigned>(j.op), static_cast<unsigned>(j.cop), mode1, e10, mt11::name(e11), t10,
                   mt11::name(t11));
      ++failures;
    }
  }
  std::printf("outcomes:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", mt11::name(static_cast<mt11::Error>(k)), static_cast<unsigned long long>(outcome[k]));
  std::printf(" float_ok=%llu float_x!=0=%llu seq_steps=%llu seq_after_float=%llu\n",
              static_cast<unsigned long long>(floats), static_cast<unsigned long long>(float_x),
              static_cast<unsigned long long>(seq_steps), static_cast<unsigned long long>(seq_float_used));
  if (count >= 100000u && (outcome[0] < count / 5 || outcome[2] < 100 || outcome[3] < 100 || outcome[4] < 1000 ||
                           outcome[5] < 100 || outcome[6] < 1000 || outcome[8] < 100 || float_x < 40 ||
                           seq_float_used < 1000)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return mt11::finish("machine.v11.v10same");
}
