// Native host build of the IR-SUBSET-V18.md kernels (independent reference for
// llvm_sharc.v18.*). Compiled by GCC 13 with -ffp-contract=off -fno-fast-math.
// The flat slot words follow the .abi order (arrays N words each).
#include <bit>
#include <cstdint>
#include <stdint.h>
#include <string>
#include <vector>

namespace hostk18 {
#include "../tables/ptable.c"
#include "../tables/seq3.c"
#include "../tables/chordstep.c"

// Floats travel through float copies (std::bit_cast), integers in place.
bool native_v18(const std::string& k, std::vector<std::uint32_t>& w) {
  auto I = [&](unsigned a) { return reinterpret_cast<int32_t*>(&w[a]); };
  std::vector<float> f(w.size());
  for (std::size_t i = 0; i < w.size(); ++i) f[i] = std::bit_cast<float>(w[i]);
  auto back = [&](std::initializer_list<unsigned> idx) {
    for (unsigned i : idx) w[i] = std::bit_cast<std::uint32_t>(f[i]);
  };
  if (k == "ptable") {  // table 0..15, place 16, gain 17, out 18
    ptable(&f[0], I(16), &f[17], &f[18]);
    back({18});
  } else if (k == "seq3") {
    // clk 0, in 1, rec 2, pattern 3..10, rows 11..18, step 19, last 20, cv 21, recorded 22
    seq3(&f[0], &f[1], I(2), &f[3], &f[11], I(19), &f[20], &f[21], &f[22]);
    back({11, 12, 13, 14, 15, 16, 17, 18, 20, 21, 22});
  } else if (k == "chordstep") {
    // chords 0..11, sel 12, pos 13, transpose 14, n0 15, n1 16, n2 17, bass 18
    chordstep(I(0), I(12), I(13), I(14), I(15), I(16), I(17), I(18));
  } else {
    return false;
  }
  return true;
}
}  // namespace hostk18
