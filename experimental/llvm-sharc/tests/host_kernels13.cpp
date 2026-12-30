// Native host build of the IR-SUBSET-V13.md kernels (independent reference
// for llvm_sharc.v13.golden, llvm_sharc.v13.emulator and llvm_sharc.v13.module).
// Compiled by GCC 13 with -ffp-contract=off -fno-fast-math. The C sources use
// uint32 arithmetic where a value may wrap, so they have no UB on any input
// word.
#include <bit>
#include <cstdint>
#include <stdint.h>
#include <string>
#include <vector>

namespace hostk13 {
#include "../kernels/shift16.c"
#include "../kernels/arp8.c"
#include "../kernels/chord4.c"
#include "../kernels/stress13.c"

// Runs kernel k on the flat slot words (slot order of abi/<k>.abi; every slot
// is one word). Floats are copied through bit_cast. Returns false for an
// unknown kernel.
bool native_v13(const std::string& k, std::vector<std::uint32_t>& w) {
  auto I = [&](unsigned a) { return reinterpret_cast<int32_t*>(&w[a]); };
  auto U = [&](unsigned a) { return &w[a]; };
  if (k == "shift16") {
    shift16(I(0), I(1), I(2), I(3), I(4), I(5), I(6), I(7), I(8), I(9), I(10), I(11), I(12), I(13), I(14), I(15), I(16),
            I(17), I(18), I(19), I(20), I(21), I(22), I(23), I(24), I(25), I(26), I(27), I(28), I(29), I(30), I(31),
            I(32), I(33), I(34), I(35), U(36), I(37), U(38));
  } else if (k == "arp8") {
    float cv = 0.0f;
    arp8(I(0), I(1), I(2), I(3), I(4), I(5), I(6), I(7), I(8), I(9), I(10), I(11), I(12), I(13), I(14), I(15), I(16),
         I(17), I(18), I(19), I(20), &cv, I(22), I(23), I(24), I(25), I(26));
    w[21] = std::bit_cast<std::uint32_t>(cv);
  } else if (k == "chord4") {
    float cv[4] = {};
    chord4(I(0), I(1), I(2), I(3), I(4), I(5), I(6), I(7), I(8), I(9), I(10), I(11), I(12), I(13), I(14), I(15), I(16),
           I(17), I(18), I(19), I(20), I(21), I(22), I(23), I(24), I(25), I(26), &cv[0], &cv[1], &cv[2], &cv[3], I(31),
           I(32), I(33), I(34));
    for (unsigned i = 0; i < 4; ++i) w[27 + i] = std::bit_cast<std::uint32_t>(cv[i]);
  } else if (k == "stress13") {
    float f[30];
    for (unsigned i = 0; i < 30; ++i) f[i] = std::bit_cast<float>(w[i]);
    stress13(&f[0], &f[1], &f[2], &f[3], &f[4], &f[5], &f[6], &f[7], I(8), I(9), I(10), I(11), I(12), I(13), &f[14],
             &f[15], I(16), I(17), I(18), &f[19], U(20), &f[21], &f[22], &f[23], &f[24], U(25), U(26), U(27), I(28));
    for (unsigned i : {19u, 21u, 22u, 23u, 24u}) w[i] = std::bit_cast<std::uint32_t>(f[i]);
  } else {
    return false;
  }
  return true;
}
}  // namespace hostk13
