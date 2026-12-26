/* Kernel 5: one-pole low-pass, y[n] = y[n-1] + k * (x[n] - y[n-1]).
 * `state` is a persistent (not double-buffered) word holding y[n-1]. */
#include "sharc_kernel.h"
void onepole(const float *x, const float *k, float *state, float *out) {
  float y = *state;
  y = y + *k * (*x - y);
  *state = y;
  *out = y;
}
