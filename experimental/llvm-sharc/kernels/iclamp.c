/* Kernel v8-2 (contract v0.8 integer ALU): clamp an int32 word to [lo, hi]
 * (MAX, MIN), merge it with the raw word under a bit mask (AND, NOT, OR),
 * report the overshoot x - c (Rn = Rx - Ry) and its magnitude (abs as
 * 0 - d and MAX), a parity-style XOR word, and a symmetric limit with
 * CLIP Rx BY Ry, and an integer select (COMP(Rx, Ry), then a conditional
 * PASS). Unsigned arithmetic keeps the IR free of nsw. */
#include <stdlib.h>
#include "sharc_kernel.h"
void iclamp(const int32_t *in, const int32_t *lo, const int32_t *hi, const int32_t *mask, const int32_t *lim,
            int32_t *q, int32_t *over, int32_t *mag, int32_t *par, int32_t *cl, int32_t *sel) {
  int32_t x = *in, m = *mask;
  int32_t c = x < *lo ? *lo : x;
  c = c > *hi ? *hi : c;
  *q = (c & m) | (x & ~m);
  int32_t d = (int32_t)((uint32_t)x - (uint32_t)c);
  *over = d;
  *mag = abs(d);
  *par = x ^ c ^ m;
  *cl = __sharc_clip(x, *lim);
  *sel = x > *lim ? m : d;
}
