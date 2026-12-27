#include "lab/contract_v5.hpp"
#include <type_traits>
static_assert(lab::v5::contract_minor == 5);
static_assert(std::is_aggregate_v<lab::v5::Instruction>);
static_assert(std::is_aggregate_v<lab::v5::Status>);
static_assert(static_cast<int>(lab::v5::Op::jump_pc) == 18);
int main() {
  lab::v5::Machine m, m2;
  for (auto v : m.r) if (v != 0) return 1;
  if (m.pending_slots != 0 || !m.pm.empty() || !m.dm.empty()) return 1;
  if (!(m == m2) || !(m.status == lab::v5::Status{})) return 1;
  lab::v5::Instruction a{}, b{};
  if (a.cond != lab::v5::Cond::always || a.ra || a.rs || a.rxa || a.rya || a.delayed) return 1;
  b.rs = 1;
  return (a == b) ? 1 : 0;
}
