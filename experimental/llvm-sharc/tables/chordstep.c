/* Kernel v18-3 (IR-SUBSET-V18.md §4): a Chord-Steps-like chord table, original
 * code. `chords` holds 4 chords of 3 notes (12 i32 words, N not a power of
 * two). The selector is clamped to 0..3, so notes[sel * 3 + k] is in range.
 * A bass note is read at a position that only a dominating unsigned compare
 * bounds: `(uint32_t)pos < 12`, else the transpose value alone. */
#include "sharc_kernel.h"
void chordstep(const int32_t *chords, const int32_t *sel, const int32_t *pos, const int32_t *transpose, int32_t *n0,
               int32_t *n1, int32_t *n2, int32_t *bass) {
  int32_t c = *sel;
  c = c < 0 ? 0 : c;
  c = c > 3 ? 3 : c;
  const int32_t t = *transpose;
  *n0 = chords[c * 3] + t;
  *n1 = chords[c * 3 + 1] + t;
  *n2 = chords[c * 3 + 2] + t;
  const int32_t p = *pos;
  int32_t b = t;
  if ((uint32_t)p < 12u) b = chords[p] + t;
  *bass = b;
}
