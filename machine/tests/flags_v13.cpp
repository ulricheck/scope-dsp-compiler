// machine.v13.flags: DOMAIN_V13 §1 (Part A) flag rules F1-F11 on both sides of
// every boundary, the HYP cases, the cases that stay unknown, the "Not changed"
// list, and the exact studio T3 round 3 rows (OBS,
// integration/studio_kit/observed/t3r3-20261229-142157.tsv, the `got` column
// copied below as data; probe sequences from integration/studio_kit/t3r3/*.s).
// Hand-derived expectations. Every call goes through EXEC (atomicity on error,
// canonical result).
#include "check_v13.hpp"

#include <cstring>

using namespace mt13;

namespace {

enum class K { zero, one, unk };
const char* kname(K k) { return k == K::zero ? "0" : k == K::one ? "1" : "unknown"; }
K state(const Machine& m, bool Status::* f) { return m.unknown.*f ? K::unk : (m.status.*f ? K::one : K::zero); }
void expect(unsigned line, const Machine& m, bool Status::* f, K want, const char* what) {
  const K got = state(m, f);
  if (got != want) {
    std::fprintf(stderr, "FAIL line %u: %s got %s want %s\n", line, what, kname(got), kname(want));
    ++failures;
  }
}
#define FLAG(m, f, want) expect(__LINE__, (m), &Status::f, (want), #f)
constexpr K Z = K::zero, O = K::one, U = K::unk;

struct Out { Error e; Machine m; };
// R1 = x, R2 = y, R3 = z (old Rn of OR forms); R3 = op R1 BY R2.
Out sh(Op op, std::uint32_t x, std::uint32_t y, std::uint32_t z = 0u, Status st = {}, Status un = {}) {
  Machine m = machine(lab::v13::mode1_default);
  m.r[1] = x; m.r[2] = y; m.r[3] = z;
  m.status = st; m.unknown = un;
  const Error e = EXEC(m, op3(op, op == Op::btst_r ? 0u : 3u, 1, 2));
  return {e, m};
}
// Value, sz, sv (tri-state), ss = 0 known.
void check_sh(unsigned line, Op op, std::uint32_t x, std::uint32_t y, std::uint32_t z, std::uint32_t v, K sv) {
  const Out o = sh(op, x, y, z);
  if (o.e != Error::ok) {
    std::fprintf(stderr, "FAIL line %u: op %u x %08x y %08x: %s\n", line, static_cast<unsigned>(op), x, y, name(o.e));
    ++failures;
    return;
  }
  if (o.m.r[3] != v) {
    std::fprintf(stderr, "FAIL line %u: value %08x want %08x\n", line, o.m.r[3], v);
    ++failures;
  }
  expect(line, o.m, &Status::sv, sv, "sv");
  expect(line, o.m, &Status::sz, v == 0u ? O : Z, "sz");
  expect(line, o.m, &Status::ss, Z, "ss");
}
#define SH(op, x, y, z, v, sv) check_sh(__LINE__, Op::op, x, y, z, v, sv)

// ---- F1 ashift_r (MM-002), F2 or_ashift_r, F3 lshift_r / or_lshift_r ----------
void f1_f3() {
  // F1 OBS rows (t3_shfl n1, n4, n31, lost0, x0, lost1, n32, n33, c100, m1, m31, m32, m40).
  SH(ashift_r, 0x80000001u, 1u, 0u, 0x00000002u, O);
  SH(ashift_r, 0x12345678u, 4u, 0u, 0x23456780u, O);
  SH(ashift_r, 3u, 31u, 0u, 0x80000000u, O);
  SH(ashift_r, 0x40000000u, 1u, 0u, 0x80000000u, O);
  SH(ashift_r, 0u, 1u, 0u, 0u, Z);
  SH(ashift_r, 0u, 4u, 0u, 0u, Z);
  SH(ashift_r, 0xc0000000u, 1u, 0u, 0x80000000u, Z);
  SH(ashift_r, 0x12345678u, 32u, 0u, 0u, O);
  SH(ashift_r, 0x12345678u, 33u, 0u, 0u, O);
  SH(ashift_r, 0x12345678u, 256u, 0u, 0u, O);
  SH(ashift_r, 0x80000001u, 0xffffffffu, 0u, 0xc0000000u, Z);   // n = -1
  SH(ashift_r, 0x80000000u, 0xffffffe1u, 0u, 0xffffffffu, Z);   // -31
  SH(ashift_r, 0x80000000u, 0xffffffe0u, 0u, 0xffffffffu, Z);   // -32
  SH(ashift_r, 0xffffffffu, 0xffffffd8u, 0u, 0xffffffffu, Z);   // -40
  // F1 boundaries by hand: sv = 1 iff the top n + 1 bits of x are not all equal (n <= 31).
  SH(ashift_r, 0x12345678u, 0u, 0u, 0x12345678u, Z);            // n = 0
  SH(ashift_r, 0xffffffffu, 31u, 0u, 0x80000000u, Z);           // top 32 bits all 1
  SH(ashift_r, 0xfffffffeu, 31u, 0u, 0u, O);
  SH(ashift_r, 0x00000001u, 30u, 0u, 0x40000000u, Z);           // top 31 bits all 0
  SH(ashift_r, 0x00000002u, 30u, 0u, 0x80000000u, O);
  SH(ashift_r, 0xe0000000u, 2u, 0u, 0x80000000u, Z);            // 111
  SH(ashift_r, 0xc0000000u, 2u, 0u, 0u, O);                     // 110
  SH(ashift_r, 0x20000000u, 2u, 0u, 0x80000000u, O);            // 001
  SH(ashift_r, 0x1fffffffu, 2u, 0u, 0x7ffffffcu, Z);            // 000
  SH(ashift_r, 0xbfffffffu, 1u, 0u, 0x7ffffffeu, O);
  // F1 HYP: n >= 32 iff x != 0 (other x, and x = 0 -> 0).
  SH(ashift_r, 0xffffffffu, 32u, 0u, 0u, O);
  SH(ashift_r, 1u, 0x7fffffffu, 0u, 0u, O);
  SH(ashift_r, 0u, 32u, 0u, 0u, Z);
  SH(ashift_r, 0u, 256u, 0u, 0u, Z);
  SH(ashift_r, 0u, 0x7fffffffu, 0u, 0u, Z);
  SH(ashift_r, 0x80000000u, 0x80000000u, 0u, 0xffffffffu, Z);   // INT_MIN
  // F2: or_ashift_r sv unknown for every n > 0, 0 for -31 <= n <= 0, unknown for n <= -32 (ruling A13-1).
  SH(or_ashift_r, 0x00000001u, 1u, 0x0f000000u, 0x0f000002u, U);
  SH(or_ashift_r, 0u, 1u, 0u, 0u, U);
  SH(or_ashift_r, 0x40000000u, 31u, 0u, 0u, U);
  SH(or_ashift_r, 0x12345678u, 32u, 0u, 0u, U);
  SH(or_ashift_r, 0x12345678u, 0x7fffffffu, 0x10u, 0x10u, U);
  SH(or_ashift_r, 0x12345678u, 0u, 0u, 0x12345678u, Z);
  SH(or_ashift_r, 0x80000000u, 0xffffffffu, 0u, 0xc0000000u, Z);
  SH(or_ashift_r, 0x80000000u, 0xffffffe1u, 0u, 0xffffffffu, Z);
  SH(or_ashift_r, 0x00000001u, 0xffffffe1u, 0x0f000000u, 0x0f000000u, Z);   // -31
  SH(or_ashift_r, 0x80000000u, 0xffffffe0u, 0u, 0xffffffffu, U);           // -32
  SH(or_ashift_r, 0x40000000u, 0xffffffe0u, 0u, 0u, U);
  SH(or_ashift_r, 0x80000000u, 0xffffffd8u, 0x0f000000u, 0xffffffffu, U);  // -40
  SH(or_ashift_r, 0x40000000u, 0x80000000u, 0x0f000000u, 0x0f000000u, U);  // INT_MIN
  // ashift_r keeps sv = 0 for every n <= 0 (F1, OBS n = -32, -40).
  SH(ashift_r, 0x40000000u, 0xffffffe0u, 0u, 0u, Z);
  // F3: sv = (n > 0) for every n, x = 0 included (OBS x0, orsz; HYP x = 0 with n >= 32).
  for (const Op op : {Op::lshift_r, Op::or_lshift_r}) {
    const bool orf = op == Op::or_lshift_r;
    check_sh(__LINE__, op, 0x12345678u, 1u, 0u, 0x2468acf0u, O);
    check_sh(__LINE__, op, 0x12345678u, 31u, 0u, 0u, O);
    check_sh(__LINE__, op, 0x12345678u, 32u, 0u, 0u, O);
    check_sh(__LINE__, op, 0x12345678u, 33u, 0u, 0u, O);
    check_sh(__LINE__, op, 0x12345678u, 256u, 0u, 0u, O);
    check_sh(__LINE__, op, 0x12345678u, 0x7fffffffu, 0u, 0u, O);
    check_sh(__LINE__, op, 0u, 1u, 0u, 0u, O);
    check_sh(__LINE__, op, 0u, 4u, 0x00ff0000u, orf ? 0x00ff0000u : 0u, O);
    check_sh(__LINE__, op, 0u, 32u, 0u, 0u, O);
    check_sh(__LINE__, op, 0u, 256u, 0u, 0u, O);
    check_sh(__LINE__, op, 0x12345678u, 0u, 0u, 0x12345678u, Z);
    check_sh(__LINE__, op, 0x80000000u, 0xffffffffu, 0u, 0x40000000u, Z);
    check_sh(__LINE__, op, 0x80000000u, 0xffffffe1u, 0u, 1u, Z);
    check_sh(__LINE__, op, 0x80000000u, 0xffffffe0u, 0u, 0u, Z);
    check_sh(__LINE__, op, 0xffffffffu, 0xffffffd8u, 0u, 0u, Z);
    check_sh(__LINE__, op, 0xffffffffu, 0x80000000u, 0u, 0u, Z);
  }
  // rot: unchanged (sv = 0).
  SH(rot_r, 0x12345678u, 33u, 0u, 0x2468acf0u, Z);
  SH(rot_r, 0x80000001u, 1u, 0u, 3u, Z);
  // F2i (ruling A13-2): ashift_i / or_ashift_i sv unknown for n > 0 (1 <= n <= 31), 0 for
  // -31 <= n <= 0; values as V10. lshift_i / or_lshift_i unchanged (sv = n > 0).
  {
    struct C { Op op; std::uint32_t x, z; std::int32_t n; std::uint32_t v; K sv; };
    const C cs[] = {
        {Op::ashift_i, 0xc0000000u, 0u, 1, 0x80000000u, U},  // the r form gives 0 here (OBS lost1)
        {Op::ashift_i, 0x40000000u, 0u, 1, 0x80000000u, U},  // the r form gives 1 (OBS lost0)
        {Op::ashift_i, 0u, 0u, 1, 0u, U},
        {Op::ashift_i, 3u, 0u, 31, 0x80000000u, U},
        {Op::ashift_i, 0x12345678u, 0u, 0, 0x12345678u, Z},
        {Op::ashift_i, 0x80000000u, 0u, -1, 0xc0000000u, Z},
        {Op::ashift_i, 0x80000000u, 0u, -31, 0xffffffffu, Z},
        {Op::or_ashift_i, 1u, 0x10u, 1, 0x12u, U},
        {Op::or_ashift_i, 1u, 0x10u, 31, 0x80000010u, U},
        {Op::or_ashift_i, 1u, 0x10u, 0, 0x11u, Z},
        {Op::or_ashift_i, 0x80000000u, 0u, -31, 0xffffffffu, Z},
        {Op::lshift_i, 1u, 0u, 1, 2u, O},
        {Op::lshift_i, 1u, 0u, 31, 0x80000000u, O},
        {Op::lshift_i, 1u, 0u, 0, 1u, Z},
        {Op::lshift_i, 0x80000000u, 0u, -31, 1u, Z},
        {Op::or_lshift_i, 1u, 0x10u, 4, 0x10u, O},
        {Op::or_lshift_i, 0x80000000u, 0x10u, -1, 0x40000010u, Z},
    };
    for (const C& c : cs) {
      Machine m = machine();
      m.r[1] = c.x; m.r[3] = c.z;
      Instruction i = op3(c.op, 3, 1, 0);
      i.imm = static_cast<std::uint32_t>(c.n) & 0xfffu;
      const Error e = EXEC(m, i);
      if (e != Error::ok || m.r[3] != c.v || state(m, &Status::sv) != c.sv) {
        std::fprintf(stderr, "FAIL F2i op %u x %08x n %d: %s r3 %08x sv %s; want %08x sv %s\n",
                     static_cast<unsigned>(c.op), c.x, c.n, name(e), m.r[3], kname(state(m, &Status::sv)), c.v,
                     kname(c.sv));
        ++failures;
      }
      FLAG(m, sz, c.v == 0u ? O : Z);
      FLAG(m, ss, Z);
    }
    Machine m = machine();
    Instruction i = op3(Op::ashift_i, 3, 1, 0);
    i.imm = 0xfe0u;  // -32: still outside the V10 domain
    MT13_ERR(EXEC(m, i), Error::unsupported_number);
    i.imm = 32u;
    MT13_ERR(EXEC(m, i), Error::unsupported_number);
    i.op = Op::lshift_i;
    MT13_ERR(EXEC(m, i), Error::unsupported_number);
  }
}

// ---- F4 bclr/bset/btgl_r, F5 btst_r ------------------------------------------
void f4_f5() {
  const std::uint32_t ps[] = {0x80000000u, 0xffffffe0u, 0xffffff80u, 0xffffffffu, 0u, 1u, 31u, 32u,
                              127u, 128u, 256u, 0x7fffffffu};
  for (const std::uint32_t p : ps) {
    const std::int32_t n = static_cast<std::int32_t>(p);
    const bool in = n >= 0 && n <= 31;
    const std::uint32_t bit = in ? 1u << static_cast<unsigned>(n) : 0u;
    const K sv = n < 0 || n > 31 ? O : Z;
    for (const std::uint32_t x : {0u, 0xffffffffu, 0xa5a5a5a5u}) {
      check_sh(__LINE__, Op::bclr_r, x, p, 0u, x & ~bit, sv);
      check_sh(__LINE__, Op::bset_r, x, p, 0u, x | bit, sv);
      check_sh(__LINE__, Op::btgl_r, x, p, 0u, x ^ bit, sv);
      // btst_r: no register write; p < 0 or p > 127: sz = 1, sv = 1; else V10.
      const Out o = sh(Op::btst_r, x, p, 0x77u);
      MT13_ERR(o.e, Error::ok);
      MT13_CHECK(o.m.r[3] == 0x77u && o.m.r[0] == 0x1000u);
      const bool v10 = n >= 0 && n <= 127;
      FLAG(o.m, sz, (!v10 || n > 31 || (x & bit) == 0u) ? O : Z);
      FLAG(o.m, sv, (!v10 || n > 31) ? O : Z);
      FLAG(o.m, ss, Z);
    }
  }
  // btst_r leaves the other flags (and unknown ones) alone.
  {
    Status st{}, un{};
    st.az = true; un.mn = true; un.sv = true;
    const Out o = sh(Op::btst_r, 0u, 0xffffffffu, 0u, st, un);
    MT13_ERR(o.e, Error::ok);
    FLAG(o.m, az, O);
    FLAG(o.m, mn, U);
    FLAG(o.m, sv, O);
    FLAG(o.m, sz, O);
  }
  // *_i bit ops (btst_i included) unchanged: p = -1 rejected, p = 32 sv = 1.
  for (const Op op : {Op::bclr_i, Op::bset_i, Op::btgl_i, Op::btst_i}) {
    Machine m = machine();
    Instruction i = op3(op, op == Op::btst_i ? 0u : 3u, 1, 0);
    i.imm = 0xfffu;
    MT13_ERR(EXEC(m, i), Error::unsupported_number);
    i.imm = 32u;
    MT13_ERR(EXEC(m, i), Error::ok);
    FLAG(m, sv, O);
  }
}

// ---- F6 field ops, F7 or_fdep_se_r -------------------------------------------
void f6_f7() {
  struct Case { std::uint32_t y; K sv; };
  const Case cases[] = {
      {0x204u, Z},          // bit 4, len 8 (V10)
      {0x1204u, Z},         // y[31:12] != 0 (OBS hi_1204; v0.12 unknown, A12-6)
      {0xfffff204u, Z},
      {0x218u, Z},          // 24 + 8 = 32
      {0x21cu, O},          // 28 + 8 = 36 (OBS over_28_8)
      {0x219u, O},          // 25 + 8 = 33
      {0x800u, Z},          // len 32, bit 0
      {0x801u, O},          // len 32, bit 1
      {0x840u, O},          // len 33 (OBS len33)
      {0x07fu, O},          // 63 + 1 (OBS over_63_1)
      {0x060u, O},          // bit 32, len 1
      {0xfffu, O},          // 63 + 63
      {0x004u, Z},          // len 0, bit 4 (OBS len0)
      {0x000u, Z},          // len 0, bit 0
      {0x020u, Z},          // len 0, bit 32
      {0x021u, U},          // len 0, bit 33: not observed
      {0x03fu, U},          // len 0, bit 63
      {0x00001021u, U},     // len 0, bit 33, y[31:12] != 0
  };
  const Op ops[] = {Op::fdep_r, Op::fdep_se_r, Op::or_fdep_r, Op::fext_r, Op::fext_se_r, Op::or_fdep_se_r};
  for (const Case& c : cases) {
    for (const Op op : ops) {
      const Out o = sh(op, 0xa5c3f00fu, c.y, 0x0f000000u);
      MT13_ERR(o.e, Error::ok);
      const unsigned bit = c.y & 63u, len = (c.y >> 6) & 63u;
      const bool v10 = (c.y >> 12) == 0u && len >= 1u && bit + len <= 32u;
      const K want = op == Op::or_fdep_se_r ? (v10 ? Z : U) : c.sv;  // F7: unchanged
      if (state(o.m, &Status::sv) != want) {
        std::fprintf(stderr, "FAIL line %u: op %u y %08x sv %s want %s\n", unsigned{__LINE__},
                     static_cast<unsigned>(op), c.y, kname(state(o.m, &Status::sv)), kname(want));
        ++failures;
      }
      FLAG(o.m, ss, Z);
      FLAG(o.m, sz, o.m.r[3] == 0u ? O : Z);
    }
  }
  // *_i field forms: outside V10 still rejected.
  Machine m = machine();
  Instruction i = op3(Op::fext_i, 3, 1, 0);
  i.imm = 0x21cu;
  MT13_ERR(EXEC(m, i), Error::unsupported_number);
}

// ---- F8 FIX / TRUNC at +-2^31 ------------------------------------------------
Out cvt(Op op, std::uint32_t f, std::uint8_t fx, std::uint32_t s, std::uint32_t mode1, Status st = {},
        Status un = {}) {
  Machine m = machine(mode1);
  m.r[1] = f; m.x[1] = fx; m.r[2] = s;
  m.status = st; m.unknown = un;
  const Error e = EXEC(m, op3(op, 3, 1, 2));
  return {e, m};
}
void f8() {
  for (const std::uint32_t mode1 : {rnd32_0, rnd32_1, lab::v13::mode1_default}) {
    for (const Op op : {Op::fix_f32, Op::trunc_f32, Op::fix_by_f32, Op::trunc_by_f32}) {
      const bool by = op == Op::fix_by_f32 || op == Op::trunc_by_f32;
      const std::uint32_t s = by ? 1u : 0u;
      const std::uint32_t pos = by ? 0x4e800000u : 0x4f000000u;  // 2^31 (2^30 * 2^1)
      const std::uint32_t neg = pos | 0x80000000u;
      // Sticky old state: 0, 1, unknown.
      for (int old = 0; old < 3; ++old) {
        Status st{}, un{};
        if (old == 1) st.avs = st.ais = true;
        if (old == 2) un.avs = un.ais = true;
        const K stick_pos = old == 1 ? O : U;            // unknown unless already 1
        const K stick_neg = old == 0 ? Z : old == 1 ? O : U;  // unchanged
        Out o = cvt(op, pos, 0, s, mode1, st, un);
        MT13_ERR(o.e, Error::ok);
        MT13_CHECK(o.m.r[3] == 0xffffffffu);
        FLAG(o.m, az, Z); FLAG(o.m, an, Z); FLAG(o.m, av, O); FLAG(o.m, ai, O); FLAG(o.m, af, O);
        FLAG(o.m, ac, Z); FLAG(o.m, as, Z);
        FLAG(o.m, avs, stick_pos); FLAG(o.m, ais, stick_pos);
        FLAG(o.m, aos, Z);
        o = cvt(op, neg, 0, s, mode1, st, un);
        MT13_ERR(o.e, Error::ok);
        MT13_CHECK(o.m.r[3] == 0x80000000u);
        FLAG(o.m, az, Z); FLAG(o.m, an, O); FLAG(o.m, av, Z); FLAG(o.m, ai, Z); FLAG(o.m, af, O);
        FLAG(o.m, avs, stick_neg); FLAG(o.m, ais, stick_neg);
      }
      // Neighbours: 2^31 - 128 (normal, av = 0) and the next value up (rejected).
      Out o = cvt(op, (by ? 0x4e7fffffu : 0x4effffffu), 0, s, mode1);
      MT13_ERR(o.e, Error::ok);
      FLAG(o.m, av, Z); FLAG(o.m, ai, Z); FLAG(o.m, an, Z);
      MT13_ERR(cvt(op, pos + 1u, 0, s, mode1).e, Error::unsupported_number);
      MT13_ERR(cvt(op, neg + 1u, 0, s, mode1).e, Error::unsupported_number);
    }
  }
  // 40-bit 2^31 - 1/2 (OBS t3_fixfl edge_p): FIX -> +2^31 flags, TRUNC -> 2^31 - 1 (normal).
  Out o = cvt(Op::fix_f32, 0x4effffffu, 0xff, 0, rnd32_0);
  MT13_CHECK(o.e == Error::ok && o.m.r[3] == 0xffffffffu);
  FLAG(o.m, av, O); FLAG(o.m, ai, O); FLAG(o.m, an, Z);
  o = cvt(Op::trunc_f32, 0x4effffffu, 0xff, 0, rnd32_0);
  MT13_CHECK(o.e == Error::ok && o.m.r[3] == 0x7fffffffu);
  FLAG(o.m, av, Z); FLAG(o.m, ai, Z);
  o = cvt(Op::fix_f32, 0xceffffffu, 0xff, 0, rnd32_0);  // -(2^31 - 1/2) -> -2^31
  MT13_CHECK(o.e == Error::ok && o.m.r[3] == 0x80000000u);
  FLAG(o.m, av, Z); FLAG(o.m, ai, Z); FLAG(o.m, an, O);
}

// ---- F9 -0 product, F10 discarded overflowing product, F11 zero sums --------
void f9_f11() {
  // mul_f32: -5 * 0, 0 * -0.5, -2^31 * 0 -> -0 with mn = 1 (RND32 = 0).
  const std::uint32_t pairs[][2] = {{0xc0a00000u, 0u}, {0u, 0xbf000000u}, {0xcf000000u, 0u}, {0xbf800000u, 0u}};
  for (const auto& p : pairs) {
    for (const std::uint32_t mode1 : {rnd32_0, lab::v13::mode1_default}) {
      Machine m = machine(mode1);
      m.r[1] = p[0]; m.r[2] = p[1];
      MT13_ERR(EXEC(m, op3(Op::mul_f32, 3, 1, 2)), Error::ok);
      MT13_CHECK(m.r[3] == 0x80000000u && m.x[3] == 0u);
      FLAG(m, mn, O); FLAG(m, mv, Z); FLAG(m, mu, Z); FLAG(m, mi, Z);
    }
    Machine m = machine(rnd32_1);  // RND32 = 1: not lifted
    m.r[1] = p[0]; m.r[2] = p[1];
    MT13_ERR(EXEC(m, op3(Op::mul_f32, 3, 1, 2)), Error::unsupported_number);
  }
  // Positive zero product stays mn = 0; -0 operand stays rejected.
  {
    Machine m = machine();
    m.r[1] = 0x40a00000u; m.r[2] = 0u;
    MT13_ERR(EXEC(m, op3(Op::mul_f32, 3, 1, 2)), Error::ok);
    FLAG(m, mn, Z);
    m.r[2] = 0x80000000u;
    MT13_ERR(EXEC(m, op3(Op::mul_f32, 3, 1, 2)), Error::unsupported_number);
  }
  // Multiplier part of mf_mul_*: -1 * 0 written (rn != ra) and discarded (rn = ra).
  for (const Op op : {Op::mf_mul_add, Op::mf_mul_sub, Op::mf_mul_addsub}) {
    for (const unsigned rn : {1u, 8u}) {
      Machine m = machine();
      m.r[0] = 0xbf800000u; m.r[4] = 0u; m.r[8] = 0x3f800000u; m.r[12] = 0x3f800000u;
      MT13_ERR(EXEC(m, mf(op, rn, 8, 9, 0, 4, 8, 12)), Error::ok);
      if (rn == 1u) MT13_CHECK(m.r[1] == 0x80000000u);
      FLAG(m, mn, O); FLAG(m, mv, Z);
    }
  }
  // F10: discarded overflowing product, positive (both signs equal) vs negative.
  for (const Op op : {Op::mf_mul_add, Op::mf_mul_sub, Op::mf_mul_addsub}) {
    const std::vector<unsigned> rns = op == Op::mf_mul_addsub ? std::vector<unsigned>{8u, 9u} : std::vector<unsigned>{8u};
    for (const unsigned rn : rns) {
      for (const int sign : {0, 1, 2}) {  // ++, --, +- (negative)
        for (int old = 0; old < 3; ++old) {
          Machine m = machine();
          m.r[0] = (sign == 1 || sign == 2 ? 0x80000000u : 0u) | 0x7e967699u;
          m.r[4] = (sign == 1 ? 0x80000000u : 0u) | 0x7e967699u;
          m.r[8] = 0x3f800000u; m.r[12] = 0x3f800000u;
          if (old == 1) m.status.mvs = m.status.mus = m.status.mis = true;
          if (old == 2) m.unknown.mvs = m.unknown.mus = m.unknown.mis = true;
          MT13_ERR(EXEC(m, mf(op, rn, 8, 9, 0, 4, 8, 12)), Error::ok);
          const K keep = old == 0 ? Z : old == 1 ? O : U;
          const K stick = old == 1 ? O : U;
          if (sign != 2) {
            FLAG(m, mn, Z); FLAG(m, mv, O); FLAG(m, mu, Z); FLAG(m, mi, Z);
            FLAG(m, mvs, stick); FLAG(m, mus, keep); FLAG(m, mis, keep);
          } else {
            FLAG(m, mn, U); FLAG(m, mv, U); FLAG(m, mu, U); FLAG(m, mi, U);
            FLAG(m, mvs, stick); FLAG(m, mus, stick); FLAG(m, mis, stick);
          }
          FLAG(m, mos, Z);
          FLAG(m, af, O);
        }
      }
    }
    // Not discarded (rn != ra, rs): still rejected.
    Machine m = machine();
    m.r[0] = m.r[4] = 0x7e967699u;
    MT13_ERR(EXEC(m, mf(op, 1, 8, 9, 0, 4, 8, 12)), Error::unsupported_number);
    m.mode1 = rnd32_1;  // RND32 = 1: not lifted
    MT13_ERR(EXEC(m, mf(op, 8, 8, 9, 0, 4, 8, 12)), Error::unsupported_number);
  }
  // Ruling Q13-2: a negative discarded overflowing product keeps the v0.12 L8 rule in full:
  // mn mv mu mi unknown (also over known prior values), mvs mus mis unknown unless already 1
  // (mos untouched); both mixed-sign orders; mf_mul_addsub with rn = rs too.
  for (const Op op : {Op::mf_mul_add, Op::mf_mul_sub, Op::mf_mul_addsub}) {
    for (const unsigned rn : {8u, 9u}) {
      if (rn == 9u && op != Op::mf_mul_addsub) continue;
      for (const bool neg_x : {true, false}) {
        for (int old = 0; old < 3; ++old) {
          Machine m = machine();
          m.r[0] = (neg_x ? 0x80000000u : 0u) | 0x7e967699u;
          m.r[4] = (neg_x ? 0u : 0x80000000u) | 0x7e967699u;
          m.r[8] = 0x3f800000u; m.r[12] = 0x3f800000u;
          m.status.mn = m.status.mv = m.status.mu = m.status.mi = true;  // known before
          m.status.mos = true;
          if (old == 1) m.status.mvs = m.status.mus = m.status.mis = true;
          if (old == 2) m.unknown.mvs = m.unknown.mus = m.unknown.mis = true;
          MT13_ERR(EXEC(m, mf(op, rn, 8, 9, 0, 4, 8, 12)), Error::ok);
          const K stick = old == 1 ? O : U;
          FLAG(m, mn, U); FLAG(m, mv, U); FLAG(m, mu, U); FLAG(m, mi, U);
          FLAG(m, mvs, stick); FLAG(m, mus, stick); FLAG(m, mis, stick);
          FLAG(m, mos, O);
          MT13_CHECK(m.r[rn] == (rn == 8u ? (op == Op::mf_mul_sub ? 0u : 0x40000000u) : 0u));
        }
      }
    }
  }
  // F11: exact zero sums az = 1, an = 0 (OBS zsum, zsum_neg, zdiff).
  for (const auto& p : {std::array<std::uint32_t, 2>{0xc0a00000u, 0x40a00000u},
                        std::array<std::uint32_t, 2>{0x40a00000u, 0xc0a00000u}}) {
    Machine m = machine();
    m.r[1] = p[0]; m.r[2] = p[1];
    MT13_ERR(EXEC(m, op3(Op::add_f32, 3, 1, 2)), Error::ok);
    MT13_CHECK(m.r[3] == 0u);
    FLAG(m, az, O); FLAG(m, an, Z);
  }
}

// ---- The round 3 rows ---------------------------------------------------------
// One probe item: an instruction, or an output (ASTAT, STKY or a register's r).
struct Item {
  enum Kind { ins, astat, stky, reg } kind;
  Instruction i{};
  unsigned r = 0;
  std::uint32_t need = 0;  // fields[] mask that must be known at an ASTAT output
};
constexpr std::uint32_t bitf(unsigned k) { return 1u << k; }
constexpr std::uint32_t need_sh = bitf(19) | bitf(20) | bitf(21);
constexpr std::uint32_t need_alu = bitf(0) | bitf(1) | bitf(2) | bitf(3) | bitf(4) | bitf(5) | bitf(6);
constexpr std::uint32_t need_mul = bitf(7) | bitf(8) | bitf(9) | bitf(10);
Item I_(Instruction i) { Item t{Item::ins}; t.i = i; return t; }
Item A_(std::uint32_t need) { Item t{Item::astat}; t.need = need; return t; }
Item S_() { return Item{Item::stky}; }
Item R_(unsigned r) { Item t{Item::reg}; t.r = r; return t; }

std::vector<std::uint32_t> parse_got(const char* got) {  // "a/b;c/d;..." -> the I7 = 0 values
  std::vector<std::uint32_t> v;
  const char* p = got;
  while (*p != '\0') {
    v.push_back(static_cast<std::uint32_t>(std::strtoul(p, nullptr, 16)));
    p = std::strchr(p, ';');
    if (p == nullptr) break;
    ++p;
  }
  return v;
}

unsigned rows_run = 0, bits_compared = 0;
// Run a probe: inputs in registers (DM loads give x = 0), status unknown except
// the sticky bits given by a STKY at entry (stky_in, if >= 0).
void probe(unsigned line, const char* tag, Machine m, const std::vector<Item>& items, const char* got,
           long long stky_in) {
  const std::vector<std::uint32_t> want = parse_got(got);
  for (unsigned k = 0; k < 22; ++k) {
    m.status.*fields[k] = false;
    m.unknown.*fields[k] = true;
  }
  if (stky_in >= 0)
    for (const Bit& b : stky_bits) {
      m.unknown.*fields[b.field] = false;
      m.status.*fields[b.field] = ((static_cast<std::uint32_t>(stky_in) >> b.bit) & 1u) != 0u;
    }
  std::size_t o = 0;
  ++rows_run;
  for (const Item& it : items) {
    if (it.kind == Item::ins) {
      const Error e = EXEC(m, it.i);
      if (e != Error::ok) {
        std::fprintf(stderr, "FAIL line %u %s: op %u -> %s\n", line, tag, static_cast<unsigned>(it.i.op), name(e));
        ++failures;
        return;
      }
      continue;
    }
    if (o >= want.size()) {
      std::fprintf(stderr, "FAIL line %u %s: more outputs than the row\n", line, tag);
      ++failures;
      return;
    }
    const std::uint32_t w = want[o++];
    if (it.kind == Item::reg) {
      if (m.r[it.r] != w) {
        std::fprintf(stderr, "FAIL line %u %s out%zu: R%u = %08x, row %08x\n", line, tag, o - 1, it.r, m.r[it.r], w);
        ++failures;
      }
      continue;
    }
    const Bit* bits = it.kind == Item::astat ? astat_bits : stky_bits;
    const unsigned nb = it.kind == Item::astat ? 14u : 8u;
    for (unsigned b = 0; b < nb; ++b) {
      const unsigned f = bits[b].field;
      const bool obs = ((w >> bits[b].bit) & 1u) != 0u;
      if (m.unknown.*fields[f]) {
        if ((it.need & bitf(f)) != 0u) {
          std::fprintf(stderr, "FAIL line %u %s out%zu: %s unknown, row %d\n", line, tag, o - 1, field_names[f], obs);
          ++failures;
        }
        continue;
      }
      ++bits_compared;
      if (m.status.*fields[f] != obs) {
        std::fprintf(stderr, "FAIL line %u %s out%zu: %s = %d, row %d\n", line, tag, o - 1, field_names[f],
                     m.status.*fields[f], obs);
        ++failures;
      }
    }
  }
  if (o != want.size()) {
    std::fprintf(stderr, "FAIL line %u %s: %zu outputs, row has %zu\n", line, tag, o, want.size());
    ++failures;
  }
}

Instruction pass_r14() {
  Instruction i = op3(Op::pass_i32, 14, 14, 0);
  return i;
}
Instruction li(unsigned rn, std::uint32_t v) {
  Instruction i;
  i.op = Op::load_imm; i.rn = rn; i.imm = v;
  return i;
}

void rows_shfl() {
  // t3_shfl: x = R0, n = R1, z = R2; R14 = 1; PASS R14; ASTAT; LSHIFT R4; ASTAT; ASHIFT R5; ASTAT;
  // ROT R6; ASTAT; R2 = R2 OR LSHIFT; ASTAT; R4, R5, R6, R2.
  const std::vector<Item> items = {
      I_(li(14, 1)), I_(pass_r14()), A_(need_alu), I_(op3(Op::lshift_r, 4, 0, 1)), A_(need_alu | need_sh),
      I_(op3(Op::ashift_r, 5, 0, 1)), A_(need_alu | need_sh), I_(op3(Op::rot_r, 6, 0, 1)), A_(need_alu | need_sh),
      I_(op3(Op::or_lshift_r, 2, 0, 1)), A_(need_alu | need_sh), R_(4), R_(5), R_(6), R_(2)};
  struct Row { const char* tag; std::uint32_t x, n, z; const char* got; };
  const Row rows[] = {
      {"n0", 0x12345678u, 0x00000000u, 0x00000000u, "24600000/29600000;29600000/29600000;29600000/29600000;29600000/29600000;29600000/29600000;12345678/12345678;12345678/12345678;12345678/12345678;12345678/12345678"},
      {"n1", 0x80000001u, 0x00000001u, 0x00000000u, "29600000/29600000;29600800/29600800;29600800/29600800;29600000/29600000;29600800/29600800;00000002/00000002;00000002/00000002;00000003/00000003;00000002/00000002"},
      {"n4", 0x12345678u, 0x00000004u, 0x000000f0u, "29600000/29600000;29600800/29600800;29600800/29600800;29600000/29600000;29600800/29600800;23456780/23456780;23456780/23456780;23456781/23456781;234567f0/234567f0"},
      {"n31", 0x00000003u, 0x0000001fu, 0x00000000u, "29600000/29600000;29600800/29600800;29600800/29600800;29600000/29600000;29600800/29600800;80000000/80000000;80000000/80000000;80000001/80000001;80000000/80000000"},
      {"n32", 0x12345678u, 0x00000020u, 0x00000000u, "29600000/29600000;29601800/29601800;29601800/29601800;29600000/29600000;29601800/29601800;00000000/00000000;00000000/00000000;12345678/12345678;00000000/00000000"},
      {"n33", 0x12345678u, 0x00000021u, 0x00000000u, "29600000/29600000;29601800/29601800;29601800/29601800;29600000/29600000;29601800/29601800;00000000/00000000;00000000/00000000;2468acf0/2468acf0;00000000/00000000"},
      {"m1", 0x80000001u, 0xffffffffu, 0x00000000u, "29600000/29600000;29600000/29600000;29600000/29600000;29600000/29600000;29600000/29600000;40000000/40000000;c0000000/c0000000;c0000000/c0000000;40000000/40000000"},
      {"m31", 0x80000000u, 0xffffffe1u, 0x00000000u, "29600000/29600000;29600000/29600000;29600000/29600000;29600000/29600000;29600000/29600000;00000001/00000001;ffffffff/ffffffff;00000001/00000001;00000001/00000001"},
      {"m32", 0x80000000u, 0xffffffe0u, 0x00000000u, "29600000/29600000;29601000/29601000;29600000/29600000;29600000/29600000;29601000/29601000;00000000/00000000;ffffffff/ffffffff;80000000/80000000;00000000/00000000"},
      {"m40", 0xffffffffu, 0xffffffd8u, 0x00000000u, "29600000/29600000;29601000/29601000;29600000/29600000;29600000/29600000;29601000/29601000;00000000/00000000;ffffffff/ffffffff;ffffffff/ffffffff;00000000/00000000"},
      {"c100", 0x12345678u, 0x00000100u, 0x00000000u, "29600000/29600000;29601800/29601800;29601800/29601800;29600000/29600000;29601800/29601800;00000000/00000000;00000000/00000000;12345678/12345678;00000000/00000000"},
      {"orsz", 0x00000000u, 0x00000004u, 0x00ff0000u, "29600000/29600000;29601800/29601800;29601000/29601000;29601000/29601000;29600800/29600800;00000000/00000000;00000000/00000000;00000000/00000000;00ff0000/00ff0000"},
      {"x0", 0x00000000u, 0x00000001u, 0x00000000u, "29600000/29600000;29601800/29601800;29601000/29601000;29601000/29601000;29601800/29601800;00000000/00000000;00000000/00000000;00000000/00000000;00000000/00000000"},
      {"lost0", 0x40000000u, 0x00000001u, 0x00000000u, "29600000/29600000;29600800/29600800;29600800/29600800;29600000/29600000;29600800/29600800;80000000/80000000;80000000/80000000;80000000/80000000;80000000/80000000"},
      {"lost1", 0xc0000000u, 0x00000001u, 0x00000000u, "29600000/29600000;29600800/29600800;29600000/29600000;29600000/29600000;29600800/29600800;80000000/80000000;80000000/80000000;80000001/80000001;80000000/80000000"},
  };
  for (const Row& r : rows) {
    Machine m = machine(lab::v13::mode1_default);
    m.r[0] = r.x; m.r[1] = r.n; m.r[2] = r.z;
    probe(__LINE__, r.tag, m, items, r.got, -1);
  }
}

void rows_btfl() {
  // t3_btfl: x = R0, p = R1; PASS; BSET R2; BCLR R3; BTGL R4; BTST; R2, R3, R4.
  const std::vector<Item> items = {
      I_(li(14, 1)), I_(pass_r14()), A_(need_alu), I_(op3(Op::bset_r, 2, 0, 1)), A_(need_alu | need_sh),
      I_(op3(Op::bclr_r, 3, 0, 1)), A_(need_alu | need_sh), I_(op3(Op::btgl_r, 4, 0, 1)), A_(need_alu | need_sh),
      I_(op3(Op::btst_r, 0, 0, 1)), A_(need_alu | need_sh), R_(2), R_(3), R_(4)};
  struct Row { const char* tag; std::uint32_t x, p; const char* got; };
  const Row rows[] = {
      {"p0", 0x00000000u, 0x00000000u, "24600000/29600000;29600000/29600000;29601000/29601000;29600000/29600000;29601000/29601000;00000001/00000001;00000000/00000000;00000001/00000001"},
      {"p31", 0xffffffffu, 0x0000001fu, "29600000/29600000;29600000/29600000;29600000/29600000;29600000/29600000;29600000/29600000;ffffffff/ffffffff;7fffffff/7fffffff;7fffffff/7fffffff"},
      {"p32", 0x00000000u, 0x00000020u, "29600000/29600000;29601800/29601800;29601800/29601800;29601800/29601800;29601800/29601800;00000000/00000000;00000000/00000000;00000000/00000000"},
      {"p127", 0xffffffffu, 0x0000007fu, "14600000/29600000;29600800/29600800;29600800/29600800;29600800/29600800;29601800/29601800;ffffffff/ffffffff;ffffffff/ffffffff;ffffffff/ffffffff"},
      {"p128", 0x00000000u, 0x00000080u, "29600000/29600000;29601800/29601800;29601800/29601800;29601800/29601800;29601800/29601800;00000000/00000000;00000000/00000000;00000000/00000000"},
      {"p100", 0xffffffffu, 0x00000100u, "29600000/29600000;29600800/29600800;29600800/29600800;29600800/29600800;29601800/29601800;ffffffff/ffffffff;ffffffff/ffffffff;ffffffff/ffffffff"},
      {"pm1", 0x00000000u, 0xffffffffu, "29600000/29600000;29601800/29601800;29601800/29601800;29601800/29601800;29601800/29601800;00000000/00000000;00000000/00000000;00000000/00000000"},
      {"pm32", 0xffffffffu, 0xffffffe0u, "29600000/29600000;29600800/29600800;29600800/29600800;29600800/29600800;29601800/29601800;ffffffff/ffffffff;ffffffff/ffffffff;ffffffff/ffffffff"},
  };
  for (const Row& r : rows) {
    Machine m = machine(lab::v13::mode1_default);
    m.r[0] = r.x; m.r[1] = r.p;
    probe(__LINE__, r.tag, m, items, r.got, -1);
  }
}

void rows_fdfl() {
  // t3_fdfl: x = R0, y = R1, z = R7; PASS; FDEP R2; FDEP (SE) R3; FEXT R4; FEXT (SE) R5;
  // R7 = R7 OR FDEP; R2, R3, R4, R5, R7.
  const std::vector<Item> items = {
      I_(li(14, 1)), I_(pass_r14()), A_(need_alu), I_(op3(Op::fdep_r, 2, 0, 1)), A_(need_alu | need_sh),
      I_(op3(Op::fdep_se_r, 3, 0, 1)), A_(need_alu | need_sh), I_(op3(Op::fext_r, 4, 0, 1)), A_(need_alu | need_sh),
      I_(op3(Op::fext_se_r, 5, 0, 1)), A_(need_alu | need_sh), I_(op3(Op::or_fdep_r, 7, 0, 1)),
      A_(need_alu | need_sh), R_(2), R_(3), R_(4), R_(5), R_(7)};
  struct Row { const char* tag; std::uint32_t x, y, z; const char* got; };
  const Row rows[] = {
      {"in_204", 0xa5c3f00fu, 0x00000204u, 0x00000000u, "24600000/29600000;29600000/29600000;29600000/29600000;29601000/29601000;29601000/29601000;29600000/29600000;000000f0/000000f0;000000f0/000000f0;00000000/00000000;00000000/00000000;000000f0/000000f0"},
      {"len0", 0xa5c3f00fu, 0x00000004u, 0x0f000000u, "29600000/29600000;29601000/29601000;29601000/29601000;29601000/29601000;29601000/29601000;29600000/29600000;00000000/00000000;00000000/00000000;00000000/00000000;00000000/00000000;0f000000/0f000000"},
      {"len33", 0xa5c3f00fu, 0x00000840u, 0x00000000u, "29600000/29600000;29600800/29600800;29600800/29600800;29600800/29600800;29600800/29600800;29600800/29600800;a5c3f00f/a5c3f00f;a5c3f00f/a5c3f00f;a5c3f00f/a5c3f00f;a5c3f00f/a5c3f00f;a5c3f00f/a5c3f00f"},
      {"over_28_8", 0xa5c3f00fu, 0x0000021cu, 0x00000000u, "29600000/29600000;29600800/29600800;29600800/29600800;29600800/29600800;29600800/29600800;29600800/29600800;f0000000/f0000000;f0000000/f0000000;0000000a/0000000a;0000000a/0000000a;f0000000/f0000000"},
      {"over_63_1", 0xa5c3f00fu, 0x0000007fu, 0x00000000u, "29600000/29600000;29601800/29601800;29601800/29601800;29601800/29601800;29601800/29601800;29601800/29601800;00000000/00000000;00000000/00000000;00000000/00000000;00000000/00000000;00000000/00000000"},
      {"hi_1204", 0xa5c3f00fu, 0x00001204u, 0x00000000u, "29600000/29600000;29600000/29600000;29600000/29600000;29601000/29601000;29601000/29601000;29600000/29600000;000000f0/000000f0;000000f0/000000f0;00000000/00000000;00000000/00000000;000000f0/000000f0"},
      {"zero_or", 0x00000000u, 0x00000204u, 0x0f000000u, "29600000/29600000;29601000/29601000;29601000/29601000;29601000/29601000;29601000/29601000;29600000/29600000;00000000/00000000;00000000/00000000;00000000/00000000;00000000/00000000;0f000000/0f000000"},
  };
  for (const Row& r : rows) {
    Machine m = machine(lab::v13::mode1_default);
    m.r[0] = r.x; m.r[1] = r.y; m.r[7] = r.z;
    probe(__LINE__, r.tag, m, items, r.got, -1);
  }
}

void rows_fixfl() {
  // t3_fixfl: a = R0, b = F1; STKY; F2 = FLOAT R0; ASTAT; F3 = F2 + F1; ASTAT; R4 = FIX F3; ASTAT;
  // R5 = TRUNC F3; ASTAT; F6 = F2 * F1; ASTAT; STKY; R4, R5, R3, R6.
  const std::vector<Item> items = {
      S_(), I_(op3(Op::float_i32, 2, 0, 0)), A_(need_alu), I_(op3(Op::add_f32, 3, 2, 1)), A_(need_alu),
      I_(op3(Op::fix_f32, 4, 3, 0)), A_(need_alu), I_(op3(Op::trunc_f32, 5, 3, 0)), A_(need_alu),
      I_(op3(Op::mul_f32, 6, 2, 1)), A_(need_alu | need_mul), S_(), R_(4), R_(5), R_(3), R_(6)};
  struct Row { const char* tag; std::uint32_t a, b; const char* got; };
  const Row rows[] = {
      {"c_1000", 0x000003e8u, 0x3e800000u, "04000267/04000267;29600400/29600400;29600400/29600400;29600400/29600400;29600400/29600400;29600400/29600400;04000267/04000267;000003e8/000003e8;000003e8/000003e8;447a1000/447a1000;437a0000/437a0000"},
      {"edge_p", 0x7fffffffu, 0x3f000000u, "04000267/04000267;29600400/29600400;29600400/29600400;29600422/29600422;29600400/29600400;29600400/29600400;04000267/04000267;ffffffff/ffffffff;7fffffff/7fffffff;4effffff/4effffff;4e7fffff/4e7fffff"},
      {"over_p", 0x7fffffffu, 0x3f800000u, "04000267/04000267;29600400/29600400;29600400/29600400;29600422/29600422;29600422/29600422;29600422/29600422;04000267/04000267;ffffffff/ffffffff;ffffffff/ffffffff;4f000000/4f000000;4effffff/4effffff"},
      {"edge_n", 0x80000001u, 0xbf000000u, "04000267/04000267;29600404/29600404;29600404/29600404;29600404/29600404;29600404/29600404;29600404/29600404;04000267/04000267;80000000/80000000;80000001/80000001;ceffffff/ceffffff;4e7fffff/4e7fffff"},
      {"min", 0x80000000u, 0x00000000u, "04000267/04000267;29600404/29600404;29600404/29600404;29600404/29600404;29600404/29600404;29600444/29600444;04000267/04000267;80000000/80000000;80000000/80000000;cf000000/cf000000;80000000/80000000"},
      {"trunc_m0p5", 0x00000000u, 0xbf000000u, "04000267/04000267;29600401/29600401;29600404/29600404;29600401/29600401;29600401/29600401;29600441/29600441;04000267/04000267;00000000/00000000;00000000/00000000;bf000000/bf000000;80000000/80000000"},
      {"zsum", 0x00000005u, 0xc0a00000u, "04000267/04000267;29600400/29600400;29600401/29600401;29600401/29600401;29600401/29600401;29600441/29600441;04000267/04000267;00000000/00000000;00000000/00000000;00000000/00000000;c1c80000/c1c80000"},
      {"zsum_neg", 0xfffffffbu, 0x40a00000u, "04000267/04000267;29600404/29600404;29600401/29600401;29600401/29600401;29600401/29600401;29600441/29600441;04000267/04000267;00000000/00000000;00000000/00000000;00000000/00000000;c1c80000/c1c80000"},
      {"prod_neg0", 0xfffffffbu, 0x00000000u, "04000267/04000267;29600404/29600404;29600404/29600404;29600404/29600404;29600404/29600404;29600444/29600444;04000267/04000267;fffffffb/fffffffb;fffffffb/fffffffb;c0a00000/c0a00000;80000000/80000000"},
      {"prod_pos0", 0x00000005u, 0x00000000u, "04000267/04000267;29600400/29600400;29600400/29600400;29600400/29600400;29600400/29600400;29600400/29600400;04000267/04000267;00000005/00000005;00000005/00000005;40a00000/40a00000;00000000/00000000"},
      {"float_big", 0x01000003u, 0x3f800000u, "04000267/04000267;29600400/29600400;29600400/29600400;29600400/29600400;29600400/29600400;29600400/29600400;04000267/04000267;01000004/01000004;01000004/01000004;4b800002/4b800002;4b800001/4b800001"},
  };
  for (const Row& r : rows) {
    Machine m = machine(lab::v13::mode1_default);  // RND32 = 0
    m.r[0] = r.a; m.r[1] = r.b;
    probe(__LINE__, r.tag, m, items, r.got, 0x267);
  }
}

void rows_mffl() {
  // t3_mffl: F0, F4, F8, F12; STKY; F1 = F0 * F4, F2 = F8 + F12, F3 = F8 - F12; ASTAT;
  // F8 = F0 * F4, F8 = F8 + F12; ASTAT; STKY; R1, R2, R3, R8.
  const std::vector<Item> items = {
      S_(), I_(mf(Op::mf_mul_addsub, 1, 2, 3, 0, 4, 8, 12)), A_(need_alu | need_mul),
      I_(mf(Op::mf_mul_add, 8, 8, 0, 0, 4, 8, 12)), A_(need_alu | need_mul), S_(), R_(1), R_(2), R_(3), R_(8)};
  struct Row { const char* tag; std::uint32_t f0, f4, f8, f12; const char* got; };
  const Row rows[] = {
      {"mfor", 0x3f800000u, 0x3f800000u, 0xbf800000u, 0xc0000000u, "04000267/04000267;29600404/29600404;29600404/29600404;04000267/04000267;3f800000/3f800000;c0400000/c0400000;3f800000/3f800000;c0400000/c0400000"},
      {"c_pos", 0x40000000u, 0x40400000u, 0x3f800000u, 0x3f800000u, "04000267/04000267;29600401/29600401;29600400/29600400;04000267/04000267;40c00000/40c00000;40000000/40000000;00000000/00000000;40000000/40000000"},
      {"zdiff", 0x3f800000u, 0x3f800000u, 0x3f800000u, 0x3f800000u, "04000267/04000267;29600401/29600401;29600400/29600400;04000267/04000267;3f800000/3f800000;40000000/40000000;00000000/00000000;40000000/40000000"},
      {"prec_neg0", 0xbf800000u, 0x00000000u, 0x3f800000u, 0x3f800000u, "04000267/04000267;29600441/29600441;29600440/29600440;04000267/04000267;80000000/80000000;40000000/40000000;00000000/00000000;40000000/40000000"},
  };
  for (const Row& r : rows) {
    Machine m = machine(lab::v13::mode1_default);
    m.r[0] = r.f0; m.r[4] = r.f4; m.r[8] = r.f8; m.r[12] = r.f12;
    probe(__LINE__, r.tag, m, items, r.got, 0x267);
  }
  // prec_ovf: F0 = F4 = 0x7E967699. The first instruction's product is not discarded
  // (rn = 1): still unsupported_number (DOMAIN_V13 §1 "Not changed", one row, mv = 1).
  {
    Machine m = machine(lab::v13::mode1_default);
    m.r[0] = m.r[4] = 0x7e967699u; m.r[8] = m.r[12] = 0x3f800000u;
    MT13_ERR(EXEC(m, mf(Op::mf_mul_addsub, 1, 2, 3, 0, 4, 8, 12)), Error::unsupported_number);
    // The second instruction alone, every flag unknown before it (the record cannot
    // attribute MVS between the two products). Row: ASTAT 0x29600480, STKY end
    // 0x040002e7, F8 = 0x40000000.
    const std::vector<Item> second = {I_(mf(Op::mf_mul_add, 8, 8, 0, 0, 4, 8, 12)), A_(need_alu | need_mul), S_(),
                                      R_(8)};
    probe(__LINE__, "prec_ovf (second instruction)", m, second, "29600480/29600480;040002e7/040002e7;40000000/40000000",
          -1);
    // With the entry STKY (mvs = 0 known): mvs becomes unknown (F10), mus / mis stay 0.
    m.status = {}; m.unknown = {};
    m.status.avs = m.status.aos = m.status.aus = m.status.ais = m.status.mos = m.status.mis = true;  // 0x267
    MT13_ERR(EXEC(m, mf(Op::mf_mul_add, 8, 8, 0, 0, 4, 8, 12)), Error::ok);
    FLAG(m, mvs, U); FLAG(m, mus, Z); FLAG(m, mis, O);
    FLAG(m, mv, O); FLAG(m, mn, Z); FLAG(m, mu, Z); FLAG(m, mi, Z);
    MT13_CHECK(m.r[8] == 0x40000000u);
  }
}

}  // namespace

int main() {
  f1_f3();
  f4_f5();
  f6_f7();
  f8();
  f9_f11();
  rows_shfl();
  rows_btfl();
  rows_fdfl();
  rows_fixfl();
  rows_mffl();
  std::printf("round 3 rows run %u, known flag bits compared %u\n", rows_run, bits_compared);
  if (rows_run != 46u) {
    std::fprintf(stderr, "FAIL: expected 46 row runs\n");
    ++failures;
  }
  return finish("machine.v13.flags");
}
