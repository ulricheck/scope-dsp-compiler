// Seeded inputs for the contract v0.10 kernels (shared by llvm_sharc.v10.* and
// llvm_sharc.module.emulator; moved verbatim from tests/v10.cpp). The tested
// domains and edges are listed in HANDOFF.md.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

#include "sharc_kc.hpp"
#include "v8_inputs.hpp"

namespace v10in {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

inline std::uint32_t edge_word(Rng& r, unsigned e) {
  static const std::uint32_t E[] = {0u, 1u, 0xFFFFFFFFu, 0x80000000u, 0x7FFFFFFFu, 0x55555555u, 0xAAAAAAAAu,
                                    0x00000800u, 0x00800000u, 0x00000080u, 0x00008000u, 0x0000FFFFu, 0xFFFF0000u,
                                    0x00000FFFu, 0xFFF00000u, 0x80000001u};
  return e < 16 ? E[e] : r.u32();
}

// ---- seeded inputs (edges first; HANDOFF.md lists the domains and edges)
// fresh = true: also fill state words.
inline void gen(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) continue;
    if (s.kind == sharc::SlotKind::state && !fresh) continue;
    if (is_array(s.kind)) {
      for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = edge_word(r, (v + e) % 24);
      continue;
    }
    w[o] = s.type == sharc::Scalar::f32 ? W(r.normal_f32()) : edge_word(r, (v / 7 + s.arg) % 24);
  }
  if (k == "xorshift") {
    // state: every edge word, then random (0 stays 0: a fixed point)
    w[0] = edge_word(r, v % 20);
  } else if (k == "bitcrush") {
    // every count 0..31 against every edge of x
    w[0] = edge_word(r, (v / 32) % 24);
    w[1] = v % 32;
  } else if (k == "field12") {
    w[0] = edge_word(r, v % 24);
    w[1] = edge_word(r, (v / 3) % 24);
    w[2] = edge_word(r, (v / 5) % 24);
    w[3] = edge_word(r, (v / 11) % 24);
  } else if (k == "flagrot") {
    // k: every residue mod 32 and the wide edges (k is any word: k mod 32)
    static const std::uint32_t K[] = {0u, 1u, 7u, 31u, 32u, 33u, 63u, 64u, 0xFFFFFFFFu, 0x80000000u, 0x7FFFFFFFu,
                                      0xFFFFFFE0u, 0xFFFFFFE1u, 0x80000020u};
    w[0] = edge_word(r, v % 24);
    w[1] = v < 64 ? v % 32 : v < 64 + 14 ? K[v - 64] : r.u32();
  }
}

}  // namespace v10in
