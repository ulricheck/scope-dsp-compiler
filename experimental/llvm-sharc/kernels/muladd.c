/* Kernel 4: multiply-add as two rounded operations, out = (a * b) + c.
 * Built with -ffp-contract=off: no fused multiply-add may appear. */
#include "sharc_kernel.h"
void muladd(const float *a, const float *b, const float *c, float *out) {
  *out = *a * *b + *c;
}
