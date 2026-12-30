/* Kernel v13-1 (IR-SUBSET-V13.md, register spilling): a 16-stage shift
 * register in one pass. A rising clock edge (clk > 0 now, prev == 0) shifts
 * the sixteen stages s0..s15 by one (s15 drops out, s0 takes the data word);
 * rst != 0 clears every stage. Outputs: the sixteen stages after the update,
 * their wrapping sum, their XOR, and a 16-bit pattern of the stages' low bits
 * (bit i = s_i & 1). All sixteen old stages are live while the new ones are
 * chosen, so the kernel needs more than the sixteen data registers. Written
 * out stage by stage (no local array: an alloca is outside the subset).
 * Every 32-bit input word is in the domain. */
#include "sharc_kernel.h"
void shift16(const int32_t *clk, const int32_t *data, const int32_t *rst, int32_t *prev, int32_t *s0, int32_t *s1,
             int32_t *s2, int32_t *s3, int32_t *s4, int32_t *s5, int32_t *s6, int32_t *s7, int32_t *s8, int32_t *s9,
             int32_t *s10, int32_t *s11, int32_t *s12, int32_t *s13, int32_t *s14, int32_t *s15, int32_t *o0, int32_t
             *o1, int32_t *o2, int32_t *o3, int32_t *o4, int32_t *o5, int32_t *o6, int32_t *o7, int32_t *o8, int32_t
             *o9, int32_t *o10, int32_t *o11, int32_t *o12, int32_t *o13, int32_t *o14, int32_t *o15, uint32_t *sum,
             int32_t *parity, uint32_t *bits) {
  int32_t high = *clk > 0;
  int32_t rise = high && !*prev;
  int32_t clr = *rst != 0;
  *prev = high;
  int32_t v0 = *s0;
  int32_t v1 = *s1;
  int32_t v2 = *s2;
  int32_t v3 = *s3;
  int32_t v4 = *s4;
  int32_t v5 = *s5;
  int32_t v6 = *s6;
  int32_t v7 = *s7;
  int32_t v8 = *s8;
  int32_t v9 = *s9;
  int32_t v10 = *s10;
  int32_t v11 = *s11;
  int32_t v12 = *s12;
  int32_t v13 = *s13;
  int32_t v14 = *s14;
  int32_t v15 = *s15;
  int32_t n0 = clr ? 0 : rise ? *data : v0;
  int32_t n1 = clr ? 0 : rise ? v0 : v1;
  int32_t n2 = clr ? 0 : rise ? v1 : v2;
  int32_t n3 = clr ? 0 : rise ? v2 : v3;
  int32_t n4 = clr ? 0 : rise ? v3 : v4;
  int32_t n5 = clr ? 0 : rise ? v4 : v5;
  int32_t n6 = clr ? 0 : rise ? v5 : v6;
  int32_t n7 = clr ? 0 : rise ? v6 : v7;
  int32_t n8 = clr ? 0 : rise ? v7 : v8;
  int32_t n9 = clr ? 0 : rise ? v8 : v9;
  int32_t n10 = clr ? 0 : rise ? v9 : v10;
  int32_t n11 = clr ? 0 : rise ? v10 : v11;
  int32_t n12 = clr ? 0 : rise ? v11 : v12;
  int32_t n13 = clr ? 0 : rise ? v12 : v13;
  int32_t n14 = clr ? 0 : rise ? v13 : v14;
  int32_t n15 = clr ? 0 : rise ? v14 : v15;
  *s0 = n0;
  *s1 = n1;
  *s2 = n2;
  *s3 = n3;
  *s4 = n4;
  *s5 = n5;
  *s6 = n6;
  *s7 = n7;
  *s8 = n8;
  *s9 = n9;
  *s10 = n10;
  *s11 = n11;
  *s12 = n12;
  *s13 = n13;
  *s14 = n14;
  *s15 = n15;
  *o0 = n0;
  *o1 = n1;
  *o2 = n2;
  *o3 = n3;
  *o4 = n4;
  *o5 = n5;
  *o6 = n6;
  *o7 = n7;
  *o8 = n8;
  *o9 = n9;
  *o10 = n10;
  *o11 = n11;
  *o12 = n12;
  *o13 = n13;
  *o14 = n14;
  *o15 = n15;
  *sum = (uint32_t)n0 + (uint32_t)n1 + (uint32_t)n2 + (uint32_t)n3 + (uint32_t)n4 + (uint32_t)n5 + (uint32_t)n6 +
      (uint32_t)n7 + (uint32_t)n8 + (uint32_t)n9 + (uint32_t)n10 + (uint32_t)n11 + (uint32_t)n12 + (uint32_t)n13 +
      (uint32_t)n14 + (uint32_t)n15;
  *parity = n0 ^ n1 ^ n2 ^ n3 ^ n4 ^ n5 ^ n6 ^ n7 ^ n8 ^ n9 ^ n10 ^ n11 ^ n12 ^ n13 ^ n14 ^ n15;
  *bits = (((uint32_t)n0 & 1u) << 0) | (((uint32_t)n1 & 1u) << 1) | (((uint32_t)n2 & 1u) << 2) | (((uint32_t)n3 &
      1u) << 3) | (((uint32_t)n4 & 1u) << 4) | (((uint32_t)n5 & 1u) << 5) | (((uint32_t)n6 & 1u) << 6) |
      (((uint32_t)n7 & 1u) << 7) | (((uint32_t)n8 & 1u) << 8) | (((uint32_t)n9 & 1u) << 9) | (((uint32_t)n10 & 1u)
      << 10) | (((uint32_t)n11 & 1u) << 11) | (((uint32_t)n12 & 1u) << 12) | (((uint32_t)n13 & 1u) << 13) |
      (((uint32_t)n14 & 1u) << 14) | (((uint32_t)n15 & 1u) << 15);
}
