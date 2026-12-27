/* NEGATIVE (v0.7): the induction variable is used in the body (no index register). */
#include "sharc_kernel.h"
void loop_iv(const float *x, float *out) {
  float y = *x;
  for (int32_t i = 0; i < 8; ++i) y = y * (float)i;
  *out = y;
}
