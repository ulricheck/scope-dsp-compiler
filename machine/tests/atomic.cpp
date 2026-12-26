// machine.v2.atomic: every error path of execute() and step() leaves the whole
// Machine bit-identical; ok paths change only what the op may change.
// Seeded (argv: seed count); a coverage guard requires every error class.
#include "check_v2.hpp"
#include "stub_words.hpp"

#include <array>
#include <random>
#include <string>

using namespace mt2;

namespace {

std::mt19937_64 rng;
std::uint32_t u32() { return static_cast<std::uint32_t>(rng()); }
unsigned pick(unsigned n) { return static_cast<unsigned>(rng() % n); }

std::uint32_t fixed_operand() {
  switch (pick(5)) {
    case 0: return 0x80000000u;
    case 1: return pick(4);
    case 2: return 0xffffffffu - pick(4);
    case 3: return u32() & 0xffff0000u;
    default: return u32();
  }
}

unsigned index_r() { return pick(8) == 0 ? 16u + pick(3) * 1000u : pick(16); }
unsigned index_i() { return pick(8) == 0 ? 8u + pick(3) : pick(8); }

Instruction random_instruction() {
  Instruction ins;
  const unsigned k = pick(12);
  ins.op = k < 10 ? static_cast<Op>(k % 5) : static_cast<Op>(5 + pick(100));
  ins.rn = index_r();
  ins.rx = index_r();
  ins.ry = index_r();
  ins.ireg = index_i();
  ins.imm = ins.op == Op::jump ? (pick(8) == 0 ? (1u << 24) + pick(5) : u32() & 0xffffffu)
                               : 0x5000u + pick(0x300);
  ins.delayed = ins.op == Op::jump ? pick(8) != 0 : pick(8) == 0;
  return ins;
}

Machine random_machine() {
  Machine m;
  for (auto& v : m.r) v = pick(3) == 0 ? (u32() & 0x7f800000u) | 0x3f000000u : fixed_operand();
  for (auto& v : m.i) v = pick(4) == 0 ? u32() : pick(0x200);
  for (auto& v : m.l) v = pick(6) == 0 ? 1u + pick(10) : 0u;
  m.status = {pick(2) == 1, pick(2) == 1, pick(2) == 1, pick(2) == 1,
              pick(2) == 1, pick(2) == 1, pick(2) == 1, pick(2) == 1};
  m.pending_slots = pick(3);
  m.pending_target = u32() & 0xffffffu;
  m.pc = pick(10) == 0 ? 0xffffffu : 0x100u + pick(8);
  if (pick(20) == 0) m.pc = 0x01000000u;
  for (std::uint32_t a = 0x100u; a < 0x108u; ++a)
    if (pick(6) != 0) {
      const Instruction ins = random_instruction();
      switch (pick(10)) {
        case 0: m.pm[a] = stub::ssfr(ins.rn & 15u, ins.rx & 15u, ins.ry & 15u); break;
        case 1: m.pm[a] = stub::f32(ins.rn & 15u, ins.rx & 15u, ins.ry & 15u); break;
        case 2: m.pm[a] = stub::load(ins.rn & 15u, ins.ireg & 7u, ins.imm); break;
        case 3: m.pm[a] = stub::store(ins.rn & 15u, ins.ireg & 7u, ins.imm); break;
        case 4: m.pm[a] = stub::jump(ins.imm & 0xffffffu); break;
        case 5: m.pm[a] = stub::err_unsupported(); break;
        case 6: m.pm[a] = stub::ok_empty(); break;
        case 7: m.pm[a] = 0x0001000000000000ULL | u32(); break;
        case 8: m.pm[a] = stub::bad_index(); break;
        default: m.pm[a] = u32(); break;
      }
    }
  m.pm[0xffffffu] = stub::load(0, 0, 0x5000);
  m.pm[0x01000000u] = stub::load(0, 0, 0x5000);
  for (int k = 0; k < 40; ++k) m.dm[0x5000u + pick(0x400)] = u32();
  m.regions = {{0x5000u, 0x50ffu, true, true}, {0x5100u, 0x51ffu, true, false},
               {0x5200u, 0x52ffu, false, true}};
  if (pick(10) == 0) m.regions.clear();
  return m;
}

// On ok: everything except the fields the op may write must be identical.
bool ok_footprint(const Machine& b, const Machine& a, const Instruction& ins) {
  Machine x = a;
  switch (ins.op) {
    case Op::mul_f32: case Op::mul_ssfr:
      x.r[ins.rn] = b.r[ins.rn];
      x.status.mn = b.status.mn; x.status.mv = b.status.mv;
      x.status.mu = b.status.mu; x.status.mi = b.status.mi;
      if (a.status.mv || a.status.mu || a.status.mi) return false;
      break;
    case Op::dm_load: x.r[ins.rn] = b.r[ins.rn]; break;
    case Op::dm_store: {
      const std::uint32_t addr = b.i[ins.ireg] + ins.imm;
      if (b.dm.count(addr)) x.dm[addr] = b.dm.at(addr); else x.dm.erase(addr);
      break;
    }
    case Op::jump:
      if (a.pending_slots != 2 || a.pending_target != ins.imm) return false;
      x.pending_slots = b.pending_slots; x.pending_target = b.pending_target;
      break;
  }
  return same(x, b);
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 100000u;
  rng.seed(seed);
  std::array<std::uint64_t, 9> ex_seen{}, st_seen{};
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = random_machine();
    const Instruction ins = random_instruction();
    const Machine before = m;
    const Error e = lab::v2::execute(m, ins);
    ++ex_seen[static_cast<unsigned>(e)];
    if (e != Error::ok ? !same(m, before) : !ok_footprint(before, m, ins)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu execute op=%u rn=%u rx=%u ry=%u i=%u imm=%08x "
                   "db=%d -> %s\n", static_cast<unsigned long long>(seed),
                   static_cast<unsigned long long>(n), static_cast<unsigned>(ins.op), ins.rn,
                   ins.rx, ins.ry, ins.ireg, ins.imm, ins.delayed, name(e));
      ++failures;
    }
    Machine s = random_machine();
    const Machine sb = s;
    const Error es = lab::v2::step(s);
    ++st_seen[static_cast<unsigned>(es)];
    if (es != Error::ok && !same(s, sb)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu step -> %s changed state\n",
                   static_cast<unsigned long long>(seed), static_cast<unsigned long long>(n),
                   name(es));
      ++failures;
    }
  }
  // Coverage guard: every class execute can return, and every class step can.
  const Error ex_classes[] = {Error::ok, Error::unsupported, Error::bad_register,
                              Error::unsupported_number, Error::bad_address,
                              Error::unsupported_state, Error::bad_sequence};
  const Error st_classes[] = {Error::ok, Error::bad_word, Error::unsupported,
                              Error::bad_register, Error::unsupported_number,
                              Error::bad_address, Error::unsupported_state, Error::bad_sequence};
  for (Error c : ex_classes)
    if (ex_seen[static_cast<unsigned>(c)] == 0) {
      std::fprintf(stderr, "FAIL coverage: execute never returned %s\n", name(c));
      ++failures;
    }
  for (Error c : st_classes)
    if (st_seen[static_cast<unsigned>(c)] == 0) {
      std::fprintf(stderr, "FAIL coverage: step never returned %s\n", name(c));
      ++failures;
    }
  std::printf("execute:");
  for (unsigned k = 0; k < 9; ++k) std::printf(" %s=%llu", name(static_cast<Error>(k)),
                                               static_cast<unsigned long long>(ex_seen[k]));
  std::printf("\nstep:");
  for (unsigned k = 0; k < 9; ++k) std::printf(" %s=%llu", name(static_cast<Error>(k)),
                                               static_cast<unsigned long long>(st_seen[k]));
  std::printf("\n");
  return finish("machine.v2.atomic");
}
