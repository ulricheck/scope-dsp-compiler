/* Kernel v11-1 (IR-SUBSET-V11.md, compares as values): a gate with
 * hysteresis on an int32 control word. The gate opens (1) once the input
 * reaches the "on" threshold, closes (0) once it falls below the "off"
 * threshold, and otherwise keeps its previous state. Any word in the state
 * slot is read as a boolean (state != 0), so every 32-bit input word is in
 * the domain. Clang -O1 turns the if/else chain into a branch, a
 * `select i1 (icmp sge), i1 (icmp ne), i1 false` (logical and), a zext of
 * that i1 and an i32 phi. */
#include "sharc_kernel.h"
void gate_hyst(const int32_t *in, const int32_t *on, const int32_t *off, int32_t *state, int32_t *gate) {
  int32_t x = *in;
  int32_t g = *state != 0;
  if (x >= *on) g = 1;
  else if (x < *off) g = 0;
  *state = g;
  *gate = g;
}
