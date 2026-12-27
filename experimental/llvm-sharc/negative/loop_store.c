/* NEGATIVE (v0.7): a store inside a counted loop body. */
#include "sharc_kernel.h"
void loop_store(const float *x, const float *g, float *st, float *out) {
  float y = *x;
  for (int32_t i = 0; i < 4; ++i) { y = y * *g; *st = y; }
  *out = y;
}
