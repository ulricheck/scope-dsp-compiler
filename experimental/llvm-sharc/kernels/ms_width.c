/* Kernel 11 (contract v0.4 dual add/subtract and mf_mul_addsub): mid/side
 * stereo width. m = l + r and s = l - r share their operands (Fa = Fx + Fy,
 * Fs = Fx - Fy); the side gain w * g is independent of them and joins that
 * instruction (Fm = F3-0 * F7-4, Fa = F11-8 + F15-12, Fs = F11-8 - F15-12).
 * The outputs are a second butterfly. */
#include "sharc_kernel.h"
void ms_width(const float *l, const float *r, const float *g, const float *w, float *ol, float *or_) {
  float a = *l, b = *r, gg = *g;
  float m = a + b;
  float s = a - b;
  float ws = *w * gg;
  float mg = m * gg;
  float sg = s * ws;
  *ol = mg + sg;
  *or_ = mg - sg;
}
