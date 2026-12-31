/* Kernel v15-3 (IR-SUBSET-V15.md §2): a dense switch with constant results,
 * which Clang turns into two lookup tables (@switch.table.*) behind an
 * unsigned range test. sharc-kc rewrites each table back into a switch on
 * the index (one case per distinct value) and lowers that like any switch.
 * chord 0..5: major, minor, diminished, augmented, sus4, sus2; other words:
 * the root alone. */
#include "sharc_kernel.h"
void chordtab(const int32_t *chord, const int32_t *root, int32_t *third, int32_t *fifth) {
  int32_t t, f;
  switch (*chord) {
    case 0: t = 4; f = 7; break;
    case 1: t = 3; f = 7; break;
    case 2: t = 3; f = 6; break;
    case 3: t = 4; f = 8; break;
    case 4: t = 5; f = 7; break;
    case 5: t = 2; f = 7; break;
    default: t = 0; f = 0; break;
  }
  const int32_t r = *root & 127;
  *third = r + t;
  *fifth = r + f;
}
