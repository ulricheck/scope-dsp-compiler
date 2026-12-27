// machine.v3.flags: DOMAIN_V3 status table, each op from initial status 00000
// and 7ffff (and a mixed pattern), full-machine comparison.
#include "check_v3.hpp"

using namespace mt3;

namespace {

// Run ins on a sentinel machine with r[1]=x, r[2]=y and the given initial mask;
// expect ok, r[0] = rbits if write, and the final status mask `want`.
void run(Op op, std::uint32_t x, std::uint32_t y, std::uint32_t init, bool write,
         std::uint32_t rbits, std::uint32_t want, unsigned line) {
  Machine m = sentinel_machine();
  m.r[1] = x;
  m.r[2] = y;
  m.status = status_of(init);
  Instruction ins = ins3(op, 0, 1, 2);
  const Machine before = m;
  const Error e = exec_atomic(m, ins, line);
  Machine ex = before;
  if (write) ex.r[0] = rbits;
  ex.status = status_of(want);
  if (e != Error::ok || !(m == ex)) {
    std::fprintf(stderr, "FAIL line %u: %s r0=%08x status=%05x want r0=%08x status=%05x\n", line,
                 name(e), m.r[0], mask(m.status), write ? rbits : before.r[0], want);
    ++failures;
  }
}

constexpr std::uint32_t ALU = 0x7fu;          // az av an ac as ai af
constexpr std::uint32_t MUL = 0x780u;         // mn mv mu mi
constexpr std::uint32_t AZ = 1u << 0, AV = 1u << 1, AN = 1u << 2, AC = 1u << 3, AF = 1u << 6;
constexpr std::uint32_t MN = 1u << 7, AOS = 1u << 13;

// Float ALU result: replace ALU bits with az/an/af pattern.
std::uint32_t alu_f(std::uint32_t init, bool az, bool an) {
  return (init & ~ALU) | (az ? AZ : 0u) | (an ? AN : 0u) | AF;
}
std::uint32_t mul_f(std::uint32_t init, bool mn) { return (init & ~MUL) | (mn ? MN : 0u); }
std::uint32_t alu_i(std::uint32_t init, bool az, bool an, bool av, bool ac) {
  return (init & ~ALU) | (az ? AZ : 0u) | (an ? AN : 0u) | (av ? AV : 0u) | (ac ? AC : 0u) |
         (av ? AOS : 0u);
}

}  // namespace

int main() {
  const std::uint32_t inits[] = {0x00000u, 0x7ffffu, 0x2a5a5u, 0x55a5au};
  for (std::uint32_t s : inits) {
    // mul_f32: MUL ASTAT only
    run(Op::mul_f32, 0x3f800000u, 0x3f000000u, s, true, 0x3f000000u, mul_f(s, false), __LINE__);
    run(Op::mul_f32, 0xbf800000u, 0x3f000000u, s, true, 0xbf000000u, mul_f(s, true), __LINE__);
    // mul_ssfr: as DOMAIN_V2
    run(Op::mul_ssfr, 0x80000000u, 0x40000000u, s, true, 0xc0000000u, mul_f(s, true), __LINE__);
    run(Op::mul_ssfr, 0x40000000u, 0x40000000u, s, true, 0x20000000u, mul_f(s, false), __LINE__);
    run(Op::mul_ssfr, 0u, 0x40000000u, s, true, 0u, mul_f(s, false), __LINE__);
    // add/sub: az=0, an=sign, af=1
    run(Op::add_f32, 0x3f800000u, 0x3f800000u, s, true, 0x40000000u, alu_f(s, false, false), __LINE__);
    run(Op::add_f32, 0x3f800000u, 0xc0000000u, s, true, 0xbf800000u, alu_f(s, false, true), __LINE__);
    run(Op::sub_f32, 0x3f800000u, 0x40000000u, s, true, 0xbf800000u, alu_f(s, false, true), __LINE__);
    run(Op::sub_f32, 0x40000000u, 0x3f800000u, s, true, 0x3f800000u, alu_f(s, false, false), __LINE__);
    // pass: az = (x == +0), an = sign
    run(Op::pass_f32, 0u, 0u, s, true, 0u, alu_f(s, true, false), __LINE__);
    run(Op::pass_f32, 0xc0000000u, 0u, s, true, 0xc0000000u, alu_f(s, false, true), __LINE__);
    run(Op::pass_f32, 0x3f800000u, 0u, s, true, 0x3f800000u, alu_f(s, false, false), __LINE__);
    // comp: az = (x == y), an = (x < y), no register write
    run(Op::comp_f32, 0x3f800000u, 0x3f800000u, s, false, 0, alu_f(s, true, false), __LINE__);
    run(Op::comp_f32, 0x3f000000u, 0x3f800000u, s, false, 0, alu_f(s, false, true), __LINE__);
    run(Op::comp_f32, 0x3f800000u, 0x3f000000u, s, false, 0, alu_f(s, false, false), __LINE__);
    run(Op::comp_f32, 0xbf800000u, 0x00000000u, s, false, 0, alu_f(s, false, true), __LINE__);
    run(Op::comp_f32, 0x00000000u, 0x00000000u, s, false, 0, alu_f(s, true, false), __LINE__);
    run(Op::comp_f32, 0xc0000000u, 0xbf800000u, s, false, 0, alu_f(s, false, true), __LINE__);
    run(Op::comp_f32, 0xbf800000u, 0xc0000000u, s, false, 0, alu_f(s, false, false), __LINE__);
    // add_i32: az an av ac, as=ai=af=0, aos |= av
    run(Op::add_i32, 1u, 2u, s, true, 3u, alu_i(s, false, false, false, false) | (s & AOS), __LINE__);
    run(Op::add_i32, 0xffffffffu, 1u, s, true, 0u, alu_i(s, true, false, false, true) | (s & AOS), __LINE__);
    run(Op::add_i32, 0x7fffffffu, 1u, s, true, 0x80000000u, alu_i(s, false, true, true, false), __LINE__);
    run(Op::add_i32, 0x80000000u, 0x80000000u, s, true, 0u, alu_i(s, true, false, true, true), __LINE__);
    run(Op::add_i32, 0x80000000u, 0xffffffffu, s, true, 0x7fffffffu, alu_i(s, false, false, true, true), __LINE__);
    run(Op::add_i32, 0xfffffffeu, 0xffffffffu, s, true, 0xfffffffdu, alu_i(s, false, true, false, true) | (s & AOS), __LINE__);
    run(Op::add_i32, 0u, 0u, s, true, 0u, alu_i(s, true, false, false, false) | (s & AOS), __LINE__);
    // loads, stores, load_imm, jump, nop: status unchanged
    {
      Machine m = sentinel_machine();
      m.status = status_of(s);
      m.dm[0x5002] = 0x80000000u;
      MT_ERR(exec_atomic(m, mem(Op::dm_load_abs, 3, 0x5002), __LINE__), Error::ok);
      MT_ERR(exec_atomic(m, mem(Op::dm_store_abs, 3, 0x5003), __LINE__), Error::ok);
      MT_ERR(exec_atomic(m, mem(Op::load_imm, 4, 0u), __LINE__), Error::ok);
      Instruction nop;
      nop.op = Op::nop;
      MT_ERR(exec_atomic(m, nop, __LINE__), Error::ok);
      m.i[0] = 0x5000u;
      MT_ERR(exec_atomic(m, mem(Op::dm_load, 5, 2, 0), __LINE__), Error::ok);
      MT_ERR(exec_atomic(m, jump(0x10), __LINE__), Error::ok);
      MT_CHECK(mask(m.status) == s);
    }
  }
  // mask encoding sanity (DOMAIN_V3 text encoding)
  MT_CHECK(mask(status_of(0x7ffffu)) == 0x7ffffu);
  Status one;
  one.mis = true;
  MT_CHECK(mask(one) == 0x40000u);
  one = Status{};
  one.af = true;
  MT_CHECK(mask(one) == 0x40u);
  return finish("machine.v3.flags");
}
