/* Kernel 6: phase accumulator in cycles, p <- p + dp, wrapped once into
 * [0, 1) for 0 <= dp < 1. Uses one compare and select (subset S2). */
#include "sharc_kernel.h"
void phase_acc(const float *dp, float *phase, float *out) {
  float p = *phase + *dp;
  if (p >= 1.0f) p = p - 1.0f;
  *phase = p;
  *out = p;
}
