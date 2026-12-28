// Test-only independent reference for the DOMAIN_V11 §3 float ops (machine
// lane). Written from DOMAIN_V11.md, not from execute_v11.cpp, with a
// different method: every value is held exactly as a sign and a 768-bit
// fixed-point magnitude (LSB weight 2^-384; F40 values, their products and
// sums all fit), sums and differences are formed exactly (no alignment
// clamp, no sticky shortcut), and rounding reads the kept bits, the half bit
// and the bits below it one at a time.
#pragma once
#include "check_v11.hpp"

#include <array>

namespace ref11 {

using mt11::Error;
using mt11::Instruction;
using mt11::Machine;
using mt11::Op;
using mt11::Status;

inline constexpr int limbs = 24;
inline constexpr int lsb = 384;  // bit index of weight 2^0
struct Big {
  std::array<std::uint32_t, limbs> d{};
  bool bit(int k) const { return k >= 0 && k < 32 * limbs && ((d[static_cast<unsigned>(k / 32)] >> (k % 32)) & 1u) != 0u; }
  void set(int k) { d[static_cast<unsigned>(k / 32)] |= 1u << (k % 32); }
  bool zero() const {
    for (auto v : d)
      if (v != 0u) return false;
    return true;
  }
  int top() const {
    for (int k = 32 * limbs - 1; k >= 0; --k)
      if (bit(k)) return k;
    return -1;
  }
};
inline int cmp(const Big& a, const Big& b) {
  for (int i = limbs - 1; i >= 0; --i) {
    const auto u = static_cast<unsigned>(i);
    if (a.d[u] != b.d[u]) return a.d[u] < b.d[u] ? -1 : 1;
  }
  return 0;
}
inline Big add(const Big& a, const Big& b) {
  Big r;
  std::uint64_t c = 0;
  for (unsigned i = 0; i < limbs; ++i) {
    const std::uint64_t s = std::uint64_t{a.d[i]} + b.d[i] + c;
    r.d[i] = static_cast<std::uint32_t>(s);
    c = s >> 32;
  }
  return r;
}
inline Big sub(const Big& a, const Big& b) {  // a >= b
  Big r;
  std::int64_t br = 0;
  for (unsigned i = 0; i < limbs; ++i) {
    std::int64_t s = std::int64_t{a.d[i]} - std::int64_t{b.d[i]} - br;
    br = s < 0 ? 1 : 0;
    if (s < 0) s += std::int64_t{1} << 32;
    r.d[i] = static_cast<std::uint32_t>(s);
  }
  return r;
}
// v * 2^k placed with its LSB at bit index pos.
inline Big place(std::uint64_t v, int pos) {
  Big r;
  for (int k = 0; k < 64; ++k)
    if ((v >> k) & 1u) r.set(pos + k);
  return r;
}

struct Val { bool neg; Big mag; };  // exact real value

// N0_40 membership and the value of a 40-bit word (DOMAIN_V11 §3).
inline bool in_n0(std::uint64_t w) {
  const unsigned e = static_cast<unsigned>((w >> 31) & 0xffu);
  return w == 0u || (e >= 1u && e <= 254u);
}
inline Val value(std::uint64_t w) {
  if (w == 0u) return {false, Big{}};
  const unsigned e = static_cast<unsigned>((w >> 31) & 0xffu);
  const std::uint64_t s = (w & 0x7fffffffu) | 0x80000000u;  // 1.f * 2^31
  return {((w >> 39) & 1u) != 0u, place(s, lsb + static_cast<int>(e) - 127 - 31)};
}
inline Val vadd(const Val& a, const Val& b) {
  if (a.neg == b.neg) return {a.neg, add(a.mag, b.mag)};
  const int c = cmp(a.mag, b.mag);
  if (c >= 0) return {a.neg, sub(a.mag, b.mag)};
  return {b.neg, sub(b.mag, a.mag)};
}

struct R { bool ok; std::uint64_t w; };
// RN_p of a nonzero exact value with the DOMAIN_V3 rules 3-4 (F40 bounds).
inline R round(const Val& v, unsigned p) {
  const int t = v.mag.top();
  const int e = t - lsb + 127;  // biased exponent of v (before rounding)
  if (e < 1) return {false, 0};  // |v| < 2^-126
  std::uint64_t q = 0;
  for (int k = 0; k < static_cast<int>(p); ++k) q = (q << 1) | (v.mag.bit(t - k) ? 1u : 0u);
  const int hb = t - static_cast<int>(p);
  const bool half = v.mag.bit(hb);
  bool below = false;
  for (int k = hb - 1; k >= 0 && !below; --k) below = v.mag.bit(k);
  int er = e;
  if (half && (below || (q & 1u) != 0u)) {
    ++q;
    if (q == (std::uint64_t{1} << p)) { q >>= 1; ++er; }
  }
  if (er > 254) return {false, 0};
  const std::uint64_t s = q << (32u - p);
  return {true, (v.neg ? std::uint64_t{1} << 39 : 0u) | (std::uint64_t(er) << 31) | (s & 0x7fffffffu)};
}

inline std::uint64_t sigof(std::uint64_t w) { return (w & 0x7fffffffu) | 0x80000000u; }
inline int expof(std::uint64_t w) { return static_cast<int>((w >> 31) & 0xffu); }
inline bool negof(std::uint64_t w) { return ((w >> 39) & 1u) != 0u; }

inline R mul(std::uint64_t x, std::uint64_t y, unsigned p) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0};
  if (x == 0u || y == 0u) {
    const std::uint64_t o = x == 0u ? y : x;
    return negof(o) ? R{false, 0} : R{true, 0};
  }
  Val v{negof(x) != negof(y), place(sigof(x) * sigof(y), lsb + expof(x) + expof(y) - 254 - 62)};
  return round(v, p);
}
inline R addsub(std::uint64_t x, std::uint64_t y, bool minus, unsigned p) {
  if (!in_n0(x) || !in_n0(y)) return {false, 0};
  Val a = value(x), b = value(y);
  if (minus) b.neg = !b.neg;
  const Val s = vadd(a, b);
  if (s.mag.zero()) return {false, 0};  // e = 0
  return round(s, p);
}
inline bool less(std::uint64_t x, std::uint64_t y) {  // exact order of two N0_40 values
  const Val a = value(x), b = value(y);
  if (a.neg != b.neg) return a.neg && !(a.mag.zero() && b.mag.zero());
  const int c = cmp(a.mag, b.mag);
  return a.neg ? c > 0 : c < 0;
}
// FIX / TRUNC of w * 2^s (DOMAIN_V8 §4 on the F40 value; O11-1: |result| >= 2^31 rejected).
inline R to_int(std::uint64_t w, std::int32_t s, bool nearest) {
  if (s < -128 || s > 127) return {false, 0};
  if (!in_n0(w)) return {false, 0};
  if (w == 0u) return {true, 0};
  Val v = value(w);
  Big m;
  for (int k = 0; k < 32 * limbs; ++k)
    if (v.mag.bit(k) && k + s >= 0 && k + s < 32 * limbs) m.set(k + s);
  const int t = m.top();
  if (t - lsb < -126 || t - lsb >= 31) return {false, 0};  // 2^-126 <= |v| < 2^31
  if (!nearest && v.neg && t < lsb) return {false, 0};     // TRUNC, -1 < v < 0
  std::uint64_t q = 0;
  for (int k = 62; k >= 0; --k) q = (q << 1) | (m.bit(lsb + k) ? 1u : 0u);
  if (nearest && m.bit(lsb - 1)) {
    bool below = false;
    for (int k = lsb - 2; k >= 0 && !below; --k) below = m.bit(k);
    if (below || (q & 1u) != 0u) ++q;
  }
  if (q >= (std::uint64_t{1} << 31)) return {false, 0};
  const std::uint32_t q32 = static_cast<std::uint32_t>(q);
  return {true, v.neg ? 0u - q32 : q32};
}
// FLOAT of sx * 2^s: the exact 40-bit value (DOMAIN_V11 §3.3).
inline R from_int(std::uint32_t x, std::int32_t s) {
  if (s < -128 || s > 127) return {false, 0};
  if (x == 0u) return {true, 0};
  const bool neg = (x >> 31) != 0u;
  const std::uint64_t mag = neg ? (std::uint64_t{1} << 32) - x : x;
  Val v{neg, place(mag, lsb + s)};
  const R r = round(v, 32);
  // exact: the value has at most 32 significant bits
  return r;
}

// ---- one standalone float compute (cond = TRUE, registers valid) ---------------
inline bool is_float_op(Op o) {
  switch (o) {
    case Op::mul_f32: case Op::add_f32: case Op::sub_f32: case Op::pass_f32: case Op::comp_f32:
    case Op::abs_f32: case Op::neg_f32: case Op::min_f32: case Op::max_f32: case Op::fix_f32:
    case Op::trunc_f32: case Op::fix_by_f32: case Op::trunc_by_f32: case Op::float_i32:
    case Op::float_by_i32: case Op::mf_mul_add: case Op::mf_mul_sub: case Op::addsub_f32:
    case Op::mf_mul_addsub:
      return true;
    default:
      return false;
  }
}

inline void alu_float(Status& s, bool az, bool an) {
  s.az = az; s.an = an; s.av = s.ac = s.as = s.ai = false; s.af = true;
}

// Precondition: m.mode1 passes §2, ins.cond = always, valid register fields.
inline Error exec(Machine& m, const Instruction& ins) {
  const bool rnd32 = (m.mode1 & lab::v11::mode1_rnd32) != 0u;
  const unsigned p = rnd32 ? 24u : 32u;
  auto f = [&](unsigned k) { return (std::uint64_t{m.r[k]} << 8) | (rnd32 ? 0u : m.x[k]); };
  Machine n = m;
  auto put = [&](unsigned k, std::uint64_t w) {
    n.r[k] = static_cast<std::uint32_t>(w >> 8);
    n.x[k] = static_cast<std::uint8_t>(w & 0xffu);
  };
  Status& st = n.status;
  const std::uint64_t sgn = std::uint64_t{1} << 39;
  switch (ins.op) {
    case Op::mul_f32: {
      const R r = mul(f(ins.rx), f(ins.ry), p);
      if (!r.ok) return Error::unsupported_number;
      put(ins.rn, r.w);
      st.mn = negof(r.w); st.mv = st.mu = st.mi = false;
      break;
    }
    case Op::add_f32: case Op::sub_f32: {
      const R r = addsub(f(ins.rx), f(ins.ry), ins.op == Op::sub_f32, p);
      if (!r.ok) return Error::unsupported_number;
      put(ins.rn, r.w);
      alu_float(st, false, negof(r.w));
      break;
    }
    case Op::pass_f32: case Op::abs_f32: case Op::neg_f32: {
      const std::uint64_t x = f(ins.rx);
      if (!in_n0(x)) return Error::unsupported_number;
      if (ins.op == Op::neg_f32 && x == 0u) return Error::unsupported_number;
      const std::uint64_t v = ins.op == Op::pass_f32 ? x : ins.op == Op::abs_f32 ? (x & ~sgn) : (x ^ sgn);
      put(ins.rn, v);
      alu_float(st, v == 0u, negof(v));
      if (ins.op == Op::abs_f32) st.as = negof(x);
      break;
    }
    case Op::comp_f32: {
      const std::uint64_t x = f(ins.rx), y = f(ins.ry);
      if (!in_n0(x) || !in_n0(y)) return Error::unsupported_number;
      const Val a = value(x), b = value(y);
      alu_float(st, a.neg == b.neg && cmp(a.mag, b.mag) == 0, less(x, y));
      break;
    }
    case Op::min_f32: case Op::max_f32: {
      const std::uint64_t x = f(ins.rx), y = f(ins.ry);
      if (!in_n0(x) || !in_n0(y)) return Error::unsupported_number;
      const std::uint64_t v = ins.op == Op::min_f32 ? (less(y, x) ? y : x) : (less(x, y) ? y : x);
      put(ins.rn, v);
      alu_float(st, v == 0u, negof(v));
      break;
    }
    case Op::fix_f32: case Op::trunc_f32: case Op::fix_by_f32: case Op::trunc_by_f32: {
      const bool by = ins.op == Op::fix_by_f32 || ins.op == Op::trunc_by_f32;
      const std::int32_t s = by ? static_cast<std::int32_t>(m.r[ins.ry]) : 0;
      const R r = to_int(f(ins.rx), s, ins.op == Op::fix_f32 || ins.op == Op::fix_by_f32);
      if (!r.ok) return Error::unsupported_number;
      n.r[ins.rn] = static_cast<std::uint32_t>(r.w);
      n.x[ins.rn] = 0u;
      alu_float(st, r.w == 0u, (r.w >> 31) != 0u);
      break;
    }
    case Op::float_i32: case Op::float_by_i32: {
      const std::int32_t s = ins.op == Op::float_by_i32 ? static_cast<std::int32_t>(m.r[ins.ry]) : 0;
      const R r = from_int(m.r[ins.rx], s);
      if (!r.ok) return Error::unsupported_number;
      put(ins.rn, r.w);
      alu_float(st, r.w == 0u, negof(r.w));
      break;
    }
    default: {  // multifunction
      const bool has_mul = ins.op != Op::addsub_f32;
      const bool dual = ins.op == Op::addsub_f32 || ins.op == Op::mf_mul_addsub;
      const R pr = has_mul ? mul(f(ins.rx), f(ins.ry), p) : R{true, 0};
      const R a = addsub(f(ins.rxa), f(ins.rya), ins.op == Op::mf_mul_sub, p);
      const R s = dual ? addsub(f(ins.rxa), f(ins.rya), true, p) : R{true, 0};
      if (!pr.ok || !a.ok || !s.ok) return Error::unsupported_number;
      if (has_mul) {
        put(ins.rn, pr.w);
        st.mn = negof(pr.w); st.mv = st.mu = st.mi = false;
      }
      put(ins.ra, a.w);
      if (dual) put(ins.rs, s.w);
      alu_float(st, false, negof(a.w) || (dual && negof(s.w)));
      break;
    }
  }
  m = n;
  return Error::ok;
}

}  // namespace ref11
