/* NEGATIVE: compare used as a value (zext), not as a select condition. */
#include "sharc_kernel.h"
void oge(const float *a, const float *b, const float *c, float *out) { *out = (float)(*a >= *b) * *c; }
