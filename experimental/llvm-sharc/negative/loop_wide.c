/* NEGATIVE (v0.7): register trip count guarded only to 1..100000. */
#include "sharc_kernel.h"
void loop_wide(const float *x, const float *g, const int32_t *n, float *out) {
  float y = *x;
  int32_t k = *n;
  if (k >= 1 && k <= 100000)
    for (int32_t i = 0; i < k; ++i) y = y * *g;
  *out = y;
}
