/* Kernel v13-3 (IR-SUBSET-V13.md, register spilling): a four-step chord
 * sequencer. Four chords of four voices are sixteen params c00..c33 (chord
 * i, voice j: a semitone offset from the root). A rising clock edge (clk > 0
 * now, prev == 0) advances the step through 0..len-1 (len 1..4; any other
 * word means 4); rst != 0 holds step 0; a stored step outside 0..len-1
 * restarts at 0. The inversion inv (0..3; any other word means 0) raises the
 * lowest inv voices of the chord by an octave. Outputs: four voice notes
 * root + offset (+ 12), each also as a pitch in volts (note / 12 after a
 * clamp to -120..120, so the conversion is exact), the step, a gate (10
 * while the clock is high), the chord's span (highest - lowest voice) and
 * the next chord's first voice as a preview. Every 32-bit input word is in
 * the domain (the notes wrap as uint32). */
#include "sharc_kernel.h"
static int32_t pick4(int32_t s, int32_t a, int32_t b, int32_t c, int32_t d) {
  return s < 2 ? (s < 1 ? a : b) : (s < 3 ? c : d);
}
static float volts(int32_t n) {
  int32_t q = n < -120 ? -120 : n > 120 ? 120 : n;
  return (float)q * (1.0f / 12.0f);
}
static int32_t add(int32_t a, int32_t b) { return (int32_t)((uint32_t)a + (uint32_t)b); }
void chord4(const int32_t *clk, const int32_t *rst, const int32_t *len, const int32_t *root, const int32_t *inv,
            const int32_t *c00, const int32_t *c01, const int32_t *c02, const int32_t *c03, const int32_t *c10,
            const int32_t *c11, const int32_t *c12, const int32_t *c13, const int32_t *c20, const int32_t *c21,
            const int32_t *c22, const int32_t *c23, const int32_t *c30, const int32_t *c31, const int32_t *c32,
            const int32_t *c33, int32_t *prev, int32_t *step, int32_t *v0, int32_t *v1, int32_t *v2, int32_t *v3,
            float *cv0, float *cv1, float *cv2, float *cv3, int32_t *sout, int32_t *gout, int32_t *span,
            int32_t *next) {
  int32_t n = *len;
  if (n < 1 || n > 4) n = 4;
  int32_t high = *clk > 0;
  int32_t rise = high && !*prev;
  *prev = high;
  int32_t s = *step;
  if (s < 0 || s >= n) s = 0;
  if (rise) {
    s = s + 1;
    if (s >= n) s = 0;
  }
  if (*rst) s = 0;
  *step = s;
  int32_t k00 = *c00, k01 = *c01, k02 = *c02, k03 = *c03, k10 = *c10, k11 = *c11, k12 = *c12, k13 = *c13;
  int32_t k20 = *c20, k21 = *c21, k22 = *c22, k23 = *c23, k30 = *c30, k31 = *c31, k32 = *c32, k33 = *c33;
  int32_t r = *root;
  int32_t a = add(r, pick4(s, k00, k10, k20, k30));
  int32_t b = add(r, pick4(s, k01, k11, k21, k31));
  int32_t c = add(r, pick4(s, k02, k12, k22, k32));
  int32_t d = add(r, pick4(s, k03, k13, k23, k33));
  int32_t iv = *inv;
  if (iv < 0 || iv > 3) iv = 0;
  if (iv > 0) a = add(a, 12);
  if (iv > 1) b = add(b, 12);
  if (iv > 2) c = add(c, 12);
  *v0 = a; *v1 = b; *v2 = c; *v3 = d;
  *cv0 = volts(a); *cv1 = volts(b); *cv2 = volts(c); *cv3 = volts(d);
  *sout = s;
  *gout = high ? 10 : 0;
  int32_t lo = a < b ? a : b, hi = a < b ? b : a;
  lo = c < lo ? c : lo; hi = c > hi ? c : hi;
  lo = d < lo ? d : lo; hi = d > hi ? d : hi;
  *span = (int32_t)((uint32_t)hi - (uint32_t)lo);
  int32_t s1 = s + 1 >= n ? 0 : s + 1;
  *next = add(r, pick4(s1, k00, k10, k20, k30));
}
