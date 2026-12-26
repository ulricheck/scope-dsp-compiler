// machine.v2.random: seeded SSFR cases (argv: seed count) against an
// independent exact model written differently from execute_v2.cpp:
//   - sign-magnitude instead of two's complement,
//   - 16-bit-limb schoolbook multiplication in uint32 instead of int64 *,
//   - classes stated on |M| (0 < |M| < 2^32 for (c); |M| mod 2^32 = 2^31 for (b)),
//   - rounding as round-half-away on the magnitude (ties excluded, so equal to
//     DOMAIN_V2's floor(M/2^32) + (F > 2^31)); see NOTES_V2.md for the equivalence.
// The mul_f32 path is covered by machine.random (G1) and is reused unchanged.
#include "check_v2.hpp"

#include <random>
#include <string>

using namespace mt2;

namespace {

struct Ref { Error e; std::uint32_t r; int cls; };  // cls: 0 ok, 1 (a), 2 (b), 3 (c)

// 32x32 -> 64 unsigned product as (hi, lo), 16-bit limbs, no 64-bit types.
void mul_limbs(std::uint32_t a, std::uint32_t b, std::uint32_t& hi, std::uint32_t& lo) {
  const std::uint32_t a0 = a & 0xffffu, a1 = a >> 16, b0 = b & 0xffffu, b1 = b >> 16;
  const std::uint32_t p00 = a0 * b0, p01 = a0 * b1, p10 = a1 * b0, p11 = a1 * b1;
  // column 1 (bits 16..47): (p00 >> 16) + low16(p01) + low16(p10)
  const std::uint32_t mid = (p00 >> 16) + (p01 & 0xffffu) + (p10 & 0xffffu);  // < 3*2^16
  lo = (p00 & 0xffffu) | (mid << 16);
  hi = p11 + (p01 >> 16) + (p10 >> 16) + (mid >> 16);
}

Ref reference(std::uint32_t x, std::uint32_t y) {
  const bool nx = (x >> 31) != 0u, ny = (y >> 31) != 0u;
  if (nx && ny && x == 0x80000000u && y == 0x80000000u) return {Error::unsupported_number, 0, 1};
  const std::uint32_t ax = nx ? 0u - x : x;  // |x| <= 2^31 fits
  const std::uint32_t ay = ny ? 0u - y : y;
  std::uint32_t hi = 0, lo = 0;
  mul_limbs(ax, ay, hi, lo);
  // |M| = 2 |x||y|
  const std::uint32_t mhi = (hi << 1) | (lo >> 31);
  const std::uint32_t mlo = lo << 1;
  if (mlo == 0x80000000u) return {Error::unsupported_number, 0, 2};
  if (mhi == 0u && mlo != 0u) return {Error::unsupported_number, 0, 3};
  const std::uint32_t mag = mhi + (mlo > 0x80000000u ? 1u : 0u);  // nearest, no tie
  const bool neg = nx != ny;
  return {Error::ok, neg ? 0u - mag : mag, 0};
}

std::mt19937_64 rng;
std::uint32_t operand() {
  const std::uint32_t r = static_cast<std::uint32_t>(rng());
  switch (rng() % 10) {
    case 0: return 0x80000000u;
    case 1: return 0x7fffffffu - static_cast<std::uint32_t>(rng() % 4);
    case 2: return static_cast<std::uint32_t>(rng() % 0x20000u);                   // tiny: (c)
    case 3: return 0u - static_cast<std::uint32_t>(rng() % 0x20000u);              // tiny negative
    case 4: return std::uint32_t{1} << (rng() % 32);                              // powers of two
    case 5: return r & (0xffffffffu << (16 + rng() % 16));                         // few low bits
    case 6: return (r & 0xfu) * (std::uint32_t{1} << (rng() % 29));                // ties likely
    default: return r;
  }
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  rng.seed(seed);
  std::uint64_t cls[4] = {0, 0, 0, 0};
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    std::uint32_t x = operand(), y = operand();
    if (n % 997 == 0) x = y = 0x80000000u;  // keep (a) present
    const Ref want = reference(x, y);
    ++cls[want.cls];
    Machine m = sentinel_machine();
    const unsigned rn = static_cast<unsigned>(rng() % 16), rx = static_cast<unsigned>(rng() % 16);
    unsigned ry = static_cast<unsigned>(rng() % 16);
    if (rx == ry) y = x;  // aliasing: both sources are the same register
    const Ref w = rx == ry ? reference(x, x) : want;
    m.r[rx] = x;
    m.r[ry] = y;
    m.status.mos = rng() % 2 == 0;
    m.status.mus = rng() % 2 == 0;
    const Machine before = m;
    const Error e = lab::v2::execute(m, mul(Op::mul_ssfr, rn, rx, ry));
    Machine ex = before;
    if (w.e == Error::ok) {
      ex.r[rn] = w.r;
      ex.status.mn = (w.r >> 31) != 0u;
      ex.status.mv = ex.status.mu = ex.status.mi = false;
    }
    if (e != w.e || !same(m, ex)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu: x=%08x y=%08x rn%u rx%u ry%u got %s r=%08x "
                   "want %s r=%08x\n", static_cast<unsigned long long>(seed),
                   static_cast<unsigned long long>(n), x, y, rn, rx, ry, name(e), m.r[rn],
                   name(w.e), w.r);
      ++failures;
    }
  }
  std::printf("classes: ok=%llu a=%llu b=%llu c=%llu\n", static_cast<unsigned long long>(cls[0]),
              static_cast<unsigned long long>(cls[1]), static_cast<unsigned long long>(cls[2]),
              static_cast<unsigned long long>(cls[3]));
  // Coverage guard (only meaningful for the default size and above).
  if (count >= 200000u && (cls[0] < count / 4 || cls[1] < 100 || cls[2] < 1000 || cls[3] < 1000)) {
    std::fprintf(stderr, "FAIL coverage guard\n");
    ++failures;
  }
  return finish("machine.v2.random");
}
