/* Kernel v13-4 (IR-SUBSET-V13.md, register spilling): a stress kernel, not a
 * musical one. Eight floats and six ints are loaded, a counted loop of six
 * passes updates all fourteen of them (each pass reads its neighbours, so all
 * stay live), four more inputs (g0, g1, j0, j1) are loaded before the loop and
 * only used after it, and a branch on sel chooses one of two ways to
 * combine everything. The loop counter, the hoisted constants and the carried
 * values exceed the sixteen data registers inside the loop and across the
 * branch. The floats keep their magnitude (each pass mixes with weights that
 * sum below 1 in magnitude), so normal inputs between 2^-6 and 2^6 stay
 * normal; the ints wrap as uint32. */
#include "sharc_kernel.h"
void stress13(const float *f0, const float *f1, const float *f2, const float *f3, const float *f4, const float *f5,
              const float *f6, const float *f7, const int32_t *i0, const int32_t *i1, const int32_t *i2, const int32_t *i3,
              const int32_t *i4, const int32_t *i5, const float *g0, const float *g1, const int32_t *j0,
              const int32_t *j1, const int32_t *sel, float *acc, uint32_t *hash, float *o0, float *o1, float *o2,
              float *o3, uint32_t *p0, uint32_t *p1, uint32_t *p2, int32_t *p3) {
  float a0 = *f0, a1 = *f1, a2 = *f2, a3 = *f3, a4 = *f4, a5 = *f5, a6 = *f6, a7 = *f7;
  uint32_t x0 = (uint32_t)*i0, x1 = (uint32_t)*i1, x2 = (uint32_t)*i2, x3 = (uint32_t)*i3, x4 = (uint32_t)*i4,
           x5 = (uint32_t)*i5;
  float h0 = *g0, h1 = *g1;
  uint32_t y0 = (uint32_t)*j0, y1 = (uint32_t)*j1;
  for (int k = 0; k < 6; ++k) {
    float b0 = a0 * 0.5f + a1 * 0.25f;
    float b1 = a1 * 0.5f - a2 * 0.125f;
    float b2 = a2 * 0.75f + a3 * 0.125f;
    float b3 = a3 * 0.5f - a4 * 0.25f;
    float b4 = a4 * 0.625f + a5 * 0.25f;
    float b5 = a5 * 0.5f + a6 * 0.375f;
    float b6 = a6 * 0.75f - a7 * 0.125f;
    float b7 = a7 * 0.5f + a0 * 0.25f;
    a0 = b0; a1 = b1; a2 = b2; a3 = b3; a4 = b4; a5 = b5; a6 = b6; a7 = b7;
    uint32_t z0 = x0 + x1, z1 = x1 ^ (x2 << 3), z2 = x2 - x3, z3 = x3 ^ (x4 >> 5), z4 = x4 + (x5 << 1),
             z5 = x5 ^ x0;
    x0 = z0; x1 = z1; x2 = z2; x3 = z3; x4 = z4; x5 = z5;
  }
  float s0, s1, s2, s3;
  uint32_t q0, q1, q2;
  if (*sel > 0) {
    s0 = a0 + a4 + h0;
    s1 = a1 - a5;
    s2 = a2 * h1 + a6;
    s3 = a3 - a7 * h0;
    q0 = x0 ^ x3 ^ y0;
    q1 = x1 + x4;
    q2 = x2 - x5 + y1;
  } else {
    s0 = a0 - a7;
    s1 = a1 + a6 * h1;
    s2 = a2 - a5 + h0;
    s3 = a3 * a4;
    q0 = x0 + x5 + y1;
    q1 = x1 ^ x4 ^ y0;
    q2 = x2 ^ (x3 << 2);
  }
  *o0 = s0; *o1 = s1; *o2 = s2; *o3 = s3;
  *p0 = q0; *p1 = q1; *p2 = q2;
  *p3 = (int32_t)(q0 ^ q1 ^ q2) > 0 ? 1 : 0;
  *acc = *acc * 0.5f + s0 * 0.25f;
  *hash = (*hash ^ q0) + q1;
}
