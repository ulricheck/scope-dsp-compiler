// TEST-ONLY adapter (machine.v11.v10vec.*): the existing machine.v10.* test
// sources are linked against this file instead of execute_v10.cpp, so every
// one of their hand-derived v0.10 vectors (and the ref10 random sweep) runs on
// lab::v11 with MODE1 = 0x00010000 and all x = 0.
//
// It defines lab::v10::execute / step / run by converting the v0.10 Machine
// to v0.11 (mode1 = mode1_v10 = 0x00010000, not mode1_default since D-034; x = 0), calling lab::v11, and projecting back
// (r, status, memory, every other field; x and mode1 dropped). It also checks
// that mode1 is unchanged and every x is 0 afterwards, except a register that
// a FLOAT may have written. lab::v11::decode is the v0.10 stub decoder
// (stub10, made-up words) with its instructions converted.
//
// execute_v10.cpp is never linked into these binaries: the linker takes
// lab::v10::execute / step / run from this object, and the archive member
// that also defines them is never pulled in (nothing else references it).
#include "check_v11.hpp"
#include "stub10.hpp"

namespace {
void check_x(const mt11::Machine& m, bool floated, const char* what) {
  if (m.mode1 != lab::v11::mode1_v10) {
    std::fprintf(stderr, "FAIL v10vec %s: mode1 changed to %08x\n", what, m.mode1);
    ++::mt10::failures;
  }
  if (!floated && !mt11::all_x_zero(m)) {
    std::fprintf(stderr, "FAIL v10vec %s: an extension byte is nonzero without FLOAT\n", what);
    ++::mt10::failures;
  }
}
bool pm_has_float(const lab::v10::Machine& m) {
  for (const auto& [a, w] : m.pm) {
    const lab::v10::Decoded d = lab::v10::decode(w);
    if (d.instruction && mt11::may_float(mt11::from10(*d.instruction))) return true;
  }
  return false;
}
}  // namespace

namespace lab::v11 {
Decoded decode(std::uint64_t w) {
  const lab::v10::Decoded d = lab::v10::decode(w);
  Decoded out{static_cast<Error>(static_cast<unsigned>(d.error)), std::nullopt};
  if (d.instruction) out.instruction = mt11::from10(*d.instruction);
  return out;
}
}  // namespace lab::v11

namespace lab::v10 {
Error execute(Machine& m, const Instruction& ins) {
  mt11::Machine n = mt11::from10(m);
  const mt11::Instruction i = mt11::from10(ins);
  const lab::v11::Error e = lab::v11::execute(n, i);
  check_x(n, mt11::may_float(i), "execute");
  if (e == lab::v11::Error::ok) m = mt11::to10(n);
  else if (!(mt11::to10(n) == m)) {
    std::fprintf(stderr, "FAIL v10vec execute: machine changed on error\n");
    ++::mt10::failures;
  }
  return static_cast<Error>(static_cast<unsigned>(e));
}
Error step(Machine& m) {
  mt11::Machine n = mt11::from10(m);
  bool floated = false;
  if (m.pm.count(m.pc) != 0u) {
    const Decoded d = decode(m.pm.at(m.pc));
    floated = d.instruction && mt11::may_float(mt11::from10(*d.instruction));
  }
  const lab::v11::Error e = lab::v11::step(n);
  check_x(n, floated, "step");
  if (e == lab::v11::Error::ok) m = mt11::to10(n);
  return static_cast<Error>(static_cast<unsigned>(e));
}
RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps) {
  mt11::Machine n = mt11::from10(m);
  const bool floated = pm_has_float(m);
  const lab::v11::RunResult r = lab::v11::run(n, stop_pc, max_steps);
  check_x(n, floated, "run");
  m = mt11::to10(n);  // run keeps the state reached, as v0.10 does
  return {static_cast<Error>(static_cast<unsigned>(r.error)), r.steps, r.pc};
}
}  // namespace lab::v10
