// machine.v3.v031: contract v0.3.1 (D-021) amendments, explicit whole-machine cases.
//  - mul_f32 / add_f32 / sub_f32 ties round to even (UM p. 2-8); the halfway
//    case between FLT_MAX and 2^128 overflows and is rejected;
//  - mul_f32 with +0 and a +0 or positive other operand gives +0 with
//    mn = mv = mu = mi = 0; a negative other operand is still rejected;
//  - zero sums and the SSFR tie (v0.2 (b)) stay rejected.
// Expected values are hand-derived (comments); no reference model is used here.
#include "check_v3.hpp"

using namespace mt3;

namespace {

constexpr std::uint32_t ALU = 0x7fu;   // az av an ac as ai af
constexpr std::uint32_t MUL = 0x780u;  // mn mv mu mi
constexpr std::uint32_t AN = 1u << 2, AF = 1u << 6, MN = 1u << 7;

std::uint32_t alu_f(std::uint32_t init, bool an) { return (init & ~ALU) | (an ? AN : 0u) | AF; }
std::uint32_t mul_f(std::uint32_t init, bool mn) { return (init & ~MUL) | (mn ? MN : 0u); }

// R0 = R1 op R2 from status `init`; expect ok, r0 = bits and status `want`,
// everything else unchanged.
void ok(Op op, std::uint32_t x, std::uint32_t y, std::uint32_t init, std::uint32_t bits,
        std::uint32_t want, unsigned line) {
  Machine m = sentinel_machine();
  m.r[1] = x;
  m.r[2] = y;
  m.status = status_of(init);
  Machine ex = m;
  const Error e = exec_atomic(m, ins3(op, 0, 1, 2), line);
  ex.r[0] = bits;
  ex.status = status_of(want);
  if (e != Error::ok || !(m == ex)) {
    std::fprintf(stderr, "FAIL line %u: %s r0=%08x status=%05x want ok r0=%08x status=%05x\n", line,
                 name(e), m.r[0], mask(m.status), bits, want);
    ++failures;
  }
}

// Expect unsupported_number with the machine bit-identical.
void rejected(Op op, std::uint32_t x, std::uint32_t y, std::uint32_t init, unsigned line) {
  Machine m = sentinel_machine();
  m.r[1] = x;
  m.r[2] = y;
  m.status = status_of(init);
  const Machine before = m;
  const Error e = exec_atomic(m, ins3(op, 0, 1, 2), line);
  if (e != Error::unsupported_number || !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: %s (machine %s), want unsupported_number, identical\n", line,
                 name(e), m == before ? "identical" : "changed");
    ++failures;
  }
}

}  // namespace

int main() {
  const Op M = Op::mul_f32, A = Op::add_f32, S = Op::sub_f32;
  for (const std::uint32_t s : {0x00000u, 0x7ffffu, 0x2a5a5u}) {
    // ---- ties to even (u = 2^-23, ulp of [1, 2))
    ok(A, 0x3f800000u, 0x33800000u, s, 0x3f800000u, alu_f(s, false), __LINE__);  // 1 + u/2 -> 1
    ok(A, 0x3f800001u, 0x33800000u, s, 0x3f800002u, alu_f(s, false), __LINE__);  // (1+u) + u/2 -> 1+2u
    ok(A, 0xbf800000u, 0xb3800000u, s, 0xbf800000u, alu_f(s, true), __LINE__);   // -(1 + u/2) -> -1
    ok(S, 0x3f800000u, 0x33000000u, s, 0x3f800000u, alu_f(s, false), __LINE__);  // 1 - u/4: between 1-u/2 (odd) and 1
    ok(S, 0x3f800001u, 0xb3800000u, s, 0x3f800002u, alu_f(s, false), __LINE__);  // (1+u) - (-u/2)
    ok(M, 0x3fc00000u, 0x3f800001u, s, 0x3fc00002u, mul_f(s, false), __LINE__);  // 1.5(1+u) = 1.5+1.5u -> 1.5+2u
    ok(M, 0x3f800001u, 0x3fc00000u, s, 0x3fc00002u, mul_f(s, false), __LINE__);  // swapped
    ok(M, 0x3f800003u, 0x3fc00000u, s, 0x3fc00004u, mul_f(s, false), __LINE__);  // 1.5+4.5u -> 1.5+4u (down)
    ok(M, 0xbfc00000u, 0x3f800001u, s, 0xbfc00002u, mul_f(s, true), __LINE__);   // negative tie
    // halfway between FLT_MAX and 2^128 rounds to 2^128: overflow, rejected
    rejected(A, 0x7f7fffffu, 0x73000000u, s, __LINE__);
    rejected(S, 0x7f7fffffu, 0xf3000000u, s, __LINE__);
    ok(A, 0x7f7ffffeu, 0x73000000u, s, 0x7f7ffffeu, alu_f(s, false), __LINE__);  // even LSB: stays finite

    // ---- +0 products: 00000000, MUL ASTAT cleared, ALU and sticky bits unchanged
    ok(M, 0x00000000u, 0x3f800000u, s, 0x00000000u, mul_f(s, false), __LINE__);  // +0 * 1.0
    ok(M, 0x3f800000u, 0x00000000u, s, 0x00000000u, mul_f(s, false), __LINE__);  // 1.0 * +0
    ok(M, 0x00000000u, 0x00000000u, s, 0x00000000u, mul_f(s, false), __LINE__);  // +0 * +0
    ok(M, 0x00000000u, 0x7f7fffffu, s, 0x00000000u, mul_f(s, false), __LINE__);  // +0 * FLT_MAX
    // +0 * negative would be -0: still rejected
    rejected(M, 0x00000000u, 0xbf800000u, s, __LINE__);  // +0 * -1.0
    rejected(M, 0xbf800000u, 0x00000000u, s, __LINE__);  // -1.0 * +0
    rejected(M, 0x00000000u, 0x80800000u, s, __LINE__);  // +0 * -min normal

    // ---- still rejected
    rejected(S, 0x3f800000u, 0x3f800000u, s, __LINE__);  // x - x
    rejected(S, 0xc1200000u, 0xc1200000u, s, __LINE__);  // x - x, negative
    rejected(A, 0x3f800000u, 0xbf800000u, s, __LINE__);  // x + (-x)
    rejected(A, 0x00000000u, 0x00000000u, s, __LINE__);  // 0 + 0
    rejected(S, 0x00000000u, 0x00000000u, s, __LINE__);  // 0 - 0
    rejected(M, 0x80000000u, 0x3f800000u, s, __LINE__);  // -0 operand
    rejected(M, 0x00000001u, 0x00000000u, s, __LINE__);  // denormal * +0
    rejected(M, 0x7f800000u, 0x00000000u, s, __LINE__);  // inf * +0
    rejected(M, 0x7fc00000u, 0x00000000u, s, __LINE__);  // NaN * +0
    rejected(M, 0x00800000u, 0x3f000000u, s, __LINE__);  // 2^-127: tiny before rounding
    // SSFR tie (v0.2 (b)) is not lifted: 0.5 * 2^-31 = 2^-32, and 0.5 * 3*2^-31
    rejected(Op::mul_ssfr, 0x40000000u, 0x00000001u, s, __LINE__);
    rejected(Op::mul_ssfr, 0x40000000u, 0x00000003u, s, __LINE__);
  }

  // dst aliasing an operand: F1 = F1 * F2 with F1 = +0
  {
    Machine m = sentinel_machine();
    m.r[1] = 0u;
    m.r[2] = 0x40490fdbu;
    m.status = status_of(0x7ffffu);
    Machine ex = m;
    MT_ERR(exec_atomic(m, ins3(M, 1, 1, 2), __LINE__), Error::ok);
    ex.status = status_of(0x7ffffu & ~MUL);
    MT_CHECK(m == ex);
    MT_CHECK(mask(m.status) == 0x7f87fu);
  }
  // an all-set status cleared only in MUL ASTAT
  MT_CHECK(mul_f(0x7ffffu, false) == 0x7f87fu);
  return finish("machine.v3.v031");
}
