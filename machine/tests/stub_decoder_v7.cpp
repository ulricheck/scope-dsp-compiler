// TEST-ONLY stub of lab::v7::decode; see stub7.hpp. Integration links the real
// lab_decoder instead of this file.
#include "stub7.hpp"

namespace stub7 {
namespace {
constexpr std::uint64_t tag = 0xDAULL << 40;
std::uint64_t add(lab::v7::Decoded d) {
  table().push_back(d);
  return tag | static_cast<std::uint64_t>(table().size() - 1u);
}
}  // namespace
std::vector<lab::v7::Decoded>& table() {
  static std::vector<lab::v7::Decoded> t;
  return t;
}
std::uint64_t word(const lab::v7::Instruction& ins) { return add({lab::v7::Error::ok, ins}); }
std::uint64_t word_error(lab::v7::Error e) { return add({e, std::nullopt}); }
std::uint64_t word_empty() { return add({lab::v7::Error::ok, std::nullopt}); }
}  // namespace stub7

namespace lab::v7 {
Decoded decode(std::uint64_t w) {
  if ((w >> 48) != 0u) return {Error::bad_word, std::nullopt};
  if ((w & (0xFFULL << 40)) != (0xDAULL << 40)) return {Error::unsupported, std::nullopt};
  const std::uint64_t idx = w & 0xFFFFFFFFFFULL;
  if (idx >= stub7::table().size()) return {Error::unsupported, std::nullopt};
  return stub7::table()[static_cast<std::size_t>(idx)];
}
}  // namespace lab::v7
