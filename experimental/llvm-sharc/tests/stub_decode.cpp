// LANE-LOCAL TEST STUB of lab::v2::decode for llvm_sharc.emulator. NOT the
// decoder lane and NOT ADSP-21065L encodings: a word 0xEE00_0000_0000 | i
// names entry i of a table filled by the test from the compiler's contract
// v0.2 logical listing. This lets lab::v2::run() (machine lane, unmodified)
// fetch, sequence delay slots and execute the compiled kernel.
#include <vector>

#include "lab/contract_v2.hpp"

std::vector<lab::v2::Instruction> g_llvm_sharc_table;

namespace lab::v2 {
Decoded decode(std::uint64_t word) {
  if ((word >> 48) != 0u) return {Error::bad_word, std::nullopt};
  if ((word >> 40) != 0xEEu) return {Error::unsupported, std::nullopt};
  const std::uint64_t i = word & 0xffffffffffull;
  if (i >= g_llvm_sharc_table.size()) return {Error::unsupported, std::nullopt};
  return {Error::ok, g_llvm_sharc_table[i]};
}
}  // namespace lab::v2
