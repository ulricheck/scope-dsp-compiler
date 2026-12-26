/* NEGATIVE: multiply-add built with -ffp-contract=fast (contract flags). */
#include "sharc_kernel.h"
void contract_fast(const float *a, const float *b, const float *c, float *out) { *out = *a * *b + *c; }
