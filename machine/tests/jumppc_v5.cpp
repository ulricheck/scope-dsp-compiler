// machine.v5.jumppc: PC-relative jumps (DOMAIN_V5 section 1, D-023).
//  - execute() grid: 7 conditions x 64 statuses x delayed/nondelayed x
//    (jump address P, rel) pairs, including rel 0, +-1, +-2, +-large, the
//    24-bit extremes and the edges giving targets 0, -1, 2^24 - 1 and 2^24.
//    The expectation is written out here (not ref_v5);
//  - the same grid through step() and run(): pc, slots, step counts, and the
//    pc + 1 bound at P = 2^24 - 1;
//  - jump_pc in a delay slot -> bad_sequence before the condition and before
//    the range check;
//  - a false condition with an out-of-range target -> ok, no change;
//  - backward loops (counted, delayed and nondelayed, and to step_limit);
//  - suppressed words after a taken nondelayed jump_pc; field validation.
#include "check_v5.hpp"
#include "stub5.hpp"

#include <vector>

using namespace mt5;

namespace {

constexpr std::int64_t top = std::int64_t{1} << 24;
const Cond conds[7] = {Cond::always, Cond::eq, Cond::ne, Cond::lt, Cond::ge, Cond::le, Cond::gt};

// 1 taken, 0 false, -1 unsupported_state (DOMAIN_V3 "Conditions" + D-020).
int expect_cond(Cond c, const Status& s) {
  if (c == Cond::always) return 1;
  if (c == Cond::eq) return s.az;
  if (c == Cond::ne) return !s.az;
  if ((s.az && s.an) || (!s.af && s.av)) return -1;
  if (c == Cond::lt) return s.an;
  if (c == Cond::ge) return !s.an;
  if (c == Cond::le) return s.an || s.az;
  return !(s.an || s.az);
}

std::uint32_t status_k(unsigned k) {
  const std::uint32_t rel = (1u << 0) | (1u << 2) | (1u << 1) | (1u << 6);  // az an av af
  static const std::uint32_t bg[4] = {0x00000u, 0x7ffffu, 0x2a5a5u, 0x55a5au};
  const unsigned c = k & 15u;
  std::uint32_t m = bg[k >> 4] & ~rel;
  if (c & 1u) m |= 1u << 0;
  if (c & 2u) m |= 1u << 2;
  if (c & 4u) m |= 1u << 1;
  if (c & 8u) m |= 1u << 6;
  return m;
}

struct Case { std::uint32_t p; std::int64_t rel; };
std::vector<Case> cases() {
  const std::uint32_t ps[] = {0x0u, 0x1u, 0x123u, 0x7fffffu, 0x800000u, 0xfffffeu, 0xffffffu};
  std::vector<Case> v;
  for (std::uint32_t p : ps) {
    const std::int64_t P = p;
    const std::int64_t rels[] = {0, 1, -1, 2, -2, 0x1234, -0x1234, 0x7fffff, -0x800000,
                                 -P, -P - 1, top - 1 - P, top - P};
    for (std::int64_t r : rels)
      if (r >= -0x800000 && r <= 0x7fffff) v.push_back({p, r});
  }
  return v;
}

unsigned n_out_false = 0, n_out_taken = 0, n_edge_ok = 0;

void grid() {
  const std::uint64_t w_nop = stub5::word(Instruction{Op::nop});
  for (const Case& cs : cases()) {
    const std::int64_t t = std::int64_t{cs.p} + cs.rel;
    const bool in_range = t >= 0 && t < top;
    if (in_range && (t == 0 || t == top - 1)) ++n_edge_ok;
    for (Cond c : conds)
      for (unsigned k = 0; k < 64; ++k)
        for (int db = 0; db < 2; ++db) {
          const Instruction ins = jump_pc(cs.rel, db != 0, c);
          MT_CHECK(ins.imm < (1u << 24));
          // ---- execute()
          Machine m = sentinel_machine();
          m.status = status_of(status_k(k));
          m.pc = cs.p;
          const int want = expect_cond(c, m.status);
          const Machine before = m;
          const Error e = exec_atomic(m, ins, __LINE__);
          Machine w = before;
          Error we = Error::ok;
          if (want < 0) we = Error::unsupported_state;
          else if (want == 0) { if (!in_range) ++n_out_false; }
          else if (!in_range) { we = Error::unsupported_state; ++n_out_taken; }
          else if (db != 0) { w.pending_slots = 2; w.pending_target = static_cast<std::uint32_t>(t); }
          else w.pc = static_cast<std::uint32_t>(t);
          MT_ERR(e, we);
          MT_CHECK(m == w);
          // ---- step(): jump_pc at P, nops after it
          Machine s = before;
          s.pm[cs.p] = stub5::word(ins);
          if (cs.p + 1u < top) s.pm[cs.p + 1u] = w_nop;
          if (cs.p + 2u < top) s.pm[cs.p + 2u] = w_nop;
          const Machine s0 = s;
          const Error se = lab::v5::step(s);
          const bool nd_taken = want == 1 && db == 0;
          Machine sw = s0;
          Error swe = we;
          if (cs.p == top - 1 && !nd_taken) swe = Error::bad_address;  // pc + 1 bound first
          else if (we == Error::ok) {
            if (want == 0) sw.pc = cs.p + 1u;
            else if (db != 0) { sw.pc = cs.p + 1u; sw.pending_slots = 2; sw.pending_target = static_cast<std::uint32_t>(t); }
            else sw.pc = static_cast<std::uint32_t>(t);
          }
          MT_ERR(se, swe);
          MT_CHECK(s == sw);
          // ---- run() for taken in-range jumps
          if (want != 1 || !in_range || (k & 7u) != 0u) continue;
          Machine r = s0;
          const std::uint32_t target = static_cast<std::uint32_t>(t);
          if (db == 0) {
            if (target != cs.p) {
              const lab::v5::RunResult rr = lab::v5::run(r, target, 5);
              MT_ERR(rr.error, Error::ok);
              MT_CHECK(rr.steps == 1u && rr.pc == target && r.pending_slots == 0u);
            } else {  // JUMP (PC, 0): a one-word loop
              const lab::v5::RunResult rr = lab::v5::run(r, 0x0fffffffu, 4);
              MT_ERR(rr.error, Error::step_limit);
              MT_CHECK(rr.steps == 4u && rr.pc == cs.p && r.pc == cs.p);
            }
          } else if (cs.p + 2u < top && target != cs.p) {
            const lab::v5::RunResult rr = lab::v5::run(r, target, 5);
            MT_ERR(rr.error, Error::ok);
            MT_CHECK(rr.steps == 3u && rr.pc == target && r.pending_slots == 0u);
          } else if (cs.p == top - 2) {
            // slot 1 at 2^24 - 1 has no sequential successor (v0.4 step rule)
            const lab::v5::RunResult rr = lab::v5::run(r, 0x0fffffffu, 5);
            MT_ERR(rr.error, Error::bad_address);
            MT_CHECK(rr.steps == 1u && rr.pc == top - 1 && r.pending_slots == 2u);
          }
        }
  }
  MT_CHECK(n_out_false > 1000 && n_out_taken > 1000 && n_edge_ok >= 8);
}

// Named edge examples (the minimal examples in NOTES_V5.md).
void edges() {
  Machine m = sentinel_machine();
  m.pc = 0;
  MT_ERR(exec_atomic(m, jump_pc(-1, false), __LINE__), Error::unsupported_state);   // target -1
  MT_ERR(exec_atomic(m, jump_pc(-1, true), __LINE__), Error::unsupported_state);
  MT_ERR(exec_atomic(m, jump_pc(0, false), __LINE__), Error::ok);
  MT_CHECK(m.pc == 0u);
  m.pc = 0xffffffu;
  MT_ERR(exec_atomic(m, jump_pc(1, false), __LINE__), Error::unsupported_state);    // target 2^24
  MT_ERR(exec_atomic(m, jump_pc(-0xffffff + 0x800000 - 1, false), __LINE__), Error::ok);
  MT_CHECK(m.pc == 0x7fffffu);
  m.pc = 0x800000u;
  MT_ERR(exec_atomic(m, jump_pc(-0x800000, false), __LINE__), Error::ok);           // target 0
  MT_CHECK(m.pc == 0u);
  m.pc = 0x800000u;
  MT_ERR(exec_atomic(m, jump_pc(0x7fffff, true), __LINE__), Error::ok);             // target 2^24 - 1
  MT_CHECK(m.pc == 0x800000u && m.pending_slots == 2u && m.pending_target == 0xffffffu);
  // raw field 0x800000 is -2^23, 0x7fffff is +2^23 - 1
  m = sentinel_machine();
  m.pc = 0x7fffffu;
  Instruction i = jump_pc(0, false);
  i.imm = 0x800000u;
  MT_ERR(exec_atomic(m, i, __LINE__), Error::unsupported_state);                  // -1
  m.pc = 0x800000u;
  MT_ERR(exec_atomic(m, i, __LINE__), Error::ok);
  MT_CHECK(m.pc == 0u);
  // false condition with an out-of-range target: ok, nothing changes
  for (Cond c : {Cond::eq, Cond::ne, Cond::lt, Cond::ge, Cond::le, Cond::gt})
    for (unsigned k = 0; k < 64; ++k)
      for (int db = 0; db < 2; ++db) {
        Machine f = sentinel_machine();
        f.status = status_of(status_k(k));
        if (expect_cond(c, f.status) != 0) continue;
        f.pc = 0x10;
        const Machine f0 = f;
        MT_ERR(exec_atomic(f, jump_pc(-0x11, db != 0, c), __LINE__), Error::ok);
        MT_CHECK(f == f0);
        f.pc = 0xfffff0u;
        const Machine f1 = f;
        MT_ERR(exec_atomic(f, jump_pc(0x10, db != 0, c), __LINE__), Error::ok);
        MT_CHECK(f == f1);
      }
  // through step: a taken nondelayed out-of-range jump at 2^24 - 1 reports
  // unsupported_state (the pc + 1 bound does not apply), a delayed one bad_address
  Machine s = sentinel_machine();
  s.pc = 0xffffffu;
  s.pm[0xffffffu] = stub5::word(jump_pc(1, false));
  Machine s0 = s;
  MT_ERR(lab::v5::step(s), Error::unsupported_state);
  MT_CHECK(s == s0);
  s.pm[0xffffffu] = stub5::word(jump_pc(1, true));
  s0 = s;
  MT_ERR(lab::v5::step(s), Error::bad_address);
  MT_CHECK(s == s0);
  s.pm[0xffffffu] = stub5::word(jump_pc(-0xff, false));
  MT_ERR(lab::v5::step(s), Error::ok);
  MT_CHECK(s.pc == 0xffff00u && s.pending_slots == 0u);
}

void delay_slots() {
  unsigned n = 0;
  for (Cond c : conds)
    for (unsigned k = 0; k < 64; ++k)
      for (unsigned slots = 1; slots <= 2; ++slots)
        for (int db = 0; db < 2; ++db)
          for (std::int64_t rel : {std::int64_t{0}, std::int64_t{-0x20}, std::int64_t{0x7fffff}}) {
            Machine m = sentinel_machine();
            m.status = status_of(status_k(k));
            m.pc = 0x10;  // rel -0x20 gives target -0x10: out of range, still bad_sequence
            m.pending_slots = slots;
            m.pending_target = 0x777;
            MT_ERR(exec_atomic(m, jump_pc(rel, db != 0, c), __LINE__), Error::bad_sequence);
            // and through step, in slot position
            m.pm[0x10] = stub5::word(jump_pc(rel, db != 0, c));
            const Machine m0 = m;
            MT_ERR(lab::v5::step(m), Error::bad_sequence);
            MT_CHECK(m == m0);
            ++n;
          }
  MT_CHECK(n == 7u * 64u * 2u * 2u * 3u);
  // A delayed jump_pc followed by a jump_pc in its slot, via run.
  Machine m = sentinel_machine();
  m.pc = 0x40;
  m.pm[0x40] = stub5::word(jump_pc(0x10, true));
  m.pm[0x41] = stub5::word(jump_pc(-0x41, false, Cond::eq));  // target -1: still bad_sequence first
  const lab::v5::RunResult rr = lab::v5::run(m, 0x50, 10);
  MT_ERR(rr.error, Error::bad_sequence);
  MT_CHECK(rr.steps == 1u && rr.pc == 0x41u && m.pending_slots == 2u && m.pending_target == 0x50u);
  // rule 1 still precedes bad_sequence: imm >= 2^24 in a slot is unsupported
  Machine u = sentinel_machine();
  u.pending_slots = 1;
  Instruction bad = jump_pc(0, true);
  bad.imm = 1u << 24;
  MT_ERR(exec_atomic(u, bad, __LINE__), Error::unsupported);
}

void loops() {
  const std::uint64_t w_add = stub5::word(ins3(Op::add_i32, 15, 15, 14));
  const std::uint64_t w_cnt = stub5::word(ins3(Op::add_i32, 6, 6, 14));
  const std::uint64_t w_nop = stub5::word(Instruction{Op::nop});
  for (std::uint32_t n = 1; n <= 9; ++n) {
    // nondelayed: 0x400 R15 += R14; 0x401 IF NE JUMP (PC, -1); stop 0x402. 2n steps.
    Machine m = sentinel_machine();
    m.pc = 0x400;
    m.pm[0x400] = w_add;
    m.pm[0x401] = stub5::word(jump_pc(-1, false, Cond::ne));
    m.pm[0x402] = w_nop;
    m.r[15] = 0u - n; m.r[14] = 1u;
    lab::v5::RunResult rr = lab::v5::run(m, 0x402, 1000);
    MT_ERR(rr.error, Error::ok);
    MT_CHECK(rr.steps == 2u * n && m.r[15] == 0u && rr.pc == 0x402u);
    // delayed: 0x500 R15 += R14; 0x501 IF NE JUMP (PC, -1) (DB); 0x502 R6 += R14
    // (slot); 0x503 nop (slot); stop 0x504. 4n steps, the slot runs n times.
    Machine d = sentinel_machine();
    d.pc = 0x500;
    d.pm[0x500] = w_add;
    d.pm[0x501] = stub5::word(jump_pc(-1, true, Cond::ne));
    d.pm[0x502] = w_cnt;
    d.pm[0x503] = w_nop;
    d.r[15] = 0u - n; d.r[14] = 1u; d.r[6] = 0u;
    rr = lab::v5::run(d, 0x504, 1000);
    MT_ERR(rr.error, Error::ok);
    MT_CHECK(rr.steps == 4u * n && d.r[6] == n && d.r[15] == 0u && d.pending_slots == 0u);
    // the same loop cut short: exact pc at each step limit
    for (std::uint64_t lim = 0; lim < 4u * n; ++lim) {
      Machine e = sentinel_machine();
      e.pc = 0x500; e.pm = d.pm; e.r[15] = 0u - n; e.r[14] = 1u; e.r[6] = 0u;
      rr = lab::v5::run(e, 0x504, lim);
      MT_ERR(rr.error, Error::step_limit);
      // positions within one taken iteration: 0x500, 0x501, 0x502, 0x503, then back
      static const std::uint32_t pos[4] = {0x500u, 0x501u, 0x502u, 0x503u};
      MT_CHECK(rr.steps == lim && rr.pc == pos[lim % 4u]);
    }
  }
  // unconditional backward loops to step_limit
  for (std::uint64_t lim : {std::uint64_t{1}, std::uint64_t{7}, std::uint64_t{100}, std::uint64_t{1001}}) {
    Machine m = sentinel_machine();
    m.pc = 0x600;
    m.pm[0x600] = w_nop;
    m.pm[0x601] = w_nop;
    m.pm[0x602] = stub5::word(jump_pc(-2, false));  // 3-word loop
    lab::v5::RunResult rr = lab::v5::run(m, 0x603, lim);
    MT_ERR(rr.error, Error::step_limit);
    MT_CHECK(rr.steps == lim && rr.pc == 0x600u + static_cast<std::uint32_t>(lim % 3u));
    Machine d = sentinel_machine();
    d.pc = 0x700;
    d.pm[0x700] = stub5::word(jump_pc(0, true));  // JUMP (PC, 0) (DB): jump, 2 slots, back
    d.pm[0x701] = w_nop;
    d.pm[0x702] = w_nop;
    rr = lab::v5::run(d, 0x703, lim);
    MT_ERR(rr.error, Error::step_limit);
    MT_CHECK(rr.steps == lim && rr.pc == 0x700u + static_cast<std::uint32_t>(lim % 3u));
    MT_CHECK(d.pending_slots == (lim % 3u == 0u ? 0u : 3u - static_cast<unsigned>(lim % 3u)));
  }
  // A backward jump_pc to address 0 from 0x10 runs; one more below is out of range.
  Machine z = sentinel_machine();
  z.pc = 0x10;
  z.pm[0x10] = stub5::word(jump_pc(-0x10, false));
  z.pm[0x0] = stub5::word(jump_pc(-1, false));
  lab::v5::RunResult rr = lab::v5::run(z, 0x0fffffffu, 10);
  MT_ERR(rr.error, Error::unsupported_state);
  MT_CHECK(rr.steps == 1u && rr.pc == 0u);
}

void suppressed() {
  Machine m = sentinel_machine();
  m.pc = 0x700;
  m.pm[0x700] = stub5::word(jump_pc(0x100, false));
  m.pm[0x701] = stub5::word_error(Error::bad_word);  // never decoded
  m.pm[0x800] = stub5::word(mem(Op::load_imm, 3, 0x3333u));
  const lab::v5::RunResult rr = lab::v5::run(m, 0x801, 10);
  MT_ERR(rr.error, Error::ok);
  MT_CHECK(rr.steps == 2u && m.r[3] == 0x3333u);
}

void fields() {
  Machine m = sentinel_machine();
  Instruction i = jump_pc(0, false);
  for (std::uint32_t imm : {0x1000000u, 0x1ffffffu, 0xffffffffu}) {
    i.imm = imm;
    MT_ERR(exec_atomic(m, i, __LINE__), Error::unsupported);
  }
  i = jump_pc(5, false);
  i.cond = static_cast<Cond>(7);
  MT_ERR(exec_atomic(m, i, __LINE__), Error::unsupported);
  // condition and delayed are accepted on jump_pc; unused register fields are ignored
  i = jump_pc(5, false, Cond::ge);
  i.rn = 99; i.rx = 99; i.ra = 99; i.rs = 99; i.ireg = 99;
  m.status = status_of(0);
  MT_ERR(exec_atomic(m, i, __LINE__), Error::ok);
  MT_CHECK(m.pc == 0x128u);
}

}  // namespace

int main() {
  grid();
  edges();
  delay_slots();
  loops();
  suppressed();
  fields();
  return finish("machine.v5.jumppc");
}
