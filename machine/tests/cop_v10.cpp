// machine.v10.cop: the D-030 shifter register forms as the compute of rts /
// jump_pc6 / call_pc6 (contract_v10.hpp; DOMAIN_V6 rules unchanged). Every
// *_r op as a parallel (TRUE) cop gives exactly the standalone register and
// status result plus the branch; ELSE runs the cop only when the condition
// (on the old status) is false; a cop that does not run is never
// domain-checked; *_i ops are never a cop; the order field -> bad_register
// -> bad_sequence -> loop -> condition -> cop domain -> branch range / stack;
// btst as a cop writes no register; and step() sequencing with a cop
// (nondelayed target, delayed slots, ELSE fall-through, a shifter op in a
// delay slot). Every error is checked for atomicity.
#include "check_v10.hpp"
#include "stub10.hpp"

using namespace mt10;

namespace {
Machine base(std::uint32_t pc = 0x200) {
  Machine m = sentinel_machine();
  m.pc = pc;
  m.status = status_of(0x2a5a4u);  // az = 0, an = 1, ss = 0
  m.r[1] = 0x80000001u; m.r[2] = 4u; m.r[3] = 0x00000210u; m.r[4] = 0x1000u;  // r4: out of every domain (count, position, Ry[31:12])
  m.r[5] = 0u;
  return m;
}
#define X(m, i, want) MT_ERR(exec_atomic((m), (i), __LINE__), (want))
Instruction cop(Instruction br, Op op, unsigned rn, unsigned rx, unsigned ry, bool els = false,
                Cond c = Cond::always) {
  br.cond = c;
  return with_compute(br, sr(op, rn, rx, ry), els);
}
}  // namespace

int main() {
  // ---- every *_r op as a parallel cop == standalone + branch -----------------
  const std::uint32_t xs[] = {0x80000001u, 0u, 0xdeadbeefu, 0xffffffffu, 0x000000ffu};
  const std::uint32_t ys[] = {4u, 0xfffffffcu, 31u, 32u, 0x210u, 0x7e0u, 0u, 127u, 0x1210u, 200u};
  unsigned n_ok = 0, n_num = 0;
  for (unsigned o = static_cast<unsigned>(Op::lshift_r); o <= static_cast<unsigned>(Op::fext_se_r); ++o)
    for (std::uint32_t x : xs)
      for (std::uint32_t y : ys)
        for (unsigned form = 0; form < 3; ++form)
          for (unsigned rn : {10u, 8u}) {  // rn = rx too
            const Op op = static_cast<Op>(o);
            Machine m = base();
            m.r[8] = x; m.r[9] = y; m.r[10] = 0x00f00000u;
            m.pc_stack = {0x340};
            Machine alone = m;
            const Error ea = exec_atomic(alone, sr(op, rn, 8, 9), __LINE__);
            const Instruction br = form == 0 ? jump_pc6(-7) : form == 1 ? call_pc6(12) : rts();
            Machine b = m;
            const Error eb = exec_atomic(b, cop(br, op, rn, 8, 9), __LINE__);
            MT_ERR(eb, ea);
            if (ea == Error::ok && eb == Error::ok) {
              ++n_ok;
              MT_CHECK(b.r == alone.r && b.status == alone.status);
              if (form == 0) MT_CHECK(b.pc == 0x200u - 7u && b.pc_stack == m.pc_stack);
              if (form == 1) MT_CHECK(b.pc == 0x20cu && (b.pc_stack == std::vector<std::uint32_t>{0x340, 0x201}));
              if (form == 2) MT_CHECK(b.pc == 0x340u && b.pc_stack.empty());
            } else {
              ++n_num;
              MT_ERR(eb, Error::unsupported_number);
            }
          }
  MT_CHECK(n_ok > 1500 && n_num > 400);

  // ---- ELSE: runs only when the condition (old status) is false --------------
  { Machine m = base(); m.status.az = true;  // EQ true: jump, no compute, no domain check
    X(m, cop(jump_pc6(5), Op::lshift_r, 7, 1, 4, true, Cond::eq), Error::ok);
    MT_CHECK(m.pc == 0x205u && m.r[7] == base().r[7] && mask(m.status) == (mask(base().status) | 1u)); }
  { Machine m = base();                       // EQ false: compute, no jump
    X(m, cop(jump_pc6(5), Op::lshift_r, 7, 1, 2, true, Cond::eq), Error::ok);
    MT_CHECK(m.pc == 0x200u && m.pending_slots == 0u && m.r[7] == 0x10u && m.status.sv && !m.status.sz);
    MT_CHECK((mask(m.status) & 0x7ffffu) == (mask(base().status) & 0x7ffffu)); }
  { Machine m = base();                       // EQ false, cop out of domain
    X(m, cop(jump_pc6(5), Op::lshift_r, 7, 1, 4, true, Cond::eq), Error::unsupported_number); }
  { Machine m = base();                       // LT true (an = 1): jump, cop skipped
    X(m, cop(call_pc6(3), Op::fext_r, 7, 1, 4, true, Cond::lt), Error::ok);
    MT_CHECK(m.pc == 0x203u && m.r[7] == base().r[7] && m.pc_stack.size() == 1u); }
  { Machine m = base(); m.pc_stack = {0x777};  // GE false: ELSE compute, no return
    X(m, cop(rts(), Op::fdep_r, 7, 1, 3, true, Cond::ge), Error::ok);  // FDEP 0x80000001 BY 16:8
    MT_CHECK(m.pc == 0x200u && m.r[7] == 0x00010000u && m.pc_stack.size() == 1u && !m.status.sz); }
  { Machine m = base(); m.status.az = true;   // ELSE with a delayed branch, taken: no compute
    X(m, cop(jump_pc6(5, true), Op::rot_r, 7, 1, 4, true, Cond::eq), Error::ok);
    MT_CHECK(m.pending_slots == 2u && m.pending_target == 0x205u && m.r[7] == base().r[7]); }
  { Machine m = base();                       // ELSE, not taken, delayed: compute only, no slots
    X(m, cop(jump_pc6(5, true), Op::rot_r, 7, 1, 2, true, Cond::eq), Error::ok);
    MT_CHECK(m.pending_slots == 0u && m.r[7] == 0x18u); }
  // A parallel cop requires TRUE; ELSE requires a condition and a compute (DOMAIN_V6).
  { Machine m = base(); X(m, cop(jump_pc6(5), Op::lshift_r, 7, 1, 2, false, Cond::eq), Error::unsupported); }
  { Machine m = base(); X(m, cop(jump_pc6(5), Op::lshift_r, 7, 1, 2, true, Cond::always), Error::unsupported); }
  { Machine m = base(); Instruction i = jump_pc6(5, false, Cond::eq); i.else_compute = true;
    X(m, i, Error::unsupported); }

  // ---- *_i ops are never a cop; unknown cop values --------------------------
  for (unsigned o = static_cast<unsigned>(Op::lshift_i); o <= static_cast<unsigned>(Op::fext_se_i); ++o)
    for (unsigned form = 0; form < 3; ++form) {
      Machine m = base();
      m.pc_stack = {0x340};
      const Instruction br = form == 0 ? jump_pc6(1) : form == 1 ? call_pc6(1) : rts();
      Instruction i = cop(br, static_cast<Op>(o), 7, 1, 2);
      X(m, i, Error::unsupported);
      i.rx = 30;  // unsupported before bad_register
      X(m, i, Error::unsupported);
    }
  { Machine m = base(); Instruction i = cop(jump_pc6(1), static_cast<Op>(200), 7, 1, 2); X(m, i, Error::unsupported); }
  // A shifter cop on a branch without a compute field.
  { Machine m = base(); Instruction i; i.op = Op::jump_pc; i.imm = 4; i.cop = Op::lshift_r; X(m, i, Error::unsupported); }

  // ---- btst as a cop: sz / sv only, no register write; rn ignored -----------
  { Machine m = base(); m.r[2] = 0u;  // bit 0 of 0x80000001 = 1: sz = 0
    Instruction i = cop(jump_pc6(2), Op::btst_r, 99, 1, 2);
    const Machine before = m;
    X(m, i, Error::ok);
    MT_CHECK(m.r == before.r && m.pc == 0x202u && !m.status.sz && !m.status.sv); }
  { Machine m = base(); m.r[2] = 100u;
    X(m, cop(call_pc6(2), Op::btst_r, 0, 1, 2), Error::ok);
    MT_CHECK(m.status.sz && m.status.sv && m.pc_stack.back() == 0x201u); }

  // ---- order: field -> bad_register -> bad_sequence -> loop -> cond -> domain -> range
  { Machine m = base(); Instruction i = cop(jump_pc6(1), Op::lshift_r, 7, 16, 4); X(m, i, Error::bad_register); }
  { Machine m = base(); Instruction i = cop(jump_pc6(1), Op::lshift_r, 7, 1, 16); X(m, i, Error::bad_register); }
  { Machine m = base(); Instruction i = cop(jump_pc6(1), Op::btst_r, 16, 1, 16); X(m, i, Error::bad_register); }
  { Machine m = base(); Instruction i = cop(jump_pc6(1), Op::btst_r, 16, 1, 4); X(m, i, Error::unsupported_number); }
  { Machine m = base(); m.pending_slots = 1; m.pending_target = 0x300;
    X(m, cop(jump_pc6(1), Op::lshift_r, 7, 1, 4), Error::bad_sequence);
    Instruction i = cop(jump_pc6(1), Op::lshift_r, 7, 17, 4); X(m, i, Error::bad_register); }
  { Machine m = base(); m.pc_stack = {0x1f0}; m.loop_stack = {{0x210, 3}};
    X(m, cop(jump_pc6(1), Op::lshift_r, 7, 1, 4), Error::unsupported_state); }
  { Machine m = base(); m.status.az = true; m.status.an = true;  // condition unknown
    X(m, cop(jump_pc6(1), Op::lshift_r, 7, 1, 4, true, Cond::lt), Error::unsupported_state); }
  { Machine m = base(); m.pc_stack.clear();  // rts on an empty stack: cop domain first
    X(m, cop(rts(), Op::lshift_r, 7, 1, 4), Error::unsupported_number);
    X(m, cop(rts(), Op::lshift_r, 7, 1, 2), Error::unsupported_state); }
  { Machine m = base(); m.pc = 2;  // target -2: cop domain first, then the range
    X(m, cop(jump_pc6(-4), Op::bset_r, 7, 1, 4), Error::unsupported_number);
    X(m, cop(jump_pc6(-4), Op::bset_r, 7, 1, 2), Error::unsupported_state); }
  { Machine m = base(); m.pc_stack.assign(28, 0x10u);  // call at 28 entries
    X(m, cop(call_pc6(1), Op::fext_r, 7, 1, 4), Error::unsupported_number);
    X(m, cop(call_pc6(1), Op::fext_r, 7, 1, 3), Error::unsupported_state); }

  // ---- step(): sequencing with a shifter cop / a shifter op in a delay slot --
  { Machine m = base(); m.pm[0x200] = stub10::word(cop(jump_pc6(6), Op::lshift_r, 7, 1, 2));
    MT_ERR(lab::v10::step(m), Error::ok);
    MT_CHECK(m.pc == 0x206u && m.r[7] == 0x10u && m.status.sv); }
  { Machine m = base(); m.pm[0x200] = stub10::word(cop(jump_pc6(6), Op::lshift_r, 7, 1, 2, true, Cond::eq));
    MT_ERR(lab::v10::step(m), Error::ok);  // ELSE fall-through
    MT_CHECK(m.pc == 0x201u && m.r[7] == 0x10u); }
  { Machine m = base();
    m.pm[0x200] = stub10::word(cop(call_pc6(9, true), Op::ashift_r, 7, 1, 2));
    m.pm[0x201] = stub10::word(si(Op::lshift_i, 8, 7, d8(-4)));
    m.pm[0x202] = stub10::word(sr(Op::btst_r, 0, 8, 5));
    const RunResult rr = lab::v10::run(m, 0x209, 10);
    MT_ERR(rr.error, Error::ok);
    MT_CHECK(rr.steps == 3u && m.r[7] == 0x00000010u && m.r[8] == 1u && !m.status.sz && !m.status.sv);
    MT_CHECK((m.pc_stack == std::vector<std::uint32_t>{0x203})); }
  { Machine m = base();  // an error in a delay slot leaves the slot state intact
    m.pm[0x200] = stub10::word(jump_pc6(9, true));
    m.pm[0x201] = stub10::word(sr(Op::lshift_r, 7, 1, 4));
    MT_ERR(lab::v10::step(m), Error::ok);
    const Machine before = m;
    MT_ERR(lab::v10::step(m), Error::unsupported_number);
    MT_CHECK(m == before && m.pending_slots == 2u); }

  return finish("machine.v10.cop");
}
