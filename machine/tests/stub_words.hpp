// TEST-ONLY made-up 48-bit words for the stub decoder (not real encodings).
// Layout (stub only): bits 47:40 = 0xD5 tag, 39:36 kind, 35:32 a, 31:28 b,
// 27:24 c, 23:0 imm. Load/store imm is limited to 24 bits by this layout.
#pragma once
#include <cstdint>

namespace stub {

inline constexpr std::uint64_t tag = 0xD5ULL << 40;
inline constexpr std::uint64_t tag_mask = 0xFFULL << 40;
enum : unsigned {
  k_mul_ssfr = 1, k_mul_f32 = 2, k_load = 3, k_store = 4, k_jump = 5,
  k_err_unsupported = 6, k_err_bad_word = 7, k_ok_empty = 8, k_bad_index = 9
};

constexpr std::uint64_t word(unsigned kind, unsigned a, unsigned b, unsigned c, std::uint32_t imm) {
  return tag | (std::uint64_t{kind} << 36) | (std::uint64_t{a & 15u} << 32) |
         (std::uint64_t{b & 15u} << 28) | (std::uint64_t{c & 15u} << 24) | (imm & 0xffffffu);
}
constexpr std::uint64_t ssfr(unsigned rn, unsigned rx, unsigned ry) { return word(k_mul_ssfr, rn, rx, ry, 0); }
constexpr std::uint64_t f32(unsigned rn, unsigned rx, unsigned ry) { return word(k_mul_f32, rn, rx, ry, 0); }
constexpr std::uint64_t load(unsigned rn, unsigned i, std::uint32_t imm) { return word(k_load, rn, i, 0, imm); }
constexpr std::uint64_t store(unsigned rn, unsigned i, std::uint32_t imm) { return word(k_store, rn, i, 0, imm); }
constexpr std::uint64_t jump(std::uint32_t t) { return word(k_jump, 0, 0, 0, t); }
constexpr std::uint64_t err_unsupported() { return word(k_err_unsupported, 0, 0, 0, 0); }
constexpr std::uint64_t err_bad_word() { return word(k_err_bad_word, 0, 0, 0, 0); }
// decodes to mul_ssfr with rn = 16 (exercises execute's bad_register via step)
constexpr std::uint64_t bad_index() { return word(k_bad_index, 0, 0, 0, 0); }
constexpr std::uint64_t ok_empty() { return word(k_ok_empty, 0, 0, 0, 0); }

}  // namespace stub
