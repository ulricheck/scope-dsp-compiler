// machine.v4.jump: conditional and nondelayed direct jumps (DOMAIN_V4, D-022).
//  - execute() table: 7 conditions x 64 statuses x delayed/nondelayed, against
//    an expectation written out here (not ref_v4), including the
//    coordinator's execute/step split (taken nondelayed: execute sets pc = imm);
//  - step() table: the same grid through the stub decoder, checking pc, slots;
//  - jump in a delay slot -> bad_sequence before the condition (all conds,
//    including statuses where the condition is unsupported_state);
//  - backward loop until step_limit; condition-false loop exit;
//  - taken nondelayed jump whose next two PM words are invalid: ok;
//  - field validation (imm bound, cond on non-jump non-compute, delayed on non-jump).
#include "check_v4.hpp"
#include "stub4.hpp"

using namespace mt4;

namespace {

const Cond conds[7] = {Cond::always, Cond::eq, Cond::ne, Cond::lt, Cond::ge, Cond::le, Cond::gt};

// Expected condition outcome, spelled out per DOMAIN_V3 "Conditions" + D-020:
// 1 taken, 0 false, -1 unsupported_state.
int expect_cond(Cond c, bool az, bool an, bool av, bool af) {
  if (c == Cond::always) return 1;
  if (c == Cond::eq) return az;
  if (c == Cond::ne) return !az;
  if ((az && an) || (!af && av)) return -1;
  if (c == Cond::lt) return an;
  if (c == Cond::ge) return !an;
  if (c == Cond::le) return an || az;
  return !(an || az);  // gt
}

// 64 statuses: all 16 (az, an, av, af) combinations on 4 backgrounds of the
// other 15 bits (none, all, two fixed mixes).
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

void execute_table() {
  unsigned counts[3] = {};
  for (Cond c : conds)
    for (unsigned k = 0; k < 64; ++k)
      for (int db = 0; db < 2; ++db) {
        Machine m = sentinel_machine();
        m.status = status_of(status_k(k));
        const Status& s = m.status;
        const int want = expect_cond(c, s.az, s.an, s.av, s.af);
        Machine before = m;
        const std::uint32_t target = 0x4321u + k;
        const Error e = exec_atomic(m, jump(target, db != 0, c), __LINE__);
        if (want < 0) {
          MT_ERR(e, Error::unsupported_state);
          ++counts[2];
          continue;
        }
        MT_ERR(e, Error::ok);
        if (want == 0) {
          MT_CHECK(m == before);  // false: no change at all, pc unchanged
          ++counts[0];
        } else if (db != 0) {
          before.pending_slots = 2; before.pending_target = target;  // pc unchanged
          MT_CHECK(m == before);
          ++counts[1];
        } else {
          before.pc = target;  // nondelayed taken: execute sets pc = imm
          MT_CHECK(m == before);
          ++counts[1];
        }
      }
  MT_CHECK(counts[0] > 100 && counts[1] > 100 && counts[2] > 50);
}

// step(): program at 0x200: jump; 0x201, 0x202 slot words (load_imm R5/R6);
// 0x203 load_imm R7; target 0x300 load_imm R8.
void step_table() {
  const std::uint64_t w_slot1 = stub4::word(mem(Op::load_imm, 5, 0x55u));
  const std::uint64_t w_slot2 = stub4::word(mem(Op::load_imm, 6, 0x66u));
  const std::uint64_t w_next = stub4::word(mem(Op::load_imm, 7, 0x77u));
  const std::uint64_t w_tgt = stub4::word(mem(Op::load_imm, 8, 0x88u));
  for (Cond c : conds)
    for (unsigned k = 0; k < 64; ++k)
      for (int db = 0; db < 2; ++db) {
        Machine m = sentinel_machine();
        m.status = status_of(status_k(k));
        m.pc = 0x200;
        m.pm[0x200] = stub4::word(jump(0x300, db != 0, c));
        m.pm[0x201] = w_slot1; m.pm[0x202] = w_slot2; m.pm[0x203] = w_next; m.pm[0x300] = w_tgt;
        const Status& s = m.status;
        const int want = expect_cond(c, s.az, s.an, s.av, s.af);
        const Machine m0 = m;
        const Error e = lab::v4::step(m);
        if (want < 0) { MT_ERR(e, Error::unsupported_state); MT_CHECK(m == m0); continue; }
        MT_ERR(e, Error::ok);
        Machine w = m0;
        if (want == 0) {
          w.pc = 0x201;  // false: pc + 1, no slots
          MT_CHECK(m == w);
          // the next two words then run as plain sequential instructions
          MT_ERR(lab::v4::step(m), Error::ok);
          MT_ERR(lab::v4::step(m), Error::ok);
          MT_CHECK(m.pc == 0x203 && m.pending_slots == 0 && m.r[5] == 0x55u && m.r[6] == 0x66u);
        } else if (db != 0) {
          w.pc = 0x201; w.pending_slots = 2; w.pending_target = 0x300;
          MT_CHECK(m == w);
          const lab::v4::RunResult rr = lab::v4::run(m, 0x301, 10);
          MT_ERR(rr.error, Error::ok);
          MT_CHECK(rr.steps == 3 && m.r[5] == 0x55u && m.r[6] == 0x66u && m.r[8] == 0x88u);
          MT_CHECK(m.r[7] == m0.r[7]);
        } else {
          w.pc = 0x300;  // one step, slots never executed
          MT_CHECK(m == w);
          const lab::v4::RunResult rr = lab::v4::run(m, 0x301, 10);
          MT_ERR(rr.error, Error::ok);
          MT_CHECK(rr.steps == 1 && m.r[8] == 0x88u);
          MT_CHECK(m.r[5] == m0.r[5] && m.r[6] == m0.r[6] && m.r[7] == m0.r[7]);
        }
      }
  // Whole-run step counts from 0x200 to stop 0x301 / 0x204 for TRUE.
  for (int db = 0; db < 2; ++db) {
    Machine m = sentinel_machine();
    m.pc = 0x200;
    m.pm[0x200] = stub4::word(jump(0x300, db != 0));
    m.pm[0x201] = w_slot1; m.pm[0x202] = w_slot2; m.pm[0x300] = w_tgt;
    const lab::v4::RunResult rr = lab::v4::run(m, 0x301, 100);
    MT_ERR(rr.error, Error::ok);
    MT_CHECK(rr.steps == (db != 0 ? 4u : 2u) && rr.pc == 0x301u);
  }
}

void delay_slot() {
  // Every condition and every status, in slot 1 and slot 2, delayed and not:
  // bad_sequence even where the condition would be unsupported_state.
  for (Cond c : conds)
    for (unsigned k = 0; k < 64; ++k)
      for (unsigned slots = 1; slots <= 2; ++slots)
        for (int db = 0; db < 2; ++db) {
          Machine m = sentinel_machine();
          m.status = status_of(status_k(k));
          m.pending_slots = slots; m.pending_target = 0x777;
          MT_ERR(exec_atomic(m, jump(0x10, db != 0, c), __LINE__), Error::bad_sequence);
          m.pc = 0x400;
          m.pm[0x400] = stub4::word(jump(0x10, db != 0, c));
          const Machine m0 = m;
          MT_ERR(lab::v4::step(m), Error::bad_sequence);
          MT_CHECK(m == m0);
          const lab::v4::RunResult rr = lab::v4::run(m, 0x999, 5);
          MT_ERR(rr.error, Error::bad_sequence);
          MT_CHECK(rr.steps == 0 && rr.pc == 0x400 && m == m0);
        }
  // Kernel-shaped: delayed jump, then a conditional nondelayed jump in slot 1.
  Machine m = sentinel_machine();
  m.pc = 0x10;
  m.pm[0x10] = stub4::word(jump(0x40));
  m.pm[0x11] = stub4::word(jump(0x50, false, Cond::eq));
  const lab::v4::RunResult rr = lab::v4::run(m, 0x40, 10);
  MT_ERR(rr.error, Error::bad_sequence);
  MT_CHECK(rr.steps == 1 && rr.pc == 0x11 && m.pending_slots == 2);
}

void loops() {
  // Backward unconditional jumps, both kinds, until step_limit.
  for (int db = 0; db < 2; ++db) {
    Machine m = sentinel_machine();
    m.pc = 0x500;
    m.pm[0x500] = stub4::word(mem(Op::load_imm, 1, 1));
    m.pm[0x501] = stub4::word(jump(0x500, db != 0));
    m.pm[0x502] = stub4::word(Instruction{Op::nop});
    m.pm[0x503] = stub4::word(Instruction{Op::nop});
    for (std::uint64_t lim : {0u, 1u, 7u, 1000u}) {
      Machine t = m;
      const lab::v4::RunResult rr = lab::v4::run(t, 0x600, lim);
      MT_ERR(rr.error, Error::step_limit);
      MT_CHECK(rr.steps == lim);
      // nondelayed: period 2 (0x500, 0x501); delayed: period 4.
      const std::uint64_t period = db != 0 ? 4u : 2u;
      static const std::uint32_t seq_nd[2] = {0x500, 0x501};
      static const std::uint32_t seq_db[4] = {0x500, 0x501, 0x502, 0x503};
      MT_CHECK(rr.pc == (db != 0 ? seq_db[lim % period] : seq_nd[lim % period]));
    }
  }
  // Counted loop: R0 += R1 (add_i32) from -3 until az; IF NE JUMP back (nondelayed).
  // 0x600: R0 = R0 + R1;  0x601: IF NE JUMP 0x600;  0x602: R9 = 9;  stop 0x603.
  for (int db = 0; db < 2; ++db) {
    Machine m = sentinel_machine();
    m.r[0] = 0xfffffffdu; m.r[1] = 1u;
    m.pc = 0x600;
    m.pm[0x600] = stub4::word(ins3(Op::add_i32, 0, 0, 1));
    m.pm[0x601] = stub4::word(jump(0x600, db != 0, Cond::ne));
    m.pm[0x602] = stub4::word(mem(Op::load_imm, 9, 9));
    m.pm[0x603] = stub4::word(Instruction{Op::nop});
    m.pm[0x604] = stub4::word(Instruction{Op::nop});
    const lab::v4::RunResult rr = lab::v4::run(m, db != 0 ? 0x605u : 0x603u, 1000);
    MT_ERR(rr.error, Error::ok);
    // nondelayed: 3 iterations x 2 steps + R9 = 9: 7 steps.
    // delayed: two taken iterations of 4 (add, jump, R9=9, nop) + final add, jump, R9, nop, nop.
    MT_CHECK(m.r[0] == 0u && m.r[9] == 9u && m.status.az);
    MT_CHECK(rr.steps == (db != 0 ? 13u : 7u));
  }
}

void suppressed_words() {
  // The two words after a taken nondelayed jump are invalid in every way the
  // stub can express; they must never be decoded or checked.
  const std::uint64_t bad[] = {stub4::word_error(Error::bad_word), stub4::word_error(Error::unsupported),
                               stub4::word_empty(), 0x0001000000000000ULL,
                               stub4::word(jump(0x1, true)), stub4::word(mem(Op::dm_load, 0, 0, 0))};
  for (std::uint64_t w1 : bad)
    for (int missing = 0; missing < 3; ++missing) {
      Machine m = sentinel_machine();
      m.pc = 0x700;
      m.pm[0x700] = stub4::word(jump(0x800, false));
      if (missing != 1) m.pm[0x701] = w1;
      if (missing != 2) m.pm[0x702] = w1;
      m.pm[0x800] = stub4::word(mem(Op::load_imm, 3, 0x3333u));
      const lab::v4::RunResult rr = lab::v4::run(m, 0x801, 10);
      MT_ERR(rr.error, Error::ok);
      MT_CHECK(rr.steps == 2 && m.r[3] == 0x3333u);
    }
  // With the condition false, the next word IS executed and its error shows.
  Machine m = sentinel_machine();
  m.pc = 0x700; m.status.az = false;
  m.pm[0x700] = stub4::word(jump(0x800, false, Cond::eq));
  m.pm[0x701] = stub4::word_error(Error::bad_word);
  const lab::v4::RunResult rr = lab::v4::run(m, 0x801, 10);
  MT_ERR(rr.error, Error::bad_word);
  MT_CHECK(rr.steps == 1 && rr.pc == 0x701);
  // Nondelayed taken jump at the last PM address: pc + 1 bound does not apply.
  Machine e = sentinel_machine();
  e.pc = 0xffffffu;
  e.pm[0xffffffu] = stub4::word(jump(0x10, false));
  MT_ERR(lab::v4::step(e), Error::ok);
  MT_CHECK(e.pc == 0x10u && e.pending_slots == 0u);
  // ...but a false one there needs pc + 1 and gives bad_address, unchanged.
  Machine f = sentinel_machine();
  f.pc = 0xffffffu; f.status.az = false;
  f.pm[0xffffffu] = stub4::word(jump(0x10, false, Cond::eq));
  const Machine f0 = f;
  MT_ERR(lab::v4::step(f), Error::bad_address);
  MT_CHECK(f == f0);
}

void fields() {
  Machine m = sentinel_machine();
  MT_ERR(exec_atomic(m, jump(0x1000000u, false), __LINE__), Error::unsupported);
  MT_ERR(exec_atomic(m, jump(0x1000000u, true, Cond::eq), __LINE__), Error::unsupported);
  MT_ERR(exec_atomic(m, jump(0xffffffu, false), __LINE__), Error::ok);
  MT_CHECK(m.pc == 0xffffffu);
  Instruction bc = jump(0x10, false, static_cast<Cond>(7));
  MT_ERR(exec_atomic(m, bc, __LINE__), Error::unsupported);
  // cond on load/store/nop/load_imm is still unsupported; delayed on a non-jump too.
  for (Op op : {Op::dm_load, Op::dm_store, Op::dm_load_abs, Op::dm_store_abs, Op::load_imm, Op::nop}) {
    Instruction i = mem(op, 1, 0x5000u);
    i.cond = Cond::ne;
    MT_ERR(exec_atomic(m, i, __LINE__), Error::unsupported);
    i.cond = Cond::always; i.delayed = true;
    MT_ERR(exec_atomic(m, i, __LINE__), Error::unsupported);
  }
  Instruction d = ins3(Op::add_f32, 1, 2, 3);
  d.delayed = true;
  MT_ERR(exec_atomic(m, d, __LINE__), Error::unsupported);
  d = mf(Op::mf_mul_add, 1, 0, 4, 2, 8, 12);
  d.delayed = true;
  MT_ERR(exec_atomic(m, d, __LINE__), Error::unsupported);
  // Unknown cond on a jump in a delay slot: unsupported precedes bad_sequence.
  m.pending_slots = 1;
  MT_ERR(exec_atomic(m, bc, __LINE__), Error::unsupported);
  MT_ERR(exec_atomic(m, jump(0x1000000u), __LINE__), Error::unsupported);
}

}  // namespace

int main() {
  execute_table();
  step_table();
  delay_slot();
  loops();
  suppressed_words();
  fields();
  return finish("machine.v4.jump");
}
