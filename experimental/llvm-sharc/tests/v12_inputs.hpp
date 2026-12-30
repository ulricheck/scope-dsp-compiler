// Seeded inputs for the IR-SUBSET-V12.md kernels (shared by llvm_sharc.v12.*
// and llvm_sharc.module.emulator). i32 slots get the V11 edge words and random
// 32-bit words; float slots get normal values, with the compared ones placed
// at, below and above their thresholds; every choice is reached.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

#include "sharc_kc.hpp"
#include "v11_inputs.hpp"

namespace v12in {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;
using v11in::edge_word;
using v11in::kEdges;

// fresh = true: also fill state words.
inline void gen(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) continue;
    if (s.kind == sharc::SlotKind::state && !fresh) continue;
    w[o] = s.type == sharc::Scalar::f32 ? W(r.normal_f32()) : edge_word(r, (v / 3 + 5 * s.arg + r.u32() % 4u) % (2 * kEdges));
  }
  const unsigned sel = v + r.u32() % 7u;
  if (k == "chooser") {
    // a b c d sel cv k ia ib hold: cv at, below and above 0, 1 and -1; sel at
    // -1/0, 3/4, 9/10 and edge words; k at 3/4.
    static const std::uint32_t T[] = {0u, 0x3F800000u, 0xBF800000u};
    w[5] = v11in::near_f(r, T[(sel / 5) % 3], sel);
    static const std::uint32_t S[] = {0xFFFFFFFFu, 0u, 3u, 4u, 9u, 10u};
    if (v % 3 != 0) w[4] = S[(v / 3) % 6];
    if (v % 2 == 0) w[6] = 3u + (r.u32() % 2u);
  } else if (k == "step_seq") {
    // clk rst len prev step: the clock toggles from sample to sample, reset
    // is rare, len 1..8 mostly, any word otherwise.
    static const std::uint32_t L[] = {0u, 1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u, 9u, 0xFFFFFFFFu, 0x80000000u, 0x7FFFFFFFu,
                                      0x80000008u, 0x00000010u, 0xFFFFFFF8u};
    w[0] = v % 8 < 6 ? ((v % 2) ? 1u + r.u32() % 1000u : 0u - (r.u32() % 3u)) : edge_word(r, r.u32() % 24u);
    w[1] = v % 11 == 0 ? (r.u32() | 1u) : 0u;
    if (fresh || v % 17 == 0) w[2] = (v / 4) % 4 == 3 ? edge_word(r, r.u32() % 30u) : L[(v / 2) % 16];
    if (fresh && v % 3 != 0) w[4] = v % 10;
  }
}

}  // namespace v12in
