// Native host build of the original kernel sources (independent reference for
// the golden test). Compiled with -ffp-contract=off -fno-fast-math.
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <math.h>
#include <stdlib.h>
#include <optional>
#include <string>
#include <vector>

#include "sharc_kc.hpp"

namespace hostk {
#include "../kernels/gain_f32.c"
#include "../kernels/attenuverter.c"
#include "../kernels/mixer2.c"
#include "../kernels/muladd.c"
#include "../kernels/onepole.c"
#include "../kernels/phase_acc.c"
#include "../kernels/phase_u32.c"
#include "../kernels/gain_q31.c"
#include "../kernels/clip_knee.c"
#include "../kernels/biquad.c"
#include "../kernels/ms_width.c"
#include "../kernels/pow_n.c"
#include "../kernels/smooth8.c"
#include "../kernels/decay_nest.c"
#include "../kernels/shaper2.c"
#include "../kernels/comp_knee.c"
#include "../kernels/q31_pan.c"
#include "../kernels/iclamp.c"
#include "../kernels/phase64.c"
#include "../kernels/rect_limit.c"
#include "../kernels/quant.c"
// Host definition of the SSFR builtin: DOMAIN_V2 semantics; excluded inputs
// set a flag (the golden test discards those vectors).
bool ssfr_excluded = false;
int32_t __sharc_mul_ssfr(int32_t x, int32_t y) {
  auto r = sharc::ssfr_mul(x, y);
  if (!r) { ssfr_excluded = true; return 0; }
  return *r;
}

// Contract v0.8 builtins (kernels/sharc_kernel.h), defined from
// include/lab/DOMAIN_V8.md §2/§4 with host double arithmetic. This is
// deliberately independent of src/v8num.cpp (integer arithmetic), which the
// IR interpreter and the lane-local executor use. Inputs outside the
// contract domain set ssfr_excluded (the general "excluded" flag).
namespace {
bool n0(float f) {  // finite, normal or +0 (DOMAIN_V3 N0)
  return std::isfinite(f) && (std::fpclassify(f) == FP_NORMAL || (f == 0.0f && !std::signbit(f)));
}
int32_t fix_host(float f, int32_t s, bool trunc) {
  if (s < -128 || s > 127 || !n0(f)) { ssfr_excluded = true; return 0; }
  const double v = std::ldexp(static_cast<double>(f), s);  // exact: 24-bit significand, |exponent| < 300
  if (v != 0.0 && !(std::fabs(v) >= std::ldexp(1.0, -126) && std::fabs(v) < std::ldexp(1.0, 31))) {
    ssfr_excluded = true;
    return 0;
  }
  if (trunc && v < 0.0 && v > -1.0) { ssfr_excluded = true; return 0; }  // HV-truncneg
  // nearbyint: current rounding mode, the default round-to-nearest-even.
  return static_cast<int32_t>(trunc ? std::trunc(v) : std::nearbyint(v));
}
float float_host(int32_t x, int32_t s) {
  if (s < -128 || s > 127) { ssfr_excluded = true; return 0.0f; }
  if (x == 0) return 0.0f;
  const double v = std::ldexp(static_cast<double>(x), s);  // exact: 31-bit integer
  if (!(std::fabs(v) >= std::ldexp(1.0, -126) && std::fabs(v) < std::ldexp(1.0, 128))) {
    ssfr_excluded = true;
    return 0.0f;
  }
  float r = static_cast<float>(v);  // nearest (may overflow to inf just below 2^128)
  if (std::fabs(static_cast<double>(r)) > std::fabs(v)) r = std::nextafter(r, 0.0f);  // toward zero
  return r;
}
}  // namespace
float __sharc_float_q31(int32_t x) { return float_host(x, -31); }
int32_t __sharc_fix_q31(float f) { return fix_host(f, 31, false); }
float __sharc_float(int32_t x) { return float_host(x, 0); }
float __sharc_float_by(int32_t x, int32_t s) { return float_host(x, s); }
int32_t __sharc_fix(float f) { return fix_host(f, 0, false); }
int32_t __sharc_fix_by(float f, int32_t s) { return fix_host(f, s, false); }
int32_t __sharc_trunc_by(float f, int32_t s) { return fix_host(f, s, true); }
int32_t __sharc_clip(int32_t x, int32_t y) {
  if (x == INT32_MIN || y == INT32_MIN) { ssfr_excluded = true; return 0; }
  const int64_t ay = std::llabs(static_cast<int64_t>(y));
  if (std::llabs(static_cast<int64_t>(x)) < ay) return x;
  return static_cast<int32_t>(x > 0 ? ay : x < 0 ? -ay : 0);
}
}  // namespace hostk

namespace hostk {
// Contract v0.4-v0.7 kernels through their slot word vector (argument order =
// slot order, as the ABI manifests). Returns false for an unknown kernel.
bool native_v7(const std::string& k, std::vector<std::uint32_t>& w) {
  std::vector<float> f(w.size());
  for (std::size_t i = 0; i < w.size(); ++i) f[i] = std::bit_cast<float>(w[i]);
  if (k == "clip_knee") clip_knee(&f[0], &f[1], &f[2], &f[3], &f[4], &f[5]);
  else if (k == "biquad") biquad(&f[0], &f[1], &f[2], &f[3], &f[4], &f[5], &f[6], &f[7], &f[8], &f[9], &f[10]);
  else if (k == "ms_width") ms_width(&f[0], &f[1], &f[2], &f[3], &f[4], &f[5]);
  else if (k == "pow_n") {
    const std::int32_t n = static_cast<std::int32_t>(w[2]);
    pow_n(&f[0], &f[1], &n, &f[3]);
    w[0] = std::bit_cast<std::uint32_t>(f[0]);  // the i32 slot 2 keeps its word
    w[1] = std::bit_cast<std::uint32_t>(f[1]);
    w[3] = std::bit_cast<std::uint32_t>(f[3]);
    return true;
  } else if (k == "smooth8") smooth8(&f[0], &f[1], &f[2], &f[3]);
  else if (k == "decay_nest") decay_nest(&f[0], &f[1], &f[2], &f[3]);
  else if (k == "shaper2") shaper2(&f[0], &f[1], &f[2], &f[3], &f[4]);
  else if (k == "comp_knee") comp_knee(&f[0], &f[1], &f[2], &f[3], &f[4]);
  else return false;
  for (std::size_t i = 0; i < w.size(); ++i) w[i] = std::bit_cast<std::uint32_t>(f[i]);
  return true;
}

// Contract v0.8 kernels: integer slots as int32/uint32 arrays, float slots
// as float arrays, in slot order (abi/<k>.abi).
bool native_v8(const std::string& k, std::vector<std::uint32_t>& w) {
  std::vector<float> f(w.size());
  std::vector<std::int32_t> i(w.size());
  for (std::size_t n = 0; n < w.size(); ++n) {
    f[n] = std::bit_cast<float>(w[n]);
    i[n] = static_cast<std::int32_t>(w[n]);
  }
  std::vector<bool> is_f(w.size(), false);
  if (k == "q31_pan") {
    q31_pan(&i[0], &f[1], &i[2], &i[3], &i[4], &i[5], &i[6]);
    is_f[1] = true;
  } else if (k == "iclamp") {
    iclamp(&i[0], &i[1], &i[2], &i[3], &i[4], &i[5], &i[6], &i[7], &i[8], &i[9], &i[10]);
  } else if (k == "phase64") {
    std::vector<std::uint32_t> u(w);
    phase64(&u[0], &u[1], &u[2], &u[3], &u[4], &u[5], &u[6], &u[7]);
    w = u;
    return true;
  } else if (k == "rect_limit") {
    rect_limit(&f[0], &f[1], &f[2], &f[3], &f[4], &f[5]);
    is_f.assign(w.size(), true);
  } else if (k == "quant") {
    quant(&f[0], &f[1], &f[2], &i[3], &i[4], &i[5], &i[6], &i[7], &f[8]);
    is_f[0] = is_f[1] = is_f[2] = is_f[8] = true;
  } else {
    return false;
  }
  for (std::size_t n = 0; n < w.size(); ++n)
    w[n] = is_f[n] ? std::bit_cast<std::uint32_t>(f[n]) : static_cast<std::uint32_t>(i[n]);
  return true;
}
}  // namespace hostk
