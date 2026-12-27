/* Kernel 15 (contract v0.6 CALL/RTS): a noinline internal helper evaluated
 * for two channels. The helper is called with CALL (PC, ...) and returns with
 * RTS; sharc-kc passes float arguments in the helper's registers. */
#include "sharc_kernel.h"
__attribute__((noinline)) static float shape(float x, float k) { return x * k + x * (k * k); }
void shaper2(const float *a, const float *b, const float *k, float *oa, float *ob) {
  float kk = *k;
  *oa = shape(*a, kk);
  *ob = shape(*b, kk);
}
