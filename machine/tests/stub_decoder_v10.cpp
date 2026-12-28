// TEST-ONLY stub of lab::v10::decode; see stub10.hpp. Integration links the real
// lab_decoder instead of this file.
#include "stub10.hpp"

namespace stub10 {
namespace {
constexpr std::uint64_t tag = 0xDDULL << 40;
std::uint64_t add(lab::v10::Decoded d) {
  table().push_back(d);
  return tag | static_cast<std::uint64_t>(table().size() - 1u);
}
}  // namespace
std::vector<lab::v10::Decoded>& table() {
  static std::vector<lab::v10::Decoded> t;
  return t;
}
std::uint64_t word(const lab::v10::Instruction& ins) { return add({lab::v10::Error::ok, ins}); }
std::uint64_t word_error(lab::v10::Error e) { return add({e, std::nullopt}); }
std::uint64_t word_empty() { return add({lab::v10::Error::ok, std::nullopt}); }
}  // namespace stub10

namespace lab::v10 {
Decoded decode(std::uint64_t w) {
  if ((w >> 48) != 0u) return {Error::bad_word, std::nullopt};
  if ((w & (0xFFULL << 40)) != (0xDDULL << 40)) return {Error::unsupported, std::nullopt};
  const std::uint64_t idx = w & 0xFFFFFFFFFFULL;
  if (idx >= stub10::table().size()) return {Error::unsupported, std::nullopt};
  return stub10::table()[static_cast<std::size_t>(idx)];
}
}  // namespace lab::v10
