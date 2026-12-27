// machine.v7.program: seeded random programs with counter loops. Main code at
// 0x1000 is a random tree of DO UNTIL LCE loops (nesting up to 7, bodies of
// 1-4 items, counts 1-3 from DATA or from R13, inner loops closed by fillers
// so the outer end is 3 or more past the inner end, sometimes only 1-2, DOs
// placed among an outer loop's last instructions), straight-line computes,
// calls to a subroutine at 0x1800 that runs its own loop and returns,
// branches inside loop bodies (rejected), and a DO in a delay slot.
// run() is compared with a loop of ref7::step (stop check, then step_limit,
// then step) as whole machines, both stacks included, together with
// RunResult.{error, steps, pc}. argv: seed count.
#include "gen_v7.hpp"
#include "ref_v7.hpp"
#include "stub7.hpp"

#include <string>

using namespace mt7;
using gen7::pick;

namespace {
lab::v7::RunResult ref_run(Machine& m, std::uint32_t stop, std::uint64_t max, std::size_t& depth) {
  std::uint64_t steps = 0;
  for (;;) {
    if (m.loop_stack.size() > depth) depth = m.loop_stack.size();
    if (m.pc == stop && m.pending_slots == 0u) return {Error::ok, steps, m.pc};
    if (steps == max) return {Error::step_limit, steps, m.pc};
    const Error e = ref7::step(m, [](std::uint64_t w) { return lab::v7::decode(w); });
    if (e != Error::ok) return {e, steps, m.pc};
    ++steps;
  }
}

constexpr std::uint32_t base = 0x1000, sub = 0x1800;
Machine* cur = nullptr;
void put(std::uint32_t a, const Instruction& i) { cur->pm[a] = stub7::word(i); }

Instruction counter() { return ins3(Op::add_i32, 1u + pick(8), 1u + pick(8), 14); }

Instruction plain(std::uint32_t at, unsigned depth) {
  switch (pick(24)) {
    case 0:  // a branch: fine outside a loop, rejected inside
      return pick(2) ? jump(at + 1u, false) : jump_pc6(1, false, static_cast<Cond>(pick(7)));
    case 1: return call(sub);
    case 2: case 3: {
      Instruction i = gen7::instruction(pick(20) == 0);
      while (gen7::is_branch_op(i.op) || gen7::is_do_op(i.op) || i.op == Op::dm_load || i.op == Op::dm_store)
        i = gen7::instruction(pick(20) == 0);
      return i;
    }
    default:
      (void)depth;
      return counter();
  }
}

bool emit_item(std::uint32_t& a, unsigned depth);

// A loop at a: DO, body, fillers; returns true (it was a loop).
void emit_loop(std::uint32_t& a, unsigned depth) {
  const std::uint32_t p = a++;
  const unsigned items = 1u + pick(4);
  bool last_loop = false;
  for (unsigned k = 0; k < items; ++k) last_loop = emit_item(a, depth + 1u);
  if (last_loop) {  // close the inner loop: normally 3 fillers, sometimes too few
    const unsigned f = pick(10) == 0 ? pick(3) : 3u + pick(2);
    for (unsigned k = 0; k < f; ++k) put(a++, counter());
  }
  const std::uint32_t e = a - 1u;
  std::int64_t rel = static_cast<std::int64_t>(e) - p;
  if (pick(40) == 0) rel -= 1 + pick(2);  // end inside the body: breaks nesting or length
  Instruction d = pick(3) == 0 ? do_lce_r(rel, 13) : do_lce(rel, 1u + pick(3));
  if (pick(50) == 0) d = do_lce(rel, 0);
  put(p, d);
}

bool emit_item(std::uint32_t& a, unsigned depth) {
  if (depth < 7u && pick(depth == 0u ? 2 : 4) == 0) {
    emit_loop(a, depth);
    return true;
  }
  if (pick(60) == 0) {  // a DO in a delay slot
    put(a, jump(a + 3u, true));
    put(a + 1u, counter());
    put(a + 2u, do_lce(1, 2));
    put(a + 3u, counter());
    a += 4u;
    return false;
  }
  put(a, plain(a, depth));
  ++a;
  return false;
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 20000u;
  gen7::rng.seed(seed);
  std::uint64_t res[9] = {}, total_steps = 0, deep = 0, six = 0, loops_done = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen7::machine();
    m.pending_slots = 0;
    m.pc = base;
    m.loop_stack.clear();
    if (pick(4) != 0) m.pc_stack.clear();
    else if (m.pc_stack.size() > 26u) m.pc_stack.resize(20u + pick(9));
    cur = &m;
    std::uint32_t a = base;
    const unsigned items = 1u + pick(5);
    for (unsigned k = 0; k < items; ++k) emit_item(a, 0);
    const std::uint32_t stop = a;
    std::uint32_t s = sub;  // subroutine: a loop, then RTS
    emit_loop(s, 0);
    put(s, rts());
    m.r[13] = pick(8) == 0 ? 0u : 1u + pick(3);
    m.r[14] = 1u;
    const std::uint64_t max = pick(4) == 0 ? 1u + pick(60) : 1u + pick(3000);
    Machine want = m;
    std::size_t depth = 0;
    const lab::v7::RunResult wr = ref_run(want, stop, max, depth);
    Machine got = m;
    const lab::v7::RunResult gr = lab::v7::run(got, stop, max);
    ++res[static_cast<unsigned>(gr.error)];
    total_steps += gr.steps;
    if (depth >= 3u) ++deep;
    if (depth >= 6u) ++six;
    if (gr.error == Error::ok && depth > 0u) ++loops_done;
    if (gr.error != wr.error || gr.steps != wr.steps || gr.pc != wr.pc || !(got == want)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu: got %s steps %llu pc %x loops %zu; want %s steps %llu pc %x loops %zu\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), name(gr.error),
                   static_cast<unsigned long long>(gr.steps), gr.pc, got.loop_stack.size(), name(wr.error),
                   static_cast<unsigned long long>(wr.steps), wr.pc, want.loop_stack.size());
      ++failures;
    }
  }
  std::printf("run results:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(res[k]));
  std::printf(" total steps=%llu depth>=3: %llu depth>=6: %llu completed with loops: %llu\n",
              static_cast<unsigned long long>(total_steps), static_cast<unsigned long long>(deep),
              static_cast<unsigned long long>(six), static_cast<unsigned long long>(loops_done));
  if (count >= 10000u && (res[0] < count / 20 || res[6] < count / 50 || res[7] < count / 100 ||
                          res[8] < 20 || deep < count / 50 || six < 10 || loops_done < count / 50)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v7.program");
}
