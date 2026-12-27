// machine.v8.cop: the D-027 ops as the compute of rts / jump_pc6 / call_pc6
// (DOMAIN_V8 §1, §5; DOMAIN_V6 rules unchanged). Every new op as a parallel
// (TRUE) cop gives exactly the standalone register and status result plus the
// branch; ELSE runs the cop only when the condition (on the old status) is
// false, and a cop that does not run is never domain-checked; the order
// field -> bad_register -> bad_sequence -> loop -> condition -> cop domain ->
// branch range / stack; add_ci / sub_ci read the old AC; unused cop register
// fields are ignored; and step() sequencing with a cop (nondelayed target,
// delayed slots, ELSE fall-through). Every error is checked for atomicity.
#include "check_v8.hpp"
#include "stub8.hpp"

using namespace mt8;

namespace {
constexpr std::uint32_t F1 = 0x3f800000u;

Machine base(std::uint32_t pc = 0x200) {
  Machine m = sentinel_machine();
  m.pc = pc;
  m.status = status_of(0);
  m.r[1] = 10; m.r[2] = 3; m.r[3] = 0x80000000u; m.r[4] = 0x40200000u;  // 2.5
  m.r[5] = F1; m.r[6] = 200;  // out-of-range scale
  return m;
}
#define X(m, i, want) MT_ERR(exec_atomic((m), (i), __LINE__), (want))
Instruction cop(Instruction br, Op op, unsigned rn, unsigned rx, unsigned ry, bool els = false,
                Cond c = Cond::always) {
  br.cond = c;
  return with_compute(br, ins3(op, rn, rx, ry), els);
}
}  // namespace

int main() {
  // ---- every new op as a parallel cop == standalone + branch -----------------
  const std::uint32_t xs[] = {10u, 0x80000000u, 0x40200000u, 0xbf800000u, 0u, 0x7fffffffu, 0x00800000u};
  const std::uint32_t ys[] = {3u, 0xffffffffu, 0x3f800000u, 127u, 0x80000000u, 0u, 0xffffff80u};
  unsigned n_ok = 0, n_num = 0;
  for (unsigned o = static_cast<unsigned>(Op::sub_i32); o <= static_cast<unsigned>(Op::float_by_i32); ++o)
    for (std::uint32_t x : xs)
      for (std::uint32_t y : ys)
        for (bool ac : {false, true})
          for (unsigned form = 0; form < 3; ++form) {
            const Op op = static_cast<Op>(o);
            Machine m = base();
            m.r[8] = x; m.r[9] = y;
            m.status.ac = ac;
            m.pc_stack = {0x340};
            Machine alone = m;
            const Error ea = exec_atomic(alone, ins3(op, 10, 8, 9), __LINE__);
            const Instruction br = form == 0 ? jump_pc6(-7) : form == 1 ? call_pc6(12) : rts();
            Machine b = m;
            const Error eb = exec_atomic(b, cop(br, op, 10, 8, 9), __LINE__);
            MT_ERR(eb, ea);
            if (ea == Error::ok && eb == Error::ok) {
              ++n_ok;
              MT_CHECK(b.r == alone.r && b.status == alone.status);
              if (form == 0) MT_CHECK(b.pc == 0x200u - 7u && b.pc_stack == m.pc_stack);
              if (form == 1) MT_CHECK(b.pc == 0x20cu && (b.pc_stack == std::vector<std::uint32_t>{0x340, 0x201}));
              if (form == 2) MT_CHECK(b.pc == 0x340u && b.pc_stack.empty());
            } else {
              ++n_num;
            }
          }
  MT_CHECK(n_ok > 1500 && n_num > 300);

  // ---- ELSE: runs only when the condition (old status) is false --------------
  { Machine m = base(); m.status.az = true;  // EQ true: jump, no compute, no domain check
    X(m, cop(jump_pc6(5), Op::clip_i32, 7, 3, 2, true, Cond::eq), Error::ok);
    MT_CHECK(m.pc == 0x205u && m.r[7] == base().r[7] && m.status.az); }
  { Machine m = base();                       // EQ false: compute, no jump
    X(m, cop(jump_pc6(5), Op::sub_i32, 7, 1, 2, true, Cond::eq), Error::ok);
    MT_CHECK(m.pc == 0x200u && m.pending_slots == 0u && m.r[7] == 7u && m.status.ac); }
  { Machine m = base();                       // EQ false, cop out of domain
    X(m, cop(jump_pc6(5), Op::clip_i32, 7, 3, 2, true, Cond::eq), Error::unsupported_number); }
  { Machine m = base(); m.status.az = true;   // NE false on the old az = 1; the cop then clears az
    X(m, cop(jump_pc6(5), Op::sub_i32, 7, 1, 2, true, Cond::ne), Error::ok);
    MT_CHECK(m.pc == 0x200u && m.r[7] == 7u && !m.status.az); }
  { Machine m = base(); m.status.az = true;   // ELSE with a delayed branch, taken: no compute
    X(m, cop(jump_pc6(5, true), Op::neg_f32, 7, 0, 0, true, Cond::eq), Error::ok);
    MT_CHECK(m.pending_slots == 2u && m.pending_target == 0x205u && m.r[7] == base().r[7]); }

  // ---- add_ci / sub_ci as cop read the AC before the instruction --------------
  { Machine m = base(); m.status.ac = true;
    X(m, cop(jump_pc6(1), Op::add_ci_i32, 7, 1, 2), Error::ok);
    MT_CHECK(m.r[7] == 14u && !m.status.ac); }
  { Machine m = base(); m.status.ac = false;
    X(m, cop(call_pc6(1), Op::sub_ci_i32, 7, 1, 2), Error::ok);
    MT_CHECK(m.r[7] == 6u && m.status.ac && m.pc_stack == std::vector<std::uint32_t>{0x201}); }

  // ---- order: cop domain before branch range / stack ---------------------------
  { Machine m = base(); m.pc_stack.assign(28, 0x40);  // full stack, cop out of domain
    X(m, cop(call_pc6(3), Op::fix_by_f32, 7, 5, 6), Error::unsupported_number); }
  { Machine m = base(); m.pc_stack.assign(28, 0x40);  // full stack, cop fine
    X(m, cop(call_pc6(3), Op::fix_by_f32, 7, 5, 2), Error::unsupported_state); }
  { Machine m = base();                                // rts on empty stack, cop out of domain
    X(m, cop(rts(), Op::float_by_i32, 7, 1, 6), Error::unsupported_number); }
  { Machine m = base();
    X(m, cop(rts(), Op::float_by_i32, 7, 1, 2), Error::unsupported_state); }
  { Machine m = base(0x3);                             // target below 0
    m.r[0] = F1;
    X(m, cop(jump_pc6(-5), Op::neg_f32, 7, 0, 0), Error::unsupported_state);
    X(m, cop(jump_pc6(-5), Op::neg_f32, 7, 3, 0), Error::unsupported_number); }  // -0 operand
  { Machine m = base(0xfffffe);                        // call return address past 2^24
    X(m, cop(call_pc6(-2, true), Op::pass_i32, 7, 1, 0), Error::unsupported_state); }

  // ---- earlier errors win over everything after them ----------------------------
  { Machine m = base(); m.pending_slots = 1; m.pending_target = 0x300;  // delay slot
    X(m, cop(jump_pc6(1), Op::clip_i32, 7, 3, 2), Error::bad_sequence);
    X(m, cop(jump_pc6(1), Op::clip_i32, 16, 3, 2), Error::bad_register);
    Instruction i = cop(jump_pc6(1), Op::clip_i32, 16, 3, 2);
    i.imm = 64;
    X(m, i, Error::unsupported); }
  { Machine m = base(); m.pc_stack = {0x201}; m.loop_stack = {{0x210, 3}};  // loop active
    X(m, cop(jump_pc6(1), Op::clip_i32, 7, 3, 2), Error::unsupported_state);
    X(m, cop(jump_pc6(1), Op::sub_i32, 7, 99, 2), Error::bad_register); }
  { Machine m = base(); m.status.az = m.status.an = true;  // unknown condition
    X(m, cop(jump_pc6(1), Op::clip_i32, 7, 3, 2, true, Cond::gt), Error::unsupported_state); }
  { Machine m = base(); m.status.av = true;  // !af && av: fixed overflow
    X(m, cop(rts(), Op::fix_f32, 7, 4, 0, true, Cond::lt), Error::unsupported_state);
    m.status.af = true;  // float: LT false (an = 0) -> ELSE compute runs
    X(m, cop(rts(), Op::fix_f32, 7, 4, 0, true, Cond::lt), Error::ok);
    MT_CHECK(m.r[7] == 2u && m.status.af && !m.status.av); }
  // bad_register only for the registers the cop uses; unused ones are ignored
  { Machine m = base(); m.status.az = true;  // ELSE not run: registers still checked
    X(m, cop(jump_pc6(1), Op::and_i32, 7, 1, 16, true, Cond::eq), Error::bad_register);
    X(m, cop(jump_pc6(1), Op::comp_i32, 7, 16, 2, true, Cond::eq), Error::bad_register); }
  { Machine m = base();
    X(m, cop(jump_pc6(1), Op::comp_i32, 99, 1, 2), Error::ok);  // rn unused by COMP
    MT_CHECK(m.r == base().r && !m.status.az && !m.status.an && m.pc == 0x201u); }
  { Machine m = base();
    Instruction i = cop(jump_pc6(1), Op::not_i32, 7, 1, 99);  // ry unused by NOT
    i.ra = 77; i.rs = 78; i.rxa = 79; i.rya = 80;               // never used by a v0.8 cop
    X(m, i, Error::ok);
    MT_CHECK(m.r[7] == ~10u && m.status.an); }
  // field rules: parallel needs TRUE, ELSE needs a condition, cop only on T9/11
  { Machine m = base();
    X(m, cop(jump_pc6(1), Op::sub_i32, 7, 1, 2, false, Cond::eq), Error::unsupported);
    X(m, cop(jump_pc6(1), Op::sub_i32, 7, 1, 2, true, Cond::always), Error::unsupported);
    X(m, cop(jump_pc(1), Op::sub_i32, 7, 1, 2), Error::unsupported);
    X(m, cop(call(5), Op::sub_i32, 7, 1, 2), Error::unsupported);
    X(m, cop(ins3(Op::add_i32, 7, 1, 2), Op::sub_i32, 7, 1, 2), Error::unsupported);
    X(m, cop(ins3(Op::sub_i32, 7, 1, 2), Op::sub_i32, 7, 1, 2), Error::unsupported);
    X(m, cop(nop(), Op::float_i32, 7, 1, 2), Error::unsupported); }

  // ---- step(): sequencing with a v0.8 cop -----------------------------------------
  { Machine m = base();  // nondelayed jump + sub: one step to the target
    m.pm[0x200] = stub8::word(cop(jump_pc6(8), Op::sub_i32, 7, 1, 2));
    MT_ERR(lab::v8::step(m), Error::ok);
    MT_CHECK(m.pc == 0x208u && m.r[7] == 7u && m.pending_slots == 0u); }
  { Machine m = base();  // ELSE not taken: compute and fall through
    m.pm[0x200] = stub8::word(cop(jump_pc6(8), Op::float_i32, 7, 1, 0, true, Cond::eq));
    MT_ERR(lab::v8::step(m), Error::ok);
    MT_CHECK(m.pc == 0x201u && m.r[7] == 0x41200000u && m.status.af); }
  { Machine m = base();  // delayed call with cop: two slots, return address P + 3
    m.pm[0x200] = stub8::word(cop(call_pc6(0x10, true), Op::max_i32, 7, 1, 2));
    m.pm[0x201] = stub8::word(ins3(Op::trunc_f32, 8, 4, 0));
    m.pm[0x202] = stub8::word(ins3(Op::xor_i32, 9, 1, 1));
    const lab::v8::RunResult r = lab::v8::run(m, 0x210, 10);
    MT_ERR(r.error, Error::ok);
    MT_CHECK(r.steps == 3u && m.r[7] == 10u && m.r[8] == 2u && m.r[9] == 0u && m.status.az &&
             m.pc_stack == std::vector<std::uint32_t>{0x203}); }
  { Machine m = base();  // step error: cop out of domain, machine unchanged
    m.pm[0x200] = stub8::word(cop(jump_pc6(8), Op::abs_f32, 7, 3, 0));
    const Machine before = m;
    MT_ERR(lab::v8::step(m), Error::unsupported_number);
    MT_CHECK(m == before); }
  return finish("machine.v8.cop");
}
