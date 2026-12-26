// machine.errors: excluded numeric classes, bad indices, unsupported ops,
// precedence, and full-state preservation on every failure.
#include "check.hpp"

#include <climits>
#include <vector>

namespace {
using lab::Error;
using lab::Op;

void expect_err(const lab::State& init, lab::Instruction ins, Error want, unsigned line) {
  lab::State s = init;
  const Error got = lab::execute(s, ins);
  if (got != want) {
    std::fprintf(stderr, "FAIL line %u: op=%d d%u l%u r%u got %s want %s\n", line,
                 static_cast<int>(ins.op), ins.dst, ins.lhs, ins.rhs, mt::name(got),
                 mt::name(want));
    ++mt::failures;
  }
  if (!mt::same(s, init)) {
    std::fprintf(stderr, "FAIL line %u: state modified on error\n", line);
    ++mt::failures;
  }
}

void bad_num(std::uint32_t x, std::uint32_t y, unsigned line) {
  mt::expect_mul(x, y, Error::unsupported_number, 0, 2, 0, 1, line);
  mt::expect_mul(y, x, Error::unsupported_number, 0, 1, 1, 0, line);  // swapped, dst aliases
}
}  // namespace

int main() {
  constexpr std::uint32_t one = 0x3f800000u, mone = 0xbf800000u;
  constexpr std::uint32_t nzero = 0x80000000u, pzero = 0u;
  constexpr std::uint32_t inf = 0x7f800000u, ninf = 0xff800000u;
  constexpr std::uint32_t qnan = 0x7fc00000u, snan = 0x7f800001u, nnan = 0xffffffffu;
  constexpr std::uint32_t sub_min = 0x00000001u, sub_max = 0x007fffffu, nsub = 0x80400000u;

  // Negative zero anywhere.
  bad_num(nzero, one, __LINE__);
  bad_num(nzero, mone, __LINE__);
  bad_num(nzero, nzero, __LINE__);
  bad_num(nzero, pzero, __LINE__);
  // +0 times a negative normal.
  bad_num(pzero, mone, __LINE__);
  bad_num(pzero, 0xff7fffffu, __LINE__);
  bad_num(pzero, 0x80800000u, __LINE__);
  // Infinities and NaNs (alone, with normals, with zero).
  for (std::uint32_t v : {inf, ninf, qnan, snan, nnan, 0x7fffffffu, 0xffc00000u}) {
    bad_num(v, one, __LINE__);
    bad_num(v, mone, __LINE__);
    bad_num(v, pzero, __LINE__);
    bad_num(v, v, __LINE__);
  }
  // Subnormal operands, including with +0 and with exact-looking partners.
  for (std::uint32_t v : {sub_min, sub_max, nsub, 0x00400000u}) {
    bad_num(v, one, __LINE__);
    bad_num(v, 0x4b000000u, __LINE__);  // 2^23 * subnormal would be normal; still rejected
    bad_num(v, pzero, __LINE__);
    bad_num(v, v, __LINE__);
  }
  // Inexact products.
  bad_num(0x3f800001u, 0x3f800001u, __LINE__);  // (1+2^-23)^2
  bad_num(0x3fffffffu, 0x3fffffffu, __LINE__);  // (2-2^-23)^2
  bad_num(0x3ffff800u, 0x3ffff800u, __LINE__);  // (2-2^-12)^2 needs 26 bits
  bad_num(0x40400000u, 0x3eaaaaabu, __LINE__);  // 3 * ~1/3
  bad_num(0x3f800001u, 0x40400000u, __LINE__);  // (1+2^-23)*3 needs 25 bits
  // Overflow.
  bad_num(0x7f000000u, 0x40000000u, __LINE__);  // 2^127 * 2 = 2^128
  bad_num(0x7f7fffffu, 0x7f7fffffu, __LINE__);
  bad_num(0x5f800000u, 0x5f800000u, __LINE__);  // 2^64 * 2^64
  bad_num(0x7f7fffffu, 0x3f800001u, __LINE__);  // inexact and > max
  bad_num(0x3fc00000u, 0x7f400000u, __LINE__);  // 1.5 * 1.5*2^127 = 2.25*2^127
  // Underflow, including exact results that would be subnormal.
  bad_num(0x00800000u, 0x3f000000u, __LINE__);  // 2^-126 * 0.5 = 2^-127 (exact subnormal)
  bad_num(0x00800000u, 0x00800000u, __LINE__);
  bad_num(0x1f800000u, 0x20000000u, __LINE__);  // 2^-64 * 2^-63 = 2^-127
  bad_num(0x00ffffffu, 0x3f000000u, __LINE__);  // result below 2^-126 (and inexact as subnormal)
  bad_num(0x00800000u, 0xbf000000u, __LINE__);  // negative subnormal result

  // Invalid indices for each field, with otherwise valid operands.
  lab::State s = mt::sentinel_state();
  s.r[0] = one;
  s.r[1] = one;
  const std::vector<unsigned> bad = {16u, 17u, 255u, 0x80000000u, UINT_MAX};
  for (unsigned b : bad) {
    expect_err(s, {Op::mul_f32, b, 0, 1}, Error::bad_register, __LINE__);
    expect_err(s, {Op::mul_f32, 0, b, 1}, Error::bad_register, __LINE__);
    expect_err(s, {Op::mul_f32, 0, 1, b}, Error::bad_register, __LINE__);
    expect_err(s, {Op::mul_f32, b, b, b}, Error::bad_register, __LINE__);
  }
  // Unsupported ops, with valid and invalid indices (precedence 1 > 2).
  for (Op op : {Op::move, Op::add_f32, Op::sub_f32}) {
    expect_err(s, {op, 2, 0, 1}, Error::unsupported, __LINE__);
    expect_err(s, {op, 0, 0, 0}, Error::unsupported, __LINE__);
    expect_err(s, {op, 16, 0, 1}, Error::unsupported, __LINE__);
    expect_err(s, {op, 0, UINT_MAX, 1}, Error::unsupported, __LINE__);
    expect_err(s, {op, UINT_MAX, UINT_MAX, UINT_MAX}, Error::unsupported, __LINE__);
  }
  // An op value outside the enumerators is also unsupported.
  expect_err(s, {static_cast<Op>(99), 2, 0, 1}, Error::unsupported, __LINE__);

  // Precedence 2 > 3: bad index wins even when valid-index operands are bad numbers.
  lab::State n = mt::sentinel_state();
  n.r[0] = qnan;
  n.r[1] = nzero;
  expect_err(n, {Op::mul_f32, 16, 0, 1}, Error::bad_register, __LINE__);
  expect_err(n, {Op::mul_f32, 2, 0, 16}, Error::bad_register, __LINE__);
  expect_err(n, {Op::mul_f32, 2, UINT_MAX, 0}, Error::bad_register, __LINE__);
  // Precedence 1 > 3.
  expect_err(n, {Op::add_f32, 2, 0, 1}, Error::unsupported, __LINE__);
  // Rank 3 itself, state unchanged.
  expect_err(n, {Op::mul_f32, 2, 0, 1}, Error::unsupported_number, __LINE__);

  return mt::finish("machine.errors");
}
