// NDEBUG-independent helpers for the machine lane v0.16 tests.
#pragma once
#include "lab/contract_v13.hpp"
#include "lab/contract_v16.hpp"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace mt16 {

using lab::v16::Cond;
using lab::v16::Dag;
using lab::v16::Error;
using lab::v16::Instruction;
using lab::v16::Loop;
using lab::v16::Machine;
using lab::v16::Op;
using lab::v16::RunResult;
using lab::v16::Status;

inline int failures = 0;

inline const char* name(Error e) {
  static const char* const n[] = {"ok", "bad_word", "unsupported", "bad_register", "unsupported_number",
                                  "bad_address", "unsupported_state", "step_limit", "bad_sequence"};
  const unsigned k = static_cast<unsigned>(e);
  return k < 9u ? n[k] : "?";
}

#define MT16_CHECK(cond)                                                     \
  do {                                                                       \
    if (!(cond)) {                                                           \
      std::fprintf(stderr, "FAIL line %u: %s\n", unsigned{__LINE__}, #cond); \
      ++::mt16::failures;                                                    \
    }                                                                        \
  } while (0)

#define MT16_ERR(got, want)                                                                  \
  do {                                                                                       \
    const ::mt16::Error g_ = (got), w_ = (want);                                             \
    if (g_ != w_) {                                                                          \
      std::fprintf(stderr, "FAIL line %u: got %s want %s\n", unsigned{__LINE__},             \
                   ::mt16::name(g_), ::mt16::name(w_));                                      \
      ++::mt16::failures;                                                                    \
    }                                                                                        \
  } while (0)

// Status fields in DOMAIN_V12 §4 order.
inline constexpr bool Status::* fields[22] = {
    &Status::az,  &Status::av,  &Status::an,  &Status::ac,  &Status::as,  &Status::ai,  &Status::af,  &Status::mn,
    &Status::mv,  &Status::mu,  &Status::mi,  &Status::aus, &Status::avs, &Status::aos, &Status::ais, &Status::mos,
    &Status::mvs, &Status::mus, &Status::mis, &Status::sv,  &Status::sz,  &Status::ss};

inline bool canonical(const Machine& m) {
  for (bool Status::* f : fields)
    if (m.unknown.*f && m.status.*f) return false;
  return true;
}

inline constexpr std::uint32_t rnd32_0 = 0x00000000u;
inline constexpr std::uint32_t mode1_pulsar2 = 0x000014FCu;  // the card's MODE1 (DOMAIN_V16 §1 "Mode")

// A machine with sentinel registers (R k = 0x1000 + k, x = 0).
inline Machine machine(std::uint32_t mode1 = rnd32_0) {
  Machine m;
  m.mode1 = mode1;
  for (unsigned k = 0; k < 16; ++k) m.r[k] = 0x1000u + k;
  return m;
}

inline Error exec_atomic(Machine& m, const Instruction& ins, unsigned line) {
  const Machine before = m;
  const Error e = lab::v16::execute(m, ins);
  if (e != Error::ok && !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: machine changed on error %s\n", line, name(e));
    ++failures;
  }
  if (e == Error::ok && !canonical(m)) {
    std::fprintf(stderr, "FAIL line %u: result not canonical\n", line);
    ++failures;
  }
  return e;
}
#define EXEC16(m, ins) ::mt16::exec_atomic((m), (ins), unsigned{__LINE__})

inline Instruction op3(Op op, unsigned rn, unsigned rx, unsigned ry, Cond c = Cond::always) {
  Instruction i;
  i.op = op; i.rn = rn; i.rx = rx; i.ry = ry; i.cond = c;
  return i;
}

// v0.13 -> v0.16 (same fields; Cond always..gt in the same order).
// A value outside the v0.13 set (generators make them to test `unsupported`) stays outside the v0.16
// set (never sz / not_sz), as execute_v16.cpp's adapter maps it.
inline Cond from13(lab::v13::Cond c) {
  const int v = static_cast<int>(c);
  return static_cast<Cond>(v >= 0 && v <= 6 ? v : 100 + v);
}
inline Instruction from13(const lab::v13::Instruction& a) {
  Instruction b;
  b.op = a.op; b.cond = from13(a.cond); b.rn = a.rn; b.rx = a.rx; b.ry = a.ry; b.ireg = a.ireg; b.imm = a.imm;
  b.delayed = a.delayed; b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa; b.rya = a.rya; b.cop = a.cop;
  b.else_compute = a.else_compute; b.count = a.count; b.mreg = a.mreg; b.dag = a.dag;
  return b;
}
inline Machine from13(const lab::v13::Machine& a) {
  Machine b;
  b.r = a.r; b.x = a.x; b.mode1 = a.mode1; b.i = a.i; b.l = a.l; b.m = a.m; b.b = a.b;
  b.status = a.status; b.unknown = a.unknown;
  b.pc = a.pc; b.pending_slots = a.pending_slots; b.pending_target = a.pending_target;
  b.pm = a.pm; b.dm = a.dm; b.regions = a.regions; b.pc_stack = a.pc_stack;
  for (const lab::v13::Loop& l : a.loop_stack) b.loop_stack.push_back({l.end, l.remaining, from13(l.term), l.ending});
  return b;
}

inline int finish(const char* test) {
  if (failures != 0) {
    std::fprintf(stderr, "%s: %d failure(s)\n", test, failures);
    return EXIT_FAILURE;
  }
  std::printf("%s: PASS\n", test);
  return EXIT_SUCCESS;
}

}  // namespace mt16
