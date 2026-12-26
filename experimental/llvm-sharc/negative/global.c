/* NEGATIVE: hidden state in a global instead of an ABI state slot. */
#include "sharc_kernel.h"
static float y1;
void global(const float *x, const float *k, const float *unused, float *out) {
  (void)unused;
  y1 = y1 + *k * (*x - y1);
  *out = y1;
}
