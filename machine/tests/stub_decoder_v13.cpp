// TEST-ONLY stub of lab::v13::decode; see stub13.hpp. Integration links the real
// lab_decoder instead of this file.
#include "stub13.hpp"

namespace stub13 {
namespace {
std::uint64_t add(lab::v13::Decoded d) {
  table().push_back(d);
  return (0xDEULL << 40) | static_cast<std::uint64_t>(table().size() - 1u);
}
}  // namespace
std::vector<lab::v13::Decoded>& table() {
  static std::vector<lab::v13::Decoded> t;
  return t;
}
std::uint64_t word(const lab::v13::Instruction& ins) { return add({lab::v13::Error::ok, ins}); }
std::uint64_t word_error(lab::v13::Error e) { return add({e, std::nullopt}); }
}  // namespace stub13

namespace lab::v13 {
Decoded decode(std::uint64_t w) {
  if ((w >> 48) != 0u) return {Error::bad_word, std::nullopt};
  if ((w & (0xFFULL << 40)) != (0xDEULL << 40)) return {Error::unsupported, std::nullopt};
  const std::uint64_t idx = w & 0xFFFFFFFFFFULL;
  if (idx >= stub13::table().size()) return {Error::unsupported, std::nullopt};
  return stub13::table()[static_cast<std::size_t>(idx)];
}
}  // namespace lab::v13
