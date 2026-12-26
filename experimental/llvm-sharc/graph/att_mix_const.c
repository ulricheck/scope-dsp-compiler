/* Graph 2: as att_mix, but the mixer level is a compile-time constant 0.5
 * (a fixed patch setting), so constant propagation applies. */
#include "sharc_kernel.h"
void attenuverter(const float *in, const float *att, float *out);
void mixer2(const float *a, const float *b, const float *level, float *out);
void att_mix_const(const float *in1, const float *att1, const float *in2, const float *att2, float *out) {
  float t1, t2;
  static const float half = 0.5f;
  attenuverter(in1, att1, &t1);
  attenuverter(in2, att2, &t2);
  mixer2(&t1, &t2, &half, out);
}
