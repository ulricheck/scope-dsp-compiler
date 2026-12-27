/* Kernel 16 (contract v0.4-v0.6 forms, negated branch): hard-knee
 * compressor transfer curve. Above the threshold t the excess is scaled by
 * `slope`; the result is scaled by `makeup`. The if-without-else is a
 * triangle in the IR whose then-block follows the compare, so sharc-kc jumps
 * over it on the negated condition (fcmp ogt -> IF LE JUMP (PC, ...)). */
#include "sharc_kernel.h"
void comp_knee(const float *in, const float *thr, const float *slope, const float *makeup, float *out) {
  float x = *in, t = *thr, s = *slope, g = *makeup;
  float y = x;
  if (x > t) y = t + (x - t) * s;
  *out = y * g;
}
