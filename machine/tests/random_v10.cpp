// machine.v10.random: seeded random single instructions on random machines
// (gen10: a quarter v0.9 forms; the rest the 30 D-030 shifter ops, standalone
// with IF c or as the cop of rts / jump_pc6 / call_pc6, with edge-aimed
// operands and wild fields). Each case is checked twice against the
// independent reference ref_v10.hpp, as whole machines: execute() vs
// ref10::exec, and step() (stub decoder) vs ref10::step. A coverage guard
// requires, for every shifter op, ok, unsupported, bad_register and
// unsupported_number outcomes, sv = 1 and sz = 1 results, and cop runs.
// argv: seed count.
#include "gen_v10.hpp"
#include "ref_v10.hpp"
#include "stub10.hpp"

#include <string>

using namespace mt10;
using gen7::pick;

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen7::rng.seed(seed);
  std::uint64_t outcome[30][9] = {}, sv1[30] = {}, sz1[30] = {}, cop_ok[30] = {}, old_ok = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen10::machine();
    const bool wild = pick(4) == 0;
    Instruction ins = gen10::instruction(wild);
    const bool as_cop = ref10::shifter(ins.cop) && ref10::branch(ins.op);
    const Op f = as_cop ? ins.cop : ins.op;
    if (ref10::shifter(f)) {
      gen10::operands(m, ins, f);
      if (pick(2) == 0) m.loop_stack.clear();
      if (pick(2) == 0) m.pending_slots = 0;
      if (as_cop && pick(2) == 0 && m.pc_stack.empty()) m.pc_stack.push_back(pick(0x1000));
    } else if (ins.op == Op::dm_load || ins.op == Op::dm_store || ref9::new_op(ref10::to9(ins).op)) {
      lab::v9::Machine t = ref10::to9(m);
      lab::v9::Instruction j = ref10::to9(ins);
      gen9::setup(t, j);
      m = ref10::from9(t, m.status);
      ins = ref10::from9(j);
    }
    Machine want = m;
    const Error we = ref10::exec(want, ins);
    Machine got = m;
    const Error ge = lab::v10::execute(got, ins);
    if (ref10::shifter(f)) {
      const unsigned k = static_cast<unsigned>(f) - static_cast<unsigned>(Op::lshift_r);
      ++outcome[k][static_cast<unsigned>(ge)];
      const bool ran = ge == Error::ok && ins.cond == Cond::always && !ins.else_compute;  // TRUE: it ran
      if (ran && got.status.sv) ++sv1[k];
      if (ran && got.status.sz) ++sz1[k];
      if (ge == Error::ok && as_cop) ++cop_ok[k];
    } else if (ge == Error::ok) {
      ++old_ok;
    }
    bool bad = ge != we || !(got == want);
    Machine sm = m;
    if (pick(16) == 0) sm.pc = 0xffffffu - pick(3);
    if (!sm.loop_stack.empty() && pick(3) == 0) sm.pc = sm.loop_stack.back().end;
    sm.pm[sm.pc] = stub10::word(ins);
    Machine sw = sm;
    const Error swe = ref10::step(sw, [](std::uint64_t w) { return lab::v10::decode(w); });
    const Error sge = lab::v10::step(sm);
    if (sge != swe || !(sm == sw)) bad = true;
    if (bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u cop%u cond%u else%u rn%u rx%u ry%u imm=%08x "
                   "x=%08x y=%08x z=%08x st=%06x: exec got %s want %s (r=%08x/%08x st=%06x/%06x); step got %s want %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n),
                   static_cast<unsigned>(ins.op), static_cast<unsigned>(ins.cop), static_cast<unsigned>(ins.cond),
                   ins.else_compute ? 1u : 0u, ins.rn, ins.rx, ins.ry, ins.imm, m.r[ins.rx & 15u], m.r[ins.ry & 15u],
                   m.r[ins.rn & 15u], mask(m.status), name(ge), name(we), got.r[ins.rn & 15u], want.r[ins.rn & 15u],
                   mask(got.status), mask(want.status), name(sge), name(swe));
      ++failures;
    }
  }
  std::printf("shifter op outcomes (ok/unsupported/bad_register/unsupported_number/unsupported_state) sv1 sz1 cop_ok:\n");
  for (unsigned k = 0; k < 30; ++k)
    std::printf("  op%-2u %llu %llu %llu %llu %llu  %llu %llu %llu\n", 59u + k,
                static_cast<unsigned long long>(outcome[k][0]), static_cast<unsigned long long>(outcome[k][2]),
                static_cast<unsigned long long>(outcome[k][3]), static_cast<unsigned long long>(outcome[k][4]),
                static_cast<unsigned long long>(outcome[k][6]), static_cast<unsigned long long>(sv1[k]),
                static_cast<unsigned long long>(sz1[k]), static_cast<unsigned long long>(cop_ok[k]));
  std::printf("v0.9 ok=%llu\n", static_cast<unsigned long long>(old_ok));
  if (count >= 100000u) {
    for (unsigned k = 0; k < 30; ++k) {
      const Op o = static_cast<Op>(static_cast<unsigned>(Op::lshift_r) + k);
      const unsigned kd = ref10::kind(o);
      const bool sv_possible = kd <= ref10::OASH ? kd != ref10::ROT : (kd >= ref10::BCLR && kd <= ref10::BTST);
      if (outcome[k][0] < 500 || outcome[k][2] < 50 || outcome[k][3] < 50 || outcome[k][4] < 100 ||
          outcome[k][6] < 10 || sz1[k] < 50 || (sv_possible && sv1[k] < 50) || (!sv_possible && sv1[k] != 0) ||
          (ref10::shift_r(o) && cop_ok[k] < 100) || (ref10::shift_i(o) && cop_ok[k] != 0)) {
        std::fprintf(stderr, "FAIL coverage op%u\n", 59u + k);
        ++failures;
      }
    }
    if (old_ok < count / 20) {
      std::fprintf(stderr, "FAIL coverage v0.9\n");
      ++failures;
    }
  }
  return finish("machine.v10.random");
}
