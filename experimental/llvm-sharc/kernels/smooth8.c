/* Kernel 13 (contract v0.7 DO UNTIL LCE, immediate count): eight one-pole
 * smoothing steps per sample, y += k (x - y), with persistent state. */
#include "sharc_kernel.h"
void smooth8(const float *in, const float *k, float *state, float *out) {
  float x = *in, c = *k, y = *state;
  for (int i = 0; i < 8; i++) y = y + c * (x - y);
  *state = y;
  *out = y;
}
