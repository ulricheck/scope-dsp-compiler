// TEST-ONLY stub of lab::v8::decode (machine lane). NOT the decoder lane and
// NOT real ADSP-21065L encodings: a word is a made-up tag (0xDB in bits 47:40)
// plus an index into a table the test fills with logical instructions.
#pragma once
#include "lab/contract_v8.hpp"

#include <cstdint>
#include <vector>

namespace stub8 {
std::vector<lab::v8::Decoded>& table();
// Register a logical instruction; returns its made-up 48-bit word.
std::uint64_t word(const lab::v8::Instruction& ins);
// A word the stub decodes to the given error (no instruction).
std::uint64_t word_error(lab::v8::Error e);
// A word the stub decodes to {ok, nullopt} (contract-violating decoder reply).
std::uint64_t word_empty();
}  // namespace stub8
