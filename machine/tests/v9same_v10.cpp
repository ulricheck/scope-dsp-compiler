// machine.v10.v9same: on v0.9 instructions lab::v10 behaves exactly as lab::v9,
// and leaves the shifter flags sv / sz / ss unchanged. Random v0.9
// instructions (gen9: the D-029 moves, Type 15 with L != 0, v0.8 computes,
// branches with a cop, DO, memory, wild fields; unknown v0.9 op values mapped
// to unknown v0.10 values) on random machines with random sv / sz / ss,
// through execute() and both step()s; the error and every Machine field but
// pm (the stubs use different made-up words) must agree. argv: seed count.
#include "gen_v9.hpp"
#include "ref_v10.hpp"
#include "stub10.hpp"
#include "stub9.hpp"

#include <string>

using namespace mt10;
using gen7::pick;

namespace {
bool same(const lab::v9::Machine& a, const Machine& b, const Status& orig) {
  const lab::v9::Machine c = ref10::to9(b);
  return a.r == c.r && a.i == c.i && a.l == c.l && a.m == c.m && a.b == c.b && a.status == c.status &&
         a.pc == c.pc && a.pending_slots == c.pending_slots && a.pending_target == c.pending_target &&
         a.dm == c.dm && a.regions == c.regions && a.pc_stack == c.pc_stack && a.loop_stack == c.loop_stack &&
         b.status.sv == orig.sv && b.status.sz == orig.sz && b.status.ss == orig.ss;
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen7::rng.seed(seed);
  std::uint64_t outcome[9] = {}, flags_set = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    lab::v9::Machine m9 = gen9::machine();
    lab::v9::Instruction j = gen9::instruction(pick(4) == 0);
    if (j.op == lab::v9::Op::dm_load || j.op == lab::v9::Op::dm_store || ref9::new_op(j.op)) {
      gen9::setup(m9, j);
      if (ref9::new_op(j.op) && pick(2) == 0) m9.loop_stack.clear();
      if (ref9::new_op(j.op) && pick(2) == 0) m9.pending_slots = 0;
    }
    if (j.op == lab::v9::Op::do_lce_r && j.rx < 16u && pick(2) == 0) m9.r[j.rx] = gen7::do_count();
    Status sh;
    sh.sv = pick(2) == 0; sh.sz = pick(2) == 0; sh.ss = pick(2) == 0;
    if (sh.sv && sh.sz && sh.ss) ++flags_set;
    const Machine m = ref10::from9(m9, sh);
    const Instruction i = ref10::from9(j);
    lab::v9::Machine a = m9;
    Machine b = m;
    const unsigned e9 = static_cast<unsigned>(lab::v9::execute(a, j));
    const Error e10 = lab::v10::execute(b, i);
    ++outcome[static_cast<unsigned>(e10)];
    lab::v9::Machine s9 = m9;
    Machine s10 = m;
    if (!s10.loop_stack.empty() && pick(3) == 0) s9.pc = s10.pc = s10.loop_stack.back().end;
    s9.pm[s9.pc] = stub9::word(j);
    s10.pm[s10.pc] = stub10::word(i);
    const unsigned t9 = static_cast<unsigned>(lab::v9::step(s9));
    const Error t10 = lab::v10::step(s10);
    if (e9 != static_cast<unsigned>(e10) || !same(a, b, sh) || t9 != static_cast<unsigned>(t10) ||
        !same(s9, s10, sh)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u: execute v9 %u v10 %s; step v9 %u v10 %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n),
                   static_cast<unsigned>(j.op), e9, name(e10), t9, name(t10));
      ++failures;
    }
  }
  std::printf("outcomes:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(outcome[k]));
  std::printf(" sv=sz=ss=1 start=%llu\n", static_cast<unsigned long long>(flags_set));
  if (count >= 100000u && (outcome[0] < count / 5 || outcome[2] < 100 || outcome[3] < 100 || outcome[4] < 1000 ||
                           outcome[5] < 1000 || outcome[6] < 1000 || outcome[8] < 100)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v10.v9same");
}
