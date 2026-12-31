// machine.v17.settle: the DOMAIN_V17 §3 settling rule through execute(), for every lab::v17::Op.
// For each op a valid instance (it returns ok on a Machine with mode1_settling = false) is run with
// mode1_settling = true:
//  - a safe form (the test's own list, written from DOMAIN_V17 §3, not from execute_v17.cpp): the same
//    result as without the flag, and the flag cleared;
//  - every other form: unsupported_state, Machine bit-identical (the flag stays set);
//  - the same with a false condition where the op takes one (a skipped safe form clears the flag, a
//    skipped unsafe form is still refused) and with a condition reading unknown flags;
//  - the error positions of NOTES_V17.md R17-1: an unknown op / bad field (unsupported) and bad_register
//    before the settling check, bad_sequence of a branch / DO in a delay slot before it; the settling
//    instruction's own later errors (bad_address) leave the flag set;
//  - after the settling instruction, an unsafe form runs normally.
#include "check_v17.hpp"

using namespace mt17;

namespace {

constexpr int n_ops = static_cast<int>(Op::bit_clr_mode1) + 1;
Op op_at(int k) { return static_cast<Op>(k); }

// DOMAIN_V17 §3 safe forms.
bool safe(Op op) {
  switch (op) {
    case Op::nop: case Op::load_imm:
    // integer ALU add_i32 ... clip_i32
    case Op::add_i32: case Op::sub_i32: case Op::add_ci_i32: case Op::sub_ci_i32: case Op::pass_i32:
    case Op::comp_i32: case Op::and_i32: case Op::or_i32: case Op::xor_i32: case Op::not_i32:
    case Op::min_i32: case Op::max_i32: case Op::clip_i32:
    // shifter forms
    case Op::lshift_r: case Op::ashift_r: case Op::rot_r: case Op::or_lshift_r: case Op::or_ashift_r:
    case Op::bclr_r: case Op::bset_r: case Op::btgl_r: case Op::btst_r: case Op::fdep_r: case Op::fdep_se_r:
    case Op::or_fdep_r: case Op::or_fdep_se_r: case Op::fext_r: case Op::fext_se_r:
    case Op::lshift_i: case Op::ashift_i: case Op::rot_i: case Op::or_lshift_i: case Op::or_ashift_i:
    case Op::bclr_i: case Op::bset_i: case Op::btgl_i: case Op::btst_i: case Op::fdep_i: case Op::fdep_se_i:
    case Op::or_fdep_i: case Op::or_fdep_se_i: case Op::fext_i: case Op::fext_se_i:
    // dm_load* / dm_store*
    case Op::dm_load: case Op::dm_store: case Op::dm_load_abs: case Op::dm_store_abs:
    case Op::dm_load_post: case Op::dm_store_post: case Op::dm_load_pre: case Op::dm_store_pre:
    case Op::dm_load_post6: case Op::dm_store_post6: case Op::dm_load_pre6: case Op::dm_store_pre6:
    // DAG forms and modify
    case Op::dag_load_imm: case Op::dag_load_abs: case Op::dag_store_abs: case Op::modify:
      return true;
    default:
      return false;
  }
}

bool between(Op op, Op a, Op b) { return static_cast<int>(op) >= static_cast<int>(a) && static_cast<int>(op) <= static_cast<int>(b); }
bool takes_compute_cond(Op op) {  // standalone computes take IF c (the v0.8 / v0.10 sets)
  return op == Op::mul_f32 || op == Op::mul_ssfr || op == Op::add_f32 || op == Op::sub_f32 || op == Op::pass_f32 ||
         op == Op::comp_f32 || op == Op::add_i32 || between(op, Op::mf_mul_add, Op::addsub_f32) ||
         op == Op::mf_mul_addsub || between(op, Op::sub_i32, Op::float_by_i32) || between(op, Op::lshift_r, Op::fext_se_i);
}
bool is_branch(Op op) {
  return op == Op::jump || op == Op::jump_pc || op == Op::call || op == Op::call_pc || op == Op::rts ||
         op == Op::jump_pc6 || op == Op::call_pc6;
}

// A valid instance of op on m (ok with mode1_settling = false).
Instruction instance(Op op, Machine& m) {
  m = machine();
  m.pc = 0x100u;
  m.r[2] = 0x40000000u;  // 2.0f
  m.r[3] = 0x3f800000u;  // 1.0f
  m.r[4] = 3u;           // a small integer (shift / bit position / count)
  m.i[0] = 0x2000u; m.m[0] = 1u; m.l[0] = 0u; m.b[0] = 0u;
  for (std::uint32_t a = 0x2000u; a < 0x2010u; ++a) m.dm[a] = 0x3f800000u;
  m.dm[0x2008u] = pulsar2 | rnd32;
  Instruction i = op3(op, 1, 2, 3);
  if (between(op, Op::lshift_r, Op::fext_se_r)) i.ry = 4;
  if (op == Op::fdep_r || op == Op::fdep_se_r || op == Op::or_fdep_r || op == Op::or_fdep_se_r ||
      op == Op::fext_r || op == Op::fext_se_r)
    m.r[4] = (8u << 6) | 4u;
  if (between(op, Op::lshift_i, Op::fext_se_i)) {
    i.ry = 0;
    i.imm = (op == Op::fdep_i || op == Op::fdep_se_i || op == Op::or_fdep_i || op == Op::or_fdep_se_i ||
             op == Op::fext_i || op == Op::fext_se_i) ? ((8u << 6) | 4u) : 3u;
  }
  if (op == Op::btst_r || op == Op::btst_i) i.rn = 0;
  switch (op) {
    case Op::fix_by_f32: case Op::trunc_by_f32: case Op::float_by_i32: m.r[3] = 0u; break;
    case Op::mul_ssfr: m.r[3] = 0x40000000u; break;
    case Op::dm_load: case Op::dm_store: i.ireg = 0; i.imm = 1u; break;
    case Op::dm_load_abs: case Op::dm_store_abs: i.imm = 0x2001u; break;
    case Op::load_imm: i.imm = 0x12345678u; break;
    case Op::jump: case Op::call: i.imm = 0x200u; break;
    case Op::jump_pc: case Op::call_pc: i.imm = 8u; break;
    case Op::jump_pc6: case Op::call_pc6: i.imm = 8u; break;
    case Op::rts: m.pc_stack.push_back(0x300u); i.rn = i.rx = i.ry = 0; break;
    case Op::mf_mul_add: case Op::mf_mul_sub: case Op::mf_mul_addsub: case Op::addsub_f32:
      i.rn = 1; i.ra = 5; i.rs = 6; i.rx = 2; i.ry = 4; i.rxa = 8; i.rya = 12;
      m.r[4] = 0x3f800000u; m.r[8] = 0x40000000u; m.r[12] = 0x3f800000u;
      break;
    case Op::do_lce: i.rx = 0; i.imm = 4u; i.count = 2u; break;
    case Op::do_lce_r: i.rx = 4; i.imm = 4u; break;
    case Op::do_until: i.rx = 0; i.imm = 4u; i.cond = Cond::eq; break;
    case Op::dm_load_post: case Op::dm_store_post: case Op::dm_load_pre: case Op::dm_store_pre:
      i.ireg = 0; i.mreg = 0; break;
    case Op::dm_load_post6: case Op::dm_store_post6: case Op::dm_load_pre6: case Op::dm_store_pre6:
      i.ireg = 0; i.imm = 1u; break;
    case Op::dag_load_imm: i.dag = Dag::m; i.ireg = 1; i.imm = 5u; break;
    case Op::dag_load_abs: case Op::dag_store_abs: i.dag = Dag::i; i.ireg = 1; i.imm = 0x2002u; break;
    case Op::mode1_store_abs: i.imm = 0x2003u; break;
    case Op::mode1_store: i.ireg = 0; i.imm = 3u; break;
    case Op::modify: i.ireg = 0; i.mreg = 0; break;
    case Op::mode1_load_abs: i.imm = 0x2008u; break;
    case Op::bit_set_mode1: case Op::bit_clr_mode1: i.imm = rnd32; break;
    default: break;
  }
  return i;
}

void every_op() {
  unsigned n_safe = 0, n_unsafe = 0;
  for (int k = 0; k < n_ops; ++k) {
    const Op op = op_at(k);
    Machine m;
    const Instruction ins = instance(op, m);
    Machine plain = m;
    const Error e0 = EXEC17(plain, ins);
    if (e0 != Error::ok) {
      std::fprintf(stderr, "FAIL op %d: instance not valid (%s)\n", k, name(e0));
      ++failures;
      continue;
    }
    Machine s = m;
    s.mode1_settling = true;
    const Machine before = s;
    const Error e1 = EXEC17(s, ins);
    if (safe(op)) {
      ++n_safe;
      Machine want = plain;
      want.mode1_settling = false;
      if (e1 != Error::ok || !(s == want)) {
        std::fprintf(stderr, "FAIL op %d (safe): %s\n", k, name(e1));
        ++failures;
      }
      // A false condition on a safe conditional form: skipped, flag cleared.
      if (takes_compute_cond(op) || op == Op::dm_load_post || op == Op::dm_store_post) {
        Machine f = before;
        Instruction c = ins;
        c.cond = Cond::eq;  // az = 0
        Machine wantf = before;
        wantf.mode1_settling = false;
        MT17_ERR(EXEC17(f, c), Error::ok);
        MT17_CHECK(f == wantf);
      }
    } else {
      ++n_unsafe;
      if (e1 != Error::unsupported_state || !(s == before)) {
        std::fprintf(stderr, "FAIL op %d (unsafe): %s\n", k, name(e1));
        ++failures;
      }
      // Refused whatever its condition: false, or reading unknown flags.
      if (takes_compute_cond(op) || is_branch(op)) {
        Instruction c = ins;
        c.cond = Cond::eq;
        Machine f = before;
        MT17_ERR(EXEC17(f, c), Error::unsupported_state);
        if (takes_compute_cond(op)) {
          Machine g = before;
          g.unknown.az = true;
          MT17_ERR(EXEC17(g, c), Error::unsupported_state);
        }
      }
    }
  }
  std::printf("ops %d: safe %u, not safe %u\n", n_ops, n_safe, n_unsafe);
  MT17_CHECK(n_safe == 2u + 13u + 30u + 12u + 4u);
  MT17_CHECK(n_safe + n_unsafe == static_cast<unsigned>(n_ops));
}

// NOTES_V17.md R17-1 positions while settling.
void positions() {
  Machine m = machine();
  m.mode1_settling = true;
  Instruction bad = op3(static_cast<Op>(250), 1, 2, 3);
  MT17_ERR(EXEC17(m, bad), Error::unsupported);                    // 1: unknown op
  Instruction cond_nop = nop(); cond_nop.cond = Cond::eq;
  MT17_ERR(EXEC17(m, cond_nop), Error::unsupported);               // 1: cond on a non-compute
  Instruction delayed_mul = op3(Op::mul_f32, 1, 2, 3); delayed_mul.delayed = true;
  MT17_ERR(EXEC17(m, delayed_mul), Error::unsupported);            // 1
  MT17_ERR(EXEC17(m, op3(Op::mul_f32, 16, 2, 3)), Error::bad_register);  // 2 before 3b
  MT17_ERR(EXEC17(m, op3(Op::add_i32, 16, 2, 3)), Error::bad_register);  // a safe form's own error
  {  // 3: a branch or DO in a delay slot is bad_sequence before the settling check
    Machine d = m;
    d.pending_slots = 1; d.pending_target = 0x40u;
    Instruction j; j.op = Op::jump; j.imm = 0x10u;
    MT17_ERR(EXEC17(d, j), Error::bad_sequence);
    Instruction lp; lp.op = Op::do_lce; lp.imm = 4u; lp.count = 2u;
    MT17_ERR(EXEC17(d, lp), Error::bad_sequence);
    // a MODE1 write in a delay slot: unsupported (3) before the settling check
    MT17_ERR(EXEC17(d, bit_set()), Error::unsupported);
    // a mul in a delay slot while settling: unsupported_state (not a delay-slot error)
    MT17_ERR(EXEC17(d, op3(Op::mul_f32, 1, 2, 3)), Error::unsupported_state);
  }
  // A safe form whose access fails: bad_address, flag kept; then a good one clears it.
  Instruction ld; ld.op = Op::dm_load_abs; ld.rn = 1; ld.imm = 0x3000u;
  MT17_ERR(EXEC17(m, ld), Error::bad_address);
  MT17_CHECK(m.mode1_settling);
  // A MODE1 write while settling: unsupported_state (another MODE1 write is not settling-safe), any mask.
  MT17_ERR(EXEC17(m, bit_clr()), Error::unsupported_state);
  MT17_ERR(EXEC17(m, bit_clr(0u)), Error::unsupported_state);
  m.dm[0x2000u] = m.mode1;
  MT17_ERR(EXEC17(m, mode1_load(0x2000u)), Error::unsupported_state);
  MT17_ERR(EXEC17(m, mode1_save(0x2001u)), Error::unsupported_state);
  // Settle with a safe form, then everything runs.
  Instruction li; li.op = Op::load_imm; li.rn = 2; li.imm = 0x40000000u;
  MT17_ERR(EXEC17(m, li), Error::ok);
  MT17_CHECK(!m.mode1_settling);
  m.r[3] = 0x3f800000u;
  MT17_ERR(EXEC17(m, op3(Op::mul_f32, 1, 2, 3)), Error::ok);
  MT17_CHECK(m.r[1] == 0x40000000u);
  MT17_ERR(EXEC17(m, mode1_save(0x2001u)), Error::ok);
  MT17_CHECK(m.dm[0x2001u] == pulsar2);
}

// The flag is set only by a MODE1 write that succeeds, and every other instruction leaves it clear.
void flag_lifetime() {
  Machine m = machine();
  MT17_ERR(EXEC17(m, bit_set(0x1u)), Error::unsupported_state);
  MT17_CHECK(!m.mode1_settling);
  MT17_ERR(EXEC17(m, mode1_load(0x3000u)), Error::bad_address);
  MT17_CHECK(!m.mode1_settling);
  MT17_ERR(EXEC17(m, bit_set()), Error::ok);
  MT17_CHECK(m.mode1_settling);
  MT17_ERR(EXEC17(m, op3(Op::add_i32, 1, 2, 3)), Error::ok);
  MT17_CHECK(!m.mode1_settling);
  MT17_ERR(EXEC17(m, op3(Op::add_i32, 1, 2, 3)), Error::ok);
  MT17_CHECK(!m.mode1_settling && m.mode1 == (pulsar2 | rnd32));
}

}  // namespace

int main() {
  every_op();
  positions();
  flag_lifetime();
  return finish("machine.v17.settle");
}
