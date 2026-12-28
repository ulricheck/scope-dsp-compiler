/* Kernel v9-2 (contract v0.9): 8-tap FIR with a coefficient array and a
 * circular history of L = 8 words. The new sample is written at the index
 * pointer, which then advances by 1 and so points at the oldest sample; the
 * loop walks the whole history once (8 reads, each followed by an advance of
 * 1), so the pointer ends one word after where it started. c[] holds the
 * taps oldest-first: y = c[0] * x[n-7] + ... + c[7] * x[n]. The loop also
 * keeps a linear snapshot of the history, oldest first, in snap[]; the
 * advance call between its store and load forces the reload (Type 15 store,
 * then Type 4 load of the same element). */
#include "sharc_kernel.h"
void fir8(const float *x, const float *c, float *hist, float *snap, float *y) {
  __sharc_circ_write(hist, *x);
  __sharc_circ_advance(hist, 1);
  float acc = 0.0f;
  for (int k = 0; k < 8; ++k) {
    snap[k] = __sharc_circ_read(hist, 0);
    __sharc_circ_advance(hist, 1);
    acc = acc + c[k] * snap[k];
  }
  *y = acc;
}
