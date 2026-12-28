// Native host build of the contract v0.10 kernels (independent reference for
// llvm_sharc.v10.golden and llvm_sharc.v10.emulator). Compiled by GCC 13 with
// -ffp-contract=off -fno-fast-math. The shifts are C's own operators (GCC on
// x86-64: >> of a negative int32_t is arithmetic, conversions to narrower
// signed types are modular). FLOAT BY -31 is defined with host double
// arithmetic, as in tests/host_kernels.cpp, not through src/v8num.cpp.
#include <bit>
#include <cmath>
#include <cstdint>
#include <stdint.h>
#include <string>
#include <vector>

namespace hostk10 {
namespace {
// FLOAT Rx BY -31: x * 2^-31 rounded toward zero (DOMAIN_V8 §4); always in domain.
float float_q31_host(int32_t x) {
  if (x == 0) return 0.0f;
  const double v = std::ldexp(static_cast<double>(x), -31);  // exact
  float r = static_cast<float>(v);
  if (std::fabs(static_cast<double>(r)) > std::fabs(v)) r = std::nextafter(r, 0.0f);
  return r;
}
}  // namespace
float __sharc_float_q31(int32_t x) { return float_q31_host(x); }
#include "../kernels/xorshift.c"
#include "../kernels/bitcrush.c"
#include "../kernels/field12.c"
#include "../kernels/flagrot.c"

// Runs kernel k on the flat slot words (slot order of abi/<k>.abi; every slot
// is one word). Returns false for an unknown kernel.
bool native_v10(const std::string& k, std::vector<std::uint32_t>& w) {
  // int32_t and uint32_t may alias each other; float slots go through a copy.
  std::vector<float> f(w.size());
  for (std::size_t n = 0; n < w.size(); ++n) f[n] = std::bit_cast<float>(w[n]);
  auto I = [&](unsigned a) { return reinterpret_cast<int32_t*>(&w[a]); };
  auto U = [&](unsigned a) { return &w[a]; };
  auto F = [&](unsigned a) { return &f[a]; };
  unsigned fout = 0;
  if (k == "xorshift") {
    xorshift(U(0), I(1), I(2), F(3));
    fout = 3;
  } else if (k == "bitcrush") {
    bitcrush(I(0), I(1), I(2), I(3), I(4), I(5), I(6), F(7));
    fout = 7;
  } else if (k == "field12") {
    field12(U(0), U(1), U(2), U(3), I(4), I(5), I(6), I(7), U(8), U(9));
  } else if (k == "flagrot") {
    flagrot(U(0), U(1), U(2), U(3), U(4), U(5), U(6), U(7), U(8));
  } else {
    return false;
  }
  if (fout) w[fout] = std::bit_cast<std::uint32_t>(f[fout]);
  return true;
}
}  // namespace hostk10
