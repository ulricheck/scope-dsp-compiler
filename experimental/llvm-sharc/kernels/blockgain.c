/* Kernel v9-4 (contract v0.9 linear arrays, no circular buffer): block gain
 * on a 16-word state array (load and store of the same element, Type 15 then
 * Type 4), a windowed sum that walks the window backwards (Type 4 with -1),
 * a column of a 4 x 32 state matrix (stride 32: Type 3 with an M register),
 * and constant-index elements (Type 14). */
#include "sharc_kernel.h"
void blockgain(const float *x, const float *g, const float *w, float *buf, float *mat, float *y, float *edge) {
  const float gg = *g;
  buf[0] = *x;
  for (int k = 0; k < 16; ++k) buf[k] = buf[k] * gg;
  float acc = buf[0] * w[15];
  for (int k = 1; k < 16; ++k) acc = acc + buf[k] * w[15 - k];
  *y = acc; /* here, so that the next loop gets a preheader block */
  for (int r = 0; r < 4; ++r) mat[32 * r + 3] = mat[32 * r + 3] * gg;
  *edge = buf[15] + mat[99];
}
