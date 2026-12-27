// Independent reference for DOMAIN_V3 float ops (test-only).
// Written differently from execute_v3.cpp on purpose:
//  - every value is an exact multiple-word integer N times 2^-300 (no alignment,
//    no clamping, no 64-bit significand tricks);
//  - rounding reads the guard bit and a sticky OR of all lower bits of N;
//  - classification is reported by class so tests can require coverage;
//  - v0.3.1 (D-021): ties round to even (Res::tie marks an in-domain result
//    reached from an exact halfway value) and mul by +0 with a non-negative
//    other operand is in domain (+0); Cls::zero is now only the rejected
//    zeros (x + (-x), 0 + 0, +0 * negative).
#pragma once
#include <array>
#include <cstdint>

namespace ref3 {

enum class Cls { ok, operand, zero, tiny, overflow };

struct Big {  // magnitude, little-endian 32-bit words, 640 bits
  std::array<std::uint32_t, 20> w{};
};

inline Big shl(std::uint64_t v, unsigned s) {
  Big b;
  for (unsigned bit = 0; bit < 64; ++bit)
    if ((v >> bit) & 1u) {
      const unsigned p = bit + s;
      b.w[p / 32] |= 1u << (p % 32);
    }
  return b;
}
inline int cmp(const Big& a, const Big& b) {
  for (unsigned k = 20; k-- > 0;)
    if (a.w[k] != b.w[k]) return a.w[k] < b.w[k] ? -1 : 1;
  return 0;
}
inline Big add(const Big& a, const Big& b) {
  Big r;
  std::uint32_t carry = 0;
  for (unsigned k = 0; k < 20; ++k) {
    const std::uint32_t s1 = a.w[k] + b.w[k];
    const std::uint32_t c1 = s1 < a.w[k] ? 1u : 0u;
    const std::uint32_t s2 = s1 + carry;
    const std::uint32_t c2 = s2 < s1 ? 1u : 0u;
    r.w[k] = s2;
    carry = c1 | c2;
  }
  return r;
}
inline Big sub(const Big& a, const Big& b) {  // a >= b
  Big r;
  std::uint32_t borrow = 0;
  for (unsigned k = 0; k < 20; ++k) {
    const std::uint32_t d1 = a.w[k] - b.w[k];
    const std::uint32_t b1 = a.w[k] < b.w[k] ? 1u : 0u;
    const std::uint32_t d2 = d1 - borrow;
    const std::uint32_t b2 = d1 < borrow ? 1u : 0u;
    r.w[k] = d2;
    borrow = b1 | b2;
  }
  return r;
}
inline bool bit(const Big& a, int p) { return p >= 0 && ((a.w[static_cast<unsigned>(p) / 32] >> (static_cast<unsigned>(p) % 32)) & 1u) != 0u; }
inline int top(const Big& a) {
  for (int p = 639; p >= 0; --p) if (bit(a, p)) return p;
  return -1;
}
inline bool any_below(const Big& a, int p) {
  for (int q = 0; q < p; ++q) if (bit(a, q)) return true;
  return false;
}

struct Val { bool neg; Big mag; };  // value = (neg ? -1 : 1) * mag * 2^-300

inline bool in_n0(std::uint32_t b) {
  const unsigned e = (b >> 23) & 0xffu;
  return b == 0u || (e != 0u && e != 255u);
}
// x = (1.f) * 2^(e-127) = S * 2^(e-150) = S * 2^(e+150) * 2^-300
inline Val val(std::uint32_t b) {
  if (b == 0u) return {false, Big{}};
  const unsigned e = (b >> 23) & 0xffu;
  return {(b >> 31) != 0u, shl((b & 0x7fffffu) | 0x800000u, e + 150u)};
}

struct Res { Cls cls; std::uint32_t bits; bool tie; };

inline Res round_val(const Val& v) {
  const int p = top(v.mag);
  if (p < 0) return {Cls::zero, 0, false};
  const int e = p - 300;  // value in [2^e, 2^(e+1))
  if (e < -126) return {Cls::tiny, 0, false};
  std::uint32_t q = 0;
  for (int k = 0; k < 24; ++k) q = (q << 1) | (bit(v.mag, p - k) ? 1u : 0u);
  const bool guard = bit(v.mag, p - 24), sticky = any_below(v.mag, p - 24);
  int ee = e;
  const bool tie = guard && !sticky;
  // round half to even: up if above half, or exactly half with an odd LSB
  if (guard && (sticky || (q & 1u) != 0u)) {
    ++q;
    if (q == (1u << 24)) { q >>= 1; ++ee; }
  }
  if (ee > 127) return {Cls::overflow, 0, tie};
  return {Cls::ok,
          (v.neg ? 0x80000000u : 0u) | (static_cast<std::uint32_t>(ee + 127) << 23) | (q & 0x7fffffu),
          tie};
}

inline Val sum(const Val& a, const Val& b) {
  if (a.neg == b.neg) return {a.neg, add(a.mag, b.mag)};
  const int c = cmp(a.mag, b.mag);
  if (c >= 0) return {a.neg, sub(a.mag, b.mag)};
  return {b.neg, sub(b.mag, a.mag)};
}

inline Res add(std::uint32_t x, std::uint32_t y) {
  if (!in_n0(x) || !in_n0(y)) return {Cls::operand, 0, false};
  return round_val(sum(val(x), val(y)));
}
inline Res sub(std::uint32_t x, std::uint32_t y) {
  if (!in_n0(x) || !in_n0(y)) return {Cls::operand, 0, false};
  Val vy = val(y);
  vy.neg = !vy.neg;
  return round_val(sum(val(x), vy));
}
inline Res mul(std::uint32_t x, std::uint32_t y) {
  if (!in_n0(x) || !in_n0(y)) return {Cls::operand, 0, false};
  if (x == 0u || y == 0u) {
    // +0 times +0 or a positive number is +0; a negative other operand gives -0 (rejected)
    const std::uint32_t other = x == 0u ? y : x;
    return (other >> 31) != 0u ? Res{Cls::zero, 0, false} : Res{Cls::ok, 0u, false};
  }
  const unsigned ex = (x >> 23) & 0xffu, ey = (y >> 23) & 0xffu;
  const std::uint64_t sx = (x & 0x7fffffu) | 0x800000u, sy = (y & 0x7fffffu) | 0x800000u;
  // x*y = sx*sy * 2^(ex+ey-300)
  return round_val({((x ^ y) >> 31) != 0u, shl(sx * sy, ex + ey)});
}
// Numeric comparison of N0 values through the exact representation.
inline int compare(std::uint32_t x, std::uint32_t y) {
  const Val a = val(x), b = val(y);
  const int sa = top(a.mag) < 0 ? 0 : (a.neg ? -1 : 1);
  const int sb = top(b.mag) < 0 ? 0 : (b.neg ? -1 : 1);
  if (sa != sb) return sa < sb ? -1 : 1;
  const int c = cmp(a.mag, b.mag);
  return sa < 0 ? -c : c;
}

// SSFR reference (sign-magnitude, 16-bit limbs), as machine.v2.random.
struct Ssfr { bool ok; std::uint32_t r; };
inline Ssfr ssfr(std::uint32_t x, std::uint32_t y) {
  if (x == 0x80000000u && y == 0x80000000u) return {false, 0};
  const bool nx = (x >> 31) != 0u, ny = (y >> 31) != 0u;
  const std::uint32_t ax = nx ? 0u - x : x, ay = ny ? 0u - y : y;
  const std::uint32_t a0 = ax & 0xffffu, a1 = ax >> 16, b0 = ay & 0xffffu, b1 = ay >> 16;
  const std::uint32_t p00 = a0 * b0, p01 = a0 * b1, p10 = a1 * b0, p11 = a1 * b1;
  const std::uint32_t mid = (p00 >> 16) + (p01 & 0xffffu) + (p10 & 0xffffu);
  const std::uint32_t lo = (p00 & 0xffffu) | (mid << 16);
  const std::uint32_t hi = p11 + (p01 >> 16) + (p10 >> 16) + (mid >> 16);
  const std::uint32_t mhi = (hi << 1) | (lo >> 31), mlo = lo << 1;
  if (mlo == 0x80000000u) return {false, 0};
  if (mhi == 0u && mlo != 0u) return {false, 0};
  const std::uint32_t mag = mhi + (mlo > 0x80000000u ? 1u : 0u);
  return {true, nx != ny ? 0u - mag : mag};
}

}  // namespace ref3
