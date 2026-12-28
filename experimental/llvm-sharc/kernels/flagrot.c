/* Kernel v10-4 (contract v0.10 shifter): flag word and rotates. Sets bit 3
 * (BSET), clears bit 17 (BCLR), toggles bit 31 (BTGL), rotates left by 7
 * (ROT BY 7), rotates left and right by a param count k (any 32-bit word:
 * the rotate uses k mod 32, so ROT BY Rk gets FEXT k BY 0:5, negated for the
 * right rotate) and merges the toggled word with x >> 9
 * (Rn = Rn OR LSHIFT BY -9). */
#include "sharc_kernel.h"
void flagrot(const uint32_t *in, const uint32_t *kp, uint32_t *set, uint32_t *clr, uint32_t *tgl, uint32_t *r7,
             uint32_t *rl, uint32_t *rr, uint32_t *mix) {
  uint32_t x = *in, k = *kp;
  *set = x | (1u << 3);
  *clr = x & ~(1u << 17);
  uint32_t t = x ^ (1u << 31);
  *tgl = t;
  *r7 = (x << 7) | (x >> 25);
  *rl = (x << (k & 31u)) | (x >> ((0u - k) & 31u));
  *rr = (x >> (k & 31u)) | (x << ((0u - k) & 31u));
  *mix = t | (x >> 9);
}
