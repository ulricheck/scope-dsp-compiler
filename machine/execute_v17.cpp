// lab::v17::execute / step / run for contract v0.17 (machine lane, D-053).
//
// Binding semantics: include/lab/DOMAIN_V17.md on top of DOMAIN_V16.md (and
// through it V15..V3.1, V2). Readings and ambiguities: machine/NOTES_V17.md
// (NOTES_V16..V3 for the earlier rules).
//
// This is execute_v16.cpp copied into namespace lab::v17 with the v0.17 types
// (lab::v16 stays frozen and bit-identical; machine.v17.v16_equiv checks v17
// against v16), plus the D-053 changes, nothing else:
//  - §1: three forms, mode1_load_abs (MODE1 = DM(imm)), bit_set_mode1 and
//    bit_clr_mode1 (imm = mask). cond = always, no cop, not delayed (generic
//    field rules). In a delay slot or as the last instruction of a DO loop:
//    unsupported.
//  - §2: only RND32 may change. BIT SET / CLR: mask == mode1_rnd32 exactly;
//    the load: the word differs from MODE1 in no bit except RND32. Otherwise
//    unsupported_state, Machine unchanged.
//  - §3: a MODE1 write sets mode1_settling. The next instruction must be a
//    settling-safe form (settling_safe below), otherwise unsupported_state;
//    executing it clears the flag. MODE1 itself is written at once: no safe
//    form reads MODE1, so the new value is first seen by the instruction
//    after the settling one, as §3 says.
// Float ops read RND32 from MODE1 exactly as v0.11..v0.16 (Regs::rnd32), so
// RND32 = 1 is the DOMAIN_V11 §2 RND32 = 1 semantics.
// Errors and their order are v0.16's plus the v0.17 positions in
// NOTES_V17.md (R17-1). No host floating-point operation.
//
// Decoding (step): see DECODE SWITCH below (lab::v17::decode, decoder lane;
// position 0 is a lab::v16::decode adapter).
//
// Atomicity: every path validates into locals first, then performs writes that
// cannot fail (std::map / std::vector allocation aside). Errors leave the
// Machine identical.
#include "lab/contract_v17.hpp"

#include <cstdint>

namespace lab::v17 {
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
// H1 (DOMAIN_V15 §1): +-Inf, biased exponent 255, zero fraction (r = sign | 0x7f800000, x = 0).
constexpr std::uint64_t inf40(bool neg) { return (neg ? sign40 : 0u) | (std::uint64_t{0xffu} << 31); }
static_assert(inf40(false) == (std::uint64_t{0x7f800000u} << 8) && inf40(true) == (std::uint64_t{0xff800000u} << 8));

// Why a float op is outside the v0.11 domain (DOMAIN_V3 rules 1-4, v0.3.1):
// the lifted cases L6 (zero), L7 (negzero) and L8 (overflow of a discarded
// product) are decided by the caller (DOMAIN_V12 §2).
enum class Rej : std::uint8_t { none, operand, zero, negzero, tiny, overflow };
struct F40 { bool ok; std::uint64_t w; Rej why = Rej::none; };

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
  if (er < 1) return {false, 0u, Rej::tiny};  // tiny, before rounding
  if (n > p) {
    const unsigned sh = n - p;
    const std::uint64_t rem = mag & ((std::uint64_t{1} << sh) - 1u);
    const std::uint64_t half = std::uint64_t{1} << (sh - 1u);
    if (rem > half || (rem == half && (q & 1u) != 0u)) {  // nearest; tie -> LSB 0
      ++q;
      if (q == (std::uint64_t{1} << p)) { q >>= 1; ++er; }
    }
  }
  if (er > 254) return {false, 0u, Rej::overflow};  // |r| > largest finite (F40: (2 - 2^-31) * 2^127)
  const std::uint64_t s32 = q << (32u - p);
  return {true, (neg ? sign40 : 0u) | (static_cast<std::uint64_t>(er) << 31) | (s32 & 0x7fffffffu)};
}

constexpr F40 f40_mul(std::uint64_t x, std::uint64_t y, unsigned p) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0u, Rej::operand};
  if (x == 0u || y == 0u) {                       // e = 0 (v0.3.1 zero products)
    const std::uint64_t other = x == 0u ? y : x;  // +0 or in N
    if (neg40(other)) return {false, sign40, Rej::negzero};  // -0 product (L7 under RND32 = 0)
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
  if (!in_n0(x) || !in_n0(y)) return {false, 0u, Rej::operand};
  if (x == 0u && y == 0u) return {false, 0u, Rej::zero};  // e = 0 (L6 under RND32 = 0)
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
  if (ma == mb) return {false, 0u, Rej::zero};  // e = 0 (only possible for d <= 31; L6)
  return ma > mb ? round_rn(sa, ma - mb, ebase, p) : round_rn(sb, mb - ma, ebase, p);
}

constexpr F40 f40_sub(std::uint64_t x, std::uint64_t y, unsigned p) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0u, Rej::operand};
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

// ---- Rn = Rx * Ry (SSFR): DOMAIN_V2 steps 1-2 (M, T, F); v0.16 S1 (DOMAIN_V16 §1):
// (b) and (c) are in the domain, R rounds to nearest at bit 32 with ties to even.
struct Ssfr { bool ok; std::uint32_t r; };
constexpr Ssfr ssfr(std::uint32_t xb, std::uint32_t yb) {
  if (xb == 0x80000000u && yb == 0x80000000u) return {false, 0u};          // (a): still excluded
  const std::int64_t p = std::int64_t{static_cast<std::int32_t>(xb)} *
                         std::int64_t{static_cast<std::int32_t>(yb)};
  const std::uint64_t m = static_cast<std::uint64_t>(p) << 1;
  const std::uint32_t f = static_cast<std::uint32_t>(m & 0xffffffffu);
  const std::uint32_t t = static_cast<std::uint32_t>(m >> 32);
  const bool up = f > 0x80000000u || (f == 0x80000000u && (t & 1u) != 0u);
  return {true, t + (up ? 1u : 0u)};
}
static_assert(ssfr(0x7fffffffu, 0x7fffffffu).r == 0x7ffffffeu);
// T3 round 6 (DOMAIN_V16 §1, OBS): ties +-2.5 -> +-2, +-3.5 -> +-4, +-0.5 -> 0; (c) 0 / +1 / -1 LSB.
static_assert(ssfr(0x40000000u, 5u).r == 2u && ssfr(0x40000000u, 7u).r == 4u);
static_assert(ssfr(0x40000000u, 0xfffffffbu).r == 0xfffffffeu && ssfr(0x40000000u, 0xfffffff9u).r == 0xfffffffcu);
static_assert(ssfr(0x40000000u, 1u).r == 0u && ssfr(0x40000000u, 0xffffffffu).r == 0u);
static_assert(ssfr(0xd0000000u, 1u).r == 0u && ssfr(0xd0000000u, 2u).r == 0xffffffffu);
static_assert(ssfr(0xd0000000u, 0xfffffffeu).r == 1u && ssfr(0x00010000u, 0x7fffu).r == 1u);
static_assert(!ssfr(0x80000000u, 0x80000000u).ok && ssfr(0x80000000u, 0x80000001u).r == 0x7fffffffu);

// ---- v0.8 conversions (DOMAIN_V8 §4, DOMAIN_V11 §3.2/§3.3) ---------------------
// Scale bound: -128 <= s <= 127 (lab bound).
constexpr bool scale_ok(std::int32_t s) { return s >= -128 && s <= 127; }

// FIX / TRUNC of v = F40 * 2^s, w in N0_40. For w != 0, v = S * 2^(e - 158),
// e = E + s, S the 32-bit significand, |v| in [2^(e-127), 2^(e-126)).
// - Lower bound (DOMAIN_V8 §4, stands): 2^-126 <= |v|, i.e. e >= 1.
// - v0.12 upper bound (L4, OBS T3-X1): the rounded integer R may have
//   |R| <= 2^31; |R| > 2^31 stays unsupported_number. e >= 159 means
//   |v| >= 2^32; e = 158 means v = S (an integer), so |R| = 2^31 iff S = 2^31;
//   e = 157 reaches |R| = 2^31 only for FIX of S = 2^32 - 1 (2^31 - 1/2, a tie
//   to the even 2^31: O11-1). R = +2^31 -> 0xFFFFFFFF, R = -2^31 -> 0x80000000.
// - TRUNC of -1 < v < 0 is in domain (L5, OBS T3 r2): R = 0.
// nearest = FIX with TRUNC = 0 (ties to even on the magnitude); otherwise
// toward zero. edge: +1 for R = +2^31, -1 for R = -2^31 (L4 flags), else 0.
struct I32 { bool ok; std::uint32_t bits; int edge = 0; };
constexpr I32 f40_to_i32(std::uint64_t w, std::int32_t s, bool nearest) {
  if (!in_n0(w)) return {false, 0u};
  if (w == 0u) return {true, 0u};
  const int e = static_cast<int>(bexp(w)) + s;
  if (e < 1 || e > 158) return {false, 0u};
  const unsigned sh = static_cast<unsigned>(158 - e);  // 0 .. 157
  std::uint64_t mag = 0;
  if (sh == 0u) {
    mag = sig(w);  // v = S, an integer in [2^31, 2^32)
  } else if (sh <= 33u) {
    const std::uint64_t q = sig(w) >> sh;
    const std::uint64_t rem = sig(w) & ((std::uint64_t{1} << sh) - 1u);
    const std::uint64_t half = std::uint64_t{1} << (sh - 1u);
    mag = q;
    if (nearest && (rem > half || (rem == half && (q & 1u) != 0u))) ++mag;
  }  // sh > 33: |v| < 2^32 * 2^-34 = 1/4, below half: 0 in both modes
  constexpr std::uint64_t two31 = std::uint64_t{1} << 31;
  if (mag > two31) return {false, 0u};  // |R| > 2^31: not lifted (DOMAIN_V12 §2)
  if (mag == two31) return neg40(w) ? I32{true, 0x80000000u, -1} : I32{true, 0xffffffffu, +1};  // L4
  const std::uint32_t m32 = static_cast<std::uint32_t>(mag);
  return {true, neg40(w) ? 0u - m32 : m32};  // TRUNC of -1 < v < 0: mag = 0 -> 0 (L5)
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
  if (e < 1 || e > 254) return {false, 0u, Rej::operand};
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
// L5: TRUNC of -1 < v < 0 -> 0 (v0.11: excluded); FIX of -0.99.. -> -1.
static_assert(fxok(0xbf7fffffu, 0, 0, false) && fx(0xbf7fffffu, 0, 0, false) == 0u && fx(0xbf7fffffu, 0, 0, true) == 0xffffffffu);
static_assert(fx(0x4effffffu, 0, 0, true) == 0x7fffff80u);
// L4: +-2^31 (v0.11: excluded) -> 0xFFFFFFFF / 0x80000000; the next F40 value up is rejected.
static_assert(fx(0x4f000000u, 0, 0, true) == 0xffffffffu && fx(0xcf000000u, 0, 0, true) == 0x80000000u);
static_assert(fx(0x4f000000u, 0, 0, false) == 0xffffffffu && fx(0xcf000000u, 0, 0, false) == 0x80000000u);
static_assert(f40_to_i32(w40(0x4f000000u, 0), 0, true).edge == 1 && f40_to_i32(w40(0xcf000000u, 0), 0, false).edge == -1);
static_assert(!fxok(0x4f000000u, 0x01, 0, true) && !fxok(0x4f000001u, 0, 0, false) && !fxok(0xcf000001u, 0, 0, true));
static_assert(!fxok(0x4f800000u, 0, 0, true));  // 2^32
static_assert(fx(0x3f800000u, 0, 30, true) == 0x40000000u && fx(0x3f800000u, 0, 31, true) == 0xffffffffu);
static_assert(!fxok(0x3f800000u, 0, 32, true) && !fxok(0x3fc00000u, 0, 31, true));
// 40-bit operands (DOMAIN_V11 §3.2): 2.5 + 2^-29 (x = 0x02 at E = 128, ulp_32 = 2^-30) -> FIX 3, TRUNC 2.
static_assert(fx(0x40200000u, 0x02, 0, true) == 3u && fx(0x40200000u, 0x02, 0, false) == 2u);
static_assert(fx(0x4effffffu, 0xfe, 0, true) == 0x7fffffffu);   // 2^31 - 1 exactly
// O11-1 under L4: 2^31 - 1/2 rounds (tie, even) to 2^31.
static_assert(fx(0x4effffffu, 0xff, 0, true) == 0xffffffffu && fx(0xceffffffu, 0xff, 0, true) == 0x80000000u);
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
    case Op::modify: case Op::do_until:              // v0.13
    case Op::mode1_load_abs: case Op::bit_set_mode1: case Op::bit_clr_mode1:  // v0.17
      return true;
    default:
      break;
  }
  return is_v8_alu(op) || is_v9_move(op) || is_shifter(op);
}
bool is_do(Op op) { return op == Op::do_lce || op == Op::do_lce_r || op == Op::do_until; }
// Non-compute, non-branch ops that take a condition (DOMAIN_V13 B3, B4: for
// do_until cond is the termination condition, not an execution condition).
bool takes_cond(Op op) { return op == Op::dm_load_post || op == Op::dm_store_post || op == Op::do_until; }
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
    case Cond::le: case Cond::gt: case Cond::sz: case Cond::not_sz:
      return true;
  }
  return false;
}
// v0.16 C1: the shifter-zero conditions (DOMAIN_V16 §2).
bool reads_sz(Cond c) { return c == Cond::sz || c == Cond::not_sz; }
// A DO UNTIL termination condition: eq..gt only (DOMAIN_V13 B4; DOMAIN_V16 §2 keeps sz / not_sz out).
bool known_term(Cond c) { return c != Cond::always && known_cond(c) && !reads_sz(c); }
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

// v0.17 (DOMAIN_V17 §1): the three MODE1 writes.
bool is_mode1_write(Op op) {
  return op == Op::mode1_load_abs || op == Op::bit_set_mode1 || op == Op::bit_clr_mode1;
}
// DOMAIN_V17 §3 safe forms, by op (the condition of a conditional form does not matter):
// nop; load_imm; the integer ALU forms add_i32 and sub_i32 .. clip_i32 (contract order);
// the shifter forms; dm_load* / dm_store* (Types 1/3/4/14 data moves); the DAG forms; modify.
// Everything else (float computes incl. abs/neg/min/max_f32, conversions, multifunction,
// mul_ssfr, the MODE1 stores and writes, branches, DO) is not settling-safe.
bool settling_safe(Op op) {
  switch (op) {
    case Op::nop: case Op::load_imm: case Op::add_i32:
    case Op::sub_i32: case Op::add_ci_i32: case Op::sub_ci_i32: case Op::pass_i32: case Op::comp_i32:
    case Op::and_i32: case Op::or_i32: case Op::xor_i32: case Op::not_i32: case Op::min_i32:
    case Op::max_i32: case Op::clip_i32:
    case Op::dm_load: case Op::dm_store: case Op::dm_load_abs: case Op::dm_store_abs:
    case Op::dm_load_post: case Op::dm_store_post: case Op::dm_load_pre: case Op::dm_store_pre:
    case Op::dm_load_post6: case Op::dm_store_post6: case Op::dm_load_pre6: case Op::dm_store_pre6:
    case Op::dag_load_imm: case Op::dag_load_abs: case Op::dag_store_abs: case Op::modify:
      return true;
    default:
      break;
  }
  return is_shifter(op);
}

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
    case Op::mode1_load_abs: case Op::bit_set_mode1: case Op::bit_clr_mode1: return true;  // v0.17: no register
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
    case Op::modify: return ins.ireg < n_i && ins.mreg < n_i;  // DOMAIN_V13 B2 (as Type 3 step 2)
    case Op::do_until: return true;                            // no register field (rx must be 0, step 1)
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
// The v0.11 rule on a fully known status (DOMAIN_V3 "Conditions", D-020).
CondResult evaluate_known(Cond c, const Status& s) {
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
// DOMAIN_V12 §1 "Reads, conditions": evaluate for every assignment of the
// unknown flags among az, an, af, av; one common supported outcome, or
// unknown (-> unsupported_state). TRUE reads no flag.
CondResult evaluate(Cond c, const Status& s, const Status& u) {
  if (c == Cond::always) return CondResult::taken;
  if (reads_sz(c)) {  // v0.16 C1: reads only sz; an unknown sz is indeterminate (DOMAIN_V16 §2)
    if (u.sz) return CondResult::unknown;
    return (s.sz == (c == Cond::sz)) ? CondResult::taken : CondResult::skipped;
  }
  bool Status::* const read[4] = {&Status::az, &Status::an, &Status::af, &Status::av};
  bool Status::* free[4] = {};
  unsigned k = 0;
  for (bool Status::* f : read)
    if (u.*f) free[k++] = f;
  CondResult out = CondResult::unknown;
  for (unsigned a = 0; a < (1u << k); ++a) {
    Status t = s;
    for (unsigned j = 0; j < k; ++j) t.*free[j] = ((a >> j) & 1u) != 0u;
    const CondResult r = evaluate_known(c, t);
    if (r == CondResult::unknown) return CondResult::unknown;
    if (a == 0u) out = r;
    else if (r != out) return CondResult::unknown;
  }
  return out;
}

// The flag state seen by an op (DOMAIN_V12 §1): v = Machine::status,
// u = Machine::unknown, canonical (v.f false wherever u.f). Every write goes
// through these members.
struct Flags {
  Status v, u;
  void set(bool Status::* f, bool b) { v.*f = b; u.*f = false; }  // known write
  void unk(bool Status::* f) { v.*f = false; u.*f = true; }       // unknown write
  // Sticky OR with a known contribution: 1 sets a known 1; 0 changes nothing.
  void sticky(bool Status::* f, bool b) { if (b) set(f, true); }
  // Sticky OR with an unknown contribution: a known 1 stays; otherwise unknown.
  void sticky_unk(bool Status::* f) { if (!(v.*f)) unk(f); }
};

void set_alu_float(Flags& s, bool az, bool an) {
  s.set(&Status::az, az); s.set(&Status::an, an);
  s.set(&Status::av, false); s.set(&Status::ac, false); s.set(&Status::as, false); s.set(&Status::ai, false);
  s.set(&Status::af, true);
}
void set_mul_float(Flags& s, bool mn) {
  s.set(&Status::mn, mn);
  s.set(&Status::mv, false); s.set(&Status::mu, false); s.set(&Status::mi, false);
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

// Postmodified index (DOMAIN_V9 §3, DOMAIN_V12 L9/L10); ok = false means
// unsupported_state. i, mod, l, b as in §3; t3 = Type 3 (M register),
// otherwise Type 4 (M = sext6(imm)).
// - Type 3: |M| < L, or M = L (L9, OBS HV-circ); M = -L stays excluded.
// - Type 4 with L != 0: circular (L10, OBS HV-imm6wrap) with the Type 3
//   requirements and |M| < L (DOMAIN_V12 §2 table; M = L is not lifted here).
struct NewIndex { bool ok; std::uint32_t v; };
constexpr NewIndex post_index(std::uint32_t i, std::int64_t mod, std::uint32_t l, std::uint32_t b,
                              bool t3) {
  if (l == 0u) return {true, static_cast<std::uint32_t>((std::int64_t{i} + mod) & (two32 - 1))};
  const std::int64_t L = l, B = b, I = i;
  if (L > 0x7fffffffLL) return {false, 0u};                          // UM p. 4-11
  if (B + L > two32) return {false, 0u};
  if (I < B || I >= B + L) return {false, 0u};
  const std::int64_t am = mod < 0 ? -mod : mod;
  if (am > L || (am == L && !(t3 && mod > 0))) return {false, 0u};   // UM p. 4-11; L9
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
// L9: M = L leaves I unchanged; M = -L and |M| > L stay excluded.
static_assert(post_index(0x1000u, 4, 4u, 0x1000u, true).v == 0x1000u);
static_assert(post_index(0x1003u, 4, 4u, 0x1000u, true).v == 0x1003u);
static_assert(!post_index(0x1000u, -4, 4u, 0x1000u, true).ok && !post_index(0x1000u, 5, 4u, 0x1000u, true).ok);
static_assert(!post_index(0xffffffffu, 0, 2u, 0xffffffffu, true).ok);
// L10: Type 4 circular (+1, -1, +3 with L = 4); |M| = L stays excluded.
static_assert(post_index(0x1003u, 1, 4u, 0x1000u, false).v == 0x1000u);
static_assert(post_index(0x1000u, -1, 4u, 0x1000u, false).v == 0x1003u);
static_assert(post_index(0x1001u, 3, 4u, 0x1000u, false).v == 0x1000u);
static_assert(!post_index(0x1000u, 4, 4u, 0x1000u, false).ok && !post_index(0x1000u, -4, 4u, 0x1000u, false).ok);
static_assert(!post_index(0x0fffu, 1, 4u, 0x1000u, false).ok);  // I outside [B, B + L)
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

// MODIFY (Ia, Mb) (DOMAIN_V13 B2): the Type 3 postmodify of I[a] by M[b] with
// L[a], B[a] (DOMAIN_V9 §3 with L9), no access, no flags. I7 and the §3
// domain are unsupported_state, in the dag_move order.
Error modify(Machine& m, const Instruction& ins) {
  const unsigned a = ins.ireg;
  if (a == 7u) return Error::unsupported_state;  // HV-cb7
  const NewIndex ni = post_index(m.i[a], s32m(m.m[ins.mreg]), m.l[a], m.b[a], true);
  if (!ni.ok) return Error::unsupported_state;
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
// v0.12 under RND32 = 0 (DOMAIN_V12 L6-L8): an exact zero sum or difference
// is +0 (az = 1 for that part; the two parts' flags are ORed as in DOMAIN_V4);
// a -0 product is written as -0 with mn = 1 (v0.13 F9); a product rejected
// only for overflow (rule 4) is discarded when rn = ra (or rn = rs for
// mf_mul_addsub). v0.13 F10: a positive discarded product gives mn = 0, mv = 1,
// mu = mi = 0, mvs unknown unless already 1, mus / mis unchanged; v0.14 G3
// (amended): either sign, mn = the sign, mv = 1, mu = mi = 0, mvs = 1, mus /
// mis unchanged. v0.15 H1: a product rejected only for overflow and written
// (rn is neither ra nor, for mf_mul_addsub, rs) is +-Inf with the G3 flags.
Error multifunction(Regs& r, Flags& st, const Instruction& ins) {
  const bool has_mul = ins.op != Op::addsub_f32;
  const bool dual = ins.op == Op::addsub_f32 || ins.op == Op::mf_mul_addsub;
  const unsigned pr = r.p();
  const bool lift = !r.rnd32;
  const std::uint64_t xm = has_mul ? r.f(ins.rx) : 0u, ym = has_mul ? r.f(ins.ry) : 0u;
  const std::uint64_t xa = r.f(ins.rxa), ya = r.f(ins.rya);
  F40 p = has_mul ? f40_mul(xm, ym, pr) : F40{true, 0u};
  F40 a = ins.op == Op::mf_mul_sub ? f40_sub(xa, ya, pr) : f40_add(xa, ya, pr);
  F40 s = dual ? f40_sub(xa, ya, pr) : F40{true, 0u};
  if (lift && !a.ok && a.why == Rej::zero) a = {true, 0u};  // L6
  if (lift && !s.ok && s.why == Rej::zero) s = {true, 0u};  // L6
  bool negzero = false, discarded = false, written_ovf = false;
  const bool p_neg = neg40(xm) != neg40(ym);  // sign of the product (operands in N0_40 when it overflows)
  if (lift && !p.ok && p.why == Rej::negzero) {  // L7 (also when discarded)
    p = {true, sign40};
    negzero = true;
  } else if (lift && !p.ok && p.why == Rej::overflow &&
             (ins.rn == ins.ra || (ins.op == Op::mf_mul_addsub && ins.rn == ins.rs))) {  // L8
    p = {true, 0u};
    discarded = true;
  } else if (lift && !p.ok && p.why == Rej::overflow) {  // v0.15 H1: written (rn is no ALU destination)
    p = {true, inf40(p_neg)};
    written_ovf = true;
  }
  if (!p.ok || !a.ok || !s.ok) return Error::unsupported_number;
  if (has_mul) {
    if (!discarded) r.set_f(ins.rn, p.w);  // overwritten below if rn == ra or rn == rs (all 40 bits)
    if (discarded || written_ovf) {  // G3 and H1 (OBS t4_mvw, t5_mvw): the same multiplier flags  // F10 (OBS t3_mffl prec_ovf) and v0.14 G3 (OBS t4_mvneg): mn = sign of the product
      set_mul_float(st, p_neg);
      st.set(&Status::mv, true);
      st.set(&Status::mvs, true);  // G3 amended (OBS t4_mvd, run 19:25); mus, mis unchanged; mos unchanged
    } else if (negzero) {
      set_mul_float(st, true);  // F9: mn = 1 (OBS t3_fixfl / t3_mffl)
    } else {
      set_mul_float(st, neg40(p.w));
    }
  }
  r.set_f(ins.ra, a.w);
  bool az = a.w == 0u, an = neg40(a.w);
  if (dual) {
    r.set_f(ins.rs, s.w);
    az = az || s.w == 0u;  // dual add/subtract: ALU flags ORed (UM p. 2-50, DOMAIN_V4)
    an = an || neg40(s.w);
  }
  set_alu_float(st, az, an);
  return Error::ok;
}

// Fixed-point result flags (DOMAIN_V8 §2): az, an from r; av, ac given;
// as = ai = af = 0; AOS sticky on overflow (UM p. 2-18).
void set_alu_fixed(Flags& s, std::uint32_t v, bool av, bool ac) {
  s.set(&Status::az, v == 0u); s.set(&Status::an, (v & sign_bit) != 0u);
  s.set(&Status::av, av); s.set(&Status::ac, ac);
  s.set(&Status::as, false); s.set(&Status::ai, false); s.set(&Status::af, false);
  s.sticky(&Status::aos, av);
}

constexpr std::int64_t s32(std::uint32_t v) { return static_cast<std::int64_t>(static_cast<std::int32_t>(v)); }

// The D-027 ops. Registers validated by the caller; nothing is written on error.
Error compute_v8(Regs& r, Flags& st, const Instruction& ins) {
  const std::uint32_t x = r.r[ins.rx];                              // fixed-point: r only
  const std::uint32_t y = is_v8_unary(ins.op) ? 0u : r.r[ins.ry];
  const std::uint64_t fx = r.f(ins.rx);                             // float: F40
  const std::uint64_t fy = is_v8_unary(ins.op) ? 0u : r.f(ins.ry);
  switch (ins.op) {
    case Op::sub_i32: case Op::add_ci_i32: case Op::sub_ci_i32: {
      // Rx + Ry + cin or Rx + NOT Ry + cin (TR pp. B-7..B-9), cin = 1 or AC.
      const std::uint32_t b = ins.op == Op::add_ci_i32 ? y : ~y;
      // The carry ops read AC; the result depends on it, so an unknown AC
      // (possible only from runner input, DOMAIN_V12 §4) is unsupported_state
      // (NOTES_V12.md A12-2, conservative).
      if (ins.op != Op::sub_i32 && st.u.ac) return Error::unsupported_state;
      const std::uint32_t cin = ins.op == Op::sub_i32 ? 1u : (st.v.ac ? 1u : 0u);
      const std::uint64_t t = std::uint64_t{x} + std::uint64_t{b} + std::uint64_t{cin};
      const std::int64_t sv = s32(x) + s32(b) + static_cast<std::int64_t>(cin);
      const std::uint32_t v = static_cast<std::uint32_t>(t & 0xffffffffu);
      r.set_i(ins.rn, v);
      set_alu_fixed(st, v, sv < INT32_MIN || sv > INT32_MAX, (t >> 32) != 0u);
      return Error::ok;
    }
    case Op::comp_i32:
      st.set(&Status::az, x == y); st.set(&Status::an, s32(x) < s32(y));
      st.set(&Status::av, false); st.set(&Status::ac, false); st.set(&Status::as, false);
      st.set(&Status::ai, false); st.set(&Status::af, false);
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
      st.set(&Status::as, neg40(fx));  // TR p. B-33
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
      if (c.edge > 0) {  // F8, R = +2^31 (OBS t3_fixfl edge_p / over_p): an = 0, av = ai = 1
        st.set(&Status::an, false);
        st.set(&Status::av, true);
        st.set(&Status::ai, true);
        st.sticky_unk(&Status::avs);  // STKY was saturated in the record: unknown unless already 1
        st.sticky_unk(&Status::ais);
      }  // F8, R = -2^31: an = 1, av = ai = 0 (set above); avs, ais unchanged (HYP, TR p. B-40)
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

// The register-form field ops outside the V10 §3 domain (DOMAIN_V12 L3, OBS
// T3-F1): bit6 = y[5:0], len6 = y[11:6], y[31:12] ignored, w = min(len6, 32).
// w = 0 or bit6 >= 32 -> 0. Otherwise f = x[w-1:0]; fdep = f << bit6 mod 2^32;
// fdep_se = sext_w(f) << bit6 mod 2^32; k = min(w, 32 - bit6),
// fext = (x >> bit6) & (2^k - 1); fext_se = fext sign-extended from bit w - 1
// when k = w and w < 32, else fext. OR forms are applied by the caller.
constexpr std::uint32_t field_l3(Op op, std::uint32_t x, std::uint32_t y) {
  const unsigned bit = y & 0x3fu, len6 = (y >> 6) & 0x3fu;
  const unsigned w = len6 < 32u ? len6 : 32u;
  if (w == 0u || bit >= 32u) return 0u;
  const bool se = op == Op::fdep_se_r || op == Op::or_fdep_se_r || op == Op::fext_se_r;
  if (op == Op::fext_r || op == Op::fext_se_r) {
    const unsigned k = w < 32u - bit ? w : 32u - bit;
    std::uint32_t v = (x >> bit) & low_mask(k);
    if (se && k == w && w < 32u && ((v >> (w - 1u)) & 1u) != 0u) v |= 0xffffffffu << w;
    return v;
  }
  std::uint32_t f = x & low_mask(w);
  if (se && w < 32u && ((f >> (w - 1u)) & 1u) != 0u) f |= 0xffffffffu << w;  // sext_w
  return f << bit;  // mod 2^32 (bit <= 31)
}
// Inside the V10 domain L3 equals V10 (TR pp. B-77..B-85 vectors).
static_assert(field_l3(Op::fdep_r, 0xffu, (8u << 6) | 16u) == 0x00ff0000u);
static_assert(field_l3(Op::fext_r, 0x87880000u, (8u << 6) | 23u) == 0x0fu);
static_assert(field_l3(Op::fdep_se_r, 0x2u, (2u << 6) | 4u) == 0xffffffe0u);
static_assert(field_l3(Op::fext_se_r, 0x80000000u, (1u << 6) | 31u) == 0xffffffffu);
// Clipping (bit6 + len6 > 32): fext keeps k = 32 - bit6 bits, no sign extension.
static_assert(field_l3(Op::fext_se_r, 0x80000000u, (2u << 6) | 31u) == 1u);
static_assert(field_l3(Op::fext_r, 0xf0000000u, (8u << 6) | 28u) == 0xfu);
static_assert(field_l3(Op::fdep_r, 0xffu, (8u << 6) | 28u) == 0xf0000000u);
static_assert(field_l3(Op::fdep_se_r, 0x80u, (8u << 6) | 28u) == 0x0u);       // 0xffffff80 << 28
static_assert(field_l3(Op::fdep_se_r, 0x88u, (8u << 6) | 28u) == 0x80000000u);
// len6 >= 32: w = 32; len6 = 0 or bit6 >= 32: 0.
static_assert(field_l3(Op::fext_se_r, 0xdeadbeefu, (40u << 6) | 0u) == 0xdeadbeefu);
static_assert(field_l3(Op::fext_r, 0xdeadbeefu, (63u << 6) | 4u) == 0x0deadbeeu);
static_assert(field_l3(Op::fdep_r, 0xdeadbeefu, (0u << 6) | 4u) == 0u);
static_assert(field_l3(Op::fext_r, 0xdeadbeefu, (8u << 6) | 32u) == 0u);
static_assert(field_l3(Op::fdep_r, 0xdeadbeefu, 0xfffff000u | (8u << 6) | 4u) == 0xef0u);  // y[31:12] ignored

// The operand of a shifter op: s32(Ry) for *_r, s8(DATA) for the data8 *_i
// ops; for the field ops, the 12-bit {len6, bit6} value (Ry, or imm).
// Writes only Rn (not for btst) and sv / sz / ss; nothing on error.
// v0.12: the *_r forms take every Ry (DOMAIN_V12 L1-L3, v0.13 F5 for btst_r);
// the *_i forms keep the V10 §3 domain and their v0.12 flags except sv (F2i, now G2)
// (v0.14 G2: ashift_i / or_ashift_i sv as F1). v0.13 sv rules F1, F3-F7 for
// the *_r forms; v0.14 G1: or_ashift_r sv as F1.
Error shifter(Regs& r, Flags& st, const Instruction& ins) {
  const Op op = shift_base(ins.op);
  const bool imm_form = is_shift_i(ins.op);
  const std::uint32_t x = r.r[ins.rx];
  const std::uint32_t y = imm_form ? 0u : r.r[ins.ry];
  std::uint32_t v = 0;
  bool sv = false, sz = false, sv_unknown = false;
  bool sz_known = false;  // v0.16 F1
  bool write = true;
  if (is_field_op(op)) {
    const std::uint32_t f = imm_form ? ins.imm : y;
    const unsigned bit = f & 0x3fu, len = (f >> 6) & 0x3fu;
    const bool v10 = (f >> 12) == 0u && len >= 1u && bit + len <= 32u;  // HV-fd (V10 §3)
    if (!v10 && imm_form) return Error::unsupported_number;  // *_i: not lifted
    if (v10) {
      const bool se = op == Op::fdep_se_r || op == Op::or_fdep_se_r || op == Op::fext_se_r;
      v = op == Op::fext_r || op == Op::fext_se_r ? fext(x, bit, len, se) : fdep(x, bit, len, se);
    } else {
      v = field_l3(op, x, y);  // L3
      if (op == Op::or_fdep_se_r) sv_unknown = true;  // F7: unchanged (not observed)
      else if (len >= 1u) sv = bit + len > 32u;       // F6 (OBS t3_fdfl)
      else if (bit > 32u) sv_unknown = true;          // F6: len6 = 0, bit6 > 32 not observed
      // else len6 = 0, bit6 <= 32: sv = 0 (F6)
    }
    if (op == Op::or_fdep_r || op == Op::or_fdep_se_r) v |= r.r[ins.rn];  // TR pp. B-76, B-80
    sz = v == 0u;  // sv = 0 inside the V10 domain: bit + len <= 32 (TR pp. B-75..B-85)
  } else {
    const std::int32_t n = imm_form ? static_cast<std::int32_t>(static_cast<std::int8_t>(ins.imm & 0xffu))
                                    : static_cast<std::int32_t>(y);
    switch (op) {
      case Op::lshift_r: case Op::or_lshift_r: case Op::ashift_r: case Op::or_ashift_r: case Op::rot_r: {
        const bool v10 = n >= -31 && n <= 31;
        if (!v10 && imm_form) return Error::unsupported_number;  // HV-shcount / shfill / rot (*_i)
        if (op == Op::rot_r) {
          v = rot(x, n);  // n mod 32 (L1); sv = 0 (TR p. B-69)
        } else {
          const bool logical = op == Op::lshift_r || op == Op::or_lshift_r;
          if (v10) {
            v = logical ? lshift(x, n) : ashift(x, n);
          } else {       // L1: |n| >= 32
            v = (logical || n > 0) ? 0u : ((x & sign_bit) != 0u ? 0xffffffffu : 0u);
          }
          if (n <= 0) {
            sv = false;  // F1, F3; G1 (or_ashift_r, every n <= 0, also n <= -32); G2 (*_i)
          } else if (logical) {
            sv = true;   // F3 (OBS t3_shfl), every n > 0; lshift_i / or_lshift_i: V10 (= F3)
          } else {
            // F1 (MM-002, OBS t3_shfl) for ashift_r; v0.14 G1 (or_ashift_r, OBS t4_shz) and
            // G2 (ashift_i / or_ashift_i, OBS t4_ashi): sv iff the shift overflows, i.e.
            // ashift(x, n) shifted back arithmetically differs from x; for n >= 32 iff x != 0
            // (*_i: |n| <= 31 here). x is Rx; the OR'ed Rn does not enter.
            sv = n >= 32 ? x != 0u : ashift(ashift(x, n), -n) != x;
          }
          if (op == Op::or_lshift_r || op == Op::or_ashift_r) v |= r.r[ins.rn];  // TR pp. B-66, B-68
        }
        sz = v == 0u;  // OR forms: the final Rn (HYP, HV-orsz)
        break;
      }
      case Op::bclr_r: case Op::bset_r: case Op::btgl_r: case Op::btst_r: {
        const bool v10 = n >= 0 && n <= 127;
        // every *_i bit op (btst_i included) keeps the V10 domain (DOMAIN_V12 §2, DOMAIN_V13 §1)
        if (!v10 && imm_form) return Error::unsupported_number;
        const std::uint32_t b = n >= 0 && n <= 31 ? std::uint32_t{1} << static_cast<unsigned>(n) : 0u;
        // p > 31: no bit (TR pp. B-70..B-73); L2: p < 0 or p > 127 likewise (OBS T3-B1)
        sv = n < 0 || n > 31;  // F4 (OBS t3_btfl); for *_i (0 <= p <= 127) the V10 rule p > 31
        if (op == Op::btst_r) {
          write = false;
          sz_known = true;  // F1: btst (btst_i only reaches here with 0 <= p <= 127; btst_r F5, R16-1)
          sz = (x & b) == 0u;  // also for p > 31 (TR p. B-73); F5: p < 0 or p > 127 gives sz = 1, sv = 1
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
  if (sv_unknown) st.unk(&Status::sv);
  else st.set(&Status::sv, sv);
  // v0.16 F1 (DOMAIN_V16 §3): sz is known only after btst (OBS round 6; btst_r
  // outside 0..127: F5, OBS rounds 3 and 6, ruling R16-1); every other shifter
  // op leaves it unknown.
  if (sz_known) st.set(&Status::sz, sz);
  else st.unk(&Status::sz);
  st.set(&Status::ss, false);  // only EXP sets SS (UM p. 2-46)
  return Error::ok;
}

// A compute op (is_compute) on registers and status only. Validated registers;
// writes nothing on error. Shared by the standalone ops and by Type 9/11 cop.
Error compute(Regs& r, Flags& st, const Instruction& ins) {
  switch (ins.op) {
    case Op::mul_f32: {
      const F40 p = f40_mul(r.f(ins.rx), r.f(ins.ry), r.p());
      if (!p.ok && !r.rnd32 && p.why == Rej::negzero) {  // L7: -0; F9: mn = 1
        r.set_f(ins.rn, sign40);
        set_mul_float(st, true);
        return Error::ok;
      }
      if (!p.ok && !r.rnd32 && p.why == Rej::overflow) {  // v0.15 H1 (OBS t5_mvx): +-Inf
        const bool neg = neg40(r.f(ins.rx)) != neg40(r.f(ins.ry));
        r.set_f(ins.rn, inf40(neg));
        set_mul_float(st, neg);
        st.set(&Status::mv, true);
        st.set(&Status::mvs, true);  // mos, mus, mis unchanged
        return Error::ok;
      }
      if (!p.ok) return Error::unsupported_number;
      r.set_f(ins.rn, p.w);
      set_mul_float(st, neg40(p.w));
      return Error::ok;
    }
    case Op::mul_ssfr: {
      const Ssfr p = ssfr(r.r[ins.rx], r.r[ins.ry]);
      if (!p.ok) return Error::unsupported_number;
      r.set_i(ins.rn, p.r);
      set_mul_float(st, (p.r & sign_bit) != 0u);
      return Error::ok;
    }
    case Op::add_f32:
    case Op::sub_f32: {
      const std::uint64_t x = r.f(ins.rx), y = r.f(ins.ry);
      F40 p = ins.op == Op::add_f32 ? f40_add(x, y, r.p()) : f40_sub(x, y, r.p());
      if (!p.ok && !r.rnd32 && p.why == Rej::zero) p = {true, 0u};  // L6: +0
      if (!p.ok) return Error::unsupported_number;
      r.set_f(ins.rn, p.w);
      set_alu_float(st, p.w == 0u, neg40(p.w));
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
      set_alu_fixed(st, v, ovf, carry);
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
  const bool until = ins.op == Op::do_until;
  const std::uint32_t n = until ? 0u : ins.op == Op::do_lce ? ins.count : m.r[ins.rx];
  if (!until && (n < 1u || n > count_max)) return Error::unsupported_state;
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
  // DOMAIN_V13 §3: a counter loop {e, n, always, false}; DO UNTIL {e, 0, cond, false}.
  m.loop_stack.push_back({static_cast<std::uint32_t>(e), n, until ? ins.cond : Cond::always, false});
  return Error::ok;
}

// The branch ops. Order (DOMAIN_V6 §3): bad_sequence and the static checks were
// done by the caller; here: condition on the old status, compute if it runs,
// then (taken) target / return range and the stack, then one atomic commit.
Error branch(Machine& m, const Instruction& ins, bool& pc_set) {
  const CondResult c = evaluate(ins.cond, m.status, m.unknown);
  if (c == CondResult::unknown) return Error::unsupported_state;
  const bool taken = c == CondResult::taken;
  const bool runs = ins.cop != Op::nop && (ins.else_compute ? !taken : taken);

  Regs r{m.r, m.x, (m.mode1 & mode1_rnd32) != 0u};
  Flags st{m.status, m.unknown};
  if (runs) {
    const Error e = compute(r, st, compute_of(ins));
    if (e != Error::ok) return e;
  }
  if (!taken) {  // ELSE compute (or nothing): commit the compute only
    m.r = r.r;
    m.x = r.x;
    m.status = st.v;
    m.unknown = st.u;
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
  m.status = st.v;
  m.unknown = st.u;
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

// DOMAIN_V17 §1: m.pc is the last instruction of an active DO loop (any loop on the stack;
// step() runs only the innermost one's end, the others cannot be at pc in a v0.17 run).
bool at_loop_end(const Machine& m) {
  for (const Loop& l : m.loop_stack)
    if (l.end == m.pc) return true;
  return false;
}

// DOMAIN_V17 §2: the three MODE1 writes, after every earlier check (NOTES_V17.md R17-1).
Error mode1_write(Machine& m, const Instruction& ins) {
  if (ins.op == Op::mode1_load_abs) {
    const Error e = access_ok(m, true, ins.imm);  // the dm_load access rule (position 7)
    if (e != Error::ok) return e;
    const std::uint32_t w = m.dm.find(ins.imm)->second;
    if (((w ^ m.mode1) & ~mode1_rnd32) != 0u) return Error::unsupported_state;  // a bit other than RND32
    m.mode1 = w;
    return Error::ok;
  }
  if (ins.imm != mode1_rnd32) return Error::unsupported_state;  // mask must be RND32 exactly
  m.mode1 = ins.op == Op::bit_set_mode1 ? (m.mode1 | mode1_rnd32) : (m.mode1 & ~mode1_rnd32);
  return Error::ok;
}

// The execute() body without the settling flag update (exec_impl below).
Error exec_body(Machine& m, const Instruction& ins, bool& pc_set) {
  // Precedence (NOTES_V13.md: v0.13 adds no step. B1 and B3 use the existing
  // condition position 4 (a false B3 condition is ok before any DAG check);
  // modify has bad_register (ireg, mreg) at 2 and its DOMAIN_V9 §3 domain
  // (I7, then the postmodify rules) at 6; do_until has its field checks at 1
  // (cond = always, rx, count), the delay-slot bad_sequence and then
  // e < P + 3 (bad_sequence) at 3, the DOMAIN_V7 domain at 6; the termination
  // test is step()'s, after fetch / decode, before the instruction.
  // NOTES_V17.md R17-1: v0.17 adds, after 3: a MODE1 write in a delay slot or
  // at a DO loop end -> unsupported (3, with the delay-slot rules); after the
  // loop-active branch check: an instruction that is not settling-safe while
  // mode1_settling -> unsupported_state (3b, before the condition); the
  // write's own domain (§2) after its access (the load) or in place of the
  // number domain (BIT SET / CLR).
  // NOTES_V12.md: v0.12 adds step 0b, a non-canonical flag state
  // (status.f with unknown.f) -> unsupported_state right after step 0; the
  // condition at 4 is evaluated over the unknown flags (indeterminate ->
  // unsupported_state at 4); add_ci_i32 / sub_ci_i32 with AC unknown ->
  // unsupported_state when the compute runs (position 5); the lifted domains
  // L1-L10 are checked where the old exclusions were.
  // NOTES_V11.md: v0.11 adds step 0, a required-0 MODE1 bit ->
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
  if (ins.cond != Cond::always && !is_compute(ins.op) && !is_branch(ins.op) && !takes_cond(ins.op))
    return Error::unsupported;
  if (ins.op == Op::do_until && !known_term(ins.cond)) return Error::unsupported;  // B4: TERM in eq..gt (C1)
  if (ins.delayed && !is_branch(ins.op)) return Error::unsupported;
  if (has_compute_field(ins.op)) {
    if (ins.cop != Op::nop && !is_cop_compute(ins.cop)) return Error::unsupported;
    if (ins.else_compute && (ins.cond == Cond::always || ins.cop == Op::nop)) return Error::unsupported;
    // v0.13 B1 (HV-par): jump_pc6, not delayed, may carry a cop under a condition without ELSE.
    if (!ins.else_compute && ins.cop != Op::nop && ins.cond != Cond::always &&
        !(ins.op == Op::jump_pc6 && !ins.delayed))
      return Error::unsupported;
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
    if ((ins.op == Op::do_lce || ins.op == Op::do_until) && ins.rx != 0u) return Error::unsupported;
    if ((ins.op == Op::do_lce_r || ins.op == Op::do_until) && ins.count != 0u) return Error::unsupported;
  } else if (ins.count != 0u) {
    return Error::unsupported;
  }
  if (has_compute_field(ins.op) ? !registers_ok(compute_of(ins)) : !registers_ok(ins))
    return Error::bad_register;
  if (is_branch(ins.op)) {
    if (m.pending_slots != 0u) return Error::bad_sequence;
    if (!m.loop_stack.empty()) return Error::unsupported_state;  // DOMAIN_V7 §3
    if (m.mode1_settling) return Error::unsupported_state;       // DOMAIN_V17 §3 (3b)
    return branch(m, ins, pc_set);
  }
  if (is_do(ins.op)) {
    if (m.pending_slots != 0u) return Error::bad_sequence;  // UM pp. 3-20/3-21
    // DOMAIN_V13 B4: a condition loop needs e >= P + 3 (NOTES_V13.md A13-3: also
    // for e <= P, at the bad_sequence position, before the DOMAIN_V7 domain checks).
    if (ins.op == Op::do_until && sext(ins.imm, 24) < 3) return Error::bad_sequence;
    if (m.mode1_settling) return Error::unsupported_state;  // DOMAIN_V17 §3 (3b)
    return do_loop(m, ins);
  }
  // DOMAIN_V17 §1: never in a delay slot, never the last instruction of a DO loop.
  if (is_mode1_write(ins.op) && (m.pending_slots != 0u || at_loop_end(m))) return Error::unsupported;
  if (m.mode1_settling && !settling_safe(ins.op)) return Error::unsupported_state;  // DOMAIN_V17 §3 (3b)
  const CondResult c = evaluate(ins.cond, m.status, m.unknown);
  if (c == CondResult::unknown) return Error::unsupported_state;
  if (c == CondResult::skipped) return Error::ok;

  if (is_compute(ins.op)) {
    Regs r{m.r, m.x, (m.mode1 & mode1_rnd32) != 0u};
    Flags st{m.status, m.unknown};
    const Error e = compute(r, st, ins);
    if (e != Error::ok) return e;
    m.r = r.r;
    m.x = r.x;
    m.status = st.v;
    m.unknown = st.u;
    return Error::ok;
  }
  if (is_v9_move(ins.op)) return dag_move(m, ins);  // B3: reached only with a true condition
  if (ins.op == Op::modify) return modify(m, ins);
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
    case Op::mode1_load_abs: case Op::bit_set_mode1: case Op::bit_clr_mode1:  // v0.17
      return mode1_write(m, ins);
    case Op::nop:
      return Error::ok;
    default:
      break;
  }
  return Error::unsupported;
}

// exec_body plus DOMAIN_V17 §3's flag: an instruction that executes (ok, a false
// condition included) clears mode1_settling; a MODE1 write that succeeds sets it.
// On an error nothing changes (the flag included).
Error exec_impl(Machine& m, const Instruction& ins, bool& pc_set) {
  const Error e = exec_body(m, ins, pc_set);
  if (e == Error::ok) m.mode1_settling = is_mode1_write(ins.op);
  return e;
}

// True iff ins would be a taken nondelayed branch on m (pure; used only for the
// pc + 1 bound in step, which does not apply when the next pc is the target).
// For an out-of-range target or return address, or a stack error, execute()
// then reports unsupported_state (NOTES_V6.md).
bool nondelayed_taken(const Machine& m, const Instruction& ins) {
  return is_branch(ins.op) && !ins.delayed && m.pending_slots == 0u && known_cond(ins.cond) &&
         evaluate(ins.cond, m.status, m.unknown) == CondResult::taken;
}

// DOMAIN_V11 §2: a required-0 MODE1 bit is unsupported_state before anything else.
bool mode1_ok(const Machine& m) { return (m.mode1 & mode1_required_zero) == 0u; }

// DOMAIN_V12 §1 canonical form: status.f is false wherever unknown.f is true.
// A Machine that breaks it is not a v0.12 state: unsupported_state, checked
// right after the MODE1 rule (NOTES_V12.md A12-1, conservative).
bool canonical(const Machine& m) {
  bool Status::* const all[] = {
      &Status::az,  &Status::av,  &Status::an,  &Status::ac,  &Status::as,  &Status::ai,  &Status::af,
      &Status::mn,  &Status::mv,  &Status::mu,  &Status::mi,  &Status::aus, &Status::avs, &Status::aos,
      &Status::ais, &Status::mos, &Status::mvs, &Status::mus, &Status::mis, &Status::sv,  &Status::sz,
      &Status::ss};
  for (bool Status::* f : all)
    if (m.unknown.*f && m.status.*f) return false;
  return true;
}

// v0.16 -> v0.17 instruction (DECODE SWITCH position 0).
// lab::v17::Op extends lab::v16::Op (= lab::v13::Op) in the same order (tests/contract_v17.cpp);
// Cond is the same type; every other field has the same type.
[[maybe_unused]] Decoded from16(const lab::v16::Decoded& d) {
  if (!d.instruction) return {d.error, std::nullopt};
  const lab::v16::Instruction& a = *d.instruction;
  Instruction b;
  b.op = static_cast<Op>(static_cast<int>(a.op)); b.cond = a.cond; b.rn = a.rn; b.rx = a.rx; b.ry = a.ry;
  b.ireg = a.ireg; b.imm = a.imm; b.delayed = a.delayed; b.ra = a.ra; b.rs = a.rs; b.rxa = a.rxa;
  b.rya = a.rya; b.cop = static_cast<Op>(static_cast<int>(a.cop)); b.else_compute = a.else_compute;
  b.count = a.count; b.mreg = a.mreg; b.dag = a.dag;
  return {d.error, b};
}

// ---- DECODE SWITCH -------------------------------------------------------------------
// 1 (current): step() decodes with lab::v17::decode (decoder lane, D-053; the three
//    v0.17 forms decodable). lab::v17::decode is an external symbol, as lab::v2::decode
//    was before the decoder lane merged: only users of lab::v17::step / run need it.
// 0: step() decodes with lab::v16::decode and maps to the v0.17 types (from16); the
//    v0.17 words are then whatever lab::v16::decode returns for them (not a v0.17 op).
// One line: the #define below (the machine.v17.* tests link a TEST-ONLY lab::v17::decode
// stub and pass in both positions; machine.v17.switched forces 1).
#ifndef LAB_MACHINE_V17_DECODE
#define LAB_MACHINE_V17_DECODE 1
#endif
Decoded decode_word(std::uint64_t w) {
#if LAB_MACHINE_V17_DECODE
  return lab::v17::decode(w);
#else
  return from16(lab::v16::decode(w));
#endif
}

}  // namespace

Error execute(Machine& m, const Instruction& ins) {
  if (!mode1_ok(m)) return Error::unsupported_state;
  if (!canonical(m)) return Error::unsupported_state;
  bool pc_set = false;
  return exec_impl(m, ins, pc_set);
}

// step/run: v0.2 rules, plus the D-022 taken nondelayed jump (pc = target, one
// step); every branch op is treated exactly as jump (DOMAIN_V6 §3); plus the
// DOMAIN_V7 §3 loop sequencing after the instruction at the innermost loop end;
// plus the DOMAIN_V13 B4 condition loops: at pc = e - 2 of the innermost loop
// with term != always, the termination test on the status before that
// instruction (indeterminate -> unsupported_state, nothing changed), recorded
// in `ending` only if the instruction succeeds; at e, exit if ending, else
// clear it and go back to b.
Error step(Machine& m) {
  if (!mode1_ok(m)) return Error::unsupported_state;  // DOMAIN_V11 §2, first
  if (!canonical(m)) return Error::unsupported_state;  // DOMAIN_V12 §1, second
  if (m.pc >= pc_limit) return Error::bad_address;
  const auto it = m.pm.find(m.pc);
  if (it == m.pm.end()) return Error::bad_address;
  const Decoded d = decode_word(it->second);
  if (d.error != Error::ok) return d.error;
  if (!d.instruction) return Error::unsupported;
  const bool began_pending = m.pending_slots > 0u;
  const bool to_target = began_pending && m.pending_slots == 1u;
  // Loop end (DOMAIN_V7 §3): only outside a delay slot, innermost loop only.
  const bool in_loop = !began_pending && !m.loop_stack.empty();
  const std::size_t k = in_loop ? m.loop_stack.size() - 1u : 0u;
  const Loop inner = in_loop ? m.loop_stack[k] : Loop{};
  const bool cond_loop = in_loop && inner.term != Cond::always;
  const bool at_end = in_loop && m.pc == inner.end;
  // B4 termination test (before the e - 2 instruction executes; NOTES_V13.md
  // A13-4 for its position after fetch and decode).
  const bool at_test = cond_loop && inner.end >= 2u && m.pc == inner.end - 2u;
  bool test_true = false;
  if (at_test) {
    if (!known_term(inner.term)) return Error::unsupported_state;  // not a v0.16 loop (A13-5; C1: no sz term)
    const CondResult c = evaluate(inner.term, m.status, m.unknown);
    if (c == CondResult::unknown) return Error::unsupported_state;  // DOMAIN_V12 §1
    test_true = c == CondResult::taken;
  }
  const bool loop_back = at_end && (cond_loop ? !inner.ending : inner.remaining > 1u);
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
    // rule; branches are rejected while a loop is active), so loop k is still
    // the innermost loop and pending_slots is still 0.
    if (loop_back) {
      if (cond_loop) m.loop_stack[k].ending = false;
      else --m.loop_stack[k].remaining;
      m.pc = m.pc_stack.back();
    } else {
      m.loop_stack.pop_back();
      m.pc_stack.pop_back();
      m.pc = pc + 1u;
    }
  } else {
    // At e - 2 (a DO there fails the nesting rule, a branch is rejected), loop
    // k is still the innermost loop: record the test of this pass.
    if (at_test) m.loop_stack[k].ending = test_true;
    m.pc = pc + 1u;
  }
  return Error::ok;
}

RunResult run(Machine& m, std::uint32_t stop_pc, std::uint64_t max_steps) {
  std::uint64_t steps = 0;
  for (;;) {
    if (m.pc == stop_pc && m.pending_slots == 0u) return {Error::ok, steps, m.pc};
    if (steps == max_steps) return {Error::step_limit, steps, m.pc};
    const Error e = lab::v17::step(m);  // qualified: ADL on lab::v13::Machine also finds lab::v13::step
    if (e != Error::ok) return {e, steps, m.pc};
    ++steps;
  }
}

}  // namespace lab::v17
