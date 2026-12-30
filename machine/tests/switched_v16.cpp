// machine.v16.switched: lab::v16::step / run after the DECODE SWITCH (execute_v16.cpp built with
// LAB_MACHINE_V16_DECODE = 1, so step() calls lab::v16::decode; here the TEST-ONLY stub16 decoder,
// made-up words, NOT the COND 8 / 24 encoding). Checks the step() paths that read sz:
//  - a select program  BTST R0 BY R1; IF SZ JUMP b; R2 = R3 + R7; JUMP end; b: R2 = R4 + R7; end:
//    over seeded x and n (and the delayed / relative / call forms of the conditional branch);
//  - an unknown sz read through step: unsupported_state, Machine unchanged; run stops there;
//  - IF SZ on a B1 jump_pc6 with a compute and on dm_load_post through step;
//  - a DO UNTIL loop (term NE) whose body selects with IF NOT SZ;
//  - a do_until word with term sz: unsupported; stub13 words still decode (mapped).
// argv: seed count.
#include "check_v16.hpp"
#include "stub13.hpp"
#include "stub16.hpp"

#include <random>
#include <string>

#if !LAB_MACHINE_V16_DECODE
#error "machine.v16.switched must be built with LAB_MACHINE_V16_DECODE=1"
#endif

using namespace mt16;

namespace {
std::mt19937_64 rng;
std::uint32_t u32() { return static_cast<std::uint32_t>(rng()); }
unsigned pick(unsigned n) { return static_cast<unsigned>(rng() % n); }

void load(Machine& m, std::uint32_t at, const std::vector<Instruction>& prog) {
  for (std::size_t k = 0; k < prog.size(); ++k) m.pm[at + static_cast<std::uint32_t>(k)] = stub16::word(prog[k]);
}
Instruction btst(unsigned rx, unsigned ry) { Instruction i; i.op = Op::btst_r; i.rx = rx; i.ry = ry; return i; }
Instruction add(unsigned rn, unsigned rx, unsigned ry, Cond c = Cond::always) { return op3(Op::add_i32, rn, rx, ry, c); }
Instruction jump(std::uint32_t t, Cond c = Cond::always) { Instruction i; i.op = Op::jump; i.imm = t; i.cond = c; return i; }
Instruction nop() { Instruction i; i.op = Op::nop; return i; }

// The select program in four branch forms (0 jump, 1 jump_pc, 2 jump delayed, 3 call / rts).
void select_program(unsigned count) {
  for (unsigned t = 0; t < count; ++t) {
    const unsigned form = pick(4);
    const Cond c = pick(2) ? Cond::sz : Cond::not_sz;
    Machine m = machine();
    m.r[0] = u32(); m.r[1] = pick(4) == 0 ? 32u + pick(96) : pick(32); m.r[3] = u32(); m.r[4] = u32(); m.r[7] = 0;
    if (pick(2)) { m.status.sz = false; m.unknown.sz = true; }
    // 0 btst; 1 IF c branch -> 10; 2, 3 nop (the delay slots of form 2); 4 R2 = R3 (form 3: R5 = R3);
    // 5 jump 20; 10 R2 = R4; 11 jump 20 (form 3: rts, back to 2); 20 end.
    std::vector<Instruction> p(21, nop());
    p[0] = btst(0, 1);
    switch (form) {
      case 0: p[1] = jump(10, c); break;
      case 1: p[1].op = Op::jump_pc; p[1].imm = 9u; p[1].cond = c; break;
      case 2: p[1] = jump(10, c); p[1].delayed = true; break;
      default: p[1].op = Op::call; p[1].imm = 10u; p[1].cond = c; break;
    }
    p[4] = form == 3 ? add(5, 3, 7) : add(2, 3, 7);
    p[5] = jump(20);
    p[10] = add(2, 4, 7);
    if (form == 3) p[11].op = Op::rts;
    else p[11] = jump(20);
    load(m, 0, p);
    const RunResult r = lab::v16::run(m, 20u, 100u);
    MT16_ERR(r.error, Error::ok);
    const bool bit = m.r[1] < 32u && ((m.r[0] >> m.r[1]) & 1u) != 0u;
    const bool taken = (c == Cond::sz) == !bit;
    const std::uint32_t want = form == 3 ? (taken ? m.r[4] : 0x1002u) : (taken ? m.r[4] : m.r[3]);
    if (m.r[2] != want || m.unknown.sz || m.status.sz == bit) {
      std::fprintf(stderr, "FAIL select form %u cond %u x %08x n %u: r2 %08x want %08x\n", form,
                   static_cast<unsigned>(c), m.r[0], m.r[1], m.r[2], want);
      ++failures;
    }
  }
}

void unknown_read() {
  Machine m = machine();
  Instruction s; s.op = Op::lshift_i; s.rn = 1; s.rx = 0; s.imm = 1u;
  load(m, 0, {s, jump(10, Cond::sz), nop()});
  MT16_ERR(lab::v16::step(m), Error::ok);
  MT16_CHECK(m.unknown.sz && m.pc == 1u);
  const Machine before = m;
  MT16_ERR(lab::v16::step(m), Error::unsupported_state);
  MT16_CHECK(m == before);
  Machine r = machine();
  load(r, 0, {s, add(2, 3, 4, Cond::not_sz), nop()});
  const RunResult rr = lab::v16::run(r, 5u, 10u);
  MT16_ERR(rr.error, Error::unsupported_state);
  MT16_CHECK(rr.steps == 1u && rr.pc == 1u);
}

void b1_b3() {
  for (const int bit : {0, 1}) {
    Machine m = machine();
    m.r[0] = bit ? 0x8u : 0u; m.r[1] = 3u;
    m.regions.push_back({0x2000u, 0x20ffu, true, true});
    for (std::uint32_t a = 0x2000u; a < 0x2004u; ++a) m.dm[a] = 0xcafe0000u + a;
    m.i[1] = 0x2000u; m.m[2] = 1u;
    Instruction j;  // IF SZ JUMP (PC, 4), R5 = R6 + R7 (B1)
    j.op = Op::jump_pc6; j.cond = Cond::sz; j.imm = 4u; j.cop = Op::add_i32; j.rn = 5; j.rx = 6; j.ry = 7;
    Instruction d;  // IF NOT SZ R8 = DM(I1, M2) (B3)
    d.op = Op::dm_load_post; d.cond = Cond::not_sz; d.rn = 8; d.ireg = 1; d.mreg = 2;
    load(m, 0, {btst(0, 1), j, d, nop(), nop(), d, nop()});
    const RunResult r = lab::v16::run(m, 6u, 10u);
    MT16_ERR(r.error, Error::ok);
    if (bit) {  // sz = 0: no jump, the load at 2 runs (and the one at 5)
      MT16_CHECK(m.r[5] == 0x1005u && m.r[8] != 0x1008u && m.i[1] == 0x2002u && r.steps == 6u);
    } else {    // sz = 1: jump to 5 with the compute; the load at 5 is skipped
      MT16_CHECK(m.r[5] == 0x1006u + 0x1007u && m.r[8] == 0x1008u && m.i[1] == 0x2000u && r.steps == 3u);
    }
  }
}

// DO UNTIL EQ over a body that tests bit k of R0 and counts the set bits into R9 (DOMAIN_V13 B4:
// the termination test is at e - 2 = 3, on the status before 3, i.e. az of instruction 2):
//   0 DO 5 UNTIL EQ; 1 BTST R0 BY R10; 2 R11 = R10 + R13 (R13 = 1 - limit);
//   3 IF NOT SZ R9 = R9 + R12 (R12 = 1); 4 R10 = R10 + R12; 5 nop (e); 6 end.
void until_loop(unsigned count) {
  for (unsigned t = 0; t < count; ++t) {
    Machine m = machine();
    m.r[0] = u32();
    m.r[9] = 0; m.r[10] = 0; m.r[12] = 1;
    const std::uint32_t limit = 1u + pick(32);
    m.r[13] = 1u - limit;
    Instruction d; d.op = Op::do_until; d.cond = Cond::eq; d.imm = 5u;
    load(m, 0, {d, btst(0, 10), add(11, 10, 13), add(9, 9, 12, Cond::not_sz), add(10, 10, 12), nop(), nop()});
    const RunResult r = lab::v16::run(m, 6u, 1000u);
    MT16_ERR(r.error, Error::ok);
    unsigned want = 0;
    for (std::uint32_t k = 0; k < limit; ++k) want += (m.r[0] >> k) & 1u;
    if (m.r[9] != want || m.r[10] != limit || !m.loop_stack.empty() || !m.pc_stack.empty()) {
      std::fprintf(stderr, "FAIL until x %08x limit %u: r9 %u want %u r10 %u\n", m.r[0], limit, m.r[9], want, m.r[10]);
      ++failures;
    }
  }
  // term sz on the do_until word itself: unsupported.
  Machine m = machine();
  Instruction d; d.op = Op::do_until; d.cond = Cond::sz; d.imm = 5u;
  load(m, 0, {d});
  const Machine before = m;
  MT16_ERR(lab::v16::step(m), Error::unsupported);
  MT16_CHECK(m == before);
}

// R16-3 / R15-5 at pc = 0xFFFFFF through step(): a taken nondelayed IF NOT SZ CALL is waived from the
// pc + 1 bound and fails the return-address check (unsupported_state); IF NOT SZ JUMP goes to the target;
// a false one, or an unknown sz (not known to be taken, O15-2), is bad_address. Each as with IF EQ.
void last_word() {
  for (const int s : {0, 1, -1})
    for (const bool call : {true, false})
      for (const bool use_sz : {true, false}) {
        Machine m = machine();
        m.pc = 0xffffffu;
        Instruction j;
        j.op = call ? Op::call : Op::jump; j.imm = 0x10u;
        if (use_sz) {  // NOT SZ true iff sz = 0
          j.cond = Cond::not_sz;
          m.status.sz = s == 1; m.unknown.sz = s < 0;
        } else {       // EQ with the same truth value
          j.cond = Cond::eq;
          m.status.az = s == 0; m.unknown.az = s < 0;
        }
        m.pm[0xffffffu] = stub16::word(j);
        const Machine before = m;
        const Error e = lab::v16::step(m);
        const Error want = s == 0 ? (call ? Error::unsupported_state : Error::ok) : Error::bad_address;
        MT16_ERR(e, want);
        if (e == Error::ok) MT16_CHECK(m.pc == 0x10u);
        else MT16_CHECK(m == before);
      }
}

void words() {
  // A stub13 word decodes through stub16 (0xDE): mapped instruction.
  Machine m = machine();
  lab::v13::Instruction a;
  a.op = Op::add_i32; a.rn = 1; a.rx = 2; a.ry = 3;
  m.pm[0] = stub13::word(a);
  m.pm[1] = stub16::word_error(Error::unsupported);
  m.pm[2] = std::uint64_t{1} << 50;  // bad_word
  MT16_ERR(lab::v16::step(m), Error::ok);
  MT16_CHECK(m.r[1] == 0x1002u + 0x1003u && m.pc == 1u);
  MT16_ERR(lab::v16::step(m), Error::unsupported);
  m.pc = 2u;
  MT16_ERR(lab::v16::step(m), Error::bad_word);
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  const unsigned count = argc > 2 ? static_cast<unsigned>(std::stoul(argv[2])) : 20000u;
  rng.seed(seed);
  select_program(count);
  unknown_read();
  b1_b3();
  until_loop(count / 10u);
  last_word();
  words();
  return finish("machine.v16.switched");
}
