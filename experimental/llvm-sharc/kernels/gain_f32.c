/* Kernel 1: floating-point multiply (gain).  out = in * gain */
#include "sharc_kernel.h"
void gain_f32(const float *in, const float *gain, float *out) {
  *out = *in * *gain;
}
