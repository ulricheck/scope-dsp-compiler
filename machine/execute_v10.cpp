// lab::v10::execute / step / run for contract v0.10 (machine lane, D-030).
//
// Binding semantics: include/lab/DOMAIN_V10.md on top of DOMAIN_V9.md (and
// through it V8..V3.1, V2). Manual confirmations, error precedence and
// observations: machine/NOTES_V10.md (NOTES_V9..V3 for the earlier rules).
//
// This is execute_v9.cpp copied into namespace lab::v10 so lab::v9 stays
// frozen and independent (machine.v10.v9same checks v10 against v9 on v0.9
// instructions). The D-030 addition is the shifter (TR Table B-6,
// pp. B-63..B-85): 15 ops in register form (*_r: Type 2 compute, IF c, and
// the cop of rts / jump_pc6 / call_pc6) and immediate form (*_i: Type 6
// without a data access, IF c, never a cop), all through shifter().
// Status gains sv / sz / ss; only shifter ops write them, and a shifter op
// writes nothing else in Status. References lab::v10::decode (decoder lane)
// as an external symbol only. No host floating-point operation is used.
//
// Atomicity: every path validates into locals first, then performs writes that
// cannot fail (std::map / std::vector allocation aside). Errors leave the
// Machine identical.
#include "lab/contract_v10.hpp"

#include <cstdint>

namespace lab::v10 {
namespace {

constexpr unsigned n_r = 16;
constexpr unsigned n_i = 8;
constexpr std::uint32_t pc_limit = std::uint32_t{1} << 24;

// ---- binary32 in N0 ---------------------------------------------------------
constexpr std::uint32_t sign_bit = 0x80000000u;
constexpr unsigned bexp(std::uint32_t b) { return (b >> 23) & 0xffu; }
constexpr bool is_normal(std::uint32_t b) { return bexp(b) >= 1u && bexp(b) <= 254u; }
constexpr bool in_n0(std::uint32_t b) { return b == 0u || is_normal(b); }
constexpr std::uint64_t sig(std::uint32_t b) { return (b & 0x007fffffu) | 0x00800000u; }

struct F32 { bool ok; std::uint32_t bits; };

constexpr unsigned bit_length(std::uint64_t v) {
  unsigned n = 0;
  while (v != 0u) { ++n; v >>= 1; }
  return n;
}

// Round mag * 2^(ebase - 150) (mag > 0) to nearest binary32 with sign `neg`,
// ties to even (v0.3.1, UM p. 2-8), applying DOMAIN_V3 exclusions 3-4 (tiny
// before rounding, overflow after rounding).
// Precondition: mag < 2^63.
constexpr F32 round_rn(bool neg, std::uint64_t mag, int ebase) {
  const unsigned n = bit_length(mag);
  std::uint64_t q = 0;
  int er = 0;
  if (n <= 24u) {
    q = mag << (24u - n);  // exact
    er = ebase - static_cast<int>(24u - n);
    if (er < 1) return {false, 0u};  // tiny
  } else {
    const unsigned k = n - 24u;
    q = mag >> k;                                   // in [2^23, 2^24)
    const std::uint64_t rem = mag & ((std::uint64_t{1} << k) - 1u);
    const std::uint64_t half = std::uint64_t{1} << (k - 1u);
    er = ebase + static_cast<int>(k);
    if (er < 1) return {false, 0u};                 // tiny (|e| < 2^-126), before rounding
    if (rem > half || (rem == half && (q & 1u) != 0u)) {  // nearest; tie -> LSB 0
      ++q;
      if (q == (std::uint64_t{1} << 24)) { q >>= 1; ++er; }
    }
  }
  if (er > 254) return {false, 0u};                 // |r| > max finite
  return {true, (neg ? sign_bit : 0u) | (static_cast<std::uint32_t>(er) << 23) |
                    (static_cast<std::uint32_t>(q) & 0x007fffffu)};
}

constexpr F32 f32_mul(std::uint32_t x, std::uint32_t y) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0u};
  if (x == 0u || y == 0u) {                         // e = 0 (v0.3.1 zero products)
    const std::uint32_t other = x == 0u ? y : x;    // +0 or in N
    if ((other & sign_bit) != 0u) return {false, 0u};  // -0 product: MN not stated
    return {true, 0u};                              // +0
  }
  // |x*y| = Sx*Sy * 2^(ex+ey-300) = P * 2^(ebase-150)
  const int ebase = static_cast<int>(bexp(x)) + static_cast<int>(bexp(y)) - 150;
  return round_rn(((x ^ y) & sign_bit) != 0u, sig(x) * sig(y), ebase);
}

constexpr F32 f32_add(std::uint32_t x, std::uint32_t y) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0u};
  if (x == 0u && y == 0u) return {false, 0u};       // e = 0
  if (x == 0u) return {true, y};                    // exact, y in N
  if (y == 0u) return {true, x};
  // Order by exponent: a has the larger (or equal) biased exponent.
  std::uint32_t a = x, b = y;
  if (bexp(b) > bexp(a)) { a = y; b = x; }
  unsigned d = bexp(a) - bexp(b);
  // Clamp: for d > 38, b's value is below 2^-14 ulp(a). Any such b gives the
  // same rounding, sign, tie (none) and zero (none) classification, so the
  // value 2^-(d-38) times smaller is an exact stand-in (NOTES_V3.md).
  if (d > 38u) d = 38u;
  const std::uint64_t ma = sig(a) << d;             // < 2^62
  const std::uint64_t mb = sig(b);
  const int ebase = static_cast<int>(bexp(a)) - static_cast<int>(d);
  const bool sa = (a & sign_bit) != 0u, sb = (b & sign_bit) != 0u;
  if (sa == sb) return round_rn(sa, ma + mb, ebase);
  if (ma == mb) return {false, 0u};                 // e = 0
  return ma > mb ? round_rn(sa, ma - mb, ebase) : round_rn(sb, mb - ma, ebase);
}

constexpr F32 f32_sub(std::uint32_t x, std::uint32_t y) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0u};
  if (y == 0u) return f32_add(x, 0u);
  return f32_add(x, y ^ sign_bit);                  // y in N, so -y in N
}

// Numeric order on N0 (no -0, so sign-magnitude order is total).
constexpr bool f32_less(std::uint32_t x, std::uint32_t y) {
  const bool nx = (x & sign_bit) != 0u, ny = (y & sign_bit) != 0u;
  if (nx != ny) return nx;
  return nx ? (x & ~sign_bit) > (y & ~sign_bit) : x < y;
}

static_assert(f32_mul(0x3f800000u, 0x3f000000u).bits == 0x3f000000u);
static_assert(f32_add(0x3f800000u, 0x3f800000u).bits == 0x40000000u);
static_assert(f32_add(0x3f800000u, 0x33800000u).bits == 0x3f800000u);  // 1 + 2^-24: tie, even
static_assert(f32_add(0x3f800001u, 0x33800000u).bits == 0x3f800002u);  // odd + half: up to even
static_assert(f32_mul(0x3fc00000u, 0x3f800001u).bits == 0x3fc00002u);  // 1.5 + 1.5u: tie, even
static_assert(f32_mul(0x00000000u, 0x3f800000u).ok && f32_mul(0x00000000u, 0x3f800000u).bits == 0u);
static_assert(f32_mul(0x00000000u, 0x00000000u).ok && f32_mul(0x00000000u, 0x00000000u).bits == 0u);
static_assert(f32_mul(0x00000000u, 0xbf800000u).ok == false);  // would be -0
static_assert(f32_mul(0xbf800000u, 0x00000000u).ok == false);
static_assert(f32_add(0x3f800000u, 0x33800001u).bits == 0x3f800001u);
static_assert(f32_sub(0x3f800000u, 0x3f800000u).ok == false);  // zero
static_assert(f32_mul(0x3f800001u, 0x3f800001u).bits == 0x3f800002u);
static_assert(f32_add(0x7f7fffffu, 0x73000000u).ok == false);  // max + half ulp: tie -> 2^128, overflow
static_assert(f32_add(0x7f7fffffu, 0x72ffffffu).bits == 0x7f7fffffu);
static_assert(f32_add(0x7f7fffffu, 0x73000001u).ok == false);  // overflow
static_assert(f32_less(0xbf800000u, 0x00000000u) && !f32_less(0x3f800000u, 0x3f800000u));

// ---- Rn = Rx * Ry (SSFR): DOMAIN_V2 rule, same derivation as execute_v2.cpp.
struct Ssfr { bool ok; std::uint32_t r; };
constexpr Ssfr ssfr(std::uint32_t xb, std::uint32_t yb) {
  if (xb == 0x80000000u && yb == 0x80000000u) return {false, 0u};          // (a)
  const std::int64_t p = std::int64_t{static_cast<std::int32_t>(xb)} *
                         std::int64_t{static_cast<std::int32_t>(yb)};
  const std::uint64_t m = static_cast<std::uint64_t>(p) << 1;
  const std::uint32_t f = static_cast<std::uint32_t>(m & 0xffffffffu);
  const std::uint32_t t = static_cast<std::uint32_t>(m >> 32);
  if (f == 0x80000000u) return {false, 0u};                                // (b)
  if ((t == 0u || t == 0xffffffffu) && f != 0u) return {false, 0u};        // (c)
  return {true, t + (f > 0x80000000u ? 1u : 0u)};
}
static_assert(ssfr(0x7fffffffu, 0x7fffffffu).r == 0x7ffffffeu);

// ---- v0.8 conversions (DOMAIN_V8 §4) ------------------------------------------
// Scale bound: -128 <= s <= 127 (lab bound).
constexpr bool scale_ok(std::int32_t s) { return s >= -128 && s <= 127; }

// FIX / TRUNC of x * 2^s, x in N0. For x != 0, v = sig(x) * 2^k with
// k = E + s - 150 (E the biased exponent). 2^-126 <= |v| < 2^31 is exactly
// 1 <= E + s <= 157 (|v| lies in [2^(E+s-127), 2^(E+s-126))), the TR p. B-40
// AV rule "exponent + scale bias > 157" as the upper exclusion. nearest =
// FIX with TRUNC = 0 (ties to even, on the magnitude, so symmetric);
// otherwise toward zero (TRUNC). The magnitude is < 2^31, so -mag fits.
struct I32 { bool ok; std::uint32_t bits; };
constexpr I32 f32_to_i32(std::uint32_t x, std::int32_t s, bool nearest) {
  if (!in_n0(x)) return {false, 0u};
  if (x == 0u) return {true, 0u};
  const int e = static_cast<int>(bexp(x)) + s;
  if (e < 1 || e > 157) return {false, 0u};
  // TRUNC of -1 < v < 0 is excluded (DOMAIN_V8 §4 amendment, HV-truncneg):
  // |v| < 1 is exactly E + s <= 126.
  if (!nearest && (x & sign_bit) != 0u && e <= 126) return {false, 0u};
  const int k = e - 150;
  std::uint64_t mag = 0;
  if (k >= 0) {
    mag = sig(x) << static_cast<unsigned>(k);       // k <= 7: < 2^31, exact
  } else {
    const unsigned sh = static_cast<unsigned>(-k);  // 1 .. 149
    if (sh <= 25u) {
      const std::uint64_t q = sig(x) >> sh;
      const std::uint64_t rem = sig(x) & ((std::uint64_t{1} << sh) - 1u);
      const std::uint64_t half = std::uint64_t{1} << (sh - 1u);
      mag = q;
      if (nearest && (rem > half || (rem == half && (q & 1u) != 0u))) ++mag;
    }  // sh > 25: |v| < 2^24 * 2^-26 = 1/4, below half: 0 in both modes
  }
  const std::uint32_t m32 = static_cast<std::uint32_t>(mag);
  return {true, (x & sign_bit) != 0u ? 0u - m32 : m32};
}

// FLOAT of sx * 2^s: the exact value truncated (toward zero) to binary32
// (DOMAIN_V8 §4; TR p. B-41 40-bit boundary, 32 MSBs kept). sx = 0 -> +0.
// For sx != 0 with n significant bits, |v| in [2^(n-1+s), 2^(n+s)), so
// 2^-126 <= |v| < 2^128 is exactly 1 <= n - 1 + s + 127 <= 254.
constexpr F32 i32_to_f32(std::uint32_t x, std::int32_t s) {
  if (x == 0u) return {true, 0u};
  const bool neg = (x & sign_bit) != 0u;
  const std::uint64_t mag = neg ? (std::uint64_t{1} << 32) - x : x;  // 1 .. 2^31
  const unsigned n = bit_length(mag);
  const int e = static_cast<int>(n) - 1 + s + 127;
  if (e < 1 || e > 254) return {false, 0u};
  const std::uint64_t q = n > 24u ? mag >> (n - 24u) : mag << (24u - n);  // truncation
  return {true, (neg ? sign_bit : 0u) | (static_cast<std::uint32_t>(e) << 23) |
                    (static_cast<std::uint32_t>(q) & 0x007fffffu)};
}

static_assert(i32_to_f32(0x01000003u, 0).bits == 0x4b800001u);  // DOMAIN_V8 §4 example
static_assert(i32_to_f32(0x80000000u, 0).bits == 0xcf000000u);
static_assert(i32_to_f32(0xffffffffu, 0).bits == 0xbf800000u);
static_assert(i32_to_f32(0x7fffffffu, 0).bits == 0x4effffffu);  // truncated, not 2^31
static_assert(i32_to_f32(1u, -126).bits == 0x00800000u && !i32_to_f32(1u, -127).ok);
static_assert(i32_to_f32(1u, 127).bits == 0x7f000000u && !i32_to_f32(2u, 127).ok);
static_assert(f32_to_i32(0x3fc00000u, 0, true).bits == 2u);            // 1.5 -> 2
static_assert(f32_to_i32(0x40200000u, 0, true).bits == 2u);            // 2.5 -> 2
static_assert(f32_to_i32(0xbfc00000u, 0, true).bits == 0xfffffffeu);   // -1.5 -> -2
static_assert(f32_to_i32(0xbf000000u, 0, true).bits == 0u);            // -0.5 -> 0
static_assert(f32_to_i32(0xbfc00000u, 0, false).bits == 0xffffffffu);  // TRUNC -1.5 -> -1
static_assert(f32_to_i32(0xbf800000u, 0, false).bits == 0xffffffffu);  // TRUNC -1 -> -1
static_assert(!f32_to_i32(0xbf7fffffu, 0, false).ok && f32_to_i32(0xbf7fffffu, 0, true).ok);
static_assert(f32_to_i32(0x4effffffu, 0, true).bits == 0x7fffff80u);
static_assert(!f32_to_i32(0x4f000000u, 0, true).ok && !f32_to_i32(0xcf000000u, 0, true).ok);
static_assert(f32_to_i32(0x3f800000u, 30, true).bits == 0x40000000u && !f32_to_i32(0x3f800000u, 31, true).ok);


// The 22 D-027 ALU computes (contract_v10.hpp).
bool is_v8_alu(Op op) {
  switch (op) {
    case Op::sub_i32: case Op::add_ci_i32: case Op::sub_ci_i32: case Op::pass_i32: case Op::comp_i32:
    case Op::and_i32: case Op::or_i32: case Op::xor_i32: case Op::not_i32: case Op::min_i32:
    case Op::max_i32: case Op::clip_i32: case Op::abs_f32: case Op::neg_f32: case Op::min_f32:
    case Op::max_f32: case Op::fix_f32: case Op::trunc_f32: case Op::fix_by_f32:
    case Op::trunc_by_f32: case Op::float_i32: case Op::float_by_i32:
      return true;
    default:
      return false;
  }
}
// One-operand v0.8 forms: rn, rx (ry unused).
bool is_v8_unary(Op op) {
  return op == Op::pass_i32 || op == Op::not_i32 || op == Op::abs_f32 || op == Op::neg_f32 ||
         op == Op::fix_f32 || op == Op::trunc_f32 || op == Op::float_i32;
}

// The D-029 DAG1 moves (contract_v10.hpp).
bool is_type3(Op op) {
  return op == Op::dm_load_post || op == Op::dm_store_post || op == Op::dm_load_pre ||
         op == Op::dm_store_pre;
}
bool is_type4(Op op) {
  return op == Op::dm_load_post6 || op == Op::dm_store_post6 || op == Op::dm_load_pre6 ||
         op == Op::dm_store_pre6;
}
bool is_dag_op(Op op) {
  return op == Op::dag_load_imm || op == Op::dag_load_abs || op == Op::dag_store_abs;
}
bool is_v9_move(Op op) { return is_type3(op) || is_type4(op) || is_dag_op(op); }
// The D-030 shifter ops (contract_v10.hpp): 15 register forms, then the same
// 15 as immediate forms, in the same order.
unsigned ord(Op op) { return static_cast<unsigned>(op); }
bool is_shift_r(Op op) { return ord(op) >= ord(Op::lshift_r) && ord(op) <= ord(Op::fext_se_r); }
bool is_shift_i(Op op) { return ord(op) >= ord(Op::lshift_i) && ord(op) <= ord(Op::fext_se_i); }
bool is_shifter(Op op) { return is_shift_r(op) || is_shift_i(op); }
// The register form of a shifter op (identity on *_r).
Op shift_base(Op op) {
  return is_shift_i(op) ? static_cast<Op>(ord(op) - ord(Op::lshift_i) + ord(Op::lshift_r)) : op;
}
bool is_field_op(Op op) {
  const Op b = shift_base(op);
  return b == Op::fdep_r || b == Op::fdep_se_r || b == Op::or_fdep_r || b == Op::or_fdep_se_r ||
         b == Op::fext_r || b == Op::fext_se_r;
}
bool known_dag(Dag d) { return d == Dag::i || d == Dag::m || d == Dag::l || d == Dag::b; }

bool known_op(Op op) {
  switch (op) {
    case Op::mul_f32: case Op::mul_ssfr: case Op::add_f32: case Op::sub_f32: case Op::pass_f32:
    case Op::comp_f32: case Op::add_i32: case Op::dm_load: case Op::dm_store:
    case Op::dm_load_abs: case Op::dm_store_abs: case Op::load_imm: case Op::jump: case Op::nop:
    case Op::mf_mul_add: case Op::mf_mul_sub: case Op::addsub_f32: case Op::mf_mul_addsub:
    case Op::jump_pc: case Op::call: case Op::call_pc: case Op::rts: case Op::jump_pc6:
    case Op::call_pc6: case Op::do_lce: case Op::do_lce_r:
      return true;
    default:
      break;
  }
  return is_v8_alu(op) || is_v9_move(op) || is_shifter(op);
}
bool is_do(Op op) { return op == Op::do_lce || op == Op::do_lce_r; }
// Every branch op (DOMAIN_V6 §3): all are bad_sequence in a delay slot, all
// take a condition and (DB), and step() treats all of them as jump.
bool is_branch(Op op) {
  return op == Op::jump || op == Op::jump_pc || op == Op::call || op == Op::call_pc ||
         op == Op::rts || op == Op::jump_pc6 || op == Op::call_pc6;
}
// Types 9 and 11: the branch ops that carry a compute field.
bool has_compute_field(Op op) { return op == Op::rts || op == Op::jump_pc6 || op == Op::call_pc6; }
bool is_call(Op op) { return op == Op::call || op == Op::call_pc || op == Op::call_pc6; }
bool known_cond(Cond c) {
  switch (c) {
    case Cond::always: case Cond::eq: case Cond::ne: case Cond::lt: case Cond::ge:
    case Cond::le: case Cond::gt:
      return true;
  }
  return false;
}
// A compute that may be the cop of rts / jump_pc6 / call_pc6: the v0.8 set
// plus the shifter register forms (contract_v10.hpp; *_i are never a cop).
bool is_cop_compute(Op op) {
  return op == Op::mul_f32 || op == Op::mul_ssfr || op == Op::add_f32 || op == Op::sub_f32 ||
         op == Op::pass_f32 || op == Op::comp_f32 || op == Op::add_i32 || op == Op::mf_mul_add ||
         op == Op::mf_mul_sub || op == Op::addsub_f32 || op == Op::mf_mul_addsub || is_v8_alu(op) ||
         is_shift_r(op);
}
// Every compute (takes IF c, runs through compute()): the cop set plus *_i.
bool is_compute(Op op) { return is_cop_compute(op) || is_shift_i(op); }

// Multifunction operand banks (TR p. B-101 Table B-9, p. B-105 Table B-11).
bool bank(unsigned r, unsigned lo) { return r >= lo && r < lo + 4u; }
bool mf_inputs_ok(const Instruction& ins) {
  return bank(ins.rx, 0u) && bank(ins.ry, 4u) && bank(ins.rxa, 8u) && bank(ins.rya, 12u);
}

// Registers used by each op (contract_v8 field table); unused fields are ignored.
// For the Type 9/11 ops the registers are those of cop (see compute_of).
bool registers_ok(const Instruction& ins) {
  if (is_shifter(ins.op)) {  // rx always; rn unless btst; ry for *_r (DOMAIN_V10 §1)
    const bool rn_used = shift_base(ins.op) != Op::btst_r;
    return ins.rx < n_r && (!rn_used || ins.rn < n_r) && (is_shift_i(ins.op) || ins.ry < n_r);
  }
  if (is_v8_alu(ins.op)) {
    if (ins.op == Op::comp_i32) return ins.rx < n_r && ins.ry < n_r;
    if (is_v8_unary(ins.op)) return ins.rn < n_r && ins.rx < n_r;
    return ins.rn < n_r && ins.rx < n_r && ins.ry < n_r;
  }
  switch (ins.op) {
    case Op::mul_f32: case Op::mul_ssfr: case Op::add_f32: case Op::sub_f32: case Op::add_i32:
      return ins.rn < n_r && ins.rx < n_r && ins.ry < n_r;
    case Op::pass_f32: return ins.rn < n_r && ins.rx < n_r;
    case Op::comp_f32: return ins.rx < n_r && ins.ry < n_r;
    case Op::dm_load: case Op::dm_store: return ins.rn < n_r && ins.ireg < n_i;
    case Op::dm_load_abs: case Op::dm_store_abs: case Op::load_imm: return ins.rn < n_r;
    case Op::jump: case Op::jump_pc: case Op::call: case Op::call_pc: case Op::nop: return true;
    case Op::do_lce: return true;               // rx must be 0 (step 0)
    case Op::do_lce_r: return ins.rx < n_r;     // R0-R15 (DOMAIN_V7 §1)
    case Op::mf_mul_add: case Op::mf_mul_sub:
      return ins.rn < n_r && ins.ra < n_r && mf_inputs_ok(ins);  // rn == ra: ALU wins (D-023)
    case Op::addsub_f32:
      return ins.ra < n_r && ins.rs < n_r && ins.rxa < n_r && ins.rya < n_r && ins.ra != ins.rs;
    case Op::mf_mul_addsub:
      // rn may equal ra or rs (ALU wins, D-023); two ALU results to one register stay excluded.
      return ins.rn < n_r && ins.ra < n_r && ins.rs < n_r && mf_inputs_ok(ins) && ins.ra != ins.rs;
    case Op::rts: case Op::jump_pc6: case Op::call_pc6: break;  // handled by the caller
    case Op::dm_load_post: case Op::dm_store_post: case Op::dm_load_pre: case Op::dm_store_pre:
      return ins.rn < n_r && ins.ireg < n_i && ins.mreg < n_i;  // DOMAIN_V9 §4 step 2
    case Op::dm_load_post6: case Op::dm_store_post6: case Op::dm_load_pre6: case Op::dm_store_pre6:
      return ins.rn < n_r && ins.ireg < n_i;
    case Op::dag_load_imm: case Op::dag_load_abs: case Op::dag_store_abs:
      return ins.ireg < n_i;
    default: break;
  }
  return false;
}

// The standalone compute instruction carried by a Type 9/11 op: op = cop, the
// same register fields, TRUE (the branch condition decides whether it runs).
Instruction compute_of(const Instruction& ins) {
  Instruction c;
  c.op = ins.cop;
  c.rn = ins.rn; c.rx = ins.rx; c.ry = ins.ry;
  c.ra = ins.ra; c.rs = ins.rs; c.rxa = ins.rxa; c.rya = ins.rya;
  return c;
}

enum class CondResult { taken, skipped, unknown };
CondResult evaluate(Cond c, const Status& s) {
  switch (c) {
    case Cond::always: return CondResult::taken;
    case Cond::eq: return s.az ? CondResult::taken : CondResult::skipped;
    case Cond::ne: return s.az ? CondResult::skipped : CondResult::taken;
    default: break;
  }
  if (s.az && s.an) return CondResult::unknown;   // excluded by DOMAIN_V3
  if (!s.af && s.av) return CondResult::unknown;  // fixed-overflow branch of Table 3-4 (D-020)
  bool t = false;
  switch (c) {
    case Cond::lt: t = s.an; break;
    case Cond::ge: t = !s.an; break;
    case Cond::le: t = s.an || s.az; break;
    case Cond::gt: t = !(s.an || s.az); break;
    default: break;
  }
  return t ? CondResult::taken : CondResult::skipped;
}

void set_alu_float(Status& s, bool az, bool an) {
  s.az = az; s.an = an;
  s.av = s.ac = s.as = s.ai = false;
  s.af = true;
}

Error memory(Machine& m, bool load, std::uint32_t a, unsigned rn) {
  bool allowed = false;
  for (const Region& g : m.regions)
    if (g.first <= a && a <= g.last && (load ? g.readable : g.writable)) allowed = true;
  if (!allowed) return Error::bad_address;
  if (load) {
    const auto it = m.dm.find(a);
    if (it == m.dm.end()) return Error::bad_address;
    m.r[rn] = it->second;
  } else {
    m.dm[a] = m.r[rn];
  }
  return Error::ok;
}

// Access check only (DOMAIN_V9 §3 "Access"): a load needs a readable region
// and an initialised word, a store a writable region.
Error access_ok(const Machine& m, bool load, std::uint32_t a) {
  bool allowed = false;
  for (const Region& g : m.regions)
    if (g.first <= a && a <= g.last && (load ? g.readable : g.writable)) allowed = true;
  if (!allowed) return Error::bad_address;
  if (load && m.dm.find(a) == m.dm.end()) return Error::bad_address;
  return Error::ok;
}

constexpr std::int64_t two32 = std::int64_t{1} << 32;
constexpr std::int64_t s32m(std::uint32_t v) {  // s32(M[b]), DOMAIN_V9 §1
  return v >= 0x80000000u ? std::int64_t{v} - two32 : std::int64_t{v};
}
constexpr std::int64_t sext6(std::uint32_t v) {
  return (v & 0x20u) != 0u ? std::int64_t{v & 0x3fu} - 64 : std::int64_t{v & 0x3fu};
}

// Postmodified index (DOMAIN_V9 §3); ok = false means unsupported_state.
// i, mod, l, b as in §3; circ = Type 3 (Type 4 with L != 0 is excluded).
struct NewIndex { bool ok; std::uint32_t v; };
constexpr NewIndex post_index(std::uint32_t i, std::int64_t mod, std::uint32_t l, std::uint32_t b,
                              bool circ) {
  if (l == 0u) return {true, static_cast<std::uint32_t>((std::int64_t{i} + mod) & (two32 - 1))};
  if (!circ) return {false, 0u};                                     // A9-2, HV-imm6wrap
  const std::int64_t L = l, B = b, I = i;
  if (L > 0x7fffffffLL) return {false, 0u};                          // UM p. 4-11
  if (B + L > two32) return {false, 0u};
  if (I < B || I >= B + L) return {false, 0u};
  if ((mod < 0 ? -mod : mod) >= L) return {false, 0u};               // UM p. 4-11
  const std::int64_t t = I + mod;                                     // UM p. 4-10
  std::int64_t n = t;
  if (mod >= 0) {
    if (t >= B + L) n = t - L;
  } else if (t < B) {
    n = t + L;
  }
  return {true, static_cast<std::uint32_t>(n)};
}
// UM p. 4-10 at the edges (DOMAIN_V9 §3).
static_assert(post_index(0x1003u, 1, 4u, 0x1000u, true).v == 0x1000u);
static_assert(post_index(0x1000u, -1, 4u, 0x1000u, true).v == 0x1003u);
static_assert(post_index(0x1001u, 3, 4u, 0x1000u, true).v == 0x1000u);
static_assert(post_index(0x1001u, -3, 4u, 0x1000u, true).v == 0x1002u);
static_assert(post_index(0x1000u, 0, 1u, 0x1000u, true).v == 0x1000u);
static_assert(post_index(0xffffffffu, 1, 2u, 0xfffffffeu, true).v == 0xfffffffeu);
static_assert(!post_index(0x1000u, 4, 4u, 0x1000u, true).ok);
static_assert(!post_index(0xffffffffu, 0, 2u, 0xffffffffu, true).ok);
static_assert(!post_index(0x1000u, 1, 4u, 0x1000u, false).ok);
static_assert(post_index(0xffffffffu, 1, 0u, 0u, false).v == 0u);

std::uint32_t& dag_reg(Machine& m, Dag d, unsigned k) {
  switch (d) {
    case Dag::m: return m.m[k];
    case Dag::l: return m.l[k];
    case Dag::b: return m.b[k];
    default: return m.i[k];
  }
}
// dag_load_*: B also loads I (UM pp. 4-10/4-11); L writes only L (HV-lwrite).
void dag_write(Machine& m, Dag d, unsigned k, std::uint32_t v) {
  dag_reg(m, d, k) = v;
  if (d == Dag::b) m.i[k] = v;
}

// The D-029 moves. Fields and registers were checked by the caller; cond is
// TRUE. Domain (unsupported_state, §3 order) before the access (bad_address).
Error dag_move(Machine& m, const Instruction& ins) {
  const Op op = ins.op;
  if (op == Op::dag_load_imm) {
    dag_write(m, ins.dag, ins.ireg, ins.imm);
    return Error::ok;
  }
  if (op == Op::dag_load_abs || op == Op::dag_store_abs) {
    const bool load = op == Op::dag_load_abs;
    const Error e = access_ok(m, load, ins.imm);
    if (e != Error::ok) return e;
    if (load) dag_write(m, ins.dag, ins.ireg, m.dm.find(ins.imm)->second);
    else m.dm[ins.imm] = dag_reg(m, ins.dag, ins.ireg);
    return Error::ok;
  }
  const bool t3 = is_type3(op);
  const bool load = op == Op::dm_load_post || op == Op::dm_load_pre || op == Op::dm_load_post6 ||
                    op == Op::dm_load_pre6;
  const bool post = op == Op::dm_load_post || op == Op::dm_store_post || op == Op::dm_load_post6 ||
                    op == Op::dm_store_post6;
  const unsigned a = ins.ireg;
  const std::int64_t mod = t3 ? s32m(m.m[ins.mreg]) : sext6(ins.imm);
  const std::uint32_t i = m.i[a];
  std::uint32_t addr = i;
  NewIndex ni{true, i};
  if (post) {
    if (a == 7u) return Error::unsupported_state;  // A9-4, HV-cb7
    ni = post_index(i, mod, m.l[a], m.b[a], t3);
    if (!ni.ok) return Error::unsupported_state;
  } else {
    addr = static_cast<std::uint32_t>((std::int64_t{i} + mod) & (two32 - 1));  // UM p. 4-6
  }
  const Error e = access_ok(m, load, addr);
  if (e != Error::ok) return e;
  if (load) m.r[ins.rn] = m.dm.find(addr)->second;
  else m.dm[addr] = m.r[ins.rn];
  m.i[a] = ni.v;
  return Error::ok;
}

using Regs = std::array<std::uint32_t, 16>;

// Multifunction: read all four operands, compute every component, check every
// component, then write. Any out-of-domain component -> no change at all.
// Write order is multiplier first, then ALU (sum, then difference), so when rn
// equals ra or rs the register ends with the ALU value (UM p. 2-10 precedence:
// ALU over multiplier). ra != rs is checked earlier. The product still sets
// mn/mv/mu/mi even when its register write is overridden.
Error multifunction(Regs& r, Status& st, const Instruction& ins) {
  const bool has_mul = ins.op != Op::addsub_f32;
  const bool dual = ins.op == Op::addsub_f32 || ins.op == Op::mf_mul_addsub;
  const std::uint32_t xm = has_mul ? r[ins.rx] : 0u, ym = has_mul ? r[ins.ry] : 0u;
  const std::uint32_t xa = r[ins.rxa], ya = r[ins.rya];
  const F32 p = has_mul ? f32_mul(xm, ym) : F32{true, 0u};
  const F32 a = ins.op == Op::mf_mul_sub ? f32_sub(xa, ya) : f32_add(xa, ya);
  const F32 s = dual ? f32_sub(xa, ya) : F32{true, 0u};
  if (!p.ok || !a.ok || !s.ok) return Error::unsupported_number;
  if (has_mul) {
    r[ins.rn] = p.bits;  // overwritten below if rn == ra or rn == rs
    st.mn = (p.bits & sign_bit) != 0u;
    st.mv = st.mu = st.mi = false;
  }
  r[ins.ra] = a.bits;
  bool an = (a.bits & sign_bit) != 0u;
  if (dual) {
    r[ins.rs] = s.bits;
    an = an || (s.bits & sign_bit) != 0u;  // dual add/subtract: ALU flags ORed (UM p. 2-50)
  }
  set_alu_float(st, false, an);
  return Error::ok;
}

// Fixed-point result flags (DOMAIN_V8 §2): az, an from r; av, ac given;
// as = ai = af = 0; AOS sticky on overflow (UM p. 2-18).
void set_alu_fixed(Status& s, std::uint32_t v, bool av, bool ac) {
  s.az = v == 0u; s.an = (v & sign_bit) != 0u; s.av = av; s.ac = ac;
  s.as = s.ai = s.af = false;
  if (av) s.aos = true;
}

constexpr std::int64_t s32(std::uint32_t v) { return static_cast<std::int64_t>(static_cast<std::int32_t>(v)); }

// The D-027 ops. Registers validated by the caller; nothing is written on error.
Error compute_v8(Regs& r, Status& st, const Instruction& ins) {
  const std::uint32_t x = r[ins.rx];
  const std::uint32_t y = is_v8_unary(ins.op) ? 0u : r[ins.ry];
  switch (ins.op) {
    case Op::sub_i32: case Op::add_ci_i32: case Op::sub_ci_i32: {
      // Rx + Ry + cin or Rx + NOT Ry + cin (TR pp. B-7..B-9), cin = 1 or AC.
      const std::uint32_t b = ins.op == Op::add_ci_i32 ? y : ~y;
      const std::uint32_t cin = ins.op == Op::sub_i32 ? 1u : (st.ac ? 1u : 0u);
      const std::uint64_t t = std::uint64_t{x} + std::uint64_t{b} + std::uint64_t{cin};
      const std::int64_t sv = s32(x) + s32(b) + static_cast<std::int64_t>(cin);
      const std::uint32_t v = static_cast<std::uint32_t>(t & 0xffffffffu);
      r[ins.rn] = v;
      set_alu_fixed(st, v, sv < INT32_MIN || sv > INT32_MAX, (t >> 32) != 0u);
      return Error::ok;
    }
    case Op::comp_i32:
      st.az = x == y; st.an = s32(x) < s32(y);
      st.av = st.ac = st.as = st.ai = st.af = false;
      return Error::ok;
    case Op::pass_i32: case Op::and_i32: case Op::or_i32: case Op::xor_i32: case Op::not_i32:
    case Op::min_i32: case Op::max_i32: {
      std::uint32_t v = 0;
      switch (ins.op) {
        case Op::pass_i32: v = x; break;
        case Op::and_i32: v = x & y; break;
        case Op::or_i32: v = x | y; break;
        case Op::xor_i32: v = x ^ y; break;
        case Op::not_i32: v = ~x; break;
        case Op::min_i32: v = s32(x) < s32(y) ? x : y; break;
        default: v = s32(x) > s32(y) ? x : y; break;  // max_i32
      }
      r[ins.rn] = v;
      set_alu_fixed(st, v, false, false);
      return Error::ok;
    }
    case Op::clip_i32: {
      if (x == sign_bit || y == sign_bit) return Error::unsupported_number;  // |-2^31|
      const std::int64_t sx = s32(x), sy = s32(y);
      const std::int64_t ax = sx < 0 ? -sx : sx, ay = sy < 0 ? -sy : sy;
      const std::int64_t v = ax < ay ? sx : (sx > 0 ? ay : (sx < 0 ? -ay : 0));  // TR p. B-25
      const std::uint32_t w = static_cast<std::uint32_t>(v);
      r[ins.rn] = w;
      set_alu_fixed(st, w, false, false);
      return Error::ok;
    }
    case Op::abs_f32: {
      if (!in_n0(x)) return Error::unsupported_number;
      const std::uint32_t v = x & ~sign_bit;
      r[ins.rn] = v;
      set_alu_float(st, v == 0u, false);
      st.as = (x & sign_bit) != 0u;  // TR p. B-33
      return Error::ok;
    }
    case Op::neg_f32: {
      if (!in_n0(x) || x == 0u) return Error::unsupported_number;  // -(+0) = -0 is outside N0
      const std::uint32_t v = x ^ sign_bit;
      r[ins.rn] = v;
      set_alu_float(st, false, (v & sign_bit) != 0u);
      return Error::ok;
    }
    case Op::min_f32: case Op::max_f32: {
      if (!in_n0(x) || !in_n0(y)) return Error::unsupported_number;
      const bool x_first = ins.op == Op::min_f32 ? f32_less(x, y) : f32_less(y, x);
      const std::uint32_t v = x_first ? x : y;  // equal values have equal bits in N0
      r[ins.rn] = v;
      set_alu_float(st, v == 0u, (v & sign_bit) != 0u);
      return Error::ok;
    }
    case Op::fix_f32: case Op::trunc_f32: case Op::fix_by_f32: case Op::trunc_by_f32: {
      const bool by = ins.op == Op::fix_by_f32 || ins.op == Op::trunc_by_f32;
      const std::int32_t s = by ? static_cast<std::int32_t>(y) : 0;
      if (!scale_ok(s)) return Error::unsupported_number;
      const I32 c = f32_to_i32(x, s, ins.op == Op::fix_f32 || ins.op == Op::fix_by_f32);
      if (!c.ok) return Error::unsupported_number;
      r[ins.rn] = c.bits;
      set_alu_float(st, c.bits == 0u, (c.bits & sign_bit) != 0u);  // af = 1 (HV-cvtaf)
      return Error::ok;
    }
    case Op::float_i32: case Op::float_by_i32: {
      const std::int32_t s = ins.op == Op::float_by_i32 ? static_cast<std::int32_t>(y) : 0;
      if (!scale_ok(s)) return Error::unsupported_number;
      const F32 c = i32_to_f32(x, s);
      if (!c.ok) return Error::unsupported_number;
      r[ins.rn] = c.bits;
      set_alu_float(st, c.bits == 0u, (c.bits & sign_bit) != 0u);
      return Error::ok;
    }
    default:
      break;
  }
  return Error::unsupported;
}

// ---- D-030 shifter (DOMAIN_V10 §3, §4) ----------------------------------------
// Shift / rotate of x by n, -31 <= n <= 31 (checked by the caller).
constexpr std::uint32_t lshift(std::uint32_t x, std::int32_t n) {
  return n >= 0 ? x << static_cast<unsigned>(n) : x >> static_cast<unsigned>(-n);
}
constexpr std::uint32_t ashift(std::uint32_t x, std::int32_t n) {
  if (n >= 0) return x << static_cast<unsigned>(n);
  const unsigned k = static_cast<unsigned>(-n);
  const std::uint32_t fill = (x & sign_bit) != 0u ? ~(0xffffffffu >> k) : 0u;  // k >= 1
  return (x >> k) | fill;
}
constexpr std::uint32_t rot(std::uint32_t x, std::int32_t n) {
  const unsigned k = static_cast<unsigned>(n & 31);  // n mod 32 (two's complement)
  return k == 0u ? x : (x << k) | (x >> (32u - k));
}
constexpr std::uint32_t low_mask(unsigned len) {  // 1 <= len <= 32
  return len == 32u ? 0xffffffffu : (std::uint32_t{1} << len) - 1u;
}
// FDEP / FEXT with 1 <= len, bit + len <= 32 (checked by the caller).
constexpr std::uint32_t fdep(std::uint32_t x, unsigned bit, unsigned len, bool se) {
  const std::uint32_t f = x & low_mask(len);
  std::uint32_t v = f << bit;
  const unsigned top = bit + len;                     // first bit above the field
  if (se && top < 32u && ((f >> (len - 1u)) & 1u) != 0u) v |= 0xffffffffu << top;  // TR p. B-78
  return v;
}
constexpr std::uint32_t fext(std::uint32_t x, unsigned bit, unsigned len, bool se) {
  std::uint32_t v = (x >> bit) & low_mask(len);
  if (se && len < 32u && ((v >> (len - 1u)) & 1u) != 0u) v |= 0xffffffffu << len;  // TR p. B-84
  return v;
}
static_assert(ashift(0x80000000u, -31) == 0xffffffffu && ashift(0x40000000u, -30) == 1u);
static_assert(lshift(0x80000000u, -31) == 1u && lshift(1u, 31) == 0x80000000u);
static_assert(rot(0x80000001u, 1) == 3u && rot(3u, -1) == 0x80000001u && rot(5u, 0) == 5u);
static_assert(fdep(0xffu, 16, 8, false) == 0x00ff0000u);   // UM p. 2-44 Figure 2-7
static_assert(fext(0x87880000u, 23, 8, false) == 0x0fu);   // UM p. 2-45 Figure 2-8
static_assert(fdep(0x2u, 30, 2, true) == 0x80000000u && fdep(0x2u, 4, 2, true) == 0xffffffe0u);
static_assert(fext(0x80000000u, 31, 1, true) == 0xffffffffu && fext(0xdeadbeefu, 0, 32, true) == 0xdeadbeefu);

// The operand of a shifter op: s32(Ry) for *_r, s8(DATA) for the data8 *_i
// ops; for the field ops, the 12-bit {len6, bit6} value (Ry, or imm).
// Writes only Rn (not for btst) and sv / sz / ss; nothing on error.
Error shifter(Regs& r, Status& st, const Instruction& ins) {
  const Op op = shift_base(ins.op);
  const bool imm_form = is_shift_i(ins.op);
  const std::uint32_t x = r[ins.rx];
  const std::uint32_t y = imm_form ? 0u : r[ins.ry];
  std::uint32_t v = 0;
  bool sv = false, sz = false;
  bool write = true;
  if (is_field_op(op)) {
    if (!imm_form && (y >> 12) != 0u) return Error::unsupported_number;  // y[31:12] != 0 (HV-fd)
    const std::uint32_t f = imm_form ? ins.imm : y;
    const unsigned bit = f & 0x3fu, len = (f >> 6) & 0x3fu;
    if (len < 1u || bit + len > 32u) return Error::unsupported_number;  // HV-fd
    const bool se = op == Op::fdep_se_r || op == Op::or_fdep_se_r || op == Op::fext_se_r;
    if (op == Op::fext_r || op == Op::fext_se_r) {
      v = fext(x, bit, len, se);
    } else {
      v = fdep(x, bit, len, se);
      if (op == Op::or_fdep_r || op == Op::or_fdep_se_r) v |= r[ins.rn];  // TR pp. B-76, B-80
    }
    sz = v == 0u;  // sv = 0: bit + len <= 32 (TR pp. B-75..B-85)
  } else {
    const std::int32_t n = imm_form ? static_cast<std::int32_t>(static_cast<std::int8_t>(ins.imm & 0xffu))
                                    : static_cast<std::int32_t>(y);
    switch (op) {
      case Op::lshift_r: case Op::or_lshift_r: case Op::ashift_r: case Op::or_ashift_r: case Op::rot_r: {
        if (n < -31 || n > 31) return Error::unsupported_number;  // HV-shcount / shfill / rot
        if (op == Op::rot_r) {
          v = rot(x, n);                                          // sv = 0 (TR p. B-69)
        } else {
          const bool logical = op == Op::lshift_r || op == Op::or_lshift_r;
          v = logical ? lshift(x, n) : ashift(x, n);
          if (op == Op::or_lshift_r || op == Op::or_ashift_r) v |= r[ins.rn];  // TR pp. B-66, B-68
          sv = n > 0;                                             // TR pp. B-65..B-68 (HYP, HV-shsv)
        }
        sz = v == 0u;  // OR forms: the final Rn (HYP, HV-orsz)
        break;
      }
      case Op::bclr_r: case Op::bset_r: case Op::btgl_r: case Op::btst_r: {
        if (n < 0 || n > 127) return Error::unsupported_number;  // HV-bitneg
        const unsigned p = static_cast<unsigned>(n);
        const std::uint32_t b = p <= 31u ? std::uint32_t{1} << p : 0u;  // p > 31: no bit (TR pp. B-70..B-73)
        sv = p > 31u;
        if (op == Op::btst_r) {
          write = false;
          sz = (x & b) == 0u;  // also for p > 31 (TR p. B-73)
        } else {
          v = op == Op::bclr_r ? x & ~b : op == Op::bset_r ? x | b : x ^ b;
          sz = v == 0u;
        }
        break;
      }
      default:
        return Error::unsupported;
    }
  }
  if (write) r[ins.rn] = v;
  st.sv = sv;
  st.sz = sz;
  st.ss = false;  // only EXP sets SS (UM p. 2-46)
  return Error::ok;
}

// A compute op (is_compute) on registers and status only. Validated registers;
// writes nothing on error. Shared by the standalone ops and by Type 9/11 cop.
Error compute(Regs& r, Status& st, const Instruction& ins) {
  switch (ins.op) {
    case Op::mul_f32: {
      const F32 p = f32_mul(r[ins.rx], r[ins.ry]);
      if (!p.ok) return Error::unsupported_number;
      r[ins.rn] = p.bits;
      st.mn = (p.bits & sign_bit) != 0u;
      st.mv = st.mu = st.mi = false;
      return Error::ok;
    }
    case Op::mul_ssfr: {
      const Ssfr p = ssfr(r[ins.rx], r[ins.ry]);
      if (!p.ok) return Error::unsupported_number;
      r[ins.rn] = p.r;
      st.mn = (p.r & sign_bit) != 0u;
      st.mv = st.mu = st.mi = false;
      return Error::ok;
    }
    case Op::add_f32:
    case Op::sub_f32: {
      const std::uint32_t x = r[ins.rx], y = r[ins.ry];
      const F32 p = ins.op == Op::add_f32 ? f32_add(x, y) : f32_sub(x, y);
      if (!p.ok) return Error::unsupported_number;
      r[ins.rn] = p.bits;
      set_alu_float(st, false, (p.bits & sign_bit) != 0u);
      return Error::ok;
    }
    case Op::pass_f32: {
      const std::uint32_t x = r[ins.rx];
      if (!in_n0(x)) return Error::unsupported_number;
      r[ins.rn] = x;
      set_alu_float(st, x == 0u, (x & sign_bit) != 0u);
      return Error::ok;
    }
    case Op::comp_f32: {
      const std::uint32_t x = r[ins.rx], y = r[ins.ry];
      if (!in_n0(x) || !in_n0(y)) return Error::unsupported_number;
      set_alu_float(st, x == y, f32_less(x, y));
      return Error::ok;
    }
    case Op::add_i32: {
      const std::uint32_t x = r[ins.rx], y = r[ins.ry];
      const std::uint32_t v = x + y;  // mod 2^32, ALUSAT = 0
      const bool carry = v < x;
      const bool ovf = ((~(x ^ y) & (x ^ v)) & sign_bit) != 0u;  // same-sign inputs, sign flips
      r[ins.rn] = v;
      st.az = v == 0u; st.an = (v & sign_bit) != 0u; st.av = ovf; st.ac = carry;
      st.as = st.ai = st.af = false;
      if (ovf) st.aos = true;
      return Error::ok;
    }
    case Op::mf_mul_add: case Op::mf_mul_sub: case Op::addsub_f32: case Op::mf_mul_addsub:
      return multifunction(r, st, ins);
    default:
      break;
  }
  if (is_v8_alu(ins.op)) return compute_v8(r, st, ins);
  if (is_shifter(ins.op)) return shifter(r, st, ins);
  return Error::unsupported;
}

constexpr std::int64_t sext(std::uint32_t v, unsigned bits) {
  const std::int64_t x = static_cast<std::int64_t>(v);
  return (v >> (bits - 1u)) & 1u ? x - (std::int64_t{1} << bits) : x;
}
static_assert(sext(0x3fu, 6) == -1 && sext(0x20u, 6) == -32 && sext(0x1fu, 6) == 31);
static_assert(sext(0x800000u, 24) == -0x800000 && sext(0x7fffffu, 24) == 0x7fffff);

constexpr std::size_t stack_limit = 28;  // DOMAIN_V6 §3 (hardware: 30, interrupt at 29)
constexpr std::size_t loop_limit = 6;    // DOMAIN_V7 §2 (UM pp. 3-32, 3-34: six levels)
constexpr std::uint32_t count_max = 0xFFFFu;  // DOMAIN_V7 §2 (n = 0 and n > 0xFFFF excluded)

// DO ... UNTIL LCE (DOMAIN_V7 §2). Field checks, bad_register and bad_sequence
// were done by the caller. Domain checks, all unsupported_state, then one
// atomic commit: push b = P + 1 on the PC stack and {e, n} on the loop stack.
Error do_loop(Machine& m, const Instruction& ins) {
  const std::int64_t p = static_cast<std::int64_t>(m.pc);
  const std::int64_t e = p + sext(ins.imm, 24);
  if (e <= p || e >= static_cast<std::int64_t>(pc_limit)) return Error::unsupported_state;
  const std::uint32_t n = ins.op == Op::do_lce ? ins.count : m.r[ins.rx];
  if (n < 1u || n > count_max) return Error::unsupported_state;
  if (m.loop_stack.size() >= loop_limit) return Error::unsupported_state;
  if (m.pc_stack.size() >= stack_limit) return Error::unsupported_state;
  if (!m.loop_stack.empty()) {
    // b_out is the PC stack entry pushed with the outer loop; with branches
    // excluded inside loops it is pc_stack.back(). A Machine with a loop but
    // no PC stack entry is inconsistent (O7-3).
    if (m.pc_stack.empty()) return Error::unsupported_state;
    const std::int64_t e_out = static_cast<std::int64_t>(m.loop_stack.back().end);
    const std::int64_t b_out = static_cast<std::int64_t>(m.pc_stack.back());
    if (e > e_out - 3 || p < b_out || p > e_out - 3) return Error::unsupported_state;
  }
  // Commit (reserve first, so an allocation failure leaves m unchanged).
  m.pc_stack.reserve(m.pc_stack.size() + 1u);
  m.loop_stack.reserve(m.loop_stack.size() + 1u);
  m.pc_stack.push_back(static_cast<std::uint32_t>(p + 1));
  m.loop_stack.push_back({static_cast<std::uint32_t>(e), n});
  return Error::ok;
}

// The branch ops. Order (DOMAIN_V6 §3): bad_sequence and the static checks were
// done by the caller; here: condition on the old status, compute if it runs,
// then (taken) target / return range and the stack, then one atomic commit.
Error branch(Machine& m, const Instruction& ins, bool& pc_set) {
  const CondResult c = evaluate(ins.cond, m.status);
  if (c == CondResult::unknown) return Error::unsupported_state;
  const bool taken = c == CondResult::taken;
  const bool runs = ins.cop != Op::nop && (ins.else_compute ? !taken : taken);

  Regs r = m.r;
  Status st = m.status;
  if (runs) {
    const Error e = compute(r, st, compute_of(ins));
    if (e != Error::ok) return e;
  }
  if (!taken) {  // ELSE compute (or nothing): commit the compute only
    m.r = r;
    m.status = st;
    return Error::ok;
  }

  const std::int64_t p = static_cast<std::int64_t>(m.pc);
  std::int64_t target = 0;
  switch (ins.op) {
    case Op::jump: case Op::call: target = static_cast<std::int64_t>(ins.imm); break;
    case Op::jump_pc: case Op::call_pc: target = p + sext(ins.imm, 24); break;
    case Op::jump_pc6: case Op::call_pc6: target = p + sext(ins.imm, 6); break;
    case Op::rts:
      if (m.pc_stack.empty()) return Error::unsupported_state;
      target = static_cast<std::int64_t>(m.pc_stack.back());
      break;
    default: return Error::unsupported;
  }
  const std::int64_t lim = static_cast<std::int64_t>(pc_limit);
  if (target < 0 || target >= lim) return Error::unsupported_state;
  const bool call = is_call(ins.op);
  const std::int64_t ret = p + (ins.delayed ? 3 : 1);
  if (call && ret >= lim) return Error::unsupported_state;
  if (call && m.pc_stack.size() >= stack_limit) return Error::unsupported_state;

  // Commit: compute writes and flags, then push/pop, then pc or pending state.
  if (call) m.pc_stack.reserve(m.pc_stack.size() + 1u);  // may throw before any write
  m.r = r;
  m.status = st;
  if (call) m.pc_stack.push_back(static_cast<std::uint32_t>(ret));
  if (ins.op == Op::rts) m.pc_stack.pop_back();
  const std::uint32_t t = static_cast<std::uint32_t>(target);
  if (ins.delayed) {
    m.pending_slots = 2;
    m.pending_target = t;
  } else {
    m.pc = t;  // nondelayed: the two following words are never fetched here
    pc_set = true;
  }
  return Error::ok;
}

// The execute() body. pc_set reports a taken nondelayed branch (execute wrote pc).
Error exec_impl(Machine& m, const Instruction& ins, bool& pc_set) {
  // Precedence (NOTES_V10.md: v0.10 adds no step. The shifter ops are
  // computes: imm >= 4096 / DATAEX on *_i and a *_i cop at 1, rx / rn / ry
  // at 2, the condition at 4 and the DOMAIN_V10 §3 operand domains at 5.
  // NOTES_V9.md: v0.9 adds Type 4 imm >= 64 and dag rules to 1,
  // ireg/mreg > 7 to 2, the §3 domain to 6, its access to 7. NOTES_V8.md; v0.8 adds no step: the D-027 ops are computes and
  // follow the compute rows below, registers per the contract_v8 field table,
  // their domain at 5. NOTES_V7.md; DO adds imm >= 2^24, count >= 2^16, rx != 0 on
  // do_lce, count != 0 on do_lce_r, and count != 0 on every other op to 1, rx to
  // 2, a delay slot to 3, and its domain checks to 6; a branch op with a loop
  // active is unsupported_state between 3 and 4):
  //  1 unsupported (unknown op/cond/cop; cond on a non-compute, non-branch op;
  //    delayed on a non-branch op; cop/else on an op without a compute field;
  //    cop not a compute op; ELSE with TRUE or without a compute; a compute
  //    without ELSE under a condition; imm >= 2^24 (Type 8) or >= 64 (Type 9);
  //    imm != 0 on rts) -- DOMAIN_V6 §3 step 0 (main 3c40d55)
  //  2 bad_register (indices, multifunction banks, ra == rs; for Types 9/11
  //    those of cop)
  //  3 bad_sequence (any branch op while pending; before the condition)
  //  4 condition: (az&&an) or (!af&&av) for LT/GE/LE/GT -> unsupported_state;
  //    false -> ok, no change (or the ELSE compute)
  //  5 unsupported_number (a compute that runs, standalone or cop)
  //  6 unsupported_state (taken branch: target or return address outside
  //    [0, 2^24), call at 28 entries, rts on empty; the DOMAIN_V9 §3 domain
  //    of a postmodify: I7, Type 4 with L != 0, circular bounds)
  //  7 bad_address
  //  (5-7 never apply to the same op except 5/6 for a branch with compute.)
  pc_set = false;
  if (!known_op(ins.op) || !known_cond(ins.cond)) return Error::unsupported;
  if (ins.cond != Cond::always && !is_compute(ins.op) && !is_branch(ins.op)) return Error::unsupported;
  if (ins.delayed && !is_branch(ins.op)) return Error::unsupported;
  if (has_compute_field(ins.op)) {
    if (ins.cop != Op::nop && !is_cop_compute(ins.cop)) return Error::unsupported;
    if (ins.else_compute && (ins.cond == Cond::always || ins.cop == Op::nop)) return Error::unsupported;
    if (!ins.else_compute && ins.cop != Op::nop && ins.cond != Cond::always) return Error::unsupported;
  } else if (ins.cop != Op::nop || ins.else_compute) {
    return Error::unsupported;
  }
  if ((ins.op == Op::jump || ins.op == Op::jump_pc || ins.op == Op::call || ins.op == Op::call_pc) &&
      ins.imm >= pc_limit)
    return Error::unsupported;
  if ((ins.op == Op::jump_pc6 || ins.op == Op::call_pc6) && ins.imm >= 64u) return Error::unsupported;
  if (ins.op == Op::rts && ins.imm != 0u) return Error::unsupported;
  // DOMAIN_V9 §1 field checks (cond, delayed, cop, else and count on a v0.9
  // op are rejected by the generic rules).
  if (is_type4(ins.op) && ins.imm >= 64u) return Error::unsupported;
  if (is_dag_op(ins.op) ? !known_dag(ins.dag) : ins.dag != Dag::none) return Error::unsupported;
  // DOMAIN_V10 §1 field checks: imm >= 4096 on an *_i op; for the data8 ops,
  // DATAEX = imm[11:8] must be the sign extension of DATA[7] (O10-1).
  if (is_shift_i(ins.op)) {
    if (ins.imm >= 4096u) return Error::unsupported;
    if (!is_field_op(ins.op) && (ins.imm >> 8) != ((ins.imm & 0x80u) != 0u ? 0xfu : 0u))
      return Error::unsupported;
  }
  // DOMAIN_V7 §2 field checks (main 82f47d9). cond, delayed, cop and else on
  // a DO are already rejected by the generic rules above.
  if (is_do(ins.op)) {
    if (ins.imm >= pc_limit || ins.count > count_max) return Error::unsupported;
    if (ins.op == Op::do_lce && ins.rx != 0u) return Error::unsupported;
    if (ins.op == Op::do_lce_r && ins.count != 0u) return Error::unsupported;
  } else if (ins.count != 0u) {
    return Error::unsupported;
  }
  if (has_compute_field(ins.op) ? !registers_ok(compute_of(ins)) : !registers_ok(ins))
    return Error::bad_register;
  if (is_branch(ins.op)) {
    if (m.pending_slots != 0u) return Error::bad_sequence;
    if (!m.loop_stack.empty()) return Error::unsupported_state;  // DOMAIN_V7 §3
    return branch(m, ins, pc_set);
  }
  if (is_do(ins.op)) {
    if (m.pending_slots != 0u) return Error::bad_sequence;  // UM pp. 3-20/3-21
    return do_loop(m, ins);
  }
  const CondResult c = evaluate(ins.cond, m.status);
  if (c == CondResult::unknown) return Error::unsupported_state;
  if (c == CondResult::skipped) return Error::ok;

  if (is_compute(ins.op)) return compute(m.r, m.status, ins);
  if (is_v9_move(ins.op)) return dag_move(m, ins);
  switch (ins.op) {
    case Op::dm_load:
    case Op::dm_store:  // premodify: L and B ignored (DOMAIN_V9 §3, UM p. 4-6)
      return memory(m, ins.op == Op::dm_load, m.i[ins.ireg] + ins.imm, ins.rn);
    case Op::dm_load_abs:
    case Op::dm_store_abs:
      return memory(m, ins.op == Op::dm_load_abs, ins.imm, ins.rn);
    case Op::load_imm:
      m.r[ins.rn] = ins.imm;
      return Error::ok;
    case Op::nop:
      return Error::ok;
    default:
      break;
  }
  return Error::unsupported;
}

// True iff ins would be a taken nondelayed branch on m (pure; used only for the
// pc + 1 bound in step, which does not apply when the next pc is the target).
// For an out-of-range target or return address, or a stack error, execute()
// then reports unsupported_state (NOTES_V6.md).
bool nondelayed_taken(const Machine& m, const Instruction& ins) {
  return is_branch(ins.op) && !ins.delayed && m.pending_slots == 0u && known_cond(ins.cond) &&
         evaluate(ins.cond, m.status) == CondResult::taken;
}

}  // namespace

Error execute(Machine& m, const Instruction& ins) {
  bool pc_set = false;
  return exec_impl(m, ins, pc_set);
}

// step/run: v0.2 rules, plus the D-022 taken nondelayed jump (pc = target, one
// step); every branch op is treated exactly as jump (DOMAIN_V6 §3); plus the
// DOMAIN_V7 §3 loop sequencing after the instruction at the innermost loop end.
Error step(Machine& m) {
  if (m.pc >= pc_limit) return Error::bad_address;
  const auto it = m.pm.find(m.pc);
  if (it == m.pm.end()) return Error::bad_address;
  const Decoded d = decode(it->second);
  if (d.error != Error::ok) return d.error;
  if (!d.instruction) return Error::unsupported;
  const bool began_pending = m.pending_slots > 0u;
  const bool to_target = began_pending && m.pending_slots == 1u;
  // Loop end (DOMAIN_V7 §3): only outside a delay slot, innermost loop only.
  const bool at_end = !began_pending && !m.loop_stack.empty() && m.pc == m.loop_stack.back().end;
  const bool loop_back = at_end && m.loop_stack.back().remaining > 1u;
  // Address bound. At the innermost loop end the next pc is decided by the
  // loop rule first (DOMAIN_V7 §3, main b478030): b on a loop-back (never out
  // of range), e + 1 on the exit. Elsewhere the v0.4 pc + 1 rule.
  if (at_end ? !loop_back && m.pc + 1u >= pc_limit
             : !to_target && !nondelayed_taken(m, *d.instruction) && m.pc + 1u >= pc_limit)
    return Error::bad_address;
  if (at_end && m.pc_stack.empty()) return Error::unsupported_state;  // inconsistent Machine (O7-3)
  const std::uint32_t pc = m.pc;
  bool pc_set = false;
  const Error e = exec_impl(m, *d.instruction, pc_set);
  if (e != Error::ok) return e;
  if (pc_set) return Error::ok;  // taken nondelayed branch: execute set pc = target
  if (began_pending) {
    --m.pending_slots;
    m.pc = m.pending_slots == 0u ? m.pending_target : pc + 1u;
  } else if (at_end) {
    // The instruction at e cannot be a DO or a branch that succeeded (nesting
    // rule; branches are rejected while a loop is active), so back() is still
    // the loop tested above and pending_slots is still 0.
    if (loop_back) {
      --m.loop_stack.back().remaining;
      m.pc = m.pc_stack.back();
    } else {
      m.loop_stack.pop_back();
      m.pc_stack.pop_back();
      m.pc = pc + 1u;
    }
  } else {
    m.pc = pc + 1u;
  }
  return Error::ok;
}

RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps) {
  std::uint64_t steps = 0;
  for (;;) {
    if (m.pc == stop_pc && m.pending_slots == 0u) return {Error::ok, steps, m.pc};
    if (steps == max_steps) return {Error::step_limit, steps, m.pc};
    const Error e = step(m);
    if (e != Error::ok) return {e, steps, m.pc};
    ++steps;
  }
}

}  // namespace lab::v10
