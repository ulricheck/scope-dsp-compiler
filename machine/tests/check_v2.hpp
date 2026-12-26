// NDEBUG-independent helpers for the machine lane v0.2 tests (G3).
#pragma once
#include "lab/contract_v2.hpp"

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>

namespace mt2 {

using lab::v2::Error;
using lab::v2::Instruction;
using lab::v2::Machine;
using lab::v2::Op;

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

inline void fail(const char* what, unsigned line) {
  std::fprintf(stderr, "FAIL line %u: %s\n", line, what);
  ++failures;
}

#define MT_CHECK(cond) \
  do { if (!(cond)) ::mt2::fail(#cond, __LINE__); } while (0)

#define MT_ERR(got, want)                                                                   \
  do {                                                                                      \
    const ::mt2::Error g_ = (got), w_ = (want);                                             \
    if (g_ != w_) {                                                                         \
      std::fprintf(stderr, "FAIL line %u: got %s want %s\n", __LINE__, ::mt2::name(g_),     \
                   ::mt2::name(w_));                                                        \
      ++::mt2::failures;                                                                    \
    }                                                                                       \
  } while (0)

// Full-machine equality. Machine's defaulted operator== is implicitly deleted
// in contract v0.2 because Region has no operator== (reported in HANDOFF.md),
// so the tests compare every field explicitly.
inline bool same(const lab::v2::Region& a, const lab::v2::Region& b) {
  return a.first == b.first && a.last == b.last && a.readable == b.readable &&
         a.writable == b.writable;
}
inline bool same(const Machine& a, const Machine& b) {
  if (a.regions.size() != b.regions.size()) return false;
  for (std::size_t k = 0; k < a.regions.size(); ++k)
    if (!same(a.regions[k], b.regions[k])) return false;
  return a.r == b.r && a.i == b.i && a.l == b.l && a.status == b.status && a.pc == b.pc &&
         a.pending_slots == b.pending_slots && a.pending_target == b.pending_target &&
         a.pm == b.pm && a.dm == b.dm;
}

// A fully populated machine: every field non-default so that stray writes show.
// L registers are zero (L != 0 is a separate negative case).
inline Machine sentinel_machine() {
  Machine m;
  for (unsigned k = 0; k < 16; ++k) m.r[k] = 0xa5a50000u ^ (k * 0x01010101u) ^ 0x5au;
  for (unsigned k = 0; k < 8; ++k) m.i[k] = 0x00001000u * (k + 1u);
  m.status = {true, false, true, false, true, false, true, false};
  m.pc = 0x123;
  m.pm[0x100] = 0x0000deadbeefULL;
  m.dm[0x5000] = 0x11111111u;
  m.dm[0x5001] = 0x22222222u;
  m.regions = {{0x5000u, 0x50ffu, true, true}, {0x6000u, 0x60ffu, true, false},
               {0x7000u, 0x70ffu, false, true}};
  m.dm[0x6000] = 0x66666666u;
  return m;
}

// Execute and require: error code; on error the whole machine identical.
inline Error exec_atomic(Machine& m, const Instruction& ins, unsigned line) {
  const Machine before = m;
  const Error e = lab::v2::execute(m, ins);
  if (e != Error::ok && !same(m, before)) {
    std::fprintf(stderr, "FAIL line %u: machine changed on error %s\n", line, name(e));
    ++failures;
  }
  return e;
}

inline Instruction mul(Op op, unsigned rn, unsigned rx, unsigned ry) {
  Instruction ins;
  ins.op = op; ins.rn = rn; ins.rx = rx; ins.ry = ry;
  return ins;
}
inline Instruction dm(Op op, unsigned rn, unsigned ireg, std::uint32_t imm) {
  Instruction ins;
  ins.op = op; ins.rn = rn; ins.ireg = ireg; ins.imm = imm;
  return ins;
}
inline Instruction jump(std::uint32_t target) {
  Instruction ins;
  ins.op = Op::jump; ins.imm = target; ins.delayed = true;
  return ins;
}

inline int finish(const char* test) {
  if (failures != 0) {
    std::fprintf(stderr, "%s: %d failure(s)\n", test, failures);
    return EXIT_FAILURE;
  }
  std::printf("%s: PASS\n", test);
  return EXIT_SUCCESS;
}

}  // namespace mt2
