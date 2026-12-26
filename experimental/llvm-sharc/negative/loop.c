/* NEGATIVE: data-dependent loop (control flow, phi). */
#include "sharc_kernel.h"
void loop(const int32_t *n, const float *x, const float *g, float *out) {
  float acc = 0.0f;
  for (int32_t i = 0; i < *n; ++i) acc = acc * *g + *x;
  *out = acc;
}
