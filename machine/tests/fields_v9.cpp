// machine.v9.fields: the field rules and the DOMAIN_V9 §4 error order for the
// 11 D-029 moves, as a full sweep. For each op, every subset of the field
// violations {delayed, cop != nop, ELSE, count != 0, a known COND != TRUE, an
// unknown cond value, Type 4 imm >= 64 (Type 4 only), a bad dag class (dag
// ops: none or an unknown value; other ops: dag != none)} is combined with an
// out-of-range used register (rn, ireg, mreg where used), sentinel values in
// every unused field, a pending delay slot (0/1/2), an active loop, and the
// domain state (in domain, unsupported_state by each §3 rule, bad_address).
// Expected (first match): field violation -> unsupported; used register out
// of range -> bad_register; §3 domain -> unsupported_state; access ->
// bad_address; else ok. Delay slots and loops never affect a move. Checked
// through execute() and step(), with bit-identity on every error.
#include "check_v9.hpp"
#include "stub9.hpp"

using namespace mt9;

namespace {
bool type3(Op o) { return o == Op::dm_load_post || o == Op::dm_store_post || o == Op::dm_load_pre || o == Op::dm_store_pre; }
bool type4(Op o) {
  return o == Op::dm_load_post6 || o == Op::dm_store_post6 || o == Op::dm_load_pre6 || o == Op::dm_store_pre6;
}
bool dagop(Op o) { return o == Op::dag_load_imm || o == Op::dag_load_abs || o == Op::dag_store_abs; }
bool post(Op o) {
  return o == Op::dm_load_post || o == Op::dm_store_post || o == Op::dm_load_post6 || o == Op::dm_store_post6;
}
bool load(Op o) {
  return o == Op::dm_load_post || o == Op::dm_load_pre || o == Op::dm_load_post6 || o == Op::dm_load_pre6;
}
enum Dom { d_ok, d_i7, d_rule, d_addr, n_dom };
}  // namespace

int main() {
  std::uint64_t checked = 0;
  // sentinel_machine with only the DM words this sweep touches (fast copies).
  Machine light = sentinel_machine();
  light.dm.clear();
  for (std::uint32_t w : {0x5003u, 0x5004u, 0x6003u, 0x6004u}) light.dm[w] = 0x10000000u + w;
  for (unsigned o = static_cast<unsigned>(Op::dm_load_post); o <= static_cast<unsigned>(Op::dag_store_abs); ++o) {
    const Op op = static_cast<Op>(o);
    for (unsigned fmask = 0; fmask < 256u; ++fmask)
      for (unsigned badreg = 0; badreg < 4u; ++badreg)  // 0 none, 1 rn, 2 ireg, 3 mreg (if used)
        for (unsigned unused = 0; unused < 2u; ++unused)
          for (unsigned slots : {0u, 1u, 2u})
            for (unsigned loop = 0; loop < 2u; ++loop)
              for (unsigned dom = 0; dom < n_dom; ++dom) {
                if ((fmask & 64u) && !type4(op)) continue;
                if (badreg == 1 && dagop(op)) continue;
                if (badreg == 3 && !type3(op)) continue;
                if ((dom == d_i7 || dom == d_rule) && !post(op)) continue;
                if (dom == d_addr && op == Op::dag_load_imm) continue;
                if (dom == d_i7 && badreg == 2) continue;
                Machine m = light;
                m.pc = 0x400;
                m.pending_slots = slots;
                m.pending_target = 0x500;
                if (loop) { m.pc_stack = {0x3f0}; m.loop_stack = {{0x420, 5}}; }
                Instruction i;
                i.op = op;
                i.rn = 6;
                const unsigned a = dom == d_i7 ? 7u : 2u;
                i.ireg = a;
                i.mreg = 3;
                if (type4(op)) i.imm = 1u;
                if (dagop(op)) { i.dag = static_cast<Dag>(1u + fmask % 4u); i.imm = op == Op::dag_store_abs ? 0x7004u : 0x5004u; }
                // DAG state: circular buffer B = 0x5000, L = 4 (Type 3), linear (Type 4 post),
                // ignored (premodify); M3 = +1.
                m.m[3] = 1u;
                m.i[a] = 0x5003u;
                m.b[a] = type3(op) && post(op) ? 0x5000u : 0x9000u;
                m.l[a] = type4(op) && post(op) ? 0u : 4u;
                if (dom == d_rule) {
                  if (type4(op)) m.l[a] = 4u;  // Type 4 postmodify with L != 0
                  else m.i[a] = 0x5004u;       // I = B + L
                }
                if (dom == d_addr) {  // load from write-only / store to read-only memory
                  const std::uint32_t base = load(op) ? 0x7000u : 0x6000u;
                  if (dagop(op)) i.imm = 0x8000u;  // unmapped
                  else if (type3(op) && post(op)) { m.b[a] = base; m.i[a] = base + 3u; }
                  else m.i[a] = post(op) ? base + 3u : base + 2u;
                }
                bool unsup = false;
                if (fmask & 1u) { i.delayed = true; unsup = true; }
                if (fmask & 2u) { i.cop = (fmask & 4u) ? Op::add_i32 : Op::dm_load_post; unsup = true; }
                if (fmask & 4u) { i.else_compute = true; unsup = true; }
                if (fmask & 8u) { i.count = 1u + fmask; unsup = true; }
                if (fmask & 16u) { i.cond = static_cast<Cond>(1u + fmask % 6u); unsup = true; }
                if (fmask & 32u) { i.cond = static_cast<Cond>(7u + fmask % 3u); unsup = true; }
                if (fmask & 64u) { i.imm = 64u + fmask; unsup = true; }
                if (fmask & 128u) {
                  i.dag = dagop(op) ? ((fmask & 1u) ? Dag::none : static_cast<Dag>(5u + fmask)) : Dag::l;
                  unsup = true;
                }
                if (badreg == 1) i.rn = 16u + fmask;
                if (badreg == 2) i.ireg = 8u + fmask % 3u;
                if (badreg == 3) i.mreg = 8u + fmask;
                if (unused) {
                  i.rx = 40; i.ry = 41; i.ra = 42; i.rs = 43; i.rxa = 44; i.rya = 45;
                  if (dagop(op)) i.rn = 200u;
                  if (!type3(op)) i.mreg = 77u;
                  if (type3(op)) i.imm = 0xdeadbeefu;
                }
                Error want = Error::ok;
                if (unsup) want = Error::unsupported;
                else if (badreg) want = Error::bad_register;
                else if (dom == d_i7 || dom == d_rule) want = Error::unsupported_state;
                else if (dom == d_addr) want = Error::bad_address;
                Machine e = m;
                const Machine before = m;
                const Error ge = exec_atomic(e, i, __LINE__);
                if (ge != want) {
                  std::fprintf(stderr, "FAIL op%u fmask %02x badreg %u unused %u slots %u loop %u dom %u: "
                               "execute %s want %s\n", o, fmask, badreg, unused, slots, loop, dom,
                               name(ge), name(want));
                  ++failures;
                }
                if (ge == Error::ok) {
                  MT_CHECK(!(e == before));
                  MT_CHECK(e.pc == before.pc && e.pending_slots == before.pending_slots &&
                           e.pc_stack == before.pc_stack && e.loop_stack == before.loop_stack &&
                           e.status == before.status && e.regions == before.regions);
                  if (post(op) && type3(op)) MT_CHECK(e.i[a] == 0x5000u);  // circular wrap
                  if (post(op) && type4(op)) MT_CHECK(e.i[a] == 0x5004u);
                  if (!post(op) && !dagop(op)) MT_CHECK(e.i == before.i);
                  Instruction j = i;  // unused fields really are ignored
                  j.rx = j.ry = j.ra = j.rs = j.rxa = j.rya = 0;
                  if (dagop(op)) j.rn = 0;
                  if (!type3(op)) j.mreg = 0;
                  if (type3(op)) j.imm = 0;
                  Machine e2 = m;
                  MT_ERR(exec_atomic(e2, j, __LINE__), Error::ok);
                  MT_CHECK(e2 == e);
                }
                Machine s = m;
                s.pm[s.pc] = stub9::word(i);
                const Machine sb = s;
                const Error gs = lab::v9::step(s);
                if (gs != want) {
                  std::fprintf(stderr, "FAIL step op%u fmask %02x dom %u: %s want %s\n", o, fmask, dom, name(gs),
                               name(want));
                  ++failures;
                }
                if (gs != Error::ok) {
                  MT_CHECK(s == sb);
                } else {
                  MT_CHECK(s.pc == (slots == 1u ? 0x500u : 0x401u) && s.r == e.r && s.i == e.i && s.m == e.m &&
                           s.l == e.l && s.b == e.b && s.dm == e.dm);
                  MT_CHECK(s.pending_slots == (slots == 0u ? 0u : slots - 1u));
                }
                ++checked;
                if (failures > 20) return finish("machine.v9.fields");
              }
  }
  std::printf("checked %llu cases\n", static_cast<unsigned long long>(checked));
  return finish("machine.v9.fields");
}
