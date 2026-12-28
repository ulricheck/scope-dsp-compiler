/* Kernel v9-3 (contract v0.9): feedback comb filter that walks its circular
 * buffer backwards (advance by -1), with a second tap at a constant offset.
 *   d   = word at p (written L samples ago)       circ read, offset 0
 *   m   = word at wrap(p + 5)                      circ read through the cursor
 *   y   = x + g * d;  word at p = y;  p = wrap(p - 1)
 * Outputs y and the tap m * t. */
#include "sharc_kernel.h"
void comb(const float *x, const float *g, const float *t, float *buf, float *out, float *tap) {
  const float d = __sharc_circ_read(buf, 0);
  const float m = __sharc_circ_read(buf, 5);
  const float y = *x + *g * d;
  __sharc_circ_write(buf, y);
  __sharc_circ_advance(buf, -1);
  *out = y;
  *tap = m * *t;
}
