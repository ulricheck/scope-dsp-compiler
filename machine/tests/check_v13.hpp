// NDEBUG-independent helpers for the machine lane v0.13 tests.
#pragma once
#include "lab/contract_v13.hpp"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#include "stub13.hpp"

namespace mt13 {

using lab::v13::Cond;
using lab::v13::Dag;
using lab::v13::Error;
using lab::v13::Instruction;
using lab::v13::Machine;
using lab::v13::Op;
using lab::v13::RunResult;
using lab::v13::Status;
using lab::v13::Loop;

inline int failures = 0;

inline const char* name(Error e) {
  static const char* const n[] = {"ok", "bad_word", "unsupported", "bad_register", "unsupported_number",
                                  "bad_address", "unsupported_state", "step_limit", "bad_sequence"};
  const unsigned k = static_cast<unsigned>(e);
  return k < 9u ? n[k] : "?";
}

#define MT13_CHECK(cond)                                                     \
  do {                                                                       \
    if (!(cond)) {                                                           \
      std::fprintf(stderr, "FAIL line %u: %s\n", unsigned{__LINE__}, #cond); \
      ++::mt13::failures;                                                    \
    }                                                                        \
  } while (0)

#define MT13_ERR(got, want)                                                                  \
  do {                                                                                       \
    const ::mt13::Error g_ = (got), w_ = (want);                                             \
    if (g_ != w_) {                                                                          \
      std::fprintf(stderr, "FAIL line %u: got %s want %s\n", unsigned{__LINE__},             \
                   ::mt13::name(g_), ::mt13::name(w_));                                      \
      ++::mt13::failures;                                                                    \
    }                                                                                        \
  } while (0)

// Status fields in DOMAIN_V12 §4 order.
inline constexpr bool Status::* fields[22] = {
    &Status::az,  &Status::av,  &Status::an,  &Status::ac,  &Status::as,  &Status::ai,  &Status::af,  &Status::mn,
    &Status::mv,  &Status::mu,  &Status::mi,  &Status::aus, &Status::avs, &Status::aos, &Status::ais, &Status::mos,
    &Status::mvs, &Status::mus, &Status::mis, &Status::sv,  &Status::sz,  &Status::ss};
inline constexpr const char* field_names[22] = {"az", "av", "an", "ac", "as", "ai", "af", "mn", "mv", "mu", "mi",
                                                "aus", "avs", "aos", "ais", "mos", "mvs", "mus", "mis", "sv", "sz", "ss"};

// "an,av" style list of the set fields (the §4 UNK text).
inline std::string list(const Status& s) {
  std::string o;
  for (unsigned k = 0; k < 22; ++k)
    if (s.*fields[k]) o += (o.empty() ? "" : ",") + std::string(field_names[k]);
  return o.empty() ? "-" : o;
}
inline bool none(const Status& s) { return s == Status{}; }
inline bool canonical(const Machine& m) {
  for (bool Status::* f : fields)
    if (m.unknown.*f && m.status.*f) return false;
  return true;
}

inline constexpr std::uint32_t rnd32_0 = 0x00000000u;           // RND32 = 0
inline constexpr std::uint32_t rnd32_1 = lab::v13::mode1_v10;   // RND32 = 1

// A machine with sentinel registers (R k = 0x1000 + k, x = 0), mode1 given.
inline Machine machine(std::uint32_t mode1 = rnd32_0) {
  Machine m;
  m.mode1 = mode1;
  for (unsigned k = 0; k < 16; ++k) m.r[k] = 0x1000u + k;
  return m;
}

inline Error exec_atomic(Machine& m, const Instruction& ins, unsigned line) {
  const Machine before = m;
  const Error e = lab::v13::execute(m, ins);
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
#define EXEC(m, ins) ::mt13::exec_atomic((m), (ins), unsigned{__LINE__})

inline Instruction op3(Op op, unsigned rn, unsigned rx, unsigned ry, Cond c = Cond::always) {
  Instruction i;
  i.op = op; i.rn = rn; i.rx = rx; i.ry = ry; i.cond = c;
  return i;
}
inline Instruction nop() { Instruction i; i.op = Op::nop; return i; }
// Multifunction with banks: rx in 0-3, ry 4-7, rxa 8-11, rya 12-15.
inline Instruction mf(Op op, unsigned rn, unsigned ra, unsigned rs, unsigned rx, unsigned ry, unsigned rxa,
                      unsigned rya) {
  Instruction i;
  i.op = op; i.rn = rn; i.ra = ra; i.rs = rs; i.rx = rx; i.ry = ry; i.rxa = rxa; i.rya = rya;
  return i;
}
inline std::uint64_t w40(const Machine& m, unsigned k) { return (std::uint64_t{m.r[k]} << 8) | m.x[k]; }

// ASTAT / STKY bit positions (UM ASTAT and STKY tables; the t3r3 rows store
// these words). Index into fields[].
struct Bit { unsigned field; unsigned bit; };
inline constexpr Bit astat_bits[14] = {{0, 0},  {1, 1},  {2, 2},  {3, 3},  {4, 4},  {5, 5},  {7, 6},
                                       {8, 7},  {9, 8},  {10, 9}, {6, 10}, {19, 11}, {20, 12}, {21, 13}};
inline constexpr Bit stky_bits[8] = {{11, 0}, {12, 1}, {13, 2}, {14, 5}, {15, 6}, {16, 7}, {17, 8}, {18, 9}};

// A program in PM at consecutive addresses from `at` (stub words).
inline void load(Machine& m, std::uint32_t at, const std::vector<Instruction>& prog) {
  for (std::size_t k = 0; k < prog.size(); ++k) m.pm[at + static_cast<std::uint32_t>(k)] = stub13::word(prog[k]);
}

inline int finish(const char* test) {
  if (failures != 0) {
    std::fprintf(stderr, "%s: %d failure(s)\n", test, failures);
    return EXIT_FAILURE;
  }
  std::printf("%s: PASS\n", test);
  return EXIT_SUCCESS;
}

}  // namespace mt13
