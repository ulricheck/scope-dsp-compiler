// machine.v6.random: seeded random single instructions (all 24 ops, half of
// them v0.6 branch ops with and without compute, every condition, random
// status, pending slots, PC stacks of every depth and pc near both ends of
// PM, occasionally invalid fields) on random machines. Each is checked twice
// against the independent reference ref_v6.hpp, as whole machines: execute()
// vs ref6::exec, and step() (through the stub decoder) vs ref6::step. A
// coverage guard requires every outcome for each new op and every branch
// sub-case (push, pop, full stack, empty stack, return address out of range,
// parallel compute, ELSE compute, rejected compute). argv: seed count.
#include "gen_v6.hpp"
#include "ref_v6.hpp"
#include "stub6.hpp"

#include <string>

using namespace mt6;
using gen6::pick;

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen6::rng.seed(seed);
  std::uint64_t outcome[24][9] = {};
  std::uint64_t pushed = 0, popped = 0, full = 0, empty = 0, ret_out = 0, par = 0, els = 0,
                cop_rej = 0, nd_taken = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen6::machine();
    const Instruction ins = gen6::instruction(pick(4) == 0);
    Machine want = m;
    const Error we = ref6::exec(want, ins);
    Machine got = m;
    const Error ge = lab::v6::execute(got, ins);
    const unsigned op = static_cast<unsigned>(ins.op);
    if (op < 24u) ++outcome[op][static_cast<unsigned>(ge)];
    const int cv = ref6::cond_value(ins.cond, m.status);
    const bool branchy = ref6::jumpish(ins.op) && m.pending_slots == 0u;
    if (ge == Error::ok && got.pc_stack.size() > m.pc_stack.size()) ++pushed;
    if (ge == Error::ok && got.pc_stack.size() < m.pc_stack.size()) ++popped;
    if (branchy && ge == Error::unsupported_state && cv == 1) {
      if (ref6::pushes(ins.op) && m.pc_stack.size() >= 28u) ++full;
      if (ins.op == Op::rts && m.pc_stack.empty()) ++empty;
      if (ref6::pushes(ins.op) && m.pc + (ins.delayed ? 3u : 1u) > 0xffffffu) ++ret_out;
    }
    if (ge == Error::ok && ins.cop != Op::nop && !ins.else_compute && !(got.r == m.r && got.status == m.status)) ++par;
    if (ge == Error::ok && ins.else_compute && cv == 0 && !(got.r == m.r && got.status == m.status)) ++els;
    if (branchy && ins.cop != Op::nop && ge == Error::unsupported_number) ++cop_rej;
    if (ge == Error::ok && ref6::jumpish(ins.op) && !ins.delayed && cv == 1) ++nd_taken;
    bool bad = ge != we || !(got == want);
    Machine sm = m;
    if (pick(16) == 0) sm.pc = 0xffffffu - pick(3);
    sm.pm[sm.pc] = stub6::word(ins);
    Machine sw = sm;
    const Error swe = ref6::step(sw, [](std::uint64_t w) { return lab::v6::decode(w); });
    const Error sge = lab::v6::step(sm);
    if (sge != swe || !(sm == sw)) bad = true;
    if (bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u cond%u cop%u else%d rn%u rx%u ry%u ra%u rs%u rxa%u rya%u "
                   "imm=%08x db%d pc=%06x status=%05x pend%u depth%zu: exec got %s want %s; step got %s want %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), op,
                   static_cast<unsigned>(ins.cond), static_cast<unsigned>(ins.cop), ins.else_compute ? 1 : 0,
                   ins.rn, ins.rx, ins.ry, ins.ra, ins.rs, ins.rxa, ins.rya, ins.imm, ins.delayed ? 1 : 0, m.pc,
                   mask(m.status), m.pending_slots, m.pc_stack.size(), name(ge), name(we), name(sge), name(swe));
      ++failures;
    }
  }
  std::printf("op outcomes (ok/unsupported/bad_register/unsupported_number/unsupported_state/bad_sequence):\n");
  for (unsigned op : {12u, 18u, 19u, 20u, 21u, 22u, 23u})
    std::printf("  op%-2u %llu %llu %llu %llu %llu %llu\n", op,
                static_cast<unsigned long long>(outcome[op][0]), static_cast<unsigned long long>(outcome[op][2]),
                static_cast<unsigned long long>(outcome[op][3]), static_cast<unsigned long long>(outcome[op][4]),
                static_cast<unsigned long long>(outcome[op][6]), static_cast<unsigned long long>(outcome[op][8]));
  std::printf("pushed=%llu popped=%llu full=%llu empty=%llu ret_out=%llu parallel=%llu else=%llu "
              "cop_rejected=%llu nd_taken=%llu\n",
              static_cast<unsigned long long>(pushed), static_cast<unsigned long long>(popped),
              static_cast<unsigned long long>(full), static_cast<unsigned long long>(empty),
              static_cast<unsigned long long>(ret_out), static_cast<unsigned long long>(par),
              static_cast<unsigned long long>(els), static_cast<unsigned long long>(cop_rej),
              static_cast<unsigned long long>(nd_taken));
  if (count >= 100000u) {
    for (unsigned op = 19; op < 24; ++op) {
      const bool t9 = op >= 21u;
      for (unsigned e : {0u, 2u, 6u, 8u})
        if (outcome[op][e] < 200) { std::fprintf(stderr, "FAIL coverage op%u %s\n", op, name(static_cast<Error>(e))); ++failures; }
      if (t9)
        for (unsigned e : {3u, 4u})
          if (outcome[op][e] < 200) { std::fprintf(stderr, "FAIL coverage op%u %s\n", op, name(static_cast<Error>(e))); ++failures; }
    }
    if (pushed < 2000 || popped < 1000 || full < 200 || empty < 200 || ret_out < 20 || par < 1000 ||
        els < 1000 || cop_rej < 500 || nd_taken < 2000) {
      std::fprintf(stderr, "FAIL coverage\n");
      ++failures;
    }
  }
  return finish("machine.v6.random");
}
