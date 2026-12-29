// TEST-ONLY: machine/execute_v11.cpp compiled again with -Dv11=v11ref (see
// snap_v12.hpp and machine/CMakeLists.txt), so the frozen v0.11 code runs as
// lab::v11ref::* next to an adapter that defines lab::v11::* on lab::v12.
// Its decoder is the binary's lab::v11::decode, reached through snap12.
#include "../execute_v11.cpp"
#include "snap_v12.hpp"

namespace lab::v11 {
Decoded decode(std::uint64_t w) {  // here: lab::v11ref::decode
  const snap12::Decoded d = snap12::ref_decode(w);
  Decoded out{static_cast<Error>(d.error), std::nullopt};
  if (d.has) out.instruction = snap12::to_ins<Instruction>(d.ins);
  return out;
}
}  // namespace lab::v11

namespace snap12 {
unsigned ref_execute(Machine& m, const Instruction& ins) {
  auto a = to_machine<lab::v11::Machine>(m);
  const auto e = lab::v11::execute(a, to_ins<lab::v11::Instruction>(ins));
  m = from_machine(a);
  return static_cast<unsigned>(e);
}
unsigned ref_step(Machine& m) {
  auto a = to_machine<lab::v11::Machine>(m);
  const auto e = lab::v11::step(a);
  m = from_machine(a);
  return static_cast<unsigned>(e);
}
Run ref_run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps) {
  auto a = to_machine<lab::v11::Machine>(m);
  const auto r = lab::v11::run(a, stop_pc, max_steps);
  m = from_machine(a);
  return {static_cast<unsigned>(r.error), r.steps, r.pc};
}
}  // namespace snap12
