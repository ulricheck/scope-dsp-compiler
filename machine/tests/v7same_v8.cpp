// machine.v8.v7same: on v0.7 instructions lab::v8 behaves exactly as lab::v7.
// Random v0.7 instructions (gen7: all 26 ops including DO and every branch
// op with and without compute, random and wild fields, unknown v0.7 op values
// mapped to unknown v0.8 values) on random machines with random loop stacks
// run through lab::v7::execute and lab::v8::execute, and through both step()s;
// the error and every Machine field must agree. argv: seed count.
#include "gen_v8.hpp"
#include "ref_v8.hpp"  // to7 / from7 converters
#include "stub7.hpp"
#include "stub8.hpp"

#include <string>

using namespace mt8;
using gen7::pick;

namespace {
// Compare everything except pm (the two stubs use different made-up words).
bool same(const lab::v7::Machine& a, const Machine& b) {
  const lab::v7::Machine c = ref8::to7(b);
  return a.r == c.r && a.i == c.i && a.l == c.l && a.status == c.status && a.pc == c.pc &&
         a.pending_slots == c.pending_slots && a.pending_target == c.pending_target && a.dm == c.dm &&
         a.regions == c.regions && a.pc_stack == c.pc_stack && a.loop_stack == c.loop_stack;
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen7::rng.seed(seed);
  std::uint64_t outcome[9] = {};
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    lab::v7::Machine m7 = gen7::machine();
    const lab::v7::Instruction j = gen7::instruction(pick(5) == 0);
    if (j.op == lab::v7::Op::do_lce_r && j.rx < 16u && pick(2) == 0) m7.r[j.rx] = gen7::do_count();
    const Instruction i = ref8::from7(j);
    const Machine m = ref8::from7(m7);
    lab::v7::Machine a = m7;
    Machine b = m;
    const unsigned e7 = static_cast<unsigned>(lab::v7::execute(a, j));
    const Error e8 = lab::v8::execute(b, i);
    ++outcome[static_cast<unsigned>(e8)];
    lab::v7::Machine s7 = m7;
    Machine s8 = m;
    if (!s8.loop_stack.empty() && pick(3) == 0) s7.pc = s8.pc = s8.loop_stack.back().end;
    s7.pm[s7.pc] = stub7::word(j);
    s8.pm[s8.pc] = stub8::word(i);
    const unsigned t7 = static_cast<unsigned>(lab::v7::step(s7));
    const Error t8 = lab::v8::step(s8);
    if (e7 != static_cast<unsigned>(e8) || !same(a, b) || t7 != static_cast<unsigned>(t8) || !same(s7, s8)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u: execute v7 %u v8 %s; step v7 %u v8 %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n),
                   static_cast<unsigned>(j.op), e7, name(e8), t7, name(t8));
      ++failures;
    }
  }
  std::printf("outcomes:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(outcome[k]));
  std::printf("\n");
  if (count >= 100000u && (outcome[0] < count / 5 || outcome[2] < 100 || outcome[3] < 100 ||
                           outcome[4] < 1000 || outcome[5] < 1000 || outcome[6] < 1000 || outcome[8] < 100)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v8.v7same");
}
