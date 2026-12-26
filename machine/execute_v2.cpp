// lab::v2::execute / step / run for contract v0.2 (machine lane, G3).
//
// Binding semantics: include/lab/DOMAIN_V2.md. Manual confirmations, error
// precedence and the projection are in machine/NOTES_V2.md.
//
// This translation unit references lab::v2::decode (decoder lane) as an
// external symbol only. It is kept separate from execute.cpp so that v0.1
// users of lab_machine never pull in that reference.
//
// Atomicity: every operation validates all inputs into locals first and only
// then performs its writes, none of which can fail. So any error leaves the
// whole Machine bit-identical.
#include "lab/contract.hpp"
#include "lab/contract_v2.hpp"

#include <cstdint>

namespace lab::v2 {
namespace {

constexpr unsigned n_r = 16;
constexpr unsigned n_i = 8;
constexpr std::uint32_t pc_limit = std::uint32_t{1} << 24;  // 24-bit program address space

bool known_op(Op op) {
  switch (op) {
    case Op::mul_f32: case Op::mul_ssfr: case Op::dm_load: case Op::dm_store: case Op::jump:
      return true;
  }
  return false;
}

// ---- Rn = Rx * Ry (SSFR) -----------------------------------------------------
struct Ssfr { bool ok; std::uint32_t r; };

// DOMAIN_V2 steps 1-4. All arithmetic in uint64 (two's complement, no UB).
constexpr Ssfr ssfr(std::uint32_t xb, std::uint32_t yb) {
  // (a) x = y = -2^31: M = 2^63 would not fit; excluded.
  if (xb == 0x80000000u && yb == 0x80000000u) return {false, 0u};
  const std::int64_t x = static_cast<std::int32_t>(xb);
  const std::int64_t y = static_cast<std::int32_t>(yb);
  const std::int64_t p = x * y;  // |p| <= 2^62, exact
  // M = 2P in (-2^63, 2^63) outside (a): fits int64; form it in uint64.
  const std::uint64_t m = static_cast<std::uint64_t>(p) << 1;
  const std::uint32_t f = static_cast<std::uint32_t>(m & 0xffffffffu);  // bits 31:0
  const std::uint32_t t = static_cast<std::uint32_t>(m >> 32);          // bits 63:32 (two's compl.)
  if (f == 0x80000000u) return {false, 0u};                             // (b) exact tie
  if ((t == 0u || t == 0xffffffffu) && f != 0u) return {false, 0u};     // (c) MU region
  // R = T + (F > 2^31). T + 1 cannot wrap: T = 2^31-1 needs F = 0 (NOTES_V2).
  return {true, t + (f > 0x80000000u ? 1u : 0u)};
}

static_assert(ssfr(0x40000000u, 0x40000000u).r == 0x20000000u);  // 0.5 * 0.5 = 0.25
static_assert(ssfr(0x80000000u, 0x40000000u).r == 0xc0000000u);  // -1 * 0.5 = -0.5
static_assert(!ssfr(0x80000000u, 0x80000000u).ok);              // (a)
static_assert(!ssfr(0x00000001u, 0x00000001u).ok);              // (c), M = 2
static_assert(!ssfr(0x00008000u, 0x00008000u).ok);              // M = 2^31: T = 0, F = 2^31 (b)
static_assert(ssfr(0x00010000u, 0x00008000u).r == 1u);            // M = 2^32: T = 1, F = 0
static_assert(!ssfr(0x00000003u, 0x40000000u).ok);              // (b), M = 3*2^31: tie
static_assert(ssfr(0x7fffffffu, 0x7fffffffu).r == 0x7ffffffeu);  // (1-2^-31)^2

}  // namespace

Error execute(Machine& m, const Instruction& ins) {
  // Precedence (machine/NOTES_V2.md):
  //   1 unsupported  (unknown op; delayed flag wrong for the op; jump target >= 2^24)
  //   2 bad_register (an index the op uses is out of range)
  //   3 bad_sequence (jump while a delayed branch is pending)
  //   4 unsupported_state (L[ireg] != 0)
  //   5 bad_address  (region / uninitialised word)
  //   6 unsupported_number
  if (!known_op(ins.op)) return Error::unsupported;
  if (ins.delayed != (ins.op == Op::jump)) return Error::unsupported;

  switch (ins.op) {
    case Op::mul_f32:
    case Op::mul_ssfr: {
      if (ins.rn >= n_r || ins.rx >= n_r || ins.ry >= n_r) return Error::bad_register;
      const std::uint32_t x = m.r[ins.rx];  // read both sources before any write
      const std::uint32_t y = m.r[ins.ry];
      std::uint32_t result = 0;
      bool negative = false;
      if (ins.op == Op::mul_f32) {
        // Reuse the frozen v0.1 exact method unchanged (same domain, D-005).
        lab::State s{};
        s.r[0] = x;
        s.r[1] = y;
        if (lab::execute(s, lab::Instruction{lab::Op::mul_f32, 2, 0, 1}) != lab::Error::ok)
          return Error::unsupported_number;
        result = s.r[2];
        negative = (result & 0x80000000u) != 0u;  // +0 -> 0; -0 never produced in domain
      } else {
        const Ssfr q = ssfr(x, y);
        if (!q.ok) return Error::unsupported_number;
        result = q.r;
        negative = (result & 0x80000000u) != 0u;
      }
      m.r[ins.rn] = result;
      m.status.mn = negative;
      m.status.mv = false;
      m.status.mu = false;
      m.status.mi = false;
      // Sticky bits unchanged: their conditions do not occur in the domain.
      return Error::ok;
    }
    case Op::dm_load:
    case Op::dm_store: {
      if (ins.rn >= n_r || ins.ireg >= n_i) return Error::bad_register;
      if (m.l[ins.ireg] != 0u) return Error::unsupported_state;
      const std::uint32_t a = m.i[ins.ireg] + ins.imm;  // mod 2^32, I not updated
      const bool load = ins.op == Op::dm_load;
      bool allowed = false;
      for (const Region& g : m.regions)
        if (g.first <= a && a <= g.last && (load ? g.readable : g.writable)) allowed = true;
      if (!allowed) return Error::bad_address;
      if (load) {
        const auto it = m.dm.find(a);
        if (it == m.dm.end()) return Error::bad_address;
        m.r[ins.rn] = it->second;
      } else {
        m.dm[a] = m.r[ins.rn];
      }
      return Error::ok;
    }
    case Op::jump: {
      if (ins.imm >= pc_limit) return Error::unsupported;
      if (m.pending_slots != 0u) return Error::bad_sequence;
      m.pending_slots = 2;
      m.pending_target = ins.imm;
      return Error::ok;
    }
  }
  return Error::unsupported;
}

Error step(Machine& m) {
  // 1. Fetch. pc outside the 24-bit space, or an absent word -> bad_address.
  if (m.pc >= pc_limit) return Error::bad_address;
  const auto it = m.pm.find(m.pc);
  if (it == m.pm.end()) return Error::bad_address;
  // 2. Decode; decoder errors pass through unchanged.
  const Decoded d = decode(it->second);
  if (d.error != Error::ok) return d.error;
  if (!d.instruction) return Error::unsupported;  // decoder broke its contract: reject, never guess
  // Next pc must be computable before any write (no failure after execute).
  const bool began_pending = m.pending_slots > 0u;
  const bool to_target = began_pending && m.pending_slots == 1u;
  if (!to_target && m.pc + 1u >= pc_limit) return Error::bad_address;  // sequential pc leaves 24 bits
  // 3. Execute (atomic).
  const Error e = execute(m, *d.instruction);
  if (e != Error::ok) return e;
  if (began_pending) {
    --m.pending_slots;
    m.pc = m.pending_slots == 0u ? m.pending_target : m.pc + 1u;
  } else {
    m.pc = m.pc + 1u;  // ordinary instruction, or the jump itself (slots now armed)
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

}  // namespace lab::v2
