#include "lab/contract_v3.hpp"
#include <type_traits>
static_assert(lab::v3::contract_minor == 3);
static_assert(lab::v3::contract_patch == 1);
static_assert(std::is_aggregate_v<lab::v3::Instruction>);
static_assert(std::is_aggregate_v<lab::v3::Status>);
int main() {
  lab::v3::Machine m, m2;
  for (auto v : m.r) if (v != 0) return 1;
  if (m.pending_slots != 0 || !m.pm.empty() || !m.dm.empty()) return 1;
  if (!(m == m2) || !(m.status == lab::v3::Status{})) return 1;
  lab::v3::Instruction a{}, b{};
  if (a.cond != lab::v3::Cond::always) return 1;
  return a == b ? 0 : 1;
}
