/* Kernel 9 (contract v0.4/v0.5/v0.6 forms): synthetic two-slope knee.
 * d = x - t; above the threshold y = (t + d hi) g, otherwise
 * y = (t + d lo) g + x lo. The two paths differ enough that clang -O1 keeps
 * the branch (a diamond), so sharc-kc lowers it to COMP + IF cond
 * JUMP (PC, ...) and folds the last compute of the first path into its
 * JUMP (PC, ...) to the join (Type 9 with compute). */
#include "sharc_kernel.h"
void clip_knee(const float *in, const float *thr, const float *hi, const float *lo, const float *makeup, float *out) {
  float x = *in, t = *thr, sh = *hi, sl = *lo, g = *makeup;
  float d = x - t;
  float y;
  if (x > t) y = (t + d * sh) * g;
  else y = (t + d * sl) * g + x * sl;
  *out = y;
}
