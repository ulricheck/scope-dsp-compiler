/* Kernel v12-1 (IR-SUBSET-V12.md §1, loads through a chosen pointer): an
 * input switch. Clang 18 -O1 merges the loads of each choice into one load
 * through a chosen pointer:
 *   out  = cv > 0 ? a : b                       select of two pointers;
 *   out3 = sel < 0 ? a : sel > 9 ? b : c        a select of a select;
 *   out4 = cv > 1 ? a : cv < -1 ? b : k > 3 ? c : d
 *                                               a three-entry pointer phi
 *                                               whose third entry is a select;
 *   iout = (unsigned)sel < 4 ? ia : ib          i32 candidates, unsigned compare;
 *   hold = cv > 1 ? a : hold                    a sample and hold: one candidate
 *                                               is the state slot itself, which
 *                                               is then stored;
 *   count = cv > 1 ? ia : ib                    the same condition, i32.
 * Input domain: the float inputs and the float state must be in N0 (finite
 * normal or +0) when they are chosen; an input that is not chosen may hold
 * any word (it is loaded but not read). cv is always compared, so it must be
 * in N0. sel, ia, ib and k: every word. */
#include "sharc_kernel.h"
void chooser(const float *a, const float *b, const float *c, const float *d, const int32_t *sel, const float *cv,
             const int32_t *k, const int32_t *ia, const int32_t *ib, float *hold, float *out, float *out3, float *out4,
             int32_t *iout, float *held, int32_t *count) {
  const float x = *cv;
  *out = x > 0.0f ? *a : *b;
  const int32_t s = *sel;
  float v;
  if (s < 0) v = *a;
  else if (s > 9) v = *b;
  else v = *c;
  *out3 = v;
  float w;
  if (x > 1.0f) w = *a;
  else if (x < -1.0f) w = *b;
  else if (*k > 3) w = *c;
  else w = *d;
  *out4 = w;
  *iout = (uint32_t)s < 4u ? *ia : *ib;
  float h;
  int32_t n;
  if (x > 1.0f) {
    h = *a;
    n = *ia;
  } else {
    h = *hold;
    n = *ib;
  }
  *hold = h;
  *held = h;
  *count = n;
}
