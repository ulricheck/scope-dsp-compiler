/* Kernel v8-4 (contract v0.8 float ALU): full-wave rectifier and
 * sign-preserving limiter with an envelope follower. ABS, MIN, MAX and
 * negation; the sign is restored with a select (COMP, then a conditional
 * negation IF LT Fn = -Fx). The limit is a noinline helper, so its MIN
 * becomes the compute of RTS (Type 11 with a v0.8 compute). */
#include <math.h>
#include "sharc_kernel.h"
__attribute__((noinline)) static float limit(float a, float c) { return fminf(a, c); }
void rect_limit(const float *in, const float *ceil, const float *decay, float *env, float *out, float *rect) {
  float x = *in;
  float a = fabsf(x);
  float l = limit(a, *ceil);
  *out = x < 0.0f ? -l : l;
  *rect = a;
  *env = fmaxf(a, *env * *decay);
}
