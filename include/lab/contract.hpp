#pragma once
#include <array>
#include <cstdint>
#include <optional>
namespace lab {
// Synthetic v0.1 subset. Values are logical, never SHARC opcode encodings.
enum class Op { move, add_f32, sub_f32, mul_f32 };
struct Instruction { Op op; unsigned dst, lhs, rhs; };
struct State { std::array<std::uint32_t, 16> r{}; };
enum class Error { ok, bad_word, unsupported, bad_register, unsupported_number };
struct Decoded { Error error; std::optional<Instruction> instruction; };
constexpr bool word48(std::uint64_t w) { return w < (1ULL << 48); }
// Decoder and machine lanes implement these independently.
Decoded decode(std::uint64_t word);
Error execute(State& state, Instruction ins);
}
