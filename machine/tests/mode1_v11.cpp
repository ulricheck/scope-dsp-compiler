// machine.v11.mode1: DOMAIN_V11 §2 and §4.
//  - each required-0 bit (BR8 = 0, BR0 = 1, ALUSAT = 13, TRUNC = 15; mask
//    0x0000A003) gives unsupported_state from execute() and step() before
//    anything else (even an unknown op, a bad register, a bad pc, a pending
//    branch), with the Machine bit-identical;
//  - every other bit is carried: alone or together they change nothing
//    (only RND32 = bit 16 is interpreted), and no instruction writes mode1;
//  - mode1_store_abs / mode1_store write the 32-bit mode1 to DM with the
//    dm_store_abs / dm_store (Type 15) address and error rules.
#include "check_v11.hpp"
#include "stub11.hpp"

using namespace mt11;

namespace {

#define EXEC(m, ins) exec_atomic((m), (ins), __LINE__)

Instruction m1abs(std::uint32_t a) {
  Instruction i;
  i.op = Op::mode1_store_abs; i.imm = a;
  return i;
}
Instruction m1(unsigned ireg, std::uint32_t data) {
  Instruction i;
  i.op = Op::mode1_store; i.ireg = ireg; i.imm = data;
  return i;
}

void required_zero() {
  const unsigned bits[4] = {0u, 1u, 13u, 15u};
  std::uint32_t seen = 0;
  for (unsigned b : bits) {
    seen |= 1u << b;
    for (std::uint32_t base : {rnd32_0, rnd32_1, 0xffff5ffcu}) {
      const std::uint32_t mode1 = base | (1u << b);
      Machine m = sentinel_machine(mode1);
      // Valid ops of every class.
      Instruction bad_op; bad_op.op = static_cast<Op>(200);
      Instruction bad_reg = op3(Op::add_i32, 99, 0, 1);
      Instruction cases[] = {nop(), op3(Op::mul_f32, 1, 2, 3), op3(Op::add_i32, 1, 2, 3), m1abs(0x5000u),
                             m1(0, 1), bad_op, bad_reg};
      for (const Instruction& i : cases) {
        const Machine before = m;
        MT_ERR(EXEC(m, i), Error::unsupported_state);
        MT_CHECK(m == before);
      }
      // step: before the pc bound, the PM lookup, the decoder and a pending branch.
      Machine s = m;
      s.pm[s.pc] = stub11::word(nop());
      Machine before = s;
      MT_ERR(lab::v11::step(s), Error::unsupported_state);
      MT_CHECK(s == before);
      s.pc = 0x01000000u;  // out of range: bad_address otherwise
      before = s;
      MT_ERR(lab::v11::step(s), Error::unsupported_state);
      MT_CHECK(s == before);
      s.pc = 0x200;  // no PM word
      s.pending_slots = 1; s.pending_target = 0x300;
      before = s;
      MT_ERR(lab::v11::step(s), Error::unsupported_state);
      MT_CHECK(s == before);
      s.pm[0x200] = stub11::word_error(Error::bad_word);
      MT_ERR(lab::v11::step(s), Error::unsupported_state);
      // run reports the step error with 0 steps (stop_pc elsewhere).
      const RunResult r = lab::v11::run(s, 0x400, 10);
      MT_ERR(r.error, Error::unsupported_state);
      MT_CHECK(r.steps == 0u && r.pc == 0x200u);
    }
  }
  MT_CHECK(seen == lab::v11::mode1_required_zero);
}

void carried_bits() {
  // Each of the 28 allowed bits alone (plus RND32 = 1 when it is not bit 16),
  // then all of them: a nop, an add_i32 and a float mul behave as without it
  // (the mul result depends only on bit 16), and mode1 is unchanged.
  for (unsigned b = 0; b < 32; ++b) {
    if (((lab::v11::mode1_required_zero >> b) & 1u) != 0u) continue;
    for (int all = 0; all < 2; ++all) {
      std::uint32_t mode1 = all ? (0xffffffffu & ~lab::v11::mode1_required_zero) : (1u << b);
      if (b != 16u) mode1 |= lab::v11::mode1_rnd32;  // keep RND32 = 1 except when testing bit 16 alone
      if (all && b == 16u) mode1 &= ~lab::v11::mode1_rnd32;  // RND32 = 0 with every carried bit
      const bool r0 = (mode1 & lab::v11::mode1_rnd32) == 0u;
      Machine m = sentinel_machine(mode1);
      MT_ERR(EXEC(m, nop()), Error::ok);
      set40(m, 1, 0x3fc00000u, 0); set40(m, 2, 0x3f800001u, 0);
      MT_ERR(EXEC(m, op3(Op::mul_f32, 3, 1, 2)), Error::ok);
      MT_CHECK(m.r[3] == (r0 ? 0x3fc00001u : 0x3fc00002u) && m.x[3] == (r0 ? 0x80u : 0u));
      MT_ERR(EXEC(m, op3(Op::add_i32, 4, 1, 2)), Error::ok);
      MT_CHECK(m.r[4] == 0x3fc00000u + 0x3f800001u && m.x[4] == 0u);
      MT_CHECK(m.mode1 == mode1);
      // mode1_store writes the carried bits unchanged.
      MT_ERR(EXEC(m, m1abs(0x5005u)), Error::ok);
      MT_CHECK(m.dm.at(0x5005u) == mode1);
      MT_CHECK(m.mode1 == mode1);
    }
  }
}

void stores() {
  const std::uint32_t mode1 = 0x7ffe5ffcu;  // RND32 = 1 and carried bits almost everywhere
  Machine m = sentinel_machine(mode1);
  const Status st0 = m.status;
  // DM(addr32) = MODE1
  MT_ERR(EXEC(m, m1abs(0x5001u)), Error::ok);
  MT_CHECK(m.dm.at(0x5001u) == mode1);
  MT_CHECK(m.status == st0);
  // DM(data32, Ia) = MODE1: premodify, address = I + data mod 2^32, I not updated,
  // L and B ignored (DOMAIN_V9 §3).
  m.l[2] = 4; m.b[2] = 0x5020u;  // I2 = 0x5020
  MT_ERR(EXEC(m, m1(2, 0x10u)), Error::ok);
  MT_CHECK(m.dm.at(0x5030u) == mode1 && m.i[2] == 0x5020u);
  MT_ERR(EXEC(m, m1(2, 0xffffffe0u)), Error::ok);  // 0x5020 - 0x20 = 0x5000 (wrap of the sum)
  MT_CHECK(m.dm.at(0x5000u) == mode1 && m.i[2] == 0x5020u);
  // The register file is untouched (no register write), r and x.
  {
    Machine n = sentinel_machine(mode1);
    const auto r = n.r;
    const auto x = n.x;
    MT_ERR(EXEC(n, m1abs(0x50ffu)), Error::ok);
    MT_CHECK(n.r == r && n.x == x && n.dm.at(0x50ffu) == mode1);
  }
  // RND32 = 0 mode1 with carried bits.
  {
    Machine n = sentinel_machine(0x00400004u);
    MT_ERR(EXEC(n, m1abs(0x5002u)), Error::ok);
    MT_CHECK(n.dm.at(0x5002u) == 0x00400004u);
  }
  // Errors: bad_address (no region, read-only region), bad_register (ireg > 7),
  // unsupported (cond, delayed, cop, else, count, dag). Machine unchanged.
  MT_ERR(EXEC(m, m1abs(0x6000u)), Error::bad_address);
  m.regions.push_back({0x7000u, 0x70ffu, true, false});
  MT_ERR(EXEC(m, m1abs(0x7000u)), Error::bad_address);
  MT_ERR(EXEC(m, m1(0, 0x1000u)), Error::bad_address);  // 0x6000
  MT_ERR(EXEC(m, m1(8, 0u)), Error::bad_register);
  MT_ERR(EXEC(m, m1(99, 0x10000u)), Error::bad_register);  // before bad_address
  {
    Instruction i = m1abs(0x5000u); i.cond = Cond::eq;
    MT_ERR(EXEC(m, i), Error::unsupported);
    i = m1(0, 0); i.cond = Cond::lt;
    MT_ERR(EXEC(m, i), Error::unsupported);
    i = m1abs(0x5000u); i.delayed = true;
    MT_ERR(EXEC(m, i), Error::unsupported);
    i = m1abs(0x5000u); i.cop = Op::add_i32;
    MT_ERR(EXEC(m, i), Error::unsupported);
    i = m1abs(0x5000u); i.else_compute = true;
    MT_ERR(EXEC(m, i), Error::unsupported);
    i = m1(0, 0); i.count = 1;
    MT_ERR(EXEC(m, i), Error::unsupported);
    i = m1(0, 0); i.dag = Dag::i;
    MT_ERR(EXEC(m, i), Error::unsupported);
    i = m1(9, 0); i.cond = Cond::eq;  // unsupported before bad_register
    MT_ERR(EXEC(m, i), Error::unsupported);
    // Never a cop.
    Instruction r;
    r.op = Op::rts; r.cop = Op::mode1_store_abs;
    MT_ERR(EXEC(m, r), Error::unsupported);
  }
  // Unused fields are ignored (rn, rx, ry, ra, ... ; ireg on the abs form).
  {
    Instruction i = m1abs(0x5003u);
    i.rn = 77; i.rx = 40; i.ry = 41; i.ra = 42; i.rs = 43; i.rxa = 44; i.rya = 45; i.ireg = 30; i.mreg = 31;
    MT_ERR(EXEC(m, i), Error::ok);
    MT_CHECK(m.dm.at(0x5003u) == mode1);
    i = m1(1, 0x4u);  // I1 = 0x5010
    i.rn = 77; i.mreg = 31;
    MT_ERR(EXEC(m, i), Error::ok);
    MT_CHECK(m.dm.at(0x5014u) == mode1);
  }
  // In a delay slot and at a loop end (not a branch): through step().
  {
    Machine s = sentinel_machine(mode1);
    s.pc = 0x100; s.pending_slots = 2; s.pending_target = 0x400;
    s.pm[0x100] = stub11::word(m1abs(0x5006u));
    s.pm[0x101] = stub11::word(m1(0, 7u));
    MT_ERR(lab::v11::step(s), Error::ok);
    MT_ERR(lab::v11::step(s), Error::ok);
    MT_CHECK(s.pc == 0x400u && s.pending_slots == 0u);
    MT_CHECK(s.dm.at(0x5006u) == mode1 && s.dm.at(0x5007u) == mode1);
    s.pc_stack = {0x400}; s.loop_stack = {{0x400, 1}};
    s.pm[0x400] = stub11::word(m1abs(0x5008u));
    MT_ERR(lab::v11::step(s), Error::ok);
    MT_CHECK(s.pc == 0x401u && s.loop_stack.empty() && s.dm.at(0x5008u) == mode1);
  }
}

// No in-scope instruction writes mode1 (§2): a short program of every class.
void no_writer() {
  const std::uint32_t mode1 = 0x12345674u & ~lab::v11::mode1_required_zero;
  Machine m = sentinel_machine(mode1);
  m.pc = 0x10;
  Instruction li; li.op = Op::load_imm; li.rn = 1; li.imm = 0x3f800000u;
  Instruction call; call.op = Op::call; call.imm = 0x20;
  Instruction rts; rts.op = Op::rts;
  m.pm[0x10] = stub11::word(li);
  m.pm[0x11] = stub11::word(call);
  m.pm[0x12] = stub11::word(nop());
  m.pm[0x20] = stub11::word(op3(Op::add_f32, 2, 1, 1));
  m.pm[0x21] = stub11::word(m1abs(0x5000u));
  m.pm[0x22] = stub11::word(rts);
  const RunResult r = lab::v11::run(m, 0x12, 20);
  MT_ERR(r.error, Error::ok);
  MT_CHECK(m.mode1 == mode1 && m.dm.at(0x5000u) == mode1 && m.r[2] == 0x40000000u);
}

}  // namespace

int main() {
  required_zero();
  carried_bits();
  stores();
  no_writer();
  return finish("machine.v11.mode1");
}
