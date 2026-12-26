// machine.random: deterministic seeded comparison against an independent
// host-double oracle.
//
// Why the oracle is exact: a binary32 normal has a 24-bit significand, so the
// product of two has at most 48 significant bits, and its exponent lies in
// [-252, 256]; both fit binary64 (53 bits, exponent range +-1022). Hence
// double(x) * double(y) is the exact product in every rounding mode. The
// conversion float(d) is exact when d is representable in binary32, and then
// double(float(d)) == d; when it is not representable (needs rounding, or is
// outside the float range) double(float(d)) != d or float(d) is not normal.
// So "ok" <=> isnormal(float(d)) && double(float(d)) == d, independent of the
// host rounding mode. FLT_EVAL_METHOD == 0 excludes x87 excess precision.
#include "check.hpp"

#include <bit>
#include <cfloat>
#include <cmath>
#include <random>
#include <string>

static_assert(FLT_EVAL_METHOD == 0, "oracle requires strict binary32/binary64 evaluation");
static_assert(std::numeric_limits<double>::is_iec559 && std::numeric_limits<double>::digits == 53);

namespace {
using lab::Error;

struct Expect { Error e; std::uint32_t bits; };

Expect oracle(std::uint32_t x, std::uint32_t y) {
  const float fx = std::bit_cast<float>(x), fy = std::bit_cast<float>(y);
  auto pos_normal = [](float v) { return std::fpclassify(v) == FP_NORMAL && !std::signbit(v); };
  auto pos_zero = [](float v) { return std::fpclassify(v) == FP_ZERO && !std::signbit(v); };
  if (pos_zero(fx) || pos_zero(fy)) {
    const float o = pos_zero(fx) ? fy : fx;
    return (pos_zero(o) || pos_normal(o)) ? Expect{Error::ok, 0u}
                                          : Expect{Error::unsupported_number, 0u};
  }
  if (std::fpclassify(fx) != FP_NORMAL || std::fpclassify(fy) != FP_NORMAL)
    return {Error::unsupported_number, 0u};
  const double d = static_cast<double>(fx) * static_cast<double>(fy);
  const float f = static_cast<float>(d);
  if (std::fpclassify(f) == FP_NORMAL && static_cast<double>(f) == d)
    return {Error::ok, std::bit_cast<std::uint32_t>(f)};
  return {Error::unsupported_number, 0u};
}

std::uint32_t draw(std::mt19937_64& g) {
  const std::uint64_t r = g();
  const unsigned cls = static_cast<unsigned>(r % 100u);
  if (cls < 3) return 0u;                               // +0
  if (cls < 4) return 0x80000000u;                      // -0
  if (cls < 5) return static_cast<std::uint32_t>(g()) | 0x7f800000u;  // inf / NaN
  if (cls < 6) return static_cast<std::uint32_t>(g()) & 0x807fffffu;  // subnormal or zero
  if (cls < 8) return static_cast<std::uint32_t>(g());                // any bits
  // Structured normal: few significant bits so that exact products are common.
  const std::uint32_t sign = static_cast<std::uint32_t>((r >> 8) & 1u) << 31;
  std::uint32_t e;
  const unsigned ec = static_cast<unsigned>((r >> 9) % 10u);
  if (ec == 0) e = 1u + static_cast<std::uint32_t>((r >> 16) % 12u);            // near min
  else if (ec == 1) e = 243u + static_cast<std::uint32_t>((r >> 16) % 12u);     // near max
  else if (ec == 2) e = 1u + static_cast<std::uint32_t>((r >> 16) % 254u);      // anywhere
  else e = 107u + static_cast<std::uint32_t>((r >> 16) % 41u);                  // around 1
  const unsigned zeros = static_cast<unsigned>((r >> 32) % 24u);  // low frac zero bits 0..23
  std::uint32_t frac = static_cast<std::uint32_t>(r >> 40) & 0x007fffffu;
  frac &= ~((1u << zeros) - 1u) & 0x007fffffu;
  if (((r >> 63) & 1u) != 0u) frac |= 0x007fffffu & ~((1u << zeros) - 1u);  // all-ones prefix
  return sign | (e << 23) | frac;
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const unsigned long count = argc > 2 ? std::stoul(argv[2]) : 200000ul;
  std::mt19937_64 g(seed);
  unsigned long n_ok = 0, n_num = 0, n_zero = 0;
  for (unsigned long i = 0; i < count; ++i) {
    const std::uint32_t x = draw(g), y = draw(g);
    const unsigned dst = static_cast<unsigned>(g() % 16u);
    const unsigned lhs = static_cast<unsigned>(g() % 16u);
    unsigned rhs = static_cast<unsigned>(g() % 16u);
    // With lhs == rhs the machine squares r[lhs]; the oracle must see x*x.
    const std::uint32_t y_eff = (lhs == rhs) ? x : y;
    const Expect want = oracle(x, y_eff);
    const int before = mt::failures;
    mt::expect_mul(x, y_eff, want.e, want.bits, dst, lhs, rhs, __LINE__);
    if (mt::failures != before) {
      std::fprintf(stderr, "first failure: seed=%llu index=%lu x=%08x y=%08x d%u l%u r%u\n",
                   static_cast<unsigned long long>(seed), i, x, y_eff, dst, lhs, rhs);
      return mt::finish("machine.random");
    }
    if (want.e == Error::ok) { ++n_ok; if (want.bits == 0u) ++n_zero; }
    else ++n_num;
  }
  std::printf("seed=%llu count=%lu ok=%lu (zero=%lu) unsupported_number=%lu\n",
              static_cast<unsigned long long>(seed), count, n_ok, n_zero, n_num);
  // Coverage guard: both outcomes must be well represented.
  MT_CHECK(n_ok * 10 >= count);
  MT_CHECK(n_num * 10 >= count);
  return mt::finish("machine.random");
}
