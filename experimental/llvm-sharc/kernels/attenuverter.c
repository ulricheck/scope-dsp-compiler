/* Kernel 2: attenuverter, out = in * att with att in [-1, 1].
 * The knob range is enforced by the host when it writes the parameter slot
 * (as SCOPE scales parameters host-side); the DSP side is one multiply. */
#include "sharc_kernel.h"
void attenuverter(const float *in, const float *att, float *out) {
  *out = *in * *att;
}
