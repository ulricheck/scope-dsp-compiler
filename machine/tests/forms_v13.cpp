// machine.v13.forms: DOMAIN_V13 B1 (jump_pc6 IF cond with a cop, no ELSE), B2
// (modify) and B3 (conditional dm_load_post / dm_store_post): each condition
// true and false, an indeterminate condition (unknown flag), the error order,
// the "Not lifted" neighbours, and the round 3 rows t3_par, t3_modw and t3_cmov
// (OBS, integration/studio_kit/observed/t3r3-20261229-142157.tsv; probe
// sequences from integration/studio_kit/t3r3/*.s). Hand-derived expectations;
// every execute() goes through EXEC (atomicity on error).
#include "check_v13.hpp"

using namespace mt13;

namespace {

const Cond conds[] = {Cond::eq, Cond::ne, Cond::lt, Cond::ge, Cond::le, Cond::gt};
// A status where `c` is true (t) or false.
Status status_for(Cond c, bool t) {
  Status s{};
  switch (c) {
    case Cond::eq: s.az = t; break;
    case Cond::ne: s.az = !t; break;
    case Cond::lt: s.an = t; break;
    case Cond::ge: s.an = !t; break;
    case Cond::le: s.an = t; break;
    case Cond::gt: s.az = !t; break;
    default: break;
  }
  return s;
}
// An unknown flag set that makes `c` indeterminate.
Status unknown_for(Cond c) {
  Status u{};
  if (c == Cond::eq || c == Cond::ne || c == Cond::gt) u.az = true;
  else u.an = true;
  return u;
}

Instruction jpc6(Cond c, std::uint32_t imm, Op cop = Op::add_i32) {
  Instruction i;
  i.op = Op::jump_pc6; i.cond = c; i.imm = imm; i.cop = cop;
  i.rn = 2; i.rx = 2; i.ry = 3;
  return i;
}

// ---- B1 ---------------------------------------------------------------------
void b1() {
  for (const Cond c : conds) {
    for (const bool t : {true, false}) {
      Machine m = machine();
      m.pc = 0x100;
      m.r[2] = 10; m.r[3] = 1;
      m.status = status_for(c, t);
      m.unknown.mn = true;  // carried
      const Machine before = m;
      MT13_ERR(EXEC(m, jpc6(c, 0x02)), Error::ok);
      if (t) {
        MT13_CHECK(m.r[2] == 11u && m.pc == 0x102u);
        MT13_CHECK(!m.status.az && !m.status.an && m.unknown.mn);  // cop flags: 11 > 0
      } else {
        MT13_CHECK(m == before);  // neither cop nor jump (execute does not advance pc)
      }
      // Backward target, s6 = -1.
      m = before;
      MT13_ERR(EXEC(m, jpc6(c, 0x3f)), Error::ok);
      MT13_CHECK(t ? (m.pc == 0xffu && m.r[2] == 11u) : m == before);
      // Indeterminate: unsupported_state, unchanged.
      m = before;
      m.status = {};
      m.unknown = unknown_for(c);
      MT13_ERR(EXEC(m, jpc6(c, 0x02)), Error::unsupported_state);
    }
  }
  // The condition reads the old status, not the cop's result: EQ true, cop gives a non-zero result.
  {
    Machine m = machine();
    m.pc = 0x10; m.status.az = true;
    m.r[2] = 5; m.r[3] = 0xfffffffbu;  // 5 + -5 = 0 would set az, but EQ is decided before
    MT13_ERR(EXEC(m, jpc6(Cond::ne, 0x04)), Error::ok);
    MT13_CHECK(m.pc == 0x10u && m.r[2] == 5u);  // NE false on the old az = 1
    MT13_ERR(EXEC(m, jpc6(Cond::eq, 0x04)), Error::ok);
    MT13_CHECK(m.pc == 0x14u && m.r[2] == 0u && m.status.az);
  }
  // Error order: true condition with a failing cop -> the cop's error; false -> ok.
  {
    Machine m = machine();
    m.pc = 0x10; m.status.az = true;
    m.r[2] = 0x80000000u; m.r[3] = 0x3f800000u;  // -0 * 1.0: operand outside N0
    Instruction i = jpc6(Cond::eq, 0x04, Op::mul_f32);
    MT13_ERR(EXEC(m, i), Error::unsupported_number);
    m.status.az = false;
    MT13_ERR(EXEC(m, i), Error::ok);
    MT13_CHECK(m.pc == 0x10u && m.r[2] == 0x80000000u);
    // Target out of range when true: unsupported_state (after the cop), nothing changed.
    m = machine();
    m.pc = 0x1; m.status.az = true;
    MT13_ERR(EXEC(m, jpc6(Cond::eq, 0x3e)), Error::unsupported_state);  // 1 - 2 < 0
    m.status.az = false;
    MT13_ERR(EXEC(m, jpc6(Cond::eq, 0x3e)), Error::ok);
    // Carry-in op with AC unknown: unsupported_state only when the cop runs (O12-1).
    m = machine();
    m.pc = 0x10; m.status.az = true; m.unknown.ac = true;
    MT13_ERR(EXEC(m, jpc6(Cond::eq, 0x02, Op::add_ci_i32)), Error::unsupported_state);
    m.status.az = false;
    MT13_ERR(EXEC(m, jpc6(Cond::eq, 0x02, Op::add_ci_i32)), Error::ok);
    // Bad cop register: bad_register before the condition.
    Instruction b = jpc6(Cond::eq, 0x02);
    b.rn = 16;
    MT13_ERR(EXEC(m, b), Error::bad_register);
    // In a delay slot: bad_sequence; inside a loop: unsupported_state.
    m = machine();
    m.pending_slots = 1; m.pending_target = 0x40;
    MT13_ERR(EXEC(m, jpc6(Cond::eq, 0x02)), Error::bad_sequence);
    m = machine();
    m.loop_stack.push_back({0x20, 2});
    m.pc_stack.push_back(0x5);
    MT13_ERR(EXEC(m, jpc6(Cond::eq, 0x02)), Error::unsupported_state);
  }
  // Not lifted: call_pc6 / rts with this combination, jump_pc6 delayed; the ELSE and TRUE forms as v0.6.
  {
    Machine m = machine();
    m.pc = 0x10;
    m.pc_stack.push_back(0x30);
    Instruction i = jpc6(Cond::eq, 0x02);
    i.op = Op::call_pc6;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i.op = Op::rts; i.imm = 0;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = jpc6(Cond::eq, 0x02);
    i.delayed = true;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = jpc6(Cond::eq, 0x02);
    i.else_compute = true;  // ELSE: compute when false
    m.status.az = false;
    m.r[2] = 10; m.r[3] = 1;
    MT13_ERR(EXEC(m, i), Error::ok);
    MT13_CHECK(m.r[2] == 11u && m.pc == 0x10u);
    i = jpc6(Cond::always, 0x02);
    MT13_ERR(EXEC(m, i), Error::ok);
    MT13_CHECK(m.r[2] == 12u && m.pc == 0x12u);
    i.else_compute = true;  // ELSE with TRUE: unsupported (v0.6)
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = jpc6(Cond::eq, 0x02, Op::lshift_i);  // *_i never a cop
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = jpc6(Cond::eq, 0x02, Op::modify);  // modify is not a compute
    MT13_ERR(EXEC(m, i), Error::unsupported);
  }
  // OBS t3_par: R2 = 10; R3 = 1; R4 = 100; COMP(R0, R1); IF EQ JUMP (PC, 2), R2 = R2 + R3;
  // R2 = R2 + R4; t: ... Rows eq_false (1, 2) -> 110 (0x6e), eq_true (3, 3) -> 11 (0x0b).
  for (const auto& row : {std::array<std::uint32_t, 3>{1u, 2u, 0x6eu}, std::array<std::uint32_t, 3>{3u, 3u, 0x0bu}}) {
    Machine m = machine(lab::v13::mode1_default);
    m.r[0] = row[0]; m.r[1] = row[1];
    Instruction l2; l2.op = Op::load_imm; l2.rn = 2; l2.imm = 10;
    Instruction l3 = l2; l3.rn = 3; l3.imm = 1;
    Instruction l4 = l2; l4.rn = 4; l4.imm = 100;
    load(m, 0x200, {l2, l3, l4, op3(Op::comp_i32, 0, 0, 1), jpc6(Cond::eq, 2), op3(Op::add_i32, 2, 2, 4), nop()});
    m.pc = 0x200;
    const RunResult r = lab::v13::run(m, 0x206, 100);
    MT13_ERR(r.error, Error::ok);
    MT13_CHECK(m.r[2] == row[2]);
    MT13_CHECK(r.steps == (row[2] == 0x0bu ? 5u : 6u));
  }
  // step(): indeterminate condition -> unsupported_state, Machine unchanged (pc too).
  {
    Machine m = machine();
    load(m, 0x10, {jpc6(Cond::eq, 2)});
    m.pc = 0x10; m.unknown.az = true;
    const Machine before = m;
    MT13_ERR(lab::v13::step(m), Error::unsupported_state);
    MT13_CHECK(m == before);
    m.unknown.az = false;
    MT13_ERR(lab::v13::step(m), Error::ok);
    MT13_CHECK(m.pc == 0x11u && m.r[2] == before.r[2]);
  }
}

// ---- B2 ---------------------------------------------------------------------
Instruction modify(unsigned a, unsigned b) {
  Instruction i;
  i.op = Op::modify; i.ireg = a; i.mreg = b;
  return i;
}
void b2() {
  // OBS t3_modw rows (off, m, len) -> I - B after the first and the second MODIFY.
  struct Row { const char* tag; std::uint32_t off, mv, len, o1, o2; };
  const Row rows[] = {
      {"wrap_up", 3u, 1u, 4u, 0u, 1u},           {"wrap_down", 0u, 0xffffffffu, 4u, 3u, 2u},
      {"inside", 1u, 1u, 4u, 2u, 3u},            {"linear", 0u, 1u, 0u, 1u, 2u},
      {"m3", 2u, 0xfffffffdu, 4u, 3u, 0u},       {"m_eq_l", 1u, 4u, 4u, 1u, 1u},
  };
  for (const Row& r : rows) {
    for (unsigned a = 0; a < 7; ++a) {
      Machine m = machine(lab::v13::mode1_default);
      const std::uint32_t B = 0x7f00u;
      m.b[a] = B; m.i[a] = B + r.off; m.l[a] = r.len;
      const unsigned b = (a + 3u) % 8u;
      m.m[b] = r.mv;
      m.unknown.az = true;  // flags untouched
      m.status.mvs = true;
      Machine want = m;
      MT13_ERR(EXEC(m, modify(a, b)), Error::ok);
      want.i[a] = B + r.o1;
      if (!(m == want)) {
        std::fprintf(stderr, "FAIL %s a=%u: I - B = %u want %u\n", r.tag, a, m.i[a] - B, r.o1);
        ++failures;
      }
      MT13_ERR(EXEC(m, modify(a, b)), Error::ok);
      want.i[a] = B + r.o2;
      if (!(m == want)) {
        std::fprintf(stderr, "FAIL %s a=%u second: I - B = %u want %u\n", r.tag, a, m.i[a] - B, r.o2);
        ++failures;
      }
    }
  }
  // L = 0: modulo 2^32 both ways; no memory access (no regions at all).
  {
    Machine m = machine();
    m.i[2] = 0xffffffffu; m.m[5] = 1u;
    MT13_ERR(EXEC(m, modify(2, 5)), Error::ok);
    MT13_CHECK(m.i[2] == 0u);
    m.m[5] = 0xfffffffeu;
    MT13_ERR(EXEC(m, modify(2, 5)), Error::ok);
    MT13_CHECK(m.i[2] == 0xfffffffeu && m.dm.empty());
  }
  // Domain (DOMAIN_V9 §3 with L9): M = L stays, M = -L and |M| > L unsupported_state, I outside.
  {
    Machine m = machine();
    m.b[1] = 0x1000u; m.l[1] = 4u; m.i[1] = 0x1003u;
    m.m[0] = 4u;
    MT13_ERR(EXEC(m, modify(1, 0)), Error::ok);
    MT13_CHECK(m.i[1] == 0x1003u);
    for (const std::uint32_t bad : {0xfffffffcu, 5u, 0xfffffffbu}) {
      m.m[0] = bad;
      MT13_ERR(EXEC(m, modify(1, 0)), Error::unsupported_state);
    }
    m.m[0] = 1u;
    m.i[1] = 0x1004u;  // outside [B, B + L)
    MT13_ERR(EXEC(m, modify(1, 0)), Error::unsupported_state);
    m.i[1] = 0x1000u; m.l[1] = 0x80000000u;  // L > 2^31 - 1
    MT13_ERR(EXEC(m, modify(1, 0)), Error::unsupported_state);
    m.l[1] = 3u; m.m[0] = 3u;  // M = L = 3
    MT13_ERR(EXEC(m, modify(1, 0)), Error::ok);
    MT13_CHECK(m.i[1] == 0x1000u);
  }
  // I7 (HV-cb7): unsupported_state, also with L7 = 0.
  {
    Machine m = machine();
    m.m[1] = 1u;
    MT13_ERR(EXEC(m, modify(7, 1)), Error::unsupported_state);
    m.b[7] = 0xffffffffu;
    MT13_ERR(EXEC(m, modify(7, 1)), Error::unsupported_state);
  }
  // Fields: ireg / mreg > 7 bad_register; cond, cop, else, delayed, count, dag unsupported.
  {
    Machine m = machine();
    MT13_ERR(EXEC(m, modify(8, 0)), Error::bad_register);
    MT13_ERR(EXEC(m, modify(0, 8)), Error::bad_register);
    MT13_ERR(EXEC(m, modify(7, 8)), Error::bad_register);  // bad_register before I7
    Instruction i = modify(0, 0);
    i.cond = Cond::eq;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = modify(0, 0); i.cop = Op::add_i32;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = modify(0, 0); i.delayed = true;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = modify(0, 0); i.count = 1;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = modify(0, 0); i.dag = Dag::m;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    i = modify(0, 0); i.else_compute = true;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    // Unused register fields and imm are ignored (O9-1; NOTES_V13.md A13-6).
    i = modify(0, 1); i.rn = 15; i.rx = 99; i.imm = 0x123u;
    m.m[1] = 2u;
    MT13_ERR(EXEC(m, i), Error::ok);
    MT13_CHECK(m.i[0] == 2u);
    // In a delay slot and in a loop body: allowed (non-branch op).
    m.pending_slots = 1; m.pending_target = 0x40;
    MT13_ERR(EXEC(m, modify(0, 1)), Error::ok);
    MT13_CHECK(m.i[0] == 4u);
    // Non-canonical / bad MODE1 first.
    m.status.az = m.unknown.az = true;
    MT13_ERR(EXEC(m, modify(0, 1)), Error::unsupported_state);
  }
}

// ---- B3 ---------------------------------------------------------------------
Instruction post(Op op, Cond c, unsigned rn, unsigned a, unsigned b) {
  Instruction i;
  i.op = op; i.cond = c; i.rn = rn; i.ireg = a; i.mreg = b;
  return i;
}
void b3() {
  for (const Cond c : conds) {
    for (const bool load : {true, false}) {
      const Op op = load ? Op::dm_load_post : Op::dm_store_post;
      for (const bool t : {true, false}) {
        Machine m = machine();
        m.regions.push_back({0x2000u, 0x20ffu, true, true});
        for (std::uint32_t k = 0; k < 8; ++k) m.dm[0x2000u + k] = 100u + k;
        m.b[1] = 0x2000u; m.i[1] = 0x2003u; m.l[1] = 4u; m.m[1] = 1u;  // L != 0 (HYP, HV-condL)
        m.r[5] = 77u;
        m.status = status_for(c, t);
        m.unknown.sv = true;
        Machine want = m;
        MT13_ERR(EXEC(m, post(op, c, 5, 1, 1)), Error::ok);
        if (t) {
          if (load) want.r[5] = 103u; else want.dm[0x2003u] = 77u;
          want.i[1] = 0x2000u;  // wrap
        }
        MT13_CHECK(m == want);
        // Indeterminate: unsupported_state, unchanged.
        m = want;
        m.status = {};
        m.unknown = unknown_for(c);
        MT13_ERR(EXEC(m, post(op, c, 5, 1, 1)), Error::unsupported_state);
        // False: no DAG check, no access check (I7, M = -L, unreadable / missing word).
        if (!t) {
          for (int k = 0; k < 4; ++k) {
            Machine f = machine();
            f.status = status_for(c, false);
            unsigned a = 1;
            if (k == 0) a = 7;
            if (k == 1) { f.b[1] = 0x2000u; f.i[1] = 0x2000u; f.l[1] = 4u; f.m[1] = 0xfffffffcu; }
            if (k == 2) f.regions.push_back({0x0u, 0xffffu, false, false});
            if (k == 3) { f.i[1] = 0x5000u; f.l[1] = 4u; f.b[1] = 0x2000u; }
            const Machine before = f;
            MT13_ERR(EXEC(f, post(op, c, 5, a, 1)), Error::ok);
            MT13_CHECK(f == before);
            // The same machine with a true condition fails the DAG / access check.
            f.status = status_for(c, true);
            MT13_ERR(EXEC(f, post(op, c, 5, a, 1)),
                     k == 2 ? Error::bad_address : Error::unsupported_state);
          }
        }
      }
    }
  }
  // Errors before the condition: bad_register, unsupported fields.
  {
    Machine m = machine();
    m.status.az = false;
    MT13_ERR(EXEC(m, post(Op::dm_load_post, Cond::eq, 16, 1, 1)), Error::bad_register);
    MT13_ERR(EXEC(m, post(Op::dm_load_post, Cond::eq, 1, 8, 1)), Error::bad_register);
    Instruction i = post(Op::dm_load_post, Cond::eq, 1, 1, 1);
    i.cop = Op::add_i32;
    MT13_ERR(EXEC(m, i), Error::unsupported);
    // Not lifted: premodify Type 3 and every Type 4 form with a condition.
    for (const Op op : {Op::dm_load_pre, Op::dm_store_pre, Op::dm_load_post6, Op::dm_store_post6, Op::dm_load_pre6,
                        Op::dm_store_pre6, Op::dm_load, Op::dm_store, Op::dag_load_imm}) {
      i = post(op, Cond::eq, 1, 1, 1);
      if (op == Op::dag_load_imm) i.dag = Dag::i;
      MT13_ERR(EXEC(m, i), Error::unsupported);
    }
  }
  // OBS t3_cmov rows: (a, b, off) -> R5, I - B after the load, after the store, words B+off..B+off+2.
  struct Row { const char* tag; std::uint32_t a, b, off; std::uint32_t out[6]; };
  const Row rows[] = {
      {"f_2", 1u, 2u, 2u, {0x4du, 2u, 2u, 0x66u, 0x67u, 0x68u}},
      {"t_2", 3u, 3u, 2u, {0x66u, 3u, 4u, 0x66u, 0x37u, 0x68u}},
      {"f_5", 1u, 2u, 5u, {0x4du, 5u, 5u, 0x69u, 0x6au, 0x6bu}},
      {"t_5", 3u, 3u, 5u, {0x69u, 6u, 7u, 0x69u, 0x37u, 0x6bu}},
      {"t_offneg", 3u, 3u, 0u, {0x64u, 1u, 2u, 0x64u, 0x37u, 0x66u}},   // off clamped to 0
      {"t_offbig", 3u, 3u, 5u, {0x69u, 6u, 7u, 0x69u, 0x37u, 0x6bu}},   // off clamped to 5
  };
  for (const Row& r : rows) {
    Machine m = machine(lab::v13::mode1_default);
    const std::uint32_t B = 0x3000u;
    m.regions.push_back({B, B + 31u, true, true});
    for (std::uint32_t k = 0; k < 8; ++k) m.dm[B + k] = 100u + k;
    m.b[1] = B; m.i[1] = B + r.off; m.l[1] = 0u; m.m[1] = 1u;
    m.r[0] = r.a; m.r[1] = r.b; m.r[5] = 77u; m.r[9] = 55u;
    MT13_ERR(EXEC(m, op3(Op::comp_i32, 0, 0, 1)), Error::ok);
    MT13_ERR(EXEC(m, post(Op::dm_load_post, Cond::eq, 5, 1, 1)), Error::ok);
    const std::uint32_t after_load = m.i[1] - B;
    MT13_ERR(EXEC(m, op3(Op::comp_i32, 0, 0, 1)), Error::ok);
    MT13_ERR(EXEC(m, post(Op::dm_store_post, Cond::eq, 9, 1, 1)), Error::ok);
    const std::uint32_t after_store = m.i[1] - B;
    const std::uint32_t got[6] = {m.r[5], after_load, after_store, m.dm[B + r.off], m.dm[B + r.off + 1u],
                                  m.dm[B + r.off + 2u]};
    for (unsigned k = 0; k < 6; ++k)
      if (got[k] != r.out[k]) {
        std::fprintf(stderr, "FAIL t3_cmov %s out%u: %08x row %08x\n", r.tag, k, got[k], r.out[k]);
        ++failures;
      }
  }
  // Through step(): a false condition advances pc only; indeterminate leaves the Machine as it was.
  {
    Machine m = machine();
    load(m, 0x40, {post(Op::dm_load_post, Cond::lt, 5, 7, 1)});
    m.pc = 0x40;
    Machine before = m;
    MT13_ERR(lab::v13::step(m), Error::ok);
    before.pc = 0x41;
    MT13_CHECK(m == before);
    m.pc = 0x40; m.unknown.an = true;
    before = m;
    MT13_ERR(lab::v13::step(m), Error::unsupported_state);
    MT13_CHECK(m == before);
    m.unknown.an = false; m.status.an = true;  // true: I7 -> unsupported_state
    MT13_ERR(lab::v13::step(m), Error::unsupported_state);
  }
}

}  // namespace

int main() {
  b1();
  b2();
  b3();
  return finish("machine.v13.forms");
}
