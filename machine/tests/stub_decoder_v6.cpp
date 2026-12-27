// TEST-ONLY stub of lab::v6::decode; see stub6.hpp. Integration links the real
// lab_decoder instead of this file.
#include "stub6.hpp"

namespace stub6 {
namespace {
constexpr std::uint64_t tag = 0xD9ULL << 40;
std::uint64_t add(lab::v6::Decoded d) {
  table().push_back(d);
  return tag | static_cast<std::uint64_t>(table().size() - 1u);
}
}  // namespace
std::vector<lab::v6::Decoded>& table() {
  static std::vector<lab::v6::Decoded> t;
  return t;
}
std::uint64_t word(const lab::v6::Instruction& ins) { return add({lab::v6::Error::ok, ins}); }
std::uint64_t word_error(lab::v6::Error e) { return add({e, std::nullopt}); }
std::uint64_t word_empty() { return add({lab::v6::Error::ok, std::nullopt}); }
}  // namespace stub6

namespace lab::v6 {
Decoded decode(std::uint64_t w) {
  if ((w >> 48) != 0u) return {Error::bad_word, std::nullopt};
  if ((w & (0xFFULL << 40)) != (0xD9ULL << 40)) return {Error::unsupported, std::nullopt};
  const std::uint64_t idx = w & 0xFFFFFFFFFFULL;
  if (idx >= stub6::table().size()) return {Error::unsupported, std::nullopt};
  return stub6::table()[static_cast<std::size_t>(idx)];
}
}  // namespace lab::v6
