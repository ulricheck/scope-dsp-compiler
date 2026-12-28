/* Kernel v10-3 (contract v0.10 shifter): 12-bit field pack and unpack.
 * Unpacks an unsigned 12-bit field at bit 4 (FEXT 4:12), a signed 12-bit
 * field at bit 12 (FEXT 12:12 (SE)), a signed 16-bit field at bit 4 and the
 * signed low byte (FEXT (SE)); packs a at bits 20..31, the low 12 bits of b
 * at bits 8..19 (Rn = Rn OR FDEP) and a valid flag at bit 2 (BSET), and packs
 * c above the low half of the word (FEXT 0:16, then Rn = Rn OR LSHIFT). The
 * casts to signed types rely on the modular conversion of GCC and clang. */
#include "sharc_kernel.h"
void field12(const uint32_t *word, const uint32_t *a, const uint32_t *b, const uint32_t *c, int32_t *ua, int32_t *sb,
             int32_t *s16, int32_t *s8, uint32_t *packed, uint32_t *pk2) {
  uint32_t w = *word;
  *ua = (int32_t)((w >> 4) & 0xFFFu);
  *sb = (int32_t)(w << 8) >> 20;
  *s16 = (int16_t)(w >> 4);
  *s8 = (int8_t)w;
  uint32_t p = *a << 20;
  p |= (*b & 0xFFFu) << 8;
  p |= 1u << 2;
  *packed = p;
  *pk2 = (*c << 16) | (w & 0xFFFFu);
}
