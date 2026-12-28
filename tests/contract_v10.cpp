#include "lab/contract_v10.hpp"
#include <type_traits>
static_assert(lab::v10::contract_minor == 10);
static_assert(std::is_aggregate_v<lab::v10::Instruction>);
static_assert(static_cast<int>(lab::v10::Op::dag_store_abs) == 58);
static_assert(static_cast<int>(lab::v10::Op::lshift_r) == 59);
static_assert(static_cast<int>(lab::v10::Op::fext_se_r) == 73);
static_assert(static_cast<int>(lab::v10::Op::lshift_i) == 74);
static_assert(static_cast<int>(lab::v10::Op::fext_se_i) == 88);
int main() {
  lab::v10::Machine m, m2;
  if (m.status.sv || m.status.sz || m.status.ss || !(m == m2)) return 1;
  m2.status.sz = true;
  return (m == m2) ? 1 : 0;
}
