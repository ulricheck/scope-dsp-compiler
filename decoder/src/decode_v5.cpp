// SHARC Lab decoder lane, G3d: lab::v5::decode (contract v0.5, D-023).
//
// v0.5 = every v0.4 form (non-multifunction, non-Type-8 words are decoded by
// lab::v4::decode, so the result is the same by construction), plus:
//   * Type 8 PC-relative jumps (jump_pc), with the same field rules as the
//     Type 8 direct jump; imm = the raw 24-bit RELADDR field;
//   * multifunction destinations: a multiplier result may name the same
//     register as an ALU result (UM p. 2-10 precedence: the ALU write wins).
//     Two ALU results to one register (ra == rs) stay `unsupported`.
// Everything else is `unsupported`; bits >= 48 are `bad_word`; errors carry no
// instruction; unused Instruction fields stay 0 / Cond::always / false.
// Every field is derived and cited in decoder/FIELDS_V5.md (and FIELDS_V4.md
// for the multifunction fields). "TR" = ADSP-21065L Technical Reference Rev 2.0,
// "UM" = User's Manual Rev 2.0.
//
// D-004: blank bits (Type 2 39-38 and 32-23, Type 8 32-27 and 25) must be zero.
#include "lab/contract_v4.hpp"
#include "lab/contract_v5.hpp"

#include <cstdint>

namespace lab::v5 {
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

// Type 2 (TR p. A-32) with a float multifunction compute field; the field
// layouts are those of decode_v4.cpp (TR pp. B-98, B-101, B-104, Table B-10).
// Destination rule (D-023): rn may equal ra (and, for mf_mul_addsub, rs);
// ra == rs is unsupported for addsub_f32 and mf_mul_addsub.
bool type2_mf(std::uint64_t w, Decoded& out) {
  const std::uint64_t f = bits(w, 22, 0);
  const bool mf = bits(f, 22, 22) == 1;
  const bool dual = !mf && bits(f, 21, 16) == 0b00'1111;
  if (!mf && !dual) return false;  // single-function: left to lab::v4 (lab::v3)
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
  if (ins.op == Op::mf_mul_addsub && ins.rs == ins.ra) return true;  // two ALU writes
  out = {Error::ok, ins};
  return true;
}

// Type 8 (TR pp. A-46, A-47): 47-45 000, 44-40 00110 (direct) or 00111
// (PC-relative), 39 B, 38 A, 37-33 COND, 32-27 blank, 26 J, 25 blank, 24 CI,
// 23-0 ADDR / RELADDR. JUMP only (B = 0), A = 0, CI = 0, COND in the v0.3 set,
// J = 1 delayed (Table A-5). RELADDR is kept raw (no sign extension).
Decoded type8(std::uint64_t w, bool pcrel) {
  if (bits(w, 39, 39) != 0 || bits(w, 38, 38) != 0 || bits(w, 24, 24) != 0) return kUnsupported;
  if (bits(w, 32, 27) != 0 || bits(w, 25, 25) != 0) return kUnsupported;
  Cond c{};
  if (!cond_of(bits(w, 37, 33), c)) return kUnsupported;
  Instruction ins{};
  ins.op = pcrel ? Op::jump_pc : Op::jump;
  ins.cond = c;
  ins.imm = static_cast<std::uint32_t>(bits(w, 23, 0));
  ins.delayed = bits(w, 26, 26) == 1;
  return {Error::ok, ins};
}

// v0.4 instruction -> v0.5 instruction. The first 18 Op values coincide
// (contract_v5.hpp lists them in v0.4 order), as do Cond and Error.
Decoded from_v4(const lab::v4::Decoded& d) {
  if (d.error != lab::v4::Error::ok || !d.instruction) {
    return {static_cast<Error>(static_cast<int>(d.error)), std::nullopt};
  }
  const lab::v4::Instruction& a = *d.instruction;
  Instruction b{};
  b.op = static_cast<Op>(static_cast<int>(a.op));
  b.cond = static_cast<Cond>(static_cast<int>(a.cond));
  b.rn = a.rn;
  b.rx = a.rx;
  b.ry = a.ry;
  b.ireg = a.ireg;
  b.imm = a.imm;
  b.delayed = a.delayed;
  b.ra = a.ra;
  b.rs = a.rs;
  b.rxa = a.rxa;
  b.rya = a.rya;
  return {Error::ok, b};
}

static_assert(static_cast<int>(Op::mf_mul_addsub) == static_cast<int>(lab::v4::Op::mf_mul_addsub));
static_assert(static_cast<int>(Op::nop) == static_cast<int>(lab::v4::Op::nop));
static_assert(static_cast<int>(Cond::gt) == static_cast<int>(lab::v4::Cond::gt));
static_assert(static_cast<int>(Error::bad_sequence) == static_cast<int>(lab::v4::Error::bad_sequence));

}  // namespace

Decoded decode(std::uint64_t word) {
  if (word >= (std::uint64_t{1} << 48)) return {Error::bad_word, std::nullopt};
  const std::uint64_t top = bits(word, 47, 40);
  if (top == 0b0000'0110) return type8(word, false);
  if (top == 0b0000'0111) return type8(word, true);
  if (top == 0b0000'0001) {
    Decoded mf{};
    if (type2_mf(word, mf)) return mf;
  }
  return from_v4(lab::v4::decode(word));
}

}  // namespace lab::v5
