// machine.v11.rnd32: hand-derived DOMAIN_V11 §3 vectors under RND32 = 0 and
// RND32 = 1, through execute() (atomicity checked on every call) and, for the
// kernels, through step() with the v11 stub decoder.
//
// Notation: a register is r:x (r = bits 39:8, x = bits 7:0). F40(r, x) has
// sign r[31], exponent E = r[30:23], 31-bit fraction {r[22:0], x} (UM pp.
// 2-4/2-5), value (1 + fraction / 2^31) * 2^(E - 127). Under RND32 = 0 the
// result is RN_32 (UM p. 2-15 "40-bit results", p. 2-33 "rounding the mantissa
// to thirty-one bits"; ties to even UM p. 2-8); under RND32 = 1 inputs are
// flushed (x read as 0, UM pp. 2-15, 2-33) and the result is RN_24 with x = 0.
// Every value was derived by hand (comments) and cross-checked against an
// exact rational model outside the repository.
#include "check_v11.hpp"
#include "stub11.hpp"

using namespace mt11;

namespace {

Machine mach(std::uint32_t mode1) {
  Machine m = sentinel_machine(mode1);
  return m;
}
Instruction un(Op op, unsigned rn, unsigned rx) { return op3(op, rn, rx, 0); }
Instruction store_abs(unsigned rn, std::uint32_t a) {
  Instruction i;
  i.op = Op::dm_store_abs; i.rn = rn; i.imm = a;
  return i;
}
Instruction load_imm(unsigned rn, std::uint32_t v) {
  Instruction i;
  i.op = Op::load_imm; i.rn = rn; i.imm = v;
  return i;
}
#define EXEC(m, ins) exec_atomic((m), (ins), __LINE__)
#define R40(m, k, R, X) MT_CHECK((m).r[k] == (R) && (m).x[k] == (X))

void mul_24_vs_32() {
  // (a) 1.5 * (1 + 2^-23) = 1.5 + 2^-23 + 2^-24.
  //   RND32 = 0: exact in 32 bits: fraction 0.5 + 2^-23 + 2^-24 -> bits 30, 8, 7
  //     = 0x40000180 -> r = 3fc00001, x = 80.
  //   RND32 = 1: halfway between 1.5 + 2^-23 (LSB 1) and 1.5 + 2^-22 -> even: 3fc00002:00.
  for (std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    Machine m = mach(mode1);
    set40(m, 1, 0x3fc00000u, 0); set40(m, 2, 0x3f800001u, 0);
    MT_ERR(EXEC(m, op3(Op::mul_f32, 3, 1, 2)), Error::ok);
    if (mode1 == rnd32_0) R40(m, 3, 0x3fc00001u, 0x80u);
    else R40(m, 3, 0x3fc00002u, 0x00u);
    MT_CHECK(!m.status.mn);
    // Store of the 40-bit result: r is written, x dropped (truncation, UM p. 5-40).
    // Rounding 3fc00001:80 (a tie) to 32 bits would give 3fc00002; truncation gives 3fc00001.
    MT_ERR(EXEC(m, store_abs(3, 0x5003u)), Error::ok);
    MT_CHECK(m.dm.at(0x5003u) == (mode1 == rnd32_0 ? 0x3fc00001u : 0x3fc00002u));
  }
}

void pinned_gain_f32() {
  // Studio T2 lab_gain_f32 pred7 (integration/studio_kit/observed/t2-20261228-182048.tsv,
  // OBS: got bcdd9efd; lab::v10 predicted bcdd9efe). Sx = 0xa9667c00, Sy = 0xa7755500
  // (both E = 0x7c): the exact product's 32-bit significand is ...9efd:f3 followed by
  // bits below half an ulp_32, so RN_32 = bcdd9efd:f3. At 24 bits the dropped part
  // starts with f3 > 0x80 (more than half an ulp_24), so RN_24 = bcdd9efe:00.
  // A store keeps r: bcdd9efd (RND32 = 0), bcdd9efe (RND32 = 1).
  for (std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    Machine m = mach(mode1);
    set40(m, 4, 0x3e29667cu, 0); set40(m, 5, 0xbe277555u, 0);
    MT_ERR(EXEC(m, op3(Op::mul_f32, 6, 4, 5)), Error::ok);
    if (mode1 == rnd32_0) R40(m, 6, 0xbcdd9efdu, 0xf3u);
    else R40(m, 6, 0xbcdd9efeu, 0x00u);
    MT_CHECK(m.status.mn);
    MT_ERR(EXEC(m, store_abs(6, 0x5007u)), Error::ok);
    MT_CHECK(m.dm.at(0x5007u) == (mode1 == rnd32_0 ? 0xbcdd9efdu : 0xbcdd9efeu));
  }
}

void ties_32() {
  // ulp_32(1) = 2^-31; 2^-32 = 0x2f800000 (E = 95) is half of it.
  for (std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    const bool r0 = mode1 == rnd32_0;
    Machine m = mach(mode1);
    set40(m, 0, 0x3f800000u, 0x00u); set40(m, 1, 0x2f800000u, 0); set40(m, 2, 0x3f800000u, 0x01u);
    // 1 + 2^-32: tie between 1 (even) and 1 + 2^-31 -> 1.  RND32 = 1: 1 + 2^-32 -> 1.
    MT_ERR(EXEC(m, op3(Op::add_f32, 3, 0, 1)), Error::ok);
    R40(m, 3, 0x3f800000u, 0x00u);
    // (1 + 2^-31) + 2^-32: tie between x = 01 (odd) and x = 02 -> 02.
    // RND32 = 1: R2 is flushed to 1.0 -> 1 + 2^-32 -> 3f800000:00.
    MT_ERR(EXEC(m, op3(Op::add_f32, 4, 2, 1)), Error::ok);
    R40(m, 4, 0x3f800000u, r0 ? 0x02u : 0x00u);
    // 1.5 * (1 + 2^-31) = 1.5 + 2^-31 + 2^-32: tie between x = 01 and 02 -> 02.
    // RND32 = 1: 1.5 * 1 = 1.5.
    set40(m, 5, 0x3fc00000u, 0);
    MT_ERR(EXEC(m, op3(Op::mul_f32, 6, 5, 2)), Error::ok);
    R40(m, 6, 0x3fc00000u, r0 ? 0x02u : 0x00u);
    // 1 - 2^-33 (2^-33 = 0x2f000000): one-bit cancellation; halfway between
    // 1 - 2^-32 (all ones, odd) and 1 -> 1.  1 - 2^-33(1 + 2^-23) -> 3f7fffff:ff.
    set40(m, 7, 0x2f000000u, 0); set40(m, 8, 0x2f000001u, 0);
    MT_ERR(EXEC(m, op3(Op::sub_f32, 9, 0, 7)), Error::ok);
    R40(m, 9, 0x3f800000u, 0x00u);
    MT_ERR(EXEC(m, op3(Op::sub_f32, 10, 0, 8)), Error::ok);
    R40(m, 10, r0 ? 0x3f7fffffu : 0x3f800000u, r0 ? 0xffu : 0x00u);
  }
}

void x_operands() {
  for (std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    const bool r0 = mode1 == rnd32_0;
    Machine m = mach(mode1);
    // (1 + 2^-24) + (1 + 2^-24) = 2 + 2^-23 = 2(1 + 2^-24): x = 80 at E = 128.
    set40(m, 0, 0x3f800000u, 0x80u);
    MT_ERR(EXEC(m, op3(Op::add_f32, 1, 0, 0)), Error::ok);
    R40(m, 1, 0x40000000u, r0 ? 0x80u : 0x00u);
    // pass / abs / neg keep the operand's 40 bits (§3.2); RND32 = 1 flushes x.
    set40(m, 2, 0xbf800000u, 0x05u);
    MT_ERR(EXEC(m, un(Op::pass_f32, 3, 2)), Error::ok);
    R40(m, 3, 0xbf800000u, r0 ? 0x05u : 0x00u);
    MT_ERR(EXEC(m, un(Op::abs_f32, 4, 2)), Error::ok);
    R40(m, 4, 0x3f800000u, r0 ? 0x05u : 0x00u);
    MT_CHECK(m.status.as && !m.status.an && !m.status.az);
    MT_ERR(EXEC(m, un(Op::neg_f32, 5, 2)), Error::ok);
    R40(m, 5, 0x3f800000u, r0 ? 0x05u : 0x00u);
    // r = 0, x = 1: exponent 0 with a nonzero fraction, outside N0_40 under
    // RND32 = 0; flushed to +0 under RND32 = 1.
    set40(m, 6, 0u, 0x01u);
    const Machine before = m;
    MT_ERR(EXEC(m, un(Op::pass_f32, 7, 6)), r0 ? Error::unsupported_number : Error::ok);
    if (r0) MT_CHECK(m == before);
    else { R40(m, 7, 0u, 0u); MT_CHECK(m.status.az); }
    // neg of r = 0, x = 1: RND32 = 1 sees +0 -> unsupported_number (-0), as v0.10.
    MT_ERR(EXEC(m, un(Op::neg_f32, 7, 6)), Error::unsupported_number);
    // -0 with x != 0 is outside N0_40 in both modes.
    set40(m, 8, 0x80000000u, 0x01u);
    MT_ERR(EXEC(m, op3(Op::mul_f32, 9, 8, 0)), Error::unsupported_number);
  }
}

void bounds_40() {
  for (std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    const bool r0 = mode1 == rnd32_0;
    Machine m = mach(mode1);
    // Largest finite F40 (2 - 2^-31) * 2^127 = 7f7fffff:ff, plus half its ulp
    // (2^95 = 6f000000): tie, LSB odd -> 2^128 -> overflow (rule 4, F40 bound).
    // RND32 = 1: 7f7fffff + 2^95 is below half of ulp_24 = 2^104 -> 7f7fffff.
    set40(m, 0, 0x7f7fffffu, 0xffu); set40(m, 1, 0x6f000000u, 0);
    MT_ERR(EXEC(m, op3(Op::add_f32, 2, 0, 1)), r0 ? Error::unsupported_number : Error::ok);
    if (!r0) R40(m, 2, 0x7f7fffffu, 0u);
    // max40 * 1 is in domain and exact.
    set40(m, 3, 0x3f800000u, 0);
    MT_ERR(EXEC(m, op3(Op::mul_f32, 4, 0, 3)), Error::ok);
    R40(m, 4, 0x7f7fffffu, r0 ? 0xffu : 0u);
    // Tiny before rounding: (2^-126 + 2^-157) - 2^-126 = 2^-157 under RND32 = 0;
    // a zero sum under RND32 = 1. Both rejected.
    set40(m, 5, 0x00800000u, 0x01u); set40(m, 6, 0x00800000u, 0x00u);
    MT_ERR(EXEC(m, op3(Op::sub_f32, 7, 5, 6)), Error::unsupported_number);
    // 2^-126 * (1 - 2^-32) < 2^-126: tiny in both modes (RND32 = 1: 2^-126 * (1 - 2^-24)).
    set40(m, 8, 0x3f7fffffu, 0xffu);
    MT_ERR(EXEC(m, op3(Op::mul_f32, 9, 6, 8)), Error::unsupported_number);
  }
}

void comp_min_max() {
  // comp of equal r, different x (§3.2: exact F40 values).
  for (std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    const bool r0 = mode1 == rnd32_0;
    Machine m = mach(mode1);
    set40(m, 0, 0x3f800000u, 0x00u); set40(m, 1, 0x3f800000u, 0x01u);
    Instruction c = op3(Op::comp_f32, 0, 0, 1);
    MT_ERR(EXEC(m, c), Error::ok);
    MT_CHECK(m.status.az == !r0 && m.status.an == r0 && m.status.af);
    c.rx = 1; c.ry = 0;
    MT_ERR(EXEC(m, c), Error::ok);
    MT_CHECK(m.status.az == !r0 && !m.status.an);
    MT_ERR(EXEC(m, op3(Op::min_f32, 2, 1, 0)), Error::ok);
    R40(m, 2, 0x3f800000u, 0x00u);
    MT_ERR(EXEC(m, op3(Op::max_f32, 3, 0, 1)), Error::ok);
    R40(m, 3, 0x3f800000u, r0 ? 0x01u : 0x00u);
    // negative: -1 - 2^-31 < -1
    set40(m, 4, 0xbf800000u, 0x01u); set40(m, 5, 0xbf800000u, 0x00u);
    MT_ERR(EXEC(m, op3(Op::min_f32, 6, 5, 4)), Error::ok);
    R40(m, 6, 0xbf800000u, r0 ? 0x01u : 0x00u);
    MT_ERR(EXEC(m, op3(Op::comp_f32, 0, 4, 5)), Error::ok);
    MT_CHECK(m.status.an == r0 && m.status.az == !r0);
  }
}

void fix_near_half() {
  for (std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    const bool r0 = mode1 == rnd32_0;
    Machine m = mach(mode1);
    // 40200000:02 = 2.5 + 2^-29 (ulp_32 at E = 128 is 2^-30): FIX -> 3 (above
    // half); flushed 2.5 -> tie -> 2. TRUNC -> 2 in both.
    set40(m, 0, 0x40200000u, 0x02u);
    MT_ERR(EXEC(m, un(Op::fix_f32, 1, 0)), Error::ok);
    R40(m, 1, r0 ? 3u : 2u, 0u);  // fixed-point result: x = 0
    MT_ERR(EXEC(m, un(Op::trunc_f32, 2, 0)), Error::ok);
    R40(m, 2, 2u, 0u);
    // 3f000000:01 = 0.5 + 2^-32: FIX -> 1; flushed 0.5 -> tie -> 0.
    set40(m, 3, 0x3f000000u, 0x01u);
    MT_ERR(EXEC(m, un(Op::fix_f32, 4, 3)), Error::ok);
    R40(m, 4, r0 ? 1u : 0u, 0u);
    // bf000000:01 = -(0.5 + 2^-32): FIX -> -1; flushed -0.5 -> 0.
    set40(m, 5, 0xbf000000u, 0x01u);
    MT_ERR(EXEC(m, un(Op::fix_f32, 6, 5)), Error::ok);
    R40(m, 6, r0 ? 0xffffffffu : 0u, 0u);
    // 401fffff:ff = 2.5 - 2^-30 -> 2 in both modes.
    set40(m, 7, 0x401fffffu, 0xffu);
    MT_ERR(EXEC(m, un(Op::fix_f32, 8, 7)), Error::ok);
    R40(m, 8, 2u, 0u);
    // FIX BY: 3f000000:01 * 2^1 = 1 + 2^-31 -> 1.
    set40(m, 9, 1u, 0x77u);  // scale register: fixed-point read of r only
    MT_ERR(EXEC(m, op3(Op::fix_by_f32, 10, 3, 9)), Error::ok);
    R40(m, 10, 1u, 0u);
    // O11-1: 4effffff:ff = 2^31 - 1/2 (E + s = 157): FIX rounds to 2^31 -> excluded
    // (RND32 = 0); flushed 4effffff -> 0x7fffff80. TRUNC -> 0x7fffffff / 0x7fffff80.
    set40(m, 11, 0x4effffffu, 0xffu);
    MT_ERR(EXEC(m, un(Op::fix_f32, 12, 11)), r0 ? Error::unsupported_number : Error::ok);
    if (!r0) R40(m, 12, 0x7fffff80u, 0u);
    MT_ERR(EXEC(m, un(Op::trunc_f32, 12, 11)), Error::ok);
    R40(m, 12, r0 ? 0x7fffffffu : 0x7fffff80u, 0u);
    // Domain edges unchanged: 2^31 (4f000000:00) is out; with x != 0 too.
    set40(m, 13, 0x4f000000u, 0x01u);
    MT_ERR(EXEC(m, un(Op::fix_f32, 14, 13)), Error::unsupported_number);
    // TRUNC of -1 < v < 0 still excluded: bf7fffff:ff.
    set40(m, 13, 0xbf7fffffu, 0xffu);
    MT_ERR(EXEC(m, un(Op::trunc_f32, 14, 13)), Error::unsupported_number);
  }
}

void float_then_mul() {
  // q31_pan's path (HV-float40): FLOAT 0x7fffffff = 2^31 - 1 exactly, 31 bits:
  // significand 0xfffffffe, E = 157 -> 4effffff:fe in both modes (§3.3).
  //   * 0.75: (2^31 - 1) * 3 / 4 = 0x17ffffffd / 4, 33 bits; RN_32: drop one bit,
  //     a tie, LSB of 0xbffffffe even -> 0x5fffffff exactly = 4ebfffff:fe; FIX -> 5fffffff.
  //     RND32 = 1: flushed 4effffff = (2^24 - 1) * 2^7; * 0.75 = 3(2^24 - 1) * 2^5,
  //     0x2fffffd (26 bits) -> RN_24 = 0xbfffff -> 4ebfffff:00; FIX -> 5fffff80.
  //   * 0.25: exact both: 4dffffff:fe -> FIX 2^29 - 1/4 -> 20000000;
  //     RND32 = 1: 4dffffff:00 -> FIX 1fffffe0.
  // Consistent with studio T2 q31_pan edge:in=7fffffff (OBS got 5fffffff and
  // 20000000; lab::v10 predicted 5fffff80 and 1fffffe0).
  for (std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    const bool r0 = mode1 == rnd32_0;
    Machine m = mach(mode1);
    m.r[0] = 0x7fffffffu;
    MT_ERR(EXEC(m, un(Op::float_i32, 1, 0)), Error::ok);
    R40(m, 1, 0x4effffffu, 0xfeu);  // both modes
    m.r[2] = 0x3f400000u; m.x[2] = 0u;
    m.r[5] = 0x3e800000u; m.x[5] = 0u;
    MT_ERR(EXEC(m, op3(Op::mul_f32, 3, 1, 2)), Error::ok);
    R40(m, 3, 0x4ebfffffu, r0 ? 0xfeu : 0x00u);
    MT_ERR(EXEC(m, un(Op::fix_f32, 4, 3)), Error::ok);
    R40(m, 4, r0 ? 0x5fffffffu : 0x5fffff80u, 0u);
    MT_ERR(EXEC(m, op3(Op::mul_f32, 6, 1, 5)), Error::ok);
    R40(m, 6, 0x4dffffffu, r0 ? 0xfeu : 0x00u);
    MT_ERR(EXEC(m, un(Op::fix_f32, 7, 6)), Error::ok);
    R40(m, 7, r0 ? 0x20000000u : 0x1fffffe0u, 0u);
    // A store of the FLOAT result drops x in both modes: 4effffff.
    MT_ERR(EXEC(m, store_abs(1, 0x5009u)), Error::ok);
    MT_CHECK(m.dm.at(0x5009u) == 0x4effffffu);
    // FLOAT BY with a scale: 0x01000003 * 2^-1: exact 40 bits 4b000001:80.
    m.r[8] = 0x01000003u; m.r[9] = 0xffffffffu; m.x[9] = 0x55u;
    MT_ERR(EXEC(m, op3(Op::float_by_i32, 10, 8, 9)), Error::ok);
    R40(m, 10, 0x4b000001u, 0x80u);
    // FLOAT of 0 -> +0, x = 0.
    m.r[11] = 0u; m.x[11] = 0x99u;
    MT_ERR(EXEC(m, un(Op::float_i32, 12, 11)), Error::ok);
    R40(m, 12, 0u, 0u);
    MT_CHECK(m.status.az);
  }
}

void multifunction() {
  // mf_mul_add: R1 = R0 * R4, R2 = R8 + R12.
  //   R0 * R4 = (1 + 2^-23) * 1.5 -> 3fc00001:80 / 3fc00002:00 (mul_24_vs_32).
  //   R8 + R12 = (1 + 2^-31) + 2^-32 -> tie -> 3f800000:02 / flushed 1 + 2^-32 -> 3f800000:00.
  for (std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    const bool r0 = mode1 == rnd32_0;
    Machine m = mach(mode1);
    set40(m, 0, 0x3f800001u, 0); set40(m, 4, 0x3fc00000u, 0);
    set40(m, 8, 0x3f800000u, 0x01u); set40(m, 12, 0x2f800000u, 0);
    Instruction i;
    i.op = Op::mf_mul_add; i.rn = 1; i.rx = 0; i.ry = 4; i.ra = 2; i.rxa = 8; i.rya = 12;
    MT_ERR(EXEC(m, i), Error::ok);
    R40(m, 1, r0 ? 0x3fc00001u : 0x3fc00002u, r0 ? 0x80u : 0x00u);
    R40(m, 2, 0x3f800000u, r0 ? 0x02u : 0x00u);
    // rn == ra: the ALU result wins, all 40 bits (UM p. 2-10; D-023).
    i.rn = 2;
    m.x[2] = 0x11u;
    MT_ERR(EXEC(m, i), Error::ok);
    R40(m, 2, 0x3f800000u, r0 ? 0x02u : 0x00u);
    // addsub: R3 = R8 + R12, R5 = R8 - R12 = 1 + 2^-31 - 2^-32 = 1 + 2^-32: tie
    // between 1 (even) and 1 + 2^-31 -> 1 (x = 00). RND32 = 1: 1 - 2^-32 -> 1.
    Instruction d;
    d.op = Op::addsub_f32; d.ra = 3; d.rs = 5; d.rxa = 8; d.rya = 12;
    MT_ERR(EXEC(m, d), Error::ok);
    R40(m, 3, 0x3f800000u, r0 ? 0x02u : 0x00u);
    R40(m, 5, 0x3f800000u, 0x00u);
  }
}

void fixed_point_x() {
  // Fixed-point ops read r (x ignored) and write x = 0 (§3; UM pp. 2-7, 2-8,
  // 2-13, 2-27, 2-41). Same in both modes.
  for (std::uint32_t mode1 : {rnd32_0, rnd32_1}) {
    Machine m = mach(mode1);  // x[k] = 0x30 + k
    set40(m, 0, 5u, 0xffu); set40(m, 1, 7u, 0xeeu);
    MT_ERR(EXEC(m, op3(Op::add_i32, 2, 0, 1)), Error::ok);
    R40(m, 2, 12u, 0u);
    MT_ERR(EXEC(m, op3(Op::sub_i32, 3, 0, 1)), Error::ok);
    R40(m, 3, 0xfffffffeu, 0u);
    MT_ERR(EXEC(m, un(Op::pass_i32, 4, 0)), Error::ok);
    R40(m, 4, 5u, 0u);
    MT_ERR(EXEC(m, op3(Op::lshift_r, 5, 0, 1)), Error::ok);  // 5 << 7
    R40(m, 5, 0x280u, 0u);
    Instruction s;
    s.op = Op::lshift_i; s.rn = 6; s.rx = 0; s.imm = 1;
    MT_ERR(EXEC(m, s), Error::ok);
    R40(m, 6, 10u, 0u);
    set40(m, 7, 0x40000000u, 0xabu);
    MT_ERR(EXEC(m, op3(Op::mul_ssfr, 8, 7, 7)), Error::ok);  // 0.5 * 0.5 = 0.25
    R40(m, 8, 0x20000000u, 0u);
    // comp_i32 / btst write no register: every x unchanged.
    const auto xs = m.x;
    MT_ERR(EXEC(m, op3(Op::comp_i32, 0, 0, 1)), Error::ok);
    MT_CHECK(m.x == xs);
    // Loads and load_imm: x = 0.
    MT_ERR(EXEC(m, load_imm(9, 0x3f800000u)), Error::ok);
    R40(m, 9, 0x3f800000u, 0u);
    Instruction l;
    l.op = Op::dm_load_abs; l.rn = 10; l.imm = 0x5001u;
    MT_ERR(EXEC(m, l), Error::ok);
    R40(m, 10, 0x10005001u, 0u);
    l.op = Op::dm_load; l.rn = 11; l.ireg = 0; l.imm = 2;  // I0 = 0x5000
    MT_ERR(EXEC(m, l), Error::ok);
    R40(m, 11, 0x10005002u, 0u);
    Instruction p;
    p.op = Op::dm_load_post6; p.rn = 12; p.ireg = 1; p.imm = 1;  // I1 = 0x5010
    m.dm[0x5010u] = 0xcafef00du; m.l[1] = 0;
    MT_ERR(EXEC(m, p), Error::ok);
    R40(m, 12, 0xcafef00du, 0u);
    // A store of x != 0 writes r.
    set40(m, 13, 0x12345678u, 0x9au);
    Instruction st;
    st.op = Op::dm_store_pre6; st.rn = 13; st.ireg = 0; st.imm = 4;
    MT_ERR(EXEC(m, st), Error::ok);
    MT_CHECK(m.dm.at(0x5004u) == 0x12345678u);
    MT_CHECK(m.x[13] == 0x9au);
  }
}

// A kernel through step(): FLOAT, mul, store, under RND32 = 0 (x kept across steps).
void kernel_step() {
  Machine m = mach(rnd32_0);
  m.pc = 0x100;
  m.r[0] = 0x7fffffffu;
  m.r[2] = 0x3f400000u; m.x[2] = 0;
  m.pm[0x100] = stub11::word(un(Op::float_i32, 1, 0));
  m.pm[0x101] = stub11::word(op3(Op::mul_f32, 3, 1, 2));
  m.pm[0x102] = stub11::word(store_abs(3, 0x500au));
  m.pm[0x103] = stub11::word(un(Op::fix_f32, 4, 3));
  const RunResult r = lab::v11::run(m, 0x104, 10);
  MT_ERR(r.error, Error::ok);
  MT_CHECK(r.steps == 4u);
  MT_CHECK(m.dm.at(0x500au) == 0x4ebfffffu);
  R40(m, 3, 0x4ebfffffu, 0xfeu);
  R40(m, 4, 0x5fffffffu, 0u);
}

// D-034: Machine{} defaults to mode1_pulsar2 = 0x000014FC (RND32 = 0, carried
// bits only), so a default-constructed machine computes as MODE1 = 0 does on the
// pinned lab_gain_f32 product (bcdd9efd:f3), not as mode1_v10 (bcdd9efe:00).
void default_mode1_d034() {
  static_assert(lab::v11::mode1_v10 == 0x00010000u && rnd32_1 == lab::v11::mode1_v10);
  MT_CHECK(Machine{}.mode1 == 0x000014FCu);
  MT_CHECK(Machine{}.mode1 == lab::v11::mode1_pulsar2);
  Machine d;               // default MODE1
  Machine z;
  z.mode1 = rnd32_0;       // explicit MODE1 = 0
  Machine v;
  v.mode1 = lab::v11::mode1_v10;
  for (Machine* m : {&d, &z, &v}) {
    set40(*m, 4, 0x3e29667cu, 0); set40(*m, 5, 0xbe277555u, 0);
    MT_ERR(EXEC(*m, op3(Op::mul_f32, 6, 4, 5)), Error::ok);
  }
  R40(d, 6, 0xbcdd9efdu, 0xf3u);
  R40(v, 6, 0xbcdd9efeu, 0x00u);
  MT_CHECK(d.mode1 == 0x000014FCu);  // carried, unchanged
  z.mode1 = d.mode1;
  MT_CHECK(d == z);                  // identical apart from MODE1
}

}  // namespace

int main() {
  mul_24_vs_32();
  pinned_gain_f32();
  ties_32();
  x_operands();
  bounds_40();
  comp_min_max();
  fix_near_half();
  float_then_mul();
  multifunction();
  fixed_point_x();
  kernel_step();
  default_mode1_d034();
  return finish("machine.v11.rnd32");
}
