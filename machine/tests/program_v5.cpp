// machine.v5.program: seeded random straight-line and looping programs of
// conditional / nondelayed / delayed jumps (absolute and PC-relative, forward,
// backward, occasionally out of range), add_i32 counters, compute and
// multifunction ops. run() is compared with a loop of the reference ref5::step
// (same run rules: stop check, then step_limit, then step) as whole machines,
// together with RunResult.{error, steps, pc}. argv: seed count.
#include "gen_v5.hpp"
#include "ref_v5.hpp"
#include "stub5.hpp"

#include <string>

using namespace mt5;
using gen5::pick;

namespace {
lab::v5::RunResult ref_run(Machine& m, std::uint32_t stop, std::uint64_t max) {
  std::uint64_t steps = 0;
  for (;;) {
    if (m.pc == stop && m.pending_slots == 0u) return {Error::ok, steps, m.pc};
    if (steps == max) return {Error::step_limit, steps, m.pc};
    const Error e = ref5::step(m, [](std::uint64_t w) { return lab::v5::decode(w); });
    if (e != Error::ok) return {e, steps, m.pc};
    ++steps;
  }
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 20000u;
  gen5::rng.seed(seed);
  std::uint64_t res[9] = {}, total_steps = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen5::machine();
    m.pending_slots = 0;
    m.pc = 0x1000;
    const unsigned len = 4u + pick(12);
    for (unsigned k = 0; k < len; ++k) {
      Instruction i;
      switch (pick(5)) {
        case 0:  // absolute jump inside the program (forward or backward)
          i = jump(0x1000u + pick(len + 1u), pick(2) == 0, static_cast<Cond>(pick(7)));
          break;
        case 1:  // PC-relative jump inside the program, or rarely below address 0
          i = jump_pc(pick(30) == 0 ? -0x1001 - static_cast<std::int64_t>(k)
                                    : static_cast<std::int64_t>(pick(len + 1u)) - static_cast<std::int64_t>(k),
                      pick(2) == 0, static_cast<Cond>(pick(7)));
          break;
        case 2:  // counter: R15 = R15 + R14 drives az/an
          i = ins3(Op::add_i32, 15, 15, 14);
          break;
        default:
          i = gen5::instruction(pick(20) == 0);
          if (i.op == Op::dm_load || i.op == Op::dm_store) i.op = Op::nop;  // keep it moving
          break;
      }
      if (pick(25) != 0) m.pm[0x1000u + k] = stub5::word(i);
    }
    m.r[15] = 0u - (1u + pick(6)); m.r[14] = 1u;
    const std::uint32_t stop = 0x1000u + len;
    const std::uint64_t max = 1u + pick(60);
    Machine want = m;
    const lab::v5::RunResult wr = ref_run(want, stop, max);
    Machine got = m;
    const lab::v5::RunResult gr = lab::v5::run(got, stop, max);
    ++res[static_cast<unsigned>(gr.error)];
    total_steps += gr.steps;
    if (gr.error != wr.error || gr.steps != wr.steps || gr.pc != wr.pc || !(got == want)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu: got %s steps %llu pc %x; want %s steps %llu pc %x\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), name(gr.error),
                   static_cast<unsigned long long>(gr.steps), gr.pc, name(wr.error),
                   static_cast<unsigned long long>(wr.steps), wr.pc);
      ++failures;
    }
  }
  std::printf("run results:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(res[k]));
  std::printf(" total steps=%llu\n", static_cast<unsigned long long>(total_steps));
  if (count >= 10000u && (res[0] < count / 20 || res[7] < count / 20 || res[8] < count / 100 ||
                          res[4] < count / 100 || res[6] < count / 100)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v5.program");
}
