/* Kernel v17-1 (IR-SUBSET-V17.md §4): a MIDI-clock divider, original code.
 * `midi` is an async_in midi pad: one 32-bit word, status << 16 | d1 << 8 | d2,
 * whose bit 31 the sender toggles on every new message (module/ASYNC-PADS.md
 * §3.3). `div` is an async_in i32 control. The kernel compares the word with
 * the last one it saw (state `last`): a changed bit 31 is a new message. A
 * clock message (status 0xF8) advances the tick counter; when it reaches
 * `div` (or at once when div <= 1) the counter restarts and `pulse` is 1.0 for
 * this sample. A start message (0xFA) resets the counter. `ticks` is the
 * counter after the sample. sharc-kc knows nothing about MIDI: the word is
 * read as an i32 and every test is ordinary integer code. */
#include "sharc_kernel.h"
void midiclk(const int32_t *midi, const int32_t *div, int32_t *last, int32_t *count, float *pulse, int32_t *ticks) {
  const int32_t w = *midi;
  const int32_t d = *div;
  int32_t c = *count;
  float p = 0.0f;
  if ((w ^ *last) < 0) { /* bit 31 differs: a new message */
    const int32_t st = w & 0x00FF0000; /* the status byte in place */
    if (st == 0x00F80000) {
      c = c + 1;
      if (c >= d) {
        c = 0;
        p = 1.0f;
      }
    } else if (st == 0x00FA0000) {
      c = 0;
    }
  }
  *last = w;
  *count = c;
  *pulse = p;
  *ticks = c;
}
