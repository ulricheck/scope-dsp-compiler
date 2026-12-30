/* Kernel v14-2 (IR-SUBSET-V14.md, contract v0.16 bit tests): a trigger and
 * mode bitmask selector. trig holds 32 trigger lines; its rising edges are
 * trig AND NOT prev. chan & 31 picks one line with a variable bit index
 * (`rise & (1u << c)`: BTST Rrise BY Rc). Mode bit 2 also requires the mask
 * bit of that line, mode bit 3 (when bit 2 is clear) also fires on line 0.
 * Outputs: the hit as 0/1 and as a gate (10/0), a CV chosen by mode bits 0
 * and 1, the armed line (c if the mask bit is set, else -1) and a hit
 * counter (+3 per hit, wrapping, or cleared by a hit when mode bit 6 is set). The mode
 * tests are branches on a bit (BTST + IF SZ JUMP). Every 32-bit input word
 * is in the domain. */
#include "sharc_kernel.h"
void trigmask(const int32_t *trig, const int32_t *mask, const int32_t *mode, const int32_t *chan, int32_t *prev,
              int32_t *out, float *cv, int32_t *hit, int32_t *armed, int32_t *count) {
  const int32_t t = *trig;
  const int32_t rise = t & ~*prev;
  *prev = t;
  const int32_t c = *chan & 31;
  const int32_t m = *mode;
  const int32_t mk = *mask;
  int32_t on = (rise & (1u << c)) != 0;
  if (m & 4) {
    on = on && ((mk >> c) & 1);
  } else if (m & 8) {
    on = on || (rise & 1);
  }
  *hit = on;
  *out = on ? 10 : 0;
  *cv = (m & 1) ? 5.0f : ((m & 2) ? -5.0f : 0.25f);
  *armed = (mk & (1u << c)) ? c : -1;
  uint32_t n = (uint32_t)*count;
  if (on) n = (m & 64) ? 0u : n + 3u;
  *count = (int32_t)n;
}
