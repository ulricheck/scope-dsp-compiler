// Native host build of the original kernel sources (independent reference for
// the golden test). Compiled with -ffp-contract=off -fno-fast-math.
#include <bit>
#include <cstdint>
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
// Host definition of the SSFR builtin: DOMAIN_V2 semantics; excluded inputs
// set a flag (the golden test discards those vectors).
bool ssfr_excluded = false;
int32_t __sharc_mul_ssfr(int32_t x, int32_t y) {
  auto r = sharc::ssfr_mul(x, y);
  if (!r) { ssfr_excluded = true; return 0; }
  return *r;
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
}  // namespace hostk
