#include "lab/contract_v4.hpp"
#include <type_traits>
static_assert(lab::v4::contract_minor == 4);
static_assert(std::is_aggregate_v<lab::v4::Instruction>);
static_assert(std::is_aggregate_v<lab::v4::Status>);
static_assert(static_cast<int>(lab::v4::Op::mf_mul_addsub) == 17);
int main() {
  lab::v4::Machine m, m2;
  for (auto v : m.r) if (v != 0) return 1;
  if (m.pending_slots != 0 || !m.pm.empty() || !m.dm.empty()) return 1;
  if (!(m == m2) || !(m.status == lab::v4::Status{})) return 1;
  lab::v4::Instruction a{}, b{};
  if (a.cond != lab::v4::Cond::always || a.ra || a.rs || a.rxa || a.rya || a.delayed) return 1;
  b.rs = 1;
  return (a == b) ? 1 : 0;
}
