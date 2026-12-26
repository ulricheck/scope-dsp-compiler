// Native host build of the original kernel sources (independent reference for
// the golden test). Compiled with -ffp-contract=off -fno-fast-math.
#include <cstdint>
#include <optional>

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
// Host definition of the SSFR builtin: DOMAIN_V2 semantics; excluded inputs
// set a flag (the golden test discards those vectors).
bool ssfr_excluded = false;
int32_t __sharc_mul_ssfr(int32_t x, int32_t y) {
  auto r = sharc::ssfr_mul(x, y);
  if (!r) { ssfr_excluded = true; return 0; }
  return *r;
}
}  // namespace hostk
