// Native host build of the IR-SUBSET-V11.md kernels (independent reference
// for llvm_sharc.v11.golden, llvm_sharc.v11.emulator and the module test).
// Compiled by GCC 13 with -ffp-contract=off -fno-fast-math: C's own compares,
// && / || and conversions. The `add nsw` of clock_div cannot overflow (the
// counter is below N <= 8 before the add), so the C source has no UB on any
// input word.
#include <bit>
#include <cstdint>
#include <stdint.h>
#include <string>
#include <vector>

namespace hostk11 {
#include "../kernels/gate_hyst.c"
#include "../kernels/gate_hyst_f.c"
#include "../kernels/gate_edge.c"
#include "../kernels/clock_div.c"

// Runs kernel k on the flat slot words (slot order of abi/<k>.abi; every slot
// is one word). Returns false for an unknown kernel.
bool native_v11(const std::string& k, std::vector<std::uint32_t>& w) {
  auto I = [&](unsigned a) { return reinterpret_cast<int32_t*>(&w[a]); };
  auto U = [&](unsigned a) { return &w[a]; };
  if (k == "gate_hyst") {
    gate_hyst(I(0), I(1), I(2), I(3), I(4));
  } else if (k == "gate_hyst_f") {
    float f[3] = {std::bit_cast<float>(w[0]), std::bit_cast<float>(w[1]), std::bit_cast<float>(w[2])};
    float out = 0.0f;
    gate_hyst_f(&f[0], &f[1], &f[2], I(3), I(4), &out);
    w[5] = std::bit_cast<std::uint32_t>(out);
  } else if (k == "gate_edge") {
    gate_edge(I(0), I(1), I(2), I(3), I(4), I(5), I(6), I(7), I(8), I(9));
  } else if (k == "clock_div") {
    clock_div(I(0), I(1), I(2), I(3), I(4), I(5), U(6), I(7), U(8), U(9), I(10));
  } else {
    return false;
  }
  return true;
}
}  // namespace hostk11
