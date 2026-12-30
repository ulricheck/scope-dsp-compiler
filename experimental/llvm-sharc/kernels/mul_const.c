/* Kernel v12-3 (IR-SUBSET-V12.md §3, mul by a constant): integer scaling as
 * VCV modules write it. note = (oct & 15) * 12 + (semi & 15) (Clang: `mul nuw
 * nsw` by 12, which cannot overflow here); x * 3, x * 10, x * -5 and x * 1000
 * as wrapping uint32 products; and a linear congruential noise source,
 * seed = seed * 1664525 + 1013904223 (mod 2^32), with rnd = seed >> 9. No
 * contract has an integer multiply: each product is LSHIFT by immediate
 * counts and add/sub. Every 32-bit input word is in the domain. */
#include "sharc_kernel.h"
void mul_const(const int32_t *oct, const int32_t *semi, const int32_t *x, uint32_t *seed, int32_t *note, int32_t *x3,
               int32_t *x10, uint32_t *rnd, int32_t *xm5, uint32_t *x1000) {
  const int32_t o = *oct & 15;
  *note = o * 12 + (*semi & 15);
  const uint32_t v = (uint32_t)*x;
  *x3 = (int32_t)(v * 3u);
  *x10 = (int32_t)(v * 10u);
  *xm5 = (int32_t)(v * (uint32_t)-5);
  *x1000 = v * 1000u;
  const uint32_t s = *seed * 1664525u + 1013904223u;
  *seed = s;
  *rnd = s >> 9;
}
