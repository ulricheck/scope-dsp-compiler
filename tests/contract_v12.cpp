// SPDX-License-Identifier: GPL-2.0-or-later
#include "lab/contract_v12.hpp"
#include <type_traits>
static_assert(lab::v12::contract_minor == 12);
static_assert(std::is_same_v<lab::v12::Instruction, lab::v11::Instruction>);  // no new forms
static_assert(std::is_same_v<lab::v12::Status, lab::v11::Status>);
static_assert(static_cast<int>(lab::v12::Op::mode1_store) == 90);
static_assert(lab::v12::mode1_default == 0x000014FCu);
int main() {
  lab::v12::Machine m, m2;
  if (m.mode1 != 0x000014FCu || !(m.unknown == lab::v12::Status{}) || !(m == m2)) return 1;
  m2.unknown.av = true;  // the unknown set is part of the state
  return (m == m2) ? 1 : 0;
}
