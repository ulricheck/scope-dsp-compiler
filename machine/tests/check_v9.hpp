// NDEBUG-independent helpers for the machine lane v0.9 tests.
#pragma once
#include "check_v8.hpp"  // first, so the MT_ macros below replace the mt8 ones in any include order
#include "lab/contract_v9.hpp"

#include <cstdint>
#include <cstdio>
#include <cstdlib>

namespace mt9 {

using lab::v9::Cond;
using lab::v9::Dag;
using lab::v9::Error;
using lab::v9::Instruction;
using lab::v9::Machine;
using lab::v9::Op;
using lab::v9::RunResult;
using lab::v9::Status;

inline int failures = 0;

inline const char* name(Error e) { return mt8::name(static_cast<mt8::Error>(static_cast<unsigned>(e))); }

#undef MT_CHECK
#undef MT_ERR
#define MT_CHECK(cond)                                                       \
  do {                                                                       \
    if (!(cond)) {                                                           \
      std::fprintf(stderr, "FAIL line %u: %s\n", unsigned{__LINE__}, #cond); \
      ++::mt9::failures;                                                     \
    }                                                                        \
  } while (0)

#define MT_ERR(got, want)                                                                    \
  do {                                                                                       \
    const ::mt9::Error g_ = (got), w_ = (want);                                              \
    if (g_ != w_) {                                                                          \
      std::fprintf(stderr, "FAIL line %u: got %s want %s\n", unsigned{__LINE__},             \
                   ::mt9::name(g_), ::mt9::name(w_));                                        \
      ++::mt9::failures;                                                                     \
    }                                                                                        \
  } while (0)

inline std::uint32_t mask(const Status& s) {
  lab::v8::Status t;
  t.az = s.az; t.av = s.av; t.an = s.an; t.ac = s.ac; t.as = s.as; t.ai = s.ai; t.af = s.af;
  t.mn = s.mn; t.mv = s.mv; t.mu = s.mu; t.mi = s.mi;
  t.aus = s.aus; t.avs = s.avs; t.aos = s.aos; t.ais = s.ais;
  t.mos = s.mos; t.mvs = s.mvs; t.mus = s.mus; t.mis = s.mis;
  return mt8::mask(t);
}
inline Status status_of(std::uint32_t m) {
  const lab::v8::Status t = mt8::status_of(m);
  Status s;
  s.az = t.az; s.av = t.av; s.an = t.an; s.ac = t.ac; s.as = t.as; s.ai = t.ai; s.af = t.af;
  s.mn = t.mn; s.mv = t.mv; s.mu = t.mu; s.mi = t.mi;
  s.aus = t.aus; s.avs = t.avs; s.aos = t.aos; s.ais = t.ais;
  s.mos = t.mos; s.mvs = t.mvs; s.mus = t.mus; s.mis = t.mis;
  return s;
}

// Distinct sentinels in every register file; DM regions: 0x5000-0x50ff rw,
// 0x6000-0x60ff read-only, 0x7000-0x70ff write-only, 0xffffff00-0xffffffff rw.
inline Machine sentinel_machine() {
  Machine m;
  for (unsigned k = 0; k < 16; ++k) m.r[k] = 0xa5a50000u ^ (k * 0x01010101u) ^ 0x5au;
  for (unsigned k = 0; k < 8; ++k) {
    m.i[k] = 0x5000u + 0x10u * k;
    m.m[k] = 0xc0de0000u + k;
    m.b[k] = 0xb0b00000u + k;
  }
  m.status = status_of(0x2a5a5u);
  m.pc = 0x123;
  for (std::uint32_t a = 0x5000u; a < 0x5100u; ++a) m.dm[a] = 0x10000000u + a;
  for (std::uint32_t a = 0x6000u; a < 0x6100u; ++a) m.dm[a] = 0x60000000u + a;
  m.dm[0xffffffffu] = 0xfeedfaceu;
  m.dm[0x0u] = 0x0badf00du;
  m.regions = {{0x5000u, 0x50ffu, true, true}, {0x6000u, 0x60ffu, true, false},
               {0x7000u, 0x70ffu, false, true}, {0xffffff00u, 0xffffffffu, true, true},
               {0x0u, 0xffu, true, true}};
  return m;
}

inline Error exec_atomic(Machine& m, const Instruction& ins, unsigned line) {
  const Machine before = m;
  const Error e = lab::v9::execute(m, ins);
  if (e != Error::ok && !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: machine changed on error %s\n", line, name(e));
    ++failures;
  }
  return e;
}

inline Instruction t3(Op op, unsigned rn, unsigned ireg, unsigned mreg) {
  Instruction i;
  i.op = op; i.rn = rn; i.ireg = ireg; i.mreg = mreg;
  return i;
}
inline Instruction t4(Op op, unsigned rn, unsigned ireg, std::int64_t d) {
  Instruction i;
  i.op = op; i.rn = rn; i.ireg = ireg; i.imm = static_cast<std::uint32_t>(d) & 0x3fu;
  return i;
}
inline Instruction dag(Op op, Dag d, unsigned k, std::uint32_t imm) {
  Instruction i;
  i.op = op; i.dag = d; i.ireg = k; i.imm = imm;
  return i;
}
inline Instruction mem(Op op, unsigned rn, std::uint32_t imm, unsigned ireg = 0) {
  Instruction i;
  i.op = op; i.rn = rn; i.imm = imm; i.ireg = ireg;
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

}  // namespace mt9
