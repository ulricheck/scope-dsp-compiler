// Minimal NDEBUG-independent test helpers for the machine lane.
#pragma once
#include "lab/contract.hpp"

#include <cstdint>
#include <cstdio>
#include <cstdlib>

namespace mt {

inline int failures = 0;

inline const char* name(lab::Error e) {
  switch (e) {
    case lab::Error::ok: return "ok";
    case lab::Error::bad_word: return "bad_word";
    case lab::Error::unsupported: return "unsupported";
    case lab::Error::bad_register: return "bad_register";
    case lab::Error::unsupported_number: return "unsupported_number";
  }
  return "?";
}

inline void fail(const char* what, unsigned line) {
  std::fprintf(stderr, "FAIL line %u: %s\n", line, what);
  ++failures;
}

#define MT_CHECK(cond) \
  do { if (!(cond)) ::mt::fail(#cond, __LINE__); } while (0)

// Distinct sentinel per register: none is +0, and none is a normal pair that
// would hide a stray write of a plausible product.
inline lab::State sentinel_state() {
  lab::State s;
  for (unsigned i = 0; i < 16; ++i) s.r[i] = 0xa5a50000u ^ (i * 0x01010101u) ^ 0x5au;
  return s;
}

inline bool same(const lab::State& a, const lab::State& b) { return a.r == b.r; }

// Seed lhs/rhs (may alias) into sentinel state, run, and check:
//  - error code
//  - on ok: dst holds expected bits, every other register untouched
//  - on error: whole state bit-identical
inline void expect_mul(std::uint32_t x, std::uint32_t y, lab::Error want, std::uint32_t want_bits,
                       unsigned dst, unsigned lhs, unsigned rhs, unsigned line) {
  lab::State s = sentinel_state();
  s.r[lhs] = x;
  s.r[rhs] = y;
  const lab::State before = s;
  const lab::Error got = lab::execute(s, {lab::Op::mul_f32, dst, lhs, rhs});
  if (got != want) {
    std::fprintf(stderr, "FAIL line %u: %08x*%08x d%u l%u r%u got %s want %s\n", line, x, y, dst,
                 lhs, rhs, name(got), name(want));
    ++failures;
    return;
  }
  for (unsigned i = 0; i < 16; ++i) {
    const std::uint32_t expect = (want == lab::Error::ok && i == dst) ? want_bits : before.r[i];
    if (s.r[i] != expect) {
      std::fprintf(stderr, "FAIL line %u: %08x*%08x r%u=%08x want %08x\n", line, x, y, i, s.r[i],
                   expect);
      ++failures;
    }
  }
}

inline int finish(const char* test) {
  if (failures != 0) {
    std::fprintf(stderr, "%s: %d failure(s)\n", test, failures);
    return EXIT_FAILURE;
  }
  std::printf("%s: PASS\n", test);
  return EXIT_SUCCESS;
}

}  // namespace mt
