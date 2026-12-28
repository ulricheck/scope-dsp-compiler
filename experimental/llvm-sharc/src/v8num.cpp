// Contract v0.8 numeric helpers (include/lab/DOMAIN_V8.md §2 CLIP and §4
// FIX/TRUNC/FLOAT). Original code. Integer arithmetic only, so the IR
// interpreter and the lane-local executor do not depend on the host FPU.
// The native C reference (tests/host_kernels.cpp) uses an independent
// double-precision implementation.
#include <cstdint>
#include <optional>
#include <string>

#include "sharc_kc.hpp"

namespace sharc {

Builtin builtin_of(const std::string& n) {
  if (n == "__sharc_mul_ssfr") return Builtin::mul_ssfr;
  if (n == "__sharc_float_q31") return Builtin::float_q31;
  if (n == "__sharc_fix_q31") return Builtin::fix_q31;
  if (n == "__sharc_float") return Builtin::float_;
  if (n == "__sharc_float_by") return Builtin::float_by;
  if (n == "__sharc_fix") return Builtin::fix;
  if (n == "__sharc_fix_by") return Builtin::fix_by;
  if (n == "__sharc_trunc_by") return Builtin::trunc_by;
  if (n == "__sharc_clip") return Builtin::clip;
  return Builtin::none;
}

// v = m * 2^e with m the 24-bit significand and e = E - 150 + s.
std::optional<std::int32_t> v8_fix(std::uint32_t bits, std::int32_t s, bool trunc) {
  if (s < -128 || s > 127) return std::nullopt;   // scale checked first (§4)
  if (!f32_value_in_domain(bits)) return std::nullopt;  // operand in N0
  if (bits == 0) return 0;
  const bool neg = (bits >> 31) != 0;
  const std::int64_t E = (bits >> 23) & 0xffu;
  const std::uint64_t m = (bits & 0x7fffffu) | 0x800000u;
  const std::int64_t e = E - 150 + s;
  // |v| >= 2^-126 <=> m * 2^e >= 2^-126; m in [2^23, 2^24), so <=> e >= -149.
  if (e < -149) return std::nullopt;
  std::uint64_t q = 0;
  if (e >= 0) {
    if (e > 7) return std::nullopt;               // m * 2^8 >= 2^31
    q = m << e;
    if (q >= 0x80000000ull) return std::nullopt;   // |v| < 2^31 (v = -2^31 excluded too)
    return neg ? -static_cast<std::int32_t>(q) : static_cast<std::int32_t>(q);
  }
  const std::int64_t k = -e;                      // v = m / 2^k, |v| < 2^24
  std::uint64_t rem = 0, half = 0;
  if (k >= 40) {
    q = 0; rem = 1; half = 2;                     // 0 < |v| < 2^-16: below one half
  } else {
    q = m >> k;
    rem = m & ((1ull << k) - 1);
    half = 1ull << (k - 1);
  }
  if (trunc) {
    if (neg && q == 0) return std::nullopt;       // -1 < v < 0 (HV-truncneg)
  } else if (rem > half || (rem == half && (q & 1u))) {
    ++q;                                          // nearest, ties to even
  }
  return neg ? -static_cast<std::int32_t>(q) : static_cast<std::int32_t>(q);
}

std::optional<std::uint32_t> v8_float(std::int32_t x, std::int32_t s) {
  if (s < -128 || s > 127) return std::nullopt;
  if (x == 0) return 0u;
  const bool neg = x < 0;
  const std::uint64_t a = neg ? static_cast<std::uint64_t>(-static_cast<std::int64_t>(x)) : static_cast<std::uint64_t>(x);
  int p = 63;
  while (!((a >> p) & 1u)) --p;                   // 2^p <= a < 2^(p+1)
  const int ex = p + s;                           // 2^ex <= v < 2^(ex+1)
  if (ex < -126 || ex > 127) return std::nullopt; // 2^-126 <= |v| < 2^128
  const std::uint64_t mant = p >= 23 ? (a >> (p - 23)) : (a << (23 - p));  // toward zero
  return (neg ? 0x80000000u : 0u) | (static_cast<std::uint32_t>(ex + 127) << 23) |
         static_cast<std::uint32_t>(mant & 0x7fffffu);
}

std::optional<std::int32_t> v8_clip(std::int32_t x, std::int32_t y) {
  if (x == INT32_MIN || y == INT32_MIN) return std::nullopt;
  const std::int32_t ax = x < 0 ? -x : x, ay = y < 0 ? -y : y;
  if (ax < ay) return x;
  if (x > 0) return ay;
  if (x < 0) return -ay;
  return 0;  // x = 0 here means y = 0
}

}  // namespace sharc

namespace sharc {

Circ circ_builtin_of(const std::string& n) {
  if (n == "__sharc_circ_read") return Circ::read;
  if (n == "__sharc_circ_write") return Circ::write;
  if (n == "__sharc_circ_advance") return Circ::advance;
  return Circ::none;
}

// IR-SUBSET-V9.md §3: B + ((p - B + k) mod L), the mod taken non-negative.
// For |k| < L this is the UM 4-10 wrap rule (one add or subtract of L).
std::optional<std::uint32_t> circ_step(std::uint32_t p, std::uint32_t base, std::uint32_t len, std::int32_t k) {
  if (len == 0 || p < base || std::uint64_t{p} >= std::uint64_t{base} + len) return std::nullopt;
  if (static_cast<std::int64_t>(k) <= -static_cast<std::int64_t>(len) || static_cast<std::int64_t>(k) >= len) return std::nullopt;
  std::int64_t r = (static_cast<std::int64_t>(p - base) + k) % static_cast<std::int64_t>(len);
  if (r < 0) r += len;
  return static_cast<std::uint32_t>(base + static_cast<std::uint32_t>(r));
}

}  // namespace sharc
