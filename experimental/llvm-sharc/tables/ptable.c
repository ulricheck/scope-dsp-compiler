/* Kernel v18-1 (IR-SUBSET-V18.md §4): the VCV developer's example, a 16-entry
 * float table read at a run-time position, `table[place & 15]`, scaled by a
 * gain. The mask proves 0 <= index < 16. Original code. */
#include "sharc_kernel.h"
void ptable(const float *table, const int32_t *place, const float *gain, float *out) {
  *out = table[*place & 15] * *gain;
}
