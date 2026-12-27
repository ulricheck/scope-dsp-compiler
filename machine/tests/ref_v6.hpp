// Test-only independent reference for contract v0.6 (machine lane).
// Written from DOMAIN_V6.md (with the step 0 field checks of main 3c40d55),
// DOMAIN_V5/V4/V3 and the NOTES_V6.md precedence, not from execute_v6.cpp.
// Based on ref_v5.hpp (itself independent of execute_v5.cpp):
//  - float values come from ref_v3.hpp (640-bit exact integers, guard/sticky);
//  - conditions are a truth table on (az, an) plus the D-020 row;
//  - the instruction is applied to a copy that replaces the machine only on ok;
//  - field validity is an explicit per-op "allowed" table;
//  - branch targets by arithmetic shifts of the raw field (<< 8 >> 8 for 24
//    bits, << 26 >> 26 for 6 bits), ranges on 64-bit sums;
//  - a branch-with-compute runs the compute as a separate standalone
//    instruction on the copy (cond TRUE), then applies the branch to the copy.
#pragma once
#include "check_v6.hpp"
#include "ref_v3.hpp"

#include <vector>

namespace ref6 {

using mt6::Cond;
using mt6::Error;
using mt6::Instruction;
using mt6::Machine;
using mt6::Op;
using mt6::Status;

inline constexpr unsigned n_ops = 24;

// Returns 1 taken, 0 not taken, -1 unsupported_state.
inline int cond_value(Cond c, const Status& s) {
  if (c == Cond::always) return 1;
  if (c == Cond::eq) return s.az ? 1 : 0;
  if (c == Cond::ne) return s.az ? 0 : 1;
  if (s.av && !s.af) return -1;
  const int idx = (s.az ? 2 : 0) + (s.an ? 1 : 0);  // {none, an, az, both}
  static const int lt[4] = {0, 1, 0, -1};
  static const int ge[4] = {1, 0, 1, -1};
  static const int le[4] = {0, 1, 1, -1};
  static const int gt[4] = {1, 0, 0, -1};
  switch (c) {
    case Cond::lt: return lt[idx];
    case Cond::ge: return ge[idx];
    case Cond::le: return le[idx];
    case Cond::gt: return gt[idx];
    default: return -2;  // unknown condition value
  }
}

inline bool known_cond(Cond c) { return static_cast<unsigned>(c) <= 6u; }
inline bool known_op(Op o) { return static_cast<unsigned>(o) < n_ops; }
inline bool compute(Op o) {
  switch (o) {
    case Op::mul_f32: case Op::mul_ssfr: case Op::add_f32: case Op::sub_f32: case Op::pass_f32:
    case Op::comp_f32: case Op::add_i32: case Op::mf_mul_add: case Op::mf_mul_sub:
    case Op::addsub_f32: case Op::mf_mul_addsub:
      return true;
    default:
      return false;
  }
}

inline bool jumpish(Op o) {  // every branch op (DOMAIN_V6 §3)
  switch (o) {
    case Op::jump: case Op::jump_pc: case Op::call: case Op::call_pc: case Op::rts:
    case Op::jump_pc6: case Op::call_pc6:
      return true;
    default:
      return false;
  }
}
inline bool type9_11(Op o) { return o == Op::rts || o == Op::jump_pc6 || o == Op::call_pc6; }
inline bool pushes(Op o) { return o == Op::call || o == Op::call_pc || o == Op::call_pc6; }

struct Field { unsigned value; unsigned lo, hi; };  // value must lie in [lo, hi]
inline bool regs_valid(const Instruction& i) {
  std::vector<Field> f;
  std::vector<unsigned> dst;  // ALU destinations: must be pairwise distinct (MUL may share, D-023)
  switch (i.op) {
    case Op::mul_f32: case Op::mul_ssfr: case Op::add_f32: case Op::sub_f32: case Op::add_i32:
      f = {{i.rn, 0, 15}, {i.rx, 0, 15}, {i.ry, 0, 15}}; break;
    case Op::pass_f32: f = {{i.rn, 0, 15}, {i.rx, 0, 15}}; break;
    case Op::comp_f32: f = {{i.rx, 0, 15}, {i.ry, 0, 15}}; break;
    case Op::dm_load: case Op::dm_store: f = {{i.rn, 0, 15}, {i.ireg, 0, 7}}; break;
    case Op::dm_load_abs: case Op::dm_store_abs: case Op::load_imm: f = {{i.rn, 0, 15}}; break;
    case Op::mf_mul_add: case Op::mf_mul_sub:
      f = {{i.rn, 0, 15}, {i.ra, 0, 15}, {i.rx, 0, 3}, {i.ry, 4, 7}, {i.rxa, 8, 11}, {i.rya, 12, 15}};
      break;
    case Op::addsub_f32:
      f = {{i.ra, 0, 15}, {i.rs, 0, 15}, {i.rxa, 0, 15}, {i.rya, 0, 15}};
      dst = {i.ra, i.rs};
      break;
    case Op::mf_mul_addsub:
      f = {{i.rn, 0, 15}, {i.ra, 0, 15}, {i.rs, 0, 15}, {i.rx, 0, 3}, {i.ry, 4, 7},
           {i.rxa, 8, 11}, {i.rya, 12, 15}};
      dst = {i.ra, i.rs};
      break;
    default: break;
  }
  for (const Field& x : f)
    if (x.value < x.lo || x.value > x.hi) return false;
  for (std::size_t a = 0; a < dst.size(); ++a)
    for (std::size_t b = a + 1; b < dst.size(); ++b)
      if (dst[a] == dst[b]) return false;
  return true;
}

inline void alu_float(Status& s, bool az, bool an) {
  s.az = az; s.av = false; s.an = an; s.ac = false; s.as = false; s.ai = false; s.af = true;
}
inline void mul_flags(Status& s, std::uint32_t r) {
  s.mn = (r >> 31) != 0u; s.mv = false; s.mu = false; s.mi = false;
}
inline bool region_ok(const Machine& m, std::uint32_t a, bool write) {
  for (const auto& g : m.regions)
    if (a >= g.first && a <= g.last && (write ? g.writable : g.readable)) return true;
  return false;
}
inline bool neg(std::uint32_t b) { return (b >> 31) != 0u; }

// Same-cycle register writes, resolved by UM p. 2-10 precedence (lower rank
// wins): ALU before multiplier. Two writes of one rank to one register never
// reach here (regs_valid).
enum Unit : int { unit_alu = 2, unit_mul = 3 };
struct Write { unsigned reg; int unit; std::uint32_t value; };
inline void put(Machine& n, std::vector<Write> w) {
  for (unsigned reg = 0; reg < 16; ++reg) {
    const Write* best = nullptr;
    for (const Write& x : w)
      if (x.reg == reg && (best == nullptr || x.unit < best->unit)) best = &x;
    if (best != nullptr) n.r[reg] = best->value;
  }
}

// v0.5 semantics (the ref_v5 body) for every op except the v0.6 branch ops.
inline Error exec_plain(Machine& m, const Instruction& ins) {
  if (!known_op(ins.op) || !known_cond(ins.cond)) return Error::unsupported;
  if (ins.cond != Cond::always && !(compute(ins.op) || jumpish(ins.op))) return Error::unsupported;
  if (!jumpish(ins.op) && ins.delayed) return Error::unsupported;
  if (jumpish(ins.op) && ins.imm > 0xffffffu) return Error::unsupported;
  if (!regs_valid(ins)) return Error::bad_register;
  if (jumpish(ins.op) && m.pending_slots > 0u) return Error::bad_sequence;
  const int cv = cond_value(ins.cond, m.status);
  if (cv < 0) return Error::unsupported_state;
  if (cv == 0) return Error::ok;
  Machine n = m;
  const auto& r = m.r;  // all reads from the old machine
  switch (ins.op) {
    case Op::mul_f32: {
      const ref3::Res p = ref3::mul(r[ins.rx], r[ins.ry]);
      if (p.cls != ref3::Cls::ok) return Error::unsupported_number;
      n.r[ins.rn] = p.bits; mul_flags(n.status, p.bits);
      break;
    }
    case Op::mul_ssfr: {
      const ref3::Ssfr p = ref3::ssfr(r[ins.rx], r[ins.ry]);
      if (!p.ok) return Error::unsupported_number;
      n.r[ins.rn] = p.r; mul_flags(n.status, p.r);
      break;
    }
    case Op::add_f32: case Op::sub_f32: {
      const ref3::Res p = ins.op == Op::add_f32 ? ref3::add(r[ins.rx], r[ins.ry]) : ref3::sub(r[ins.rx], r[ins.ry]);
      if (p.cls != ref3::Cls::ok) return Error::unsupported_number;
      n.r[ins.rn] = p.bits; alu_float(n.status, false, neg(p.bits));
      break;
    }
    case Op::pass_f32:
      if (!ref3::in_n0(r[ins.rx])) return Error::unsupported_number;
      n.r[ins.rn] = r[ins.rx]; alu_float(n.status, r[ins.rx] == 0u, neg(r[ins.rx]));
      break;
    case Op::comp_f32: {
      if (!ref3::in_n0(r[ins.rx]) || !ref3::in_n0(r[ins.ry])) return Error::unsupported_number;
      const int c = ref3::compare(r[ins.rx], r[ins.ry]);
      alu_float(n.status, c == 0, c < 0);
      break;
    }
    case Op::add_i32: {
      const std::uint64_t us = std::uint64_t{r[ins.rx]} + r[ins.ry];
      const std::int64_t ss = std::int64_t{static_cast<std::int32_t>(r[ins.rx])} +
                              static_cast<std::int32_t>(r[ins.ry]);
      const std::uint32_t v = static_cast<std::uint32_t>(us);
      n.r[ins.rn] = v;
      n.status.az = v == 0u; n.status.an = neg(v);
      n.status.av = ss > 2147483647LL || ss < -2147483648LL;
      n.status.ac = us > 0xffffffffULL;
      n.status.as = false; n.status.ai = false; n.status.af = false;
      n.status.aos = m.status.aos || n.status.av;
      break;
    }
    case Op::dm_load: case Op::dm_load_abs: {
      if (ins.op == Op::dm_load && m.l[ins.ireg] != 0u) return Error::unsupported_state;
      const std::uint32_t a = ins.op == Op::dm_load ? m.i[ins.ireg] + ins.imm : ins.imm;
      if (!region_ok(m, a, false) || m.dm.count(a) == 0u) return Error::bad_address;
      n.r[ins.rn] = m.dm.at(a);
      break;
    }
    case Op::dm_store: case Op::dm_store_abs: {
      if (ins.op == Op::dm_store && m.l[ins.ireg] != 0u) return Error::unsupported_state;
      const std::uint32_t a = ins.op == Op::dm_store ? m.i[ins.ireg] + ins.imm : ins.imm;
      if (!region_ok(m, a, true)) return Error::bad_address;
      n.dm[a] = r[ins.rn];
      break;
    }
    case Op::load_imm: n.r[ins.rn] = ins.imm; break;
    case Op::jump:
      if (ins.delayed) { n.pending_slots = 2; n.pending_target = ins.imm; }
      else n.pc = ins.imm;
      break;
    case Op::jump_pc: {
      const std::int32_t rel = static_cast<std::int32_t>(ins.imm << 8) >> 8;  // sign-extend 24 bits
      const std::int64_t t = std::int64_t{m.pc} + rel;
      if (t < 0 || t > 0xffffff) return Error::unsupported_state;
      if (ins.delayed) { n.pending_slots = 2; n.pending_target = static_cast<std::uint32_t>(t); }
      else n.pc = static_cast<std::uint32_t>(t);
      break;
    }
    case Op::nop: break;
    case Op::call: case Op::call_pc: case Op::rts: case Op::jump_pc6: case Op::call_pc6:
      return Error::unsupported;  // handled by exec()
    case Op::mf_mul_add: case Op::mf_mul_sub: {
      const ref3::Res p = ref3::mul(r[ins.rx], r[ins.ry]);
      const ref3::Res a = ins.op == Op::mf_mul_add ? ref3::add(r[ins.rxa], r[ins.rya])
                                                   : ref3::sub(r[ins.rxa], r[ins.rya]);
      if (p.cls != ref3::Cls::ok || a.cls != ref3::Cls::ok) return Error::unsupported_number;
      put(n, {{ins.rn, unit_mul, p.bits}, {ins.ra, unit_alu, a.bits}});
      mul_flags(n.status, p.bits);
      alu_float(n.status, false, neg(a.bits));
      break;
    }
    case Op::addsub_f32: {
      const ref3::Res a = ref3::add(r[ins.rxa], r[ins.rya]);
      const ref3::Res s = ref3::sub(r[ins.rxa], r[ins.rya]);
      if (a.cls != ref3::Cls::ok || s.cls != ref3::Cls::ok) return Error::unsupported_number;
      n.r[ins.ra] = a.bits; n.r[ins.rs] = s.bits;
      alu_float(n.status, false, neg(a.bits) || neg(s.bits));
      break;
    }
    case Op::mf_mul_addsub: {
      const ref3::Res p = ref3::mul(r[ins.rx], r[ins.ry]);
      const ref3::Res a = ref3::add(r[ins.rxa], r[ins.rya]);
      const ref3::Res s = ref3::sub(r[ins.rxa], r[ins.rya]);
      if (p.cls != ref3::Cls::ok || a.cls != ref3::Cls::ok || s.cls != ref3::Cls::ok)
        return Error::unsupported_number;
      put(n, {{ins.rn, unit_mul, p.bits}, {ins.ra, unit_alu, a.bits}, {ins.rs, unit_alu, s.bits}});
      mul_flags(n.status, p.bits);
      alu_float(n.status, false, neg(a.bits) || neg(s.bits));
      break;
    }
  }
  m = n;
  return Error::ok;
}

// The whole v0.6 execute(): step 0 field checks, then exec_plain for the
// non-branch ops, or the DOMAIN_V6 §3 branch sequence.
inline Error exec(Machine& m, const Instruction& ins) {
  if (!known_op(ins.op) || !known_cond(ins.cond)) return Error::unsupported;
  if (type9_11(ins.op)) {
    if (ins.cop != Op::nop && !compute(ins.cop)) return Error::unsupported;
    if (ins.else_compute) {
      if (ins.cond == Cond::always || ins.cop == Op::nop) return Error::unsupported;
    } else if (ins.cop != Op::nop && ins.cond != Cond::always) {
      return Error::unsupported;  // conditional branch + parallel compute (HV-par)
    }
  } else if (ins.cop != Op::nop || ins.else_compute) {
    return Error::unsupported;
  }
  if (!jumpish(ins.op)) return exec_plain(m, ins);
  std::uint32_t imm_max = 0xffffffu;
  if (ins.op == Op::jump_pc6 || ins.op == Op::call_pc6) imm_max = 63u;
  if (ins.op == Op::rts) imm_max = 0u;
  if (ins.imm > imm_max) return Error::unsupported;
  Instruction comp;  // the compute as a standalone TRUE instruction
  comp.op = ins.cop;
  comp.rn = ins.rn; comp.rx = ins.rx; comp.ry = ins.ry; comp.ra = ins.ra; comp.rs = ins.rs;
  comp.rxa = ins.rxa; comp.rya = ins.rya;
  if (ins.cop != Op::nop && !regs_valid(comp)) return Error::bad_register;
  if (m.pending_slots > 0u) return Error::bad_sequence;
  const int cv = cond_value(ins.cond, m.status);  // old status
  if (cv < 0) return Error::unsupported_state;
  Machine n = m;
  const bool runs = ins.cop != Op::nop && (ins.else_compute ? cv == 0 : cv == 1);
  if (runs) {
    const Error e = exec_plain(n, comp);
    if (e != Error::ok) return e;
  }
  if (cv == 0) { m = n; return Error::ok; }
  const std::int64_t p = m.pc;
  std::int64_t t = 0;
  switch (ins.op) {
    case Op::jump: case Op::call: t = ins.imm; break;
    case Op::jump_pc: case Op::call_pc: t = p + (static_cast<std::int32_t>(ins.imm << 8) >> 8); break;
    case Op::jump_pc6: case Op::call_pc6: t = p + (static_cast<std::int32_t>(ins.imm << 26) >> 26); break;
    default:  // rts
      if (m.pc_stack.empty()) return Error::unsupported_state;
      t = m.pc_stack.back();
      n.pc_stack.pop_back();
      break;
  }
  if (t < 0 || t > 0xffffff) return Error::unsupported_state;
  if (pushes(ins.op)) {
    const std::int64_t ret = p + (ins.delayed ? 3 : 1);
    if (ret > 0xffffff || m.pc_stack.size() > 27u) return Error::unsupported_state;
    n.pc_stack.push_back(static_cast<std::uint32_t>(ret));
  }
  if (ins.delayed) { n.pending_slots = 2; n.pending_target = static_cast<std::uint32_t>(t); }
  else n.pc = static_cast<std::uint32_t>(t);
  m = n;
  return Error::ok;
}

// One step, given a decode function (the stub). NOTES_V5.md "step".
template <class Decode>
Error step(Machine& m, Decode decode) {
  if (m.pc > 0xffffffu || m.pm.count(m.pc) == 0u) return Error::bad_address;
  const auto d = decode(m.pm.at(m.pc));
  if (d.error != Error::ok) return d.error;
  if (!d.instruction.has_value()) return Error::unsupported;
  const Instruction ins = *d.instruction;
  // Next (pc, pending) by the bookkeeping rule, before the instruction runs.
  std::uint32_t next_pc = m.pc + 1u;
  unsigned next_pending = m.pending_slots;
  if (m.pending_slots == 1u) { next_pc = m.pending_target; next_pending = 0; }
  else if (m.pending_slots == 2u) next_pending = 1;
  const bool nd_taken = jumpish(ins.op) && !ins.delayed && m.pending_slots == 0u &&
                        known_cond(ins.cond) && cond_value(ins.cond, m.status) == 1;
  if (m.pending_slots != 1u && !nd_taken && next_pc > 0xffffffu) return Error::bad_address;
  Machine n = m;
  const Error e = exec(n, ins);
  if (e != Error::ok) return e;
  if (nd_taken) { m = n; return Error::ok; }  // exec set pc = imm, pending stays 0
  if (jumpish(ins.op) && n.pending_slots == 2u) next_pending = 2;  // taken delayed jump
  n.pc = next_pc;
  n.pending_slots = next_pending;
  m = n;
  return Error::ok;
}

}  // namespace ref6
