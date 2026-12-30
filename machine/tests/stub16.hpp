// TEST-ONLY stub of lab::v16::decode (machine lane). NOT the decoder lane and
// NOT real ADSP-21065L encodings (in particular NOT the COND 8 / 24 encoding):
// a word is a made-up tag (0xDF in bits 47:40) plus an index into a table the
// test fills with logical v0.16 instructions. A stub13 word (tag 0xDE) decodes
// as lab::v13::decode (the stub13 table) mapped to the v0.16 types.
#pragma once
#include "lab/contract_v16.hpp"

#include <cstdint>
#include <vector>

namespace stub16 {
std::vector<lab::v16::Decoded>& table();
// Register a logical instruction; returns its made-up 48-bit word.
std::uint64_t word(const lab::v16::Instruction& ins);
// A word the stub decodes to the given error (no instruction).
std::uint64_t word_error(lab::v16::Error e);
}  // namespace stub16
