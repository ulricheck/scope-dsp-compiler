// machine.v4.mf: float multifunction and dual add/subtract, hand-derived cases
// (DOMAIN_V4 "Float multifunction"). Expected values are written out here.
//  - every destination choice, including each source register (read before write);
//  - one component out of domain, in each position, and atomicity;
//  - +0 products, ties, tiny/overflow components;
//  - condition false with out-of-domain operands: ok, no change;
//  - status masks from 00000 and 7ffff;
//  - banks and coincident destinations -> bad_register, before the condition.
#include "check_v4.hpp"

using namespace mt4;

namespace {

constexpr std::uint32_t one = 0x3f800000u, two = 0x40000000u, three = 0x40400000u,
                        four = 0x40800000u, six = 0x40c00000u, half = 0x3f000000u,
                        onehalf = 0x3fc00000u, mone = 0xbf800000u, mtwo = 0xc0000000u,
                        inf = 0x7f800000u, nzero = 0x80000000u;

// Status mask bits (DOMAIN_V3 order).
constexpr std::uint32_t AZ = 1u << 0, AV = 1u << 1, AN = 1u << 2, AC = 1u << 3, AS = 1u << 4,
                        AI = 1u << 5, AF = 1u << 6, MN = 1u << 7, MV = 1u << 8, MU = 1u << 9,
                        MI = 1u << 10;
constexpr std::uint32_t ALU = AZ | AV | AN | AC | AS | AI | AF, MUL = MN | MV | MU | MI;

std::uint32_t want_mask(std::uint32_t init, bool has_mul, bool mn, bool an) {
  std::uint32_t m = init & ~ALU;
  m |= AF | (an ? AN : 0u);
  if (has_mul) m = (m & ~MUL) | (mn ? MN : 0u);
  return m;
}

Machine base() {
  Machine m = sentinel_machine();
  m.r[0] = two; m.r[4] = three;   // mul: 6
  m.r[8] = one; m.r[12] = half;   // add: 1.5, sub: 0.5
  return m;
}

// All destination choices: results computed from the old values regardless of aliasing.
void destinations() {
  unsigned n = 0;
  for (Op op : {Op::mf_mul_add, Op::mf_mul_sub})
    for (unsigned rn = 0; rn < 16; ++rn)
      for (unsigned ra = 0; ra < 16; ++ra) {
        if (rn == ra) continue;
        Machine m = base();
        const Machine m0 = m;
        MT_ERR(exec_fp(m, mf(op, rn, 0, 4, ra, 8, 12), (1u << rn) | (1u << ra), __LINE__), Error::ok);
        MT_CHECK(m.r[rn] == six);
        MT_CHECK(m.r[ra] == (op == Op::mf_mul_add ? onehalf : half));
        MT_CHECK(mask(m.status) == want_mask(mask(m0.status), true, false, false));
        ++n;
      }
  for (unsigned ra = 0; ra < 16; ++ra)
    for (unsigned rs = 0; rs < 16; ++rs) {
      if (ra == rs) continue;
      Machine m = sentinel_machine();
      m.r[3] = one; m.r[9] = two;  // sum 3, difference -1
      const Machine m0 = m;
      MT_ERR(exec_fp(m, addsub(ra, rs, 3, 9), (1u << ra) | (1u << rs), __LINE__), Error::ok);
      MT_CHECK(m.r[ra] == three && m.r[rs] == mone);
      MT_CHECK(mask(m.status) == want_mask(mask(m0.status), false, false, true));
      ++n;
    }
  for (unsigned rn = 0; rn < 16; ++rn)
    for (unsigned ra = 0; ra < 16; ++ra)
      for (unsigned rs = 0; rs < 16; ++rs) {
        if (rn == ra || rn == rs || ra == rs) continue;
        Machine m = sentinel_machine();
        m.r[1] = mtwo; m.r[5] = one;    // -2
        m.r[10] = three; m.r[13] = one; // 4, 2
        const Machine m0 = m;
        MT_ERR(exec_fp(m, mf(Op::mf_mul_addsub, rn, 1, 5, ra, 10, 13, rs),
                       (1u << rn) | (1u << ra) | (1u << rs), __LINE__), Error::ok);
        MT_CHECK(m.r[rn] == mtwo && m.r[ra] == four && m.r[rs] == two);
        MT_CHECK(mask(m.status) == want_mask(mask(m0.status), true, true, false));
        ++n;
      }
  MT_CHECK(n == 2u * 240u + 240u + 3360u);
  // addsub with Fx = Fy: x + x fine, x - x = 0 rejected.
  Machine m = sentinel_machine();
  m.r[2] = one;
  MT_ERR(exec_atomic(m, addsub(2, 3, 2, 2), __LINE__), Error::unsupported_number);
  // addsub writing over both of its own sources (swap-like).
  m.r[2] = three; m.r[7] = one;
  MT_ERR(exec_atomic(m, addsub(7, 2, 2, 7), __LINE__), Error::ok);
  MT_CHECK(m.r[7] == four && m.r[2] == two);
}

// One component out of domain; the others in domain. Machine must not change.
struct OodCase { Op op; std::uint32_t xm, ym, xa, ya; const char* what; };
void one_out_of_domain() {
  const OodCase cases[] = {
      {Op::mf_mul_add, inf, three, one, half, "mul operand"},
      {Op::mf_mul_add, 0u, mone, one, half, "mul -0 product"},
      {Op::mf_mul_add, 0x7f000000u, 0x7f000000u, one, half, "mul overflow"},
      {Op::mf_mul_add, 0x00800000u, 0x00800000u, one, half, "mul tiny"},
      {Op::mf_mul_add, two, three, one, mone, "add zero"},
      {Op::mf_mul_add, two, three, nzero, half, "add -0 operand"},
      {Op::mf_mul_add, two, three, 0x7f7fffffu, 0x7f7fffffu, "add overflow"},
      {Op::mf_mul_sub, inf, three, one, half, "mul operand (sub form)"},
      {Op::mf_mul_sub, two, three, one, one, "sub zero"},
      {Op::mf_mul_sub, two, three, 0x00c00000u, 0x00800000u, "sub tiny"},
      {Op::mf_mul_sub, two, three, one, 0x7fc00000u, "sub NaN operand"},
      {Op::mf_mul_addsub, nzero, one, three, one, "mul -0 operand (dual)"},
      {Op::mf_mul_addsub, 0x00800001u, 0x00800000u, three, one, "mul tiny (dual)"},
      {Op::mf_mul_addsub, two, three, one, mone, "sum zero only"},
      {Op::mf_mul_addsub, two, three, one, one, "difference zero only"},
      {Op::mf_mul_addsub, two, three, 0x00c00000u, 0x00800000u, "difference tiny only"},
      {Op::mf_mul_addsub, two, three, 0x00c00000u, 0x80800000u, "sum tiny only"},
      {Op::mf_mul_addsub, two, three, 0x7f7fffffu, 0x73000000u, "sum overflow only (tie to 2^128)"},
      {Op::mf_mul_addsub, two, three, 0x7f7fffffu, 0xf3000000u, "difference overflow only"},
      {Op::addsub_f32, 0, 0, one, mone, "addsub sum zero only"},
      {Op::addsub_f32, 0, 0, one, one, "addsub difference zero only"},
      {Op::addsub_f32, 0, 0, 0x00c00000u, 0x00800000u, "addsub difference tiny only"},
      {Op::addsub_f32, 0, 0, 0x7f7fffffu, 0x73000000u, "addsub sum overflow only"},
      {Op::addsub_f32, 0, 0, 0x7f7fffffu, 0xf3000000u, "addsub difference overflow only"},
      {Op::addsub_f32, 0, 0, 0x00000001u, one, "addsub denormal operand"},
  };
  for (const OodCase& c : cases)
    for (std::uint32_t init : {0x00000u, 0x7ffffu, 0x2a5a5u}) {
      Machine m = sentinel_machine();
      m.status = status_of(init);
      Instruction i;
      if (c.op == Op::addsub_f32) {
        m.r[6] = c.xa; m.r[11] = c.ya;
        i = addsub(6, 11, 6, 11);  // destinations alias sources
      } else {
        m.r[2] = c.xm; m.r[7] = c.ym; m.r[9] = c.xa; m.r[14] = c.ya;
        i = mf(c.op, 2, 2, 7, 9, 9, 14, 14);  // rn = rx, ra = rxa, rs = rya
        if (c.op != Op::mf_mul_addsub) i.rs = 0;
      }
      const Error e = exec_atomic(m, i, __LINE__);
      if (e != Error::unsupported_number) std::fprintf(stderr, "case: %s\n", c.what);
      MT_ERR(e, Error::unsupported_number);
      // Same operands under a false condition: ok and nothing changes.
      m.status.az = false;
      i.cond = Cond::eq;
      const Machine m0 = m;
      MT_ERR(exec_atomic(m, i, __LINE__), Error::ok);
      MT_CHECK(m == m0);
    }
  // The components named "only" really are in domain on their own: check the
  // in-domain sibling through the single-op forms.
  Machine m = sentinel_machine();
  m.r[9] = one; m.r[14] = mone;
  MT_ERR(exec_atomic(m, ins3(Op::sub_f32, 1, 9, 14), __LINE__), Error::ok);
  MT_CHECK(m.r[1] == two);
  m.r[9] = 0x00c00000u; m.r[14] = 0x00800000u;
  MT_ERR(exec_atomic(m, ins3(Op::add_f32, 1, 9, 14), __LINE__), Error::ok);
  MT_CHECK(m.r[1] == 0x01200000u);
  m.r[9] = 0x7f7fffffu; m.r[14] = 0x73000000u;  // max - 2^103: tie -> even (7f7ffffe)
  MT_ERR(exec_atomic(m, ins3(Op::sub_f32, 1, 9, 14), __LINE__), Error::ok);
  MT_CHECK(m.r[1] == 0x7f7ffffeu);
}

void zero_products_and_ties() {
  // +0 products: mn cleared (also mu, mv, mi) from 7ffff.
  for (std::uint32_t y : {three, 0u, 0x7f7fffffu}) {
    Machine m = sentinel_machine();
    m.status = status_of(0x7ffffu);
    m.r[3] = 0u; m.r[7] = y; m.r[11] = one; m.r[15] = half;
    MT_ERR(exec_atomic(m, mf(Op::mf_mul_add, 3, 3, 7, 11, 11, 15), __LINE__), Error::ok);
    MT_CHECK(m.r[3] == 0u && m.r[11] == onehalf);
    MT_CHECK(mask(m.status) == want_mask(0x7ffffu, true, false, false));
    // same, operand order swapped (+0 in the Y bank)
    m.r[0] = y; m.r[4] = 0u; m.r[8] = three; m.r[12] = one;
    m.status = status_of(0x7ffffu);
    MT_ERR(exec_atomic(m, mf(Op::mf_mul_addsub, 5, 0, 4, 6, 8, 12, 4), __LINE__), Error::ok);
    MT_CHECK(m.r[5] == 0u && m.r[6] == four && m.r[4] == two);
    MT_CHECK(mask(m.status) == want_mask(0x7ffffu, true, false, false));
  }
  // Ties to even in each component.
  Machine m = sentinel_machine();
  m.r[0] = onehalf; m.r[4] = 0x3f800001u;          // mul tie -> 3fc00002
  m.r[8] = one; m.r[12] = 0x33800000u;              // 1 + 2^-24: tie -> 1; 1 - 2^-24 exact
  MT_ERR(exec_atomic(m, mf(Op::mf_mul_addsub, 1, 0, 4, 2, 8, 12, 3), __LINE__), Error::ok);
  MT_CHECK(m.r[1] == 0x3fc00002u && m.r[2] == one && m.r[3] == 0x3f7fffffu);
  m.r[8] = 0x3f800001u; m.r[12] = 0x33800000u;      // odd + half -> up to even
  MT_ERR(exec_atomic(m, mf(Op::mf_mul_add, 1, 0, 4, 2, 8, 12), __LINE__), Error::ok);
  MT_CHECK(m.r[2] == 0x3f800002u);
  m.r[8] = one; m.r[12] = 0x33000000u;              // 1 - 2^-25: tie -> 1
  MT_ERR(exec_atomic(m, mf(Op::mf_mul_sub, 1, 0, 4, 2, 8, 12), __LINE__), Error::ok);
  MT_CHECK(m.r[2] == one);
  m.r[5] = one; m.r[9] = 0x33800000u;
  MT_ERR(exec_atomic(m, addsub(10, 11, 5, 9), __LINE__), Error::ok);
  MT_CHECK(m.r[10] == one && m.r[11] == 0x3f7fffffu);
  // Max + half ulp ties to 2^128: overflow, rejected.
  m.r[5] = 0x7f7fffffu; m.r[9] = 0x73000000u;
  MT_ERR(exec_atomic(m, addsub(10, 11, 5, 9), __LINE__), Error::unsupported_number);
}

void status_masks() {
  for (std::uint32_t init : {0x00000u, 0x7ffffu, 0x2a5a5u, 0x55a5au}) {
    // mf_mul_sub: negative product, negative difference
    Machine m = sentinel_machine();
    m.status = status_of(init);
    m.r[1] = mtwo; m.r[6] = three; m.r[9] = one; m.r[13] = two;
    MT_ERR(exec_atomic(m, mf(Op::mf_mul_sub, 0, 1, 6, 15, 9, 13), __LINE__), Error::ok);
    MT_CHECK(m.r[0] == 0xc0c00000u && m.r[15] == mone);
    MT_CHECK(mask(m.status) == want_mask(init, true, true, true));
    // addsub: both results positive -> an = 0; MUL bits untouched
    m.status = status_of(init);
    m.r[1] = three; m.r[2] = one;
    MT_ERR(exec_atomic(m, addsub(3, 4, 1, 2), __LINE__), Error::ok);
    MT_CHECK(m.r[3] == four && m.r[4] == two);
    MT_CHECK(mask(m.status) == want_mask(init, false, false, false));
    MT_CHECK((mask(m.status) & MUL) == (init & MUL));
    // addsub: only the sum negative -> an = 1 (OR)
    m.status = status_of(init);
    m.r[1] = mtwo; m.r[2] = mone;  // sum -3, difference -1
    MT_ERR(exec_atomic(m, addsub(3, 4, 1, 2), __LINE__), Error::ok);
    MT_CHECK(m.r[3] == 0xc0400000u && m.r[4] == mone);
    MT_CHECK(mask(m.status) == want_mask(init, false, false, true));
    m.status = status_of(init);
    m.r[1] = mone; m.r[2] = mtwo;  // sum -3, difference +1
    MT_ERR(exec_atomic(m, addsub(3, 4, 1, 2), __LINE__), Error::ok);
    MT_CHECK(m.r[4] == one && mask(m.status) == want_mask(init, false, false, true));
    m.status = status_of(init);
    m.r[1] = one; m.r[2] = two;  // sum +3, difference -1
    MT_ERR(exec_atomic(m, addsub(3, 4, 1, 2), __LINE__), Error::ok);
    MT_CHECK(mask(m.status) == want_mask(init, false, false, true));
    // mf_mul_addsub: positive product, sum positive, difference negative
    m.status = status_of(init);
    m.r[0] = two; m.r[4] = two; m.r[8] = one; m.r[12] = two;
    MT_ERR(exec_atomic(m, mf(Op::mf_mul_addsub, 1, 0, 4, 2, 8, 12, 3), __LINE__), Error::ok);
    MT_CHECK(m.r[1] == four && m.r[2] == three && m.r[3] == mone);
    MT_CHECK(mask(m.status) == want_mask(init, true, false, true));
    // mf_mul_add: negative add result, positive product
    m.status = status_of(init);
    m.r[8] = mone; m.r[12] = mone;
    MT_ERR(exec_atomic(m, mf(Op::mf_mul_add, 1, 0, 4, 2, 8, 12), __LINE__), Error::ok);
    MT_CHECK(m.r[2] == mtwo && mask(m.status) == want_mask(init, true, false, true));
  }
}

void conditions() {
  // Condition false with out-of-domain operands everywhere: ok, no change.
  for (Op op : {Op::mf_mul_add, Op::mf_mul_sub, Op::addsub_f32, Op::mf_mul_addsub}) {
    for (Cond c : {Cond::eq, Cond::ne, Cond::lt, Cond::ge, Cond::le, Cond::gt}) {
      for (std::uint32_t st = 0; st < 16; ++st) {
        Machine m = sentinel_machine();
        for (auto& r : m.r) r = inf;
        m.status = status_of(((st & 1u) ? AZ : 0u) | ((st & 2u) ? AN : 0u) | ((st & 4u) ? AV : 0u) |
                             ((st & 8u) ? AF : 0u));
        const Status s = m.status;
        int cv;
        if (c == Cond::eq) cv = s.az;
        else if (c == Cond::ne) cv = !s.az;
        else if ((s.az && s.an) || (!s.af && s.av)) cv = -1;
        else if (c == Cond::lt) cv = s.an;
        else if (c == Cond::ge) cv = !s.an;
        else if (c == Cond::le) cv = s.an || s.az;
        else cv = !(s.an || s.az);
        Instruction i = op == Op::addsub_f32 ? addsub(1, 2, 3, 4, c) : mf(op, 1, 0, 4, 2, 8, 12, 3, c);
        const Machine m0 = m;
        const Error e = exec_atomic(m, i, __LINE__);
        if (cv < 0) MT_ERR(e, Error::unsupported_state);
        else if (cv == 0) { MT_ERR(e, Error::ok); MT_CHECK(m == m0); }
        else MT_ERR(e, Error::unsupported_number);
      }
    }
  }
  // Condition true and in domain.
  Machine m = base();
  m.status.az = true;
  MT_ERR(exec_atomic(m, mf(Op::mf_mul_add, 1, 0, 4, 2, 8, 12, 0, Cond::eq), __LINE__), Error::ok);
  MT_CHECK(m.r[1] == six && m.r[2] == onehalf && !m.status.az);
}

void registers() {
  struct RC { Instruction ins; const char* what; };
  const RC bad[] = {
      {mf(Op::mf_mul_add, 1, 4, 4, 2, 8, 12), "rx bank"},
      {mf(Op::mf_mul_add, 1, 0, 3, 2, 8, 12), "ry bank low"},
      {mf(Op::mf_mul_add, 1, 0, 8, 2, 8, 12), "ry bank high"},
      {mf(Op::mf_mul_sub, 1, 0, 4, 2, 7, 12), "rxa bank low"},
      {mf(Op::mf_mul_sub, 1, 0, 4, 2, 12, 12), "rxa bank high"},
      {mf(Op::mf_mul_sub, 1, 0, 4, 2, 8, 11), "rya bank low"},
      {mf(Op::mf_mul_sub, 1, 0, 4, 2, 8, 16), "rya 16"},
      {mf(Op::mf_mul_add, 16, 0, 4, 2, 8, 12), "rn 16"},
      {mf(Op::mf_mul_add, 1, 0, 4, 16, 8, 12), "ra 16"},
      {mf(Op::mf_mul_add, 5, 0, 4, 5, 8, 12), "rn == ra"},
      {mf(Op::mf_mul_addsub, 1, 0, 4, 2, 8, 12, 16), "rs 16"},
      {mf(Op::mf_mul_addsub, 1, 0, 4, 1, 8, 12, 3), "rn == ra (dual)"},
      {mf(Op::mf_mul_addsub, 1, 0, 4, 2, 8, 12, 1), "rn == rs"},
      {mf(Op::mf_mul_addsub, 1, 0, 4, 2, 8, 12, 2), "ra == rs"},
      {mf(Op::mf_mul_addsub, 3, 0, 4, 3, 8, 12, 3), "all equal"},
      {mf(Op::mf_mul_addsub, 1, 3, 7, 2, 11, 16, 5), "rya 16 (dual)"},
      {mf(Op::mf_mul_addsub, 1, 0, 4, 2, 15, 12, 3), "rxa 15 (dual)"},
      {addsub(4, 4, 0, 1), "addsub ra == rs"},
      {addsub(16, 4, 0, 1), "addsub ra 16"},
      {addsub(4, 16, 0, 1), "addsub rs 16"},
      {addsub(4, 5, 16, 1), "addsub rx 16"},
      {addsub(4, 5, 0, 99), "addsub ry 99"},
  };
  for (const RC& c : bad)
    for (Cond cond : {Cond::always, Cond::eq, Cond::lt}) {
      Machine m = sentinel_machine();
      m.status = status_of(AZ | AN);  // EQ true, LT unsupported_state: bad_register wins
      Instruction i = c.ins;
      i.cond = cond;
      const Error e = exec_atomic(m, i, __LINE__);
      if (e != Error::bad_register) std::fprintf(stderr, "case: %s\n", c.what);
      MT_ERR(e, Error::bad_register);
      m.status = status_of(0);  // EQ false: still bad_register
      MT_ERR(exec_atomic(m, i, __LINE__), Error::bad_register);
    }
  // addsub accepts any source register (no banks); unused fields ignored.
  Machine m = sentinel_machine();
  m.r[0] = three; m.r[15] = one;
  Instruction i = addsub(14, 1, 0, 15);
  i.rn = 9; i.rx = 9; i.ry = 2;  // unused by addsub_f32
  MT_ERR(exec_atomic(m, i, __LINE__), Error::ok);
  MT_CHECK(m.r[14] == four && m.r[1] == two && m.r[9] == sentinel_machine().r[9]);
  // Bank edges accepted.
  m.r[3] = one; m.r[7] = one; m.r[11] = one; m.r[15] = one;
  MT_ERR(exec_atomic(m, mf(Op::mf_mul_sub, 0, 3, 7, 1, 11, 15), __LINE__), Error::unsupported_number);  // 1-1 = 0
  m.r[15] = half;
  MT_ERR(exec_atomic(m, mf(Op::mf_mul_sub, 0, 3, 7, 1, 11, 15), __LINE__), Error::ok);
  MT_CHECK(m.r[0] == one && m.r[1] == half);
  // Unused rs for the two-result forms is ignored.
  Machine b = base();
  MT_ERR(exec_atomic(b, mf(Op::mf_mul_add, 1, 0, 4, 2, 8, 12, 77), __LINE__), Error::ok);
}

}  // namespace

int main() {
  destinations();
  one_out_of_domain();
  zero_products_and_ties();
  status_masks();
  conditions();
  registers();
  return finish("machine.v4.mf");
}
