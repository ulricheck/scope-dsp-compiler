// TEST-ONLY stub of lab::v13::decode (machine lane). NOT the decoder lane and
// NOT real ADSP-21065L encodings: a word is a made-up tag (0xDE in bits 47:40)
// plus an index into a table the test fills with logical instructions.
#pragma once
#include "lab/contract_v13.hpp"

#include <cstdint>
#include <vector>

namespace stub13 {
std::vector<lab::v13::Decoded>& table();
// Register a logical instruction; returns its made-up 48-bit word.
std::uint64_t word(const lab::v13::Instruction& ins);
// A word the stub decodes to the given error (no instruction).
std::uint64_t word_error(lab::v13::Error e);
}  // namespace stub13
