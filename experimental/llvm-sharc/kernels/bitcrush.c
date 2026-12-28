/* Kernel v10-2 (contract v0.10 shifter): bit crusher / q31 quantiser. The
 * param s is the number of dropped LSBs, with 0 <= s <= 31 (C and LLVM leave
 * other counts undefined; the emitted code stops the machine with
 * unsupported_number for them). Outputs: q = x with its s LSBs cleared
 * ((x >> s) << s: ASHIFT by the negated register count, then LSHIFT by the
 * count), the arithmetic and logical right shifts by s (ASHIFT/LSHIFT by the
 * negated count), x << s, a fixed gain of 1/8 (ASHIFT BY -3) and q as a float
 * (FLOAT BY -31). */
#include "sharc_kernel.h"
void bitcrush(const int32_t *in, const int32_t *drop, int32_t *q, int32_t *a, int32_t *u, int32_t *h, int32_t *g,
              float *qf) {
  int32_t x = *in, s = *drop;
  int32_t c = (int32_t)((uint32_t)(x >> s) << s);
  *q = c;
  *a = x >> s;
  *u = (int32_t)((uint32_t)x >> s);
  *h = (int32_t)((uint32_t)x << s);
  *g = x >> 3;
  *qf = __sharc_float_q31(c);
}
