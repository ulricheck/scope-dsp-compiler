// machine.v9.random: seeded random single instructions on random machines
// (gen9: a third v0.8 forms, including Type 15 with L != 0, DO, branches and
// computes; the rest the 11 D-029 moves with edge-aimed I, M, L, B and wild
// fields). Each case is checked twice against the independent reference
// ref_v9.hpp, as whole machines: execute() vs ref9::exec, and step() (stub
// decoder) vs ref9::step. A coverage guard requires every outcome class for
// every new op, circular wraps both ways, B writes and Type 15 with L != 0.
// argv: seed count.
#include "gen_v9.hpp"
#include "ref_v9.hpp"
#include "stub9.hpp"

#include <string>

using namespace mt9;
using gen7::pick;

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen7::rng.seed(seed);
  std::uint64_t outcome[59][9] = {};
  std::uint64_t wrap_up = 0, wrap_down = 0, circ_ok = 0, b_writes = 0, t15_l = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen9::machine();
    Instruction ins = gen9::instruction(pick(4) == 0);
    if (ins.op == Op::dm_load || ins.op == Op::dm_store) gen9::setup(m, ins);
    if (ref9::new_op(ins.op)) {
      gen9::setup(m, ins);
      if (pick(2) == 0) m.loop_stack.clear();
      if (pick(2) == 0) m.pending_slots = 0;
    }
    Machine want = m;
    const Error we = ref9::exec(want, ins);
    Machine got = m;
    const Error ge = lab::v9::execute(got, ins);
    const unsigned op = static_cast<unsigned>(ins.op);
    if (op < 59u) ++outcome[op][static_cast<unsigned>(ge)];
    if (ge == Error::ok && ref9::type3(ins.op) && ref9::posts(ins.op) && m.l[ins.ireg] != 0u) {
      ++circ_ok;
      const std::int64_t lin = std::int64_t{m.i[ins.ireg]} + static_cast<std::int32_t>(m.m[ins.mreg]);
      if (std::int64_t{got.i[ins.ireg]} < lin) ++wrap_up;
      if (std::int64_t{got.i[ins.ireg]} > lin) ++wrap_down;
    }
    if (ge == Error::ok && ref9::dagop(ins.op) && ins.op != Op::dag_store_abs && ins.dag == Dag::b) ++b_writes;
    if (ge == Error::ok && (ins.op == Op::dm_load || ins.op == Op::dm_store) && m.l[ins.ireg] != 0u) ++t15_l;
    bool bad = ge != we || !(got == want);
    Machine sm = m;
    if (pick(16) == 0) sm.pc = 0xffffffu - pick(3);
    if (!sm.loop_stack.empty() && pick(3) == 0) sm.pc = sm.loop_stack.back().end;
    sm.pm[sm.pc] = stub9::word(ins);
    Machine sw = sm;
    const Error swe = ref9::step(sw, [](std::uint64_t w) { return lab::v9::decode(w); });
    const Error sge = lab::v9::step(sm);
    if (sge != swe || !(sm == sw)) bad = true;
    if (bad) {
      const unsigned a = ins.ireg < 8u ? ins.ireg : 0u;
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u cond%u rn%u ireg%u mreg%u imm=%08x dag%u "
                   "I=%08x L=%08x B=%08x M=%08x: exec got %s want %s; step got %s want %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), op,
                   static_cast<unsigned>(ins.cond), ins.rn, ins.ireg, ins.mreg, ins.imm,
                   static_cast<unsigned>(ins.dag), m.i[a], m.l[a], m.b[a], m.m[ins.mreg < 8u ? ins.mreg : 0u],
                   name(ge), name(we), name(sge), name(swe));
      ++failures;
    }
  }
  std::printf("v0.9 op outcomes (ok/unsupported/bad_register/bad_address/unsupported_state):\n");
  for (unsigned op = 48; op < 59; ++op)
    std::printf("  op%-2u %llu %llu %llu %llu %llu\n", op, static_cast<unsigned long long>(outcome[op][0]),
                static_cast<unsigned long long>(outcome[op][2]), static_cast<unsigned long long>(outcome[op][3]),
                static_cast<unsigned long long>(outcome[op][5]), static_cast<unsigned long long>(outcome[op][6]));
  std::printf("circular ok=%llu wrap_up=%llu wrap_down=%llu b_writes=%llu type15_L!=0 ok=%llu\n",
              static_cast<unsigned long long>(circ_ok), static_cast<unsigned long long>(wrap_up),
              static_cast<unsigned long long>(wrap_down), static_cast<unsigned long long>(b_writes),
              static_cast<unsigned long long>(t15_l));
  if (count >= 100000u) {
    for (unsigned op = 48; op < 59; ++op) {
      const Op o = static_cast<Op>(op);
      const bool post = ref9::posts(o);
      const bool addr = o != Op::dag_load_imm;
      if (outcome[op][0] < 500 || outcome[op][2] < 50 || outcome[op][3] < 50 || (addr && outcome[op][5] < 100) ||
          (post && outcome[op][6] < 200) || (!post && outcome[op][6] != 0)) {
        std::fprintf(stderr, "FAIL coverage op%u\n", op);
        ++failures;
      }
    }
    if (wrap_up < 300 || wrap_down < 300 || b_writes < 300 || t15_l < 100) {
      std::fprintf(stderr, "FAIL coverage\n");
      ++failures;
    }
  }
  return finish("machine.v9.random");
}
