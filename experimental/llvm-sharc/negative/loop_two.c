/* NEGATIVE (v0.7): a two-pass loop. clang -O1 rewrites the exit test to
 * `icmp eq iv, 0`, which is not the recognised `icmp eq (add iv, 1), N` form;
 * the checker rejects it instead of guessing the trip count. */
#include "sharc_kernel.h"
void loop_two(const float *x, const float *g, float *out) {
  float y = *x;
  for (int32_t i = 0; i < 2; ++i) y = y * *g;
  *out = y;
}
