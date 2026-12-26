/* Graph 3: feedback loop with a one-sample delay (state slot z):
 *   d = z;  y = x + g*d;  z = y;  out = y      i.e. y[n] = x[n] + g*y[n-1]
 * built only from library kernels (mixer2 with level 1, attenuverter). */
#include "sharc_kernel.h"
void attenuverter(const float *in, const float *att, float *out);
void mixer2(const float *a, const float *b, const float *level, float *out);
void delay_read(const float *z, float *out);
void delay_write(const float *in, float *z);
void fb_comb(const float *x, const float *g, float *z, float *out) {
  static const float unity = 1.0f;
  float d, t, y;
  delay_read(z, &d);
  attenuverter(&d, g, &t);
  mixer2(x, &t, &unity, &y);
  delay_write(&y, z);
  *out = y;
}
