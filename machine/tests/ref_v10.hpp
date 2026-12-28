// Test-only independent reference for contract v0.10 (machine lane).
// Written from DOMAIN_V10.md and the NOTES_V10.md precedence, not from
// execute_v10.cpp, with different methods:
//  - v0.9 instructions go to ref9::exec on a converted machine; sv / sz / ss
//    are carried around it unchanged;
//  - for a shifter op the generic checks (fields, registers, sequence, loop,
//    branch range and stack) come from ref9::exec on a stand-in instruction
//    with the same register footprint (and_i32 for Rn, Rx, Ry; comp_i32 for
//    btst_r; not_i32 for Rn, Rx; comp_i32 Rx, Rx for btst_i; a never-cop
//    v0.9 op for an *_i cop), as ref8 does with its stand-ins; the stand-in's
//    own register and flag writes are discarded;
//  - every shifter result is built bit by bit from the DOMAIN_V10 §4 text
//    (out bit k from the source bit it names), not with C++ shift operators
//    on the whole word.
#pragma once
#include "ref_v9.hpp"
#include "check_v10.hpp"

namespace ref10 {

using mt10::Cond;
using mt10::Dag;
using mt10::Error;
using mt10::Instruction;
using mt10::Machine;
using mt10::Op;
using mt10::Status;

inline unsigned ord(Op o) { return static_cast<unsigned>(o); }
inline constexpr unsigned n_v9 = 59;  // v0.9 op values 0..58
inline constexpr unsigned n_ops = 89;

// ---- conversions ------------------------------------------------------------------
inline lab::v9::Status to9(const Status& s) { return mt9::status_of(mt10::mask(s) & 0x7ffffu); }
inline Status from9(const lab::v9::Status& t, const Status& shift_from) {
  Status s = mt10::status_of(mt9::mask(t));
  s.sv = shift_from.sv; s.sz = shift_from.sz; s.ss = shift_from.ss;
  return s;
}
inline lab::v9::Machine to9(const Machine& m) {
  lab::v9::Machine t;
  t.r = m.r; t.i = m.i; t.l = m.l; t.m = m.m; t.b = m.b;
  t.status = to9(m.status);
  t.pc = m.pc; t.pending_slots = m.pending_slots; t.pending_target = m.pending_target;
  t.pm = m.pm; t.dm = m.dm;
  for (const auto& g : m.regions) t.regions.push_back({g.first, g.last, g.readable, g.writable});
  t.pc_stack = m.pc_stack;
  for (const auto& l : m.loop_stack) t.loop_stack.push_back({l.end, l.remaining});
  return t;
}
inline Machine from9(const lab::v9::Machine& t, const Status& shift_from = Status{}) {
  Machine m;
  m.r = t.r; m.i = t.i; m.l = t.l; m.m = t.m; m.b = t.b;
  m.status = from9(t.status, shift_from);
  m.pc = t.pc; m.pending_slots = t.pending_slots; m.pending_target = t.pending_target;
  m.pm = t.pm; m.dm = t.dm;
  for (const auto& g : t.regions) m.regions.push_back({g.first, g.last, g.readable, g.writable});
  m.pc_stack = t.pc_stack;
  for (const auto& l : t.loop_stack) m.loop_stack.push_back({l.end, l.remaining});
  return m;
}
// v0.9 op value -> v0.10 value. An unknown v0.9 value (>= 59) moves past the
// 30 shifter ops, so it stays unknown.
inline Op op10(lab::v9::Op o) {
  const unsigned k = static_cast<unsigned>(o);
  return static_cast<Op>(k >= n_v9 ? k + 30u : k);
}
// v0.10 -> v0.9 for non-shifter values (unknown stays unknown).
inline lab::v9::Op op9(Op o) {
  const unsigned k = ord(o);
  return static_cast<lab::v9::Op>(k >= n_ops ? k - 30u : k);
}
inline Instruction from9(const lab::v9::Instruction& j) {
  Instruction i;
  i.op = op10(j.op);
  i.cond = static_cast<Cond>(static_cast<unsigned>(j.cond));
  i.rn = j.rn; i.rx = j.rx; i.ry = j.ry; i.ireg = j.ireg; i.imm = j.imm; i.delayed = j.delayed;
  i.ra = j.ra; i.rs = j.rs; i.rxa = j.rxa; i.rya = j.rya;
  i.cop = op10(j.cop);
  i.else_compute = j.else_compute;
  i.count = j.count;
  i.mreg = j.mreg;
  i.dag = static_cast<Dag>(static_cast<unsigned>(j.dag));
  return i;
}
inline lab::v9::Instruction to9(const Instruction& i) {
  lab::v9::Instruction j;
  j.op = op9(i.op);
  j.cond = static_cast<lab::v9::Cond>(static_cast<unsigned>(i.cond));
  j.rn = i.rn; j.rx = i.rx; j.ry = i.ry; j.ireg = i.ireg; j.imm = i.imm; j.delayed = i.delayed;
  j.ra = i.ra; j.rs = i.rs; j.rxa = i.rxa; j.rya = i.rya;
  j.cop = op9(i.cop);
  j.else_compute = i.else_compute;
  j.count = i.count;
  j.mreg = i.mreg;
  j.dag = static_cast<lab::v9::Dag>(static_cast<unsigned>(i.dag));
  return j;
}

// ---- op classes ---------------------------------------------------------------------
inline bool shift_r(Op o) { return ord(o) >= ord(Op::lshift_r) && ord(o) <= ord(Op::fext_se_r); }
inline bool shift_i(Op o) { return ord(o) >= ord(Op::lshift_i) && ord(o) <= ord(Op::fext_se_i); }
inline bool shifter(Op o) { return shift_r(o) || shift_i(o); }
// 0..14 in table order: lshift ashift rot or_lshift or_ashift bclr bset btgl btst
// fdep fdep_se or_fdep or_fdep_se fext fext_se.
inline unsigned kind(Op o) { return shift_i(o) ? ord(o) - ord(Op::lshift_i) : ord(o) - ord(Op::lshift_r); }
enum K : unsigned { LSH, ASH, ROT, OLSH, OASH, BCLR, BSET, BTGL, BTST, FDEP, FDEPSE, OFDEP, OFDEPSE, FEXT, FEXTSE };
inline bool is_btst(Op o) { return shifter(o) && kind(o) == BTST; }
inline bool field(Op o) { return shifter(o) && kind(o) >= FDEP; }
inline bool branch(Op o) {
  return o == Op::jump || o == Op::jump_pc || o == Op::call || o == Op::call_pc || o == Op::rts ||
         o == Op::jump_pc6 || o == Op::call_pc6;
}

inline unsigned bitof(std::uint32_t x, int k) { return (x >> static_cast<unsigned>(k)) & 1u; }

struct Out { Error e; bool write; std::uint32_t v; bool sv, sz; };

// One shifter op on x, y (y = Ry; unused for *_i), z = old Rn, imm.
inline Out shift_op(Op o, std::uint32_t x, std::uint32_t y, std::uint32_t z, std::uint32_t imm) {
  const unsigned k = kind(o);
  Out out{Error::ok, true, 0u, false, false};
  std::uint32_t v = 0;
  if (k >= FDEP) {
    std::uint32_t f = shift_i(o) ? imm : y;
    if (!shift_i(o) && y > 0xfffu) return {Error::unsupported_number, false, 0, false, false};
    const int bit = static_cast<int>(f % 64u), len = static_cast<int>((f / 64u) % 64u);
    if (len == 0 || bit + len > 32) return {Error::unsupported_number, false, 0, false, false};
    const bool se = k == FDEPSE || k == OFDEPSE || k == FEXTSE;
    for (int b = 0; b < 32; ++b) {
      unsigned w = 0;
      if (k == FEXT || k == FEXTSE) {
        if (b < len) w = bitof(x, b + bit);
        else if (se) w = bitof(x, bit + len - 1);
      } else {
        if (b >= bit && b < bit + len) w = bitof(x, b - bit);
        else if (se && b >= bit + len) w = bitof(x, len - 1);
        if ((k == OFDEP || k == OFDEPSE) && bitof(z, b)) w = 1;
      }
      v |= static_cast<std::uint32_t>(w) << static_cast<unsigned>(b);
    }
    out.v = v;
    out.sz = v == 0u;
    return out;
  }
  long long n = 0;
  if (shift_i(o)) {
    const unsigned d = imm & 0xffu;
    n = d >= 128u ? static_cast<long long>(d) - 256 : static_cast<long long>(d);
  } else {
    n = y >= 0x80000000u ? static_cast<long long>(y) - 0x100000000LL : static_cast<long long>(y);
  }
  if (k <= OASH) {
    if (n < -31 || n > 31) return {Error::unsupported_number, false, 0, false, false};
    const int s = static_cast<int>(n);
    for (int b = 0; b < 32; ++b) {
      const int src = b - s;  // out bit b comes from x bit b - n
      unsigned w = 0;
      if (k == ROT) w = bitof(x, ((src % 32) + 32) % 32);
      else if (src >= 0 && src <= 31) w = bitof(x, src);
      else if (src > 31 && (k == ASH || k == OASH)) w = bitof(x, 31);  // arithmetic right fill
      if ((k == OLSH || k == OASH) && bitof(z, b)) w = 1;
      v |= static_cast<std::uint32_t>(w) << static_cast<unsigned>(b);
    }
    out.v = v;
    out.sz = v == 0u;
    out.sv = k != ROT && n > 0;
    return out;
  }
  // bit ops
  if (n < 0 || n > 127) return {Error::unsupported_number, false, 0, false, false};
  const bool in = n <= 31;
  const int p = static_cast<int>(n);
  out.sv = !in;
  if (k == BTST) {
    out.write = false;
    out.sz = !in || bitof(x, p) == 0u;
    return out;
  }
  for (int b = 0; b < 32; ++b) {
    unsigned w = bitof(x, b);
    if (in && b == p) w = k == BCLR ? 0u : k == BSET ? 1u : 1u - w;
    v |= static_cast<std::uint32_t>(w) << static_cast<unsigned>(b);
  }
  out.v = v;
  out.sz = v == 0u;
  return out;
}

// The v0.9 stand-in for a shifter op (same register footprint).
inline Instruction stand_in(const Instruction& ins) {
  Instruction s = ins;
  auto map = [](Op o, bool as_cop) {
    if (!shifter(o)) return o;
    if (shift_i(o)) return as_cop ? Op::dm_load_post : (kind(o) == BTST ? Op::comp_i32 : Op::not_i32);
    return kind(o) == BTST ? Op::comp_i32 : Op::and_i32;
  };
  s.op = map(ins.op, false);
  s.cop = map(ins.cop, true);
  if (shift_i(ins.op) && kind(ins.op) == BTST) s.ry = s.rx;
  return s;
}

inline Error exec(Machine& m, const Instruction& ins) {
  if (ord(ins.op) >= n_ops || static_cast<unsigned>(ins.cond) > 6u) return Error::unsupported;
  const bool as_cop = (ins.op == Op::rts || ins.op == Op::jump_pc6 || ins.op == Op::call_pc6) && shifter(ins.cop);
  if (!shifter(ins.op) && !as_cop) {  // a v0.9 instruction (or one ref9 rejects)
    if (shifter(ins.cop)) return Error::unsupported;  // a shifter cop on an op without one
    lab::v9::Machine t = to9(m);
    const Error e = static_cast<Error>(static_cast<unsigned>(ref9::exec(t, to9(ins))));
    if (e == Error::ok) m = from9(t, m.status);
    return e;
  }
  // DOMAIN_V10 §1 imm rules for *_i (unsupported).
  if (shift_i(ins.op)) {
    if (ins.imm > 0xfffu) return Error::unsupported;
    if (!field(ins.op)) {
      const std::uint32_t dataex = ins.imm / 256u, sign = (ins.imm / 128u) % 2u;
      if (dataex != (sign ? 15u : 0u)) return Error::unsupported;
    }
  }
  const Instruction st = stand_in(ins);
  lab::v9::Machine t = to9(m);
  const Error e9 = static_cast<Error>(static_cast<unsigned>(ref9::exec(t, to9(st))));
  if (e9 == Error::unsupported || e9 == Error::bad_register || e9 == Error::bad_sequence) return e9;
  if (branch(ins.op) && !m.loop_stack.empty()) return e9;  // unsupported_state (DOMAIN_V7 §3)
  const int cv = ref6::cond_value(static_cast<lab::v6::Cond>(static_cast<unsigned>(ins.cond)),
                                  mt6::status_of(mt10::mask(m.status) & 0x7ffffu));
  if (cv < 0) return Error::unsupported_state;
  const bool taken = cv == 1;
  const bool runs = as_cop ? (ins.else_compute ? !taken : taken) : taken;
  const Op f = as_cop ? ins.cop : ins.op;
  Out o{Error::ok, false, 0, false, false};
  if (runs) {
    o = shift_op(f, m.r[ins.rx], shift_i(f) ? 0u : m.r[ins.ry], ins.rn < 16u ? m.r[ins.rn] : 0u, ins.imm);
    if (o.e != Error::ok) return o.e;
  }
  if (e9 != Error::ok) return e9;  // branch range / stack
  Machine n = from9(t, m.status);
  n.r = m.r;
  n.status = m.status;  // drop the stand-in's writes
  if (runs) {
    if (o.write) n.r[ins.rn] = o.v;
    n.status.sv = o.sv; n.status.sz = o.sz; n.status.ss = false;
  }
  m = n;
  return Error::ok;
}

// step: the sequencing table of ref9::step, on ref10::exec.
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
                       mt6::status_of(mt10::mask(m.status) & 0x7ffffu)) == 1)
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

}  // namespace ref10
