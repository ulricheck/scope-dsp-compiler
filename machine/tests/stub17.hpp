// TEST-ONLY stub of lab::v17::decode (machine lane). NOT the decoder lane and
// NOT real ADSP-21065L encodings (in particular NOT the Type 14 / Type 18 MODE1
// encodings): a word is a made-up tag (0xE0 in bits 47:40) plus an index into a
// table the test fills with logical v0.17 instructions. Any other word decodes
// as lab::v16::decode (the stub16 / stub13 tables) mapped to the v0.17 types.
#pragma once
#include "lab/contract_v17.hpp"

#include <cstdint>
#include <vector>

namespace stub17 {
std::vector<lab::v17::Decoded>& table();
// Register a logical instruction; returns its made-up 48-bit word.
std::uint64_t word(const lab::v17::Instruction& ins);
// A word the stub decodes to the given error (no instruction).
std::uint64_t word_error(lab::v17::Error e);
}  // namespace stub17
