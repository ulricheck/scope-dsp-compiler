/* Kernel v13-2 (IR-SUBSET-V13.md, register spilling): an arpeggiator. The
 * note table is eight state words n0..n7 (as played, latest first) and a
 * note count cnt (0..8). A rising edge of the key gate (gate > 0 now, gprev
 * == 0) pushes the key into the table (n0 takes it, n7 drops out) and counts
 * up to 8; clear != 0 empties the table. A rising clock edge (clk > 0 now,
 * cprev == 0) steps the position pos through the first cnt notes in the mode
 * mode: 0 up, 1 down, 2 up-down (bouncing, dir = +1/-1), any other word
 * means up; each wrap of up or down moves the octave oct through 0..range-1
 * (range 1..4; any other word means 1). The stored pos, dir and oct may be
 * any word; they are first brought back into range. Outputs: the note number
 * n[pos] + 12 * oct (wrapping i32), its pitch in volts (note / 12, f32; the
 * note is clamped to -120..120 first, so the conversion is exact), a gate
 * (10 while the clock is high and the table is not empty), pos, oct, and the
 * lowest and highest note held. Every 32-bit input and state word is in the
 * domain. */
#include "sharc_kernel.h"
static int32_t pick(int32_t p, int32_t a0, int32_t a1, int32_t a2, int32_t a3, int32_t a4, int32_t a5, int32_t a6,
                    int32_t a7) {
  int32_t lo = p < 2 ? (p < 1 ? a0 : a1) : (p < 3 ? a2 : a3);
  int32_t hi = p < 6 ? (p < 5 ? a4 : a5) : (p < 7 ? a6 : a7);
  return p < 4 ? lo : hi;
}
void arp8(const int32_t *clk, const int32_t *gate, const int32_t *key, const int32_t *clear, const int32_t *mode,
          const int32_t *range, int32_t *cprev, int32_t *gprev, int32_t *cnt, int32_t *pos, int32_t *dir, int32_t *oct,
          int32_t *n0, int32_t *n1, int32_t *n2, int32_t *n3, int32_t *n4, int32_t *n5, int32_t *n6, int32_t *n7,
          int32_t *note, float *cv, int32_t *gout, int32_t *pout, int32_t *oout, int32_t *lowest, int32_t *highest) {
  int32_t ghigh = *gate > 0;
  int32_t push = ghigh && !*gprev;
  *gprev = ghigh;
  int32_t t0 = *n0, t1 = *n1, t2 = *n2, t3 = *n3, t4 = *n4, t5 = *n5, t6 = *n6, t7 = *n7;
  int32_t c = *cnt;
  if (c < 0 || c > 8) c = 0;
  if (push) {
    t7 = t6; t6 = t5; t5 = t4; t4 = t3; t3 = t2; t2 = t1; t1 = t0;
    t0 = *key;
    if (c < 8) c = c + 1;
  }
  if (*clear) c = 0;
  *n0 = t0; *n1 = t1; *n2 = t2; *n3 = t3; *n4 = t4; *n5 = t5; *n6 = t6; *n7 = t7;
  *cnt = c;
  int32_t r = *range;
  if (r < 1 || r > 4) r = 1;
  int32_t m = *mode;
  int32_t p = *pos, d = *dir, o = *oct;
  if (c == 0 || p < 0 || p >= c) p = 0;
  if (d != -1) d = 1;
  if (o < 0 || o >= r) o = 0;
  int32_t chigh = *clk > 0;
  int32_t step = chigh && !*cprev;
  *cprev = chigh;
  /* All three modes are computed and the mode chooses (Clang turns an
   * if/else chain on mode == 1, mode == 2 into a switch, which the subset
   * rejects; selects are accepted). */
  int32_t pu = p + 1, ou = o;
  if (pu >= c) {
    pu = 0;
    ou = o + 1;
    if (ou >= r) ou = 0;
  }
  int32_t pd = p - 1, od = o;
  if (pd < 0) {
    pd = c - 1;
    od = o - 1;
    if (od < 0) od = r - 1;
  }
  int32_t pb = p + d, db = d;
  if (pb >= c) { pb = c - 2; db = -1; }
  if (pb < 0) { pb = 1; db = 1; }
  if (c == 1) pb = 0;
  if (step && c > 0) {
    int32_t down = m == 1, bounce = m == 2;
    p = down ? pd : bounce ? pb : pu;
    o = down ? od : bounce ? o : ou;
    d = bounce ? db : d;
  }
  *pos = p;
  *dir = d;
  *oct = o;
  int32_t v = pick(p, t0, t1, t2, t3, t4, t5, t6, t7);
  int32_t nn = (int32_t)((uint32_t)v + 12u * (uint32_t)o);
  *note = nn;
  int32_t q = nn < -120 ? -120 : nn > 120 ? 120 : nn;
  *cv = (float)q * (1.0f / 12.0f);
  *gout = chigh && c > 0 ? 10 : 0;
  *pout = p;
  *oout = o;
  int32_t lo = t0, hi = t0;
  if (c > 1) { lo = t1 < lo ? t1 : lo; hi = t1 > hi ? t1 : hi; }
  if (c > 2) { lo = t2 < lo ? t2 : lo; hi = t2 > hi ? t2 : hi; }
  if (c > 3) { lo = t3 < lo ? t3 : lo; hi = t3 > hi ? t3 : hi; }
  if (c > 4) { lo = t4 < lo ? t4 : lo; hi = t4 > hi ? t4 : hi; }
  if (c > 5) { lo = t5 < lo ? t5 : lo; hi = t5 > hi ? t5 : hi; }
  if (c > 6) { lo = t6 < lo ? t6 : lo; hi = t6 > hi ? t6 : hi; }
  if (c > 7) { lo = t7 < lo ? t7 : lo; hi = t7 > hi ? t7 : hi; }
  *lowest = c > 0 ? lo : 0;
  *highest = c > 0 ? hi : 0;
}
