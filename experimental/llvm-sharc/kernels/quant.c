/* Kernel v8-5 (contract v0.8 float -> int): quantiser. n = (int)(x * steps)
 * rounds toward zero like TRUNC Fx; the code is clamped to +-2^24 so that
 * (float)c is exact and maps to FLOAT Rx; the reconstruction is c * step.
 * A nearest-even code (FIX Fx) and a scaled truncation (TRUNC Fx BY Ry)
 * are emitted too. When the code exceeds a threshold an integer compare
 * (COMP(Rx, Ry)) selects a soft reconstruction branch; its first compute,
 * ABS, becomes the ELSE compute of the conditional jump (Type 9). */
#include <math.h>
#include "sharc_kernel.h"
void quant(const float *in, const float *steps, const float *step, const int32_t *knee, const int32_t *sh,
           int32_t *code, int32_t *rcode, int32_t *tcode, float *recon) {
  float x = *in * *steps;
  int32_t n = (int32_t)x;
  *code = n;
  *rcode = __sharc_fix(x);
  *tcode = __sharc_trunc_by(*in, *sh);
  int32_t c = n < -16777216 ? -16777216 : n;
  c = c > 16777216 ? 16777216 : c;
  float r = (float)c * *step;
  float y;
  float h = *step;
  if (c > *knee) {
    float m = fabsf(r);
    y = ((m - h) * 0.5f + h) * 0.75f + r * 0.25f;
  }
  else y = r;
  *recon = y;
}
