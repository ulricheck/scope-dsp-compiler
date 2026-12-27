// machine.v6.fields: DOMAIN_V6 §3 step 0 (main 3c40d55) field checks of
// lab::v6::execute, with hand-written expectations: cop/else on ops without a
// compute field, cop outside the compute ops, the §2 ELSE/TRUE rules, imm
// bounds of call/call_pc/jump_pc6/call_pc6 and imm != 0 on rts, cop register
// fields (range, banks, ra == rs, MUL/ALU overlap allowed), and their order
// before bad_sequence and before the condition. Every error is also checked
// for atomicity (exec_atomic) and through step().
#include "check_v6.hpp"
#include "stub6.hpp"

using namespace mt6;

namespace {
Machine base() {
  Machine m = sentinel_machine();
  m.pc = 0x100;
  m.status = status_of(0);  // az = an = 0: EQ false, NE true, LT false, GE true
  m.pc_stack = {0x400, 0x300};
  m.r[1] = 0x3f800000u; m.r[2] = 0x40000000u;  // 1.0, 2.0
  m.r[9] = 0x3f800000u; m.r[13] = 0x40000000u;
  return m;
}
Error ex(const Instruction& i, unsigned pend, unsigned line) {
  Machine m = base();
  m.pending_slots = pend;
  m.pending_target = 0x777;
  return exec_atomic(m, i, line);
}
// The same instruction through step() must give the same field error.
Error st(const Instruction& i, unsigned line) {
  Machine m = base();
  m.pm[m.pc] = stub6::word(i);
  const Machine before = m;
  const Error e = lab::v6::step(m);
  if (e != Error::ok && !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: step changed machine on %s\n", line, name(e));
    ++failures;
  }
  return e;
}
#define EX(i, pend, want) MT_ERR(ex((i), (pend), __LINE__), (want))
#define ST(i, want) MT_ERR(st((i), __LINE__), (want))

const Op computes[11] = {Op::mul_f32, Op::mul_ssfr, Op::add_f32, Op::sub_f32, Op::pass_f32,
                         Op::comp_f32, Op::add_i32, Op::mf_mul_add, Op::mf_mul_sub,
                         Op::addsub_f32, Op::mf_mul_addsub};
const Op non_computes[13] = {Op::dm_load, Op::dm_store, Op::dm_load_abs, Op::dm_store_abs,
                             Op::load_imm, Op::jump, Op::jump_pc, Op::call, Op::call_pc,
                             Op::rts, Op::jump_pc6, Op::call_pc6, static_cast<Op>(77)};
const Cond conds[6] = {Cond::eq, Cond::ne, Cond::lt, Cond::ge, Cond::le, Cond::gt};

// A valid compute whose register fields suit the op (mf banks, ra != rs).
Instruction comp(Op o) {
  Instruction c;
  c.op = o;
  c.rn = 3; c.rx = 1; c.ry = 5; c.ra = 10; c.rs = 11; c.rxa = 9; c.rya = 13;
  return c;
}
}  // namespace

int main() {
  // 1. cop / else_compute on every op without a compute field -> unsupported,
  //    even in a delay slot (fields come before bad_sequence).
  for (unsigned k = 0; k < 21; ++k) {
    const Op o = static_cast<Op>(k);
    Instruction i;
    i.op = o;
    if (o == Op::dm_load || o == Op::dm_store) i.imm = 0x4000u;  // irrelevant: rejected first
    for (const Op c : computes) {
      Instruction j = i; j.cop = c;
      EX(j, 0, Error::unsupported); EX(j, 1, Error::unsupported);
      if (k == 0) ST(j, Error::unsupported);
    }
    Instruction j = i; j.else_compute = true;
    EX(j, 0, Error::unsupported); EX(j, 2, Error::unsupported);
    j.cond = Cond::eq; j.cop = Op::add_f32;
    EX(j, 0, Error::unsupported);
  }
  // A plain call/call_pc with cop = nop and else = false is fine.
  EX(call(0x200), 0, Error::ok);
  EX(call_pc(-4), 0, Error::ok);

  // 2. cop outside the in-scope compute ops on rts / jump_pc6 / call_pc6.
  const Instruction t9[3] = {rts(), jump_pc6(2), call_pc6(2)};
  for (const Instruction& b : t9) {
    for (const Op c : non_computes) {
      Instruction j = b; j.cop = c;
      EX(j, 0, Error::unsupported); EX(j, 1, Error::unsupported);
      j.else_compute = true; j.cond = Cond::eq;
      EX(j, 0, Error::unsupported);
    }
    ST(with_compute(b, comp(Op::jump), false), Error::unsupported);
    // 3. §2 rules.
    for (const Op c : computes) {
      // ELSE with TRUE
      EX(with_compute(b, comp(c), true), 0, Error::unsupported);
      EX(with_compute(b, comp(c), true), 1, Error::unsupported);
      // no ELSE under every non-TRUE condition (HV-par)
      for (const Cond cd : conds) {
        Instruction j = with_compute(b, comp(c), false);
        j.cond = cd;
        EX(j, 0, Error::unsupported); EX(j, 2, Error::unsupported);
        // ELSE under that condition is valid (here never bad_sequence-free in a slot)
        j.else_compute = true;
        EX(j, 1, Error::bad_sequence);
      }
      // TRUE, no ELSE: valid
      EX(with_compute(b, comp(c), false), 1, Error::bad_sequence);
    }
    // ELSE with cop = nop, for every condition
    for (const Cond cd : conds) {
      Instruction j = b; j.cond = cd; j.else_compute = true;
      EX(j, 0, Error::unsupported); EX(j, 1, Error::unsupported);
      ST(j, Error::unsupported);
      j.else_compute = false;  // plain conditional branch: valid
      EX(j, 1, Error::bad_sequence);
    }
    { Instruction j = b; j.else_compute = true; EX(j, 0, Error::unsupported); }
  }

  // 4. imm bounds.
  for (const bool db : {false, true}) {
    Instruction c = call(0xffffffu, db);
    EX(c, 1, Error::bad_sequence);
    c.imm = 0x1000000u; EX(c, 0, Error::unsupported); EX(c, 1, Error::unsupported); ST(c, Error::unsupported);
    c.imm = 0xffffffffu; EX(c, 0, Error::unsupported);
    Instruction p = call_pc(0, db);
    p.imm = 0xffffffu; EX(p, 1, Error::bad_sequence);
    p.imm = 0x1000000u; EX(p, 0, Error::unsupported); EX(p, 2, Error::unsupported);
    p.imm = 0x80000000u; EX(p, 0, Error::unsupported);
    for (const Instruction& b6 : {jump_pc6(0, db), call_pc6(0, db)}) {
      Instruction j = b6;
      j.imm = 63u; EX(j, 1, Error::bad_sequence);
      j.imm = 64u; EX(j, 0, Error::unsupported); EX(j, 1, Error::unsupported); ST(j, Error::unsupported);
      j.imm = 0xffffffu; EX(j, 0, Error::unsupported);
      j.imm = 0x3fu | 0x40u; EX(j, 0, Error::unsupported);
    }
    Instruction r = rts(db);
    r.imm = 1u; EX(r, 0, Error::unsupported); EX(r, 1, Error::unsupported); ST(r, Error::unsupported);
    r.imm = 0x80000000u; EX(r, 0, Error::unsupported);
    r = with_compute(r, comp(Op::add_f32), false); r.imm = 4u; EX(r, 0, Error::unsupported);
    r.imm = 0u; EX(r, 1, Error::bad_sequence);
  }

  // 5. cop register fields: range, banks, ra == rs -> bad_register, before
  //    bad_sequence and before the condition; rn = ra / rs allowed.
  for (const Instruction& b : t9) {
    for (const Op c : computes) {
      Instruction j = with_compute(b, comp(c), false);
      j.rn = 16; j.ra = 16;  // every compute uses rn or ra
      if (c == Op::comp_f32) j.rx = 16;
      if (c == Op::addsub_f32) { j.ra = 16; }
      EX(j, 0, Error::bad_register); EX(j, 1, Error::bad_register);
      Instruction e = j; e.else_compute = true; e.cond = Cond::lt;
      EX(e, 0, Error::bad_register);
    }
    // banks of multifunction cop
    for (const Op c : {Op::mf_mul_add, Op::mf_mul_sub, Op::mf_mul_addsub}) {
      Instruction j = with_compute(b, comp(c), false);
      EX(j, 1, Error::bad_sequence);
      Instruction x = j; x.rx = 4; EX(x, 0, Error::bad_register); EX(x, 1, Error::bad_register);
      x = j; x.ry = 3; EX(x, 0, Error::bad_register);
      x = j; x.rxa = 12; EX(x, 0, Error::bad_register);
      x = j; x.rya = 8; EX(x, 0, Error::bad_register);
      x = j; x.ra = x.rn; EX(x, 1, Error::bad_sequence);  // D-023 overlap allowed
    }
    Instruction x = with_compute(b, comp(Op::mf_mul_addsub), false);
    x.rs = x.ra; EX(x, 0, Error::bad_register); EX(x, 2, Error::bad_register);
    x.rs = x.rn; EX(x, 1, Error::bad_sequence);
    x = with_compute(b, comp(Op::addsub_f32), false);
    x.rs = x.ra; EX(x, 0, Error::bad_register);
    // bank-free ops take any register; pass_f32 ignores ry; comp_f32 ignores rn
    x = with_compute(b, comp(Op::pass_f32), false); x.ry = 200; EX(x, 1, Error::bad_sequence);
    x = with_compute(b, comp(Op::comp_f32), false); x.rn = 200; EX(x, 1, Error::bad_sequence);
    // cop = nop: the register fields are unused and ignored
    x = b; x.rn = 99; x.rx = 99; x.ra = 99; x.rs = 99; EX(x, 1, Error::bad_sequence);
  }
  // unused register fields of call/call_pc are ignored, as for jump in v0.5
  { Instruction c = call(0x200); c.rn = 99; c.rx = 99; EX(c, 1, Error::bad_sequence); }

  // 6. A field error wins over every later error: empty stack, full stack,
  //    out-of-range target, unknown condition state.
  {
    Machine m = base();
    m.pc_stack.clear();
    Instruction r = rts(); r.imm = 2u;
    MT_ERR(exec_atomic(m, r, __LINE__), Error::unsupported);
    m.pc_stack.assign(28, 0x10u);
    Instruction c = call_pc6(0); c.imm = 64u;
    MT_ERR(exec_atomic(m, c, __LINE__), Error::unsupported);
    m.status.az = m.status.an = true;  // LT unknown
    Instruction e = with_compute(jump_pc6(1, false, Cond::lt), comp(Op::add_f32), false);
    MT_ERR(exec_atomic(m, e, __LINE__), Error::unsupported);  // HV-par before state
    e.else_compute = true;
    MT_ERR(exec_atomic(m, e, __LINE__), Error::unsupported_state);
  }
  return finish("machine.v6.fields");
}
