/* Kernel v17-2 (IR-SUBSET-V17.md §4): two channels scaled by one async float
 * control, original code. `g` is an async_in f32 pad (a host value or another
 * module's async output). C must load *g again after the store to *oa, since
 * oa might alias g; sharc-kc loads the async word once per sample and uses
 * that one value for both channels (IR-SUBSET-V17.md §2). `bias` is a param. */
#include "sharc_kernel.h"
void asyncgain(const float *a, const float *b, const float *g, const float *bias, float *oa, float *ob) {
  *oa = *a * *g + *bias;
  *ob = *b * *g - *bias;
}
