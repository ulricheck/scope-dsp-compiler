// machine.v5.overlap: multiplier/ALU same destination (DOMAIN_V5 section 2,
// D-023, UM p. 2-10). Expected values are written out here.
//  - every (rn, ra) and (rn, ra, rs) choice: a shared register holds the ALU
//    value; the product still sets mn (chosen negative so it differs from the
//    ALU sign) and clears mv mu mi;
//  - overlaps that also alias a source register (read before write);
//  - a product out of domain with rn == ra or rn == rs: rejected, no change;
//  - a +0 product with rn == ra: mn = 0;
//  - ALU components out of domain with an overlap: rejected;
//  - ra == rs stays bad_register (mf_mul_addsub, addsub_f32), before the condition;
//  - condition false with an overlap and out-of-domain operands: ok, no change.
#include "check_v5.hpp"

using namespace mt5;

namespace {

constexpr std::uint32_t one = 0x3f800000u, two = 0x40000000u, three = 0x40400000u,
                        half = 0x3f000000u, onehalf = 0x3fc00000u, mtwo = 0xc0000000u,
                        msix = 0xc0c00000u, mone = 0xbf800000u, big = 0x7f000000u,
                        tiny = 0x00800000u;

constexpr std::uint32_t AZ = 1u << 0, AV = 1u << 1, AN = 1u << 2, AC = 1u << 3, AS = 1u << 4,
                        AI = 1u << 5, AF = 1u << 6, MN = 1u << 7, MV = 1u << 8, MU = 1u << 9,
                        MI = 1u << 10;
constexpr std::uint32_t ALU = AZ | AV | AN | AC | AS | AI | AF, MUL = MN | MV | MU | MI;

std::uint32_t want_mask(std::uint32_t init, bool mn, bool an) {
  return (init & ~ALU & ~MUL) | AF | (an ? AN : 0u) | (mn ? MN : 0u);
}

// F0 = -2, F4 = 3 (product -6, mn = 1); F8 = 1, F12 = 0.5 (sum 1.5, difference 0.5).
Machine base(std::uint32_t st) {
  Machine m = sentinel_machine();
  m.r[0] = mtwo; m.r[4] = three;
  m.r[8] = one; m.r[12] = half;
  m.status = status_of(st);
  return m;
}

void destinations() {
  unsigned overlaps = 0, plain = 0;
  for (std::uint32_t st : {0x00000u, 0x7ffffu, 0x2a5a5u})
    for (Op op : {Op::mf_mul_add, Op::mf_mul_sub})
      for (unsigned rn = 0; rn < 16; ++rn)
        for (unsigned ra = 0; ra < 16; ++ra) {
          Machine m = base(st);
          const std::uint32_t alu = op == Op::mf_mul_add ? onehalf : half;
          MT_ERR(exec_fp(m, mf(op, rn, 0, 4, ra, 8, 12), (1u << rn) | (1u << ra), __LINE__), Error::ok);
          MT_CHECK(m.r[ra] == alu);
          if (rn != ra) { MT_CHECK(m.r[rn] == msix); ++plain; }
          else ++overlaps;
          MT_CHECK(mask(m.status) == want_mask(st, true, false));
        }
  for (std::uint32_t st : {0x00000u, 0x7ffffu})
    for (unsigned rn = 0; rn < 16; ++rn)
      for (unsigned ra = 0; ra < 16; ++ra)
        for (unsigned rs = 0; rs < 16; ++rs) {
          Machine m = base(st);
          const Machine m0 = m;
          const Instruction i = mf(Op::mf_mul_addsub, rn, 0, 4, ra, 8, 12, rs);
          const Error e = exec_fp(m, i, (1u << rn) | (1u << ra) | (1u << rs), __LINE__);
          if (ra == rs) {
            MT_ERR(e, Error::bad_register);
            MT_CHECK(m == m0);
            continue;
          }
          MT_ERR(e, Error::ok);
          MT_CHECK(m.r[ra] == onehalf && m.r[rs] == half);
          if (rn != ra && rn != rs) { MT_CHECK(m.r[rn] == msix); ++plain; }
          else ++overlaps;
          MT_CHECK(mask(m.status) == want_mask(st, true, false));
        }
  MT_CHECK(overlaps == 3u * 2u * 16u + 2u * 16u * 15u * 2u);
  MT_CHECK(plain > 3000u);
}

// The shared register is also a source: every operand is read before any write.
void aliasing_sources() {
  // rn = ra = 0 (= Fxm): product (-2)*3 uses old F0; sum uses F8, F12.
  {
    Machine m = base(0);
    MT_ERR(exec_fp(m, mf(Op::mf_mul_add, 0, 0, 4, 0, 8, 12), 1u, __LINE__), Error::ok);
    MT_CHECK(m.r[0] == onehalf && m.r[4] == three && m.status.mn);
  }
  // rn = ra = 8 (= Fxa): sum from old F8 (1 + 0.5), not from the product -6.
  {
    Machine m = base(0);
    MT_ERR(exec_fp(m, mf(Op::mf_mul_sub, 8, 0, 4, 8, 8, 12), 1u << 8, __LINE__), Error::ok);
    MT_CHECK(m.r[8] == half && m.status.mn);
  }
  // mf_mul_addsub rn = rs = 12 (= Fya), ra = 8 (= Fxa): both ALU results from old values.
  {
    Machine m = base(0);
    MT_ERR(exec_fp(m, mf(Op::mf_mul_addsub, 12, 0, 4, 8, 8, 12, 12), (1u << 8) | (1u << 12), __LINE__),
           Error::ok);
    MT_CHECK(m.r[8] == onehalf && m.r[12] == half && m.status.mn);
  }
  // mf_mul_addsub rn = ra = 4 (= Fym), rs = 0 (= Fxm): product from old F0, F4.
  {
    Machine m = base(0);
    MT_ERR(exec_fp(m, mf(Op::mf_mul_addsub, 4, 0, 4, 4, 8, 12, 0), (1u << 0) | (1u << 4), __LINE__),
           Error::ok);
    MT_CHECK(m.r[4] == onehalf && m.r[0] == half && m.status.mn);
  }
}

// Product out of domain with an overlap: the whole instruction is rejected.
void product_out_of_domain() {
  struct Bad { std::uint32_t x, y; };
  const Bad bads[] = {
      {0x00000000u, mone},        // -0 product
      {mone, 0x00000000u},        // -0 product
      {big, big},                 // overflow
      {tiny, tiny},               // tiny
      {0x7f800000u, one},         // Inf operand
      {0x00000001u, one},         // denormal operand
      {0x80000000u, one},         // -0 operand
  };
  unsigned n = 0;
  for (const Bad& b : bads)
    for (std::uint32_t st : {0x00000u, 0x7ffffu})
      for (unsigned reg = 0; reg < 16; ++reg) {
        for (Op op : {Op::mf_mul_add, Op::mf_mul_sub}) {
          Machine m = base(st);
          m.r[1] = b.x; m.r[5] = b.y;
          MT_ERR(exec_atomic(m, mf(op, reg, 1, 5, reg, 8, 12), __LINE__), Error::unsupported_number);
          ++n;
        }
        const unsigned other = (reg + 1u) & 15u;
        Machine m = base(st);
        m.r[1] = b.x; m.r[5] = b.y;
        MT_ERR(exec_atomic(m, mf(Op::mf_mul_addsub, reg, 1, 5, reg, 8, 12, other), __LINE__),
               Error::unsupported_number);
        MT_ERR(exec_atomic(m, mf(Op::mf_mul_addsub, reg, 1, 5, other, 8, 12, reg), __LINE__),
               Error::unsupported_number);
        n += 2;
      }
  MT_CHECK(n == 7u * 2u * 16u * 4u);
  // ALU components out of domain with an overlap are rejected too.
  for (unsigned reg = 0; reg < 16; ++reg) {
    Machine m = base(0);
    m.r[9] = one; m.r[13] = one;  // difference 0 (zero result, excluded)
    MT_ERR(exec_atomic(m, mf(Op::mf_mul_sub, reg, 0, 4, reg, 9, 13), __LINE__), Error::unsupported_number);
    MT_ERR(exec_atomic(m, mf(Op::mf_mul_addsub, reg, 0, 4, (reg + 3u) & 15u, 9, 13, reg), __LINE__),
           Error::unsupported_number);
    m.r[13] = mone;               // sum 0
    MT_ERR(exec_atomic(m, mf(Op::mf_mul_add, reg, 0, 4, reg, 9, 13), __LINE__), Error::unsupported_number);
    MT_ERR(exec_atomic(m, mf(Op::mf_mul_addsub, reg, 0, 4, reg, 9, 13, (reg + 5u) & 15u), __LINE__),
           Error::unsupported_number);
  }
}

// +0 product with an overlap: the register gets the ALU value and mn = 0.
void zero_product() {
  for (std::uint32_t st : {0x7ffffu, MN | MV | MU | MI, 0x00000u})
    for (unsigned reg = 0; reg < 16; ++reg) {
      for (auto [x, y] : {std::pair{0x00000000u, three}, std::pair{two, 0x00000000u},
                          std::pair{0x00000000u, 0x00000000u}}) {
        Machine m = base(st);
        m.r[2] = x; m.r[6] = y;
        MT_ERR(exec_fp(m, mf(Op::mf_mul_add, reg, 2, 6, reg, 8, 12), 1u << reg, __LINE__), Error::ok);
        MT_CHECK(m.r[reg] == onehalf);
        MT_CHECK(mask(m.status) == want_mask(st, false, false));
        Machine a = base(st);
        a.r[2] = x; a.r[6] = y;
        const unsigned ra = (reg + 7u) & 15u;
        MT_ERR(exec_fp(a, mf(Op::mf_mul_addsub, reg, 2, 6, ra, 8, 12, reg), (1u << reg) | (1u << ra), __LINE__),
               Error::ok);
        MT_CHECK(a.r[reg] == half && a.r[ra] == onehalf);
        MT_CHECK(mask(a.status) == want_mask(st, false, false));
      }
    }
}

// ALU flags with an overlap: an from the ALU result(s), ORed for the dual form.
void alu_flags() {
  // F9 = -1, F13 = 0.5: sum -0.5 (an), difference -1.5 (an); F9 = 1, F13 = -2: sum -1, diff 3.
  for (unsigned reg = 0; reg < 16; ++reg) {
    Machine m = base(0);
    m.r[9] = mone; m.r[13] = half;
    MT_ERR(exec_fp(m, mf(Op::mf_mul_add, reg, 0, 4, reg, 9, 13), 1u << reg, __LINE__), Error::ok);
    MT_CHECK(m.r[reg] == 0xbf000000u && mask(m.status) == want_mask(0, true, true));
    Machine p = base(0);
    p.r[1] = two; p.r[9] = one; p.r[13] = mtwo;  // F1 * F4 = +6 (mn = 0); sum -1, difference 3
    const unsigned ra = (reg + 1u) & 15u;
    MT_ERR(exec_fp(p, mf(Op::mf_mul_addsub, reg, 1, 4, ra, 9, 13, reg), (1u << reg) | (1u << ra), __LINE__),
           Error::ok);
    MT_CHECK(p.r[reg] == three && p.r[ra] == mone);
    MT_CHECK(mask(p.status) == want_mask(0, false, true));  // an = sign(sum) OR sign(diff)
  }
}

void registers() {
  // ra == rs stays bad_register, before the condition (status with az & an: LT unknown).
  for (Cond c : {Cond::always, Cond::lt, Cond::eq})
    for (unsigned r = 0; r < 16; ++r) {
      Machine m = base(AZ | AN);
      MT_ERR(exec_atomic(m, mf(Op::mf_mul_addsub, r, 0, 4, r, 8, 12, r, c), __LINE__), Error::bad_register);
      MT_ERR(exec_atomic(m, mf(Op::mf_mul_addsub, (r + 1u) & 15u, 0, 4, r, 8, 12, r, c), __LINE__),
             Error::bad_register);
      MT_ERR(exec_atomic(m, addsub(r, r, 8, 12, c), __LINE__), Error::bad_register);
      // an allowed overlap under an unknown-state condition reaches the condition check
      MT_ERR(exec_atomic(m, mf(Op::mf_mul_add, r, 0, 4, r, 8, 12, 0, Cond::lt), __LINE__),
             Error::unsupported_state);
    }
  // banks are still enforced on overlap forms
  Machine m = base(0);
  MT_ERR(exec_atomic(m, mf(Op::mf_mul_add, 3, 4, 4, 3, 8, 12), __LINE__), Error::bad_register);
  MT_ERR(exec_atomic(m, mf(Op::mf_mul_add, 16, 0, 4, 16, 8, 12), __LINE__), Error::bad_register);
  MT_ERR(exec_atomic(m, mf(Op::mf_mul_addsub, 3, 0, 4, 3, 8, 11, 5), __LINE__), Error::bad_register);
}

void condition_false() {
  for (unsigned reg = 0; reg < 16; ++reg) {
    Machine m = base(0);  // az = 0: EQ false
    m.r[1] = big; m.r[5] = big;  // product overflow, never computed
    const Machine m0 = m;
    MT_ERR(exec_atomic(m, mf(Op::mf_mul_add, reg, 1, 5, reg, 8, 12, 0, Cond::eq), __LINE__), Error::ok);
    MT_ERR(exec_atomic(m, mf(Op::mf_mul_addsub, reg, 1, 5, (reg + 2u) & 15u, 8, 12, reg, Cond::eq), __LINE__),
           Error::ok);
    MT_CHECK(m == m0);
  }
}

}  // namespace

int main() {
  destinations();
  aliasing_sources();
  product_out_of_domain();
  zero_product();
  alu_flags();
  registers();
  condition_false();
  return finish("machine.v5.overlap");
}
