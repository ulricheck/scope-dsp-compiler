// SHARC Lab decoder lane, G3b: lab::v3::decode (contract v0.3, D-019).
//
// Recognises exactly the 14 ops and 7 conditions of include/lab/contract_v3.hpp.
// Everything else is `unsupported`; bits >= 48 are `bad_word`; errors carry no
// instruction; unused Instruction fields stay 0 / Cond::always / false.
// Every field is re-derived and cited in decoder/FIELDS_V3.md ("TR" =
// ADSP-21065L Technical Reference Rev 2.0, "UM" = User's Manual Rev 2.0).
//
// All 48 bits are checked. TR p. A-19 says the processor ignores unspecified
// bits; the lab requires them to be zero (D-004). Register fields that the TR
// figure defines but the operation does not use (COMP's RN, PASS's RY) must
// also be zero (FIELDS_V3.md, U2).
#include "lab/contract_v3.hpp"

#include <cstdint>

namespace lab::v3 {
namespace {

constexpr std::uint64_t bits(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

const Decoded kUnsupported{Error::unsupported, std::nullopt};

// COND codes, UM Table 3-4 (pp. 3-13..3-15): EQ 0, LT 1, LE 2, NE 16, GE 17,
// GT 18, TRUE 31. All other codes are outside the contract.
bool cond_of(std::uint64_t code, Cond& c) {
  switch (code) {
    case 31: c = Cond::always; return true;
    case 0: c = Cond::eq; return true;
    case 16: c = Cond::ne; return true;
    case 1: c = Cond::lt; return true;
    case 17: c = Cond::ge; return true;
    case 2: c = Cond::le; return true;
    case 18: c = Cond::gt; return true;
    default: return false;
  }
}

enum Uses : unsigned { kRn = 1, kRx = 2, kRy = 4 };

// Type 2 (TR p. A-32): 47-45 000, 44-40 00001, 39-38 blank, 37-33 COND,
// 32-23 blank, 22-0 COMPUTE. Single-function compute field (TR p. B-2):
// 22 = 0, 21-20 CU, 19-12 OPCODE, 11-8 RN, 7-4 RX, 3-0 RY.
Decoded type2(std::uint64_t w) {
  if (bits(w, 39, 38) != 0 || bits(w, 32, 23) != 0) return kUnsupported;
  Cond c{};
  if (!cond_of(bits(w, 37, 33), c)) return kUnsupported;
  if (bits(w, 22, 22) != 0) return kUnsupported;  // multifunction: out of scope
  const std::uint64_t cu = bits(w, 21, 20);
  const std::uint64_t opc = bits(w, 19, 12);
  Op op{};
  unsigned uses = 0;
  if (cu == 0b00) {  // ALU, TR Tables B-1 and B-2
    switch (opc) {
      case 0b0000'0001: op = Op::add_i32; uses = kRn | kRx | kRy; break;   // Rn = Rx + Ry
      case 0b1000'0001: op = Op::add_f32; uses = kRn | kRx | kRy; break;   // Fn = Fx + Fy
      case 0b1000'0010: op = Op::sub_f32; uses = kRn | kRx | kRy; break;   // Fn = Fx - Fy
      case 0b1010'0001: op = Op::pass_f32; uses = kRn | kRx; break;        // Fn = PASS Fx
      case 0b1000'1010: op = Op::comp_f32; uses = kRx | kRy; break;        // COMP(Fx, Fy)
      default: return kUnsupported;
    }
  } else if (cu == 0b01) {  // multiplier, TR Tables B-3 and B-4
    switch (opc) {
      case 0b0011'0000: op = Op::mul_f32; uses = kRn | kRx | kRy; break;   // Fn = Fx * Fy
      case 0b0111'1001: op = Op::mul_ssfr; uses = kRn | kRx | kRy; break;  // Rn = Rx * Ry (SSFR)
      default: return kUnsupported;
    }
  } else {
    return kUnsupported;
  }
  const auto rn = static_cast<unsigned>(bits(w, 11, 8));
  const auto rx = static_cast<unsigned>(bits(w, 7, 4));
  const auto ry = static_cast<unsigned>(bits(w, 3, 0));
  if ((!(uses & kRn) && rn != 0) || (!(uses & kRx) && rx != 0) || (!(uses & kRy) && ry != 0))
    return kUnsupported;
  Instruction ins{};
  ins.op = op;
  ins.cond = c;
  if (uses & kRn) ins.rn = rn;
  if (uses & kRx) ins.rx = rx;
  if (uses & kRy) ins.ry = ry;
  return {Error::ok, ins};
}

// Universal register code (TR Table A-9, p. A-26): 0000 nnnn = Rn.
bool ureg_is_r(std::uint64_t ureg) { return (ureg >> 4) == 0; }

// Type 14 (TR p. A-63): 47-45 000, 44-42 100, 41 G, 40 D, 39-32 UREG,
// 31-0 ADDR. No unspecified bits. G 0 = DM (Table A-5). D 0 = read, 1 = write
// (Table A-5 DMD analogy, assumption A-7; FIELDS_V3.md U1).
Decoded type14(std::uint64_t w) {
  if (bits(w, 41, 41) != 0) return kUnsupported;
  if (!ureg_is_r(bits(w, 39, 32))) return kUnsupported;
  Instruction ins{};
  ins.op = bits(w, 40, 40) == 0 ? Op::dm_load_abs : Op::dm_store_abs;
  ins.rn = static_cast<unsigned>(bits(w, 35, 32));
  ins.imm = static_cast<std::uint32_t>(bits(w, 31, 0));
  return {Error::ok, ins};
}

// Type 15 (TR p. A-66): 47-45 101, 44 G, 43-41 I, 40 D, 39-32 UREG, 31-0 DATA.
Decoded type15(std::uint64_t w) {
  if (bits(w, 44, 44) != 0) return kUnsupported;
  if (!ureg_is_r(bits(w, 39, 32))) return kUnsupported;
  Instruction ins{};
  ins.op = bits(w, 40, 40) == 0 ? Op::dm_load : Op::dm_store;
  ins.ireg = static_cast<unsigned>(bits(w, 43, 41));
  ins.rn = static_cast<unsigned>(bits(w, 35, 32));
  ins.imm = static_cast<std::uint32_t>(bits(w, 31, 0));
  return {Error::ok, ins};
}

// Type 17 (TR p. A-69): 47-45 000, 44-40 01111, 39-32 UREG, 31-0 DATA.
Decoded type17(std::uint64_t w) {
  if (!ureg_is_r(bits(w, 39, 32))) return kUnsupported;
  Instruction ins{};
  ins.op = Op::load_imm;
  ins.rn = static_cast<unsigned>(bits(w, 35, 32));
  ins.imm = static_cast<std::uint32_t>(bits(w, 31, 0));
  return {Error::ok, ins};
}

// Type 8 direct (TR p. A-46): 39 B, 38 A, 37-33 COND, 32-27 blank, 26 J,
// 25 blank, 24 CI, 23-0 ADDR. Only JUMP addr (DB) with COND TRUE (as v0.2).
Decoded type8_direct(std::uint64_t w) {
  if (bits(w, 39, 39) != 0 || bits(w, 38, 38) != 0) return kUnsupported;  // B = jump, A = 0
  if (bits(w, 37, 33) != 31) return kUnsupported;
  if (bits(w, 32, 27) != 0 || bits(w, 25, 25) != 0) return kUnsupported;
  if (bits(w, 26, 26) != 1 || bits(w, 24, 24) != 0) return kUnsupported;  // J = delayed, CI = 0
  Instruction ins{};
  ins.op = Op::jump;
  ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));
  ins.delayed = true;
  return {Error::ok, ins};
}

// Type 21 (TR p. A-77): 47-45 000, 44-40 00000, 39 = 0 (bit 39 = 1 is IDLE,
// Type 22, p. A-78); 38-0 unspecified, lab: zero. So NOP is the all-zero word.
Decoded type21(std::uint64_t w) {
  if (bits(w, 39, 0) != 0) return kUnsupported;
  Instruction ins{};
  ins.op = Op::nop;
  return {Error::ok, ins};
}

}  // namespace

Decoded decode(std::uint64_t word) {
  if (word >= (std::uint64_t{1} << 48)) return {Error::bad_word, std::nullopt};
  const std::uint64_t group = bits(word, 47, 45);
  if (group == 0b101) return type15(word);
  if (group != 0b000) return kUnsupported;
  const std::uint64_t t = bits(word, 44, 40);
  switch (t) {
    case 0b00000: return type21(word);
    case 0b00001: return type2(word);
    case 0b00110: return type8_direct(word);
    case 0b01111: return type17(word);
    default: break;
  }
  if (bits(word, 44, 42) == 0b100) return type14(word);
  return kUnsupported;
}

}  // namespace lab::v3
