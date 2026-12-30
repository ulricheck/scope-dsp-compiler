/* Kernel v12-2 (IR-SUBSET-V12.md §2, constant stores): an eight-step
 * sequencer. A rising clock edge (clk > 0 now, prev == 0) advances the step,
 * which wraps at the length len (1..8; any other word means 8); a stored step
 * that is not below the length restarts at 0, and rst != 0 holds step 0.
 * Outputs: a CV per step (0, 0.5, 1 or -0.5, a phi of float selects of
 * constants), a gate of 10 on even steps (a select of i32 constants), the end
 * of cycle (a rise that lands on step 0), and three constant outputs: the
 * channel count 1, a float 0.0 and an i32 code word 0x9E3779B9, each a store
 * of a constant. Every 32-bit input word is in the domain. */
#include "sharc_kernel.h"
void step_seq(const int32_t *clk, const int32_t *rst, const int32_t *len, int32_t *prev, int32_t *step, float *cv,
              int32_t *gate, int32_t *eoc, int32_t *chans, float *zero, int32_t *code) {
  int32_t high = *clk > 0;
  int32_t rise = high && !*prev;
  *prev = high;
  int32_t n = *len;
  if (n < 1 || n > 8) n = 8;
  int32_t s = *step;
  if ((uint32_t)s >= (uint32_t)n) s = 0;
  if (rise) {
    s = s + 1;
    if (s >= n) s = 0;
  }
  if (*rst) s = 0;
  *step = s;
  *cv = s < 4 ? (s < 2 ? 0.0f : 0.5f) : (s < 6 ? 1.0f : -0.5f);
  *gate = s & 1 ? 0 : 10;
  *eoc = rise && s == 0;
  *chans = 1;
  *zero = 0.0f;
  *code = (int32_t)0x9E3779B9u;
}
