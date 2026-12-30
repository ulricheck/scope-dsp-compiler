/* Kernel v14-1 (IR-SUBSET-V14.md, contract v0.16 bit tests): a bit-flag
 * gate. The flag word is flags XOR invert. Bits 0, 1, 14 and 30 gate the four
 * float inputs (0.0 when the bit is clear), bit 8 swaps outputs 0 and 3,
 * bit 4 resets a hold counter that otherwise counts up to 1000, bit 20
 * selects the lamp code (10 or -3) and bit 25 is passed out as 0/1. Every
 * flag test is `(f & (1 << p))` with a constant p: BTST Rf BY p, then
 * IF SZ / IF NOT SZ. Every 32-bit word is in the domain for the i32 inputs;
 * the float inputs are only selected (copied), never computed with. */
#include "sharc_kernel.h"
void bitgate(const float *in0, const float *in1, const float *in2, const float *in3, const int32_t *flags,
             const int32_t *invert, float *out0, float *out1, float *out2, float *out3, int32_t *hold, int32_t *lamp,
             int32_t *on) {
  const int32_t f = *flags ^ *invert;
  const float x0 = *in0, x1 = *in1, x2 = *in2, x3 = *in3;
  float a = (f & 1) ? x0 : 0.0f;
  float b = (f & 2) ? x1 : 0.0f;
  float c = (f & (1 << 14)) ? x2 : 0.0f;
  float d = (f & (1 << 30)) ? x3 : 0.0f;
  if (f & (1 << 8)) {
    float t = a;
    a = d;
    d = t;
  }
  *out0 = a;
  *out1 = b;
  *out2 = c;
  *out3 = d;
  int32_t h = *hold;
  if (f & 16) h = 0;
  else if (h < 1000) h = h + 1;
  *hold = h;
  *lamp = (f & (1 << 20)) ? 10 : -3;
  *on = (f & (1 << 25)) != 0;
}
