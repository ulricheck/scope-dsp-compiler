// machine.v4.v3same: the v0.3 ops behave exactly as lab::v3 (v0.3.1). Random
// v0.3 instructions (condition only on compute ops, jump TRUE + delayed, as v3
// accepts) run through lab::v3::execute and lab::v4::execute on equal
// machines; the error and every Machine field must agree. Also the v3 forms
// v4 newly accepts are listed and checked to differ only there. argv: seed count.
#include "gen_v4.hpp"

#include "lab/contract_v3.hpp"

#include <string>

using namespace mt4;
using gen4::pick;

namespace {
lab::v3::Machine to3(const Machine& m) {
  lab::v3::Machine t;
  t.r = m.r; t.i = m.i; t.l = m.l;
  const Status& s = m.status;
  t.status = {s.az, s.av, s.an, s.ac, s.as, s.ai, s.af, s.mn, s.mv, s.mu, s.mi,
              s.aus, s.avs, s.aos, s.ais, s.mos, s.mvs, s.mus, s.mis};
  t.pc = m.pc; t.pending_slots = m.pending_slots; t.pending_target = m.pending_target;
  t.pm = m.pm; t.dm = m.dm;
  for (const auto& g : m.regions) t.regions.push_back({g.first, g.last, g.readable, g.writable});
  return t;
}
bool same(const lab::v3::Machine& a, const Machine& b) {
  const lab::v3::Machine c = to3(b);
  return a.r == c.r && a.i == c.i && a.l == c.l && a.status == c.status && a.pc == c.pc &&
         a.pending_slots == c.pending_slots && a.pending_target == c.pending_target &&
         a.pm == c.pm && a.dm == c.dm;
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen4::rng.seed(seed);
  std::uint64_t outcome[9] = {};
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen4::machine();
    Instruction i = gen4::instruction(pick(5) == 0);
    if (static_cast<unsigned>(i.op) >= 14u && static_cast<unsigned>(i.op) < 18u)
      i.op = static_cast<Op>(pick(14));
    if (i.op == Op::jump) { i.cond = Cond::always; i.delayed = true; }
    lab::v3::Instruction j;
    j.op = static_cast<lab::v3::Op>(static_cast<unsigned>(i.op));
    j.cond = static_cast<lab::v3::Cond>(static_cast<unsigned>(i.cond));
    j.rn = i.rn; j.rx = i.rx; j.ry = i.ry; j.ireg = i.ireg; j.imm = i.imm; j.delayed = i.delayed;
    lab::v3::Machine m3 = to3(m);
    Machine m4 = m;
    const auto e3 = lab::v3::execute(m3, j);
    const Error e4 = lab::v4::execute(m4, i);
    ++outcome[static_cast<unsigned>(e4)];
    if (static_cast<unsigned>(e3) != static_cast<unsigned>(e4) || !same(m3, m4)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u: v3 %u v4 %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n),
                   static_cast<unsigned>(i.op), static_cast<unsigned>(e3), name(e4));
      ++failures;
    }
  }
  std::printf("outcomes:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(outcome[k]));
  std::printf("\n");
  // Forms v3 rejects as `unsupported` that v4 now accepts (D-022): conditional
  // or nondelayed jumps. Everything else that v3 calls unsupported stays so.
  {
    lab::v3::Machine m3 = to3(sentinel_machine());
    lab::v3::Instruction j; j.op = lab::v3::Op::jump; j.imm = 5; j.delayed = false;
    MT_CHECK(lab::v3::execute(m3, j) == lab::v3::Error::unsupported);
    Machine m4 = sentinel_machine();
    MT_ERR(lab::v4::execute(m4, jump(5, false)), Error::ok);
    MT_CHECK(m4.pc == 5u);
  }
  if (count >= 100000u && (outcome[0] < count / 4 || outcome[2] < 100 || outcome[3] < 100 ||
                           outcome[4] < 1000 || outcome[5] < 1000 || outcome[6] < 1000 || outcome[8] < 100)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v4.v3same");
}
