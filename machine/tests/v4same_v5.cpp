// machine.v5.v4same: on v0.4 instructions lab::v5 behaves exactly as lab::v4,
// except for the one D-023 change: a multiplier result sharing its register
// with an ALU result (v4 bad_register, v5 accepted). Random v0.4 instructions
// (ops 0-17, random fields, wild values) run through lab::v4::execute and
// lab::v5::execute, and through both step()s, on equal machines; the error
// and every Machine field must agree when there is no such overlap. With an
// overlap, v4 must reject the instruction (unsupported or bad_register) and
// v5 must give `unsupported` exactly when v4 does. argv: seed count.
#include "gen_v5.hpp"
#include "stub4.hpp"
#include "stub5.hpp"

#include "lab/contract_v4.hpp"

#include <string>

using namespace mt5;
using gen5::pick;

namespace {
lab::v4::Machine to4(const Machine& m) {
  lab::v4::Machine t;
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
bool same(const lab::v4::Machine& a, const Machine& b) {
  const lab::v4::Machine c = to4(b);
  return a.r == c.r && a.i == c.i && a.l == c.l && a.status == c.status && a.pc == c.pc &&
         a.pending_slots == c.pending_slots && a.pending_target == c.pending_target &&
         a.dm == c.dm && a.regions == c.regions;
}
lab::v4::Instruction to4(const Instruction& i) {
  lab::v4::Instruction j;
  j.op = static_cast<lab::v4::Op>(static_cast<unsigned>(i.op));
  j.cond = static_cast<lab::v4::Cond>(static_cast<unsigned>(i.cond));
  j.rn = i.rn; j.rx = i.rx; j.ry = i.ry; j.ireg = i.ireg; j.imm = i.imm; j.delayed = i.delayed;
  j.ra = i.ra; j.rs = i.rs; j.rxa = i.rxa; j.rya = i.rya;
  return j;
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen5::rng.seed(seed);
  std::uint64_t outcome[9] = {}, overlaps = 0, overlap_ok = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen5::machine();
    Instruction i = gen5::instruction(pick(5) == 0);
    while (i.op == Op::jump_pc) i = gen5::instruction(pick(5) == 0);
    const unsigned op = static_cast<unsigned>(i.op);
    const bool mfm = i.op == Op::mf_mul_add || i.op == Op::mf_mul_sub || i.op == Op::mf_mul_addsub;
    const bool ov = mfm && (i.rn == i.ra || (i.op == Op::mf_mul_addsub && i.rn == i.rs));
    const lab::v4::Instruction j = to4(i);
    // execute
    lab::v4::Machine m4 = to4(m);
    Machine m5 = m;
    const unsigned e4 = static_cast<unsigned>(lab::v4::execute(m4, j));
    const Error e5 = lab::v5::execute(m5, i);
    ++outcome[static_cast<unsigned>(e5)];
    // step, through each version's stub
    lab::v4::Machine s4 = to4(m);
    Machine s5 = m;
    s4.pm[s4.pc] = stub4::word(j);
    s5.pm[s5.pc] = stub5::word(i);
    const unsigned t4 = static_cast<unsigned>(lab::v4::step(s4));
    const Error t5 = lab::v5::step(s5);
    bool bad = false;
    if (!ov) {
      bad = e4 != static_cast<unsigned>(e5) || !same(m4, m5) || t4 != static_cast<unsigned>(t5) || !same(s4, s5);
    } else {
      ++overlaps;
      const unsigned unsup = static_cast<unsigned>(lab::v4::Error::unsupported);
      const unsigned badreg = static_cast<unsigned>(lab::v4::Error::bad_register);
      if (e4 != unsup && e4 != badreg) bad = true;
      if ((e4 == unsup) != (e5 == Error::unsupported)) bad = true;
      if (e5 == Error::ok && !(m5 == m)) ++overlap_ok;
    }
    if (bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u overlap%d: execute v4 %u v5 %s; step v4 %u v5 %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), op, ov ? 1 : 0,
                   e4, name(e5), t4, name(t5));
      ++failures;
    }
  }
  std::printf("outcomes:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(outcome[k]));
  std::printf("\noverlaps=%llu (v5 ok with change %llu)\n", static_cast<unsigned long long>(overlaps),
              static_cast<unsigned long long>(overlap_ok));
  if (count >= 100000u && (outcome[0] < count / 4 || outcome[2] < 100 || outcome[3] < 100 ||
                           outcome[4] < 1000 || outcome[5] < 1000 || outcome[6] < 1000 ||
                           outcome[8] < 100 || overlap_ok < 1000)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v5.v4same");
}
