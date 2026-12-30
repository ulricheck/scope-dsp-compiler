/* Kernel v11-2 (IR-SUBSET-V11.md, compares as values): the gate with
 * hysteresis on a float input, with float thresholds. The gate opens once
 * x >= on, closes once x < off, and otherwise keeps the state word (any word,
 * read as state != 0). It also passes the input through while the gate is
 * open (a float select on the i32 gate). Input domain: in, on and off must
 * be finite binary32 values that are normal or +0; NaN, +-Inf, -0 and
 * subnormals are outside it (IR-SUBSET.md §5, COMP(Fx, Fy) of DOMAIN_V3).
 * Clang -O1 gives two fcmp branches (one `ult`, one `olt`) into a
 * three-input i32 phi. */
#include "sharc_kernel.h"
void gate_hyst_f(const float *in, const float *on, const float *off, int32_t *state, int32_t *gate, float *out) {
  float x = *in;
  int32_t g = *state != 0;
  if (x >= *on) g = 1;
  else if (x < *off) g = 0;
  *state = g;
  *gate = g;
  *out = g ? x : 0.0f;
}
