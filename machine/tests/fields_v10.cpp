// machine.v10.fields: the field rules and the DOMAIN_V10 §1 / DOMAIN_V8 §5
// error order for the 30 standalone D-030 shifter ops, as a full sweep. For
// each op, every subset of the field violations {delayed, cop != nop, ELSE,
// count != 0, an unknown cond value, dag != none, imm >= 4096 (*_i),
// DATAEX != sext(DATA[7]) (*_i data8)} is combined with an out-of-range used
// register (rn unless btst, rx, ry for *_r), sentinel values in every unused
// field (ry on *_i, rn on btst, imm on *_r, ireg, mreg, ra, rs, rxa, rya), a
// pending delay slot (0/1/2), a loop (none / active / at its end), the
// condition (TRUE, false, true, unknown) and the operand (in / out of the
// §3 domain). Expected (first match): field violation -> unsupported; used
// register out of range -> bad_register; unknown condition ->
// unsupported_state; false -> ok, no change; out of domain ->
// unsupported_number; else ok with the reference value. Checked through
// execute() and step(), with bit-identity on every error and the step()
// next-pc rule (slot, target, loop back, sequential) on ok.
#include "check_v10.hpp"
#include "ref_v10.hpp"
#include "stub10.hpp"

using namespace mt10;

int main() {
  std::uint64_t checked = 0, ran = 0;
  Machine light = sentinel_machine();
  light.dm.clear();
  for (unsigned o = static_cast<unsigned>(Op::lshift_r); o <= static_cast<unsigned>(Op::fext_se_i); ++o) {
    const Op op = static_cast<Op>(o);
    const bool ri = ref10::shift_i(op), bt = ref10::is_btst(op), fld = ref10::field(op);
    const unsigned kd = ref10::kind(op);
    // In-domain and out-of-domain operands: count 5 / 40, position 33 / 128 (-1 imm), 8:8 / 0 length.
    const std::uint32_t good = kd <= ref10::OASH ? 5u : kd <= ref10::BTST ? 33u : 0x208u;
    const std::uint32_t bad_y = kd <= ref10::OASH ? 40u : kd <= ref10::BTST ? 128u : 0x1208u;
    const std::uint32_t bad_imm = kd <= ref10::OASH ? d8(40) : kd <= ref10::BTST ? d8(-1) : 0x020u;
    for (unsigned fmask = 0; fmask < 256u; ++fmask)
      for (unsigned badreg = 0; badreg < 4u; ++badreg)  // 0 none, 1 rn, 2 rx, 3 ry
        for (unsigned unused = 0; unused < 2u; ++unused)
          for (unsigned slots : {0u, 1u, 2u})
            for (unsigned loop = 0; loop < 3u; ++loop)
              for (unsigned cond = 0; cond < 4u; ++cond)  // TRUE, false, true, unknown
                for (unsigned dom = 0; dom < 2u; ++dom) {
                  if ((fmask & 64u) && !ri) continue;
                  if ((fmask & 128u) && (!ri || fld)) continue;
                  if (badreg == 1 && bt) continue;
                  if (badreg == 3 && ri) continue;
                  Machine m = light;
                  m.pc = 0x400;
                  m.pending_slots = slots;
                  m.pending_target = 0x500;
                  if (loop) { m.pc_stack = {0x3f0}; m.loop_stack = {{loop == 2 ? 0x400u : 0x420u, 5}}; }
                  m.status = status_of(cond == 3 ? 0x5u : (cond == 2 ? 0x1u : 0x0u) | (0x2a5a0u & ~0x47u));
                  m.r[1] = 0x81234567u; m.r[2] = dom ? bad_y : good; m.r[3] = 0x00c0ffeeu;
                  Instruction i;
                  i.op = op; i.rn = 3; i.rx = 1;
                  if (ri) i.imm = dom ? bad_imm : good;
                  else i.ry = 2;
                  if (cond == 1 || cond == 2) i.cond = Cond::eq;  // az = 0 / 1
                  if (cond == 3) i.cond = Cond::lt;              // az && an: unknown
                  bool unsup = false;
                  if (fmask & 1u) { i.delayed = true; unsup = true; }
                  if (fmask & 2u) { i.cop = (fmask & 4u) ? Op::lshift_r : Op::add_i32; unsup = true; }
                  if (fmask & 4u) { i.else_compute = true; unsup = true; }
                  if (fmask & 8u) { i.count = 1u + fmask; unsup = true; }
                  if (fmask & 16u) { i.cond = static_cast<Cond>(7u + fmask % 3u); unsup = true; }
                  if (fmask & 32u) { i.dag = static_cast<Dag>(1u + fmask % 6u); unsup = true; }
                  if (fmask & 64u) { i.imm |= 0x1000u << (fmask % 20u); unsup = true; }
                  if (fmask & 128u) { i.imm ^= 0x100u << (fmask % 4u); unsup = true; }
                  if (badreg == 1) i.rn = 16u + fmask;
                  if (badreg == 2) i.rx = 16u + fmask % 3u;
                  if (badreg == 3) i.ry = 16u + fmask;
                  if (unused) {
                    i.ireg = 40; i.mreg = 41; i.ra = 42; i.rs = 43; i.rxa = 44; i.rya = 45;
                    if (ri) i.ry = 46;
                    if (bt) i.rn = 200u;
                    if (!ri) i.imm = 0xdeadbeefu;
                  }
                  Error want = Error::ok;
                  if (unsup) want = Error::unsupported;
                  else if (badreg) want = Error::bad_register;
                  else if (cond == 3) want = Error::unsupported_state;
                  else if (cond == 1) want = Error::ok;
                  else if (dom) want = Error::unsupported_number;
                  Machine e = m;
                  const Machine before = m;
                  const Error ge = exec_atomic(e, i, __LINE__);
                  if (ge != want) {
                    std::fprintf(stderr, "FAIL op%u fmask %02x badreg %u unused %u slots %u loop %u cond %u dom %u: "
                                 "execute %s want %s\n", o, fmask, badreg, unused, slots, loop, cond, dom, name(ge),
                                 name(want));
                    ++failures;
                  }
                  if (ge == Error::ok) {
                    Machine w = before;
                    if (cond != 1) {
                      ++ran;
                      const ref10::Out r = ref10::shift_op(op, before.r[1], before.r[2], before.r[3], i.imm);
                      if (r.write) w.r[3] = r.v;
                      w.status.sv = r.sv; w.status.sz = r.sz; w.status.ss = false;
                    }
                    MT_CHECK(e == w);
                    Instruction j = i;  // unused fields really are ignored
                    j.ireg = j.mreg = j.ra = j.rs = j.rxa = j.rya = 0;
                    if (ri) j.ry = 0;
                    if (bt) j.rn = 0;
                    if (!ri) j.imm = 0;
                    Machine e2 = m;
                    MT_ERR(exec_atomic(e2, j, __LINE__), Error::ok);
                    MT_CHECK(e2 == e);
                  }
                  Machine s = m;
                  s.pm[s.pc] = stub10::word(i);
                  const Machine sb = s;
                  const Error gs = lab::v10::step(s);
                  if (gs != want) {
                    std::fprintf(stderr, "FAIL step op%u fmask %02x loop %u cond %u dom %u: %s want %s\n", o, fmask,
                                 loop, cond, dom, name(gs), name(want));
                    ++failures;
                  }
                  if (gs != Error::ok) {
                    MT_CHECK(s == sb);
                  } else {
                    const bool back = slots == 0u && loop == 2u;
                    const std::uint32_t next = slots == 1u ? 0x500u : back ? 0x3f0u : 0x401u;
                    MT_CHECK(s.pc == next && s.r == e.r && s.status == e.status);
                    MT_CHECK(s.pending_slots == (slots == 0u ? 0u : slots - 1u));
                    if (back) MT_CHECK(s.loop_stack.size() == 1u && s.loop_stack.back().remaining == 4u);
                    else MT_CHECK(s.loop_stack == m.loop_stack);
                  }
                  ++checked;
                  if (failures > 20) return finish("machine.v10.fields");
                }
  }
  std::printf("checked %llu cases, %llu ran\n", static_cast<unsigned long long>(checked),
              static_cast<unsigned long long>(ran));
  MT_CHECK(ran == 30u * 2u * 3u * 3u * 2u);  // ops x unused x slots x loop x {TRUE, true}
  return finish("machine.v10.fields");
}
