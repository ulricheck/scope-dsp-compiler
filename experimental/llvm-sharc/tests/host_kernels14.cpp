// Native host build of the IR-SUBSET-V14.md kernels (independent reference
// for llvm_sharc.v14.golden, llvm_sharc.v14.emulator and llvm_sharc.v14.module).
// Compiled by GCC 13 with -ffp-contract=off -fno-fast-math. The bit tests are
// C's own `x & (1 << p)` / `x & (1u << n)` with p, n in 0..31 (the kernels
// mask every variable position with & 31 or & 15), counters that may wrap
// are uint32, and the floats are only selected, so the C sources have no UB
// on any input word. step_seq is in host_kernels12.cpp (hostk12).
#include <bit>
#include <cstdint>
#include <stdint.h>
#include <string>
#include <vector>

namespace hostk12 {
bool native_v12(const std::string&, std::vector<std::uint32_t>&);
}  // namespace hostk12

namespace hostk14 {
#include "../kernels/bitgate.c"
#include "../kernels/trigmask.c"
#include "../kernels/bitrev.c"
#include "../kernels/clkdiv2n.c"

// Runs kernel k on the flat slot words (slot order of abi/<k>.abi; every slot
// is one word). Floats are copied through bit_cast. Returns false for an
// unknown kernel.
bool native_v14(const std::string& k, std::vector<std::uint32_t>& w) {
  auto I = [&](unsigned a) { return reinterpret_cast<int32_t*>(&w[a]); };
  if (k == "bitgate") {
    float f[13];
    for (unsigned i = 0; i < 13; ++i) f[i] = std::bit_cast<float>(w[i]);
    bitgate(&f[0], &f[1], &f[2], &f[3], I(4), I(5), &f[6], &f[7], &f[8], &f[9], I(10), I(11), I(12));
    for (unsigned i : {6u, 7u, 8u, 9u}) w[i] = std::bit_cast<std::uint32_t>(f[i]);
  } else if (k == "trigmask") {
    float cv = 0.0f;
    trigmask(I(0), I(1), I(2), I(3), I(4), I(5), &cv, I(7), I(8), I(9));
    w[6] = std::bit_cast<std::uint32_t>(cv);
  } else if (k == "bitrev") {
    float cv = 0.0f;
    bitrev(I(0), I(1), I(2), I(3), I(4), I(5), I(6), &cv, I(8), I(9));
    w[7] = std::bit_cast<std::uint32_t>(cv);
  } else if (k == "clkdiv2n") {
    float d[4] = {};
    clkdiv2n(I(0), I(1), I(2), I(3), I(4), &d[0], &d[1], &d[2], &d[3], I(9), I(10));
    for (unsigned i = 0; i < 4; ++i) w[5 + i] = std::bit_cast<std::uint32_t>(d[i]);
  } else if (k == "step_seq") {
    return hostk12::native_v12(k, w);
  } else {
    return false;
  }
  return true;
}
}  // namespace hostk14
