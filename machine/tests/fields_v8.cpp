// machine.v8.fields: the field rules and the DOMAIN_V8 §5 error order for the
// 22 standalone D-027 ops, as a full sweep. For each op, every subset of the
// field violations {delayed, cop != nop, ELSE, count != 0, unknown cond value}
// is combined with an out-of-range used register, sentinel values in every
// unused field (registers the op does not use, ra/rs/rxa/rya, ireg, imm), a
// pending delay slot (0/1/2), an active loop, the condition state (TRUE, true,
// false, unknown by az && an, unknown by fixed overflow) and in/out-of-domain
// operands. Expected (first match): field violation -> unsupported; used
// register > 15 -> bad_register; unknown condition -> unsupported_state; false
// condition -> ok without change; out of domain -> unsupported_number; else
// ok. Delay slots and loops never affect a compute. Checked through execute()
// and step(), with bit-identity on every error.
#include "check_v8.hpp"
#include "stub8.hpp"

#include <vector>

using namespace mt8;

namespace {
bool uses_rn(Op o) { return o != Op::comp_i32; }
bool uses_ry(Op o) {
  return !(o == Op::pass_i32 || o == Op::not_i32 || o == Op::abs_f32 || o == Op::neg_f32 ||
           o == Op::fix_f32 || o == Op::trunc_f32 || o == Op::float_i32);
}
bool can_fail(Op o) {
  return o == Op::clip_i32 || o == Op::abs_f32 || o == Op::neg_f32 || o == Op::min_f32 || o == Op::max_f32 ||
         o == Op::fix_f32 || o == Op::trunc_f32 || o == Op::fix_by_f32 || o == Op::trunc_by_f32 ||
         o == Op::float_by_i32;
}
bool float_in(Op o) {
  return o == Op::abs_f32 || o == Op::neg_f32 || o == Op::min_f32 || o == Op::max_f32 || o == Op::fix_f32 ||
         o == Op::trunc_f32 || o == Op::fix_by_f32 || o == Op::trunc_by_f32;
}
bool scaled(Op o) { return o == Op::fix_by_f32 || o == Op::trunc_by_f32 || o == Op::float_by_i32; }

enum CondKind { k_always, k_true, k_false, k_unknown_azan, k_unknown_ovf, n_kinds };
}  // namespace

int main() {
  std::uint64_t checked = 0;
  for (unsigned o = static_cast<unsigned>(Op::sub_i32); o <= static_cast<unsigned>(Op::float_by_i32); ++o) {
    const Op op = static_cast<Op>(o);
    for (unsigned fmask = 0; fmask < 32u; ++fmask)
      for (unsigned badreg = 0; badreg < 4u; ++badreg)  // 0 none, 1 rn, 2 rx, 3 ry (if used)
        for (unsigned unused = 0; unused < 2u; ++unused)
          for (unsigned slots : {0u, 1u, 2u})
            for (unsigned loop = 0; loop < 2u; ++loop)
              for (unsigned kind = 0; kind < n_kinds; ++kind)
                for (unsigned bad_dom = 0; bad_dom < 2u; ++bad_dom) {
                  if (bad_dom && !can_fail(op)) continue;
                  if (badreg == 1 && !uses_rn(op)) continue;
                  if (badreg == 3 && !uses_ry(op)) continue;
                  Machine m = sentinel_machine();
                  m.pc = 0x400;
                  m.pending_slots = slots;
                  m.pending_target = 0x500;
                  if (loop) { m.pc_stack = {0x3f0}; m.loop_stack = {{0x420, 5}}; }
                  m.status = status_of(0);
                  if (kind == k_true || kind == k_false) m.status.az = true;  // EQ true, NE false
                  if (kind == k_unknown_azan) m.status.az = m.status.an = true;
                  if (kind == k_unknown_ovf) m.status.av = true;
                  m.r[3] = float_in(op) ? 0x40400000u : 5u;  // 3.0 / 5
                  m.r[4] = scaled(op) ? 2u : float_in(op) ? 0x3f800000u : 3u;
                  if (bad_dom) {
                    if (op == Op::clip_i32) m.r[3] = 0x80000000u;
                    else if (scaled(op)) m.r[4] = 128u;
                    else m.r[3] = 0x80000000u;  // -0: outside N0
                  }
                  Instruction i = ins3(op, 6, 3, 4);
                  i.cond = kind == k_always ? Cond::always : kind == k_true ? Cond::eq
                         : kind == k_false ? Cond::ne : Cond::gt;
                  bool unsup = false;
                  if (fmask & 1u) { i.delayed = true; unsup = true; }
                  if (fmask & 2u) { i.cop = (fmask & 4u) ? Op::sub_i32 : Op::add_i32; unsup = true; }
                  if (fmask & 4u) { i.else_compute = true; unsup = true; }
                  if (fmask & 8u) { i.count = 1u + fmask; unsup = true; }
                  if (fmask & 16u) { i.cond = static_cast<Cond>(7u + fmask % 3u); unsup = true; }
                  if (badreg == 1) i.rn = 16u + fmask;
                  if (badreg == 2) i.rx = 16u;
                  if (badreg == 3) i.ry = 99u;
                  if (unused) {
                    if (!uses_rn(op)) i.rn = 200u;
                    if (!uses_ry(op)) i.ry = 300u;
                    i.ra = 40; i.rs = 41; i.rxa = 42; i.rya = 43; i.ireg = 9; i.imm = 0xdeadbeefu;
                  }
                  const bool cond_unknown = kind == k_unknown_azan || kind == k_unknown_ovf;
                  Error want = Error::ok;
                  bool change = true;
                  if (unsup) want = Error::unsupported;
                  else if (badreg) want = Error::bad_register;
                  else if (cond_unknown) want = Error::unsupported_state;
                  else if (kind == k_false) change = false;
                  else if (bad_dom) want = Error::unsupported_number;
                  Machine e = m;
                  const Machine before = m;
                  const Error ge = exec_atomic(e, i, __LINE__);
                  if (ge != want) {
                    std::fprintf(stderr, "FAIL op%u fmask %02x badreg %u unused %u slots %u loop %u kind %u dom %u: "
                                 "execute %s want %s\n", o, fmask, badreg, unused, slots, loop, kind, bad_dom,
                                 name(ge), name(want));
                    ++failures;
                  }
                  if (ge == Error::ok) {
                    MT_CHECK(change ? (e.r[6] != before.r[6] || op == Op::comp_i32 || e.status != before.status)
                                    : e == before);
                    MT_CHECK(e.pc == before.pc && e.pending_slots == before.pending_slots &&
                             e.pc_stack == before.pc_stack && e.loop_stack == before.loop_stack);
                    Instruction j = i;  // unused fields really are ignored
                    j.ra = j.rs = j.rxa = j.rya = 0; j.ireg = 0; j.imm = 0;
                    if (!uses_rn(op)) j.rn = 0;
                    if (!uses_ry(op)) j.ry = 0;
                    Machine e2 = m;
                    MT_ERR(exec_atomic(e2, j, __LINE__), Error::ok);
                    MT_CHECK(e2 == e);
                  }
                  Machine s = m;
                  s.pm[s.pc] = stub8::word(i);
                  const Machine sb = s;
                  const Error gs = lab::v8::step(s);
                  if (gs != want) {
                    std::fprintf(stderr, "FAIL step op%u fmask %02x: %s want %s\n", o, fmask, name(gs), name(want));
                    ++failures;
                  }
                  if (gs != Error::ok) MT_CHECK(s == sb);
                  else MT_CHECK(s.pc == (slots == 1u ? 0x500u : 0x401u) && s.r == e.r && s.status == e.status);
                  ++checked;
                }
  }
  std::printf("checked %llu cases\n", static_cast<unsigned long long>(checked));
  return finish("machine.v8.fields");
}
