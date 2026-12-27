// lab::v5::execute / step / run for contract v0.5 (machine lane, D-023).
//
// Binding semantics: include/lab/DOMAIN_V5.md on top of DOMAIN_V4.md and
// DOMAIN_V3.md v0.3.1. Manual confirmations, error precedence and
// disagreements: machine/NOTES_V5.md (and NOTES_V4.md for the v0.4 rules).
//
// This is execute_v4.cpp copied into namespace lab::v5 so lab::v4 stays frozen
// and independent (machine.v5.v4same checks v5 against v4 on v0.4-valid
// instructions). The only changes are the two D-023 amendments:
//  - jump_pc: target = pc of the jump + sign-extended 24-bit imm; checks in the
//    order bad_sequence, condition, then (taken only) the [0, 2^24) range;
//  - multifunction: a multiplier result may share its register with an ALU
//    result; the ALU write wins (UM p. 2-10). Two ALU results stay excluded.
// References lab::v5::decode (decoder lane) as an external symbol only.
// No host floating-point operation is used.
//
// Atomicity: every path validates into locals first, then performs writes that
// cannot fail (std::map allocation aside). Errors leave the Machine identical.
#include "lab/contract_v5.hpp"

#include <cstdint>

namespace lab::v5 {
namespace {

constexpr unsigned n_r = 16;
constexpr unsigned n_i = 8;
constexpr std::uint32_t pc_limit = std::uint32_t{1} << 24;

// ---- binary32 in N0 ---------------------------------------------------------
constexpr std::uint32_t sign_bit = 0x80000000u;
constexpr unsigned bexp(std::uint32_t b) { return (b >> 23) & 0xffu; }
constexpr bool is_normal(std::uint32_t b) { return bexp(b) >= 1u && bexp(b) <= 254u; }
constexpr bool in_n0(std::uint32_t b) { return b == 0u || is_normal(b); }
constexpr std::uint64_t sig(std::uint32_t b) { return (b & 0x007fffffu) | 0x00800000u; }

struct F32 { bool ok; std::uint32_t bits; };

constexpr unsigned bit_length(std::uint64_t v) {
  unsigned n = 0;
  while (v != 0u) { ++n; v >>= 1; }
  return n;
}

// Round mag * 2^(ebase - 150) (mag > 0) to nearest binary32 with sign `neg`,
// ties to even (v0.3.1, UM p. 2-8), applying DOMAIN_V3 exclusions 3-4 (tiny
// before rounding, overflow after rounding).
// Precondition: mag < 2^63.
constexpr F32 round_rn(bool neg, std::uint64_t mag, int ebase) {
  const unsigned n = bit_length(mag);
  std::uint64_t q = 0;
  int er = 0;
  if (n <= 24u) {
    q = mag << (24u - n);  // exact
    er = ebase - static_cast<int>(24u - n);
    if (er < 1) return {false, 0u};  // tiny
  } else {
    const unsigned k = n - 24u;
    q = mag >> k;                                   // in [2^23, 2^24)
    const std::uint64_t rem = mag & ((std::uint64_t{1} << k) - 1u);
    const std::uint64_t half = std::uint64_t{1} << (k - 1u);
    er = ebase + static_cast<int>(k);
    if (er < 1) return {false, 0u};                 // tiny (|e| < 2^-126), before rounding
    if (rem > half || (rem == half && (q & 1u) != 0u)) {  // nearest; tie -> LSB 0
      ++q;
      if (q == (std::uint64_t{1} << 24)) { q >>= 1; ++er; }
    }
  }
  if (er > 254) return {false, 0u};                 // |r| > max finite
  return {true, (neg ? sign_bit : 0u) | (static_cast<std::uint32_t>(er) << 23) |
                    (static_cast<std::uint32_t>(q) & 0x007fffffu)};
}

constexpr F32 f32_mul(std::uint32_t x, std::uint32_t y) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0u};
  if (x == 0u || y == 0u) {                         // e = 0 (v0.3.1 zero products)
    const std::uint32_t other = x == 0u ? y : x;    // +0 or in N
    if ((other & sign_bit) != 0u) return {false, 0u};  // -0 product: MN not stated
    return {true, 0u};                              // +0
  }
  // |x*y| = Sx*Sy * 2^(ex+ey-300) = P * 2^(ebase-150)
  const int ebase = static_cast<int>(bexp(x)) + static_cast<int>(bexp(y)) - 150;
  return round_rn(((x ^ y) & sign_bit) != 0u, sig(x) * sig(y), ebase);
}

constexpr F32 f32_add(std::uint32_t x, std::uint32_t y) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0u};
  if (x == 0u && y == 0u) return {false, 0u};       // e = 0
  if (x == 0u) return {true, y};                    // exact, y in N
  if (y == 0u) return {true, x};
  // Order by exponent: a has the larger (or equal) biased exponent.
  std::uint32_t a = x, b = y;
  if (bexp(b) > bexp(a)) { a = y; b = x; }
  unsigned d = bexp(a) - bexp(b);
  // Clamp: for d > 38, b's value is below 2^-14 ulp(a). Any such b gives the
  // same rounding, sign, tie (none) and zero (none) classification, so the
  // value 2^-(d-38) times smaller is an exact stand-in (NOTES_V3.md).
  if (d > 38u) d = 38u;
  const std::uint64_t ma = sig(a) << d;             // < 2^62
  const std::uint64_t mb = sig(b);
  const int ebase = static_cast<int>(bexp(a)) - static_cast<int>(d);
  const bool sa = (a & sign_bit) != 0u, sb = (b & sign_bit) != 0u;
  if (sa == sb) return round_rn(sa, ma + mb, ebase);
  if (ma == mb) return {false, 0u};                 // e = 0
  return ma > mb ? round_rn(sa, ma - mb, ebase) : round_rn(sb, mb - ma, ebase);
}

constexpr F32 f32_sub(std::uint32_t x, std::uint32_t y) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0u};
  if (y == 0u) return f32_add(x, 0u);
  return f32_add(x, y ^ sign_bit);                  // y in N, so -y in N
}

// Numeric order on N0 (no -0, so sign-magnitude order is total).
constexpr bool f32_less(std::uint32_t x, std::uint32_t y) {
  const bool nx = (x & sign_bit) != 0u, ny = (y & sign_bit) != 0u;
  if (nx != ny) return nx;
  return nx ? (x & ~sign_bit) > (y & ~sign_bit) : x < y;
}

static_assert(f32_mul(0x3f800000u, 0x3f000000u).bits == 0x3f000000u);
static_assert(f32_add(0x3f800000u, 0x3f800000u).bits == 0x40000000u);
static_assert(f32_add(0x3f800000u, 0x33800000u).bits == 0x3f800000u);  // 1 + 2^-24: tie, even
static_assert(f32_add(0x3f800001u, 0x33800000u).bits == 0x3f800002u);  // odd + half: up to even
static_assert(f32_mul(0x3fc00000u, 0x3f800001u).bits == 0x3fc00002u);  // 1.5 + 1.5u: tie, even
static_assert(f32_mul(0x00000000u, 0x3f800000u).ok && f32_mul(0x00000000u, 0x3f800000u).bits == 0u);
static_assert(f32_mul(0x00000000u, 0x00000000u).ok && f32_mul(0x00000000u, 0x00000000u).bits == 0u);
static_assert(f32_mul(0x00000000u, 0xbf800000u).ok == false);  // would be -0
static_assert(f32_mul(0xbf800000u, 0x00000000u).ok == false);
static_assert(f32_add(0x3f800000u, 0x33800001u).bits == 0x3f800001u);
static_assert(f32_sub(0x3f800000u, 0x3f800000u).ok == false);  // zero
static_assert(f32_mul(0x3f800001u, 0x3f800001u).bits == 0x3f800002u);
static_assert(f32_add(0x7f7fffffu, 0x73000000u).ok == false);  // max + half ulp: tie -> 2^128, overflow
static_assert(f32_add(0x7f7fffffu, 0x72ffffffu).bits == 0x7f7fffffu);
static_assert(f32_add(0x7f7fffffu, 0x73000001u).ok == false);  // overflow
static_assert(f32_less(0xbf800000u, 0x00000000u) && !f32_less(0x3f800000u, 0x3f800000u));

// ---- Rn = Rx * Ry (SSFR): DOMAIN_V2 rule, same derivation as execute_v2.cpp.
struct Ssfr { bool ok; std::uint32_t r; };
constexpr Ssfr ssfr(std::uint32_t xb, std::uint32_t yb) {
  if (xb == 0x80000000u && yb == 0x80000000u) return {false, 0u};          // (a)
  const std::int64_t p = std::int64_t{static_cast<std::int32_t>(xb)} *
                         std::int64_t{static_cast<std::int32_t>(yb)};
  const std::uint64_t m = static_cast<std::uint64_t>(p) << 1;
  const std::uint32_t f = static_cast<std::uint32_t>(m & 0xffffffffu);
  const std::uint32_t t = static_cast<std::uint32_t>(m >> 32);
  if (f == 0x80000000u) return {false, 0u};                                // (b)
  if ((t == 0u || t == 0xffffffffu) && f != 0u) return {false, 0u};        // (c)
  return {true, t + (f > 0x80000000u ? 1u : 0u)};
}
static_assert(ssfr(0x7fffffffu, 0x7fffffffu).r == 0x7ffffffeu);

bool known_op(Op op) {
  switch (op) {
    case Op::mul_f32: case Op::mul_ssfr: case Op::add_f32: case Op::sub_f32: case Op::pass_f32:
    case Op::comp_f32: case Op::add_i32: case Op::dm_load: case Op::dm_store:
    case Op::dm_load_abs: case Op::dm_store_abs: case Op::load_imm: case Op::jump: case Op::nop:
    case Op::mf_mul_add: case Op::mf_mul_sub: case Op::addsub_f32: case Op::mf_mul_addsub:
    case Op::jump_pc:
      return true;
  }
  return false;
}
bool is_jump(Op op) { return op == Op::jump || op == Op::jump_pc; }
bool known_cond(Cond c) {
  switch (c) {
    case Cond::always: case Cond::eq: case Cond::ne: case Cond::lt: case Cond::ge:
    case Cond::le: case Cond::gt:
      return true;
  }
  return false;
}
bool is_compute(Op op) {
  return op == Op::mul_f32 || op == Op::mul_ssfr || op == Op::add_f32 || op == Op::sub_f32 ||
         op == Op::pass_f32 || op == Op::comp_f32 || op == Op::add_i32 || op == Op::mf_mul_add ||
         op == Op::mf_mul_sub || op == Op::addsub_f32 || op == Op::mf_mul_addsub;
}

// Multifunction operand banks (TR p. B-101 Table B-9, p. B-105 Table B-11).
bool bank(unsigned r, unsigned lo) { return r >= lo && r < lo + 4u; }
bool mf_inputs_ok(const Instruction& ins) {
  return bank(ins.rx, 0u) && bank(ins.ry, 4u) && bank(ins.rxa, 8u) && bank(ins.rya, 12u);
}

// Registers used by each op (contract_v4 field table); unused fields are ignored.
bool registers_ok(const Instruction& ins) {
  switch (ins.op) {
    case Op::mul_f32: case Op::mul_ssfr: case Op::add_f32: case Op::sub_f32: case Op::add_i32:
      return ins.rn < n_r && ins.rx < n_r && ins.ry < n_r;
    case Op::pass_f32: return ins.rn < n_r && ins.rx < n_r;
    case Op::comp_f32: return ins.rx < n_r && ins.ry < n_r;
    case Op::dm_load: case Op::dm_store: return ins.rn < n_r && ins.ireg < n_i;
    case Op::dm_load_abs: case Op::dm_store_abs: case Op::load_imm: return ins.rn < n_r;
    case Op::jump: case Op::jump_pc: case Op::nop: return true;
    case Op::mf_mul_add: case Op::mf_mul_sub:
      return ins.rn < n_r && ins.ra < n_r && mf_inputs_ok(ins);  // rn == ra: ALU wins (D-023)
    case Op::addsub_f32:
      return ins.ra < n_r && ins.rs < n_r && ins.rxa < n_r && ins.rya < n_r && ins.ra != ins.rs;
    case Op::mf_mul_addsub:
      // rn may equal ra or rs (ALU wins, D-023); two ALU results to one register stay excluded.
      return ins.rn < n_r && ins.ra < n_r && ins.rs < n_r && mf_inputs_ok(ins) && ins.ra != ins.rs;
  }
  return false;
}

enum class CondResult { taken, skipped, unknown };
CondResult evaluate(Cond c, const Status& s) {
  switch (c) {
    case Cond::always: return CondResult::taken;
    case Cond::eq: return s.az ? CondResult::taken : CondResult::skipped;
    case Cond::ne: return s.az ? CondResult::skipped : CondResult::taken;
    default: break;
  }
  if (s.az && s.an) return CondResult::unknown;   // excluded by DOMAIN_V3
  if (!s.af && s.av) return CondResult::unknown;  // fixed-overflow branch of Table 3-4 (D-020)
  bool t = false;
  switch (c) {
    case Cond::lt: t = s.an; break;
    case Cond::ge: t = !s.an; break;
    case Cond::le: t = s.an || s.az; break;
    case Cond::gt: t = !(s.an || s.az); break;
    default: break;
  }
  return t ? CondResult::taken : CondResult::skipped;
}

void set_alu_float(Status& s, bool az, bool an) {
  s.az = az; s.an = an;
  s.av = s.ac = s.as = s.ai = false;
  s.af = true;
}

Error memory(Machine& m, bool load, std::uint32_t a, unsigned rn) {
  bool allowed = false;
  for (const Region& g : m.regions)
    if (g.first <= a && a <= g.last && (load ? g.readable : g.writable)) allowed = true;
  if (!allowed) return Error::bad_address;
  if (load) {
    const auto it = m.dm.find(a);
    if (it == m.dm.end()) return Error::bad_address;
    m.r[rn] = it->second;
  } else {
    m.dm[a] = m.r[rn];
  }
  return Error::ok;
}

// Multifunction: read all four operands, compute every component, check every
// component, then write. Any out-of-domain component -> no change at all.
// Write order is multiplier first, then ALU (sum, then difference), so when rn
// equals ra or rs the register ends with the ALU value (UM p. 2-10 precedence:
// ALU over multiplier). ra != rs is checked earlier. The product still sets
// mn/mv/mu/mi even when its register write is overridden.
Error multifunction(Machine& m, const Instruction& ins) {
  const bool has_mul = ins.op != Op::addsub_f32;
  const bool dual = ins.op == Op::addsub_f32 || ins.op == Op::mf_mul_addsub;
  const std::uint32_t xm = has_mul ? m.r[ins.rx] : 0u, ym = has_mul ? m.r[ins.ry] : 0u;
  const std::uint32_t xa = m.r[ins.rxa], ya = m.r[ins.rya];
  const F32 p = has_mul ? f32_mul(xm, ym) : F32{true, 0u};
  const F32 a = ins.op == Op::mf_mul_sub ? f32_sub(xa, ya) : f32_add(xa, ya);
  const F32 s = dual ? f32_sub(xa, ya) : F32{true, 0u};
  if (!p.ok || !a.ok || !s.ok) return Error::unsupported_number;
  if (has_mul) {
    m.r[ins.rn] = p.bits;  // overwritten below if rn == ra or rn == rs
    m.status.mn = (p.bits & sign_bit) != 0u;
    m.status.mv = m.status.mu = m.status.mi = false;
  }
  m.r[ins.ra] = a.bits;
  bool an = (a.bits & sign_bit) != 0u;
  if (dual) {
    m.r[ins.rs] = s.bits;
    an = an || (s.bits & sign_bit) != 0u;  // dual add/subtract: ALU flags ORed (UM p. 2-50)
  }
  set_alu_float(m.status, false, an);
  return Error::ok;
}

// The execute() body. pc_set reports a taken nondelayed jump (execute wrote pc).
Error exec_impl(Machine& m, const Instruction& ins, bool& pc_set) {
  // Precedence (NOTES_V4.md):
  //  1 unsupported (unknown op/cond; cond on a non-compute, non-jump op;
  //    delayed on a non-jump op; jump or jump_pc imm >= 2^24)
  //  2 bad_register (indices, multifunction banks, ra == rs)
  //  3 bad_sequence (jump/jump_pc while pending; before the condition)
  //  4 condition: (az&&an) or (!af&&av) for LT/GE/LE/GT -> unsupported_state;
  //    false -> ok, no change
  //  5 unsupported_state (taken jump_pc with pc + rel outside [0, 2^24);
  //    L[ireg] != 0)
  //  6 bad_address
  //  7 unsupported_number
  pc_set = false;
  if (!known_op(ins.op) || !known_cond(ins.cond)) return Error::unsupported;
  if (ins.cond != Cond::always && !is_compute(ins.op) && !is_jump(ins.op)) return Error::unsupported;
  if (ins.delayed && !is_jump(ins.op)) return Error::unsupported;
  if (is_jump(ins.op) && ins.imm >= pc_limit) return Error::unsupported;
  if (!registers_ok(ins)) return Error::bad_register;
  if (is_jump(ins.op) && m.pending_slots != 0u) return Error::bad_sequence;
  const CondResult c = evaluate(ins.cond, m.status);
  if (c == CondResult::unknown) return Error::unsupported_state;
  if (c == CondResult::skipped) return Error::ok;

  switch (ins.op) {
    case Op::mul_f32: {
      const F32 p = f32_mul(m.r[ins.rx], m.r[ins.ry]);
      if (!p.ok) return Error::unsupported_number;
      m.r[ins.rn] = p.bits;
      m.status.mn = (p.bits & sign_bit) != 0u;
      m.status.mv = m.status.mu = m.status.mi = false;
      return Error::ok;
    }
    case Op::mul_ssfr: {
      const Ssfr p = ssfr(m.r[ins.rx], m.r[ins.ry]);
      if (!p.ok) return Error::unsupported_number;
      m.r[ins.rn] = p.r;
      m.status.mn = (p.r & sign_bit) != 0u;
      m.status.mv = m.status.mu = m.status.mi = false;
      return Error::ok;
    }
    case Op::add_f32:
    case Op::sub_f32: {
      const std::uint32_t x = m.r[ins.rx], y = m.r[ins.ry];
      const F32 p = ins.op == Op::add_f32 ? f32_add(x, y) : f32_sub(x, y);
      if (!p.ok) return Error::unsupported_number;
      m.r[ins.rn] = p.bits;
      set_alu_float(m.status, false, (p.bits & sign_bit) != 0u);
      return Error::ok;
    }
    case Op::pass_f32: {
      const std::uint32_t x = m.r[ins.rx];
      if (!in_n0(x)) return Error::unsupported_number;
      m.r[ins.rn] = x;
      set_alu_float(m.status, x == 0u, (x & sign_bit) != 0u);
      return Error::ok;
    }
    case Op::comp_f32: {
      const std::uint32_t x = m.r[ins.rx], y = m.r[ins.ry];
      if (!in_n0(x) || !in_n0(y)) return Error::unsupported_number;
      set_alu_float(m.status, x == y, f32_less(x, y));
      return Error::ok;
    }
    case Op::add_i32: {
      const std::uint32_t x = m.r[ins.rx], y = m.r[ins.ry];
      const std::uint32_t r = x + y;  // mod 2^32, ALUSAT = 0
      const bool carry = r < x;
      const bool ovf = ((~(x ^ y) & (x ^ r)) & sign_bit) != 0u;  // same-sign inputs, sign flips
      m.r[ins.rn] = r;
      Status& s = m.status;
      s.az = r == 0u; s.an = (r & sign_bit) != 0u; s.av = ovf; s.ac = carry;
      s.as = s.ai = s.af = false;
      if (ovf) s.aos = true;
      return Error::ok;
    }
    case Op::dm_load:
    case Op::dm_store: {
      if (m.l[ins.ireg] != 0u) return Error::unsupported_state;
      return memory(m, ins.op == Op::dm_load, m.i[ins.ireg] + ins.imm, ins.rn);
    }
    case Op::dm_load_abs:
    case Op::dm_store_abs:
      return memory(m, ins.op == Op::dm_load_abs, ins.imm, ins.rn);
    case Op::load_imm:
      m.r[ins.rn] = ins.imm;
      return Error::ok;
    case Op::jump:
    case Op::jump_pc: {
      std::uint32_t target = ins.imm;
      if (ins.op == Op::jump_pc) {
        // rel = imm as 24-bit two's complement; target = P + rel, P = this jump's address.
        const std::int64_t rel = (ins.imm & 0x800000u) != 0u
                                     ? static_cast<std::int64_t>(ins.imm) - (std::int64_t{1} << 24)
                                     : static_cast<std::int64_t>(ins.imm);
        const std::int64_t t = static_cast<std::int64_t>(m.pc) + rel;
        if (t < 0 || t >= static_cast<std::int64_t>(pc_limit)) return Error::unsupported_state;
        target = static_cast<std::uint32_t>(t);
      }
      if (ins.delayed) {
        m.pending_slots = 2;
        m.pending_target = target;
      } else {
        m.pc = target;  // nondelayed: the two following words are never fetched here
        pc_set = true;
      }
      return Error::ok;
    }
    case Op::nop:
      return Error::ok;
    case Op::mf_mul_add: case Op::mf_mul_sub: case Op::addsub_f32: case Op::mf_mul_addsub:
      return multifunction(m, ins);
  }
  return Error::unsupported;
}

// True iff ins would be a taken nondelayed jump or jump_pc on m (pure; used only
// for the pc + 1 bound in step, which does not apply when the next pc is the
// target). For an out-of-range jump_pc target execute() then reports
// unsupported_state (NOTES_V5.md).
bool nondelayed_taken(const Machine& m, const Instruction& ins) {
  return is_jump(ins.op) && !ins.delayed && m.pending_slots == 0u && known_cond(ins.cond) &&
         evaluate(ins.cond, m.status) == CondResult::taken;
}

}  // namespace

Error execute(Machine& m, const Instruction& ins) {
  bool pc_set = false;
  return exec_impl(m, ins, pc_set);
}

// step/run: v0.2 rules, plus the D-022 taken nondelayed jump (pc = target, one
// step); jump_pc is treated exactly as jump (DOMAIN_V5).
Error step(Machine& m) {
  if (m.pc >= pc_limit) return Error::bad_address;
  const auto it = m.pm.find(m.pc);
  if (it == m.pm.end()) return Error::bad_address;
  const Decoded d = decode(it->second);
  if (d.error != Error::ok) return d.error;
  if (!d.instruction) return Error::unsupported;
  const bool began_pending = m.pending_slots > 0u;
  const bool to_target = began_pending && m.pending_slots == 1u;
  if (!to_target && !nondelayed_taken(m, *d.instruction) && m.pc + 1u >= pc_limit)
    return Error::bad_address;
  const std::uint32_t pc = m.pc;
  bool pc_set = false;
  const Error e = exec_impl(m, *d.instruction, pc_set);
  if (e != Error::ok) return e;
  if (pc_set) return Error::ok;  // taken nondelayed jump: execute set pc = target
  if (began_pending) {
    --m.pending_slots;
    m.pc = m.pending_slots == 0u ? m.pending_target : pc + 1u;
  } else {
    m.pc = pc + 1u;
  }
  return Error::ok;
}

RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps) {
  std::uint64_t steps = 0;
  for (;;) {
    if (m.pc == stop_pc && m.pending_slots == 0u) return {Error::ok, steps, m.pc};
    if (steps == max_steps) return {Error::step_limit, steps, m.pc};
    const Error e = step(m);
    if (e != Error::ok) return {e, steps, m.pc};
    ++steps;
  }
}

}  // namespace lab::v5
