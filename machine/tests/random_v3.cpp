// machine.v3.random: seeded random single instructions (all 14 ops, all
// conditions, random status) on random machines, compared as whole machines
// with the test-only reference interpreter refmachine_v3.hpp. argv: seed count.
#include "refmachine_v3.hpp"

#include <random>
#include <string>

using namespace mt3;

namespace {
std::mt19937_64 rng;
std::uint32_t u32() { return static_cast<std::uint32_t>(rng()); }
unsigned pick(unsigned n) { return static_cast<unsigned>(rng() % n); }
std::uint32_t value() {
  switch (pick(8)) {
    case 0: return 0u;
    case 1: return 0x80000000u;
    case 2: return (u32() & 0x80ffffffu) | ((120u + pick(16)) << 23);  // floats near 1
    case 3: return (u32() & 0x80f00000u) | ((120u + pick(16)) << 23);  // short significands
    case 4: return u32() & 0xffff0000u;
    case 5: return 0x3f800000u;
    default: return u32();
  }
}
}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const std::uint64_t count = argc > 2 ? std::stoull(argv[2]) : 200000u;
  rng.seed(seed);
  std::uint64_t outcome[9] = {};
  std::uint64_t skipped = 0;
  for (std::uint64_t n = 0; n < count && failures < 10; ++n) {
    Machine m = sentinel_machine();
    for (auto& r : m.r) r = value();
    for (auto& i : m.i) i = 0x5000u + pick(0x40);
    m.status = status_of(u32() & 0x7ffffu);
    for (int k = 0; k < 16; ++k) m.dm[0x5000u + pick(0x140)] = value();
    m.pending_slots = pick(4) == 0 ? 1u + pick(2) : 0u;
    Instruction ins;
    ins.op = static_cast<Op>(pick(14));
    const bool compute = static_cast<unsigned>(ins.op) <= static_cast<unsigned>(Op::add_i32);
    ins.cond = compute ? static_cast<Cond>(pick(7)) : Cond::always;
    ins.rn = pick(16); ins.rx = pick(16); ins.ry = pick(16); ins.ireg = pick(8);
    ins.imm = ins.op == Op::jump ? u32() & 0xffffffu
            : ins.op == Op::load_imm ? value()
            : 0x5000u + pick(0x140);
    if (ins.op == Op::dm_load || ins.op == Op::dm_store) ins.imm = pick(0x140) - 0x20u;  // mod 2^32 wrap too
    ins.delayed = ins.op == Op::jump;
    Machine want = m;
    const Error we = ref3::exec(want, ins);
    Machine got = m;
    const Error ge = lab::v3::execute(got, ins);
    ++outcome[static_cast<unsigned>(ge)];
    if (ge == Error::ok && got == m && ins.op != Op::nop) ++skipped;
    if (ge != we || !(got == want)) {
      std::fprintf(stderr, "FAIL seed %llu case %llu op%u cond%u rn%u rx%u ry%u i%u imm=%08x "
                   "status=%05x: got %s want %s\n", static_cast<unsigned long long>(seed),
                   static_cast<unsigned long long>(n), static_cast<unsigned>(ins.op),
                   static_cast<unsigned>(ins.cond), ins.rn, ins.rx, ins.ry, ins.ireg, ins.imm,
                   mask(m.status), name(ge), name(we));
      ++failures;
    }
  }
  std::printf("outcomes:");
  for (unsigned k = 0; k < 9; ++k)
    std::printf(" %s=%llu", name(static_cast<Error>(k)), static_cast<unsigned long long>(outcome[k]));
  std::printf(" (no-change ok=%llu)\n", static_cast<unsigned long long>(skipped));
  if (count >= 100000u && (outcome[0] < count / 4 || outcome[4] < 1000 || outcome[5] < 1000 ||
                           outcome[6] < 1000 || outcome[8] < 100 || skipped < 1000)) {
    std::fprintf(stderr, "FAIL coverage\n");
    ++failures;
  }
  return finish("machine.v3.random");
}
