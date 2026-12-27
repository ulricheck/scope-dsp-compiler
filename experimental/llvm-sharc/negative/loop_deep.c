/* NEGATIVE (v0.7): seven nested counted loops exceed the six-level loop stack. */
#include "sharc_kernel.h"
void loop_deep(const float *x, const float *g, float *out) {
  float y = *x, gg = *g;
  for (int a = 0; a < 3; ++a) { y = y + gg;
  for (int b = 0; b < 3; ++b) { y = y + gg;
  for (int c = 0; c < 3; ++c) { y = y + gg;
  for (int d = 0; d < 3; ++d) { y = y + gg;
  for (int e = 0; e < 3; ++e) { y = y + gg;
  for (int f = 0; f < 3; ++f) { y = y + gg;
  for (int h = 0; h < 3; ++h) y = y * gg; } } } } } }
  *out = y;
}
