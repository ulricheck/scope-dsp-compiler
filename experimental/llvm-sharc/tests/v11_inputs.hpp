// Seeded inputs for the IR-SUBSET-V11.md kernels (shared by llvm_sharc.v11.*
// and llvm_sharc.module.emulator). Every i32 input slot gets edge words and
// random 32-bit words (the i32 kernels have no input-domain restriction);
// thresholds and inputs are coupled so that every compare is tested at
// equality and one step on either side. The tested edges are listed in
// HANDOFF.md.
#pragma once
#include <bit>
#include <cstdint>
#include <string>
#include <vector>

#include "sharc_kc.hpp"
#include "v8_inputs.hpp"

namespace v11in {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

// Signed, unsigned and sign-bias edges, then random words.
inline std::uint32_t edge_word(Rng& r, unsigned e) {
  static const std::uint32_t E[] = {0u, 1u, 0xFFFFFFFFu, 0x80000000u, 0x7FFFFFFFu, 0x80000001u, 0x7FFFFFFEu,
                                    0xFFFFFFFEu, 2u, 7u, 8u, 9u, 3u, 4u, 5u, 999u, 1000u, 1001u};
  constexpr unsigned n = sizeof E / sizeof E[0];
  return e < n ? E[e] : r.u32();
}
constexpr unsigned kEdges = 18;

// x near t: t - 1, t, t + 1 (wrapping), else an edge or random word.
inline std::uint32_t near(Rng& r, std::uint32_t t, unsigned sel) {
  switch (sel % 6) {
    case 0: return t - 1u;
    case 1: return t;
    case 2: return t + 1u;
    default: return edge_word(r, r.u32() % (2 * kEdges));
  }
}

// A binary32 value in N0 (normal or +0) next to t: t, one ulp below or
// above (when that stays normal), or a random normal value.
inline std::uint32_t near_f(Rng& r, std::uint32_t t, unsigned sel) {
  auto ok = [](std::uint32_t b) { return sharc::f32_value_in_domain(b); };
  std::uint32_t c = t;
  switch (sel % 5) {
    case 0: c = t; break;
    case 1: c = t == 0u ? 0x00800000u : t - 1u; break;  // toward zero (magnitude down) or the smallest normal
    case 2: c = t == 0u ? 0x80800000u : t + 1u; break;  // magnitude up, or the negative smallest normal
    case 3: c = 0u; break;                               // +0
    default: c = W(r.normal_f32()); break;
  }
  return ok(c) ? c : t;
}

// fresh = true: also fill state words.
inline void gen(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) continue;
    if (s.kind == sharc::SlotKind::state && !fresh) continue;
    w[o] = s.type == sharc::Scalar::f32 ? W(r.normal_f32()) : edge_word(r, (v / 3 + 5 * s.arg + r.u32() % 4u) % (2 * kEdges));
  }
  const unsigned sel = v + r.u32() % 7u;
  if (k == "gate_hyst") {
    // in, on, off, state: in at, below and above either threshold; on < off,
    // on = off and on > off all occur.
    w[0] = near(r, (sel / 6) % 2 ? w[2] : w[1], sel);
    if (v % 9 == 0) w[2] = w[1];
  } else if (k == "gate_hyst_f") {
    // in, on, off (f32, N0), state, gate, out.
    if (v % 4 == 0) w[1] = 0u;
    if (v % 7 == 0) w[2] = w[1];
    w[0] = near_f(r, (sel / 5) % 2 ? w[2] : w[1], sel);
  } else if (k == "gate_edge") {
    // in, lvl, thr, floor, prev.
    w[0] = near(r, w[2], sel);
    w[1] = near(r, w[3], sel / 6 + r.u32() % 3u);
  } else if (k == "clock_div") {
    // clk, rst, run, div, prev, count, ticks: the clock toggles from sample
    // to sample (v + n), reset is rare, run mostly on, div 1..8 mostly.
    static const std::uint32_t D[] = {0u, 1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u, 9u, 0xFFFFFFFFu, 0x80000000u, 0x7FFFFFFFu,
                                      0x80000008u, 0x00000010u, 0xFFFFFFF8u};
    const std::uint32_t c = v % 8 < 6 ? ((v % 2) ? 1u + r.u32() % 1000u : 0u - (r.u32() % 3u)) : edge_word(r, r.u32() % 24u);
    w[0] = c;
    w[1] = v % 11 == 0 ? (r.u32() | 1u) : v % 13 == 0 ? 0x80000000u : 0u;
    w[2] = v % 5 == 0 ? 0u : edge_word(r, 1u + r.u32() % 30u) | (v % 3 == 0 ? 0u : 1u);
    if (fresh || v % 17 == 0) w[3] = (v / 4) % 4 == 3 ? edge_word(r, r.u32() % 30u) : D[(v / 2) % 16];
    if (fresh) {
      static const std::uint32_t C[] = {0u, 1u, 2u, 3u, 7u, 8u, 9u, 0xFFFFFFFFu, 0x80000000u, 0x7FFFFFFFu};
      static const std::uint32_t T[] = {0xFFFFFFFFu, 0xFFFFFFFEu, 999u, 1000u, 1001u, 3u, 4u, 5u, 0u, 0x80000000u};
      w[5] = v % 3 == 0 ? r.u32() : C[v % 10];
      w[6] = v % 4 == 0 ? r.u32() : T[(v / 3) % 10];
    }
  }
}

}  // namespace v11in
