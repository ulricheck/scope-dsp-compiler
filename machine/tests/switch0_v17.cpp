// machine.v17.switch0: execute_v17.cpp built with the DECODE SWITCH at 0 (step() decodes with
// lab::v16::decode, here the TEST-ONLY stub16 / stub13 decoders, mapped to the v0.17 types).
//  - a v0.16 program of stub16 words (float add under both MODE1 values, IF SZ on a BTST, a counter loop)
//    steps exactly as written (literal values);
//  - a stub17 word (tag 0xE0, a v0.17-only form) is not decodable there: unsupported, Machine unchanged;
//  - execute() of the v0.17 forms does not depend on the switch.
#include "check_v17.hpp"
#include "stub16.hpp"
#include "stub17.hpp"

#if LAB_MACHINE_V17_DECODE
#error "machine.v17.switch0 must be built with LAB_MACHINE_V17_DECODE=0"
#endif

using namespace mt17;

namespace {
using I16 = lab::v16::Instruction;
using O16 = lab::v16::Op;

I16 i16(O16 op, unsigned rn = 0, unsigned rx = 0, unsigned ry = 0) {
  I16 i;
  i.op = op; i.rn = rn; i.rx = rx; i.ry = ry;
  return i;
}

void v16_program(std::uint32_t mode1) {
  Machine m = machine(mode1);
  I16 a = i16(O16::load_imm, 3); a.imm = 0x3f800000u;
  I16 b = i16(O16::load_imm, 4); b.imm = 0x33c00000u;
  I16 c = i16(O16::load_imm, 5); c.imm = 0x10u;  // bit 4
  I16 d = i16(O16::load_imm, 6); d.imm = 4u;
  I16 t = i16(O16::btst_r, 0, 5, 6);
  I16 j = i16(O16::jump); j.imm = 0x20u; j.cond = Cond::not_sz;  // bit set: sz = 0 -> taken
  I16 lp = i16(O16::do_lce); lp.imm = 1u; lp.count = 3u;
  I16 inc = i16(O16::add_i32, 7, 7, 8);
  const std::vector<I16> p = {a, b, c, d, i16(O16::add_f32, 11, 3, 4), t, j};
  for (std::size_t k = 0; k < p.size(); ++k) m.pm[static_cast<std::uint32_t>(k)] = stub16::word(p[k]);
  m.pm[0x20u] = stub16::word(lp);
  m.pm[0x21u] = stub16::word(inc);
  m.pm[0x22u] = stub16::word(i16(O16::nop));
  m.r[7] = 0u; m.r[8] = 2u;
  const RunResult r = lab::v17::run(m, 0x22u, 100u);
  MT17_ERR(r.error, Error::ok);
  MT17_CHECK(r.steps == 7u + 1u + 3u);
  if ((mode1 & rnd32) != 0u) MT17_CHECK(m.r[11] == 0x3f800001u && m.x[11] == 0u);
  else MT17_CHECK(m.r[11] == 0x3f800000u && m.x[11] == 0xc0u);
  MT17_CHECK(m.r[7] == 6u && !m.status.sz && !m.unknown.sz && !m.mode1_settling);
}

void v17_word() {
  Machine m = machine();
  m.pm[0] = stub17::word(bit_set());
  const Machine before = m;
  MT17_ERR(lab::v17::step(m), Error::unsupported);
  MT17_CHECK(m == before);
  MT17_ERR(EXEC17(m, bit_set()), Error::ok);
  MT17_CHECK(m.mode1 == (pulsar2 | rnd32) && m.mode1_settling);
}

}  // namespace

int main() {
  v16_program(pulsar2);
  v16_program(pulsar2 | rnd32);
  v17_word();
  return finish("machine.v17.switch0");
}
