// TEST-ONLY stub of lab::v17::decode; see stub17.hpp. Integration links the real
// lab_decoder instead of this file. Linked by the machine.v17.* tests; used by
// lab::v17::step when execute_v17.cpp is built with LAB_MACHINE_V17_DECODE = 1.
#include "stub17.hpp"

namespace stub17 {
namespace {
std::uint64_t add(lab::v17::Decoded d) {
  table().push_back(d);
  return (0xE0ULL << 40) | static_cast<std::uint64_t>(table().size() - 1u);
}
}  // namespace
std::vector<lab::v17::Decoded>& table() {
  static std::vector<lab::v17::Decoded> t;
  return t;
}
std::uint64_t word(const lab::v17::Instruction& ins) { return add({lab::v17::Error::ok, ins}); }
std::uint64_t word_error(lab::v17::Error e) { return add({e, std::nullopt}); }
}  // namespace stub17

namespace lab::v17 {
Decoded decode(std::uint64_t w) {
  if ((w >> 48) != 0u) return {Error::bad_word, std::nullopt};
  if ((w & (0xFFULL << 40)) != (0xE0ULL << 40)) {  // a stub16 / stub13 word: lab::v16::decode, mapped
    const lab::v16::Decoded d = lab::v16::decode(w);
    if (!d.instruction) return {d.error, std::nullopt};
    const lab::v16::Instruction& a = *d.instruction;
    Instruction b;
    b.op = static_cast<Op>(static_cast<int>(a.op)); b.cond = a.cond; b.rn = a.rn; b.rx = a.rx; b.ry = a.ry;
    b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed; b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa;
    b.rya = a.rya; b.cop = static_cast<Op>(static_cast<int>(a.cop)); b.else_compute = a.else_compute;
    b.count = a.count; b.mreg = a.mreg; b.dag = a.dag;
    return {d.error, b};
  }
  const std::uint64_t idx = w & 0xFFFFFFFFFFULL;
  if (idx >= stub17::table().size()) return {Error::unsupported, std::nullopt};
  return stub17::table()[static_cast<std::size_t>(idx)];
}
}  // namespace lab::v17
