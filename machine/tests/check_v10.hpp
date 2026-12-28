// NDEBUG-independent helpers for the machine lane v0.10 tests.
#pragma once
#include "check_v9.hpp"  // first, so the MT_ macros below replace the mt9 ones in any include order
#include "lab/contract_v10.hpp"

#include <cstdint>
#include <cstdio>
#include <cstdlib>

namespace mt10 {

using lab::v10::Cond;
using lab::v10::Dag;
using lab::v10::Error;
using lab::v10::Instruction;
using lab::v10::Machine;
using lab::v10::Op;
using lab::v10::RunResult;
using lab::v10::Status;

inline int failures = 0;

inline const char* name(Error e) { return mt9::name(static_cast<mt9::Error>(static_cast<unsigned>(e))); }

#undef MT_CHECK
#undef MT_ERR
#define MT_CHECK(cond)                                                       \
  do {                                                                       \
    if (!(cond)) {                                                           \
      std::fprintf(stderr, "FAIL line %u: %s\n", unsigned{__LINE__}, #cond); \
      ++::mt10::failures;                                                    \
    }                                                                        \
  } while (0)

#define MT_ERR(got, want)                                                                    \
  do {                                                                                       \
    const ::mt10::Error g_ = (got), w_ = (want);                                             \
    if (g_ != w_) {                                                                          \
      std::fprintf(stderr, "FAIL line %u: got %s want %s\n", unsigned{__LINE__},             \
                   ::mt10::name(g_), ::mt10::name(w_));                                      \
      ++::mt10::failures;                                                                    \
    }                                                                                        \
  } while (0)

// DOMAIN_V10 §5: the 19 DOMAIN_V3 bits, then bit 19 = sv, 20 = sz, 21 = ss.
inline std::uint32_t mask(const Status& s) {
  lab::v9::Status t;
  t.az = s.az; t.av = s.av; t.an = s.an; t.ac = s.ac; t.as = s.as; t.ai = s.ai; t.af = s.af;
  t.mn = s.mn; t.mv = s.mv; t.mu = s.mu; t.mi = s.mi;
  t.aus = s.aus; t.avs = s.avs; t.aos = s.aos; t.ais = s.ais;
  t.mos = s.mos; t.mvs = s.mvs; t.mus = s.mus; t.mis = s.mis;
  return mt9::mask(t) | (s.sv ? 1u << 19 : 0u) | (s.sz ? 1u << 20 : 0u) | (s.ss ? 1u << 21 : 0u);
}
inline Status status_of(std::uint32_t m) {
  const lab::v9::Status t = mt9::status_of(m & 0x7ffffu);
  Status s;
  s.az = t.az; s.av = t.av; s.an = t.an; s.ac = t.ac; s.as = t.as; s.ai = t.ai; s.af = t.af;
  s.mn = t.mn; s.mv = t.mv; s.mu = t.mu; s.mi = t.mi;
  s.aus = t.aus; s.avs = t.avs; s.aos = t.aos; s.ais = t.ais;
  s.mos = t.mos; s.mvs = t.mvs; s.mus = t.mus; s.mis = t.mis;
  s.sv = ((m >> 19) & 1u) != 0u; s.sz = ((m >> 20) & 1u) != 0u; s.ss = ((m >> 21) & 1u) != 0u;
  return s;
}
inline constexpr std::uint32_t shifter_bits = 0x380000u;

inline Machine sentinel_machine() {
  Machine m;
  for (unsigned k = 0; k < 16; ++k) m.r[k] = 0xa5a50000u ^ (k * 0x01010101u) ^ 0x5au;
  for (unsigned k = 0; k < 8; ++k) {
    m.i[k] = 0x5000u + 0x10u * k;
    m.m[k] = 0xc0de0000u + k;
    m.b[k] = 0xb0b00000u + k;
  }
  m.status = status_of(0x2a5a5u | (1u << 21));  // ss = 1 so a shifter op visibly clears it
  m.pc = 0x123;
  for (std::uint32_t a = 0x5000u; a < 0x5010u; ++a) m.dm[a] = 0x10000000u + a;
  m.regions = {{0x5000u, 0x50ffu, true, true}};
  return m;
}

inline Error exec_atomic(Machine& m, const Instruction& ins, unsigned line) {
  const Machine before = m;
  const Error e = lab::v10::execute(m, ins);
  if (e != Error::ok && !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: machine changed on error %s\n", line, name(e));
    ++failures;
  }
  return e;
}

// Register form: Rn = OP Rx BY Ry.
inline Instruction sr(Op op, unsigned rn, unsigned rx, unsigned ry, Cond c = Cond::always) {
  Instruction i;
  i.op = op; i.rn = rn; i.rx = rx; i.ry = ry; i.cond = c;
  return i;
}
// Immediate form with a raw 12-bit imm.
inline Instruction si(Op op, unsigned rn, unsigned rx, std::uint32_t imm, Cond c = Cond::always) {
  Instruction i;
  i.op = op; i.rn = rn; i.rx = rx; i.imm = imm; i.cond = c;
  return i;
}
// {DATAEX, DATA} for a data8 value -128..127 (DATAEX = sext(DATA[7])).
inline std::uint32_t d8(int n) { return static_cast<std::uint32_t>(n) & 0xfffu; }
// {len6, bit6} as the 12-bit imm / the low 12 bits of Ry.
inline std::uint32_t bl(unsigned bit6, unsigned len6) { return (len6 << 6) | bit6; }
// The immediate form of a register-form op.
inline Op imm_of(Op r) {
  return static_cast<Op>(static_cast<unsigned>(r) - static_cast<unsigned>(Op::lshift_r) +
                         static_cast<unsigned>(Op::lshift_i));
}

// Branch helpers (as mt8).
inline std::uint32_t rel6(std::int64_t rel) { return static_cast<std::uint32_t>(rel) & 0x3fu; }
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
inline Instruction nop() { Instruction i; i.op = Op::nop; return i; }

inline int finish(const char* test) {
  if (failures != 0) {
    std::fprintf(stderr, "%s: %d failure(s)\n", test, failures);
    return EXIT_FAILURE;
  }
  std::printf("%s: PASS\n", test);
  return EXIT_SUCCESS;
}

}  // namespace mt10
