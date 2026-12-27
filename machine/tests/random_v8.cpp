// machine.v8.random: seeded random single instructions on random machines
// (gen8: a third v0.7 forms including DO and branches inside loops, the rest
// the 22 D-027 ops standalone with IF c and as the cop of rts / jump_pc6 /
// call_pc6, with edge operands, scales and wild fields). Each case is checked
// twice against the independent reference ref_v8.hpp, as whole machines:
// execute() vs ref8::exec, and step() (stub decoder) vs ref8::step.
// A coverage guard requires ok and unsupported_number for every op whose
// domain can fail, ok for every op, both values of AC on the carry ops, av = 1
// results, cop runs, and every precedence outcome.
// argv: seed count.
#include "gen_v8.hpp"
#include "ref_v8.hpp"
#include "stub8.hpp"

#include <string>

using namespace mt8;
using gen7::pick;

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen7::rng.seed(seed);
  std::uint64_t outcome[48][9] = {};
  std::uint64_t carry_in[3][2] = {}, ovf = 0, cop_ran = 0, cop_number = 0, computes = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen8::machine();
    Instruction ins = gen8::instruction(pick(4) == 0);
    const Op f = ref8::new_op(ins.op) ? ins.op : ins.cop;
    if (ref8::new_op(f)) {
      ++computes;
      gen8::operands(m, ins, f);
      if (pick(3) == 0) m.loop_stack.clear();
      if (pick(2) == 0) m.pending_slots = 0;
    }
    Machine want = m;
    const Error we = ref8::exec(want, ins);
    Machine got = m;
    const Error ge = lab::v8::execute(got, ins);
    const unsigned op = static_cast<unsigned>(ins.op);
    if (op < 48u) ++outcome[op][static_cast<unsigned>(ge)];
    if (ge == Error::ok && ref8::new_op(ins.op)) {
      const unsigned k = ins.op == Op::sub_i32 ? 0u : ins.op == Op::add_ci_i32 ? 1u : ins.op == Op::sub_ci_i32 ? 2u : 3u;
      if (k < 3u && got.status.ac != m.status.ac) ++carry_in[k][m.status.ac ? 1 : 0];
      if (k < 3u && got.status.av) ++ovf;
    }
    if (ref8::t9(ins.op) && ref8::new_op(ins.cop)) {
      if (ge == Error::ok && !(got.r == m.r && got.status == m.status)) ++cop_ran;
      if (ge == Error::unsupported_number) ++cop_number;
    }
    bool bad = ge != we || !(got == want);
    Machine sm = m;
    if (pick(16) == 0) sm.pc = 0xffffffu - pick(3);
    if (!sm.loop_stack.empty() && pick(3) == 0) sm.pc = sm.loop_stack.back().end;
    sm.pm[sm.pc] = stub8::word(ins);
    Machine sw = sm;
    const Error swe = ref8::step(sw, [](std::uint64_t w) { return lab::v8::decode(w); });
    const Error sge = lab::v8::step(sm);
    if (sge != swe || !(sm == sw)) bad = true;
    if (bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u cond%u cop%u else%d rn%u rx%u ry%u x=%08x y=%08x "
                   "st=%05x imm=%08x db%d pend%u loops%zu: exec got %s want %s; step got %s want %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), op,
                   static_cast<unsigned>(ins.cond), static_cast<unsigned>(ins.cop), ins.else_compute ? 1 : 0,
                   ins.rn, ins.rx, ins.ry, ins.rx < 16u ? m.r[ins.rx] : 0u, ins.ry < 16u ? m.r[ins.ry] : 0u,
                   mask(m.status), ins.imm, ins.delayed ? 1 : 0, m.pending_slots, m.loop_stack.size(),
                   name(ge), name(we), name(sge), name(swe));
      ++failures;
    }
  }
  std::printf("v0.8 op outcomes (ok/unsupported/bad_register/unsupported_number/unsupported_state):\n");
  for (unsigned op = 26; op < 48; ++op)
    std::printf("  op%-2u %llu %llu %llu %llu %llu\n", op, static_cast<unsigned long long>(outcome[op][0]),
                static_cast<unsigned long long>(outcome[op][2]), static_cast<unsigned long long>(outcome[op][3]),
                static_cast<unsigned long long>(outcome[op][4]), static_cast<unsigned long long>(outcome[op][6]));
  std::printf("computes=%llu carry flips sub %llu/%llu add_ci %llu/%llu sub_ci %llu/%llu overflow=%llu "
              "cop_ran=%llu cop_number=%llu\n",
              static_cast<unsigned long long>(computes), static_cast<unsigned long long>(carry_in[0][0]),
              static_cast<unsigned long long>(carry_in[0][1]), static_cast<unsigned long long>(carry_in[1][0]),
              static_cast<unsigned long long>(carry_in[1][1]), static_cast<unsigned long long>(carry_in[2][0]),
              static_cast<unsigned long long>(carry_in[2][1]), static_cast<unsigned long long>(ovf),
              static_cast<unsigned long long>(cop_ran), static_cast<unsigned long long>(cop_number));
  if (count >= 100000u) {
    for (unsigned op = 26; op < 48; ++op) {
      const Op o = static_cast<Op>(op);
      const bool can_fail = o == Op::clip_i32 || o == Op::abs_f32 || o == Op::neg_f32 || o == Op::min_f32 ||
                            o == Op::max_f32 || gen8::is_conv_f(o) || o == Op::float_by_i32;
      if (outcome[op][0] < 500 || outcome[op][2] < 20 || outcome[op][3] < 20 || outcome[op][6] < 50 ||
          (can_fail && outcome[op][4] < 100)) {
        std::fprintf(stderr, "FAIL coverage op%u\n", op);
        ++failures;
      }
    }
    for (auto& c : carry_in)
      if (c[0] < 100 || c[1] < 100) { std::fprintf(stderr, "FAIL coverage carry\n"); ++failures; }
    if (ovf < 300 || cop_ran < 2000 || cop_number < 200) { std::fprintf(stderr, "FAIL coverage\n"); ++failures; }
  }
  return finish("machine.v8.random");
}
