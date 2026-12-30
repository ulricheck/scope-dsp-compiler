// TEST-ONLY stub of lab::v16::decode; see stub16.hpp. Integration links the real
// lab_decoder instead of this file. Linked by the machine.v16.* tests; used by
// lab::v16::step only when execute_v16.cpp is built with LAB_MACHINE_V16_DECODE = 1
// (machine.v16.switched, and every machine.v16.* test after the DECODE SWITCH).
#include "stub16.hpp"

#include "lab/contract_v13.hpp"

namespace stub16 {
namespace {
std::uint64_t add(lab::v16::Decoded d) {
  table().push_back(d);
  return (0xDFULL << 40) | static_cast<std::uint64_t>(table().size() - 1u);
}
}  // namespace
std::vector<lab::v16::Decoded>& table() {
  static std::vector<lab::v16::Decoded> t;
  return t;
}
std::uint64_t word(const lab::v16::Instruction& ins) { return add({lab::v16::Error::ok, ins}); }
std::uint64_t word_error(lab::v16::Error e) { return add({e, std::nullopt}); }
}  // namespace stub16

namespace lab::v16 {
Decoded decode(std::uint64_t w) {
  if ((w >> 48) != 0u) return {Error::bad_word, std::nullopt};
  if ((w & (0xFFULL << 40)) == (0xDEULL << 40)) {  // a stub13 word
    const lab::v13::Decoded d = lab::v13::decode(w);
    if (!d.instruction) return {d.error, std::nullopt};
    const lab::v13::Instruction& a = *d.instruction;
    Instruction b;
    const int cv = static_cast<int>(a.cond);
    b.op = a.op;
    b.cond = static_cast<Cond>(cv >= 0 && cv <= 6 ? cv : 100 + cv);  // never sz / not_sz from a v13 word
    b.rn = a.rn; b.rx = a.rx; b.ry = a.ry;
    b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed; b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa;
    b.rya = a.rya; b.cop = a.cop; b.else_compute = a.else_compute; b.count = a.count; b.mreg = a.mreg;
    b.dag = a.dag;
    return {d.error, b};
  }
  if ((w & (0xFFULL << 40)) != (0xDFULL << 40)) return {Error::unsupported, std::nullopt};
  const std::uint64_t idx = w & 0xFFFFFFFFFFULL;
  if (idx >= stub16::table().size()) return {Error::unsupported, std::nullopt};
  return stub16::table()[static_cast<std::size_t>(idx)];
}
}  // namespace lab::v16
