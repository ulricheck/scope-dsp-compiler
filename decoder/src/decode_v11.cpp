// SHARC Lab decoder lane, G3j: lab::v11::decode (contract v0.11, D-033).
//
// v0.11 = every v0.10 form, plus two MODE1 stores (DOMAIN_V11 §1):
//   mode1_store_abs  DM(<addr32>) = MODE1      Type 14 (TR A-63/A-64)
//   mode1_store      DM(<data32>, Ia) = MODE1  Type 15 (TR A-65/A-66)
//
// Structure: lab::v10::decode runs first. If it accepts the word, its result
// is returned unchanged (converted to v0.11 types, op indices 1:1), so every
// v0.10-valid word decodes identically by construction; an error result is
// returned as the same error. Only a word v0.10 rejects is re-examined, and
// only for the two forms. v0.10 accepts no word with UREG = 0x7B in Type 14 or
// Type 15 (it takes only R0-R15 there, and DAG1 in Type 14), so the new paths
// accept nothing v0.10 accepted (decoder.v11.v10_equiv checks this).
//
// Fields (citations per field in decoder/FIELDS_V11.md):
//   Type 14 (A-63): 47-45 000, 44-42 100, 41 G, 40 D, 39-32 UREG, 31-0 ADDR.
//   Type 15 (A-66): 47-45 101, 44 G, 43-41 I, 40 D, 39-32 UREG, 31-0 DATA.
//   G = 0 (DM), D = 1 (write), UREG = 0x7B = MODE1 (Table A-9, p. A-26:
//   group 0111, number 1011). Neither layout has a blank bit or a COND field.
// Still `unsupported`: D = 0 (load into MODE1), G = 1 (PM), every other
// system register, and MODE1 in Types 3, 5 and 17 (those words never reach
// the new paths, or are rejected by them).
#include "lab/contract_v10.hpp"
#include "lab/contract_v11.hpp"

#include <cstdint>

namespace lab::v11 {
namespace {

constexpr std::uint64_t bits(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

const Decoded kUnsupported{Error::unsupported, std::nullopt};

// The first 89 Op values coincide (contract_v11.hpp lists them in v0.10
// order), as do Cond, Dag and Error.
static_assert(static_cast<int>(Op::mul_f32) == static_cast<int>(lab::v10::Op::mul_f32));
static_assert(static_cast<int>(Op::nop) == static_cast<int>(lab::v10::Op::nop));
static_assert(static_cast<int>(Op::float_by_i32) == static_cast<int>(lab::v10::Op::float_by_i32));
static_assert(static_cast<int>(Op::dag_store_abs) == static_cast<int>(lab::v10::Op::dag_store_abs));
static_assert(static_cast<int>(Op::lshift_r) == static_cast<int>(lab::v10::Op::lshift_r));
static_assert(static_cast<int>(Op::fext_se_r) == static_cast<int>(lab::v10::Op::fext_se_r));
static_assert(static_cast<int>(Op::lshift_i) == static_cast<int>(lab::v10::Op::lshift_i));
static_assert(static_cast<int>(Op::fext_se_i) == static_cast<int>(lab::v10::Op::fext_se_i));
static_assert(static_cast<int>(Op::mode1_store_abs) == static_cast<int>(lab::v10::Op::fext_se_i) + 1);
static_assert(static_cast<int>(Cond::gt) == static_cast<int>(lab::v10::Cond::gt));
static_assert(static_cast<int>(Dag::b) == static_cast<int>(lab::v10::Dag::b));
static_assert(static_cast<int>(Error::bad_sequence) == static_cast<int>(lab::v10::Error::bad_sequence));

Decoded from_v10(const lab::v10::Decoded& d) {
  if (d.error != lab::v10::Error::ok || !d.instruction) {
    return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  }
  const lab::v10::Instruction& a = *d.instruction;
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
  b.count = a.count;
  b.mreg = a.mreg;
  b.dag = static_cast<Dag>(static_cast<int>(a.dag));
  return {Error::ok, b};
}

constexpr std::uint64_t kUregMode1 = 0x7B;  // TR Table A-9 (p. A-26): 0111 1011

// Type 14 (TR A-63): 47-45 000, 44-42 100, 41 G, 40 D, 39-32 UREG, 31-0 ADDR.
Decoded type14(std::uint64_t w) {
  if (bits(w, 41, 41) != 0) return kUnsupported;           // G = 1: PM
  if (bits(w, 40, 40) != 1) return kUnsupported;           // D = 0: load into MODE1
  if (bits(w, 39, 32) != kUregMode1) return kUnsupported;  // other ureg
  Instruction ins{};
  ins.op = Op::mode1_store_abs;
  ins.imm = static_cast<std::uint32_t>(bits(w, 31, 0));
  return {Error::ok, ins};
}

// Type 15 (TR A-66): 47-45 101, 44 G, 43-41 I, 40 D, 39-32 UREG, 31-0 DATA.
Decoded type15(std::uint64_t w) {
  if (bits(w, 44, 44) != 0) return kUnsupported;           // G = 1: PM
  if (bits(w, 40, 40) != 1) return kUnsupported;           // D = 0: load into MODE1
  if (bits(w, 39, 32) != kUregMode1) return kUnsupported;  // other ureg
  Instruction ins{};
  ins.op = Op::mode1_store;
  ins.ireg = static_cast<unsigned>(bits(w, 43, 41));
  ins.imm = static_cast<std::uint32_t>(bits(w, 31, 0));
  return {Error::ok, ins};
}

}  // namespace

Decoded decode(std::uint64_t word) {
  const Decoded old = from_v10(lab::v10::decode(word));
  if (old.error != Error::unsupported) return old;  // ok, bad_word (>= 2^48)
  if (bits(word, 47, 45) == 0b101) return type15(word);
  if (bits(word, 47, 42) == 0b000'100) return type14(word);
  return old;
}

}  // namespace lab::v11
