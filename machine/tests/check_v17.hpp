// NDEBUG-independent helpers for the machine lane v0.17 tests.
#pragma once
#include "lab/contract_v16.hpp"
#include "lab/contract_v17.hpp"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>

namespace mt17 {

using lab::v17::Cond;
using lab::v17::Dag;
using lab::v17::Error;
using lab::v17::Instruction;
using lab::v17::Loop;
using lab::v17::Machine;
using lab::v17::Op;
using lab::v17::RunResult;
using lab::v17::Status;

inline constexpr std::uint32_t rnd32 = 0x00010000u;          // MODE1 bit 16 (DOMAIN_V11 §2)
inline constexpr std::uint32_t pulsar2 = 0x000014FCu;        // the card's MODE1 (T2b, OBS)
inline constexpr std::uint32_t required_zero = 0x0000A003u;  // BR8, BR0, ALUSAT, TRUNC (DOMAIN_V11 §2)
static_assert(rnd32 == lab::v17::mode1_rnd32 && pulsar2 == lab::v17::mode1_pulsar2 &&
              required_zero == lab::v17::mode1_required_zero);

inline int failures = 0;

inline const char* name(Error e) {
  static const char* const n[] = {"ok", "bad_word", "unsupported", "bad_register", "unsupported_number",
                                  "bad_address", "unsupported_state", "step_limit", "bad_sequence"};
  const unsigned k = static_cast<unsigned>(e);
  return k < 9u ? n[k] : "?";
}

#define MT17_CHECK(cond)                                                     \
  do {                                                                       \
    if (!(cond)) {                                                           \
      std::fprintf(stderr, "FAIL line %u: %s\n", unsigned{__LINE__}, #cond); \
      ++::mt17::failures;                                                    \
    }                                                                        \
  } while (0)

#define MT17_ERR(got, want)                                                                  \
  do {                                                                                       \
    const ::mt17::Error g_ = (got), w_ = (want);                                             \
    if (g_ != w_) {                                                                          \
      std::fprintf(stderr, "FAIL line %u: got %s want %s\n", unsigned{__LINE__},             \
                   ::mt17::name(g_), ::mt17::name(w_));                                      \
      ++::mt17::failures;                                                                    \
    }                                                                                        \
  } while (0)

// A machine with sentinel registers (R k = 0x1000 + k, x = 0), MODE1 as the card, and one
// readable / writable DM region 0x2000..0x20ff.
inline Machine machine(std::uint32_t mode1 = pulsar2) {
  Machine m;
  m.mode1 = mode1;
  for (unsigned k = 0; k < 16; ++k) m.r[k] = 0x1000u + k;
  m.regions.push_back({0x2000u, 0x20ffu, true, true});
  return m;
}

// execute() with the v0.2 atomicity check (any error: Machine bit-identical).
inline Error exec_atomic(Machine& m, const Instruction& ins, unsigned line) {
  const Machine before = m;
  const Error e = lab::v17::execute(m, ins);
  if (e != Error::ok && !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: machine changed on error %s\n", line, name(e));
    ++failures;
  }
  return e;
}
#define EXEC17(m, ins) ::mt17::exec_atomic((m), (ins), unsigned{__LINE__})

inline Error step_atomic(Machine& m, unsigned line) {
  const Machine before = m;
  const Error e = lab::v17::step(m);
  if (e != Error::ok && !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: machine changed on step error %s\n", line, name(e));
    ++failures;
  }
  return e;
}
#define STEP17(m) ::mt17::step_atomic((m), unsigned{__LINE__})

inline Instruction op3(Op op, unsigned rn, unsigned rx, unsigned ry, Cond c = Cond::always) {
  Instruction i;
  i.op = op; i.rn = rn; i.rx = rx; i.ry = ry; i.cond = c;
  return i;
}
inline Instruction nop() { Instruction i; i.op = Op::nop; return i; }
inline Instruction bit_set(std::uint32_t mask = rnd32) { Instruction i; i.op = Op::bit_set_mode1; i.imm = mask; return i; }
inline Instruction bit_clr(std::uint32_t mask = rnd32) { Instruction i; i.op = Op::bit_clr_mode1; i.imm = mask; return i; }
inline Instruction mode1_load(std::uint32_t a) { Instruction i; i.op = Op::mode1_load_abs; i.imm = a; return i; }
inline Instruction mode1_save(std::uint32_t a) { Instruction i; i.op = Op::mode1_store_abs; i.imm = a; return i; }

// lab::v16 <-> lab::v17 (lab::v17::Op extends lab::v16::Op in the same order; Cond and Loop are shared).
inline Instruction from16(const lab::v16::Instruction& a) {
  Instruction b;
  b.op = static_cast<Op>(static_cast<int>(a.op)); b.cond = a.cond; b.rn = a.rn; b.rx = a.rx; b.ry = a.ry;
  b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed; b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa; b.rya = a.rya;
  b.cop = static_cast<Op>(static_cast<int>(a.cop)); b.else_compute = a.else_compute; b.count = a.count;
  b.mreg = a.mreg; b.dag = a.dag;
  return b;
}
inline Machine from16(const lab::v16::Machine& a) {
  Machine b;
  b.r = a.r; b.x = a.x; b.mode1 = a.mode1; b.mode1_settling = false; b.i = a.i; b.l = a.l; b.m = a.m; b.b = a.b;
  b.status = a.status; b.unknown = a.unknown;
  b.pc = a.pc; b.pending_slots = a.pending_slots; b.pending_target = a.pending_target;
  b.pm = a.pm; b.dm = a.dm; b.regions = a.regions; b.pc_stack = a.pc_stack; b.loop_stack = a.loop_stack;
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

}  // namespace mt17
