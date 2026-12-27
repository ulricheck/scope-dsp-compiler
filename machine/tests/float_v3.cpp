// machine.v3.float: mul_f32 / add_f32 / sub_f32 under DOMAIN_V3 rounding.
// Boundary vectors (hand-derived) and seeded random vectors against ref_v3.hpp
// (exact multi-word integers), with the host FPU as a third check on ok cases.
// argv: seed count.
#include "check_v3.hpp"
#include "ref_v3.hpp"

#include <bit>
#include <cfloat>
#include <random>
#include <string>

static_assert(FLT_EVAL_METHOD == 0, "host check needs float evaluation in float");

using namespace mt3;

namespace {

const char* cls_name(ref3::Cls c) {
  switch (c) {
    case ref3::Cls::ok: return "ok";
    case ref3::Cls::operand: return "operand";
    case ref3::Cls::zero: return "zero";
    case ref3::Cls::tiny: return "tiny";
    case ref3::Cls::overflow: return "overflow";
    case ref3::Cls::tie: return "tie";
  }
  return "?";
}

std::uint64_t seen[3][6];

ref3::Res reference(Op op, std::uint32_t x, std::uint32_t y) {
  return op == Op::mul_f32 ? ref3::mul(x, y) : op == Op::add_f32 ? ref3::add(x, y) : ref3::sub(x, y);
}
unsigned opi(Op op) { return op == Op::mul_f32 ? 0u : op == Op::add_f32 ? 1u : 2u; }

void check(Op op, std::uint32_t x, std::uint32_t y, const char* why, std::uint64_t idx = 0) {
  const ref3::Res want = reference(op, x, y);
  ++seen[opi(op)][static_cast<unsigned>(want.cls)];
  Machine m = sentinel_machine();
  m.r[4] = x;
  m.r[7] = y;
  const Machine before = m;
  const Error e = exec_atomic(m, ins3(op, 2, 4, 7), __LINE__);
  const Error we = want.cls == ref3::Cls::ok ? Error::ok : Error::unsupported_number;
  Machine ex = before;
  if (we == Error::ok) {
    ex.r[2] = want.bits;
    if (op == Op::mul_f32) {
      ex.status.mn = (want.bits >> 31) != 0u;
      ex.status.mv = ex.status.mu = ex.status.mi = false;
    } else {
      ex.status.az = false; ex.status.an = (want.bits >> 31) != 0u;
      ex.status.av = ex.status.ac = ex.status.as = ex.status.ai = false; ex.status.af = true;
    }
    // third check: host binary32 arithmetic (RN-even = RN away from ties)
    const float fx = std::bit_cast<float>(x), fy = std::bit_cast<float>(y);
    const float h = op == Op::mul_f32 ? fx * fy : op == Op::add_f32 ? fx + fy : fx - fy;
    if (std::bit_cast<std::uint32_t>(h) != want.bits) {
      std::fprintf(stderr, "FAIL host disagrees with reference: op%u %08x %08x ref %08x host %08x\n",
                   opi(op), x, y, want.bits, std::bit_cast<std::uint32_t>(h));
      ++failures;
    }
  }
  if (e != we || !(m == ex)) {
    std::fprintf(stderr, "FAIL %s [%llu] op%u x=%08x y=%08x got %s r=%08x want %s(%s) r=%08x\n", why,
                 static_cast<unsigned long long>(idx), opi(op), x, y, name(e), m.r[2], name(we),
                 cls_name(want.cls), want.bits);
    ++failures;
  }
}

void expect(Op op, std::uint32_t x, std::uint32_t y, ref3::Cls cls, std::uint32_t bits,
            unsigned line) {
  const ref3::Res r = reference(op, x, y);
  if (r.cls != cls || (cls == ref3::Cls::ok && r.bits != bits)) {
    std::fprintf(stderr, "FAIL line %u: hand value disagrees with reference: %s %08x\n", line,
                 cls_name(r.cls), r.bits);
    ++failures;
  }
  check(op, x, y, "boundary");
}

std::mt19937_64 rng;
std::uint32_t u32() { return static_cast<std::uint32_t>(rng()); }
std::uint32_t make(unsigned e, std::uint32_t frac, bool neg) {
  return (neg ? 0x80000000u : 0u) | (e << 23) | (frac & 0x7fffffu);
}
std::uint32_t frac() {
  switch (rng() % 4) {
    case 0: return 0u;
    case 1: return u32() & 0x7f0000u;
    case 2: return 0x7fffffu - static_cast<std::uint32_t>(rng() % 3);
    default: return u32();
  }
}
std::uint32_t special() {
  static const std::uint32_t s[] = {0x80000000u, 0x00000001u, 0x007fffffu, 0x7f800000u,
                                    0xff800000u, 0x7fc00000u, 0x7f800001u, 0x00000000u};
  return s[rng() % 8];
}

}  // namespace

int main(int argc, char** argv) {
  using ref3::Cls;
  const Op M = Op::mul_f32, A = Op::add_f32, S = Op::sub_f32;
  // ---- boundary vectors (expected values derived by hand)
  expect(M, 0x3f800000u, 0x3f000000u, Cls::ok, 0x3f000000u, __LINE__);   // 1*0.5
  expect(M, 0x3f800001u, 0x3f800001u, Cls::ok, 0x3f800002u, __LINE__);   // (1+u)^2 = 1+2u+u^2 -> 1+2u
  expect(M, 0x3fffffffu, 0x3fffffffu, Cls::ok, 0x407ffffeu, __LINE__);   // (2-u)^2=4-4u+u^2 -> 4-4u
  expect(M, 0x3f800003u, 0x3f800005u, Cls::ok, 0x3f800008u, __LINE__);   // 1+8u+15u^2 -> round down
  expect(M, 0x3fc00001u, 0x3faaaaabu, Cls::ok, 0x40000001u, __LINE__);   // (1.5+u)(4/3+e), round up
  expect(M, 0x00800000u, 0x3f800000u, Cls::ok, 0x00800000u, __LINE__);   // min normal result
  expect(M, 0x00800000u, 0x3f7fffffu, Cls::tiny, 0, __LINE__);           // just below 2^-126
  expect(M, 0x00800001u, 0x3f7fffffu, Cls::ok, 0x00800000u, __LINE__);  // 2^-126(1+u/2-u^2/2): rounds down to min normal
  expect(M, 0x7f7fffffu, 0x3f800000u, Cls::ok, 0x7f7fffffu, __LINE__);
  expect(M, 0x7f7fffffu, 0x3f800001u, Cls::overflow, 0, __LINE__);
  expect(M, 0x7f000000u, 0x40000000u, Cls::overflow, 0, __LINE__);       // 2^128 exactly
  expect(M, 0x3f800001u, 0x3f000001u, Cls::ok, 0x3f000002u, __LINE__);
  expect(M, 0x3f800001u, 0x3fbfffffu, Cls::ok, 0x3fc00000u, __LINE__);  // (1+u)(1.5-u)=1.5+0.5u-u^2: below the tie
  expect(M, 0x3f800001u, 0x3fc00000u, Cls::tie, 0, __LINE__);           // (1+u)*1.5 = 1.5+1.5u: tie
  expect(M, 0x3f800003u, 0x3fc00000u, Cls::tie, 0, __LINE__);           // 1.5+4.5u: tie
  expect(M, 0xbf800001u, 0x3fc00000u, Cls::tie, 0, __LINE__);           // negative tie
  expect(M, 0x00000000u, 0x3f800000u, Cls::zero, 0, __LINE__);          // +0 * 1: zero result
  expect(M, 0x00000000u, 0x00000000u, Cls::zero, 0, __LINE__);
  expect(M, 0x80000000u, 0x3f800000u, Cls::operand, 0, __LINE__);       // -0
  expect(M, 0x00000001u, 0x3f800000u, Cls::operand, 0, __LINE__);       // subnormal
  expect(M, 0x7f800000u, 0x3f800000u, Cls::operand, 0, __LINE__);       // inf
  expect(M, 0x7fc00000u, 0x3f800000u, Cls::operand, 0, __LINE__);       // NaN
  expect(M, 0xbf800000u, 0xbf800000u, Cls::ok, 0x3f800000u, __LINE__);  // -1*-1
  expect(M, 0xc0400000u, 0x3eaaaaabu, Cls::ok, 0xbf800000u, __LINE__);  // -3 * (1/3 rounded up) -> -1

  expect(A, 0x3f800000u, 0x3f800000u, Cls::ok, 0x40000000u, __LINE__);
  expect(A, 0x3f800000u, 0x33800000u, Cls::tie, 0, __LINE__);           // 1 + 2^-24
  expect(A, 0x3f800000u, 0x33800001u, Cls::ok, 0x3f800001u, __LINE__);  // just above tie
  expect(A, 0x3f800000u, 0x337fffffu, Cls::ok, 0x3f800000u, __LINE__);  // just below tie
  expect(A, 0x3f800001u, 0x33800000u, Cls::tie, 0, __LINE__);           // odd + half: still a tie
  expect(A, 0x3f800000u, 0x00800000u, Cls::ok, 0x3f800000u, __LINE__);  // huge exponent gap
  expect(A, 0x7f7fffffu, 0x00800000u, Cls::ok, 0x7f7fffffu, __LINE__);  // max gap (253)
  expect(A, 0xff7fffffu, 0x00800000u, Cls::ok, 0xff7fffffu, __LINE__);
  expect(A, 0x3f800000u, 0xa0000000u, Cls::ok, 0x3f800000u, __LINE__);  // 1 - tiny: rounds back to 1
  expect(A, 0x3f800000u, 0xb3800000u, Cls::ok, 0x3f7fffffu, __LINE__);  // 1 - 2^-24 exact (below 1, finer ulp)
  expect(A, 0x3f800000u, 0xb3000000u, Cls::tie, 0, __LINE__);           // 1 - 2^-25: tie below 1
  expect(A, 0x3f800000u, 0xbf800000u, Cls::zero, 0, __LINE__);          // 1 + -1
  expect(A, 0x00000000u, 0x00000000u, Cls::zero, 0, __LINE__);
  expect(A, 0x00000000u, 0xbf800000u, Cls::ok, 0xbf800000u, __LINE__);  // +0 + -1
  expect(A, 0x7f7fffffu, 0x7f7fffffu, Cls::overflow, 0, __LINE__);
  expect(A, 0x7f7fffffu, 0x73000000u, Cls::tie, 0, __LINE__);           // max + 2^103 (half ulp): tie
  expect(A, 0x7f7fffffu, 0x72ffffffu, Cls::ok, 0x7f7fffffu, __LINE__);  // just below the tie
  expect(A, 0x7f7fffffu, 0x73000001u, Cls::overflow, 0, __LINE__);      // just above: rounds to 2^128
  expect(A, 0x7f7fffffu, 0x73800000u, Cls::overflow, 0, __LINE__);      // max + ulp = 2^128
  expect(A, 0x00800001u, 0x80800000u, Cls::tiny, 0, __LINE__);          // 2^-149: tiny
  expect(A, 0x01000000u, 0x80800000u, Cls::ok, 0x00800000u, __LINE__);  // 2^-125 - 2^-126 = 2^-126
  expect(A, 0x00800000u, 0x00800000u, Cls::ok, 0x01000000u, __LINE__);
  expect(A, 0xc0000000u, 0x3f800000u, Cls::ok, 0xbf800000u, __LINE__);  // -2 + 1
  expect(A, 0x4b800000u, 0x3f800000u, Cls::tie, 0, __LINE__);           // 2^24 + 1
  expect(A, 0x4b800000u, 0x40400000u, Cls::tie, 0, __LINE__);           // 2^24 + 3
  expect(A, 0x4b800000u, 0x40000000u, Cls::ok, 0x4b800001u, __LINE__);  // 2^24 + 2 exact
  expect(A, 0x80000000u, 0x3f800000u, Cls::operand, 0, __LINE__);
  expect(A, 0x3f800000u, 0x7f800000u, Cls::operand, 0, __LINE__);

  expect(S, 0x3f800000u, 0x3f800000u, Cls::zero, 0, __LINE__);
  expect(S, 0x40000000u, 0x3f800000u, Cls::ok, 0x3f800000u, __LINE__);
  expect(S, 0x00000000u, 0x3f800000u, Cls::ok, 0xbf800000u, __LINE__);  // 0 - 1
  expect(S, 0x3f800000u, 0x00000000u, Cls::ok, 0x3f800000u, __LINE__);
  expect(S, 0x00000000u, 0x00000000u, Cls::zero, 0, __LINE__);
  expect(S, 0x3f800000u, 0x33800000u, Cls::ok, 0x3f7fffffu, __LINE__);  // 1 - 2^-24 exact
  expect(S, 0x3f800000u, 0x33000000u, Cls::tie, 0, __LINE__);
  expect(S, 0x00800001u, 0x00800000u, Cls::tiny, 0, __LINE__);
  expect(S, 0xff7fffffu, 0x7f7fffffu, Cls::overflow, 0, __LINE__);
  expect(S, 0x3f800000u, 0x80000001u, Cls::operand, 0, __LINE__);
  expect(S, 0x3f800000u, 0x80000000u, Cls::operand, 0, __LINE__);       // y = -0

  // ---- random
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 100000u;
  rng.seed(seed);
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    const Op op = n % 3 == 0 ? M : n % 3 == 1 ? A : S;
    std::uint32_t x = 0, y = 0;
    const unsigned mode = static_cast<unsigned>(rng() % 10);
    const unsigned ex = 1u + static_cast<unsigned>(rng() % 254);
    if (mode == 0) { x = special(); y = make(ex, frac(), rng() % 2); }
    else if (mode == 1) { x = 0; y = rng() % 2 ? 0u : make(ex, frac(), rng() % 2); }
    else if (mode <= 4) {  // close exponents (cancellation, ties)
      const unsigned d = static_cast<unsigned>(rng() % 27);
      const unsigned ey = ex > d ? ex - d : 1u;
      x = make(ex, frac(), rng() % 2); y = make(ey, frac(), rng() % 2);
    } else if (mode <= 6) {  // product exponents near the ends
      const unsigned e1 = rng() % 2 ? 1u + static_cast<unsigned>(rng() % 64) : 190u + static_cast<unsigned>(rng() % 65);
      x = make(e1, frac(), rng() % 2); y = make(e1 < 128 ? 1u + static_cast<unsigned>(rng() % 140) : 63u + static_cast<unsigned>(rng() % 192), frac(), rng() % 2);
    } else if (mode == 7) {  // both near the top: add/sub overflow
      const bool neg = rng() % 2;
      x = make(252u + static_cast<unsigned>(rng() % 3), frac(), neg);
      y = make(252u + static_cast<unsigned>(rng() % 3), frac(), op == S ? !neg : neg);
    } else if (mode == 8) {  // both near the bottom, cancelling: add/sub tiny
      const bool neg = rng() % 2;
      x = make(1u + static_cast<unsigned>(rng() % 2), frac(), neg);
      y = make(1u + static_cast<unsigned>(rng() % 2), frac(), op == S ? neg : !neg);
    } else {
      x = make(ex, frac(), rng() % 2); y = make(1u + static_cast<unsigned>(rng() % 254), frac(), rng() % 2);
    }
    if (rng() % 2) std::swap(x, y);
    check(op, x, y, "random", n);
  }
  // coverage: every class for every op
  for (unsigned o = 0; o < 3; ++o) {
    std::printf("op%u:", o);
    for (unsigned c = 0; c < 6; ++c) {
      std::printf(" %s=%llu", cls_name(static_cast<Cls>(c)), static_cast<unsigned long long>(seen[o][c]));
      if (seen[o][c] < 20u) {
        std::fprintf(stderr, "FAIL coverage op%u class %s\n", o, cls_name(static_cast<Cls>(c)));
        ++failures;
      }
    }
    std::printf("\n");
  }
  return finish("machine.v3.float");
}
