// machine.v6.v5same: on v0.5 instructions lab::v6 behaves exactly as lab::v5.
// Random v0.5 instructions (ops 0-18, cop = nop, no ELSE, random and wild
// fields) run through lab::v5::execute and lab::v6::execute, and through both
// step()s, on equal machines; the error and every Machine field must agree,
// and the v6 PC stack (random, any depth) must be untouched. argv: seed count.
#include "gen_v6.hpp"
#include "stub5.hpp"
#include "stub6.hpp"

#include "lab/contract_v5.hpp"

#include <string>

using namespace mt6;
using gen6::pick;

namespace {
lab::v5::Machine to5(const Machine& m) {
  lab::v5::Machine t;
  t.r = m.r; t.i = m.i; t.l = m.l;
  const Status& s = m.status;
  t.status = {s.az, s.av, s.an, s.ac, s.as, s.ai, s.af, s.mn, s.mv, s.mu, s.mi,
              s.aus, s.avs, s.aos, s.ais, s.mos, s.mvs, s.mus, s.mis};
  t.pc = m.pc; t.pending_slots = m.pending_slots; t.pending_target = m.pending_target;
  t.dm = m.dm;
  for (const auto& g : m.regions) t.regions.push_back({g.first, g.last, g.readable, g.writable});
  return t;
}
// Compare everything except pm (the two stubs use different made-up words).
bool same(const lab::v5::Machine& a, const Machine& b, const Machine& before) {
  const lab::v5::Machine c = to5(b);
  return a.r == c.r && a.i == c.i && a.l == c.l && a.status == c.status && a.pc == c.pc &&
         a.pending_slots == c.pending_slots && a.pending_target == c.pending_target &&
         a.dm == c.dm && a.regions == c.regions && b.pc_stack == before.pc_stack;
}
lab::v5::Instruction to5(const Instruction& i) {
  lab::v5::Instruction j;
  j.op = static_cast<lab::v5::Op>(static_cast<unsigned>(i.op));
  j.cond = static_cast<lab::v5::Cond>(static_cast<unsigned>(i.cond));
  j.rn = i.rn; j.rx = i.rx; j.ry = i.ry; j.ireg = i.ireg; j.imm = i.imm; j.delayed = i.delayed;
  j.ra = i.ra; j.rs = i.rs; j.rxa = i.rxa; j.rya = i.rya;
  return j;
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen6::rng.seed(seed);
  std::uint64_t outcome[9] = {};
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen6::machine();
    Instruction i = gen6::instruction(pick(5) == 0);
    while (static_cast<unsigned>(i.op) >= 19u && static_cast<unsigned>(i.op) < 24u)
      i = gen6::instruction(pick(5) == 0);
    if (static_cast<unsigned>(i.op) >= 24u && pick(2) == 0) i.op = Op::jump_pc;
    i.cop = Op::nop;
    i.else_compute = false;
    const lab::v5::Instruction j = to5(i);
    lab::v5::Machine m5 = to5(m);
    Machine m6 = m;
    const unsigned e5 = static_cast<unsigned>(lab::v5::execute(m5, j));
    const Error e6 = lab::v6::execute(m6, i);
    ++outcome[static_cast<unsigned>(e6)];
    lab::v5::Machine s5 = to5(m);
    Machine s6 = m;
    s5.pm[s5.pc] = stub5::word(j);
    s6.pm[s6.pc] = stub6::word(i);
    const unsigned t5 = static_cast<unsigned>(lab::v5::step(s5));
    const Error t6 = lab::v6::step(s6);
    if (e5 != static_cast<unsigned>(e6) || !same(m5, m6, m) || t5 != static_cast<unsigned>(t6) ||
        !same(s5, s6, m)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u: execute v5 %u v6 %s; step v5 %u v6 %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n),
                   static_cast<unsigned>(i.op), e5, name(e6), t5, name(t6));
      ++failures;
    }
  }
  std::printf("outcomes:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(outcome[k]));
  std::printf("\n");
  if (count >= 100000u && (outcome[0] < count / 4 || outcome[2] < 100 || outcome[3] < 100 ||
                           outcome[4] < 1000 || outcome[5] < 1000 || outcome[6] < 1000 ||
                           outcome[8] < 100)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v6.v5same");
}
