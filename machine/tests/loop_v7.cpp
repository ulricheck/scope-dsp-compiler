// machine.v7.loop: hand-written expectations for DO UNTIL LCE (DOMAIN_V7 §2/§3).
// Bodies of 1, 2, 3 and 5 instructions with counts 1, 2, 3 and 0xFFFF through
// run(); a step-by-step trace; the DO domain checks (end, count, depth, PC
// stack, nesting at exactly the limits and one past); 6-deep nesting; PC stack
// shared with calls; branches in a loop rejected; DO in a delay slot; the end
// of program memory; inconsistent machines; errors at the loop end. Every
// execute() and step() error is checked for bit-identity.
#include "check_v7.hpp"
#include "stub7.hpp"

#include <initializer_list>

using namespace mt7;
using lab::v7::Loop;

namespace {

Error step_atomic(Machine& m, unsigned line) {
  const Machine before = m;
  const Error e = lab::v7::step(m);
  if (e != Error::ok && !(m == before)) {
    std::fprintf(stderr, "FAIL line %u: step changed machine on %s\n", line, name(e));
    ++failures;
  }
  return e;
}
#define STEP(m) step_atomic((m), __LINE__)
#define EXEC(m, i) exec_atomic((m), (i), __LINE__)

Instruction inc(unsigned r) { return ins3(Op::add_i32, r, r, 15); }  // Rr = Rr + R15 (R15 = 1)

Machine blank() {
  Machine m;
  m.r[15] = 1u;
  m.pc = 0x100;
  return m;
}
void put(Machine& m, std::uint32_t at, std::initializer_list<Instruction> code) {
  for (const Instruction& i : code) m.pm[at++] = stub7::word(i);
}

// DO at 0x100 with a body of len increments (R1..R<len>) and count n; stop after it.
void body_case(unsigned len, std::uint32_t n, bool from_reg, unsigned line) {
  Machine m = blank();
  m.r[9] = n;
  put(m, 0x100, {from_reg ? do_lce_r(len, 9) : do_lce(len, n)});
  for (unsigned k = 0; k < len; ++k) put(m, 0x101 + k, {inc(1 + k)});
  const std::uint32_t stop = 0x101 + len;
  const lab::v7::RunResult r = lab::v7::run(m, stop, 1000000);
  bool ok = r.error == Error::ok && r.pc == stop && r.steps == 1u + std::uint64_t{len} * n &&
            m.loop_stack.empty() && m.pc_stack.empty() && m.pending_slots == 0u;
  for (unsigned k = 0; k < len; ++k) ok = ok && m.r[1 + k] == n;
  if (!ok) {
    std::fprintf(stderr, "FAIL line %u: body %u count %u: %s steps %llu pc %x r1 %u\n", line, len, n,
                 name(r.error), static_cast<unsigned long long>(r.steps), r.pc, m.r[1]);
    ++failures;
  }
}

Machine in_loop(std::uint32_t pc, std::uint32_t b, std::uint32_t e, std::uint32_t rem = 2) {
  Machine m = blank();
  m.pc = pc;
  m.pc_stack = {b};
  m.loop_stack = {{e, rem}};
  return m;
}

}  // namespace

int main() {
  // ---- bodies and counts through run() --------------------------------------
  for (unsigned len : {1u, 2u, 3u, 5u})
    for (std::uint32_t n : {1u, 2u, 3u, 7u, 0xFFFFu})
      for (bool reg : {false, true}) body_case(len, n, reg, __LINE__);

  // ---- step-by-step: 2-instruction body, count 2 -----------------------------
  {
    Machine m = blank();
    put(m, 0x100, {do_lce(2, 2), inc(1), inc(2), inc(3)});
    struct S { std::uint32_t pc; std::vector<Loop> loops; std::size_t stack; };
    const S want[] = {{0x101, {{0x102, 2}}, 1}, {0x102, {{0x102, 2}}, 1}, {0x101, {{0x102, 1}}, 1},
                      {0x102, {{0x102, 1}}, 1}, {0x103, {}, 0},          {0x104, {}, 0}};
    m.pc = 0x100;
    for (const S& s : want) {
      MT_ERR(STEP(m), Error::ok);
      MT_CHECK(m.pc == s.pc && m.loop_stack == s.loops && m.pc_stack.size() == s.stack);
      if (s.stack == 1u) MT_CHECK(m.pc_stack.back() == 0x101u);
    }
    MT_CHECK(m.r[1] == 2u && m.r[2] == 2u && m.r[3] == 1u);
  }
  // 1-instruction body: b == e; the loop-back target is the body itself.
  {
    Machine m = blank();
    put(m, 0x100, {do_lce(1, 3), inc(1)});
    m.pc = 0x100;
    MT_ERR(STEP(m), Error::ok);
    const std::vector<Loop> want_loops = {{0x101, 3}};
    MT_CHECK(m.pc == 0x101u && m.loop_stack == want_loops && m.pc_stack == std::vector<std::uint32_t>(1, 0x101));
    for (std::uint32_t rem : {2u, 1u}) {
      MT_ERR(STEP(m), Error::ok);
      MT_CHECK(m.pc == 0x101u && m.loop_stack.back().remaining == rem);
    }
    MT_ERR(STEP(m), Error::ok);
    MT_CHECK(m.pc == 0x102u && m.loop_stack.empty() && m.pc_stack.empty() && m.r[1] == 3u);
  }

  // ---- DO execute(): pushes, no register / status change ---------------------
  {
    Machine m = sentinel_machine();
    m.pc = 0x200;
    Machine want = m;
    want.pc_stack.push_back(0x201);
    want.loop_stack.push_back({0x20A, 5});
    MT_ERR(EXEC(m, do_lce(10, 5)), Error::ok);
    MT_CHECK(m == want);  // pc unchanged by execute()
    m = sentinel_machine();
    m.pc = 0x200;
    m.r[7] = 0xFFFFu;
    want = m;
    want.pc_stack.push_back(0x201);
    want.loop_stack.push_back({0x200 + 0x7FFFFF, 0xFFFF});
    MT_ERR(EXEC(m, do_lce_r(0x7FFFFF, 7)), Error::ok);  // largest forward RELADDR
    MT_CHECK(m == want);
  }
  // end: e <= P and e >= 2^24
  {
    Machine m = blank();
    m.pc = 0x200;
    MT_ERR(EXEC(m, do_lce(0, 1)), Error::unsupported_state);
    MT_ERR(EXEC(m, do_lce(-1, 1)), Error::unsupported_state);
    MT_ERR(EXEC(m, do_lce(-0x800000, 1)), Error::unsupported_state);  // raw 0x800000
    MT_ERR(EXEC(m, do_lce(1, 1)), Error::ok);
    m = blank();
    m.pc = 0xFFFFF0;
    MT_ERR(EXEC(m, do_lce(0xF, 1)), Error::ok);  // e = 0xFFFFFF
    m = blank();
    m.pc = 0xFFFFF0;
    MT_ERR(EXEC(m, do_lce(0x10, 1)), Error::unsupported_state);  // e = 2^24
    MT_ERR(EXEC(m, do_lce(0x7FFFFF, 1)), Error::unsupported_state);
  }
  // count: 1..0xFFFF; 0 and > 0xFFFF from a register are unsupported_state
  {
    Machine m = blank();
    m.pc = 0x200;
    MT_ERR(EXEC(m, do_lce(3, 0)), Error::unsupported_state);
    for (std::uint32_t v : {0u, 0x10000u, 0xFFFFFFFFu, 0x80000000u}) {
      m.r[4] = v;
      MT_ERR(EXEC(m, do_lce_r(3, 4)), Error::unsupported_state);
    }
    for (std::uint32_t v : {1u, 0xFFFFu}) {
      Machine k = m;
      k.r[4] = v;
      MT_ERR(EXEC(k, do_lce_r(3, 4)), Error::ok);
      MT_CHECK(k.loop_stack.back().remaining == v);
    }
  }
  // depth: 5 active -> ok, 6 active -> unsupported_state
  {
    Machine m = blank();
    m.pc = 0x105;
    for (std::uint32_t k = 0; k < 5; ++k) {
      m.pc_stack.push_back(0x100 + k);
      m.loop_stack.push_back({0x200 - 3 * k, 2});
    }
    Machine six = m;
    MT_ERR(EXEC(six, do_lce(3, 2)), Error::ok);
    MT_CHECK(six.loop_stack.size() == 6u && six.pc_stack.size() == 6u);
    six.pc = 0x106;
    MT_ERR(EXEC(six, do_lce(2, 2)), Error::unsupported_state);
  }
  // PC stack: 27 entries -> ok (28 after), 28 -> unsupported_state (shared with calls)
  {
    Machine m = blank();
    m.pc = 0x300;
    m.pc_stack.assign(27, 0x40);
    Machine k = m;
    MT_ERR(EXEC(k, do_lce(2, 2)), Error::ok);
    MT_CHECK(k.pc_stack.size() == 28u);
    m.pc_stack.assign(28, 0x40);
    MT_ERR(EXEC(m, do_lce(2, 2)), Error::unsupported_state);
    m.pc_stack.assign(29, 0x40);
    MT_ERR(EXEC(m, do_lce(2, 2)), Error::unsupported_state);
  }
  // nesting at the limits: outer b_out = 0x101, e_out = 0x120
  {
    const Machine outer = in_loop(0x101, 0x101, 0x120);
    struct C { std::uint32_t p; std::int64_t rel; Error want; };
    const C cases[] = {
        {0x101, 0x1C, Error::ok},                  // P = b_out, e = e_out - 3
        {0x101, 0x1D, Error::unsupported_state},   // e = e_out - 2
        {0x101, 0x1F, Error::unsupported_state},   // e = e_out (same end)
        {0x101, 0x20, Error::unsupported_state},   // e > e_out
        {0x100, 0x1D, Error::unsupported_state},   // P = b_out - 1 (outside the body)
        {0x11C, 0x1, Error::ok},                   // P = e_out - 4, e = e_out - 3
        {0x11D, 0x1, Error::unsupported_state},    // P = e_out - 3: any e > P breaks e <= e_out - 3
        {0x11E, 0x1, Error::unsupported_state},    // P among the last three
        {0x120, 0x1, Error::unsupported_state},    // P = e_out
    };
    for (const C& c : cases) {
      Machine m = outer;
      m.pc = c.p;
      MT_ERR(EXEC(m, do_lce(c.rel, 2)), c.want);
      if (c.want == Error::ok)
        MT_CHECK(m.loop_stack.size() == 2u && m.loop_stack.back().end == c.p + c.rel &&
                 m.pc_stack.back() == c.p + 1u);
    }
    // a 1-instruction outer body cannot hold a DO at all
    Machine m = in_loop(0x101, 0x101, 0x101);
    MT_ERR(EXEC(m, do_lce(1, 2)), Error::unsupported_state);
  }
  // nested loops through run(): outer 3 passes of {DO inner 4 x 1 instr, 3 fillers}
  {
    Machine m = blank();
    put(m, 0x100, {do_lce(5, 3), do_lce(1, 4), inc(1), inc(2), inc(3), inc(4), inc(5)});
    const lab::v7::RunResult r = lab::v7::run(m, 0x106, 1000);
    MT_ERR(r.error, Error::ok);
    MT_CHECK(m.r[1] == 12u && m.r[2] == 3u && m.r[3] == 3u && m.r[4] == 3u && m.r[5] == 0u);
    MT_CHECK(r.steps == 1u + 3u * (1u + 4u + 3u) && m.loop_stack.empty() && m.pc_stack.empty());
    // inner ending at e_out - 2 is rejected at the inner DO
    Machine n = blank();
    put(n, 0x100, {do_lce(4, 3), do_lce(2, 4), inc(1), inc(2), inc(3)});
    const lab::v7::RunResult q = lab::v7::run(n, 0x105, 1000);
    MT_ERR(q.error, Error::unsupported_state);
    MT_CHECK(q.pc == 0x101u && q.steps == 1u && n.loop_stack.size() == 1u);
  }
  // 6-deep nesting, counts 2: the innermost 1-instruction body runs 64 times; a 7th DO fails
  {
    Machine m = blank();
    for (std::uint32_t k = 0; k < 6; ++k) put(m, k, {do_lce(static_cast<std::int64_t>(6 + 3 * (5 - k) - k), 2)});
    put(m, 6, {inc(1)});
    for (std::uint32_t a = 7; a <= 21; ++a) put(m, a, {inc(2)});
    m.pc = 0;
    std::size_t deepest = 0;
    std::uint64_t steps = 0;
    while (m.pc != 22u && steps < 100000u) {
      MT_ERR(STEP(m), Error::ok);
      if (m.loop_stack.size() > deepest) deepest = m.loop_stack.size();
      ++steps;
    }
    MT_CHECK(m.pc == 22u && deepest == 6u && m.r[1] == 64u && m.loop_stack.empty() && m.pc_stack.empty());
    MT_CHECK(m.r[2] == 3u * (2u + 4u + 8u + 16u + 32u));  // 3 fillers per pass of each outer level
    Machine n = blank();
    for (std::uint32_t k = 0; k < 7; ++k) put(n, k, {do_lce(static_cast<std::int64_t>(7 + 3 * (6 - k) - k), 2)});
    n.pc = 0;
    const lab::v7::RunResult r = lab::v7::run(n, 0x1000, 1000);
    MT_ERR(r.error, Error::unsupported_state);
    MT_CHECK(r.pc == 6u && n.loop_stack.size() == 6u);
  }

  // ---- PC stack shared with calls -------------------------------------------
  {
    // main: CALL sub; stop.  sub: DO 2 x {inc}; RTS. The loop pops only its own entry.
    Machine m = blank();
    put(m, 0x100, {call(0x200)});
    put(m, 0x200, {do_lce(1, 2), inc(1), rts()});
    m.pc = 0x100;
    const lab::v7::RunResult r = lab::v7::run(m, 0x101, 100);
    MT_ERR(r.error, Error::ok);
    MT_CHECK(m.r[1] == 2u && r.steps == 5u && m.pc_stack.empty() && m.loop_stack.empty());
    // 27 calls deep: the DO takes entry 28, then the loop exit returns to 27
    Machine k = blank();
    k.pc_stack.assign(27, 0x101);
    put(k, 0x200, {do_lce(1, 2), inc(1)});
    k.pc = 0x200;
    MT_ERR(STEP(k), Error::ok);
    MT_CHECK(k.pc_stack.size() == 28u && k.pc_stack.back() == 0x201u);
    MT_ERR(STEP(k), Error::ok);
    MT_ERR(STEP(k), Error::ok);
    MT_CHECK(k.pc == 0x202u && k.pc_stack == std::vector<std::uint32_t>(27, 0x101));
    // 28 deep: no room for the DO
    k.pc_stack.assign(28, 0x101);
    k.pc = 0x200;
    MT_ERR(STEP(k), Error::unsupported_state);
  }

  // ---- branches with a loop active: unsupported_state ------------------------
  {
    const Instruction comp = ins3(Op::add_f32, 3, 0, 0);  // R0 = sentinel NaN-ish: would fail
    const Instruction br[] = {jump(0x10, false), jump(0x10, true), jump_pc(4), call(0x10), call_pc(2, true),
                              rts(), rts(true), jump_pc6(-3), call_pc6(5, true),
                              jump(0x10, false, Cond::eq), rts(false, Cond::ne),
                              with_compute(jump_pc6(1), comp, false),
                              with_compute(rts(false, Cond::eq), comp, true)};
    for (const Instruction& b : br) {
      Machine m = in_loop(0x105, 0x101, 0x110);
      m.r[0] = 0x7fc00000u;  // NaN: a compute that ran would be unsupported_number
      m.pc_stack.insert(m.pc_stack.begin(), 0x50);  // a call entry below the loop
      m.status.az = true;
      MT_ERR(EXEC(m, b), Error::unsupported_state);
      m.status.az = false;
      MT_ERR(EXEC(m, b), Error::unsupported_state);  // condition never evaluated
      m.status.az = true; m.status.an = true; m.status.af = true;  // LT/GE unknown: still loop rule
      MT_ERR(EXEC(m, b), Error::unsupported_state);
      MT_ERR(STEP(m), Error::bad_address);  // pm empty at 0x105
      m.pm[0x105] = stub7::word(b);
      MT_ERR(STEP(m), Error::unsupported_state);
      // before the loop rule: bad_sequence (in a slot)
      Machine s = m;
      s.pending_slots = 1u + (b.delayed ? 1u : 0u);
      MT_ERR(EXEC(s, b), Error::bad_sequence);
      // and the field / register checks
      Instruction f = b;
      f.count = 1;
      MT_ERR(EXEC(m, f), Error::unsupported);
      if (b.op == Op::jump || b.op == Op::call) {
        f = b;
        f.imm = 1u << 24;
        MT_ERR(EXEC(m, f), Error::unsupported);
      }
      if (b.cop != Op::nop) {
        f = b;
        f.rn = 16;
        MT_ERR(EXEC(m, f), Error::bad_register);
      }
    }
    // the same branches with an empty loop stack behave as in v0.6 (spot checks)
    Machine m = blank();
    m.pc = 0x105;
    MT_ERR(EXEC(m, jump(0x10, false)), Error::ok);
    MT_CHECK(m.pc == 0x10u);
    // a jump in a loop body through run(): stops there
    Machine r = blank();
    put(r, 0x100, {do_lce(3, 4), inc(1), jump(0x100, false), inc(2)});
    const lab::v7::RunResult rr = lab::v7::run(r, 0x104, 100);
    MT_ERR(rr.error, Error::unsupported_state);
    MT_CHECK(rr.pc == 0x102u && rr.steps == 2u && r.r[1] == 1u && r.loop_stack.size() == 1u);
  }

  // ---- DO in a delay slot: bad_sequence --------------------------------------
  {
    for (unsigned slots : {1u, 2u}) {
      Machine m = blank();
      m.pc = 0x200;
      m.pending_slots = slots;
      m.pending_target = 0x300;
      MT_ERR(EXEC(m, do_lce(2, 2)), Error::bad_sequence);
      MT_ERR(EXEC(m, do_lce(0, 0)), Error::bad_sequence);  // before every domain check
      m.r[3] = 0;
      MT_ERR(EXEC(m, do_lce_r(2, 3)), Error::bad_sequence);
      m.loop_stack.assign(6, {0x400, 2});
      m.pc_stack.assign(28, 0x201);
      MT_ERR(EXEC(m, do_lce(2, 2)), Error::bad_sequence);
    }
    Machine m = blank();
    put(m, 0x100, {jump(0x180, true), inc(1), do_lce(2, 2)});
    const lab::v7::RunResult r = lab::v7::run(m, 0x180, 100);
    MT_ERR(r.error, Error::bad_sequence);
    MT_CHECK(r.pc == 0x102u && r.steps == 2u && m.pending_slots == 1u && m.loop_stack.empty());
  }

  // ---- field checks (DOMAIN_V7 §2, main 82f47d9), before bad_sequence -------
  {
    for (unsigned slots : {0u, 1u}) {
      Machine m = blank();
      m.pc = 0x200;
      m.pending_slots = slots;
      auto field = [&](Instruction i, Error want, unsigned line) {
        const Error g = exec_atomic(m, i, line);
        if (g != want) {
          std::fprintf(stderr, "FAIL line %u: got %s want %s\n", line, name(g), name(want));
          ++failures;
        }
      };
      Instruction i = do_lce(2, 0x10000);
      field(i, Error::unsupported, __LINE__);
      i = do_lce(2, 0xFFFFFFFFu);
      field(i, Error::unsupported, __LINE__);
      i = do_lce(2, 2); i.imm = 1u << 24;
      field(i, Error::unsupported, __LINE__);
      i = do_lce_r(2, 3); i.imm = 0xFFFFFFFFu;
      field(i, Error::unsupported, __LINE__);
      i = do_lce(2, 2); i.cond = Cond::eq;
      field(i, Error::unsupported, __LINE__);
      i = do_lce_r(2, 3); i.cond = Cond::gt;
      field(i, Error::unsupported, __LINE__);
      i = do_lce(2, 2); i.delayed = true;
      field(i, Error::unsupported, __LINE__);
      i = do_lce(2, 2); i.cop = Op::add_f32;
      field(i, Error::unsupported, __LINE__);
      i = do_lce_r(2, 3); i.else_compute = true;
      field(i, Error::unsupported, __LINE__);
      i = do_lce(2, 2); i.rx = 1;
      field(i, Error::unsupported, __LINE__);
      i = do_lce(2, 2); i.rx = 99;
      field(i, Error::unsupported, __LINE__);
      i = do_lce_r(2, 3); i.count = 1;
      field(i, Error::unsupported, __LINE__);
      i = do_lce_r(2, 16); i.count = 1;  // unsupported before bad_register
      field(i, Error::unsupported, __LINE__);
      i = do_lce_r(2, 16);
      field(i, Error::bad_register, __LINE__);
      i = do_lce_r(2, 0xFFFFFFFFu);
      field(i, Error::bad_register, __LINE__);
      i = do_lce_r(2, 15);
      field(i, slots ? Error::bad_sequence : Error::ok, __LINE__);
      m.pc_stack.clear(); m.loop_stack.clear();
      // count != 0 on every non-DO op
      for (unsigned op = 0; op < 24; ++op) {
        Instruction k;
        k.op = static_cast<Op>(op);
        k.count = op == 3 ? 0x80000000u : 1u;
        field(k, Error::unsupported, __LINE__);
      }
      // unused register fields on a DO are ignored (O7-5)
      i = do_lce(2, 2); i.rn = 77; i.ry = 99; i.ireg = 12; i.ra = 40; i.rs = 41; i.rxa = 42; i.rya = 43;
      field(i, slots ? Error::bad_sequence : Error::ok, __LINE__);
    }
  }

  // ---- loop end at the top of PM, inconsistent machines, errors at e ---------
  {
    // loop-back from 0xFFFFFF is fine; the exit to 2^24 is bad_address (pc + 1 bound)
    Machine m = blank();
    put(m, 0xFFFFFD, {do_lce(2, 2), inc(1), inc(2)});
    m.pc = 0xFFFFFD;
    for (int k = 0; k < 4; ++k) MT_ERR(STEP(m), Error::ok);
    MT_CHECK(m.pc == 0xFFFFFFu && m.loop_stack.back().remaining == 1u && m.r[2] == 1u);
    MT_ERR(STEP(m), Error::bad_address);
    // DOMAIN_V7 §3 address bound at e = 0xFFFFFF: the loop rule decides first, also for a branch
    Machine j = in_loop(0xFFFFFF, 0xFFFFFE, 0xFFFFFF, 1);
    put(j, 0xFFFFFF, {jump(0x10, false)});
    MT_ERR(STEP(j), Error::bad_address);       // last pass: next pc 2^24, before the branch rule
    j.loop_stack.back().remaining = 2;
    MT_ERR(STEP(j), Error::unsupported_state);  // loop-back: in range, then the branch is rejected
    put(j, 0xFFFFFF, {inc(1)});
    MT_ERR(STEP(j), Error::ok);
    MT_CHECK(j.pc == 0xFFFFFEu && j.loop_stack.back().remaining == 1u);
    j.pc = 0xFFFFFF;
    MT_ERR(STEP(j), Error::bad_address);        // last pass of a plain instruction
    MT_CHECK(j.r[1] == 1u && j.loop_stack.back().remaining == 1u);
    // 1-instruction loop at 0xFFFFFF: every loop-back fine, the exit bad_address
    Machine w = blank();
    put(w, 0xFFFFFE, {do_lce(1, 3), inc(1)});
    w.pc = 0xFFFFFE;
    for (int k = 0; k < 3; ++k) MT_ERR(STEP(w), Error::ok);
    MT_CHECK(w.pc == 0xFFFFFFu && w.r[1] == 2u && w.loop_stack.back().remaining == 1u);
    MT_ERR(STEP(w), Error::bad_address);
    // away from a loop end the v0.4 rule (with the v0.4 branch waiver) is unchanged
    Machine v = in_loop(0xFFFFFF, 0xFFFFF0, 0xFFFFF8, 2);
    put(v, 0xFFFFFF, {jump(0x10, false)});
    MT_ERR(STEP(v), Error::unsupported_state);
    put(v, 0xFFFFFF, {inc(1)});
    MT_ERR(STEP(v), Error::bad_address);
    // loop stack without a PC stack entry: unsupported_state at the end, not before
    Machine n = in_loop(0x105, 0x101, 0x106);
    n.pc_stack.clear();
    put(n, 0x105, {inc(1), inc(2)});
    MT_ERR(STEP(n), Error::ok);
    MT_ERR(STEP(n), Error::unsupported_state);
    n.pc = 0x103;
    MT_ERR(EXEC(n, do_lce(1, 2)), Error::unsupported_state);  // no b_out
    // an error at e leaves remaining and both stacks unchanged
    Machine q = in_loop(0x106, 0x101, 0x106, 3);
    q.r[0] = 0x7fc00000u;
    put(q, 0x106, {ins3(Op::add_f32, 1, 0, 0)});
    MT_ERR(STEP(q), Error::unsupported_number);
    // execute() alone never sequences the loop
    Machine x = in_loop(0x106, 0x101, 0x106, 3);
    const Machine before = x;
    MT_ERR(EXEC(x, nop()), Error::ok);
    MT_CHECK(x == before);
    // remaining 0 (unreachable from a DO) exits like remaining 1
    Machine z = in_loop(0x106, 0x101, 0x106, 0);
    put(z, 0x106, {nop()});
    MT_ERR(STEP(z), Error::ok);
    MT_CHECK(z.pc == 0x107u && z.loop_stack.empty() && z.pc_stack.empty());
    // in a delay slot the loop end is not tested (O7-2)
    Machine s = in_loop(0x106, 0x101, 0x106, 3);
    s.pending_slots = 1;
    s.pending_target = 0x400;
    put(s, 0x106, {nop()});
    MT_ERR(STEP(s), Error::ok);
    MT_CHECK(s.pc == 0x400u && s.loop_stack.back().remaining == 3u && s.pc_stack.size() == 1u);
    // only the innermost loop is tested: at an outer end with an inner loop active, sequential
    Machine o = in_loop(0x106, 0x101, 0x106, 3);
    o.pc_stack.push_back(0x103);
    o.loop_stack.push_back({0x104, 2});
    put(o, 0x106, {nop()});
    MT_ERR(STEP(o), Error::ok);
    MT_CHECK(o.pc == 0x107u && o.loop_stack.size() == 2u);
  }
  return finish("machine.v7.loop");
}
