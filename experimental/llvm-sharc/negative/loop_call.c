/* NEGATIVE (v0.7): a call inside a counted loop body. */
#include "sharc_kernel.h"
__attribute__((noinline)) static float sq(float v) { return v * v; }
void loop_call(const float *x, float *out) {
  float y = *x;
  for (int32_t i = 0; i < 4; ++i) y = sq(y);
  *out = y;
}
