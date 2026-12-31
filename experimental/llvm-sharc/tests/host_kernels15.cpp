// Native host build of the IR-SUBSET-V15.md kernels (independent reference
// for llvm_sharc.v15.golden, llvm_sharc.v15.emulator and llvm_sharc.v15.module).
// Compiled by GCC 13 with -ffp-contract=off -fno-fast-math: GCC's own switch
// lowering and its own local arrays, so neither the switch rewrite nor the
// local-array placement of sharc-kc is involved. The C sources have no UB on
// any input word (masked indices, uint32_t arithmetic that wraps, floats only
// compared, negated or multiplied within the normal range).
#include <bit>
#include <cstdint>
#include <stdint.h>
#include <string>
#include <vector>

namespace hostk15 {
#include "../kernels/modesel.c"
#include "../kernels/drumsw.c"
#include "../kernels/chordtab.c"
#include "../kernels/median5.c"
#include "../kernels/wavelut.c"

// Runs kernel k on the flat slot words (slot order of abi/<k>.abi; every slot
// is one word). Floats are copied through bit_cast. Returns false for an
// unknown kernel.
bool native_v15(const std::string& k, std::vector<std::uint32_t>& w) {
  auto I = [&](unsigned a) { return reinterpret_cast<int32_t*>(&w[a]); };
  auto F = [&](unsigned a) { return std::bit_cast<float>(w[a]); };
  auto put = [&](unsigned a, float f) { w[a] = std::bit_cast<std::uint32_t>(f); };
  if (k == "modesel") {
    const float x = F(1), y = F(2);
    float out = 0.0f;
    modesel(I(0), &x, &y, &out, I(4));
    put(3, out);
  } else if (k == "drumsw") {
    const float vel = F(1);
    float gain = 0.0f;
    drumsw(I(0), &vel, I(2), &gain, I(4));
    put(3, gain);
  } else if (k == "chordtab") {
    chordtab(I(0), I(1), I(2), I(3));
  } else if (k == "median5") {
    const float a = F(0), b = F(1), c = F(2), d = F(3), e = F(4);
    float med = 0.0f, pick = 0.0f;
    median5(&a, &b, &c, &d, &e, I(5), &med, &pick);
    put(6, med);
    put(7, pick);
  } else if (k == "wavelut") {
    const float x0 = F(2), x1 = F(3);
    float sel = 0.0f;
    wavelut(I(0), I(1), &x0, &x1, &w[4], I(5), I(6), I(7), &sel);
    put(8, sel);
  } else {
    return false;
  }
  return true;
}
}  // namespace hostk15
