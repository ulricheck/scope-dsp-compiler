// Test-only independent reference for contract v0.8 (machine lane).
// Written from DOMAIN_V8.md and the NOTES_V8.md precedence, not from
// execute_v8.cpp, with different methods:
//  - fixed-point add/subtract: a 32-stage ripple-carry adder, AC = the carry
//    out of the top stage, AV = XOR of the two top stage carries (TR
//    pp. B-7..B-9 wording), not 64-bit sums;
//  - conversions: exact host double arithmetic (std::ldexp, std::floor,
//    std::trunc and comparisons only; every value involved has at most 32
//    significant bits and lies within double range, so no rounding happens
//    and the result does not depend on the host rounding mode), then the
//    binary32 pattern assembled from the double's fields by truncation;
//  - field, register, sequence, loop and condition rules come from the v0.7
//    reference ref7::exec, run on a stand-in instruction: the v0.8 compute is
//    replaced by add_i32 on the registers the v0.8 op uses (add_i32 never
//    fails in the domain), the rest of the instruction unchanged. ref8 then
//    applies the condition / ELSE rule itself, rejects an out-of-domain
//    compute that runs (before any post-compute branch error, DOMAIN_V8 §5),
//    and replaces the stand-in's register and status effects with its own;
//  - step: the v0.7 case table of ref7::step, on ref8::exec.
#pragma once
#include "ref_v7.hpp"
#include "check_v8.hpp"

#include <bit>
#include <cmath>
#include <cstring>

namespace ref8 {

using mt8::Cond;
using mt8::Error;
using mt8::Instruction;
using mt8::Machine;
using mt8::Op;
using mt8::Status;

// ---- conversions between the v0.7 and v0.8 contract types ---------------------
inline lab::v7::Machine to7(const Machine& m) {
  lab::v7::Machine t;
  t.r = m.r; t.i = m.i; t.l = m.l;
  t.status = mt7::status_of(mt8::mask(m.status));
  t.pc = m.pc; t.pending_slots = m.pending_slots; t.pending_target = m.pending_target;
  t.pm = m.pm; t.dm = m.dm;
  for (const auto& g : m.regions) t.regions.push_back({g.first, g.last, g.readable, g.writable});
  t.pc_stack = m.pc_stack;
  for (const auto& l : m.loop_stack) t.loop_stack.push_back({l.end, l.remaining});
  return t;
}
inline Machine from7(const lab::v7::Machine& t) {
  Machine m;
  m.r = t.r; m.i = t.i; m.l = t.l;
  m.status = mt8::status_of(mt7::mask(t.status));
  m.pc = t.pc; m.pending_slots = t.pending_slots; m.pending_target = t.pending_target;
  m.pm = t.pm; m.dm = t.dm;
  for (const auto& g : t.regions) m.regions.push_back({g.first, g.last, g.readable, g.writable});
  m.pc_stack = t.pc_stack;
  for (const auto& l : t.loop_stack) m.loop_stack.push_back({l.end, l.remaining});
  return m;
}
inline lab::v7::Instruction to7(const Instruction& i) {
  lab::v7::Instruction j;
  j.op = static_cast<lab::v7::Op>(static_cast<unsigned>(i.op));
  j.cond = static_cast<lab::v7::Cond>(static_cast<unsigned>(i.cond));
  j.rn = i.rn; j.rx = i.rx; j.ry = i.ry; j.ireg = i.ireg; j.imm = i.imm; j.delayed = i.delayed;
  j.ra = i.ra; j.rs = i.rs; j.rxa = i.rxa; j.rya = i.rya;
  j.cop = static_cast<lab::v7::Op>(static_cast<unsigned>(i.cop));
  j.else_compute = i.else_compute;
  j.count = i.count;
  return j;
}
// v0.7 instruction -> v0.8 instruction. A v0.7 op value >= 26 (unknown in
// v0.7) is moved to an unknown v0.8 value (>= 48), so it stays unknown.
inline Op op8(lab::v7::Op o) {
  const unsigned k = static_cast<unsigned>(o);
  return static_cast<Op>(k >= 26u ? k + 22u : k);
}
inline Instruction from7(const lab::v7::Instruction& j) {
  Instruction i;
  i.op = op8(j.op);
  i.cond = static_cast<Cond>(static_cast<unsigned>(j.cond));
  i.rn = j.rn; i.rx = j.rx; i.ry = j.ry; i.ireg = j.ireg; i.imm = j.imm; i.delayed = j.delayed;
  i.ra = j.ra; i.rs = j.rs; i.rxa = j.rxa; i.rya = j.rya;
  i.cop = op8(j.cop);
  i.else_compute = j.else_compute;
  i.count = j.count;
  return i;
}

// ---- op classes ----------------------------------------------------------------
inline bool new_op(Op o) {
  const unsigned k = static_cast<unsigned>(o);
  return k >= static_cast<unsigned>(Op::sub_i32) && k <= static_cast<unsigned>(Op::float_by_i32);
}
inline bool t9(Op o) { return o == Op::rts || o == Op::jump_pc6 || o == Op::call_pc6; }
inline bool branch(Op o) {
  return o == Op::jump || o == Op::jump_pc || o == Op::call || o == Op::call_pc || t9(o);
}
// Register usage of the v0.8 ops (contract_v8.hpp field table).
inline bool uses_rn(Op o) { return o != Op::comp_i32; }
inline bool uses_ry(Op o) {
  switch (o) {
    case Op::pass_i32: case Op::not_i32: case Op::abs_f32: case Op::neg_f32: case Op::fix_f32:
    case Op::trunc_f32: case Op::float_i32:
      return false;
    default:
      return true;
  }
}

// ---- the v0.8 computes ---------------------------------------------------------
struct Out { bool ok = false; bool write = false; std::uint32_t v = 0; Status st; };

inline std::int64_t sv(std::uint32_t v) { return v >= 0x80000000u ? std::int64_t{v} - 0x100000000LL : std::int64_t{v}; }

// Ripple-carry adder: a + b + cin, bit by bit.
struct Sum { std::uint32_t v; bool c31, c32; };
inline Sum ripple(std::uint32_t a, std::uint32_t b, unsigned cin) {
  Sum s{0u, false, false};
  unsigned c = cin;
  for (unsigned k = 0; k < 32; ++k) {
    const unsigned ak = (a >> k) & 1u, bk = (b >> k) & 1u;
    s.v |= ((ak ^ bk ^ c) & 1u) << k;
    if (k == 31) s.c31 = c != 0u;  // carry into the top stage
    c = (ak & bk) | (ak & c) | (bk & c);
  }
  s.c32 = c != 0u;
  return s;
}

inline bool f32_ok(std::uint32_t b) {
  const unsigned e = (b >> 23) & 0xffu;
  return b == 0u || (e != 0u && e != 0xffu);
}
inline double f32_value(std::uint32_t b) {  // b in N0
  if (b == 0u) return 0.0;
  const double mag = std::ldexp(static_cast<double>((b & 0x7fffffu) | 0x800000u),
                                static_cast<int>((b >> 23) & 0xffu) - 150);
  return (b >> 31) != 0u ? -mag : mag;
}
// Normal-range double -> binary32 pattern, mantissa truncated (toward zero).
inline std::uint32_t f32_trunc(double v) {
  const std::uint64_t d = std::bit_cast<std::uint64_t>(v);
  const std::uint32_t sign = static_cast<std::uint32_t>(d >> 63) << 31;
  const int e = static_cast<int>((d >> 52) & 0x7ffu) - 1023 + 127;
  const std::uint32_t man = static_cast<std::uint32_t>((d >> 29) & 0x7fffffu);  // top 23 of 52
  return sign | (static_cast<std::uint32_t>(e) << 23) | man;
}

inline void fixed_flags(Status& s, std::uint32_t v, bool av, bool ac) {
  s.az = v == 0u; s.an = (v >> 31) != 0u; s.av = av; s.ac = ac;
  s.as = false; s.ai = false; s.af = false;
  s.aos = s.aos || av;
}
inline void float_flags(Status& s, bool az, bool an, bool as) {
  s.az = az; s.an = an; s.as = as;
  s.av = false; s.ac = false; s.ai = false; s.af = true;
}

inline Out alu(Op op, std::uint32_t x, std::uint32_t y, const Status& in) {
  Out o;
  o.st = in;
  o.write = op != Op::comp_i32;
  switch (op) {
    case Op::sub_i32: case Op::add_ci_i32: case Op::sub_ci_i32: {
      const unsigned c = in.ac ? 1u : 0u;
      const Sum s = op == Op::sub_i32 ? ripple(x, ~y, 1u) : op == Op::add_ci_i32 ? ripple(x, y, c) : ripple(x, ~y, c);
      o.v = s.v;
      fixed_flags(o.st, s.v, s.c31 != s.c32, s.c32);
      o.ok = true;
      return o;
    }
    case Op::comp_i32:
      o.st.az = x == y; o.st.an = sv(x) < sv(y);
      o.st.av = o.st.ac = o.st.as = o.st.ai = o.st.af = false;
      o.ok = true;
      return o;
    case Op::pass_i32: o.v = x; break;
    case Op::and_i32: o.v = x & y; break;
    case Op::or_i32: o.v = x | y; break;
    case Op::xor_i32: o.v = x ^ y; break;
    case Op::not_i32: o.v = 0xffffffffu - x; break;
    case Op::min_i32: o.v = sv(y) < sv(x) ? y : x; break;
    case Op::max_i32: o.v = sv(y) > sv(x) ? y : x; break;
    case Op::clip_i32: {
      if (x == 0x80000000u || y == 0x80000000u) return o;
      const std::int64_t a = sv(x), b = sv(y);
      const std::int64_t ab = std::llabs(b);
      std::int64_t r = 0;
      if (std::llabs(a) < ab) r = a;
      else if (a > 0) r = ab;
      else if (a < 0) r = -ab;
      o.v = static_cast<std::uint32_t>(r & 0xffffffff);
      break;
    }
    case Op::abs_f32:
      if (!f32_ok(x)) return o;
      o.v = x & 0x7fffffffu;
      float_flags(o.st, o.v == 0u, false, (x >> 31) != 0u);
      o.ok = true;
      return o;
    case Op::neg_f32:
      if (!f32_ok(x) || x == 0u) return o;
      o.v = x ^ 0x80000000u;
      float_flags(o.st, false, (o.v >> 31) != 0u, false);
      o.ok = true;
      return o;
    case Op::min_f32: case Op::max_f32: {
      if (!f32_ok(x) || !f32_ok(y)) return o;
      const double a = f32_value(x), b = f32_value(y);
      o.v = op == Op::min_f32 ? (b < a ? y : x) : (b > a ? y : x);
      float_flags(o.st, o.v == 0u, (o.v >> 31) != 0u, false);
      o.ok = true;
      return o;
    }
    case Op::fix_f32: case Op::trunc_f32: case Op::fix_by_f32: case Op::trunc_by_f32: {
      const bool by = op == Op::fix_by_f32 || op == Op::trunc_by_f32;
      const std::int64_t s = by ? sv(y) : 0;
      if (s < -128 || s > 127 || !f32_ok(x)) return o;
      const double v = std::ldexp(f32_value(x), static_cast<int>(s));
      if (v != 0.0 && (std::fabs(v) < std::ldexp(1.0, -126) || std::fabs(v) >= std::ldexp(1.0, 31))) return o;
      const bool trunc = op == Op::trunc_f32 || op == Op::trunc_by_f32;
      if (trunc && v < 0.0 && v > -1.0) return o;  // HV-truncneg exclusion
      double r = 0.0;
      if (trunc) {
        r = std::trunc(v);
      } else {
        const double f = std::floor(v), d = v - f;  // exact
        r = d > 0.5 ? f + 1.0 : d < 0.5 ? f : (std::fmod(f, 2.0) == 0.0 ? f : f + 1.0);
      }
      const std::int64_t ri = static_cast<std::int64_t>(r);
      o.v = static_cast<std::uint32_t>(ri & 0xffffffff);
      float_flags(o.st, ri == 0, ri < 0, false);
      o.ok = true;
      return o;
    }
    case Op::float_i32: case Op::float_by_i32: {
      const std::int64_t s = op == Op::float_by_i32 ? sv(y) : 0;
      if (s < -128 || s > 127) return o;
      const double v = std::ldexp(static_cast<double>(sv(x)), static_cast<int>(s));
      if (v == 0.0) {
        o.v = 0u;
      } else {
        if (std::fabs(v) < std::ldexp(1.0, -126) || std::fabs(v) >= std::ldexp(1.0, 128)) return o;
        o.v = f32_trunc(v);
      }
      float_flags(o.st, v == 0.0, v < 0.0, false);
      o.ok = true;
      return o;
    }
    default:
      return o;
  }
  // pass/and/or/xor/not/min/max/clip
  fixed_flags(o.st, o.v, false, false);
  o.st.aos = in.aos;  // STKY unchanged
  o.ok = true;
  return o;
}

inline Error exec(Machine& m, const Instruction& ins) {
  if (static_cast<unsigned>(ins.op) > static_cast<unsigned>(Op::float_by_i32) ||
      static_cast<unsigned>(ins.cond) > 6u)
    return Error::unsupported;
  if (!new_op(ins.op) && !new_op(ins.cop)) {  // v0.7 instruction
    lab::v7::Machine t = to7(m);
    const Error e = static_cast<Error>(static_cast<unsigned>(ref7::exec(t, to7(ins))));
    if (e == Error::ok) m = from7(t);
    return e;
  }
  // The v0.8 compute f and its stand-in.
  const bool as_cop = t9(ins.op) && new_op(ins.cop);
  const Op f = as_cop ? ins.cop : ins.op;
  Instruction stand = ins;
  if (new_op(ins.op)) stand.op = Op::add_i32;
  if (new_op(ins.cop)) stand.cop = Op::add_i32;
  if (new_op(f)) {
    if (!uses_rn(f)) stand.rn = 0;
    if (!uses_ry(f)) stand.ry = 0;
  }
  lab::v7::Machine t = to7(m);
  const Error e7 = static_cast<Error>(static_cast<unsigned>(ref7::exec(t, to7(stand))));
  if (e7 == Error::unsupported || e7 == Error::bad_register || e7 == Error::bad_sequence) return e7;
  if (!new_op(f)) return e7;  // not reachable: a new cop on a non-T9 op is unsupported
  if (branch(ins.op) && !m.loop_stack.empty()) return e7;  // unsupported_state
  const int cv = ref6::cond_value(static_cast<lab::v6::Cond>(static_cast<unsigned>(ins.cond)),
                                  mt6::status_of(mt8::mask(m.status)));
  if (cv < 0) return Error::unsupported_state;
  const bool taken = cv == 1;
  const bool runs = as_cop ? (ins.else_compute ? !taken : taken) : taken;
  Out o;
  if (runs) {
    o = alu(f, m.r[ins.rx], uses_ry(f) ? m.r[ins.ry] : 0u, m.status);
    if (!o.ok) return Error::unsupported_number;
  }
  if (e7 != Error::ok) return e7;
  Machine n = from7(t);
  if (runs) {
    n.r = m.r;
    if (o.write) n.r[ins.rn] = o.v;
    n.status = o.st;
  }
  n.pm = m.pm;
  m = n;
  return Error::ok;
}

// step: the DOMAIN_V7 §3 / v0.4 sequencing table (as ref7::step) on ref8::exec.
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
                       mt6::status_of(mt8::mask(m.status))) == 1)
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

}  // namespace ref8
