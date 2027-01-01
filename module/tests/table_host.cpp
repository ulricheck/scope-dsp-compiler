// module.loader.table_exec host reference: the IR-SUBSET-V18 table kernels (experimental/llvm-sharc/tables,
// original code) built natively with -ffp-contract=off -fno-fast-math. One run per stdin line:
//   in:  the flat slot words in .abi arg order, hex (arrays N words each, outputs any value)
//   out: the same words after one call, hex
// usage: module_table_host ptable|seq3|chordstep
#include <bit>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <stdint.h>
#include <string>
#include <vector>

namespace tk {
#include "ptable.c"
#include "seq3.c"
#include "chordstep.c"
}  // namespace tk

namespace {
std::size_t words_of(const std::string& k) {
  return k == "ptable" ? 19 : k == "seq3" ? 23 : k == "chordstep" ? 19 : 0;
}

// Floats travel through float copies (std::bit_cast); integers are read in place.
bool run(const std::string& k, std::vector<std::uint32_t>& w) {
  std::vector<float> f(w.size());
  for (std::size_t i = 0; i < w.size(); ++i) f[i] = std::bit_cast<float>(w[i]);
  auto I = [&](std::size_t a) { return reinterpret_cast<int32_t*>(&w[a]); };
  auto back = [&](std::size_t lo, std::size_t hi) {
    for (std::size_t i = lo; i <= hi; ++i) w[i] = std::bit_cast<std::uint32_t>(f[i]);
  };
  if (k == "ptable") {  // table 0..15, place 16, gain 17, out 18
    tk::ptable(&f[0], I(16), &f[17], &f[18]);
    back(18, 18);
  } else if (k == "seq3") {  // clk 0, in 1, rec 2, pattern 3..10, rows 11..18, step 19, last 20, cv 21, recorded 22
    tk::seq3(&f[0], &f[1], I(2), &f[3], &f[11], I(19), &f[20], &f[21], &f[22]);
    back(11, 18);
    back(20, 22);
  } else if (k == "chordstep") {  // chords 0..11, sel 12, pos 13, transpose 14, n0..bass 15..18
    tk::chordstep(I(0), I(12), I(13), I(14), I(15), I(16), I(17), I(18));
  } else {
    return false;
  }
  return true;
}
}  // namespace

int main(int argc, char** argv) {
  if (argc != 2 || words_of(argv[1]) == 0) {
    std::fprintf(stderr, "usage: module_table_host ptable|seq3|chordstep\n");
    return 2;
  }
  const std::string k = argv[1];
  std::string line;
  while (std::getline(std::cin, line)) {
    std::istringstream in(line);
    std::vector<std::uint32_t> w;
    std::string t;
    while (in >> t) w.push_back(static_cast<std::uint32_t>(std::stoul(t, nullptr, 16)));
    if (w.size() != words_of(k) || !run(k, w)) {
      std::fprintf(stderr, "module_table_host: %zu words, want %zu\n", w.size(), words_of(k));
      return 2;
    }
    for (std::size_t i = 0; i < w.size(); ++i) std::printf("%s%08x", i ? " " : "", w[i]);
    std::printf("\n");
  }
  return 0;
}
