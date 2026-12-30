/* Kernel v14-4 (IR-SUBSET-V14.md, contract v0.16 bit tests): a binary clock
 * divider, the VCV-style clock_div pattern rewritten with bit tests. A rising
 * clock edge advances a 32-bit counter (it wraps), rst != 0 clears it. The
 * divided gates /2, /4, /8, /16 are counter bits 0..3 (10.0 or 0.0, BTST BY
 * 0..3), the selectable output is counter bit (sel & 31) (BTST BY a
 * register), and beat is 7 when bit 31 is set (an icmp slt, the ALU sign
 * test), 5 on a rise that lands on a multiple of 4, else 0. Every 32-bit
 * input word is in the domain. */
#include "sharc_kernel.h"
void clkdiv2n(const int32_t *clk, const int32_t *rst, const int32_t *sel, int32_t *prev, int32_t *count, float *d2,
              float *d4, float *d8, float *d16, int32_t *dsel, int32_t *beat) {
  const int32_t high = *clk > 0;
  const int32_t rise = high && !*prev;
  *prev = high;
  uint32_t c = (uint32_t)*count;
  if (rise) c = c + 1u;
  if (*rst) c = 0u;
  *count = (int32_t)c;
  *d2 = (c & 1u) ? 10.0f : 0.0f;
  *d4 = (c & 2u) ? 10.0f : 0.0f;
  *d8 = (c & 4u) ? 10.0f : 0.0f;
  *d16 = (c & 8u) ? 10.0f : 0.0f;
  const uint32_t k = (uint32_t)*sel & 31u;
  *dsel = (c & (1u << k)) ? 10 : 0;
  int32_t b = 0;
  if (c & (1u << 31)) b = 7;
  else if (rise && (c & 3u) == 0u) b = 5;
  *beat = b;
}
