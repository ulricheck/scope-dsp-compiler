// SHARC Lab decoder lane, G3c: lab::v4::decode (contract v0.4, D-022).
//
// v0.4 = every v0.3 form (decoded by lab::v3::decode, so the result is the
// same by construction), plus:
//   * Type 8 direct jumps with any v0.3 condition, delayed or nondelayed;
//   * float multifunction: mf_mul_add, mf_mul_sub, addsub_f32, mf_mul_addsub.
// Everything else is `unsupported`; bits >= 48 are `bad_word`; errors carry no
// instruction; unused Instruction fields stay 0 / Cond::always / false.
// Every field is derived and cited in decoder/FIELDS_V4.md ("TR" = ADSP-21065L
// Technical Reference Rev 2.0, "UM" = User's Manual Rev 2.0).
//
// D-004: blank bits (Type 2 39-38 and 32-23, Type 8 32-27 and 25) must be zero.
// The multifunction compute fields (TR B-98, B-101, B-104) define all 23 bits.
#include "lab/contract_v3.hpp"
#include "lab/contract_v4.hpp"

#include <cstdint>

namespace lab::v4 {
namespace {

constexpr std::uint64_t bits(std::uint64_t w, unsigned hi, unsigned lo) {
  return (w >> lo) & ((std::uint64_t{1} << (hi - lo + 1)) - 1);
}

const Decoded kUnsupported{Error::unsupported, std::nullopt};

// COND codes, UM Table 3-4 (pp. 3-13..3-15): EQ 0, LT 1, LE 2, NE 16, GE 17,
// GT 18, TRUE 31. All other codes are outside the contract.
bool cond_of(std::uint64_t code, Cond& c) {
  switch (code) {
    case 31: c = Cond::always; return true;
    case 0: c = Cond::eq; return true;
    case 16: c = Cond::ne; return true;
    case 1: c = Cond::lt; return true;
    case 17: c = Cond::ge; return true;
    case 2: c = Cond::le; return true;
    case 18: c = Cond::gt; return true;
    default: return false;
  }
}

unsigned u(std::uint64_t v) { return static_cast<unsigned>(v); }

// Type 2 (TR p. A-32) with a float multifunction compute field.
//   Dual add/subtract (float), TR p. B-98:  22 = 0, 21-20 = 00, 19-16 = 1111,
//     15-12 FS, 11-8 FA, 7-4 FX, 3-0 FY.
//   Parallel multiplier & ALU (float), TR p. B-101 / Table B-10 (p. B-103):
//     22 = 1, 21-16 OPCODE (011000 add, 011001 sub), 15-12 FM, 11-8 FA,
//     7-6 FXM, 5-4 FYM, 3-2 FXA, 1-0 FYA.
//   Parallel multiplier and dual add/subtract (float), TR p. B-104:
//     22 = 1, 21-20 = 11, 19-16 FS, 15-12 FM, 11-8 FA, 7-6 FXM, 5-4 FYM,
//     3-2 FXA, 1-0 FYA.
// Bank fields index the four registers of TR Table B-9 / B-11: FXM -> F0-F3,
// FYM -> F4-F7, FXA -> F8-F11, FYA -> F12-F15 (FIELDS_V4.md, U1).
// Returns true if the compute field is one of these forms (result in `out`).
bool type2_mf(std::uint64_t w, Decoded& out) {
  const std::uint64_t f = bits(w, 22, 0);
  const bool mf = bits(f, 22, 22) == 1;
  const bool dual = !mf && bits(f, 21, 16) == 0b00'1111;
  if (!mf && !dual) return false;  // single-function: left to lab::v3
  out = kUnsupported;
  if (bits(w, 39, 38) != 0 || bits(w, 32, 23) != 0) return true;
  Cond c{};
  if (!cond_of(bits(w, 37, 33), c)) return true;
  Instruction ins{};
  ins.cond = c;
  if (dual) {
    ins.op = Op::addsub_f32;
    ins.rs = u(bits(f, 15, 12));
    ins.ra = u(bits(f, 11, 8));
    ins.rxa = u(bits(f, 7, 4));
    ins.rya = u(bits(f, 3, 0));
    if (ins.ra == ins.rs) return true;
    out = {Error::ok, ins};
    return true;
  }
  if (bits(f, 21, 20) == 0b11) {
    ins.op = Op::mf_mul_addsub;
    ins.rs = u(bits(f, 19, 16));
  } else if (bits(f, 21, 16) == 0b01'1000) {
    ins.op = Op::mf_mul_add;
  } else if (bits(f, 21, 16) == 0b01'1001) {
    ins.op = Op::mf_mul_sub;
  } else {
    return true;  // fixed-point, FLOAT/FIX/ABS/MIN/MAX, average, undefined
  }
  ins.rn = u(bits(f, 15, 12));
  ins.ra = u(bits(f, 11, 8));
  ins.rx = u(bits(f, 7, 6));
  ins.ry = 4 + u(bits(f, 5, 4));
  ins.rxa = 8 + u(bits(f, 3, 2));
  ins.rya = 12 + u(bits(f, 1, 0));
  if (ins.rn == ins.ra) return true;
  if (ins.op == Op::mf_mul_addsub && (ins.rs == ins.rn || ins.rs == ins.ra)) return true;
  out = {Error::ok, ins};
  return true;
}

// Type 8 direct (TR pp. A-46, A-47): 47-45 000, 44-40 00110, 39 B, 38 A,
// 37-33 COND, 32-27 blank, 26 J, 25 blank, 24 CI, 23-0 ADDR.
// JUMP only (B = 0), A = 0, CI = 0, COND in the v0.3 set, J = 1 delayed (DB).
Decoded type8_direct(std::uint64_t w) {
  if (bits(w, 39, 39) != 0 || bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0) return kUnsupported;
  if (bits(w, 32, 27) != 0 || bits(w, 25, 25) != 0) return kUnsupported;
  Cond c{};
  if (!cond_of(bits(w, 37, 33), c)) return kUnsupported;
  Instruction ins{};
  ins.op = Op::jump;
  ins.cond = c;
  ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));
  ins.delayed = bits(w, 26, 26) == 1;
  return {Error::ok, ins};
}

// v0.3 instruction -> v0.4 instruction. The first 14 Op values coincide
// (contract_v4.hpp lists them in v0.3 order); the new fields stay 0.
Decoded from_v3(const lab::v3::Decoded& d) {
  if (d.error != lab::v3::Error::ok || !d.instruction) {
    return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  }
  const lab::v3::Instruction& a = *d.instruction;
  Instruction b{};
  b.op = static_cast<Op>(static_cast<int>(a.op));
  b.cond = static_cast<Cond>(static_cast<int>(a.cond));
  b.rn = a.rn;
  b.rx = a.rx;
  b.ry = a.ry;
  b.ireg = a.ireg;
  b.imm = a.imm;
  b.delayed = a.delayed;
  return {Error::ok, b};
}

static_assert(static_cast<int>(Op::nop) == static_cast<int>(lab::v3::Op::nop));
static_assert(static_cast<int>(Op::jump) == static_cast<int>(lab::v3::Op::jump));
static_assert(static_cast<int>(Cond::gt) == static_cast<int>(lab::v3::Cond::gt));
static_assert(static_cast<int>(Error::bad_sequence) == static_cast<int>(lab::v3::Error::bad_sequence));

}  // namespace

Decoded decode(std::uint64_t word) {
  if (word >= (std::uint64_t{1} << 48)) return {Error::bad_word, std::nullopt};
  const std::uint64_t top = bits(word, 47, 40);
  if (top == 0b0000'0110) return type8_direct(word);  // supersedes the v0.3 TRUE + DB subset
  if (top == 0b0000'0001) {
    Decoded mf{};
    if (type2_mf(word, mf)) return mf;
  }
  return from_v3(lab::v3::decode(word));
}

}  // namespace lab::v4
