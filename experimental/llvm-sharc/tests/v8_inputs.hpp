// Seeded inputs for the contract v0.8 kernels (shared by llvm_sharc.golden and
// llvm_sharc.v8.words). Each vector index v selects an edge case first, then
// random words; edges couple several slots, so a whole input vector is
// generated at once. The tested ranges are listed in HANDOFF.md.
#pragma once
#include <bit>
#include <cstdint>
#include <string>
#include <vector>

#include "sharc_kc.hpp"

namespace v8in {

struct Rng {  // xorshift64*, deterministic (same generator as the other tests)
  std::uint64_t s;
  explicit Rng(std::uint64_t seed) : s(seed ? seed : 1) {}
  std::uint64_t next() { s ^= s >> 12; s ^= s << 25; s ^= s >> 27; return s * 2685821657736338717ull; }
  std::uint32_t u32() { return static_cast<std::uint32_t>(next() >> 32); }
  float unit() { return static_cast<float>(u32() >> 8) * (1.0f / 16777216.0f); }
  float normal_f32() {
    const std::uint32_t sign = u32() & 1u, exp = 127u - 6u + (u32() % 13u);
    return std::bit_cast<float>((sign << 31) | (exp << 23) | (u32() & 0x7fffffu));
  }
};

inline std::uint32_t W(float f) { return std::bit_cast<std::uint32_t>(f); }
inline std::uint32_t I(std::int32_t x) { return static_cast<std::uint32_t>(x); }

inline bool is_v8_kernel(const std::string& k) {
  return k == "q31_pan" || k == "iclamp" || k == "phase64" || k == "rect_limit" || k == "quant";
}

// Fills every non-output slot of w (slot order of abi/<k>.abi). `fresh_state`
// is false for later samples of a stateful run (state slots keep their value).
inline void gen(const std::string& k, std::vector<std::uint32_t>& w, Rng& r, unsigned v, bool fresh_state = true) {
  const unsigned e = v % 16;  // edge selector
  if (k == "q31_pan") {
    // in, pan, aux, sh | outl, outr, outa
    static const std::int32_t in_edge[] = {0, 1, -1, INT32_MAX, INT32_MIN, 0x40000000, -0x40000000, 0x00ffffff};
    w[0] = e < 8 ? I(in_edge[e]) : r.u32();
    w[1] = W(e == 9 ? 0.5f : e == 10 ? 1.0f - 1.0f / 16777216.0f : e == 11 ? 1.0f / 16777216.0f : 0.001f + r.unit() * 0.998f);
    if (e == 12 || e == 13) {  // FIX ties: (odd x) * 2^-31 * 0.5 * 2^31 = x / 2
      w[0] = I(static_cast<std::int32_t>((r.u32() % 1000u) * 2u + 1u) * (e == 12 ? 1 : -1));
      w[1] = W(0.5f);
    }
    w[2] = (e == 14) ? I(INT32_MIN) : (e == 15) ? I(1) : r.u32();
    static const std::int32_t sh_edge[] = {-128, 127, 128, -129, 0, -31, 31, -1};
    w[3] = I(v % 32 < 8 ? sh_edge[v % 8] : -40 + static_cast<std::int32_t>(r.u32() % 52u));
    return;
  }
  if (k == "iclamp") {
    // in, lo, hi, mask, lim | q, over, mag, par, cl, sel
    static const std::int32_t edge[] = {INT32_MIN, INT32_MAX, 0, -1, 1};
    w[0] = e < 5 ? I(edge[e]) : r.u32();
    std::int32_t lo = static_cast<std::int32_t>(r.u32()) / 2, hi = static_cast<std::int32_t>(r.u32()) / 2;
    if (lo > hi) std::swap(lo, hi);
    if (e == 5) lo = static_cast<std::int32_t>(w[0]);
    if (e == 6) hi = static_cast<std::int32_t>(w[0]);
    if (e == 7) { lo = INT32_MIN; hi = INT32_MAX; }
    if (e == 8) std::swap(lo, hi);  // lo > hi: MAX then MIN gives hi
    w[1] = I(lo);
    w[2] = I(hi);
    w[3] = e == 9 ? 0u : e == 10 ? 0xffffffffu : r.u32();
    const std::int32_t x = static_cast<std::int32_t>(w[0]);
    w[4] = e == 11 ? w[0] : e == 12 ? I(x == INT32_MIN ? 0 : -x) : e == 13 ? 0u : e == 14 ? I(INT32_MIN) : r.u32();
    return;
  }
  if (k == "phase64") {
    // inc_lo, inc_hi, det_lo, det_hi | ph_lo, ph_hi (state) | out, out2
    for (int n = 0; n < 4; ++n) w[static_cast<std::size_t>(n)] = r.u32();
    if (fresh_state) { w[4] = r.u32(); w[5] = r.u32(); }
    if (e == 1) { w[0] = 1u; if (fresh_state) w[4] = 0xffffffffu; }           // carry out of the low half
    if (e == 2) { w[0] = 0u; w[1] = 0u; }                                      // zero increment
    if (e == 3) { w[2] = 0xffffffffu; w[3] = 0u; }                             // borrow
    if (e == 4) { w[0] = w[1] = 0xffffffffu; }                                 // p - 1
    if (e == 5 && fresh_state) { w[4] = 0xffffffffu; w[5] = 0xffffffffu; w[0] = 1u; w[1] = 0u; }  // wrap 2^64
    return;
  }
  if (k == "rect_limit") {
    // in, ceil, decay | env (state) | out, rect
    w[0] = e == 4 ? 0u : W(r.normal_f32());        // in = +0: fneg of +0 is outside the domain
    w[1] = W(r.normal_f32()) & 0x7fffffffu;
    if (e == 1) w[1] = w[0] & 0x7fffffffu;        // MIN with equal operands
    if (e == 2) w[1] = (w[0] & 0x7fffffffu) + 1u; // one ulp above |x|
    w[2] = W(r.unit() * 0.999f + 0.0005f);
    if (fresh_state) w[3] = W(r.normal_f32()) & 0x7fffffffu;
    if (e == 3 && fresh_state) w[3] = w[0] & 0x7fffffffu;  // MAX with equal operands (decay applied first)
    return;
  }
  if (k == "quant") {
    // in, steps, step, knee, sh | code, rcode, tcode, recon
    static const float in_edge[] = {0.5f, 1.5f, 2.5f, -2.5f, -0.5f, -1.0f, 3.0f, -1.5f};
    const bool edge = e < 8;
    w[0] = W(edge ? in_edge[e] : r.normal_f32());
    const unsigned mode = r.u32() % 4u;
    float steps = edge ? 1.0f : mode == 0 ? 1.0f + r.unit() * 15.0f : mode == 1 ? std::bit_cast<float>((127u + 10u + r.u32() % 16u) << 23 | (r.u32() & 0x7fffffu))
                                                                    : 1.0f + r.unit() * 1000.0f;
    w[1] = W(steps);
    w[2] = W(0.25f + r.unit());
    const std::int32_t c = static_cast<std::int32_t>(r.u32() % 4000u) - 2000;
    w[3] = I(e == 8 ? 0 : e == 9 ? 16777216 : e == 10 ? -16777216 : c);
    w[4] = I(e == 11 ? -128 : e == 12 ? 127 : e == 13 ? 128 : e == 14 ? -4 : static_cast<std::int32_t>(r.u32() % 24u));
    return;
  }
}

}  // namespace v8in
