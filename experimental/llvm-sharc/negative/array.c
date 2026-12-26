/* NEGATIVE: indexed access (p[1]) outside the one-word slot model. */
#include "sharc_kernel.h"
void array(const float *a, const float *b, const float *c, float *out) { *out = a[0] * a[1]; (void)b; (void)c; }
