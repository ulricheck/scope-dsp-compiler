// TEST-ONLY stub of lab::v11::decode; see stub11.hpp. Integration links the real
// lab_decoder instead of this file.
#include "stub11.hpp"

namespace stub11 {
namespace {
constexpr std::uint64_t tag = 0xDEULL << 40;
std::uint64_t add(lab::v11::Decoded d) {
  table().push_back(d);
  return tag | static_cast<std::uint64_t>(table().size() - 1u);
}
}  // namespace
std::vector<lab::v11::Decoded>& table() {
  static std::vector<lab::v11::Decoded> t;
  return t;
}
std::uint64_t word(const lab::v11::Instruction& ins) { return add({lab::v11::Error::ok, ins}); }
std::uint64_t word_error(lab::v11::Error e) { return add({e, std::nullopt}); }
std::uint64_t word_empty() { return add({lab::v11::Error::ok, std::nullopt}); }
}  // namespace stub11

namespace lab::v11 {
Decoded decode(std::uint64_t w) {
  if ((w >> 48) != 0u) return {Error::bad_word, std::nullopt};
  if ((w & (0xFFULL << 40)) != (0xDEULL << 40)) return {Error::unsupported, std::nullopt};
  const std::uint64_t idx = w & 0xFFFFFFFFFFULL;
  if (idx >= stub11::table().size()) return {Error::unsupported, std::nullopt};
  return stub11::table()[static_cast<std::size_t>(idx)];
}
}  // namespace lab::v11
