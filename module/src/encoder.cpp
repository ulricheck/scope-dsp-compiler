// SHARC Lab module lane: contract v0.2 encoder. Derivation: module/ENCODER.md.
#include "lab_module/encoder.hpp"

namespace lab::module {
namespace {

using lab::v2::Instruction;
using lab::v2::Op;

constexpr std::uint64_t bits(std::uint64_t value, unsigned lsb) { return value << lsb; }

// Type 2 "Compute" (TR p. A-32): 47:45 = 000, 44:40 = 00001, 39:38 blank,
// 37:33 COND, 32:23 blank, 22:0 COMPUTE.
// Single-function compute field (TR p. B-2): 22 = 0, 21:20 CU, 19:12 OPCODE,
// 11:8 RN, 7:4 RX, 3:0 RY.
std::uint64_t type2_mul(std::uint64_t opcode, const Instruction& ins) {
  const std::uint64_t compute = bits(0, 22) | bits(enc::cu_multiplier, 20) | bits(opcode, 12) |
                                bits(ins.rn, 8) | bits(ins.rx, 4) | bits(ins.ry, 0);
  return bits(0b000, 45) | bits(0b00001, 40) | bits(enc::cond_true, 33) | compute;
}

// Type 15 "ureg <-> DM|PM (indirect addressing)" (TR p. A-65/A-66):
// 47:45 = 101, 44 G, 43:41 I, 40 D, 39:32 UREG, 31:0 DATA.
// G = 0 selects DAG1 / data memory (TR Table A-5 "G", p. A-21).
// D: 0 = read (ureg = DM), 1 = write (DM = ureg); ASSUMPTIONS A-7 (Table A-5
// defines DMD/PMD this way; "D" itself is not in Table A-5).
// UREG of R0..R15 is 0x00..0x0F (TR Table A-9, p. A-26, column 0000).
std::uint64_t type15_dm(bool write, const Instruction& ins) {
  return bits(0b101, 45) | bits(0, 44) | bits(ins.ireg, 41) | bits(write ? 1u : 0u, 40) |
         bits(0x00u + ins.rn, 32) | bits(ins.imm, 0);
}

// Type 8 direct "Jump|Call" (TR p. A-46): 47:45 = 000, 44:40 = 00110, 39 B,
// 38 A, 37:33 COND, 32:27 blank, 26 J, 25 blank, 24 CI, 23:0 ADDR.
// B = 0 jump, A = 0 no loop abort, J = 1 delayed, CI = 0 (TR Table A-5,
// pp. A-19..A-21).
std::uint64_t type8_jump_db(const Instruction& ins) {
  return bits(0b000, 45) | bits(0b00110, 40) | bits(0, 39) | bits(0, 38) |
         bits(enc::cond_true, 33) | bits(1, 26) | bits(0, 24) | bits(ins.imm, 0);
}

}  // namespace

Encoded encode(const Instruction& ins) {
  Encoded out;
  switch (ins.op) {
    case Op::mul_f32:
    case Op::mul_ssfr:
      if (ins.rn > 15 || ins.rx > 15 || ins.ry > 15) return {EncodeError::bad_register, 0};
      if (ins.ireg != 0 || ins.imm != 0) return {EncodeError::bad_field, 0};
      if (ins.delayed) return {EncodeError::unsupported, 0};
      out.word = type2_mul(ins.op == Op::mul_f32 ? enc::opc_fmul : enc::opc_mul_ssfr, ins);
      break;
    case Op::dm_load:
    case Op::dm_store:
      if (ins.rn > 15 || ins.ireg > 7) return {EncodeError::bad_register, 0};
      if (ins.rx != 0 || ins.ry != 0) return {EncodeError::bad_field, 0};
      if (ins.delayed) return {EncodeError::unsupported, 0};
      out.word = type15_dm(ins.op == Op::dm_store, ins);
      break;
    case Op::jump:
      if (!ins.delayed) return {EncodeError::unsupported, 0};  // only JUMP (DB) is in v0.2
      if (ins.imm >= (1u << 24)) return {EncodeError::bad_field, 0};
      if (ins.rn != 0 || ins.rx != 0 || ins.ry != 0 || ins.ireg != 0) return {EncodeError::bad_field, 0};
      out.word = type8_jump_db(ins);
      break;
    default:
      return {EncodeError::unsupported, 0};
  }
  out.error = EncodeError::ok;
  return out;
}

const char* to_string(EncodeError e) {
  switch (e) {
    case EncodeError::ok: return "ok";
    case EncodeError::unsupported: return "unsupported";
    case EncodeError::bad_register: return "bad_register";
    case EncodeError::bad_field: return "bad_field";
  }
  return "?";
}

}  // namespace lab::module
