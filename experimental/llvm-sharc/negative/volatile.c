/* NEGATIVE: volatile access. */
#include "sharc_kernel.h"
void vol(const float *a, const float *b, const float *c, float *out) { *out = *(volatile const float *)a * *b; (void)c; }
