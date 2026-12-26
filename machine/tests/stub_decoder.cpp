// TEST-ONLY STUB of lab::v2::decode. NOT the decoder lane and NOT real
// ADSP-21065L encodings: the words below are made up (top byte 0xD5 is a
// marker) so that machine tests can drive step()/run() without the decoder.
// Integration links the real lab_decoder instead of this file.
#include "lab/contract_v2.hpp"
#include "stub_words.hpp"

namespace lab::v2 {

Decoded decode(std::uint64_t word) {
  using namespace stub;
  if ((word >> 48) != 0u) return {Error::bad_word, std::nullopt};
  if ((word & tag_mask) != tag) return {Error::unsupported, std::nullopt};
  const unsigned sel = static_cast<unsigned>((word >> 36) & 0xfu);
  const unsigned a = static_cast<unsigned>((word >> 32) & 0xfu);
  const unsigned b = static_cast<unsigned>((word >> 28) & 0xfu);
  const unsigned c = static_cast<unsigned>((word >> 24) & 0xfu);
  const std::uint32_t imm = static_cast<std::uint32_t>(word & 0xffffffu);
  Instruction ins;
  switch (sel) {
    case k_mul_ssfr: ins.op = Op::mul_ssfr; ins.rn = a; ins.rx = b; ins.ry = c; break;
    case k_mul_f32: ins.op = Op::mul_f32; ins.rn = a; ins.rx = b; ins.ry = c; break;
    case k_load: ins.op = Op::dm_load; ins.rn = a; ins.ireg = b & 7u; ins.imm = imm; break;
    case k_store: ins.op = Op::dm_store; ins.rn = a; ins.ireg = b & 7u; ins.imm = imm; break;
    case k_jump: ins.op = Op::jump; ins.imm = imm; ins.delayed = true; break;
    case k_err_unsupported: return {Error::unsupported, std::nullopt};
    case k_err_bad_word: return {Error::bad_word, std::nullopt};
    case k_bad_index: ins.op = Op::mul_ssfr; ins.rn = 16; break;
    case k_ok_empty: return {Error::ok, std::nullopt};  // contract-violating decoder reply
    default: return {Error::unsupported, std::nullopt};
  }
  return {Error::ok, ins};
}

}  // namespace lab::v2
