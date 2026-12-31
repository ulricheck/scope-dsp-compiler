/* Former NEGATIVE (v0.4): a switch terminator; accepted by IR-SUBSET-V15.md §1. */
#include "sharc_kernel.h"
void switch_k(const int32_t *m, const float *x, float *out) {
  float y = *x;
  switch (*m) { case 0: y = y * 2.0f; break; case 1: y = y * 3.0f + 1.0f; break; case 5: y = y + 9.0f; break; default: break; }
  *out = y;
}
