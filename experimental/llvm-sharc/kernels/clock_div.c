/* Kernel v11-4 (IR-SUBSET-V11.md, compares as values, nsw adds, unsigned
 * compares): a clock divider. A rising clock edge (clk > 0 now, prev == 0)
 * while run != 0 advances a counter that wraps at N (div, used only when
 * 0 < div <= 8, which Clang -O1 writes as `icmp ult (add div, -1), 8`;
 * otherwise N = 1). reset != 0 clears the counter. The stored counter may be
 * any word: it is set to 0 unless it is below N as an unsigned value
 * (`icmp ult` of two values), so the `add nsw` of the advance can never
 * overflow. Outputs: the divided clock (a pulse on the
 * edge that wraps the counter), the edge count as a wrapping uint32 tick
 * counter (a plain add), the tick count limited to 1000 and raised to at
 * least 4 as unsigned values (llvm.umin / llvm.umax), and the validity of div.
 * Every 32-bit input word is in the domain. */
#include "sharc_kernel.h"
void clock_div(const int32_t *clk, const int32_t *rst, const int32_t *run, const int32_t *div, int32_t *prev,
               int32_t *count, uint32_t *ticks, int32_t *out, uint32_t *lim, uint32_t *atleast, int32_t *ok) {
  int32_t n = *div;
  int32_t valid = n > 0 && n <= 8;
  if (!valid) n = 1;
  int32_t high = *clk > 0;
  int32_t rise = high && !*prev;
  int32_t c = *count;
  if ((uint32_t)c >= (uint32_t)n) c = 0;
  if (rise && *run) {
    c = c + 1;
    if (c >= n) c = 0;
  }
  if (*rst) c = 0;
  *prev = high;
  *count = c;
  uint32_t t = *ticks + (uint32_t)rise;
  *ticks = t;
  *out = rise && c == 0;
  *lim = t < 1000u ? t : 1000u;
  *atleast = t > 4u ? t : 4u;
  *ok = valid;
}
