/* NEGATIVE: binary64 arithmetic (fpext / fmul double / fptrunc). Note that
 * (float)((double)a * (double)b) is narrowed to one float fmul by clang -O1
 * (exact), so the constant 0.1 (not a binary32 value) is used here. */
#include "sharc_kernel.h"
void dbl(const float *a, const float *b, const float *c, float *out) { *out = (float)((double)*a * 0.1); (void)b; (void)c; }
