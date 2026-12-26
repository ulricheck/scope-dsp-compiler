#pragma once
// SHARC Lab module lane (G4 offline preparation, D-017).
// Encoder: lab::v2::Instruction -> normalized 48-bit ADSP-21065L word.
//
// Scope is exactly the five contract v0.2 forms (include/lab/contract_v2.hpp).
// Every field position is derived from the ADSP-21065L Technical Reference
// Rev 2.0 (sha256 2395faeb...) by this lane; see module/ENCODER.md for the
// page-by-page derivation. Nothing here is copied from decoder/src.
//
// Unspecified ("blank") opcode bits are always emitted as 0 (TR p. A-19,
// "Opcode Notation": the processor ignores them but reserves them).
#include <cstdint>

#include "lab/contract_v2.hpp"

namespace lab::module {

enum class EncodeError {
  ok,
  unsupported,   // op/modifier combination outside the five v0.2 forms (e.g. non-delayed jump)
  bad_register,  // rn/rx/ry > 15 or ireg > 7
  bad_field      // imm out of range for the form, or a field the form does not use is non-zero
};

struct Encoded {
  EncodeError error = EncodeError::unsupported;
  std::uint64_t word = 0;  // valid only when error == ok; always < 2^48
};

Encoded encode(const lab::v2::Instruction& ins);

const char* to_string(EncodeError e);

// Field constants (exposed for tests and documentation cross-reference).
namespace enc {
inline constexpr std::uint64_t cond_true = 31;          // UM Table 3-4, p. 3-14
inline constexpr std::uint64_t cu_multiplier = 0b01;     // TR Table A-5 "CU", p. A-20
inline constexpr std::uint64_t opc_fmul = 0x30;          // TR Table B-3, p. B-51: Fn = Fx*Fy  0011 0000
inline constexpr std::uint64_t opc_mul_ssfr = 0x79;      // TR Table B-3 p. B-50 01yx f00r + Table B-4 p. B-52 (SSFR) y=x=f=r=1
}  // namespace enc

}  // namespace lab::module
