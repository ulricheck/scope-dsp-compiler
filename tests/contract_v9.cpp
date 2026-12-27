#include "lab/contract_v9.hpp"
#include <type_traits>
static_assert(lab::v9::contract_minor == 9);
static_assert(std::is_aggregate_v<lab::v9::Instruction>);
static_assert(static_cast<int>(lab::v9::Op::float_by_i32) == 47);
static_assert(static_cast<int>(lab::v9::Op::dm_load_post) == 48);
static_assert(static_cast<int>(lab::v9::Op::dag_store_abs) == 58);
int main() {
  lab::v9::Machine m, m2;
  for (auto v : m.m) if (v != 0) return 1;
  for (auto v : m.b) if (v != 0) return 1;
  if (!(m == m2)) return 1;
  lab::v9::Instruction a{}, b{};
  if (a.mreg != 0 || a.dag != lab::v9::Dag::none || a.cond != lab::v9::Cond::always) return 1;
  b.mreg = 1;
  if (a == b) return 1;
  m2.b[3] = 1;
  return (m == m2) ? 1 : 0;
}
