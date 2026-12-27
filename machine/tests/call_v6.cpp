// machine.v6.call: hand-written expectations for calls, returns, the PC stack
// and Type 9/11 compute (DOMAIN_V6 §2-3): return address P + 1 / P + 3,
// targets of call/call_pc/call_pc6/jump_pc6/rts, stack depth 27 -> 28 ok and
// 28 rejected, rts on empty, target and return address range, delay-slot
// bad_sequence for every branch op, ELSE / parallel compute semantics with the
// condition on the old status, the order compute -> range -> stack, and step()
// / run() with exact step counts. Every error is checked for atomicity.
#include "check_v6.hpp"
#include "stub6.hpp"

using namespace mt6;

namespace {
constexpr std::uint32_t one = 0x3f800000u, two = 0x40000000u, three = 0x40400000u;

Machine base(std::uint32_t pc = 0x100) {
  Machine m = sentinel_machine();
  m.pc = pc;
  m.status = status_of(0);  // az = an = 0, af = 0, av = 0
  m.r[1] = one; m.r[2] = two;
  return m;
}
#define X(m, i, want) MT_ERR(exec_atomic((m), (i), __LINE__), (want))

Instruction add_f(unsigned rn, unsigned rx, unsigned ry) { return ins3(Op::add_f32, rn, rx, ry); }

void expect_branch(const Machine& m, std::uint32_t pc, unsigned pend, std::uint32_t tgt,
                   std::vector<std::uint32_t> stk, unsigned line) {
  if (m.pc != pc || m.pending_slots != pend || (pend != 0u && m.pending_target != tgt) || m.pc_stack != stk) {
    std::fprintf(stderr, "FAIL line %u: pc %x pend %u tgt %x depth %zu (want pc %x pend %u tgt %x depth %zu)\n",
                 line, m.pc, m.pending_slots, m.pending_target, m.pc_stack.size(), pc, pend, tgt, stk.size());
    ++failures;
  }
}
#define BR(m, pc, pend, tgt, ...) expect_branch((m), (pc), (pend), (tgt), __VA_ARGS__, __LINE__)
}  // namespace

int main() {
  // ---- return addresses and targets --------------------------------------
  { Machine m = base(); m.pc_stack = {0x50};
    X(m, call(0x200), Error::ok); BR(m, 0x200, 0, 0, {0x50, 0x101}); }
  { Machine m = base();
    X(m, call(0x200, true), Error::ok); BR(m, 0x100, 2, 0x200, {0x103}); }
  { Machine m = base(); X(m, call_pc(-0x10), Error::ok); BR(m, 0xf0, 0, 0, {0x101}); }
  { Machine m = base(); X(m, call_pc(0x7fffff, true), Error::ok); BR(m, 0x100, 2, 0x8000ff, {0x103}); }
  { Machine m = base(); X(m, call_pc(0), Error::ok); BR(m, 0x100, 0, 0, {0x101}); }  // call to self
  { Machine m = base(); X(m, call_pc6(-32), Error::ok); BR(m, 0xe0, 0, 0, {0x101}); }
  { Machine m = base(); X(m, call_pc6(31, true), Error::ok); BR(m, 0x100, 2, 0x11f, {0x103}); }
  { Machine m = base(); Instruction i = call_pc6(0); i.imm = 0x20u;  // raw field: -32
    X(m, i, Error::ok); BR(m, 0xe0, 0, 0, {0x101}); }
  { Machine m = base(); Instruction i = jump_pc6(0); i.imm = 0x3fu;  // -1
    X(m, i, Error::ok); BR(m, 0xff, 0, 0, {}); }
  { Machine m = base(); m.pc_stack = {7}; X(m, jump_pc6(5, true), Error::ok); BR(m, 0x100, 2, 0x105, {7}); }
  // rts pops the top (back)
  { Machine m = base(); m.pc_stack = {0x500, 0x101};
    X(m, rts(), Error::ok); BR(m, 0x101, 0, 0, {0x500}); }
  { Machine m = base(); m.pc_stack = {0x500, 0x103};
    X(m, rts(true), Error::ok); BR(m, 0x100, 2, 0x103, {0x500}); }
  { Machine m = base(); m.pc_stack = {0}; X(m, rts(), Error::ok); BR(m, 0, 0, 0, {}); }
  { Machine m = base(); m.pc_stack = {0xffffff}; X(m, rts(), Error::ok); BR(m, 0xffffff, 0, 0, {}); }

  // ---- stack edges ---------------------------------------------------------
  for (const Instruction& c : {call(0x200), call_pc(4), call_pc6(4), call(0x200, true), call_pc6(-4, true)}) {
    Machine m = base();
    m.pc_stack.assign(27, 0x42u);
    X(m, c, Error::ok);
    MT_CHECK(m.pc_stack.size() == 28u && m.pc_stack.back() == (c.delayed ? 0x103u : 0x101u));
    m = base(); m.pc_stack.assign(28, 0x42u);
    X(m, c, Error::unsupported_state);
    m.pc_stack.assign(29, 0x42u);
    X(m, c, Error::unsupported_state);
    Instruction f = c; f.cond = Cond::eq;  // false: no stack check, no change
    m = base(); m.pc_stack.assign(28, 0x42u);
    const Machine before = m;
    X(m, f, Error::ok); MT_CHECK(m == before);
    // jumps never check the stack
    m = base(); m.pc_stack.assign(28, 0x42u);
    X(m, jump_pc6(3), Error::ok); X(m, jump(0x10), Error::ok);
  }
  { Machine m = base(); X(m, rts(), Error::unsupported_state); X(m, rts(true), Error::unsupported_state);
    Instruction f = rts(false, Cond::eq); const Machine before = m;
    X(m, f, Error::ok); MT_CHECK(m == before); }
  { Machine m = base(); m.pc_stack = {0x1000000u}; X(m, rts(), Error::unsupported_state);
    m.pc_stack = {0x10u, 0xffffffffu}; X(m, rts(true), Error::unsupported_state); }
  // 28 nested calls then 28 returns, through step()
  {
    Machine m = base(0x1000);
    for (std::uint32_t a = 0x1000; a < 0x1000 + 28; ++a) m.pm[a] = stub6::word(call_pc6(1));
    m.pm[0x1000 + 28] = stub6::word(call_pc6(1));  // 29th call: rejected
    for (unsigned k = 0; k < 28; ++k) MT_ERR(lab::v6::step(m), Error::ok);
    MT_CHECK(m.pc == 0x1000 + 28 && m.pc_stack.size() == 28u && m.pc_stack.back() == 0x1000 + 28);
    const Machine before = m;
    MT_ERR(lab::v6::step(m), Error::unsupported_state); MT_CHECK(m == before);
    m.pm[0x1000 + 28] = stub6::word(rts());
    for (unsigned k = 0; k < 28; ++k) {
      if (m.pc_stack.empty()) break;
      m.pm[m.pc] = stub6::word(rts());
      MT_ERR(lab::v6::step(m), Error::ok);
    }
    MT_CHECK(m.pc == 0x1001 && m.pc_stack.empty());
  }

  // ---- range of target and return address ----------------------------------
  { Machine m = base(0); X(m, call_pc(-1), Error::unsupported_state); X(m, call_pc6(-1), Error::unsupported_state);
    X(m, jump_pc6(-1, true), Error::unsupported_state); }
  { Machine m = base(0xffffff); X(m, call(0x10), Error::unsupported_state);         // ret 2^24
    X(m, call(0x10, true), Error::unsupported_state);                                 // ret 2^24 + 2
    X(m, call_pc6(-4), Error::unsupported_state); X(m, jump_pc6(-4), Error::ok); BR(m, 0xfffffb, 0, 0, {}); }
  { Machine m = base(0xfffffe); X(m, call(0x10), Error::ok); BR(m, 0x10, 0, 0, {0xffffff}); }
  { Machine m = base(0xfffffd); X(m, call(0x10, true), Error::unsupported_state); }
  { Machine m = base(0xfffffc); X(m, call(0x10, true), Error::ok); BR(m, 0xfffffc, 2, 0x10, {0xffffff}); }
  { Machine m = base(0xfffff0); X(m, call_pc6(16), Error::unsupported_state); X(m, call_pc6(15), Error::ok);
    BR(m, 0xffffff, 0, 0, {0xfffff1}); }
  // range before stack: both errors give unsupported_state, machine unchanged
  { Machine m = base(0); m.pc_stack.assign(28, 1u); X(m, call_pc6(-2), Error::unsupported_state); }
  // a false condition never checks range or stack
  { Machine m = base(0xffffff); m.pc_stack.assign(28, 1u); const Machine before = m;
    X(m, call(0x10, false, Cond::eq), Error::ok); X(m, call_pc6(5, true, Cond::lt), Error::ok);
    MT_CHECK(m == before); }

  // ---- delay slots: every branch op is bad_sequence --------------------------
  {
    const Instruction all[] = {jump(0x10), jump_pc(1), call(0x10), call_pc(1), rts(), jump_pc6(1), call_pc6(1),
                               call(0x10, false, Cond::eq), rts(true, Cond::ne),
                               with_compute(jump_pc6(2), add_f(3, 1, 2), false),
                               with_compute(rts(false, Cond::eq), add_f(3, 1, 2), true)};
    for (const Instruction& b : all)
      for (unsigned slot : {1u, 2u}) {
        Machine m = base(); m.pending_slots = slot; m.pending_target = 0x300;
        X(m, b, Error::bad_sequence);
        m.pc_stack.clear(); X(m, b, Error::bad_sequence);  // before the empty-stack check
        m.pc_stack.assign(28, 1u); X(m, b, Error::bad_sequence);
        m.status.az = m.status.an = true; X(m, b, Error::bad_sequence);  // before the condition
        Machine s = base(); s.pending_slots = slot; s.pending_target = 0x300;
        s.pm[s.pc] = stub6::word(b);
        const Machine before = s;
        MT_ERR(lab::v6::step(s), Error::bad_sequence); MT_CHECK(s == before);
      }
    // a compute in a delay slot is fine
    Machine m = base(); m.pending_slots = 1;
    X(m, add_f(3, 1, 2), Error::ok); MT_CHECK(m.r[3] == three);
  }

  // ---- ELSE and parallel compute -------------------------------------------
  {
    // IF EQ JUMP (PC, 5), ELSE F3 = F1 + F2
    const Instruction j = with_compute(jump_pc6(5, false, Cond::eq), add_f(3, 1, 2), true);
    Machine m = base(); m.status.az = true;  // EQ true: branch, no compute
    const Machine b0 = m;
    X(m, j, Error::ok);
    MT_CHECK(m.pc == 0x105 && m.r == b0.r && m.status == b0.status);
    m = base(); m.status.az = false;          // EQ false: compute, no branch
    X(m, j, Error::ok);
    MT_CHECK(m.pc == 0x100 && m.r[3] == three && m.status.af && !m.status.az && m.pending_slots == 0u);
    // the compute sets az (pass of +0) after an EQ-false decision: no branch anyway
    Instruction p = with_compute(jump_pc6(5, false, Cond::eq), ins3(Op::pass_f32, 4, 0, 0), true);
    m = base(); m.r[0] = 0u;
    X(m, p, Error::ok); MT_CHECK(m.pc == 0x100 && m.status.az && m.r[4] == 0u);
    // IF NE CALL (PC, -3) (DB), ELSE R5 = R6 + R7 (integer), both ways
    Instruction c = with_compute(call_pc6(-3, true, Cond::ne), ins3(Op::add_i32, 5, 6, 7), true);
    m = base(); m.r[6] = 0x7fffffffu; m.r[7] = 1u;
    X(m, c, Error::ok); BR(m, 0x100, 2, 0xfd, {0x103}); MT_CHECK(m.r[5] == base().r[5]);
    m = base(); m.r[6] = 0x7fffffffu; m.r[7] = 1u; m.status.az = true;
    X(m, c, Error::ok); BR(m, 0x100, 0, 0, {}); MT_CHECK(m.r[5] == 0x80000000u && m.status.av && m.status.aos);
    // IF GE RTS, ELSE F3 = F1 * F2: with an empty stack and GE false, the compute runs
    Instruction r = with_compute(rts(false, Cond::ge), ins3(Op::mul_f32, 3, 1, 2), true);
    m = base(); m.status.an = true; m.status.af = true;
    X(m, r, Error::ok); MT_CHECK(m.r[3] == two && !m.status.mn && m.pc == 0x100);
    m = base(); X(m, r, Error::unsupported_state);  // GE true, empty stack
    m.pc_stack = {0x900}; X(m, r, Error::ok); BR(m, 0x900, 0, 0, {}); MT_CHECK(m.r[3] == base().r[3]);
    // unknown condition state with ELSE -> unsupported_state, nothing computed
    m = base(); m.status.az = m.status.an = true; X(m, r, Error::unsupported_state);
    m = base(); m.status.av = true; m.status.af = false; X(m, r, Error::unsupported_state);  // D-020
    // parallel compute (TRUE): both happen, compute flags and the branch
    Instruction q = with_compute(rts(true), mf(Op::mf_mul_add, 4, 1, 5, 8, 9, 13), false);
    m = base(); m.r[5] = two; m.r[9] = one; m.r[13] = two; m.pc_stack = {0x77, 0x88};
    X(m, q, Error::ok); BR(m, 0x100, 2, 0x88, {0x77}); MT_CHECK(m.r[4] == two && m.r[8] == three);
    // MUL/ALU overlap in a cop: the ALU wins (D-023)
    q = with_compute(call_pc6(2), mf(Op::mf_mul_add, 8, 1, 5, 8, 9, 13), false);
    m = base(); m.r[5] = two; m.r[9] = one; m.r[13] = two;
    X(m, q, Error::ok); BR(m, 0x102, 0, 0, {0x101}); MT_CHECK(m.r[8] == three);
  }

  // ---- order: compute error -> range -> stack ---------------------------------
  {
    const Instruction bad = ins3(Op::add_f32, 3, 0, 0);  // +0 + +0: exact zero, out of domain
    Machine m = base(); m.r[0] = 0u; m.pc_stack.assign(28, 1u);
    X(m, with_compute(call_pc6(3), bad, false), Error::unsupported_number);        // before full stack
    m.pc = 0; X(m, with_compute(call_pc6(-3), bad, false), Error::unsupported_number);  // before range
    m.pc_stack.clear(); X(m, with_compute(rts(), bad, false), Error::unsupported_number);  // before empty
    // ELSE: a compute that does not run is not checked
    m = base(); m.r[0] = 0u; m.status.az = true; m.pc_stack = {0x40};
    X(m, with_compute(rts(false, Cond::eq), bad, true), Error::ok); BR(m, 0x40, 0, 0, {});
    m = base(); m.r[0] = 0u;
    X(m, with_compute(rts(false, Cond::eq), bad, true), Error::unsupported_number);
    // an in-domain compute with an out-of-range branch: nothing committed
    m = base(0); X(m, with_compute(jump_pc6(-1), add_f(3, 1, 2), false), Error::unsupported_state);
    m = base(); m.pc_stack.assign(28, 1u);
    X(m, with_compute(call_pc6(1, true), add_f(3, 1, 2), false), Error::unsupported_state);
    m = base(); X(m, with_compute(rts(true), add_f(3, 1, 2), false), Error::unsupported_state);
  }

  // ---- step() and run() ------------------------------------------------------
  {
    // nondelayed call at 0xFFFFFF: the pc + 1 bound does not apply; the return
    // address does (unsupported_state). Delayed: bad_address (bound first).
    Machine m = base(0xffffff); m.pm[m.pc] = stub6::word(call(0x10));
    Machine b = m; MT_ERR(lab::v6::step(m), Error::unsupported_state); MT_CHECK(m == b);
    m.pm[m.pc] = stub6::word(call(0x10, true)); b = m;
    MT_ERR(lab::v6::step(m), Error::bad_address); MT_CHECK(m == b);
    m.pm[m.pc] = stub6::word(jump_pc6(-1)); MT_ERR(lab::v6::step(m), Error::ok); MT_CHECK(m.pc == 0xfffffe);
    // rts at 0xFFFFFF, nondelayed: ok
    m = base(0xffffff); m.pc_stack = {0x20}; m.pm[m.pc] = stub6::word(rts());
    MT_ERR(lab::v6::step(m), Error::ok); BR(m, 0x20, 0, 0, {});
    // ELSE compute at 0xFFFFFF with a false condition: sequential, bound applies
    m = base(0xffffff); m.pm[m.pc] = stub6::word(with_compute(jump_pc6(1, false, Cond::eq), add_f(3, 1, 2), true));
    b = m; MT_ERR(lab::v6::step(m), Error::bad_address); MT_CHECK(m == b);
  }
  {
    // call_gain-like: main CALL sub (DB) with two slots, sub F3 = F1 + F2; RTS (DB) with two slots.
    Machine m = base(0x10);
    m.pm[0x10] = stub6::word(call(0x40, true));
    m.pm[0x11] = stub6::word(ins3(Op::add_i32, 6, 6, 7));   // slot 1
    m.pm[0x12] = stub6::word(ins3(Op::add_i32, 6, 6, 7));   // slot 2
    m.pm[0x13] = stub6::word(ins3(Op::add_i32, 8, 8, 7));   // return lands here
    m.pm[0x40] = stub6::word(add_f(3, 1, 2));
    m.pm[0x41] = stub6::word(rts(true));
    m.pm[0x42] = stub6::word(ins3(Op::add_i32, 6, 6, 7));
    m.pm[0x43] = stub6::word(ins3(Op::add_i32, 6, 6, 7));
    m.r[6] = 0; m.r[7] = 1; m.r[8] = 0;
    const lab::v6::RunResult rr = lab::v6::run(m, 0x14, 100);
    MT_ERR(rr.error, Error::ok);
    MT_CHECK(rr.steps == 8u && rr.pc == 0x14 && m.r[3] == three && m.r[6] == 4u && m.r[8] == 1u &&
             m.pc_stack.empty());
    // nondelayed: CALL sub; sub; RTS -> 4 steps, slots never fetched (absent words)
    Machine n = base(0x10);
    n.pm[0x10] = stub6::word(call_pc6(31));  // to 0x2F
    n.pm[0x2f] = stub6::word(add_f(3, 1, 2));
    n.pm[0x30] = stub6::word(rts());
    n.pm[0x11] = stub6::word(ins3(Op::add_i32, 8, 8, 7));
    n.r[7] = 1; n.r[8] = 0;
    const lab::v6::RunResult r2 = lab::v6::run(n, 0x12, 100);
    MT_ERR(r2.error, Error::ok);
    MT_CHECK(r2.steps == 4u && n.r[3] == three && n.r[8] == 1u && n.pc_stack.empty());
    // unbalanced: an RTS with nothing to return to stops run() at that pc
    Machine u = base(0x10);
    u.pm[0x10] = stub6::word(rts());
    const lab::v6::RunResult r3 = lab::v6::run(u, 0x99, 100);
    MT_ERR(r3.error, Error::unsupported_state); MT_CHECK(r3.steps == 0u && r3.pc == 0x10);
    // unbounded recursion: 28 calls, then unsupported_state at the 29th
    Machine w = base(0x10);
    w.pm[0x10] = stub6::word(call_pc6(0));
    const lab::v6::RunResult r4 = lab::v6::run(w, 0x99, 1000);
    MT_ERR(r4.error, Error::unsupported_state);
    MT_CHECK(r4.steps == 28u && w.pc_stack.size() == 28u && w.pc_stack.front() == 0x11u);
  }
  return finish("machine.v6.call");
}
