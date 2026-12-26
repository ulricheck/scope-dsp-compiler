#include "lab/contract_v2.hpp"
#include <type_traits>
static_assert(lab::v2::contract_minor == 2);
static_assert(std::is_aggregate_v<lab::v2::Instruction>);
int main() {
  lab::v2::Machine m;
  for (auto v : m.r) if (v != 0) return 1;
  if (m.pending_slots != 0 || !m.pm.empty() || !m.dm.empty()) return 1;
  lab::v2::Machine m2;
  if (!(m == m2)) return 1;  // Machine (incl. Region) must be comparable
  lab::v2::Instruction a{}, b{};
  return a == b ? 0 : 1;
}
