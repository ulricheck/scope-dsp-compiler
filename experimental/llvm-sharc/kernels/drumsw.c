/* Kernel v15-2 (IR-SUBSET-V15.md §1): a sparse switch on MIDI-like note
 * numbers (a drum map). Kick 35-36 (a range), snare 38 and 40, closed hat
 * 42 and 44, open hat 46, cymbals 49 and 57, and three marker words (-1 all
 * off, INT32_MAX and INT32_MIN) select a voice number and a gain; every
 * other note gives voice 15 at 1/8 gain. gate = 1 when the voice is 1..7. */
#include "sharc_kernel.h"
void drumsw(const int32_t *note, const float *vel, int32_t *voice, float *gain, int32_t *gate) {
  const float g = *vel;
  int32_t v;
  float k;
  switch (*note) {
    case 35: case 36: v = 1; k = g; break;
    case 38: case 40: v = 2; k = g * 0.75f; break;
    case 42: case 44: v = 3; k = g * 0.5f; break;
    case 46: v = 4; k = g * 0.625f; break;
    case 49: case 57: v = 5; k = g * 0.875f; break;
    case -1: v = 0; k = 0.0f; break;
    case 2147483647: v = 7; k = 1.0f; break;
    case -2147483647 - 1: v = 6; k = -1.0f; break;
    default: v = 15; k = g * 0.125f; break;
  }
  *voice = v;
  *gain = k;
  *gate = v >= 1 && v <= 7;
}
