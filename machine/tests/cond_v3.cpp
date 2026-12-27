// machine.v3.cond: conditions on compute ops (DOMAIN_V3 "Conditions").
// Every condition x every (az, an, av, ac, af) combination x every compute op.
#include "check_v3.hpp"

using namespace mt3;

namespace {

const Cond conds[] = {Cond::always, Cond::eq, Cond::ne, Cond::lt, Cond::ge, Cond::le, Cond::gt};
const Op computes[] = {Op::mul_f32, Op::mul_ssfr, Op::add_f32, Op::sub_f32,
                       Op::pass_f32, Op::comp_f32, Op::add_i32};

// expected: 1 taken, 0 skipped, -1 unsupported_state (written as explicit cases)
int expected(Cond c, bool az, bool an) {
  if (c == Cond::always) return 1;
  if (c == Cond::eq) return az;
  if (c == Cond::ne) return !az;
  if (az && an) return -1;
  if (c == Cond::lt) return an;
  if (c == Cond::ge) return !an;
  if (c == Cond::le) return an || az;
  return !(an || az);  // gt
}

}  // namespace

int main() {
  for (Op op : computes)
    for (Cond c : conds)
      for (unsigned bits = 0; bits < 32; ++bits) {
        const bool az = bits & 1u, an = bits & 2u, av = bits & 4u, ac = bits & 8u, af = bits & 16u;
        for (int domain = 0; domain < 2; ++domain) {
          Machine m = sentinel_machine();
          m.status.az = az; m.status.an = an; m.status.av = av; m.status.ac = ac; m.status.af = af;
          // in-domain operands (1.0, 0.5 / 0.5 fractions) or out-of-domain (NaN, (a))
          m.r[1] = domain ? 0x3f800000u : 0x7fc00000u;
          m.r[2] = domain ? 0x3f000000u : 0x7fc00000u;
          if (op == Op::mul_ssfr) m.r[1] = m.r[2] = domain ? 0x40000000u : 0x80000000u;
          const Machine before = m;
          const Error e = exec_atomic(m, ins3(op, 3, 1, 2, c), __LINE__);
          const int x = expected(c, az, an);
          Error want = Error::ok;
          if (x < 0) want = Error::unsupported_state;
          else if (x == 1 && !domain && op != Op::add_i32) want = Error::unsupported_number;
          if (e != want) {
            std::fprintf(stderr, "FAIL op%u cond%u bits%02x dom%d: got %s want %s\n",
                         static_cast<unsigned>(op), static_cast<unsigned>(c), bits, domain, name(e),
                         name(want));
            ++failures;
          }
          // skipped: nothing changes at all (and no numeric domain check)
          if (x == 0 && !(m == before)) {
            std::fprintf(stderr, "FAIL op%u cond%u bits%02x: skipped instruction changed state\n",
                         static_cast<unsigned>(op), static_cast<unsigned>(c), bits);
            ++failures;
          }
          if (x == 1 && e == Error::ok && m == before && op != Op::comp_f32) {
            // taken compute ops write rn (value differs from the sentinel)
            std::fprintf(stderr, "FAIL op%u cond%u: taken but no change\n",
                         static_cast<unsigned>(op), static_cast<unsigned>(c));
            ++failures;
          }
        }
      }
  // Condition evaluated on the status before the instruction: COMP that flips AN
  // is still governed by the old AN.
  {
    Machine m = sentinel_machine();
    m.status.az = false; m.status.an = false;
    m.r[1] = 0x3f000000u; m.r[2] = 0x3f800000u;  // 0.5 < 1 would set AN
    MT_ERR(exec_atomic(m, ins3(Op::comp_f32, 0, 1, 2, Cond::lt), __LINE__), Error::ok);
    MT_CHECK(!m.status.an);  // skipped
    MT_ERR(exec_atomic(m, ins3(Op::comp_f32, 0, 1, 2, Cond::ge), __LINE__), Error::ok);
    MT_CHECK(m.status.an && m.status.af);  // taken
  }
  // bad_register before the condition; unsupported before bad_register.
  {
    Machine m = sentinel_machine();
    m.status.az = m.status.an = true;  // LT would be unsupported_state
    MT_ERR(exec_atomic(m, ins3(Op::add_f32, 16, 1, 2, Cond::lt), __LINE__), Error::bad_register);
    MT_ERR(exec_atomic(m, ins3(Op::comp_f32, 99, 1, 2, Cond::lt), __LINE__), Error::unsupported_state);  // rn unused
    MT_ERR(exec_atomic(m, ins3(Op::comp_f32, 0, 1, 16, Cond::eq), __LINE__), Error::bad_register);
    MT_ERR(exec_atomic(m, ins3(Op::pass_f32, 0, 1, 99, Cond::ne), __LINE__), Error::ok);  // ry unused; NE false
    MT_ERR(exec_atomic(m, ins3(Op::add_f32, 0, 1, 2, static_cast<Cond>(9)), __LINE__), Error::unsupported);
    MT_ERR(exec_atomic(m, ins3(Op::add_f32, 16, 1, 2, static_cast<Cond>(9)), __LINE__), Error::unsupported);
    // a condition on a non-compute op is outside the contract
    Instruction ld = mem(Op::dm_load_abs, 0, 0x5000);
    ld.cond = Cond::eq;
    MT_ERR(exec_atomic(m, ld, __LINE__), Error::unsupported);
    Instruction j = jump(0x10);
    j.cond = Cond::always;
    MT_ERR(exec_atomic(m, j, __LINE__), Error::ok);
    m.pending_slots = 0;
    j.cond = Cond::ne;
    MT_ERR(exec_atomic(m, j, __LINE__), Error::unsupported);
    Instruction n;
    n.op = Op::nop;
    n.cond = Cond::lt;
    MT_ERR(exec_atomic(m, n, __LINE__), Error::unsupported);
  }
  // Every register field each op uses is bounds-checked (bad_register), and the
  // fields it does not use are ignored (field table in contract_v3.hpp).
  {
    struct U { Op op; bool rn, rx, ry; };
    const U uses[] = {{Op::mul_f32, 1, 1, 1}, {Op::mul_ssfr, 1, 1, 1}, {Op::add_f32, 1, 1, 1},
                      {Op::sub_f32, 1, 1, 1}, {Op::add_i32, 1, 1, 1}, {Op::pass_f32, 1, 1, 0},
                      {Op::comp_f32, 0, 1, 1}};
    for (const U& u : uses)
      for (unsigned f = 0; f < 3; ++f) {
        Machine m = sentinel_machine();
        m.r[1] = m.r[2] = 0x3f800000u;
        Instruction i = ins3(u.op, 3, 1, 2);
        (f == 0 ? i.rn : f == 1 ? i.rx : i.ry) = 16;
        const bool used = f == 0 ? u.rn : f == 1 ? u.rx : u.ry;
        const Error e = exec_atomic(m, i, __LINE__);
        if (e != (used ? Error::bad_register : Error::ok)) {
          std::fprintf(stderr, "FAIL op%u field%u: %s\n", static_cast<unsigned>(u.op), f, name(e));
          ++failures;
        }
      }
  }
  return finish("machine.v3.cond");
}
