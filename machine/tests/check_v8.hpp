// NDEBUG-independent helpers for the machine lane v0.8 tests.
#pragma once
#include "check_v7.hpp"  // first, so the MT_ macros below replace the mt7 ones in any include order
#include "lab/contract_v8.hpp"

#include <cstdint>
#include <cstdio>
#include <cstdlib>

namespace mt8 {

using lab::v8::Cond;
using lab::v8::Error;
using lab::v8::Instruction;
using lab::v8::Machine;
using lab::v8::Op;
using lab::v8::Status;

inline int failures = 0;

inline const char* name(Error e) {
  switch (e) {
    case Error::ok: return "ok";
    case Error::bad_word: return "bad_word";
    case Error::unsupported: return "unsupported";
    case Error::bad_register: return "bad_register";
    case Error::unsupported_number: return "unsupported_number";
    case Error::bad_address: return "bad_address";
    case Error::unsupported_state: return "unsupported_state";
    case Error::step_limit: return "step_limit";
    case Error::bad_sequence: return "bad_sequence";
  }
  return "?";
}

#undef MT_CHECK
#undef MT_ERR
#define MT_CHECK(cond)                                                       \
  do {                                                                       \
    if (!(cond)) {                                                           \
      std::fprintf(stderr, "FAIL line %u: %s\n", unsigned{__LINE__}, #cond); \
      ++::mt8::failures;                                                     \
    }                                                                        \
  } while (0)

#define MT_ERR(got, want)                                                                    \
  do {                                                                                       \
    const ::mt8::Error g_ = (got), w_ = (want);                                              \
    if (g_ != w_) {                                                                          \
      std::fprintf(stderr, "FAIL line %u: got %s want %s\n", unsigned{__LINE__},             \
                   ::mt8::name(g_), ::mt8::name(w_));                                        \
      ++::mt8::failures;                                                                     \
    }                                                                                        \
  } while (0)

// DOMAIN_V3 status mask: bit 0.. = az av an ac as ai af mn mv mu mi aus avs aos ais mos mvs mus mis
inline std::uint32_t mask(const Status& s) {
  const bool b[19] = {s.az, s.av, s.an, s.ac, s.as, s.ai, s.af, s.mn, s.mv, s.mu,
                      s.mi, s.aus, s.avs, s.aos, s.ais, s.mos, s.mvs, s.mus, s.mis};
  std::uint32_t m = 0;
  for (unsigned k = 0; k < 19; ++k) m |= (b[k] ? 1u : 0u) << k;
  return m;
}
inline Status status_of(std::uint32_t m) {
  auto g = [m](unsigned k) { return ((m >> k) & 1u) != 0u; };
  Status s;
  s.az = g(0); s.av = g(1); s.an = g(2); s.ac = g(3); s.as = g(4); s.ai = g(5); s.af = g(6);
  s.mn = g(7); s.mv = g(8); s.mu = g(9); s.mi = g(10);
  s.aus = g(11); s.avs = g(12); s.aos = g(13); s.ais = g(14);
  s.mos = g(15); s.mvs = g(16); s.mus = g(17); s.mis = g(18);
  return s;
}

inline Machine sentinel_machine() {
  Machine m;
  for (unsigned k = 0; k < 16; ++k) m.r[k] = 0xa5a50000u ^ (k * 0x01010101u) ^ 0x5au;
  for (unsigned k = 0; k < 8; ++k) m.i[k] = 0x00001000u * (k + 1u);
  m.status = status_of(0x2a5a5u);
  m.pc = 0x123;
  m.pm[0x100] = 0x0000deadbeefULL;
  m.dm[0x5000] = 0x11111111u;
  m.dm[0x5001] = 0x22222222u;
  m.dm[0x6000] = 0x66666666u;
  m.regions = {{0x5000u, 0x50ffu, true, true}, {0x6000u, 0x60ffu, true, false},
               {0x7000u, 0x70ffu, false, true}};
  return m;
}

inline Error exec_atomic(Machine& m, const Instruction& ins, unsigned line) {
  const Machine before = m;
  const Error e = lab::v8::execute(m, ins);
  if (e != Error::ok && !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: machine changed on error %s\n", line, name(e));
    ++failures;
  }
  return e;
}

inline Instruction ins3(Op op, unsigned rn, unsigned rx, unsigned ry, Cond c = Cond::always) {
  Instruction i;
  i.op = op; i.rn = rn; i.rx = rx; i.ry = ry; i.cond = c;
  return i;
}
inline Instruction mem(Op op, unsigned rn, std::uint32_t imm, unsigned ireg = 0) {
  Instruction i;
  i.op = op; i.rn = rn; i.imm = imm; i.ireg = ireg;
  return i;
}
inline Instruction jump(std::uint32_t t, bool delayed = true, Cond c = Cond::always) {
  Instruction i;
  i.op = Op::jump; i.imm = t; i.delayed = delayed; i.cond = c;
  return i;
}
// PC-relative jump: rel is a signed offset, encoded into the raw 24-bit imm field.
inline std::uint32_t rel24(std::int64_t rel) { return static_cast<std::uint32_t>(rel) & 0xffffffu; }
inline Instruction jump_pc(std::int64_t rel, bool delayed = true, Cond c = Cond::always) {
  Instruction i;
  i.op = Op::jump_pc; i.imm = rel24(rel); i.delayed = delayed; i.cond = c;
  return i;
}
// Multifunction / dual add-subtract (contract_v7 field table).
inline Instruction mf(Op op, unsigned rn, unsigned rx, unsigned ry, unsigned ra, unsigned rxa,
                      unsigned rya, unsigned rs = 0, Cond c = Cond::always) {
  Instruction i;
  i.op = op; i.rn = rn; i.rx = rx; i.ry = ry; i.ra = ra; i.rxa = rxa; i.rya = rya; i.rs = rs;
  i.cond = c;
  return i;
}
inline Instruction addsub(unsigned ra, unsigned rs, unsigned rx, unsigned ry, Cond c = Cond::always) {
  Instruction i;
  i.op = Op::addsub_f32; i.ra = ra; i.rs = rs; i.rxa = rx; i.rya = ry; i.cond = c;
  return i;
}
// Execute and also check bit-identity on error and the register footprint on ok:
// only `allowed` registers (bitmask) may change.
inline Error exec_fp(Machine& m, const Instruction& ins, unsigned allowed, unsigned line) {
  const Machine before = m;
  const Error e = exec_atomic(m, ins, line);
  if (e == Error::ok) {
    for (unsigned k = 0; k < 16; ++k)
      if (((allowed >> k) & 1u) == 0u && m.r[k] != before.r[k]) {
        std::fprintf(stderr, "FAIL line %u: r%u changed outside footprint\n", line, k);
        ++failures;
      }
    if (!(m.dm == before.dm) || m.pc != before.pc || m.pending_slots != before.pending_slots ||
        m.pending_target != before.pending_target || m.i != before.i || m.l != before.l ||
        m.pc_stack != before.pc_stack || m.loop_stack != before.loop_stack) {
      std::fprintf(stderr, "FAIL line %u: non-register state changed\n", line);
      ++failures;
    }
  }
  return e;
}

// v0.6 branch ops. rel6/rel24 encode signed offsets into the raw RELADDR field.
inline std::uint32_t rel6(std::int64_t rel) { return static_cast<std::uint32_t>(rel) & 0x3fu; }
inline Instruction call(std::uint32_t t, bool delayed = false, Cond c = Cond::always) {
  Instruction i;
  i.op = Op::call; i.imm = t; i.delayed = delayed; i.cond = c;
  return i;
}
inline Instruction call_pc(std::int64_t rel, bool delayed = false, Cond c = Cond::always) {
  Instruction i;
  i.op = Op::call_pc; i.imm = rel24(rel); i.delayed = delayed; i.cond = c;
  return i;
}
// Type 9/11 with an optional compute: `comp` supplies cop (its op) and the register fields.
inline Instruction with_compute(Instruction i, const Instruction& comp, bool els) {
  i.cop = comp.op; i.else_compute = els;
  i.rn = comp.rn; i.rx = comp.rx; i.ry = comp.ry; i.ra = comp.ra; i.rs = comp.rs;
  i.rxa = comp.rxa; i.rya = comp.rya;
  return i;
}
inline Instruction rts(bool delayed = false, Cond c = Cond::always) {
  Instruction i;
  i.op = Op::rts; i.delayed = delayed; i.cond = c;
  return i;
}
inline Instruction jump_pc6(std::int64_t rel, bool delayed = false, Cond c = Cond::always) {
  Instruction i;
  i.op = Op::jump_pc6; i.imm = rel6(rel); i.delayed = delayed; i.cond = c;
  return i;
}
inline Instruction call_pc6(std::int64_t rel, bool delayed = false, Cond c = Cond::always) {
  Instruction i;
  i.op = Op::call_pc6; i.imm = rel6(rel); i.delayed = delayed; i.cond = c;
  return i;
}

// v0.7 DO UNTIL LCE. rel is the signed end offset (end - DO address).
inline Instruction do_lce(std::int64_t rel, std::uint32_t count) {
  Instruction i;
  i.op = Op::do_lce; i.imm = rel24(rel); i.count = count;
  return i;
}
inline Instruction do_lce_r(std::int64_t rel, unsigned rx) {
  Instruction i;
  i.op = Op::do_lce_r; i.imm = rel24(rel); i.rx = rx;
  return i;
}
inline Instruction nop() { Instruction i; i.op = Op::nop; return i; }

inline int finish(const char* test) {
  if (failures != 0) {
    std::fprintf(stderr, "%s: %d failure(s)\n", test, failures);
    return EXIT_FAILURE;
  }
  std::printf("%s: PASS\n", test);
  return EXIT_SUCCESS;
}

}  // namespace mt8
