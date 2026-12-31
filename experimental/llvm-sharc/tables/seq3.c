/* Kernel v18-2 (IR-SUBSET-V18.md §4): an SEQ-3-like 8-step sequencer, original
 * code. A rising clock edge (gate above 0.5 after a sample at or below it)
 * advances the step counter (mod 2^31); the output is pattern[step & 7] (a param_array).
 * With rec set, the input value is written into the recorded row
 * rows[step & 7] (a state_array) and played from there. */
#include "sharc_kernel.h"
void seq3(const float *clk, const float *in, const int32_t *rec, const float *pattern, float *rows, int32_t *step,
          float *last, float *cv, float *recorded) {
  const float c = *clk;
  int32_t s = *step;
  if (c > 0.5f && !(*last > 0.5f)) s = (int32_t)(((uint32_t)s + 1u) & 0x7FFFFFFFu);
  *last = c;
  const int32_t i = s & 7;
  if (*rec != 0) rows[i] = *in;
  *cv = pattern[i];
  *recorded = rows[i];
  *step = s;
}
