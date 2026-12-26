/* Graph-compilation library kernels (original). A one-sample delay is split
 * into a read half (start of sample) and a write half (end of sample) so a
 * feedback loop can be scheduled in one straight-line body. */
#include "sharc_kernel.h"
void delay_read(const float *z, float *out) { *out = *z; }
void delay_write(const float *in, float *z) { *z = *in; }
