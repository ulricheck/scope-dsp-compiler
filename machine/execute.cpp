// lab::execute for the synthetic v0.1 contract (machine lane, G1).
//
// Only Op::mul_f32 is supported. Results are computed with exact integer
// significand and exponent arithmetic; no host floating-point operation is
// used, so the result is independent of host rounding mode and FPU flags.
// See machine/NOTES.md for the domain, the proof sketch and the projection.
#include "lab/contract.hpp"

#include <array>
#include <cstdint>
#include <tuple>

namespace lab {
namespace {

constexpr std::uint32_t sign_mask = 0x80000000u;
constexpr std::uint32_t exp_mask = 0x7f800000u;
constexpr std::uint32_t frac_mask = 0x007fffffu;
constexpr std::uint32_t hidden_bit = 0x00800000u;

constexpr unsigned biased_exponent(std::uint32_t bits) { return (bits & exp_mask) >> 23; }

// Normal: biased exponent 1..254 (excludes zero, subnormal, inf, NaN).
constexpr bool is_normal(std::uint32_t bits) {
  const unsigned e = biased_exponent(bits);
  return e >= 1u && e <= 254u;
}
constexpr bool is_positive_normal(std::uint32_t bits) {
  return (bits & sign_mask) == 0u && is_normal(bits);
}
constexpr bool is_positive_zero(std::uint32_t bits) { return bits == 0u; }

struct Product { bool ok; std::uint32_t bits; };

// Exact product of two binary32 values within the restricted lab domain.
constexpr Product exact_mul(std::uint32_t x, std::uint32_t y) {
  // Zero cases admitted by the contract: +0 * +normal, +normal * +0, +0 * +0.
  if (is_positive_zero(x) || is_positive_zero(y)) {
    const std::uint32_t other = is_positive_zero(x) ? y : x;
    if (is_positive_zero(other) || is_positive_normal(other)) return {true, 0u};
    return {false, 0u};
  }
  if (!is_normal(x) || !is_normal(y)) return {false, 0u};  // -0, subnormal, inf, NaN

  // |v| = sig * 2^(e - 150), sig in [2^23, 2^24).
  const std::uint64_t sx = (x & frac_mask) | hidden_bit;
  const std::uint64_t sy = (y & frac_mask) | hidden_bit;
  const std::uint64_t p = sx * sy;  // in [2^46, 2^48), exact in 64 bits
  // |x*y| = p * 2^(ex + ey - 300). Normalise p to 24 significant bits.
  const unsigned shift = (p >> 47) != 0u ? 24u : 23u;
  if ((p & ((std::uint64_t{1} << shift) - 1u)) != 0u) return {false, 0u};  // inexact
  const std::uint64_t sig = p >> shift;  // in [2^23, 2^24)
  // |x*y| = sig * 2^(ex + ey - 300 + shift) = sig * 2^(er - 150)
  const int er = static_cast<int>(biased_exponent(x)) + static_cast<int>(biased_exponent(y)) -
                 150 + static_cast<int>(shift);
  if (er < 1 || er > 254) return {false, 0u};  // overflow, or underflow / subnormal result
  const std::uint32_t sign = (x ^ y) & sign_mask;
  const std::uint32_t bits = sign | (static_cast<std::uint32_t>(er) << 23) |
                             (static_cast<std::uint32_t>(sig) & frac_mask);
  return {true, bits};
}

// Compile-time spot checks (also exercised at run time by the tests).
static_assert(exact_mul(0x3f800000u, 0x3f000000u).bits == 0x3f000000u);
static_assert(exact_mul(0x3fc00000u, 0x3fc00000u).bits == 0x40100000u);
static_assert(!exact_mul(0x80000000u, 0x3f800000u).ok);

}  // namespace

Error execute(State& state, Instruction ins) {
  // Precedence (coordinator decision): unsupported > bad_register >
  // unsupported_number > ok. Nothing is read or written before validation.
  if (ins.op != Op::mul_f32) return Error::unsupported;
  constexpr unsigned n = static_cast<unsigned>(std::tuple_size_v<decltype(state.r)>);
  if (ins.dst >= n || ins.lhs >= n || ins.rhs >= n) return Error::bad_register;
  const std::uint32_t x = state.r[ins.lhs];  // read both sources before writing
  const std::uint32_t y = state.r[ins.rhs];
  const Product p = exact_mul(x, y);
  if (!p.ok) return Error::unsupported_number;
  state.r[ins.dst] = p.bits;
  return Error::ok;
}

}  // namespace lab
