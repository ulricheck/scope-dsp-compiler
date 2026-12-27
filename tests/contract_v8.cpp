#include "lab/contract_v8.hpp"
#include <type_traits>
static_assert(lab::v8::contract_minor == 8);
static_assert(std::is_aggregate_v<lab::v8::Instruction>);
static_assert(std::is_aggregate_v<lab::v8::Status>);
static_assert(static_cast<int>(lab::v8::Op::float_by_i32) == 47);
static_assert(static_cast<int>(lab::v8::Op::sub_i32) == 26);
int main() {
  lab::v8::Machine m, m2;
  for (auto v : m.r) if (v != 0) return 1;
  if (m.pending_slots != 0 || !m.pm.empty() || !m.dm.empty()) return 1;
  if (!(m == m2) || !(m.status == lab::v8::Status{})) return 1;
  lab::v8::Instruction a{}, b{};
  if (a.cond != lab::v8::Cond::always || a.ra || a.rs || a.rxa || a.rya || a.delayed || a.cop != lab::v8::Op::nop || a.else_compute || !m.pc_stack.empty() || a.count || !m.loop_stack.empty()) return 1;
  b.rs = 1;
  return (a == b) ? 1 : 0;
}
