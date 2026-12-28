/* Kernel v10-1 (contract v0.10 shifter): xorshift32 noise generator (the
 * 13/17/5 shift triple of Marsaglia's xorshift32) on a persistent state word.
 * Outputs the raw word, a 24-bit noise sample (arithmetic shift right by 8,
 * ASHIFT BY -8) and the word as a float in [-1, 1) (FLOAT BY -31). The shifts
 * by constants are Type 6 LSHIFT BY 13, -17 and 5. Unsigned arithmetic keeps
 * the IR free of nsw/nuw. */
#include "sharc_kernel.h"
void xorshift(uint32_t *state, int32_t *raw, int32_t *noise24, float *noisef) {
  uint32_t x = *state;
  x ^= x << 13;
  x ^= x >> 17;
  x ^= x << 5;
  *state = x;
  *raw = (int32_t)x;
  *noise24 = (int32_t)x >> 8;
  *noisef = __sharc_float_q31((int32_t)x);
}
