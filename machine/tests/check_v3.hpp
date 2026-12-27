// NDEBUG-independent helpers for the machine lane v0.3 tests.
#pragma once
#include "lab/contract_v3.hpp"

#include <cstdint>
#include <cstdio>
#include <cstdlib>

namespace mt3 {

using lab::v3::Cond;
using lab::v3::Error;
using lab::v3::Instruction;
using lab::v3::Machine;
using lab::v3::Op;
using lab::v3::Status;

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

#define MT_CHECK(cond)                                                       \
  do {                                                                       \
    if (!(cond)) {                                                           \
      std::fprintf(stderr, "FAIL line %u: %s\n", unsigned{__LINE__}, #cond); \
      ++::mt3::failures;                                                     \
    }                                                                        \
  } while (0)

#define MT_ERR(got, want)                                                                    \
  do {                                                                                       \
    const ::mt3::Error g_ = (got), w_ = (want);                                              \
    if (g_ != w_) {                                                                          \
      std::fprintf(stderr, "FAIL line %u: got %s want %s\n", unsigned{__LINE__},             \
                   ::mt3::name(g_), ::mt3::name(w_));                                        \
      ++::mt3::failures;                                                                     \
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
  const Error e = lab::v3::execute(m, ins);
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
inline Instruction jump(std::uint32_t t) {
  Instruction i;
  i.op = Op::jump; i.imm = t; i.delayed = true;
  return i;
}

inline int finish(const char* test) {
  if (failures != 0) {
    std::fprintf(stderr, "%s: %d failure(s)\n", test, failures);
    return EXIT_FAILURE;
  }
  std::printf("%s: PASS\n", test);
  return EXIT_SUCCESS;
}

}  // namespace mt3
