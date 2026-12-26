/* Kernel 0 (G3 cross-check): 1.31 gain, out = in * vol (SSFR), the
 * accepted G3 kernel of integration/kernels/GAIN.md written in C. */
#include "sharc_kernel.h"
void gain_q31(const int32_t *in, const int32_t *vol, int32_t *out) {
  *out = __sharc_mul_ssfr(*in, *vol);
}
