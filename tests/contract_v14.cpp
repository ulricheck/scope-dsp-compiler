// SPDX-License-Identifier: GPL-2.0-or-later
#include "lab/contract_v14.hpp"
#include <type_traits>
static_assert(lab::v14::contract_minor == 14);
// v0.14 changes semantics only: every type is v0.13's.
static_assert(std::is_same_v<lab::v14::Machine, lab::v13::Machine>);
static_assert(std::is_same_v<lab::v14::Instruction, lab::v13::Instruction>);
static_assert(std::is_same_v<lab::v14::Op, lab::v13::Op>);
static_assert(std::is_same_v<lab::v14::Status, lab::v13::Status>);
static_assert(std::is_same_v<lab::v14::RunResult, lab::v13::RunResult>);
static_assert(static_cast<int>(lab::v14::Op::do_until) == 92);
int main() {
  lab::v14::Machine m;
  return (m.mode1 == 0x000014FCu && m.unknown == lab::v14::Status{}) ? 0 : 1;
}
