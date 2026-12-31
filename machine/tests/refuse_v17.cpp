// machine.v17.refuse: where the three v0.17 forms are refused (DOMAIN_V17 §1), through execute() and step()
// (TEST-ONLY stub17 words), every refusal with the Machine bit-identical:
//  - field rules: a condition, (DB), a cop / ELSE, a count, a DAG field: unsupported;
//  - in either delay slot of a delayed branch (pending_slots 2 and 1): unsupported, also with a valid mask
//    and a loadable word; the same form before the branch is fine;
//  - as the last instruction of a DO loop (execute: m.pc = end of any loop on the stack; step: the loop
//    end word): unsupported; at e - 1 with a safe form at e it runs, and the loop runs to the end;
//  - a delayed branch as the settling instruction: unsupported_state; DO as the settling instruction too;
//  - required-zero MODE1 bits before the write: unsupported_state first (DOMAIN_V11 §2).
#include "check_v17.hpp"
#include "stub17.hpp"

using namespace mt17;

namespace {

void load(Machine& m, std::uint32_t at, const std::vector<Instruction>& prog) {
  for (std::size_t k = 0; k < prog.size(); ++k) m.pm[at + static_cast<std::uint32_t>(k)] = stub17::word(prog[k]);
}
Instruction jump(std::uint32_t t, bool db = false) { Instruction i; i.op = Op::jump; i.imm = t; i.delayed = db; return i; }
Instruction add(unsigned rn, unsigned rx, unsigned ry) { return op3(Op::add_i32, rn, rx, ry); }

std::vector<Instruction> forms() {
  return {bit_set(), bit_clr(), mode1_load(0x2008u)};
}
Machine base() {
  Machine m = machine();
  m.dm[0x2008u] = pulsar2 | rnd32;
  m.pc = 0x100u;
  return m;
}

void fields() {
  for (Instruction f : forms()) {
    for (int k = 0; k < 7; ++k) {
      Instruction i = f;
      switch (k) {
        case 0: i.cond = Cond::eq; break;
        case 1: i.cond = Cond::sz; break;
        case 2: i.delayed = true; break;
        case 3: i.cop = Op::add_i32; break;
        case 4: i.else_compute = true; break;
        case 5: i.count = 1u; break;
        default: i.dag = Dag::i; break;
      }
      Machine m = base();
      MT17_ERR(EXEC17(m, i), Error::unsupported);
    }
    // Unused register fields are ignored (no register field).
    Instruction i = f;
    i.rn = 3; i.rx = 4; i.ry = 5; i.ireg = 2; i.mreg = 1;
    Machine m = base();
    MT17_ERR(EXEC17(m, i), Error::ok);
    // Required-zero MODE1 bits: unsupported_state before anything (DOMAIN_V11 §2).
    Machine z = base();
    z.mode1 |= 0x2u;
    Instruction c = f;
    c.cond = Cond::eq;
    MT17_ERR(EXEC17(z, c), Error::unsupported_state);
  }
}

void delay_slots() {
  for (const Instruction& f : forms()) {
    for (const unsigned slots : {2u, 1u}) {
      Machine m = base();
      m.pending_slots = slots;
      m.pending_target = 0x40u;
      MT17_ERR(EXEC17(m, f), Error::unsupported);
      Instruction bad = f;
      bad.imm = 0u;  // a refused mask / address: the delay-slot error first
      MT17_ERR(EXEC17(m, bad), Error::unsupported);
    }
    // Through step(): JUMP (DB) 0x140; <form>; NOP -> refused in slot 1. In slot 2 the same.
    for (const unsigned slot : {1u, 2u}) {
      Machine m = base();
      std::vector<Instruction> p = {jump(0x140u, true), nop(), nop()};
      p[slot] = f;
      load(m, 0x100u, p);
      MT17_ERR(STEP17(m), Error::ok);
      if (slot == 2u) MT17_ERR(STEP17(m), Error::ok);
      MT17_ERR(STEP17(m), Error::unsupported);
      MT17_CHECK(m.pc == 0x100u + slot && m.pending_slots == 3u - slot && m.mode1 == pulsar2);
    }
    // The form, a safe settling instruction, then the delayed exit: fine.
    {
      Machine m = base();
      load(m, 0x100u, {f, nop(), jump(0x140u, true), nop(), nop()});
      load(m, 0x140u, {nop()});
      const RunResult r = lab::v17::run(m, 0x140u, 10u);
      MT17_ERR(r.error, Error::ok);
      MT17_CHECK(r.steps == 5u && !m.mode1_settling);
      MT17_CHECK(m.mode1 == (f.op == Op::bit_clr_mode1 ? pulsar2 : (pulsar2 | rnd32)));
    }
    // A delayed branch as the settling instruction: unsupported_state, nothing changed.
    {
      Machine m = base();
      load(m, 0x100u, {f, jump(0x140u, true), nop(), nop()});
      MT17_ERR(STEP17(m), Error::ok);
      MT17_ERR(STEP17(m), Error::unsupported_state);
      MT17_CHECK(m.pc == 0x101u && m.mode1_settling && m.pending_slots == 0u);
    }
    // A DO as the settling instruction.
    {
      Machine m = base();
      Instruction lp; lp.op = Op::do_lce; lp.imm = 2u; lp.count = 2u;
      load(m, 0x100u, {f, lp, nop(), nop()});
      MT17_ERR(STEP17(m), Error::ok);
      MT17_ERR(STEP17(m), Error::unsupported_state);
      MT17_CHECK(m.pc == 0x101u && m.loop_stack.empty());
    }
  }
}

void loop_end() {
  for (const Instruction& f : forms()) {
    // execute(): m.pc is the end of the innermost loop, or of the outer loop.
    for (const bool outer : {false, true}) {
      Machine m = base();
      m.pc_stack = {0x90u};
      m.loop_stack.push_back({0x100u, 3u, Cond::always, false});
      if (outer) {
        m.pc_stack.push_back(0x95u);
        m.loop_stack.push_back({0x0F0u, 2u, Cond::always, false});
      }
      MT17_ERR(EXEC17(m, f), Error::unsupported);
      m.pc = 0x0FFu;  // not an end: fine
      MT17_ERR(EXEC17(m, f), Error::ok);
    }
    // step(): DO 3 times until e; the form at e: refused at the first pass.
    {
      Machine m = base();
      Instruction lp; lp.op = Op::do_lce; lp.imm = 2u; lp.count = 3u;
      load(m, 0x100u, {lp, add(1, 2, 3), f, nop()});
      MT17_ERR(STEP17(m), Error::ok);
      MT17_ERR(STEP17(m), Error::ok);
      MT17_ERR(STEP17(m), Error::unsupported);
      MT17_CHECK(m.pc == 0x102u && m.loop_stack.size() == 1u && m.mode1 == pulsar2 && !m.mode1_settling);
    }
    // At e - 1 with a safe form at e: runs every pass; the flag is cleared at e before the loop-back.
    {
      Machine m = base();
      Instruction lp; lp.op = Op::do_lce; lp.imm = 3u; lp.count = 3u;
      Instruction li; li.op = Op::add_i32; li.rn = 1; li.rx = 1; li.ry = 3;  // R1 = R1 + R3
      m.r[1] = 0u; m.r[3] = 1u;
      load(m, 0x100u, {lp, nop(), f, li, nop()});
      const RunResult r = lab::v17::run(m, 0x104u, 50u);
      MT17_ERR(r.error, Error::ok);
      MT17_CHECK(r.steps == 1u + 3u * 3u && m.r[1] == 3u && m.loop_stack.empty() && !m.mode1_settling);
    }
    // At e - 1 with an unsafe form at e (a float add): refused at e.
    {
      Machine m = base();
      Instruction lp; lp.op = Op::do_lce; lp.imm = 2u; lp.count = 3u;
      m.r[2] = 0x3f800000u; m.r[3] = 0x3f800000u;
      load(m, 0x100u, {lp, f, op3(Op::add_f32, 1, 2, 3), nop()});
      MT17_ERR(STEP17(m), Error::ok);
      MT17_ERR(STEP17(m), Error::ok);
      MT17_ERR(STEP17(m), Error::unsupported_state);
      MT17_CHECK(m.pc == 0x102u && m.mode1_settling);
    }
  }
}

}  // namespace

int main() {
  fields();
  delay_slots();
  loop_end();
  return finish("machine.v17.refuse");
}
