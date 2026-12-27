// machine.v6.program: seeded random programs with subroutines. A main block at
// 0x1000 and three subroutines at 0x1018/0x1020/0x1028 that end in RTS
// (balanced) mixed with stray RTS, calls without return, recursive calls that
// overflow the 28-entry domain, initial non-empty stacks (unbalanced), Type 9
// short branches with parallel or ELSE compute, jumps, counters and compute.
// run() is compared with a loop of the reference ref6::step (stop check, then
// step_limit, then step) as whole machines, PC stack included, together with
// RunResult.{error, steps, pc}. argv: seed count.
#include "gen_v6.hpp"
#include "ref_v6.hpp"
#include "stub6.hpp"

#include <string>

using namespace mt6;
using gen6::pick;

namespace {
lab::v6::RunResult ref_run(Machine& m, std::uint32_t stop, std::uint64_t max, std::size_t& depth) {
  std::uint64_t steps = 0;
  for (;;) {
    if (m.pc_stack.size() > depth) depth = m.pc_stack.size();
    if (m.pc == stop && m.pending_slots == 0u) return {Error::ok, steps, m.pc};
    if (steps == max) return {Error::step_limit, steps, m.pc};
    const Error e = ref6::step(m, [](std::uint64_t w) { return lab::v6::decode(w); });
    if (e != Error::ok) return {e, steps, m.pc};
    ++steps;
  }
}

constexpr std::uint32_t base = 0x1000, subs[3] = {0x1018, 0x1020, 0x1028};

Cond cond() { return pick(2) ? Cond::always : static_cast<Cond>(pick(7)); }

// A call from address `at` to `to`, in one of the three call forms.
Instruction call_to(std::uint32_t at, std::uint32_t to) {
  const std::int64_t rel = static_cast<std::int64_t>(to) - static_cast<std::int64_t>(at);
  const bool db = pick(2) == 0;
  switch (pick(3)) {
    case 0: return call(to, db, cond());
    case 1: return call_pc(rel, db, cond());
    default:
      if (rel >= -32 && rel <= 31) {
        Instruction i = call_pc6(rel, db, cond());
        if (pick(2) == 0) {
          const Instruction c = ins3(Op::add_i32, 13, 13, 14);
          i = with_compute(i, c, i.cond != Cond::always);
        }
        return i;
      }
      return call_pc(rel, db, cond());
  }
}

Instruction ret() {
  Instruction r = rts(pick(2) == 0, pick(3) == 0 ? static_cast<Cond>(pick(7)) : Cond::always);
  if (pick(3) == 0) r = with_compute(r, ins3(Op::add_i32, 12, 12, 14), r.cond != Cond::always);
  return r;
}

Instruction body(std::uint32_t at, std::uint32_t lo, std::uint32_t hi) {
  switch (pick(9)) {
    case 0: case 1: return call_to(at, subs[pick(3)]);
    case 2: return ins3(Op::add_i32, 15, 15, 14);  // counter drives az/an
    case 3: {  // short jump inside [lo, hi], parallel or ELSE compute
      const std::int64_t rel = static_cast<std::int64_t>(lo + pick(hi - lo + 1u)) - at;
      Instruction j = jump_pc6(rel < -32 || rel > 31 ? 1 : rel, pick(2) == 0, cond());
      if (pick(2) == 0) j = with_compute(j, ins3(Op::add_i32, 11, 11, 14), j.cond != Cond::always);
      return j;
    }
    case 4: return jump(lo + pick(hi - lo + 1u), pick(2) == 0, cond());
    case 5: if (pick(4) == 0) return ret(); [[fallthrough]];  // stray or early return
    case 6: case 7: return ins3(Op::add_i32, pick(9), pick(9), 14);
    default: {
      Instruction i = gen6::instruction(pick(25) == 0);
      while (gen6::is_branch_op(i.op) && pick(4) != 0) i = gen6::instruction(pick(25) == 0);
      if (i.op == Op::dm_load || i.op == Op::dm_store) i.op = Op::nop;
      return i;
    }
  }
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 20000u;
  gen6::rng.seed(seed);
  std::uint64_t res[9] = {}, total_steps = 0, deep = 0, returned = 0, full_hit = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen6::machine();
    m.pending_slots = 0;
    m.pc = base;
    if (pick(3) != 0) m.pc_stack.clear();  // balanced start, mostly
    const unsigned len = 4u + pick(16);   // main: base .. base + len - 1 (< 0x1018)
    for (unsigned k = 0; k < len; ++k)
      if (pick(30) != 0) m.pm[base + k] = stub6::word(body(base + k, base, base + len));
    for (std::uint32_t s : subs) {        // each subroutine: 1-6 words, then RTS (and two slots)
      const unsigned sl = 1u + pick(6);
      for (unsigned k = 0; k < sl && s + k < s + 8u; ++k)
        m.pm[s + k] = stub6::word(pick(3) == 0 ? body(s + k, s, s + 7u) : ins3(Op::add_i32, 10, 10, 14));
      m.pm[s + (sl > 5u ? 5u : sl)] = stub6::word(ret());
      m.pm[s + 6u] = stub6::word(ins3(Op::add_i32, 9, 9, 14));
      m.pm[s + 7u] = stub6::word(ins3(Op::add_i32, 9, 9, 14));
    }
    m.r[15] = 0u - (1u + pick(6)); m.r[14] = 1u;
    const std::uint32_t stop = base + len;
    const std::uint64_t max = 1u + pick(80);
    Machine want = m;
    std::size_t depth = 0;
    const lab::v6::RunResult wr = ref_run(want, stop, max, depth);
    Machine got = m;
    const lab::v6::RunResult gr = lab::v6::run(got, stop, max);
    ++res[static_cast<unsigned>(gr.error)];
    total_steps += gr.steps;
    if (depth >= 3u) ++deep;
    if (depth == 28u) ++full_hit;
    if (gr.error == Error::ok && depth > 0u && got.pc_stack.size() == m.pc_stack.size()) ++returned;
    if (gr.error != wr.error || gr.steps != wr.steps || gr.pc != wr.pc || !(got == want)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu: got %s steps %llu pc %x depth %zu; want %s steps %llu pc %x depth %zu\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), name(gr.error),
                   static_cast<unsigned long long>(gr.steps), gr.pc, got.pc_stack.size(), name(wr.error),
                   static_cast<unsigned long long>(wr.steps), wr.pc, want.pc_stack.size());
      ++failures;
    }
  }
  std::printf("run results:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(res[k]));
  std::printf(" total steps=%llu depth>=3: %llu depth 28: %llu balanced returns: %llu\n",
              static_cast<unsigned long long>(total_steps), static_cast<unsigned long long>(deep),
              static_cast<unsigned long long>(full_hit), static_cast<unsigned long long>(returned));
  if (count >= 10000u && (res[0] < count / 50 || res[7] < count / 20 || res[8] < count / 100 ||
                          res[6] < count / 100 || deep < count / 50 || full_hit < 10 || returned < 100)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v6.program");
}
