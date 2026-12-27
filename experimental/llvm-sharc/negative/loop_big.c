/* NEGATIVE (v0.7): constant trip count 70000 exceeds the LCNTR range 1..65535. */
#include "sharc_kernel.h"
void loop_big(const float *x, const float *g, float *out) {
  float y = *x;
  for (int32_t i = 0; i < 70000; ++i) y = y * *g;
  *out = y;
}
