// machine.v7.v6same: with no loop active and no loop instruction, lab::v7
// behaves exactly as lab::v6. Random v0.6 instructions (ops 0-23 including all
// branch ops with and without compute, random and wild fields, count = 0) run
// through lab::v6::execute and lab::v7::execute, and through both step()s, on
// equal machines with an empty loop stack; the error and every Machine field
// must agree, and the v7 loop stack must stay empty. argv: seed count.
#include "gen_v7.hpp"
#include "ref_v7.hpp"  // to6() converters
#include "stub6.hpp"
#include "stub7.hpp"

#include <string>

using namespace mt7;
using gen7::pick;

namespace {
// Compare everything except pm (the two stubs use different made-up words).
bool same(const lab::v6::Machine& a, const Machine& b) {
  const lab::v6::Machine c = ref7::to6(b);
  return a.r == c.r && a.i == c.i && a.l == c.l && a.status == c.status && a.pc == c.pc &&
         a.pending_slots == c.pending_slots && a.pending_target == c.pending_target && a.dm == c.dm &&
         a.regions == c.regions && a.pc_stack == c.pc_stack && b.loop_stack.empty();
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen7::rng.seed(seed);
  std::uint64_t outcome[9] = {};
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen7::machine();
    m.loop_stack.clear();
    Instruction i = gen7::instruction(pick(5) == 0);
    while (gen7::is_do_op(i.op)) i = gen7::instruction(pick(5) == 0);
    if (static_cast<unsigned>(i.op) >= 26u && pick(2) == 0) i.op = Op::call_pc6;
    i.count = 0;
    const lab::v6::Instruction j = ref7::to6(i);
    lab::v6::Machine m6 = ref7::to6(m);
    Machine m7 = m;
    const unsigned e6 = static_cast<unsigned>(lab::v6::execute(m6, j));
    const Error e7 = lab::v7::execute(m7, i);
    ++outcome[static_cast<unsigned>(e7)];
    lab::v6::Machine s6 = ref7::to6(m);
    Machine s7 = m;
    s6.pm[s6.pc] = stub6::word(j);
    s7.pm[s7.pc] = stub7::word(i);
    const unsigned t6 = static_cast<unsigned>(lab::v6::step(s6));
    const Error t7 = lab::v7::step(s7);
    if (e6 != static_cast<unsigned>(e7) || !same(m6, m7) || t6 != static_cast<unsigned>(t7) || !same(s6, s7)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u: execute v6 %u v7 %s; step v6 %u v7 %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n),
                   static_cast<unsigned>(i.op), e6, name(e7), t6, name(t7));
      ++failures;
    }
  }
  std::printf("outcomes:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(outcome[k]));
  std::printf("\n");
  if (count >= 100000u && (outcome[0] < count / 4 || outcome[2] < 100 || outcome[3] < 100 ||
                           outcome[4] < 1000 || outcome[5] < 1000 || outcome[6] < 1000 || outcome[8] < 100)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v7.v6same");
}
