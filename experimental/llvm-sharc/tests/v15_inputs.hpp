// Seeded inputs for the IR-SUBSET-V15.md kernels (shared by llvm_sharc.v15.*).
// Switch selectors cycle through every case value, the neighbours of every
// case (the gaps of the sparse switch), the default (negative words, words
// past the last case) and the i32 extremes INT32_MIN, INT32_MIN + 1,
// INT32_MAX - 1, INT32_MAX, plus random words. Float inputs are normal
// values with magnitude 2^-6..2^6; other i32 inputs are edge or random words.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

#include "sharc_kc.hpp"
#include "v11_inputs.hpp"
#include "v13_inputs.hpp"

namespace v15in {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;
using v11in::edge_word;
using v11in::kEdges;
using v13in::small;

inline constexpr std::uint32_t kExtremes[] = {0x80000000u, 0x80000001u, 0x7FFFFFFEu, 0x7FFFFFFFu, 0xFFFFFFFFu, 0u};

// A selector word: a case value, a neighbour of one, an extreme or random.
inline std::uint32_t selector(Rng& r, unsigned v, const std::vector<std::int32_t>& cases) {
  const std::uint32_t c = static_cast<std::uint32_t>(cases[r.u32() % cases.size()]);
  switch (v % 7) {
    case 0: case 1: case 2: return c;
    case 3: return c + 1u;
    case 4: return c - 1u;
    case 5: return kExtremes[r.u32() % 6];
    default: return r.u32();
  }
}

inline const std::vector<std::int32_t> kModes = {0, 1, 2, 3, 4, 5, 6, 7};
inline const std::vector<std::int32_t> kNotes = {35, 36, 38, 40, 42, 44, 46, 49, 57, -1, INT32_MAX, INT32_MIN, 37, 48, 0};
inline const std::vector<std::int32_t> kChords = {0, 1, 2, 3, 4, 5};

// fresh = true: also fill state words.
inline void gen(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    if (s.kind == sharc::SlotKind::sync_out) continue;
    if (s.kind == sharc::SlotKind::state && !fresh) continue;
    w[o] = s.type == sharc::Scalar::f32 ? W(r.normal_f32()) : edge_word(r, (v / 3 + 5 * s.arg + r.u32() % 4u) % (2 * kEdges));
  }
  if (k == "modesel") {
    w[0] = selector(r, v + r.u32() % 3u, kModes);
  } else if (k == "drumsw") {
    w[0] = selector(r, v + r.u32() % 3u, kNotes);
  } else if (k == "chordtab") {
    w[0] = selector(r, v + r.u32() % 3u, kChords);
    w[1] = v % 3 ? static_cast<std::uint32_t>(small(r, 0, 127)) : r.u32();
  } else if (k == "median5") {
    // ties: copy an input into another now and then (the sort must keep them)
    if (v % 5 == 1) w[2] = w[0];
    if (v % 7 == 3) w[4] = w[1];
    w[5] = v % 4 ? static_cast<std::uint32_t>(small(r, 0, 3)) : r.u32();
  } else if (k == "wavelut") {
    if (fresh) w[4] = v % 3 ? static_cast<std::uint32_t>(small(r, 0, 15)) : r.u32();
  }
}

}  // namespace v15in
