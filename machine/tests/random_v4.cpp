// machine.v4.random: seeded random single instructions (all 18 ops, every
// condition, random status and pending slots, occasionally invalid fields) on
// random machines. Each is checked twice against the independent reference
// ref_v4.hpp, as whole machines: execute() vs ref4::exec, and step() (through
// the stub decoder) vs ref4::step. A coverage guard requires every outcome for
// the v0.4 ops. argv: seed count.
#include "gen_v4.hpp"
#include "ref_v4.hpp"
#include "stub4.hpp"

#include <string>

using namespace mt4;
using gen4::pick;

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen4::rng.seed(seed);
  std::uint64_t outcome[18][9] = {};
  std::uint64_t changed_v4 = 0, nd_taken = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen4::machine();
    const Instruction ins = gen4::instruction(pick(4) == 0);
    Machine want = m;
    const Error we = ref4::exec(want, ins);
    Machine got = m;
    const Error ge = lab::v4::execute(got, ins);
    const unsigned op = static_cast<unsigned>(ins.op);
    if (op < 18u) ++outcome[op][static_cast<unsigned>(ge)];
    if (ge == Error::ok && op >= 14u && op < 18u && !(got == m)) ++changed_v4;
    if (ge == Error::ok && ins.op == Op::jump && !ins.delayed && got.pc != m.pc) ++nd_taken;
    bool bad = ge != we || !(got == want);
    // step(): same instruction at pc through the stub.
    Machine sm = m;
    sm.pc = pick(16) == 0 ? 0xffffffu : 0x200u + pick(16);
    sm.pm[sm.pc] = stub4::word(ins);
    Machine sw = sm;
    const Error swe = ref4::step(sw, [](std::uint64_t w) { return lab::v4::decode(w); });
    const Error sge = lab::v4::step(sm);
    if (sge != swe || !(sm == sw)) bad = true;
    if (bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u cond%u rn%u rx%u ry%u ra%u rs%u rxa%u rya%u "
                   "i%u imm=%08x db%d status=%05x pend%u: exec got %s want %s; step got %s want %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), op,
                   static_cast<unsigned>(ins.cond), ins.rn, ins.rx, ins.ry, ins.ra, ins.rs, ins.rxa,
                   ins.rya, ins.ireg, ins.imm, ins.delayed ? 1 : 0, mask(m.status), m.pending_slots,
                   name(ge), name(we), name(sge), name(swe));
      ++failures;
    }
  }
  std::printf("v0.4 op outcomes (ok/unsupported/bad_register/unsupported_number/unsupported_state/bad_sequence):\n");
  for (unsigned op : {12u, 14u, 15u, 16u, 17u})
    std::printf("  op%-2u %llu %llu %llu %llu %llu %llu\n", op,
                static_cast<unsigned long long>(outcome[op][0]), static_cast<unsigned long long>(outcome[op][2]),
                static_cast<unsigned long long>(outcome[op][3]), static_cast<unsigned long long>(outcome[op][4]),
                static_cast<unsigned long long>(outcome[op][6]), static_cast<unsigned long long>(outcome[op][8]));
  std::printf("v0.4 ok with change=%llu, nondelayed taken=%llu\n",
              static_cast<unsigned long long>(changed_v4), static_cast<unsigned long long>(nd_taken));
  if (count >= 100000u) {
    for (unsigned op = 14; op < 18; ++op)
      for (unsigned e : {0u, 2u, 3u, 4u, 6u})
        if (outcome[op][e] < 200) { std::fprintf(stderr, "FAIL coverage op%u %s\n", op, name(static_cast<Error>(e))); ++failures; }
    for (unsigned e : {0u, 2u, 6u, 8u})
      if (outcome[12][e] < 100) { std::fprintf(stderr, "FAIL coverage jump %s\n", name(static_cast<Error>(e))); ++failures; }
    if (changed_v4 < 2000 || nd_taken < 1000) { std::fprintf(stderr, "FAIL coverage changes\n"); ++failures; }
  }
  return finish("machine.v4.random");
}
