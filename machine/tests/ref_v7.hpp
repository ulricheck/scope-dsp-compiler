// Test-only independent reference for contract v0.7 (machine lane).
// Written from DOMAIN_V7.md (with the §2 field checks of main 82f47d9) and the
// NOTES_V7.md precedence, not from execute_v7.cpp:
//  - every v0.6 op on a machine without active loops is delegated to the v0.6
//    reference ref6::exec (itself independent of execute_v6.cpp), on a
//    converted copy; count must be 0 first;
//  - a branch op with an active loop: the v0.6 reference decides the errors
//    that come before the loop rule (unsupported, bad_register, bad_sequence);
//    anything else it would return becomes unsupported_state, without change;
//  - DO: a flat list of field predicates, then a list of domain predicates on
//    64-bit values (end by << 8 >> 8 of the raw field), then one push;
//  - step: the next (pc, pending, stacks) is decided from a case table before
//    the instruction runs, then applied to a copy on ok.
#pragma once
#include "ref_v6.hpp"
#include "check_v7.hpp"

#include <vector>

namespace ref7 {

using mt7::Cond;
using mt7::Error;
using mt7::Instruction;
using mt7::Machine;
using mt7::Op;
using lab::v7::Loop;

inline lab::v6::Machine to6(const Machine& m) {
  lab::v6::Machine t;
  t.r = m.r; t.i = m.i; t.l = m.l;
  t.status = mt6::status_of(mt7::mask(m.status));
  t.pc = m.pc; t.pending_slots = m.pending_slots; t.pending_target = m.pending_target;
  t.pm = m.pm; t.dm = m.dm;
  for (const auto& g : m.regions) t.regions.push_back({g.first, g.last, g.readable, g.writable});
  t.pc_stack = m.pc_stack;
  return t;
}
inline void from6(Machine& m, const lab::v6::Machine& t) {  // loop_stack is kept
  m.r = t.r; m.i = t.i; m.l = t.l;
  m.status = mt7::status_of(mt6::mask(t.status));
  m.pc = t.pc; m.pending_slots = t.pending_slots; m.pending_target = t.pending_target;
  m.pm = t.pm; m.dm = t.dm;
  m.regions.clear();
  for (const auto& g : t.regions) m.regions.push_back({g.first, g.last, g.readable, g.writable});
  m.pc_stack = t.pc_stack;
}
inline lab::v6::Instruction to6(const Instruction& i) {
  lab::v6::Instruction j;
  j.op = static_cast<lab::v6::Op>(static_cast<unsigned>(i.op));
  j.cond = static_cast<lab::v6::Cond>(static_cast<unsigned>(i.cond));
  j.rn = i.rn; j.rx = i.rx; j.ry = i.ry; j.ireg = i.ireg; j.imm = i.imm; j.delayed = i.delayed;
  j.ra = i.ra; j.rs = i.rs; j.rxa = i.rxa; j.rya = i.rya;
  j.cop = static_cast<lab::v6::Op>(static_cast<unsigned>(i.cop));
  j.else_compute = i.else_compute;
  return j;
}

inline bool is_do(Op o) { return o == Op::do_lce || o == Op::do_lce_r; }
inline bool branch_op(Op o) { return ref6::jumpish(static_cast<lab::v6::Op>(static_cast<unsigned>(o))); }

inline Error exec_do(Machine& m, const Instruction& ins) {
  const bool imm_form = ins.op == Op::do_lce;
  const bool field_bad[] = {
      ins.imm > 0xffffffu, ins.count > 0xffffu, ins.cond != Cond::always, ins.delayed,
      ins.cop != Op::nop, ins.else_compute, imm_form && ins.rx != 0u, !imm_form && ins.count != 0u};
  for (bool b : field_bad)
    if (b) return Error::unsupported;
  if (!imm_form && ins.rx > 15u) return Error::bad_register;
  if (m.pending_slots != 0u) return Error::bad_sequence;
  const std::int64_t p = m.pc;
  const std::int64_t e = p + (static_cast<std::int32_t>(ins.imm << 8) >> 8);
  const std::uint64_t n = imm_form ? ins.count : m.r[ins.rx];
  std::vector<bool> bad = {e <= p, e > 0xffffff, n == 0u, n > 0xffffu, m.loop_stack.size() > 5u,
                           m.pc_stack.size() > 27u};
  if (!m.loop_stack.empty()) {
    if (m.pc_stack.empty()) {
      bad.push_back(true);
    } else {
      const std::int64_t eo = m.loop_stack.back().end, bo = m.pc_stack.back();
      bad.push_back(!(e + 3 <= eo));
      bad.push_back(!(bo <= p));
      bad.push_back(!(p + 3 <= eo));
    }
  }
  for (bool b : bad)
    if (b) return Error::unsupported_state;
  m.pc_stack.push_back(static_cast<std::uint32_t>(p + 1));
  m.loop_stack.push_back({static_cast<std::uint32_t>(e), static_cast<std::uint32_t>(n)});
  return Error::ok;
}

inline Error exec(Machine& m, const Instruction& ins) {
  if (static_cast<unsigned>(ins.op) > 25u || static_cast<unsigned>(ins.cond) > 6u) return Error::unsupported;
  if (is_do(ins.op)) return exec_do(m, ins);
  if (ins.count != 0u) return Error::unsupported;
  lab::v6::Machine t = to6(m);
  const Error e6 = static_cast<Error>(static_cast<unsigned>(ref6::exec(t, to6(ins))));
  if (branch_op(ins.op) && !m.loop_stack.empty()) {
    if (e6 == Error::unsupported || e6 == Error::bad_register || e6 == Error::bad_sequence) return e6;
    return Error::unsupported_state;
  }
  if (e6 == Error::ok) from6(m, t);
  return e6;
}

template <class Decode>
Error step(Machine& m, Decode decode) {
  if (m.pc > 0xffffffu || m.pm.count(m.pc) == 0u) return Error::bad_address;
  const auto d = decode(m.pm.at(m.pc));
  if (d.error != Error::ok) return d.error;
  if (!d.instruction.has_value()) return Error::unsupported;
  const Instruction ins = *d.instruction;
  enum class Next { seq, slot, target, branch, loop_back, loop_exit } next = Next::seq;
  if (m.pending_slots == 2u) next = Next::slot;
  else if (m.pending_slots == 1u) next = Next::target;
  const bool at_end = m.pending_slots == 0u && !m.loop_stack.empty() && m.loop_stack.back().end == m.pc;
  if (at_end)
    next = m.loop_stack.back().remaining >= 2u ? Next::loop_back : Next::loop_exit;
  if (m.pending_slots == 0u && branch_op(ins.op) && !ins.delayed && ins.cond <= Cond::gt &&
      ref6::cond_value(static_cast<lab::v6::Cond>(static_cast<unsigned>(ins.cond)),
                       mt6::status_of(mt7::mask(m.status))) == 1)
    next = Next::branch;  // only reached with no loop at this pc or a rejected branch
  // DOMAIN_V7 §3 address bound: at the loop end the loop rule decides the next pc.
  if (at_end) next = m.loop_stack.back().remaining >= 2u ? Next::loop_back : Next::loop_exit;
  const bool sequential = next == Next::seq || next == Next::slot || next == Next::loop_exit;
  if (sequential && std::uint64_t{m.pc} + 1u > 0xffffffu) return Error::bad_address;
  if (at_end && m.pc_stack.empty())
    return Error::unsupported_state;
  Machine n = m;
  const Error e = exec(n, ins);
  if (e != Error::ok) return e;
  switch (next) {
    case Next::branch: break;  // exec set pc (pending stays 0)
    case Next::target: n.pc = m.pending_target; n.pending_slots = 0; break;
    case Next::slot: n.pc = m.pc + 1u; n.pending_slots = 1; break;
    case Next::seq: n.pc = m.pc + 1u; break;  // a taken delayed branch set pending = 2 itself
    case Next::loop_back:
      n.loop_stack.back().remaining = m.loop_stack.back().remaining - 1u;
      n.pc = m.pc_stack.back();
      break;
    case Next::loop_exit:
      n.loop_stack.pop_back();
      n.pc_stack.pop_back();
      n.pc = m.pc + 1u;
      break;
  }
  m = n;
  return Error::ok;
}

}  // namespace ref7
