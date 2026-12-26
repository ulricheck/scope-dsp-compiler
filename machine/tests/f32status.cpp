// machine.v2.f32status: Fn = Fx * Fy under contract v0.2 (domain = v0.1, plus status).
#include "check_v2.hpp"

using namespace mt2;

namespace {

void expect(std::uint32_t x, std::uint32_t y, Error want, std::uint32_t bits, unsigned line) {
  for (int sticky = 0; sticky < 2; ++sticky) {
    Machine m = sentinel_machine();
    const bool s = sticky != 0;
    m.status = {!s, true, true, true, s, s, s, s};
    m.r[1] = x;
    m.r[2] = y;
    const Machine before = m;
    const Error e = exec_atomic(m, mul(Op::mul_f32, 0, 1, 2), line);
    if (e != want) {
      std::fprintf(stderr, "FAIL line %u: %08x*%08x got %s want %s\n", line, x, y, name(e), name(want));
      ++failures;
      continue;
    }
    if (e != Error::ok) continue;
    Machine ex = before;
    ex.r[0] = bits;
    ex.status.mn = (bits >> 31) != 0u;
    ex.status.mv = ex.status.mu = ex.status.mi = false;
    if (!same(m, ex)) {
      std::fprintf(stderr, "FAIL line %u: %08x*%08x r0=%08x mn=%d\n", line, x, y, m.r[0], m.status.mn);
      ++failures;
    }
  }
}

}  // namespace

int main() {
  const Error ok = Error::ok, un = Error::unsupported_number;
  expect(0x3f800000u, 0x3f000000u, ok, 0x3f000000u, __LINE__);  // 1*0.5
  expect(0xbf800000u, 0x3f000000u, ok, 0xbf000000u, __LINE__);  // -1*0.5 -> MN=1
  expect(0xbf800000u, 0xbfc00000u, ok, 0x3fc00000u, __LINE__);  // -1*-1.5 -> MN=0
  expect(0x3fc00000u, 0x3fc00000u, ok, 0x40100000u, __LINE__);  // 1.5^2
  expect(0x00000000u, 0x3f800000u, ok, 0x00000000u, __LINE__);  // +0*+1 -> +0, MN=0
  expect(0x00000000u, 0x00000000u, ok, 0x00000000u, __LINE__);
  expect(0x7f7fffffu, 0x3f800000u, ok, 0x7f7fffffu, __LINE__);  // max normal
  expect(0x00800000u, 0x3f800000u, ok, 0x00800000u, __LINE__);  // min normal
  // Outside the v0.1 domain (D-005): rejected, status untouched (exec_atomic).
  expect(0x80000000u, 0x3f800000u, un, 0, __LINE__);  // -0
  expect(0x00000000u, 0xbf800000u, un, 0, __LINE__);  // +0 * -1 (would be -0)
  expect(0x7f800000u, 0x3f800000u, un, 0, __LINE__);  // inf (would set MI/MV on hw)
  expect(0x7fc00000u, 0x3f800000u, un, 0, __LINE__);  // NaN
  expect(0x00000001u, 0x3f800000u, un, 0, __LINE__);  // subnormal
  expect(0x7f000000u, 0x7f000000u, un, 0, __LINE__);  // overflow (MV/MVS on hw)
  expect(0x00800000u, 0x3f000000u, un, 0, __LINE__);  // underflow (MU/MUS on hw)
  expect(0x3f800001u, 0x3f800001u, un, 0, __LINE__);  // inexact
  // Indices and forms.
  {
    Machine m = sentinel_machine();
    m.r[1] = m.r[2] = 0x3f800000u;
    MT_ERR(exec_atomic(m, mul(Op::mul_f32, 16, 1, 2), __LINE__), Error::bad_register);
    MT_ERR(exec_atomic(m, mul(Op::mul_f32, 0, 1, 99), __LINE__), Error::bad_register);
    Instruction d = mul(Op::mul_f32, 0, 1, 2);
    d.delayed = true;
    MT_ERR(exec_atomic(m, d, __LINE__), Error::unsupported);
    Instruction bad = mul(static_cast<Op>(77), 0, 1, 2);
    MT_ERR(exec_atomic(m, bad, __LINE__), Error::unsupported);
    // rn == rx == ry
    MT_ERR(exec_atomic(m, mul(Op::mul_f32, 1, 1, 1), __LINE__), Error::ok);
    MT_CHECK(m.r[1] == 0x3f800000u && !m.status.mn);
  }
  return finish("machine.v2.f32status");
}
