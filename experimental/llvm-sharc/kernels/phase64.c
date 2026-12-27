/* Kernel v8-3 (contract v0.8 carry chain): 64-bit phase accumulator kept as
 * two 32-bit state words. p += inc is lowered to Rn = Rx + Ry (lo, sets AC)
 * and Rn = Rx + Ry + CI (hi); a detuned second phase p - det uses
 * Rn = Rx - Ry and Rn = Rx - Ry + CI - 1. Both outputs are the high words. */
#include "sharc_kernel.h"
void phase64(const uint32_t *inc_lo, const uint32_t *inc_hi, const uint32_t *det_lo, const uint32_t *det_hi,
             uint32_t *ph_lo, uint32_t *ph_hi, uint32_t *out, uint32_t *out2) {
  uint64_t p = ((uint64_t)*ph_hi << 32) | *ph_lo;
  uint64_t inc = ((uint64_t)*inc_hi << 32) | *inc_lo;
  uint64_t det = ((uint64_t)*det_hi << 32) | *det_lo;
  p += inc;
  *ph_lo = (uint32_t)p;
  *ph_hi = (uint32_t)(p >> 32);
  *out = (uint32_t)(p >> 32);
  *out2 = (uint32_t)((p - det) >> 32);
}
