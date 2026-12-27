// Test-only independent reference for contract v0.9 (machine lane).
// Written from DOMAIN_V9.md and the NOTES_V9.md precedence, not from
// execute_v9.cpp, with different methods:
//  - v0.8 instructions go to ref8::exec on a converted machine. For Type 15
//    dm_load / dm_store the converted machine has L = 0 (DOMAIN_V9 §3: the
//    premodify ignores L), and the real L, M and B are carried around ref8;
//  - circular postmodify: the domain checks are done on unsigned 64-bit
//    offsets from B, and the new index is B + ((I - B + M) mod L) with a
//    Euclidean remainder, instead of the UM p. 4-10 case split (equal inside
//    the domain since |M| < L);
//  - linear address and update arithmetic on uint64 with explicit masks;
//  - access checks through std::any_of over the region list;
//  - step: the v0.7 case table of ref8::step, on ref9::exec.
#pragma once
#include "ref_v8.hpp"
#include "check_v9.hpp"

#include <algorithm>

namespace ref9 {

using mt9::Cond;
using mt9::Dag;
using mt9::Error;
using mt9::Instruction;
using mt9::Machine;
using mt9::Op;

// ---- conversions between the v0.8 and v0.9 contract types ---------------------
inline lab::v8::Machine to8(const Machine& m) {
  lab::v8::Machine t;
  t.r = m.r; t.i = m.i; t.l = m.l;
  t.status = mt8::status_of(mt9::mask(m.status));
  t.pc = m.pc; t.pending_slots = m.pending_slots; t.pending_target = m.pending_target;
  t.pm = m.pm; t.dm = m.dm;
  for (const auto& g : m.regions) t.regions.push_back({g.first, g.last, g.readable, g.writable});
  t.pc_stack = m.pc_stack;
  for (const auto& l : m.loop_stack) t.loop_stack.push_back({l.end, l.remaining});
  return t;
}
// m, b (and nothing else) come from `extra`.
inline Machine from8(const lab::v8::Machine& t, const Machine& extra = Machine{}) {
  Machine m;
  m.r = t.r; m.i = t.i; m.l = t.l;
  m.m = extra.m; m.b = extra.b;
  m.status = mt9::status_of(mt8::mask(t.status));
  m.pc = t.pc; m.pending_slots = t.pending_slots; m.pending_target = t.pending_target;
  m.pm = t.pm; m.dm = t.dm;
  for (const auto& g : t.regions) m.regions.push_back({g.first, g.last, g.readable, g.writable});
  m.pc_stack = t.pc_stack;
  for (const auto& l : t.loop_stack) m.loop_stack.push_back({l.end, l.remaining});
  return m;
}
// v0.8 op value -> v0.9 op value. A v0.8 op value >= 48 (unknown in v0.8) is
// moved to an unknown v0.9 value (>= 59), so it stays unknown.
inline Op op9(lab::v8::Op o) {
  const unsigned k = static_cast<unsigned>(o);
  return static_cast<Op>(k >= 48u ? k + 11u : k);
}
inline lab::v8::Op op8(Op o) { return static_cast<lab::v8::Op>(static_cast<unsigned>(o)); }
inline Instruction from8(const lab::v8::Instruction& j) {
  Instruction i;
  i.op = op9(j.op);
  i.cond = static_cast<Cond>(static_cast<unsigned>(j.cond));
  i.rn = j.rn; i.rx = j.rx; i.ry = j.ry; i.ireg = j.ireg; i.imm = j.imm; i.delayed = j.delayed;
  i.ra = j.ra; i.rs = j.rs; i.rxa = j.rxa; i.rya = j.rya;
  i.cop = op9(j.cop);
  i.else_compute = j.else_compute;
  i.count = j.count;
  return i;
}
inline lab::v8::Instruction to8(const Instruction& i) {
  lab::v8::Instruction j;
  j.op = op8(i.op);
  j.cond = static_cast<lab::v8::Cond>(static_cast<unsigned>(i.cond));
  j.rn = i.rn; j.rx = i.rx; j.ry = i.ry; j.ireg = i.ireg; j.imm = i.imm; j.delayed = i.delayed;
  j.ra = i.ra; j.rs = i.rs; j.rxa = i.rxa; j.rya = i.rya;
  j.cop = op8(i.cop);
  j.else_compute = i.else_compute;
  j.count = i.count;
  return j;
}

// ---- op classes ----------------------------------------------------------------
inline unsigned ord(Op o) { return static_cast<unsigned>(o); }
inline bool new_op(Op o) { return ord(o) >= ord(Op::dm_load_post) && ord(o) <= ord(Op::dag_store_abs); }
inline bool type3(Op o) { return ord(o) >= ord(Op::dm_load_post) && ord(o) <= ord(Op::dm_store_pre); }
inline bool type4(Op o) { return ord(o) >= ord(Op::dm_load_post6) && ord(o) <= ord(Op::dm_store_pre6); }
inline bool dagop(Op o) { return ord(o) >= ord(Op::dag_load_imm) && ord(o) <= ord(Op::dag_store_abs); }
inline bool loads(Op o) {
  return o == Op::dm_load_post || o == Op::dm_load_pre || o == Op::dm_load_post6 || o == Op::dm_load_pre6;
}
inline bool posts(Op o) {
  return o == Op::dm_load_post || o == Op::dm_store_post || o == Op::dm_load_post6 || o == Op::dm_store_post6;
}
inline bool branch(Op o) { return ref8::branch(op8(o)); }

inline bool readable(const Machine& m, std::uint32_t a) {
  return std::any_of(m.regions.begin(), m.regions.end(),
                     [a](const auto& g) { return a >= g.first && a <= g.last && g.readable; }) &&
         m.dm.count(a) == 1u;
}
inline bool writable(const Machine& m, std::uint32_t a) {
  return std::any_of(m.regions.begin(), m.regions.end(),
                     [a](const auto& g) { return a >= g.first && a <= g.last && g.writable; });
}

inline std::uint32_t& reg(Machine& m, Dag d, unsigned k) {
  if (d == Dag::m) return m.m[k];
  if (d == Dag::l) return m.l[k];
  if (d == Dag::b) return m.b[k];
  return m.i[k];
}

// A v0.9 move (DOMAIN_V9 §1-§4).
inline Error exec_new(Machine& m, const Instruction& ins) {
  const Op o = ins.op;
  if (ins.cond != Cond::always || ins.delayed || ins.cop != Op::nop || ins.else_compute || ins.count != 0u)
    return Error::unsupported;
  if (type4(o) && ins.imm > 63u) return Error::unsupported;
  if (dagop(o) && ins.dag != Dag::i && ins.dag != Dag::m && ins.dag != Dag::l && ins.dag != Dag::b)
    return Error::unsupported;
  if (!dagop(o) && ins.dag != Dag::none) return Error::unsupported;
  if (ins.ireg > 7u) return Error::bad_register;
  if (!dagop(o) && ins.rn > 15u) return Error::bad_register;
  if (type3(o) && ins.mreg > 7u) return Error::bad_register;
  const unsigned k = ins.ireg;
  if (dagop(o)) {
    const Dag d = ins.dag;
    if (o == Op::dag_store_abs) {
      if (!writable(m, ins.imm)) return Error::bad_address;
      m.dm[ins.imm] = reg(m, d, k);
      return Error::ok;
    }
    std::uint32_t v = ins.imm;
    if (o == Op::dag_load_abs) {
      if (!readable(m, ins.imm)) return Error::bad_address;
      v = m.dm.at(ins.imm);
    }
    if (d == Dag::b) m.i[k] = v;  // UM p. 4-11
    reg(m, d, k) = v;
    return Error::ok;
  }
  // Modify value: s32(M) or sext6(DATA), as an int64.
  std::int64_t mod = 0;
  if (type3(o)) {
    const std::uint32_t mv = m.m[ins.mreg];
    mod = (mv & 0x80000000u) ? -static_cast<std::int64_t>((~mv) + 1ull) : static_cast<std::int64_t>(mv);
  } else {
    mod = static_cast<std::int64_t>(ins.imm) - ((ins.imm & 32u) ? 64 : 0);
  }
  const std::uint64_t I = m.i[k], L = m.l[k], B = m.b[k];
  const std::uint64_t mask = 0xffffffffull;
  std::uint32_t address = 0, inew = m.i[k];
  if (!posts(o)) {
    address = static_cast<std::uint32_t>((I + static_cast<std::uint64_t>(mod)) & mask);
  } else {
    if (k == 7u) return Error::unsupported_state;
    address = m.i[k];
    if (L == 0u) {
      inew = static_cast<std::uint32_t>((I + static_cast<std::uint64_t>(mod)) & mask);
    } else {
      if (type4(o)) return Error::unsupported_state;
      if (L >= 0x80000000ull) return Error::unsupported_state;
      if (B + L > 0x100000000ull) return Error::unsupported_state;
      if (I < B || I - B >= L) return Error::unsupported_state;
      const std::uint64_t mag = mod < 0 ? static_cast<std::uint64_t>(-mod) : static_cast<std::uint64_t>(mod);
      if (mag >= L) return Error::unsupported_state;
      const std::int64_t off = static_cast<std::int64_t>(I - B) + mod;
      const std::int64_t len = static_cast<std::int64_t>(L);
      const std::int64_t r = ((off % len) + len) % len;
      inew = static_cast<std::uint32_t>(B + static_cast<std::uint64_t>(r));
    }
  }
  if (loads(o)) {
    if (!readable(m, address)) return Error::bad_address;
    m.r[ins.rn] = m.dm.at(address);
  } else {
    if (!writable(m, address)) return Error::bad_address;
    m.dm[address] = m.r[ins.rn];
  }
  m.i[k] = inew;
  return Error::ok;
}

inline Error exec(Machine& m, const Instruction& ins) {
  if (ord(ins.op) > ord(Op::dag_store_abs) || static_cast<unsigned>(ins.cond) > 6u) return Error::unsupported;
  if (new_op(ins.cop)) return Error::unsupported;  // a v0.9 op is never a cop
  if (new_op(ins.op)) return exec_new(m, ins);
  if (ins.dag != Dag::none) return Error::unsupported;
  // A v0.8 instruction. Type 15 premodify ignores L (DOMAIN_V9 §3).
  lab::v8::Machine t = to8(m);
  if (ins.op == Op::dm_load || ins.op == Op::dm_store) t.l.fill(0u);
  const Error e = static_cast<Error>(static_cast<unsigned>(ref8::exec(t, to8(ins))));
  if (e == Error::ok) {
    t.l = m.l;
    m = from8(t, m);
  }
  return e;
}

// step: the DOMAIN_V7 §3 / v0.4 sequencing table (as ref8::step) on ref9::exec.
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
  if (m.pending_slots == 0u && branch(ins.op) && !ins.delayed && ins.cond <= Cond::gt &&
      ref6::cond_value(static_cast<lab::v6::Cond>(static_cast<unsigned>(ins.cond)),
                       mt6::status_of(mt9::mask(m.status))) == 1)
    next = Next::branch;
  if (at_end) next = m.loop_stack.back().remaining >= 2u ? Next::loop_back : Next::loop_exit;
  const bool sequential = next == Next::seq || next == Next::slot || next == Next::loop_exit;
  if (sequential && std::uint64_t{m.pc} + 1u > 0xffffffu) return Error::bad_address;
  if (at_end && m.pc_stack.empty()) return Error::unsupported_state;
  Machine n = m;
  const Error e = exec(n, ins);
  if (e != Error::ok) return e;
  switch (next) {
    case Next::branch: break;
    case Next::target: n.pc = m.pending_target; n.pending_slots = 0; break;
    case Next::slot: n.pc = m.pc + 1u; n.pending_slots = 1; break;
    case Next::seq: n.pc = m.pc + 1u; break;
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

}  // namespace ref9
