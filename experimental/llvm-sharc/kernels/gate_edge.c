/* Kernel v11-3 (IR-SUBSET-V11.md, compares as values): "on and sounding"
 * and an edge detector. The gate is open while the input reaches the
 * threshold and the level is above the floor (two compares joined by a
 * logical and, which Clang -O1 turns into a branch and an i1 phi). The
 * previous gate is a state word (any word, read as prev != 0). Outputs: the
 * gate (zext), the rising edge (gate and not prev), any edge (gate xor prev),
 * the gate as a mask 0/-1 (sext), and a select on (gate or prev) between the
 * input and the level. Every 32-bit input word is in the domain. */
#include "sharc_kernel.h"
void gate_edge(const int32_t *in, const int32_t *lvl, const int32_t *thr, const int32_t *floor_, int32_t *prev,
               int32_t *gate, int32_t *rise, int32_t *edge, int32_t *mask, int32_t *sel) {
  int32_t x = *in, l = *lvl;
  int32_t g = x >= *thr && l > *floor_;
  int32_t p = *prev != 0;
  *gate = g;
  *rise = g && !p;
  *edge = g ^ p;
  *mask = -g;
  *sel = (g || p) ? x : l;
  *prev = g;
}
