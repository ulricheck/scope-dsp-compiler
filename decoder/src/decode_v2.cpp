// SHARC Lab decoder lane, G3: lab::v2::decode (contract v0.2).
//
// Recognises exactly five ADSP-21065L encodings; everything else is
// `unsupported`, words with bits >= 48 are `bad_word`, and errors never carry
// an instruction. Field layouts and evidence: decoder/FIELDS_V2.md (DOC
// citations to the ADSP-21065L Technical Reference, Rev 2.0, "TR").
//
//   mul_f32   Fn = Fx*Fy            Type 2, COND TRUE, single-function, CU=01, op 0x30
//   mul_ssfr  Rn = Rx*Ry (SSFR)     Type 2, COND TRUE, single-function, CU=01, op 0x79
//   dm_load   Rn = DM(<data32>, Ia) Type 15, G=0 (DM), D=0 (read), UREG 0x00-0x0F
//   dm_store  DM(<data32>, Ia) = Rn Type 15, G=0 (DM), D=1 (write), UREG 0x00-0x0F
//   jump      JUMP <addr24> (DB)    Type 8 direct, B=0, A=0, COND TRUE, J=1, CI=0
//
// Every one of the 48 bits is checked. TR p. A-19 says the processor ignores
// unspecified bits; this lab projection requires them to be zero (D-004).
#include "lab/contract_v2.hpp"

#include <cstdint>

namespace lab::v2 {
namespace {

constexpr std::uint64_t field(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

constexpr std::uint64_t kCondTrue = 31;  // UM Table 3-4

// Type 2 compute (TR p. A-32) with single-function multiplier (TR p. B-2).
constexpr std::uint64_t kOpFMul = 0b0011'0000;     // Fn = Fx*Fy (Table B-3)
constexpr std::uint64_t kOpMulSsfr = 0b0111'1001;  // Rn = Rx*Ry 01yx f00r, (SSFR) y=x=f=r=1 (Tables B-3, B-4)

Decoded type2(std::uint64_t w) {
  const Decoded unsupported{Error::unsupported, std::nullopt};
  if (field(w, 39, 38) != 0) return unsupported;  // unspecified, lab: must be 0
  if (field(w, 37, 33) != kCondTrue) return unsupported;
  if (field(w, 32, 23) != 0) return unsupported;  // unspecified, lab: must be 0
  if (field(w, 22, 22) != 0) return unsupported;  // single-function
  if (field(w, 21, 20) != 0b01) return unsupported;  // CU = multiplier
  const std::uint64_t opcode = field(w, 19, 12);
  Op op;
  if (opcode == kOpFMul) op = Op::mul_f32;
  else if (opcode == kOpMulSsfr) op = Op::mul_ssfr;
  else return unsupported;
  Instruction ins{};
  ins.op = op;
  ins.rn = static_cast<unsigned>(field(w, 11, 8));
  ins.rx = static_cast<unsigned>(field(w, 7, 4));
  ins.ry = static_cast<unsigned>(field(w, 3, 0));
  return {Error::ok, ins};
}

// Type 15 (TR p. A-65/A-66): 47-45 = 101, 44 G, 43-41 I, 40 D, 39-32 UREG,
// 31-0 DATA. No unspecified bits, no condition field.
Decoded type15(std::uint64_t w) {
  const Decoded unsupported{Error::unsupported, std::nullopt};
  if (field(w, 44, 44) != 0) return unsupported;     // G: 0 = data memory (Table A-5)
  if (field(w, 39, 36) != 0) return unsupported;     // UREG 0x00-0x0F = R0-R15 (Table A-9)
  Instruction ins{};
  ins.op = field(w, 40, 40) == 0 ? Op::dm_load : Op::dm_store;  // D: 0 read, 1 write (FIELDS_V2 U1)
  ins.ireg = static_cast<unsigned>(field(w, 43, 41));
  ins.rn = static_cast<unsigned>(field(w, 35, 32));
  ins.imm = static_cast<std::uint32_t>(field(w, 31, 0));
  return {Error::ok, ins};
}

// Type 8 direct (TR p. A-46): 47-45 = 000, 44-40 = 00110, 39 B, 38 A,
// 37-33 COND, 32-27 unspecified, 26 J, 25 unspecified, 24 CI, 23-0 ADDR.
Decoded type8_direct(std::uint64_t w) {
  const Decoded unsupported{Error::unsupported, std::nullopt};
  if (field(w, 39, 39) != 0) return unsupported;  // B: 0 = jump (Table A-5)
  if (field(w, 38, 38) != 0) return unsupported;  // A: no loop abort
  if (field(w, 37, 33) != kCondTrue) return unsupported;
  if (field(w, 32, 27) != 0) return unsupported;  // unspecified, lab: must be 0
  if (field(w, 26, 26) != 1) return unsupported;  // J: 1 = delayed
  if (field(w, 25, 25) != 0) return unsupported;  // unspecified, lab: must be 0
  if (field(w, 24, 24) != 0) return unsupported;  // CI: do not clear interrupt
  Instruction ins{};
  ins.op = Op::jump;
  ins.imm = static_cast<std::uint32_t>(field(w, 23, 0));
  ins.delayed = true;
  return {Error::ok, ins};
}

}  // namespace

Decoded decode(std::uint64_t word) {
  if (word >= (std::uint64_t{1} << 48)) return {Error::bad_word, std::nullopt};
  if (field(word, 47, 45) == 0b101) return type15(word);
  if (field(word, 47, 45) == 0b000) {
    if (field(word, 44, 40) == 0b00001) return type2(word);
    if (field(word, 44, 40) == 0b00110) return type8_direct(word);
  }
  return {Error::unsupported, std::nullopt};
}

}  // namespace lab::v2
