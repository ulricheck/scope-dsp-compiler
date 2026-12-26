/* NEGATIVE: attenuverter with an in-kernel clamp (llvm.minnum/maxnum). */
#include <math.h>
#include "sharc_kernel.h"
void clamp(const float *in, const float *att, const float *unused, float *out) {
  (void)unused;
  *out = *in * fminf(fmaxf(*att, -1.0f), 1.0f);
}
