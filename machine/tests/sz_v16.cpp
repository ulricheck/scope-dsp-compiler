// machine.v16.sz: DOMAIN_V16 §2 (C1) and §3 (F1).
//  - btst_r / btst_i at every p in 0..127 with seeded random x (and 0, ~0): sz = (p > 31 or x[p] = 0)
//    known, sv = (p > 31), ss = 0, no register written, nothing else changed; then IF SZ / IF NOT SZ in
//    every condition field (compute, jump / jump_pc / call / call_pc / rts, jump_pc6 with a compute,
//    call_pc6, ELSE computes, dm_load_post / dm_store_post) follows that sz;
//  - every other shifter op (r and i forms, standalone, conditional, as a branch compute) leaves sz
//    unknown (status.sz = 0, unknown.sz = 1), also when sz was known before; a skipped one leaves it;
//  - reading an unknown sz is unsupported_state with the Machine unchanged, in every condition field;
//    a non-canonical sz is unsupported_state; an op that writes no sz keeps a known sz;
//  - sz / not_sz are not DO UNTIL terminations: do_until -> unsupported, a Loop with such a term ->
//    unsupported_state at e - 2 (step);
//  - btst_r with p < 0 or p > 127 (DOMAIN_V13 F5, ruling R16-1): ok, sv = 1, ss = 0, sz = 1 known;
//  - R16-3: a taken nondelayed IF NOT SZ CALL at 0xFFFFFF: the pc + 1 waiver, then the return-address
//    check (unsupported_state), as with any other true condition.
// argv: seed.
#include "check_v16.hpp"
#include "stub13.hpp"

#include <random>
#include <string>

using namespace mt16;

namespace {
std::mt19937_64 rng;
std::uint32_t u32() { return static_cast<std::uint32_t>(rng()); }
unsigned pick(unsigned n) { return static_cast<unsigned>(rng() % n); }

void random_flags(Machine& m) {
  for (bool Status::* f : fields) {
    const unsigned s = pick(3);
    m.status.*f = s == 1u;
    m.unknown.*f = s == 2u;
  }
}
void set_sz(Machine& m, int s) {  // 0, 1 known; -1 unknown
  m.status.sz = s == 1;
  m.unknown.sz = s < 0;
}
int sz_of(const Machine& m) { return m.unknown.sz ? -1 : (m.status.sz ? 1 : 0); }

// A Machine with a DM region for the B3 forms and a PC stack entry for rts.
Machine base() {
  Machine m = machine();
  m.pc = 0x100u;
  m.regions.push_back({0x2000u, 0x20ffu, true, true});
  for (std::uint32_t a = 0x2000u; a < 0x2010u; ++a) m.dm[a] = 0xabc00000u + a;
  m.i[1] = 0x2004u;
  m.m[2] = 1u;
  m.pc_stack.push_back(0x300u);
  return m;
}

// Every condition field form under cond c. kind indexes the forms.
constexpr unsigned n_forms = 13;
Instruction form(unsigned kind, Cond c) {
  Instruction i;
  i.cond = c;
  switch (kind) {
    case 0: i.op = Op::add_i32; i.rn = 5; i.rx = 6; i.ry = 7; break;                    // conditional compute
    case 1: i.op = Op::lshift_r; i.rn = 5; i.rx = 6; i.ry = 7; break;                   // conditional shifter
    case 2: i.op = Op::jump; i.imm = 0x500u; break;
    case 3: i.op = Op::jump_pc; i.imm = 0x20u; break;
    case 4: i.op = Op::call; i.imm = 0x600u; i.delayed = true; break;
    case 5: i.op = Op::call_pc; i.imm = 0xffffffu & static_cast<std::uint32_t>(-8); break;
    case 6: i.op = Op::rts; break;
    case 7: i.op = Op::jump_pc6; i.imm = 7u; i.cop = Op::add_i32; i.rn = 5; i.rx = 6; i.ry = 7; break;  // B1
    case 8: i.op = Op::call_pc6; i.imm = 3u; break;
    case 9: i.op = Op::jump_pc6; i.imm = 9u; i.cop = Op::add_i32; i.else_compute = true; i.rn = 5; i.rx = 6; i.ry = 7;
            break;
    case 10: i.op = Op::rts; i.cop = Op::bset_r; i.else_compute = true; i.rn = 5; i.rx = 6; i.ry = 7; break;
    case 11: i.op = Op::dm_load_post; i.rn = 5; i.ireg = 1; i.mreg = 2; break;          // B3
    default: i.op = Op::dm_store_post; i.rn = 5; i.ireg = 1; i.mreg = 2; break;         // B3
  }
  return i;
}

// The expected effect of form(kind, c) on base-like m when the condition is `taken`.
// Checks the observable difference (pc, a register, memory, I1) instead of a full model.
void check_form(unsigned kind, Cond c, const Machine& before, const Machine& after, bool taken, Error e) {
  MT16_ERR(e, Error::ok);
  const bool else_form = kind == 9 || kind == 10;
  const bool compute_runs = else_form ? !taken : taken;
  bool ok = true;
  switch (kind) {
    case 0: case 7: case 9:
      ok = (after.r[5] == (compute_runs ? before.r[6] + before.r[7] : before.r[5]));
      if (kind == 7 || kind == 9) ok = ok && after.pc == (taken ? before.pc + (kind == 7 ? 7u : 9u) : before.pc);
      break;
    case 1: ok = compute_runs ? (sz_of(after) == -1) : (after == before); break;
    case 2: ok = after.pc == (taken ? 0x500u : before.pc); break;
    case 3: ok = after.pc == (taken ? before.pc + 0x20u : before.pc); break;
    case 4: ok = taken ? (after.pending_slots == 2u && after.pending_target == 0x600u && after.pc_stack.size() == 2u)
                       : after == before;
            break;
    case 5: ok = after.pc == (taken ? before.pc - 8u : before.pc) && after.pc_stack.size() == (taken ? 2u : 1u); break;
    case 6: ok = after.pc == (taken ? 0x300u : before.pc) && after.pc_stack.size() == (taken ? 0u : 1u); break;
    case 8: ok = after.pc == (taken ? before.pc + 3u : before.pc); break;
    case 10:
      ok = after.pc == (taken ? 0x300u : before.pc) &&
           (compute_runs ? sz_of(after) == -1 : after.r[5] == before.r[5]);
      break;
    case 11: ok = taken ? (after.r[5] == before.dm.at(0x2004u) && after.i[1] == 0x2005u) : after == before; break;
    default: ok = taken ? (after.dm.at(0x2004u) == before.r[5] && after.i[1] == 0x2005u) : after == before; break;
  }
  if (!ok) {
    std::fprintf(stderr, "FAIL form %u cond %u taken %d\n", kind, static_cast<unsigned>(c), taken ? 1 : 0);
    ++failures;
  }
  // The condition reads only sz: the other flags are those the form writes or the old ones.
  if (kind == 0 || kind == 2 || kind == 3 || kind == 11 || kind == 12) MT16_CHECK(sz_of(after) == sz_of(before));
}

// ---- btst at every p, and the readers -----------------------------------------------------
void btst_all(unsigned per_p) {
  for (unsigned p = 0; p < 128; ++p)
    for (unsigned t = 0; t < per_p; ++t) {
      const std::uint32_t x = t == 0 ? 0u : t == 1 ? 0xffffffffu : u32();
      const bool imm = t % 2u == 1u;
      Machine m = base();
      random_flags(m);
      Instruction b;
      b.op = imm ? Op::btst_i : Op::btst_r;
      b.rx = 3;
      if (imm) b.imm = p;  // 0 <= p <= 127: DATAEX = 0 (DOMAIN_V10 §1)
      else b.ry = 4, m.r[4] = p;
      m.r[3] = x;
      if (!imm && pick(4) == 0) b.ry = 3, m.r[3] = p, b.rx = 3;  // Rx = Ry
      const std::uint32_t xv = m.r[b.rx];
      const Machine before = m;
      MT16_ERR(EXEC16(m, b), Error::ok);
      const bool want_sz = p > 31u || ((xv >> p) & 1u) == 0u;
      Machine w = before;
      w.status.sz = want_sz; w.unknown.sz = false;
      w.status.sv = p > 31u; w.unknown.sv = false;
      w.status.ss = false; w.unknown.ss = false;
      if (!(m == w)) {
        std::fprintf(stderr, "FAIL btst p %u x %08x imm %d\n", p, xv, imm ? 1 : 0);
        ++failures;
        continue;
      }
      // Every reader follows the known sz (whatever the other flags are).
      const unsigned kind = pick(n_forms);
      const Cond c = pick(2) ? Cond::sz : Cond::not_sz;
      Instruction r = form(kind, c);
      Machine s = m;
      const Machine sb = s;
      const Error e = EXEC16(s, r);
      check_form(kind, c, sb, s, (c == Cond::sz) == want_sz, e);
    }
}

// Every (form, cond, sz) combination on a fixed base, including an unknown sz.
void readers() {
  for (unsigned kind = 0; kind < n_forms; ++kind)
    for (const Cond c : {Cond::sz, Cond::not_sz})
      for (const int s : {0, 1, -1}) {
        Machine m = base();
        if (pick(2)) random_flags(m);
        set_sz(m, s);
        const Machine before = m;
        const Error e = EXEC16(m, form(kind, c));
        if (s < 0) {
          MT16_ERR(e, Error::unsupported_state);
          MT16_CHECK(m == before);
        } else {
          check_form(kind, c, before, m, (c == Cond::sz) == (s == 1), e);
        }
        // Non-canonical sz (status 1 with unknown 1): unsupported_state before anything else.
        Machine n = base();
        n.status.sz = true; n.unknown.sz = true;
        const Machine nb = n;
        MT16_ERR(EXEC16(n, form(kind, c)), Error::unsupported_state);
        MT16_CHECK(n == nb);
      }
  // A delayed branch pending: bad_sequence (position 3) before the sz read (position 4).
  {
    Machine m = base();
    set_sz(m, -1);
    m.pending_slots = 1; m.pending_target = 0x700u;
    MT16_ERR(EXEC16(m, form(2, Cond::sz)), Error::bad_sequence);
  }
  // Bad register (position 2) before the sz read.
  {
    Machine m = base();
    set_sz(m, -1);
    Instruction i = form(0, Cond::sz);
    i.rx = 16;
    MT16_ERR(EXEC16(m, i), Error::bad_register);
  }
  // A condition on an op that takes none stays unsupported (position 1).
  {
    Machine m = base();
    Instruction i;
    i.op = Op::load_imm; i.rn = 1; i.imm = 5; i.cond = Cond::sz;
    MT16_ERR(EXEC16(m, i), Error::unsupported);
    i.op = Op::modify; i.ireg = 1; i.mreg = 2; i.imm = 0; i.cond = Cond::not_sz;
    MT16_ERR(EXEC16(m, i), Error::unsupported);
    // jump_pc6 with a compute and a condition, delayed: still unsupported (B1 is nondelayed only).
    Instruction j = form(7, Cond::sz);
    j.delayed = true;
    MT16_ERR(EXEC16(m, j), Error::unsupported);
  }
}

// ---- the sz writers other than btst ---------------------------------------------------------
struct W { Op op; bool imm; };
constexpr W writers[] = {
    {Op::lshift_r, false}, {Op::ashift_r, false}, {Op::rot_r, false}, {Op::or_lshift_r, false},
    {Op::or_ashift_r, false}, {Op::bclr_r, false}, {Op::bset_r, false}, {Op::btgl_r, false},
    {Op::fdep_r, false}, {Op::fdep_se_r, false}, {Op::or_fdep_r, false}, {Op::or_fdep_se_r, false},
    {Op::fext_r, false}, {Op::fext_se_r, false},
    {Op::lshift_i, true}, {Op::ashift_i, true}, {Op::rot_i, true}, {Op::or_lshift_i, true},
    {Op::or_ashift_i, true}, {Op::bclr_i, true}, {Op::bset_i, true}, {Op::btgl_i, true},
    {Op::fdep_i, true}, {Op::fdep_se_i, true}, {Op::or_fdep_i, true}, {Op::or_fdep_se_i, true},
    {Op::fext_i, true}, {Op::fext_se_i, true}};
bool field_op(Op op) {
  return (op >= Op::fdep_r && op <= Op::fext_se_r) || (op >= Op::fdep_i && op <= Op::fext_se_i);
}
bool bit_op(Op op) { return (op >= Op::bclr_r && op <= Op::btgl_r) || (op >= Op::bclr_i && op <= Op::btgl_i); }

void writers_unknown(unsigned rounds) {
  std::uint64_t n = 0;
  for (unsigned t = 0; t < rounds; ++t)
    for (const W& w : writers) {
      Machine m = base();
      random_flags(m);
      set_sz(m, static_cast<int>(pick(3)) - 1);
      for (unsigned k = 0; k < 16; ++k) m.r[k] = pick(4) == 0 ? 0u : u32();
      Instruction i;
      i.op = w.op; i.rn = pick(16); i.rx = pick(16); i.ry = pick(16);
      std::uint32_t operand = 0;
      if (field_op(w.op)) {
        const unsigned len = 1u + pick(32), bit = pick(33u - len);
        operand = (len << 6) | bit;
      } else if (bit_op(w.op)) {
        operand = pick(128);
      } else {
        operand = static_cast<std::uint32_t>(static_cast<int>(pick(63)) - 31);
      }
      if (w.imm) i.imm = field_op(w.op) || bit_op(w.op) ? operand : operand & 0xfffu;
      else m.r[i.ry] = operand;
      if (!w.imm && i.ry == i.rx) i.rx = (i.ry + 1u) % 16u;
      // Standalone, conditional (on a known az), or as a branch compute (r forms only).
      const unsigned how = w.imm ? pick(2) : pick(3);
      bool runs = true;
      if (how == 1u) {
        m.unknown.az = false;
        m.status.az = pick(2) != 0;
        i.cond = pick(2) ? Cond::eq : Cond::ne;
        runs = (i.cond == Cond::eq) == m.status.az;
      } else if (how == 2u) {
        Instruction j;
        j.op = Op::jump_pc6; j.imm = 4u; j.cop = i.op; j.rn = i.rn; j.rx = i.rx; j.ry = i.ry;
        i = j;
      }
      const Machine before = m;
      const Error e = EXEC16(m, i);
      MT16_ERR(e, Error::ok);
      if (runs) {
        MT16_CHECK(m.unknown.sz && !m.status.sz);
        ++n;
        // and an sz reader now fails, Machine unchanged
        const Machine after = m;
        MT16_ERR(EXEC16(m, form(pick(n_forms), pick(2) ? Cond::sz : Cond::not_sz)), Error::unsupported_state);
        MT16_CHECK(m == after);
      } else {
        MT16_CHECK(m == before);
      }
      // sv / ss and the result are v0.15's (machine.v16.refine compares the whole Machine).
    }
  MT16_CHECK(n > rounds);
  // ss after any writer stays known 0 (only EXP sets SS) and sv is never made unknown by F1.
}

// btst_r outside 0..127 (F5, R16-1): ok, no register, sv = 1, ss = 0, sz = 1 known.
void btst_outside() {
  for (const std::uint32_t p : {0xffffffffu, 0xffffff80u, 0xffffffe0u, 128u, 256u, 0x80000000u, 0x7fffffffu}) {
    for (const std::uint32_t x : {0u, 0xffffffffu, 0x9e3779b9u}) {
      Machine m = base();
      set_sz(m, static_cast<int>(pick(3)) - 1);
      m.r[3] = x; m.r[4] = p;
      Instruction b;
      b.op = Op::btst_r; b.rx = 3; b.ry = 4;
      const Machine before = m;
      MT16_ERR(EXEC16(m, b), Error::ok);
      Machine w = before;
      w.status.sz = true; w.unknown.sz = false;
      w.status.sv = true; w.unknown.sv = false;
      w.status.ss = false; w.unknown.ss = false;
      MT16_CHECK(m == w);
    }
  }
  // btst_i outside 0..127 (DATA = 0x80..0xff, sign-extended: p < 0): unsupported_number, unchanged.
  Machine m = base();
  Instruction b;
  b.op = Op::btst_i; b.rx = 3; b.imm = 0xfffu;  // p = -1
  const Machine before = m;
  MT16_ERR(EXEC16(m, b), Error::unsupported_number);
  MT16_CHECK(m == before);
}

// R16-3 through execute() (no pc + 1 bound there): at pc = 0xFFFFFF a taken IF NOT SZ CALL fails the
// return-address check (unsupported_state), a taken IF NOT SZ JUMP is ok; the step() side (the R15-5
// waiver) is in machine.v16.switched.
void last_word() {
  for (const int s : {0, 1})
    for (const bool call : {true, false}) {
      Machine m = machine();
      m.pc = 0xffffffu;
      set_sz(m, s);
      Instruction j;
      j.op = call ? Op::call : Op::jump; j.imm = 0x10u; j.cond = Cond::not_sz;
      const Error e = EXEC16(m, j);
      MT16_ERR(e, s == 0 && call ? Error::unsupported_state : Error::ok);
      MT16_CHECK(m.pc == (s == 0 && !call ? 0x10u : 0xffffffu));
    }
}

// Ops that write no sz keep a known sz (one per op class).
void non_writers() {
  std::vector<Instruction> ops;
  {
    Instruction i; i.op = Op::add_i32; i.rn = 1; i.rx = 2; i.ry = 3; ops.push_back(i);
    i.op = Op::mul_ssfr; ops.push_back(i);
    i = {}; i.op = Op::load_imm; i.rn = 1; i.imm = 0; ops.push_back(i);
    i = {}; i.op = Op::comp_i32; i.rx = 2; i.ry = 3; ops.push_back(i);
    i = {}; i.op = Op::dm_load_post; i.rn = 1; i.ireg = 1; i.mreg = 2; ops.push_back(i);
    i = {}; i.op = Op::nop; ops.push_back(i);
    i = {}; i.op = Op::modify; i.ireg = 1; i.mreg = 2; ops.push_back(i);
    i = {}; i.op = Op::jump; i.imm = 0x40u; ops.push_back(i);
  }
  for (const Instruction& i : ops)
    for (const int s : {0, 1}) {
      Machine m = base();
      set_sz(m, s);
      MT16_ERR(EXEC16(m, i), Error::ok);
      MT16_CHECK(sz_of(m) == s);
    }
}

// do_until with sz / not_sz: unsupported. A Loop with such a term: unsupported_state at e - 2.
void until_term() {
  for (const Cond c : {Cond::sz, Cond::not_sz}) {
    Machine m = base();
    m.pc_stack.clear();
    Instruction d;
    d.op = Op::do_until; d.cond = c; d.imm = 5u;
    const Machine before = m;
    MT16_ERR(EXEC16(m, d), Error::unsupported);
    MT16_CHECK(m == before);
    d.cond = Cond::eq;  // control: eq..gt is accepted
    MT16_ERR(EXEC16(m, d), Error::ok);

    for (const int s : {0, 1, -1}) {
      Machine l = machine();
      l.pc = 0x400u;
      l.pc_stack.push_back(0x3fe);
      l.loop_stack.push_back({0x402u, 0u, c, false});
      set_sz(l, s);
      lab::v13::Instruction p;
      p.op = Op::nop;
      l.pm[0x400u] = stub13::word(p);
      const Machine lb = l;
      MT16_ERR(lab::v16::step(l), Error::unsupported_state);
      MT16_CHECK(l == lb);
      // the same loop with term eq: the test runs
      Machine q = lb;
      q.loop_stack.back().term = Cond::eq;
      MT16_ERR(lab::v16::step(q), Error::ok);
    }
  }
}

// x & (1 << n) ? a : b through execute() (the VCV kernel shape of DOMAIN_V16 "Why"):
// BTST R0 BY R1; IF NOT SZ R2 = R3 + R7 (R7 = 0); IF SZ R2 = R4 + R7.
void select_kernel(unsigned count) {
  for (unsigned t = 0; t < count; ++t) {
    Machine m = machine();
    m.r[0] = u32(); m.r[1] = pick(40); m.r[3] = u32(); m.r[4] = u32(); m.r[7] = 0;
    if (pick(3) == 0) set_sz(m, -1);  // unknown before: btst makes it known
    Instruction b; b.op = Op::btst_r; b.rx = 0; b.ry = 1;
    MT16_ERR(EXEC16(m, b), Error::ok);
    MT16_ERR(EXEC16(m, op3(Op::add_i32, 2, 3, 7, Cond::not_sz)), Error::ok);
    MT16_ERR(EXEC16(m, op3(Op::add_i32, 2, 4, 7, Cond::sz)), Error::ok);
    const bool set = m.r[1] < 32u && ((m.r[0] >> m.r[1]) & 1u) != 0u;
    MT16_CHECK(m.r[2] == (set ? m.r[3] : m.r[4]));
  }
}

// step() with the v13 adapter: a btst word, then the flags; an unknown sz from a shifter word.
void step_adapter() {
  Machine m = machine();
  set_sz(m, -1);
  lab::v13::Instruction b;
  b.op = Op::btst_i; b.rx = 0; b.imm = 5u;
  m.r[0] = 0x20u;
  m.pm[0] = stub13::word(b);
  lab::v13::Instruction s;
  s.op = Op::lshift_i; s.rn = 1; s.rx = 0; s.imm = 1u;
  m.pm[1] = stub13::word(s);
  MT16_ERR(lab::v16::step(m), Error::ok);
  MT16_CHECK(sz_of(m) == 0 && m.pc == 1u);
  MT16_ERR(lab::v16::step(m), Error::ok);
  MT16_CHECK(sz_of(m) == -1 && m.pc == 2u && m.r[1] == 0x40u);
  // v13 conditions arrive mapped: IF GE R2 = R0 + R0 with an known an = 0.
  lab::v13::Instruction g;
  g.op = Op::add_i32; g.rn = 2; g.rx = 0; g.ry = 0; g.cond = lab::v13::Cond::ge;
  m.pm[2] = stub13::word(g);
  m.status.an = false; m.unknown.an = false; m.status.az = false; m.unknown.az = false;
  m.status.av = false; m.unknown.av = false; m.status.af = false; m.unknown.af = false;
  MT16_ERR(lab::v16::step(m), Error::ok);
  MT16_CHECK(m.r[2] == 0x40u);
  // A word lab::v13::decode rejects (as it does COND 8 / 24 for now) is that error, Machine unchanged.
  m.pm[3] = stub13::word_error(Error::unsupported);
  const Machine before = m;
  MT16_ERR(lab::v16::step(m), Error::unsupported);
  MT16_CHECK(m == before);
}

}  // namespace

int main(int argc, char** argv) {
  const std::uint64_t seed = argc > 1 ? std::stoull(argv[1]) : 21065u;
  rng.seed(seed);
  btst_all(40);
  readers();
  writers_unknown(400);
  btst_outside();
  non_writers();
  until_term();
  last_word();
  select_kernel(20000);
  step_adapter();
  return finish("machine.v16.sz");
}
