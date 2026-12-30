// Seeded inputs for the IR-SUBSET-V13.md kernels (shared by llvm_sharc.v13.*).
// i32 slots get the V11 edge words and random words; the clocks and gates
// toggle so that edges occur, the modes, ranges, lengths and inversions are
// mostly in range with every out-of-range word class mixed in, the note
// values are mostly musical and sometimes edge words, and the state words of
// a fresh vector are sometimes in range and sometimes any word. Float inputs
// (stress13) are normal values with magnitude 2^-6..2^6.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

#include "sharc_kc.hpp"
#include "v11_inputs.hpp"

namespace v13in {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;
using v11in::edge_word;
using v11in::kEdges;

inline std::uint32_t small(Rng& r, int lo, int hi) {
  return static_cast<std::uint32_t>(lo + static_cast<int>(r.u32() % static_cast<std::uint32_t>(hi - lo + 1)));
}
// A clock word: high (> 0) on odd sample indices most of the time.
inline std::uint32_t clock(Rng& r, unsigned v) {
  return v % 8 < 6 ? ((v % 2) ? 1u + r.u32() % 1000u : 0u - (r.u32() % 3u)) : edge_word(r, r.u32() % 24u);
}

// fresh = true: also fill state words.
inline void gen(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) continue;
    if (s.kind == sharc::SlotKind::state && !fresh) continue;
    w[o] = s.type == sharc::Scalar::f32 ? W(r.normal_f32()) : edge_word(r, (v / 3 + 5 * s.arg + r.u32() % 4u) % (2 * kEdges));
  }
  if (k == "shift16") {
    // clk data rst prev s0..s15
    w[0] = clock(r, v);
    w[2] = v % 13 == 0 ? (r.u32() | 1u) : 0u;
  } else if (k == "arp8") {
    // clk gate key clear mode range | cprev gprev cnt pos dir oct n0..n7
    w[0] = clock(r, v);
    w[1] = clock(r, v / 3 + 1);
    w[2] = v % 7 == 0 ? edge_word(r, r.u32() % 30u) : small(r, -36, 48);
    w[3] = v % 23 == 0 ? (r.u32() | 1u) : 0u;
    static const std::uint32_t M[] = {0u, 1u, 2u, 0u, 1u, 2u, 3u, 0xFFFFFFFFu, 0x80000002u};
    w[4] = M[(v / 2 + r.u32() % 2u) % 9];
    w[5] = v % 5 == 4 ? edge_word(r, r.u32() % 30u) : small(r, 0, 5);
    if (fresh && v % 3 != 0) {
      w[8] = small(r, 0, 8);
      w[9] = small(r, -1, 8);
      w[10] = v % 2 ? 1u : 0xFFFFFFFFu;
      w[11] = small(r, -1, 4);
      for (unsigned i = 12; i < 20; ++i) w[i] = small(r, -24, 36);
    }
  } else if (k == "chord4") {
    // clk rst len root inv c00..c33 | prev step
    w[0] = clock(r, v);
    w[1] = v % 17 == 0 ? (r.u32() | 1u) : 0u;
    w[2] = v % 4 == 3 ? edge_word(r, r.u32() % 30u) : small(r, 0, 5);
    w[3] = v % 6 == 5 ? edge_word(r, r.u32() % 30u) : small(r, -24, 24);
    w[4] = v % 4 == 3 ? edge_word(r, r.u32() % 30u) : small(r, -1, 4);
    for (unsigned i = 5; i < 21; ++i) w[i] = v % 5 == 4 ? edge_word(r, r.u32() % 30u) : small(r, -12, 24);
    if (fresh && v % 3 != 0) w[22] = small(r, -1, 4);
  } else if (k == "stress13") {
    w[18] = edge_word(r, (v + r.u32() % 3u) % (2 * kEdges));
  }
}

}  // namespace v13in
