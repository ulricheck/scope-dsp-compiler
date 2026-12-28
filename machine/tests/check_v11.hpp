// NDEBUG-independent helpers for the machine lane v0.11 tests.
#pragma once
#include "check_v10.hpp"  // first, so the MT_ macros below replace the mt10 ones in any include order
#include "lab/contract_v11.hpp"

#include <cstdint>
#include <cstdio>
#include <cstdlib>

namespace mt11 {

using lab::v11::Cond;
using lab::v11::Dag;
using lab::v11::Error;
using lab::v11::Instruction;
using lab::v11::Machine;
using lab::v11::Op;
using lab::v11::RunResult;
using lab::v11::Status;

inline int failures = 0;

inline const char* name(Error e) { return mt10::name(static_cast<mt10::Error>(static_cast<unsigned>(e))); }

#undef MT_CHECK
#undef MT_ERR
#define MT_CHECK(cond)                                                       \
  do {                                                                       \
    if (!(cond)) {                                                           \
      std::fprintf(stderr, "FAIL line %u: %s\n", unsigned{__LINE__}, #cond); \
      ++::mt11::failures;                                                    \
    }                                                                        \
  } while (0)

#define MT_ERR(got, want)                                                                    \
  do {                                                                                       \
    const ::mt11::Error g_ = (got), w_ = (want);                                             \
    if (g_ != w_) {                                                                          \
      std::fprintf(stderr, "FAIL line %u: got %s want %s\n", unsigned{__LINE__},             \
                   ::mt11::name(g_), ::mt11::name(w_));                                      \
      ++::mt11::failures;                                                                    \
    }                                                                                        \
  } while (0)

// ---- v0.10 <-> v0.11 (the v0.11 enum is the v0.10 enum plus two ops at the end) ----
inline constexpr unsigned n_v10 = 89;  // v0.10 op values 0..88
inline Op op11(lab::v10::Op o) {
  const unsigned k = static_cast<unsigned>(o);
  return static_cast<Op>(k >= n_v10 ? k + 2u : k);  // unknown stays unknown
}
inline lab::v10::Op op10(Op o) {
  const unsigned k = static_cast<unsigned>(o);
  return static_cast<lab::v10::Op>(k >= n_v10 ? (k >= n_v10 + 2u ? k - 2u : 0xffffu) : k);
}
inline bool is_float_conv(Op o) { return o == Op::float_i32 || o == Op::float_by_i32; }

inline Status from10(const lab::v10::Status& t) {
  Status s;
  s.az = t.az; s.av = t.av; s.an = t.an; s.ac = t.ac; s.as = t.as; s.ai = t.ai; s.af = t.af;
  s.mn = t.mn; s.mv = t.mv; s.mu = t.mu; s.mi = t.mi;
  s.aus = t.aus; s.avs = t.avs; s.aos = t.aos; s.ais = t.ais;
  s.mos = t.mos; s.mvs = t.mvs; s.mus = t.mus; s.mis = t.mis;
  s.sv = t.sv; s.sz = t.sz; s.ss = t.ss;
  return s;
}
inline lab::v10::Status to10(const Status& s) {
  lab::v10::Status t;
  t.az = s.az; t.av = s.av; t.an = s.an; t.ac = s.ac; t.as = s.as; t.ai = s.ai; t.af = s.af;
  t.mn = s.mn; t.mv = s.mv; t.mu = s.mu; t.mi = s.mi;
  t.aus = s.aus; t.avs = s.avs; t.aos = s.aos; t.ais = s.ais;
  t.mos = s.mos; t.mvs = s.mvs; t.mus = s.mus; t.mis = s.mis;
  t.sv = s.sv; t.sz = s.sz; t.ss = s.ss;
  return t;
}
// mode1 = given (default mode1_v10 = 0x00010000, the v0.10 word; D-034), x = 0.
inline Machine from10(const lab::v10::Machine& t, std::uint32_t mode1 = lab::v11::mode1_v10) {
  Machine m;
  m.r = t.r; m.i = t.i; m.l = t.l; m.m = t.m; m.b = t.b;
  m.mode1 = mode1;
  m.status = from10(t.status);
  m.pc = t.pc; m.pending_slots = t.pending_slots; m.pending_target = t.pending_target;
  m.pm = t.pm; m.dm = t.dm;
  for (const auto& g : t.regions) m.regions.push_back({g.first, g.last, g.readable, g.writable});
  m.pc_stack = t.pc_stack;
  for (const auto& l : t.loop_stack) m.loop_stack.push_back({l.end, l.remaining});
  return m;
}
// The v0.10 projection (drops x and mode1).
inline lab::v10::Machine to10(const Machine& m) {
  lab::v10::Machine t;
  t.r = m.r; t.i = m.i; t.l = m.l; t.m = m.m; t.b = m.b;
  t.status = to10(m.status);
  t.pc = m.pc; t.pending_slots = m.pending_slots; t.pending_target = m.pending_target;
  t.pm = m.pm; t.dm = m.dm;
  for (const auto& g : m.regions) t.regions.push_back({g.first, g.last, g.readable, g.writable});
  t.pc_stack = m.pc_stack;
  for (const auto& l : m.loop_stack) t.loop_stack.push_back({l.end, l.remaining});
  return t;
}
inline Instruction from10(const lab::v10::Instruction& j) {
  Instruction i;
  i.op = op11(j.op);
  i.cond = static_cast<Cond>(static_cast<unsigned>(j.cond));
  i.rn = j.rn; i.rx = j.rx; i.ry = j.ry; i.ireg = j.ireg; i.imm = j.imm; i.delayed = j.delayed;
  i.ra = j.ra; i.rs = j.rs; i.rxa = j.rxa; i.rya = j.rya;
  i.cop = op11(j.cop);
  i.else_compute = j.else_compute;
  i.count = j.count;
  i.mreg = j.mreg;
  i.dag = static_cast<Dag>(static_cast<unsigned>(j.dag));
  return i;
}
inline bool all_x_zero(const Machine& m) {
  for (unsigned k = 0; k < 16; ++k)
    if (m.x[k] != 0u) return false;
  return true;
}
// A FLOAT may run as ins.op or as the cop of a Type 9/11 op.
inline bool may_float(const Instruction& i) { return is_float_conv(i.op) || is_float_conv(i.cop); }

inline constexpr std::uint32_t rnd32_0 = 0x00000000u;     // RND32 = 0, nothing else
inline constexpr std::uint32_t rnd32_1 = lab::v11::mode1_v10;   // RND32 = 1, nothing else

inline Machine sentinel_machine(std::uint32_t mode1 = rnd32_0) {
  Machine m = from10(mt10::sentinel_machine(), mode1);
  for (unsigned k = 0; k < 16; ++k) m.x[k] = static_cast<std::uint8_t>(0x30u + k);  // sentinel extensions
  return m;
}

inline Error exec_atomic(Machine& m, const Instruction& ins, unsigned line) {
  const Machine before = m;
  const Error e = lab::v11::execute(m, ins);
  if (e != Error::ok && !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: machine changed on error %s\n", line, name(e));
    ++failures;
  }
  return e;
}

// Rn = OP Rx, Ry (three-register compute).
inline Instruction op3(Op op, unsigned rn, unsigned rx, unsigned ry, Cond c = Cond::always) {
  Instruction i;
  i.op = op; i.rn = rn; i.rx = rx; i.ry = ry; i.cond = c;
  return i;
}
inline Instruction nop() { Instruction i; i.op = Op::nop; return i; }

// The 40-bit register value as r:x.
inline std::uint64_t w40(const Machine& m, unsigned k) { return (std::uint64_t{m.r[k]} << 8) | m.x[k]; }
inline void set40(Machine& m, unsigned k, std::uint32_t r, std::uint8_t x) { m.r[k] = r; m.x[k] = x; }

inline int finish(const char* test) {
  if (failures != 0) {
    std::fprintf(stderr, "%s: %d failure(s)\n", test, failures);
    return EXIT_FAILURE;
  }
  std::printf("%s: PASS\n", test);
  return EXIT_SUCCESS;
}

}  // namespace mt11
