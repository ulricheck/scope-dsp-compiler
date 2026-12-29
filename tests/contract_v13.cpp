// SPDX-License-Identifier: GPL-2.0-or-later
#include "lab/contract_v13.hpp"
#include <type_traits>
static_assert(lab::v13::contract_minor == 13);
static_assert(std::is_same_v<lab::v13::Status, lab::v12::Status>);
static_assert(std::is_same_v<lab::v13::Cond, lab::v12::Cond>);
// The v0.11 Op values keep their numbers; the v0.13 ops follow.
static_assert(static_cast<int>(lab::v13::Op::mode1_store) == static_cast<int>(lab::v12::Op::mode1_store));
static_assert(static_cast<int>(lab::v13::Op::mode1_store) == 90);
static_assert(static_cast<int>(lab::v13::Op::modify) == 91);
static_assert(static_cast<int>(lab::v13::Op::do_until) == 92);
static_assert(lab::v13::mode1_default == 0x000014FCu);
int main() {
  lab::v13::Machine m, m2;
  if (!(m == m2) || m.mode1 != 0x000014FCu || !(m.unknown == lab::v13::Status{})) return 1;
  lab::v13::Loop counter, cond;
  if (counter.term != lab::v13::Cond::always || counter.ending) return 1;  // a v0.12 loop is a counter loop
  cond.term = lab::v13::Cond::eq;
  m2.loop_stack.push_back(cond);
  m.loop_stack.push_back(counter);
  return (m == m2) ? 1 : 0;  // term is part of the state
}
