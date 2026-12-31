// machine.v17.switched: lab::v17::step / run with the DECODE SWITCH at 1 (execute_v17.cpp built with
// LAB_MACHINE_V17_DECODE = 1, so step() calls lab::v17::decode; here the TEST-ONLY stub17 decoder, made-up
// words, NOT the Type 14 / Type 18 encodings). The DOMAIN_V17 §4 kernel sequence:
//   save (DM(s) = MODE1), set (BIT SET MODE1 RND32), settle, body, restore (MODE1 = DM(s)), settle, exit
// in the float kernels' style: the same float mul and add before the switch (RND32 = 0: RN_32, 40-bit
// result), in the body (RND32 = 1: RN_24, x = 0, the host IEEE single result), and after the restore
// (RND32 = 0 again). Values are literal (execute_v16.cpp static_asserts; NOTES_V11.md derivations):
//   0x3e29667c * 0xbe277555: RND32 = 0 -> bcdd9efd:f3, RND32 = 1 -> bcdd9efe:00 (studio pinned row);
//   0x3f800000 + 0x33c00000 (1 + 1.5 * 2^-24): RND32 = 0 -> 3f800000:c0 (exact), RND32 = 1 -> 3f800001:00
//   (0.75 ulp up).
// Also: every safe form as either settling instruction; each unsafe form there stops run() with
// unsupported_state at that pc and the Machine as before that step; a called module (CALL / RTS) twice;
// the restore with BIT CLR.
#include "check_v17.hpp"
#include "stub17.hpp"

#if !LAB_MACHINE_V17_DECODE
#error "machine.v17.switched must be built with LAB_MACHINE_V17_DECODE=1"
#endif

using namespace mt17;

namespace {

void load(Machine& m, std::uint32_t at, const std::vector<Instruction>& prog) {
  for (std::size_t k = 0; k < prog.size(); ++k) m.pm[at + static_cast<std::uint32_t>(k)] = stub17::word(prog[k]);
}
Instruction li(unsigned rn, std::uint32_t v) { Instruction i; i.op = Op::load_imm; i.rn = rn; i.imm = v; return i; }
Instruction jump(std::uint32_t t, bool db = false) { Instruction i; i.op = Op::jump; i.imm = t; i.delayed = db; return i; }
Instruction store(unsigned rn, std::uint32_t a) { Instruction i; i.op = Op::dm_store_abs; i.rn = rn; i.imm = a; return i; }
Instruction mul(unsigned rn) { return op3(Op::mul_f32, rn, 0, 1); }
Instruction fadd(unsigned rn) { return op3(Op::add_f32, rn, 3, 4); }

constexpr std::uint32_t save = 0x2000u;
constexpr std::uint32_t exit_pc = 0x20u;

#define R40(m, k, R, X) MT17_CHECK((m).r[k] == (R) && (m).x[k] == (X))

// The kernel with the two settling instructions s1 (after the set) and s2 (after the restore).
std::vector<Instruction> kernel(const Instruction& s1, const Instruction& s2, bool restore_by_clr = false) {
  return {li(0, 0x3e29667cu), li(1, 0xbe277555u), li(3, 0x3f800000u), li(4, 0x33c00000u),
          mul(10), fadd(11),                                  // 4, 5: before the switch
          mode1_save(save), bit_set(), s1,                    // 6, 7, 8
          mul(12), fadd(13),                                  // 9, 10: the body
          restore_by_clr ? bit_clr() : mode1_load(save), s2,  // 11, 12
          mul(14), fadd(15),                                  // 13, 14: after the restore
          jump(exit_pc, true), nop(), nop()};                 // 15, 16, 17
}

void check_kernel(const Machine& m) {
  R40(m, 10, 0xbcdd9efdu, 0xf3u);
  R40(m, 11, 0x3f800000u, 0xc0u);
  R40(m, 12, 0xbcdd9efeu, 0x00u);
  R40(m, 13, 0x3f800001u, 0x00u);
  R40(m, 14, 0xbcdd9efdu, 0xf3u);
  R40(m, 15, 0x3f800000u, 0xc0u);
  MT17_CHECK(m.mode1 == pulsar2 && !m.mode1_settling && m.dm.at(save) == pulsar2);
}

void sequence() {
  for (const bool clr : {false, true}) {
    Machine m = machine();
    load(m, 0, kernel(nop(), store(12, 0x2001u), clr));
    const RunResult r = lab::v17::run(m, exit_pc, 100u);
    MT17_ERR(r.error, Error::ok);
    MT17_CHECK(r.steps == 18u && r.pc == exit_pc);
    check_kernel(m);
    MT17_CHECK(m.dm.at(0x2001u) == 0xbcdd9efeu);
  }
  // Step by step: the flag is set after 7 and 11, cleared after 8 and 12; MODE1 switches at 7 and 11.
  Machine m = machine();
  load(m, 0, kernel(nop(), nop()));
  for (std::uint32_t k = 0; k < 18u; ++k) {
    MT17_ERR(STEP17(m), Error::ok);
    MT17_CHECK(m.mode1_settling == (k == 7u || k == 11u));
    MT17_CHECK(m.mode1 == (k >= 7u && k < 11u ? (pulsar2 | rnd32) : pulsar2));
  }
  MT17_CHECK(m.pc == exit_pc);
  check_kernel(m);
}

// Every settling-safe form as s1 and s2 (registers outside the kernel's R0-R4, R10-R15).
std::vector<Instruction> safe_forms() {
  std::vector<Instruction> v;
  v.push_back(nop());
  v.push_back(li(6, 7u));
  for (Op op : {Op::add_i32, Op::sub_i32, Op::add_ci_i32, Op::sub_ci_i32, Op::pass_i32, Op::comp_i32, Op::and_i32,
                Op::or_i32, Op::xor_i32, Op::not_i32, Op::min_i32, Op::max_i32, Op::clip_i32})
    v.push_back(op3(op, 6, 7, 8));
  for (int k = static_cast<int>(Op::lshift_r); k <= static_cast<int>(Op::fext_se_r); ++k) {
    Instruction i = op3(static_cast<Op>(k), 6, 7, k >= static_cast<int>(Op::fdep_r) ? 9 : 8);
    if (i.op == Op::btst_r) i.rn = 0;
    v.push_back(i);
  }
  for (int k = static_cast<int>(Op::lshift_i); k <= static_cast<int>(Op::fext_se_i); ++k) {
    Instruction i = op3(static_cast<Op>(k), 6, 7, 0);
    if (i.op == Op::btst_i) i.rn = 0;
    i.imm = k >= static_cast<int>(Op::fdep_i) ? ((8u << 6) | 4u) : 2u;  // the field ops: len 8 at bit 4
    v.push_back(i);
  }
  Instruction t;
  t = Instruction{}; t.op = Op::dm_load_abs; t.rn = 6; t.imm = 0x2010u; v.push_back(t);
  v.push_back(store(6, 0x2011u));
  t = Instruction{}; t.op = Op::dm_load; t.rn = 6; t.ireg = 0; t.imm = 0x10u; v.push_back(t);
  t = Instruction{}; t.op = Op::dm_store; t.rn = 6; t.ireg = 0; t.imm = 0x11u; v.push_back(t);
  for (Op op : {Op::dm_load_post, Op::dm_store_post, Op::dm_load_pre, Op::dm_store_pre}) {
    t = Instruction{}; t.op = op; t.rn = 6; t.ireg = 1; t.mreg = 1; v.push_back(t);
  }
  for (Op op : {Op::dm_load_post6, Op::dm_store_post6, Op::dm_load_pre6, Op::dm_store_pre6}) {
    t = Instruction{}; t.op = op; t.rn = 6; t.ireg = 1; t.imm = 1u; v.push_back(t);
  }
  t = Instruction{}; t.op = Op::dag_load_imm; t.dag = Dag::m; t.ireg = 2; t.imm = 3u; v.push_back(t);
  t = Instruction{}; t.op = Op::dag_load_abs; t.dag = Dag::i; t.ireg = 2; t.imm = 0x2010u; v.push_back(t);
  t = Instruction{}; t.op = Op::dag_store_abs; t.dag = Dag::i; t.ireg = 2; t.imm = 0x2012u; v.push_back(t);
  t = Instruction{}; t.op = Op::modify; t.ireg = 1; t.mreg = 1; v.push_back(t);
  return v;
}

Machine kmachine() {
  Machine m = machine();
  m.r[7] = 0x12345678u; m.r[8] = 5u; m.r[9] = (8u << 6) | 4u;
  m.i[0] = 0x2000u; m.i[1] = 0x2020u; m.m[1] = 1u;
  for (std::uint32_t a = 0x2010u; a < 0x2030u; ++a) m.dm[a] = 0x2018u + (a & 3u);
  return m;
}

void safe_settles() {
  const std::vector<Instruction> v = safe_forms();
  MT17_CHECK(v.size() == 61u);
  for (std::size_t k = 0; k < v.size(); ++k) {
    for (const bool second : {false, true}) {
      Machine m = kmachine();
      load(m, 0, second ? kernel(nop(), v[k]) : kernel(v[k], nop()));
      const RunResult r = lab::v17::run(m, exit_pc, 100u);
      if (r.error != Error::ok) {
        std::fprintf(stderr, "FAIL safe form %zu (op %u) as s%d: %s at %u\n", k, static_cast<unsigned>(v[k].op),
                     second ? 2 : 1, name(r.error), r.pc);
        ++failures;
        continue;
      }
      check_kernel(m);
    }
  }
}

void unsafe_settles() {
  std::vector<Instruction> v;
  for (Op op : {Op::mul_f32, Op::add_f32, Op::sub_f32, Op::pass_f32, Op::comp_f32, Op::abs_f32, Op::neg_f32,
                Op::min_f32, Op::max_f32, Op::fix_f32, Op::trunc_f32, Op::fix_by_f32, Op::trunc_by_f32,
                Op::float_i32, Op::float_by_i32, Op::mul_ssfr})
    v.push_back(op3(op, 6, 3, 8));
  Instruction mf = op3(Op::mf_mul_add, 6, 0, 4); mf.ra = 7; mf.rxa = 8; mf.rya = 12; v.push_back(mf);
  mf.op = Op::mf_mul_sub; v.push_back(mf);
  mf.op = Op::mf_mul_addsub; mf.rs = 9; v.push_back(mf);
  mf.op = Op::addsub_f32; v.push_back(mf);
  v.push_back(mode1_save(0x2002u));
  Instruction ms; ms.op = Op::mode1_store; ms.ireg = 0; ms.imm = 2u; v.push_back(ms);
  v.push_back(bit_set());
  v.push_back(bit_clr());
  v.push_back(mode1_load(save));
  v.push_back(jump(exit_pc));
  v.push_back(jump(exit_pc, true));
  Instruction b; b.op = Op::jump_pc; b.imm = 4u; v.push_back(b);
  b.op = Op::call; b.imm = 0x30u; v.push_back(b);
  b.op = Op::call_pc; b.imm = 4u; v.push_back(b);
  b.op = Op::jump_pc6; v.push_back(b);
  b.op = Op::call_pc6; v.push_back(b);
  b = Instruction{}; b.op = Op::rts; v.push_back(b);
  b = Instruction{}; b.op = Op::do_lce; b.imm = 3u; b.count = 2u; v.push_back(b);
  b = Instruction{}; b.op = Op::do_lce_r; b.rx = 8; b.imm = 3u; v.push_back(b);
  b = Instruction{}; b.op = Op::do_until; b.cond = Cond::eq; b.imm = 3u; v.push_back(b);
  for (const Instruction& u : v) {
    for (const bool second : {false, true}) {
      Machine m = kmachine();
      m.pc_stack.push_back(0x30u);  // for rts
      load(m, 0, second ? kernel(nop(), u) : kernel(u, nop()));
      const std::uint32_t at = second ? 12u : 8u;
      const RunResult r = lab::v17::run(m, exit_pc, 100u);
      if (r.error != Error::unsupported_state || r.pc != at || r.steps != at || !m.mode1_settling) {
        std::fprintf(stderr, "FAIL unsafe op %u as s%d: %s at %u\n", static_cast<unsigned>(u.op), second ? 2 : 1,
                     name(r.error), r.pc);
        ++failures;
      }
      MT17_ERR(STEP17(m), Error::unsupported_state);  // and nothing changed
      MT17_CHECK(m.mode1 == (second ? pulsar2 : (pulsar2 | rnd32)));
    }
  }
}

// A module called twice: CALL 0x40; CALL 0x40; JUMP exit. The module saves, sets, settles, does a float add,
// restores, settles, returns. MODE1 is 0x14FC between and after the calls; the main's own float add after
// the calls is RND32 = 0.
void called_module() {
  Machine m = machine();
  Instruction c; c.op = Op::call; c.imm = 0x40u;
  load(m, 0, {li(3, 0x3f800000u), li(4, 0x33c00000u), c, fadd(11), c, fadd(12), jump(exit_pc)});
  Instruction rts; rts.op = Op::rts;
  load(m, 0x40u, {mode1_save(save), bit_set(), nop(), fadd(13), mode1_load(save), nop(), rts});
  const RunResult r = lab::v17::run(m, exit_pc, 100u);
  MT17_ERR(r.error, Error::ok);
  MT17_CHECK(r.steps == 2u + 2u * (1u + 7u + 1u) + 1u);
  R40(m, 11, 0x3f800000u, 0xc0u);
  R40(m, 12, 0x3f800000u, 0xc0u);
  R40(m, 13, 0x3f800001u, 0x00u);
  MT17_CHECK(m.mode1 == pulsar2 && !m.mode1_settling && m.pc_stack.empty());
  // The module without its restore settle: RTS right after the restore is refused.
  Machine n = machine();
  load(n, 0, {li(3, 0x3f800000u), li(4, 0x33c00000u), c, jump(exit_pc)});
  load(n, 0x40u, {mode1_save(save), bit_set(), nop(), fadd(13), mode1_load(save), rts});
  const RunResult q = lab::v17::run(n, exit_pc, 100u);
  MT17_ERR(q.error, Error::unsupported_state);
  MT17_CHECK(q.pc == 0x45u && n.mode1 == pulsar2 && n.mode1_settling);
}

}  // namespace

int main() {
  sequence();
  safe_settles();
  unsafe_settles();
  called_module();
  return finish("machine.v17.switched");
}
