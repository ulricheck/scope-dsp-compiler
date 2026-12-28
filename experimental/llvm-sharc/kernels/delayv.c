/* Kernel v9-1 (contract v0.9 circular buffer): varispeed delay line. The
 * output is the buffer word at offset d from the index pointer (d a param,
 * |d| < L, read through a second I register, the cursor); the input is
 * written at the pointer, which then moves by `step` (a param, |step| < L).
 * Exercises: circ read at a param offset (M loaded from DM), an unfused
 * write (Type 3 with M = 0), a standalone advance by a param (dummy read). */
#include "sharc_kernel.h"
void delayv(const float *x, const int32_t *d, const int32_t *step, const float *g, float *buf, float *out) {
  const float y = __sharc_circ_read(buf, *d);
  __sharc_circ_write(buf, *x);
  __sharc_circ_advance(buf, *step);
  *out = y * *g;
}
