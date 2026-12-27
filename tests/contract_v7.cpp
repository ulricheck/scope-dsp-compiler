#include "lab/contract_v7.hpp"
#include <type_traits>
static_assert(lab::v7::contract_minor == 7);
static_assert(std::is_aggregate_v<lab::v7::Instruction>);
static_assert(std::is_aggregate_v<lab::v7::Status>);
static_assert(static_cast<int>(lab::v7::Op::do_lce_r) == 25);
int main() {
  lab::v7::Machine m, m2;
  for (auto v : m.r) if (v != 0) return 1;
  if (m.pending_slots != 0 || !m.pm.empty() || !m.dm.empty()) return 1;
  if (!(m == m2) || !(m.status == lab::v7::Status{})) return 1;
  lab::v7::Instruction a{}, b{};
  if (a.cond != lab::v7::Cond::always || a.ra || a.rs || a.rxa || a.rya || a.delayed || a.cop != lab::v7::Op::nop || a.else_compute || !m.pc_stack.empty() || a.count || !m.loop_stack.empty()) return 1;
  b.rs = 1;
  return (a == b) ? 1 : 0;
}
