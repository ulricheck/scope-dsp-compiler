/* NEGATIVE: division has no exact single SHARC instruction (RECIPS seed). */
#include "sharc_kernel.h"
void fdiv(const float *a, const float *b, const float *c, float *out) { *out = *a / *b + *c; }
