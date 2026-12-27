// machine.v9.v8same: on v0.8 instructions lab::v9 behaves exactly as lab::v8,
// apart from the Type 15 relaxation (DOMAIN_V9 §3): dm_load / dm_store with
// L[ireg] != 0 is a premodify that ignores L. For those two ops the v8 run
// gets L[ireg] = 0 (and the real L is restored before the comparison); every
// other instruction runs on the identical machine. Random v0.8 instructions
// (gen8: computes, branches with cop, DO, memory, wild fields; unknown v0.8
// op values mapped to unknown v0.9 values) on random machines with random M
// and B, through execute() and both step()s; the error and every Machine
// field must agree, and M and B must be untouched. argv: seed count.
#include "gen_v9.hpp"
#include "ref_v9.hpp"
#include "stub8.hpp"
#include "stub9.hpp"

#include <string>

using namespace mt9;
using gen7::pick;

namespace {
// Compare everything except pm (the two stubs use different made-up words).
bool same(const lab::v8::Machine& a, const Machine& b, const Machine& orig) {
  const lab::v8::Machine c = ref9::to8(b);
  return a.r == c.r && a.i == c.i && a.l == c.l && a.status == c.status && a.pc == c.pc &&
         a.pending_slots == c.pending_slots && a.pending_target == c.pending_target && a.dm == c.dm &&
         a.regions == c.regions && a.pc_stack == c.pc_stack && a.loop_stack == c.loop_stack &&
         b.m == orig.m && b.b == orig.b;
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen7::rng.seed(seed);
  std::uint64_t outcome[9] = {}, relaxed = 0, v8_state = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    lab::v8::Machine m8 = gen8::machine();
    const lab::v8::Instruction j = gen8::instruction(pick(5) == 0);
    if (j.op == lab::v8::Op::do_lce_r && j.rx < 16u && pick(2) == 0) m8.r[j.rx] = gen7::do_count();
    const bool t15 = j.op == lab::v8::Op::dm_load || j.op == lab::v8::Op::dm_store;
    if (t15 && j.ireg < 8u && pick(4) != 0) m8.l[j.ireg] = pick(2) ? gen7::u32() : 1u + pick(8);
    if (t15 && j.ireg < 8u && pick(2) == 0) m8.dm[m8.i[j.ireg] + j.imm] = gen7::u32();
    const Instruction i = ref9::from8(j);
    Machine extra;
    for (unsigned k = 0; k < 8; ++k) { extra.m[k] = gen7::u32(); extra.b[k] = gen7::u32(); }
    const Machine m = ref9::from8(m8, extra);
    // The v8 run: L[ireg] = 0 for Type 15 (the one documented difference).
    lab::v8::Machine p8 = m8;
    const bool relax = t15 && j.ireg < 8u && m8.l[j.ireg] != 0u;
    if (relax) {
      ++relaxed;
      lab::v8::Machine q = m8;
      if (lab::v8::execute(q, j) == lab::v8::Error::unsupported_state) ++v8_state;
      p8.l[j.ireg] = 0u;
    }
    lab::v8::Machine a = p8;
    Machine b = m;
    const unsigned e8 = static_cast<unsigned>(lab::v8::execute(a, j));
    const Error e9 = lab::v9::execute(b, i);
    if (relax) a.l = m8.l;  // L is not written by a v0.8 op, on ok or on error
    ++outcome[static_cast<unsigned>(e9)];
    lab::v8::Machine s8 = p8;
    Machine s9 = m;
    if (!s9.loop_stack.empty() && pick(3) == 0) s8.pc = s9.pc = s9.loop_stack.back().end;
    s8.pm[s8.pc] = stub8::word(j);
    s9.pm[s9.pc] = stub9::word(i);
    const unsigned t8 = static_cast<unsigned>(lab::v8::step(s8));
    const Error t9 = lab::v9::step(s9);
    if (relax) s8.l = m8.l;
    if (e8 != static_cast<unsigned>(e9) || !same(a, b, m) || t8 != static_cast<unsigned>(t9) ||
        !same(s8, s9, m)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u: execute v8 %u v9 %s; step v8 %u v9 %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n),
                   static_cast<unsigned>(j.op), e8, name(e9), t8, name(t9));
      ++failures;
    }
  }
  std::printf("outcomes:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(outcome[k]));
  std::printf(" relaxed=%llu (v8 unsupported_state %llu)\n", static_cast<unsigned long long>(relaxed),
              static_cast<unsigned long long>(v8_state));
  if (count >= 100000u && (outcome[0] < count / 5 || outcome[2] < 100 || outcome[3] < 100 ||
                           outcome[4] < 1000 || outcome[5] < 1000 || outcome[6] < 1000 || outcome[8] < 100 ||
                           v8_state < 400)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v9.v8same");
}
