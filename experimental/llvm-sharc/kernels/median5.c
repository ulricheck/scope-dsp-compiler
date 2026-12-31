/* Kernel v15-4 (IR-SUBSET-V15.md §3-§4): median of five through a local
 * array. The five inputs are copied into v[0..4] (constant indices), sorted
 * by four passes of a compare-exchange sweep (counted loops, address
 * streams over the local array; the exchange is two selects, so the loop
 * body stays straight-line), then the median v[2] and the element chosen by
 * the param `rank & 3` (a data-dependent index: DM(Mm, Ia)) are written.
 * Floats are only compared and copied. */
#include "sharc_kernel.h"
void median5(const float *a, const float *b, const float *c, const float *d, const float *e, const int32_t *rank,
             float *med, float *pick) {
  float v[5];
  v[0] = *a;
  v[1] = *b;
  v[2] = *c;
  v[3] = *d;
  v[4] = *e;
  for (int p = 0; p < 4; ++p)
    for (int j = 0; j < 4; ++j) {
      const float x = v[j], y = v[j + 1];
      v[j] = x < y ? x : y;
      v[j + 1] = x < y ? y : x;
    }
  *med = v[2];
  *pick = v[*rank & 3];
}
