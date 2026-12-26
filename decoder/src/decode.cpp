// SHARC Lab decoder lane, G1.
//
// Recognises exactly one ADSP-21065L encoding: the Type 2 "Compute"
// instruction with condition TRUE whose COMPUTE field is the single-function
// multiplier operation Fn = Fx * Fy. Everything else is `unsupported`.
// Field layout and evidence: decoder/FIELDS.md (DOC citations to the
// ADSP-21065L Technical Reference, Rev 2.0).
//
// Every one of the 48 bits is checked. The manual (TR p. A-19) says the
// processor ignores unspecified bits; this lab projection is stricter and
// requires them to be zero, so that no non-canonical word is accepted.
#include "lab/contract.hpp"

#include <cstdint>

namespace lab {
namespace {

constexpr std::uint64_t field(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

// Instruction word fields (TR p. A-32, "Type 2 Opcode").
constexpr std::uint64_t kType2Group = 0b000;    // bits 47..45
constexpr std::uint64_t kType2Code = 0b00001;   // bits 44..40
constexpr std::uint64_t kCondTrue = 31;         // bits 37..33 (UM Table 3-4)
// Compute field (TR p. B-2, single-function layout).
constexpr std::uint64_t kSingleFunction = 0;    // bit 22
constexpr std::uint64_t kCuMultiplier = 0b01;   // bits 21..20
constexpr std::uint64_t kOpFMul = 0b0011'0000;  // bits 19..12 (Table B-3)

}  // namespace

Decoded decode(std::uint64_t word) {
  if (!word48(word)) return {Error::bad_word, std::nullopt};
  const Decoded unsupported{Error::unsupported, std::nullopt};

  if (field(word, 47, 45) != kType2Group) return unsupported;
  if (field(word, 44, 40) != kType2Code) return unsupported;
  if (field(word, 39, 38) != 0) return unsupported;  // unspecified, lab: must be 0
  if (field(word, 37, 33) != kCondTrue) return unsupported;
  if (field(word, 32, 23) != 0) return unsupported;  // unspecified, lab: must be 0
  if (field(word, 22, 22) != kSingleFunction) return unsupported;
  if (field(word, 21, 20) != kCuMultiplier) return unsupported;
  if (field(word, 19, 12) != kOpFMul) return unsupported;

  const auto rn = static_cast<unsigned>(field(word, 11, 8));
  const auto rx = static_cast<unsigned>(field(word, 7, 4));
  const auto ry = static_cast<unsigned>(field(word, 3, 0));
  return {Error::ok, Instruction{Op::mul_f32, rn, rx, ry}};
}

}  // namespace lab
