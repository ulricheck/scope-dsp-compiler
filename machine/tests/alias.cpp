// machine.alias: register aliasing and untouched-register preservation.
#include "check.hpp"

namespace {
using lab::Error;
using lab::Op;

// Run with an explicit register file and compare all 16 registers.
void run(lab::State s, lab::Instruction ins, Error want, unsigned changed, std::uint32_t bits,
         unsigned line) {
  const lab::State before = s;
  const Error got = lab::execute(s, ins);
  if (got != want) {
    std::fprintf(stderr, "FAIL line %u: got %s want %s\n", line, mt::name(got), mt::name(want));
    ++mt::failures;
    return;
  }
  for (unsigned i = 0; i < 16; ++i) {
    const std::uint32_t e = (want == Error::ok && i == changed) ? bits : before.r[i];
    if (s.r[i] != e) {
      std::fprintf(stderr, "FAIL line %u: r%u=%08x want %08x\n", line, i, s.r[i], e);
      ++mt::failures;
    }
  }
}
}  // namespace

int main() {
  const std::uint32_t two = 0x40000000u, three = 0x40400000u, six = 0x40c00000u;
  const std::uint32_t four = 0x40800000u, nine = 0x41100000u;
  // Sentinels must differ from each other and from every value used above.
  {
    const lab::State s = mt::sentinel_state();
    for (unsigned i = 0; i < 16; ++i)
      for (unsigned j = i + 1; j < 16; ++j) MT_CHECK(s.r[i] != s.r[j]);
  }
  for (unsigned a = 0; a < 16; ++a) {
    for (unsigned b = 0; b < 16; ++b) {
      if (a == b) continue;
      lab::State s = mt::sentinel_state();
      s.r[a] = two;
      s.r[b] = three;
      run(s, {Op::mul_f32, a, a, b}, Error::ok, a, six, __LINE__);  // dst == lhs
      run(s, {Op::mul_f32, b, a, b}, Error::ok, b, six, __LINE__);  // dst == rhs
      run(s, {Op::mul_f32, b, a, a}, Error::ok, b, four, __LINE__);  // lhs == rhs, dst distinct
      // Three distinct registers: dst c differs from a and b.
      const unsigned c = (a + b + 1) % 16 == a || (a + b + 1) % 16 == b ? (a + b + 2) % 16
                                                                          : (a + b + 1) % 16;
      if (c != a && c != b) run(s, {Op::mul_f32, c, a, b}, Error::ok, c, six, __LINE__);
    }
    lab::State s = mt::sentinel_state();
    s.r[a] = three;
    run(s, {Op::mul_f32, a, a, a}, Error::ok, a, nine, __LINE__);  // all equal: in-place square
  }
  // Squaring exact non-trivial value in place: (2-2^-11)^2.
  {
    lab::State s = mt::sentinel_state();
    s.r[5] = 0x3ffff000u;
    run(s, {Op::mul_f32, 5, 5, 5}, Error::ok, 5, 0x407fe001u, __LINE__);
  }
  // Aliasing with a failing product leaves everything intact.
  {
    lab::State s = mt::sentinel_state();
    s.r[7] = 0x7f000000u;  // 2^127, squared overflows
    run(s, {Op::mul_f32, 7, 7, 7}, Error::unsupported_number, 0, 0, __LINE__);
    s.r[8] = 0x3f800001u;  // (1+2^-23)^2 inexact
    run(s, {Op::mul_f32, 8, 8, 8}, Error::unsupported_number, 0, 0, __LINE__);
    s.r[9] = 0x40000000u;  // 2^127 * 2 overflows
    run(s, {Op::mul_f32, 9, 7, 9}, Error::unsupported_number, 0, 0, __LINE__);
  }
  // +0 cases with aliasing.
  {
    lab::State s = mt::sentinel_state();
    s.r[0] = 0u;  // +0
    s.r[1] = two;
    run(s, {Op::mul_f32, 1, 0, 1}, Error::ok, 1, 0u, __LINE__);  // dst==rhs, +0 * 2
    run(s, {Op::mul_f32, 0, 0, 0}, Error::ok, 0, 0u, __LINE__);  // +0 squared in place
  }
  return mt::finish("machine.alias");
}
