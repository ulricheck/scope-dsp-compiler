/* Kernel v14-3 (IR-SUBSET-V14.md, contract v0.16 bit tests): a 16-step
 * pattern sequencer that plays its pattern in bit-reversed step order. A
 * rising clock edge advances the step (mod 16), rst != 0 holds step 0. The
 * bit-reversed position r of the step comes from two packed nibble tables
 * (steps 0-7 and 8-15). The gate (10/0) and the accent CV (8.0 or 5.0) are
 * the pattern and accent bits at r: a bit test with a variable position
 * (BTST Rp BY Rr). The weight output sums 2^(i+1) - 1 over the set bits i
 * of the low 16 pattern bits in a 16-pass DO loop that tests bit 0 of a
 * shifted copy (BTST BY 0 in the loop body, read by IF SZ). Every 32-bit
 * input word is in the domain. */
#include "sharc_kernel.h"
void bitrev(const int32_t *clk, const int32_t *rst, const int32_t *pattern, const int32_t *accent, int32_t *prev,
            int32_t *step, int32_t *gate, float *cv, int32_t *pos, int32_t *weight) {
  const int32_t high = *clk > 0;
  const int32_t rise = high && !*prev;
  *prev = high;
  uint32_t s = (uint32_t)*step & 15u;
  if (rise) s = (s + 1u) & 15u;
  if (*rst) s = 0;
  *step = (int32_t)s;
  const uint32_t nib = (s & 8u) ? 0xF7B3D591u : 0xE6A2C480u;
  const uint32_t r = (nib >> ((s & 7u) << 2)) & 15u;
  *pos = (int32_t)r;
  const uint32_t p = (uint32_t)*pattern;
  *gate = (p & (1u << r)) ? 10 : 0;
  *cv = ((uint32_t)*accent & (1u << r)) ? 8.0f : 5.0f;
  int32_t w = 0, k = 1;
  uint32_t q = p;
  for (int32_t i = 0; i < 16; i++) {
    if (q & 1u) w = w + k;
    q = q >> 1;
    k = k + k + 1;
  }
  *weight = w;
}
