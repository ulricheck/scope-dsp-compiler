// machine.v14.flags: DOMAIN_V14 §1 flag rules G1-G3 on both sides of every
// boundary, the cases that stay as v0.13, and a sample of the T3 round 4 rows
// with the known values recorded in DOMAIN_V14 §1's evidence column (OBS,
// t4_shz, t4_ashi, t4_mvneg / t4_mvd, t4_zsum; the values are copied from DOMAIN_V14.md,
// not from any oracle file). Hand-derived expectations; the sv reference is
// 64-bit integer arithmetic (s32(x) * 2^n outside [-2^31, 2^31)), independent
// of the machine's shift-and-shift-back test. Every call goes through EXEC14
// (atomicity on error, canonical result), and every case is also run through
// lab::v13 to confirm the v0.13 value it replaces.
#include "check_v13.hpp"
#include "lab/contract_v14.hpp"

#include <vector>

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

Error exec14(Machine& m, const Instruction& ins, unsigned line) {
  const Machine before = m;
  const Error e = lab::v14::execute(m, ins);
  if (e != Error::ok && !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: machine changed on error %s\n", line, name(e));
    ++failures;
  }
  if (e == Error::ok && !canonical(m)) {
    std::fprintf(stderr, "FAIL line %u: result not canonical\n", line);
    ++failures;
  }
  return e;
}
#define EXEC14(m, ins) exec14((m), (ins), unsigned{__LINE__})

// Independent sv reference (DOMAIN_V14 G1, G2 = F1).
bool sv_ref(std::uint32_t x, std::int64_t n) {
  if (n <= 0) return false;
  if (n >= 32) return x != 0u;
  const std::int64_t p = static_cast<std::int64_t>(static_cast<std::int32_t>(x)) * (std::int64_t{1} << n);
  return p < -(std::int64_t{1} << 31) || p >= (std::int64_t{1} << 31);
}
// Independent value reference: bit by bit (as machine.v13.brute).
std::uint32_t ashift_ref(std::uint32_t x, std::int64_t n) {
  std::uint32_t v = 0;
  for (int i = 0; i < 32; ++i) {
    const std::int64_t s = i - n;
    unsigned b = 0;
    if (s >= 0 && s < 32) b = (x >> static_cast<unsigned>(s)) & 1u;
    else if (s >= 32) b = x >> 31;
    v |= b << static_cast<unsigned>(i);
  }
  return v;
}

bool is_imm(Op op) { return op == Op::ashift_i || op == Op::or_ashift_i; }
bool is_or(Op op) { return op == Op::or_ashift_r || op == Op::or_ashift_i; }

// R3 = [R3 OR] ASHIFT R1 BY R2 (or BY imm). rn = 1 makes Rn the operand too.
// Checks value, sv (v0.14 known), sz, ss; v13 the same value and sv as v0.13 gave.
void check_shift(unsigned line, Op op, std::uint32_t x, std::int64_t n, std::uint32_t z, unsigned rn = 3u) {
  Machine m = machine(lab::v13::mode1_default);
  for (bool Status::* f : fields) m.unknown.*f = true;  // every flag unknown before: sv must become known
  m.r[1] = x; m.r[2] = static_cast<std::uint32_t>(n); m.r[3] = z;
  Instruction i = op3(op, rn, 1, 2);
  if (is_imm(op)) i.imm = static_cast<std::uint32_t>(n) & 0xfffu;
  const Machine before = m;
  const Error e = EXEC14(m, i);
  const std::uint32_t old = rn == 1u ? x : z;
  const std::uint32_t want = ashift_ref(x, n) | (is_or(op) ? old : 0u);
  const K sv = sv_ref(x, n) ? O : Z;
  if (e != Error::ok || m.r[rn] != want || state(m, &Status::sv) != sv) {
    std::fprintf(stderr, "FAIL line %u: op %u x %08x n %lld z %08x rn %u: %s r %08x sv %s; want %08x sv %s\n", line,
                 static_cast<unsigned>(op), x, static_cast<long long>(n), z, rn, name(e), m.r[rn],
                 kname(state(m, &Status::sv)), want, kname(sv));
    ++failures;
    return;
  }
  expect(line, m, &Status::sz, want == 0u ? O : Z, "sz");
  expect(line, m, &Status::ss, Z, "ss");
  // Only Rn, sv, sz, ss change.
  Machine t = before;
  t.r[rn] = want; t.x[rn] = 0u;
  t.status.sv = sv == O; t.unknown.sv = false;
  t.status.sz = want == 0u; t.unknown.sz = false;
  t.status.ss = false; t.unknown.ss = false;
  if (!(t == m)) {
    std::fprintf(stderr, "FAIL line %u: other state changed\n", line);
    ++failures;
  }
  // v0.13 on the same case: same value and error; sv as v0.13 (A13-1, A13-2, F1).
  Machine b = before;
  const Error e13 = lab::v13::execute(b, i);
  K sv13 = sv;
  if (is_imm(op) && n > 0) sv13 = U;                                  // F2i (A13-2)
  if (op == Op::or_ashift_r && (n > 0 || n <= -32)) sv13 = U;          // F2, A13-1
  if (e13 != Error::ok || b.r[rn] != want || state(b, &Status::sv) != sv13) {
    std::fprintf(stderr, "FAIL line %u: v13 %s r %08x sv %s; want %08x sv %s\n", line, name(e13), b.r[rn],
                 kname(state(b, &Status::sv)), want, kname(sv13));
    ++failures;
  }
}
#define SHIFT(op, x, n, z) check_shift(__LINE__, Op::op, (x), (n), (z))

// ---- G1 / G2 ---------------------------------------------------------------------
void g1_g2() {
  const Op all[] = {Op::ashift_r, Op::or_ashift_r, Op::ashift_i, Op::or_ashift_i};
  const std::uint32_t zs[] = {0u, 0x00f00f01u, 0xffffffffu};
  for (const Op op : all) {
    const std::vector<std::uint32_t> zlist = is_or(op) ? std::vector<std::uint32_t>(std::begin(zs), std::end(zs))
                                                       : std::vector<std::uint32_t>{0u, 0x5a5a5a5au};
    for (const std::uint32_t z : zlist) {
      // Overflow boundary for n = 1, 2, 30, 31: x just inside / just outside, both signs.
      for (const std::int64_t n : {1, 2, 30, 31}) {
        const std::int64_t lim = std::int64_t{1} << (31 - n);  // inside: [-lim, lim)
        const std::int64_t xs[] = {lim - 1, lim, -lim, -lim - 1, 0, 1, -1};
        for (const std::int64_t xv : xs) {
          const std::uint32_t x = static_cast<std::uint32_t>(static_cast<std::int32_t>(xv));
          check_shift(__LINE__, op, x, n, z);
          if (is_or(op)) check_shift(__LINE__, op, x, n, z, 1u);  // Rn = Rx: sv from x only
        }
        // Sanity of the reference at the boundary.
        MT13_CHECK(!sv_ref(static_cast<std::uint32_t>(lim - 1), n) && sv_ref(static_cast<std::uint32_t>(lim), n));
        MT13_CHECK(!sv_ref(static_cast<std::uint32_t>(static_cast<std::int32_t>(-lim)), n) &&
                   sv_ref(static_cast<std::uint32_t>(static_cast<std::int32_t>(-lim - 1)), n));
      }
      // n = 0, n < 0 (sv = 0).
      for (const std::int64_t n : {0, -1, -2, -30, -31})
        for (const std::uint32_t x : {0u, 1u, 0x7fffffffu, 0x80000000u, 0xffffffffu, 0x12345678u})
          check_shift(__LINE__, op, x, n, z);
      if (!is_imm(op)) {
        // n >= 32: sv iff x != 0; n <= -32: sv = 0.
        for (const std::int64_t n : {32, 33, 63, 64, 256, 0x7fffffff, -32, -33, -40, -256, -2147483647 - 1})
          for (const std::uint32_t x : {0u, 1u, 0x40000000u, 0x80000000u, 0xffffffffu, 0x87654321u})
            check_shift(__LINE__, op, x, n, z);
      }
    }
  }
  // *_i outside the V10 count range: still unsupported_number (as v0.13), Machine unchanged.
  for (const Op op : {Op::ashift_i, Op::or_ashift_i}) {
    for (const std::uint32_t imm : {32u, 0x7fu, 0xfe0u, 0xf80u}) {
      Machine m = machine();
      Instruction i = op3(op, 3, 1, 0);
      i.imm = imm;
      MT13_ERR(EXEC14(m, i), Error::unsupported_number);
      Machine b = machine();
      MT13_ERR(lab::v13::execute(b, i), Error::unsupported_number);
    }
  }
  // lshift / rot unchanged.
  {
    Machine m = machine();
    m.r[1] = 0u; m.r[2] = 32u;
    MT13_ERR(EXEC14(m, op3(Op::lshift_r, 3, 1, 2)), Error::ok);
    FLAG(m, sv, O);  // F3 OBS z32: lshift_r 0 BY 32 -> sv = 1
    m.r[1] = 0x80000001u; m.r[2] = 1u;
    MT13_ERR(EXEC14(m, op3(Op::rot_r, 3, 1, 2)), Error::ok);
    FLAG(m, sv, Z);
    Instruction i = op3(Op::lshift_i, 3, 1, 0);
    i.imm = 31u;
    MT13_ERR(EXEC14(m, i), Error::ok);
    FLAG(m, sv, O);
  }
}

// ---- G3 (as amended: mvs = 1) ------------------------------------------------------------------------
constexpr std::uint32_t big = 0x7e967699u;  // 1e38 (float32)
constexpr std::uint32_t one = 0x3f800000u;

void g3() {
  for (const Op op : {Op::mf_mul_add, Op::mf_mul_sub, Op::mf_mul_addsub}) {
    const std::vector<unsigned> rns = op == Op::mf_mul_addsub ? std::vector<unsigned>{8u, 9u} : std::vector<unsigned>{8u};
    for (const unsigned rn : rns) {
      for (int sign = 0; sign < 4; ++sign) {  // ++, --, +-, -+
        const bool sx = sign == 1 || sign == 3, sy = sign == 1 || sign == 2;
        const bool neg = sx != sy;
        for (unsigned old = 0; old < 27; ++old) {  // mvs, mus, mis before: each 0, 1 or unknown
          for (const bool flags_unknown : {false, true}) {
            Machine m = machine();
            m.r[0] = (sx ? 0x80000000u : 0u) | big;
            m.r[4] = (sy ? 0x80000000u : 0u) | big;
            m.r[8] = one; m.r[12] = one;
            const unsigned sk[3] = {old % 3u, (old / 3u) % 3u, old / 9u};
            bool Status::* const st[3] = {&Status::mvs, &Status::mus, &Status::mis};
            for (unsigned k = 0; k < 3; ++k) {
              m.status.*st[k] = sk[k] == 1u;
              m.unknown.*st[k] = sk[k] == 2u;
            }
            if (flags_unknown) m.unknown.mn = m.unknown.mv = m.unknown.mu = m.unknown.mi = true;
            const Machine before = m;
            const Instruction ins = mf(op, rn, 8, 9, 0, 4, 8, 12);
            MT13_ERR(EXEC14(m, ins), Error::ok);
            auto keep = [](unsigned v) { return v == 0u ? Z : v == 1u ? O : U; };
            auto stick = [](unsigned v) { return v == 1u ? O : U; };
            FLAG(m, mn, neg ? O : Z); FLAG(m, mv, O); FLAG(m, mu, Z); FLAG(m, mi, Z);
            FLAG(m, mvs, O);  // G3 amended: mvs = 1 for either sign, whatever it was
            expect(__LINE__, m, &Status::mus, keep(sk[1]), "mus");
            expect(__LINE__, m, &Status::mis, keep(sk[2]), "mis");
            FLAG(m, mos, Z);
            MT13_CHECK(m.r[8] == (op == Op::mf_mul_sub ? 0u : 0x40000000u));  // 1 -/+ 1 (the product is discarded)
            // v0.13: identical except mvs (unknown unless 1) and, when negative, mn mv mu mi (unknown) and
            // mus / mis (unknown unless 1).
            Machine b = before;
            MT13_ERR(lab::v13::execute(b, ins), Error::ok);
            expect(__LINE__, b, &Status::mvs, stick(sk[0]), "v13 mvs");
            Machine t = m;
            t.status.mvs = b.status.mvs; t.unknown.mvs = b.unknown.mvs;
            if (neg) {
              FLAG(b, mn, U); FLAG(b, mv, U); FLAG(b, mu, U); FLAG(b, mi, U);
              expect(__LINE__, b, &Status::mus, stick(sk[1]), "v13 mus");
              expect(__LINE__, b, &Status::mis, stick(sk[2]), "v13 mis");
              for (bool Status::* f : {&Status::mn, &Status::mv, &Status::mu, &Status::mi, &Status::mus, &Status::mis}) {
                t.status.*f = b.status.*f; t.unknown.*f = b.unknown.*f;
              }
            }
            MT13_CHECK(t == b);
          }
        }
      }
    }
    // Written overflowing product (rn != ra, rs): unsupported_number in v14 as in v13, both signs.
    for (const std::uint32_t sx : {0u, 0x80000000u}) {
      Machine m = machine();
      m.r[0] = sx | big; m.r[4] = big;
      MT13_ERR(EXEC14(m, mf(op, 1, 8, 9, 0, 4, 8, 12)), Error::unsupported_number);
      // RND32 = 1: L8 not lifted, even when discarded.
      Machine k = machine(rnd32_1);
      k.r[0] = sx | big; k.r[4] = big;
      MT13_ERR(EXEC14(k, mf(op, 8, 8, 9, 0, 4, 8, 12)), Error::unsupported_number);
    }
    // Non-overflowing products, both signs, written and discarded: mn = sign, mv = mu = mi = 0.
    for (const std::uint32_t sx : {0u, 0x80000000u}) {
      for (const unsigned rn : {1u, 8u}) {
        Machine m = machine();
        m.r[0] = sx | 0x40400000u; m.r[4] = 0x40000000u;  // +-3 * 2
        m.r[8] = one; m.r[12] = one;
        const Machine before = m;
        const Instruction ins = mf(op, rn, 8, 9, 0, 4, 8, 12);
        MT13_ERR(EXEC14(m, ins), Error::ok);
        FLAG(m, mn, sx != 0u ? O : Z); FLAG(m, mv, Z); FLAG(m, mu, Z); FLAG(m, mi, Z);
        Machine b = before;
        MT13_ERR(lab::v13::execute(b, ins), Error::ok);
        MT13_CHECK(m == b);
        if (rn == 1u) MT13_CHECK(m.r[1] == (sx | 0x40c00000u));
      }
    }
  }
  // mul_f32 overflow: written, unsupported_number (DOMAIN_V14 §3).
  for (const std::uint32_t sx : {0u, 0x80000000u}) {
    Machine m = machine();
    m.r[1] = sx | big; m.r[2] = big;
    MT13_ERR(EXEC14(m, op3(Op::mul_f32, 3, 1, 2)), Error::unsupported_number);
  }
}

// ---- T3 round 4 sample (DOMAIN_V14 §1 evidence column) -----------------------
void t3r4() {
  // t4_shz (G1, or_ashift_r x . n): sv as recorded.
  struct S { std::uint32_t x; std::int32_t n; K sv; };
  const S shz[] = {{0x87654321u, 32, O}, {0x40000000u, 1, O},  {3u, 31, O},         {0xc0000000u, 1, Z},
                   {0u, 4, Z},           {0u, 32, Z},          {0u, 33, Z},         {0u, 256, Z},
                   {0u, -32, Z},         {0x80000000u, -32, Z}, {0xffffffffu, -40, Z}, {0x80000000u, -31, Z}};
  for (const S& c : shz) {
    for (const std::uint32_t z : {0u, 0x0f0f0000u}) {
      Machine m = machine(lab::v13::mode1_default);
      m.r[1] = c.x; m.r[2] = static_cast<std::uint32_t>(c.n); m.r[3] = z;
      MT13_ERR(EXEC14(m, op3(Op::or_ashift_r, 3, 1, 2)), Error::ok);
      if (state(m, &Status::sv) != c.sv) {
        std::fprintf(stderr, "FAIL t4_shz x %08x n %d z %08x: sv %s want %s\n", c.x, c.n, z,
                     kname(state(m, &Status::sv)), kname(c.sv));
        ++failures;
      }
    }
  }
  // t4_shz z32 / z33 / z256 (F1, F3 for x = 0, n >= 32): ashift_r -> 0, lshift_r -> 1.
  for (const std::uint32_t n : {32u, 33u, 256u}) {
    Machine m = machine(lab::v13::mode1_default);
    m.r[1] = 0u; m.r[2] = n;
    MT13_ERR(EXEC14(m, op3(Op::ashift_r, 3, 1, 2)), Error::ok);
    FLAG(m, sv, Z);
    MT13_ERR(EXEC14(m, op3(Op::lshift_r, 3, 1, 2)), Error::ok);
    FLAG(m, sv, O);
  }
  // t4_ashi (G2): ashift_i n = 1, 4, 31 and or_ashift_i n = 1, for the recorded x set; both sv values occur
  // for every count.
  const std::uint32_t xs[] = {0u, 1u, 3u, 0x40000000u, 0xc0000000u, 0x80000001u, 0x12345678u, 0xffffffffu};
  struct A { Op op; std::int32_t n; };
  for (const A a : {A{Op::ashift_i, 1}, A{Op::ashift_i, 4}, A{Op::ashift_i, 31}, A{Op::or_ashift_i, 1}}) {
    unsigned ones = 0, zeros = 0;
    for (const std::uint32_t x : xs) {
      check_shift(__LINE__, a.op, x, a.n, 0u);
      (sv_ref(x, a.n) ? ones : zeros)++;
    }
    MT13_CHECK(ones > 0u && zeros > 0u);
  }
  // Hand-checked t4_ashi points: 0x40000000 << 1 overflows, 0xc0000000 << 1 does not, 3 << 31 overflows,
  // 0xffffffff << 31 does not (-1 * 2^31 = -2^31).
  struct P { Op op; std::uint32_t x; std::int32_t n; K sv; };
  for (const P p : {P{Op::ashift_i, 0x40000000u, 1, O}, P{Op::ashift_i, 0xc0000000u, 1, Z},
                    P{Op::ashift_i, 3u, 31, O}, P{Op::ashift_i, 0xffffffffu, 31, Z}, P{Op::ashift_i, 1u, 31, O},
                    P{Op::ashift_i, 0x12345678u, 4, O}, P{Op::ashift_i, 0x80000001u, 1, O},
                    P{Op::ashift_i, 0u, 31, Z}, P{Op::or_ashift_i, 0x40000000u, 1, O},
                    P{Op::or_ashift_i, 0xffffffffu, 1, Z}}) {
    Machine m = machine(lab::v13::mode1_default);
    m.r[1] = p.x; m.r[3] = 0x10u;
    Instruction i = op3(p.op, 3, 1, 0);
    i.imm = static_cast<std::uint32_t>(p.n) & 0xfffu;
    MT13_ERR(EXEC14(m, i), Error::ok);
    if (state(m, &Status::sv) != p.sv) {
      std::fprintf(stderr, "FAIL t4_ashi op %u x %08x n %d: sv %s want %s\n", static_cast<unsigned>(p.op), p.x, p.n,
                   kname(state(m, &Status::sv)), kname(p.sv));
      ++failures;
    }
  }
  // t4_mvneg / t4_mvd (G3): F8 = F0 * F4, F8 = F8 + F12 (mf_mul_add rn = ra = 8), from STKY = 0.
  struct M { std::uint32_t a, b; K mn; };
  for (const M c : {M{big, 0x80000000u | big, O}, M{0x80000000u | big, big, O}, M{big, big, Z},
                    M{0x80000000u | big, 0x80000000u | big, Z}}) {
    Machine m = machine(rnd32_0);
    m.r[0] = c.a; m.r[4] = c.b; m.r[8] = one; m.r[12] = 0x40000000u;
    MT13_ERR(EXEC14(m, mf(Op::mf_mul_add, 8, 8, 0, 0, 4, 8, 12)), Error::ok);
    FLAG(m, mn, c.mn); FLAG(m, mv, O); FLAG(m, mu, Z); FLAG(m, mi, Z);
    FLAG(m, mvs, O); FLAG(m, mus, Z); FLAG(m, mis, Z);  // t4_mvd: STKY mvs = 0 before -> 1; MUS, MIS stay 0
    MT13_CHECK(m.r[8] == 0x40400000u && m.x[8] == 0u);  // 1 + 2
  }
  // t4_zsum (F11, evidence only): x - x at +-1.5, +-2^-126, 1e30, and 0 + 0 -> +0, az = 1, an = 0.
  for (const std::uint32_t x : {0x3fc00000u, 0xbfc00000u, 0x00800000u, 0x80800000u, 0x7149f2cau}) {
    Machine m = machine(rnd32_0);
    m.r[1] = x; m.r[2] = x;
    MT13_ERR(EXEC14(m, op3(Op::sub_f32, 3, 1, 2)), Error::ok);
    MT13_CHECK(m.r[3] == 0u && m.x[3] == 0u);
    FLAG(m, az, O); FLAG(m, an, Z);
  }
  {
    Machine m = machine(rnd32_0);
    m.r[1] = 0u; m.r[2] = 0u;
    MT13_ERR(EXEC14(m, op3(Op::add_f32, 3, 1, 2)), Error::ok);
    MT13_CHECK(m.r[3] == 0u);
    FLAG(m, az, O); FLAG(m, an, Z);
  }
}

}  // namespace

int main() {
  g1_g2();
  g3();
  t3r4();
  return finish("machine.v14.flags");
}
