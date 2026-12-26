/* NEGATIVE: fneg is not in the initial subset (Fn = -Fx would map, but
 * -0 handling is outside the domain; extension candidate). */
#include "sharc_kernel.h"
void fneg(const float *a, const float *b, const float *c, float *out) { *out = -(*a * *b); (void)c; }
