/* Kernel v15-5 (IR-SUBSET-V15.md §3-§4): a local lookup array filled per
 * sample. An 8-step staircase t[i] = base + i * step is written by a
 * counted loop, then read at the phase (state) and three steps ahead (data-
 * dependent indices); a constant scale table (Clang makes it a private
 * constant global, which sharc-kc turns into compares) maps the phase to a
 * note offset, and a local float array of the two inputs is read at the
 * phase's low bit. The phase advances by 1 each sample (wraps mod 2^32).
 * Integer arithmetic wraps (uint32_t), so every input word is in the
 * domain. */
#include "sharc_kernel.h"
void wavelut(const int32_t *base, const int32_t *step, const float *x0, const float *x1, uint32_t *phase, int32_t *lvl,
             int32_t *ahead, int32_t *note, float *sel) {
  static const int32_t scale[8] = {0, 2, 4, 5, 7, 9, 11, 12};
  uint32_t t[8];
  float xs[2];
  uint32_t acc = (uint32_t)*base;
  const uint32_t s = (uint32_t)*step;
  for (int i = 0; i < 8; ++i) {
    t[i] = acc;
    acc += s;
  }
  xs[0] = *x0;
  xs[1] = *x1;
  const uint32_t p = *phase;
  *lvl = (int32_t)t[p & 7];
  *ahead = (int32_t)t[(p + 3) & 7];
  *note = scale[p & 7];
  *sel = xs[p & 1];
  *phase = p + 1;
}
