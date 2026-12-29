// TEST-ONLY neutral snapshot of a v0.11 Machine / Instruction (machine.v12.v11vec.*).
//
// tests/v11ref_v12.cpp compiles machine/execute_v11.cpp a second time with the
// namespace renamed (lab::v11 -> lab::v11ref), so a test binary can run the
// frozen v0.11 implementation next to tests/v11vec_adapter_v12.cpp, which
// defines lab::v11::execute / step / run on top of lab::v12. The two
// translation units see different (layout-identical) types, so they talk only
// through these plain structs; the converters are templates instantiated in
// each unit with its own types. This header includes no lab contract header.
#pragma once
#include <array>
#include <cstdint>
#include <map>
#include <vector>

namespace snap12 {

struct Status { std::array<bool, 22> f{}; };
struct Region { std::uint32_t first = 0, last = 0; bool readable = false, writable = false; };
struct Loop { std::uint32_t end = 0, remaining = 0; };
struct Machine {
  std::array<std::uint32_t, 16> r{};
  std::array<std::uint8_t, 16> x{};
  std::uint32_t mode1 = 0;
  std::array<std::uint32_t, 8> i{}, l{}, m{}, b{};
  Status status;
  std::uint32_t pc = 0;
  unsigned pending_slots = 0;
  std::uint32_t pending_target = 0;
  std::map<std::uint32_t, std::uint64_t> pm;
  std::map<std::uint32_t, std::uint32_t> dm;
  std::vector<Region> regions;
  std::vector<std::uint32_t> pc_stack;
  std::vector<Loop> loop_stack;
};
struct Instruction {
  unsigned op = 0, cond = 0, rn = 0, rx = 0, ry = 0, ireg = 0;
  std::uint32_t imm = 0;
  bool delayed = false;
  unsigned ra = 0, rs = 0, rxa = 0, rya = 0, cop = 0;
  bool else_compute = false;
  std::uint32_t count = 0;
  unsigned mreg = 0, dag = 0;
};
struct Decoded { unsigned error = 0; bool has = false; Instruction ins; };
struct Run { unsigned error = 0; std::uint64_t steps = 0; std::uint32_t pc = 0; };

#define SNAP12_STATUS_FIELDS(X) \
  X(0, az) X(1, av) X(2, an) X(3, ac) X(4, as) X(5, ai) X(6, af) X(7, mn) X(8, mv) X(9, mu) X(10, mi) \
  X(11, aus) X(12, avs) X(13, aos) X(14, ais) X(15, mos) X(16, mvs) X(17, mus) X(18, mis) X(19, sv) \
  X(20, sz) X(21, ss)

template <class S> Status from(const S& s) {
  Status t;
#define SNAP12_F(k, n) t.f[k] = s.n;
  SNAP12_STATUS_FIELDS(SNAP12_F)
#undef SNAP12_F
  return t;
}
template <class S> S to_status(const Status& t) {
  S s;
#define SNAP12_F(k, n) s.n = t.f[k];
  SNAP12_STATUS_FIELDS(SNAP12_F)
#undef SNAP12_F
  return s;
}

template <class M> Machine from_machine(const M& a) {
  Machine t;
  t.r = a.r; t.x = a.x; t.mode1 = a.mode1; t.i = a.i; t.l = a.l; t.m = a.m; t.b = a.b;
  t.status = from(a.status);
  t.pc = a.pc; t.pending_slots = a.pending_slots; t.pending_target = a.pending_target;
  t.pm = a.pm; t.dm = a.dm;
  for (const auto& g : a.regions) t.regions.push_back({g.first, g.last, g.readable, g.writable});
  t.pc_stack = a.pc_stack;
  for (const auto& l : a.loop_stack) t.loop_stack.push_back({l.end, l.remaining});
  return t;
}
template <class M> M to_machine(const Machine& t) {
  M a;
  a.r = t.r; a.x = t.x; a.mode1 = t.mode1; a.i = t.i; a.l = t.l; a.m = t.m; a.b = t.b;
  a.status = to_status<decltype(a.status)>(t.status);
  a.pc = t.pc; a.pending_slots = t.pending_slots; a.pending_target = t.pending_target;
  a.pm = t.pm; a.dm = t.dm;
  a.regions.clear();
  for (const auto& g : t.regions) a.regions.push_back({g.first, g.last, g.readable, g.writable});
  a.pc_stack = t.pc_stack;
  a.loop_stack.clear();
  for (const auto& l : t.loop_stack) {
    typename decltype(a.loop_stack)::value_type v;
    v.end = l.end; v.remaining = l.remaining;
    a.loop_stack.push_back(v);
  }
  return a;
}
template <class I> Instruction from_ins(const I& j) {
  Instruction t;
  t.op = static_cast<unsigned>(j.op); t.cond = static_cast<unsigned>(j.cond);
  t.rn = j.rn; t.rx = j.rx; t.ry = j.ry; t.ireg = j.ireg; t.imm = j.imm; t.delayed = j.delayed;
  t.ra = j.ra; t.rs = j.rs; t.rxa = j.rxa; t.rya = j.rya; t.cop = static_cast<unsigned>(j.cop);
  t.else_compute = j.else_compute; t.count = j.count; t.mreg = j.mreg; t.dag = static_cast<unsigned>(j.dag);
  return t;
}
template <class I> I to_ins(const Instruction& t) {
  I j;
  j.op = static_cast<decltype(j.op)>(t.op); j.cond = static_cast<decltype(j.cond)>(t.cond);
  j.rn = t.rn; j.rx = t.rx; j.ry = t.ry; j.ireg = t.ireg; j.imm = t.imm; j.delayed = t.delayed;
  j.ra = t.ra; j.rs = t.rs; j.rxa = t.rxa; j.rya = t.rya; j.cop = static_cast<decltype(j.cop)>(t.cop);
  j.else_compute = t.else_compute; j.count = t.count; j.mreg = t.mreg; j.dag = static_cast<decltype(j.dag)>(t.dag);
  return j;
}

// Defined in tests/v11ref_v12.cpp: the frozen lab::v11 implementation (renamed).
unsigned ref_execute(Machine& m, const Instruction& ins);
unsigned ref_step(Machine& m);
Run ref_run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps);
// Defined in tests/v11vec_adapter_v12.cpp: the binary's lab::v11::decode.
Decoded ref_decode(std::uint64_t word);

}  // namespace snap12
