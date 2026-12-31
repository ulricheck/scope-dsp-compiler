// SPDX-License-Identifier: GPL-2.0-or-later
#include "lab/contract_v17.hpp"
#include <type_traits>
static_assert(lab::v17::contract_minor == 17);
// v0.17: Op extends v0.13's list (same order), Cond is v0.16's.
static_assert(std::is_same_v<lab::v17::Cond, lab::v16::Cond>);
static_assert(std::is_same_v<lab::v17::Status, lab::v13::Status>);
static_assert(std::is_same_v<lab::v17::Error, lab::v13::Error>);
static_assert(static_cast<int>(lab::v17::Op::do_until) == static_cast<int>(lab::v13::Op::do_until));
static_assert(static_cast<int>(lab::v17::Op::mode1_load_abs) == static_cast<int>(lab::v13::Op::do_until) + 1);
static_assert(static_cast<int>(lab::v17::Op::bit_clr_mode1) == static_cast<int>(lab::v13::Op::do_until) + 3);
static_assert(lab::v17::mode1_rnd32 == 0x00010000u);
int main() {
  lab::v17::Machine m;
  lab::v17::Instruction ins;
  return (m.mode1 == 0x000014FCu && !m.mode1_settling && ins.cond == lab::v17::Cond::always) ? 0 : 1;
}
