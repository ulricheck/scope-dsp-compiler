// Test-only reference interpreter for one logical v0.3 instruction, built on
// ref_v3.hpp and the DOMAIN_V3 status table. Only valid indices, L = 0 and
// pending-slot rules are assumed checked by the caller (random/kernels tests
// generate those); everything numeric and status-related is modelled here.
#pragma once
#include "check_v3.hpp"
#include "ref_v3.hpp"

namespace ref3 {

using mt3::Cond;
using mt3::Error;
using mt3::Instruction;
using mt3::Machine;
using mt3::Op;
using mt3::Status;

// Returns: 1 taken, 0 not taken, -1 unsupported_state. Truth table on (az, an).
inline int cond_value(Cond c, const Status& s) {
  if (c == Cond::always) return 1;
  if (c == Cond::eq) return s.az ? 1 : 0;
  if (c == Cond::ne) return s.az ? 0 : 1;
  if (!s.af && s.av) return -1;  // D-020: fixed-point overflow branch not modelled
  const int idx = (s.az ? 2 : 0) + (s.an ? 1 : 0);  // 0: -, 1: an, 2: az, 3: both
  //                         {none, an, az, both}
  static const int lt[4] = {0, 1, 0, -1};
  static const int ge[4] = {1, 0, 1, -1};
  static const int le[4] = {0, 1, 1, -1};
  static const int gt[4] = {1, 0, 0, -1};
  switch (c) {
    case Cond::lt: return lt[idx];
    case Cond::ge: return ge[idx];
    case Cond::le: return le[idx];
    case Cond::gt: return gt[idx];
    default: return -1;
  }
}

inline void alu_float(Status& s, bool az, bool an) {
  s.az = az; s.av = false; s.an = an; s.ac = false; s.as = false; s.ai = false; s.af = true;
}

inline bool region_ok(const Machine& m, std::uint32_t a, bool write) {
  for (const auto& g : m.regions)
    if (a >= g.first && a <= g.last && (write ? g.writable : g.readable)) return true;
  return false;
}

// Applies ins to m (in place) or returns the error leaving m untouched.
inline Error exec(Machine& m, const Instruction& ins) {
  const int cv = cond_value(ins.cond, m.status);
  if (cv < 0) return Error::unsupported_state;
  if (cv == 0) return Error::ok;
  Machine n = m;
  switch (ins.op) {
    case Op::mul_f32: {
      const Res r = mul(m.r[ins.rx], m.r[ins.ry]);
      if (r.cls != Cls::ok) return Error::unsupported_number;
      n.r[ins.rn] = r.bits;
      n.status.mn = (r.bits >> 31) != 0u; n.status.mv = false; n.status.mu = false; n.status.mi = false;
      break;
    }
    case Op::mul_ssfr: {
      const Ssfr r = ssfr(m.r[ins.rx], m.r[ins.ry]);
      if (!r.ok) return Error::unsupported_number;
      n.r[ins.rn] = r.r;
      n.status.mn = (r.r >> 31) != 0u; n.status.mv = false; n.status.mu = false; n.status.mi = false;
      break;
    }
    case Op::add_f32: case Op::sub_f32: {
      const Res r = ins.op == Op::add_f32 ? add(m.r[ins.rx], m.r[ins.ry]) : sub(m.r[ins.rx], m.r[ins.ry]);
      if (r.cls != Cls::ok) return Error::unsupported_number;
      n.r[ins.rn] = r.bits;
      alu_float(n.status, false, (r.bits >> 31) != 0u);
      break;
    }
    case Op::pass_f32: {
      const std::uint32_t x = m.r[ins.rx];
      if (!in_n0(x)) return Error::unsupported_number;
      n.r[ins.rn] = x;
      alu_float(n.status, x == 0u, (x >> 31) != 0u);
      break;
    }
    case Op::comp_f32: {
      const std::uint32_t x = m.r[ins.rx], y = m.r[ins.ry];
      if (!in_n0(x) || !in_n0(y)) return Error::unsupported_number;
      const int c = compare(x, y);
      alu_float(n.status, c == 0, c < 0);
      break;
    }
    case Op::add_i32: {
      // 64-bit unsigned and signed sums, read off directly.
      const std::uint64_t us = std::uint64_t{m.r[ins.rx]} + m.r[ins.ry];
      const std::int64_t ss = std::int64_t{static_cast<std::int32_t>(m.r[ins.rx])} +
                              static_cast<std::int32_t>(m.r[ins.ry]);
      const std::uint32_t r = static_cast<std::uint32_t>(us);
      n.r[ins.rn] = r;
      n.status.az = r == 0u; n.status.an = (r >> 31) != 0u;
      n.status.av = ss > 2147483647LL || ss < -2147483648LL;
      n.status.ac = us > 0xffffffffULL;
      n.status.as = false; n.status.ai = false; n.status.af = false;
      n.status.aos = m.status.aos || n.status.av;
      break;
    }
    case Op::dm_load: case Op::dm_load_abs: {
      const std::uint32_t a = ins.op == Op::dm_load ? m.i[ins.ireg] + ins.imm : ins.imm;
      if (!region_ok(m, a, false) || m.dm.count(a) == 0u) return Error::bad_address;
      n.r[ins.rn] = m.dm.at(a);
      break;
    }
    case Op::dm_store: case Op::dm_store_abs: {
      const std::uint32_t a = ins.op == Op::dm_store ? m.i[ins.ireg] + ins.imm : ins.imm;
      if (!region_ok(m, a, true)) return Error::bad_address;
      n.dm[a] = m.r[ins.rn];
      break;
    }
    case Op::load_imm: n.r[ins.rn] = ins.imm; break;
    case Op::jump:
      if (m.pending_slots != 0u) return Error::bad_sequence;
      n.pending_slots = 2; n.pending_target = ins.imm;
      break;
    case Op::nop: break;
  }
  m = n;
  return Error::ok;
}

}  // namespace ref3
