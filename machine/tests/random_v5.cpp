// machine.v5.random: seeded random single instructions (all 19 ops, every
// condition, random status, pending slots and pc near both ends of PM,
// occasionally invalid fields) on random machines. Each is checked twice
// against the independent reference ref_v5.hpp, as whole machines: execute()
// vs ref5::exec, and step() (through the stub decoder) vs ref5::step. A
// coverage guard requires every outcome for jump_pc and the multifunction
// ops, and enough MUL/ALU overlaps. argv: seed count.
#include "gen_v5.hpp"
#include "ref_v5.hpp"
#include "stub5.hpp"

#include <string>

using namespace mt5;
using gen5::pick;

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  gen5::rng.seed(seed);
  std::uint64_t outcome[19][9] = {};
  std::uint64_t nd_taken = 0, pc_out = 0, overlap_ok = 0, overlap_rej = 0, step_pc_out = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = gen5::machine();
    const Instruction ins = gen5::instruction(pick(4) == 0);
    Machine want = m;
    const Error we = ref5::exec(want, ins);
    Machine got = m;
    const Error ge = lab::v5::execute(got, ins);
    const unsigned op = static_cast<unsigned>(ins.op);
    if (op < 19u) ++outcome[op][static_cast<unsigned>(ge)];
    const bool mfm = ins.op == Op::mf_mul_add || ins.op == Op::mf_mul_sub || ins.op == Op::mf_mul_addsub;
    const bool ov = mfm && (ins.rn == ins.ra || (ins.op == Op::mf_mul_addsub && ins.rn == ins.rs));
    if (ov && ge == Error::ok && !(got == m)) ++overlap_ok;
    if (ov && ge == Error::unsupported_number) ++overlap_rej;
    if (ge == Error::ok && ins.op == Op::jump_pc && !ins.delayed && got.pc != m.pc) ++nd_taken;
    if (ins.op == Op::jump_pc && ge == Error::unsupported_state && m.pending_slots == 0u &&
        ref5::cond_value(ins.cond, m.status) == 1) ++pc_out;
    bool bad = ge != we || !(got == want);
    // step(): same instruction at pc through the stub (pc as generated, or
    // the last PM word).
    Machine sm = m;
    if (pick(16) == 0) sm.pc = 0xffffffu;
    sm.pm[sm.pc] = stub5::word(ins);
    Machine sw = sm;
    const Error swe = ref5::step(sw, [](std::uint64_t w) { return lab::v5::decode(w); });
    const Error sge = lab::v5::step(sm);
    if (ins.op == Op::jump_pc && sge == Error::unsupported_state) ++step_pc_out;
    if (sge != swe || !(sm == sw)) bad = true;
    if (bad) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u cond%u rn%u rx%u ry%u ra%u rs%u rxa%u rya%u "
                   "i%u imm=%08x db%d pc=%06x status=%05x pend%u: exec got %s want %s; step got %s want %s\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), op,
                   static_cast<unsigned>(ins.cond), ins.rn, ins.rx, ins.ry, ins.ra, ins.rs, ins.rxa,
                   ins.rya, ins.ireg, ins.imm, ins.delayed ? 1 : 0, m.pc, mask(m.status), m.pending_slots,
                   name(ge), name(we), name(sge), name(swe));
      ++failures;
    }
  }
  std::printf("op outcomes (ok/unsupported/bad_register/unsupported_number/unsupported_state/bad_sequence):\n");
  for (unsigned op : {12u, 14u, 15u, 16u, 17u, 18u})
    std::printf("  op%-2u %llu %llu %llu %llu %llu %llu\n", op,
                static_cast<unsigned long long>(outcome[op][0]), static_cast<unsigned long long>(outcome[op][2]),
                static_cast<unsigned long long>(outcome[op][3]), static_cast<unsigned long long>(outcome[op][4]),
                static_cast<unsigned long long>(outcome[op][6]), static_cast<unsigned long long>(outcome[op][8]));
  std::printf("jump_pc nondelayed taken=%llu, taken out of range=%llu (step %llu); overlap ok=%llu rejected=%llu\n",
              static_cast<unsigned long long>(nd_taken), static_cast<unsigned long long>(pc_out),
              static_cast<unsigned long long>(step_pc_out), static_cast<unsigned long long>(overlap_ok),
              static_cast<unsigned long long>(overlap_rej));
  if (count >= 100000u) {
    for (unsigned op = 14; op < 18; ++op)
      for (unsigned e : {0u, 2u, 3u, 4u, 6u})
        if (outcome[op][e] < 200) { std::fprintf(stderr, "FAIL coverage op%u %s\n", op, name(static_cast<Error>(e))); ++failures; }
    for (unsigned e : {0u, 2u, 6u, 8u})
      if (outcome[18][e] < 500) { std::fprintf(stderr, "FAIL coverage jump_pc %s\n", name(static_cast<Error>(e))); ++failures; }
    if (nd_taken < 1000 || pc_out < 1000 || step_pc_out < 200 || overlap_ok < 1000 || overlap_rej < 500) {
      std::fprintf(stderr, "FAIL coverage\n");
      ++failures;
    }
  }
  return finish("machine.v5.random");
}
