/* Kernel 12 (contract v0.7 DO UNTIL LCE, count from a register): out = x * g^n
 * by repeated multiplication, n a 32-bit parameter. The kernel guards n to
 * 1..65535 (the DOMAIN_V7 LCNTR range); otherwise out = x. sharc-kc lowers
 * the guard to two add_i32 range tests and the loop to LCNTR = Rk, DO. */
#include "sharc_kernel.h"
void pow_n(const float *in, const float *g, const int32_t *n, float *out) {
  float y = *in;
  int32_t k = *n;
  if (k >= 1 && k <= 65535) {
    for (int32_t i = 0; i < k; i++) y = y * *g;
  }
  *out = y;
}
