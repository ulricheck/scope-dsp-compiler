/* Kernel 10 (contract v0.4 multifunction): direct form I biquad section,
 * y = b0 x + b1 x1 + b2 x2 - a1 y1 - a2 y2, with four state words. The
 * evaluation order is fixed by the parentheses (no reassociation); sharc-kc
 * pairs independent products with additions (Fm = F3-0 * F7-4,
 * Fa = F11-8 +/- F15-12). */
#include "sharc_kernel.h"
void biquad(const float *in, const float *b0, const float *b1, const float *b2, const float *a1, const float *a2,
            float *x1, float *x2, float *y1, float *y2, float *out) {
  float x = *in;
  float xa = *x1, xb = *x2, ya = *y1, yb = *y2;
  float y = ((*b0 * x + *b1 * xa) + (*b2 * xb - *a1 * ya)) - *a2 * yb;
  *x2 = xa;
  *x1 = x;
  *y2 = ya;
  *y1 = y;
  *out = y;
}
