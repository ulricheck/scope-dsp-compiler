/* Kernel v15-1 (IR-SUBSET-V15.md §1): an 8-way mode selector. A param mode
 * word picks one of eight operations on two float inputs (pass, product,
 * negate, halve, magnitude, minimum, square, a constant) and a lamp code;
 * any other mode word (negative, 8 or more, the i32 extremes) gives 0.0 and
 * lamp 0. Clang keeps the `switch` (the cases compute different values, so
 * no lookup table); sharc-kc lowers it to compares and conditional jumps.
 * Products of inputs with magnitude 2^-6..2^6 stay normal, so every input
 * word of the test generator is in the domain. */
#include "sharc_kernel.h"
void modesel(const int32_t *mode, const float *x, const float *y, float *out, int32_t *lamp) {
  const float a = *x, b = *y;
  float v;
  int32_t l;
  switch (*mode) {
    case 0: v = a; l = 1; break;
    case 1: v = a * b; l = 2; break;
    case 2: v = -a; l = 4; break;
    case 3: v = a * 0.5f; l = 8; break;
    case 4: v = a < 0.0f ? -a : a; l = 16; break;
    case 5: v = a < b ? a : b; l = 32; break;
    case 6: v = b * b; l = 64; break;
    case 7: v = 2.0f; l = 128; break;
    default: v = 0.0f; l = 0; break;
  }
  *out = v;
  *lamp = l;
}
