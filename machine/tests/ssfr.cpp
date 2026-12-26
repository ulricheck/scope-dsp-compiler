// machine.v2.ssfr: hand-computed Rn = Rx * Ry (SSFR) cases (DOMAIN_V2).
// Each expected value was derived by hand: M = 2*x*y, T = M >> 32, F = M mod 2^32.
#include "check_v2.hpp"

using namespace mt2;

namespace {

struct Case { std::uint32_t x, y; Error want; std::uint32_t r; const char* why; };

void run_case(const Case& c, unsigned line) {
  for (int sticky = 0; sticky < 2; ++sticky) {
    for (int order = 0; order < 2; ++order) {
      Machine m = sentinel_machine();
      const bool s = sticky != 0;
      m.status = {!s, s, !s, s, s, s, s, s};  // ASTAT bits arbitrary, sticky all s
      m.r[3] = order ? c.y : c.x;
      m.r[9] = order ? c.x : c.y;
      const Machine before = m;
      const Error e = exec_atomic(m, mul(Op::mul_ssfr, 5, 3, 9), line);
      if (e != c.want) {
        std::fprintf(stderr, "FAIL line %u (%s): %08x*%08x got %s want %s\n", line, c.why, c.x,
                     c.y, name(e), name(c.want));
        ++failures;
        continue;
      }
      if (e != Error::ok) continue;  // identity checked by exec_atomic
      Machine expect = before;
      expect.r[5] = c.r;
      expect.status.mn = (c.r & 0x80000000u) != 0u;
      expect.status.mv = expect.status.mu = expect.status.mi = false;
      if (!same(m, expect)) {
        std::fprintf(stderr, "FAIL line %u (%s): r5=%08x want %08x mn=%d mv%d mu%d mi%d "
                     "sticky %d%d%d%d\n", line, c.why, m.r[5], c.r, m.status.mn, m.status.mv,
                     m.status.mu, m.status.mi, m.status.mos, m.status.mvs, m.status.mus,
                     m.status.mis);
        ++failures;
      }
    }
  }
}

}  // namespace

int main() {
  const Error ok = Error::ok, un = Error::unsupported_number;
  const Case cases[] = {
      {0x40000000u, 0x40000000u, ok, 0x20000000u, "0.5*0.5 = 0.25 exact"},
      {0x80000000u, 0x40000000u, ok, 0xc0000000u, "-1*0.5 = -0.5"},
      {0x80000000u, 0xc0000000u, ok, 0x40000000u, "-1*-0.5 = 0.5"},
      {0x7fffffffu, 0x7fffffffu, ok, 0x7ffffffeu, "(1-2^-31)^2: T=2^31-2 F=2 round down"},
      {0x80000000u, 0x80000001u, ok, 0x7fffffffu, "max positive: M=2^63-2^32"},
      {0x80000000u, 0x7fffffffu, ok, 0x80000001u, "most negative: M=-2^63+2^32"},
      {0x80000001u, 0x80000001u, ok, 0x7ffffffeu, "(-1+2^-31)^2 = (1-2^-31)^2"},
      {0x00000007u, 0x20000000u, ok, 0x00000002u, "M=7*2^30: T=1 F=0xC0000000 round up"},
      {0x00000005u, 0x20000000u, ok, 0x00000001u, "M=5*2^30: T=1 F=0x40000000 round down"},
      {0xfffffff9u, 0x20000000u, ok, 0xfffffffeu, "M=-7*2^30: T=-2 F=2^30 -> -2"},
      {0xfffffffbu, 0x20000000u, ok, 0xffffffffu, "M=-5*2^30: T=-2 F=3*2^30 -> -1 (round up)"},
      {0x00010000u, 0x00008000u, ok, 0x00000001u, "M=2^32 exactly: T=1 F=0"},
      {0xffff0000u, 0x00008000u, ok, 0xffffffffu, "M=-2^32: T=-1 F=0 not MU region"},
      {0x00000000u, 0x80000000u, ok, 0x00000000u, "0*-1 = 0, MN=0"},
      {0x00000000u, 0x00000000u, ok, 0x00000000u, "0*0"},
      {0x7fffffffu, 0x00000002u, ok, 0x00000002u, "M=4*(2^31-1): T=1 F=2^32-4 round up"},
      {0x12345678u, 0x40000000u, ok, 0x091a2b3cu, "x*0.5 exact"},
      // exclusions
      {0x80000000u, 0x80000000u, un, 0, "(a) -1*-1"},
      {0x00000003u, 0x40000000u, un, 0, "(b) tie M=3*2^31"},
      {0xfffffffdu, 0x40000000u, un, 0, "(b) negative tie M=-3*2^31 (T=-2 F=2^31)"},
      {0x40000000u, 0x7fffffffu, un, 0, "(b) tie 0.5*(1-2^-31): F=2^31"},
      {0x00008000u, 0x00008000u, un, 0, "(b)/(c) M=2^31: T=0 F=2^31"},
      {0x00000001u, 0x00000001u, un, 0, "(c) M=2: T=0 F=2"},
      {0xffffffffu, 0x00000001u, un, 0, "(c) M=-2: T=-1 F=2^32-2"},
      {0x0000ffffu, 0x00008000u, un, 0, "(c) M=2^32-2^16: T=0"},
      {0xffff0001u, 0x00008000u, un, 0, "(c) M=-2^32+2^16: T=-1"},
      {0x7fffffffu, 0x00000001u, un, 0, "(c) M=2^32-2: T=0"},
  };
  for (const Case& c : cases) run_case(c, __LINE__);

  // Aliasing: rn == rx == ry (squaring in place).
  {
    Machine m = sentinel_machine();
    m.r[4] = 0x7fffffffu;
    MT_ERR(exec_atomic(m, mul(Op::mul_ssfr, 4, 4, 4), __LINE__), Error::ok);
    MT_CHECK(m.r[4] == 0x7ffffffeu);
  }
  // MR registers: the Rn= form does not write MR (TR p. B-54); Machine has no MR, so
  // nothing but rn and ASTAT may change; checked above via full-machine equality.
  // Precedence: bad_register beats unsupported_number; unsupported beats both.
  {
    Machine m = sentinel_machine();
    m.r[0] = m.r[1] = 0x80000000u;
    MT_ERR(exec_atomic(m, mul(Op::mul_ssfr, 16, 0, 1), __LINE__), Error::bad_register);
    MT_ERR(exec_atomic(m, mul(Op::mul_ssfr, 2, 0, 16), __LINE__), Error::bad_register);
    MT_ERR(exec_atomic(m, mul(Op::mul_ssfr, 2, 0xffffffffu, 1), __LINE__), Error::bad_register);
    Instruction d = mul(Op::mul_ssfr, 16, 0, 1);
    d.delayed = true;
    MT_ERR(exec_atomic(m, d, __LINE__), Error::unsupported);
    MT_ERR(exec_atomic(m, mul(Op::mul_ssfr, 2, 0, 1), __LINE__), Error::unsupported_number);
  }
  return finish("machine.v2.ssfr");
}
