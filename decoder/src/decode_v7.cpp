// SHARC Lab decoder lane, G3f: lab::v7::decode (contract v0.7, D-025).
//
// v0.7 = every v0.6 form (words that are not Type 12 are decoded by
// lab::v6::decode and converted, so the result is the same by construction,
// with count = 0), plus Type 12 (TR pp. A-58/A-59):
//   * immediate count, 47-40 00001100: DATA 39-24 -> count, RELADDR 23-0 -> imm
//     (raw). No blank bits. -> do_lce
//   * ureg count, 47-40 00001101: UREG 39-32, 31-24 blank, RELADDR 23-0 -> imm
//     (raw). UREG = 0000 kkkk (R0..R15, TR Table A-9) -> do_lce_r, rx = k;
//     any other UREG code is `unsupported`. -> do_lce_r
// Type 13 (00001110) stays `unsupported` (lab::v6::decode already rejects it).
// Count 0 and RELADDR <= 0 decode ok; DOMAIN_V7 §2 range rules are machine-lane.
// Every field is derived and cited in decoder/FIELDS_V7.md.
//
// D-004: blank bits must be zero: Type 12 ureg 31-24.
#include "lab/contract_v6.hpp"
#include "lab/contract_v7.hpp"

#include <cstdint>

namespace lab::v7 {
namespace {

constexpr std::uint64_t bits(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

// The first 24 Op values coincide (contract_v7.hpp lists them in v0.6 order),
// as do Cond and Error.
static_assert(static_cast<int>(Op::call_pc6) == static_cast<int>(lab::v6::Op::call_pc6));
static_assert(static_cast<int>(Op::nop) == static_cast<int>(lab::v6::Op::nop));
static_assert(static_cast<int>(Op::mul_f32) == static_cast<int>(lab::v6::Op::mul_f32));
static_assert(static_cast<int>(Cond::gt) == static_cast<int>(lab::v6::Cond::gt));
static_assert(static_cast<int>(Error::bad_sequence) == static_cast<int>(lab::v6::Error::bad_sequence));

Decoded from_v6(const lab::v6::Decoded& d) {
  if (d.error != lab::v6::Error::ok || !d.instruction) {
    return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  }
  const lab::v6::Instruction& a = *d.instruction;
  Instruction b{};
  b.op = static_cast<Op>(static_cast<int>(a.op));
  b.cond = static_cast<Cond>(static_cast<int>(a.cond));
  b.rn = a.rn;
  b.rx = a.rx;
  b.ry = a.ry;
  b.ireg = a.ireg;
  b.imm = a.imm;
  b.delayed = a.delayed;
  b.ra = a.ra;
  b.rs = a.rs;
  b.rxa = a.rxa;
  b.rya = a.rya;
  b.cop = static_cast<Op>(static_cast<int>(a.cop));
  b.else_compute = a.else_compute;
  return {Error::ok, b};
}

// Type 12 immediate (TR A-58): 47-40 00001100, DATA 39-24, RELADDR 23-0.
Decoded type12_imm(std::uint64_t w) {
  Instruction ins{};
  ins.op = Op::do_lce;
  ins.count = static_cast<std::uint32_t>(bits(w, 39, 24));
  ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));
  return {Error::ok, ins};
}

// Type 12 ureg (TR A-59): 47-40 00001101, UREG 39-32, 31-24 blank, RELADDR
// 23-0. UREG codes 0x00..0x0f are R0..R15 (TR Table A-9, bits 7-4 = 0000).
Decoded type12_ureg(std::uint64_t w) {
  if (bits(w, 31, 24) != 0) return {Error::unsupported, std::nullopt};
  const std::uint64_t ureg = bits(w, 39, 32);
  if (ureg > 0x0f) return {Error::unsupported, std::nullopt};
  Instruction ins{};
  ins.op = Op::do_lce_r;
  ins.rx = static_cast<unsigned>(ureg);
  ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));
  return {Error::ok, ins};
}

}  // namespace

Decoded decode(std::uint64_t word) {
  if (word >= (std::uint64_t{1} << 48)) return {Error::bad_word, std::nullopt};
  switch (bits(word, 47, 40)) {
    case 0b0000'1100: return type12_imm(word);
    case 0b0000'1101: return type12_ureg(word);
    default: return from_v6(lab::v6::decode(word));
  }
}

}  // namespace lab::v7
