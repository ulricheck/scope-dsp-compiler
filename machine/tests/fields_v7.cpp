// machine.v7.fields: the DOMAIN_V7 §2 field checks (main 82f47d9) as a full
// sweep. For do_lce and do_lce_r, every subset of the field violations
// {imm >= 2^24, count >= 2^16, cond != TRUE, delayed, cop != nop, ELSE,
// rx != 0 (do_lce) / rx > 15 (do_lce_r), count != 0 (do_lce_r)} is run with
// and without a pending delay slot, and with machines whose domain checks
// would fail (6 loops, full PC stack, count 0). Expected: any field violation
// other than rx > 15 -> unsupported; else rx > 15 -> bad_register; else a
// pending slot -> bad_sequence; else the domain result. Also count != 0 on
// every non-DO op (all 24, every condition), with and without a loop and a
// slot, is unsupported before everything else, through execute() and step().
#include "check_v7.hpp"
#include "stub7.hpp"

using namespace mt7;

namespace {
enum Machines { plain, six_loops, full_stack, n_machines };
Machine make(unsigned kind, unsigned slots) {
  Machine m = sentinel_machine();
  m.pc = 0x200;
  m.r[3] = 4u;
  m.pending_slots = slots;
  m.pending_target = 0x300;
  if (kind == six_loops) {
    for (std::uint32_t k = 0; k < 6; ++k) {
      m.pc_stack.push_back(0x1F0 + k);
      m.loop_stack.push_back({0x260 - 3 * k, 2});
    }
  }
  if (kind == full_stack) m.pc_stack.assign(28, 0x40);
  return m;
}
}  // namespace

int main() {
  std::uint64_t checked = 0;
  for (Op op : {Op::do_lce, Op::do_lce_r})
    for (unsigned mask = 0; mask < 256u; ++mask)
      for (unsigned slots : {0u, 1u, 2u})
        for (unsigned kind = 0; kind < n_machines; ++kind) {
          const bool r = op == Op::do_lce_r;
          Instruction i = r ? do_lce_r(5, 3) : do_lce(5, 4);
          bool unsup = false, badreg = false;
          if (mask & 1u) { i.imm = (1u << 24) + mask; unsup = true; }
          if (mask & 2u) { i.count = 0x10000u + mask; unsup = true; }
          if (mask & 4u) { i.cond = static_cast<Cond>(1u + mask % 6u); unsup = true; }
          if (mask & 8u) { i.delayed = true; unsup = true; }
          if (mask & 16u) { i.cop = Op::add_i32; unsup = true; }
          if (mask & 32u) { i.else_compute = true; unsup = true; }
          if (mask & 64u) {
            if (r) { i.rx = 16u + mask; badreg = true; }
            else { i.rx = 1u + mask % 15u; unsup = true; }
          }
          if (mask & 128u) {
            if (r) { i.count = 1u + mask; unsup = true; }
            else if ((mask & 2u) == 0u) i.count = 0;  // do_lce count 0: a domain error, not a field error
          }
          const bool domain_bad = kind != plain || (!r && i.count == 0u);
          Error want = Error::ok;
          if (unsup) want = Error::unsupported;
          else if (badreg) want = Error::bad_register;
          else if (slots != 0u) want = Error::bad_sequence;
          else if (domain_bad) want = Error::unsupported_state;
          Machine m = make(kind, slots);
          const Error g = exec_atomic(m, i, __LINE__);
          Machine s = make(kind, slots);
          s.pm[s.pc] = stub7::word(i);
          const Machine sb = s;
          const Error gs = lab::v7::step(s);
          if (gs != Error::ok && !(s == sb)) { std::fprintf(stderr, "FAIL step changed machine\n"); ++failures; }
          if (g != want || gs != want) {
            std::fprintf(stderr, "FAIL op%u mask %02x slots %u kind %u: execute %s step %s want %s\n",
                         static_cast<unsigned>(op), mask, slots, kind, name(g), name(gs), name(want));
            ++failures;
          }
          if (want == Error::ok)
            MT_CHECK(m.loop_stack.size() == 1u && m.loop_stack[0].end == 0x205u &&
                     m.loop_stack[0].remaining == 4u && m.pc_stack == std::vector<std::uint32_t>{0x201} &&
                     s.pc == 0x201u && s.loop_stack == m.loop_stack);
          ++checked;
        }
  // count != 0 on every other op, before register, sequence, loop and condition checks
  for (unsigned op = 0; op < 24; ++op)
    for (unsigned c = 0; c < 7; ++c)
      for (unsigned kind = 0; kind < 2; ++kind)
        for (unsigned slots : {0u, 1u}) {
          Instruction i;
          i.op = static_cast<Op>(op);
          i.cond = static_cast<Cond>(c);
          i.rn = 99;  // would be bad_register
          i.count = c == 0 ? 0xFFFFFFFFu : 1u << c;
          Machine m = make(kind == 0 ? plain : six_loops, slots);
          MT_ERR(exec_atomic(m, i, __LINE__), Error::unsupported);
          m.pm[m.pc] = stub7::word(i);
          const Machine before = m;
          MT_ERR(lab::v7::step(m), Error::unsupported);
          MT_CHECK(m == before);
          i.count = 0;  // the same instruction without count: never `unsupported` for in-scope fields
          Instruction j = i;
          j.rn = 0;
          if (op == static_cast<unsigned>(Op::nop) && c == 0) {
            Machine k = make(plain, slots);
            MT_ERR(exec_atomic(k, j, __LINE__), Error::ok);
          }
          ++checked;
        }
  std::printf("checked %llu cases\n", static_cast<unsigned long long>(checked));
  return finish("machine.v7.fields");
}
