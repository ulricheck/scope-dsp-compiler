// Native host build of the IR-SUBSET-V12.md kernels (independent reference
// for llvm_sharc.v12.golden, llvm_sharc.v12.emulator and the module test).
// Compiled by GCC 13 with -ffp-contract=off -fno-fast-math: C's own ?: and
// if/else (one load per choice), stores of constants and the host's integer
// multiply (uint32 products wrap mod 2^32; `(oct & 15) * 12` cannot
// overflow), so the C sources have no UB on any input word.
#include <bit>
#include <cstdint>
#include <stdint.h>
#include <string>
#include <vector>

namespace hostk12 {
#include "../kernels/chooser.c"
#include "../kernels/step_seq.c"
#include "../kernels/mul_const.c"

// Runs kernel k on the flat slot words (slot order of abi/<k>.abi; every slot
// is one word). Floats are copied through bit_cast. Returns false for an
// unknown kernel.
bool native_v12(const std::string& k, std::vector<std::uint32_t>& w) {
  auto I = [&](unsigned a) { return reinterpret_cast<int32_t*>(&w[a]); };
  auto U = [&](unsigned a) { return &w[a]; };
  if (k == "chooser") {
    float f[16];
    for (unsigned i = 0; i < 16; ++i) f[i] = std::bit_cast<float>(w[i]);
    chooser(&f[0], &f[1], &f[2], &f[3], I(4), &f[5], I(6), I(7), I(8), &f[9], &f[10], &f[11], &f[12], I(13), &f[14],
            I(15));
    for (unsigned i : {9u, 10u, 11u, 12u, 14u}) w[i] = std::bit_cast<std::uint32_t>(f[i]);
  } else if (k == "step_seq") {
    float cv = 0.0f, zero = 1.0f;
    step_seq(I(0), I(1), I(2), I(3), I(4), &cv, I(6), I(7), I(8), &zero, I(10));
    w[5] = std::bit_cast<std::uint32_t>(cv);
    w[9] = std::bit_cast<std::uint32_t>(zero);
  } else if (k == "mul_const") {
    mul_const(I(0), I(1), I(2), U(3), I(4), I(5), I(6), U(7), I(8), U(9));
  } else {
    return false;
  }
  return true;
}
}  // namespace hostk12
