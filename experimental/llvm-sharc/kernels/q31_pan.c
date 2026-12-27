/* Kernel v8-1 (contract v0.8 conversions): 1.31 mono in, float pan law,
 * two 1.31 outputs. The input is converted with FLOAT Rx BY -31, the gains
 * are float, and each output goes back to 1.31 with FIX Fx BY 31 (round to
 * nearest even). A second input word is scaled by a register exponent
 * (FLOAT Rx BY Ry, FIX Fx BY Ry) to test the general builtins. */
#include "sharc_kernel.h"
void q31_pan(const int32_t *in, const float *pan, const int32_t *aux, const int32_t *sh,
             int32_t *outl, int32_t *outr, int32_t *outa) {
  float v = __sharc_float_q31(*in);
  float p = *pan;
  float q = 1.0f - p;
  *outl = __sharc_fix_q31(v * q);
  *outr = __sharc_fix_q31(v * p);
  int32_t s = *sh;
  float a = __sharc_float_by(*aux, s);
  *outa = __sharc_fix_by(a * p, (int32_t)(0u - (uint32_t)s));
}
