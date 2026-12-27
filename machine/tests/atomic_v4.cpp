// machine.v4.atomic: every error path of lab::v4::execute() and step() leaves
// the whole Machine bit-identical (random machines, random and invalid
// instructions, stub error words, pc bounds). A coverage guard requires every
// execute and step error class, and every error class for the v0.4 ops.
// argv: seed count.
#include "gen_v4.hpp"
#include "stub4.hpp"

#include <string>

using namespace mt4;
using gen4::pick;

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 40000u;
  gen4::rng.seed(seed);
  std::uint64_t ex[9] = {}, st[9] = {}, v4err[4][9] = {};
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen4::machine();
    m.pc = pick(12) == 0 ? 0xffffffu : 0x100u + pick(8);
    if (pick(25) == 0) m.pc = 0x01000000u;
    for (std::uint32_t a = 0x100u; a < 0x108u; ++a) {
      if (pick(6) == 0) continue;
      switch (pick(7)) {
        case 0: m.pm[a] = stub4::word_error(Error::bad_word); break;
        case 1: m.pm[a] = stub4::word_error(Error::unsupported); break;
        case 2: m.pm[a] = stub4::word_empty(); break;
        case 3: m.pm[a] = 0x0001000000000000ULL | gen4::u32(); break;
        default: m.pm[a] = stub4::word(gen4::instruction(true)); break;
      }
    }
    m.pm[0xffffffu] = stub4::word(pick(2) ? gen4::instruction(true) : mem(Op::load_imm, 0, 1));
    m.pm[0x01000000u] = stub4::word(mem(Op::load_imm, 0, 1));
    m.regions = {{0x5000u, 0x50ffu, true, true}, {0x5100u, 0x51ffu, true, false},
                 {0x5200u, 0x52ffu, false, true}};
    const Instruction ins = gen4::instruction(true);
    Machine a = m;
    const Error e = lab::v4::execute(a, ins);
    ++ex[static_cast<unsigned>(e)];
    const unsigned op = static_cast<unsigned>(ins.op);
    if (op >= 14u && op < 18u) ++v4err[op - 14u][static_cast<unsigned>(e)];
    if (e != Error::ok && !(a == m)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu: execute changed machine on %s (op%u)\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), name(e), op);
      ++failures;
    }
    Machine b = m;
    const Error se = lab::v4::step(b);
    ++st[static_cast<unsigned>(se)];
    if (se != Error::ok && !(b == m)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu: step changed machine on %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), name(se));
      ++failures;
    }
    Machine c = m;
    const lab::v4::RunResult rr = lab::v4::run(c, 0x0fffffffu, 1u + pick(6));
    if (rr.error != Error::ok && rr.error != Error::step_limit) {
      // run's state is the state before the failing step: one more step must fail the same way.
      Machine d = c;
      if (lab::v4::step(d) != rr.error || !(d == c)) {
        std::fprintf(stderr, "FAIL seed %llu case %llu: run error not reproducible\n",
                     static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n));
        ++failures;
      }
    }
  }
  std::printf("execute:");
  for (unsigned k = 0; k < 9; ++k) std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(ex[k]));
  std::printf("\nstep:");
  for (unsigned k = 0; k < 9; ++k) std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(st[k]));
  std::printf("\n");
  if (count >= 20000u) {
    for (unsigned k : {0u, 2u, 3u, 4u, 5u, 6u, 8u})
      if (ex[k] == 0) { std::fprintf(stderr, "FAIL coverage execute %s\n", name(static_cast<Error>(k))); ++failures; }
    for (unsigned k : {0u, 1u, 2u, 3u, 4u, 5u, 6u, 8u})
      if (st[k] == 0) { std::fprintf(stderr, "FAIL coverage step %s\n", name(static_cast<Error>(k))); ++failures; }
    for (unsigned op = 0; op < 4; ++op)
      for (unsigned k : {2u, 3u, 4u, 6u})
        if (v4err[op][k] == 0) { std::fprintf(stderr, "FAIL coverage op%u %s\n", op + 14u, name(static_cast<Error>(k))); ++failures; }
  }
  return finish("machine.v4.atomic");
}
