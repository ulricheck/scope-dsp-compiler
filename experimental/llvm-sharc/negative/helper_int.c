/* NEGATIVE (v0.6): an internal helper with an integer argument. */
#include "sharc_kernel.h"
__attribute__((noinline)) static float scale(float v, int32_t s) { return v * (float)s; }
void helper_int(const float *x, const int32_t *s, float *out) { *out = scale(*x, *s); }
