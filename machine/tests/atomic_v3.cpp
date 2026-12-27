// machine.v3.atomic: every error path of execute() and step() leaves the whole
// Machine bit-identical (random machines, random and invalid instructions,
// stub words). A coverage guard requires every error class. argv: seed count.
#include "check_v3.hpp"
#include "stub3.hpp"

#include <random>
#include <string>

using namespace mt3;

namespace {
std::mt19937_64 rng;
std::uint32_t u32() { return static_cast<std::uint32_t>(rng()); }
unsigned pick(unsigned n) { return static_cast<unsigned>(rng() % n); }
unsigned idx(unsigned lim) { return pick(10) == 0 ? lim + pick(3) * 100u : pick(lim); }

Instruction random_instruction() {
  Instruction ins;
  ins.op = pick(15) == 0 ? static_cast<Op>(14 + pick(50)) : static_cast<Op>(pick(14));
  ins.cond = pick(3) == 0 ? (pick(10) == 0 ? static_cast<Cond>(7 + pick(5)) : static_cast<Cond>(pick(7)))
                          : Cond::always;
  ins.rn = idx(16); ins.rx = idx(16); ins.ry = idx(16); ins.ireg = idx(8);
  ins.imm = ins.op == Op::jump ? (pick(8) == 0 ? (1u << 24) + pick(9) : u32() & 0xffffffu)
                               : (pick(2) ? 0x5000u + pick(0x300) : pick(0x300));
  ins.delayed = ins.op == Op::jump ? pick(10) != 0 : pick(12) == 0;
  return ins;
}

Machine random_machine() {
  Machine m;
  for (auto& v : m.r) {
    switch (pick(4)) {
      case 0: v = 0x80000000u; break;
      case 1: v = (u32() & 0x80ffffffu) | 0x3f000000u; break;
      case 2: v = pick(2) ? 0x7f800000u : 0u; break;
      default: v = u32();
    }
  }
  for (auto& v : m.i) v = pick(4) == 0 ? u32() : pick(0x100);
  for (auto& v : m.l) v = pick(5) == 0 ? 1u + pick(9) : 0u;
  m.status = status_of(u32() & 0x7ffffu);
  m.pending_slots = pick(3);
  m.pending_target = u32() & 0xffffffu;
  m.pc = pick(12) == 0 ? 0xffffffu : 0x100u + pick(8);
  if (pick(25) == 0) m.pc = 0x01000000u;
  for (std::uint32_t a = 0x100u; a < 0x108u; ++a) {
    if (pick(6) == 0) continue;
    switch (pick(6)) {
      case 0: m.pm[a] = stub3::word_error(Error::bad_word); break;
      case 1: m.pm[a] = stub3::word_error(Error::unsupported); break;
      case 2: m.pm[a] = stub3::word_empty(); break;
      case 3: m.pm[a] = 0x0001000000000000ULL | u32(); break;
      default: m.pm[a] = stub3::word(random_instruction()); break;
    }
  }
  m.pm[0xffffffu] = stub3::word(mem(Op::load_imm, 0, 1));
  m.pm[0x01000000u] = stub3::word(mem(Op::load_imm, 0, 1));
  for (int k = 0; k < 40; ++k) m.dm[0x5000u + pick(0x400)] = u32();
  m.regions = {{0x5000u, 0x50ffu, true, true}, {0x5100u, 0x51ffu, true, false},
               {0x5200u, 0x52ffu, false, true}};
  if (pick(10) == 0) m.regions.clear();
  return m;
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 40000u;
  rng.seed(seed);
  std::uint64_t ex_seen[9] = {}, st_seen[9] = {};
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    if (n % 2000 == 0) stub3::table().clear();  // bound the stub table (words re-registered per machine)
    Machine m = random_machine();
    const Instruction ins = random_instruction();
    const Machine before = m;
    const Error e = lab::v3::execute(m, ins);
    ++ex_seen[static_cast<unsigned>(e)];
    if (e != Error::ok && !(m == before)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu execute op%u -> %s changed state\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n),
                   static_cast<unsigned>(ins.op), name(e));
      ++failures;
    }
    Machine s = random_machine();
    const Machine sb = s;
    const Error es = lab::v3::step(s);
    ++st_seen[static_cast<unsigned>(es)];
    if (es != Error::ok && !(s == sb)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu step -> %s changed state\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n), name(es));
      ++failures;
    }
  }
  const Error ex_classes[] = {Error::ok, Error::unsupported, Error::bad_register, Error::unsupported_number,
                              Error::bad_address, Error::unsupported_state, Error::bad_sequence};
  const Error st_classes[] = {Error::ok, Error::bad_word, Error::unsupported, Error::bad_register,
                              Error::unsupported_number, Error::bad_address, Error::unsupported_state,
                              Error::bad_sequence};
  for (Error c : ex_classes)
    if (ex_seen[static_cast<unsigned>(c)] == 0) { std::fprintf(stderr, "FAIL coverage execute %s\n", name(c)); ++failures; }
  for (Error c : st_classes)
    if (st_seen[static_cast<unsigned>(c)] == 0) { std::fprintf(stderr, "FAIL coverage step %s\n", name(c)); ++failures; }
  std::printf("execute:");
  for (unsigned k = 0; k < 9; ++k) std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(ex_seen[k]));
  std::printf("\nstep:");
  for (unsigned k = 0; k < 9; ++k) std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(st_seen[k]));
  std::printf("\n");
  return finish("machine.v3.atomic");
}
