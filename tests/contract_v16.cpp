// SPDX-License-Identifier: GPL-2.0-or-later
#include "lab/contract_v16.hpp"
#include <type_traits>
static_assert(lab::v16::contract_minor == 16);
// v0.16: new Cond (sz, not_sz) and the types that carry it; Op, Status, Error are v0.13's.
static_assert(std::is_same_v<lab::v16::Op, lab::v13::Op>);
static_assert(std::is_same_v<lab::v16::Status, lab::v13::Status>);
static_assert(std::is_same_v<lab::v16::Error, lab::v13::Error>);
static_assert(!std::is_same_v<lab::v16::Cond, lab::v13::Cond>);
static_assert(static_cast<int>(lab::v16::Cond::gt) == static_cast<int>(lab::v13::Cond::gt));
static_assert(static_cast<int>(lab::v16::Cond::not_sz) == static_cast<int>(lab::v13::Cond::gt) + 2);
static_assert(static_cast<int>(lab::v16::Op::do_until) == 92);
int main() {
  lab::v16::Machine m;
  lab::v16::Instruction ins;
  return (m.mode1 == 0x000014FCu && m.unknown == lab::v16::Status{} && ins.cond == lab::v16::Cond::always) ? 0 : 1;
}
