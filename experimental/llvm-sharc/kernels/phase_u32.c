/* Kernel 6b: integer phase accumulator, wraps modulo 2^32 (ALUSAT = 0). */
#include "sharc_kernel.h"
void phase_u32(const uint32_t *dp, uint32_t *phase, uint32_t *out) {
  uint32_t p = *phase + *dp;
  *phase = p;
  *out = p;
}
