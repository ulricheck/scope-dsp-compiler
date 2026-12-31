// Seeded inputs for the contract v0.9 kernels (shared by llvm_sharc.v9.* and
// llvm_sharc.module.emulator; moved verbatim from tests/v9.cpp). The tested
// ranges are listed in HANDOFF.md.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

#include "sharc_kc.hpp"
#include "v8_inputs.hpp"

namespace v9in {
using Words = std::vector<std::uint32_t>;
using v8in::Rng;
using v8in::W;

// ---- seeded inputs (domain edges first; HANDOFF.md lists the tested ranges)
// fresh = true: also fill state, arrays, circular buffers and pointer words.
inline void gen(const std::string& k, const sharc::Abi& abi, Words& w, Rng& r, unsigned v, bool fresh) {
  for (const sharc::Slot& s : abi.slots) {
    const std::size_t o = abi.flat(s.arg);
    switch (s.kind) {
      case sharc::SlotKind::sync_in:
      case sharc::SlotKind::param:
      case sharc::SlotKind::async_in:
        if (s.type == sharc::Scalar::f32) w[o] = W(r.normal_f32());
        else w[o] = r.u32();
        break;
      case sharc::SlotKind::param_array:
        for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = W(r.normal_f32());
        break;
      case sharc::SlotKind::state:
      case sharc::SlotKind::state_array:
        if (fresh)
          for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = W(r.normal_f32());
        break;
      case sharc::SlotKind::circ:
        if (fresh) {
          for (std::uint32_t e = 0; e < s.len; ++e) w[o + e] = W(r.normal_f32());
          w[o + s.len] = s.addr + v % s.len;  // every pointer position, B <= p < B + L
        }
        break;
      case sharc::SlotKind::sync_out:
        break;
    }
  }
  if (k == "delayv") {
    // d at offset 1, step at 2, L = 16: every pointer position against the
    // offset edges, then the step edges, then random in (-L, L).
    const std::int32_t L = 16;
    const std::int32_t e[] = {0, 1, -1, L - 1, -(L - 1), L / 2};
    const unsigned a = v / 16, b = v / 96;
    w[1] = static_cast<std::uint32_t>(a < 6 ? e[a] : static_cast<std::int32_t>(r.u32() % 31u) - 15);
    w[2] = static_cast<std::uint32_t>(b < 6 ? e[b] : static_cast<std::int32_t>(r.u32() % 31u) - 15);
  }
  if (k == "comb" && v % 7 != 0) w[1] = W(r.unit() * 1.75f - 0.875f);  // g mostly inside (-1, 1)
}

}  // namespace v9in
