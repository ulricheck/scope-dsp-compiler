// TEST-ONLY adapter (machine.v12.v11vec.*): every existing v0.11 test source
// (and, chained through v10vec_adapter_v11.cpp, the v0.10 ones) runs on lab::v12.
//
// It defines lab::v11::execute / step / run. Each call runs both
//  - lab::v12 on the converted Machine (unknown all false), and
//  - the frozen v0.11 implementation (lab::v11ref, tests/v11ref_v12.cpp),
// and checks DOMAIN_V12 §5: where v0.11 returns something other than
// unsupported_number / unsupported_state, v12 must return the same error and
// the same Machine, with unknown still all false. Where v0.11 returns one of
// those two (a lifted case may now be in domain), a v12 error must leave the
// Machine unchanged. The caller then gets v0.11's answer, so the test's own
// expectations (which include v0.11 rejections that v0.12 lifts) still apply.
// The number of calls that compared equal and that v12 lifted is printed at exit.
//
// execute_v11.cpp's archive member is never pulled into these binaries: the
// linker takes lab::v11::execute / step / run from this object.
#include "lab/contract_v12.hpp"
#include "snap_v12.hpp"

#include <cstdio>
#include <cstdlib>

namespace {
struct Counts {
  unsigned long long compared = 0, lifted = 0, both = 0, failures = 0;
  ~Counts() {
    std::printf("v11vec adapter: %llu calls compared equal to v0.11, %llu lifted by v0.12, %llu rejected by both\n",
                compared, lifted, both);
    if (failures != 0) {
      std::fprintf(stderr, "v11vec adapter: %llu v0.12 / v0.11 mismatch(es)\n", failures);
      std::fflush(stderr);
      std::_Exit(EXIT_FAILURE);
    }
  }
};
Counts counts;

using E = lab::v11::Error;
bool unsup(unsigned e) {
  return e == static_cast<unsigned>(E::unsupported_number) || e == static_cast<unsigned>(E::unsupported_state);
}
lab::v12::Machine to12(const lab::v11::Machine& a) {
  lab::v12::Machine b;
  b.r = a.r; b.x = a.x; b.mode1 = a.mode1; b.i = a.i; b.l = a.l; b.m = a.m; b.b = a.b;
  b.status = a.status;
  b.pc = a.pc; b.pending_slots = a.pending_slots; b.pending_target = a.pending_target;
  b.pm = a.pm; b.dm = a.dm; b.regions = a.regions; b.pc_stack = a.pc_stack; b.loop_stack = a.loop_stack;
  return b;
}
void judge(const char* what, unsigned e11, const lab::v11::Machine& after11, lab::v12::Error e12,
           const lab::v12::Machine& after12, const lab::v12::Machine& before12) {
  if (!unsup(e11)) {
    if (static_cast<unsigned>(e12) != e11 || !(to12(after11) == after12)) {
      std::fprintf(stderr, "FAIL v11vec %s: v0.11 %u, v0.12 %u (or a different Machine)\n", what, e11,
                   static_cast<unsigned>(e12));
      ++counts.failures;
    } else {
      ++counts.compared;
    }
    return;
  }
  if (e12 == lab::v12::Error::ok) {
    ++counts.lifted;
  } else {
    ++counts.both;
    if (!(after12 == before12)) {
      std::fprintf(stderr, "FAIL v11vec %s: v0.12 error %u changed the Machine\n", what, static_cast<unsigned>(e12));
      ++counts.failures;
    }
  }
}
}  // namespace

namespace snap12 {
Decoded ref_decode(std::uint64_t w) {
  const lab::v11::Decoded d = lab::v11::decode(w);
  Decoded out;
  out.error = static_cast<unsigned>(d.error);
  out.has = d.instruction.has_value();
  if (d.instruction) out.ins = from_ins(*d.instruction);
  return out;
}
}  // namespace snap12

namespace lab::v11 {
Error execute(Machine& m, const Instruction& ins) {
  snap12::Machine s = snap12::from_machine(m);
  const unsigned e11 = snap12::ref_execute(s, snap12::from_ins(ins));
  const Machine after11 = snap12::to_machine<Machine>(s);
  const lab::v12::Machine before12 = to12(m);
  lab::v12::Machine m12 = before12;
  const lab::v12::Error e12 = lab::v12::execute(m12, ins);
  judge("execute", e11, after11, e12, m12, before12);
  m = after11;
  return static_cast<Error>(e11);
}
Error step(Machine& m) {
  snap12::Machine s = snap12::from_machine(m);
  const unsigned e11 = snap12::ref_step(s);
  const Machine after11 = snap12::to_machine<Machine>(s);
  const lab::v12::Machine before12 = to12(m);
  lab::v12::Machine m12 = before12;
  const lab::v12::Error e12 = lab::v12::step(m12);
  judge("step", e11, after11, e12, m12, before12);
  m = after11;
  return static_cast<Error>(e11);
}
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps) {
  snap12::Machine s = snap12::from_machine(m);
  const snap12::Run r11 = snap12::ref_run(s, stop_pc, max_steps);
  const Machine after11 = snap12::to_machine<Machine>(s);
  lab::v12::Machine m12 = to12(m);
  const lab::v12::RunResult r12 = lab::v12::run(m12, stop_pc, max_steps);
  // run keeps the state reached; compare whenever v0.11 ran to a result it supports.
  if (!unsup(r11.error)) {
    if (static_cast<unsigned>(r12.error) != r11.error || r12.steps != r11.steps || r12.pc != r11.pc ||
        !(to12(after11) == m12)) {
      std::fprintf(stderr, "FAIL v11vec run: v0.11 %u/%llu, v0.12 %u/%llu\n", r11.error,
                   static_cast<unsigned long long>(r11.steps), static_cast<unsigned>(r12.error),
                   static_cast<unsigned long long>(r12.steps));
      ++counts.failures;
    } else {
      ++counts.compared;
    }
  } else if (r12.error == lab::v12::Error::ok) {
    ++counts.lifted;
  } else {
    ++counts.both;
  }
  m = after11;
  return {static_cast<Error>(r11.error), r11.steps, r11.pc};
}
}  // namespace lab::v11
