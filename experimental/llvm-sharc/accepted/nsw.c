/* ACCEPTED since IR-SUBSET-V11.md (moved from negative/; the note below is the old reason). */
/* NEGATIVE: signed int add carries nsw (overflow is UB in C, wraps on SHARC). */
#include "sharc_kernel.h"
void nsw(const int32_t *a, const int32_t *b, const int32_t *c, int32_t *out) { *out = *a + *b + *c; }
