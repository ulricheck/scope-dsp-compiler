// machine.v7.random: seeded random single instructions (all 26 ops, a quarter
// of them DO forms with and without field violations, the rest as in
// machine.v6.random) on random machines with random loop stacks (none,
// nested at and past the limits, pc on a loop end, inconsistent). Each case is
// checked twice against the independent reference ref_v7.hpp, as whole
// machines: execute() vs ref7::exec, and step() (stub decoder) vs ref7::step.
// A coverage guard requires every outcome of both DO ops, loop-back and loop
// exit steps, branches rejected inside loops, and nested pushes.
// argv: seed count.
#include "gen_v7.hpp"
#include "ref_v7.hpp"
#include "stub7.hpp"

#include <string>

using namespace mt7;
using gen7::pick;

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen7::rng.seed(seed);
  std::uint64_t outcome[26][9] = {};
  std::uint64_t pushed_nested = 0, loop_back = 0, loop_exit = 0, br_rejected = 0, at_end_err = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen7::machine();
    Instruction ins = gen7::instruction(pick(4) == 0);
    if (ins.op == Op::do_lce_r && ins.rx < 16u && pick(2) == 0) m.r[ins.rx] = gen7::do_count();
    if (ins.op == Op::do_lce_r && ins.rx < 16u && pick(30) == 0) m.r[ins.rx] = 0x10000u + pick(4);
    if (gen7::is_do_op(ins.op) && !m.loop_stack.empty() && pick(2) == 0) {
      m.loop_stack.back().end = m.pc + 4u + pick(6);  // room for a nested loop
      ins.imm = 1u + pick(4);
    }
    Machine want = m;
    const Error we = ref7::exec(want, ins);
    Machine got = m;
    const Error ge = lab::v7::execute(got, ins);
    const unsigned op = static_cast<unsigned>(ins.op);
    if (op < 26u) ++outcome[op][static_cast<unsigned>(ge)];
    if (ge == Error::ok && gen7::is_do_op(ins.op) && !m.loop_stack.empty()) ++pushed_nested;
    if (ge == Error::unsupported_state && ref7::branch_op(ins.op) && !m.loop_stack.empty()) ++br_rejected;
    bool bad = ge != we || !(got == want);
    Machine sm = m;
    if (pick(16) == 0) sm.pc = 0xffffffu - pick(3);
    if (!sm.loop_stack.empty() && pick(3) == 0) sm.pc = sm.loop_stack.back().end;  // step at the loop end
    sm.pm[sm.pc] = stub7::word(ins);
    Machine sw = sm;
    const Error swe = ref7::step(sw, [](std::uint64_t w) { return lab::v7::decode(w); });
    const Machine s0 = sm;
    const Error sge = lab::v7::step(sm);
    if (sge != swe || !(sm == sw)) bad = true;
    const bool at_end = s0.pending_slots == 0u && !s0.loop_stack.empty() && s0.pc == s0.loop_stack.back().end;
    if (at_end && sge == Error::ok) {
      if (sm.loop_stack.size() == s0.loop_stack.size()) ++loop_back;
      else ++loop_exit;
    }
    if (at_end && sge != Error::ok) ++at_end_err;
    if (bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u cond%u cop%u else%d rn%u rx%u ry%u imm=%08x count=%08x "
                   "db%d pc=%06x pend%u depth%zu loops%zu: exec got %s want %s; step got %s want %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), op,
                   static_cast<unsigned>(ins.cond), static_cast<unsigned>(ins.cop), ins.else_compute ? 1 : 0,
                   ins.rn, ins.rx, ins.ry, ins.imm, ins.count, ins.delayed ? 1 : 0, m.pc, m.pending_slots,
                   m.pc_stack.size(), m.loop_stack.size(), name(ge), name(we), name(sge), name(swe));
      ++failures;
    }
  }
  std::printf("op outcomes (ok/unsupported/bad_register/unsupported_number/unsupported_state/bad_sequence):\n");
  for (unsigned op : {12u, 19u, 21u, 24u, 25u})
    std::printf("  op%-2u %llu %llu %llu %llu %llu %llu\n", op,
                static_cast<unsigned long long>(outcome[op][0]), static_cast<unsigned long long>(outcome[op][2]),
                static_cast<unsigned long long>(outcome[op][3]), static_cast<unsigned long long>(outcome[op][4]),
                static_cast<unsigned long long>(outcome[op][6]), static_cast<unsigned long long>(outcome[op][8]));
  std::printf("nested pushes=%llu loop_back=%llu loop_exit=%llu branch_rejected=%llu at_end_errors=%llu\n",
              static_cast<unsigned long long>(pushed_nested), static_cast<unsigned long long>(loop_back),
              static_cast<unsigned long long>(loop_exit), static_cast<unsigned long long>(br_rejected),
              static_cast<unsigned long long>(at_end_err));
  if (count >= 100000u) {
    for (unsigned op = 24; op < 26; ++op)
      for (unsigned e : {0u, 2u, 6u, 8u})
        if (outcome[op][e] < 200) { std::fprintf(stderr, "FAIL coverage op%u %s\n", op, name(static_cast<Error>(e))); ++failures; }
    if (outcome[25][3] < 100) { std::fprintf(stderr, "FAIL coverage do_lce_r bad_register\n"); ++failures; }
    if (pushed_nested < 200 || loop_back < 1000 || loop_exit < 1000 || br_rejected < 2000 || at_end_err < 100) {
      std::fprintf(stderr, "FAIL coverage\n");
      ++failures;
    }
  }
  return finish("machine.v7.random");
}
