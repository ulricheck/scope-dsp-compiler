/* Kernel 3: two-input mixer, out = (a + b) * level. */
#include "sharc_kernel.h"
void mixer2(const float *a, const float *b, const float *level, float *out) {
  *out = (*a + *b) * *level;
}
