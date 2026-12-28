// lab::v11::execute / step / run for contract v0.11 (machine lane, D-033).
//
// Binding semantics: include/lab/DOMAIN_V11.md on top of DOMAIN_V10.md (and
// through it V9..V3.1, V2). Manual confirmations, error precedence, the
// proofs of the exact methods and observations: machine/NOTES_V11.md
// (NOTES_V10..V3 for the earlier rules).
//
// This is execute_v10.cpp copied into namespace lab::v11 (lab::v10 stays
// frozen; machine.v11.v10same checks v11 against v10 under MODE1 =
// 0x00010000), plus the D-033 additions:
//  - MODE1 (DOMAIN_V11 §2): a required-0 bit gives unsupported_state first,
//    in execute() and step(); RND32 = bit 16 selects the float precision;
//  - the 40-bit register file (§3): a float value is F40(r, x), a 40-bit word
//    w = r << 8 | x. Every float op works on w with a p-bit significand,
//    p = 24 (RND32 = 1, inputs flushed: x read as 0) or p = 32 (RND32 = 0).
//    Fixed-point results, loads and immediates write x = 0; stores write r;
//  - FLOAT writes the exact 40-bit value in both modes (§3.3);
//  - mode1_store_abs / mode1_store (§4).
// References lab::v11::decode (decoder lane) as an external symbol only. No
// host floating-point operation is used.
//
// Atomicity: every path validates into locals first, then performs writes that
// cannot fail (std::map / std::vector allocation aside). Errors leave the
// Machine identical.
#include "lab/contract_v11.hpp"

#include <cstdint>

namespace lab::v11 {
namespace {

constexpr unsigned n_r = 16;
constexpr unsigned n_i = 8;
constexpr std::uint32_t pc_limit = std::uint32_t{1} << 24;

// ---- F40 (DOMAIN_V11 §3) -------------------------------------------------------
// w: bit 39 sign, 38:31 biased exponent E, 30:0 fraction; significand
// S = 2^31 | fraction (32 bits); value = S * 2^(E - 158).
constexpr std::uint32_t sign_bit = 0x80000000u;  // of a 32-bit r / int32
constexpr std::uint64_t sign40 = std::uint64_t{1} << 39;
constexpr std::uint64_t mask40 = (std::uint64_t{1} << 40) - 1u;
constexpr unsigned bexp(std::uint64_t w) { return static_cast<unsigned>((w >> 31) & 0xffu); }
constexpr bool neg40(std::uint64_t w) { return (w & sign40) != 0u; }
constexpr bool is_normal(std::uint64_t w) { return bexp(w) >= 1u && bexp(w) <= 254u; }
constexpr bool in_n0(std::uint64_t w) { return w == 0u || is_normal(w); }  // N0_40
constexpr std::uint64_t sig(std::uint64_t w) { return (w & 0x7fffffffu) | 0x80000000u; }
constexpr std::uint64_t w40(std::uint32_t r, std::uint8_t x) { return (std::uint64_t{r} << 8) | x; }
constexpr std::uint32_t hi(std::uint64_t w) { return static_cast<std::uint32_t>(w >> 8); }
constexpr std::uint8_t lo(std::uint64_t w) { return static_cast<std::uint8_t>(w & 0xffu); }

struct F40 { bool ok; std::uint64_t w; };

constexpr unsigned bit_length(std::uint64_t v) {
  unsigned n = 0;
  while (v != 0u) { ++n; v >>= 1; }
  return n;
}

// Round mag * 2^(ebase - 158) (mag > 0) to nearest with a p-bit significand
// (p = 24 or 32), sign `neg`, ties to even (UM p. 2-8; RN_32 for p = 32,
// DOMAIN_V11 §3.2), applying DOMAIN_V3 exclusions 3-4 with the F40 bounds:
// tiny (|e| < 2^-126) before rounding, overflow (biased exponent > 254) after.
// The p-bit significand q is stored left-aligned in the 32-bit S, so for
// p = 24 the 8 low fraction bits (= x) are 0. Any mag < 2^64.
constexpr F40 round_rn(bool neg, std::uint64_t mag, int ebase, unsigned p) {
  const unsigned n = bit_length(mag);
  std::uint64_t q = 0;
  int k = 0;  // mag ~ q * 2^k
  if (n <= p) {
    q = mag << (p - n);  // exact
    k = -static_cast<int>(p - n);
  } else {
    const unsigned sh = n - p;
    q = mag >> sh;  // in [2^(p-1), 2^p)
    k = static_cast<int>(sh);
  }
  // value = q * 2^(ebase + k - 158), q in [2^(p-1), 2^p): biased exponent
  int er = ebase + k + static_cast<int>(p) - 32;
  if (er < 1) return {false, 0u};  // tiny, before rounding
  if (n > p) {
    const unsigned sh = n - p;
    const std::uint64_t rem = mag & ((std::uint64_t{1} << sh) - 1u);
    const std::uint64_t half = std::uint64_t{1} << (sh - 1u);
    if (rem > half || (rem == half && (q & 1u) != 0u)) {  // nearest; tie -> LSB 0
      ++q;
      if (q == (std::uint64_t{1} << p)) { q >>= 1; ++er; }
    }
  }
  if (er > 254) return {false, 0u};  // |r| > largest finite (F40: (2 - 2^-31) * 2^127)
  const std::uint64_t s32 = q << (32u - p);
  return {true, (neg ? sign40 : 0u) | (static_cast<std::uint64_t>(er) << 31) | (s32 & 0x7fffffffu)};
}

constexpr F40 f40_mul(std::uint64_t x, std::uint64_t y, unsigned p) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0u};
  if (x == 0u || y == 0u) {                       // e = 0 (v0.3.1 zero products)
    const std::uint64_t other = x == 0u ? y : x;  // +0 or in N
    if (neg40(other)) return {false, 0u};         // -0 product: MN not stated
    return {true, 0u};                            // +0
  }
  // |x*y| = Sx*Sy * 2^(Ex+Ey-316) = P * 2^(ebase-158); P < 2^64
  const int ebase = static_cast<int>(bexp(x)) + static_cast<int>(bexp(y)) - 158;
  return round_rn(neg40(x) != neg40(y), sig(x) * sig(y), ebase, p);
}

// x + y. Exact for an exponent difference d <= 31 (S_a << d < 2^63). For
// d >= 32, b is cut to units of u = 2^-30 ulp(a) with a sticky half-unit
// (NOTES_V11.md, "Addition with d >= 32"): every bit at or above u and the
// "nonzero below u" flag of the exact sum or difference are kept, and that is
// all RN_p (p <= 32: the rounding half bit is at >= ulp(a)/4), the tiny test
// and the zero test depend on.
constexpr F40 f40_add(std::uint64_t x, std::uint64_t y, unsigned p) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0u};
  if (x == 0u && y == 0u) return {false, 0u};  // e = 0
  if (x == 0u || y == 0u) {                    // exact: the other operand, in N
    const std::uint64_t v = x == 0u ? y : x;
    // A p-bit result must be representable; under p = 24 v has x = 0 already
    // (flushed input), under p = 32 v is a 32-bit significand: exact.
    return round_rn(neg40(v), sig(v), static_cast<int>(bexp(v)), p);
  }
  std::uint64_t a = x, b = y;
  if (bexp(b) > bexp(a)) { a = y; b = x; }
  const unsigned d = bexp(a) - bexp(b);
  std::uint64_t ma = 0, mb = 0;
  int ebase = 0;
  if (d <= 31u) {
    ma = sig(a) << d;  // < 2^63
    mb = sig(b);
    ebase = static_cast<int>(bexp(a)) - static_cast<int>(d);
  } else {
    const unsigned t = d - 30u;  // >= 2; b in units of 2^-30 ulp(a): sig(b) >> t
    const std::uint64_t bh = t >= 64u ? 0u : sig(b) >> t;
    const bool sticky = t >= 64u || (sig(b) & ((std::uint64_t{1} << t) - 1u)) != 0u;
    ma = sig(a) << 31;                   // units of 2^-31 ulp(a), < 2^63
    mb = (bh << 1) | (sticky ? 1u : 0u);  // < 2^32
    ebase = static_cast<int>(bexp(a)) - 31;
  }
  const bool sa = neg40(a), sb = neg40(b);
  if (sa == sb) return round_rn(sa, ma + mb, ebase, p);
  if (ma == mb) return {false, 0u};  // e = 0 (only possible for d <= 31)
  return ma > mb ? round_rn(sa, ma - mb, ebase, p) : round_rn(sb, mb - ma, ebase, p);
}

constexpr F40 f40_sub(std::uint64_t x, std::uint64_t y, unsigned p) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0u};
  if (y == 0u) return f40_add(x, 0u, p);
  return f40_add(x, y ^ sign40, p);  // y in N, so -y in N
}

// Numeric order on N0_40 (no -0, so sign-magnitude order is total).
constexpr bool f40_less(std::uint64_t x, std::uint64_t y) {
  const bool nx = neg40(x), ny = neg40(y);
  if (nx != ny) return nx;
  return nx ? (x & ~sign40) > (y & ~sign40) : x < y;
}

// p = 24 on flushed operands: the v0.10 binary32 vectors (execute_v10.cpp).
constexpr std::uint32_t m24(std::uint32_t a, std::uint32_t b) { return hi(f40_mul(w40(a, 0), w40(b, 0), 24).w); }
constexpr std::uint32_t a24(std::uint32_t a, std::uint32_t b) { return hi(f40_add(w40(a, 0), w40(b, 0), 24).w); }
constexpr bool a24ok(std::uint32_t a, std::uint32_t b) { return f40_add(w40(a, 0), w40(b, 0), 24).ok; }
static_assert(m24(0x3f800000u, 0x3f000000u) == 0x3f000000u);
static_assert(a24(0x3f800000u, 0x3f800000u) == 0x40000000u);
static_assert(a24(0x3f800000u, 0x33800000u) == 0x3f800000u);  // 1 + 2^-24: tie, even
static_assert(a24(0x3f800001u, 0x33800000u) == 0x3f800002u);  // odd + half: up to even
static_assert(m24(0x3fc00000u, 0x3f800001u) == 0x3fc00002u);  // 1.5 + 1.5u: tie, even
static_assert(f40_mul(0u, w40(0x3f800000u, 0), 24).ok && f40_mul(0u, w40(0x3f800000u, 0), 24).w == 0u);
static_assert(!f40_mul(0u, w40(0xbf800000u, 0), 32).ok);       // would be -0
static_assert(a24(0x3f800000u, 0x33800001u) == 0x3f800001u);
static_assert(!f40_sub(w40(0x3f800000u, 0), w40(0x3f800000u, 0), 24).ok);  // zero
static_assert(m24(0x3f800001u, 0x3f800001u) == 0x3f800002u);
static_assert(!a24ok(0x7f7fffffu, 0x73000000u));  // max + half ulp: tie -> 2^128, overflow
static_assert(a24(0x7f7fffffu, 0x72ffffffu) == 0x7f7fffffu);
static_assert(a24(0x3f800000u, 0x00800000u) == 0x3f800000u);  // d = 126 (sticky path)
static_assert(f40_less(w40(0xbf800000u, 0), 0u) && !f40_less(w40(0x3f800000u, 0), w40(0x3f800000u, 0)));
// p = 32 (DOMAIN_V11 §3.2), NOTES_V11.md derivations:
// studio pinned row: 3e29667c * be277555 -> bcdd9efd f3 (24-bit: bcdd9efe 00).
static_assert(f40_mul(w40(0x3e29667cu, 0), w40(0xbe277555u, 0), 32).w == 0xbcdd9efdf3u);
static_assert(f40_mul(w40(0x3e29667cu, 0), w40(0xbe277555u, 0), 24).w == 0xbcdd9efe00u);
// Ties at the 32-bit boundary: ulp_32(1) = 2^-31, so 2^-32 (0x2f800000) is half an ulp.
static_assert(f40_add(w40(0x3f800000u, 0), w40(0x2f800000u, 0), 32).w == 0x3f80000000u);  // 1 + 2^-32: tie, even
static_assert(f40_add(w40(0x3f800000u, 1), w40(0x2f800000u, 0), 32).w == 0x3f80000002u);  // odd + half: up
static_assert(f40_add(w40(0x3f800000u, 0), w40(0x2f800001u, 0), 32).w == 0x3f80000001u);  // above half
// max F40 + half its ulp (2^95 = 0x6f000000, d = 32: sticky path): tie, odd -> 2^128, overflow.
static_assert(!f40_add(w40(0x7f7fffffu, 0xff), w40(0x6f000000u, 0), 32).ok);
static_assert(f40_add(w40(0x7f7fffffu, 0xff), w40(0x6effffffu, 0xff), 32).w == 0x7f7fffffffu);
static_assert(f40_add(w40(0x3f800000u, 0), w40(0x2f000000u, 0), 32).w == 0x3f80000000u);  // d = 33, below half
// 1 - 2^-33 lies halfway between 1 - 2^-32 (S odd) and 1: tie, even -> 1 (one-bit cancellation, d = 33).
static_assert(f40_sub(w40(0x3f800000u, 0), w40(0x2f000000u, 0), 32).w == 0x3f80000000u);
static_assert(f40_sub(w40(0x3f800000u, 0), w40(0x2f000001u, 0), 32).w == 0x3f7fffffffu);  // just above half: down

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

// ---- v0.8 conversions (DOMAIN_V8 §4, DOMAIN_V11 §3.2/§3.3) ---------------------
// Scale bound: -128 <= s <= 127 (lab bound).
constexpr bool scale_ok(std::int32_t s) { return s >= -128 && s <= 127; }

// FIX / TRUNC of v = F40 * 2^s, w in N0_40. For w != 0, v = S * 2^(e - 158),
// e = E + s, S the 32-bit significand. 2^-126 <= |v| < 2^31 is exactly
// 1 <= e <= 157 (|v| in [2^(e-127), 2^(e-126))), the TR p. B-40 AV rule as the
// upper bound. e <= 157 means v = S / 2^sh with sh = 158 - e >= 1. nearest =
// FIX with TRUNC = 0 (ties to even on the magnitude); otherwise toward zero.
// O11-1 (NOTES_V11.md): FIX of |v| = 2^31 - 1/2 (e = 157, S = 2^32 - 1, only
// reachable with x != 0) rounds to |r| = 2^31, which is not an int32 (or is
// -2^31, the v0.10-excluded overflow value): unsupported_number.
struct I32 { bool ok; std::uint32_t bits; };
constexpr I32 f40_to_i32(std::uint64_t w, std::int32_t s, bool nearest) {
  if (!in_n0(w)) return {false, 0u};
  if (w == 0u) return {true, 0u};
  const int e = static_cast<int>(bexp(w)) + s;
  if (e < 1 || e > 157) return {false, 0u};
  // TRUNC of -1 < v < 0 is excluded (DOMAIN_V8 §4 amendment, HV-truncneg):
  // |v| < 1 is exactly e <= 126.
  if (!nearest && neg40(w) && e <= 126) return {false, 0u};
  const unsigned sh = static_cast<unsigned>(158 - e);  // 1 .. 157
  std::uint64_t mag = 0;
  if (sh <= 33u) {
    const std::uint64_t q = sig(w) >> sh;
    const std::uint64_t rem = sig(w) & ((std::uint64_t{1} << sh) - 1u);
    const std::uint64_t half = std::uint64_t{1} << (sh - 1u);
    mag = q;
    if (nearest && (rem > half || (rem == half && (q & 1u) != 0u))) ++mag;
  }  // sh > 33: |v| < 2^32 * 2^-34 = 1/4, below half: 0 in both modes
  if (mag >= (std::uint64_t{1} << 31)) return {false, 0u};  // O11-1
  const std::uint32_t m32 = static_cast<std::uint32_t>(mag);
  return {true, neg40(w) ? 0u - m32 : m32};
}

// FLOAT of sx * 2^s: the exact value as F40 (DOMAIN_V11 §3.3, TR p. B-41
// "40-bit boundary", regardless of RND32). |sx| <= 2^31 has n <= 32
// significant bits, so it fits the 32-bit significand. r = w >> 8 is the
// v0.10 binary32 truncation. sx = 0 -> +0. 2^-126 <= |v| < 2^128 is exactly
// 1 <= n - 1 + s + 127 <= 254.
constexpr F40 i32_to_f40(std::uint32_t x, std::int32_t s) {
  if (x == 0u) return {true, 0u};
  const bool neg = (x & sign_bit) != 0u;
  const std::uint64_t mag = neg ? (std::uint64_t{1} << 32) - x : x;  // 1 .. 2^31
  const unsigned n = bit_length(mag);
  const int e = static_cast<int>(n) - 1 + s + 127;
  if (e < 1 || e > 254) return {false, 0u};
  const std::uint64_t q = mag << (32u - n);  // exact
  return {true, (neg ? sign40 : 0u) | (static_cast<std::uint64_t>(e) << 31) | (q & 0x7fffffffu)};
}

constexpr std::uint32_t fl(std::uint32_t x, std::int32_t s) { return hi(i32_to_f40(x, s).w); }
static_assert(fl(0x01000003u, 0) == 0x4b800001u);  // DOMAIN_V8 §4 example (r part)
static_assert(i32_to_f40(0x01000003u, 0).w == 0x4b80000180u);  // x holds the dropped 1 (DOMAIN_V11 §3.3)
static_assert(fl(0x80000000u, 0) == 0xcf000000u);
static_assert(fl(0xffffffffu, 0) == 0xbf800000u);
static_assert(i32_to_f40(0x7fffffffu, 0).w == 0x4efffffffeu);  // r truncated (v0.10), x = fe
static_assert(fl(1u, -126) == 0x00800000u && !i32_to_f40(1u, -127).ok);
static_assert(fl(1u, 127) == 0x7f000000u && !i32_to_f40(2u, 127).ok);
constexpr std::uint32_t fx(std::uint32_t r, std::uint8_t x, std::int32_t s, bool n) {
  return f40_to_i32(w40(r, x), s, n).bits;
}
constexpr bool fxok(std::uint32_t r, std::uint8_t x, std::int32_t s, bool n) { return f40_to_i32(w40(r, x), s, n).ok; }
static_assert(fx(0x3fc00000u, 0, 0, true) == 2u);            // 1.5 -> 2
static_assert(fx(0x40200000u, 0, 0, true) == 2u);            // 2.5 -> 2
static_assert(fx(0xbfc00000u, 0, 0, true) == 0xfffffffeu);   // -1.5 -> -2
static_assert(fx(0xbf000000u, 0, 0, true) == 0u);            // -0.5 -> 0
static_assert(fx(0xbfc00000u, 0, 0, false) == 0xffffffffu);  // TRUNC -1.5 -> -1
static_assert(fx(0xbf800000u, 0, 0, false) == 0xffffffffu);  // TRUNC -1 -> -1
static_assert(!fxok(0xbf7fffffu, 0, 0, false) && fxok(0xbf7fffffu, 0, 0, true));
static_assert(fx(0x4effffffu, 0, 0, true) == 0x7fffff80u);
static_assert(!fxok(0x4f000000u, 0, 0, true) && !fxok(0xcf000000u, 0, 0, true));
static_assert(fx(0x3f800000u, 0, 30, true) == 0x40000000u && !fxok(0x3f800000u, 0, 31, true));
// 40-bit operands (DOMAIN_V11 §3.2): 2.5 + 2^-29 (x = 0x02 at E = 128, ulp_32 = 2^-30) -> FIX 3, TRUNC 2.
static_assert(fx(0x40200000u, 0x02, 0, true) == 3u && fx(0x40200000u, 0x02, 0, false) == 2u);
static_assert(fx(0x4effffffu, 0xfe, 0, true) == 0x7fffffffu);   // 2^31 - 1 exactly
static_assert(!fxok(0x4effffffu, 0xff, 0, true) && !fxok(0xceffffffu, 0xff, 0, true));  // O11-1
static_assert(fx(0x4effffffu, 0xff, 0, false) == 0x7fffffffu && fx(0xceffffffu, 0xff, 0, false) == 0x80000001u);
// The 22 D-027 ALU computes (contract_v11.hpp).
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

// The D-029 DAG1 moves (contract_v11.hpp).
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
// The D-030 shifter ops (contract_v11.hpp): 15 register forms, then the same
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
    case Op::mode1_store_abs: case Op::mode1_store:  // v0.11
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
// plus the shifter register forms (contract_v11.hpp; *_i are never a cop).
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
    case Op::mode1_store: return ins.ireg < n_i;   // rn unused (DOMAIN_V11 §1)
    case Op::mode1_store_abs: return true;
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
    m.x[rn] = 0u;  // 32-bit DM zero-fills bits 7:0 (DOMAIN_V11 §3, UM p. 5-40)
  } else {
    m.dm[a] = m.r[rn];  // bits 39:8; x is dropped (truncation, UM p. 5-40)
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

// DM(a) = MODE1 (DOMAIN_V11 §4): the dm_store access rule, no flag change.
Error mode1_store(Machine& m, std::uint32_t a) {
  const Error e = access_ok(m, false, a);
  if (e != Error::ok) return e;
  m.dm[a] = m.mode1;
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
  if (load) {
    m.r[ins.rn] = m.dm.find(addr)->second;
    m.x[ins.rn] = 0u;  // DOMAIN_V11 §3
  } else {
    m.dm[addr] = m.r[ins.rn];
  }
  m.i[a] = ni.v;
  return Error::ok;
}

// The data register file as compute() sees it (DOMAIN_V11 §3). Fixed-point
// reads use r; fixed-point writes set x = 0. Float reads give F40(r, x), with
// x flushed to 0 under RND32 = 1 (§3.1); float writes store all 40 bits.
struct Regs {
  std::array<std::uint32_t, 16> r;
  std::array<std::uint8_t, 16> x;
  bool rnd32;
  unsigned p() const { return rnd32 ? 24u : 32u; }
  std::uint64_t f(unsigned k) const { return w40(r[k], rnd32 ? std::uint8_t{0} : x[k]); }
  void set_i(unsigned k, std::uint32_t v) { r[k] = v; x[k] = 0u; }
  void set_f(unsigned k, std::uint64_t w) { r[k] = hi(w); x[k] = lo(w); }
};

// Multifunction: read all four operands, compute every component, check every
// component, then write. Any out-of-domain component -> no change at all.
// Write order is multiplier first, then ALU (sum, then difference), so when rn
// equals ra or rs the register ends with the ALU value (UM p. 2-10 precedence:
// ALU over multiplier). ra != rs is checked earlier. The product still sets
// mn/mv/mu/mi even when its register write is overridden.
Error multifunction(Regs& r, Status& st, const Instruction& ins) {
  const bool has_mul = ins.op != Op::addsub_f32;
  const bool dual = ins.op == Op::addsub_f32 || ins.op == Op::mf_mul_addsub;
  const unsigned pr = r.p();
  const std::uint64_t xm = has_mul ? r.f(ins.rx) : 0u, ym = has_mul ? r.f(ins.ry) : 0u;
  const std::uint64_t xa = r.f(ins.rxa), ya = r.f(ins.rya);
  const F40 p = has_mul ? f40_mul(xm, ym, pr) : F40{true, 0u};
  const F40 a = ins.op == Op::mf_mul_sub ? f40_sub(xa, ya, pr) : f40_add(xa, ya, pr);
  const F40 s = dual ? f40_sub(xa, ya, pr) : F40{true, 0u};
  if (!p.ok || !a.ok || !s.ok) return Error::unsupported_number;
  if (has_mul) {
    r.set_f(ins.rn, p.w);  // overwritten below if rn == ra or rn == rs (all 40 bits)
    st.mn = neg40(p.w);
    st.mv = st.mu = st.mi = false;
  }
  r.set_f(ins.ra, a.w);
  bool an = neg40(a.w);
  if (dual) {
    r.set_f(ins.rs, s.w);
    an = an || neg40(s.w);  // dual add/subtract: ALU flags ORed (UM p. 2-50)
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
  const std::uint32_t x = r.r[ins.rx];                              // fixed-point: r only
  const std::uint32_t y = is_v8_unary(ins.op) ? 0u : r.r[ins.ry];
  const std::uint64_t fx = r.f(ins.rx);                             // float: F40
  const std::uint64_t fy = is_v8_unary(ins.op) ? 0u : r.f(ins.ry);
  switch (ins.op) {
    case Op::sub_i32: case Op::add_ci_i32: case Op::sub_ci_i32: {
      // Rx + Ry + cin or Rx + NOT Ry + cin (TR pp. B-7..B-9), cin = 1 or AC.
      const std::uint32_t b = ins.op == Op::add_ci_i32 ? y : ~y;
      const std::uint32_t cin = ins.op == Op::sub_i32 ? 1u : (st.ac ? 1u : 0u);
      const std::uint64_t t = std::uint64_t{x} + std::uint64_t{b} + std::uint64_t{cin};
      const std::int64_t sv = s32(x) + s32(b) + static_cast<std::int64_t>(cin);
      const std::uint32_t v = static_cast<std::uint32_t>(t & 0xffffffffu);
      r.set_i(ins.rn, v);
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
      r.set_i(ins.rn, v);
      set_alu_fixed(st, v, false, false);
      return Error::ok;
    }
    case Op::clip_i32: {
      if (x == sign_bit || y == sign_bit) return Error::unsupported_number;  // |-2^31|
      const std::int64_t sx = s32(x), sy = s32(y);
      const std::int64_t ax = sx < 0 ? -sx : sx, ay = sy < 0 ? -sy : sy;
      const std::int64_t v = ax < ay ? sx : (sx > 0 ? ay : (sx < 0 ? -ay : 0));  // TR p. B-25
      const std::uint32_t w = static_cast<std::uint32_t>(v);
      r.set_i(ins.rn, w);
      set_alu_fixed(st, w, false, false);
      return Error::ok;
    }
    case Op::abs_f32: {
      if (!in_n0(fx)) return Error::unsupported_number;
      const std::uint64_t v = fx & ~sign40;  // the operand's 40 bits (§3.2)
      r.set_f(ins.rn, v);
      set_alu_float(st, v == 0u, false);
      st.as = neg40(fx);  // TR p. B-33
      return Error::ok;
    }
    case Op::neg_f32: {
      if (!in_n0(fx) || fx == 0u) return Error::unsupported_number;  // -(+0) = -0 is outside N0
      const std::uint64_t v = fx ^ sign40;
      r.set_f(ins.rn, v);
      set_alu_float(st, false, neg40(v));
      return Error::ok;
    }
    case Op::min_f32: case Op::max_f32: {
      if (!in_n0(fx) || !in_n0(fy)) return Error::unsupported_number;
      const bool x_first = ins.op == Op::min_f32 ? f40_less(fx, fy) : f40_less(fy, fx);  // exact F40
      const std::uint64_t v = x_first ? fx : fy;  // equal values have equal bits in N0_40
      r.set_f(ins.rn, v);
      set_alu_float(st, v == 0u, neg40(v));
      return Error::ok;
    }
    case Op::fix_f32: case Op::trunc_f32: case Op::fix_by_f32: case Op::trunc_by_f32: {
      const bool by = ins.op == Op::fix_by_f32 || ins.op == Op::trunc_by_f32;
      const std::int32_t s = by ? static_cast<std::int32_t>(y) : 0;
      if (!scale_ok(s)) return Error::unsupported_number;
      const I32 c = f40_to_i32(fx, s, ins.op == Op::fix_f32 || ins.op == Op::fix_by_f32);
      if (!c.ok) return Error::unsupported_number;
      r.set_i(ins.rn, c.bits);  // fixed-point result: x = 0
      set_alu_float(st, c.bits == 0u, (c.bits & sign_bit) != 0u);  // af = 1 (HV-cvtaf)
      return Error::ok;
    }
    case Op::float_i32: case Op::float_by_i32: {
      const std::int32_t s = ins.op == Op::float_by_i32 ? static_cast<std::int32_t>(y) : 0;
      if (!scale_ok(s)) return Error::unsupported_number;
      const F40 c = i32_to_f40(x, s);  // exact 40 bits in both modes (§3.3)
      if (!c.ok) return Error::unsupported_number;
      r.set_f(ins.rn, c.w);
      set_alu_float(st, c.w == 0u, neg40(c.w));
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
  const std::uint32_t x = r.r[ins.rx];
  const std::uint32_t y = imm_form ? 0u : r.r[ins.ry];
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
      if (op == Op::or_fdep_r || op == Op::or_fdep_se_r) v |= r.r[ins.rn];  // TR pp. B-76, B-80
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
          if (op == Op::or_lshift_r || op == Op::or_ashift_r) v |= r.r[ins.rn];  // TR pp. B-66, B-68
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
  if (write) r.set_i(ins.rn, v);  // fixed-point result: x = 0 (UM p. 2-41)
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
      const F40 p = f40_mul(r.f(ins.rx), r.f(ins.ry), r.p());
      if (!p.ok) return Error::unsupported_number;
      r.set_f(ins.rn, p.w);
      st.mn = neg40(p.w);
      st.mv = st.mu = st.mi = false;
      return Error::ok;
    }
    case Op::mul_ssfr: {
      const Ssfr p = ssfr(r.r[ins.rx], r.r[ins.ry]);
      if (!p.ok) return Error::unsupported_number;
      r.set_i(ins.rn, p.r);
      st.mn = (p.r & sign_bit) != 0u;
      st.mv = st.mu = st.mi = false;
      return Error::ok;
    }
    case Op::add_f32:
    case Op::sub_f32: {
      const std::uint64_t x = r.f(ins.rx), y = r.f(ins.ry);
      const F40 p = ins.op == Op::add_f32 ? f40_add(x, y, r.p()) : f40_sub(x, y, r.p());
      if (!p.ok) return Error::unsupported_number;
      r.set_f(ins.rn, p.w);
      set_alu_float(st, false, neg40(p.w));
      return Error::ok;
    }
    case Op::pass_f32: {
      const std::uint64_t x = r.f(ins.rx);
      if (!in_n0(x)) return Error::unsupported_number;
      r.set_f(ins.rn, x);  // the operand's 40 bits (§3.2; x flushed under RND32 = 1)
      set_alu_float(st, x == 0u, neg40(x));
      return Error::ok;
    }
    case Op::comp_f32: {
      const std::uint64_t x = r.f(ins.rx), y = r.f(ins.ry);
      if (!in_n0(x) || !in_n0(y)) return Error::unsupported_number;
      set_alu_float(st, x == y, f40_less(x, y));  // exact F40 values (§3.2)
      return Error::ok;
    }
    case Op::add_i32: {
      const std::uint32_t x = r.r[ins.rx], y = r.r[ins.ry];
      const std::uint32_t v = x + y;  // mod 2^32, ALUSAT = 0
      const bool carry = v < x;
      const bool ovf = ((~(x ^ y) & (x ^ v)) & sign_bit) != 0u;  // same-sign inputs, sign flips
      r.set_i(ins.rn, v);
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

  Regs r{m.r, m.x, (m.mode1 & mode1_rnd32) != 0u};
  Status st = m.status;
  if (runs) {
    const Error e = compute(r, st, compute_of(ins));
    if (e != Error::ok) return e;
  }
  if (!taken) {  // ELSE compute (or nothing): commit the compute only
    m.r = r.r;
    m.x = r.x;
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
  m.r = r.r;
  m.x = r.x;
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
  // Precedence (NOTES_V11.md: v0.11 adds step 0, a required-0 MODE1 bit ->
  // unsupported_state, checked in execute() and step() before this body; the
  // mode1 stores follow the dm_store rows: ireg at 2, the access at 7.
  // NOTES_V10.md: v0.10 adds no step. The shifter ops are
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

  if (is_compute(ins.op)) {
    Regs r{m.r, m.x, (m.mode1 & mode1_rnd32) != 0u};
    Status st = m.status;
    const Error e = compute(r, st, ins);
    if (e != Error::ok) return e;
    m.r = r.r;
    m.x = r.x;
    m.status = st;
    return Error::ok;
  }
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
      m.x[ins.rn] = 0u;  // DOMAIN_V11 §3
      return Error::ok;
    case Op::mode1_store:  // Type 15 addressing, as dm_store (DOMAIN_V11 §4)
      return mode1_store(m, m.i[ins.ireg] + ins.imm);
    case Op::mode1_store_abs:
      return mode1_store(m, ins.imm);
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

// DOMAIN_V11 §2: a required-0 MODE1 bit is unsupported_state before anything else.
bool mode1_ok(const Machine& m) { return (m.mode1 & mode1_required_zero) == 0u; }

}  // namespace

Error execute(Machine& m, const Instruction& ins) {
  if (!mode1_ok(m)) return Error::unsupported_state;
  bool pc_set = false;
  return exec_impl(m, ins, pc_set);
}

// step/run: v0.2 rules, plus the D-022 taken nondelayed jump (pc = target, one
// step); every branch op is treated exactly as jump (DOMAIN_V6 §3); plus the
// DOMAIN_V7 §3 loop sequencing after the instruction at the innermost loop end.
Error step(Machine& m) {
  if (!mode1_ok(m)) return Error::unsupported_state;  // DOMAIN_V11 §2, first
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

}  // namespace lab::v11
