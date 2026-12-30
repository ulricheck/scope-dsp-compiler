// Seeded inputs for the IR-SUBSET-V14.md kernels (shared by llvm_sharc.v14.*).
// Flag, mask, pattern and trigger words mix single bits at every position
// (bit 0 and bit 31 included), their complements, 0, all ones and random
// words; bit positions (chan, sel) are 0, 31, random 0..31 and edge words
// outside 0..31 (the kernels mask them); clocks toggle so that edges occur;
// fresh state words are in range or any word. Float inputs are normal values
// with magnitude 2^-6..2^6 (they are only selected, never computed with).
// step_seq (the V12 kernel compiled with --contract 16) uses v12in::gen.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

#include "sharc_kc.hpp"
#include "v11_inputs.hpp"
#include "v12_inputs.hpp"
#include "v13_inputs.hpp"

namespace v14in {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;
using v11in::edge_word;
using v11in::kEdges;
using v13in::clock;
using v13in::small;

// A word for bit tests: every class appears every 8 vectors.
inline std::uint32_t bitword(Rng& r, unsigned v) {
  const unsigned p = r.u32() % 32u;
  switch (v % 8) {
    case 0: return 1u << p;
    case 1: return ~(1u << p);
    case 2: return v % 16 == 2 ? 0u : 0xFFFFFFFFu;
    case 3: return (v / 8) % 2 ? 0x80000000u : 1u;  // bit 31 / bit 0 alone
    case 4: return (v / 8) % 2 ? 0x7FFFFFFFu : 0xFFFFFFFEu;
    default: return r.u32();
  }
}
// A bit position word: 0, 31, 0..31, or an edge word (bits above 4 set).
inline std::uint32_t position(Rng& r, unsigned v) {
  switch (v % 6) {
    case 0: return 0u;
    case 1: return 31u;
    case 2: return edge_word(r, r.u32() % (2 * kEdges));
    default: return r.u32() % 32u;
  }
}

// fresh = true: also fill state words.
inline void gen(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  if (k == "step_seq") {
    v12in::gen(k, abi, w, r, v, fresh);
    return;
  }
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) continue;
    if (s.kind == sharc::SlotKind::state && !fresh) continue;
    w[o] = s.type == sharc::Scalar::f32 ? W(r.normal_f32()) : edge_word(r, (v / 3 + 5 * s.arg + r.u32() % 4u) % (2 * kEdges));
  }
  if (k == "bitgate") {
    // in0..in3 flags invert | out0..3 hold lamp on
    w[4] = bitword(r, v + r.u32() % 3u);
    w[5] = v % 3 == 0 ? 0u : bitword(r, v / 3);
    if (fresh) w[10] = v % 4 ? small(r, 0, 1001) : edge_word(r, r.u32() % (2 * kEdges));
  } else if (k == "trigmask") {
    // trig mask mode chan prev | out cv hit armed count
    w[0] = bitword(r, v + r.u32() % 2u);
    w[1] = bitword(r, v / 2 + 1);
    w[2] = v % 5 == 4 ? edge_word(r, r.u32() % (2 * kEdges)) : r.u32() & 0x7Fu;
    w[3] = position(r, v / 2 + r.u32() % 2u);
    if (fresh) {
      w[4] = v % 3 ? bitword(r, v / 3) : 0u;
      w[9] = v % 2 ? small(r, 0, 99) : edge_word(r, r.u32() % (2 * kEdges));
    }
  } else if (k == "bitrev") {
    // clk rst pattern accent prev step | gate cv pos weight
    w[0] = clock(r, v);
    w[1] = v % 11 == 10 ? (r.u32() | 1u) : 0u;
    w[2] = bitword(r, v / 2);
    w[3] = bitword(r, v / 2 + 3);
    if (fresh) {
      w[4] = v % 3 ? small(r, 0, 1) : edge_word(r, r.u32() % (2 * kEdges));
      w[5] = v % 3 ? small(r, 0, 15) : edge_word(r, r.u32() % (2 * kEdges));
    }
  } else if (k == "clkdiv2n") {
    // clk rst sel prev count | d2 d4 d8 d16 dsel beat
    w[0] = clock(r, v);
    w[1] = v % 29 == 28 ? (r.u32() | 1u) : 0u;
    w[2] = position(r, v / 3);
    if (fresh) {
      w[3] = v % 3 ? small(r, 0, 1) : edge_word(r, r.u32() % (2 * kEdges));
      w[4] = v % 4 == 0 ? 0x7FFFFFF0u + small(r, 0, 15) : v % 4 == 1 ? 0xFFFFFFF0u + small(r, 0, 15) : bitword(r, v / 4);
    }
  }
}

}  // namespace v14in
