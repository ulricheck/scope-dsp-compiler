// machine.v7.atomic: every error path of lab::v7::execute(), step() and run()
// leaves the whole Machine bit-identical, PC and loop stacks included (random
// machines with PC stacks of every depth and random loop stacks, pc often on
// a loop end, random and invalid instructions including DO forms, stub error
// words, pc bounds). A coverage guard requires every execute and step error
// class, every error class of the v0.6 branch ops and of both DO ops, and
// errors of steps at a loop end.
// argv: seed count.
#include "gen_v7.hpp"
#include "stub7.hpp"

#include <string>

using namespace mt7;
using gen7::pick;

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 40000u;
  gen7::rng.seed(seed);
  std::uint64_t ex[9] = {}, st[9] = {}, oerr[7][9] = {}, end_err = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen7::machine();
    m.pc = pick(12) == 0 ? 0xffffffu : 0x100u + pick(8);
    if (pick(25) == 0) m.pc = 0x01000000u;
    for (std::uint32_t a = 0x100u; a < 0x108u; ++a) {
      if (pick(6) == 0) continue;
      switch (pick(7)) {
        case 0: m.pm[a] = stub7::word_error(Error::bad_word); break;
        case 1: m.pm[a] = stub7::word_error(Error::unsupported); break;
        case 2: m.pm[a] = stub7::word_empty(); break;
        case 3: m.pm[a] = 0x0001000000000000ULL | gen7::u32(); break;
        default: m.pm[a] = stub7::word(gen7::instruction(true)); break;
      }
    }
    m.pm[0xffffffu] = stub7::word(pick(2) ? gen7::instruction(true) : mem(Op::load_imm, 0, 1));
    m.pm[0x01000000u] = stub7::word(mem(Op::load_imm, 0, 1));
    m.regions = {{0x5000u, 0x50ffu, true, true}, {0x5100u, 0x51ffu, true, false},
                 {0x5200u, 0x52ffu, false, true}};
    if (!m.loop_stack.empty() && pick(2) == 0) {  // a loop ending inside the program window
      m.loop_stack.back().end = 0x100u + pick(8);
      if (pick(2) == 0) m.pc = m.loop_stack.back().end;
    }
    Instruction ins = gen7::instruction(true);
    if (ins.op == Op::do_lce_r && ins.rx < 16u && pick(2) == 0) m.r[ins.rx] = gen7::do_count();
    Machine a = m;
    const Error e = lab::v7::execute(a, ins);
    ++ex[static_cast<unsigned>(e)];
    const unsigned op = static_cast<unsigned>(ins.op);
    if (op >= 19u && op < 26u) ++oerr[op - 19u][static_cast<unsigned>(e)];
    if (e != Error::ok && !(a == m)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu: execute changed machine on %s (op%u)\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), name(e), op);
      ++failures;
    }
    Machine b = m;
    const Error se = lab::v7::step(b);
    ++st[static_cast<unsigned>(se)];
    if (se != Error::ok && m.pending_slots == 0u && !m.loop_stack.empty() && m.pc == m.loop_stack.back().end) ++end_err;
    if (se != Error::ok && !(b == m)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu: step changed machine on %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), name(se));
      ++failures;
    }
    Machine c = m;
    const lab::v7::RunResult rr = lab::v7::run(c, 0x0fffffffu, 1u + pick(6));
    if (rr.error != Error::ok && rr.error != Error::step_limit) {
      // run's state is the state before the failing step: one more step must fail the same way.
      Machine d = c;
      if (lab::v7::step(d) != rr.error || !(d == c)) {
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
  std::printf("\nstep errors at a loop end: %llu\n", static_cast<unsigned long long>(end_err));
  if (count >= 20000u) {
    for (unsigned op = 5; op < 7; ++op)
      for (unsigned k : {0u, 2u, 6u, 8u})
        if (oerr[op][k] == 0) { std::fprintf(stderr, "FAIL coverage op%u %s\n", op + 19u, name(static_cast<Error>(k))); ++failures; }
    if (oerr[6][3] == 0 || end_err < 100) { std::fprintf(stderr, "FAIL coverage do_lce_r / loop end\n"); ++failures; }
    for (unsigned k : {0u, 2u, 3u, 4u, 5u, 6u, 8u})
      if (ex[k] == 0) { std::fprintf(stderr, "FAIL coverage execute %s\n", name(static_cast<Error>(k))); ++failures; }
    for (unsigned k : {0u, 1u, 2u, 3u, 4u, 5u, 6u, 8u})
      if (st[k] == 0) { std::fprintf(stderr, "FAIL coverage step %s\n", name(static_cast<Error>(k))); ++failures; }
    // v0.6 ops (call, call_pc, rts, jump_pc6, call_pc6): every error class they can reach
    for (unsigned op = 0; op < 5; ++op)
      for (unsigned k : {0u, 2u, 6u, 8u})
        if (oerr[op][k] == 0) { std::fprintf(stderr, "FAIL coverage op%u %s\n", op + 19u, name(static_cast<Error>(k))); ++failures; }
    for (unsigned op = 2; op < 5; ++op)
      for (unsigned k : {3u, 4u})
        if (oerr[op][k] == 0) { std::fprintf(stderr, "FAIL coverage op%u %s\n", op + 19u, name(static_cast<Error>(k))); ++failures; }
  }
  return finish("machine.v7.atomic");
}
