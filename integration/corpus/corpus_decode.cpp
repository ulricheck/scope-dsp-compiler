// SHARC Lab corpus survey helper (D-041): reads one 48-bit word per line (12 hex digits) on stdin and writes
// the lab::v12::decode result per line: "ok" or the Error name. No other input is read.
#include <cstdint>
#include <iostream>
#include <string>

#include "lab/contract_v12.hpp"

namespace {
const char* name(lab::v12::Error e) {
  using E = lab::v12::Error;
  switch (e) {
    case E::ok: return "ok";
    case E::bad_word: return "bad_word";
    case E::unsupported: return "unsupported";
    case E::bad_register: return "bad_register";
    case E::unsupported_number: return "unsupported_number";
    case E::bad_address: return "bad_address";
    case E::unsupported_state: return "unsupported_state";
    case E::step_limit: return "step_limit";
    case E::bad_sequence: return "bad_sequence";
  }
  return "?";
}
}  // namespace

int main() {
  std::string line;
  while (std::getline(std::cin, line)) {
    if (line.size() != 12 || line.find_first_not_of("0123456789abcdefABCDEF") != std::string::npos) {
      std::cerr << "corpus_decode: bad input line\n";
      return 2;
    }
    const std::uint64_t w = std::stoull(line, nullptr, 16);
    std::cout << name(lab::v12::decode(w).error) << '\n';
  }
  return 0;
}
