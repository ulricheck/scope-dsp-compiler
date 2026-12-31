// Native host build of the IR-SUBSET-V17.md kernels (independent reference for
// llvm_sharc.v17.*). Compiled by GCC 13 with -ffp-contract=off -fno-fast-math.
// An async_in slot is a per-sample input word, like a param: the host passes
// the word the kernel sees in this sample. The C sources have no UB on the
// test inputs (the tick counter stays far from the i32 limits).
#include <bit>
#include <cstdint>
#include <stdint.h>
#include <string>
#include <vector>

namespace hostk17 {
#include "../async/midiclk.c"
#include "../async/asyncgain.c"

// Runs kernel k on the flat slot words (slot order of async/<k>.abi; every
// slot is one word). Returns false for an unknown kernel.
bool native_v17(const std::string& k, std::vector<std::uint32_t>& w) {
  auto I = [&](unsigned a) { return reinterpret_cast<int32_t*>(&w[a]); };
  auto F = [&](unsigned a) { return std::bit_cast<float>(w[a]); };
  auto put = [&](unsigned a, float f) { w[a] = std::bit_cast<std::uint32_t>(f); };
  if (k == "midiclk") {
    float pulse = 0.0f;
    midiclk(I(0), I(1), I(2), I(3), &pulse, I(5));
    put(4, pulse);
  } else if (k == "asyncgain") {
    const float a = F(0), b = F(1), g = F(2), bias = F(3);
    float oa = 0.0f, ob = 0.0f;
    asyncgain(&a, &b, &g, &bias, &oa, &ob);
    put(4, oa);
    put(5, ob);
  } else {
    return false;
  }
  return true;
}
}  // namespace hostk17
