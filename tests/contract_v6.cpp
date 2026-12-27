#include "lab/contract_v6.hpp"
#include <type_traits>
static_assert(lab::v6::contract_minor == 6);
static_assert(std::is_aggregate_v<lab::v6::Instruction>);
static_assert(std::is_aggregate_v<lab::v6::Status>);
static_assert(static_cast<int>(lab::v6::Op::call_pc6) == 23);
int main() {
  lab::v6::Machine m, m2;
  for (auto v : m.r) if (v != 0) return 1;
  if (m.pending_slots != 0 || !m.pm.empty() || !m.dm.empty()) return 1;
  if (!(m == m2) || !(m.status == lab::v6::Status{})) return 1;
  lab::v6::Instruction a{}, b{};
  if (a.cond != lab::v6::Cond::always || a.ra || a.rs || a.rxa || a.rya || a.delayed || a.cop != lab::v6::Op::nop || a.else_compute || !m.pc_stack.empty()) return 1;
  b.rs = 1;
  return (a == b) ? 1 : 0;
}
