/* Graph 1: two attenuverters into a two-input mixer (runtime level).
 * Temporaries t1, t2 are graph-internal wires: after inlining they become
 * SSA values (registers), not memory. */
#include "sharc_kernel.h"
void attenuverter(const float *in, const float *att, float *out);
void mixer2(const float *a, const float *b, const float *level, float *out);
void att_mix(const float *in1, const float *att1, const float *in2, const float *att2, const float *level, float *out) {
  float t1, t2;
  attenuverter(in1, att1, &t1);
  attenuverter(in2, att2, &t2);
  mixer2(&t1, &t2, level, out);
}
