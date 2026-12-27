// machine.v9.seq: the D-029 moves under step() / run(): in delay slots, inside
// DO loops (including as the last instruction), straight-line programs, and
// errors part-way through (DOMAIN_V9 §4 "Loops and delay slots": every v0.9
// op is a non-branch op; v0.6/v0.7 sequencing unchanged). Hand-derived.
#include "check_v9.hpp"
#include "stub9.hpp"

using namespace mt9;

namespace {

void put(Machine& m, std::uint32_t pc, const Instruction& ins) { m.pm[pc] = stub9::word(ins); }

Instruction jump(std::uint32_t t, bool delayed) {
  Instruction i;
  i.op = Op::jump; i.imm = t; i.delayed = delayed;
  return i;
}
Instruction do_lce(std::int64_t rel, std::uint32_t count) {
  Instruction i;
  i.op = Op::do_lce; i.imm = static_cast<std::uint32_t>(rel) & 0xffffffu; i.count = count;
  return i;
}
Instruction add(unsigned rn, unsigned rx, unsigned ry) {
  Instruction i;
  i.op = Op::add_i32; i.rn = rn; i.rx = rx; i.ry = ry;
  return i;
}

Machine base() {
  Machine m = sentinel_machine();
  m.pc = 0x100;
  m.l.fill(0u);
  return m;
}

void delay_slots() {
  // JUMP 0x200 (DB); R0 = DM(I0, M0); DM(I1, 1) = R0;  -> both slots run, then pc = 0x200
  Machine m = base();
  m.i[0] = 0x5000u; m.m[0] = 2u; m.i[1] = 0x7000u;
  put(m, 0x100, jump(0x200, true));
  put(m, 0x101, t3(Op::dm_load_post, 0, 0, 0));
  put(m, 0x102, t4(Op::dm_store_post6, 0, 1, 1));
  const RunResult r = lab::v9::run(m, 0x200, 10);
  MT_ERR(r.error, Error::ok);
  MT_CHECK(r.steps == 3u && m.pc == 0x200u && m.pending_slots == 0u);
  MT_CHECK(m.r[0] == 0x10005000u && m.i[0] == 0x5002u);
  MT_CHECK(m.dm.at(0x7000u) == 0x10005000u && m.i[1] == 0x7001u);

  // dag ops in the slots: B0 = 0x5020 (also I0), L0 = 4
  Machine d = base();
  put(d, 0x100, jump(0x300, true));
  put(d, 0x101, dag(Op::dag_load_imm, Dag::b, 0, 0x5020u));
  put(d, 0x102, dag(Op::dag_load_imm, Dag::l, 0, 4u));
  MT_ERR(lab::v9::run(d, 0x300, 10).error, Error::ok);
  MT_CHECK(d.b[0] == 0x5020u && d.i[0] == 0x5020u && d.l[0] == 4u && d.pc == 0x300u);

  // An error in a delay slot: Type 4 postmodify with L != 0 -> unsupported_state,
  // machine (pending slots included) unchanged.
  Machine e = base();
  e.l[2] = 4u; e.b[2] = 0x5000u; e.i[2] = 0x5000u;
  put(e, 0x100, jump(0x300, true));
  put(e, 0x101, t4(Op::dm_load_post6, 0, 2, 1));
  MT_ERR(lab::v9::step(e), Error::ok);
  MT_CHECK(e.pending_slots == 2u && e.pc == 0x101u);
  const Machine before = e;
  MT_ERR(lab::v9::step(e), Error::unsupported_state);
  MT_CHECK(e == before);
  const RunResult re = lab::v9::run(e, 0x300, 10);
  MT_ERR(re.error, Error::unsupported_state);
  MT_CHECK(re.steps == 0u && re.pc == 0x101u && e == before);
  // the second slot: bad_address on a store to read-only memory
  Machine f = base();
  f.i[3] = 0x6000u;
  f.m[0] = 0u;
  put(f, 0x100, jump(0x300, true));
  put(f, 0x101, nop());
  put(f, 0x102, t3(Op::dm_store_pre, 0, 3, 0));
  const RunResult rf = lab::v9::run(f, 0x300, 10);
  MT_ERR(rf.error, Error::bad_address);
  MT_CHECK(rf.steps == 2u && rf.pc == 0x102u && f.pending_slots == 1u);
}

void loops() {
  // 0x100: LCNTR = 6, DO (PC, 2) UNTIL LCE;
  // 0x101:   R2 = R2 + R0;
  // 0x102:   R0 = DM(I0, M0);        <- last instruction, circular B0 = 0x5040, L0 = 4, M0 = 1
  // 0x103: (stop)
  Machine m = base();
  m.r[0] = 0u; m.r[2] = 0u;
  m.b[0] = 0x5040u; m.l[0] = 4u; m.i[0] = 0x5040u; m.m[0] = 1u;
  for (std::uint32_t k = 0; k < 4; ++k) m.dm[0x5040u + k] = 10u + k;
  put(m, 0x100, do_lce(2, 6));
  put(m, 0x101, add(2, 2, 0));
  put(m, 0x102, t3(Op::dm_load_post, 0, 0, 0));
  const RunResult r = lab::v9::run(m, 0x103, 100);
  MT_ERR(r.error, Error::ok);
  MT_CHECK(r.steps == 13u && m.pc == 0x103u && m.loop_stack.empty() && m.pc_stack.empty());
  // loads: 10 11 12 13 10 11; the adds see 0 10 11 12 13 10
  MT_CHECK(m.r[2] == 0u + 10u + 11u + 12u + 13u + 10u);
  MT_CHECK(m.r[0] == 11u && m.i[0] == 0x5042u);

  // A one-instruction body: a store with postmodify through a 3-word buffer,
  // M = -1; then a DAG register store after the loop: DM(0x7010) = I1.
  Machine s = base();
  s.b[1] = 0x7000u; s.l[1] = 3u; s.i[1] = 0x7002u; s.m[5] = static_cast<std::uint32_t>(-1);
  s.r[9] = 0xabcdu;
  put(s, 0x100, do_lce(1, 5));
  put(s, 0x101, t3(Op::dm_store_post, 9, 1, 5));  // I1: 7002 7001 7000 7002 7001 -> 7000
  put(s, 0x102, dag(Op::dag_store_abs, Dag::i, 1, 0x7010u));
  const RunResult rs = lab::v9::run(s, 0x103, 100);
  MT_ERR(rs.error, Error::ok);
  MT_CHECK(rs.steps == 7u && s.i[1] == 0x7000u && s.dm.at(0x7010u) == 0x7000u);
  MT_CHECK(s.dm.at(0x7000u) == 0xabcdu && s.dm.at(0x7001u) == 0xabcdu && s.dm.at(0x7002u) == 0xabcdu);

  // An error at the last instruction of an active loop: I is moved out of the
  // buffer between passes, so the circular postmodify is out of domain; run
  // stops there with the loop still active and the machine unchanged.
  Machine g = base();
  g.b[2] = 0x5000u; g.l[2] = 2u; g.i[2] = 0x5000u; g.m[1] = 1u;
  put(g, 0x100, do_lce(2, 4));
  put(g, 0x101, nop());
  put(g, 0x102, t3(Op::dm_load_post, 4, 2, 1));
  Machine e = g;
  RunResult re = lab::v9::run(e, 0x103, 100);
  MT_ERR(re.error, Error::ok);
  MT_CHECK(e.i[2] == 0x5000u && re.steps == 9u && e.r[4] == 0x10005001u);
  re = lab::v9::run(g, 0x102, 100);  // stop at the first pass's last instruction
  MT_ERR(re.error, Error::ok);
  MT_CHECK(re.steps == 2u && g.loop_stack.size() == 1u);
  g.i[2] = 0x5002u;  // I = B + L: outside the buffer
  const Machine before = g;
  re = lab::v9::run(g, 0x200, 100);
  MT_ERR(re.error, Error::unsupported_state);
  MT_CHECK(re.steps == 0u && re.pc == 0x102u && g == before);
  // a DO loop whose last instruction is Type 15 with L != 0 (relaxed in v0.9)
  Machine t = base();
  t.l[3] = 5u; t.b[3] = 0x1u; t.i[3] = 0x5000u;
  put(t, 0x100, do_lce(1, 2));
  put(t, 0x101, mem(Op::dm_load, 6, 0x10u, 3));
  MT_ERR(lab::v9::run(t, 0x102, 10).error, Error::ok);
  MT_CHECK(t.r[6] == 0x10005010u && t.i[3] == 0x5000u && t.pc == 0x102u);
}

void straight_line() {
  // B0 = 0x5080; L0 = 3; M0 = 2; DM(I0, M0) = R1 x4; DM(0x7024) = I0;
  // I0 = DM(0x5001); DM(0x7020) = B0; M3 = DM(0x50f0); R5 = DM(M3, I0);
  Machine m = base();
  m.r[1] = 0x1111u;
  m.dm[0x5001u] = 0x5010u;
  m.dm[0x50f0u] = static_cast<std::uint32_t>(-0x10);
  std::uint32_t pc = 0x100;
  put(m, pc++, dag(Op::dag_load_imm, Dag::b, 0, 0x5080u));
  put(m, pc++, dag(Op::dag_load_imm, Dag::l, 0, 3u));
  put(m, pc++, dag(Op::dag_load_imm, Dag::m, 0, 2u));
  for (int k = 0; k < 4; ++k) put(m, pc++, t3(Op::dm_store_post, 1, 0, 0));  // 5080 5082 5081 5080 -> 5082
  put(m, pc++, dag(Op::dag_store_abs, Dag::i, 0, 0x7024u));
  put(m, pc++, dag(Op::dag_load_abs, Dag::i, 0, 0x5001u));
  put(m, pc++, dag(Op::dag_store_abs, Dag::b, 0, 0x7020u));
  put(m, pc++, dag(Op::dag_load_abs, Dag::m, 3, 0x50f0u));
  put(m, pc++, t3(Op::dm_load_pre, 5, 0, 3));
  const std::uint32_t end = pc;
  const RunResult r = lab::v9::run(m, end, 100);
  MT_ERR(r.error, Error::ok);
  MT_CHECK(r.steps == end - 0x100u && m.pc == end);
  MT_CHECK(m.dm.at(0x5080u) == 0x1111u && m.dm.at(0x5081u) == 0x1111u && m.dm.at(0x5082u) == 0x1111u);
  MT_CHECK(m.dm.at(0x7024u) == 0x5082u);
  MT_CHECK(m.i[0] == 0x5010u && m.b[0] == 0x5080u && m.l[0] == 3u && m.m[0] == 2u);
  MT_CHECK(m.dm.at(0x7020u) == 0x5080u && m.m[3] == 0xfffffff0u);
  MT_CHECK(m.r[5] == 0x10005000u);
}

void failures_in_programs() {
  // A premodify to an unmapped address -> bad_address, nothing changes.
  Machine m = base();
  m.i[0] = 0x10005000u; m.m[3] = 0x60006004u;
  put(m, 0x100, t3(Op::dm_load_pre, 5, 0, 3));
  const Machine before = m;
  const RunResult r = lab::v9::run(m, 0x101, 10);
  MT_ERR(r.error, Error::bad_address);
  MT_CHECK(r.steps == 0u && m == before);
  // the pc + 1 = 2^24 bound applies to v0.9 ops like every non-branch op
  Machine t = base();
  t.pc = 0xffffffu;
  put(t, 0xffffff, dag(Op::dag_load_imm, Dag::i, 0, 1u));
  const Machine tb = t;
  MT_ERR(lab::v9::step(t), Error::bad_address);
  MT_CHECK(t == tb);
  // a postmodify through I7 in a program -> unsupported_state at that pc
  Machine s = base();
  put(s, 0x100, dag(Op::dag_load_imm, Dag::i, 7, 0x5000u));
  put(s, 0x101, t4(Op::dm_load_post6, 0, 7, 1));
  const RunResult rs = lab::v9::run(s, 0x102, 10);
  MT_ERR(rs.error, Error::unsupported_state);
  MT_CHECK(rs.steps == 1u && rs.pc == 0x101u && s.i[7] == 0x5000u);
  // step limit counts v0.9 ops as single steps
  Machine q = base();
  q.m[0] = 1u; q.i[0] = 0x5000u;
  for (std::uint32_t k = 0; k < 5; ++k) put(q, 0x100 + k, t3(Op::dm_load_post, 0, 0, 0));
  const RunResult rq = lab::v9::run(q, 0x105, 3);
  MT_ERR(rq.error, Error::step_limit);
  MT_CHECK(rq.steps == 3u && q.pc == 0x103u && q.i[0] == 0x5003u);
}

}  // namespace

int main() {
  delay_slots();
  loops();
  straight_line();
  failures_in_programs();
  return finish("machine.v9.seq");
}
