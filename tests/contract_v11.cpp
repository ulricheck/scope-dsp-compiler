#include "lab/contract_v11.hpp"
#include <type_traits>
static_assert(lab::v11::contract_minor == 11);
static_assert(std::is_aggregate_v<lab::v11::Instruction>);
static_assert(static_cast<int>(lab::v11::Op::fext_se_i) == 88);  // v0.10 numbering unchanged
static_assert(static_cast<int>(lab::v11::Op::mode1_store_abs) == 89);
static_assert(static_cast<int>(lab::v11::Op::mode1_store) == 90);
static_assert(lab::v11::mode1_required_zero == ((1u << 0) | (1u << 1) | (1u << 13) | (1u << 15)));
static_assert(lab::v11::mode1_rnd32 == (1u << 16));
int main() {
  lab::v11::Machine m, m2;
  if (m.mode1 != 0x00010000u || m.x[3] != 0 || !(m == m2)) return 1;
  m2.x[3] = 0x80;
  if (m == m2) return 1;
  m2 = m;
  m2.mode1 = 0;
  return (m == m2) ? 1 : 0;
}
