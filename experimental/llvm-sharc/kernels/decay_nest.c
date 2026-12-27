/* Kernel 14 (contract v0.7 nested loops): four outer passes of three decay
 * multiplications followed by an offset. The inner loop must end at least
 * three instructions before the outer loop's end (DOMAIN_V7 §2), so sharc-kc
 * pads the outer body with NOPs. */
#include "sharc_kernel.h"
void decay_nest(const float *in, const float *a, const float *b, float *out) {
  float y = *in, ca = *a, cb = *b;
  for (int i = 0; i < 4; i++) {
    for (int j = 0; j < 3; j++) y = y * ca;
    y = y + cb;
  }
  *out = y;
}
